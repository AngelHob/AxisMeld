# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise face-bookmark transfer after object duplication or separation without a DCC."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--fixtures', type=Path, default=HERE)
args = parser.parse_args()
tests = args.fixtures.resolve(strict=True)
sys.path[:0] = [str(tests), str(tests.parents[1] / 'scripts/modules')]
import axismeld_face_bookmark_members_test as fx
from axismeld import component_partition as part, duplicate_identity, face_bookmarks as fb, set_origins
from axismeld.exchange import direct, set_bindings, set_members


class Object(fx.Object):
    axismeld_quick_manifest = ''
    constraints = ()
    animation_data = rigid_body = parent = None

    def __init__(self, name):
        super().__init__(name)
        self.props = {}

    def get(self, key):
        return self.props.get(key)

    def __delitem__(self, key):
        del self.props[key]


class TwoTriangles(fx.BMesh):
    def from_mesh(self, mesh):
        if len(mesh.polygons) == 1:
            return super().from_mesh(mesh)
        self.verts, self.edges, self.faces, self.loops = (fx.triangle.Elements() for _ in range(4))
        for _ in range(2):
            fx.triangle.Rebuild.triangle(NS(bm=self))
        for name, attr in mesh.attributes.items():
            seq = {'POINT': self.verts, 'FACE': self.faces, 'EDGE': self.edges}[attr.domain]
            vector = attr.kind == 'FLOAT_VECTOR'
            layer = (seq.layers.float_vector if vector else seq.layers.int).new(name)
            for i, elem in enumerate(seq):
                elem[layer] = tuple(attr.values[3*i:3*i+3]) if vector else attr.values[i]


def capture(ctx, objects, ids, **kwargs):
    nodes = []
    for obj in objects:
        count = len(obj.data.polygons)
        verts = [[i*3+x, y, 0] for i in range(count) for x, y in ((0, 0), (1, 0), (0, 1))]
        faces = [list(range(i, i+3)) for i in range(0, len(verts), 3)]
        nodes.append(dict(id=ids[obj], name=obj.name, type='MESH', parent=None,
                          mesh=dict(vertices=verts, faces=faces), matrix=[float(i % 5 == 0) for i in range(16)]))
    return dict(nodes=nodes, version=1, materials={}, fps=24, start=1, end=10)


class StopWorker(Exception):
    """direct.write finished API-level checks. No files, temporary directory or native host."""


