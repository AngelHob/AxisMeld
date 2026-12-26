# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""0.1.14 additions only. No process, preset or blend file needed."""

from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import menubar_catalog, quad_references, workspace_menu_catalog
from axismeld.translations import ZH_HANS


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.evaluations = 0
        self.a = object()
        self.b = object()
        self.active = True
        self.group = []
        self.mesh = SimpleNamespace(
            axismeld_quad_reference_active=lambda: self.active,
            axismeld_quad_reference=lambda validate: self.a,
            axismeld_quad_reference_count=lambda: len(self.group),
            axismeld_quad_reference_at=lambda i, validate: self.group[i],
        )
        self.context = SimpleNamespace(space_data=self.mesh, evaluated_depsgraph_get=self.graph)

    def graph(self):
        self.evaluations += 1
        return 'graph'

    def test_no_group_preserves_single_and_grid(self):
        self.assertEqual(quad_references.resolve(self.context), ((self.a,), None))
        self.active = False
        self.assertEqual(quad_references.resolve(self.context, validate=True), ((), None))
        self.assertEqual(self.evaluations, 0)

    def test_missing_foreground_blocks_fallback_to_single_or_rear(self):
        self.group = [None, self.b]
        self.assertEqual(quad_references.resolve(self.context, validate=True), (None, 'graph'))
        self.assertEqual(self.evaluations, 1)

    def test_one_evaluation_per_ordered_group(self):
        self.group = [self.b, self.a]
        self.assertEqual(quad_references.resolve(self.context, validate=True, evaluate=True),
                         ((self.b, self.a), 'graph'))
        self.assertEqual(self.evaluations, 1)

    def test_size_change_during_evaluation_refuses_snapshot(self):
        self.group = [self.a]
        self.context.evaluated_depsgraph_get = lambda: self.group.clear()
        self.assertEqual(quad_references.resolve(self.context, validate=True), (None, None))

    def test_poll_relocates_after_reorder_without_evaluation_or_hover_scans(self):
        self.group = [None, self.b]
        calls = []

        def refresh(*, validate):
            calls.append(validate)
            self.group[0] = self.a

        self.mesh.axismeld_quad_references = refresh
        self.assertEqual(quad_references.resolve(self.context, evaluate=True), (None, 'graph'))
        self.assertEqual(calls, [])
        self.assertEqual(quad_references.resolve(self.context), ((self.a, self.b), None))
        self.assertEqual(quad_references.resolve(self.context), ((self.a, self.b), None))
        self.assertEqual(self.evaluations, 1)
        self.assertEqual(calls, [False])

    def test_poll_never_falls_back_after_refresh(self):
        self.group = [None, self.b]
        self.mesh.axismeld_quad_references = lambda validate: None
        self.assertEqual(quad_references.resolve(self.context), (None, None))
        self.mesh.axismeld_quad_references = lambda validate: self.group.clear()
        self.assertEqual(quad_references.resolve(self.context), (None, None))

    def test_linked_namesakes_and_conflicting_local_names_remain_selectable(self):
        def mesh(uid, name, library=None):
            return SimpleNamespace(session_uid=uid, data=SimpleNamespace(session_uid=uid + 10),
                                   name=name, name_full=name + (library or ''), library=library)

        objects = [mesh(1, 'Hull', ' [ref]'), mesh(2, 'Hull', ' [ref]'),
                   mesh(3, 'Hull'), mesh(4, 'Hull [ref]')]
        items = quad_references.search_choices(iter(objects))
        self.assertEqual(items['Hull'], (3, 13))
        self.assertEqual(items['Hull [ref]'], (4, 14))
        self.assertEqual(set(items.values()), {(i, i + 10) for i in range(1, 5)})

    def test_legacy_single_reader(self):
        del self.mesh.axismeld_quad_reference_count
        self.assertEqual(quad_references.resolve(self.context, evaluate=True), ((self.a,), 'graph'))


class CommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalog = workspace_menu_catalog.build_workspace_menubar()
        cls.routes = workspace_menu_catalog.routes(catalog)
        cls.modify = next(root for root in catalog['menus'] if root['id'] == 'common.modify')['children']
        cls.history = {key: spec for key, spec in menubar_catalog.SPECS.items() if key.startswith('mesh.history_')}

    def test_references_next_to_make_live(self):
        commands = [node.get('command') for node in self.modify]
        self.assertEqual(commands.index('snap.live_target') + 1, commands.index('snap.quad_references'))
        self.assertEqual(commands.count('snap.quad_references'), 1)
        self.assertEqual(self.routes['menubar.command.snap.quad_references'], ('Modify', 'Quad Draw References'))

    def test_history_separate_from_smart_and_native_commands(self):
        self.assertEqual(set(self.history), {'mesh.history_' + k for k in
                         ('enable', 'extrude', 'bevel', 'edit', 'store', 'session', 'clear')})
        for key, spec in self.history.items():
            self.assertEqual(self.routes['menubar.command.' + key], ('Edit Mesh', 'Construction History', spec.label))
            self.assertFalse(spec.replayable)
            self.assertEqual(spec.calls[0].modes, ('EDIT_MESH',))
            self.assertTrue(spec.calls[0].invoke)
            self.assertTrue(spec.calls[0].operator.startswith('mesh.axismeld_history_'))

    def test_storage_flag_is_explicit(self):
        for key, save in [('store', True), ('session', False)]:
            action = self.history['mesh.history_' + key].calls[0]
            self.assertEqual(action.operator, 'mesh.axismeld_history_store')
            self.assertEqual(dict(action.kwargs), {'save_in_file': save})

    def test_new_menu_and_shelf_labels_translated(self):
        for key in (*self.history, 'snap.quad_references'):
            spec = menubar_catalog.SPECS[key]
            for label in (spec.label, spec.difference, *spec.section):
                self.assertTrue(ZH_HANS[label] and not ZH_HANS[label].isascii(), label)


if __name__ == '__main__':
    unittest.main()
