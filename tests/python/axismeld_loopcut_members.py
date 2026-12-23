# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""M109: persistent quick sets and face bookmarks over a scoped loop cut and file reload."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
DOMAINS = ('POINT', 'EDGE', 'FACE')
SPECS = {prefix + label: ('FACE', ids) for prefix in ('Q ', 'B ')
         for label, ids in (('Gap', (4,)), ('Neighbor', (3,)), ('Both', (3, 4)))}
SPECS['Q Border'] = ('EDGE', (4,))


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Private Windows desktop and assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    from axismeld_loopcut_attributes import digest

    root, exe = args.output.resolve(), args.blender.resolve(strict=True)
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    result = dict(passed=False, binary=digest(exe), script=digest(SCRIPT), runs={})
    blend = root/'source.blend'
    try:
        for stage in ('save', 'reopen'):
            work = root/stage
            work.mkdir()
            env = isolated_environment(work)
            env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
            log = work/'events.log'
            command = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec',
                       '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
                       '--python', str(SCRIPT), '--', str(fixtures), stage, 'filtered']
            run = result['runs'][stage] = run_private(command, env, log, timeout=180)
            raw = log.read_bytes()
            sys.stdout.buffer.write(raw[-1400:])
            states = work/'states.jsonl'
            rows = [json.loads(s) for s in states.read_text('utf8').splitlines()] if states.exists() else []
            run['errors'] = {r['name']: r['errors'] for r in rows if r['errors']}
            run['steps'] = [r['name'] for r in rows]
            run['clean_exit'] = (run['returncode'] == run['foreground'] == 0 and run['samples'] > 0
                                 and ('M109_COMPLETE '+stage).encode() in raw
                                 and raw.rstrip().endswith(b'Blender quit')
                                 and not any(s in raw for s in
                                             (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed:')))
            wanted = (['initial', 'cut'] if stage == 'save' else ['loaded']) + list(SPECS) + ['final']
            run['passed'] = (run['clean_exit'] and not run['errors'] and run['steps'] == wanted
                             and all((work/(s+'.png')).stat().st_size > 0 for s in wanted[:-1]))
            if not run['clean_exit'] or not blend.is_file():
                break
            run['blend'] = digest(blend)
        runs = result['runs']
        result['passed'] = (len(runs) == 2 and all(r['passed'] for r in runs.values())
                            and runs['save']['blend'] == runs['reopen']['blend'])
    except Exception:
        result['exception'] = traceback.format_exc()
        raise
    finally:
        (root/'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def expected(cut):
    reference = m104.expected(True, cut)
    rings = [(tag-100, m104.ring([v for v, *_ in corners])) for tag, _, _, corners in reference['faces']]
    edges = [edge for edge, _ in reference['links']]
    targets = {}
    for name, (domain, ids) in SPECS.items():
        if domain == 'FACE':
            targets[name] = sorted(r for i, r in rings if i in ids)
        else:
            targets[name] = sorted(e for e in edges if e[0][0] == e[1][0] == 4)
    return dict(POINT=reference['vertices'], EDGE=edges, FACE=sorted(r for _, r in rings)), targets


def closure(domain, shapes):
    faces = shapes if domain == 'FACE' else []
    edges = sorted({m104.pair(a, b) for r in faces for a, b in zip(r, r[1:]+r[:1])}) if faces else shapes
    return dict(POINT=sorted({v for e in edges for v in e}), EDGE=edges, FACE=faces,
                mode=tuple(d == domain for d in DOMAINS))


def key(v):
    assert round(v.co.y, 5) in (-2, 0, 2)
    return m104.key(v.co)


def shape(e):
    if isinstance(e, bmesh.types.BMVert):
        return key(e)
    points = [key(v) for v in e.verts]
    return m104.pair(*points) if len(points) == 2 else m104.ring(points)


def elements():
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    return dict(POINT=bm.verts, EDGE=bm.edges, FACE=bm.faces)


def selection():
    return dict({d: sorted(shape(e) for e in seq if e.select) for d, seq in elements().items()},
                mode=tuple(C.tool_settings.mesh_select_mode))


def seed(domain, shapes):
    C.tool_settings.mesh_select_mode = tuple(d == domain for d in DOMAINS)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    data = C.edit_object.data
    bm = bmesh.from_edit_mesh(data)
    bm.select_history.clear()
    bm.faces.active = None
    for e in elements()[domain]:
        if shape(e) in shapes:
            e.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)
    assert selection() == closure(domain, shapes)


def module(name):
    return groups if name.startswith('Q ') else fb


def catalog():
    return {m.DIRECTORY: getattr(C.edit_object, m.DIRECTORY) for m in (groups, fb)}


def create():
    _, targets = expected(False)
    tokens = {}
    for name, (domain, ids) in SPECS.items():
        if module(name) is groups:
            seed(domain, targets[name])
            assert bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', True, action='CREATE',
                                                  name=name, source=menubar_runtime.source_token(C)) == {'FINISHED'}
        else:
            fb.edit(C, 'CREATE', name=name, visible_faces=ids)
        tokens[name], = [t for t, label, d in module(name).rows(C) if label == name and d == domain]
    assert len(set(tokens.values())) == len(tokens)
    return dict(tokens=tokens, catalog=catalog())


def resolve(domain, indices):
    seq = list(elements()[domain])
    assert all(0 <= i < len(seq) for i in indices), indices
    return sorted(shape(seq[i]) for i in indices)


def read_member(row, name, token, wanted):
    domain = SPECS[name][0]
    info = row.setdefault('members', {}).setdefault(name, dict(expected=wanted))
    try:
        records = module(name).members(C, token)
        assert set(records) == {C.edit_object} and set(records[C.edit_object]) == {domain}
        info['indices'] = tuple(records[C.edit_object][domain])
        info['actual'] = resolve(domain, info['indices'])
        if info['actual'] != wanted:
            row['errors'].append(name+' wrong members')
    except Exception:
        info['exception'] = traceback.format_exc()
        row['errors'].append(name+' unresolved')


def record(row, proof, cut=True):
    topology, _ = expected(cut)
    row['geometry'] = {d: sorted(shape(e) for e in seq) for d, seq in elements().items()}
    if topology != row['geometry'] or any(e.hide for seq in elements().values() for e in seq):
        row['errors'].append('mesh changed or hidden')
    if catalog() != proof['catalog']:
        row['errors'].append('directory changed')
        row['catalog'] = catalog()
    if row['name'] != 'final':
        assert bpy.ops.screen.screenshot(filepath=str(ROOT/(row['name']+'.png'))) == {'FINISHED'}
    with (ROOT/'states.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(row), file=out)
    print('M109', row['name'], row['errors'], flush=True)


def leave():
    if C.space_data.local_view:
        assert bpy.ops.view3d.localview('EXEC_DEFAULT', False, frame_selected=False,
                                        allow_empty=False) == {'FINISHED'}


def scope():
    v = C.space_data
    return dict(local=bool(v.local_view), session=v.axismeld_isolate_session,
                indices=tuple(v.axismeld_isolate_faces() or ()), checks=sorted(face_isolation.checks(C)))


def suite():
    yield from panel.settle(14)
    win, = C.window_manager.windows
    assert C.mode == 'OBJECT' and fb.available()
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    C.preferences.edit.use_global_undo = True
    yield from panel.settle()
    yield from panel.split(win)
    left, right = areas = panel.views(win)

    def context(area=left):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    def inspect(row):
        with context(right):
            row['right'] = scope()
            if row['right'] != dict(local=False, session=0, indices=(), checks=[]):
                row['errors'].append('right view changed')
        with context():
            row['left'] = scope()
            if win.modal_operators:
                row['errors'].append('modal operator')

    with context():
        if STAGE == 'save':
            assert set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'} and not BLEND.exists()
            m104.setup(True)
        else:
            assert set(C.scene.objects.keys()) == {'Rim'} and C.active_object.name == 'Rim'
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert tuple(C.objects_in_mode) == (C.edit_object,)
    for area in areas:
        with context(area):
            panel.configure(area)
            C.space_data.shading.color_type = 'MATERIAL'
    yield from panel.settle(12)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.5, 0))[0] - panel.project(area, (-3.5, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.81 * r.width, 1.45 * r.height)
        area.tag_redraw()
    yield from panel.settle()
    path = ROOT.parent/'proof.json'
    if STAGE == 'save':
        with context():
            proof = create()
            path.write_text(json.dumps(proof, indent=2), encoding='utf8')
            seed('EDGE', [])
            assert C.space_data.axismeld_restore_faces(m104.MASK)
            index, = [i for i, e in enumerate(elements()['EDGE']) if shape(e) == ((0, -1), (0, 1))]
        yield from panel.settle(12)
        row = dict(name='initial', errors=[], seed=index)
        inspect(row)
        with context():
            _, before = expected(False)
            for name, token in proof['tokens'].items():
                read_member(row, name, token, before[name])
            record(row, proof, False)
            assert row['left']['indices'] == m104.MASK and row['left']['local'] and row['left']['session']
            status = bpy.ops.mesh.loopcut('EXEC_DEFAULT', True, object_index=0, edge_index=index,
                                          number_cuts=1, smoothness=0.)
        yield from panel.settle(12)
        row = dict(name='cut', status=sorted(status), errors=[])
        if status != {'FINISHED'}:
            row['errors'].append('loopcut failed')
    else:
        proof = json.loads(path.read_text('utf8'))
        row = dict(name='loaded', errors=[])
    inspect(row)
    with context():
        if row['left']['indices'] or row['left']['checks']:
            row['errors'].append('stale temporary scope')
        _, targets = expected(True)
        for name, token in proof['tokens'].items():
            read_member(row, name, token, targets[name])
        record(row, proof)

    for name, (domain, _) in SPECS.items():
        with context():
            leave()
        yield from panel.settle()
        token, wanted = proof['tokens'][name], targets[name]
        row = dict(name=name, errors=[], token=token)
        with context():
            # Deliberately seed an unrelated selection to expose ignored or additive recall.
            other = sorted(r for r in expected(True)[0]['FACE'] if {p[0] for p in r} == {0, 1})
            seed('FACE', other)
            row['before'] = selection()
            read_member(row, name, token, wanted)
            try:
                if (token, name, domain) not in module(name).rows(C):
                    row['errors'].append('menu row missing')
            except Exception:
                row['menu_exception'] = traceback.format_exc()
                row['errors'].append('menu exception')
            try:
                if module(name) is groups:
                    status = bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', True, action='SELECT',
                                                            token=token, source=menubar_runtime.source_token(C))
                else:
                    status = bpy.ops.view3d.axismeld_isolation_recall('EXEC_DEFAULT', kind='FACE_BOOKMARK',
                                                               token=token, toggle=False)
                row['status'] = sorted(status)
            except Exception:
                row['exception'] = traceback.format_exc()
                row['status'] = ['EXCEPTION']
        yield from panel.settle(12)
        inspect(row)
        with context():
            active = row['left']
            row['after'] = selection()
            if row['status'] != ['FINISHED']:
                row['errors'].append('recall rejected')
                if row['after'] != row['before'] or active['local'] or active['indices'] or active['checks']:
                    row['errors'].append('changed despite rejection')
            elif module(name) is groups:
                if row['after'] != closure(domain, wanted):
                    row['errors'].append('wrong selection')
                if active['local'] or active['indices'] or active['checks']:
                    row['errors'].append('unexpected scope')
            else:
                if row['before'] != row['after']:
                    row['errors'].append('bookmark changed selection')
                if not active['local'] or not active['session'] or active['checks'] != [token]:
                    row['errors'].append('bookmark state')
                try:
                    row['shown'] = resolve('FACE', active['indices'])
                    if row['shown'] != wanted:
                        row['errors'].append('wrong shown faces')
                except Exception:
                    row['errors'].append('invalid scope indices')
            record(row, proof)
    with context():
        leave()
    yield from panel.settle()
    row = dict(name='final', errors=[])
    inspect(row)
    with context():
        if row['left']['local'] or row['left']['indices'] or row['left']['checks']:
            row['errors'].append('scope remained')
        record(row, proof)
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        if STAGE == 'save':
            assert bpy.ops.wm.save_as_mainfile(filepath=str(BLEND)) == {'FINISHED'}
    yield from panel.settle()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('M109_COMPLETE', STAGE, flush=True)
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

    fixtures, STAGE, flag = sys.argv[-3:]
    assert flag == 'filtered' and STAGE in ('save', 'reopen')
    sys.path.insert(0, fixtures)
    import axismeld_panel_isolate_window as panel
    import axismeld_loopcut_attributes as m104
    from axismeld import component_sets as groups, face_bookmarks as fb, face_isolation, menubar_runtime

    C, ROOT = bpy.context, panel.ROOT
    assert not bpy.app.timers.is_registered(panel.tick) and STAGE == ROOT.name
    assert not C.preferences.filepaths.use_scripts_auto_execute
    m104.C, m104.bpy, m104.bmesh = C, bpy, bmesh
    BLEND = ROOT.parent/'source.blend'
    if STAGE == 'reopen':
        assert bpy.ops.wm.open_mainfile(filepath=str(BLEND), load_ui=False, use_scripts=False) == {'FINISHED'}
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.)
