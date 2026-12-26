# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Late binding for the desktop command menus. Opening a directory never changes editors."""
from collections import defaultdict
from dataclasses import replace
from functools import lru_cache
import json
import logging

import bpy
from bpy.props import StringProperty
from bpy.types import Menu, Operator
from axismeld import application_menu, application_shortcuts, cad_commands, menubar_runtime as runtime
from axismeld.translations import iface, tip

_LOG = logging.getLogger(__name__)
_PAGE_SIZE = 22
_TOPIC_KEY = 'axismeld_app_topic'
_PAGE_KEY = 'axismeld_app_page'
_STALE = 'The source editor changed. Open the menu again.'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _text(context, en, zh):
    from .space_axismeld_layout import _t
    return _t(context, en, zh)


def title(context, node):
    return _text(context, node['label'], node['label_zh']) if 'label_zh' in node else node['label']


@lru_cache(maxsize=1)
def _directory(names):
    # Only cache strings. No RNA object, mode, poll result or source area can
    # outlive its draw. Registration changes replace this single snapshot.
    groups = defaultdict(list)
    for identifier in names:
        namespace, sep, name = identifier.partition('_OT_')
        if not sep:
            continue
        key = namespace.lower() + '.' + name
        topic = application_menu.topic_for(key)
        if topic:
            groups[topic].append(key)
            # Generic node editing is shared by all three node editor types.
            if topic == 'nodes' and not name.startswith(('geometry_', 'simulation_', 'bake_node_')):
                groups['shader'].append(key)
                groups['compositor'].append(key)
    return {topic: tuple(keys) for topic, keys in groups.items()}


def directory():
    return _directory(tuple(bpy.ops._ui_idnames()))


def _source(context, topic):
    base = runtime._base(context)
    if not base or not topic.editors:
        return base
    areas = [area for area in base.screen.areas
             if (area.type in topic.editors or area.ui_type in topic.editors) and
             runtime._visible(area) and runtime._regions(area)]
    if not areas:
        return None
    def order(area):
        return (not runtime._same(context.area, area), *runtime._order(area))
    area = min(areas, key=order)
    regions = runtime._regions(area)
    if area.type == 'VIEW_3D':
        region = runtime._view_region(context, area, regions)
    else:
        region = min(regions, key=runtime._order)
    return replace(base, area=area, region=region)


def _stamp(source):
    if not source:
        return ''
    area = source.area
    return json.dumps([runtime._id(it) for it in (source.window, source.screen, source.scene, source.view_layer,
                                                  area, source.region, area.spaces.active if area else None)] +
                      [area.ui_type if area else ''], separators=(',', ':'))


def _operator(key):
    namespace, name = key.split('.')
    return getattr(getattr(bpy.ops, namespace), name)


def _entries(topic):
    rows = []
    for key in directory().get(topic, ()):
        try:
            rna = _operator(key).get_rna_type()
            caption = iface(rna.name, 'Operator') if rna.name else key
        except _ERRORS as error:
            _LOG.warning("Cannot resolve %s for the application menu: %s", key, error)
            continue
        rows.append((caption, key))
    # Identical captions can belong to different commands or formats. Keep
    # both reachable, with the operator ID visible for the ambiguous entries.
    rows.sort(key=lambda row: (row[0].casefold(), row[1]))
    labels = set()
    repeated = set()
    for caption, _ in rows:
        if caption in labels:
            repeated.add(caption)
        labels.add(caption)
    return [(f'{caption} ({key})' if caption in repeated else caption, key) for caption, key in rows]


_MODE_HINT = {
    'mesh': ('Edit a mesh and select the required components', '请编辑网格并选择相应的点、边或面'),
    'uv': ('Use the UV Editor with an editable mesh', '请在 UV 编辑器中编辑网格'),
    'curve': ('Select or edit a curve', '请选择或编辑曲线'),
    'surface': ('Select or edit a surface', '请选择或编辑曲面'),
    'sculpt': ('Select a mesh and enter Sculpt Mode', '请选择网格并进入雕刻模式'),
    'pose': ('Select an armature and enter Pose Mode', '请选择骨架并进入姿态模式'),
    'armature': ('Edit an armature and select the required bones', '请编辑骨架并选择相关骨骼'),
    'weights': ('Select a mesh with vertex groups or use Weight Paint', '请选择带顶点组的网格或进入权重绘制模式'),
    'drawing': ('Select a Grease Pencil object and the required drawing mode', '请选择蜡笔物体和对应的绘图模式'),
    'colors': ('Select a mesh with a color attribute or use Vertex Paint', '请选择有颜色属性的网格或进入顶点绘制模式'),
    'paint': ('Select a paint target and the required paint mode', '请选择绘制目标及相应绘制模式'),
}


