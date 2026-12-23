# SPDX-License-Identifier: GPL-2.0-or-later
"""Position-only surface patches from matched clamped polynomial boundaries."""
from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty
from mathutils import Vector

from . import surface_boundary, surface_loft


_MODES = {
    'SQUARE': ('Four-Curve Coons Patch', '四边界位置插值曲面', 4),
    'BIRAIL1': ('Birail with One Scaled Profile', '双轨等比扫掠（单截面）', 3),
    'BIRAIL2': ('Parallel-Chord Birail with Two Profiles', '平行弦双轨（双截面）', 4),
    'BIRAIL3': ('Multi-Profile Birail on Linear Rails', '折线双轨（多截面）', 5),
}


class _Problem(ValueError):
    pass


def _sources(context, mode):
    view = context.space_data
    if (context.mode != 'OBJECT' or not view or view.type != 'VIEW_3D' or view.local_view or
            not view.show_object_viewport_surf or not view.show_object_select_surf or
            not context.scene.is_editable or not context.collection or not context.collection.is_editable):
        raise _Problem('Use Object mode with a writable collection and visible, selectable surfaces',
                       '请在物体模式使用可写集合，并允许显示和选择曲面')
    selected = tuple(context.selected_objects)
    active = context.view_layer.objects.active
    count = _MODES[mode][2]
    if not (5 <= len(selected) <= 66 if mode == 'BIRAIL3' else len(selected) == count):
        if mode == 'SQUARE':
            raise _Problem('Select four connected sides, making the first side active',
                           '选择四条首尾相接的边界，首边设为活动项')
        n = '3+' if mode == 'BIRAIL3' else str(count - 2)
        raise _Problem(f'Select two rails and {n} profiles, making the first profile active',
                       f'选择两条轨道和 {n} 条截面，首截面设为活动项')
    if (active not in selected or active != context.active_object or
            any(o.type != 'CURVE' or not o.visible_get(view_layer=context.view_layer, viewport=view)
                for o in selected)):
        raise _Problem('Select visible curves only, with the first profile active',
                       '只能选择可见曲线，并将首截面设为活动项')
    return (active, *sorted((o for o in selected if o != active), key=lambda o: o.session_uid))


def _available(context, mode):
    try:
        _sources(context, mode)
        return True
    except _Problem:
        return False


COMMAND_POLLS = {}
for _mode in _MODES:
    _body = 'surface.' + _mode.lower()
    COMMAND_POLLS[_body] = COMMAND_POLLS[_body + '.options'] = lambda context, mode=_mode: _available(context, mode)


def _read(context, mode):
    sources = _sources(context, mode)
    edges = []
    for obj in sources:
        edge = surface_boundary._edge(obj)
        if not edge or edge[0] > 6 or len(edge[1]) > 64 or any(w != 1 for _, w in edge[1]):
            raise _Problem(f'{obj.name}: expected one static open Poly or clamped NURBS (unit weights, 2–64 points)',
                           f'{obj.name} 需要单条静态开放折线或端点夹持 NURBS，权重为 1，2–64 点')
        edges.append((edge[0], tuple(xyz for xyz, _ in edge[1])))
    stamp = (context.scene.session_uid, context.collection.session_uid,
             context.view_layer.active_layer_collection.as_pointer(),
             tuple((o.session_uid, o.data.session_uid) for o in sources), tuple(edges))
    return sources, stamp


def _split(edges):
    order, a = edges[0]
    rails = {}
    profiles = []
    for k, p in edges[1:]:
        hits = [(side, rev) for side in (0, -1) for rev in (0, -1) if a[side] == p[rev]]
        if not hits:
            if k != order or len(p) != len(a):
                raise _Problem('Profiles must match the active profile in order and point count',
                               '所有截面的阶数及点数须与活动截面相同')
            profiles.append(p)
            continue
        if len(hits) != 1 or hits[0][0] in rails:
            raise _Problem('Ambiguous rail ends at the active profile', '活动截面端点连接了多条候选轨道')
        side, rev = hits[0]
        rails[side] = k, p[::-1] if rev else p
    if len(rails) != 2:
        raise _Problem('Each active profile endpoint must match exactly one rail endpoint',
                       '活动截面两端须分别与一条轨道的端点精确重合')
    k, left = rails[0]
    other, right = rails[-1]
    if k != other or len(left) != len(right):
        raise _Problem('Rails must have matching order and point count', '两条轨道的阶数和点数须相同')
    return order, a, k, left, right, profiles


def _stations(count, order):
    # Greville abscissae reproduce the linear parameter in the open uniform basis.
    degree = order - 1
    spans = count - degree
    return tuple(sum(min(spans, max(0, i + j - degree)) for j in range(1, order)) /
                 (degree * spans) for i in range(count))


def _profiles(mode, a, left, right, profiles):
    last = len(left) - 1
    anchors = {0: a}
    for p in profiles:
        hits = []
        for j in (range(1, last + 1) if mode == 'BIRAIL3' else (last,)):
            if (p[0], p[-1]) == (left[j], right[j]):
                hits.append((j, p))
            if (p[-1], p[0]) == (left[j], right[j]):
                hits.append((j, p[::-1]))
        if len(hits) != 1 or hits[0][0] in anchors:
            raise _Problem('Each profile must connect one unique pair of corresponding rail stations',
                           '每条截面须精确连接两轨同序节点，且不能有重叠截面')
        j, oriented = hits[0]
        anchors[j] = oriented
    if mode != 'BIRAIL1' and last not in anchors:
        raise _Problem('A final profile must connect the far rail ends', '末截面须连接两轨的另一端')
    return anchors


