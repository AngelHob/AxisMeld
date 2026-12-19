# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Persistent box selection with an explicit mesh connection action."""

import bmesh
import bpy
from bpy.props import EnumProperty, IntProperty, StringProperty

from . import menubar_runtime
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


def draw_options(context, layout, tool):
    domain = _domain(context)
    box = tool.operator_properties('view3d.select_box')
    row = layout.row(align=True)
    row.use_property_split = False
    row.prop(box, 'mode', text='', expand=True, icon_only=True)

    props = tool.operator_properties('axismeld.connect_tool_commit')
    cuts = 1
    if domain == 'VERT':
        row = layout.row(align=True)
        row.use_property_split = False
        row.prop_enum(props, 'method', 'PATH', text=_text(context, 'Vertex Path', '顶点路径'), translate=False)
        row.prop_enum(props, 'method', 'PAIRS', text=_text(context, 'Within Faces', '面内连接'), translate=False)
    elif domain in {'EDGE', 'FACE'}:
        layout.prop(props, 'cuts', text=_text(context, 'Equal Cuts', '等分切线数'), translate=False)
        cuts = props.cuts
    target = _target(context)
    source = menubar_runtime.source_token(context)
    row = layout.row(align=True)
    row.operator_context = 'EXEC_DEFAULT'
    row.enabled = bool(source and target and domain)
    button = row.operator('axismeld.connect_tool_commit', text=_text(context, 'Connect', '连接'),
                          icon='EDGESEL', translate=False)
    button.source = source
    button.target = target
    button.cuts = cuts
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


def _commit(context, domain, cuts, method='PATH'):
    from .modeling_mesh_ops import _connect_path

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

    if domain == 'VERT' and method == 'PAIRS':
        if obj.data.total_vert_sel < 2 or not _quad_pairs(bm):
            return {'CANCELLED'}
        op = bpy.ops.mesh.vert_connect
    elif domain == 'VERT':
        if obj.data.total_vert_sel != 2 or not _connect_path(context):
            return {'CANCELLED'}
        op = bpy.ops.mesh.vert_connect_path
    elif domain == 'EDGE' and cuts > 1:
        if not _multi_safe(bm, cuts) or not bpy.ops.axismeld.connect_edges.poll():
            return {'CANCELLED'}
        return bpy.ops.axismeld.connect_edges('EXEC_DEFAULT', False, cuts=cuts)
    else:
        op = bpy.ops.mesh.axismeld_connect_components
        return op('EXEC_DEFAULT', False, cuts=cuts) if op.poll() else {'CANCELLED'}
    return op('EXEC_DEFAULT', False) if op.poll() else {'CANCELLED'}


class AXISMELD_OT_connect_tool_commit(bpy.types.Operator):
    bl_idname = 'axismeld.connect_tool_commit'
    bl_label = 'Connect'
    bl_description = 'Connect a vertex path, diagonals within quads, opposite edges or adjacent faces'
    bl_options = {'INTERNAL', 'UNDO'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    method: EnumProperty(name='Connect Vertices', items=(
        ('PATH', 'Vertex Path', 'Connect two unconnected vertices along a path'),
        ('PAIRS', 'Within Faces', 'Connect selected opposite corners within convex quads')),
        default='PATH', options={'SKIP_SAVE'})
    cuts: IntProperty(name='Equal Cuts', min=1, max=32, default=1, options={'SKIP_SAVE'})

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
            result = _commit(ctx, domain, self.cuts, self.method)
            if 'FINISHED' not in result and domain == 'VERT' and self.method == 'PAIRS':
                self.report({'INFO'}, _text(ctx,
                    'Show the complete mesh. Select one unconnected diagonal per convex quad, with no extra vertices.',
                    '请显示完整网格，每个待切凸四边面只选一对未连接的对角点，不要多选其他点。'))
            elif 'FINISHED' not in result:
                self.report({'INFO'}, _text(ctx,
                    'Show the complete mesh. Select two unconnected vertices or one continuous quad strip.',
                    '请显示完整网格，选择两个未直接相连的点，或一条连续四边面带上的对边或面。'))
            return result


classes = (AXISMELD_OT_connect_tool_commit,)
