# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline predicate tests using original negative traces, never writing synthetic receipts."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


def rows(case, name='states'):
    return [json.loads(line) for line in (work/case/(name+'.jsonl')).read_text('utf8').splitlines()]


def driver(name):
    return audit.module(drivers, 'masked_'+name)


class Check(unittest.TestCase):
    def test_plan(self):
        root = Path(__file__).resolve().parents[2]
        sys.path.insert(0, str(root / 'tools/axismeld'))
        import check_masked as batch
        self.assertEqual(batch.parse(['--list']).plan, list(audit.CASES))
        self.assertEqual(batch.parse(['--blender', 'app', '--output', 'case']).plan,
                         ['copy-save', 'copy-history'])
        self.assertEqual(batch.parse(['--list', '--only', 'copy-save', 'copy-save']).plan, ['copy-save'])
        grouped = []
        for name, checks in batch.GROUPS.items():
            self.assertEqual(batch.parse(['--list', '--group', name]).plan, list(checks))
            grouped.extend(checks)
        self.assertCountEqual(grouped, audit.CASES)
        for name, (stem, *args) in batch.CHECKS.items():
            with self.subTest(key=name):
                self.assertTrue((drivers/('axismeld_'+stem+'.py')).is_file())
                self.assertNotIn('--baseline', args)
        self.assertFalse(batch.CHECKS['copy-membership'][1:])
        self.assertEqual(batch.parse(['--list', '--all']).plan[-2:], list(batch.GROUPS['xray']))
        self.assertEqual(batch.GROUPS['pick'], ('copy-object', 'copy-material'))
        for key in batch.GROUPS['pick']:
            self.assertEqual(batch.CHECKS[key+'-xray'], (*batch.CHECKS[key], '--xray'))

    def test_pick_xray(self):
        d = driver('render_pick')
        obj = dict(stage='duplicate', uid=1, source=2, mesh=3, name='Panel.001', matrix=audit.matrix(3),
                   selection={'FACE': [0]}, history=[['FACE', 0]], sites=dict.fromkeys((*d.PROBES, 'source'), [1, 2]))
        on = dict(stage='xray', enabled=True, session=3, draws=1, key='X')
        off = dict(on, enabled=False)
        data = [obj, on, dict(stage='header', bounds=[0, 0, 10, 10]), dict(stage='button', xy=[1, 1])]
        for i, (side, site) in enumerate(d.XRAY_SAMPLES):
            if i == d.XRAY_OFF:
                data.append(off)
            want = d.wanted('object', side, site, False)
            entry = {'Panel': [['Panel', 2]], 'COPY': [['Panel.001', 1]], None: []}[want]
            xy = [101 if side == 'right' else 1, 2]
            data.extend([dict(stage='begin', side=side, site=site, xy=xy),
                         dict(stage='invoke', status=['RUNNING_MODAL'], modal=['UI_OT_eyedropper_id']),
                         dict(stage='sample', side=side, site=site, xy=xy, actual=want, expected=want,
                              entries=entry, xray_left=i < d.XRAY_OFF)])
        shots = ('isolated', 'restored', 'solid-before', 'solid-again')
        for stage in shots:
            for side in ('restored' if stage == 'restored' else 'left', 'right'):
                data.append(dict(stage=stage, side=side, probes=list(d.PROBES),
                                 contrast=[.5, .5, 0, 0] if side == 'left' else [.5]*4))
        result = dict(case='object', duplicate=obj, xray=[on, off], samplesChecked=11, mismatches=[],
                      pixelFailures=[], last=data[-1])
        self.assertEqual(audit.pick(d, result, data, xray=True), shots)
        with self.assertRaises(ValueError):
            audit.pick(d, result, data)
        for index, changes in [(1, dict(draws=0)), (data.index(off), dict(session=4)), (6, dict(xray_left=False)),
                               (-2, dict(contrast=[.5]*4))]:
            changed, records = deepcopy((result, data))
            records[index].update(changes)
            with self.assertRaises(ValueError):
                audit.pick(d, changed, records, xray=True)

    def test_local_bits(self):
        d = driver('membership')
        self.assertEqual(d.stages('separate'), d.STAGES)
        for case in ('direct', 'same-tick'):
            self.assertNotIn('added', d.stages(case))
        row = dict(stage='added', shapes=['west', 'west', 'full', 'full'],
                   localBit=True, nativeVisible=True, hidden=False)
        self.assertFalse(d.matches(row, False))
        row['shapes'][1] = 'full'
        self.assertTrue(d.matches(row, False))
        row['stage'] = 'removed'
        row['localBit'] = row['nativeVisible'] = False
        self.assertFalse(d.matches(row, False))
        row['shapes'][1] = 'empty'
        self.assertTrue(d.matches(row, False))

    def test_membership(self):
        d = driver('membership')
        capture, observations = [], []
        for stage in d.STAGES:
            hidden, added = stage == 'hidden', stage == 'added'
            row = dict(stage=stage, faces=audit.WEST, uid=1, session=2, evaluated=3,
                       localBit=added, nativeVisible=added, hidden=hidden)
            capture.append(dict(stage='capture', values=row.copy()))
            columns = [2, 2 if stage in ('initial', 'unhidden') else 7 if added else 0, 7, 0 if hidden else 7]
            pixels = [([.6]*n+[0]*(7-n))*2 for n in columns]
            observations.append(dict(row, pixels=pixels, shapes=list(map(d.shape, pixels))))
        args = d, dict(observed={r['stage']: r['shapes'] for r in observations}), capture+observations
        audit.membership(*args)
        observations[-1]['pixels'][1] = observations[0]['pixels'][1]
        with self.assertRaises(ValueError):
            audit.membership(*args)

    def test_exit(self):
        status = dict(returncode=0, foreground=0, samples=4)
        audit.process(status, 'SNAP_DONE\nBlender quit', 'SNAP_DONE')
        for text in ('SNAP_DONE', 'Traceback\nSNAP_DONE\nBlender quit', 'Blender quit'):
            with self.assertRaises(ValueError):
                audit.process(status, text, 'SNAP_DONE')


