# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Straighten one open UV chain without changing the endpoints or unwrapping its shell."""
from collections import namedtuple
from itertools import pairwise
from math import atan2, degrees, dist, isfinite

from bpy.props import EnumProperty
from bpy.types import Operator
from mathutils import Vector

from axismeld.line_spacing import fractions
from . import can_edit, translate as t
from .geometry import apply, maps, uv_layout
from .planar_preview import Overlay, _arrow, _MAX_CORNERS
from .settings import CHAIN_SPACING


_Sample = namedtuple('_Sample', 'uv world_lengths stamp')


def _fan(mesh, loop, remaining, limit_error):
    """Only weld corners reachable through full shared UV edges, even at coincident splits."""
    found = {loop}
    if remaining < 1:
        raise ValueError(limit_error)
    queue = [loop]
    expanded = set()
    for corner in queue:
        for side in (corner, corner.link_loop_prev):
            segment = mesh.segment(side)
            # A radial fan can have many coincident faces. Traverse each side once per node.
            edge = side.edge, segment
            if edge in expanded:
                continue
            expanded.add(edge)
            for other in side.edge.link_loops:
                if other == side or mesh.segment(other) != segment:
                    continue
                neighbor = other if other.vert == loop.vert else other.link_loop_next
                if neighbor not in found:
                    if len(found) >= remaining:
                        raise ValueError(limit_error)
                    found.add(neighbor)
                    queue.append(neighbor)
    return queue


def _walk(context, neighbors, uv):
    error = t(context, 'Select one open UV chain with at least two edges',
              '请选择一条至少含两条边的开放 UV 边链')
    ends = [i for i, row in enumerate(neighbors) if len(row) == 1]
    if len(uv) < 3 or len(ends) != 2 or any(len(row) not in {1, 2} for row in neighbors):
        raise ValueError(error)
    if dist(uv[ends[0]], uv[ends[1]]) < 1.e-10:
        raise ValueError(t(context, 'The endpoints overlap', '边链两端重合'))
    # Orient the arrow consistently. Neither endpoint is inferred from selection order.
    path = [min(ends, key=uv.__getitem__)]
    previous = None
    while following := neighbors[path[-1]] - {previous}:
        previous = path[-1]
        path.append(following.pop())
    if len(path) != len(uv):
        raise ValueError(error)
    return path


def _capture(context):
    mesh = None
    selected = []
    limit_error = t(context, 'Select at most 65,536 corners', '请最多选择 65,536 个面角')
    for m in maps(context):
        if m.mode not in {'EDGE', 'VERTEX'}:
            raise ValueError(t(context, 'Use UV edge or vertex selection', '请使用 UV 边或点选择模式'))
        for face in m.faces:
            for loop in face.loops:
                if not m.vertex(loop):
                    continue
                if mesh is not None and mesh is not m:
                    raise ValueError(t(context, 'Select a chain on one mesh', '请只在一个网格上选择边链'))
                mesh = m
                selected.append(loop)
                if len(selected) > _MAX_CORNERS:
                    raise ValueError(limit_error)
    if not selected:
        raise ValueError(t(context, 'Select a UV chain', '请先选择 UV 边链'))

    nodes, groups, uv = {}, [], []
    for corner in selected:
        if corner in nodes:
            continue
        group = _fan(mesh, corner, _MAX_CORNERS - len(nodes), limit_error)
        for loop in group:
            nodes[loop] = len(groups)
        groups.append(group)
        uv.append(tuple(mesh.co(corner)))
    if not all(isfinite(x) for point in uv for x in point):
        raise ValueError(t(context, 'Invalid UV coordinate', 'UV 坐标无效'))
    neighbors = [set() for _ in groups]
    for loop in selected:
        if mesh.edge(loop):
            a, b = nodes[loop], nodes[loop.link_loop_next]
            neighbors[a].add(b)
            neighbors[b].add(a)
    path = _walk(context, neighbors, uv)
    groups = [groups[i] for i in path]
    visible = {face: i for i, face in enumerate(mesh.faces)}
    for group in groups[1:-1]:
        if any(loop.face not in visible for loop in group):
            raise ValueError(t(context, 'Reveal connected faces first', '请先显示与边链相连的面'))
        if any(loop[mesh.layer].pin_uv for loop in group):
            raise ValueError(t(context, 'Unpin the inner UVs first', '请先取消中间 UV 点的固定'))

    # No BMesh, RNA or view references survive the dialog invocation.
    matrix = mesh.obj.matrix_world
    world = matrix.to_3x3()
    verts = [group[0].vert for group in groups]
    lengths = tuple((world @ (b.co - a.co)).length for a, b in pairwise(verts))
    corners = tuple(tuple((visible.get(loop.face), loop.vert.index, loop.edge.index, loop[mesh.layer].pin_uv,
                           mesh.vertex(loop), mesh.edge(loop)) for loop in group) for group in groups)
    stamp = (mesh.obj.session_uid, mesh.obj.data.session_uid, uv_layout(mesh), mesh.sync, mesh.mode, mesh.sticky,
             tuple(map(tuple, matrix)), tuple(tuple(v.co) for v in verts), corners)
    return _Sample(tuple(uv[i] for i in path), lengths, stamp), mesh, groups


