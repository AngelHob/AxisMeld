# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Edit-mesh Pick Walk. The active selection domain owns a single step."""

import bmesh
import bpy

from . import context_view, keymap, pick_walk_face, pick_walk_ring


def _free_key(context, event):
    configs = context.window_manager.keyconfigs
    fallback = keymap.RING_FALLBACKS.get(event.type)
    originals = 0
    if (getattr(configs.active, 'name', '') != keymap.PRESET_NAME or not configs.user or
            (not fallback and event.type not in {'LEFT_ARROW', 'RIGHT_ARROW'}) or event.value != 'PRESS' or
            event.ctrl or event.shift or event.alt or event.oskey or getattr(event, 'hyper', False)):
        return False
    for km in configs.user.keymaps:
        if 'Mesh' not in keymap._map_modes(km):
            continue
        for item in km.keymap_items:
            if not item.active or item.type != event.type:
                continue
            if not item.any and (item.hyper == 1 or any(getattr(item, m) == 1 for m in keymap.MODIFIERS)):
                continue
            if item.idname == 'axismeld.pick_walk_loop' and km.name == 'Mesh':
                continue
            if (not fallback or km.name != 'Mesh' or item.idname != fallback or item.value != 'PRESS' or
                    item.key_modifier != 'NONE' or item.is_user_defined or item.is_user_modified or item.id <= 0):
                return False
            originals += 1
    return not fallback or originals == 1


def _regular(v, degree, boundary):
    # An open strip terminates on boundary vertices, never at an interior pole.
    end = degree == 1
    return (not v.hide and v.is_manifold and v.is_boundary == (end or boundary) and
            len(v.link_edges) == 4 - int(end) - int(boundary) and
            all(not f.hide and len(f.verts) == 4 for f in v.link_faces) and
            all(not e.hide and (e.is_boundary or e.is_contiguous) for e in v.link_edges))


def _chain(edges):
    """Return vertices in walking order, repeating the first for a closed cycle."""
    incident = {}
    boundary = edges[0].is_boundary
    for edge in edges:
        if edge.is_boundary != boundary:
            return None
        for v in edge.verts:
            incident.setdefault(v, []).append(edge)
    if any(len(group) > 2 or not _regular(v, len(group), boundary)
           for v, group in incident.items()):
        return None
    ends = [v for v, group in incident.items() if len(group) == 1]
    if len(ends) not in {0, 2}:
        return None
    vertices = [ends[0] if ends else edges[0].verts[0]]
    previous = None
    for _ in edges:
        v = vertices[-1]
        edge = next((e for e in incident[v] if e != previous), None)
        if edge is None:
            return None
        vertices.append(edge.other_vert(v))
        if vertices[-1] == vertices[0] and len(vertices) <= len(edges):
            return None
        previous = edge
    return vertices


def _adjacent(bm, edges, right):
    vertices = _chain(edges)
    if not vertices:
        return None
    # Use the last adjacent pair for direction, including across the seam.
    history = list(bm.select_history)
    if len(history) >= 2 and history[-1] in edges and history[-2] in edges:
        previous, last = history[-2:]
        joint = next((v for v in last.verts if v in tuple(previous.verts)), None)
        if joint is not None:
            index = vertices.index(joint)
            if vertices[index + 1] != last.other_vert(joint):
                vertices.reverse()
    target = []
    mapped = {}
    for a, b in zip(vertices, vertices[1:]):
        edge = bm.edges.get((a, b))
        loop = next((l for l in edge.link_loops if (l.vert == a) == right), None)
        if loop is None:
            return None
        opposite = loop.link_loop_next.link_loop_next
        for source, dest in ((loop.vert, loop.link_loop_prev.vert),
                             (loop.link_loop_next.vert, opposite.vert)):
            if mapped.setdefault(source, dest) != dest:
                return None
        target.append(opposite.edge)
    if (len(set(mapped.values())) != len(mapped) or not set(mapped).isdisjoint(mapped.values()) or
            len(set(target)) != len(edges) or not _chain(target)):
        return None
    return target


def _active_only(context, objects, active):
    view = context.space_data
    if (context.active_object != active or active not in objects or active.hide_select or
            not view.overlay.show_overlays or view.overlay.show_retopology or
            view.axismeld_selection_constraint != 'OFF' or view.axismeld_isolate_session):
        return False
    for obj in objects:
        if (obj.type != 'MESH' or obj.library or obj.override_library or obj.modifiers or
                obj.display_type in {'BOUNDS', 'WIRE'} or obj.show_in_front or obj.is_instancer or
                not obj.visible_get(view_layer=context.view_layer, viewport=view) or
                context_view.camera_hidden(context, obj)):
            return False
        mesh = obj.data
        if (mesh.users != 1 or mesh.library or mesh.override_library or mesh.shape_keys or
                (obj != active and (mesh.total_vert_sel or mesh.total_edge_sel or mesh.total_face_sel))):
            return False
    return True


def _visible(elements, sources, targets=(), *, expand_loop=False):
    # Synchronous, selection-free check. No indices survive this event.
    elements.index_update()
    indices = ','.join(str(item.index) for group in (sources, targets) for item in group)
    try:
        check = bpy.ops.mesh.axismeld_walk_visible
        return check.poll() and 'FINISHED' in check(
            'EXEC_DEFAULT', False, indices=indices, expand_loop=expand_loop)
    except (AttributeError, RuntimeError):
        return False


