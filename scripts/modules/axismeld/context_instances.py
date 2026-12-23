# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Select real instance objects referencing collections containing the captured mesh object."""

from . import context_history as history, context_view
from .context_history import _text

KEY = 'context.collection_instances'
COMMANDS = frozenset({KEY})
_TARGET = 'Requires an active selected mesh in Object Mode'
_ERRORS = history._ERRORS + (KeyError, IndexError)


def available(context, command, *, cache=None):
    from .context_attributes import _target

    try:
        if (command == KEY and context.region.type == 'WINDOW' and
                not context.window_manager.is_interface_locked):
            obj = _target(context)
            if obj and obj.type == 'MESH' and obj.mode == 'OBJECT' and not obj.hide_select:
                return True, ''
    except _ERRORS:
        pass
    return False, _TARGET


def run(context, command):
    import bpy

    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_collection_instances('INVOKE_REGION_WIN', True)


def _capture(context):
    from . import menubar_runtime as runtime

    token = runtime.source_token(context)
    if not token or not available(context, KEY)[0]:
        return None, ()
    source, layer, view = context.active_object, context.view_layer, context.space_data
    eligible = context_view.selectable(context)
    if source not in eligible:
        return None, ()
    selected = tuple(sorted((history._identity(obj), obj in eligible)
                            for obj in layer.objects if obj.select_get(view_layer=layer)))
    matches = {}
    rows = []
    for obj in eligible:
        if (obj == source or obj.mode != 'OBJECT' or obj.instance_type != 'COLLECTION' or
                obj.hide_select or not obj.visible_get(view_layer=layer, viewport=view)):
            continue
        collection = obj.instance_collection
        if not collection:
            continue
        uid = collection.session_uid
        if uid not in matches:
            # Native collection membership follows child collections, not nested instance objects.
            matches[uid] = any(member == source for member in collection.all_objects)
        if matches[uid]:
            record = history._identity(obj), (uid, collection.as_pointer(), collection.name_full)
            rows.append((record, obj))
    rows.sort(key=lambda row: (row[1].name_full.casefold(), row[1].session_uid))
    local = view.local_view
    proof = (token, context.workspace.session_uid, view.as_pointer(), local.as_pointer() if local else 0,
             history._identity(source), selected, tuple(record for record, obj in rows))
    return proof, tuple(obj for record, obj in rows)


def _classes():
    try:
        import bpy
        from bpy.props import BoolProperty, CollectionProperty, IntProperty, StringProperty
    except ImportError:
        return ()

    class AXISMELD_PG_instance_row(bpy.types.PropertyGroup):
        source_collection: StringProperty()

    class AXISMELD_UL_collection_instances(bpy.types.UIList):
        def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
            row = layout.split(factor=.5)
            row.label(text=item.name, icon='EMPTY_DATA', translate=False)
            row.label(text=item.source_collection, icon='OUTLINER_COLLECTION', translate=False)

    class OBJECT_OT_axismeld_collection_instances(bpy.types.Operator):
        bl_idname = 'object.axismeld_collection_instances'
        bl_label = 'Select Collection Instances'
        bl_options = {'INTERNAL', 'UNDO'}

        entries: CollectionProperty(type=AXISMELD_PG_instance_row, options={'SKIP_SAVE'})
        index: IntProperty(default=0, options={'SKIP_SAVE'})
        select_all: BoolProperty(default=False, options={'SKIP_SAVE'})

        def invoke(self, context, _event):
            try:
                proof, targets = _capture(context)
            except _ERRORS:
                return {'CANCELLED'}
            if not proof or not targets:
                self.report({'INFO'}, _text(context, 'No selectable collection instances in this view.',
                                            '此视图中没有可选的匹配集合实例。'))
                return {'CANCELLED'}
            self._proof = proof
            self._drawn = None
            self.entries.clear()
            for (identity, collection) in proof[-1]:
                row = self.entries.add()
                row.name = identity[0][2]
                row.source_collection = collection[2]
            self.index = 0
            self.select_all = False
            title = _text(context, 'Collection Instances', '集合实例') + ' · ' + context.active_object.name_full
            scale = max(.5, context.preferences.system.ui_scale)
            width = max(260, min(580, int(context.window.width / scale) - 56))
            return context.window_manager.invoke_props_dialog(
                self, width=width, title=title, confirm_text=_text(context, 'Select', '选择'), translate=False)

        def check(self, context):
            return True

        def draw(self, context):
            layout = self.layout
            count = len(self.entries)
            row = layout.split(factor=.5)
            row.label(text=_text(context, f'Instances ({count})', f'实例物体（{count}）'), translate=False)
            row.label(text=_text(context, 'Source Collection', '来源集合'), translate=False)
            layout.template_list('AXISMELD_UL_collection_instances', '', self, 'entries',
                                 self, 'index', rows=min(8, count), maxrows=12)
            layout.prop(self, 'select_all', translate=False,
                        text=_text(context, f'Select all {count}, including filtered rows',
                                   f'选择全部 {count} 个实例，含列表筛选隐藏项'))
            if not self.select_all and 0 <= self.index < count:
                layout.label(text=self.entries[self.index].name, icon='RESTRICT_SELECT_OFF', translate=False)
            self._drawn = self.index, self.select_all

        def execute(self, context):
            from . import menubar_runtime as runtime

            proof = getattr(self, '_proof', None)
            if (not proof or self._drawn != (self.index, self.select_all) or
                    not self.select_all and not 0 <= self.index < len(proof[-1])):
                return {'CANCELLED'}
            try:
                source = runtime._from_token(context, proof[0], True)
                if source:
                    with runtime._override(source):
                        current, targets = _capture(bpy.context)
                        if current == proof and targets:
                            chosen = targets if self.select_all else (targets[self.index],)
                            return history._apply_changes(self, bpy.context, chosen, select=True)
            except _ERRORS:
                pass
            self.report({'WARNING'}, _text(context, 'Source, selection or instances changed. Reopen the list.',
                                           '来源、选择或实例已变化，请重新打开列表。'))
            return {'CANCELLED'}

    return AXISMELD_PG_instance_row, AXISMELD_UL_collection_instances, OBJECT_OT_axismeld_collection_instances


classes = _classes()
