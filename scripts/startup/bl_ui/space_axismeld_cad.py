# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session-only CAD tools for the source Maya viewport. Never change object mode on entry."""

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, StringProperty
from bpy.types import Menu, Operator

from axismeld import cad_catalog, cad_commands, cad_hotbox, cad_pick, cad_runtime, menubar_runtime
from .space_axismeld_layout import _t, is_maya_panel

_views = {}


@persistent
def _clear(_unused):
    _views.clear()
    cad_hotbox.clear()


def _key(context):
    if (getattr(context.space_data, 'type', None) != 'VIEW_3D' or
            not context.area or context.area.type != 'VIEW_3D' or not is_maya_panel(context)):
        return None
    return (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            context.space_data.as_pointer(), context.scene.session_uid)


def _supports_mode(context):
    """Allow construction on ordinary meshes and legacy splines as well as CAD bodies."""
    if context.mode not in {'OBJECT', 'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE'}:
        return False
    obj = context.active_object
    if obj is None or obj.type in {'CURVE', 'SURFACE', 'MESH'}:
        return True
    # The section tool creates a real Empty. Names, parenthood and display shape
    # do not identify a section. Never register the kernel while drawing a menu.
    return obj.type == 'EMPTY' and getattr(getattr(obj, 'nproto_section', None), 'is_section', False)


def active(context):
    key = _key(context)
    if key not in _views:
        return False
    if _views[key] != context.mode or not _supports_mode(context):
        # A native mode change (including Tab) takes precedence.
        del _views[key]
        return False
    return True


def activate(context):
    """Bind CAD to this view's current native edit buffer only."""
    key = _key(context)
    if key is not None and _supports_mode(context):
        _views[key] = context.mode
        context.area.tag_redraw()


def _source(context):
    key = _key(context)
    return repr((*key, context.mode)) if key else ''


class CURVE_OT_axismeld_cad_mode(Operator):
    bl_idname = 'curve.axismeld_cad_mode'
    bl_label = 'CAD Mode'
    bl_description = 'Show CAD tools in this viewport without changing the current object or edit mode'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    enable: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def register(cls):
        cad_runtime.register()
        if _clear not in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.append(_clear)

    @classmethod
    def unregister(cls):
        cad_runtime.unregister()
        _clear(None)
        if _clear in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.remove(_clear)

    @classmethod
    def poll(cls, context):
        return _key(context) is not None and _supports_mode(context)

    def execute(self, context):
        if not self.source or self.source != _source(context) or active(context) == self.enable:
            return {'CANCELLED'}
        key = _key(context)
        if self.enable:
            if not cad_runtime.ensure():
                self.report({'WARNING'}, 'CAD: ' + cad_runtime.error())
            activate(context)
        else:
            del _views[key]
        context.area.tag_redraw()
        return {'FINISHED'}


def _native_modes(obj):
    # Match mode_compat_test / ED_object_particle_edit_mode_supported. Only needed
    # inside CAD, where even selecting the current native mode has to do work.
    yield 'OBJECT'
    if not obj:
        return
    kind = obj.type
    if kind in {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META', 'POINTCLOUD', 'LATTICE',
                'ARMATURE', 'CURVES', 'GREASEPENCIL'}:
        yield 'EDIT'
    if kind == 'MESH':
        yield from ('SCULPT', 'VERTEX_PAINT', 'WEIGHT_PAINT', 'TEXTURE_PAINT')
        if obj.particle_systems or any(m.type in {'CLOTH', 'SOFT_BODY'} for m in obj.modifiers):
            yield 'PARTICLE_EDIT'
    elif kind == 'ARMATURE':
        yield 'POSE'
    elif kind == 'CURVES':
        yield 'SCULPT_CURVES'
    elif kind == 'GREASEPENCIL':
        yield from ('SCULPT_GREASE_PENCIL', 'PAINT_GREASE_PENCIL',
                    'WEIGHT_GREASE_PENCIL', 'VERTEX_GREASE_PENCIL')


