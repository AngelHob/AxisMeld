# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise native member exchange against an in-memory triangle, without loading Blender."""
import argparse
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
fixtures, core = ROOT / 'tests/python', ROOT
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixtures', type=Path, default=fixtures)
    parser.add_argument('--core', type=Path, default=core)
    args = parser.parse_args()
    fixtures, core = args.fixtures.resolve(strict=True), args.core.resolve(strict=True)
sys.path[:0] = [str(fixtures), str(fixtures.parents[1] / 'scripts/modules')]
import axismeld
axismeld.__path__.insert(0, str(core / 'scripts/modules/axismeld'))
import axismeld.exchange
axismeld.exchange.__path__.insert(0, str(ROOT / 'scripts/modules/axismeld/exchange'))
from axismeld.exchange import set_members as api
import axismeld_component_duplicate_test as triangle
from axismeld_isolate_exchange_local_test import Item, Objects, group


class Attributes(dict):
    active = None

    def new(self, name, kind, domain):
        assert name not in self
        attr = self[name] = NS(name=name, domain=domain, kind=kind, values=None)

        def write(key, values):
            attr.values = list(values)
        attr.data = NS(foreach_set=write)
        self.active = attr
        return attr

    def remove(self, attr):
        del self[attr.name]


class Mesh(Item):
    vertices, polygons = range(3), range(1)
    edges = [NS(vertices=pair) for pair in ((0, 1), (1, 2), (2, 0))]

    def __init__(self):
        super().__init__('Mesh')
        self.attributes = Attributes()
        self.attributes.new('user', 'INT', 'FACE').values = [17]


class BMesh:
    def from_mesh(self, mesh):
        self.verts, self.edges, self.faces, self.loops = (triangle.Elements() for _ in range(4))
        triangle.Rebuild.triangle(NS(bm=self))
        for name, attr in mesh.attributes.items():
            seq = {'POINT': self.verts, 'FACE': self.faces, 'EDGE': self.edges}[attr.domain]
            vector = attr.kind == 'FLOAT_VECTOR'
            layer = (seq.layers.float_vector if vector else seq.layers.int).new(name)
            for i, elem in enumerate(seq):
                elem[layer] = tuple(attr.values[3*i:3*i+3]) if vector else attr.values[i]

    def free(self):
        pass


class Object(Item):
    type = 'MESH'
    mode = 'OBJECT'
    modifiers = ()
    axismeld_component_sets = axismeld_face_bookmarks = ''

    def __init__(self, name):
        super().__init__(name)
        self.data = Mesh()


def face(uid, name='Shared', *owners):
    return dict(id=uid, name=name,
                members=[dict(id=k, domain='FACE', items=[0]) for k in owners or ('a',)])


def payload(*rows, quick=(), isolate=()):
    return dict(nodes=[dict(id=key, mesh=dict(vertices=[0]*3, faces=[[0, 1, 2]])) for key in ('a', 'b')],
                quickSetsVersion=1, quickSets=list(quick), isolateSetsVersion=1, isolateSets=list(isolate),
                faceBookmarksVersion=1, faceBookmarks=list(rows))


