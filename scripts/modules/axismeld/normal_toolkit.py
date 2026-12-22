# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya-style tools with local custom normals indexed by (face, corner)."""
from collections import defaultdict

import bmesh
import bpy
from bpy.props import EnumProperty
from mathutils import Vector

from .normal_corner_data import read_normals, write_normals
from .normal_menu import ACTIONS, GROUPS
from .vertex_normal import _text, _unit, _world_to_local


_GROUP = {key: group for group, items in ACTIONS.items() for key, _, _ in items}


def draw(layout, context, group):
    if group == 'transfer':
        from . import normal_transfer
        return normal_transfer.draw(layout, context)
    box = layout.row(align=True) if group in {'fixed', 'display'} else layout.column(align=True)
    box.operator_context = 'INVOKE_REGION_WIN'
    for key, en, zh in ACTIONS[group]:
        button = box.operator('axismeld.normal_toolkit', text=_text(context, en, zh), translate=False)
        button.action = key


class AXISMELD_OT_normal_toolkit(bpy.types.Operator):
    bl_idname = 'axismeld.normal_toolkit'
    bl_label = 'Normal Toolkit'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=[(key, en, '') for items in ACTIONS.values() for key, en, _ in items],
                         options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH' and context.edit_object is not None

    def execute(self, context):
        try:
            perform(context, self.action)
        except (ValueError, RuntimeError, ReferenceError, IndexError, TypeError, ArithmeticError) as exc:
            from .translations import tip
            self.report({'WARNING'}, tip(str(exc)))
            return {'CANCELLED'}
        if context.area:
            context.area.tag_redraw()
        return {'FINISHED'}


classes = (AXISMELD_OT_normal_toolkit,)


_remembered = None


def _check(context, condition, en, zh):
    if not condition:
        raise ValueError(_text(context, en, zh))


def _unit_vector(v):
    unit = _unit(v, 1e-12)
    if unit is None:
        raise ValueError('The selected geometry has no unique normal direction')
    return Vector(unit)


def _mean(vectors):
    return _unit_vector(sum(vectors, Vector()))


def _grid_strip(seed, edge):
    """Walk opposite quad edges. Stop at poles, hidden faces or a closed loop."""
    result = {seed}
    pending = [(seed, edge)]
    while pending:
        face, entry = pending.pop()
        for loop in face.loops:
            if loop.edge != entry and loop.link_loop_next.link_loop_next.edge != entry:
                continue
            if not loop.edge.is_manifold or loop.edge.hide:
                continue
            other = loop.link_loop_radial_next.face
            if other not in result and not other.hide and len(other.loops) == 4:
                result.add(other)
                pending.append((other, loop.edge))
    return result


def _select(context, bm, action):
    from . import face_corners
    edges = [e for e in bm.edges if e.select and not e.hide]
    if action in {'LONG', 'SHORT'}:
        targets = set()
        for edge in edges:
            def length(loop):
                return loop.link_loop_prev.edge.calc_length() + loop.link_loop_next.edge.calc_length()

            candidates = sorted((l for l in edge.link_loops if not l.face.hide),
                                key=lambda l: (length(l), l.face.index))
            if not candidates:
                continue
            loop = candidates[-1 if action == 'LONG' else 0]
            corners = list(loop.face.loops)
            targets.update((loop.face.index, corners.index(l)) for l in (loop, loop.link_loop_next))
        _check(context, targets, 'Select edges with visible adjacent faces', '请选择有可见相邻面的边')
        _check(context, face_corners.set_loops(context, targets), 'Cannot start Vertex Face selection',
               '无法启动顶点面选择')
        return
    if action in {'SOFT', 'HARD'}:
        def soft(edge):
            return edge.smooth and edge.is_manifold and all(f.smooth for f in edge.link_faces)

        chosen = {e for e in bm.edges if not e.hide and e.link_faces and soft(e) == (action == 'SOFT')}
        mode = (False, True, False)
    else:
        face = bm.faces.active
        if not face or not face.select or face.hide:
            face = next((f for f in bm.faces if f.select and not f.hide), None)
        edge = edges[0] if edges and not face else None
        if edge:
            face = next((f for f in edge.link_faces if not f.hide and len(f.loops) == 4), None)
        _check(context, face and len(face.loops) == 4, 'Select a quad or one of its edges', '请选择四边面或其一条边')
        first = next(l for l in face.loops if edge is None or l.edge == edge)
        chosen = _grid_strip(face, first.edge if action == 'FACE_LOOP' else first.link_loop_next.edge)
        mode = (False, False, True)
    _check(context, chosen, 'No matching components', '没有匹配的组件')
    if face_corners.selected_loops(context) is not None:
        face_corners.clear_session()
    context.tool_settings.mesh_select_mode = mode
    bm.select_history.clear()
    for seq in (bm.faces, bm.edges, bm.verts):
        for elem in seq:
            if elem.select:
                elem.select_set(False)
    for elem in chosen:
        elem.select_set(True)
    bm.select_flush_mode()
    if mode[2]:
        bm.faces.active = face
    bmesh.update_edit_mesh(context.edit_object.data, loop_triangles=False, destructive=False)


def selected_keys(context, corners):
    from . import face_corners
    explicit = face_corners.selected_loops(context)
    if explicit is not None:
        _check(context, explicit <= corners.keys(), 'Vertex Face selection changed', '顶点面选择已变化')
        return set(explicit)
    domain = max(i for i, active in enumerate(context.tool_settings.mesh_select_mode) if active)
    return {key for key, l in corners.items()
            if (l.vert.select, l.edge.select or l.link_loop_prev.edge.select, l.face.select)[domain]}