def _coordinates(context, sample, spacing):
    points = sample.uv
    lengths = None
    if spacing == 'UV':
        lengths = tuple(dist(a, b) for a, b in pairwise(points))
    elif spacing == 'WORLD':
        lengths = sample.world_lengths
    elif spacing != 'EVEN':
        raise ValueError(t(context, 'Unknown spacing mode', '无法识别的间距模式'))
    try:
        steps = fractions(len(points), lengths)
    except ValueError as exc:
        raise ValueError(t(context, 'Invalid edge length. Try Even spacing', '边长无效，请尝试等间距')) from exc
    (u, v), (x, y) = points[0], points[-1]
    result = [points[0]]
    for step in steps[1:-1]:
        # Preview at the same float precision as the destination UV layer.
        result.append(tuple(Vector((u + step * (x - u), v + step * (y - v)))))
    result.append(points[-1])
    if any(a == b for a, b in pairwise(result)):
        raise ValueError(t(context, 'Spacing too small for the UV layer', '间隔过小，UV 点会重合'))
    return result


def _commit(context, mesh, groups, points):
    changes, original = [], []
    for group, point in zip(groups[1:-1], points[1:-1], strict=True):
        for loop in group:
            uv = tuple(mesh.co(loop))
            if uv != point:
                changes.append((mesh, loop, point))
                original.append((loop, uv))
    if not changes:
        raise ValueError(t(context, 'UVs already in place', 'UV 点已位于目标位置'))
    try:
        return apply(context, changes)
    except Exception:
        # The operator will not push an undo step if the host rejected a write or update.
        for loop, uv in original:
            loop[mesh.layer].uv = uv
        mesh.update()
        raise


class Preview(Overlay):
    def __init__(self, context, sample, owner):
        super().__init__(context)
        self.sample = sample
        self.spacing = None
        self.update(context, owner)
        self.show()

    def update(self, context, owner):
        spacing = owner.spacing
        if self.spacing == spacing or self.sample is None:
            return False
        self.spacing = spacing
        self.lines, self.arrow, self.error = [], (), ''
        try:
            points = _coordinates(context, self.sample, spacing)
        except ValueError as exc:
            self.error = str(exc)
        else:
            a, b = points[0], points[-1]
            self.lines.extend((a, b))
            self.arrow = _arrow(self.lines)
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = dist(a, b)
            angle = degrees(atan2(dy, dx))
            for i, (u, v) in enumerate(points):
                k = .035 if i in {0, len(points) - 1} else .018
                self.lines.extend(((u - k * dy, v + k * dx), (u + k * dy, v - k * dx)))
            self.direction = t(context, f'{len(points)} UVs · Fixed ends', f'{len(points)} 个 UV 点 · 固定两端')
            self.direction += f'   {angle:.1f}°'
            gaps = [dist(a, b) for a, b in pairwise(points)]
            self.measure = t(context, 'Spacing', '间距') + f'  {min(gaps):.5g} – {max(gaps):.5g}'
            self.measure += t(context, '   Span', '   跨度') + f'  {length:.5g}'
        context.area.tag_redraw()
        return True

    def close(self, context):
        self.sample = None
        super().close(context)


class UV_OT_axismeld_uv_straight_chain(Operator):
    bl_idname = 'uv.axismeld_uv_straight_chain'
    bl_label = 'Straighten Chain'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'UNDO'}

    spacing: EnumProperty(name='Spacing', items=[(key, en, '') for key, en, _ in CHAIN_SPACING],
                          default='EVEN', options={'SKIP_SAVE'}, translation_context='AxisMeldUV')

    @classmethod
    def poll(cls, context):
        return can_edit(context)

    @classmethod
    def description(cls, context, properties):
        return t(context, 'Preview one open UV chain between its two fixed endpoints',
                 '选择一条开放 UV 边链，固定两端并预览拉直效果')

    def invoke(self, context, event):
        try:
            sample = _capture(context)[0]
        except ValueError as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        self._preview = Preview(context, sample, self)
        try:
            result = context.window_manager.invoke_props_dialog(
                self, width=330, title=t(context, self.bl_label, '拉直边链'),
                confirm_text=t(context, 'Apply', '应用'), translate=False)
        except Exception:
            self.cancel(context)
            raise
        if 'RUNNING_MODAL' not in result:
            self.cancel(context)
        return result

    def check(self, context):
        return self._preview.update(context, self)

    def draw(self, context):
        self.layout.prop(self, 'spacing', expand=True, text='')
        preview = self._preview
        if not preview.sample:
            self.layout.label(text=t(context, 'Reopen this tool', '请重新打开此工具'), translate=False)
        elif preview.error:
            self.layout.label(text=preview.error, icon='ERROR', translate=False)
        else:
            self.layout.label(text=preview.direction, translate=False)
            self.layout.label(text=preview.measure, translate=False)

    def cancel(self, context):
        self._preview.close(context)

    def execute(self, context):
        preview = getattr(self, '_preview', None)
        changed = t(context, 'Chain changed. Reopen this tool', '边链已变化，请重新打开此工具')
        try:
            if preview and not preview.active(context, self):
                raise ValueError(changed)
            sample, mesh, groups = _capture(context)
            if preview and sample != preview.sample:
                raise ValueError(changed)
            points = _coordinates(context, sample, self.spacing)
            return _commit(context, mesh, groups, points)
        except (ValueError, RuntimeError, ReferenceError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        finally:
            if preview:
                self.cancel(context)
