# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Complete first-party catalog coverage without changing canonical identifiers."""
from copy import deepcopy
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld import translations
from axismeld.commands import COMMANDS
from axismeld.hotbox_catalog import default_catalog
from axismeld.workspace_menu_catalog import build_workspace_menubar


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node.get('children', ()))


class TranslationCatalogTests(unittest.TestCase):
    def test_maya_tool_and_modeling_captions_keep_their_own_context(self):
        zh = translations.TRANSLATIONS['zh_HANS']
        for label, expected in (('Multi-Cut', '多切割'), ('Quad Draw', '四边形绘制'),
                                ('Quad Draw Tool', '四边形绘制工具'), ('Select Tool', '选择工具'),
                                ('Move Tool', '移动工具'), ('Rotate Tool', '旋转工具'), ('Scale Tool', '缩放工具')):
            self.assertEqual(zh['*', label], expected)
        for label, expected in (('Snap', '捕捉'), ('Parent', '父对象'), ('Object', '对象'),
                                ('Normal', '法线'), ('Clear Selection', '清除选择')):
            self.assertEqual(zh['AxisMeld Maya Tool', label], expected)
        self.assertEqual(zh['AxisMeld Maya', 'Combine'], '结合')
        self.assertEqual(zh['AxisMeld Maya', 'Object Mode'], '对象模式')
        self.assertNotIn(('AxisMeld Maya', 'Parent'), zh)
        self.assertEqual(zh['*', 'Parent'], '父级')
        self.assertEqual(zh['*', 'Combine'], '合并')
        self.assertNotIn('多重切割', ''.join(translations.ZH_HANS.values()))

    def test_active_multi_cut_labels_and_copy_boundaries(self):
        zh = translations.TRANSLATIONS['zh_HANS']
        self.assertEqual(zh['*', 'Knife (Multi-Cut Adaptation)'], '多切割')
        self.assertEqual(zh['*', 'Finish or cancel the active cut first'], '请先确认或取消当前的多切割。')
        self.assertIn('工作区', zh['*', 'Finish or cancel the active cut before switching to this workspace'])
        self.assertIn('库覆盖', zh['*', 'Cannot duplicate linked or overridden edit meshes'])
        self.assertIn('副本', zh['*', 'Duplicate is outside the current view layer'])
        self.assertIn('重新', zh['*', 'Isolated geometry changed, restart the cut'])
        self.assertIn('选择集', zh['*', 'Objects duplicated, but set identities could not be updated'])

    def test_maya_context_overrides_cover_known_current_and_legacy_labels(self):
        from axismeld import translations_maya
        nodes = list(walk(default_catalog()))
        # Keep the old labels translatable for saved menus. A further disappearance
        # or a return to an old caption must still be reviewed explicitly.
        legacy_tools = {
            'Along Normals', 'Discrete Move', 'Discrete Rotate', 'Edge Slide', 'Live Object Axis',
            'Normal', 'Prevent Negative Scale', 'Selection', 'Set To Edge', 'Set To Face',
            'Set To Object', 'Set To Point', 'Set to Component', 'Snap Scale',
        }
        legacy_menus = {
            'Even Anchor Tangents', 'Lighting', 'Lock Normals', 'Project Curve on mesh',
            'Retopologize', 'Shading', 'Spherical Harmonics', 'Split Mesh with Projected Curve',
            'Split mesh with projected curve', 'Subdiv Proxy', 'Unlock Normals', 'Zero Pivot',
        }
        for prefixes, overrides, legacy in (
                (('tools.',), translations_maya.TOOL_LABELS, legacy_tools),
                (('context.', 'maya.', 'm3.'), translations_maya.MENU_LABELS, legacy_menus)):
            actual = {node['label'] for node in nodes if node['id'].startswith(prefixes)}
            self.assertEqual(overrides.keys() - actual, legacy)
        extensions = next(n for n in nodes if n['id'] == 'internal.blender')
        blender_labels = {n['label'] for n in walk(extensions['children']) if n['id'].startswith('m3.')}
        self.assertFalse(blender_labels & translations_maya.MENU_LABELS.keys())

    def test_property_routes_and_unavailable_reasons_are_bilingual(self):
        from axismeld.menubar_actions import ACTIONS
        from axismeld import property_navigation
        sources = {'Blender Object Properties', 'Object Transform Properties', 'Modifier Properties',
                   'Show the active selected object in an existing Properties editor',
                   'Show native modifiers in an existing Properties editor'}
        sources.update(property_navigation.REASONS.values())
        sources.update(ACTIONS[key]['reason'] for key in
                       ('properties.object_transform', 'properties.modifier'))
        self.assertEqual(sorted(sources - translations.ZH_HANS.keys()), [])

    def test_item_navigation_uses_the_native_chinese_tab_caption(self):
        from axismeld import property_navigation
        from axismeld.menubar_actions import ACTIONS
        for source in (property_navigation.REASONS['channel_only'],
                       ACTIONS['properties.channel']['reason'],
                       'Switch between active object or bone properties and the 3D View Item sidebar'):
            self.assertIn('条目', translations.ZH_HANS[source])

    def test_every_fixed_hotbox_menu_recent_caption_and_explanation_has_a_translation(self):
        catalogs = [default_catalog(include_empty_rmb=True), build_workspace_menubar()['menus']]
        before = deepcopy(catalogs)
        sources = {command.label for command in COMMANDS.values()}
        for catalog in catalogs:
            for node in walk(catalog):
                sources.update(node[field] for field in ('label', 'reason') if node.get(field))
                if node.get('options', {}).get('reason'):
                    sources.add(node['options']['reason'])
        self.assertEqual(sorted(sources - translations.ZH_HANS.keys()), [])
        self.assertEqual(catalogs, before)

    def test_source_fallbacks_are_explicit_and_templates_keep_their_arguments(self):
        for source, target in translations.ZH_HANS.items():
            with self.subTest(source=source):
                self.assertTrue(source and target)
                self.assertNotIn('TODO', target)
                self.assertEqual(re.findall(r'%(?:\([^)]+\))?[sdif]', source),
                                 re.findall(r'%(?:\([^)]+\))?[sdif]', target))
                if source in translations.TECHNICAL_TERMS:
                    self.assertEqual(target, translations.TECHNICAL_TERMS[source])
                elif source in translations.UNCHANGED:
                    self.assertEqual(source, target)
                else:
                    self.assertRegex(target, r'[\u3400-\u9fff]')

    def test_two_language_install_list_retains_saved_preference_ids(self):
        entries = [line.split(':')[:3] for line in
                   (ROOT / 'release/datafiles/axismeld/languages').read_text(encoding='utf-8').splitlines()
                   if line and not line.startswith('#')]
        self.assertEqual([(entry[0], entry[2]) for entry in entries], [('1', 'en_US'), ('13', 'zh_HANS')])

    def test_chinese_dictionary_is_registered_in_native_label_and_operator_contexts(self):
        self.assertEqual(set(translations.TRANSLATIONS), {'zh_HANS'})
        for source, target in translations.ZH_HANS.items():
            for context in ('*', 'Operator', 'AxisMeld'):
                self.assertEqual(translations.TRANSLATIONS['zh_HANS'][context, source], target)


if __name__ == '__main__':
    unittest.main()
