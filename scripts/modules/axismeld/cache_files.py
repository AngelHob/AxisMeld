# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed native archive refresh and selected mesh cache unassignment."""

from collections import Counter, defaultdict
import os

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import cache_view, context_view, layer_cleanup as layer, menubar_runtime
from .context_history import _text


from .cache_menu import ARCHIVE_COMMANDS as COMMANDS, OPTIONS, REFRESH, UNLINK

_PAGE = 5
_MESH = 'MESH_CACHE'
_SEQUENCE = 'MESH_SEQUENCE_CACHE'
_XFORM = 'TRANSFORM_CACHE'
_NAMES = {_MESH: 'MDD / PC2', _SEQUENCE: 'Mesh Sequence Cache', _XFORM: 'Transform Cache'}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, KeyError, IndexError)
_STALE = ('Cache targets changed. Reopen the menu.', '缓存目标已变化，请重新打开菜单。')


def _extensions():
    opts = bpy.app.build_options
    return (('.abc',) if opts.alembic else ()) + (
        ('.usd', '.usda', '.usdc', '.usdz') if opts.usd else ())


def _modifiers(obj):
    if obj.type == 'MESH':
        for mod in obj.modifiers:
            if ((mod.type == _MESH and mod.filepath) or
                    (mod.type == _SEQUENCE and mod.cache_file)):
                yield mod


def available(context, command):
    try:
        if command not in COMMANDS:
            return False, 'Unknown cache command'
        reason = layer._reason(context, layer.PATHS)
        if reason:
            return False, reason
        if command == REFRESH:
            if not _extensions() or not bpy.ops.cachefile.reload.poll():
                return False, 'External archive refresh is unavailable in this build'
            if not bpy.data.cache_files:
                return False, 'No cache file data-blocks'
        elif not any(any(_modifiers(obj)) for obj in context.selected_objects):
            return False, 'Select a mesh with an assigned cache modifier'
        return True, ''
    except _ERRORS:
        return False, 'Cache source is unavailable'


def target(context, command):
    try:
        if not available(context, command)[0]:
            return None
        selected = () if command == REFRESH else tuple(o.session_uid for o in context.selected_objects)
        return (command, menubar_runtime.source_token(context), context.workspace.session_uid,
                context.space_data.as_pointer(), context.region_data.as_pointer(),
                context.scene.session_uid, context.view_layer.name,
                layer._id(context.view_layer.objects.active), selected)
    except _ERRORS:
        return None


def _local(item):
    return (item.is_editable and not item.library and not item.override_library and
            not item.is_missing and not item.is_runtime_data and not item.is_evaluated)


def _protected(obj):
    ad = getattr(obj, 'animation_data', None)
    return ad and (ad.action or ad.drivers or ad.nla_tracks or ad.use_tweak_mode)


def _archive_issue(cache):
    if not _local(cache) or cache.asset_data or _protected(cache):
        return ('Read-only, asset or animated archive', '只读、资产或动画归档')
    if cache.layers:
        return ('Archive layers require native Properties', '分层归档请使用原生属性')
    path = cache.filepath
    if not path.lower().endswith(_extensions()):
        return ('Unsupported archive path', '不支持的归档路径')
    # Lexical checks only. Never stat a file or resolve an external path before confirmation.
    if ((path.startswith('//') and not bpy.data.is_saved) or
            (not path.startswith('//') and not os.path.isabs(path))):
        return ('Save the project or use an absolute path', '请先保存工程或使用绝对路径')
    return ()


def _bindings(context, refresh):
    objects = context.view_layer.objects if refresh else context.selected_objects
    for obj in objects:
        for mod in _modifiers(obj):
            if not refresh or mod.type == _SEQUENCE:
                yield obj, mod
        if refresh:
            for con in obj.constraints:
                if con.type == _XFORM and con.cache_file:
                    yield obj, con


def _archive_signature(cache):
    return (layer._id(cache), cache.filepath, cache.users, cache.use_fake_user,
            cache.is_sequence, cache.override_frame, cache.frame, cache.frame_offset,
            tuple((item.filepath, item.hide_layer) for item in cache.layers))


