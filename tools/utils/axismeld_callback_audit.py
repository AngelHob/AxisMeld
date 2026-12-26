# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only source inventory. Run with --details for callback-level CSV on stdout."""
import argparse
import ast
import csv
from collections import Counter, defaultdict
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[2]
GEOMETRY = set('vertices edges polygons loops loop_triangles splines points bezier_points keyframe_points '
               'verts faces polys bones edit_bones uv_layers triangles'.split())
OBJECTS = set('objects selected_objects visible_objects selectable_objects editable_objects '
              'objects_in_mode objects_in_mode_unique_data selected_editable_objects'.split())
EVENT = re.compile(r'^(?:load|save|undo|redo|depsgraph_update|frame_change|exit|render|version_update|'
                   r'blend_import|object_bake|annotation|animation_playback)_(?:pre|post|post_fail|init|complete|cancel)$')
DRAW = {'draw', 'draw_header', 'draw_header_preset', 'draw_item', 'draw_filter', 'filter_items',
        'draw_settings', 'draw_prepare', 'draw_select', 'test_select', 'draw_color', 'draw_cursor'}
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return dotted(node.value) + '.' + node.attr
    return ''


def last(node):
    return dotted(node).split('.')[-1]


def seq(node):
    return node.elts if isinstance(node, (ast.Tuple, ast.List)) else ()


def event(node):
    key = last(node)
    return key if EVENT.fullmatch(key) else ''


def walk_body(node):
    """Do not count a closure's work until it is called."""
    pending = list(node.body) if isinstance(node, FUNCTIONS) else [node.body]
    while pending:
        item = pending.pop()
        if isinstance(item, FUNCTIONS + (ast.Lambda, ast.ClassDef)):
            continue
        yield item
        pending.extend(ast.iter_child_nodes(item))


def facts(node, rna):
    flags, calls = set(), set()
    for n in walk_body(node):
        if isinstance(n, (ast.For, ast.AsyncFor, ast.comprehension, ast.While)):
            flags.add('loop')
            if not isinstance(n, ast.While):
                attrs = {last(v) for v in ast.walk(n.iter) if isinstance(v, ast.Attribute)}
                if attrs & GEOMETRY:
                    flags.add('geometry')
                if attrs & OBJECTS:
                    flags.add('objects')
        if isinstance(n, ast.Call):
            full = dotted(n.func)
            name = last(n.func)
            if full:
                calls.add(full)
            if name in rna:
                flags.add('RNA:' + name)
            if name in {'foreach_get', 'foreach_set', 'bulk_get', 'bulk_set'}:
                flags.add('bulk')
            if full.startswith(('bmesh.', 'mathutils.bvhtree.', 'BVHTree.', 'KDTree.')):
                flags.add('mesh_api')
            if full.startswith('bpy.ops.'):
                flags.add('ops')
            if full.endswith(('.view_layer.update', '.evaluated_depsgraph_get', '.to_mesh')):
                flags.add('evaluation')
            if name in {'ray_cast', 'closest_point_on_mesh', 'location_3d_to_region_2d'}:
                flags.add('projection')
    return flags, calls


def aliases(tree, module, package):
    imports = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            base = node.module or ''
            if node.level:
                parts = module.split('.') if package else module.split('.')[:-1]
                base = '.'.join(parts[:len(parts) - node.level + 1] + ([base] if base else []))
            for a in node.names:
                imports[a.asname or a.name] = base + '.' + a.name
        if isinstance(node, ast.Import):
            for a in node.names:
                imports[a.asname or a.name.split('.')[0]] = a.name if a.asname else a.name.split('.')[0]
    return imports


