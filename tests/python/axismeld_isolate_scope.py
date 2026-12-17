# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""M106: shared edit selection, viewport-local counts and bilingual scope screenshots."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
FLAG = 'AXISMELD_TEST_ISOLATE_COMPONENTS'
WEST = (0, 1, 7, 8)
EAST = (5, 6, 12, 13)
DOMAINS = ('POINT', 'EDGE', 'FACE')
LANGUAGES = ('en_US', 'zh_HANS')


def stages(disabled):
    yield from ('plain', 'native-local', 'native-exit')
    if disabled:
        yield from ('disabled-en_US', 'disabled-zh_HANS', 'disabled-exit')
        return
    yield 'west'
    for domain in ('FACE', 'EDGE', 'POINT'):
        yield domain+'-inside'
        yield domain+'-outside'
        if domain == 'FACE':
            yield from ('outside-zh_HANS', 'text-off', 'overlay-off', 'east', 'west-again')
        yield domain+'-invert'
        yield domain+'-all'
    yield from ('mixed-all', 'pre-edit', 'topology', 'undo', 'modifier-en_US', 'modifier-zh_HANS')


def closure(faces, edges, scope):
    points, pairs = set(), set()
    for index in scope:
        ring = faces[index]
        points.update(ring)
        pairs.update(tuple(sorted(e)) for e in zip(ring, ring[1:]+ring[:1]))
    lines = {i for i, edge in enumerate(edges) if tuple(sorted(edge)) in pairs}
    assert len(lines) == len(pairs)
    return dict(POINT=points, EDGE=lines, FACE=set(scope))


