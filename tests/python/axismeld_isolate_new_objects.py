# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check explicit new-object overrides against native dual Local View behavior.

Run one real private window. A native primitive starts in its invoking view,
a duplicate inherits its source bits. Changing one panel must not replace the
other panel's native policy. Check both evaluated bits and actual visibility
across idle ticks, including when selection-follow temporarily takes priority.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('Requires the Windows private desktop runner')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    program = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(program.parent)
    root.mkdir(parents=True)
    script = Path(__file__).resolve()
    cmd = [str(program), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1', '--python',
           str(script)]
    log = root / 'events.log'
    result = run_private(cmd, isolated_environment(root), log, timeout=120)
    text = log.read_bytes()
    with program.open('rb') as stream:
        binary = hashlib.file_digest(stream, 'sha256').hexdigest()
    result.update(binary=binary, script=hashlib.sha256(script.read_bytes()).hexdigest(),
                  passed=(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                          and b'ISOLATE_NEW_OK' in text and b'Traceback' not in text
                          and text.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in text))
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(text[-3500:])
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
from axismeld import view_isolation as iso

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
C.preferences.view.smooth_view = 0
AUTO = 'axismeld_isolate_auto_selected'
NEW = 'axismeld_isolate_auto_new'


def settle(n=7):
    for _ in range(n):
        yield


def region(area):
    return next(r for r in area.regions if r.type == 'WINDOW')


def objects():
    return C.view_layer.objects


def select(names):
    for ob in objects():
        ob.select_set(ob.name in names)
    objects().active = objects()[names[0]]


def toggle():
    assert bpy.ops.view3d.localview(frame_selected=False, allow_empty=True) == {'FINISHED'}