class Inventory(ast.NodeVisitor):
    def __init__(self):
        self.defs = {}
        self.labels = defaultdict(set)
        self.sites = []
        self.imports = {}
        self.rna = set()
        for path in (ROOT / 'source/blender/makesrna/intern').glob('rna_*.cc'):
            text = path.read_text(encoding='utf8')
            self.rna.update(re.findall(r'RNA_def_function\s*\(\s*\w+\s*,\s*"(axismeld_\w+)"', text))

    def scan(self, path, host=False):
        text = path.read_text(encoding='utf-8-sig')
        if host and 'axismeld' not in text:
            return
        self.path = path.relative_to(ROOT).as_posix()
        self.module = '.'.join(path.relative_to(ROOT / 'scripts').with_suffix('').parts[1:]).removesuffix('.__init__')
        tree = ast.parse(text)
        self.imports[self.module] = imports = aliases(tree, self.module, path.name == '__init__.py')
        if host:
            for n in ast.walk(tree):
                if not isinstance(n, ast.Call):
                    continue
                base, _, tail = dotted(n.func).partition('.')
                ref = imports.get(base, '') + ('.' + tail if tail else '')
                if ref.startswith(('axismeld.', 'bl_ui.space_axismeld')) and last(n.func).startswith(('draw', 'poll')):
                    self.labels[ref].add('host_ui')
            return
        self.tables, self.factory, self.bindings = {}, {}, {}
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign):
                value = n.value
                if isinstance(value, ast.Call) and last(value.func) == 'persistent' and value.args:
                    value = value.args[0]
                if dotted(value):
                    for t in n.targets:
                        if dotted(t) and (dotted(t).startswith('self.') or isinstance(n.value, ast.Call)):
                            self.bindings[dotted(t)] = value
            if isinstance(n, ast.Assign) and seq(n.value):
                for tgt in n.targets:
                    if dotted(tgt):
                        self.tables[dotted(tgt)] = n.value
            if isinstance(n, FUNCTIONS):
                nested = {inner.name for inner in n.body if isinstance(inner, FUNCTIONS)}
                for stmt in n.body:
                    if isinstance(stmt, ast.Return) and dotted(stmt.value) in nested:
                        self.factory[n.name] = n.name + '.' + dotted(stmt.value)
                    if isinstance(stmt, ast.Return) and seq(stmt.value):
                        self.tables[n.name] = stmt.value
        # Count shared mixins once with their operator family. A method called
        # poll() on an ordinary Python helper is not a Blender callback.
        classes = {n.name: {last(x) for x in n.bases} for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}
        self.ops = set()
        self.ui = set()
        for name, bases in classes.items():
            if '_OT_' in name or bases & {'Operator', 'Macro'}:
                self.ops.add(name)
            if bases & {'Panel', 'Header', 'Menu', 'UIList', 'Gizmo', 'GizmoGroup', 'AddonPreferences',
                         'KeyConfigPreferences'}:
                self.ui.add(name)
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and dotted(n.func) == 'type' and len(n.args) >= 2:
                bases = {last(v) for v in seq(n.args[1])}
                if bases & {'Operator', 'Macro'}:
                    self.ops.update(bases & classes.keys())
        for group in (self.ops, self.ui):
            pending = list(group)
            while pending:
                for base in (classes[pending.pop()] & classes.keys()) - group:
                    pending.append(base)
                    group.add(base)
        self.prefix = self.module
        self.cls, self.op, self.loops = '', False, []
        self.visit(tree)

    def visit_ClassDef(self, node):
        prior = self.prefix, self.cls, self.op
        self.cls = self.prefix = self.prefix + '.' + node.name
        self.op = node.name in self.ops
        self.generic_visit(node)
        self.prefix, self.cls, self.op = prior

    def visit_FunctionDef(self, node):
        name = node.name
        key = self.prefix + '.' + name
        self.defs[key] = (self.path, node.lineno, *facts(node, self.rna), self.module, self.cls)
        ui_class = self.cls.split('.')[-1] in self.ui
        if self.prefix == self.cls and (self.op or ui_class) and name in DRAW | {'modal', 'poll', 'check', 'description'}:
            self.labels[key].add(('operator_' if self.op else 'ui_') + ('draw' if name in DRAW else name))
        if name == 'draw' and self.prefix not in (self.module, self.cls):
            self.labels[key].add('draw_closure')
        if any(last(x) == 'persistent' for x in node.decorator_list):
            self.labels[key].add('persistent')
        before, self.prefix = self.prefix, key
        self.generic_visit(node)
        self.prefix = before

    def values(self, expr):
        if isinstance(expr, ast.Call):
            expr = expr.func
        return seq(expr) or seq(self.tables.get(dotted(expr)))

    def visit_For(self, node):
        env = {}
        targets = seq(node.target)
        vals = self.values(node.iter)
        for i, target in enumerate(targets):
            env[dotted(target)] = [seq(row)[i] for row in vals if len(seq(row)) == len(targets)]
        if not targets:
            env[dotted(node.target)] = vals
        self.loops.append(env)
        self.generic_visit(node)
        self.loops.pop()

    def mark(self, node, label):
        if isinstance(node, ast.Call) and last(node.func) in {'partial', 'persistent'} and node.args:
            node = node.args[0]
        node = self.bindings.get(dotted(node), node)
        if isinstance(node, ast.Lambda):
            key = self.prefix + '.lambda_' + str(node.lineno) + '_' + str(node.col_offset)
            self.defs[key] = (self.path, node.lineno, *facts(node, self.rna), self.module, self.cls)
            self.labels[key].add(label)
            return
        if dotted(node):
            self.sites.append((self.module, self.prefix, self.cls, dotted(node), label))

    def visit_Tuple(self, node):
        if len(node.elts) == 2 and (kind := event(node.elts[0])) and not event(node.elts[1]):
            self.mark(node.elts[1], kind)
        self.generic_visit(node)

    def visit_Assign(self, node):
        call = node.value
        if isinstance(call, ast.Call) and dotted(call.func) == 'classmethod' and call.args:
            if any(isinstance(t, ast.Attribute) and t.attr == 'poll' for t in node.targets):
                self.mark(call.args[0], 'ui_poll')
        self.generic_visit(node)

    def visit_Call(self, node):
        full, method = dotted(node.func), last(node.func)
        kw = {x.arg: x.value for x in node.keywords}
        if method == 'subscribe_rna' and 'notify' in kw:
            self.mark(kw['notify'], 'msgbus')
        if method.endswith('Property'):
            for key in ('get', 'set', 'update', 'items', 'poll', 'search'):
                value = kw.get(key)
                if isinstance(value, ast.Call) and dotted(value.func) in self.factory:
                    self.sites.append((self.module, self.prefix, self.cls, self.factory[dotted(value.func)],
                                       'property_' + key))
                elif value is not None and not isinstance(value, ast.Call):
                    self.mark(value, 'property_' + key)
        if method == 'event_timer_add' and self.cls:
            self.labels[self.cls + '.modal'].add('event_timer')
        if node.args:
            cb = node.args[0]
            loops = {k: v for group in self.loops for k, v in group.items()}
            if method in {'draw_handler_add', 'draw_cursor_add'}:
                for target in loops.get(dotted(cb)) or (cb,):
                    self.mark(target, method.removesuffix('_add'))
                if len(node.args) > 1:
                    for arg in seq(node.args[1]):
                        if isinstance(arg, ast.Lambda):
                            self.mark(arg, 'draw_delegate')
            if full.endswith('timers.register'):
                self.mark(cb, 'timer')
            if method in {'append', 'prepend'} and isinstance(node.func, ast.Attribute):
                owner = node.func.value
                if kind := event(owner):
                    self.mark(cb, kind)
                for value in loops.get(dotted(owner), ()):
                    if (kind := event(value)) and dotted(cb) not in loops and not isinstance(cb, ast.Call):
                        self.mark(cb, kind)
                if (method == 'prepend' or '_MT_' in full or
                        dotted(owner) in {'menu', 'host'} and isinstance(cb, ast.Name) and cb.id in {'draw', '_workspaces'}):
                    for target in loops.get(dotted(cb)) or (cb,):
                        self.mark(target, 'ui_hook')
        self.generic_visit(node)

    def resolve(self, module, scope, cls, ref):
        head, _, rest = ref.partition('.')
        if head in {'self', 'cls'}:
            key = cls + '.' + rest
            return key if key in self.defs else None
        while scope:
            key = scope + '.' + ref
            if key in self.defs:
                return key
            if scope == module:
                break
            scope = scope.rpartition('.')[0]
        key = self.imports[module].get(head, head) + ('.' + rest if rest else '')
        parts = key.split('.')
        for i in range(len(parts)-2, 0, -1):
            owner = '.'.join(parts[:i])
            mapped = self.imports.get(owner, {}).get(parts[i])
            if mapped:
                key = mapped + '.' + '.'.join(parts[i+1:])
                break
        return key if key in self.defs else None

    def entries(self):
        unresolved = set()
        for module, scope, cls, ref, label in self.sites:
            key = self.resolve(module, scope, cls, ref)
            if key:
                self.labels[key].add(label)
            elif label != 'property_items':
                unresolved.add((module, ref, label))
        for item in sorted(unresolved):
            print('unresolved', *item, file=sys.stderr)
        for key in sorted(self.labels.keys() & self.defs.keys()):
            path, line, direct, *_ = self.defs[key]
            labels = self.labels[key]
            if len(labels) > 1:
                labels.discard('persistent')
            visited, work = set(), {key}
            evidence = {}
            for depth in range(3):
                layer = work - visited
                visited |= layer
                work = set()
                for symbol in sorted(layer):
                    _, _, flags, calls, mod, cls = self.defs[symbol]
                    for flag in sorted(flags):
                        evidence.setdefault(flag, symbol)
                    if depth < 2:
                        for call in calls:
                            if dest := self.resolve(mod, symbol, cls, call):
                                work.add(dest)
            yield (key, path, line, labels, direct, evidence)