def _plan(context, command):
    source = target(context, command)
    if not source:
        return None, (), ()
    refresh = command == REFRESH
    pairs = tuple(_bindings(context, refresh))
    if not pairs:
        return None, (), ()
    owners = {obj for obj, _ in pairs}
    shared = layer._shared(context, owners)
    selectable = context_view.selectable(context)
    users = defaultdict(Counter)
    for obj, item in pairs:
        if item.type != _MESH:
            users[item.cache_file][obj] += 1
    references = bpy.data.user_map(subset=owners | set(users))
    issues = {obj: layer._skip(context, obj, layer.PATHS, selectable, shared, references[obj])
              for obj in owners}
    archives = {}
    if refresh:
        for cache, usage in users.items():
            problem = _archive_issue(cache)
            if not problem and (references[cache] != set(usage) or
                                cache.users - int(cache.use_fake_user) != sum(usage.values()) or
                                any(obj.user_of_id(cache) != n for obj, n in usage.items())):
                problem = ('Other archive users outside the list', '另有清单外用户')
            if not problem and any(issues[obj] for obj in usage):
                problem = ('Archive also used by protected objects', '归档还供受保护物体使用')
            archives[cache] = problem

    active = context.view_layer.objects.active
    rows, records, targets = [], [], []
    for obj, item in pairs:
        kind = item.type
        cache = item.cache_file if kind != _MESH else None
        path = cache.filepath if cache else item.filepath
        reason = issues[obj]
        state = ((item.mute, item.influence) if kind == _XFORM else
                 (item.persistent_uid, item.show_viewport, item.show_render))
        if refresh:
            enabled = (not item.mute and item.influence > 0 if kind == _XFORM else item.show_viewport)
            if not enabled or not item.object_path:
                archives[cache] = ('Inactive or incomplete binding in this archive', '归档含未启用或不完整的绑定')
            reason = reason or archives[cache]
        elif not reason:
            if (_protected(obj) or obj.data.is_editmode or not _local(obj.data) or
                    item.is_property_readonly('cache_file' if cache else 'filepath')):
                reason = ('Animated or read-only owner', '动画物体或只读绑定')
            elif cache and (not _local(cache) or cache.asset_data or cache.use_extra_user or
                            cache.is_property_readonly('use_fake_user') or
                            cache.users - int(cache.use_fake_user) < sum(users[cache].values())):
                reason = ('Protected archive', '受保护的归档')
        records.append((layer._id(obj), layer._id(obj.data), kind, item.name, item.as_pointer(),
                        state, _archive_signature(cache) if cache else (),
                        item.object_path if cache else cache_view._binding(item)))
        rows.append((obj == active, obj.name_full, kind, item.name,
                     cache.name_full if cache else item.cache_format, path, reason))
        targets.append((item, cache))
    # A single archive can be referenced by multiple constraints and modifiers. Exclude
    # the entire archive if even the last binding invalidates its earlier entries.
    if refresh:
        rows = [(*row[:-1], row[-1] or archives[cache]) for row, (_, cache) in zip(rows, targets)]
    scene = context.scene
    stamp = (source, scene.frame_current, scene.frame_subframe, bpy.data.filepath,
             bpy.data.is_dirty, tuple(records), tuple(rows))
    return stamp, tuple(rows), targets


def _reload(operator, context, targets):
    caches = tuple(dict.fromkeys(cache for _item, cache in targets))
    requested = 0
    for cache in caches:
        try:
            with context.temp_override(edit_cachefile=cache):
                if (context.edit_cachefile == cache and bpy.ops.cachefile.reload.poll() and
                        'FINISHED' in bpy.ops.cachefile.reload('EXEC_DEFAULT', False)):
                    requested += 1
        except _ERRORS:
            continue
    total = len(caches)
    operator.report({'INFO'} if requested == total else {'WARNING'}, _text(
        context, f'Refresh requested for {requested}/{total} archives. File reads are not guaranteed.',
        f'已为 {requested}/{total} 个归档请求刷新。实际读取结果请查看修改器或约束。'))
    return {'FINISHED'} if requested else {'CANCELLED'}


