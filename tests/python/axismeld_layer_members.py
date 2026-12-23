# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay Layer Editor selection on an isolated Windows desktop."""
import os
from pathlib import Path
import sys
import traceback


def run():
    import argparse
    import hashlib
    import json
    import tempfile

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('The desktop replay requires Windows')
    script = Path(__file__).resolve()
    sys.path[:0] = [str(script.parent), str(Path.cwd() / 'tests' / 'python')]
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    log = output / 'events.log'
    with tempfile.TemporaryDirectory(prefix='layers-', dir=output) as temp:
        env = isolated_environment(temp)
        env['AXISMELD_TEST_ARTIFACTS'] = str(output)
        command = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--window-border', '--window-geometry', '80', '80', '1440', '900',
                   '--enable-event-simulate', '--python-exit-code', '1', '--python', str(script)]
        result = run_private(command, env, log)
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    text = log.read_text(encoding='utf-8', errors='replace')
    print(text, flush=True)

    result['passed'] = (not result['returncode'] and 'AXISMELD_LAYER_MEMBERS_PASS' in text and
                        'Traceback' not in text and 'property not found' not in text)
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    run()
    raise SystemExit(0)

import bpy
from bl_ui import space_axismeld_dock as dock

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert os.environ.get('AXISMELD_TEST_DESKTOP')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
prefs = bpy.context.preferences
prefs.use_preferences_save = False
prefs.view.show_splash = False
prefs.view.show_tooltips = False
prefs.view.language = 'en_US'
prefs.view.use_translate_interface = True


def wait(count=6):
    for _ in range(count):
        yield


def prepare(ctx):
    scene = ctx.scene
    layers = ctx.view_layer.layer_collection.children

    def collection(name, parent=None):
        value = bpy.data.collections.new(name)
        (parent or scene.collection).children.link(value)
        return value

    def make(group, name):
        obj = bpy.data.objects.new(name, None)
        group.objects.link(obj)
        return obj

    # Local and linked collections intentionally share their name.
    library = ROOT / 'fixture.blend'
    source = bpy.data.collections.new('Assets')
    remote = make(source, 'LinkedObject')
    bpy.data.libraries.write(str(library), {source})
    bpy.data.objects.remove(remote)
    bpy.data.collections.remove(source)

    collection('Skipped').hide_viewport = True
    collection('Excluded')
    assets = collection('Assets')
    assets.hide_render = True
    make(assets, 'Direct')
    child = collection('Parts', assets)
    make(child, 'Nested')
    shared = make(child, 'Shared')
    assets.objects.link(shared)
    shared.hide_render = True
    make(assets, 'Hidden').hide_viewport = True
    make(assets, 'Locked').hide_select = True
    collection('Empty')
    blocked = collection('Restricted')
    make(blocked, 'Unavailable').hide_select = True

    with bpy.data.libraries.load(str(library), link=True) as (_, target):
        target.collections = ['Assets']
    scene.collection.children.link(target.collections[0])
    ctx.view_layer.update()
    layers['Excluded'].exclude = True
    ctx.view_layer.update()
    print('FIXTURE', [(c.name, c.library is not None) for c in scene.collection.children], flush=True)
    assert ctx.active_object.name == 'Cube'