def _regular(rows):
    x = (rows[0][-1] - rows[0][0]).normalized()
    z = x.cross(rows[-1][0] - rows[0][0]).normalized()
    y = z.cross(x)
    # With positive forward components, all pairwise projected determinants have
    # the same sign iff the product of any two reciprocal slopes stays below one.
    limits = []
    for lines, along, across in ((rows, x, y), (zip(*rows), y, x)):
        slopes = []
        for line in lines:
            for p, q in zip(line, line[1:]):
                d = q - p
                length = d.length
                if not isfinite(length) or not d.dot(along) > 1e-6 * length:
                    return False
                slopes.append(d.dot(across) / d.dot(along))
        limits.append((min(slopes), max(slopes)))
    return all(a * b < 1 - 1e-5 for a in limits[0] for b in limits[1])


def _net(edges, mode, flip):
    order, first, k, left, right, profiles = _split(edges)
    if mode == 'BIRAIL3' and k != 2:
        raise _Problem('Three or more profiles require Poly or linear NURBS rails',
                       '多截面双轨只支持折线或一次 NURBS 轨道')
    anchors = _profiles(mode, first, left, right, profiles)
    left, right = tuple(map(Vector, left)), tuple(map(Vector, right))
    widths = tuple(b - a for a, b in zip(left, right))
    if mode != 'SQUARE':
        axis = widths[0].normalized()
        if any(not d.dot(axis) > 0 or not d.cross(axis).length <= 1e-6 * d.length for d in widths):
            raise _Problem('Corresponding rail chords must be parallel and point the same way',
                           '两轨同序控制点之间的连线须平行同向')
    u = _stations(len(first), order)
    v = _stations(len(left), k)
    # A profile's residual above its chord vanishes at both ends. Blending
    # these residuals over the rail chord gives the position-only Coons net.
    offsets = {j: tuple((Vector(p) - left[j]) - widths[j] * t for t, p in zip(u, profile))
               for j, profile in anchors.items()}
    rows = []
    for j, t in enumerate(v):
        if j in anchors:
            row = tuple(map(Vector, anchors[j]))
        else:
            if mode == 'BIRAIL1':
                scale = widths[j].length / widths[0].length
                residuals = (d * scale for d in offsets[0])
            else:
                prev = max(i for i in anchors if i < j)
                nxt = min(i for i in anchors if i > j)
                f = (t - v[prev]) / (v[nxt] - v[prev])
                residuals = (a.lerp(b, f) for a, b in zip(offsets[prev], offsets[nxt]))
            inner = tuple(left[j] + widths[j] * s + d for s, d in zip(u, residuals))
            row = (left[j], *inner[1:-1], right[j])
        rows.append(row)
    if not _regular(rows):
        raise _Problem('Cannot establish a consistent projection. Check crossings, folds or collapsed spans',
                       '控制网投影方向不一致，请检查交叉、折返或塌陷跨度')
    return order, k, tuple(tuple((tuple(p), 1.0) for p in (row[::-1] if flip else row)) for row in rows)


class CURVE_OT_axismeld_surface_rails(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_rails'
    bl_label = 'Surface from Boundary Curves'
    bl_options = {'INTERNAL', 'UNDO'}

    mode: EnumProperty(items=tuple((key, item[0], '') for key, item in _MODES.items()),
                       options={'SKIP_SAVE', 'HIDDEN'})
    show_options: BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})
    flip: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and getattr(context.space_data, 'type', '') == 'VIEW_3D'

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        from . import menubar_runtime as runtime
        from bl_ui.space_axismeld_layout import _t
        self._source = runtime.source_token(context)
        try:
            _, self._state = _read(context, self.mode)
        except _Problem as error:
            self.report({'WARNING'}, _t(context, *error.args))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, *_MODES[self.mode][:2]), width=395, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        self.layout.label(text=_t(context, 'Active curve is the first profile. Keep all sources.',
                                  '活动曲线为首截面，保留全部源曲线。'), translate=False)
        self.layout.prop(self, 'flip', text=_t(context, 'Reverse Surface Normal', '反转曲面法线'), translate=False)

    def execute(self, context):
        if not self.show_options:
            return self._create(context)
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            return self._create(bpy.context)

    def _create(self, context):
        from bl_ui.space_axismeld_layout import _t
        try:
            sources, stamp = _read(context, self.mode)
            if self.show_options and stamp != getattr(self, '_state', None):
                raise _Problem('Inputs changed. Reopen the options', '输入已变化，请重新打开选项')
            if any(o.mode == 'EDIT' or (o.type == 'SURFACE' and o.select_get(view_layer=context.view_layer))
                   for o in context.view_layer.objects):
                raise _Problem('Leave Edit mode and deselect other surfaces', '请退出编辑模式并取消其他曲面选择')
            order, k, rows = _net(stamp[-1], self.mode, self.flip)
        except _Problem as error:
            self.report({'WARNING'}, _t(context, *error.args))
            return {'CANCELLED'}
        return surface_loft.build_rows(self, context, (sources, (order, True), rows),
                                       _MODES[self.mode][0], v_order=k)


classes = (CURVE_OT_axismeld_surface_rails,)