def _unlink(operator, context, targets):
    bindings = [(item, cache, item.filepath if cache is None else '') for item, cache in targets]
    counts = Counter(cache for _, cache in targets if cache)
    originals = {cache: (cache.users, cache.use_fake_user) for cache in counts}
    try:
        for cache, count in counts.items():
            if not cache.use_fake_user and cache.users == count:
                cache.use_fake_user = True
                if not cache.use_fake_user:
                    raise ValueError
        for item, cache, _path in bindings:
            if cache:
                item.cache_file = None
                if item.cache_file is not None:
                    raise ValueError
            else:
                item.filepath = ''
                if item.filepath:
                    raise ValueError
        for cache, (users, fake) in originals.items():
            if cache.users != users - counts[cache] + int(not fake and users == counts[cache]):
                raise ValueError
        return {'FINISHED'}
    except _ERRORS:
        restored = True
        for item, cache, path in reversed(bindings):
            try:
                if cache and item.cache_file != cache:
                    item.cache_file = cache
                    restored &= item.cache_file == cache
                elif not cache and item.filepath != path:
                    item.filepath = path
                    restored &= item.filepath == path
            except _ERRORS:
                restored = False
        for cache, (users, fake) in originals.items():
            try:
                if not fake and cache.use_fake_user and cache.users == users + 1:
                    cache.use_fake_user = False
                restored &= (cache.users, cache.use_fake_user) == (users, fake)
            except _ERRORS:
                restored = False
        if restored:
            operator.report({'WARNING'}, _text(context, 'Cache bindings restored', '已恢复缓存分配'))
            return {'CANCELLED'}
        operator.report({'WARNING'}, _text(context, 'Incomplete restoration. Undo this operation.',
                                           '恢复不完整，请撤销本次操作。'))
        return {'FINISHED'}


def _reset(self, _context):
    self.confirmed = False
    self.unsaved_ok = False
    self.page = 1


