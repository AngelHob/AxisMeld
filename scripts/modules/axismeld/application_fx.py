# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""FX navigation only. Native Properties owns simulation setup, baking and clearing."""

import logging

# Key, displayed labels, native Properties tab and optional translated search.
_GROUPS = (
    ('menubar.fx.fields_solvers', 'Dynamics', '动力学', (
        ('rigid_body', 'Rigid Body and Constraints', '刚体与约束', 'PHYSICS', 'Rigid Body'),
        ('rigid_world', 'Rigid Body World and Cache', '刚体世界与缓存', 'SCENE', 'Rigid Body World'),
        ('soft_body', 'Soft Body', '软体', 'PHYSICS', 'Soft Body'),
        ('force_field', 'Force Field', '力场', 'PHYSICS', 'Force Field'),
        ('collision', 'Collision', '碰撞', 'PHYSICS', 'Collision'),
    )),
    ('menubar.fx.ncloth', 'Cloth Simulation', '布料模拟', (
        ('cloth', 'Cloth Settings', '布料设置', 'PHYSICS', 'Cloth'),
    )),
    ('menubar.fx.nparticles', 'Particles', '粒子', (
        ('particles', 'Particle Settings and Cache', '粒子设置与缓存', 'PARTICLES', ''),
    )),
    ('menubar.fx.fluids', 'Fluid Simulation', '流体模拟', (
        ('fluid', 'Liquid, Smoke and Fire', '液体、烟雾与火焰', 'PHYSICS', 'Fluid'),
    )),
    ('menubar.fx.effects', 'Simulation Editors', '模拟编辑器', (
        ('physics', 'All Physics Settings', '全部物理设置', 'PHYSICS', ''),
        ('paint', 'Dynamic Paint', '动态绘制', 'PHYSICS', 'Dynamic Paint'),
        ('nodes', 'Geometry Nodes Window', '几何节点窗口', 'WINDOW', 'GeometryNodeTree'),
        ('properties', 'Properties Window', '属性窗口', 'WINDOW', 'PROPERTIES'),
    )),
    ('menubar.cache', 'Simulation Cache and Bake', '模拟缓存与烘焙', (
        ('cache', 'Physics Cache and Bake', '物理缓存与烘焙', 'PHYSICS', 'Cache'),
        ('nodes_cache', 'Simulation Nodes and Bake', '模拟节点与烘焙', 'PHYSICS', 'Simulation Nodes'),
    )),
)
ITEMS = {'fx.' + key: (en, zh, tab, query) for *_, rows in _GROUPS for key, en, zh, tab, query in rows}
_ERRORS = (AttributeError, RuntimeError, ReferenceError, ValueError, TypeError, KeyError)


def contributions():
    for root, en, zh, group in _GROUPS:
        yield root, en, zh, tuple(('fx', 'fx.' + key, label) for key, label, *_ in group)


def _plan(context, key):
    from . import menubar_runtime as runtime, property_navigation as navigation
    from bl_ui import space_axismeld_layout as ui
    if key not in ITEMS or not ui.is_maya(context) or context.window_manager.is_interface_locked:
        return None, '', 'Finish the current operation in the Maya 3D viewport'
    _, _, tab, query = ITEMS[key]
    if tab == 'WINDOW':
        return None, repr((key, context.window.as_pointer(), context.screen.session_uid,
                           context.workspace.session_uid, context.scene.session_uid)), ''
    plan, reason = navigation._plan(context, 'OBJECT')
    if not plan:
        return None, '', reason
    source, area = plan
    obj = source.view_layer.objects.active
    space = area.spaces.active
    if (obj.hide_select or not obj.visible_get(view_layer=source.view_layer, viewport=source.area.spaces.active)
            or space.use_pin_id or space.pin_id is not None):
        return None, '', navigation.REASONS['editor']
    if not getattr(space, 'show_properties_' + tab.lower(), False):
        return None, '', 'Native operation is unavailable'
    if key in {'fx.rigid_body', 'fx.collision', 'fx.fluid', 'fx.cloth', 'fx.paint', 'fx.particles'}:
        if obj.type != 'MESH':
            return None, '', 'Select an active visible mesh object'
    if key == 'fx.soft_body' and obj.type not in {'MESH', 'LATTICE', 'CURVE', 'SURFACE', 'FONT'}:
        return None, '', 'Select an active visible mesh object'
    if key == 'fx.nodes_cache' and not any(mod.type == 'NODES' for mod in obj.modifiers):
        return None, '', 'Add a Geometry Nodes modifier first'
    if key == 'fx.cache' and not any(mod.type in {'CLOTH', 'SOFT_BODY', 'FLUID', 'DYNAMIC_PAINT'}
                                     for mod in obj.modifiers):
        return None, '', 'Set up a physics cache first'
    token = runtime.source_token(context)
    if not token:
        return None, '', navigation.REASONS['source']
    stamp = (key, token, context.workspace.session_uid, context.mode,
             obj.session_uid, area.as_pointer(), space.as_pointer(), source.area.spaces.active.as_pointer())
    return plan, repr(stamp), ''


def capture(context, key):
    try:
        _, stamp, reason = _plan(context, key)
        return stamp, reason
    except _ERRORS:
        logging.getLogger(__name__).exception('Cannot capture FX navigation for %s', key)
        return '', 'Use an active 3D viewport'


def run(context, key, stamp):
    import bpy
    from . import property_navigation as navigation
    from .translations import iface
    if key not in ITEMS or not stamp:
        return {'CANCELLED'}
    try:
        plan, current, _ = _plan(context, key)
        if current != stamp:
            return {'CANCELLED'}
        _, _, tab, query = ITEMS[key]
        if tab == 'WINDOW':
            return bpy.ops.screen.axismeld_open_editor('EXEC_DEFAULT', False, editor=query)
        return navigation._set_tab(*plan, tab, search=iface(query) if query else '')
    except _ERRORS:
        logging.getLogger(__name__).exception('Cannot execute FX navigation for %s', key)
        return {'CANCELLED'}


def draw(layout, context, key, label, *, cache=None):
    from bl_ui.space_axismeld_layout import _t
    from .translations import tip
    stamp, reason = capture(context, key)
    row = layout.row()
    row.enabled = bool(stamp)
    en, zh, tab, _ = ITEMS[key]
    title = _t(context, en, zh)
    if reason:
        errors = {
            'Add a Geometry Nodes modifier first': '请先添加几何节点修改器',
            'Set up a physics cache first': '请先设置物理模拟及缓存',
        }
        hint = _t(context, reason, errors[reason]) if reason in errors else tip(reason, 'Operator')
    elif tab == 'WINDOW':
        hint = title
    else:
        hint = _t(context, 'Show native settings in Properties. Clear the search to see all controls.',
                  '在属性编辑器中显示原生设置。清空搜索即可查看全部控件。')
    row.context_string_set('axismeld_help', hint)
    op = row.operator('wm.axismeld_application_fx', text=title, translate=False)
    op.key, op.stamp, op.hint = key, stamp, hint


def operator_classes():
    import bpy
    from bpy.props import StringProperty

    class WM_OT_axismeld_application_fx(bpy.types.Operator):
        bl_idname = 'wm.axismeld_application_fx'
        bl_label = ''
        bl_options = {'INTERNAL'}
        key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
        stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
        hint: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

        @classmethod
        def description(cls, context, properties):
            return properties.hint

        def execute(self, context):
            return run(context, self.key, self.stamp)

    return (WM_OT_axismeld_application_fx,)