def _hint(context, name, missing):
    if missing:
        editors = application_menu.TOPICS[name].editors
        return _text(context, 'Open a compatible editor in this window', '请在此窗口中打开兼容的编辑器') + ' (' + ' / '.join(editors) + ')'
    return _text(context, *_MODE_HINT.get(name, (
        'This command requires a compatible selection or editor mode',
        '请检查当前编辑器模式和选中项是否支持此命令')))


def _poll(key):
    try:
        return _operator(key).poll()
    except _ERRORS as error:
        _LOG.warning("Application menu could not check %s: %s", key, error)
        return False


def _draw_rows(layout, context, name, entries):
    topic = application_menu.TOPICS[name]
    source = _source(context, topic)
    stamp = _stamp(source)
    allowed = set()
    if source:
        with runtime._override(source):
            allowed = {key for _, key in entries if _poll(key)}
    hint = _hint(context, name, source is None)
    for caption, key in entries:
        row = layout.row()
        row.enabled = key in allowed
        if not topic.editors and row.enabled:
            # File loads, closing windows and application-level actions must
            # stay native. They may invalidate all live editor references.
            row.operator_context = 'INVOKE_DEFAULT'
            row.operator(key, text=caption, translate=False)
            continue
        op = row.operator('wm.axismeld_application_native', text=caption, translate=False)
        op.topic, op.key, op.stamp = name, key, stamp
        op.hint = tip(_operator(key).get_rna_type().description, 'Operator') if row.enabled else hint


class WM_OT_axismeld_application_native(Operator):
    bl_idname = 'wm.axismeld_application_native'
    bl_label = ''
    bl_options = {'INTERNAL'}
    topic: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    hint: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, _context, properties):
        return properties.hint or properties.key

    def execute(self, context):
        topic = application_menu.TOPICS.get(self.topic)
        if not topic or not topic.editors or self.key not in directory().get(self.topic, ()):
            self.report({'WARNING'}, 'This command is no longer available')
            return {'CANCELLED'}
        source = _source(context, topic)
        if not source or not self.stamp or self.stamp != _stamp(source):
            self.report({'WARNING'}, _STALE)
            return {'CANCELLED'}
        try:
            with runtime._override(source):
                op = _operator(self.key)
                if not op.poll():
                    self.report({'WARNING'}, _hint(context, self.topic, False))
                    return {'CANCELLED'}
                result = op('INVOKE_REGION_WIN', True)
                # The invoked tool owns the modal handler, confirmation and undo.
                return {'FINISHED'} if result & {'RUNNING_MODAL', 'INTERFACE'} else result
        except _ERRORS as error:
            self.report({'WARNING'}, f'{self.key}: {error}')
            return {'CANCELLED'}


class AXISMELD_MT_application_page(Menu):
    bl_label = 'Commands'

    def draw(self, context):
        name = getattr(context, _TOPIC_KEY, '')
        page = getattr(context, _PAGE_KEY, '')
        if name not in application_menu.TOPICS or not page.isdecimal() or len(page) > 5:
            return
        start = int(page) * _PAGE_SIZE
        _draw_rows(self.layout, context, name, _entries(name)[start:start + _PAGE_SIZE])