class VIEW3D_MT_axismeld_modes(Menu):
    bl_label = 'Interaction Mode'

    @classmethod
    def poll(cls, context):
        return _key(context) is not None

    def draw(self, context):
        layout = self.layout
        enabled = active(context)
        if enabled:
            obj = context.active_object
            prop = bpy.types.Object.bl_rna.properties['mode']
            current = obj.mode if obj else 'OBJECT'
            for mode in _native_modes(obj):
                item = prop.enum_items[mode]
                args = dict(text=item.name, text_ctxt=prop.translation_context, icon=item.icon)
                if mode == current:
                    op = layout.operator('curve.axismeld_cad_mode', **args)
                    op.source, op.enable = _source(context), False
                else:
                    layout.operator('object.mode_set', **args).mode = mode
        else:
            layout.operator_enum('object.mode_set', 'mode')
            if not _supports_mode(context):
                return
        op = layout.operator('curve.axismeld_cad_mode', text=_t(context, 'CAD Mode', 'CAD 模式'),
                             icon='CURVE_NCURVE', translate=False, depress=enabled)
        op.source, op.enable = _source(context), True


class CURVE_OT_axismeld_cad_open(Operator):
    bl_idname = 'curve.axismeld_cad_open'
    bl_label = 'CAD Tools'
    bl_description = 'Open CAD tools in the source 3D viewport'
    bl_options = {'INTERNAL'}
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        source = menubar_runtime._from_token(context, self.token, True)
        if not source:
            self.report({'WARNING'}, 'The source 3D viewport is no longer available')
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            ctx = bpy.context
            if not bpy.ops.curve.axismeld_cad_mode.poll():
                return {'CANCELLED'}
            if not active(ctx) and 'FINISHED' not in bpy.ops.curve.axismeld_cad_mode(enable=True, source=_source(ctx)):
                return {'CANCELLED'}
            result = bpy.ops.wm.call_menu('INVOKE_REGION_WIN', name='VIEW3D_MT_axismeld_cad')
            return {'CANCELLED'} if 'CANCELLED' in result else {'FINISHED'}


def draw_entry(layout, context):
    row = layout.row()
    source = menubar_runtime.resolve_source(context)
    row.enabled = False
    if source:
        with menubar_runtime._override(source):
            row.enabled = bpy.ops.curve.axismeld_cad_mode.poll()
    op = row.operator('curve.axismeld_cad_open', text=_t(context, 'CAD Tools', 'CAD 工具'),
                      icon='CURVE_NCURVE', translate=False)
    op.token = menubar_runtime.source_token(context)


def _input_stamp(context):
    obj = context.active_object
    return (_source(context), context.view_layer.as_pointer(), getattr(context.collection, 'session_uid', 0),
            obj.session_uid if obj else 0,
            frozenset((o.session_uid, getattr(o.data, 'session_uid', 0)) for o in context.selected_objects))


class CURVE_OT_axismeld_cad_confirm_join(Operator):
    """Require an explicit decision before a history-free join consumes its inputs."""
    bl_idname = 'curve.axismeld_cad_confirm_join'
    bl_label = 'Join'
    bl_options = {'INTERNAL'}
    key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        if (bpy.app.background or not _key(context) or
                not cad_commands.join_needs_confirmation(context, self.key) or
                not cad_commands.allowed(context, self.key)):
            return {'CANCELLED'}
        self._inputs = (self.key, _input_stamp(context))
        en, zh, _, _ = cad_commands.ITEMS[self.key]
        return context.window_manager.invoke_confirm(
            self, event, title=_t(context, en, zh),
            message=_t(context, 'History is off. Joining will remove source objects. Continue?',
                       '构造历史已关闭，连接会移除源对象。是否继续？'), translate=False)

    def execute(self, context):
        if (not _key(context) or getattr(self, '_inputs', None) != (self.key, _input_stamp(context)) or
                not cad_commands.join_needs_confirmation(context, self.key)):
            return {'CANCELLED'}
        return cad_commands.invoke(context, self.key, report=self.report, confirmed_join=True)


