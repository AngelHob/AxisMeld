# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya General workspace, native editors and cross-area tool handoff."""
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT))
BLEND = ROOT / 'maya-layout.blend'
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath and not BLEND.exists()

# This list deliberately does not derive the expected type from the UI code.
EDITORS = {key: (key, key) for key in (
    'OUTLINER', 'PROPERTIES', 'VIEW_3D', 'SPREADSHEET', 'PREFERENCES', 'IMAGE_EDITOR',
    'NLA_EDITOR', 'SEQUENCE_EDITOR', 'CLIP_EDITOR', 'PROJECT', 'TEXT_EDITOR', 'CONSOLE', 'INFO',
)}
EDITORS.update({key: ('NODE_EDITOR', key) for key in (
    'GeometryNodeTree', 'TextureNodeTree', 'ShaderNodeTree', 'CompositorNodeTree',
)})
EDITORS.update({
    'UV': ('IMAGE_EDITOR', 'UV'),
    'GRAPH_EDITOR': ('GRAPH_EDITOR', 'FCURVES'),
    'DRIVERS': ('GRAPH_EDITOR', 'DRIVERS'),
    'DOPESHEET_EDITOR': ('DOPESHEET_EDITOR', 'DOPESHEET'),
    'TIMELINE': ('DOPESHEET_EDITOR', 'TIMELINE'),
    'FILE_BROWSER': ('FILE_BROWSER', 'FILES'),
    'ASSETS': ('FILE_BROWSER', 'ASSETS'),
})


def settle(count=5):
    for _ in range(count):
        yield


def area(win, kind):
    item, = [a for a in win.screen.areas if a.type == kind]
    return item


def region(owner, kind):
    item, = [r for r in owner.regions if r.type == kind and r.width > 1 and r.height > 1]
    return item


def signature(win):
    return sorted((a.type, a.ui_type) for a in win.screen.areas)


def capture(win, label):
    path = ART / ('layout-' + label + '.png')
    with bpy.context.temp_override(window=win):
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    with path.open('rb') as stream:
        header = stream.read(24)
    assert header[:8] == b'\x89PNG\r\n\x1a\n'
    assert (int.from_bytes(header[16:20]), int.from_bytes(header[20:24])) == (win.width, win.height)


def check_layout(win, label):
    assert win.workspace.get('axismeld_maya_layout') == 1
    view, left, timeline = (area(win, kind) for kind in ('VIEW_3D', 'OUTLINER', 'DOPESHEET_EDITOR'))
    assert len(win.screen.areas) == 3 and timeline.ui_type == 'TIMELINE', signature(win)
    toolbar = region(left, 'TOOLS')
    outliner = region(left, 'WINDOW')
    main = region(view, 'WINDOW')
    dock = region(view, 'UI')
    headers = [region(view, key) for key in ('HEADER', 'TOOL_HEADER')]
    assert toolbar.x < outliner.x < view.x and timeline.y < left.y and timeline.width > view.width
    assert main.width > dock.width and dock.x > main.x
    assert min(h.y for h in headers) > main.y and win.height > view.y + view.height
    print('PASS layout', label, win.width, win.height, 'tools', toolbar.width,
          'outliner', outliner.width, 'viewport', main.width, 'dock', dock.width, flush=True)
    capture(win, label)


def resize_private_window(win, width, height):
    # Only this isolated process's sole main window, before creating any children.
    import ctypes as c
    from ctypes import wintypes as w

    api = c.WinDLL('user32', use_last_error=True)
    callback = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    api.EnumWindows.argtypes = (callback, w.LPARAM)
    api.GetWindowThreadProcessId.argtypes = (w.HWND, c.POINTER(w.DWORD))
    api.GetClientRect.argtypes = (w.HWND, c.POINTER(w.RECT))
    api.GetWindowRect.argtypes = (w.HWND, c.POINTER(w.RECT))
    api.SetWindowPos.argtypes = (w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT)
    handles = []

    @callback
    def find(hwnd, _):
        pid, rect = w.DWORD(), w.RECT()
        api.GetWindowThreadProcessId(hwnd, c.byref(pid))
        if pid.value == os.getpid() and api.GetClientRect(hwnd, c.byref(rect)):
            if (rect.right, rect.bottom) == (win.width, win.height):
                handles.append(hwnd)
        return True

    assert api.EnumWindows(find, 0)
    hwnd, = handles
    frame = w.RECT()
    assert api.GetWindowRect(hwnd, c.byref(frame))
    outer_width = width + frame.right - frame.left - win.width
    outer_height = height + frame.bottom - frame.top - win.height
    # Preserve focus, position and z-order.
    assert api.SetWindowPos(hwnd, None, 0, 0, outer_width, outer_height, 0x0002 | 0x0004 | 0x0010)
    yield from settle(10)
    assert (win.width, win.height) == (width, height), (win.width, win.height, width, height)


