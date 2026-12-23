# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Find verified object sets from a specific Outliner and its source viewport."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from uuid import uuid4

import bpy
from axismeld import menubar_runtime as route, quick_sets as quick, set_management as sets
from . import space_axismeld_sets as editor, space_outliner
from .space_axismeld_layout import is_maya_panel, _t

_epoch = 0
# Native enum search copies RNA properties onto a button and executes a new
# operator. Keep strings alive for context-free enum reads too. Esc sends no
# callback, so supersede old requests per window and bound closed-window residue.
_searches = {}


@dataclass(frozen=True)
class Match:
    token: str
    label: str
    hits: int
    members_digest: bytes


@dataclass(frozen=True)
class Lookup:
    origin: str
    selected: bool
    targets: frozenset[int]
    matches: tuple[Match, ...]
    blocked: int


def require(ok, reason='MISSING'):
    if not ok:
        raise sets.SetError(reason)


@bpy.app.handlers.persistent
def invalidate(*_):
    global _epoch
    _epoch += 1
    _searches.clear()


def fingerprint(keys):
    return sha256('|'.join(keys).encode('ascii')).digest()


def query(scene, targets):
    """Inspect only requested tags and their scene records. Ignore all UI selection."""
    targets = tuple(targets)
    require(targets, 'EMPTY')
    require(all(isinstance(o, bpy.types.Object) and sets.writable(o) for o in targets), 'READ_ONLY')
    ids = frozenset(o.session_uid for o in targets)
    tags = {tag.partition(':')[0] for o in targets for tag in getattr(o, quick.TAGS).split()}
    if not tags:
        return (), 0
    records = [record for record in quick.rows(scene) if record[0] in tags]
    if not records:
        return (), 0
    by_token = quick._candidates(scene, records)
    matches = []
    blocked = 0
    for record in records:
        token, label, _ = record
        slots = by_token[token]
        if any(o is False for o in slots):
            blocked += 1
            continue
        resolved = quick._resolve(scene, record, slots)
        if len(resolved) != len(slots) or len(set(resolved.values())) != len(slots):
            blocked += 1
            continue
        count = sum(o.session_uid in ids for o in slots)
        if count:
            digest = fingerprint(sets.member_key(o, 'OBJECT') for o in slots)
            matches.append(Match(token, label, count, digest))
    return tuple(matches), blocked


def _row(context):
    require(context.mode == 'OBJECT' and context.area and context.area.type == 'OUTLINER')
    require(space_outliner._maya_outliner(context) and editor.bar.enabled(context)
            and not context.preferences.view.use_axismeld_blender_ui)
    obj = getattr(context, 'id', None)
    require(isinstance(obj, bpy.types.Object))
    return obj


def origin(context):
    """Keep the menu draw path independent of the set directory and scene size."""
    obj = _row(context)
    source = route.source_token(context)
    require(route._from_token(context, source, True))
    return json.dumps([_epoch, context.workspace.as_pointer(), context.area.as_pointer(),
                       context.space_data.as_pointer(), context.scene.session_uid,
                       obj.session_uid, source], separators=(',', ':'))


def recheck(context, ticket):
    require(isinstance(ticket, str) and ticket and len(ticket) < 1024)
    obj = _row(context)
    try:
        fields = json.loads(ticket)
    except (ValueError, RecursionError) as exc:
        raise sets.SetError('MISSING') from exc
    require(isinstance(fields, list) and len(fields) == 7 and all(type(i) is int for i in fields[:-1]))
    require(fields[:-1] == [_epoch, context.workspace.as_pointer(), context.area.as_pointer(),
                            context.space_data.as_pointer(), context.scene.session_uid, obj.session_uid])
    source = route._from_token(context, fields[-1], True)
    require(source and source.view_layer == context.view_layer)
    require(source.scene.objects.get(obj.name) == obj or any(item == obj for item in source.scene.objects))
    return source, obj


