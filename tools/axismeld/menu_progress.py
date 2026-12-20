# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Summarize registered menu routes. No host, scene, operator or test runner."""

import argparse
from collections import Counter, defaultdict
import csv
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


def export(folder, filename, data):
    with (folder / filename).open('x', encoding='utf-8-sig', newline='') as file:
        writer = csv.writer(file, delimiter='\t')
        writer.writerow(HEADERS)
        writer.writerows([cell_text(value) for value in entry] for entry in data)


def line(label, rows):
    counts = Counter(r[0] for r in rows)
    values = [len(rows), *(counts[key] for key in STATES), len(rows) - counts[STATES[0]]]
    return '| ' + label + ' | ' + ' | '.join(map(str, values)) + ' |'


def report(entries):
    result = [
        '# 菜单入口开发进度', '',
        '按原行 ID 与正文或参数格去重，每项只计一次。全部接入指所有登记位置都有命令或明确动态入口。'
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
    return '\n'.join(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    rows, specs = catalog.discover(root)
    catalog.classify(rows, specs, root)
    entries = sorted(summarize(rows), key=lambda r: (r[1], r[4], r[2], r[5]))
    pending = [r for r in entries if r[0] != STATES[0]]
    current = [r for r in pending if r[1] == BUCKETS['']]
    args.output.mkdir(parents=True, exist_ok=False)
    export(args.output, 'menu-items.tsv', entries)
    export(args.output, 'unresolved.tsv', pending)
    export(args.output, 'current-scope.tsv', current)
    text = report(entries)
    (args.output / 'progress.md').write_text(text, encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