class CURVE_OT_axismeld_cad_replacement(Operator):
    """Resolve a saved command after the old approximation has been removed."""
    bl_idname = 'curve.axismeld_cad_replacement'
    bl_label = 'NURBS Modeling'
    bl_options = {'INTERNAL'}
    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        key = cad_catalog.REPLACEMENTS.get(self.command)
        if not key or not _key(context) or not cad_commands.allowed(context, key):
            return {'CANCELLED'}
        self._inputs = _input_stamp(context)
        if (self.command in cad_catalog.CHANGED_INPUTS or
                (self.command == 'curve.rebuild' and context.mode == 'EDIT_CURVE')):
            en, zh, _, _ = cad_commands.ITEMS[key]
            return context.window_manager.invoke_confirm(
                self, event, title=_t(context, en, zh),
                message=_t(context, 'This shortcut now edits the selection with NURBS Proto. Continue?',
                           '此快捷入口已改用 NURBS Proto，会修改所选数据。是否继续？'),
                translate=False)
        return self.execute(context)

    def execute(self, context):
        key = cad_catalog.REPLACEMENTS.get(self.command)
        if (not key or not _key(context) or getattr(self, '_inputs', None) != _input_stamp(context)):
            return {'CANCELLED'}
        return cad_commands.invoke(context, key, report=self.report)


class CURVE_OT_axismeld_cad_command(Operator):
    bl_idname = 'curve.axismeld_cad_command'
    bl_label = 'CAD Command'
    bl_options = {'INTERNAL'}
    key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        item = cad_commands.ITEMS.get(properties.key)
        if not item:
            return 'CAD'
        title = _t(context, *item[:2])
        hint = cad_commands.reason(context, properties.key)
        return title + '\n' + hint if hint else title

    def execute(self, context):
        if not active(context) or self.source != _source(context):
            return {'CANCELLED'}
        if self.key in {'cvs_done', 'cvs_cancel'}:
            if not context.active_object or 'nproto_cage_of' not in context.active_object:
                return {'CANCELLED'}
            origin = cad_hotbox._selection_key(context)
            # Both exits delete the cage. Commit an object-mode step so undo
            # can reload its edit data before decoding earlier mesh edits.
            result = getattr(bpy.ops.nproto, self.key)('EXEC_DEFAULT', True)
            if 'FINISHED' in result:
                activate(context)
                cad_hotbox.restore(context, origin)
            return result
        return cad_commands.invoke(context, self.key, report=self.report)


def _commands(layout, context, keys, *, icons_only=False):
    layout.operator_context = 'INVOKE_REGION_WIN'
    cache = {}
    for key in keys:
        if key == '|':
            layout.separator()
            continue
        en, zh, icon, _ = cad_commands.ITEMS[key]
        row = layout.row(align=True)
        row.enabled = cad_commands.allowed(context, key, cache)
        op = row.operator('curve.axismeld_cad_command', text='' if icons_only else _t(context, en, zh),
                          icon=icon, translate=False)
        op.key, op.source = key, _source(context)


class _CADMenu:
    @classmethod
    def poll(cls, context):
        return active(context)


class VIEW3D_MT_axismeld_cad_curves(_CADMenu, Menu):
    bl_label = 'Curves'

    def draw(self, context):
        layout = self.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        if context.mode in {'OBJECT', 'EDIT_CURVE'}:
            layout.operator('curve.primitive_nurbs_curve_add', text='NURBS Curve', icon='CURVE_NCURVE')
            layout.operator('curve.primitive_nurbs_circle_add', text='NURBS Circle', icon='CURVE_NCIRCLE')
            layout.separator()
        if cad_runtime.available():
            _commands(layout, context, cad_commands.CURVES)


