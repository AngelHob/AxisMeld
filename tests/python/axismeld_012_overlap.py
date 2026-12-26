# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#107 controls. Called from axismeld_012_cut_visible.py with AXISMELD_CUT_CASE=OVERLAP."""
import json
import math
from pathlib import Path
import sys


def inspect(folder):
    from PIL import Image
    rows = json.loads((folder / 'overlap.json').read_text('utf8'))
    evidence = {}
    for stage, row in rows.items():
        with Image.open(folder / (stage + '.png')) as image:
            rgb = image.convert('RGB')
        with Image.open(folder / (stage + '-clear.png')) as image:
            clear = image.convert('RGB')
        readings = evidence[stage] = {}
        for key, ((x, y), (u, v)) in row['edges'].items():
            length = math.hypot(u - x, v - y)
            dx, dy = (u - x) / length, (v - y) / length
            hits = []
            for i in range(int(length * .13), int(length * .87)):
                def difference(j):
                    pair = int(x + i*dx - dy*j), rgb.height-1-int(y + i*dy + dx*j)
                    return (sum(clear.getpixel(pair)) - sum(rgb.getpixel(pair))) / 3
                hits.append(max(map(difference, range(-2, 3))) >= 9)
            readings[key] = round(sum(hits) / len(hits), 3)
        print(stage, row['topology'], row['hidden'], row['picked'], readings)
    (folder / 'overlap-profiles.json').write_text(json.dumps(evidence, indent=2), 'utf8')
    assert set(rows) == {action + suffix for action in ('hide', 'inset', 'extrude')
                         for suffix in ('_both', '_solo')}
    missing = {'AB', 'BC', 'CD', 'BF', 'CG'}
    for stage, row in rows.items():
        values = evidence[stage]
        assert row['solo'] == stage.endswith('_solo') and row['source_visible'] != row['solo']
        assert len(values) == 14 and min(v for k, v in values.items() if k not in missing) > .5
        target = ['+++', '+-+']
        if stage.startswith('hide'):
            assert row['hidden'] == [2, 5, 4] and target not in row['picked']
            assert max(values[k] for k in missing) < .1
        else:
            assert row['hidden'] == [0, 0, 0] and row['picked'] == [target]
            if stage == 'inset_both':
                assert max(values[k] for k in missing) < .25
            else:
                assert min(values[k] for k in missing) > .5
        assert row['topology'] == ([20, 36, 18] if stage.startswith('extrude') else [12, 20, 10])
    print('OVERLAP_PROFILES_PASS', len(rows))