def editor_windows(win):
    from bl_ui import space_axismeld_layout as layout

    wm = bpy.context.window_manager
    assert layout._TARGETS.keys() == EDITORS.keys() and len(EDITORS) == 24
    assert [len(items) for _, _, items in layout._GROUPS] == [5, 4, 5, 4, 3, 3]
    source = win.screen.as_pointer()
    original = signature(win)
    active = bpy.context.active_object.name
    for key, expected in EDITORS.items():
        assert list(wm.windows) == [win]
        with bpy.context.temp_override(window=win):
            assert bpy.ops.axismeld.open_editor(editor=key) == {'FINISHED'}, key
        yield from settle(3)
        child, = [w for w in wm.windows if w != win]
        assert child.screen.as_pointer() != source
        assert signature(child) == [expected], (key, signature(child), expected)
        print('PASS editor', key, *expected, flush=True)
        with bpy.context.temp_override(window=child):
            assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from settle(3)
        assert list(wm.windows) == [win] and win.screen.as_pointer() == source
        assert signature(win) == original and bpy.context.active_object.name == active


def viewport_events(win):
    view = area(win, 'VIEW_3D')
    content = region(view, 'WINDOW')
    tools = region(area(win, 'OUTLINER'), 'TOOLS')
    scale = bpy.context.preferences.system.ui_scale
    pointer = [content.x + content.width // 2, content.y + content.height // 2]

    def event(key, value='PRESS', **mods):
        win.event_simulate(type=key, value=value, x=pointer[0], y=pointer[1], **mods)

    def point(x, y):
        pointer[:] = x, y
        event('MOUSEMOVE', 'NOTHING')
        yield from settle(3)

    def tap(key, ctrl=False, shift=False):
        if ctrl:
            event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=ctrl, shift=True)
        event(key, ctrl=ctrl, shift=shift)
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from settle()

    def tool():
        return win.workspace.tools.from_space_view3d_mode(bpy.context.mode).idname

    def owners():
        return [op.bl_idname for op in win.modal_operators]

    def toolbar(row, target):
        if row is None:
            # Rotate in the default Poly Modeling shelf above the viewport.
            x = round(720 * scale)
            y = view.y + view.height + round(24 * scale)
        else:
            # Four contiguous buttons, with a 1.55 UI row height.
            x = tools.x + tools.width // 2
            y = tools.y + tools.height - round((22 + 31 * row) * scale)
        before = (tool(), owners())
        pending = state() if bpy.context.mode == 'EDIT_MESH' else None
        print('SHELF' if row is None else 'TOOLBOX', x, y, before, target, flush=True)
        yield from point(x, y)
        assert (tool(), owners()) == before
        assert pending is None or state() == pending
        event('LEFTMOUSE')
        yield from settle(2)
        assert (tool(), owners()) == before
        assert pending is None or state() == pending
        event('LEFTMOUSE', 'RELEASE')
        yield from settle()
        assert (tool(), owners()) == ('builtin.' + target, []), (target, tool(), owners())

    def at(x, y):
        pixel = location_3d_to_region_2d(content, content.data, Vector((x, y, 0)))
        assert pixel is not None and 0 < pixel.x < content.width and 0 < pixel.y < content.height
        yield from point(content.x + round(pixel.x), content.y + round(pixel.y))

    def state():
        mesh = bmesh.from_edit_mesh(bpy.context.active_object.data)

        def co(v):
            return tuple(v.co)

        return (tuple(bpy.context.tool_settings.mesh_select_mode),
                sorted((co(v), v.select) for v in mesh.verts),
                sorted((sorted(map(co, e.verts)), e.select) for e in mesh.edges),
                sorted((sorted(map(co, f.verts)), f.select) for f in mesh.faces))

    yield from point(*pointer)
    workspace = win.workspace
    view_state = content.data.view_matrix.copy()
    for number, key in enumerate(('MODELING', 'RIGGING', 'ANIMATION', 'FX', 'RENDERING'), 2):
        yield from tap('F' + str(number))
        actual = bpy.context.window_manager.axismeld_viewport_menus
        assert actual == key and win.workspace == workspace and view_state == content.data.view_matrix, (key, actual)
        print('PASS menu set', number, key, flush=True)
    yield from tap('F2')
    yield from toolbar(3, 'move')
    yield from toolbar(0, 'select_box')
    with bpy.context.temp_override(window=win, area=view, region=content):
        obj = bpy.context.active_object
        obj.data.clear_geometry()
        obj.data.from_pydata([(-2, -2, 0), (2, -2, 0), (2, 2, 0), (-2, 2, 0)], [], [(0, 1, 2, 3)])
        obj.data.update()
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.wm.tool_set_by_id(name='builtin.select_box')
        content.data.view_rotation = Quaternion((1, 0, 0, 0))
        content.data.view_location = Vector((0, 0, 0))
        content.data.view_distance = 10
        content.data.view_perspective = 'ORTHO'
    yield from settle(10)
    before = state()
    with bpy.context.temp_override(window=win, area=view, region=content):
        bpy.ops.ed.undo_push(message='Maya workspace selected quad')
    for row, target in ((3, 'move'), (None, 'rotate')):
        yield from at(0, 0)
        yield from tap('X', ctrl=True, shift=True)
        assert tool() == 'builtin.knife'
        for x in (-2, 2):
            yield from at(x, 0)
            yield from tap('LEFTMOUSE')
            assert owners() == ['MESH_OT_knife_tool']
        yield from at(0, 2)
        assert state() == before
        yield from toolbar(row, target)
        mesh = bmesh.from_edit_mesh(bpy.context.active_object.data)
        assert (len(mesh.verts), len(mesh.edges), len(mesh.faces)) == (6, 7, 2)
        assert all(len(f.verts) == 4 for f in mesh.faces)
        middle, = [edge for edge in mesh.edges if len(edge.link_faces) == 2]
        assert all(any((v.co - Vector((x, 0, 0))).length < .02 for v in middle.verts) for x in (-2, 2))
        capture(win, 'knife-' + target)
        yield from at(0, 0)
        yield from tap('Z', ctrl=True)
        assert not owners() and state() == before, state()
        print('PASS', target, 'handoff and single undo', flush=True)