def _walk_faces(mesh, arrow, multi, repeat):
    if arrow not in {'LEFT_ARROW', 'RIGHT_ARROW'} or mesh.total_face_sel < 2:
        return {'PASS_THROUGH'}
    bm = bmesh.from_edit_mesh(mesh)
    faces = [f for f in bm.faces if f.select]
    if (len(faces) != mesh.total_face_sel or
            mesh.total_vert_sel != len({v for f in faces for v in f.verts}) or
            mesh.total_edge_sel != len({e for f in faces for e in f.edges})):
        return {'PASS_THROUGH'}
    target = pick_walk_face.target(bm, faces, arrow == 'RIGHT_ARROW')
    if target is None:
        return {'PASS_THROUGH'}
    if not target or (multi and (repeat or not _visible(bm.faces, faces, target))):
        return {'CANCELLED'}
    bm.select_history.clear()
    for face in faces:
        face.select_set(False)
    for face in target:
        face.select_set(True)
    bm.select_flush_mode()
    for face in target[:2]:
        bm.select_history.add(face)
    bm.faces.active = target[1]
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    return {'FINISHED'}


class AXISMELD_OT_pick_walk_loop(bpy.types.Operator):
    bl_idname = 'axismeld.pick_walk_loop'
    bl_label = 'Walk Mesh Components'
    bl_description = 'Step to visible vertices, adjacent edge loops or rings, or parallel face loops'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        from bl_ui.space_axismeld_layout import is_maya_panel
        return (context.mode == 'EDIT_MESH' and context.area and context.area.type == 'VIEW_3D' and
                context.region and context.region.type == 'WINDOW' and not context.space_data.local_view and
                context.region_data is not None and is_maya_panel(context) and
                sum(context.tool_settings.mesh_select_mode) == 1)

    def invoke(self, context, event):
        skip = {'PASS_THROUGH'}
        obj = context.edit_object
        if not obj or context.window.modal_operators or not _free_key(context, event):
            return skip
        objects = tuple(context.objects_in_mode)
        multi = len(objects) > 1
        if objects != (obj,) and (not multi or not _active_only(context, objects, obj)):
            return skip
        mesh = obj.data
        vertex_mode, edge_mode, _face_mode = context.tool_settings.mesh_select_mode
        if not edge_mode:
            view = context.space_data
            if (view.axismeld_selection_constraint != 'OFF' or view.axismeld_isolate_session or
                    not view.overlay.show_overlays or obj.hide_select or
                    not obj.visible_get(view_layer=context.view_layer, viewport=view) or
                    context_view.camera_hidden(context, obj)):
                return skip
            if not vertex_mode:
                return _walk_faces(mesh, event.type, multi, event.is_repeat)
            if not mesh.total_vert_sel or not bpy.ops.mesh.axismeld_walk_vertex.poll():
                return skip
            if event.is_repeat:
                return {'CANCELLED'}
            return bpy.ops.mesh.axismeld_walk_vertex(
                'EXEC_DEFAULT', False, direction=event.type.removesuffix('_ARROW'))
        if mesh.total_edge_sel == 0 or mesh.total_face_sel:
            return skip
        bm = bmesh.from_edit_mesh(mesh)
        edges = [e for e in bm.edges if e.select]
        if not edges or mesh.total_vert_sel != len({v for e in edges for v in e.verts}):
            return skip
        ring = event.type in keymap.RING_FALLBACKS
        if ring:
            target = pick_walk_ring.target(bm, edges, event.type == 'UP_ARROW')
            if target == ():
                # At a genuine end, do not let a key repeat grow or shrink the ring.
                return {'CANCELLED'}
        elif len(edges) == 1:
            edge = edges[0]
            if (not edge.is_contiguous or
                    not all(_regular(v, 1 if v.is_boundary else 2, False) for v in edge.verts) or
                    all(v.is_boundary for v in edge.verts)):
                return skip
            if multi:
                if event.is_repeat or not _visible(bm.edges, edges, expand_loop=True):
                    return {'CANCELLED'}
                # Match the exact delimiters of the native visibility preflight.
                bpy.ops.mesh.select_edge_loop_multi(
                    'EXEC_DEFAULT', False, delimit_edge_loop={'OUTER_CORNERS', 'NGONS'})
            else:
                bpy.ops.mesh.select_edge_loop_multi('EXEC_DEFAULT', False)
            return {'FINISHED'} if mesh.total_edge_sel > 1 else skip
        else:
            target = _adjacent(bm, edges, event.type == 'RIGHT_ARROW')
        if not target:
            return skip
        if multi and (event.is_repeat or not _visible(bm.edges, edges, target)):
            return {'CANCELLED'}
        bm.select_history.clear()
        for edge in edges:
            edge.select_set(False)
            for v in edge.verts:
                v.select_set(False)
        for edge in target:
            edge.select_set(True)
        bm.select_flush_mode()
        for edge in (target[-2:] if ring else target[:2]):
            bm.select_history.add(edge)
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
        return {'FINISHED'}