def _identity(context, bm):
    obj = context.edit_object
    return (context.window.as_pointer() if context.window else None,
            obj.session_uid, obj.data.session_uid, tuple(tuple(v.co) for v in bm.verts),
            tuple(tuple(v.index for v in f.verts) for f in bm.faces))


def _copy_sources(context, bm, keys, loops, values):
    _check(context, _remembered and _remembered[0] == _identity(context, bm),
           'Store the target corners again', '请重新记住要锁定的顶点面')
    targets = _remembered[1]
    _check(context, targets <= loops.keys() and keys.isdisjoint(targets),
           'Select separate source corners', '请选择不同的来源顶点面')
    if len(keys) == 1:
        return dict.fromkeys(targets, values[next(iter(keys))])
    by_vertex = defaultdict(list)
    for key in keys:
        by_vertex[loops[key].vert].append(values[key])
    _check(context, all(loops[key].vert in by_vertex for key in targets),
           'Select one source or matching vertex corners', '请选择一个来源，或选择与目标共享顶点的来源')
    return {key: _mean(by_vertex[loops[key].vert]) for key in targets}


def _edge_directions(context, bm, loops, action):
    choices = defaultdict(list)
    for edge in bm.edges:
        if not edge.select or edge.hide:
            continue
        faces = [f for f in edge.link_faces if not f.hide]
        if len(faces) != 2:
            continue
        pick = min if action == 'SMALL_FACE' else max
        source = pick(faces, key=lambda f: (f.calc_area(), f.index))
        for face in faces:
            for v in edge.verts:
                choices[face.index, v].append(source.normal)
    _check(context, choices, 'Select shared edges between visible faces', '请选择两个可见面之间的共享边')
    return {key: _mean(choices[key[0], l.vert]) for key, l in loops.items() if (key[0], l.vert) in choices}


def _face_directions(context, loops, action):
    selected = {k: l for k, l in loops.items() if l.face.select}
    _check(context, selected, 'Select faces', '请选择面')
    if action == 'FLAT':
        return {key: loop.face.normal.copy() for key, loop in selected.items()}
    if action == 'INFLATE':
        verts = {l.vert for l in selected.values()}
        center = sum((v.co for v in verts), Vector()) / len(verts)
        return {key: l.vert.co - center for key, l in selected.items()}
    result = {}
    for vert in {loop.vert for loop in selected.values()}:
        neighbors = [l for l in vert.link_loops if not l.face.hide]
        if action == 'BEVEL':
            sides = [l for l in neighbors if not l.face.select]
            if sides:
                neighbors = sides
        result[vert] = _mean(l.face.normal * l.calc_angle() for l in neighbors)
    return {key: result[loop.vert] for key, loop in selected.items()}


def _display(context, action):
    overlay = context.space_data.overlay
    overlay.show_vertex_normals = False
    overlay.show_split_normals = action != 'OFF'
    if action != 'OFF':
        overlay.show_overlays = True
        overlay.use_normals_constant_screen_size = False
        overlay.normals_length = {'SMALL': .05, 'MEDIUM': .15, 'LARGE': .4}[action]


def perform(context, action):
    global _remembered
    from . import face_corners
    obj = context.edit_object
    group = _GROUP[action]
    if group == 'display':
        _display(context, action)
        return
    _check(context, obj and obj.type == 'MESH' and obj.data.users == 1 and
           obj.is_editable and obj.data.is_editable and not obj.library and not obj.data.library and
           not obj.override_library and not obj.data.override_library and tuple(context.objects_in_mode) == (obj,),
           'Use one local editable mesh', '请使用单个本地可编辑网格')
    bm = bmesh.from_edit_mesh(obj.data)
    bm.verts.index_update()
    bm.faces.index_update()
    if group == 'selection':
        _select(context, bm, action)
        return
    loops = {(f.index, j): l for f in bm.faces if not f.hide for j, l in enumerate(f.loops)}
    if group == 'edge':
        updates = _edge_directions(context, bm, loops, action)
    elif group == 'face':
        updates = _face_directions(context, loops, action)
    else:
        keys = selected_keys(context, loops)
        _check(context, keys, 'Select face corners', '请选择顶点面')
        if action == 'REMEMBER':
            if face_corners.selected_loops(context) is not None:
                _check(context, face_corners.set_loops(context, ()), 'Vertex Face selection changed', '顶点面选择已变化')
            _remembered = (_identity(context, bm), frozenset(keys))
            return
        if action == 'UNLOCK':
            write_normals(obj, {}, unlock=keys)
            return
        if action in {'AWAY', 'TOWARD'}:
            sign = 1 if action == 'AWAY' else -1
            centers = {f: f.calc_center_median() for f in {loops[k].face for k in keys}}
            updates = {k: (loops[k].vert.co - centers[loops[k].face]) * sign for k in keys}
        elif action in {'AVERAGE', 'APPLY'}:
            values, _ = read_normals(obj)
            updates = (_copy_sources(context, bm, keys, loops, values) if action == 'APPLY' else
                       dict.fromkeys(keys, _mean(values[key] for key in keys)))
        else:
            axis = Vector((0, 0, 0))
            axis['XYZ'.index(action[-1])] = 1 if action.startswith('POS') else -1
            local = _world_to_local(obj.matrix_world.to_3x3(), axis)
            _check(context, local, 'Object transform is singular', '物体变换不可逆')
            updates = dict.fromkeys(keys, local)
    write_normals(obj, updates)
    if action == 'APPLY':
        _remembered = None
