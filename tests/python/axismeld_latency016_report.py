# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read isolated run roots or individual case directories. No Blender or GPU required."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median


FILES = ('hotbox016.json', 'turns016.json', 'branches016.json', 'latency.json', 'component-latency.json',
         'event-to-first-draw.json', 'interaction016.json', 'cad.jsonl')


CASES = ('hotbox016_latency', 'turns016', 'branches016', 'viewport_latency', 'component_hotbox_latency',
         'modeling_hotbox_latency', 'interaction016')


def summarize(roots):
    rows = {}
    runs = {}
    errors = {}
    for directory in roots:
        dirs = [directory] if (directory/'result.json').exists() else sorted(directory.iterdir())
        for folder in dirs:
            paths = [folder/name for name in FILES if (folder/name).is_file()]
            expected = folder.name.split('-', 1)[-1]
            if not paths:
                if expected in CASES or expected == 'cad_interaction_events':
                    errors[str(folder)] = 'missing result file'
                continue
            path, = paths
            data = {}
            try:
                result = json.loads((folder/'result.json').read_bytes())
                log = (folder/'events.log').read_bytes()
                if (result['returncode'] or result['foreground'] or not result['samples']
                        or hashlib.sha256(log).hexdigest() != result['log']
                        or b'PASS' not in log or b'Traceback' in log or b'ERROR (bke' in log
                        or not log.rstrip().endswith(b'Blender quit')):
                    raise ValueError('unclean run or log mismatch')
                if path.name == 'cad.jsonl':
                    events = [json.loads(line) for line in path.read_text('utf8').splitlines()]
                    opens = [e for e in events if e['stage'] == 'arc_launch']
                    if not opens:
                        if 'AM_CAD_LATENCY=1' in result['case']:
                            raise ValueError('missing CAD timing data')
                        continue
                    motion = [e for e in events if e['stage'] == 'arc_motion']
                    if (events[-1]['stage'] != 'complete' or len(opens) != 6 or len(motion) != 6
                            or any(len(e['samples']) != 8 or not e['vertices'] for e in motion)
                            or sum(e['stage'] == 'restored' for e in events) != 6):
                        raise ValueError('incomplete CAD sequence')
                    key = 'arc.%d.%s.' % (opens[0]['meshes'], 'click' if opens[0]['clicked'] else 'call')
                    data[key+'mode'] = [e['invoke_ms'] for e in events if e['stage'] == 'cad_mode']
                    data[key+'hint'] = [e['dispatch_hint_ms'] for e in opens]
                    if not opens[0]['clicked']:
                        data[key+'invoke'] = [e['invoke_ms'] for e in opens]
                        data[key+'after_return'] = [e['after_return_ms'] for e in opens]
                    data[key+'motion'] = [ms for e in motion for ms in e['samples']]
                else:
                    doc = json.loads(path.read_bytes())
                    if path.name == 'interaction016.json':
                        data = doc['samples']
                        if not data or any(len(v) != 6 for v in data.values()):
                            raise ValueError('incomplete interaction')
                    elif path.name == 'latency.json':
                        for e in doc['samples']:
                            data.setdefault('tap.'+e['case']+'.draw', []).append(e['all_draw_ms'])
                            if e['case'] in ('enter', 'exit'):
                                for prop in ('press_to_release_ms', 'press_to_draw_ms'):
                                    data.setdefault('tap.'+e['case']+'.'+prop, []).append(e[prop])
                    elif path.name == 'branches016.json':
                        data = {'branches.'+k: v['ms'] for k, v in doc.items()}
                    elif path.name == 'event-to-first-draw.json':
                        data = {'shift.'+k: v['milliseconds'] for k,v in doc.items()}
                    else:
                        prefix = {'hotbox016.json': 'menu.', 'turns016.json': 'turn.',
                                  'component-latency.json': 'component.'}[path.name]
                        data = {prefix+k: v['samples'] for k,v in doc['enqueue_to_draw_ms'].items()}
                        if prefix == 'component.':
                            data['component.open'] = data.pop('component.first') + data.pop('component.repeat')
                        if prefix == 'menu.':
                            # The probe excludes all supplemental panel/escape strokes from the samples.
                            count = 0
                            for k, v in doc['enqueue_to_draw_ms'].items():
                                block = doc['snapshot'][count:count+len(v['samples'])]
                                count += len(block)
                                data['prepare.'+k] = [item['ms'] for item in block]
                            if count != len(doc['snapshot']):
                                raise ValueError('ambiguous preparation attribution')
                        else:
                            result['nominal_dwell_ms'] = doc.get('dwell_ms', doc.get('nominal_dwell_ms'))
                for k,v in data.items():
                    if not v or any(not math.isfinite(n) or n < 0 for n in v):
                        raise ValueError('invalid sample '+k)
                    if k in rows:
                        raise ValueError('duplicate metric '+k)
                runs[str(folder)] = result
                for k, v in data.items():
                    rows[k] = dict(n=len(v), first=v[0], repeat_median=median(v[1:]) if len(v)>1 else None,
                                   repeat_max=max(v[1:], default=None), values=v, source=str(folder))
            except (KeyError, OSError, TypeError, ValueError) as exc:
                errors[str(folder)] = str(exc)
    if not rows and not errors:
        raise ValueError('No recognized results')
    return dict(metrics=rows, runs=runs, errors=errors)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', nargs='+', type=Path, required=True)
    parser.add_argument('--candidate', nargs='+', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = {'base': summarize(args.base)}
    if args.candidate:
        result['candidate'] = summarize(args.candidate)
    if args.output:
        args.output.write_text(json.dumps(result, indent=2, allow_nan=False), 'utf8')
    print('Metric (first / repeat median / repeat max, ms) | ' + ' | '.join(result))
    for name, part in result.items():
        for folder, run in part['runs'].items():
            if run.get('nominal_dwell_ms') is not None:
                print(name, Path(folder).name, 'nominal dwell (ms)', run['nominal_dwell_ms'])
    for metric in sorted(set().union(*(part['metrics'] for part in result.values()))):
        print(metric, end='')
        for part in result.values():
            row = part['metrics'].get(metric, {})
            print(' | ' + ' / '.join(f'{row[k]:.3f}' if row.get(k) is not None else '-'
                                     for k in ('first','repeat_median','repeat_max')), end='')
        print()
    errors = {k: v['errors'] for k,v in result.items() if v['errors']}
    if errors:
        raise SystemExit(str(errors))


if __name__ == '__main__':
    main()