class Exchange(unittest.TestCase):
    def setUp(self):
        self.assertEqual(Path(api.__file__).resolve(), ROOT / 'scripts/modules/axismeld/exchange/set_members.py')
        self.assertEqual(Path(api.faces.__file__).resolve(), core / 'scripts/modules/axismeld/face_bookmarks.py')
        self.obj = Object('A')
        self.mapping = {'a': self.obj, 'b': Object('B')}
        self.scene = Item('Scene')
        self.scene.objects = Objects(self.mapping.values())
        self.data = NS(objects=Objects(self.mapping.values()), scenes=[self.scene])
        self.context = NS(scene=self.scene)
        self.app = NS(axismeld_face_bookmarks=True)
        self.enterContext(patch.dict(sys.modules, bpy=NS(data=self.data, app=self.app), bmesh=NS(new=BMesh)))
        self.addCleanup(api.objects.clear_session)

    def install(self, *args, **kwargs):
        return api.install(self.context, payload(*args, **kwargs), self.mapping)

    def capture(self, **kwargs):
        return api.capture(self.context, payload(), self.mapping, **kwargs)

    def test_dual_and_filtered(self):
        with patch.object(api.sets, 'publish', wraps=api.sets.publish) as publish:
            rows, warnings = self.install(face('f'), quick=[face('q'), group('o', 'Object', 'a')],
                                          isolate=[group('i', 'Bookmark', 'a', 'b')])
        self.assertEqual(warnings, [])
        publish.assert_called_once()
        self.assertEqual({b['kind'] for b in rows}, {'OBJECT', 'COMPONENT', 'ISOLATE', 'FACE_BOOKMARK'})
        self.assertEqual([b['kind'] for b, g in self.capture()], ['OBJECT', 'ISOLATE', 'COMPONENT'])
        pairs = self.capture(face_bookmarks=True)
        self.assertEqual(len(pairs), 4)
        self.assertEqual(pairs[-1][1], face(''))
        self.assertEqual(pairs[-1][0]['origin'], rows[-1]['token'])
        self.assertNotIn(rows[-1]['token'], api.set_origins.object_links(self.scene))
        self.assertEqual(self.capture(face_bookmarks=True, tokens=[('FACE_BOOKMARK', rows[-1]['token'])]),
                         [pairs[-1]])
        self.assertEqual(self.obj.data.attributes.active.name, 'user')
        self.assertEqual(self.obj.data.attributes['user'].values, [17])

    def test_namespace(self):
        old = api.isolation.edit(self.data, self.scene, 'CREATE', name='Shared', members=[self.obj])
        rows, warnings = self.install(face('first'), isolate=[group('second', 'Shared.001', 'a')])
        self.assertFalse(warnings)
        self.assertEqual([row['name'] for row in rows], ['Shared.001', 'Shared.002'])
        self.assertEqual(api.isolation.bookmarks(self.scene)[0], (old, 'Shared', 1))
        rows, warnings = self.install(face('new', 'C'), isolate=[group('same', 'C', 'b')])
        self.assertFalse(rows)
        self.assertEqual([row['reason'] for row in warnings], ['DUPLICATE'] * 2)
        rows, warnings = self.install(isolate=[group('extra', 'Shared.002', 'a')])
        self.assertEqual(rows[0]['name'], 'Shared.002.001')

    def test_roles_and_versions(self):
        rows, problems = self.install(face('collision'), quick=[face('collision')],
                                      isolate=[group('collision', 'Separate', 'a')])
        self.assertEqual((rows, len(problems)), ([], 3))
        bad = face('bad', 'Invalid')
        bad['members'].append(group('', 'Bad', 'b')['members'][0])
        forged = face('forged', 'Forgery')
        forged['members'][0]['items'] = [False]
        rows, problems = self.install(bad, forged, isolate=[face('ordinary')])
        self.assertFalse(rows)
        self.assertEqual([item['reason'] for item in problems],
                         ['ISOLATE_DOMAIN', 'FACE_BOOKMARK_DOMAIN', 'INDEX'])
        for invalid in (dict(faceBookmarksVersion=1), dict(faceBookmarks=[]),
                        dict(faceBookmarksVersion=True, faceBookmarks=[])):
            with self.assertRaisesRegex(ValueError, 'VERSION'):
                api.install(self.context, invalid, self.mapping)
        self.app.axismeld_face_bookmarks = False
        self.assertEqual(self.install(face('x'))[1][0]['reason'], 'FACE_BOOKMARK_UNSUPPORTED')
        self.assertFalse(self.obj.axismeld_face_bookmarks)

    def test_rollback_both_roles(self):
        self.obj.fail = api.faces.DIRECTORY
        with self.assertRaisesRegex(RuntimeError, 'write failed'):
            self.install(face('f'), quick=[face('q'), group('o', 'Object', 'a')],
                         isolate=[group('i', 'View', 'a')])
        self.assertEqual(list(self.obj.data.attributes), ['user'])
        self.assertEqual(self.obj.data.attributes.active.name, 'user')
        self.assertFalse(api.objects._known)
        self.assertFalse(api.set_origins.object_links(self.scene))
        self.assertFalse(api.objects.rows(self.scene) or api.isolation.bookmarks(self.scene))
        self.assertFalse(self.obj.axismeld_component_sets or self.obj.axismeld_face_bookmarks)
        self.assertFalse(self.obj.axismeld_quick_members or self.obj.axismeld_isolate_tags)

    def test_incomplete_rollback_keeps_layers(self):
        original = api.sets._write

        def refuse(owner, key, value):
            if key == api.faces.DIRECTORY and not value:
                raise RuntimeError('cannot restore')
            original(owner, key, value)
            if key == api.faces.DIRECTORY:
                raise RuntimeError('after publish')
        with patch.object(api.sets, '_write', side_effect=refuse):
            with self.assertRaisesRegex(RuntimeError, 'after publish') as error:
                self.install(face('f'), quick=[face('q')])
        self.assertTrue(error.exception.rollback_incomplete)
        self.assertTrue(self.obj.axismeld_face_bookmarks)
        self.assertEqual(self.capture(face_bookmarks=True)[0][1], face(''))

    def test_copies_and_partial(self):
        self.install(face('x', 'Both', 'a', 'b'))
        with self.assertRaisesRegex(ValueError, 'PARTIAL_OR_COPY'):
            api.capture(self.context, payload(), {'a': self.obj}, face_bookmarks=True)
        alias = Object('OtherScene')
        self.data.objects.append(alias)
        alias.data = self.obj.data
        with self.assertRaisesRegex(ValueError, 'INSTANCE'):
            self.capture(face_bookmarks=True)
        alias.data = Mesh()
        row, = api.faces.read(self.obj)
        row[0] = 'f' * 32
        alias.axismeld_face_bookmarks = api.faces.encode([row])
        with self.assertRaisesRegex(ValueError, 'AMBIGUOUS_ORIGIN'):
            self.capture(face_bookmarks=True)

    def test_filtered_name_collision(self):
        bindings, _ = self.install(face('f'))
        with self.assertRaisesRegex(api.isolation.IsolationError, 'DUPLICATE'):
            api.isolation.edit(self.data, self.scene, 'CREATE', name='Shared', members=[self.obj])
        # Current editing prevents this collision. Simulate a legacy file where
        # an object bookmark already uses the label of a face bookmark.
        api.isolation.edit(self.data, self.scene, 'CREATE', name='Legacy', members=[self.obj])
        key = api.isolation.BOOKMARKS
        raw = getattr(self.scene, key)
        self.assertEqual(raw.count('"Legacy"'), 1)
        setattr(self.scene, key, raw.replace('"Legacy"', '"Shared"'))
        with self.assertRaisesRegex(ValueError, 'DUPLICATE'):
            self.capture(face_bookmarks=True, tokens=[('FACE_BOOKMARK', bindings[0]['token'])])
        self.assertEqual([b['kind'] for b, _ in self.capture()], ['ISOLATE'])

    def test_forged_cross_role(self):
        self.install(face('f'))
        cloned = api.faces.read(self.obj)
        self.obj.axismeld_component_sets = api.components._encode(cloned)
        warnings = []
        self.assertEqual(self.capture(face_bookmarks=True, warnings=warnings), [])
        self.assertEqual(warnings[0]['reason'], 'CONFLICT')

    def test_old_directories_and_max(self):
        for directory in (api.components.DIRECTORY, api.faces.DIRECTORY):
            setattr(self.obj, directory, 'user')
            rows, warnings = self.install(face('new'), quick=[face('quick')])
            self.assertEqual([row['reason'] for row in warnings], ['DIRECTORY_EXISTS'] * 2)
            self.assertEqual(getattr(self.obj, directory), 'user')
            self.assertFalse(rows)
            setattr(self.obj, directory, '')
        self.obj.axismeld_face_bookmarks = 'AMFB1:corrupt'
        with patch.object(api.faces, 'read', side_effect=AssertionError('must not read')):
            warnings = list(api.max_omissions(self.scene, {self.obj}, full_scene=True, untracked=False))
        self.assertEqual([item['reason'] for item in warnings], ['MAX_FACE_BOOKMARK_UNSUPPORTED'])


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]], verbosity=2)