def counts(faces, edges, scope, target):
    if not scope:
        return ()
    visible = closure(faces, edges, scope)
    return (len(scope), len(faces), *(len(set(target.get(d, ())) - visible[d]) for d in DOMAINS))


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--disabled', action='store_true')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    mode = 'disabled' if args.disabled else 'default'
    result = dict(mode=mode, passed=False, binary=digest(exe), script=digest(SCRIPT),
                  helpers={k: digest(fixtures/(k+'.py')) for k in
                           ('axismeld_panel_isolate_window', 'axismeld_isolate_loop_events')})
    root.mkdir(parents=True, exist_ok=False)
    log = root/'events.log'
    try:
        env = {k: v for k, v in isolated_environment(root).items() if k.upper() != FLAG}
        if args.disabled:
            env[FLAG] = '0'
        cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--enable-event-simulate', '--window-geometry', '40', '40', '1680', '960',
               '--python-exit-code', '1', '--python', str(SCRIPT), '--', str(fixtures), mode, 'filtered']
        result.update(run_private(cmd, env, log, timeout=210))
        raw = log.read_bytes()
        sys.stdout.buffer.write(raw[-2400:])
        states = root/'states.jsonl'
        rows = [json.loads(s) for s in states.read_text('utf8').splitlines()] if states.exists() else []
        result.update(stages=[r['stage'] for r in rows],
                      errors={r['stage']: r['errors'] for r in rows if r['errors']},
                      manual_review='Check upper-left view labels, translations, spacing and overlay visibility')
        result['passed'] = bool(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                                and result['stages'] == list(stages(args.disabled)) and not result['errors']
                                and all((root/(s+'.png')).stat().st_size > 0 for s in result['stages'])
                                and b'M106_COMPLETE' in raw and raw.rstrip().endswith(b'Blender quit')
                                and not any(t in raw for t in
                                            (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed:')))
    except Exception:
        result['exception'] = traceback.format_exc()
        raise
    finally:
        (root/'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def language(code, areas):
    C.preferences.view.language = code
    C.preferences.view.use_translate_interface = True
    C.preferences.view.show_view_name = True
    for area in areas:
        area.tag_redraw()
    yield from panel.settle(14)
    assert C.preferences.view.language == code


def local(components):
    assert bpy.ops.view3d.localview('EXEC_DEFAULT', False, frame_selected=False,
                                    allow_empty=components) == {'FINISHED'}


def reset(domain, face=None):
    C.tool_settings.mesh_select_mode = tuple(domain == 'MIXED' or domain == d for d in DOMAINS)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    data = C.edit_object.data
    bm = bmesh.from_edit_mesh(data)
    bm.select_history.clear()
    bm.faces.active = None
    if face is not None:
        assert domain == 'FACE'
        bm.faces.ensure_lookup_table()
        bm.faces[face].select_set(True)
        bm.select_flush_mode()
    bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)


def suite():
    yield from panel.settle(14)
    win, = C.window_manager.windows
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    C.preferences.edit.use_global_undo = True
    yield from panel.settle()
    assert C.window_manager.keyconfigs.active.name == preset
    yield from panel.split(win)
    left, right = areas = panel.views(win)

    def context(area=left):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context():
        m91.setup()
        reset('FACE', 0)
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    for area in areas:
        with context(area):
            panel.configure(area)
            C.space_data.overlay.show_text = True
    yield from language('en_US', areas)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.5, 0))[0] - panel.project(area, (-3.5, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.81 * r.width, 1.6 * r.height)
        area.tag_redraw()
    yield from panel.settle(12)
    with context():
        initial = panel.state()['stable']
    faces = list(map(tuple, initial['faces']))
    edges = [tuple(sorted(e)) for e in initial['edges']]
    assert faces == m91.FACES and initial['vertices'] == m91.POINTS and len(edges) == 37
    all_ids = dict(POINT=set(range(24)), EDGE=set(range(37)), FACE=set(range(14)))
    seen_sessions = []
    pointer = None

    def check(stage, target, scope=(), active=False):
        with C.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT/(stage+'.png'))) == {'FINISHED'}
        errors, views = [], []
        wanted = counts(faces, edges, scope, target)
        with context():
            before = panel.state()
        for area, other in ((left, right), (right, left)):
            with context(area):
                space = C.space_data
                current = tuple(space.axismeld_isolate_counts() or ())
                other_counts = tuple(other.spaces.active.axismeld_isolate_counts() or ())
                mask = tuple(space.axismeld_isolate_faces() or ())
                again = tuple(space.axismeld_isolate_counts() or ())
                session = space.axismeld_isolate_session
                region = C.region
                # File coordinates are from the upper left, unlike Blender's region coordinates.
                box = (region.x, win.height-region.y-region.height, region.width, min(90, region.height))
                views.append(dict(counts=current, mask=mask, local=bool(space.local_view),
                                  other=other_counts, session=session, label_xywh=box,
                                  text=space.overlay.show_text, overlays=space.overlay.show_overlays))
                if current != (wanted if area == left else ()) or current != again or other_counts:
                    errors.append('counts-'+str(area.x))
                if mask != (scope if area == left else ()):
                    errors.append('mask-'+str(area.x))
                if area == right and (space.local_view or session):
                    errors.append('other-window')
                if area == left and active is not None and bool(space.local_view) != active:
                    errors.append('local')
                if panel.state() != before:
                    errors.append('read-mutated-state')
        if scope:
            sid = views[0]['session']
            if not sid or (stage in ('east', 'west-again') and sid in seen_sessions):
                errors.append('session')
            if stage in ('west', 'east', 'west-again'):
                seen_sessions.append(sid)
        stable = before['stable']
        if stable['hidden'] or win.modal_operators:
            errors.append('hidden-or-modal')
        if stable['domains'] != tuple(k in target for k in DOMAINS):
            errors.append('domain')
        for d, ids in target.items():
            if before['selection'][d] != sorted(ids):
                errors.append('selection-'+d)
        if stage == 'topology':
            if len(stable['faces']) != 15:
                errors.append('topology-change')
        else:
            for k in ('vertices', 'edges', 'faces', 'attrs'):
                if initial[k] != stable[k]:
                    errors.append(k)
        with context():
            modifiers = [m.type for m in C.edit_object.modifiers]
        if stage.startswith('modifier-') and modifiers != ['TRIANGULATE']:
            errors.append('missing-modifier')
        row = dict(stage=stage, views=views, expected=wanted, target={k: sorted(v) for k, v in target.items()},
                   state=before, language=C.preferences.view.language, pointer=pointer, modifiers=modifiers,
                   errors=errors)
        with (ROOT/'states.jsonl').open('a', encoding='utf8') as f:
            print(json.dumps(row), file=f)
        print(stage, views[0]['counts'], wanted, errors, flush=True)

    def click(site):
        nonlocal pointer
        r = panel.region(right)
        u, v = panel.project(right, site)
        assert 20 < u < r.width-20 and 20 < v < r.height-20
        x, y = r.x+u, r.y+v
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        yield from panel.settle(5)
        win.event_simulate(type='LEFTMOUSE', value='PRESS', x=x, y=y)
        yield from panel.settle(2)
        win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=x, y=y)
        yield from panel.settle(8)
        r = panel.region(left)
        u, v = panel.project(left, (0, -1.4))
        pointer = dict(right_click=(x, y), returned_to_left=(r.x+u, r.y+v))
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=r.x+u, y=r.y+v)
        yield from panel.settle(10)

    seed = dict(FACE={0})
    check('plain', seed)
    for stage, on in (('native-local', True), ('native-exit', False)):
        with context():
            local(False)
        yield from panel.settle(12)
        check(stage, seed, active=on)
    if MODE == 'disabled':
        with context():
            local(True)
        for code in LANGUAGES:
            yield from language(code, areas)
            check('disabled-'+code, seed, active=True)
        with context():
            local(False)
        yield from panel.settle(12)
        check('disabled-exit', seed)
        return

    with context():
        assert C.space_data.axismeld_restore_faces(WEST)
    yield from panel.settle(12)
    check('west', seed, WEST, True)
    # Match positions by source IDs. The x=2 column is the shared border of visible
    # and excluded faces. The far column is outside even at Blender's pick radius.
    for domain, inside, outside in (('FACE', 0, 5), ('EDGE', edges.index((2, 10)), edges.index((6, 14))),
                                     ('POINT', 10, 14)):
        with context():
            reset(domain)
        yield from panel.settle(8)
        for keyname, index in (('inside', inside), ('outside', outside)):
            members = faces[index] if domain == 'FACE' else edges[index] if domain == 'EDGE' else (index,)
            site = tuple(sum(m91.POINTS[i][axis] for i in members)/len(members) for axis in (0, 1))
            yield from click(site)
            target = {domain: {index}}
            check(domain+'-'+keyname, target, WEST, True)
        if domain == 'FACE':
            yield from language('zh_HANS', areas)
            check('outside-zh_HANS', target, WEST, True)
            overlay = left.spaces.active.overlay
            overlay.show_text = False
            left.tag_redraw()
            yield from panel.settle(12)
            check('text-off', target, WEST, True)
            overlay.show_text = True
            overlay.show_overlays = False
            left.tag_redraw()
            yield from panel.settle(12)
            check('overlay-off', target, WEST, True)
            overlay.show_overlays = True
            yield from language('en_US', areas)
            for stage, mask in (('east', EAST), ('west-again', WEST)):
                with context():
                    assert C.space_data.axismeld_restore_faces(mask)
                yield from panel.settle(12)
                check(stage, target, mask, True)
        pointer = None
        for suffix, action, ids in (('invert', 'INVERT', all_ids[domain]-{outside}),
                                    ('all', 'SELECT', all_ids[domain])):
            with context():
                assert bpy.ops.mesh.select_all(action=action) == {'FINISHED'}
            yield from panel.settle(10)
            check(domain+'-'+suffix, {domain: ids}, WEST, True)

    with context():
        reset('MIXED')
        assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
    yield from panel.settle(10)
    check('mixed-all', all_ids, WEST, True)
    with context():
        reset('FACE', 0)
    yield from panel.settle(10)
    check('pre-edit', seed, WEST, True)
    with context():
        assert bpy.ops.ed.undo_push(message='M106 mesh before triangulation') == {'FINISHED'}
        assert bpy.ops.mesh.quads_convert_to_tris('EXEC_DEFAULT', True, quad_method='FIXED') == {'FINISHED'}
    yield from panel.settle(12)
    with context():
        tri = panel.state()
        selected = tri['selection']['FACE']
        assert len(selected) == 2
        assert {v for f in selected for v in tri['stable']['faces'][f]} == set(faces[0])
    check('topology', dict(FACE=selected), active=True)
    with context():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from panel.settle(14)
    check('undo', seed, active=None)

    with context():
        if C.space_data.local_view:
            local(False)
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        mod = C.active_object.modifiers.new('M106 fallback', 'TRIANGULATE')
        mod.show_in_editmode = True
        C.view_layer.update()
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        reset('FACE', 0)
    yield from panel.settle(14)
    with context():
        local(True)
    for code in LANGUAGES:
        yield from language(code, areas)
        check('modifier-'+code, seed, active=True)


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('M106_COMPLETE', MODE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bmesh
    import bpy

    directory, MODE, flag = sys.argv[-3:]
    assert flag == 'filtered' and MODE in ('default', 'disabled')
    assert os.environ.get(FLAG) == ('0' if MODE == 'disabled' else None)
    sys.path.insert(0, directory)
    import axismeld_panel_isolate_window as panel
    import axismeld_isolate_loop_events as m91

    assert all(Path(m.__file__).resolve().parent == Path(directory) for m in (panel, m91))
    assert not bpy.app.timers.is_registered(panel.tick)
    ROOT, C = panel.ROOT, bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    # M91 normally populates these globals only when launched as the main script.
    m91.C, m91.bpy = C, bpy
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
