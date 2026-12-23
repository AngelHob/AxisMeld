# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Join completed polygon groups, keeping availability separate from execution evidence."""
import argparse
import csv
import hashlib
import json
from pathlib import Path


COMPONENTS = {'vertices', 'edges', 'faces', 'native', 'conditions'}


def helper_version(digest, group, source_files, center=False):
    if not source_files:
        return digest
    original = source_files.get(digest)
    if original is None:
        raise ValueError('Need the exact historical polygon helper for ' + group)
    base = Path(__file__).with_name('axismeld_016_polygon_cases.py').read_bytes()

    def executed_source(source):
        if group != 'shelf':
            for op in (b'axismeld_shelf_action', b'axismeld_menubar_execute'):
                call = b'return bpy.ops.wm.' + op + b'('
                source = source.replace(call + b"'EXEC_DEFAULT', True, **vars(cell.props))",
                                        call + b'**vars(cell.props))')
        if group in {'inventory', 'actions', 'booleans'}:
            start = b'    for source, command, expected in tools:'
            prefix, marker, rest = source.partition(start)
            _, stop, suffix = rest.partition(b"    if group == 'shelf':")
            if not marker or not stop or source.count(start) != 1:
                raise ValueError('Unrecognized tool loop')
            return prefix + stop + suffix
        if group != 'radial' or not center:
            source = source.replace(
                b"        import os\n        if source == 'radial' and command == 'SW' and "
                b"os.getenv('AM_POLY_SW_CENTER') != '1':",
                b"        if source == 'radial' and command == 'SW':")
        return source

    if executed_source(original) != executed_source(base):
        raise ValueError('Polygon driver changed on execution path for ' + group)
    return hashlib.sha256(base).hexdigest().encode()


def collect(paths, helpers=()):
    groups = {}
    versions, drivers = set(), {}
    source_files = {}
    if helpers:
        for path in (*helpers, Path(__file__).with_name('axismeld_016_polygon_cases.py')):
            data = path.read_bytes()
            source_files[hashlib.sha256(data).hexdigest().encode()] = data
    for root in paths:
        result = root / 'result.json'
        for result_file in ([result] if result.is_file() else root.glob('*/result.json')):
            info = json.loads(result_file.read_bytes())
            case = info.get('case', '')
            driver, _, options = case.partition(':')
            if driver not in {'object_modeling_events', '016_component_events'}:
                continue
            group = next((item.partition('=')[2] for item in options.split(':') if item.startswith('AM_POLY_016=')), None)
            if not group:
                continue
            if (group in COMPONENTS) != (driver == '016_component_events'):
                raise ValueError('Wrong driver for ' + group)
            folder = result_file.parent
            log = (folder / 'events.log').read_bytes()
            if (info['returncode'] or info.get('foreground') or not info.get('samples')
                    or hashlib.sha256(log).hexdigest() != info['log']
                    or b'Traceback' in log or b'ERROR (bke' in log
                    or ('AXISMELD_POLYGON_016_PASS ' + group).encode() not in log):
                raise ValueError('Unverified result: ' + str(folder))
            if group in groups:
                raise ValueError('Duplicate group: ' + group)
            helper = None
            if driver == 'object_modeling_events':
                helper, = [line.split()[-1] for line in log.splitlines() if line.startswith(b'POLYGON_CASES_SHA256 ')]
                helper = helper_version(helper, group, source_files, 'AM_POLY_SW_CENTER=1' in options.split(':'))
            versions.add(info['exe'])
            version = info['script'], helper
            if drivers.setdefault(driver, version) != version:
                raise ValueError('Inconsistent versions of ' + driver)
            groups[group] = json.loads((folder / ('polygon-' + group + '.json')).read_bytes())
    if len(versions) != 1 or not groups.get('inventory'):
        raise ValueError('Need an inventory and a single build + driver version')
    return groups


def rows(groups):
    evidence = {}
    components = {}
    for group, records in groups.items():
        if group == 'inventory':
            continue
        if group in COMPONENTS:
            for record in records:
                key = record['source'], record['row'], record['command']
                components.setdefault(key, []).append((group, record))
            continue
        for record in records:
            key = record['source'], record['command']
            if key in evidence:
                raise ValueError('Duplicate execution: ' + repr(key))
            evidence[key] = (group, record)
    entries = {}
    for row in groups['inventory']:
        source = row['source']
        command = row['command']
        if source == 'hotbox':
            if row['row'].startswith('context.modeling_object_menu.'):
                source = 'companion'
            elif row['row'].startswith('context.modeling_object.') and row.get('direction') and row['row'].count('.') == 2:
                source, command = 'radial', row['direction']
        key = (source, row['row'], row['command'], command)
        status = {True: '可用', False: '禁用', None: '未测'}[row['enabled']]
        entries.setdefault(key, {})[row['scene']] = status + (
            ' / ' + row['reason'] if row['reason'] and not row['enabled'] else '')
    for key in components:
        if not any(k[:3] == key for k in entries):
            if key[0] not in {'native', 'hotbox'}:
                raise ValueError('Component menu row not in inventory: ' + repr(key))
            entries[(*key, key[-1])] = {}
    matched = set()
    for (source, identifier, command, key), states in entries.items():
        cases = list(components.get((source, identifier, command), ()))
        if (source, key) in evidence:
            matched.add((source, key))
            cases.append(evidence[source, key])
        for group, record in cases or [('', {})]:
            result = record.get('result', '未测')
            if not group:
                scope = '仅核对入口' if any(v != '未测' and not v.startswith('未测 /') for v in states.values()) else '未覆盖'
            elif group == 'conditions':
                scope = '仅核对禁用条件'
            elif source == 'radial':
                scope = 'Shift+右键手势'
            elif source == 'native':
                scope = '原生操作执行'
            elif source == 'shelf':
                scope = '工具架按钮操作执行'
            elif source == 'menu':
                scope = '菜单命令执行（同命令共用）'
            else:
                scope = '热盒命令执行'
            if 'activated' in record:
                result = '仅激活 ' + record['activated']
            undo = {True: '一次恢复', 'no stroke': '不适用（未落笔）', None: '未测'}[record.get('undo')]
            yield [source, identifier, command, *(states.get(s, '未核对') for s in ('opening', 'pair', 'edit')),
                   group, record.get('scene', ''), result, undo, scope]
    if set(evidence) != matched:
        raise ValueError('Unmatched execution: ' + repr(set(evidence) - matched))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders', type=Path, nargs='+')
    parser.add_argument('-o', '--output', type=Path, required=True)
    parser.add_argument('--previous-helper', type=Path, action='append', default=[],
                        help='Verify a tool-loop-only revision against the exact original case source')
    args = parser.parse_args()
    groups = collect(args.folders, args.previous_helper)
    data = list(rows(groups))
    with args.output.open('x', newline='', encoding='utf-8-sig') as file:
        writer = csv.writer(file)
        writer.writerow(['入口', '行或索引', '命令', '开口对象', '两个对象', '编辑态',
                         '实测组', '实测输入', '命令或工具结果', '撤销', '证据范围'])
        writer.writerows(data)
    print('Distinct entries', len({tuple(row[:3]) for row in data}))
    actual = [record for group, records in groups.items() if group not in {'inventory', 'conditions'}
              for record in records]
    print('Actual executions', len(actual), 'including tool activations', sum('activated' in r for r in actual))
    print('One-step undo', sum(r.get('undo') is True for r in actual))
    print('Disabled conditions', len(groups.get('conditions', ())))


if __name__ == '__main__':
    main()
