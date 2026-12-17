# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Host-free Max set adapter checks. Run with python -B -I this_file.py [--exchange DIRECTORY]."""

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest


EXCHANGE = Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/exchange'
LABEL = '部件 "A" (12)'


def load(directory):
    spec = importlib.util.spec_from_file_location('max_named_sets', directory / 'max_named_sets.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if __name__ == '__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--exchange', type=Path, default=EXCHANGE)
    options, remaining = parser.parse_known_args()
    EXCHANGE = options.exchange

adapter = load(EXCHANGE)


def members(*keys):
    return [dict(id=str(key), domain='OBJECT', items=[]) for key in keys]


def new(name, *keys):
    return dict(id='', name=name, members=members(*keys))


def payload(*groups):
    return dict(quickSetsVersion=1, quickSets=list(groups))


def indexed(rows, index):
    if index < 1:
        raise AssertionError('Expected a one-based Max index')
    return rows[index - 1]


class Runtime:
    """An indexed scene, including rows not representable in the exchange format."""

    XRefObject = object()

    def __init__(self):
        self.nodes = {str(i): SimpleNamespace(handle=i, name='Same', reference=None)
                      for i in (2, 7, 10, 15, 22)}
        a, b, c, d, e = self.nodes.values()
        self.rows = [('Core', (b, c, a)), ('core', (e,)), ('Empty', ()), ('Other', (d, b))]
        self.selection = (e, a)
        self.maxOps = SimpleNamespace(getNodeByHandle=lambda key: self.nodes.get(str(key)))
        self.calls = []

    @staticmethod
    def isValidNode(node):
        return getattr(node, 'valid', True)

    @staticmethod
    def Array(*nodes):
        return nodes

    def getNumNamedSelSets(self):
        return len(self.rows)

    def getNamedSelSetName(self, i):
        return indexed(self.rows, i)[0]

    def getNamedSelSetItemCount(self, i):
        return len(indexed(self.rows, i)[1])

    def getNamedSelSetItem(self, i, j):
        return indexed(indexed(self.rows, i)[1], j)

    def isSceneXrefNode(self, node):
        return node.reference == 'scene'

    def isKindOf(self, node, kind):
        if kind is not self.XRefObject:
            raise AssertionError(kind)
        return node.reference == 'object'

    def execute(self, code):
        # Dispatch fixed functions only. Never evaluate text or inject labels.
        if LABEL in code:
            raise AssertionError(code)
        if code.startswith('(fn amRenameSet '):
            return self.rename
        if code.startswith('(fn amPutSet '):
            return self.put
        raise AssertionError(code)

    def rename(self, old, name):
        self.calls.append(('rename', old, name))
        i = next(i for i, row in enumerate(self.rows) if row[0] == old)
        self.rows[i] = name, self.rows[i][1]
        return True

    def put(self, name, nodes):
        self.calls.append(('put', name, tuple(node.handle for node in nodes)))
        for i, row in enumerate(self.rows):
            if row[0] == name:
                self.rows[i] = name, nodes
                break
        else:
            self.rows.append((name, nodes))
        return True


class NamedSetsTest(unittest.TestCase):
    def setUp(self):
        self.rt = Runtime()
        self.native = adapter.snapshot(self.rt)
        self.group, self.lower, self.other = adapter.read(self.rt, self.rt.nodes.values(), set())

    def reject(self, reason, data, *, mapping=None, patch=True, native=None):
        before = adapter.snapshot(self.rt)
        selection = tuple(n.handle for n in self.rt.selection)
        with self.assertRaisesRegex(ValueError, reason + '$'):
            adapter.apply(self.rt, data, self.rt.nodes if mapping is None else mapping,
                          before if native is None else native, patch=patch)
        self.assertEqual(self.rt.calls, [])
        self.assertEqual(adapter.snapshot(self.rt), before)
        self.assertEqual(tuple(n.handle for n in self.rt.selection), selection)

    def test_read_complete_or_skip(self):
        nodes = self.rt.nodes
        nodes['15'].reference = 'scene'
        nodes['22'].reference = 'object'
        self.rt.rows.extend([('Bad ', (nodes['2'],)), ('Missing', (nodes['2'], None)),
                             ('Twice', (nodes['2'],) * 2), ('Double', (nodes['2'],)),
                             ('Double', (nodes['7'],)), ('Absent', (SimpleNamespace(handle=42),))])
        warnings = set()
        self.assertEqual(adapter.read(self.rt, nodes.values(), warnings), [self.group])
        self.assertEqual(self.group['members'], members(10, 2, 7))
        canonical = json.dumps(members(10, 2, 7), sort_keys=True, separators=(',', ':')).encode()
        self.assertEqual(self.group['sourceHash'], sha256(canonical).hexdigest())
        self.assertTrue(self.group['id'].startswith('max-set:'))
        for label, reason in [('core', 'REFERENCE'), ('Other', 'REFERENCE'), ('Empty', 'EMPTY'),
                              ('Double', 'NAME'), ('Absent', 'MEMBERS'), ('Missing', 'MEMBERS'),
                              ('Twice', 'MEMBERS')]:
            self.assertTrue(any(label in w and w.endswith(f'({reason})') for w in warnings), warnings)

    def test_invalid_node_and_reused_handle_are_never_adopted(self):
        class StaleNode:
            @property
            def handle(self):
                raise RuntimeError('Native wrapper has expired')

        for invalid in (StaleNode(), SimpleNamespace(handle=7, valid=False),
                        SimpleNamespace(handle=7, name='Wrong')):
            self.rt.rows.append(('Damaged', (invalid,)))
            warnings = set()
            found = adapter.read(self.rt, self.rt.nodes.values(), warnings)
            self.assertEqual(found, [self.group, self.lower, self.other])
            self.assertTrue(any('Damaged' in w and 'MEMBERS' in w for w in warnings))
            with self.assertRaisesRegex(ValueError, 'INVALID_NODE$'):
                adapter.snapshot(self.rt)
            self.rt.rows.pop()

    def test_identity_includes_host_order(self):
        name, nodes = self.rt.rows[0]
        self.rt.rows[0] = name, nodes[::-1]
        changed = adapter.read(self.rt, self.rt.nodes.values(), set())[0]
        self.assertEqual(changed['members'], self.group['members'])
        self.assertEqual(changed['sourceHash'], self.group['sourceHash'])
        self.assertNotEqual(changed['id'], self.group['id'])
        self.reject('SOURCE', payload(self.group))

    def test_plan_rejected_before_any_write(self):
        first = new('Pending', 2)
        for reason, bad in [
                ('SOURCE', dict(self.group, id=self.other['id'] + '0')),
                ('MEMBERS_CHANGED', dict(self.group, sourceName='core')),
                ('MEMBERS_CHANGED', dict(self.group, sourceHash=self.other['sourceHash'])),
                ('SOURCE', dict(self.group, id='', name='Alias')),
                ('NAME_CONFLICT', dict(self.group, name='core')),
                ('NAME_CONFLICT', new('Empty', 2)),
                ('NAME_CONFLICT', new('Pending', 7)),
                ('NAME_CONFLICT', new('Core', 7)),
                ('EMPTY', new('Blank')),
                ('EMPTY', new(' Trailing', 2)),
                ('REFERENCE', new('Duplicate', 2, 2)),
                ('NODE', new('Unknown', 44)),
                ('NODE', dict(self.group, members=[dict(id='7', domain='EDGE', items=[2])])),
                ('NODE', dict(self.group, members=[dict(id='7', domain='OBJECT', items=[1])]))]:
            with self.subTest(reason=reason, bad=bad):
                self.reject(reason, payload(first, bad))
        self.reject('SOURCE', payload(self.group, dict(self.group, name='Changed')))
        self.reject('SOURCE', payload(self.group), patch=False)
        self.reject('NAME_CONFLICT', payload(dict(self.group, name='Moved'), new('Core', 7)))
        self.rt.rows.append(('Core', (self.rt.nodes['2'],)))
        self.reject('SOURCE', payload(self.group))

    def test_scope_and_references_include_removed_members(self):
        updated = payload(dict(self.group, members=members(2, 10, 15)))
        nodes = self.rt.nodes
        self.reject('AMBIGUOUS_NODE', updated, mapping=dict(nodes, alias=nodes['7']))
        self.reject('REFERENCE', updated, mapping={k: n for k, n in nodes.items() if k != '7'})
        for key, kind in [('7', 'scene'), ('15', 'object')]:
            with self.subTest(key=key):
                nodes[key].reference = kind
                self.reject('REFERENCE', updated)
                nodes[key].reference = None

    def test_protocol_and_stale_native_state(self):
        for key in ('quickSetMeshes', 'isolateSets', 'isolateSetsVersion'):
            self.reject('DOMAIN', {key: []})
        for data in (dict(quickSets=[]), dict(quickSetsVersion=True, quickSets=[]),
                     dict(quickSetsVersion=1), dict(quickSetsVersion=1, quickSets={})):
            self.reject('VERSION', data)
        self.assertEqual(adapter.apply(self.rt, {}, {}, self.native, patch=True), self.native)
        self.rt.rows.reverse()
        self.reject('SOURCE_CHANGED', payload(new('Later', 7)), native=self.native)

    def test_order_case_and_rename_only(self):
        requested = payload(dict(self.group, name=LABEL, members=members(15, 2, 22, 7)),
                            dict(self.other, name='Moved'), new('Added', 10))
        expected = ((LABEL, ('7', '2', '15', '22')), ('core', ('22',)), ('Empty', ()),
                    ('Moved', ('15', '7')), ('Added', ('10',)))
        self.assertEqual(adapter.apply(self.rt, requested, self.rt.nodes, self.native, patch=True), expected)
        self.assertEqual(self.rt.calls, [('rename', 'Core', LABEL), ('put', LABEL, (7, 2, 15, 22)),
                                         ('rename', 'Other', 'Moved'), ('put', 'Added', (10,))])
        self.assertEqual(tuple(n.handle for n in self.rt.selection), (22, 2))
        adapter.verify(self.rt, expected)
        self.rt.rows[0] = LABEL, self.rt.rows[0][1][::-1]
        with self.assertRaisesRegex(ValueError, 'REOPEN$'):
            adapter.verify(self.rt, expected)

    def test_host_failure_or_false_success_blocks_publication(self):
        for reason in ('RENAME', 'UPDATE', 'WRITE', 'SELECTION_CHANGED'):
            with self.subTest(reason=reason):
                rt = Runtime()
                if reason == 'RENAME':
                    rt.rename = lambda old, name: False
                elif reason == 'UPDATE':
                    rt.put = lambda name, nodes: False
                elif reason == 'WRITE':
                    rt.put = lambda name, nodes: True
                else:
                    put = rt.put

                    def mutate_selection(name, nodes):
                        rt.selection = rt.selection[::-1]
                        return put(name, nodes)

                    rt.put = mutate_selection
                data = payload(dict(self.group, name='Moved', members=members(7)))
                with self.assertRaisesRegex(ValueError, reason + '$'):
                    adapter.apply(rt, data, rt.nodes, self.native, patch=True)


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0], *remaining])
