# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Inventory source callbacks and changed operator registrations. No host or user scripts run."""
import ast
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
TAG = 'axismeld-0.1.6-preview'


def git(*argv):
    return subprocess.check_output(['git', *argv], cwd=ROOT, stderr=subprocess.DEVNULL).decode('utf8')


def save(name, fields, rows):
    with (OUT / (name + '.csv')).open('w', encoding='utf-8-sig', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(fields.split())
        writer.writerows(rows)


def scope(path):
    if path.startswith(('scripts/modules/axismeld/', 'scripts/startup/')) and 'axismeld' in path:
        return 'axismeld'
    if path.startswith('scripts/addons_core/'):
        return 'addon'
    if path.startswith('scripts/'):
        return 'host'
    return 'outside-scripts'


def read_source(path):
    return (ROOT / path).read_text(encoding='utf-8-sig') if (ROOT / path).is_file() else ''


def previous(path):
    if path in untracked:
        return ''
    return git('show', TAG + ':' + path) if path in old else ''


def digest(node):
    return hashlib.sha256(ast.dump(node).encode()).hexdigest()[:16]


def name(node):
    return ast.unparse(node) if node is not None else ''


def inspect(path, code):
    handlers, ops = {}, {}
    if not code or not re.search(r'bl_idname|_OT_|def (?:_?draw|modal)|MOUSEMOVE|draw_handler_add|'
                                 r'event_timer_add|timers\.register|handlers\.|subscribe_rna|update\s*=', code):
        return handlers, ops
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        errors.add((path, str(exc)))
        return handlers, ops
    lines = code.splitlines()
    parents = {}
    for cls in ast.walk(tree):
        if not isinstance(cls, ast.ClassDef):
            continue
        for item in cls.body:
            parents[item] = cls.name
            if (isinstance(item, ast.Assign) and any(name(target) == 'bl_idname' for target in item.targets)
                    and ('_OT_' in cls.name or any(name(base).split('.')[-1] in {'Operator', 'Macro'}
                                                  for base in cls.bases))):
                value = item.value
                literal = isinstance(value, ast.Constant) and isinstance(value.value, str)
                identifier = value.value if literal else name(value)
                ops[cls.name] = (identifier, item.lineno, literal)

    def add(owner, kind, node, loops=0, flags=''):
        n = 0
        while (owner, kind, n) in handlers:
            n += 1
        handlers[owner, kind, n] = (digest(node), node.lineno, loops, flags)

    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            owner = parents.get(node, '') + '.' + node.name
            block = '\n'.join(lines[node.lineno-1:node.end_lineno])
            kind = node.name if node.name in {'draw', 'modal', 'draw_header', 'draw_settings'} else ''
            if not kind and 'MOUSEMOVE' in block:
                kind = 'motion'
            if not kind and node.name.startswith(('draw_', '_draw')):
                kind = 'draw-helper'
            if kind:
                loops = sum(isinstance(part, (ast.For, ast.While, ast.comprehension)) for part in ast.walk(node))
                flags = [key for key in ('MOUSEMOVE', 'TIMER', 'project', 'ray_cast', 'bmesh.', 'bpy.ops.',
                                        'snapshot', 'hit(', 'tag_redraw', 'foreach_get', 'foreach_set') if key in block]
                add(owner, kind, node, loops, '|'.join(flags))
        elif isinstance(node, ast.Call):
            attr = getattr(node.func, 'attr', '')
            if attr in {'draw_handler_add', 'event_timer_add', 'subscribe_rna', 'register', 'append', 'prepend'}:
                fn = name(node.func)
                if attr in {'register', 'append', 'prepend'} and not (
                        'handlers.' in fn or 'timers.register' in fn or '.types.' in fn):
                    continue
                add(name(node.args[0])[:130] if node.args else fn, attr, node)
            for kw in node.keywords:
                if kw.arg == 'update':
                    add(name(kw.value)[:130], 'update', kw)
    return handlers, ops


paths = set(git('ls-files', '-z', '--', '*.py').split('\0')) - {''}
untracked = set(git('ls-files', '--others', '--exclude-standard', '-z').split('\0')) - {''}
paths.update(p for p in untracked if p.endswith('.py'))
old = set(git('ls-tree', '-r', '--name-only', '-z', TAG).split('\0'))
changed = set(git('diff', '--name-only', '--no-renames', '-z', TAG).split('\0')) | untracked
errors = set()
callbacks, registrations, dynamic, legacy = [], [], [], []
for path in sorted(paths | {p for p in old - paths if p.endswith('.py')}):
    current = read_source(path)
    handlers, ops = inspect(path, current)
    before, prior = inspect(path, previous(path)) if path in changed else (handlers, ops)
    for key in sorted(before.keys() | handlers.keys()):
        state = ('removed' if key not in handlers else 'added' if key not in before else
                 'changed' if before[key][0] != handlers[key][0] else 'unchanged')
        fingerprint, line, loops, flags = handlers.get(key, before.get(key))
        callbacks.append((scope(path), state, path, line, *key[:2], loops, flags, fingerprint))
    if not path.startswith('scripts/'):
        continue
    for key, (identifier, line, literal) in ops.items():
        if not literal:
            if scope(path) == 'axismeld' or 'axismeld' in key.lower():
                state = 'unchanged' if key in prior and prior[key][0] == identifier else 'changed'
                dynamic.append((path, line, key, identifier, state))
            continue
        if key in prior and prior[key][0] == identifier:
            continue
        if scope(path) == 'axismeld' or 'axismeld' in key.lower() or 'axismeld' in identifier:
            proper = re.fullmatch('[a-z0-9_]+[.]axismeld_[a-z0-9_]+', identifier) is not None
            registrations.append(('python', path, line, key, identifier, proper))
    if path in changed:
        for line, txt in enumerate(current.splitlines(), 1):
            if re.search(r'\bbpy\.ops\.axismeld\.', txt) and not txt.lstrip().startswith('#'):
                legacy.append((path, line, txt.strip()))

known = {}
for path in sorted(changed):
    if not path.startswith('source/blender/') or not path.endswith(('.cc', '.hh', '.inc')):
        continue
    current, prior = read_source(path), previous(path)
    for regex, category in ((r'\b(?:[A-Z0-9_]+_OT_axismeld_\w+|AXISMELD_OT_\w+)\b', 'native-id'),
                            (r'\{\s*"(axismeld_\w+)"\s*,\s*\w+\s*,\s*METH_', 'python-c-api'),
                            (r'RNA_def_function\s*\(\s*\w+\s*,\s*"(axismeld_\w+)"', 'rna')):
        seen = set(re.findall(regex, prior))
        for match in re.finditer(regex, current):
            identifier = match.group(1 if category != 'native-id' else 0)
            if identifier not in seen:
                seen.add(identifier)
                ok = re.fullmatch(r'(?:[A-Z0-9_]+_OT_)?axismeld_[a-z0-9_]+', identifier) is not None
                if category == 'native-id' and identifier not in known:
                    result = subprocess.run(['git', 'grep', '-q', '-F', identifier, TAG, '--', 'source/blender'],
                                            cwd=ROOT, check=False)
                    assert result.returncode in (0, 1)
                    known[identifier] = result.returncode == 0
                kind = 'existing-reference' if known.get(identifier) else category
                registrations.append((kind, path, current.count('\n', 0, match.start()) + 1, '', identifier, ok))

save('callbacks', 'scope status file line owner kind loops markers fingerprint', callbacks)
save('registrations', 'kind file line class identifier valid', registrations)
save('dynamic', 'file line class expression status', dynamic)
save('legacy', 'file line call', legacy)
save('parse_errors', 'file reason', sorted(errors))
summary = dict(tag=git('rev-parse', TAG + '^{commit}').strip(), paths=len(paths),
               callbacks={group: dict(Counter(r[1] for r in callbacks if r[0] == group))
                          for group in sorted({r[0] for r in callbacks})},
               added_ids={kind: sorted({r[4] for r in registrations if r[0] == kind})
                          for kind in ('python', 'native-id', 'rna', 'python-c-api')},
               dynamic=dict(Counter(r[-1] for r in dynamic)), legacy=len(legacy), parse_errors=len(errors))
print(json.dumps(summary, indent=2))
(OUT / 'summary.json').write_text(json.dumps(summary, indent=2), 'utf8')
assert not any(scope(k) == 'axismeld' for k, _ in errors)
assert not legacy and all(r[-1] for r in registrations)