def suite():
    yield from settle(12)
    win = next(w for w in C.window_manager.windows if not w.parent)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield from settle(10)
    assert C.window_manager.keyconfigs.active.name == preset

    def panel(area):
        return C.temp_override(window=win, area=area, region=region(area))

    initial = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    records = {}

    def remember(ob, name):
        ob.name = name
        assert ob.name == name and len(ob.users_collection) == 1
        records[name] = (ob.session_uid, ob.data.session_uid, ob.users_collection[0].session_uid)

    def primitive(area, name):
        with panel(area):
            assert bpy.ops.mesh.primitive_cube_add(size=1, location=(len(records) * 1.5, 0, 0)) == {'FINISHED'}
            # An off override may put the new object outside this viewport.
            # The view layer is authoritative for active identity and selection.
            ob = objects().active
            assert ob and ob.type == 'MESH' and len(ob.data.vertices) == 8
            remember(ob, name)

    def duplicate(area, src, name, linked):
        with panel(area):
            select(src)
            original = objects().active
            assert bpy.ops.object.duplicate(linked=linked) == {'FINISHED'}
            copy = objects().active
            assert copy != original and (copy.data == original.data) == linked
            assert set(copy.users_collection) == set(original.users_collection)
            remember(copy, name)

    with panel(initial):
        assert C.mode == 'OBJECT' and set(objects().keys()) == {'Cube', 'Camera', 'Light'}
        for ob in list(objects()):
            bpy.data.objects.remove(ob, do_unlink=True)
    for name in 'ALRX':
        primitive(initial, name)
    with panel(initial):
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}
    yield from settle(12)
    left, right = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)
    for area, names in ((left, 'AL'), (right, 'AR')):
        with panel(area):
            select(names)
            # Standard Local View in an AxisMeld workspace still uses the caller's native bits.
            assert bpy.ops.view3d.localview(frame_selected=False) == {'FINISHED'}
            assert C.space_data.axismeld_isolate_new_override == 0

    def option(area, key, value):
        with panel(area):
            assert getattr(C.space_data, key) != value
            setattr(C.space_data, key, value)

    def observe(area):
        with panel(area):
            view = C.space_data
            assert C.mode == 'OBJECT' and view.local_view and C.view_layer == win.view_layer
            graph = C.view_layer.depsgraph
            bits = sorted(o.name for o in objects() if o.evaluated_get(graph).local_view_get(view))
            visible = sorted(o.name for o in objects() if o.visible_get(view_layer=C.view_layer, viewport=view))
            return (bits, visible, getattr(view, NEW), getattr(view, AUTO))

    def check(label, lhs, rhs, flags, active=None, follow=False):
        expected = ((sorted(lhs), sorted(lhs), flags[0], follow), (sorted(rhs), sorted(rhs), flags[1], False))
        yield from settle(5)
        deadline = time.monotonic() + 3
        consecutive = 0
        while True:
            state = observe(left), observe(right)
            selected = sorted(o.name for o in objects() if o.select_get())
            current = getattr(objects().active, 'name', None)
            match = state == expected and (active is None or (selected == [active] and current == active))
            consecutive = consecutive + 1 if match else 0
            if consecutive == 3 or time.monotonic() > deadline:
                overrides = [getattr(a.spaces.active, 'axismeld_isolate_new_override', None) for a in (left, right)]
                print('CHECK', label, state, 'selected', selected, current, 'override', overrides, flush=True)
                assert consecutive == 3, (label, state, expected, selected, current, active)
                assert not getattr(C.scene, iso.BOOKMARKS)
                assert set(objects().keys()) == records.keys()
                for ob in objects():
                    assert not (ob.hide_get() or ob.hide_viewport or ob.hide_render or getattr(ob, iso.TAGS))
                    assert len(ob.users_collection) == 1
                    assert (ob.session_uid, ob.data.session_uid, ob.users_collection[0].session_uid) == records[ob.name]
                return
            yield

    both, left_off, right_off = (True, True), (False, True), (True, False)
    yield from check('native start', 'AL', 'AR', both)
    primitive(right, 'P')
    yield from check('native invoking view only', 'AL', 'ARP', both, 'P')
    option(left, NEW, False)
    yield from check('disable left', 'AL', 'ARP', left_off, 'P')
    primitive(left, 'N')
    yield from check('suppress native left bit', 'AL', 'ARP', left_off, 'N')
    duplicate(right, 'A', 'B', False)
    yield from check('copy strips left bit', 'AL', 'ARPB', left_off, 'B')
    duplicate(right, 'A', 'C', True)
    right_names = 'ARPBC'
    yield from check('linked copy strips left bit', 'AL', right_names, left_off, 'C')
    with panel(left):
        select('N')
        assert bpy.ops.view3d.axismeld_isolate_members(action='ADD') == {'FINISHED'}
    yield from check('manual addition still works', 'ALN', right_names, left_off, 'N')
    option(left, NEW, True)
    yield from check('reenable without backfill', 'ALN', right_names, both, 'N')

    # X was never included. Move between two already included collections
    # without destroying its Base or changing its identity.
    with panel(right):
        old = objects()['X']
        previous = old.users_collection[0]
        destination = bpy.data.collections.new('Moved')
        C.scene.collection.children.link(destination)
        old.name = 'Y'
        records['Y'] = records.pop('X')
    yield from check('rename old object', 'ALN', right_names, both, 'N')
    with panel(right):
        destination.objects.link(old)
        previous.objects.unlink(old)
        records['Y'] = (*records['Y'][:2], destination.session_uid)
    yield from check('move old object', 'ALN', right_names, both, 'N')

    primitive(right, 'H')
    yield from check('explicit left follows right creation', 'ALNH', right_names + 'H', both, 'H')
    duplicate(right, 'R', 'E', False)
    yield from check('copy adds missing left bit', 'ALNHE', right_names + 'HE', both, 'E')
    duplicate(right, 'R', 'F', True)
    left_names, right_names = 'ALNHEF', right_names + 'HEF'
    yield from check('linked copy adds missing left bit', left_names, right_names, both, 'F')
    option(right, NEW, False)
    yield from check('disable only right', left_names, right_names, right_off, 'F')
    primitive(right, 'G')
    yield from check('right suppressed left follows', left_names + 'G', right_names, right_off, 'G')

    option(left, AUTO, True)
    yield from check('both left options on', 'G', right_names, right_off, 'G', True)
    primitive(right, 'I')
    yield from check('selection replaces instead of accumulating', 'I', right_names, right_off, 'I', True)
    option(right, NEW, True)
    option(left, NEW, False)
    yield from check('selection survives disabling new', 'I', right_names, left_off, 'I', True)
    duplicate(right, 'A', 'J', True)
    right_names += 'J'
    yield from check('selection outranks new exclusion', 'J', right_names, left_off, 'J', True)
    option(left, AUTO, False)
    yield from check('disable selection retains new exclusion', 'J', right_names, left_off, 'J')
    primitive(left, 'K')
    right_names += 'K'
    yield from check('left suppressed right explicitly enabled', 'J', right_names, left_off, 'K')
    with panel(left):
        old_session = C.space_data.axismeld_isolate_session
        toggle()
        select('L')
        toggle()
        assert C.space_data.axismeld_isolate_session != old_session
        assert C.space_data.axismeld_isolate_new_override == 1
    yield from check('new local session defaults', 'L', right_names, both, 'L')
    primitive(right, 'T')
    yield from check('Maya View Selected defaults to follow new', 'LT', right_names + 'T', both, 'T')
    primitive(left, 'U')
    yield from check('both enabled after reentry', 'LTU', right_names + 'TU', both, 'U')


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('ISOLATE_NEW_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.6)
