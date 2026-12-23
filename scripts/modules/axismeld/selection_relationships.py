# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One selected-object relationship at a time, on an explicit confirmation."""

from dataclasses import dataclass
from hashlib import sha256

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, IntProperty, StringProperty

from . import menubar_runtime, object_partitions, quick_sets, set_management, set_origins, window_layers
from .translations import iface


LAYERS = 'window.collection_membership'
PARTS = 'window.partition_membership'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def target(context, key):
    if key not in {LAYERS, PARTS} or context.mode != 'OBJECT':
        return None
    active = context.active_object
    selected = context.selected_objects
    if not active or active not in selected:
        return None
    ids = sorted(obj.session_uid for obj in selected)
    return (key, context.workspace.session_uid, context.scene.session_uid, context.view_layer.as_pointer(),
            active.session_uid, len(ids), sha256(repr(ids).encode()).hexdigest())


def available(context, key):
    try:
        ok, reason = window_layers.available(context)
        if not ok:
            return False, reason
        if not target(context, key):
            return False, 'Select the active object in Object Mode'
        if key == PARTS and not getattr(context.scene, object_partitions.FIELD, ''):
            return False, 'Create an object set partition first'
        return True, ''
    except _ERRORS:
        return False, 'Source window is unavailable'


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_selection_relationships('INVOKE_DEFAULT', True, key=key, action='VIEW')


@dataclass(frozen=True)
class _Relation:
    token: str
    label: str
    parent: str
    hits: int
    count: int
    add: bool
    remove: bool
    members: frozenset
    owner: str = ''


def _collections(context, selected, write):
    from bl_ui.space_axismeld_layer_edit import _writable

    pending = list(context.view_layer.layer_collection.children)
    seen = set()
    while pending:
        layer = pending.pop()
        if layer.exclude or not layer.visible_get():
            continue
        pending.extend(layer.children)
        collection = layer.collection
        if collection in seen:
            continue
        seen.add(collection)
        direct = frozenset(ob.session_uid for ob in collection.objects)
        hits = len(selected.intersection(direct))
        edit = write and _writable(collection)
        yield _Relation(str(collection.session_uid), collection.name_full, '', hits, len(direct),
                        edit and hits < len(selected), edit and hits > 0, direct)


def _partitions(scene, selected, write):
    partitions = object_partitions.rows(scene)
    records = {row[0]: row for row in quick_sets.rows(scene)}
    linked = set_origins.object_links(scene)
    tokens = {token for _, _, group in partitions for token in group}
    if not tokens <= records.keys():
        raise ValueError('Missing object set')
    candidates = quick_sets._candidates(scene, [records[token] for token in tokens])
    for owner, name, group in partitions:
        active = set()
        groups = []
        for token in group:
            record = records[token]
            members = quick_sets._complete(scene, record, slots=candidates[token])
            ids = frozenset(ob.session_uid for ob in members)
            if token in linked or not ids.isdisjoint(active):
                raise ValueError('Invalid partition')
            active.update(ids)
            groups.append((token, record[1], ids))
        used = len(selected.intersection(active))
        for token, label, ids in groups:
            hits = len(selected.intersection(ids))
            yield _Relation(token, label, name, hits, len(ids),
                            write and hits == used and hits < len(selected),
                            write and 0 < hits < len(ids), ids, owner)


def _snapshot(context, key):
    if not available(context, key)[0]:
        return None
    subjects = tuple(context.selected_objects)
    selected = {obj.session_uid for obj in subjects}
    write = (set_management.writable(context.scene) and all(map(set_management.writable, subjects)) and
             set(subjects).issubset(context.selectable_objects))
    if key == LAYERS:
        items = _collections(context, selected, write and bpy.ops.outliner.axismeld_layer_edit.poll())
    else:
        items = _partitions(context.scene, selected, write)
    return target(context, key), tuple(sorted(items, key=lambda item: (
        not item.hits, item.parent, item.label, item.token)))


class AXISMELD_PG_relation(bpy.types.PropertyGroup):
    parent_label: StringProperty()
    caption: StringProperty()
    counts: StringProperty()
    can_add: BoolProperty()
    can_remove: BoolProperty()


