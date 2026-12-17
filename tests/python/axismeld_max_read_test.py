# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the Max read worker's batch and retry boundaries without starting a host."""
from contextlib import nullcontext
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch


WORKER = Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/exchange/max_direct.py'


def worker(rt):
    pymxs = NS(runtime=rt, animate=nullcontext, attime=nullcontext, redraw=nullcontext, byref=lambda x: x)
    named_sets = NS(read=lambda runtime, nodes, warnings: [])
    spec = importlib.util.spec_from_file_location('max_direct', WORKER)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, pymxs=pymxs, max_named_sets=named_sets):
        spec.loader.exec_module(module)
    return module


class Runtime:
    units = NS(SystemType='centimeters', SystemScale=1)
    animationRange = NS(start=NS(frame=0), end=NS(frame=0))
    frameRate = 30
    XRefObject = object()

    def __init__(self, fault):
        self.fault = fault
        self.nodes = [NS(handle=h, name='duplicate', modifiers=[], baseObject=object(),
                         isAnimated=False, isHidden=False, isFrozen=False) for h in (17, 42)]
        self.other = object()
        self.modPanel = NS(getCurrentObject=lambda: self.current, setCurrentObject=self.set_current)
        self.batch_reads = []
        self.singles = []
        self.deleted = []

    def clearSelection(self):
        self.selection = []

    def execute(self, command):
        assert command in ('max create mode', 'max modify mode')

    def Array(self, *nodes):
        return list(nodes)

    def select(self, nodes):
        self.selection = [nodes] if not isinstance(nodes, list) else nodes[::-1]
        if len(self.selection) > 1:
            if self.fault == 'shrink':
                self.selection.pop()
            elif self.fault == 'swap':
                self.selection[-1] = NS(handle=99, name='duplicate')

    def Edit_Normals(self):
        def count(*, node):
            if mod.shared:
                self.batch_reads.append(node.handle)
                if self.fault == 'second' and node is self.nodes[1]:
                    raise RuntimeError('lost normal context')
            return 1

        def normal(key, *, node):
            assert key[0] == node.handle
            return [node.handle, key[1], int(mod.shared)]

        # Label each corner with its owner and the read path. A mixed batch must never escape.
        mod = NS(getNumFaces=count, getNormalID=lambda face, corner, *, node: (node.handle, corner),
                 getNormal=normal)
        return mod

    def addModifier(self, nodes, mod):
        assert all(not n.modifiers for n in self.nodes), 'retry before cleanup'
        self.current = mod
        mod.shared = isinstance(nodes, list)
        if not mod.shared:
            self.singles.append(nodes.handle)
            nodes.modifiers.append(mod)
            return
        nodes[0].modifiers.append(mod)
        if self.fault == 'partial':
            return
        if self.fault == 'raised':
            raise RuntimeError('incomplete installation')
        nodes[1].modifiers.append(mod)
        if self.fault == 'foreign':
            nodes[0].modifiers.append(self.other)
        if self.fault == 'panel':
            self.current = self.other

    def set_current(self, mod):
        assert not mod.shared and mod is self.current

    def deleteModifier(self, node, mod):
        assert node.modifiers == [mod] and mod is not self.other
        self.deleted.append(node.handle)
        node.modifiers.remove(mod)


class MaxReadTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.job = self.root / 'job.json'
        self.job.write_text('{}', encoding='utf8')

    def read(self, rt, payload):
        def defer(node, scale, table, warnings, deferred):
            mesh = dict(faces=[[0, 1, 2]])
            deferred.append((node, mesh, None))
            return dict(id=node.handle, mesh=mesh)

        api = worker(rt)
        warnings = set()
        with patch.object(api, '__file__', str(self.root / 'max_direct.py')), \
                patch.object(api, '_read_node', defer), patch.object(api, '_mesh_normals', lambda values, offset: values):
            api._read(rt.nodes, payload, warnings)
        self.assertFalse(warnings)
        return json.loads(payload.read_text(encoding='utf8'))['nodes']

    def test_shared_or_full_retry(self):
        for fault in ('none', 'shrink', 'swap', 'partial', 'raised', 'panel', 'second'):
            with self.subTest(fault=fault):
                rt = Runtime(fault)
                records = self.read(rt, self.root / (fault + '.json'))
                self.assertEqual(rt.batch_reads, [17, 42] if fault in ('none', 'second') else [])
                self.assertEqual(rt.singles, [] if fault == 'none' else [17, 42])
                self.assertTrue(all(not n.modifiers for n in rt.nodes))
                self.assertEqual([r['id'] for r in records], [17, 42])
                for r in records:
                    self.assertEqual(r['mesh']['normals'], [[r['id'], i, int(fault == 'none')] for i in (1, 2, 3)])

    def test_uncertain_stack_aborts_after_cleaning_other_nodes(self):
        rt = Runtime('foreign')
        payload = self.root / 'transfer.json'
        with self.assertRaises(RuntimeError):
            self.read(rt, payload)
        self.assertEqual(rt.nodes[0].modifiers, [rt.current, rt.other])
        self.assertEqual(rt.nodes[1].modifiers, [])
        self.assertEqual(rt.deleted, [42])
        self.assertFalse(rt.singles or rt.batch_reads or payload.exists())
        self.assertFalse(worker(rt)._read_normal_batch([(n, {}, None) for n in rt.nodes]))
        self.assertEqual(rt.deleted, [42])

    def test_eligibility(self):
        rt = Runtime('none')
        api = worker(rt)
        node = rt.nodes[0]
        rt.isSceneXrefNode = lambda n: False
        rt.isKindOf = lambda n, kind: False
        rt.instanceMgr = NS(getInstances=lambda n, out: (1, [n]))
        self.assertTrue(api._eligible(node))
        for key in ('isHidden', 'isFrozen', 'isAnimated'):
            with patch.object(node, key, True):
                self.assertFalse(api._eligible(node))
        for key in ('isSceneXrefNode', 'isKindOf'):
            with patch.object(rt, key, return_value=True):
                self.assertFalse(api._eligible(node))
        rt.instanceMgr.getInstances = lambda n, out: (2, rt.nodes)
        self.assertFalse(api._eligible(node))
        del rt.instanceMgr
        self.assertFalse(api._eligible(node))

    def test_private_progress(self):
        api = worker(Runtime('none'))
        progress = self.root / 'progress.json'
        pending = self.root / 'progress.tmp'
        with patch.object(api, '__file__', str(self.root / 'max_direct.py')), patch.dict(os.environ), \
                patch.object(api, 'time', NS(monotonic=lambda: 10.0)):
            key = 'AXISMELD_EXCHANGE_JOB'
            os.environ.pop(key, None)
            api._progress('START')
            os.environ[key] = str(self.root / 'other.json')
            api._progress('LOAD')
            self.assertFalse(progress.exists() or pending.exists())
            os.environ[key] = str(self.job)
            api._progress('NORMALS', 1, 3)
            api._progress('NORMALS', 2, 3)
            self.assertEqual(json.loads(progress.read_bytes()), dict(stage='NORMALS', current=1, total=3))
            api._progress('NORMALS', 3, 3)
            self.assertFalse(pending.exists())
            last = progress.read_bytes()
            self.assertEqual(json.loads(last), dict(stage='NORMALS', current=3, total=3))
            pending.write_bytes(b'occupied')
            api._progress('REPORT')
            self.assertEqual(pending.read_bytes(), b'occupied')
            self.assertEqual(progress.read_bytes(), last)


if __name__ == '__main__':
    unittest.main()