def view_targets(view, row, selected):
    require(is_maya_panel(view) and editor.bar.enabled(view) and view.mode == 'OBJECT'
            and not view.preferences.view.use_axismeld_blender_ui)
    objects = tuple(view.selected_objects) if selected else (row,)
    require(objects, 'EMPTY')
    return objects


def lookup(context, ticket, selected):
    source, row = recheck(context, ticket)
    with route._override(source):
        view = bpy.context
        objects = view_targets(view, row, selected)
        matches, blocked = query(view.scene, objects)
        return Lookup(ticket, selected, frozenset(o.session_uid for o in objects), matches, blocked)


def locate(view, targets, match):
    """Reuse the actual editor snapshot. Stage it before touching any existing panel."""
    records = quick.rows(view.scene)
    require(sets.find(records, match.token)[1] == match.label)
    summary, snapshot = editor._read_snapshot(view, match.token)
    entries = snapshot[3]
    require(match.members_digest == fingerprint(entry[-1] for entry in entries))
    keys = {str(uid) + '/OBJECT' for uid in targets}
    hits = [i for i, entry in enumerate(entries) if entry[-1] in keys]
    require(hits and len(hits) == match.hits)
    old = editor.state(view)
    text = old.query if old and old.query.strip().casefold() in match.label.casefold() else ''
    visible = [token for token, label, _ in records if text.strip().casefold() in label.casefold()]
    page = visible.index(match.token) // editor._LIMIT
    editor._open(view)
    browser = editor.state(view)
    if browser.query != text:
        browser.query = text
    browser.page = page
    browser.token, browser.summary = match.token, summary
    browser.detail_page = hits[0] // editor._LIMIT
    editor._snapshots[browser.name] = snapshot
    view.area.tag_redraw()


def choose(context, result, token):
    require(isinstance(result, Lookup))
    match = next((m for m in result.matches if m.token == token), None)
    require(match)
    source, row = recheck(context, result.origin)
    with route._override(source):
        view = bpy.context
        objects = view_targets(view, row, result.selected)
        require(result.targets == frozenset(o.session_uid for o in objects))
        locate(view, result.targets, match)


_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _search_items(context, matches):
    # Search ranks by display text. Keep the original searchable, and put the
    # distinguishing tail up front when long names would clip identically.
    names = {match.label for match in matches}
    heads = Counter(label[:12] for label in names)
    items = []
    for number, match in enumerate(matches, 1):
        label = match.label
        if len(label) > 12 and heads[label[:12]] > 1:
            label = f'[{number}] {label[-4:]} · {label}'
            while label in names:
                label = '·' + label
        hint = _t(context, f'{match.hits} matched', f'命中 {match.hits} 项')
        items.append((match.token, label, hint))
    return tuple(items)


