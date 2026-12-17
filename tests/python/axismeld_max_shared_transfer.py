# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reuse the synthetic shared-object probe for one native READ and one rename-only PATCH."""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile


def load_direct(directory):
    spec = importlib.util.spec_from_file_location('_shared_exchange', directory / '__init__.py',
                                                  submodule_search_locations=[str(directory)])
    exchange = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = exchange
    spec.loader.exec_module(exchange)
    program = exchange.find_program('.max')
    if sys.platform != 'win32' or not program or program.name.lower() != '3dsmax.exe':
        raise RuntimeError('Requires standalone 3ds Max on Windows with the private desktop runner')
    os.environ['AXISMELD_3DSMAX'] = str(program)
    from _shared_exchange import direct
    return direct


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=Path, required=True, help='Completed axismeld_max_shared_probe output')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--exchange', type=Path, required=True)
    parser.add_argument('--read-only', action='store_true', help='Check normal recovery without repeating PATCH')
    args = parser.parse_args()
    sys.dont_write_bytecode = True
    direct = load_direct(args.exchange.resolve(strict=True))
    seed = args.seed.resolve(strict=True)
    source = seed / 'seed.max'
    baseline = json.loads((seed / 'result.json').read_text(encoding='utf8'))
    assert baseline['passed'] is True and baseline['version'][0] == 28000
    rows = baseline['steps']['reopened']
    a, b = rows['bend']
    assert (a['name'], b['name']) == ('bend_A', 'bend_B') and a['base'] == b['base']
    assert not a['modifiers'] and [m.lower() for m in b['modifiers']] == ['bend']
    expected = {str(n['handle']): n['name'] for pair in rows.values() for n in pair}
    sha = baseline['hashes']['seed']
    assert not source.is_symlink() and direct.source_file(source, sha) == source

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    tempfile.tempdir = str(output)
    target = output / 'renamed.max'
    report = dict(passed=False, sourceSha256=sha)
    try:
        path, checksum, scene = direct.read(source)
        assert path == source and checksum == sha
        warnings = report['readWarnings'] = scene.get('warnings', [])
        report['expansionWarning'] = any('Instances expanded' in msg and '实例已展开' in msg for msg in warnings)
        actual = {n['id']: n['name'] for n in scene['nodes']}
        # An instance pair and two reference pairs all have the same
        # base pattern. Only the true instance pair should stay linked.
        if 'instance' in rows:
            groups = report['meshInstances'] = scene.get('meshInstances', [])
            assert len(groups) == 1 and sorted(groups[0]) == sorted(str(n['handle']) for n in rows['instance'])
        assert len(scene['nodes']) == len(expected) and actual == expected
        node, = [n for n in scene['nodes'] if n['id'] == str(a['handle'])]
        assert node['type'] == 'MESH' and node['name'] == 'bend_A'
        normals = report['normals'] = {}
        for item in scene['nodes']:
            mesh = item['mesh']
            actual_normals = mesh['normals']
            normals[item['name']] = len(actual_normals)
            assert len(actual_normals) == sum(map(len, mesh['faces']))
            assert all(abs(sum(x * x for x in normal) - 1) < 1e-5 for normal in actual_normals)
            if item['name'] == 'bend_B':
                continue
            # Independent outward normal for each corner of the unmodified boxes.
            index = 0
            for face in mesh['faces']:
                p, q, r = [mesh['vertices'][k] for k in face[:3]]
                u = [x - y for x, y in zip(q, p)]
                v = [x - y for x, y in zip(r, p)]
                n = [u[i - 2] * v[i - 1] - u[i - 1] * v[i - 2] for i in range(3)]
                length = sum(x * x for x in n) ** 0.5
                assert length > 0
                for measured in actual_normals[index:index + len(face)]:
                    assert all(abs(x / length - y) < 1e-5 for x, y in zip(n, measured))
                index += len(face)
        assert not any('normals recalculated' in msg for msg in warnings)
        if not args.read_only:
            # Pass the full edited node but no other records, set requests or READ warnings.
            edit = dict(node, name='bend_A_Renamed', changes=['name'])
            data = {k: scene[k] for k in ('version', 'start', 'end', 'fps', 'materials')}
            data['nodes'] = [edit]
            report['rename'] = dict(handle=a['handle'], old=node['name'], new=edit['name'])
            # The PATCH worker performs the native reopen. No separate audit process.
            result = report['patch'] = direct.write(target, data, source=source, sha=sha)
            assert not result.get('copied') and result['objects'] == len(expected)
            report['targetSha256'] = direct.digest(direct.source_file(target))
            assert report['targetSha256'] != sha
        assert report['expansionWarning'], warnings
        report['passed'] = True
    finally:
        report['sourceUnchanged'] = source.is_file() and direct.digest(source) == sha
        report['passed'] &= report['sourceUnchanged']
        with (output / 'result.json').open('x', encoding='utf8') as stream:
            json.dump(report, stream, indent=2, ensure_ascii=False, allow_nan=False)
    assert report['passed'], report
    print(output / 'result.json')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    main()
