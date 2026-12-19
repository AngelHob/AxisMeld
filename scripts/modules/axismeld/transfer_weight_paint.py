# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Paint one existing Data Transfer modifier's color influence group."""

from math import isfinite

import bpy
from bpy.props import BoolProperty

from . import paint_reduce_weights as paint
from .cleanup_selection import _text
from .transfer_attributes import _topology
from .translations import iface


KEY = 'mesh.paint_transfer_attributes'
_TARGET = 'Select one local mesh with a single enabled Data Transfer modifier'
_COLORS = 'Enable Colors under Vertex Data or Face Corner Data in Data Transfer'
_ONLY = 'Transfer only vertex colors or only face corner colors'
_LAYERS = 'Use one source color layer and matching target colors, All Layers to By Name'
_MAPPING = 'Use Replace with a positive factor, nearest or topology mapping and no distance limit'
_GROUP = 'Choose an unlocked Data Transfer vertex group and disable painting masks, mirroring and multi-group options'
_SOURCE = 'Use separate local static source and target meshes without other modifiers'
_GEOMETRY = 'Show all components and use identical indexed meshes for topology mapping'


def _static(obj):
    return (obj and obj.type == 'MESH' and obj.mode == 'OBJECT' and obj.instance_type == 'NONE'
            and not obj.parent and not obj.constraints
            and obj.data and obj.data.polygons and not obj.data.is_editmode and not obj.data.shape_keys
            and all(item.is_editable and not item.library and not item.override_library and
                    not item.animation_data for item in (obj, obj.data)))


def _target(context, options):
    obj = context.active_object
    view = context.space_data
    if (context.mode != 'OBJECT' or not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or
            not view or view.type != 'VIEW_3D' or view.local_view or obj.hide_select or
            tuple(context.selected_objects) != (obj,) or not obj.visible_get(
                view_layer=context.view_layer, viewport=view) or
            obj.display_type not in {'SOLID', 'TEXTURED'} or len(obj.modifiers) != 1):
        raise ValueError(_TARGET)
    mod = obj.modifiers[0]
    if mod.type != 'DATA_TRANSFER' or not mod.show_viewport:
        raise ValueError(_TARGET)
    verts, loops = mod.data_types_verts, mod.data_types_loops
    point = mod.use_vert_data and 'COLOR_VERTEX' in verts
    corner = mod.use_loop_data and 'COLOR_CORNER' in loops
    if not point and not corner:
        raise ValueError(_COLORS)
    if (mod.data_types_edges or mod.data_types_polys or
            not ((point and verts == {'COLOR_VERTEX'} and not loops) or
                 (corner and loops == {'COLOR_CORNER'} and not verts))):
        raise ValueError(_ONLY)
    mapping = mod.vert_mapping if point else mod.loop_mapping
    nearest = {'NEAREST', 'POLYINTERP_NEAREST'} if point else {
        'NEAREST_NORMAL', 'NEAREST_POLYNOR', 'NEAREST_POLY', 'POLYINTERP_NEAREST'}
    if (mod.mix_mode != 'REPLACE' or not 0 < mod.mix_factor <= 1 or mod.use_max_distance or
            (mapping != 'TOPOLOGY' and mapping not in nearest)):
        raise ValueError(_MAPPING)

    src = mod.object
    mesh = obj.data
    scene = context.scene
    if (not scene.is_editable or scene.library or scene.override_library or not _static(obj) or
            mesh.users != 1 or not _static(src) or src.modifiers or src.data == mesh or
            context.view_layer.objects.get(src.name) != src):
        raise ValueError(_SOURCE)
    domain = 'POINT' if point else 'CORNER'
    layers = [a for a in src.data.color_attributes if a.domain == domain]
    if len(layers) != 1 or layers[0].name.startswith('.'):
        raise ValueError(_LAYERS)
    layer = layers[0]
    other = mesh.color_attributes.get(layer.name)
    if (not other or other.domain != domain or other.data_type != layer.data_type or
            layer.data_type not in {'FLOAT_COLOR', 'BYTE_COLOR'}):
        raise ValueError(_LAYERS)

    group = obj.vertex_groups.get(mod.vertex_group)
    ts = context.tool_settings
    if (not group or group.lock_weight or not obj.vertex_groups.active or
            mesh.use_paint_mask or mesh.use_paint_mask_vertex or mesh.use_mirror_x or
            mesh.use_mirror_y or mesh.use_mirror_z or ts.use_auto_normalize or ts.use_multipaint or
            ts.use_lock_relative or (ts.weight_paint and ts.weight_paint.use_group_restrict)):
        raise ValueError(_GROUP)
    if options and not paint._panel(context, False):
        raise ValueError('Tool Settings unavailable in this view')
    return obj, mod, src, group, layer, other, mapping


