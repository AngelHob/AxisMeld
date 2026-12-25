# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise Knife snap percentages and a Shift drag across a live Ctrl+D."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


SCRIPT = Path(__file__).resolve()
STAGES = ['initial', 'preview', 'duplicate', 'continued', 'finish-Q', 'undo', 'redo']


def offline():
    import ast
    from types import SimpleNamespace as NS

    if not __debug__:
        raise RuntimeError('Assertions required')
    path = SCRIPT.parents[2] / 'scripts/startup/bl_ui/space_toolsystem_toolbar.py'
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    knife, = (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'knife')
    knife.decorator_list = []
    knife.body = [n for n in knife.body if isinstance(n, ast.FunctionDef)]
    knife.body.append(ast.parse('return draw_settings').body[0])
    item = NS(active=True, propvalue='SNAP_MIDPOINTS_ON', value='PRESS', to_string=lambda **kw: 'Alt+K')
    modal = NS(is_modal=True, is_user_modified=False, keymap_items=[item])
    configs = NS(active=NS(name='AxisMeld_Maya_2026'), user=NS(keymaps={'Knife Tool Modal Map': modal}))
    view = NS(use_axismeld_blender_ui=False)
    ctx = NS(region=NS(type='UI'), area=NS(type='VIEW_3D'), mode='EDIT_MESH',
             preferences=NS(view=view), window_manager=NS(keyconfigs=configs))
    modules = {'axismeld.smooth_display': NS(draw_knife_preview=lambda *args: None),
               'space_axismeld_layout': NS(_t=lambda ctx, en, zh: en, is_maya_panel=lambda ctx: True)}
    env = {'bpy': NS(context=ctx), '__builtins__': dict(vars(sys.modules['builtins']),
                                                      __import__=lambda name, *args: modules[name])}
    exec(compile(ast.Module(body=[knife], type_ignores=[]), str(path), 'exec'), env)
    draw = env['knife']()
    props = NS(axismeld_snap_step='CUSTOM', axismeld_snap_divisions=8, axismeld_maya_modifiers=True,
               axismeld_set_cut_smoothing=False, axismeld_snap_percent=50, axismeld_snap_first=False,
               axismeld_cut_segments=1, axismeld_slice_clicks=False, only_selected=False)
    tool = NS(operator_properties=lambda name: props)
    folds = ['axismeld_expand_' + name for name in ('loop', 'slice', 'preview', 'more')]
    inputs = ['axismeld_' + name for name in ('snap_percent', 'snap_first', 'set_cut_smoothing',
                                             'smoothing_angle', 'cut_segments')]

    class Layout:
        enabled = active = True

        def row(self, **kw):
            child = Layout()
            child.enabled = self.enabled and self.active
            return child

        column = box = split = row

        def label(self, **kw):
            pass

        def prop(self, owner, name, **kw):
            seen[name] = (self.enabled and self.active, kw.get('text', ''))

    seen = {}

    def render(section=''):
        seen.clear()
        for name in folds:
            setattr(props, name, name == 'axismeld_expand_' + section)
        draw(ctx, Layout(), tool)
        return set(seen)

    assert render() == set(inputs + folds), seen
    assert not seen['axismeld_smoothing_angle'][0]
    assert all(seen[name][0] for name in inputs + folds if name != 'axismeld_smoothing_angle')
    props.axismeld_set_cut_smoothing = True
    assert {'axismeld_snap_step', 'axismeld_snap_divisions', 'axismeld_loop_flow'} <= render('loop'), seen
    assert seen['axismeld_smoothing_angle'][0]
    assert 'Shift' in seen['axismeld_snap_percent'][1], seen
    modal.is_user_modified = True
    render('loop')
    assert 'Alt+K' in seen['axismeld_snap_percent'][1] and 'Shift' not in seen['axismeld_snap_percent'][1], seen
    modal.is_user_modified = False
    ctx.area = None
    assert {'axismeld_slice_clicks', 'axismeld_slice_visible_only'} <= render('slice'), seen
    ctx.area = NS(type='VIEW_3D')
    assert {'xray', 'visible_measurements'} <= render('preview'), seen
    assert {'angle_snapping', 'angle_snapping_increment', 'use_occlude_geometry', 'only_selected',
            'axismeld_maya_modifiers'} <= render('more'), seen
    view.use_axismeld_blender_ui = True
    render()
    assert list(seen) == ['use_occlude_geometry', 'only_selected', 'xray', 'visible_measurements',
                          'angle_snapping', 'angle_snapping_increment'], seen
    print('AXISMELD_KNIFE_OFFLINE_PASS')


