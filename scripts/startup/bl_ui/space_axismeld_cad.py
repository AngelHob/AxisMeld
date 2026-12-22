# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session-only CAD tools for the source Maya viewport. Never change object mode on entry."""

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, StringProperty
from bpy.types import Menu, Operator

from axismeld import cad_runtime, menubar_runtime
from .space_axismeld_layout import _t, is_maya_panel

_views = {}


@persistent
def _clear(_unused):
    _views.clear()


def _key(context):
    if (getattr(context.space_data, 'type', None) != 'VIEW_3D' or
            not context.area or context.area.type != 'VIEW_3D' or not is_maya_panel(context)):
        return None
    return (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            context.space_data.as_pointer(), context.scene.session_uid)


def active(context):
    key = _key(context)
    if key not in _views:
        return False
    if _views[key] != context.mode:
        # A native mode change (including Tab) takes precedence.
        del _views[key]
        return False
    return True


def _source(context):
    key = _key(context)
    return repr((*key, context.mode)) if key else ''


class AXISMELD_OT_cad_mode(Operator):
    bl_idname = 'axismeld.cad_mode'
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
        return _key(context) is not None

    def execute(self, context):
        if not self.source or self.source != _source(context) or active(context) == self.enable:
            return {'CANCELLED'}
        key = _key(context)
        if self.enable:
            if not cad_runtime.ensure():
                self.report({'WARNING'}, 'CAD: ' + cad_runtime.error())
            _views[key] = context.mode
        else:
            del _views[key]
        context.area.tag_redraw()
        return {'FINISHED'}


def _toggle(layout, context, enable):
    label = (_t(context, 'CAD Mode', 'CAD 模式') if enable else
             _t(context, 'Exit CAD Mode', '退出 CAD 模式'))
    op = layout.operator('axismeld.cad_mode', text=label, translate=False,
                         icon='CURVE_NCURVE' if enable else 'LOOP_BACK')
    op.source, op.enable = _source(context), enable


class VIEW3D_MT_axismeld_modes(Menu):
    bl_label = 'Interaction Mode'

    @classmethod
    def poll(cls, context):
        return _key(context) is not None

    def draw(self, context):
        layout = self.layout
        enabled = active(context)
        if enabled:
            _toggle(layout, context, False)
            layout.separator()
        # object_mode_set_itemf owns compatibility with the active object, including None.
        layout.operator_enum('object.mode_set', 'mode')
        if not enabled:
            layout.separator()
            _toggle(layout, context, True)


def _nurbs(layout, context):
    from . import space_axismeld_dock as dock

    if not cad_runtime.available():
        layout.label(text=_t(context, 'Built-in NURBS tools unavailable', '内置 NURBS 工具不可用'),
                     icon='ERROR', translate=False)
        if cad_runtime.error():
            layout.label(text=cad_runtime.error(), translate=False)
        return
    layout.menu('VIEW3D_MT_nproto_tools', text='NURBS Proto', icon='CURVE_NCURVE', translate=False)
    if not context.window.parent and dock.nurbs_available():
        op = layout.operator('axismeld.dock_page', text=_t(context, 'NURBS Proto Sidebar', 'NURBS Proto 侧栏'),
                             icon='MENU_PANEL', translate=False)
        op.page, op.token = dock.NURBS_PAGE, menubar_runtime.source_token(context)
    if context.mode == 'OBJECT':
        for identifier in ('import_step', 'export_step', 'import_iges', 'export_iges'):
            if hasattr(bpy.types, 'NPROTO_OT_' + identifier):
                layout.operator('nproto.' + identifier, icon='IMPORT' if identifier.startswith('import') else 'EXPORT')


class VIEW3D_MT_axismeld_cad(Menu):
    bl_label = 'CAD Tools'

    @classmethod
    def poll(cls, context):
        return active(context)

    def draw(self, context):
        layout = self.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        mode = context.mode
        if mode in {'OBJECT', 'EDIT_CURVE'}:
            layout.operator('curve.primitive_nurbs_curve_add', text='NURBS Curve', icon='CURVE_NCURVE')
            layout.operator('curve.primitive_nurbs_circle_add', text='NURBS Circle', icon='CURVE_NCIRCLE')
        if mode in {'OBJECT', 'EDIT_SURFACE'}:
            layout.menu('VIEW3D_MT_surface_add', text='NURBS Surface', icon='SURFACE_NSURFACE')
        if mode in {'OBJECT', 'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE'}:
            layout.menu('VIEW3D_MT_transform_object' if mode == 'OBJECT' else 'VIEW3D_MT_transform',
                        text='Transform', icon='ORIENTATION_GLOBAL')
            layout.menu('VIEW3D_MT_snap', icon='SNAP_ON')
            layout.operator('wm.tool_set_by_id', text='Measure', icon='DRIVER_DISTANCE').name = 'builtin.measure'
        else:
            layout.label(text=_t(context, 'Use Object Mode for construction tools', '请在物体模式使用构造工具'),
                         translate=False, icon='INFO')
        layout.separator()
        _nurbs(layout, context)
        layout.separator()
        _toggle(layout, context, False)


def draw_switch(layout, context, mode):
    if _key(context) is None:
        return False
    row = layout.row(align=True)
    if active(context):
        row.menu('VIEW3D_MT_axismeld_modes', text=_t(context, 'CAD Mode', 'CAD 模式'),
                 translate=False, icon='CURVE_NCURVE')
        row.menu('VIEW3D_MT_axismeld_cad', text=_t(context, 'CAD Tools', 'CAD 工具'), translate=False)
    else:
        prop = bpy.types.Object.bl_rna.properties['mode']
        item = prop.enum_items[mode]
        row.menu('VIEW3D_MT_axismeld_modes', text=item.name, text_ctxt=prop.translation_context, icon=item.icon)
    return True


classes = (AXISMELD_OT_cad_mode, VIEW3D_MT_axismeld_modes, VIEW3D_MT_axismeld_cad)
