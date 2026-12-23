# SPDX-License-Identifier: GPL-2.0-or-later
"""Mark existing collections or place an already loaded collection asset."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from . import menubar_runtime
from .translations import iface


_TITLES = {'DEFINITION': 'Mark Existing Collection as Asset',
           'REFERENCE': 'Place Collection Asset Instance'}
_STALE = 'Source or collection changed. Reopen the command.'
_INVALID = 'Choose a nonempty collection without nested instances or missing data'
_DEST = 'Choose a visible local destination outside assets and instances'
_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def _local(item):
    return item.is_editable and not item.library and not item.override_library


def _eligible(item, action):
    if (item.is_embedded_data or item.is_evaluated or item.is_missing or
            item.override_library or not (item.objects or item.children)):
        return False
    if action == 'DEFINITION':
        return item.asset_data is None and _local(item)
    return (item.asset_data is not None and not item.is_library_indirect and
            not (item.library and item.library.is_missing))


def _allowed(context, action):
    try:
        view = context.space_data
        prefs = context.preferences.edit
        if (context.mode != 'OBJECT' or view.type != 'VIEW_3D' or
                context.window_manager.is_interface_locked or context.screen.is_animation_playing or
                not prefs.use_global_undo or not prefs.undo_steps or not _local(context.scene)):
            return False
        if action == 'REFERENCE':
            layer = context.view_layer.active_layer_collection
            dest = layer.collection
            if (view.local_view or view.use_local_collections or not view.show_object_viewport_empty or
                    not view.show_object_select_empty or not layer.visible_get() or
                    context.collection != dest or not _local(dest) or dest.hide_select or
                    dest.hide_viewport or dest.asset_data or not bpy.ops.object.collection_instance_add.poll()):
                return False
        return any(_eligible(item, action) for item in bpy.data.collections)
    except _ERRORS:
        return False


def _destination(context):
    layer = context.view_layer.active_layer_collection
    dest = layer.collection
    cursor = tuple(context.scene.cursor.location)
    if not all(map(isfinite, cursor)):
        raise ValueError(_DEST)
    # Adding inside an instanced collection also edits every instance of that ancestor.
    # Check all incoming paths, including alternate links in other scenes.
    if dest != context.scene.collection:
        parents = {}
        for parent in bpy.data.collections:
            for child in parent.children:
                parents.setdefault(child, []).append(parent)
        ancestors = {dest}
        stack = [dest]
        while stack:
            for parent in parents.get(stack.pop(), ()):
                if parent not in ancestors:
                    ancestors.add(parent)
                    stack.append(parent)
        if (any(c.asset_data or c.hide_select or c.hide_viewport or not _local(c) for c in ancestors)
                or any(ob.instance_collection in ancestors for ob in bpy.data.objects)
                or any(c in ancestors for scene in bpy.data.scenes if scene != context.scene
                       for c in scene.collection.children)):
            raise ValueError(_DEST)
    return layer.as_pointer(), dest.session_uid, dest.name, cursor


def _source(context, action):
    if not _allowed(context, action):
        raise ValueError(_STALE)
    active = context.active_object
    return (action, context.workspace.session_uid, context.space_data.as_pointer(),
            active.session_uid if active else None,
            frozenset(obj.session_uid for obj in context.selected_objects),
            _destination(context) if action == 'REFERENCE' else None)


def _identity(item):
    return item.session_uid, item.name, item.library.filepath if item.library else ''


def _snapshot(item, destination):
    # A collection DAG may have several paths to one child. Only a back-edge is a cycle.
    stack = [(item, False)]
    visiting = set()
    done = set()
    members = set()
    tree = []
    while stack:
        current, closing = stack.pop()
        if closing:
            visiting.remove(current)
            done.add(current)
            continue
        if current in done:
            continue
        if destination and current.session_uid == destination[1]:
            raise ValueError('The destination cannot be the definition or one of its children')
        if current in visiting or current.is_missing:
            raise ValueError(_INVALID)
        visiting.add(current)
        stack.append((current, True))
        children = tuple(current.children)
        stack.extend((child, False) for child in children)
        objects = []
        for obj in current.objects:
            if (obj.instance_collection or obj.is_missing or
                    (obj.data and obj.data.is_missing)):
                raise ValueError(_INVALID)
            members.add(obj.session_uid)
            objects.append((obj.session_uid, obj.name, obj.parent.session_uid if obj.parent else 0))
        tree.append((_identity(current), tuple(c.session_uid for c in children), tuple(objects)))
    offset = tuple(item.instance_offset)
    if not members or not all(map(isfinite, offset)):
        raise ValueError(_INVALID)
    return len(members), offset, item.use_fake_user, tuple(tree)


def _choose(op):
    identity = op._choices.get(op.collection_name)
    if not identity:
        raise ValueError('Choose an existing collection')
    item = next((c for c in bpy.data.collections if c.session_uid == identity[0]), None)
    if not item or _identity(item) != identity or not _eligible(item, op.action):
        raise ValueError(_STALE)
    return item


def _choices(action):
    result = {}
    for item in bpy.data.collections:
        if _eligible(item, action):
            label = item.name_full
            while label in result:
                label += ' ·'
            result[label] = _identity(item)
    return result


def _search(props, _context, _text):
    return list(_choices(props.action))


def _changed(op):
    op._picked = op.collection_name
    op._plan = None
    op._issue = _STALE
    try:
        if _choices(op.action).get(op._picked) != op._choices.get(op._picked):
            return
        op._plan = _snapshot(_choose(op), op._origin[-1])
    except ValueError as exc:
        op._issue = str(exc)
    except _ERRORS:
        pass


def _mark(item, description='', author=''):
    fake = item.use_fake_user
    try:
        item.asset_mark()
        metadata = item.asset_data
        if metadata is None or not item.use_fake_user:
            raise RuntimeError
        if description:
            metadata.description = description
        if author:
            metadata.author = author
        if ((description and metadata.description != description) or
                (author and metadata.author != author)):
            raise RuntimeError
    except _ERRORS:
        if item.asset_data is not None:
            item.asset_clear()
        item.use_fake_user = fake
        if item.asset_data is not None or item.use_fake_user != fake:
            raise RuntimeError
        return False
    return True


class OBJECT_OT_axismeld_scene_assembly(bpy.types.Operator):
    bl_idname = 'object.axismeld_scene_assembly'
    bl_label = 'Collection Assets'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=tuple((key, title, '') for key, title in _TITLES.items()),
                         options={'HIDDEN', 'SKIP_SAVE'})
    use_metadata: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    asset_description: StringProperty(name='Description', options={'SKIP_SAVE'})
    asset_author: StringProperty(name='Author', options={'SKIP_SAVE'})
    collection_name: StringProperty(name='Collection', search=_search,
                                    options={'SKIP_SAVE'})

    def invoke(self, context, event):
        if self.use_metadata and self.action != 'DEFINITION':
            return {'CANCELLED'}
        self._with_metadata = self.use_metadata
        self.asset_description = self.asset_author = ''
        self._token = menubar_runtime.source_token(context)
        try:
            self._origin = _source(context, self.action)
        except _ERRORS:
            self.report({'WARNING'}, iface(_DEST if self.action == 'REFERENCE' else _STALE))
            return {'CANCELLED'}
        self._choices = _choices(self.action)
        self.collection_name = ''
        self._picked = ''
        self._plan = None
        self._issue = 'Choose an existing collection'
        return context.window_manager.invoke_props_dialog(
            self, width=480, title=iface('Mark Existing Collection as Asset Options'
                                         if self.use_metadata else _TITLES[self.action]),
            confirm_text=iface('Place Instance' if self.action == 'REFERENCE' else 'Mark as Asset'),
            translate=False)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, 'collection_name')
        if self.collection_name != self._picked:
            _changed(self)
        dest = self._origin[-1]
        if dest:
            layout.label(text=iface('Destination') + ': ' + dest[2], translate=False)
            layout.label(text=iface('3D Cursor') + '  ' + ', '.join(f'{v:.6g}' for v in dest[3]),
                         translate=False)
        else:
            layout.label(text=iface('Keep all members and enable Fake User.'), translate=False)
            if self.use_metadata:
                layout.label(text=iface('Optional asset metadata'), translate=False)
                layout.prop(self, 'asset_description')
                layout.prop(self, 'asset_author')
        if not self._plan:
            layout.label(text=iface(self._issue), icon='INFO', translate=False)
            return
        _, name, library = self._choices[self.collection_name]
        layout.label(text=name + '  ·  ' + iface('Objects') + f'  {self._plan[0]}',
                     icon='OUTLINER_COLLECTION', translate=False)
        if library:
            layout.label(text=library, icon='LIBRARY_DATA_DIRECT', translate=False)

    def execute(self, context):
        origin = getattr(self, '_origin', None)
        if (not origin or not self._plan or self._picked != self.collection_name or
                self.use_metadata != self._with_metadata):
            return {'CANCELLED'}
        self._origin = None
        source = menubar_runtime._from_token(context, self._token, True)
        try:
            if not source:
                raise ValueError(_STALE)
            with menubar_runtime._override(source):
                ctx = bpy.context
                item = _choose(self)
                if _source(ctx, self.action) != origin or _snapshot(item, origin[-1]) != self._plan:
                    raise ValueError(_STALE)
                if self.action == 'DEFINITION':
                    try:
                        if not _mark(item, self.asset_description if self.use_metadata else '',
                                     self.asset_author if self.use_metadata else ''):
                            self.report({'WARNING'}, iface('Cannot mark this collection as an asset'))
                            return {'CANCELLED'}
                    except _ERRORS:
                        self.report({'WARNING'}, iface('Asset cleanup incomplete. Undo this operation.'))
                    return {'FINISHED'}
                # WM accepts a signed int and resolves its uint32 bits before any name lookup.
                uid = item.session_uid
                return bpy.ops.object.collection_instance_add(
                    'EXEC_DEFAULT', False, session_uid=uid if uid < 2**31 else uid - 2**32,
                    align='WORLD', location=origin[-1][3], rotation=(0.0, 0.0, 0.0))
        except _ERRORS:
            self.report({'WARNING'}, iface(_STALE))
            return {'CANCELLED'}


classes = (OBJECT_OT_axismeld_scene_assembly,)
COMMAND_POLLS = {
    'object.assembly_definition': lambda context: _allowed(context, 'DEFINITION'),
    'object.assembly_definition.options': lambda context: _allowed(context, 'DEFINITION'),
    'object.assembly_reference': lambda context: _allowed(context, 'REFERENCE'),
}