class Transfer(unittest.TestCase):
    def setUp(self):
        self.a, self.b = Object('A'), Object('B')
        self.b.data.vertices, self.b.data.polygons = range(6), range(2)
        self.b.data.edges = [NS(vertices=(3*i+x, 3*i+y)) for i in range(2)
                             for x, y in ((0, 1), (1, 2), (2, 0))]
        self.b.data.attributes['user'].values = [17, 19]
        self.objs = fx.Objects([self.a, self.b])
        scene = fx.Item('Scene')
        scene.objects, scene.render = self.objs, NS(fps=24, fps_base=1)
        self.ctx = NS(scene=scene, view_layer=NS(objects=self.objs))
        self.data = NS(objects=self.objs, scenes=[scene])
        bpy = NS(context=self.ctx, data=self.data, app=NS(axismeld_face_bookmarks=True))
        self.enterContext(patch.dict(sys.modules, bpy=bpy, bmesh=NS(new=TwoTriangles)))
        import axismeld.exchange as exchange
        self.enterContext(patch.object(exchange, 'blender_scene', NS(capture=capture), create=True))
        from axismeld.exchange import native_scene
        self.native = native_scene
        self.addCleanup(set_members.objects.clear_session)
        self.worker = self.enterContext(patch.object(direct, '_work', side_effect=StopWorker))
        self.publish = self.enterContext(patch.object(direct, 'publish'))
        self.write = self.enterContext(patch.object(direct, 'write', wraps=direct.write))

    def seed(self, ext, *, both=False):
        self.source = HERE / ('memory' + ext)
        self.dest = HERE / ('candidate' + ext)
        self.enterContext(patch.object(direct, 'source_file', side_effect=self.check_source))
        self.enterContext(patch.object(direct.os.path, 'lexists', side_effect=lambda path: path == self.source))
        data = capture(self.ctx, self.objs, {self.a: 'a', self.b: 'b'})
        group = fx.face('face-source', 'Panel', 'a', 'b')
        if both:
            group['members'][1]['items'] = [0, 1]
        self.group = dict(group, sourceName='Panel', sourceHash=direct.fingerprint(group['members']))
        data.update(quickSetsVersion=1, quickSets=[], isolateSetsVersion=1, isolateSets=[],
                    faceBookmarksVersion=1, faceBookmarks=[self.group])
        direct.validate(data)
        common = dict(version=1, source=str(self.source), sha='e'*64, batch='1'*32,
                      frames=[1, 10], fps=24, members=direct.mesh_members(['a', 'b'], []))
        self.assertEqual(set_bindings.install(self.ctx, data, dict(a=self.a, b=self.b), common), (0, 0, []))
        for node, obj in zip(data['nodes'], self.objs, strict=True):
            receipt = dict(common, id=node['id'], fields=direct.fields(node, {}))
            obj.props[direct.TAG] = json.dumps(receipt)
            self.assertEqual(direct.source_tag(obj.get(direct.TAG)), receipt)
        self.initial = [deepcopy(o.props) for o in self.objs]

    def check_source(self, path, expected):
        self.assertEqual((path, expected), (self.source, 'e'*64))
        return path

    def save(self, selected=None, *, new=False):
        self.ctx.selected_objects = selected
        self.worker.reset_mock()
        self.write.reset_mock()
        self.publish.reset_mock()
        try:
            result = self.native.save(self.ctx, self.dest, selected is not None, not new)
        except StopWorker:
            self.worker.assert_called_once()
            self.publish.assert_not_called()
        else:
            self.assertTrue(result['copied'])
            self.publish.assert_called_once_with(self.source, self.dest, expected='e'*64)
            self.assertEqual(result.get('warnings', []), self.write.call_args.args[1].get('warnings', []))
        self.write.assert_called_once()
        self.assertEqual(self.write.call_args.kwargs, {} if new else dict(source=self.source, sha='e'*64))
        self.assertEqual([self.a.props, self.b.props], self.initial)
        return self.write.call_args.args[1]

    def test_controls(self):
        self.seed('.ma')
        self.assertEqual(self.save()['nodes'], [])
        self.publish.assert_called_once()
        for obj in self.objs:
            rows = fb.read(obj)
            rows[0][1] = 'Review'
            setattr(obj, fb.DIRECTORY, fb.encode(rows))
        data = self.save()
        self.worker.assert_called_once()
        self.assertEqual(data['nodes'], [])
        self.assertEqual(data['faceBookmarks'], [dict(self.group, name='Review')])
        self.assertEqual(set(data['quickSetMeshes']), {'a', 'b'})
        self.publish.reset_mock()
        with self.assertRaises(FileExistsError):
            self.native.save(self.ctx, self.source, False, True)
        self.publish.assert_not_called()

    def split(self, new, both):
        old = self.b
        rows = fb.read(old)
        token = rows[0][0]
        primary = {token: rows[0]}
        before = dict(POINT=6, EDGE=6, FACE=2)
        flat = [3, 0, 1, 2, 3, 0, 1, 2, 1, 0, 3, 3, 4, 5, 3, 3, 4, 5, 1, 1]
        maps = part._maps(before, flat, [dict(POINT=3, EDGE=3, FACE=1)] * 2)
        masks = part._mask(before, {token: {'FACE': [0, 1] if both else [0]}}, primary)
        old.data, new.data = fx.Mesh(), fx.Mesh()
        self.assertTrue(part.finish(old, [new]))
        changes = []
        for mesh, target, members in part._shards(old, [new], {(old, fb.DIRECTORY): rows}, maps, masks):
            bm = TwoTriangles()
            bm.from_mesh(mesh)
            rebuilt = part.duplicate._stage(bm, target, primary, members, set())
            names = {n for key, rec in rebuilt.items() for n in part.evidence.layers(key, rec)}
            set_members._copy_layers(mesh, bm, {}, names, [])
            changes.extend(part.duplicate._changes(mesh, bm, target, members, rebuilt))
        part.sets.replace(changes)
        self.assertEqual(bool(fb.read(old)), both)

    def scenario(self, split, both=False):
        self.seed('.mb' if split else '.ma', both=both)
        old = self.b if split else self.a
        new = deepcopy(old)
        new.name, new.session_uid = 'New', id(new)
        self.objs.append(new)
        if split:
            self.split(new, both)
        else:
            self.assertEqual(duplicate_identity.apply(self.data, self.ctx.scene, [(old, new)],
                                                     linked=False, maya=True), (1, 0, 0))
        self.assertNotIn(direct.TAG, new.props)
        self.assertFalse(getattr(new, set_origins.MANIFEST))
        self.assertEqual('copy' in fb.read(new)[0][4], both or not split)
        for selected, reason in [(None, 'single imported scene'), ([new], 'Select native imports')]:
            with self.assertRaisesRegex(ValueError, reason):
                self.save(selected)
            self.write.assert_not_called()
        if split:
            with self.assertRaisesRegex(ValueError, 'Topology'):
                self.save([self.b])
            self.write.assert_not_called()
        else:
            self.skipped(self.save([self.a, self.b]), patching=True)
            self.publish.assert_called_once()
        self.a.name = 'ReviewA'
        data = self.save([self.a])
        self.skipped(data, patching=True)
        self.assertEqual([(n['id'], n['changes']) for n in data['nodes']], [('a', ['name'])])
        self.skipped(self.save([self.a, self.b], new=True), patching=False)
        complete = self.save(new=True)
        self.assertFalse(complete.get('warnings'))
        self.assertEqual([n['name'] for n in complete['nodes']], ['ReviewA', 'B', 'New'])
        owners = ['0', '1', '2'] if both or not split else ['0', '2']
        self.assertEqual(complete['faceBookmarks'], [fx.face('', 'Panel', *owners)])
        self.assertFalse(complete.get('quickSets') or complete.get('isolateSets'))

    def skipped(self, data, *, patching):
        self.assertFalse(direct._set_changes(data))
        self.assertNotIn('quickSetMeshes', data)
        wanted = ['PARTIAL_OR_COPY'] + (['SOURCE_SET_RETAINED'] if patching else [])
        for code in wanted:
            self.assertTrue(any(code in line and 'Panel' in line for line in data['warnings']), data)

    def test_duplicate(self):
        self.scenario(False)

    def test_move(self):
        self.scenario(True)

    def test_both_sides(self):
        self.scenario(True, True)


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]], verbosity=2)