def sample(ctx, root, win, area, region, space, original, override, settle, capture, view, direction):
    import bpy
    import bmesh
    from mathutils import Vector
    from bpy_extras.view3d_utils import location_3d_to_region_2d

    def fingerprint():
        return (tuple(tuple(v.co) for v in original.data.vertices),
                tuple(tuple(f.vertices) for f in original.data.polygons), original.matrix_world.copy())

    untouched = fingerprint()
    clip = space.clip_start
    samples = {}
    with override():
        assert ctx.mode == 'OBJECT' and ctx.active_object == original
        assert ctx.selected_objects == [original]
        view(direction, clip)
    yield from settle()
    for key, value, ctrl in (('MOUSEMOVE', 'NOTHING', False), ('LEFT_CTRL', 'PRESS', True),
                             ('D', 'PRESS', True), ('D', 'RELEASE', True), ('LEFT_CTRL', 'RELEASE', False)):
        win.event_simulate(type=key, value=value, ctrl=ctrl, x=region.x+80, y=region.y+100)
    yield from settle(8)
    with override():
        obj = ctx.active_object
        assert obj and obj != original and obj.data != original.data
        assert obj.matrix_world == original.matrix_world and ctx.selected_objects == [obj]
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.mesh.select_mode(type='VERT')
        bm = bmesh.from_edit_mesh(obj.data)
        vertical = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 1.99]
        bmesh.ops.subdivide_edges(bm, edges=vertical, cuts=1, use_grid_fill=True)
        bm.normal_update()
        bmesh.update_edit_mesh(obj.data, destructive=True)
        bpy.ops.mesh.select_all(action='DESELECT')
        obj.data.use_mirror_x = True
        space.axismeld_xray_components = False

    def isolate(enable):
        assert (space.local_view is None) == enable
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        assert ctx.selected_objects == [obj]
        result = bpy.ops.view3d.localview('EXEC_DEFAULT', False, frame_selected=False, allow_empty=True)
        assert result == {'FINISHED'} and (space.local_view is not None) == enable
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        view(direction, clip)

    def project(co):
        p = location_3d_to_region_2d(region, space.region_3d, co)
        return region.x+p.x, region.y+p.y

    def label(vertex):
        return ''.join('0' if abs(x) < .1 else '+' if x > 0 else '-' for x in vertex.co)

    def shot(name, solo):
        with override():
            assert obj.visible_get(view_layer=ctx.view_layer, viewport=space)
            assert original.visible_get(view_layer=ctx.view_layer, viewport=space) == (not solo)
            bpy.ops.mesh.select_mode(type='EDGE')
            assert tuple(ctx.tool_settings.mesh_select_mode) == (False, True, False)
            bpy.ops.mesh.select_all(action='DESELECT')
            bm = bmesh.from_edit_mesh(obj.data)
            rear = next(e for e in bm.edges if {label(v) for v in e.verts} == {'-++', '-+0'})
            assert not rear.hide
            rear.select_set(True)
            bm.select_flush_mode()
            bmesh.update_edit_mesh(obj.data, destructive=False)
            area.tag_redraw()
        yield from settle()
        with override():
            bm = bmesh.from_edit_mesh(obj.data)
            domains = bm.verts, bm.edges, bm.faces
            topo = [len(g) for g in domains]
            hidden = [sum(v.hide for v in g) for g in domains]
            by_label = {label(v): v.co.copy() for v in bm.verts}
            points = dict(zip('ABCDEFGHIJ', [project(by_label[k]) for k in
                            '+++ +-+ --+ -++ ++0 +-0 --0 ++- +-- ---'.split()]))
            edges = {k: [points[c] for c in k] for k in 'AB BC CD DA AE BF CG EF FG EH FI GJ HI IJ'.split()}
            record = {'topology': topo, 'hidden': hidden, 'solo': solo, 'edges': edges,
                      'object': obj.name, 'original': original.name, 'source_visible': not solo,
                      'vertices': [tuple(v.co) for v in bm.verts],
                      'hidden_edges': [sorted(label(v) for v in e.verts) for e in bm.edges if e.hide],
                      'matrix': [list(r) for r in space.region_3d.perspective_matrix]}
            capture(name)
            space.overlay.show_overlays = False
            area.tag_redraw()
        yield from settle()
        with override():
            capture(name + '-clear')
            space.overlay.show_overlays = True
            area.tag_redraw()
        yield from settle()
        with override():
            bpy.ops.mesh.select_all(action='DESELECT')
            a, b = edges['AB']
            loc = round((a[0]+b[0])/2-region.x), round((a[1]+b[1])/2-region.y)
            status = bpy.ops.view3d.select(location=loc, deselect_all=True)
            bm = bmesh.from_edit_mesh(obj.data)
            record['picked'] = [sorted(label(v) for v in e.verts) for e in bm.edges if e.select]
            record['status'] = sorted(status)
            bpy.ops.mesh.select_all(action='DESELECT')
            samples[name] = record
            assert fingerprint() == untouched
            (root / 'overlap.json').write_text(json.dumps(samples, indent=2), 'utf8')
            print('OVERLAP', name, topo, hidden, record['picked'], flush=True)

    for action in ('hide', 'inset', 'extrude'):
        with override():
            assert ctx.edit_object == obj
            bpy.ops.mesh.select_mode(type='FACE' if action == 'extrude' else 'VERT')
            bpy.ops.mesh.select_all(action='DESELECT')
            bm = bmesh.from_edit_mesh(obj.data)
            assert (len(bm.verts), len(bm.edges), len(bm.faces)) == (12, 20, 10)
            if action == 'extrude':
                top = next(f for f in bm.faces if all(v.co.z > .99 for v in f.verts))
                top.select_set(True)
            else:
                for v in bm.verts:
                    if label(v) in {'+-+', '--+'}:
                        v.select_set(True)
                        if action == 'inset':
                            v.co *= .98
            bm.select_flush_mode()
            bm.normal_update()
            bmesh.update_edit_mesh(obj.data, destructive=False)
            if action == 'hide':
                assert bpy.ops.mesh.hide(unselected=False) == {'FINISHED'}
            if action == 'extrude':
                for _ in range(2):
                    assert bpy.ops.mesh.extrude_region() == {'FINISHED'}
        yield from shot(action+'_both', False)
        with override():
            isolate(True)
        yield from settle()
        yield from shot(action+'_solo', True)
        with override():
            isolate(False)
            if action == 'hide':
                assert bpy.ops.mesh.reveal(select=False) == {'FINISHED'}
            if action == 'inset':
                bm = bmesh.from_edit_mesh(obj.data)
                for v in bm.verts:
                    if label(v) in {'+-+', '--+'}:
                        v.co = Vector((1 if v.co.x > 0 else -1, -1, 1))
                bm.normal_update()
                bmesh.update_edit_mesh(obj.data, destructive=False)
        yield from settle()
    assert fingerprint() == untouched
    print('OVERLAP_VISIBLE_PASS', len(samples), flush=True)


if __name__ == '__main__':
    inspect(Path(sys.argv[1]).resolve(strict=True))