class _Review:
    def _indices(self):
        if self._command != OPTIONS:
            return list(range(len(self._rows)))
        return [i for i, row in enumerate(self._rows)
                if (row[0] or not self.active_only) and
                (self.mesh_cache if row[2] == _MESH else self.sequence_cache)]

    def invoke(self, context, event):
        try:
            self._command = self.command
            if self._command not in self._allowed:
                return {'CANCELLED'}
            self._source = menubar_runtime.source_token(context)
            if not menubar_runtime._from_token(context, self._source, True):
                return {'CANCELLED'}
            self._stamp, self._rows, _ = _plan(context, self._command)
            if not self._rows:
                self.report({'INFO'}, _text(context, 'No cache bindings in this scope', '当前范围没有缓存绑定'))
                return {'CANCELLED'}
            self._unsaved = not bpy.data.is_saved or bpy.data.is_dirty
            _reset(self, context)
            if self._command == OPTIONS:
                self.active_only = False
                self.mesh_cache = self.sequence_cache = True
            if self._command == REFRESH:
                title = _text(context, 'Request Archive Refresh in View Layer', '请求刷新本视图层外部归档')
                label = _text(context, 'Request Refresh', '请求刷新')
            else:
                title = _text(context, 'Detach Mesh Cache Sources', '解除网格缓存分配')
                label = _text(context, 'Detach', '解除分配')
            return context.window_manager.invoke_props_dialog(
                self, width=640, title=title, confirm_text=label, translate=False)
        except _ERRORS:
            self.report({'WARNING'}, _text(context, *_STALE))
            return {'CANCELLED'}

    def draw(self, context):
        layout = self.layout
        if self._command == REFRESH:
            layout.label(text=_text(context, 'All listed users share the refresh. Blender may read external files.',
                                    '刷新涉及同一归档的全部列出用户，Blender 可能读取外部文件。'),
                         translate=False, icon='ERROR')
            layout.label(text=_text(context, 'Trust these paths before continuing. Undo cannot restore old file contents.',
                                    '请仅确认可信来源。撤销不能恢复先前的外部文件内容。'), translate=False)
        else:
            layout.label(text=_text(context, 'Viewport and render results can change. Modifiers and files remain.',
                                    '视口和渲染结果可能变化。保留修改器和磁盘文件。'),
                         translate=False, icon='ERROR')
            layout.label(text=_text(context, 'Clear MDD/PC2 paths. Keep the last archive with Fake User for reuse.',
                                    '清空 MDD/PC2 路径。归档失去最后一个用户时启用伪用户以便重用。'),
                         translate=False)
            if self._command == OPTIONS:
                row = layout.row(align=True)
                row.prop(self, 'active_only', text=_text(context, 'Active selected mesh only', '仅已选活动网格'),
                         translate=False)
                row.prop(self, 'mesh_cache', text='MDD / PC2', translate=False)
                row.prop(self, 'sequence_cache', text=_text(context, 'Sequence cache', '网格序列缓存'),
                         translate=False)
        indices = self._indices()
        count = sum(not self._rows[i][-1] for i in indices)
        skipped = len(indices) - count
        pages = (len(indices) + _PAGE - 1) // _PAGE
        header = layout.row()
        header.label(text=_text(context, f'Bindings {count} · Skip {skipped}', f'绑定 {count} 项 · 跳过 {skipped} 项'),
                     translate=False)
        if pages > 1:
            header.prop(self, 'page', text=_text(context, f'Page of {pages}', f'页（共 {pages} 页）'),
                        translate=False)
        if not indices or self.page > pages:
            layout.label(text=_text(context, 'No bindings on this page', '本页没有绑定'), icon='INFO', translate=False)
            return
        box = layout.box()
        for i in indices[(self.page - 1) * _PAGE:self.page * _PAGE]:
            _active, obj, kind, name, archive, path, reason = self._rows[i]
            row = box.split(factor=0.45)
            row.label(text=obj, icon='CANCEL' if reason else 'CHECKMARK', translate=False)
            row.label(text=f'{name} · {_NAMES[kind]}', translate=False)
            box.label(text=f'{archive}  ·  {path}', icon='FILE_FOLDER', translate=False)
            if reason:
                box.label(text=_text(context, *reason), icon='INFO', translate=False)
        if count:
            if self._unsaved:
                layout.prop(self, 'unsaved_ok', text=_text(context, 'Continue with unsaved project or changes',
                                                           '当前工程或更改尚未保存，仍要继续'), translate=False)
            layout.prop(self, 'confirmed', text=_text(context, 'Confirm checked bindings on all pages',
                                                      '确认处理全部页面中勾选的绑定'), translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not stamp or self.command != self._command:
            return {'CANCELLED'}
        indices = self._indices()
        if (not self.confirmed or (self._unsaved and not self.unsaved_ok) or
                (self.page - 1) * _PAGE >= len(indices)):
            self.report({'WARNING'}, _text(context, 'Cache operation not confirmed', '未确认缓存操作'))
            return {'CANCELLED'}
        try:
            source = menubar_runtime._from_token(context, self._source, True)
            if source:
                with menubar_runtime._override(source):
                    current, rows, bindings = _plan(bpy.context, self._command)
                    if current == stamp:
                        targets = [bindings[i] for i in indices if not rows[i][-1]]
                        if targets:
                            if self._command == REFRESH:
                                return _reload(self, bpy.context, targets)
                            return _unlink(self, bpy.context, targets)
        except _ERRORS:
            pass
        self.report({'WARNING'}, _text(context, *_STALE))
        return {'CANCELLED'}


class WM_OT_axismeld_refresh_archives(_Review, bpy.types.Operator):
    bl_idname = 'wm.axismeld_refresh_archives'
    bl_label = 'Request Archive Refresh'
    bl_options = {'INTERNAL'}
    _allowed = {REFRESH}
    command = REFRESH

    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})
    confirmed: BoolProperty(options={'SKIP_SAVE'})
    unsaved_ok: BoolProperty(options={'SKIP_SAVE'})


class OBJECT_OT_axismeld_unlink_geometry(_Review, bpy.types.Operator):
    bl_idname = 'object.axismeld_unlink_geometry'
    bl_label = 'Detach Mesh Cache Sources'
    bl_options = {'INTERNAL', 'UNDO'}
    _allowed = {UNLINK, OPTIONS}

    command: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})
    confirmed: BoolProperty(options={'SKIP_SAVE'})
    unsaved_ok: BoolProperty(options={'SKIP_SAVE'})
    active_only: BoolProperty(options={'SKIP_SAVE'}, update=_reset)
    mesh_cache: BoolProperty(default=True, options={'SKIP_SAVE'}, update=_reset)
    sequence_cache: BoolProperty(default=True, options={'SKIP_SAVE'}, update=_reset)


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    if command == REFRESH:
        return bpy.ops.wm.axismeld_refresh_archives('INVOKE_DEFAULT', False)
    return bpy.ops.object.axismeld_unlink_geometry('INVOKE_DEFAULT', True, command=command)


classes = (WM_OT_axismeld_refresh_archives, OBJECT_OT_axismeld_unlink_geometry)