def category(label):
    if label.startswith(('save_', 'load_', 'undo_', 'redo_', 'frame_change_', 'depsgraph_update_')):
        return label.split('_')[0]
    if label.startswith('property_'):
        return 'property'
    return label


def report(audit, details):
    writer = csv.writer(sys.stdout, lineterminator='\n')
    counts = defaultdict(Counter)
    if details:
        writer.writerow(['符号', '源码', '行', '事件', '直接证据', '两层内证据及首个匹配函数'])
    for key, path, line, labels, direct, evidence in audit.entries():
        if details:
            writer.writerow([key, path, line, ' '.join(sorted(labels)), ' '.join(sorted(direct)),
                             ' '.join(f'{f}={symbol}' for f, symbol in sorted(evidence.items()))])
        family = ('OPERATOR_METHODS' if any(label.startswith('operator_') for label in labels)
                  else 'OTHER_CALLBACKS')
        for group in {'ALL', family} | {category(s) for s in labels}:
            c = counts[group]
            c['definitions'] += 1
            c['direct'] += int('loop' in direct)
            for flag in ('loop', 'geometry', 'objects', 'bulk', 'mesh_api', 'ops', 'evaluation', 'projection'):
                c[flag] += int(flag in evidence)
            c['RNA'] += int(any(f.startswith('RNA:') for f in evidence))
    if not details:
        writer.writerow(['回调分类', '定义数', '直接循环', '含调用循环', '遍历几何', '遍历对象', '自研RNA',
                         '批量读写', '网格API', '操作器调用', '求值', '投影或射线'])
        for k in sorted(counts):
            writer.writerow([k, *(counts[k][name] for name in (
                'definitions', 'direct', 'loop', 'geometry', 'objects', 'RNA', 'bulk', 'mesh_api',
                'ops', 'evaluation', 'projection'))])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--details', action='store_true')
    args = parser.parse_args()
    source = ROOT / 'scripts'
    files = sorted((source / 'modules/axismeld').rglob('*.py')) + sorted((source / 'startup').rglob('*axismeld*.py'))
    inventory = Inventory()
    for path in files:
        inventory.scan(path)
    for path in sorted((source / 'startup/bl_ui').glob('*.py')):
        if path not in files:
            inventory.scan(path, host=True)
    print(f'{len(files)} project files, {len(inventory.rna)} RNA names', file=sys.stderr)
    report(inventory, args.details)
