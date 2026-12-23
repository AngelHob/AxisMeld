# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private factory replay, --enable-event-simulate. AM_EDITOR_KEYS selects one editor."""
import json
import os
from pathlib import Path
import sys
import traceback

import bpy
from bpy_extras.anim_utils import action_get_channelbag_for_slot

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert not bpy.data.filepath and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT) and ART.is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
EDITORS = {'GRAPH': 'GRAPH_EDITOR', 'DOPE': 'DOPESHEET_EDITOR', 'OUTLINER': 'OUTLINER', 'NODE': 'NODE_EDITOR'}
GROUP = os.environ.get('AM_EDITOR_KEYS', 'ALL')
assert GROUP in (*EDITORS, 'ALL')
report = {'group': GROUP, 'cases': []}
text_updates = []


def record(editor, key, before, after, ok):
    row = dict(editor=editor, key=key, before=before, after=after, ok=ok)
    report['cases'].append(row)
    print('EDITOR_KEY', row, flush=True)
    save()


def save():
    (ART / 'editor-keys.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')


def wait(n=4):
    for _ in range(n):
        yield


def changed(self, context):
    text_updates.append(self.value)


class WM_OT_editor017_text(bpy.types.Operator):
    bl_idname = 'wm.editor017_text'
    bl_label = 'Editor text focus probe'
    value: bpy.props.StringProperty(options={'TEXTEDIT_UPDATE', 'SKIP_SAVE'}, update=changed)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=310)

    def draw(self, context):
        field = self.layout.row()
        field.activate_init = True
        field.prop(self, 'value', text='')

    def execute(self, context):
        return {'FINISHED'}