class AXISMELD_MT_application_directory(Menu):
    bl_label = 'Commands'

    def draw(self, context):
        name = getattr(context, _TOPIC_KEY, '')
        # F3 already indexes individual native commands in the original editor.
        if getattr(context, 'is_menu_search', False) or name not in application_menu.TOPICS:
            return
        entries = _entries(name)
        if not entries:
            self.layout.label(text=_text(context, 'No commands registered', '未注册命令'), translate=False)
        elif len(entries) <= _PAGE_SIZE:
            _draw_rows(self.layout, context, name, entries)
        else:
            for start in range(0, len(entries), _PAGE_SIZE):
                chunk = entries[start:start + _PAGE_SIZE]
                row = self.layout.row()
                row.context_string_set(_TOPIC_KEY, name)
                row.context_string_set(_PAGE_KEY, str(start // _PAGE_SIZE))
                row.menu('AXISMELD_MT_application_page', text=f'{chunk[0][0][:23]} … {chunk[-1][0][:23]}',
                         translate=False)


class WM_OT_axismeld_application_cad(Operator):
    bl_idname = 'wm.axismeld_application_cad'
    bl_label = 'CAD'
    bl_options = {'INTERNAL'}
    key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    hint: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, _context, properties):
        return properties.hint

    def execute(self, context):
        source = runtime._from_token(context, self.token, True)
        if not source:
            self.report({'WARNING'}, _STALE)
            return {'CANCELLED'}
        with runtime._override(source):
            return cad_commands.invoke(bpy.context, self.key, report=self.report)


def _mode_name(mode):
    item = bpy.types.Context.bl_rna.properties['mode'].enum_items.get(mode)
    return iface(item.name) if item else mode.replace('_', ' ').title()


def _tools(context, mode):
    from .space_toolsystem_toolbar import VIEW3D_PT_tools_active as toolbar
    tools = toolbar.tools_from_context(context, mode=mode)
    return {t.idname: t.label for t in toolbar._tools_flatten_with_dynamic(tools, context=context) if t}


class AXISMELD_MT_application_tools(Menu):
    bl_label = 'All Blender Tools'

    def draw(self, context):
        from .space_toolsystem_toolbar import VIEW3D_PT_tools_active as toolbar
        for mode, _ in toolbar.tools_all():
            if not mode:
                continue
            row = self.layout.row()
            row.context_string_set('axismeld_app_mode', mode)
            row.menu('AXISMELD_MT_application_mode_tools', text=_mode_name(mode), translate=False)


class AXISMELD_MT_application_mode_tools(Menu):
    bl_label = 'Tools'

    def draw(self, context):
        mode = getattr(context, 'axismeld_app_mode', '')
        if not mode or getattr(context, 'is_menu_search', False):
            return
        source = runtime.resolve_source(context)
        active = {}
        if source:
            with runtime._override(source):
                if bpy.context.mode == mode:
                    active = _tools(bpy.context, mode)
        # A null context requests all candidates, even for an inactive mode.
        items = _tools(None, mode)
        items.update(active)
        stamp = _stamp(source)
        columns = self.layout.row()
        for i, (key, label) in enumerate(items.items()):
            if i % _PAGE_SIZE == 0:
                column = columns.column()
            row = column.row()
            row.enabled = key in active
            op = row.operator('wm.axismeld_application_tool', text=label, text_ctxt='Operator')
            op.key, op.mode, op.stamp = key, mode, stamp
            op.hint = label if row.enabled else _text(context, 'Requires', '需要') + ' ' + _mode_name(mode)
        if not items:
            self.layout.label(text=_text(context, 'No tools registered', '未注册工具'), translate=False)


class WM_OT_axismeld_application_tool(Operator):
    bl_idname = 'wm.axismeld_application_tool'
    bl_label = ''
    bl_options = {'INTERNAL'}

    key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    mode: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    hint: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, _context, properties):
        return properties.hint

    def execute(self, context):
        source = runtime.resolve_source(context)
        if not source or self.stamp != _stamp(source):
            self.report({'WARNING'}, _STALE)
            return {'CANCELLED'}
        with runtime._override(source):
            ctx = bpy.context
            if self.mode != ctx.mode or self.key not in _tools(ctx, ctx.mode):
                self.report({'WARNING'}, 'This tool is unavailable in the current mode')
                return {'CANCELLED'}
            return bpy.ops.wm.tool_set_by_id('EXEC_DEFAULT', name=self.key, space_type='VIEW_3D')


def _bindings(context, *, owners=None):
    from axismeld.hotkey_keyboard import binding_command
    from axismeld.keymap import command_targets
    from .space_axismeld_toolkit_keys import _key
    result = defaultdict(list)
    maps = {name for cmd in application_menu.GESTURES for name in command_targets(cmd)}
    for km in context.window_manager.keyconfigs.user.keymaps:
        if km.name not in maps or km.is_modal or (owners is not None and km.name not in owners):
            continue
        for item in km.keymap_items:
            if not item.active:
                continue
            spec = binding_command(km, item)
            if spec and spec.id in application_menu.GESTURES:
                key = _key(context, item)
                if key and key not in result[spec.id]:
                    result[spec.id].append(key)
    return result


class VIEW3D_OT_axismeld_application_gesture(Operator):
    bl_idname = 'view3d.axismeld_application_gesture'
    bl_label = 'View Shortcut'
    bl_description = 'Show this gesture in the Hotkey Editor'
    bl_options = {'INTERNAL'}

    key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        from axismeld import window_preferences
        if self.key not in application_menu.GESTURES:
            return {'CANCELLED'}
        source = context.window
        result = window_preferences.run(context, 'preferences.hotkey_editor')
        if 'FINISHED' not in result:
            return result
        for window in context.window_manager.windows:
            if window.parent != source:
                continue
            for area in window.screen.areas:
                if area.type == 'PREFERENCES':
                    space = area.spaces.active
                    space.filter_type = 'NAME'
                    space.filter_text = self.key
                    area.tag_redraw()
                    return result
        return result


