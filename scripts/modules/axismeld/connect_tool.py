# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Persistent box selection with an explicit mesh connection action."""

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty

from . import connect_drag, menubar_runtime
from .cleanup_selection import _text


TOOL = 'builtin.axismeld_connect'
_DOMAINS = ('VERT', 'EDGE', 'FACE')


def _domain(context):
    flags = tuple(context.tool_settings.mesh_select_mode)
    return _DOMAINS[flags.index(True)] if flags.count(True) == 1 else ''


def _target(context):
    obj = context.edit_object
    if (context.mode != 'EDIT_MESH' or not obj or obj != context.active_object or
            obj.type != 'MESH' or not obj.data or obj.data.users != 1 or obj.data.shape_keys or
            not context.scene.is_editable or context.preferences.view.use_axismeld_blender_ui or
            any(x.library or x.override_library or not x.is_editable for x in (obj, obj.data)) or
            obj.data.use_mirror_x or obj.data.use_mirror_y or obj.data.use_mirror_z):
        return ''
    return f'{obj.session_uid}/{obj.data.session_uid}/{_domain(context)}'


def can_activate(context):
    return bool(_target(context) and _domain(context) and tuple(context.objects_in_mode) == (context.edit_object,) and
                not context.space_data.local_view and context.workspace.get('axismeld_maya_layout') == 1)


def draw_settings(context, layout, tool):
    """Do not capture mesh elements or walk the edit mesh during redraw."""
    row = layout.row(align=True)
    row.use_property_split = False
    row.operator_context = 'EXEC_REGION_WIN'
    domain = _domain(context)
    for mode, icon in zip(_DOMAINS, ('VERTEXSEL', 'EDGESEL', 'FACESEL')):
        op = row.operator('mesh.select_mode', text='', icon=icon, depress=mode == domain)
        op.type = mode
        op.use_extend = False
        op.use_expand = False
    draw_options(context, layout, tool)


def draw_parameters(context, layout, props, *, interactive=False):
    compact = context.region.type in {'TOOL_HEADER', 'HEADER'}
    controls = layout if compact else layout.column(align=True)
    for mode, field, en, zh in (('SLIDE', 'slide', 'Slide', '滑移'),
                                ('SEGMENTS', 'cuts', 'Segments', '分段'),
                                ('PINCH', 'pinch', 'Pinch', '收拢')):
        row = controls.row(align=True)
        row.use_property_split = False
        title = _text(context, en, zh)
        if interactive:
            if not compact:
                axis = row.row(align=True)
                axis.ui_units_x = 4.8
                axis.prop_enum(props, 'drag_mode', mode, text=title, translate=False)
                title = ''
        value = row.row(align=True)
        value.active = field != 'pinch' or props.cuts > 1
        value.prop(props, field, text=title, slider=(field != 'cuts'), translate=False)
    if interactive:
        if compact:
            layout.prop(props, 'drag_mode', text='')
        layout.prop(props, 'preview', text=_text(context, 'Show Preview', '显示预览'), toggle=True, translate=False)
        if not compact:
            layout.label(text=_text(context, 'Middle-drag adjusts the active value.',
                                    '中键拖动可调整当前参数。'), translate=False)


def draw_options(context, layout, tool):
    domain = _domain(context)
    box = tool.operator_properties('view3d.select_box')
    row = layout.row(align=True)
    row.use_property_split = False
    row.prop(box, 'mode', text='', expand=True, icon_only=True)

    props = tool.operator_properties('mesh.axismeld_connect_tool_commit')
    cuts = 1
    if domain == 'VERT':
        row = layout.row(align=True)
        row.use_property_split = False
        row.prop_enum(props, 'method', 'PATH', text=_text(context, 'Vertex Path', '顶点路径'), translate=False)
        row.prop_enum(props, 'method', 'PAIRS', text=_text(context, 'Within Faces', '面内连接'), translate=False)
    elif domain in {'EDGE', 'FACE'}:
        draw_parameters(context, layout, props, interactive=True)
        cuts = props.cuts
    target = _target(context)
    source = menubar_runtime.source_token(context)
    row = layout.row(align=True)
    row.operator_context = 'EXEC_DEFAULT'
    row.enabled = bool(source and target and domain)
    button = row.operator('mesh.axismeld_connect_tool_commit', text=_text(context, 'Connect', '连接'),
                          icon='EDGESEL', translate=False)
    button.source = source
    button.target = target
    button.cuts = cuts
    button.slide = props.slide
    button.pinch = props.pinch
    button.method = props.method if domain == 'VERT' else 'PATH'


