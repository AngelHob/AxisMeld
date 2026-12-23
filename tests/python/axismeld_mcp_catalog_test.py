# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Host-side request validation without importing Blender."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import mcp_catalog as api


class CatalogTest(unittest.TestCase):
    def test_invalid(self):
        for action, params in (
                ('run', {}), ('scene', {'path': 'bpy.data'}), ('describe', []), ('describe', {}),
                ('catalog', {'limit': True}), ('catalog', {'offset': -1}), ('catalog', {'limit': 1001}),
                ('catalog', {'limit': 0}), ('catalog', {'category': 'data'}),
                ('catalog', {'prefix': 'mesh.__dict__'}), ('catalog', {'prefix': []}),
                ('describe', {'path': 'bpy.ops.mesh.delete()'}),
                ('describe', {'path': 'bpy.types.Object', 'member': 'data.name'}),
                ('describe', {'path': 'bpy.types.Object', 'member': '__mro__'}),
                ('describe', {'path': 'bpy.context.__class__'}),
                ('describe', {'path': 'bpy.data.objects[0]'}),
                ('poll', {'path': 'bpy.ops.object.delete', 'allow_poll': True})):
            with self.subTest(action=action, params=params), self.assertRaises(ValueError):
                api.dispatch(None, action, params)

    def test_page(self):
        with patch.object(api, '_operators', return_value=['mesh.b', 'mesh.a', 'object.b']):
            first = api.dispatch(None, 'catalog', {'prefix': 'mesh.', 'limit': 1})
            self.assertEqual((first['items'], first['total'], first['next_offset']),
                             (['bpy.ops.mesh.a'], 2, 1))
            last = api.dispatch(None, 'catalog', {'prefix': 'bpy.ops.mesh.', 'offset': 1})
            self.assertEqual((last['items'], last['next_offset']), (['bpy.ops.mesh.b'], None))
            self.assertFalse(api.dispatch(None, 'catalog', {'offset': 999})['items'])

    def test_untrusted_poll(self):
        with patch.object(api, '_poll') as fn:
            for permission in (False, 1, 'true', None):
                with self.assertRaises(PermissionError):
                    api.dispatch(None, 'poll', {'path': 'bpy.ops.object.delete'}, allow_poll=permission)
            fn.assert_not_called()

    def test_named_metadata_only(self):
        class Property:
            identifier = name = 'mode'
            description = ''
            type = 'ENUM'
            subtype = 'NONE'
            unit = 'NONE'
            srna = None
            is_readonly = is_output = is_hidden = is_never_none = is_argument_optional = False
            is_required = is_enum_flag = True
            default_flag = {'Z', 'A'}
            enum_items_static = [NS(identifier=i, name=i, description='', value=n)
                                 for i, n in [('Z', 1), ('A', 2)]]

            @property
            def enum_items(self):
                raise AssertionError('Dynamic enumeration is forbidden')

        prop = Property()
        rna = NS(name='Example', identifier='Example', description='', properties=[prop], functions=[])
        with patch.object(api, '_resolve', return_value=(rna, None)):
            data = api.dispatch(None, 'describe', {'path': 'bpy.types.Example', 'member': 'mode'})
            self.assertEqual(data['properties'][0]['default'], ['A', 'Z'])
            json.dumps(data, allow_nan=False)
            prop.enum_items_static = []
            self.assertIsNone(api._property(prop)['default'])
            with self.assertRaises(LookupError):
                api.dispatch(None, 'describe', {'path': 'bpy.types.Example', 'member': 'other'})

    def test_no_dynamic_lookup(self):
        with patch.dict(sys.modules, {'bpy': NS()}):
            for path in ('bpy.ops', 'bpy.types.Object.bl_rna', 'bpy.data.objects', 'sys.modules'):
                with self.assertRaises(ValueError):
                    api.dispatch(None, 'describe', {'path': path})

    def test_unit_only(self):
        class Lens:
            identifier = name = 'lens'
            description = ''
            type = 'FLOAT'
            unit = 'CAMERA'
            srna = None
            is_readonly = is_required = is_hidden = is_never_none = False
            is_output = is_argument_optional = is_array = False
            array_dimensions, array_length = (), 0
            hard_min = soft_min = 1
            hard_max = soft_max = 250
            default = 50.0

            @property
            def subtype(self):
                raise AssertionError('Unit alone is not a valid subtype')

        result = api._property(Lens(), 'SpaceView3D')
        self.assertEqual((result['unit'], result['subtype']), ('CAMERA', None))
        self.assertEqual(result['subtype_raw'], 655360)

        class CameraDistance(Lens):
            subtype = 'DISTANCE_CAMERA'

        self.assertEqual(api._property(CameraDistance(), 'Other')['subtype'], 'DISTANCE_CAMERA')

    def test_unknown_enum_default(self):
        class DataType:
            identifier = name = 'data_type'
            description = ''
            type = 'ENUM'
            unit = subtype = 'NONE'
            srna = None
            is_readonly = is_required = is_hidden = is_never_none = False
            is_output = is_argument_optional = is_enum_flag = False
            enum_items_static = [NS(identifier='ITEM', name='Item', description='', value=1)]

            @property
            def default(self):
                raise AssertionError('Zero is not a declared identifier')

        result = api._property(DataType(), 'OBJECT_OT_datalayout_transfer')
        self.assertEqual((result['default'], result['default_raw']), (None, 0))

    def test_failures_propagate(self):
        with patch.object(api, '_resolve', side_effect=RuntimeError('registry error')):
            with self.assertRaisesRegex(RuntimeError, 'registry error'):
                api.dispatch(None, 'describe', {'path': 'bpy.types.Object'})

    def test_scene(self):
        mesh = NS(name='样例', type='MESH', mode='OBJECT',
                  data=NS(is_editmode=False, vertices=[1, 2, 3], edges=[1, 2, 3], polygons=[1]))
        lamp = NS(name='Light', type='LIGHT', mode='OBJECT')
        ctx = NS(scene=NS(name='Scene'), mode='OBJECT', selected_objects=[mesh, lamp], active_object=lamp)
        result = api.dispatch(ctx, 'scene', {})
        self.assertEqual((result['selected_count'], result['active']), (2, 'Light'))
        self.assertEqual(result['selected'][0]['faces'], 1)
        self.assertNotIn('faces', result['selected'][1])
        json.dumps(result, allow_nan=False)


if __name__ == '__main__':
    unittest.main()
