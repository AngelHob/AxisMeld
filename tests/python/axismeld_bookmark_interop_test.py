# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check export fields without loading Blender or add-on registration code."""
import ast
import json
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest


ROOT = Path(__file__).resolve().parents[2]
GLTF = Path('scripts/addons_core/io_scene_gltf2/blender/com')
FBX = Path('scripts/addons_core/io_scene_fbx/export_fbx_bin.py')
KEY = 'axismeld_face_bookmarks'
PRIVATE = 'AMFB1:' + json.dumps([['f' * 32, 'PrivatePanel', 0, 1, dict(
    domain='FACE', version=1, total=4, count=1, digest='3' * 64, origin='8' * 32)]])


class Item(dict):
    def __init__(self, user, system, *, registered=True):
        super().__init__(user)
        self.system = system
        self.bl_rna = NS(properties=[NS(identifier=KEY, is_runtime=True)] if registered else [])

    def __bool__(self):
        return True


class Object(Item):
    pass


class SplitObject(Object):
    def bl_system_properties_get(self):
        return self.system


class Mesh(Item):
    def bl_system_properties_get(self):
        return self.system


def functions(path, env, names):
    """Compile the unchanged definitions, excluding imports and add-on initialization."""
    tree = ast.parse(path.read_bytes())
    tree.body = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    if {node.name for node in tree.body} != set(names):
        raise AssertionError(path)
    exec(compile(tree, str(path), 'exec'), env)


def fbx_export(element):
    props = {}
    emit(props, element)
    return props


def set_prop(props, kind, name, value, *, custom):
    if not custom:
        raise AssertionError(kind)
    props[name.decode()] = value


env = dict(bpy=NS(types=NS(ID=Item, Object=Object, Mesh=Mesh, Scene=type('Scene', (Item,), {}))),
           re=re, BLACK_LIST=[], elem_props_set=set_prop)
functions(ROOT / GLTF / 'gltf2_blender_utils.py', env, {'find_unused_name'})
functions(ROOT / GLTF / 'extras.py', env, {'generate_extras', '__to_json_compatible', '_is_axismeld_set_metadata'})
functions(ROOT / FBX, env, {'fbx_data_element_custom_properties'})
emit = env['fbx_data_element_custom_properties']


def extras(item):
    return env['generate_extras'](item, 'objects', {'gltf_export_anim_pointer': False})


class BookmarkInterop(unittest.TestCase):
    def test_glb_system_only_and_user_collision(self):
        for registered in (True, False):
            for user in ({}, {KEY: 'AMFB1:studio', KEY + '.001': 'User suffix', 'part': 5}):
                with self.subTest(registered=registered, user=user):
                    item = SplitObject(user, {KEY: PRIVATE}, registered=registered)
                    self.assertEqual(extras(item), user or None)
                    self.assertEqual(item.system[KEY], PRIVATE)
                    self.assertEqual(dict(item), user)

    def test_fbx_registered_user_property(self):
        for value in ('studio', PRIVATE, 7):
            with self.subTest(value=value):
                user = {KEY: value, 'keep': 9}
                self.assertEqual(fbx_export(SplitObject(user, {KEY: PRIVATE})), user)
                self.assertEqual(fbx_export(SplitObject(user, {})), user)

    def test_legacy_and_unregistered_fbx(self):
        self.assertEqual(fbx_export(Object({KEY: PRIVATE, 'keep': 1}, {})), {'keep': 1})
        self.assertEqual(fbx_export(SplitObject({}, {KEY: PRIVATE})), {})
        self.assertEqual(fbx_export(SplitObject({KEY: PRIVATE}, {}, registered=False)), {KEY: PRIVATE})

    def test_other_system_props_and_user_values(self):
        self.assertEqual(extras(SplitObject({KEY: PRIVATE}, {})), {KEY: PRIVATE})
        self.assertEqual(extras(Mesh({}, {KEY: PRIVATE})), {KEY: PRIVATE})
        self.assertEqual(extras(SplitObject({KEY: 'mine'}, {KEY: 'another format'})),
                         {KEY: 'mine', KEY + '.001': 'another format'})
        self.assertEqual(extras(SplitObject({}, {KEY + '_extra': PRIVATE})), {KEY + '_extra': PRIVATE})


if __name__ == '__main__':
    unittest.main()
