# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Host-side checks of the public path grammar and authorization boundary."""
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld.mcp_access import dispatch

ACTIVE = 'bpy.context.active_object'
LOCATION = ACTIVE + '.location'


class AccessTest(unittest.TestCase):
    def setUp(self):
        mesh = NS(is_editmode=False, vertices=[NS(co=[1., 0., 0.], select=False, hide=False, index=0)],
                  edges=[NS(index=0, select=True, vertices=(0, 1), hide=False, use_edge_sharp=True)],
                  polygons=[NS(index=i, select=False, hide=False, vertices=(0, 1, i+2), material_index=0,
                               use_smooth=False) for i in range(10)])
        self.obj = NS(type='MESH', name='A', data=mesh, mode='OBJECT', location=[1, 2, 3],
                      lock_location=(False,)*3, is_editable=True, library=None, override_library=None)
        self.ctx = NS(mode='OBJECT', scene=NS(name='Test'), active_object=self.obj, selected_objects=[self.obj])

    def call(self, path, action='get', *, edit=False, full=False, **params):
        result = dispatch(self.ctx, action, dict(path=path, **params), edit=edit, full=full)
        json.dumps(result, allow_nan=False)
        return result

    def test_grammar(self):
        for path in (None, 2, [], '', 'bpy.', 'bpy.ops.wm', 'bpy.context..scene', 'bpy.data[x]',
                     'bpy.context.scene.tool()', 'bpy.context.scene[1:3]', 'bpy.data.items[-1]',
                     'bpy.data.items[01]', 'bpy.context.scene.__class__', 'bpy.data["_secret"]',
                     'bpy.data["\\u005fsecret"]', 'bpy.data["A\\u0000B"]', 'bpy.context .mode',
                     'bpy.context.mode\n', 'bpy.context.scene+1', 'bpy.context' + '.a'*65):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.call(path, full=True)

    def test_schema(self):
        for params in ({'path': LOCATION, 'area': 1}, {'path': LOCATION, 'full': True}, {},
                       {'path': LOCATION, 'edit': True}, None, {'path': LOCATION, 'limit': True},
                       {'path': LOCATION, 'offset': -1}, {'path': LOCATION, 'limit': 1001}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                dispatch(self.ctx, 'get', params, full=True)
        with self.assertRaises(ValueError):
            self.call(LOCATION, 'set', edit=True)
        for params in ({'kwargs': {'_private': 1}}, {'args': {}}, {'kwargs': []}, {'code': 'a'}):
            with self.assertRaises(ValueError):
                self.call(ACTIVE + '.test', 'method', full=True, **params)

    def test_permissions_before_dynamic_resolution(self):
        class Private:
            @property
            def extra(self):
                raise AssertionError('must never access this getter')

        self.ctx.active_object = Private()
        for path in (ACTIVE + '.extra', ACTIVE + '["extra"]', 'bpy.data.filepath', 'bpy.context.preferences',
                     'bpy.context.window_manager', 'bpy.context.scene.extra'):
            with self.subTest(path=path), self.assertRaises(PermissionError):
                self.call(path, edit=True)
        for flag in ('true', 1, False, None):
            with self.assertRaises(PermissionError):
                self.call(ACTIVE + '.extra', 'method', edit=True, full=flag)
            with self.assertRaises(PermissionError):
                self.call(LOCATION, 'set', value=[0, 0, 0], edit=flag, full=flag)

    def test_read(self):
        self.assertEqual(self.call('bpy.context.mode'), {'value': 'OBJECT'})
        self.assertEqual(self.call('bpy.context.scene.name'), {'value': 'Test'})
        self.assertEqual(self.call('bpy.context.selected_objects[0].name')['value'], 'A')
        self.assertEqual(self.call('bpy.context.selected_objects')['total'], 1)
        self.assertEqual(self.call(LOCATION+'[1]')['value'], 2)
        self.assertEqual(self.call(ACTIVE+'.data')['value'], dict(vertices=1, edges=1, polygons=10))
        self.assertEqual(self.call(ACTIVE+'.data.edges[0].use_edge_sharp')['value'], True)
        self.assertEqual(self.call(ACTIVE+'.data.vertices[0].co')['value'], [1., 0., 0.])
        self.obj.data.is_editmode = True
        with self.assertRaises(ValueError):
            self.call(ACTIVE+'.data.vertices')

    def test_paging(self):
        path = ACTIVE+'.data.polygons'
        page = self.call(path, offset=4, limit=3)
        self.assertEqual((page['next_offset'], page['total']), (7, 10))
        self.assertEqual([item['index'] for item in page['value']], [4, 5, 6])
        self.assertEqual(self.call(path+'[2].vertices[2]')['value'], 4)
        self.assertEqual(self.call(path, offset=10)['value'], [])
        self.obj.data.polygons[0].vertices = range(5000)
        self.assertEqual(self.call(path+'[0]')['value']['vertex_count'], 5000)
        self.assertEqual(self.call(path+'[0].vertices', offset=4998)['value'], [4998, 4999])

    def test_missing(self):
        for path in ('bpy.context.selected_objects[1].name', ACTIVE+'.data.vertices[40]', LOCATION+'[9]'):
            with self.assertRaises(LookupError):
                self.call(path)
        self.ctx.active_object = None
        self.assertIsNone(self.call(ACTIVE)['value'])
        with self.assertRaises(LookupError):
            self.call(LOCATION)
        with self.assertRaises(LookupError):
            self.call(ACTIVE+'.missing', full=True)

    def test_edit(self):
        for path in (ACTIVE + '.name', LOCATION+'[1]', 'bpy.context.selected_objects[0].location',
                     ACTIVE+'.data.vertices[0].co', 'bpy.data.filepath'):
            with self.assertRaises(PermissionError):
                self.call(path, 'set', value=[1, 2, 3], edit=True)
        for value in ([1, 2], [1., 2., True], [1, 2, math.inf], [1, 2, math.nan], [1, 2, 10**500],
                      '123', None):
            with self.assertRaises(ValueError):
                self.call(LOCATION, 'set', value=value, edit=True)
        self.assertEqual(self.obj.location, [1, 2, 3])
        self.assertEqual(self.call(LOCATION, 'set', value=[4, 5, 6], edit=True)['value'], [4, 5, 6])
        self.obj.lock_location = (False, True, False)
        with self.assertRaises(PermissionError):
            self.call(LOCATION, 'set', value=[0, 0, 0], edit=True)
        self.assertEqual(self.obj.location, [4, 5, 6])

    def test_native_vector_without_mathutils_module(self):
        class Vector:
            def __len__(self):
                return 3

            def __iter__(self):
                return iter((1., 2., 3.))

        self.obj.location = Vector()
        self.assertEqual(self.call(LOCATION, full=True), {'value': [1., 2., 3.]})

    def test_full(self):
        name = 'A "中文"].other'
        named = 'bpy.data.objects[' + json.dumps(name) + ']'
        with patch.dict(sys.modules, bpy=NS(data=NS(objects={name: self.obj}))):
            self.assertEqual(self.call(named+'.name', full=True), {'value': 'A'})
            self.assertEqual(self.call(named+'.location[0]', 'set', value=5, full=True), {'value': 5})
            self.assertEqual(self.obj.location, [5, 2, 3])
        self.obj.test = Mock(return_value=([1, 2], [3, 4]))
        response = self.call(ACTIVE+'.test', 'method', args=[2], kwargs={'factor': .5}, full=True)
        self.obj.test.assert_called_once_with(2, factor=.5)
        self.assertEqual(response, {'value': [[1, 2], [3, 4]]})


if __name__ == '__main__':
    unittest.main()
