# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed removal of asset metadata from scene collections only."""

from hashlib import blake2b

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import menubar_runtime
from .translations import iface


CURRENT = 'edit.clear_collection_asset'
ALL = 'edit.clear_all_collection_assets'
_TITLES = {CURRENT: 'Clear Active Collection Asset Mark',
           ALL: 'Clear Scene Collection Asset Marks'}
_READ_ONLY = 'Linked, overridden or read-only collection'
_SHARED = 'Shared, instanced or externally referenced collection'
_MIXED = 'Contains a collection instance'
_CUSTOM = 'Contains additional asset properties'
_STALE = 'Source or collection assets changed. Reopen the command.'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, KeyError)
_PAGE = 6


def _local(item):
    return (item.is_editable and not item.library and not item.override_library
            and not item.is_missing and not item.is_evaluated)


def _risk(item):
    if not _local(item) or item.is_embedded_data or item.is_property_readonly('use_fake_user'):
        return _READ_ONLY
    if '_axismeld_asset_locks_v1' in item:
        return 'Restore the recorded asset transform locks first'
    # A single incoming collection link already accounts for one real user.
    # Other scene links, other parents and instance objects also count as users.
    if item.users - int(item.use_fake_user) != 1:
        return _SHARED
    return ''


def _scope(scene, current):
    # Carry parent restrictions down the path. Multiple incoming paths themselves
    # make the child shared, irrespective of which path is visited first.
    seen = set()
    stack = [(scene.collection, '')]
    while stack:
        parent, inherited = stack.pop()
        for item in parent.children:
            if item in seen:
                continue
            seen.add(item)
            reason = inherited or _risk(item)
            if item.asset_data and (current is None or item == current):
                yield item, parent, reason
            if item == current:
                return
            stack.append((item, reason))


def _metadata(data):
    return (data.as_pointer(), data.author, data.description, data.copyright, data.license,
            data.catalog_id, data.catalog_simple_name, tuple(tag.name for tag in data.tags),
            data.active_tag, data.use_preferred_import_method, data.preferred_import_method)


def _read(context, command, *, poll=False):
    scene = context.scene
    undo = context.preferences.edit
    if (command not in _TITLES or context.mode != 'OBJECT' or context.area.type != 'VIEW_3D' or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing or
            bpy.app.is_job_running('RENDER')):
        raise ValueError('Requires an idle 3D Viewport in Object Mode')
    if not undo.use_global_undo or not undo.undo_steps:
        raise ValueError('Enable Global Undo before clearing object data')
    if not _local(scene):
        raise ValueError(_READ_ONLY)
    active = context.view_layer.active_layer_collection
    current = active.collection if command == CURRENT else None
    if current and not current.asset_data:
        raise ValueError('The active collection is not an asset')

    if poll:
        return
    entries = []
    affected = []
    mixed = {}
    digest = blake2b(digest_size=16)
    for item, parent, reason in _scope(scene, current):
        data = item.asset_data
        if not reason and data.keys():
            reason = _CUSTOM
        if not reason:
            # Only inspect subtrees of actual candidates, once per direct object list.
            for part in (item, *item.children_recursive):
                if part not in mixed:
                    mixed[part] = any(obj.instance_collection for obj in part.objects)
                if mixed[part]:
                    reason = _MIXED
                    break
        if not reason:
            affected.append(item)
        entries.append((item.name_full, reason))
        record = (item.session_uid, item.name_full, parent.session_uid, reason,
                  item.users, item.use_fake_user, _metadata(data))
        digest.update(repr(record).encode('utf-8'))
    token = menubar_runtime.source_token(context)
    if not token:
        raise ValueError(_STALE)
    signature = (command, token, context.workspace.session_uid, scene.session_uid,
                 context.view_layer.as_pointer(), active.as_pointer(), active.collection.session_uid,
                 undo.undo_steps, digest.hexdigest())
    entries.sort(key=lambda row: (bool(row[1]), row[0].casefold()))
    return signature, tuple(entries), affected