def suite():
    ctx = bpy.context
    win = ctx.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(8)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(16)

    def view():
        return next(a for a in win.screen.areas if a.type == 'VIEW_3D')

    def override(region='UI'):
        area = view()
        return ctx.temp_override(window=win, area=area, region=next(r for r in area.regions if r.type == region))

    def shot(name):
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(ART / (name + '.png'))) == {'FINISHED'}
            r = ctx.region
            print('SHOT', name, r.x, r.y, r.width, r.height, prefs.system.ui_scale,
                  dock._current(ctx.area), flush=True)

    def selected():
        with override('WINDOW'):
            active = ctx.active_object
            return active.name if active else None, {obj.name for obj in ctx.selected_objects}

    def structure():
        def identity(item):
            return item.name, item.library.filepath if item.library else ''

        def row(layer):
            return (identity(layer.collection), layer.exclude, layer.holdout, layer.indirect_only,
                    tuple(row(child) for child in layer.children))

        return (
            sorted((identity(obj), sorted(map(identity, obj.users_collection)), obj.hide_render,
                    obj.hide_select, obj.hide_viewport) for obj in bpy.data.objects),
            sorted((identity(c), c.hide_render, c.hide_select, c.hide_viewport) for c in bpy.data.collections),
            tuple((vl.name, vl.use, row(vl.layer_collection)) for vl in win.scene.view_layers),
        )

    def visible():
        with override('WINDOW'):
            result = {obj.name for obj in ctx.visible_objects}
            print('VISIBLE', result, flush=True)
            return result

    def click(index, *, column='members', shift=False, offset=0):
        with override():
            r = ctx.region
            scale = prefs.system.ui_scale
            x = {'members': 26, 'name': 81, 'eye': 235}[column]
            y = 379 + index * 25 + (11 if index == 5 else 0) + offset
            position = dict(x=r.x + round(x * scale), y=r.y + r.height - round(y * scale))
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **position)
        yield from wait(3)
        if shift:
            win.event_simulate(type='LEFT_SHIFT', value='PRESS', shift=True, **position)
        for action in ('PRESS', 'RELEASE'):
            win.event_simulate(type='LEFTMOUSE', value=action, shift=shift, **position)
            yield from wait(2)
        if shift:
            win.event_simulate(type='LEFT_SHIFT', value='RELEASE', **position)
        yield from wait(5)
        print('CLICK', column, index, shift, position, selected(), flush=True)

    def undo():
        with override('WINDOW'):
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from wait(9)
        print('UNDO', selected(), flush=True)

    with override('WINDOW'):
        prepare(ctx)
        assert dock._show(win, view(), 'Channel Box')
        assert bpy.ops.ed.undo_push(message='Layer fixture') == {'FINISHED'}
    yield from wait(12)
    shot('initial')
    original = structure()
    assert selected() == ('Cube', {'Cube'})
    group = {'Direct', 'Nested', 'Shared'}
    yield from click(1)
    shot('members')
    assert selected()[1] == group and selected()[0] in group
    yield from click(1)
    yield from undo()
    assert selected() == ('Cube', {'Cube'})
    shot('undo')
    yield from click(1, shift=True)
    shot('shift')
    assert selected() == ('Cube', {'Cube'} | group)
    yield from click(2)
    yield from click(3)
    assert selected() == ('Cube', {'Cube'} | group)
    yield from undo()
    assert selected() == ('Cube', {'Cube'})
    yield from click(5)
    assert selected()[1] == {'Shared', 'Nested'}
    yield from click(4)
    assert selected() == ('LinkedObject', {'LinkedObject'})
    shot('linked')
    assert structure() == original
    yield from undo()
    yield from undo()
    assert selected() == ('Cube', {'Cube'})

    # The first two rows after Collection were deliberately skipped. Keep native indices,
    # view-layer eyes and local collection toggles, even under hidden parents.
    before = visible()
    yield from click(1, column='eye')
    assert 'Direct' not in visible() and 'LinkedObject' in visible()
    assert win.view_layer.layer_collection.children[3].hide_viewport
    yield from click(5)
    assert selected() == ('Cube', {'Cube'})
    yield from click(1, column='eye')
    assert visible() == before
    with override():
        ctx.space_data.use_local_collections = True
        ctx.area.tag_redraw()
    yield from wait()
    yield from click(1, column='eye')
    assert 'Direct' not in visible() and 'LinkedObject' in visible()
    assert not win.view_layer.layer_collection.children[3].hide_viewport
    yield from click(1)
    assert selected() == ('Cube', {'Cube'})
    yield from click(1, column='eye')
    assert visible() == before
    with override():
        ctx.space_data.use_local_collections = False
        ctx.area.tag_redraw()
    yield from wait()
    yield from click(1)
    yield from click(1, column='name')
    assert 'Direct' in visible() and 'Cube' not in visible()
    yield from click(0, column='name', shift=True)
    assert {'Direct', 'Cube'} <= visible()
    assert structure() == original
    shot('extend')
    with override('WINDOW'):
        bpy.ops.object.select_all(action='DESELECT')
        ctx.view_layer.objects.active = None
        ctx.area.tag_redraw()
    yield from wait()
    shot('no-active')
    assert selected() == (None, set())
    yield from click(1, offset=-206)
    assert selected()[1] == group and selected()[0] in group

    # In edit mode the member button must not replace the current component selection.
    with override('WINDOW'):
        bpy.ops.object.select_all(action='DESELECT')
        cube = bpy.data.objects['Cube']
        cube.select_set(True)
        ctx.view_layer.objects.active = cube
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    yield from wait()
    with override():
        assert not bpy.ops.outliner.axismeld_layer_members.poll()
    shot('edit')
    yield from click(1, offset=21)
    assert selected() == ('Cube', {'Cube'})
    with override('WINDOW'):
        assert ctx.mode == 'EDIT_MESH'
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    yield from wait()
    assert structure() == original
    with override():
        assert dock._activate(ctx.area, 'View')
    yield from wait()
    with override():
        r = ctx.region
        scale = prefs.system.ui_scale
        position = dict(x=r.x + round(22 * scale), y=r.y + r.height - round(562 * scale))
    for kind, value in (('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')):
        win.event_simulate(type=kind, value=value, **position)
        yield from wait(3)
    yield from wait(10)
    shot('native')
    with override('WINDOW'):
        assert bpy.ops.ed.undo_push(message='Native collection fixture') == {'FINISHED'}
    assert 'Direct' in visible()
    # The icon and name in the native View page are still one isolation target.
    yield from click(0, offset=249)
    assert selected() == ('Cube', {'Cube'}) and 'Direct' not in visible()
    yield from undo()
    assert 'Direct' in visible()
    with override():
        assert dock._activate(ctx.area, 'Channel Box')
    prefs.view.language = 'zh_HANS'
    prefs.view.show_tooltips = True
    yield from wait(10)
    with override():
        r = ctx.region
        scale = prefs.system.ui_scale
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=r.x + round(26 * scale),
                           y=r.y + r.height - round(404 * scale))
    yield from wait(48)
    shot('chinese')
    yield from click(1)
    assert selected()[1] == group
    assert structure() == original
    print('AXISMELD_LAYER_MEMBERS_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1.0)
