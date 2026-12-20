# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Summarize registered menu routes. No host, scene, operator or test runner."""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import grey_inventory as catalog


BUCKETS = {
    '': '主界面、交互和建模',
    'specialist': '其他专业菜单集',
    'uv': 'UV 专项',
    'formats-review': '导入导出与格式',
    'user-hold': '按决定保灰',
}
TITLES = {
    'modeling': '建模及共用菜单', 'primary': '常用菜单', 'pane': '视区热盒',
    'gesture': '标记菜单', 'destructive': '批量删除与求值', 'dispatch': '分派待梳理',
    'option-with-body': '已有正文的参数格', 'option-without-body': '缺正文的参数格',
    'lead': '原生候选', 'same-rtc': '同命令不同范围', 'same-row': '同项其他位置已接',
}
STATES = ('全部接入', '部分接入', '未接入', '分派待梳理')
ROUTED = {'wired', 'dynamic'}
CELLS = {'action': '正文', 'option': '参数格'}
HEADERS = ('状态', '范围', '类型', '分组', '路径', '条目 ID', '已有入口', '仍缺入口', '命令', '原始说明')


def joined(values):
    return ' · '.join(dict.fromkeys(v for v in values if v))


def by_source(rows, specs):
    """Fold proven aliases, keeping different captured uses of one operation distinct."""
    from axismeld.maya_menu_catalog import MAYA_SOURCE_ROWS

    # Blender extensions use a synthetic ID on each surface, derived from a
    # registered command. Only collapse an actual pair for the same type of cell.
    pairs = {(r['id'], r['cell']) for r in rows if r['surface'] == 'space'
             and r['id'].startswith('m3.') and r['cell'] in CELLS}
    aliases = {}
    for row in rows:
        rid, cell = row['id'], row['cell']
        if cell not in CELLS:
            continue
        normalized = rid
        if rid.startswith('menubar.command.'):
            command = rid.removeprefix('menubar.command.')
            candidate = 'm3.' + command
            if command in specs and (candidate, cell) in pairs:
                normalized = candidate
        source = MAYA_SOURCE_ROWS.get(normalized, normalized)
        aliases[rid, cell] = source

    mapped, records = [], defaultdict(list)
    for row in rows:
        rid, cell = row['id'], row['cell']
        if cell not in CELLS:
            continue
        source = aliases[rid, cell]
        mapped.append(dict(row, id=source))
        records[source, cell, rid].append(row)
    crosswalk = [(source, CELLS[cell], rid, joined(r['surface'] for r in places),
                  joined(r['path'] for r in places), joined(r['key'] for r in places))
                 for (source, cell, rid), places in sorted(records.items())]
    return mapped, crosswalk


def summarize(rows):
    entries = defaultdict(list)
    for row in rows:
        if row['cell'] in CELLS:
            entries[row['id'], row['cell']].append(row)
    for (identifier, cell), locations in entries.items():
        connected = [r for r in locations if r['status'] in ROUTED]
        pending = [r for r in locations if r['status'] not in ROUTED]
        if not pending:
            status = STATES[0]
        elif connected:
            status = STATES[1]
        elif any(r['status'] == 'inspect-dispatch' for r in pending):
            status = STATES[3]
        else:
            status = STATES[2]
        # A command in both the main menu and a specialty set is counted once.
        owners = pending or locations
        origin = next((r for r in owners if not catalog.separate_scope(r)), owners[0])
        scope = catalog.separate_scope(origin)
        category = origin.get('bucket', '')
        yield (status, BUCKETS[scope], CELLS[cell], TITLES.get(category, origin['group']),
               origin['path'], identifier, joined(r['surface'] for r in connected),
               joined(r['surface'] for r in pending), joined(r['key'] for r in connected),
               joined(r['reason'] for r in pending))


def cell_text(value):
    # Keep names and paths as text when TSV files are opened in a spreadsheet.
    value = ' '.join(value.split())
    return "'" + value if value.startswith(('=', '+', '-', '@')) else value


def export(folder, filename, data, headers=HEADERS):
    with (folder / filename).open('x', encoding='utf-8-sig', newline='') as file:
        writer = csv.writer(file, delimiter='\t')
        writer.writerow(headers)
        writer.writerows([cell_text(value) for value in entry] for entry in data)


def entry_key(row):
    return cell_text(row[5]), row[2]


def read_previous(folder):
    if folder is None:
        return None
    source = folder / 'menu-items.tsv'
    with source.open(encoding='utf-8-sig', newline='') as file:
        reader = csv.reader(file, delimiter='\t')
        if tuple(next(reader, ())) != HEADERS:
            raise ValueError(f'Incompatible menu progress table {source}')
        result = {}
        for row in reader:
            if len(row) != len(HEADERS) or row[0] not in STATES or row[2] not in CELLS.values():
                raise ValueError(f'Invalid row at {source}:{reader.line_num}')
            key = entry_key(row)
            if key in result:
                raise ValueError(f'Duplicate row at {source}:{reader.line_num}')
            result[key] = row
    return result


def compare(entries, previous):
    if previous is None:
        return [], []
    history, changes = [], []
    unseen = set(previous)
    for row in entries:
        key = entry_key(row)
        unseen.discard(key)
        old = previous.get(key)
        label = ''
        if not old:
            label = '新增登记'
        elif old[0] != row[0]:
            if row[0] == STATES[0]:
                label = '补齐原项'
            elif old[0] == STATES[0]:
                label = '出现缺口'
            else:
                label = '缺口状态变化'
        history.append(label)
        if label:
            changes.append((label, old[0] if old else '', row[0], row[1], row[2], row[4], row[5]))
    for key in sorted(unseen):
        old = previous[key]
        changes.append(('本次未列', old[0], '', old[1], old[2], old[4], old[5]))
    return history, changes


