# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated factory background process. Optional --native ma or mb also writes a fresh file."""
import argparse
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

import bpy
from axismeld.exchange import direct, native_scene, set_members


def prepare(context):
    scene = bpy.data.scenes.new('Scope')
    context.window.scene = scene
    excluded = bpy.data.collections.new('PrivateCollection')
    scene.collection.children.link(excluded)
    mapping = {}
    for uid, name, collection in [('a', 'PrivateMesh', excluded), ('b', 'PublicMesh', scene.collection)]:
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        mesh.update()
        mapping[uid] = bpy.data.objects.new(name, mesh)
        collection.objects.link(mapping[uid])
    context.view_layer.update()

    def group(name, owner, domain, items):
        return dict(id=name, name=name, members=[dict(id=owner, domain=domain, items=items)])

    data = dict(nodes=[dict(id=uid, mesh=dict(vertices=[0]*3, faces=[[0, 1, 2]])) for uid in mapping],
                quickSetsVersion=1, quickSets=[
                    group('PrivatePoint', 'a', 'POINT', [1]), group('PrivateEdge', 'a', 'EDGE', [[0, 1]]),
                    group('PrivateFace', 'a', 'FACE', [0]), group('PrivateObject', 'a', 'OBJECT', []),
                    group('PublicPoint', 'b', 'POINT', [2])],
                faceBookmarksVersion=1, faceBookmarks=[
                    group('PrivateBookmark', 'a', 'FACE', [0]), group('PublicBookmark', 'b', 'FACE', [0])])
    rows, errors = set_members.install(context, data, mapping)
    assert not errors and len(rows) == 7, errors
    mapping['b'].select_set(True)
    return context.view_layer.layer_collection.children[excluded.name], mapping


def check_visible(plan):
    node, = plan['nodes']
    assert node['name'] == 'PublicMesh' and len(node['mesh']['faces']) == 1
    for field, label, domain, items in [('quickSets', 'PublicPoint', 'POINT', [2]),
                                        ('faceBookmarks', 'PublicBookmark', 'FACE', [0])]:
        row, = plan[field]
        assert row['name'] == label and row['members'] == [dict(id=node['id'], domain=domain, items=items)]
    assert 'Private' not in json.dumps(plan)


def run(native):
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    context = bpy.context
    assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
    assert not context.preferences.filepaths.use_scripts_auto_execute and not bpy.data.filepath
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    for folder in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(folder).resolve().is_relative_to(root)
    assert Path(set_members.__file__).resolve().is_relative_to(Path(bpy.app.binary_path).resolve().parent)
    target = root / ('scope.' + (native or 'ma'))
    assert not target.exists()
    layer, mapping = prepare(context)

    def preview(selected):
        with patch.object(direct, 'write', return_value={}) as write:
            native_scene.save(context, target, selected, False)
        write.assert_called_once()
        destination, plan = write.call_args.args
        assert destination == target and not write.call_args.kwargs
        direct.validate(plan)
        return plan

    full = preview(False)
    assert len(full['quickSets']) == 5 and len(full['faceBookmarks']) == 2 and not full['warnings']
    layer.exclude = True
    context.view_layer.update()
    assert set(context.scene.objects) == set(mapping.values()) and list(context.view_layer.objects) == [mapping['b']]
    selected = preview(True)
    check_visible(selected)
    assert not selected['warnings']
    plan = preview(False)
    with (root / 'plan.json').open('x', encoding='utf8') as stream:
        json.dump(plan, stream, ensure_ascii=False, indent=2)
    check_visible(plan)
    warnings = plan['warnings']
    assert len(warnings) == 3 and all('OUT_OF_SCOPE' in line for line in warnings), warnings
    assert sum('×3' in line for line in warnings) == 1
    for obj in mapping.values():
        for field in ('axismeld_face_bookmarks', 'axismeld_component_sets'):
            for token, *_ in json.loads(getattr(obj, field).split(':', 1)[1]):
                assert token not in str(warnings)
    assert not target.exists()
    if native:
        report = native_scene.save(context, target, False, False)
        assert target.stat().st_size and report['quick_sets'] == report['face_bookmarks'] == 1
        assert all(line in report['warnings'] for line in warnings)
        with (root / 'report.json').open('x', encoding='utf8') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2, default=str)
    print('EXCLUDED_SETS_OK', native or 'plan', warnings, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--native', choices=('ma', 'mb'))
    run(parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []).native)
