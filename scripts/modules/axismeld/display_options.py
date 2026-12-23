# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Viewport-local grid settings and a one-shot mesh statistics comparison."""

import bpy
from bpy.props import BoolProperty

from .custom_axis import text

_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _allowed(context):
    return (getattr(context.space_data, 'type', '') == 'VIEW_3D' and
            getattr(context.region, 'type', '') == 'WINDOW')


def _counts(mesh):
    faces = len(mesh.polygons)
    return len(mesh.vertices), len(mesh.edges), faces, len(mesh.loops) - 2 * faces


def _snapshot(context):
    obj = context.active_object
    if not obj or obj.type != 'MESH' or not obj.visible_get(viewport=context.space_data):
        return '', (), text(context, 'No visible active mesh', '没有可见的活动网格')
    name = obj.name
    if obj.mode == 'EDIT':
        import bmesh
        bm = bmesh.from_edit_mesh(obj.data)
        counts = len(bm.verts), len(bm.edges), len(bm.faces), None
        return name, ((text(context, 'Edit mesh', '编辑网格'), counts),), text(
            context, 'Edit mode shows the editable mesh only.', '编辑模式仅列当前可编辑网格。')
    rows = [(text(context, 'Original', '原网格'), _counts(obj.data))]
    if obj.mode != 'OBJECT':
        return name, rows, text(context, 'Compare in Object Mode.', '请在物体模式下对比。')
    try:
        evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
        if evaluated.is_evaluated and isinstance(evaluated.data, bpy.types.Mesh):
            rows.append((text(context, 'Evaluated', '求值网格'), _counts(evaluated.data)))
    except _ERRORS:
        pass
    note = '' if len(rows) == 2 else text(context, 'Evaluated mesh unavailable.', '求值网格不可用。')
    return name, rows, note


def _grid(layout, context, view, scene):
    overlay = view.overlay
    row = layout.row()
    row.prop(overlay, 'show_floor', text=text(context, 'Floor', '地面网格'), translate=False)
    ortho = row.row()
    ortho.active = bool(view.region_quadviews or
                        (view.region_3d.is_orthographic_side_view and not view.region_3d.is_perspective))
    ortho.prop(overlay, 'show_ortho_grid', text=text(context, 'Ortho Grid', '正交网格'), translate=False)
    layout.prop(overlay, 'grid_scale', text=text(context, 'Grid Scale', '网格间距倍率'), translate=False)
    units = scene.unit_settings.system != 'NONE'
    sub = layout.row()
    sub.active = not units
    sub.prop(overlay, 'grid_subdivisions', text=text(context, 'Subdivisions', '细分'), translate=False)
    if units:
        layout.label(text=text(context, 'Scene units control subdivisions.', '场景单位控制细分。'),
                     icon='INFO', translate=False)
    row = layout.row(align=True)
    row.label(text=text(context, 'Axes', '坐标轴'), translate=False)
    for axis in 'xyz':
        row.prop(overlay, 'show_axis_' + axis, text=axis.upper(), toggle=True, translate=False)


def _statistics(layout, context, overlay, snapshot):
    layout.prop(overlay, 'show_stats', text=text(context, 'Viewport Statistics', '视图统计'), translate=False)
    name, rows, note = snapshot
    if rows:
        layout.label(text=name, icon='MESH_DATA', translate=False)
        grid = layout.grid_flow(columns=1 + len(rows), even_columns=True, row_major=True)
        grid.label(text=text(context, 'At Open', '打开时'), translate=False)
        for label, _ in rows:
            grid.label(text=label, translate=False)
        for i, (en, zh) in enumerate((('Vertices', '顶点'), ('Edges', '边'), ('Faces', '面'),
                                      ('Triangles', '三角形'))):
            if rows[0][1][i] is None:
                continue
            grid.label(text=text(context, en, zh), translate=False)
            for _, counts in rows:
                grid.label(text=f'{counts[i]:,}', translate=False)
        layout.label(text=text(context, 'Includes hidden elements. Excludes instances.',
                               '含隐藏元素，不展开实例。'), translate=False)
        layout.label(text=text(context, 'This snapshot does not change the HUD source.',
                               '此快照不改变视图统计来源。'), translate=False)
    if note:
        layout.label(text=note, icon='INFO', translate=False)


class VIEW3D_OT_axismeld_display_options(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_display_options'
    bl_label = 'Viewport Display Options'
    bl_options = {'INTERNAL'}

    poly_count: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    def _resolve(self, context):
        from .menubar_runtime import _from_token
        source = _from_token(context, getattr(self, '_token', ''), True)
        if source and source.area.spaces.active.as_pointer() == self._space:
            return source
        return None

    def invoke(self, context, event):
        from .menubar_runtime import source_token
        if not _allowed(context):
            return {'CANCELLED'}
        self._token = source_token(context)
        self._space = context.space_data.as_pointer()
        if not self._resolve(context):
            return {'CANCELLED'}
        if self.poly_count:
            try:
                self._snapshot = _snapshot(context)
            except _ERRORS:
                self._snapshot = ('', (), text(context, 'Mesh counts unavailable.', '网格统计不可用。'))
        return context.window_manager.invoke_popup(self, width=350 if self.poly_count else 285)

    def execute(self, context):
        return {'FINISHED'} if self._resolve(context) else {'CANCELLED'}

    def draw(self, context):
        source = self._resolve(context)
        layout = self.layout
        if not source:
            layout.label(text=text(context, 'Source view changed.', '来源视图已改变。'), translate=False)
            return
        view = source.area.spaces.active
        title = (text(context, 'Poly Count', '多边形计数') if self.poly_count else
                 text(context, 'Grid Options', '网格选项'))
        layout.label(text=title, translate=False)
        if not view.overlay.show_overlays:
            layout.label(text=text(context, 'Overlays are off.', '叠加层已关闭。'), icon='INFO', translate=False)
        if self.poly_count:
            _statistics(layout, context, view.overlay, self._snapshot)
        else:
            _grid(layout, context, view, source.scene)


COMMAND_POLLS = {'display.grid.options': _allowed, 'display.hud_poly_count.options': _allowed}
classes = (VIEW3D_OT_axismeld_display_options,)