def available(context, command):
    try:
        _read(context, command, poll=True)
        return True, ''
    except ValueError as error:
        return False, str(error)
    except _ERRORS:
        return False, _STALE


def target(context, command):
    try:
        return _read(context, command)[0]
    except _ERRORS:
        return None


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_clear_collection_assets('INVOKE_DEFAULT', True, command=command)


def _clear(op, context, items):
    # Never use current Outliner selection or allow a fallback to the context "id".
    try:
        with context.temp_override(selected_ids=items, id=None):
            if tuple(context.selected_ids) != tuple(items) or not bpy.ops.asset.clear.poll():
                return {'CANCELLED'}
            bpy.ops.asset.clear('EXEC_DEFAULT', False, set_fake_user=True)
    except _ERRORS:
        # The native command may have cleared some entries before failing.
        pass
    try:
        cleared = [item for item in items if item.asset_data is None]
        if not cleared:
            op.report({'WARNING'}, iface('No collection asset marks were cleared'))
            return {'CANCELLED'}
        if len(cleared) == len(items) and all(item.use_fake_user for item in cleared):
            return {'FINISHED'}
    except _ERRORS:
        pass
    op.report({'WARNING'}, iface('Asset cleanup incomplete. Undo this operation.'))
    return {'FINISHED'}


class OBJECT_OT_axismeld_clear_collection_assets(bpy.types.Operator):
    bl_idname = 'object.axismeld_clear_collection_assets'
    bl_label = 'Clear Collection Asset Marks'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    page: IntProperty(name='Page', min=1, default=1, options={'SKIP_SAVE'})
    confirm: BoolProperty(name='Clear the listed asset marks and metadata', options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp, self._entries, items = _read(context, self.command)
        except _ERRORS:
            return {'CANCELLED'}
        if not self._entries:
            self.report({'INFO'}, iface('No local collection assets in this scene'))
            return {'CANCELLED'}
        self._count = len(items)
        self.page = 1
        self.confirm = False
        return context.window_manager.invoke_props_dialog(
            self, width=550, title=iface(_TITLES[self.command]),
            confirm_text=iface('Clear' if items else 'Close'),
            translate=False)

    def draw(self, context):
        layout = self.layout
        total = len(self._entries)
        layout.label(text=iface('Clear') + f'  {self._count}     ' +
                     iface('Skip') + f'  {total - self._count}', icon='ERROR', translate=False)
        if self.command == ALL:
            layout.label(text=iface('Current scene only, including hidden and excluded collections.'),
                         translate=False)
        pages = (total + _PAGE - 1) // _PAGE
        if pages > 1:
            layout.prop(self, 'page', text=iface('Page') + f' (1–{pages})', translate=False)
        start = (min(self.page, pages) - 1) * _PAGE
        col = layout.box().column(align=True)
        for name, reason in self._entries[start:start + _PAGE]:
            operation = iface('Skip' if reason else 'Clear')
            col.label(text=operation + ' · ' + name, icon='LOCKED' if reason else 'REMOVE', translate=False)
            if reason:
                col.label(text=iface(reason), translate=False)
        layout.label(text=iface('Removes asset descriptions, authors, tags, licenses and catalog assignments.'),
                     translate=False)
        layout.label(text=iface('Keeps collections, members and hierarchy. Enables Fake User.'),
                     translate=False)
        if self._count:
            layout.prop(self, 'confirm')

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        if not stamp or not self._count or not self.confirm or self.command != stamp[0]:
            return {'CANCELLED'}
        self._stamp = None
        source = menubar_runtime._from_token(context, stamp[1], True)
        if source:
            with menubar_runtime._override(source):
                try:
                    actual, entries, items = _read(bpy.context, self.command)
                except _ERRORS:
                    actual = None
                if actual == stamp and entries == self._entries:
                    return _clear(self, bpy.context, items)
        self.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}


classes = (OBJECT_OT_axismeld_clear_collection_assets,)
