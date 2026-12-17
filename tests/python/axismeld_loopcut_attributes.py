# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""M104: loop cut seam interpolation, face attributes and edit-mode history in a private window."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
CASES = ('isolated', 'ordinary')
STAGES = ('before', 'cut', 'undo', 'redo', 'slide')
SECTION = ((0, 3), (2, 2), (3, 0), (2, -2), (0, -3), (-2, -2), (-3, 0), (-2, 2))
GAP = 4
MASK = tuple(i for i in range(8) if i != GAP)
UVS = ('Atlas', 'Detail')
PALETTE = ((.95, .12, .04), (.08, .68, .18), (.15, .15, .95))


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('both', *CASES), default='both')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Private Windows desktop and assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    root, exe = args.output.resolve(), args.blender.resolve(strict=True)
    helper = (fixtures/'axismeld_panel_isolate_window.py').resolve(strict=True)
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root/'events.log'
    result = dict(passed=False, case=args.case, binary=digest(exe), script=digest(SCRIPT), helper=digest(helper))
    try:
        env = isolated_environment(root)
        env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
        command = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
                   '--python', str(SCRIPT), '--', str(helper), args.case, 'filtered']
        result.update(run_private(command, env, log, timeout=160))
        raw = log.read_bytes()
        sys.stdout.buffer.write(raw[-2500:])
        states = root/'states.jsonl'
        rows = [json.loads(s) for s in states.read_text('utf8').splitlines()] if states.exists() else []
        wanted = [c+'-'+s for c in CASES if args.case in ('both', c) for s in STAGES]
        result.update(stages=[r['name'] for r in rows],
                      errors={r['name']: r['errors'] for r in rows if r['errors']})
        result['passed'] = bool(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                                and result['stages'] == wanted and not result['errors']
                                and all((root/(stage+'.png')).stat().st_size > 0 for stage in wanted)
                                and b'M104_COMPLETE' in raw and raw.rstrip().endswith(b'Blender quit')
                                and not any(s in raw for s in
                                            (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed:')))
    except Exception:
        result['exception'] = traceback.format_exc()
        raise
    finally:
        (root/'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def key(co):
    x, y, z = (round(v, 5) for v in co)
    return SECTION.index((x, z)), (-1 if y == -2 else 1 if y == 2 else 0)


def pair(u, v):
    return tuple(sorted((u, v)))


def ring(items):
    return min(tuple(items[i:]+items[:i]) for i in range(len(items)))


def slot(face):
    return 2 if face == GAP else face % 2


def fields(face, vertex):
    # Deliberately different UV islands on the two sides of every seam, with skew in Detail.
    column, level = vertex
    side = (column - face) % 8
    assert side in (0, 1)
    t = (level+1)/2
    return ((face + .125 + side*.625, .125 + t*.75),
            (side*.5 + t*.125, 8 - face + t*.5 + side*.25))


def boundary(u, v):
    (i, a), (j, b) = pair(u, v)
    if i == j:
        return (700+i, i in (4, 5), i != 4, (i+1)/16)
    assert a == b and a != 0
    base = 900 if a > 0 else 800
    return (base + (7 if (i, j) == (0, 7) else i), False, True, 0.0)


def expected(isolated, cut):
    faces, retained, links, selected = [], {}, {}, []
    for i in range(8):
        j = (i+1) % 8
        a, b, c, d = (i, -1), (j, -1), (j, 1), (i, 1)
        m, n = (i, 0), (j, 0)
        if not cut:
            patches = [[a, b, c, d]]
        elif isolated and i == GAP:
            patches = [[a, b, n, c, d, m]]
        else:
            patches = [[a, b, n, m], [m, n, c, d]]
            selected.append(pair(m, n))
        for patch in patches:
            corners = [(v, *fields(i, v)) for v in patch]
            faces.append((100+i, slot(i), bool(i % 2), ring(corners)))
            for u, v in zip(patch, patch[1:]+patch[:1]):
                edge = pair(u, v)
                links.setdefault(edge, []).append(100+i)
                if u[1] or v[1]:
                    retained[edge] = boundary(u, v)
    return dict(faces=sorted(faces), retained=sorted(retained.items()), selected=sorted(selected),
                links=sorted((e, tuple(sorted(tags))) for e, tags in links.items()),
                vertices=sorted({p for e in links for p in e}))


def setup(isolated):
    if C.space_data.local_view:
        assert bpy.ops.view3d.localview('EXEC_DEFAULT', False, frame_selected=False,
                                        allow_empty=False) == {'FINISHED'}
    if C.mode == 'EDIT_MESH':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    data = bpy.data.meshes.new('Rim')
    points = [(x, y, z) for y in (-2, 2) for x, z in SECTION]
    polygons = [(i, (i+1) % 8, (i+1) % 8 + 8, i+8) for i in range(8)]
    data.from_pydata(points, [], polygons)
    data.update()
    for i, rgb in enumerate(PALETTE):
        material = bpy.data.materials.new(('Isolated' if isolated else 'Ordinary') + str(i))
        material.diffuse_color = (*rgb, 1.)
        data.materials.append(material)
    for name in UVS:
        data.uv_layers.new(name=name, do_init=False)
    data.attributes.new('ArtistFace', 'INT', 'FACE')
    data.attributes.new('ArtistEdge', 'INT', 'EDGE')
    data.attributes.new('crease_edge', 'FLOAT', 'EDGE')
    obj = bpy.data.objects.new('Rim', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    C.view_layer.objects.active = obj
    obj.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (False, True, False)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(data)
    face_id = bm.faces.layers.int['ArtistFace']
    edge_id = bm.edges.layers.int['ArtistEdge']
    crease = bm.edges.layers.float['crease_edge']
    layers = [bm.loops.layers.uv[name] for name in UVS]
    for i, face in enumerate(bm.faces):
        face[face_id], face.material_index, face.smooth = 100+i, slot(i), bool(i % 2)
        for loop in face.loops:
            for layer, uv in zip(layers, fields(i, key(loop.vert.co)), strict=True):
                loop[layer].uv = uv
    for edge in bm.edges:
        edge[edge_id], edge.seam, edge.smooth, edge[crease] = boundary(*(key(v.co) for v in edge.verts))
    bmesh.update_edit_mesh(data, loop_triangles=True, destructive=False)


def snapshot():
    assert C.mode == 'EDIT_MESH' and C.edit_object == C.active_object
    data = C.edit_object.data
    bm = bmesh.from_edit_mesh(data)
    face_id = bm.faces.layers.int['ArtistFace']
    edge_id = bm.edges.layers.int['ArtistEdge']
    crease = bm.edges.layers.float['crease_edge']
    layers = [bm.loops.layers.uv[name] for name in UVS]
    keys = {v: key(v.co) for v in bm.verts}
    coords = sorted((k, tuple(round(x, 5) for x in v.co)) for v, k in keys.items())
    faces, retained, links, selected, inner = [], [], [], [], []
    for f in bm.faces:
        corners = [(keys[l.vert], *(tuple(round(x, 6) for x in l[layer].uv) for layer in layers))
                   for l in f.loops]
        faces.append((f[face_id], f.material_index, f.smooth, ring(corners)))
    for e in bm.edges:
        p = pair(*(keys[v] for v in e.verts))
        attrs = (e[edge_id], e.seam, e.smooth, round(e[crease], 6))
        (retained if p[0][1] or p[1][1] else inner).append((p, attrs))
        links.append((p, tuple(sorted(f[face_id] for f in e.link_faces))))
        if e.select:
            selected.append(p)
    return dict(faces=sorted(faces), retained=sorted(retained), inner=sorted(inner), coords=coords,
                selected=sorted(selected), links=sorted(links), vertices=sorted(keys.values()),
                selected_points=sorted(keys[v] for v in bm.verts if v.select),
                selected_faces=sorted(f[face_id] for f in bm.faces if f.select),
                hidden=any(e.hide for seq in (bm.verts, bm.edges, bm.faces) for e in seq),
                materials=[m.name for m in data.materials], mode=tuple(C.tool_settings.mesh_select_mode))


def compare(state, isolated, step, snapshots):
    cut = step not in ('before', 'undo')
    wanted = expected(isolated, cut)
    errors = [name for name, value in wanted.items() if state[name] != value]
    if state['hidden'] or state['mode'] != (False, True, False):
        errors.append('hidden-or-mode')
    if state['selected_faces'] or state['selected_points'] != sorted({p for e in wanted['selected'] for p in e}):
        errors.append('selection')
    if step != 'before' and state['materials'] != snapshots['before']['materials']:
        errors.append('material-slots')
    if step in ('undo', 'redo', 'slide'):
        ref = snapshots['before' if step == 'undo' else 'cut']
        for k, value in ref.items():
            if step == 'slide' and k == 'coords':
                continue
            if state[k] != value:
                errors.append(step+'-'+k)
    offsets = [p[1] for k, p in state['coords'] if k[1] == 0]
    if step == 'slide':
        if not offsets or max(offsets)-min(offsets) > .0001 or abs(abs(offsets[0])-.5) > .0001:
            errors.append('slide-displacement')
    elif any(abs(d) > .0001 for d in offsets):
        errors.append('midpoint')
    return errors


def suite():
    yield from panel.settle(14)
    win, = C.window_manager.windows
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    C.preferences.edit.use_global_undo = True
    yield from panel.settle()
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    yield from panel.split(win)
    left, right = areas = panel.views(win)

    def context(area=left):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    def scopes():
        result = []
        for area in areas:
            with context(area):
                v = C.space_data
                result.append((bool(v.local_view), v.axismeld_isolate_session,
                               tuple(v.axismeld_isolate_faces() or ())))
        return result

    for case in CASES if CASE == 'both' else (CASE,):
        isolated = case == 'isolated'
        with context():
            setup(isolated)
        for area in areas:
            with context(area):
                panel.configure(area)
                C.space_data.shading.color_type = 'MATERIAL'
        yield from panel.settle(12)
        with context():
            if isolated:
                assert C.space_data.axismeld_restore_faces(MASK)
            bm = bmesh.from_edit_mesh(C.edit_object.data)
            index, = [i for i, e in enumerate(bm.edges)
                      if {key(v.co) for v in e.verts} == {(0, -1), (0, 1)}]
            del bm
        yield from panel.settle(12)
        for area in areas:
            r = panel.region(area)
            span = panel.project(area, (3.5, 0))[0] - panel.project(area, (-3.5, 0))[0]
            area.spaces.active.region_3d.view_distance *= span / min(.81 * r.width, 1.45 * r.height)
            area.tag_redraw()
        yield from panel.settle(12)
        initial = scopes()
        plain = (False, 0, ())
        assert initial[1] == plain and bool(initial[0][1]) == isolated
        assert initial[0] == ((True, initial[0][1], MASK) if isolated else plain)
        snapshots = {}
        for step in STAGES:
            name = case+'-'+step
            print('M104_START', name, flush=True)
            with context():
                if step == 'before':
                    result = bpy.ops.ed.undo_push(message='Before M104 '+case)
                elif step == 'cut':
                    result = bpy.ops.mesh.loopcut('EXEC_DEFAULT', True, object_index=0,
                                                  edge_index=index, number_cuts=1, smoothness=0.)
                elif step == 'undo':
                    result = bpy.ops.ed.undo()
                elif step == 'redo':
                    result = bpy.ops.ed.redo()
                else:
                    result = bpy.ops.transform.edge_slide('EXEC_DEFAULT', True, value=.25,
                                                          use_even=False, use_clamp=True, correct_uv=False)
            yield from panel.settle(12)
            current = scopes()
            with context():
                state = snapshot()
                assert bpy.ops.screen.screenshot(filepath=str(ROOT/(name+'.png'))) == {'FINISHED'}
            errors = compare(state, isolated, step, snapshots)
            if result != {'FINISHED'} or win.modal_operators:
                errors.append('operator')
            if current[1] != plain or (not isolated and current[0] != plain):
                errors.append('unexpected-scope')
            if step == 'before' and current != initial:
                errors.append('initial-scope')
            if step in ('cut', 'redo', 'slide') and current[0][2]:
                errors.append('stale-scope')
            entry = dict(name=name, status=sorted(result), state=state, session=current,
                         seed=index, errors=errors)
            with (ROOT/'states.jsonl').open('a', encoding='utf8') as out:
                print(json.dumps(entry), file=out)
            print('M104_END', name, sorted(result), errors, flush=True)
            snapshots[step] = state
            if result != {'FINISHED'} or win.modal_operators:
                break


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('M104_COMPLETE', CASE, flush=True)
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

    helper, CASE, flag = sys.argv[-3:]
    assert flag == 'filtered' and CASE in ('both', *CASES)
    sys.path.insert(0, str(Path(helper).parent))
    import axismeld_panel_isolate_window as panel

    assert Path(panel.__file__).resolve() == Path(helper) and not bpy.app.timers.is_registered(panel.tick)
    C, ROOT = bpy.context, panel.ROOT
    assert not C.preferences.filepaths.use_scripts_auto_execute
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.)