def _multi_safe(bm, cuts):
    # The original edge dialog checks strip connectivity. Also reject pinched,
    # degenerate or folded input before passing multiple cuts to Subdivide.
    if bm.edges and sum(e.select for e in bm.edges) * cuts > 100000:
        return False
    endpoints = set()
    for edge in bm.edges:
        if not edge.select:
            continue
        if not (edge.is_boundary or edge.is_contiguous) or not edge.calc_length() > 0:
            return False
        for vertex in edge.verts:
            if not vertex.is_manifold or vertex in endpoints:
                return False
            endpoints.add(vertex)
        for face in edge.link_faces:
            if not face.calc_area() > 0:
                return False
            if any(e != edge and e.select for e in face.edges) and not all(l.is_convex for l in face.loops):
                return False
    return True


def _quad_pairs(bm):
    # The native two-vertex operator can also connect across faces. Require
    # real shared diagonals and account for every selected vertex first.
    covered = set()
    pairs = set()
    for face in bm.faces:
        selected = [v for v in face.verts if v.select]
        if len(selected) < 2:
            continue
        if len(selected) != 2:
            return False
        a, b = selected
        edge = bm.edges.get((a, b))
        if edge is not None:
            if edge in face.edges:
                continue
            return False
        pair = frozenset(selected)
        if (pair in pairs or len(face.verts) != 4 or not face.calc_area() > 0 or
                not all(loop.is_convex for loop in face.loops) or
                not (a.co - b.co).length_squared > 0):
            return False
        pairs.add(pair)
        covered.update(selected)
    return bool(pairs) and all(not v.select or v in covered for v in bm.verts)


def _vertex_operation(context, bm, method):
    from .modeling_mesh_ops import _connect_path

    count = context.edit_object.data.total_vert_sel
    if method == 'PAIRS':
        return bpy.ops.mesh.vert_connect if count >= 2 and _quad_pairs(bm) else None
    return bpy.ops.mesh.vert_connect_path if count == 2 and _connect_path(context) else None


