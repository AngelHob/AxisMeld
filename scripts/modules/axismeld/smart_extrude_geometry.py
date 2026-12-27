# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Immutable edit input and isolated Exact Boolean for Smart Extrude."""

from contextlib import contextmanager
from math import isfinite, radians, tan

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from .custom_axis import text


_CAP = 'axm_sweep_cap'
PARAMS = ('distance', 'offset_x', 'offset_y', 'scale', 'rotation', 'tilt_x', 'tilt_y')


def _require(ok, en, zh):
    if not ok:
        raise ValueError(text(bpy.context, en, zh))


def _check_sculpt_grids(mesh):
    _require(getattr(mesh, 'axismeld_has_sculpt_grids', None) is False,
             'Cannot safely replace mesh with unchecked or existing sculpt grid data',
             '检测到多级雕刻网格数据或无法核实，不能安全替换网格')


def _target(context):
    ob = context.edit_object
    _require(ob and context.mode == 'EDIT_MESH' and len(context.objects_in_mode) == 1,
             'Edit a single mesh', '请单独编辑一个网格')
    mesh = ob.data
    _check_sculpt_grids(mesh)
    _require(getattr(bpy.app, 'axismeld_exact_boolean', False),
             'Exact Boolean unavailable', '当前版本没有精确布尔求解器')
    _require(mesh.users == 1 and len(ob.users_scene) == 1 and ob.visible_get() and
             context.scene.is_editable and not any(child.parent_type in {'VERTEX', 'VERTEX_3'}
                                                   for child in ob.children) and
             all(id_.is_editable and not id_.override_library and not id_.animation_data
                 for id_ in (mesh, ob)) and not (mesh.shape_keys or ob.modifiers or ob.vertex_groups
                                                 or ob.constraints or mesh.has_custom_normals),
             'Use a local single-user static mesh without keys, modifiers, weights or custom normals',
             '仅支持独占的本地静态网格，请检查形态键、修改器、权重、自定义法线和动画')
    matrix = ob.matrix_world
    _require(all(isfinite(x) for row in matrix for x in row) and abs(matrix.determinant()) > 1e-12,
             'Object transform is singular', '物体变换不可逆')
    return (ob.session_uid, mesh.session_uid, tuple(tuple(r) for r in matrix),
            tuple(s.material.session_uid if s.material else 0 for s in ob.material_slots),
            tuple(context.tool_settings.mesh_select_mode), mesh.uv_layers.active_index)


def _separated_at_edge(a, b):
    """Prove a false BVH hit without dismissing other contacts between neighbors."""
    edge = next((edge for edge in a.edges if b in edge.link_faces), None)
    if edge is None:
        return False

    # Only reached for reported contacts. Use exact signs of the stored floats,
    # not a scene-wide epsilon that could hide a real crossing on a thin wall.
    from fractions import Fraction

    def point(v):
        return tuple(Fraction(x) for x in v.co)

    ends = set(edge.verts)
    start, end = map(point, edge.verts)
    left = [point(v) for v in a.verts if v not in ends]
    right = [point(v) for v in b.verts if v not in ends]
    for i, j in ((0, 1), (0, 2), (1, 2)):
        dx, dy = end[i] - start[i], end[j] - start[j]
        if not dx and not dy:
            continue

        def side(p):
            return dx * (p[j] - start[j]) - dy * (p[i] - start[i])

        # A separating projection for every non-edge vertex also separates
        # every triangle, even when the polygon is non-planar.
        if ((all(side(p) > 0 for p in left) and all(side(p) < 0 for p in right)) or
                (all(side(p) < 0 for p in left) and all(side(p) > 0 for p in right))):
            return True
    return False


def _has_intersection(bm):
    bm.faces.index_update()
    tree = BVHTree.FromBMesh(bm)
    pairs = tree.overlap(tree)
    if not pairs:
        return False
    bm.faces.ensure_lookup_table()
    checked = set()
    for a, b in pairs:
        if a == b or (b, a) in checked:
            continue
        if not _separated_at_edge(bm.faces[a], bm.faces[b]):
            return True
        checked.add((a, b))
    return False


