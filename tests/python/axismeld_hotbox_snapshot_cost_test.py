# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Regression gates count work and compare bytes, never assert wall-clock timing."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import hotbox_catalog as catalog, hotbox_runtime as runtime


class SnapshotCost(unittest.TestCase):
    def setUp(self):
        # Isolate Blender-only bindings. Exercise the real catalog, settings, validator and serializer.
        for module, method in ((runtime.viewport_actions, 'insert_lists'), (runtime.hotbox_sets, 'insert'),
                               (runtime.hotbox_edit, 'insert'), (runtime.hotbox_tear, 'attach')):
            self.enterContext(patch.object(module, method, return_value=None))
        zones = runtime.hotbox_zones.attach
        self.enterContext(patch.object(runtime.hotbox_zones, 'attach', lambda ctx, *a: zones(None, *a)))
        self.enterContext(patch.object(runtime, '_next_generation', return_value=47))
        self.enterContext(patch.object(runtime, '_apply_runtime_capabilities', self.resolve))

    @staticmethod
    def resolve(context, menus, **kwargs):
        menus[0]['label'] = context
        return menus

    def test_one_validation_no_second_copy(self):
        for workflows in (True, False):
            with self.subTest(workflows=workflows), patch.object(
                    runtime, 'validate_snapshot', wraps=runtime.validate_snapshot) as validate, patch.object(
                    runtime, 'deepcopy', wraps=deepcopy) as clone:
                runtime.snapshot('A', include_workflows=workflows)
                self.assertEqual(validate.call_count, 1)
                self.assertEqual(clone.call_count, 0)

    def test_template_has_only_scalars_and_owned_children(self):
        first, second = catalog.default_catalog(), catalog.default_catalog()
        self.assertEqual(first, deepcopy(catalog._DEFAULT_CATALOG))
        pending = list(zip(catalog._DEFAULT_CATALOG, first, second, strict=True))
        while pending:
            template, a, b = pending.pop()
            for field, value in template.items():
                if field != 'children':
                    self.assertIn(type(value), (str, bool), field)
            self.assertEqual(len({id(template), id(a), id(b)}), 3)
            self.assertEqual(len({id(t['children']) for t in (template, a, b)}), 3)
            pending.extend(zip(template['children'], a['children'], b['children'], strict=True))
        with patch.object(catalog, 'deepcopy', wraps=deepcopy) as clone:
            self.assertEqual(catalog.default_catalog(), second)
            self.assertEqual(clone.call_count, 0)

    def test_exact_bytes_live_labels_and_settings(self):
        original = deepcopy(runtime._settings)
        encode = runtime.serialize_snapshot

        def old(document):
            return encode(runtime.make_snapshot(generation=document['generation'], settings=document['settings'],
                                                menus=document['menus']))

        for workflows, empty in ((True, False), (False, False), (False, True)):
            kwargs = dict(include_workflows=workflows, include_empty_rmb=empty)
            with patch.object(runtime, 'serialize_snapshot', old):
                reference = runtime.snapshot('One', **kwargs)
            self.assertEqual(runtime.snapshot('One', **kwargs), reference)
            self.assertEqual(json.loads(runtime.snapshot('Two', **kwargs))['menus'][0]['label'], 'Two')
        self.assertEqual(runtime._settings, original)

    def test_projected_tools_and_space(self):
        for key in ('tools.select', 'tools.move', 'tools.rotate', 'tools.scale'):
            data = json.loads(runtime.snapshot('key', direct_root=key, include_workflows=False))
            groups = {g['id']: g['children'] for g in data['menus'] if g['children']}
            self.assertEqual(set(groups), {'internal', 'center', key + '_menu', key + '.select_menu'} |
                             ({'tools.move.snap_menu'} if key == 'tools.move' else set()))
            self.assertEqual([m['id'] for m in groups['internal'][0]['children']], [key])
        full = runtime.snapshot('space')
        for page in ('@titles', 'common.file', 'modeling.mesh'):
            payload = runtime.snapshot('space', space_page=page)
            self.assertLess(len(payload), len(full) // 2)
            rows = {node['id']: node['children'] for group in json.loads(payload)['menus'][:4]
                    for node in group['children']}
            self.assertTrue(rows['views'])
            self.assertEqual(bool(rows['common.file']), page == 'common.file')

    def test_other_direct_pages_use_only_their_own_tree(self):
        for root in (runtime.CONVERSION_ROOT, runtime.HISTORY_ROOT, *runtime.mask_menu.TOOLS.values()):
            with patch.object(runtime, '_catalog_with_recent', side_effect=AssertionError):
                payload = runtime.snapshot('page', include_workflows=False, direct_root=root)
            groups = {g['id']: g['children'] for g in json.loads(payload)['menus'] if g['children']}
            self.assertEqual([r['id'] for r in groups['internal'][0]['children']], [root])
            self.assertEqual(runtime.CONVERSION_MENU in groups, root == runtime.CONVERSION_ROOT)

    def test_component_snapshots_only_resolve_reachable_rows(self):
        for empty in (False, True):
            template = catalog.default_catalog(include_empty_rmb=empty)
            original = next(n for n in template if n['id'] == 'internal')['children'][0]['children']
            ids = {'context.components', 'context.empty'} if empty else {'context.components'}
            expected = [n for n in original if n['id'] in ids]
            self.assertEqual(len(expected), len(ids))
            with patch.object(runtime, '_catalog_with_recent', side_effect=AssertionError):
                payload = runtime.snapshot('RMB', component_actions=True, include_workflows=False,
                                           include_empty_rmb=empty)
            groups = {n['id']: n['children'] for n in json.loads(payload)['menus']}
            self.assertEqual(groups['internal'][0]['children'], expected)
            self.assertEqual(groups['context.component_menu'],
                             next(n for n in template if n['id'] == 'context.component_menu')['children'])
            self.assertEqual([n['id'] for n in groups['center']], ['views'])
            self.assertFalse(groups['center'][0]['children'])
            self.assertEqual({k for k, v in groups.items() if v}, {'center', 'internal', 'context.component_menu'})

    def test_budget_retries_a_validated_document_only_for_components(self):
        encode = runtime.serialize_snapshot
        attempts = []

        def limited(document):
            attempts.append(document['generation'])
            payload = encode(document)
            if document['menus'][0]['label'] == 'Too many':
                raise runtime._SnapshotBudget('fixture')
            return payload

        def remove(menus):
            menus[0]['label'] = 'Reduced'
            return True

        with patch.object(runtime, 'serialize_snapshot', limited), patch.object(runtime.hotbox_materials, 'remove', remove):
            with self.assertRaises(runtime._SnapshotBudget):
                runtime.snapshot('Too many', include_workflows=False)
            payload = runtime.snapshot('Too many', include_workflows=False, component_actions=True)
            self.assertEqual(json.loads(payload)['menus'][0]['label'], 'Reduced')
            self.assertEqual(attempts, [47, 47, 47])

    def test_only_space_resolves_tools_and_budget_keeps_search(self):
        from types import SimpleNamespace as NS
        tools = runtime.toolbox_tools
        encode = runtime.serialize_snapshot
        view = NS(region=NS(width=1200), preferences=NS(system=NS(ui_scale=1)), mode='OBJECT',
                  workspace=NS(tools=NS(from_space_view3d_mode=lambda *args, **kwargs: None)))

        def limited(document):
            payload = encode(document)
            if 'Plugin tool' in payload:
                raise runtime._SnapshotBudget('fixture')
            return payload

        original = tools.insert_mode_menu
        with patch.object(tools, '_mode_source', return_value=('view', [('addon.test', 'Plugin tool')])) as source, \
                patch.object(tools, 'insert_mode_menu', lambda _, menus: original(view, menus)), \
                patch.object(runtime, 'serialize_snapshot', limited):
            runtime.snapshot('context', include_workflows=False)
            runtime.snapshot('empty', include_empty_rmb=True)
            source.assert_not_called()
            result = json.loads(runtime.snapshot('space'))
            source.assert_called_once_with(view)
        pane = next(node for node in result['menus'] if node['id'] == 'pane')
        menu = pane['children'][-1]
        self.assertEqual(menu['id'], tools.MODE_MENU)
        self.assertEqual([row['label'] for row in menu['children']], ['Search Tools in Current Mode'])

    def test_public_and_live_validation(self):
        value = runtime.make_snapshot(generation=1)
        other = runtime.make_snapshot(generation=1, settings=value['settings'], menus=value['menus'])
        other['menus'][0]['children'].clear()
        other['settings']['rows'].clear()
        self.assertTrue(value['menus'][0]['children'])
        self.assertTrue(value['settings']['rows'])
        value['menus'][0]['unknown'] = True
        with self.assertRaises(ValueError):
            runtime.serialize_snapshot(value)
        with self.assertRaises(ValueError):
            runtime.make_snapshot(generation=1, menus=value['menus'])
        with self.assertRaises(ValueError):
            runtime.snapshot(123)


if __name__ == '__main__':
    unittest.main()