class HistoricalCheck(unittest.TestCase):
    def test_baselines(self):
        for k, case in [('copy-save', save), ('copy-snap', 'red-snap38'), ('copy-object', 'red-object38'),
                        ('copy-material', 'red-material38'), ('copy-history', 'red-history38'),
                        ('copy-individual', 'individual-nearest38b')]:
            folder = work/case
            receipt = json.loads((folder/'result.json').read_text('utf8'))
            # Use the actual driver digest, including for intentionally red runs.
            suffix = {'copy-save': 'copy', 'copy-object': 'render_pick', 'copy-material': 'render_pick'}.get(
                k, k[5:])
            path = drivers / ('axismeld_masked_' + suffix + '.py')
            with self.subTest(key=k), patch.object(audit, 'module', split), self.assertRaises(ValueError):
                audit.evidence(k, folder, drivers, receipt['binary'], hashlib.sha256(path.read_bytes()).hexdigest())

    def test_receipt(self):
        # Only virtualize three files. Read real PNGs, Blender project and reopen records from disk.
        receipt = json.loads((save/'result.json').read_text('utf8'))
        path = drivers/'axismeld_masked_copy.py'
        receipt.update(script=hashlib.sha256(path.read_bytes()).hexdigest(), baseline=False,
                       candidate_passed=True, baseline_reproduced=False)
        data = rows(save/'save')
        data[2]['targets'][1] = 'west'
        data[2]['pixels'][1] = data[2]['pixels'][0]
        log = save/'save/events.log'
        virtual = {log: log.read_bytes().replace(b"'west', 'empty', 'full', 'full'", b"'west', 'west', 'full', 'full'"),
                   save/'result.json': json.dumps(receipt).encode(),
                   save/'save/states.jsonl': ''.join(json.dumps(x)+'\n' for x in data).encode()}
        proof = load(fixtures, 'knife_evidence')
        original = Path.read_bytes

        def content(path):
            return virtual[path] if path in virtual else original(path)

        def verify():
            return audit.evidence('copy-save', save, drivers, receipt['binary'], receipt['script'])

        with patch.object(Path, 'read_bytes', content), patch.object(
                audit, 'module', lambda t, n: proof if n == 'knife_evidence' else split(t, n)), patch.object(
                proof, 'digest', lambda p: hashlib.sha256(content(p)).hexdigest()):
            stamp = verify()
            self.assertEqual(verify(), stamp)
            virtual[log] = b'extra\n' + virtual[log]
            self.assertNotEqual(verify(), stamp)
            virtual[save/'save/masked.blend'] = b'replaced'
            with self.assertRaisesRegex(ValueError, 'project'):
                verify()

    def test_save(self):
        d = driver('copy')
        data = rows(save/'save')+rows(save/'reopen')
        with self.assertRaises(ValueError):
            audit.saved(d, {}, data)
        data[2]['targets'][1] = 'west'
        data[2]['pixels'][1] = data[2]['pixels'][0]
        audit.saved(d, {}, data)
        data[2]['calls'] = []
        with self.assertRaises(ValueError):
            audit.saved(d, {}, data)

    def test_history(self):
        d = driver('history')
        data = rows('red-history38')
        names = d.stages('all')
        log = ['PIXELS ordinary {}', 'PIXELS isolated {}']
        for stage, action in zip(names[2:], audit.ROUTE, strict=True):
            log.extend(['INPUT '+action, 'PIXELS '+stage+' {}'])
        data += [deepcopy(data[i]) for i in (3, 2, 2, 3, 4)]
        for i, row in enumerate(data):
            row.update(stage=names[i], mode='all', failures={})
            if i >= 7:
                row['views'][0].update(local=False, mask=[], counts=[], members=[], session=0)
                row['targets'][0] = list(d.FULL)
                row['pixels'][0] = data[0]['pixels'][0]
                row['beforeProbe'] = None if i < 9 else audit.matrix()
                row['calls'] = []
            if row['copies']:
                if i >= 6:
                    row['ids']['Panel.001'] = [310, 311]
                row['targets'][1::2] = row['targets'][::2]
                row['pixels'][1::2] = row['pixels'][::2]
        args = d, dict(stages=names, failures={}), data, '\n'.join(log)
        audit.history(*args)
        data[6]['ids']['Panel.001'] = data[2]['ids']['Panel.001']
        with self.assertRaisesRegex(ValueError, 'reused'):
            audit.history(*args)

    def test_pick(self):
        d = driver('render_pick')
        for case in ('object', 'material'):
            data = rows('red-'+case+'38', 'diagnostics')
            obj = data[0]
            for e in data:
                if e['stage'] == 'sample':
                    want = d.wanted(case, e['side'], e['site'], False)
                    if want != e['actual']:
                        e.update(expected=want, actual=want)
                        if case == 'material':
                            e['entries'] = [[want, next(float(x) for x, v in data[2]['values'].items() if v == want)]]
                        else:
                            e['entries'] = [[obj['name'], obj['uid']]]
            data[-4]['contrast'] = [.6, .6, 0, 0]
            receipt = dict(case=case, duplicate=obj, samplesChecked=len(d.SAMPLES), last=data[-1],
                           mismatches=[], pixelFailures=[])
            audit.pick(d, receipt, data)
            data[4]['modal'] = []
            with self.assertRaisesRegex(ValueError, 'picker operation'):
                audit.pick(d, receipt, data)

    def test_snap(self):
        for individual in (True, False):
            if individual:
                d = driver('individual')
                data = rows('individual-project38b') + rows('individual-nearest38b')[2:]
                for e in data:
                    if e['stage'] == 'preview':
                        mode, side, idx = e['name'].split('-')
                        expected = d.prediction(mode, side, False, d.DRAGS[int(idx)])
                        e.update(expected=expected, actual=[o['xyz'] for o in expected])
            else:
                d = driver('snap')
                data = rows('red-snap38')
                for e, (_, _, _, target) in zip(data[3::3], d.plan('all', False), strict=True):
                    e.update(target=list(target), actual=list(target))
            data[1]['baseline'] = False
            result = dict(trials=[e for e in data if e['stage'] == 'preview'], failures={})
            args = d, result, data, individual, audit.module(fixtures, 'isolate_snap_events').compare
            audit.snap(*args)
            data[3]['owners'] = []
            with self.assertRaisesRegex(ValueError, 'native translate'):
                audit.snap(*args)

    def test_validity(self):
        d = driver('validity')
        grid = rows('red-history38')[0]['source']['stable']
        source = dict(uid=10, xyz=grid['vertices'], edges=grid['edges'], faces=grid['faces'],
                      corners=[[i, j] for f in grid['faces'] for j, i in enumerate(f)])
        moved = dict(source, xyz=[[x+.75, y, z] for x, y, z in source['xyz']])
        for case in ('flip', 'replace'):
            changed = deepcopy(moved)
            if case == 'flip':
                f = changed['faces'][-1]
                changed['faces'][-1] = [f[0], *f[:0:-1]]
            else:
                changed['uid'] += 1
            data = [dict(stage='setup', case=case, session=2, aa='8', mesh=source)]
            frames = []
            for i, name in enumerate(d.FRAMES):
                if i in (1, 3):
                    data.append(dict(stage='coords', mesh=moved) if i == 1 else dict(stage='changed', mesh=changed))
                counts = [1, 1] if name.endswith('first') else [12, 12]
                data.append(dict(stage='capture', name=name, before=counts, after=counts))
                frames.append(dict(stage=name, before=counts, after=counts, verdict='passed',
                                   markers=[d.COLORS[i]]*2, pixels=[
                                       [.7 if d.visible(name, side, x, y) else 0 for x, y in d.SITES]
                                       for side in ('left', 'right')]))
            args = d, dict(case=case, frames=dict.fromkeys(d.FRAMES, 'passed'), last=frames[-1]), data+frames
            audit.validity(*args)
            frames[3]['before'][0] += 1
            with self.assertRaisesRegex(ValueError, 'redraw'):
                audit.validity(*args)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for arg in ('fixtures', 'drivers'):
        parser.add_argument('--'+arg, type=Path, default=Path(__file__).parent)
    for arg in ('work', 'save'):
        parser.add_argument('--'+arg, type=Path)
    args = parser.parse_args()
    if (args.work is None) != (args.save is None):
        parser.error('provide --work and --save together')
    fixtures, drivers = (p.resolve(strict=True) for p in (args.fixtures, args.drivers))
    if args.work:
        work, save = (p.resolve(strict=True) for p in (args.work, args.save))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import axismeld_masked_audit as audit
    load = audit.module

    def split(path, name):
        return load(fixtures if name.startswith('knife_') else path, name)

    unittest.main(argv=[sys.argv[0], 'Check', *(['HistoricalCheck'] if args.work else [])])