def suite():
    win, = C.window_manager.windows
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
    C.preferences.view.smooth_view = 0
    C.preferences.view.view_frame_type = 'KEEP_RANGE'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(12)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    scene = win.scene
    # The Maya factory layout can start empty, without Blender's default Cube.
    for ob in tuple(scene.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for index in range(3):
        mesh = bpy.data.meshes.new(f'Editor {index}')
        mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        mesh.update()
        obj = bpy.data.objects.new(mesh.name, mesh)
        scene.collection.objects.link(obj)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    material = bpy.data.materials.new('Editor 017')
    if not material.node_tree:
        material.use_nodes = True
    tree = material.node_tree
    tree.nodes.new('ShaderNodeValue').location = (-440, 240)
    obj.data.materials.clear()
    obj.data.materials.append(material)
    for axis in range(2):
        for frame, value in [(1, 0), (40, 3 + axis), (79, -1)]:
            obj.location[axis] = value
            assert obj.keyframe_insert(data_path='location', index=axis, frame=frame)
    anim = obj.animation_data
    bag = action_get_channelbag_for_slot(anim.action, anim.action_slot)
    curves = sorted(bag.fcurves, key=lambda fc: fc.array_index)
    assert len(curves) == 2 and all(len(f.keyframe_points) == 3 for f in curves)
    bpy.utils.register_class(WM_OT_editor017_text)

    def override():
        return C.temp_override(window=win, area=area, region=region)

    def tap(key, char='', **mods):
        event = dict(type=key, x=x, y=y, **mods)
        win.event_simulate(**event, value='PRESS', **({'unicode': char} if char else {}))
        yield from wait(2)
        win.event_simulate(**event, value='RELEASE')
        yield from wait(4)

    def points():
        return [k for f in curves for k in f.keyframe_points]

    def select_some():
        if name == 'NODE':
            for i, node in enumerate(tree.nodes):
                node.select = i == 0
        elif name == 'OUTLINER':
            for ob in scene.objects:
                ob.select_set(ob == obj)
        else:
            for i, k in enumerate(points()):
                k.select_control_point = k.select_left_handle = k.select_right_handle = i == 1
        area.tag_redraw()

    def selection():
        if name == 'NODE':
            return [node.select for node in tree.nodes]
        if name == 'OUTLINER':
            return [ob.select_get() for ob in scene.objects]
        return [k.select_control_point for k in points()]

    def shortcut(key, label, read, expected, **mods):
        before = read()
        assert before != expected, (name, label, 'fixture already matches', before)
        yield from tap(key, **mods)
        after = read()
        record(name, label, before, after, after == expected)

    def center():
        view = region.view2d
        left = view.region_to_view(0, 0)[0]
        right = view.region_to_view(region.width, 0)[0]
        return [(left + right) / 2, right - left]

    def locks():
        return [f.lock for f in curves]

    def handles():
        return [(k.handle_left_type, k.handle_right_type) for k in points()]

    def animation():
        # The Dopesheet's native setting operator filters with ANIMFILTER_LIST_VISIBLE.
        # Expand each level of the hierarchy before selecting the individual curve.
        if name == 'DOPE':
            with override():
                for _ in range(5):
                    assert bpy.ops.anim.channels_expand(all=True) == {'FINISHED'}
            yield from wait()
        # Select only one channel, not its parent group.
        with override():
            assert bpy.ops.anim.channels_select_all(action='DESELECT') == {'FINISHED'}
        for i, fc in enumerate(curves):
            fc.lock = False
            fc.select = i == 0
        select_some()
        yield from wait()
        assert [f.select for f in curves] == [True, False]
        with override():
            print('CHANNELS', name, [(f.data_path, f.array_index) for f in C.visible_fcurves],
                  [(f.data_path, f.array_index) for f in C.selected_visible_fcurves], flush=True)
        yield from shortcut('H', 'H', locks, [True, False])
        if locks() != [True, False]:
            curves[0].lock, curves[1].lock = True, False
        yield from shortcut('J', 'J', locks, [False, False])
        for fc in curves:
            fc.lock = False
        if name == 'GRAPH':
            def normalized():
                return space.use_normalization
            space.use_normalization = False
            for key, target in (('THREE', True), ('ONE', False)):
                yield from shortcut(key, key, normalized, target)
                yield from tap(key)
                record(name, key + ' repeat', target, normalized(), normalized() == target)
            for point in points():
                point.handle_left_type = point.handle_right_type = 'VECTOR'
            select_some()
            yield from wait()
            expected = [('VECTOR', 'VECTOR')] * len(points())
            expected[1] = ('AUTO', 'AUTO')
            yield from shortcut('D', 'D', handles, expected)

        # Start far from the target. T must change View2D without changing time.
        scene.frame_set(711)
        yield from wait(6)
        before = center()
        assert abs(before[0] - 711) > before[1] * .1, before
        yield from tap('T')
        yield from wait(8)
        after = center()
        record(name, 'T', before, after, scene.frame_current == 711 and
               abs(after[0] - 711) <= max(1, after[1] * .025))
        bounds = (scene.frame_start, scene.frame_end, scene.use_preview_range,
                  scene.frame_preview_start, scene.frame_preview_end)
        try:
            scene.frame_start, scene.frame_end = 25, 185
            # While disabled, setting either preview endpoint resets the other to the scene range.
            scene.use_preview_range = True
            scene.frame_preview_start, scene.frame_preview_end = 30, 60
            assert (scene.frame_preview_start, scene.frame_preview_end) == (30, 60)
            for preview, midpoint, length in ((False, 105, 160), (True, 45, 30)):
                scene.use_preview_range = preview
                yield from wait()
                previous = center()
                yield from tap('G')
                yield from wait()
                position = center()
                record(name, 'G preview' if preview else 'G scene', previous, position,
                       scene.frame_current == 711 and abs(position[0] - midpoint) < 2 and
                       length <= position[1] <= length * 1.4)
        finally:
            scene.frame_start, scene.frame_end = bounds[:2]
            scene.use_preview_range = True
            scene.frame_preview_start, scene.frame_preview_end = bounds[3:]
            scene.use_preview_range = bounds[2]
        scene.frame_set(1)

    def text_state():
        state = {'selected': selection()}
        if name in ('GRAPH', 'DOPE'):
            state.update(locks=locks(), handles=handles(), center=center())
        if name == 'GRAPH':
            state['normalized'] = space.use_normalization
        return state

    def text_focus():
        # A native text widget over each editor must take precedence over editor maps.
        before = text_state()
        text_updates.clear()
        with override():
            assert bpy.ops.wm.editor017_text('INVOKE_DEFAULT') in ({'INTERFACE'}, {'RUNNING_MODAL'})
        yield from wait(6)
        for key, char in [('D', 'd'), ('T', 't'), ('H', 'h'), ('J', 'j'), ('THREE', '3'), ('ONE', '1'), ('G', 'g')]:
            yield from tap(key, char)
        typed = text_updates[-1] if text_updates else ''
        yield from tap('A', ctrl=True, shift=True)
        yield from tap('D', alt=True)
        yield from tap('I', ctrl=True, shift=True)
        yield from tap('ESC')
        yield from tap('ESC')
        after = text_state()
        record(name, 'text', before, dict(after, typed=typed), typed == 'dthj31g' and before == after)

    for name, kind in EDITORS.items():
        if GROUP not in ('ALL', name):
            continue
        print('EDITOR_START', name, flush=True)
        report['current'] = name
        for ob in scene.objects:
            ob.select_set(ob == obj)
        C.view_layer.objects.active = obj
        scene.frame_set(1)
        area.type = kind
        yield from wait(12)
        space = area.spaces.active
        if name == 'NODE':
            area.ui_type = 'ShaderNodeTree'
            space = area.spaces.active
            space.shader_type = 'OBJECT'
        elif name == 'DOPE':
            space.mode = 'DOPESHEET'
        elif name == 'OUTLINER':
            space.display_mode = 'VIEW_LAYER'
            space.use_sync_select = True
        yield from wait(8)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        x, y = region.x + region.width // 2, region.y + region.height // 2
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        yield from wait(5)
        assert area.type == kind and region.width > 100 and region.height > 100
        if name == 'NODE':
            assert space.edit_tree == tree and len(tree.nodes) >= 2
        select_some()
        yield from wait()
        count = len(selection())
        assert count >= 2 and sum(selection()) == 1, selection()
        yield from shortcut('A', 'Ctrl+Shift+A', selection, [True] * count, ctrl=True, shift=True)
        if not any(selection()):
            select_some()
        yield from shortcut('D', 'Alt+D', selection, [False] * count, alt=True)
        select_some()
        yield from wait()
        assert sum(selection()) == 1
        yield from shortcut('I', 'Ctrl+Shift+I', selection, [not v for v in selection()], ctrl=True, shift=True)
        if name in ('GRAPH', 'DOPE'):
            yield from animation()
        yield from wait(5)
        yield from text_focus()
    bpy.utils.unregister_class(WM_OT_editor017_text)
    failures = [(r['editor'], r['key']) for r in report['cases'] if not r['ok']]
    assert not failures, failures


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        report['passed'] = True
        save()
        print('AXISMELD_EDITOR_KEYS_017_PASS', GROUP, len(report['cases']), flush=True)
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        report.update(passed=False, error=traceback.format_exc())
        save()
        sys.stderr.flush()
        sys.stdout.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1)