class AXISMELD_UL_relations(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        if item.parent_label:
            row.label(text=item.parent_label, translate=False, icon='LINKED')
        row.label(text=item.caption, translate=False)
        row.label(text=item.counts, translate=False)


def _reset_action(self, context):
    self.action = 'VIEW'


class OBJECT_OT_axismeld_selection_relationships(bpy.types.Operator):
    bl_idname = 'object.axismeld_selection_relationships'
    bl_label = 'Selected Object Membership'
    bl_options = {'INTERNAL', 'UNDO'}

    key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    north_origin: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    initial_collection: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: EnumProperty(items=(('VIEW', 'View Only', ''), ('ADD', 'Add Selection', ''),
                                ('REMOVE', 'Remove Selection', '')), options={'SKIP_SAVE'})
    items_view: CollectionProperty(type=AXISMELD_PG_relation, options={'SKIP_SAVE'})
    row_index: IntProperty(options={'SKIP_SAVE'}, min=0, update=_reset_action)

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        self._north = self.north_origin
        try:
            self._original = _snapshot(context, self.key)
        except _ERRORS:
            self.report({'WARNING'}, iface('Membership is incomplete or ambiguous'))
            return {'CANCELLED'}
        if not self._original or not self._original[1]:
            self.report({'WARNING'}, iface('No visible collections or object set partitions'))
            return {'CANCELLED'}
        self.items_view.clear()
        for item in self._original[1]:
            row = self.items_view.add()
            row.name = row.caption = item.label
            row.parent_label = item.parent
            row.counts = f'{item.hits} / {item.count}'
            row.can_add, row.can_remove = item.add, item.remove
        if self.initial_collection:
            index = next((i for i, item in enumerate(self._original[1])
                          if item.token == self.initial_collection), None)
            if index is None or self.key != LAYERS:
                return {'CANCELLED'}
            self.row_index = index
        title = 'Collection Membership (Selection)' if self.key == LAYERS else 'Partitioned Object Sets (Selection)'
        return context.window_manager.invoke_props_dialog(self, title=iface(title), translate=False, width=500)

    def draw(self, context):
        layout = self.layout
        layout.label(text=iface('Selected objects: {count}').format(count=self._original[0][-2]),
                     translate=False, icon='OBJECT_DATA')
        if self.key == LAYERS:
            layout.label(text='Visible collections · Selected direct members / Total direct members')
        else:
            layout.label(text='Partition · Object set · Selected members / Total members')
        layout.template_list('AXISMELD_UL_relations', '', self, 'items_view', self, 'row_index', rows=7)
        row = layout.row(align=True)
        item = self.items_view[self.row_index] if 0 <= self.row_index < len(self.items_view) else None
        for value, enabled in (('VIEW', True), ('ADD', item and item.can_add),
                               ('REMOVE', item and item.can_remove)):
            cell = row.row(align=True)
            cell.enabled = bool(enabled)
            cell.prop_enum(self, 'action', value)
        if item and self.action != 'VIEW':
            label = ' · '.join(filter(None, (item.parent_label, item.caption)))
            layout.label(text=label, icon=self.action, translate=False)
        if self.key == LAYERS:
            layout.label(text='May affect rendering in shared scenes', icon='INFO')
        else:
            layout.label(text='Sets must stay nonempty and mutually exclusive in each partition', icon='INFO')

    def execute(self, context):
        original = getattr(self, '_original', None)
        if not original or self.action == 'VIEW':
            return {'CANCELLED'}
        self._original = None
        try:
            source = menubar_runtime._from_token(context, self._source, True)
            if not source or not 0 <= self.row_index < len(original[1]):
                return {'CANCELLED'}
            with menubar_runtime._override(source):
                ctx = bpy.context
                if self._north:
                    from . import north_membership
                    if self.key != LAYERS or not north_membership.still_open(ctx, self._north):
                        self.report({'WARNING'}, iface('Source or selection changed. Reopen the command.'))
                        return {'CANCELLED'}
                if target(ctx, self.key) != original[0] or _snapshot(ctx, self.key) != original:
                    self.report({'WARNING'}, iface('Source or selection changed. Reopen the command.'))
                    return {'CANCELLED'}
                item = original[1][self.row_index]
                if not (item.add if self.action == 'ADD' else item.remove):
                    return {'CANCELLED'}
                if self.key == LAYERS:
                    return bpy.ops.outliner.axismeld_layer_edit(
                        'EXEC_DEFAULT', False, token=item.token, action=self.action)
                quick_sets.edit(bpy.data, ctx.scene, self.action, token=item.token,
                                members=quick_sets.selected(ctx))
                return {'FINISHED'}
        except _ERRORS:
            self.report({'WARNING'}, iface('Membership is incomplete or ambiguous'))
            return {'CANCELLED'}


classes = (AXISMELD_PG_relation, AXISMELD_UL_relations, OBJECT_OT_axismeld_selection_relationships)
