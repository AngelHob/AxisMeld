# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise persistent tool transitions through real native modal handlers and undo."""
import os
from pathlib import Path
import sys
import traceback

import bpy
import bmesh
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert not bpy.data.filepath and not bpy.app.background

bpy.context.preferences.view.show_splash = False

TOOLS = {'Q': 'select_box', 'W': 'move', 'E': 'rotate', 'R': 'scale', 'X': 'knife'}
# These keys invoke only the starting operator. Tool changes go through the
# live preset or an explicit user binding, with no scripted confirmation.
START = {'F13': 'transform.translate', 'F14': 'transform.rotate', 'F15': 'transform.resize',
         'F16': 'mesh.bevel', 'F17': 'mesh.inset', 'F18': 'mesh.extrude_region_move',
         'F19': 'mesh.loopcut_slide', 'F20': 'transform.vert_slide', 'F21': 'transform.edge_slide',
         'F22': 'transform.shrink_fatten', 'F23': 'transform.edge_crease', 'F24': 'transform.vert_crease',
         'Shift+F13': 'transform.trackball'}


def wait(frames=5):
    for _ in range(frames):
        yield


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    prefs = bpy.context.preferences
    prefs.use_preferences_save = False
    prefs.edit.use_global_undo = True
    win = bpy.context.window
    wm = bpy.context.window_manager
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    center = (region.x + region.width // 2, region.y + region.height // 2)
    xy = list(center)
    view = region.data
    view.view_rotation = Quaternion((1, 0, 0, 0))
    view.view_location = (0, 0, 0)
    view.view_perspective = 'ORTHO'
    view.view_distance = 12
    area.spaces.active.show_gizmo = False
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    km = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    for key, op in START.items():
        kmi = km.keymap_items.new(op, key.removeprefix('Shift+'), 'PRESS', shift=key.startswith('Shift+'))
        if key == 'F19':
            kmi.properties.TRANSFORM_OT_edge_slide.release_confirm = False

    def current():
        return win.workspace.tools.from_space_view3d_mode(bpy.context.mode).idname

    def owners():
        return [op.bl_idname for op in win.modal_operators]

    def override():
        return bpy.context.temp_override(window=win, area=area, region=region)

    def event(key, value='PRESS', **mods):
        win.event_simulate(type=key, value=value, x=xy[0], y=xy[1], **mods)

    def tap(key, **mods):
        event(key, **mods)
        mods.pop('unicode', None)
        event(key, 'RELEASE', **mods)
        yield from wait()

    def move(x, y):
        xy[:] = center[0] + x, center[1] + y
        event('MOUSEMOVE', 'NOTHING')
        yield from wait(4)

    def state():
        if bpy.context.mode == 'OBJECT':
            return tuple(round(c, 5) for row in bpy.context.active_object.matrix_world for c in row)
        bm = bmesh.from_edit_mesh(bpy.context.active_object.data)
        def position(v):
            return tuple(round(c, 5) for c in v.co)
        def creases(seq, name):
            layer = seq.layers.float.get(name)
            return sorted(round(e[layer], 5) if layer else 0 for e in seq)
        return (sorted(position(v) for v in bm.verts), creases(bm.edges, 'crease_edge'),
                creases(bm.verts, 'crease_vert'),
                sorted(sorted(map(position, edge.verts)) for edge in bm.edges),
                sorted(sorted(map(position, face.verts)) for face in bm.faces))

    def checkpoint(label):
        with override():
            assert bpy.ops.ed.undo_push(message=label) == {'FINISHED'}
        return state()

    def start(key, x=80, y=10):
        assert not owners(), owners()
        yield from move(x, y)
        yield from tap(key.removeprefix('Shift+'), shift=key.startswith('Shift+'))
        assert len(win.modal_operators) > 0, (key, current())
        print('BEGIN', key, START[key], current(), flush=True)

    def switch(key, label):
        yield from tap(key, **({'shift': True, 'ctrl': True} if key == 'X' else {'unicode': key.lower()}))
        assert not owners() and current() == 'builtin.' + TOOLS[key], (label, key, current(), owners())

    def finish(key, before, label):
        preview = state()
        assert preview != before, (label, 'empty preview')
        yield from switch(key, label)
        after = state()
        assert after != before, (label, 'lost edit')
        assert after == preview, (label, 'changed preview')
        yield from tap('Z', ctrl=True)
        assert state() == before, (label, 'one undo did not restore', state(), before)
        print('PASS', label, '->', key, 'committed and undone once', flush=True)

    def find_handle(tool):
        center_2d = location_3d_to_region_2d(region, view, bpy.context.active_object.matrix_world.translation)
        for radius in range(20, 155, 3):
            # Look for an actual pickable axis in the live viewport, including at high DPI.
            offset = round(radius * 0.7071) if tool == 'rotate' else radius
            x = int(region.x + center_2d.x - center[0]) + offset
            y = int(region.y + center_2d.y - center[1]) + (offset if tool == 'rotate' else 0)
            yield from move(x, y)
            with override():
                if bpy.ops.transform.axismeld_axis_select.poll():
                    return
        raise AssertionError(f'{tool}: no selectable manipulator handle')

    def drag_switch(button, source, dest, *, hold=False, cancel=False):
        tool = TOOLS[source]
        key = dest.removeprefix('Shift+')
        mods = {'shift': True} if key != dest else {}
        target = 'builtin.select_lasso' if dest == 'Shift+F18' else 'builtin.' + TOOLS[dest]
        label = (button, tool, dest, 'hold' if hold else 'cancel' if cancel else 'tap')
        yield from tap(source)
        original = current()
        assert original == 'builtin.' + tool and not owners(), label
        before = checkpoint('switch from ' + tool)
        yield from find_handle(tool)
        if button == 'MIDDLEMOUSE':
            yield from tap('LEFTMOUSE')
            yield from move(xy[0] - center[0] + 176, xy[1] - center[1] + 78)
        event(button)
        yield from wait(2)
        x, y = xy
        for step in range(1, 10):
            xy[:] = x + step * 9, y + step * 3
            event('MOUSEMOVE', 'NOTHING')
            yield
        yield from wait()
        preview = state()
        modal = owners()
        assert preview != before and len(modal) == 1 and modal[0].startswith('TRANSFORM_OT_'), (label, modal)
        event(key, **mods, **({'unicode': key.lower()} if len(key) == 1 else {}))
        yield from wait(3)
        assert current() == original and owners() == modal and state() == preview, (label, 'press', current(), owners())
        if not hold:
            event(key, 'RELEASE', **mods)
            yield from wait(2)
            assert current() == original and owners() == modal and state() == preview, (label, 'key up')
        # A frozen final preview can look correct even if the drag ended early.
        yield from move(x - center[0] + 117, y - center[1] + 39)
        final = state()
        assert final not in (preview, before) and owners() == modal and current() == original, (label, 'continued drag')
        if cancel:
            yield from tap('ESC')
            assert state() == before and not owners(), (label, 'Esc')
        event(button, 'RELEASE')
        yield from wait()
        assert not owners() and current() == original and state() == (before if cancel else final), (label, 'mouse up')
        if cancel:
            print('PASS', *label, 'Esc restored the original transform', flush=True)
            return
        if hold:
            event(key, 'RELEASE')
            yield from wait()
            assert not owners() and current() == original and state() == final, (label, 'late key up')
            # A fresh held Q must own the next blank click, keeping the selection.
            yield from move(-235, -152)
            event(key, unicode=key.lower())
            yield from wait()
            assert owners() == ['VIEW3D_OT_axismeld_hotbox'] and current() == target, (label, owners())
            yield from tap('LEFTMOUSE')
            assert owners() == ['VIEW3D_OT_axismeld_hotbox'] and bpy.context.active_object.select_get(), label
            event(key, 'RELEASE')
            yield from wait()
        else:
            yield from tap(key, **mods)
        assert not owners() and current() == target and state() == final, (label, 'fresh key', current(), owners())
        yield from tap('Z', ctrl=True)
        assert state() == before and bpy.context.active_object.select_get(), (label, 'undo')
        print('PASS', *label, 'continued, switched after release and undone once', flush=True)

    yield from wait(12)
    area.spaces.active.show_gizmo = True
    for button in ('LEFTMOUSE', 'MIDDLEMOUSE'):
        for source, dest in [('W', 'E'), ('E', 'R'), ('R', 'Q')]:
            yield from drag_switch(button, source, dest)
        yield from drag_switch(button, 'W', 'Q', hold=True)
    yield from drag_switch('LEFTMOUSE', 'E', 'W', cancel=True)
    # A user-defined tool shortcut must obey the same drag boundary as the preset.
    user_items = wm.keyconfigs.user.keymaps['3D View'].keymap_items
    binding = user_items.new('wm.tool_set_by_id', 'F18', 'PRESS', shift=True)
    binding.properties.name = 'builtin.select_lasso'
    wm.keyconfigs.update()
    yield from drag_switch('LEFTMOUSE', 'W', 'Shift+F18')
    area.spaces.active.show_gizmo = False
    yield from wait()
    # Non-keymap invocation can inherit a mouse release from the window's event state.
    # Even with release confirmation enabled there is no drag to keep alive here.
    for option in (None, True, False):
        yield from tap('W')
        yield from move(-250, -137)
        yield from tap('LEFTMOUSE')
        with override():
            obj = bpy.data.objects['Cube']
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
        label = 'after mouse release, release_confirm=' + str(option)
        before = checkpoint(label)
        with override():
            settings = {} if option is None else {'release_confirm': option}
            assert bpy.ops.transform.translate('INVOKE_REGION_WIN', **settings) == {'RUNNING_MODAL'}
        yield from wait()
        yield from move(-154, -83)
        assert owners() == ['TRANSFORM_OT_translate'], (label, owners())
        yield from finish('Q', before, label)

    for key, dest in [('Shift+F13', 'W'), ('F14', 'Q'), ('F13', 'R'), ('F15', 'W'), ('F13', 'E')]:
        label = 'object ' + START[key]
        before = checkpoint(label)
        yield from start(key)
        yield from move(143, 65)
        yield from finish(dest, before, label)

    # Leave three edited previews on the real undo stack without tool-only steps.
    # Use separate undo/redo calls to check every intermediate transform, not just the last.
    yield from tap('W')
    stages = [checkpoint('continuous WER')]
    for key, dest in [('F13', 'E'), ('F14', 'R'), ('F15', 'Q')]:
        yield from start(key)
        yield from move(121, 50)
        preview = state()
        assert preview != stages[-1]
        yield from switch(dest, key)
        assert state() == preview
        stages.append(preview)
    for expected in reversed(stages[:-1]):
        yield from tap('Z', ctrl=True)
        assert state() == expected, ('undo chain', state(), expected)
    for expected in stages[1:]:
        with override():
            assert bpy.ops.ed.redo() == {'FINISHED'}
        yield from wait()
        assert state() == expected, ('redo chain', state(), expected)
    for _ in range(3):
        yield from tap('Z', ctrl=True)
    assert state() == stages[0]
    print('PASS continuous W -> E -> R -> Q and three isolated undo/redo steps', flush=True)

    before = checkpoint('typed distance')
    yield from start('F13')
    yield from tap('TWO', unicode='2')
    assert abs(bpy.context.active_object.location.length - 2) < 1e-4
    yield from finish('Q', before, 'numeric translation')

    yield from start('F13')
    yield from tap('EQUAL', unicode='=')
    yield from tap('E', unicode='e')
    assert owners() and owners()[0].startswith('TRANSFORM_OT_'), owners()
    yield from tap('ESC')
    if owners():
        yield from tap('ESC')
    assert not owners() and state() == before
    print('PASS full expression retains letter input and Esc cancels', flush=True)

    with override():
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.select_mode(type='EDGE')
    yield from wait()
    for key, dest in [('F16', 'Q'), ('F16', 'E'), ('F13', 'W'), ('F15', 'R')]:
        label = 'mesh ' + START[key]
        before = checkpoint(label)
        yield from start(key)
        yield from move(113, 45)
        yield from finish(dest, before, label)

    with override():
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(bpy.context.active_object.data)
        top = max(bm.faces, key=lambda f: f.calc_center_median().z)
        top.select_set(True)
        bm.faces.active = top
        bmesh.update_edit_mesh(bpy.context.active_object.data)
        # Native modal previews and Undo can replace the entire edit mesh.
        del top, bm
    yield from wait()
    for key, dest in [('F17', 'W'), ('F17', 'X'), ('F18', 'Q')]:
        label = 'face ' + START[key]
        before = checkpoint(label)
        yield from start(key, 140, 0)
        yield from move(113, 0)
        yield from finish(dest, before, label)

    with override():
        bpy.ops.mesh.select_mode(type='EDGE')
        bpy.ops.mesh.select_all(action='DESELECT')
    yield from wait()
    before = checkpoint('ring preview')
    yield from start('F19', 22, 70)
    yield from switch('E', 'ring hover')
    assert state() == before
    print('PASS switching from ring hover creates no cut', flush=True)

    yield from start('F19', 22, 70)
    yield from tap('LEFTMOUSE')
    assert owners() and len(state()[0]) > len(before[0]), (owners(), state())
    yield from move(53, 99)
    yield from finish('W', before, 'loop cut and slide')
    for mode, key, dest in [('VERT', 'F20', 'E'), ('EDGE', 'F21', 'Q')]:
        with override():
            bpy.ops.mesh.select_mode(type=mode)
            bpy.ops.mesh.select_all(action='DESELECT')
            bm = bmesh.from_edit_mesh(bpy.context.active_object.data)
            if mode == 'VERT':
                element = max(bm.verts, key=lambda v: sum(v.co))
            else:
                element = max(bm.edges, key=lambda e: sum(v.co.x + v.co.z for v in e.verts))
            element.select_set(True)
            bm.select_history.add(element)
            bmesh.update_edit_mesh(bpy.context.active_object.data)
            del element, bm
        yield from wait()
        before = checkpoint('slide ' + mode)
        yield from start(key, 85, 85)
        yield from move(27, 60)
        yield from finish(dest, before, 'slide ' + mode)
    for key, mode, dest in [('F22', 'FACE', 'Q'), ('F23', 'EDGE', 'R'), ('F24', 'VERT', 'E')]:
        with override():
            bpy.ops.mesh.select_mode(type=mode)
            bpy.ops.mesh.select_all(action='SELECT')
        yield from wait()
        before = checkpoint(START[key])
        yield from start(key, 31, 10)
        yield from move(180, 100)
        yield from finish(dest, before, START[key])
    print('AXISMELD_TOOL_SWITCH_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