class WM_OT_axismeld_application_normals(Operator):
    bl_idname = 'wm.axismeld_application_normals'
    bl_label = 'Normal Toolkit'
    bl_options = {'INTERNAL'}
    kind: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    hint: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, _context, properties):
        return properties.hint

    def execute(self, context):
        source = runtime._from_token(context, self.token, True)
        if source:
            with runtime._override(source):
                if self.stamp == _normal_stamp(bpy.context):
                    op, error = _normal_op(bpy.context, self.kind, self.action)
                    if op:
                        return op('INVOKE_REGION_WIN', True, action=self.action)
                    self.report({'WARNING'}, error)
                    return {'CANCELLED'}
        self.report({'WARNING'}, _STALE)
        return {'CANCELLED'}


def _normal_stamp(context):
    obj = context.active_object
    return repr((context.mode, obj.session_uid, obj.data.session_uid)) if obj and obj.type == 'MESH' else ''


def _normal_op(context, kind, action):
    from axismeld import normal_menu, normal_transfer
    if kind == 'normal_transfer' and any(key == action for key, _, _ in normal_menu.TRANSFER_ACTIONS):
        reason = normal_transfer.reason(context, action)
        return (None, tip(reason)) if reason else (bpy.ops.mesh.axismeld_normal_transfer, '')
    if kind == 'normal_toolkit' and any(key == action for items in normal_menu.ACTIONS.values() for key, _, _ in items):
        if bpy.ops.mesh.axismeld_normal_toolkit.poll():
            return bpy.ops.mesh.axismeld_normal_toolkit, ''
    return None, _text(context, 'Edit a mesh to use this tool', '请先进入网格编辑模式')


def _draw_normal(layout, context, node):
    token = runtime.source_token(context)
    source = runtime._from_token(context, token, True)
    key, kind = node['command'], node['kind']
    stamp = ''
    reason = _text(context, 'Open a 3D viewport', '请打开三维视口')
    if source:
        with runtime._override(source):
            stamp = _normal_stamp(bpy.context)
            _, reason = _normal_op(bpy.context, kind, key)
    row = layout.row()
    row.enabled = not reason
    caption = title(context, node)
    op = row.operator('wm.axismeld_application_normals', text=caption, translate=False)
    op.kind, op.action, op.stamp, op.token = kind, key, stamp, token
    op.hint = reason or caption


def _bound_ready(context, entry):
    if context.window_manager.is_interface_locked or not _poll(entry.operator):
        return False
    if entry.topic == 'graph':
        from axismeld import key_mark_edit
        action = dict(entry.properties)['action']
        if action in {'FORWARD', 'BACKWARD'}:
            return key_mark_edit.available(context, action)[0]
        paths = {'ROTATE': ('rotation_euler', 'rotation_quaternion', 'rotation_axis_angle'),
                 'TRANSLATE': ('location',), 'SCALE': ('scale',)}
        frame = context.scene.frame_current + context.scene.frame_subframe
        return any((action == 'INSERT' or fc.data_path.rsplit('.', 1)[-1] in paths[action])
                   and len(fc.keyframe_points) >= 2 and fc.keyframe_points[0].co.x < frame < fc.keyframe_points[-1].co.x
                   and all(abs(p.co.x - frame) > .01 for p in fc.keyframe_points)
                   for fc in (context.selected_editable_fcurves or ()))
    if entry.topic == 'viewport':
        from axismeld.uv_editor import viewport
        from axismeld.uv_editor.geometry import mesh_busy
        obj = context.active_object
        if (mesh_busy(context) or not obj or obj.type != 'MESH' or not obj.is_editable
                or not obj.data.is_editable or not obj.data.uv_layers.active):
            return False
        if dict(entry.properties)['row'] == 'context.convert.uv.uv':
            return viewport.ready(context, 'to_shell') and any(
                ob.data.total_vert_sel for ob in context.objects_in_mode_unique_data)
        return context.mode == 'EDIT_MESH' or (context.mode == 'OBJECT' and obj.select_get())
    if entry.topic == 'sculpt':
        return context.mode == 'SCULPT' and bool(context.sculpt_object)
    return True