class VIEW3D_MT_axismeld_cad_surfaces(_CADMenu, Menu):
    bl_label = 'Surfaces'

    def draw(self, context):
        layout = self.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        if context.mode in {'OBJECT', 'EDIT_SURFACE'}:
            layout.menu('VIEW3D_MT_surface_add', text='NURBS Surface', icon='SURFACE_NSURFACE')
            layout.separator()
        if cad_runtime.available():
            _commands(layout, context, cad_commands.SURFACES)


def _subject(context):
    obj = context.active_object
    return obj and (obj.type in {'CURVE', 'SURFACE'} or 'nproto_cage_of' in obj or
                    (context.mode == 'OBJECT' and 'nproto_brep' in obj))


class VIEW3D_MT_axismeld_cad_control(_CADMenu, Menu):
    bl_label = 'Control Points'

    def draw(self, context):
        layout = self.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        if context.mode in {'EDIT_CURVE', 'EDIT_SURFACE'}:
            for action, label in (('SELECT', 'Select All'), ('DESELECT', 'Deselect All'), ('INVERT', 'Invert')):
                layout.operator('curve.select_all', text=label).action = action
        if cad_runtime.available():
            view = context.window_manager.nproto_view
            if context.mode == 'EDIT_CURVE':
                layout.prop(view, 'curve_sel_mode', expand=True)
            elif context.mode == 'OBJECT':
                layout.prop(view, 'sel_mode', expand=True)
            layout.prop(view, 'show_cvs')
            layout.prop(view, 'show_spans')
            if context.active_object and 'nproto_cage_of' in context.active_object:
                for key, en, zh in (('cvs_done', 'Done', '完成'), ('cvs_cancel', 'Cancel', '取消')):
                    op = layout.operator('curve.axismeld_cad_command', text=_t(context, en, zh), translate=False)
                    op.key, op.source = key, _source(context)
            else:
                _commands(layout, context, ('cad_edit_cvs',))


class VIEW3D_MT_axismeld_cad_modify(_CADMenu, Menu):
    bl_label = 'Modify'

    def draw(self, context):
        layout = self.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        if _subject(context):
            for op in ('translate', 'rotate', 'resize'):
                layout.operator('transform.' + op)
            layout.operator('view3d.snap_selected_to_cursor')
            layout.operator('view3d.snap_cursor_to_selected')
        layout.prop(context.tool_settings, 'use_snap')
        layout.operator('view3d.snap_cursor_to_center')
        if cad_runtime.available():
            layout.operator('nproto.measure', icon='DRIVER_DISTANCE')
            if hasattr(context.window_manager, 'axismeld_cad_live_measurements'):
                layout.prop(context.window_manager, 'axismeld_cad_live_measurements',
                            text=_t(context, 'Live Surface and Solid Measurements', '实时测量曲面和实体'), translate=False)
            layout.operator('nproto.continuity')
            layout.operator('nproto.section_add')
        elif context.mode in {'OBJECT', 'EDIT_CURVE', 'EDIT_SURFACE'}:
            layout.operator('wm.tool_set_by_id', text='Measure', icon='DRIVER_DISTANCE').name = 'builtin.measure'


class VIEW3D_MT_axismeld_cad_exchange(_CADMenu, Menu):
    bl_label = 'Exchange'

    def draw(self, context):
        layout = self.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        for identifier in ('import_step', 'export_step', 'import_iges', 'export_iges'):
            if hasattr(bpy.types, 'NPROTO_OT_' + identifier):
                layout.operator('nproto.' + identifier, icon='IMPORT' if identifier.startswith('import') else 'EXPORT')


_GROUPS = (
    (VIEW3D_MT_axismeld_cad_curves, '曲线'),
    (VIEW3D_MT_axismeld_cad_surfaces, '曲面'),
    (VIEW3D_MT_axismeld_cad_control, '控制点'),
    (VIEW3D_MT_axismeld_cad_modify, '修改与测量'),
    (VIEW3D_MT_axismeld_cad_exchange, '数据交换'),
)


