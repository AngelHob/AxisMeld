# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Static checks for shared UI wiring and each independently owned workflow."""
import ast
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld import cad_commands, workflows as wf
from axismeld import menubar_reference, workspace_menu_catalog, shelf_config
from axismeld.commands import baseline_bindings
from axismeld.menubar_actions import ACTIONS


def targets():
    path = ROOT / 'scripts/startup/bl_ui/space_axismeld_layout.py'
    groups = next(ast.literal_eval(node.value) for node in ast.parse(path.read_text(encoding='utf8')).body
                  if isinstance(node, ast.Assign) and node.targets[0].id == '_GROUPS')
    return {key: details for _, _, group in groups for key, *details in group}


class Workflows(unittest.TestCase):
    def test_professional_modules_are_declarative(self):
        for module in wf.MODULES:
            source = ast.parse(Path(module.__file__).read_text(encoding='utf8'))
            with self.subTest(module=module.__name__):
                self.assertTrue(module.SHELVES)
                self.assertFalse(any(isinstance(node, (ast.Import, ast.ImportFrom, ast.Call)) for node in ast.walk(source)))

    def test_maya_roots_and_keys(self):
        catalog = workspace_menu_catalog.build_workspace_menubar()
        self.assertEqual(tuple(catalog['sets']), ('MODELING', 'RIGGING', 'ANIMATION', 'FX', 'RENDERING'))
        self.assertEqual(catalog['modeling_roots'], wf.modeling.ROOTS + wf.uv.ROOTS)
        for num, (key, entries) in enumerate(catalog['sets'].items(), 2):
            with self.subTest(role=key):
                original = tuple(root for root in menubar_reference.MENU_SETS[key] if root != 'menubar.flow')
                self.assertNotIn('menubar.flow', entries)
                self.assertEqual(entries, tuple(item for item in original if key != 'MODELING' or
                                                 item not in workspace_menu_catalog.EXCLUDED_MODELING_ROOTS))
                self.assertEqual(baseline_bindings()['view.menu_set_' + key.lower()]['type'], 'F' + str(num))

    def test_docking_shortcuts_remain_available(self):
        legacy = set(('sphere cube cylinder cone torus plane circle ico grid bezier bezier_circle nurbs '
                      'nurbs_circle surface surface_sphere surface_cylinder text camera light bone empty key '
                      'fit quad toggle focus mode select_box select_lasso select_circle move rotate scale transform '
                      'measure extrude_region inset_faces bevel loop_cut knife poly_build edge_slide vertex_slide '
                      'spin bisect annotate').split())
        self.assertTrue(legacy <= (wf.PRIMITIVES.keys() | wf.TOOLS.keys()))
        editors = targets()
        # Preserve the actual IDs from the docking preview. A count would miss a substitution.
        required = set(('OUTLINER PROPERTIES VIEW_3D SPREADSHEET PREFERENCES UV IMAGE_EDITOR '
                        'GeometryNodeTree TextureNodeTree GRAPH_EDITOR DRIVERS DOPESHEET_EDITOR TIMELINE '
                        'NLA_EDITOR ShaderNodeTree CompositorNodeTree SEQUENCE_EDITOR CLIP_EDITOR FILE_BROWSER '
                        'ASSETS PROJECT TEXT_EDITOR CONSOLE INFO').split())
        self.assertFalse(required.difference(editors))
        creates = 'armature camera force_field grease_pencil light_area light_point light_spot light_sun metaball speaker volume'
        properties = 'attribute channel modifier object_transform'
        for prefix, keys in (('create', creates), ('properties', properties)):
            self.assertFalse({prefix + '.' + key for key in keys.split()}.difference(ACTIONS))
        self.assertTrue(set('graph shader outliner geometry_nodes compositor dopesheet nla text console uv'.split())
                        <= wf.EDITORS.keys())
        self.assertTrue({'editor.' + key for key in wf.EDITORS} <= ACTIONS.keys())
        defaults = {en: keys.split() for en, _, keys in wf.SHELVES}
        self.assertEqual(tuple(defaults), ('Curves', 'Surfaces', 'Poly Modeling', 'UV Editing',
                                           'Rigging', 'Animation', 'Rendering', 'FX', 'Custom'))
        profile = {**defaults, 'Custom': ['move', 'move', '|', 'grid', 'quad', 'mode', '@OUTLINER', '@CONSOLE']}
        commands = set(wf.modeling.SHELF_COMMAND_ICONS)
        self.assertEqual(commands, {'#maya.modeling.mesh_display.' + key
                                    for key in ('soften_edge', 'harden_edge', 'soften_harden_edges')})
        self.assertTrue(commands <= set(defaults['Poly Modeling']))
        allowed = legacy | commands | set(cad_commands.ITEMS) | {'@' + key for key in editors} | {'|'}
        self.assertEqual(profile, shelf_config._validate(profile, defaults, allowed))

        # Saving a personal page before the CAD shelf shipped must not inject new slots.
        profile['Curves'] = ['bezier', 'nurbs']
        profile['Surfaces'] = []
        self.assertEqual(profile, shelf_config._validate(profile, defaults, allowed))

    def test_persistent_shelf_icons_and_cad_pages(self):
        handles = wf.modeling.SHELF_TOOL_ICONS
        self.assertEqual(handles.keys(), wf.TOOLS.keys())
        self.assertEqual(len(handles), len(set(handles.values())))
        toolbar = ROOT / 'scripts/startup/bl_ui/space_toolsystem_toolbar.py'
        definitions = set()
        for node in ast.walk(ast.parse(toolbar.read_text(encoding='utf8'))):
            if isinstance(node, ast.Call):
                literals = {kw.arg: kw.value.value for kw in node.keywords if isinstance(kw.value, ast.Constant)}
                if 'idname' in literals and 'icon' in literals:
                    definitions.add((literals['idname'], literals['icon']))
        for key, handle in handles.items():
            self.assertIn(('builtin.' + key, handle), definitions)
            self.assertTrue((ROOT / 'release/datafiles/icons' / (handle + '.dat')).is_file(), handle)
        defaults = {en: keys.split() for en, _, keys in wf.SHELVES}
        self.assertEqual(defaults['Curves'], ['bezier', 'bezier_circle', 'nurbs', 'nurbs_circle',
                                              '|', *cad_commands.DEFAULT_CURVES])
        self.assertEqual(defaults['Surfaces'], ['surface', 'surface_sphere', 'surface_cylinder',
                                                '|', *cad_commands.DEFAULT_SURFACES])
        self.assertCountEqual([k for page in defaults.values() for k in page if k.startswith('cad_')],
                              [k for k in cad_commands.DEFAULT_CURVES + cad_commands.DEFAULT_SURFACES if k != '|'])
        self.assertCountEqual([k for k in cad_commands.CURVES + cad_commands.SURFACES if k != '|'],
                              cad_commands.ITEMS.keys())
        icons = (ROOT / 'source/blender/editors/include/UI_icons.hh').read_text(encoding='utf8')
        for key, item in cad_commands.ITEMS.items():
            self.assertEqual(wf.PRIMITIVES[key], item)
            self.assertIn('(' + item[2] + ')', icons)

    def test_cad_hint_respects_interface_language(self):
        view = SimpleNamespace(use_translate_interface=True, language='zh_HANS')
        context = SimpleNamespace(area=SimpleNamespace(type='VIEW_3D'), preferences=SimpleNamespace(view=view),
                                  mode='OBJECT', active_object=None, selected_objects=[],
                                  view_layer=SimpleNamespace(as_pointer=lambda: 1))
        cache = {}
        self.assertEqual(cad_commands.reason(context, 'cad_join_curves', cache), '请至少选择两条样条曲线')
        self.assertEqual(cad_commands.reason(context, 'cad_join', cache), '请至少选择两个 NURBS 曲面')
        self.assertEqual(len(cache), 1)
        view.use_translate_interface = False
        self.assertEqual(cad_commands.reason(context, 'cad_join', cache), 'Select at least two NURBS surfaces')

    def test_exclusive_default_shortcuts_and_icons(self):
        fixed = 'FILE_NEW FILE_FOLDER FILE_TICK LOOP_BACK LOOP_FORWARDS RENDER_RESULT RENDER_STILL ' \
                'SNAP_INCREMENT SNAP_GRID OBJECT_ORIGIN SNAP_VERTEX SNAP_EDGE SNAP_FACE SNAP_VOLUME ' \
                'SNAP_MIDPOINT SNAP_PERPENDICULAR SNAP_FACE_CENTER SNAP_FACE_NEAREST EDITMODE_HLT ' \
                'PROPERTIES TOOL_SETTINGS RENDERLAYERS VIEW_CAMERA VIEW_ORTHO GRID OVERLAY GIZMO XRAY ' \
                'MOD_WIREFRAME SELECT_SET SNAP_ON VIEWZOOM CONSOLE INFO'
        icons = fixed.split()
        self.assertEqual(len(set(icons)), len(icons))
        mapping = wf.validate_shortcuts(targets(), {icon: icon for icon in icons})
        self.assertEqual(len(mapping), len(set(mapping.values())))
        self.assertEqual(mapping['MESH_GRID'], 'grid')
        self.assertNotEqual(mapping['AREA_DOCK'], 'grid')
        with self.assertRaisesRegex(ValueError, 'conflicts'):
            wf.validate_shortcuts(targets(), {'MESH_CUBE': 'unrelated'})

    def test_reject_duplicate_contributions(self):
        item = SimpleNamespace(__name__='sample', TOOLS={'move': ()})
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            wf._collect('TOOLS', (wf.shared, item))

    def test_ctrl_one_isolated_from_plain_one(self):
        bindings = baseline_bindings()
        expected = {'display.isolate': (True, False), 'display.viewport_curve': (False, True),
                    'mesh.preview_base': (False, False)}
        self.assertEqual({key for key, event in bindings.items() if event['type'] == 'ONE'}, set(expected))
        for key, (ctrl, alt) in expected.items():
            with self.subTest(key=key):
                self.assertEqual(bindings[key], dict(type='ONE', value='PRESS', ctrl=ctrl, alt=alt,
                                                     shift=False, oskey=False))


if __name__ == '__main__':
    unittest.main()