def render(folder, entries, label, baseline, history, changes, crosswalk):
    # Treat every menu name and note as text, including data coming from the older file.
    ids = defaultdict(list)
    for source, cell, rid, *_ in crosswalk:
        if rid != source:
            ids[source, cell].append(rid)
    aliases = [joined(ids[row[5], row[2]]) for row in entries] if crosswalk else []
    data = dict(label=label, baseline=baseline, scopes=list(BUCKETS.values()), states=STATES,
                aliases=aliases, bySource=bool(crosswalk),
                rows=entries, history=history, totals=Counter(r[0] for r in changes))
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    template = Path(__file__).with_suffix('.html').read_text(encoding='utf-8')
    (folder / 'progress.html').write_text(template.replace('<!--MENU_DATA-->', payload), encoding='utf-8')


def line(label, rows):
    counts = Counter(r[0] for r in rows)
    values = [len(rows), *(counts[key] for key in STATES), len(rows) - counts[STATES[0]]]
    return '| ' + label + ' | ' + ' | '.join(map(str, values)) + ' |'


def report(entries, label='', baseline='', changes=(), *, by_source=False):
    target = '../progress.html' if by_source else 'by-source/progress.html'
    switch = '查看登记编号口径' if by_source else '按菜单来源合并重复入口'
    measure = '按原始菜单来源合并顶栏与热盒的对应编号，正文和参数格分别计数。' if by_source else (
        '按当前登记 ID 与正文或参数格去重，跨入口的同一项可能有不同编号。')
    result = [
        '# 菜单入口开发进度' + (' · ' + label if label else ''), '',
        f'[筛选入口、查看缺口和变更](progress.html) · [{switch}]({target})', '',
        measure + '全部接入指所有登记位置都有命令或明确动态入口。'
        '尚缺包含部分接入、未接和分派待梳理。此表不涉及运行验收。', '',
        '| 统计范围 | 总数 | 全部接入 | 部分接入 | 未接入 | 分派待梳理 | 尚缺 |',
        '| --- | ---: | ---: | ---: | ---: | ---: | ---: |',
        line('总计', entries),
        *(line(label, [r for r in entries if r[1] == label]) for label in BUCKETS.values()),
        '', '## 按控件类型', '',
        '| 类型 | 总数 | 全部接入 | 部分接入 | 未接入 | 分派待梳理 | 尚缺 |',
        '| --- | ---: | ---: | ---: | ---: | ---: | ---: |',
        *(line(label, [r for r in entries if r[2] == label]) for label in CELLS.values()),
        '', '[所有条目](menu-items.tsv) · [全部尚缺](unresolved.tsv) · [本期尚缺](current-scope.tsv)', '',
        '范围沿用项目按原路径分流的分类，跨菜单项按仍缺的入口优先分组。专业插件占位、'
        '条件性命令和需评估的批量操作仍应按具体场景判断。窗口拖放、手势细节和仅有快捷键的操作不计入。', '',
    ]
    if baseline:
        totals = Counter(row[0] for row in changes)
        result += [
            '## 与 ' + baseline + ' 对照', '',
            f'上次已有的条目中，本次补齐 {totals["补齐原项"]} 项，出现缺口 {totals["出现缺口"]} 项，'
            f'缺口状态变化 {totals["缺口状态变化"]} 项。另有 {totals["新增登记"]} 项新增登记，'
            f'{totals["本次未列"]} 项本次未列。[按条目对照](changes.tsv)', '',
        ]
    return '\n'.join(result)


def write_summary(folder, rows, label, previous, baseline, crosswalk=()):
    entries = sorted(summarize(rows), key=lambda r: (r[1], r[4], r[2], r[5]))
    pending = [r for r in entries if r[0] != STATES[0]]
    current = [r for r in pending if r[1] == BUCKETS['']]
    folder.mkdir(parents=True, exist_ok=False)
    export(folder, 'menu-items.tsv', entries)
    export(folder, 'unresolved.tsv', pending)
    export(folder, 'current-scope.tsv', current)
    if crosswalk:
        export(folder, 'entry-map.tsv', crosswalk, ('原始条目 ID', '类型', '登记 ID', '入口', '路径', '命令'))
    history, changes = compare(entries, previous)
    if previous is not None:
        export(folder, 'changes.tsv', changes, ('变化', '上次状态', '当前状态', '范围', '类型', '路径', '条目 ID'))
    render(folder, entries, label, baseline, history, changes, crosswalk)
    content = report(entries, label, baseline, changes, by_source=bool(crosswalk))
    (folder / 'progress.md').write_text(content, encoding='utf-8')
    return content


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--label', default='')
    parser.add_argument('--compare', type=Path, help='Earlier output folder with menu-items.tsv')
    parser.add_argument('--compare-label', default='')
    args = parser.parse_args()
    previous = read_previous(args.compare)
    baseline = (args.compare_label or args.compare.name or '上次清单') if args.compare else ''
    root = args.root.resolve()
    rows, specs = catalog.discover(root)
    catalog.classify(rows, specs, root)
    grouped, crosswalk = by_source(rows, specs)
    older = args.compare / 'by-source' if args.compare else None
    prior = read_previous(older) if older and (older / 'menu-items.tsv').is_file() else None
    write_summary(args.output, rows, args.label, previous, baseline)
    summary = write_summary(args.output / 'by-source', grouped, args.label, prior,
                            baseline if prior is not None else '', crosswalk)
    print(summary)


if __name__ == '__main__':
    main()