class WM_OT_axismeld_application_shortcut(Operator):
    bl_idname = 'wm.axismeld_application_shortcut'
    bl_label = 'Editor Command'
    bl_options = {'INTERNAL'}
    key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    hint: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, _context, properties):
        return properties.hint

    def execute(self, context):
        entry = application_shortcuts.ENTRIES.get(self.key)
        if not entry or not self.stamp:
            return {'CANCELLED'}
        source = _source(context, application_menu.TOPICS[entry.topic])
        if not source or self.stamp != _stamp(source):
            return {'CANCELLED'}
        try:
            with runtime._override(source):
                if not _bound_ready(bpy.context, entry):
                    return {'CANCELLED'}
                return _operator(entry.operator)('EXEC_REGION_WIN', True, **dict(entry.properties))
        except _ERRORS as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}


def _draw_bound(layout, context, node):
    key = node['command']
    entry = application_shortcuts.ENTRIES[key]
    source = _source(context, application_menu.TOPICS[entry.topic])
    row = layout.row()
    ready = False
    if source:
        with runtime._override(source):
            ready = _bound_ready(bpy.context, entry)
    row.enabled = ready
    label = title(context, node)
    op = row.operator('wm.axismeld_application_shortcut', text=label, translate=False)
    op.key, op.stamp = key, _stamp(source)
    if ready:
        op.hint = label
    elif source and entry.topic == 'graph':
        op.hint = _text(context, 'Select editable keys or curves with room at the current frame',
                        '请选中可编辑的键或曲线，并确保目标帧空闲')
    elif source and entry.topic == 'viewport':
        op.hint = _text(context, 'Select an editable mesh with UVs. Conversion requires selected components',
                        '请选择含 UV 的可编辑网格，转换时需选中组件')
    else:
        op.hint = _hint(context, entry.topic, source is None)


def draw(layout, context, node, cache):
    kind = node['kind']
    if kind == 'pane_guide':
        bindings = _bindings(context, owners={'AxisMeld Hotbox', 'Object Mode'})
        for i, (key, en, zh, lines) in enumerate(application_shortcuts.PANE_GUIDE):
            if i:
                layout.separator()
            chord = ' / '.join(bindings.get(key, ())) or _text(context, 'Unassigned', '未分配')
            layout.label(text=chord + '   ' + _text(context, en, zh), icon='INFO', translate=False)
            for _, label, chinese in lines:
                layout.label(text=_text(context, label, chinese), translate=False)
    elif kind == 'application_shortcut':
        _draw_bound(layout, context, node)
    elif kind == 'application_tools':
        layout.menu('AXISMELD_MT_application_tools', text=title(context, node), icon='TOOL_SETTINGS', translate=False)
    elif kind == 'gesture':
        if cache is None:
            cache = {}
        if 'gestures' not in cache:
            cache['gestures'] = _bindings(context)
        bindings = cache['gestures'].get(node['command'], ())
        value = ' / '.join(bindings) or _text(context, 'Unassigned', '未分配')
        caption = f"{title(context, node)}    {value}"
        op = layout.operator('view3d.axismeld_application_gesture', text=caption, translate=False)
        op.key = node['command']
    elif kind in {'normal_toolkit', 'normal_transfer'}:
        _draw_normal(layout, context, node)
    elif kind == 'application_native':
        row = layout.row()
        row.context_string_set(_TOPIC_KEY, node['topic'])
        row.menu('AXISMELD_MT_application_directory', text=title(context, node),
                 icon='FILE_FOLDER', translate=False)
    elif kind == 'open_cad':
        from . import space_axismeld_cad
        space_axismeld_cad.draw_entry(layout, context)
    elif kind == 'cad':
        key = node['command']
        token = runtime.source_token(context)
        source = runtime._from_token(context, token, True)
        reason = _text(context, 'Open a 3D viewport', '请打开三维视口')
        if source:
            with runtime._override(source):
                reason = cad_commands.reason(bpy.context, key, cache)
        row = layout.row()
        row.enabled = not reason
        caption = title(context, node)
        op = row.operator('wm.axismeld_application_cad', text=caption, icon=node['icon'], translate=False)
        op.token, op.key, op.hint = token, key, reason or caption


classes = (WM_OT_axismeld_application_shortcut, VIEW3D_OT_axismeld_application_gesture, WM_OT_axismeld_application_normals,
           WM_OT_axismeld_application_tool, AXISMELD_MT_application_tools, AXISMELD_MT_application_mode_tools,
           WM_OT_axismeld_application_native, AXISMELD_MT_application_page,
           AXISMELD_MT_application_directory, WM_OT_axismeld_application_cad)