def _closed(bm):
    _require(bm.faces and all(v.is_manifold for v in bm.verts) and
             all(e.is_contiguous and e.calc_length() > 0 for e in bm.edges) and
             all(f.calc_area() > 0 for f in bm.faces),
             'Need a nonempty, closed, consistently wound solid', '需非空、封闭且朝向一致的实体')
    _require(not _has_intersection(bm),
             'Intersecting faces in solid or sweep', '实体或扫掠体中有相交的面')
    # A globally positive volume could hide a second, inverted shell.
    remaining = set(bm.faces)
    while remaining:
        seed = remaining.pop()
        origin = seed.verts[0].co
        stack = [seed]
        volume = 0.0
        while stack:
            face = stack.pop()
            volume += face.calc_area() * (face.verts[0].co - origin).dot(face.normal)
            for edge in face.edges:
                for other in edge.link_faces:
                    if other in remaining:
                        remaining.remove(other)
                        stack.append(other)
        _require(volume > 0, 'Check outward normals on each shell', '请确保每个壳体的法线均朝外')


def _stamp(bm):
    layers = bm.loops.layers.uv.values()
    verts = {v: i for i, v in enumerate(bm.verts)}
    return (tuple(bm.loops.layers.uv.keys()),
            tuple((tuple(v.co), v.select, v.hide) for v in verts),
            tuple((verts[e.verts[0]], verts[e.verts[1]], e.seam, e.smooth, e.select, e.hide)
                  for e in bm.edges),
            tuple((f.select, f.hide, f.smooth, f.material_index, f == bm.faces.active,
                   tuple((verts[l.vert], tuple((tuple(l[u].uv), l[u].pin_uv) for u in layers))
                         for l in f.loops)) for f in bm.faces))


@contextmanager
def _mesh(bm, slots=()):
    mesh = bpy.data.meshes.new('.AxisMeldSweep')
    try:
        bm.to_mesh(mesh)
        for mat in slots:
            mesh.materials.append(mat)
        yield mesh
    finally:
        bpy.data.meshes.remove(mesh)


@contextmanager
def _scene():
    scene = bpy.data.scenes.new('.AxisMeldSweep')
    objects = []

    def link(mesh):
        ob = bpy.data.objects.new('.AxisMeldSweep', mesh)
        objects.append(ob)
        scene.collection.objects.link(ob)
        return ob

    try:
        yield scene, link
    finally:
        for ob in objects:
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.scenes.remove(scene)


def _boolean(context, solid, sweep, slots, positive):
    with _mesh(solid, slots) as base, _mesh(sweep, slots) as cutter, _scene() as (scene, link):
        ob = link(base)
        mod = ob.modifiers.new('Sweep', 'BOOLEAN')
        mod.solver = 'EXACT'
        mod.operation = 'UNION' if positive else 'DIFFERENCE'
        mod.material_mode = 'INDEX'
        mod.object = link(cutter)
        with context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
            dg = context.evaluated_depsgraph_get()
            evaluated = ob.evaluated_get(dg)
            result = bmesh.new()
            result.from_mesh(evaluated.data)
    result.normal_update()
    _closed(result)
    # A failed modifier can silently return the input.
    _require((result.calc_volume(signed=True) - solid.calc_volume(signed=True)) *
             (1 if positive else -1) > 0,
             'Boolean did not change the solid', '布尔求解没有产生有效体积变化')
    return result


def _patch(source):
    patch = source.copy()
    bmesh.ops.delete(patch, geom=[f for f in patch.faces if not f.select], context='FACES')
    _require(patch.faces and any(e.is_boundary for e in patch.edges) and
             all(sum(e.is_boundary for e in v.link_edges) in (0, 2) for v in patch.verts),
             'Select faces with simple boundaries', '请选择边界不分叉的面')
    return patch


