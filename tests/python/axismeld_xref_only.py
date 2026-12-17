# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Run in a fresh isolated process with the --preview-only Max probe directory."""

from hashlib import sha256
import json
from math import dist
import os
from pathlib import Path
import sys
from unittest.mock import patch

import bpy

from axismeld.exchange import direct, native_scene


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def audit(ctx, wire, sample, source):
    ctx.view_layer.update()
    objects = list(ctx.scene.objects)
    assert len(objects) == 4 and len(wire['nodes']) == 4
    assert {o.name for o in objects} == {'Mount', 'Mount.001', 'Plate', 'Plate.001'}
    assert ctx.scene.frame_start == wire['start']
    ids = {}
    for obj in objects:
        tag = obj[direct.TAG]
        assert direct.is_source_tag(tag)
        row = json.loads(tag)
        assert Path(row['source']) == source and row['sha'] == digest(source)
        key = row['id']
        assert key.startswith('max-xref:') and key not in ids
        ids[key] = obj
    nodes = {n['id']: n for n in wire['nodes']}
    assert ids.keys() == nodes.keys()
    assert len({key.rsplit(':', 1)[0] for key in ids}) == 2
    meshes = [o for o in objects if o.type == 'MESH']
    assert len(meshes) == 2 and meshes[0].data != meshes[1].data
    assert len({o.data.materials[0] for o in meshes}) == 2
    records = []
    for row in sample:
        x = row['x'] * .01
        found = [o for o in meshes if abs(o.matrix_world.translation.x - x) < 1e-6]
        if row['hidden']:
            assert not found
            continue
        obj, = found
        parent = obj.parent
        assert parent and parent.type == 'EMPTY' and not parent.parent
        node = nodes[json.loads(obj[direct.TAG])['id']]
        assert ids[node['parent']] == parent and nodes[node['parent']]['name'] == 'Mount'
        assert node['name'] == 'Plate' and not node['samples']
        assert dist(parent.matrix_world.translation, (x, 0, -.04)) < 1e-6
        assert dist(obj.matrix_local.translation, (0, 0, .04)) < 1e-6
        data = obj.data
        assert len(data.vertices) == 8 and len(data.polygons) == 6 and len(data.loops) == 24
        for vertex, original in zip(data.vertices, row['points']):
            co = [v * .01 for v in original]
            assert dist(vertex.co, co) < 1e-6
            co[0] += x
            assert dist(obj.matrix_world @ vertex.co, co) < 1e-6
        layer, = data.uv_layers
        assert layer.name == 'UVMap1' and len(layer.uv) == 24
        assert len({tuple(x) for x in row['uv']}) == 24 and len(node['mesh']['normals']) == 24
        for poly, face in zip(data.polygons, row['faces']):
            assert list(poly.vertices) == face and poly.material_index == 0
            for k in poly.loop_indices:
                assert dist(row['uv'][k], layer.uv[k].vector) < 1e-6
                assert dist(node['mesh']['normals'][k], poly.normal) < 1e-6
                assert dist(data.corner_normals[k].vector, poly.normal) < .001
        material, = data.materials
        assert dist(material.diffuse_color, [v / 255 for v in row['color']] + [1]) < 1e-6
        records.append(dict(name=obj.name, parent=parent.name, x=x, material=material.name,
                            vertices=8, polygons=6, corners=24))
    return records


def test():
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    seed = Path(sys.argv[sys.argv.index('--') + 1]).resolve(strict=True)
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
    base = json.loads((seed / 'result.json').read_text('utf8'))
    assert base['passed'] and base['mode'] == 'preview-only' and not base['reopened']['nodes']
    assert len(base['samples']) == 3 and sum(row['hidden'] for row in base['samples']) == 1
    assert len(base['hashes']) == 4
    assert all(digest(seed / name) == value for name, value in base['hashes'].items())
    source = seed / 'only.max'
    real = direct._job
    wire = root / 'wire.json'
    report = root / 'source-report.json'
    assert not wire.exists() and not report.exists()
    replay = sys.argv[sys.argv.index('--') + 2:]
    assert not replay or len(replay) == 2 and replay[0] == '--replay-read'

    def job(mode, src, target, folder, payload):
        assert mode == 'READ' and src == source and not wire.exists()
        if replay:
            previous = Path(replay[1])
            payload.write_bytes((previous / wire.name).read_bytes())
            response = json.loads((previous / report.name).read_text('utf8'))
        else:
            response = real(mode, src, target, folder, payload)
        report.write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding='utf8')
        wire.write_bytes(payload.read_bytes())
        return response

    ctx = bpy.context
    ctx.preferences.use_preferences_save = False
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    with patch.object(direct, '_job', job):
        result = native_scene.load(ctx, source)
    data = json.loads(wire.read_text('utf8'))
    stamp = data['referenceStamp']
    assert stamp['count'] == stamp['loaded'] == 3 and stamp['verified'] is True
    host = json.loads(report.read_text('utf8'))
    assert host['ok'] and host['meshes'] == 2 and result['objects'] == host['objects'] == 4
    for word in ('hidden', 'static'):
        assert any('XRef Scene' in w and word in w for w in result['warnings'])
    assert not any('recalculated' in w or 'incomplete' in w for w in result['warnings'])
    rows = audit(ctx, data, base['samples'], source)
    blend = root / 'assembly.blend'
    assert not blend.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(blend), check_existing=False) == {'FINISHED'}
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    assert not ctx.scene.objects
    assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert rows == audit(ctx, data, base['samples'], source)
    assert all(digest(seed / name) == value for name, value in base['hashes'].items())
    evidence = dict(passed=True, diagnostic=bool(replay), rows=rows, hashes=base['hashes'],
                    blend=digest(blend), wire=digest(wire), stamp=stamp, warnings=result['warnings'])
    (root / 'verified.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf8')
    print('XREF_PREVIEW_OK', 'diagnostic' if replay else 'live', rows)


if __name__ == '__main__':
    test()
