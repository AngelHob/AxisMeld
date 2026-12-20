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


def _has_selection(obj):
    mesh = obj.data
    return mesh.total_vert_sel or mesh.total_edge_sel or mesh.total_face_sel


def _group_allowed(context, objects, active):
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
                (obj.hide_select and _has_selection(obj))):
            return False
    return True


def _visible(plans, face_mode, expand_loop):
    """One synchronous depth query for all sources and destinations, including overlaps."""
    batch = []
    for obj, bm, sources, targets in plans:
        elements = bm.faces if face_mode else bm.edges
        elements.index_update()
        indices = ','.join(str(item.index) for group in (sources, targets) for item in group)
        batch.append(f'{obj.session_uid}:{indices}')
    try:
        check = bpy.ops.mesh.axismeld_walk_visible
        return check.poll() and 'FINISHED' in check(
            'EXEC_DEFAULT', False, batch=';'.join(batch), expand_loop=expand_loop)
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return False


def _plan(obj, arrow, face_mode, ring, expand_loop):
    """None means unsupported, () means a boundary. Never change selection here."""
    mesh = obj.data
    bm = bmesh.from_edit_mesh(mesh)
    if face_mode:
        if mesh.total_face_sel < 2:
            return None
        sources = [f for f in bm.faces if f.select]
        if (len(sources) != mesh.total_face_sel or
                mesh.total_vert_sel != len({v for f in sources for v in f.verts}) or
                mesh.total_edge_sel != len({e for f in sources for e in f.edges})):
            return None
        targets = pick_walk_face.target(bm, sources, arrow == 'RIGHT_ARROW')
    else:
        if not mesh.total_edge_sel or mesh.total_face_sel:
            return None
        sources = [e for e in bm.edges if e.select]
        if (len(sources) != mesh.total_edge_sel or
                mesh.total_vert_sel != len({v for e in sources for v in e.verts})):
            return None
        if expand_loop:
            edge = sources[0]
            if (not edge.is_contiguous or
                    not all(_regular(v, 1 if v.is_boundary else 2, False) for v in edge.verts) or
                    all(v.is_boundary for v in edge.verts)):
                return None
            return obj, bm, sources, ()
        if ring:
            targets = pick_walk_ring.target(bm, sources, arrow == 'UP_ARROW')
        else:
            targets = _adjacent(bm, sources, arrow == 'RIGHT_ARROW')
    if not targets:
        return targets
    return obj, bm, sources, targets


def _replace(plan, face_mode, history, active, *, restore=False):
    obj, bm, sources, targets = plan
    if restore:
        sources, targets = targets, sources
    bm.select_history.clear()
    for item in sources:
        item.select_set(False)
        if not face_mode:
            for vert in item.verts:
                vert.select_set(False)
    for item in targets:
        item.select_set(True)
    bm.select_flush_mode()
    for item in history:
        bm.select_history.add(item)
    if face_mode:
        bm.faces.active = active
    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)


def _commit(operator, plans, face_mode, ring):
    previous = []
    try:
        for plan in plans:
            _, bm, _, targets = plan
            previous.append((plan, tuple(bm.select_history), bm.faces.active))
            _replace(plan, face_mode, targets[-2:] if ring else targets[:2],
                     targets[1] if face_mode else None)
    except (ReferenceError, RuntimeError, TypeError, ValueError):
        failed = False
        for plan, history, active in reversed(previous):
            try:
                _replace(plan, face_mode, history, active, restore=True)
            except (ReferenceError, RuntimeError, TypeError, ValueError):
                failed = True
        if failed:
            operator.report({'WARNING'}, 'Could not restore every mesh selection. Undo the step')
            return {'FINISHED'}  # Keep the outer undo step for the remaining changes.
        return {'CANCELLED'}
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
        if objects != (obj,) and (not multi or not _group_allowed(context, objects, obj)):
            return skip
        selected = tuple(item for item in objects if _has_selection(item))
        if not selected:
            return skip
        vertex_mode, edge_mode, face_mode = context.tool_settings.mesh_select_mode
        if not edge_mode:
            view = context.space_data
            if (view.axismeld_selection_constraint != 'OFF' or view.axismeld_isolate_session or
                    not view.overlay.show_overlays or obj.hide_select or
                    not obj.visible_get(view_layer=context.view_layer, viewport=view) or
                    context_view.camera_hidden(context, obj)):
                return skip
        if vertex_mode:
            if not all(item.data.total_vert_sel for item in selected) or not bpy.ops.mesh.axismeld_walk_vertex.poll():
                return skip
            if event.is_repeat:
                return {'CANCELLED'}
            return bpy.ops.mesh.axismeld_walk_vertex(
                'EXEC_DEFAULT', False, direction=event.type.removesuffix('_ARROW'))

        ring = event.type in keymap.RING_FALLBACKS
        if face_mode and event.type not in {'LEFT_ARROW', 'RIGHT_ARROW'}:
            return skip
        expand_loop = False
        if edge_mode:
            singles = sum(item.data.total_edge_sel == 1 for item in selected)
            if 0 < singles < len(selected):
                return {'CANCELLED'}
            expand_loop = not ring and singles == len(selected)

        plans = [_plan(item, event.type, face_mode, ring, expand_loop) for item in selected]
        if all(plan is None for plan in plans):
            return skip
        if not all(plans) or (multi and (event.is_repeat or not _visible(plans, face_mode, expand_loop))):
            return {'CANCELLED'}
        if expand_loop:
            if multi:
                # Use the same walker delimiters as the visibility pass on every seed.
                return bpy.ops.mesh.select_edge_loop_multi(
                    'EXEC_DEFAULT', False, delimit_edge_loop={'OUTER_CORNERS', 'NGONS'})
            bpy.ops.mesh.select_edge_loop_multi('EXEC_DEFAULT', False)
            return {'FINISHED'} if obj.data.total_edge_sel > 1 else skip
        return _commit(self, plans, face_mode, ring)