def launch():
    if sys.argv[1:] == ['--offline']:
        return offline()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--fixtures', default=SCRIPT.parent, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--case', choices=('step', 'switch'), default='step')
    parser.add_argument('--percent', type=int, choices=(10, 25), default=25)
    args = parser.parse_args()
    if args.case == 'switch' and args.percent != 25:
        parser.error('--percent requires --case step')
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows with assertions required')
    tests = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(tests))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    env = isolated_environment(root)
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1']
    if args.case == 'switch':
        env['AXISMELD_TEST_SUITE'] = 'tool-switch'
        helpers = [tests / 'axismeld_tool_switch_events.py']
        cmd += ['--factory-startup', '--python', str(helpers[0])]
        marker = b'AXISMELD_TOOL_SWITCH_PASS'
    else:
        helpers = [tests / 'axismeld_knife_duplicate_handoff.py', tests / 'axismeld_panel_isolate_window.py',
                   tests / 'axismeld_scene_fixture.py']
        cmd += ['--python', str(SCRIPT), '--', str(tests), str(args.percent), 'filtered']
        marker = b'KNIFE_STEP_OK'
    result = dict(case=args.case, hashes={}, passed=False)
    if args.case == 'step':
        result['percent'] = args.percent
    try:
        for path in [exe, SCRIPT, *helpers]:
            with path.open('rb') as stream:
                result['hashes'][path.name] = hashlib.file_digest(stream, 'sha256').hexdigest()
        result.update(run_private(cmd, env, log, timeout=150))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1600:])
        if args.case == 'step':
            result['stages'] = [json.loads(s)['stage'] for s in (root / 'states.jsonl').read_text('utf8').splitlines()]
            assert result['stages'] == STAGES
            result['hover'] = json.loads((root / 'hover.json').read_text('utf8'))
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and marker in data and b'Traceback' not in data and b'ERROR runtime property' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def shot(name):
    path = panel.ROOT / (name + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    return path


def hover(pointer, target, name='hover', *, expected=True):
    import numpy as np
    image = bpy.data.images.load(str(shot(name)), check_existing=False)
    try:
        width, height = image.size
        pixels = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        pixels = pixels.reshape(height, width, 4)
        x, y = panel.project(C.area, target)
        x, y = x + C.region.x, y + C.region.y
        # Keep the two pixel windows disjoint on shorter projected edges.
        w = min(round(6 * C.preferences.system.ui_scale), (abs(y - pointer[1]) - 1) // 2)
        assert w >= 2, (w, y, pointer)

        def count(i, j):
            r, g, b = pixels[j-w:j+w, i-w:i+w, :3].transpose(2, 0, 1)
            return int(((r < .15) & (g > .65) & (b > .65)).sum())

        row = dict(step='TENTH' if PERCENT == 10 else 'QUARTER', percent=PERCENT,
                   pointer=list(pointer), target=[x, y], expected=expected,
                   distance_px=abs(x - pointer[0]), ui_scale=C.preferences.system.ui_scale,
                   marker=count(x, y), unsnapped=count(x, pointer[1]))
        (panel.ROOT / (name + '.json')).write_text(json.dumps(row), encoding='utf8')
        assert row['unsnapped'] == 0, row
        assert (row['marker'] >= 4 if expected else row['marker'] == 0), row
    finally:
        bpy.data.images.remove(image)


def suite():
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    assert not C.preferences.view.use_axismeld_blender_ui
    name = live.prepare(C.area, cut_face=True)
    C.space_data.show_gizmo = True
    yield from panel.settle(12)
    pos = [0, 0]

    def send(key, value='PRESS', **mods):
        C.window.event_simulate(type=key, value=value, x=pos[0], y=pos[1], **mods)

    def move(xy, dx=0, shift=False):
        x, y = panel.project(C.area, xy)
        r = C.region
        assert 20 < x + dx < r.width - 20 and 20 < y < r.height - 20
        pos[:] = r.x + x + dx, r.y + y
        send('MOUSEMOVE', 'NOTHING', shift=shift)
        yield from panel.settle(6)

    def tap(key, ctrl=True, shift=False):
        if ctrl:
            send('LEFT_CTRL', ctrl=True)
        if shift:
            send('LEFT_SHIFT', ctrl=True, shift=True)
        send(key, ctrl=ctrl, shift=shift, **({} if ctrl else dict(unicode=key.lower())))
        send(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            send('LEFT_SHIFT', 'RELEASE', ctrl=True)
        if ctrl:
            send('LEFT_CTRL', 'RELEASE')
        yield from panel.settle(10)

    def click(shift=False):
        send('LEFTMOUSE', shift=shift)
        yield from panel.settle(2)
        send('LEFTMOUSE', 'RELEASE', shift=shift)
        yield from panel.settle(5)
        assert [op.bl_idname for op in C.window.modal_operators] == [live.KNIFE]

    first = live.record('initial')
    initial = live.validate(first, name)
    assert bpy.ops.ed.undo_push(message='Before stepped Knife') == {'FINISHED'}
    yield from move((0, 0))
    yield from tap('X', shift=True)
    tool = C.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
    assert tool.idname == 'builtin.knife'
    props = tool.operator_properties('mesh.knife_tool')
    rna = props.bl_rna.properties
    assert rna['axismeld_snap_step'].default == 'QUARTER'
    assert props.axismeld_snap_step == 'QUARTER' and not props.axismeld_snap_first
    assert rna['axismeld_snap_percent'].subtype == 'PERCENTAGE'
    assert props.axismeld_snap_percent == 25
    for percent, step in ((10, 'TENTH'), (25, 'QUARTER'), (30, 'PERCENT')):
        props.axismeld_snap_percent = percent
        assert props.axismeld_snap_percent == percent
        assert props.axismeld_snap_step == step
    for step, percent in (('TENTH', 10), ('QUARTER', 25)):
        props.axismeld_snap_step = step
        assert props.axismeld_snap_step == step
        assert props.axismeld_snap_percent == percent

    props.axismeld_snap_step = 'CUSTOM'
    props.axismeld_snap_divisions = 3
    assert props.axismeld_snap_step == 'CUSTOM' and abs(props.axismeld_snap_percent - 100 / 3) < 1e-5

    props.axismeld_edge_color = (0, 1, 1)
    props.axismeld_snap_percent = PERCENT
    assert props.axismeld_snap_step == ('TENTH' if PERCENT == 10 else 'QUARTER')
    assert props.axismeld_snap_percent == PERCENT
    props.axismeld_snap_first = True
    pointer_y = 1.04 if PERCENT == 10 else .72
    scale = C.preferences.system.ui_scale
    yield from move((-2, -pointer_y), -round(24 * scale))
    hover(pos, live.HITS[0], 'outside', expected=False)
    yield from move((-2, -.16 if PERCENT == 10 else -.28), -round(17 * scale))
    hover(pos, (-2, 0), 'middle')
    yield from move((-2, -pointer_y), -round(17 * scale))
    hover(pos, live.HITS[0])
    yield from click()
    yield from move(live.HITS[1])
    yield from click()
    assert live.validate(live.record('preview'), name, live=True) == initial
    yield from tap('D')
    row = live.record('duplicate')
    copies = live.validate(row, name, copies=1, live=True)
    assert copies[name] == initial[name] and first['ids'][name] == row['ids'][name]
    shot('duplicate')
    send('LEFT_SHIFT', shift=True)
    yield from move((2, .2), -5, shift=True)
    send('LEFTMOUSE', shift=True)
    yield from panel.settle(2)
    yield from move((2, pointer_y), -5, shift=True)
    send('LEFTMOUSE', 'RELEASE', shift=True)
    yield from panel.settle(5)
    assert [op.bl_idname for op in C.window.modal_operators] == [live.KNIFE]
    send('LEFT_SHIFT', 'RELEASE')
    yield from move((0, -2))
    continued = live.record('continued')
    assert continued['ids'] == row['ids']
    assert live.validate(continued, name, copies=1, live=True) == copies
    yield from tap('Q', ctrl=False)
    committed = live.record('finish-Q')
    shot('finish-Q')
    assert committed['ids'] == row['ids']
    final = live.validate(committed, name, cut=True, copies=1)
    assert all(final[k] == copies[k] for k in copies if k != name)
    yield from tap('Z')
    assert live.validate(live.record('undo'), name) == initial
    yield from tap('Y')
    assert live.validate(live.record('redo'), name, cut=True, copies=1) == final
    print('KNIFE_STEP_OK', flush=True)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bpy
    import bmesh
    sys.path.insert(0, sys.argv[-3])
    PERCENT = int(sys.argv[-2])
    assert PERCENT in (10, 25)
    import axismeld_panel_isolate_window as panel
    import axismeld_knife_duplicate_handoff as live

    C = bpy.context
    assert sys.argv[-1] == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    live.bpy, live.bmesh, live.panel, live.C, live.ROOT = bpy, bmesh, panel, C, panel.ROOT
    live.CONTROL = live.CONTINUE_CUT = live.ESCAPE = False
    live.CLEAR_AFTER = live.CUT_FACE = True
    hit_y = 1.2 if PERCENT == 10 else 1.0
    live.HITS = ((-2, -hit_y), (0, .55), (2, hit_y))
    live.steps = suite()
    bpy.app.timers.register(live.tick, first_interval=1.0)