def _commit(context, domain, cuts, method='PATH', *, slide=0.5, pinch=0.0):
    obj = context.edit_object
    view = context.space_data
    if (view.local_view or getattr(view, 'axismeld_isolate_session', 0) or
            tuple(context.objects_in_mode) != (obj,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return {'CANCELLED'}
    bm = bmesh.from_edit_mesh(obj.data)
    if (bm.select_mode != {domain} or
            any(item.hide for items in (bm.verts, bm.edges, bm.faces) for item in items)):
        return {'CANCELLED'}

    if domain == 'VERT':
        op = _vertex_operation(context, bm, method)
        if not op:
            return {'CANCELLED'}
    elif (domain == 'EDGE' and cuts > 1 and
          'tool_strip' not in bpy.ops.mesh.axismeld_connect_components.get_rna_type().properties):
        if (cuts > 32 or slide != 0.5 or pinch != 0.0 or not _multi_safe(bm, cuts)
                or not bpy.ops.mesh.axismeld_connect_edges.poll()):
            return {'CANCELLED'}
        return bpy.ops.mesh.axismeld_connect_edges('EXEC_DEFAULT', False, cuts=cuts)
    else:
        op = bpy.ops.mesh.axismeld_connect_components
        if not op.poll():
            return {'CANCELLED'}
        if 'tool_strip' not in op.get_rna_type().properties:
            if cuts > 32 or slide != 0.5 or (cuts > 1 and pinch != 0.0):
                return {'CANCELLED'}
            return op('EXEC_DEFAULT', False, cuts=cuts)
        return op('EXEC_DEFAULT', False, cuts=cuts, tool_strip=True, slide=slide, pinch=pinch if cuts > 1 else 0.0)
    return op('EXEC_DEFAULT', False) if op.poll() else {'CANCELLED'}


class MESH_OT_axismeld_connect_tool_commit(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_connect_tool_commit'
    bl_label = 'Connect'
    bl_description = 'Connect a vertex path, diagonals within quads, opposite edges or adjacent faces'
    bl_options = {'INTERNAL', 'UNDO'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    method: EnumProperty(name='Connect Vertices', items=(
        ('PATH', 'Vertex Path', 'Connect two unconnected vertices along a path'),
        ('PAIRS', 'Within Faces', 'Connect selected opposite corners within convex quads')),
        default='PATH', options={'SKIP_SAVE'})
    cuts: IntProperty(name='Segments', min=1, max=50, soft_max=12, default=1, options={'SKIP_SAVE'})
    slide: FloatProperty(name='Slide', min=0.01, max=0.99, default=0.5, precision=3, options={'SKIP_SAVE'})
    pinch: FloatProperty(name='Pinch', min=-0.99, max=10, soft_max=1, default=0.0, precision=3,
                         options={'SKIP_SAVE'})
    drag_mode: EnumProperty(name='Middle Drag', items=(
        ('SLIDE', 'Slide', 'Move the inserted edges along the strip', 0),
        ('SEGMENTS', 'Segments', 'Change the number of connecting edges', 1),
        ('PINCH', 'Pinch', 'Adjust the distance between connecting edges', 2)),
        default='SLIDE', options={'SKIP_SAVE'})
    preview: BoolProperty(name='Show Preview', default=True, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        from .keymap import connect_key_free
        if (event.type not in {'RET', 'NUMPAD_ENTER'} or event.value != 'PRESS' or event.is_repeat or
                event.shift or event.ctrl or event.alt or event.oskey or getattr(event, 'hyper', False) or
                getattr(context.area, 'type', '') != 'VIEW_3D' or getattr(context.region, 'type', '') != 'WINDOW' or
                context.mode != 'EDIT_MESH' or context.window.modal_operators or
                context.window_manager.is_interface_locked):
            return {'PASS_THROUGH'}
        tool = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
        if (not tool or tool.idname != TOOL or not can_activate(context) or
                not connect_key_free(context.window_manager.keyconfigs, event.type)):
            return {'PASS_THROUGH'}
        self.source = menubar_runtime.source_token(context)
        self.target = _target(context)
        if not self.source or not self.target:
            return {'PASS_THROUGH'}
        props = tool.operator_properties(self.bl_idname)
        domain = _domain(context)
        self.cuts = props.cuts if domain in {'EDGE', 'FACE'} else 1
        self.slide, self.pinch = props.slide, props.pinch
        self.method = props.method if domain == 'VERT' else 'PATH'
        return self.execute(context)

    def execute(self, context):
        source = menubar_runtime._from_token(context, self.source, True)
        if not source or not self.target:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            ctx = bpy.context
            tool = ctx.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
            domain = _domain(ctx)
            if (not tool or tool.idname != TOOL or not domain or _target(ctx) != self.target or
                    ctx.window_manager.is_interface_locked):
                return {'CANCELLED'}
            result = _commit(ctx, domain, self.cuts, self.method, slide=self.slide, pinch=self.pinch)
            if 'FINISHED' not in result and domain == 'VERT' and self.method == 'PAIRS':
                self.report({'INFO'}, _text(ctx,
                    'Show the complete mesh. Select one unconnected diagonal per convex quad, with no extra vertices.',
                    '请显示完整网格，每个待切凸四边面只选一对未连接的对角点，不要多选其他点。'))
            elif 'FINISHED' not in result:
                self.report({'INFO'}, _text(ctx,
                    'Show the complete mesh. Select two vertices, an edge ring or a continuous quad strip.',
                    '请显示完整网格，选择两个未相连的顶点、一条边、连续对边或四边面带。'))
            return result


class MESH_OT_axismeld_complete_connect(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_complete_connect'
    bl_label = 'Complete Tool'
    bl_description = 'Connect the current selection and return to the Select Tool'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        from .commands import PRESET_NAME
        from . import context_view
        if (not context.window or not context.workspace or not context.area or
                context.area.type != 'VIEW_3D' or not context.region or context.region.type != 'WINDOW' or
                not context.region_data or context.mode != 'EDIT_MESH' or context.window_manager.is_interface_locked or
                context.window_manager.keyconfigs.active.name != PRESET_NAME or context.screen.is_animation_playing or
                context.window.workspace != context.workspace or context.window.scene != context.scene or
                context.window.view_layer != context.view_layer or not can_activate(context)):
            return False
        view, obj = context.space_data, context.edit_object
        tool = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
        if (not tool or tool.idname != TOOL or getattr(view, 'axismeld_isolate_session', 0) or
                context_view.camera_hidden(context, obj) or not view.show_object_viewport_mesh or
                not obj.visible_get(view_layer=context.view_layer, viewport=view)):
            return False
        if _domain(context) != 'VERT':
            return bpy.ops.mesh.axismeld_connect_components.poll()
        bm = bmesh.from_edit_mesh(obj.data)
        if (bm.select_mode != {'VERT'} or obj.data.total_vert_sel < 2 or
                any(item.hide for items in (bm.verts, bm.edges, bm.faces) for item in items)):
            return False
        props = tool.operator_properties('mesh.axismeld_connect_tool_commit')
        op = _vertex_operation(context, bm, props.method)
        return bool(op and op.poll())

    def execute(self, context):
        if not self.poll(context):
            return {'CANCELLED'}
        tool = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
        props = tool.operator_properties('mesh.axismeld_connect_tool_commit')
        result = _commit(context, _domain(context), props.cuts, props.method,
                         slide=props.slide, pinch=props.pinch)
        if 'FINISHED' not in result:
            return {'CANCELLED'}
        try:
            from .object_modeling_ops import _set_tool
            _set_tool(context, 'builtin.select_box')
        except (AttributeError, RuntimeError, ReferenceError, TypeError, ValueError):
            self.report({'INFO'}, _text(context, 'Connection complete. Press Q to select.',
                                       '连接已完成，按 Q 返回选择工具。'))
        return {'FINISHED'}


classes = (MESH_OT_axismeld_connect_tool_commit, MESH_OT_axismeld_complete_connect, *connect_drag.classes)