def _groups(layout, context):
    for cls, zh in _GROUPS:
        if cls is VIEW3D_MT_axismeld_cad_exchange and not cad_runtime.available():
            continue
        layout.menu(cls.__name__, text=_t(context, cls.bl_label, zh), translate=False)


class VIEW3D_MT_axismeld_cad(Menu):
    bl_label = 'CAD Tools'

    @classmethod
    def poll(cls, context):
        return _key(context) is not None or getattr(context.area, 'type', None) == 'TOPBAR'

    def draw(self, context):
        from . import space_axismeld_dock as dock
        layout = self.layout
        if not active(context):
            draw_entry(layout, context)
            return
        layout.operator_context = 'INVOKE_REGION_WIN'
        _groups(layout, context)
        layout.separator()
        if not cad_runtime.available():
            layout.label(text=_t(context, 'Built-in NURBS tools unavailable', '内置 NURBS 工具不可用'),
                         icon='ERROR', translate=False)
            if cad_runtime.error():
                layout.label(text=cad_runtime.error(), translate=False)
            return
        layout.menu('VIEW3D_MT_nproto_tools', text='NURBS Proto', icon='CURVE_NCURVE', translate=False)
        if not context.window.parent and dock.nurbs_available():
            op = layout.operator('screen.axismeld_dock_page', text=_t(context, 'NURBS Proto Sidebar', 'NURBS Proto 侧栏'),
                                 icon='MENU_PANEL', translate=False)
            op.page, op.token = dock.NURBS_PAGE, menubar_runtime.source_token(context)


def draw_switch(layout, context, mode):
    if _key(context) is None:
        return False
    row = layout.row(align=True)
    if active(context):
        row.menu('VIEW3D_MT_axismeld_modes', text=_t(context, 'CAD Mode', 'CAD 模式'),
                 translate=False, icon='CURVE_NCURVE')
    else:
        prop = bpy.types.Object.bl_rna.properties['mode']
        item = prop.enum_items[mode]
        row.menu('VIEW3D_MT_axismeld_modes', text=item.name, text_ctxt=prop.translation_context, icon=item.icon)
    return True


def draw_menus(layout, context):
    row = layout.row(align=True)
    row.menu('VIEW3D_MT_axismeld_cad', text=_t(context, 'CAD Tools', 'CAD 工具'), translate=False)
    _groups(row, context)
    row.menu('VIEW3D_MT_view', text=_t(context, 'View', '视图'), translate=False)


def draw_buttons(layout, context):
    row = layout.row(align=True)
    row.operator_context = 'INVOKE_REGION_WIN'
    if cad_runtime.available():
        _commands(row, context, ('cad_draw_curve', 'cad_draw_line', 'cad_draw_arc', '|',
                                 'cad_loft', 'cad_sweep', 'cad_trim', 'cad_edit_cvs'), icons_only=True)
    layout.separator_spacer()
    row = layout.row(align=True)
    row.prop(context.tool_settings, 'use_snap', text='', icon='SNAP_ON')
    row.prop(context.space_data, 'show_gizmo', text='', icon='GIZMO')
    row.prop(context.space_data.overlay, 'show_overlays', text='', icon='OVERLAY')
    row.prop(context.space_data.shading, 'type', text='', expand=True)


classes = (cad_pick.CURVE_OT_axismeld_cad_pick, CURVE_OT_axismeld_cad_mode, CURVE_OT_axismeld_cad_open,
           CURVE_OT_axismeld_cad_confirm_join, CURVE_OT_axismeld_cad_replacement, CURVE_OT_axismeld_cad_command,
           VIEW3D_MT_axismeld_modes,
           *(cls for cls, _ in _GROUPS), VIEW3D_MT_axismeld_cad)
