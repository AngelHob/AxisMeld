# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Host-free fault injection for the native Maya configuration save guard.

The adapter owns the actual validation and callback lifecycle. The fake host
exposes inert values and notifications only. Its writer cannot open a file.
Run with python -B -I axismeld_maya_config_test.py [--exchange DIRECTORY].
"""
import argparse
import importlib
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch


UI = 'uiConfigurationScriptNode'
TIME = 'sceneConfigurationScriptNode'
EXCHANGE = Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/exchange'


def adapter(directory):
    directory = directory.resolve(strict=True)
    # A candidate overlay need not carry the unchanged I/O module.
    with patch.dict(sys.modules, {'maya_worker': SimpleNamespace(_write=None)}):
        sys.path.insert(0, str(directory))
        try:
            result = importlib.import_module('maya_direct')
            if Path(result.__file__).resolve().parent != directory:
                raise ImportError('Unexpected Maya adapter path')
            return result
        finally:
            sys.path.pop(0)


class Plug:
    def __init__(self, node, value):
        self.node = node
        self.value = value
        self.isLocked = self.isConnected = self.fail_write = False
        self.writes = []

    def asString(self):
        return self.value

    def asInt(self):
        return self.value

    def setString(self, value):
        self.writes.append(value)
        if self.isLocked or self.isConnected or self.fail_write:
            raise RuntimeError('blocked plug')
        # Re-enter before the replacement can be observed. A missing recursion
        # guard would attempt another write even if equal values are ignored.
        if len(self.writes) > 1:
            raise RuntimeError('recursive write')
        self.node.host.notify(self)
        self.value = value


class Node:
    def __init__(self, host, name, kind):
        self.host = host
        self.typeName = 'script'
        self.isFromReferencedFile = self.isLocked = False
        self.uid = name + '-original'
        self.fields = {k: Plug(self, v) for k, v in (
            ('before', name + '-before'), ('after', name + '-after'), ('scriptType', kind), ('sourceType', 0))}

    def uuid(self):
        return SimpleNamespace(asString=lambda: self.uid)

    def findPlug(self, key, _networked):
        return self.fields[key]


class Host:
    kAttributeSet = 8

    def __init__(self):
        self.nodes = {UI: Node(self, UI, 3), TIME: Node(self, TIME, 6)}
        self.registered = []
        self.removed = []
        self.live = {}
        self.notifications = 0
        self.fail_second = False
        self.om = SimpleNamespace(MSelectionList=lambda: self, MFnDependencyNode=lambda n: n,
                                  MNodeMessage=self, MMessage=self)

    def objExists(self, name):
        return name in self.nodes

    def add(self, name):
        return SimpleNamespace(getDependNode=lambda index: [self.nodes[name]][index])

    def addAttributeChangedCallback(self, node, callback, data):
        if self.fail_second and self.registered:
            raise RuntimeError('second registration')
        handle = len(self.registered) + 1
        self.live[handle] = node, callback, data
        self.registered.append(handle)
        return handle

    def removeCallback(self, handle):
        del self.live[handle]
        self.removed.append(handle)

    def notify(self, plug, mask=kAttributeSet):
        for node, callback, data in self.live.values():
            if node is plug.node:
                self.notifications += 1
                callback(mask, plug, None, data)


class ConfigurationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.direct = adapter(EXCHANGE)

    def setUp(self):
        self.h = Host()
        self.records = self.direct._configuration(self.h, self.h.om)

    def tearDown(self):
        self.assertFalse(self.h.live)
        self.assertCountEqual(self.h.removed, self.h.registered)

    def write(self, save):
        def writer(cmds, mel, path):
            self.assertIs(cmds, self.h)
            self.assertIsNone(mel)
            self.assertEqual(path, 'unused.ma')
            self.assertEqual(len(self.h.live), len(self.records))
            save()

        with patch.object(self.direct.worker, '_write', writer):
            self.direct._write_patch(self.h, self.h.om, 'unused.ma', self.records)

    def test_protected_nodes_and_plugs(self):
        for name in (UI, TIME):
            for attr, value in [('typeName', 'network'), ('isLocked', True), ('isFromReferencedFile', True)]:
                with self.subTest(name=name, attr=attr):
                    host = Host()
                    setattr(host.nodes[name], attr, value)
                    with self.assertRaises(ValueError):
                        self.direct._configuration(host, host.om)
            for key in ('before', 'after', 'sourceType', 'scriptType'):
                for flag in ('isLocked', 'isConnected'):
                    with self.subTest(name=name, key=key, flag=flag):
                        host = Host()
                        setattr(host.nodes[name].fields[key], flag, True)
                        with self.assertRaises(ValueError):
                            self.direct._configuration(host, host.om)
            host = Host()
            host.nodes[name].fields['scriptType'].value = 6 if name == UI else 3
            with self.assertRaises(ValueError):
                self.direct._configuration(host, host.om)

    def test_normal_and_recursive_notifications(self):
        self.assertEqual(self.records, {k: (k + '-original', k + '-before', k + '-after', 0) for k in (UI, TIME)})

        def save():
            for node in self.h.nodes.values():
                plug = node.fields['before']
                plug.value = 'batch-default'
                self.h.notify(plug, 1)
                self.h.notify(node.fields['after'])
                self.assertEqual(plug.writes, [])
                self.h.notify(plug, self.h.kAttributeSet | 1)
                self.assertEqual(len(plug.writes), 1)
                self.assertEqual(node.fields['after'].writes, [])

        self.write(save)
        self.assertEqual(self.h.notifications, 8)
        self.assertEqual(self.direct._configuration(self.h, self.h.om), self.records)

    def test_second_registration_fails(self):
        self.h.fail_second = True
        with self.assertRaisesRegex(RuntimeError, 'second registration'):
            self.write(lambda: self.fail('save after registration failure'))
        self.assertEqual(self.h.removed, [1])

    def test_save_error_after_notification(self):
        def save():
            plug = self.h.nodes[TIME].fields['before']
            plug.value = 'batch-default'
            self.h.notify(plug)
            raise OSError('save interrupted')

        with self.assertRaisesRegex(OSError, 'save interrupted'):
            self.write(save)
        self.assertEqual(len(self.h.removed), 2)
        self.assertEqual(self.direct._configuration(self.h, self.h.om), self.records)

    def test_unnotified_overwrite(self):
        with self.assertRaises(RuntimeError):
            self.write(lambda: setattr(self.h.nodes[UI].fields['before'], 'value', 'lost'))
        self.assertEqual(len(self.h.removed), 2)

    def test_identity_and_field_mismatch(self):
        for name in (UI, TIME):
            for field in ('uuid', 'after', 'sourceType', 'missing'):
                with self.subTest(node=name, field=field):
                    host = Host()
                    node = host.nodes[name]
                    if field == 'uuid':
                        node.uid = 'different-id'
                    elif field == 'missing':
                        del host.nodes[name]
                    else:
                        node.fields[field].value = 1 if field == 'sourceType' else 'changed'
                    with self.assertRaises(RuntimeError):
                        self.direct._verify_configuration(host, host.om, self.records)

    def test_after_changed_during_save(self):
        def save():
            plug = self.h.nodes[TIME].fields['after']
            plug.value = 'changed'
            self.h.notify(plug)
            self.assertEqual(plug.writes, [])

        with self.assertRaises(RuntimeError):
            self.write(save)
        self.assertEqual(len(self.h.removed), 2)

    def test_id_changed_before_save(self):
        self.h.nodes[UI].uid = 'replacement'
        with self.assertRaises(RuntimeError):
            self.write(lambda: self.fail('saved a different node'))
        self.assertEqual(self.h.registered, [])

    def test_callback_failure_latched_even_after_external_repair(self):
        for flag in ('isLocked', 'isConnected', 'fail_write'):
            with self.subTest(flag=flag):
                plug = self.h.nodes[UI].fields['before']
                plug.writes.clear()

                def save():
                    previous = plug.value
                    plug.value = 'batch-default'
                    setattr(plug, flag, True)
                    self.h.notify(plug)
                    self.assertEqual(plug.writes, [previous] if flag == 'fail_write' else [])
                    setattr(plug, flag, False)
                    plug.value = previous

                with self.assertRaises(RuntimeError):
                    self.write(save)
                self.assertFalse(self.h.live)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exchange', type=Path, default=EXCHANGE)
    args, remaining = parser.parse_known_args()
    EXCHANGE = args.exchange
    unittest.main(argv=[sys.argv[0], *remaining])