def _wall_uv(face, old, layers):
    # Extrusion initially gives each side two identical UV pairs. Extend the
    # source edge perpendicular to itself, matching its own UV/world density.
    edge = next(l for l in face.loops if l.vert in old and l.link_loop_next.vert in old)
    other = edge.link_loop_next
    for layer in layers:
        uv = other[layer].uv - edge[layer].uv
        across = Vector((-uv.y, uv.x)) / edge.edge.calc_length()
        if not across.length_squared:
            continue
        for start, end in ((edge, edge.link_loop_prev), (other, other.link_loop_next)):
            end[layer].uv = start[layer].uv + across * (end.vert.co - start.vert.co).length


def _sweep(patch, transform, positive, crossing, eps):
    bm = patch.copy()
    if crossing:
        # bmesh bisect interpolates each loop layer separately, including UV seams.
        bmesh.ops.bisect_plane(bm, geom=[*bm.verts, *bm.edges, *bm.faces],
                               plane_co=(0, 0, -transform[2][3]),
                               plane_no=transform[2].xyz.normalized(),
                               dist=eps, clear_inner=positive, clear_outer=not positive)
    tag = bm.faces.layers.int.new(_CAP)
    for f in bm.faces:
        f[tag] = 1
    originals = set(bm.faces)
    old = set(bm.verts)
    geom = bmesh.ops.extrude_face_region(bm, geom=[*bm.faces, *bm.edges, *bm.verts],
                                        use_keep_orig=True)['geom']
    weld = {}
    for v in geom:
        if isinstance(v, bmesh.types.BMVert):
            co = transform @ v.co
            if crossing and abs(co.z) <= eps * 2:
                weld[v] = next(e.other_vert(v) for e in v.link_edges if e.other_vert(v) in old)
            else:
                v.co = co
    for f in bm.faces:
        if f in originals:
            f[tag] = 0
        elif any(v in old for v in f.verts):
            f[tag] = 2
            _wall_uv(f, old, bm.loops.layers.uv.values())
    if weld:
        bmesh.ops.weld_verts(bm, targetmap=weld)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.normal_update()
    _closed(bm)
    return bm


def _check_layers(bm):
    allowed = {*(bm.loops.layers.uv.keys()), *('.pn.' + k for k in bm.loops.layers.uv.keys()),
               'position', '.edge_verts', '.corner_vert', '.corner_edge', 'material_index',
               'sharp_face', 'sharp_edge', 'uv_seam', '.select_vert', '.select_edge', '.select_poly',
               '.uv_select_vert', '.uv_select_edge', '.uv_select_face'}
    with _mesh(bm) as mesh:
        _check_sculpt_grids(mesh)
        unknown = set(mesh.attributes.keys()) - allowed
        _require(not unknown, f'Unsupported attributes: {sorted(unknown)}',
                 f'暂不支持的属性：{sorted(unknown)}')