def suite():
    prefs = bpy.context.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = False
    prefs.view.show_tooltips = False
    prefs.edit.use_global_undo = True
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    win = bpy.context.window
    cfg = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
               if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(cfg))
    yield from settle(10)
    native = win.workspace
    native_signature = signature(win)
    initial = {w.name for w in bpy.data.workspaces}
    assert bpy.ops.axismeld.maya_layout() == {'FINISHED'}
    yield from settle(14)
    maya = win.workspace
    assert {w.name for w in bpy.data.workspaces} - initial == {maya.name}
    check_layout(win, 'initial')
    if sys.platform == 'win32':
        sizes = [(win.width, win.height)]
        targets = [(1024, 700), (1440, 880)]
        if sizes[0] in targets:
            targets[targets.index(sizes[0])] = (1280, 800)
        for width, height in targets:
            yield from resize_private_window(win, width, height)
            check_layout(win, str(width))
            sizes.append((win.width, win.height))
        assert len(set(sizes)) == 3
    yield from editor_windows(win)
    win.workspace = native
    yield from settle(10)
    assert win.workspace == native and signature(win) == native_signature
    capture(win, 'native')
    assert bpy.ops.axismeld.maya_layout() == {'FINISHED'}
    yield from settle(12)
    assert win.workspace == maya and len(bpy.data.workspaces) == len(initial) + 1
    check_layout(win, 'return')
    assert bpy.ops.wm.save_as_mainfile(filepath=str(BLEND)) == {'FINISHED'}
    assert BLEND.is_file()
    win.workspace = native
    yield from settle(8)
    assert win.workspace == native
    assert bpy.ops.wm.open_mainfile(filepath=str(BLEND), load_ui=True, use_scripts=False) == {'FINISHED'}
    yield from settle(15)
    win = bpy.context.window
    assert Path(bpy.data.filepath) == BLEND
    assert {w.name for w in bpy.data.workspaces} >= initial
    check_layout(win, 'reopened')
    yield from viewport_events(win)
    print('AXISMELD_LAYOUT_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.7, persistent=True)