def available(context, options=False):
    try:
        _target(context, options)
    except ValueError as exc:
        return False, str(exc)
    except paint._ERRORS:
        return False, _TARGET
    return True, ''


def allowed(context, options=False):
    return available(context, options)[0]


def _snapshot(context, options):
    obj, mod, src, group, layer, other, mapping = _target(context, options)
    # Dynamic layer enums can require evaluated geometry. Keep them out of menu redraws.
    prefix = 'layers_vcol_vert' if layer.domain == 'POINT' else 'layers_vcol_loop'
    if (getattr(mod, prefix + '_select_src') != 'ALL' or
            getattr(mod, prefix + '_select_dst') != 'NAME'):
        raise ValueError(_LAYERS)
    if obj.users_scene != (context.scene,) or not bpy.ops.paint.weight_paint_toggle.poll():
        raise ValueError(_TARGET)
    shapes = tuple(_topology(item.data) for item in (obj, src))
    if None in shapes or (mapping == 'TOPOLOGY' and shapes[0] != shapes[1]):
        raise ValueError(_GEOMETRY)
    matrices = ()
    if mod.use_object_transform:
        determinants = [item.matrix_world.to_3x3().determinant() for item in (obj, src)]
        if any(not isfinite(d) or d == 0.0 for d in determinants):
            raise ValueError(_SOURCE)
        matrices = tuple(tuple(row) for item in (obj, src) for row in item.matrix_world)
    # The final three fields are the native weight-paint entry and rollback contract.
    return (obj.name, src.name, mod.name, group.name, layer.name, layer.domain,
            mod.invert_vertex_group, mod.mix_factor, context.workspace.session_uid,
            context.scene.session_uid, context.view_layer.as_pointer(), obj.session_uid,
            obj.data.session_uid, src.session_uid, src.data.session_uid, mod.persistent_uid,
            mod.as_pointer(), layer.data_type, layer.as_pointer(), other.as_pointer(),
            mapping, matrices, shapes, paint._group_id(group),
            paint._group_id(obj.vertex_groups.active), options)


class AXISMELD_OT_paint_transfer_attributes(bpy.types.Operator):
    bl_idname = 'axismeld.paint_transfer_attributes'
    bl_label = 'Paint Data Transfer Weights (Color Attributes)'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._target = _snapshot(context, self.show_options)
        except paint._ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _TARGET))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=470, title=_text(context, self.bl_label, '绘制数据传递权重（颜色属性）'),
            confirm_text=_text(context, 'Enter Weight Paint', '进入权重绘制'), translate=False)

    def draw(self, context):
        obj, src, modifier, group, layer, domain, inverted, factor = self._target[:8]
        layout = self.layout
        for en, zh, name in (('Source', '来源', src), ('Target', '目标', obj),
                             ('Modifier', '修改器', modifier), ('Vertex Group', '顶点组', group)):
            layout.label(text=f"{_text(context, en, zh)} · {name}", translate=False)
        label = (_text(context, 'Vertex Colors', '顶点颜色') if domain == 'POINT'
                 else _text(context, 'Face Corner Colors', '面角颜色'))
        layout.label(text=f"{label} · {layer}", translate=False)
        weight = _text(context, 'Weight', '权重')
        expression = f"(1 − {weight})" if inverted else weight
        layout.label(text=f"{_text(context, 'Influence', '影响')} = {expression} × {factor:g}", translate=False)
        layout.label(text=_text(context, 'Return to Object Mode to view the transferred colors.',
                                '返回物体模式查看颜色传递效果。'), translate=False)
        layout.label(text=_text(context, 'Brush strokes affect all uses of this group.',
                                '笔触会影响其他使用该组的功能。'), icon='INFO', translate=False)

    def execute(self, context):
        from . import menubar_runtime
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if source:
            try:
                with menubar_runtime._override(source):
                    snapshot = _snapshot(bpy.context, self.show_options)
                    if snapshot == self._target:
                        return paint._enter(bpy.context, self, snapshot)
            except paint._ERRORS:
                pass
        self.report({'WARNING'}, _text(context, 'View, transfer or paint settings changed',
                                       '来源视图、数据传递或绘制设置已改变'))
        return {'CANCELLED'}


COMMAND_POLLS = {
    KEY: allowed,
    KEY + '.options': lambda context: allowed(context, True),
}
classes = (AXISMELD_OT_paint_transfer_attributes,)
