# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from types import SimpleNamespace
from unittest.mock import Mock, patch
from axismeld import mcp_dispatch as api
from axismeld.mcp_bridge import ContextUnavailable


class DispatchTest(unittest.TestCase):
    def setUp(self):
        self.context = SimpleNamespace(area=SimpleNamespace(type='VIEW_3D'), mode='OBJECT',
                                       selected_objects=[], active_object=None)
        self.op = Mock(return_value={'FINISHED'})
        self.op.poll.return_value = True
        self.rna = SimpleNamespace(properties={})
        resolver = patch.object(api.mcp_catalog, '_resolve', return_value=(self.rna, self.op))
        resolver.start()
        self.addCleanup(resolver.stop)

    def call(self, name, *, access='EDIT', **kwargs):
        return api.dispatch(self.context, 'operator', dict(path='bpy.ops.' + name, **kwargs), access)

    def test_access_is_local(self):
        for key in ('full', 'edit', 'access', 'token', 'permission', 'action'):
            with self.assertRaises((PermissionError, ValueError)):
                self.call('mesh.select_all', access='READ', kwargs={key: True})
        with self.assertRaises(PermissionError):
            self.call('wm.save_mainfile')
        with self.assertRaises(PermissionError):
            self.call('object.axismeld_object_modeling_action', kwargs={'command': 'file.open'})
        with self.assertRaises(PermissionError):
            api.dispatch(self.context, 'python', {'code': 'result = 1'}, 'EDIT')
        self.op.poll.assert_not_called()
        self.op.assert_not_called()

    def test_registered_target_and_state(self):
        command = 'object.modeling_soften_edges'
        with self.assertRaises(ContextUnavailable):
            self.call('object.axismeld_object_modeling_action', kwargs={'command': command}, undo=True)
        self.context.selected_objects = [SimpleNamespace(type='MESH')]
        state = self.call('object.axismeld_object_modeling_action', kwargs={'command': command}, undo=True)
        self.op.assert_called_once_with('EXEC_DEFAULT', True, command=command)
        self.assertEqual(state['state'], ['FINISHED'])
        self.op.return_value = {'CANCELLED'}
        self.assertEqual(self.call('mesh.select_all')['state'], ['CANCELLED'])

    def test_poll_false_and_bad_control_arguments(self):
        self.op.poll.return_value = False
        with self.assertRaises(ContextUnavailable):
            self.call('mesh.subdivide')
        for kwargs in ({'undo': 1}, {'execution': 'bogus'}, {'kwargs': []}, {'context': {}}):
            with self.assertRaises(ValueError):
                self.call('mesh.subdivide', **kwargs)
        self.op.assert_not_called()

    def test_unknown_authorizations_never_run(self):
        for access in (True, 'edit', '', None):
            with self.assertRaises(PermissionError):
                self.call('object.mode_set', access=access)
        self.op.assert_not_called()


if __name__ == '__main__':
    unittest.main()