class Session:
    """The only write to the live edit mesh is in commit()."""

    def __init__(self, context):
        self.target = _target(context)
        ob = context.edit_object
        live = bmesh.from_edit_mesh(ob.data)
        _require(not any(e.hide for seq in (live.verts, live.edges, live.faces) for e in seq),
                 'Reveal hidden geometry first', '请先显示隐藏的几何体')
        self.original = live.copy()
        _check_layers(self.original)
        self.stamp = _stamp(live)
        self.world = ob.matrix_world.copy()
        self.slots = tuple(ob.data.materials)
        self.base = live.copy()
        self.base.normal_update()
        _closed(self.base)
        selected = [f for f in self.base.faces if f.select]
        _require(selected, 'Select faces first', '请先选择面')
        face = next((f for f in selected if f == self.base.faces.active), selected[0])
        linear = self.world.to_3x3()
        normal = (linear.inverted().transposed() @ face.normal).normalized()
        x = (linear @ (face.verts[1].co - face.verts[0].co)).normalized()
        y = normal.cross(x).normalized()
        if linear.determinant() < 0:
            y.negate()
        vertices = {v for f in selected for v in f.verts}
        center = sum((v.co for v in vertices), Vector()) / len(vertices)
        local = Matrix((x, y, normal)).to_4x4() @ linear.to_4x4() @ Matrix.Translation(-center)
        self.inverse = local.inverted()
        source = [(v, v.co.copy()) for v in self.base.verts]
        self.base.transform(local)
        self.base.normal_update()
        self.size = max(v.co.length for v in vertices)
        self.eps = self.size * 1e-6
        _require(all(f.normal.z > 0.99999 for f in selected) and
                 all(abs(v.co.z) <= self.eps for v in vertices),
                 'Selected faces must be coplanar and face the same way', '请选择共面同向的面')
        for v in vertices:
            v.co.z = 0
        # Exact Boolean passes untouched coordinates through. Preserve their
        # original bits instead of round-tripping remote shells through a matrix.
        self.fixed = {tuple(v.co): point for v, point in source}
        _require(len(self.fixed) == len(source),
                 'Coincident vertices or insufficient precision', '存在重合顶点或坐标精度不足')
        self.patch = _patch(self.base)
        self.last = self.result = None

    def solve(self, context, params):
        if _target(context) != self.target:
            raise ValueError(text(context, 'Edit target changed', '编辑目标已更改'))
        if params == self.last:
            return self.result
        d, dx, dy, scale, rot, tx, ty = params
        _require(all(isfinite(v) for v in params) and 1e-5 < scale < 1e5 and
                 max(abs(d), abs(dx), abs(dy)) <= self.size * 1e6 and
                 max(abs(tx), abs(ty)) < radians(89) and abs(rot) < radians(179),
                 'Depth, offset, scale or angle out of range', '深度、偏移、缩放或角度超出范围')
        transform = Matrix.Rotation(rot, 4, 'Z') @ Matrix.Diagonal((scale, scale, 1.0, 1.0))
        transform.translation = dx, dy, d
        transform[2][0], transform[2][1] = -tan(ty), tan(tx)
        heights = [(transform @ v.co).z for v in self.patch.verts]
        sides = [sign for sign in (True, False) if
                 (max(heights) > self.eps if sign else min(heights) < -self.eps)]
        _require(sides, 'Depth is too small', '深度过小')
        crossing = min(heights) <= self.eps and max(heights) >= -self.eps
        _require(not crossing or (not dx and not dy and not rot and scale == 1),
                 'Reset shift, spin and scale before tilting across the base',
                 '倾斜跨过原面前，请先复位平移、旋转和缩放')
        result = self.base
        for positive in sides:
            sweep = _sweep(self.patch, transform, positive, crossing, self.eps)
            result = _boolean(context, result, sweep, self.slots, positive)
        tag = result.faces.layers.int.get(_CAP)
        for seq in (result.faces, result.edges, result.verts):
            for elem in seq:
                elem.select = False
        result.faces.active = None
        result.select_history.clear()
        edges = set()
        if tag:
            for f in result.faces:
                if f[tag]:
                    edges.update(f.edges)
                if f[tag] == 1:
                    f.select_set(True)
                    result.faces.active = f
            result.faces.layers.int.remove(tag)
        _require(result.loops.layers.uv.keys() == self.base.loops.layers.uv.keys() and
                 all(0 <= f.material_index < max(1, len(self.slots)) for f in result.faces),
                 'Boolean changed UV layers or materials', '布尔求解更改了 UV 层或材质槽')
        for v in result.verts:
            exact = self.fixed.get(tuple(v.co))
            v.co = exact if exact is not None else self.inverse @ v.co
        result.normal_update()
        self.lines = [self.world @ v.co for e in edges for v in e.verts]
        self.result, self.last = result, params
        return result

    def commit(self, context):
        _require(self.result and self.target == _target(context),
                 'Edit target changed', '编辑目标已更改')
        mesh = context.edit_object.data
        live = bmesh.from_edit_mesh(mesh)
        _check_layers(live.copy())
        _require(self.stamp == _stamp(live), 'Edit mesh changed', '编辑网格已更改')

        mode = live.select_mode

        def replace(data):
            live.clear()
            live.from_mesh(data)
            live.select_mode = mode
            live.normal_update()
            bmesh.update_edit_mesh(mesh, loop_triangles=True, destructive=True)

        with _mesh(self.result) as output, _mesh(self.original) as backup:
            _require(not output.validate(clean_customdata=False),
                     'Invalid Boolean output', '布尔结果包含无效几何体')
            try:
                replace(output)
            except Exception:
                replace(backup)
                raise