class OBJECT_OT_axismeld_find_parents(bpy.types.Operator):
    """Show the quick select sets containing an object without changing selection"""
    bl_idname = 'object.axismeld_find_parents'
    bl_label = 'Find Quick Select Sets'
    bl_options = {'INTERNAL'}
    bl_property = 'choice'
    selected: bpy.props.BoolProperty(options={'SKIP_SAVE', 'HIDDEN'})

    def _error(self, context, error):
        messages = editor.bar._QUICK_ERRORS
        self.report({'WARNING'}, _t(context, *messages.get(str(error), messages['DATA'])))
        return {'CANCELLED'}

    request: bpy.props.StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    def items(self, _context):
        entry = _searches.get(self.request)
        return entry[2] if entry else ()

    # User labels such as "Cube" must not be translated to another set's name.
    choice: bpy.props.EnumProperty(items=items, translation_context='AXISMELD_SET_NAME', options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            ticket = getattr(context, 'axismeld_reverse_origin', '')
            window = context.window.as_pointer()
            for key, entry in tuple(_searches.items()):
                if entry[0] == window:
                    del _searches[key]
            result = lookup(context, ticket, self.selected)
            if result.blocked:
                self.report({'WARNING'}, _t(context, 'Skipped unresolved sets', '已跳过无法核实的集合'))
            matches = result.matches
            if not matches:
                self.report({'INFO'}, _t(context, 'No verified quick sets', '未找到可验证的快速选择集'))
                return {'CANCELLED'}
            if len(matches) == 1:
                choose(context, result, matches[0].token)
                return {'FINISHED'}
            items = _search_items(context, matches)
            self.request = uuid4().hex
            if len(_searches) >= 16:
                del _searches[next(iter(_searches))]
            _searches[self.request] = (window, result, items)
            context.window_manager.invoke_search_popup(self)
            return {'INTERFACE'}
        except _ERRORS as exc:
            return self._error(context, exc)

    def execute(self, context):
        try:
            entry = _searches.get(self.request)
            require(entry and entry[0] == context.window.as_pointer())
            token = self.choice
            del _searches[self.request]
            choose(context, entry[1], token)
            return {'FINISHED'}
        except _ERRORS as exc:
            return self._error(context, exc)


class OUTLINER_OT_axismeld_outliner_frame_selected(bpy.types.Operator):
    bl_idname = 'outliner.axismeld_outliner_frame_selected'
    bl_label = 'Frame Selection in 3D View'
    bl_options = {'INTERNAL'}

    @classmethod
    def description(cls, context, properties):
        return _t(context, 'Frame the visible selection in the largest 3D view in this window. '
                  'Requires Sync Selection and a selected object row',
                  '在本窗口最大的 3D 视窗框显可见的选中对象。需开启同步选择，并右键单击选中的对象行')

    def execute(self, context):
        from axismeld.viewport_actions import frame_available
        try:
            source, obj = recheck(context, getattr(context, 'axismeld_reverse_origin', ''))
            require(context.space_data.use_sync_select and not context.window.modal_operators)
            with route._override(source):
                view = bpy.context
                space = view.space_data
                require(view.mode == 'OBJECT' and not space.region_quadviews and
                        not space.lock_object and not space.lock_cursor and
                        obj.select_get(view_layer=view.view_layer) and
                        obj.visible_get(view_layer=view.view_layer, viewport=space) and
                        frame_available(view) and bpy.ops.view3d.view_selected.poll())
                return bpy.ops.view3d.view_selected('EXEC_DEFAULT', False, use_all_regions=False,
                                                    use_axismeld_children=False, use_axismeld_center=False)
        except _ERRORS:
            self.report({'WARNING'}, _t(context, 'Select a visible object in a free 3D view and reopen the menu',
                                       '请选中自由视窗中的可见对象，再重新打开菜单'))
            return {'CANCELLED'}


def draw(self, context):
    try:
        ticket = origin(context)
    except _ERRORS:
        return
    col = self.layout.column()
    col.separator()
    col.context_string_set('axismeld_reverse_origin', ticket)
    col.operator_context = 'INVOKE_REGION_WIN'
    col.operator('object.axismeld_find_parents', text=_t(context, 'Quick Sets of This Object',
                                                '所属快速选择集'), translate=False).selected = False
    col.operator('object.axismeld_find_parents', text=_t(context, 'Quick Sets of Any Viewport Selection',
                                                '查找视口所选对象的快速集（任一）'), translate=False).selected = True
    row = col.row()
    row.enabled = context.space_data.use_sync_select
    row.operator('outliner.axismeld_outliner_frame_selected', icon='ZOOM_SELECTED', translate=False,
                 text=_t(context, 'Frame Selection in 3D View', '在 3D 视窗框显选中对象'))


def _hooks():
    return bpy.app.handlers.load_pre, bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre


def register_props():
    bpy.types.OUTLINER_MT_object.append(draw)
    for hook in _hooks():
        if invalidate not in hook:
            hook.append(invalidate)


def unregister_props():
    invalidate()
    for hook in _hooks():
        if invalidate in hook:
            hook.remove(invalidate)
    bpy.types.OUTLINER_MT_object.remove(draw)


classes = (OBJECT_OT_axismeld_find_parents, OUTLINER_OT_axismeld_outliner_frame_selected)
