# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Scope UV isolation to faces that were visible on entry."""
import bpy

from . import translate as t
from .geometry import maps

_hidden = {}


def clear(*_args):
    _hidden.clear()
    if clear in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(clear)


def _id(obj):
    return obj.data.session_uid


def active(context):
    return context.mode == 'EDIT_MESH' and any(_id(obj) in _hidden for obj in context.objects_in_mode_unique_data)


def _check(context, meshes):
    for m in meshes:
        m.bm.faces.index_update()
        m.bm.verts.index_update()
        saved = _hidden.get(_id(m.obj))
        if not saved:
            continue
        m.bm.faces.ensure_lookup_table()
        counts, _, indices, _ = saved
        if (counts != (len(m.bm.verts), len(m.bm.edges), len(m.bm.faces)) or
                any(verts != tuple(v.index for v in m.bm.faces[i].verts) for i, verts in indices.items())):
            _hidden.pop(_id(m.obj))
            raise ValueError(t(context, 'Topology changed. Use Reveal Hidden', '拓扑已变化，请使用原生显示隐藏项'))


def _restore(context, meshes):
    saved = [(m, _hidden[_id(m.obj)]) for m in meshes if _id(m.obj) in _hidden]
    if not saved:
        return {'CANCELLED'}
    for m, (_, sync, indices, _) in saved:
        for i in indices:
            face = m.bm.faces[i]
            if sync:
                if face.hide:
                    face.hide_set(False)
            elif not face.hide:
                face.select_set(True)
        m.update()
        _hidden.pop(_id(m.obj))
    if not _hidden:
        clear()
    return {'FINISHED'}


def isolate(context, key, value):
    meshes = maps(context)
    _check(context, meshes)
    if key == 'clear_isolate' or (key == 'isolate' and active(context)):
        return _restore(context, meshes)
    if not any(m.selected for m in meshes):
        raise ValueError(t(context, 'Select UVs to isolate', '请选择要隔离的 UV'))
    # The native operator deals with mesh sync, shared vertices and sticky
    # selection. Track only the faces it removes, never reveal an older hide.
    if key == 'add_isolate':
        # A shell may have been revealed or selected in another editor.
        # Keep the existing members when isolating the extended selection.
        for m in meshes:
            saved = _hidden.get(_id(m.obj))
            if saved:
                m.select(faces=[f for f in m.faces if f.index in saved[3] or any(m.vertex(l) for l in f.loops)])
    visible = [{f.index for f in m.faces} for m in meshes]
    result = bpy.ops.uv.hide('EXEC_REGION_WIN', False, unselected=key != 'remove_isolate')
    if result != {'FINISHED'}:
        return result
    for m, indices in zip(meshes, visible):
        remaining = {f.index for f in m.bm.faces if not f.hide and (m.sync or f.select)}
        indices.difference_update(remaining)
        if not indices and _id(m.obj) not in _hidden:
            continue
        counts = (len(m.bm.verts), len(m.bm.edges), len(m.bm.faces))
        saved = _hidden.setdefault(_id(m.obj), (counts, m.sync, {}, set()))
        m.bm.faces.ensure_lookup_table()
        saved[2].update({i: tuple(v.index for v in m.bm.faces[i].verts) for i in indices})
        saved[3].clear()
        saved[3].update(remaining)
    if _hidden and clear not in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.append(clear)
    return result


def _targets(context, meshes, token):
    from axismeld import component_sets, set_management
    try:
        parts = component_sets.members(context, token)
    except set_management.SetError as exc:
        raise ValueError(t(context, 'This component set is unavailable or changed',
                           '组件集不可用或拓扑已变化')) from exc

    # Named component sets belong to objects. Merge linked instances into a
    # single BMesh target. Earlier, unrelated hides must survive Load Set.
    targets = {}
    for m in meshes:
        saved = _hidden.get(_id(m.obj))
        eligible = {f.index for f in m.faces}
        if saved:
            eligible.update(saved[2])
        m.bm.edges.index_update()
        domains = [members for obj, members in parts.items() if obj.data == m.obj.data]
        points, edges, faces = ({i for item in domains for i in item.get(domain, ())}
                                for domain in ('POINT', 'EDGE', 'FACE'))
        targets[_id(m.obj)] = {f.index for f in m.bm.faces
                               if f.index in eligible and
                               (f.index in faces or (points and any(v.index in points for v in f.verts))
                                or (edges and any(e.index in edges for e in f.edges)))}
    if not any(targets.values()):
        raise ValueError(t(context, 'No visible members in this set', '此组件集没有可见的成员'))
    return targets


class UV_OT_axismeld_uv_isolate_set(bpy.types.Operator):
    bl_idname = 'uv.axismeld_uv_isolate_set'
    bl_label = 'Load Set'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'REGISTER', 'UNDO'}

    token: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        from . import can_edit
        return can_edit(context)

    def execute(self, context):
        from .selection import select_mask
        try:
            meshes = maps(context)
            _check(context, meshes)
            chosen = _targets(context, meshes, self.token)
            _restore(context, meshes)
            select_mask(context, 'face', 0)
            for m in maps(context):
                m.select(faces=[f for f in m.faces if f.index in chosen[_id(m.obj)]])
            return isolate(context, 'isolate', 0)
        except ValueError as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}


def draw_sets(layout, context):
    from axismeld import component_sets, set_management
    try:
        rows = list(component_sets.menu_rows(context))
    except set_management.SetError:
        rows = []
    if not rows:
        layout.label(text=t(context, 'No component sets', '无可用组件集'), icon='INFO', translate=False)
    layout.operator_context = 'EXEC_REGION_WIN'
    for token, name, _kind in rows:
        layout.operator(UV_OT_axismeld_uv_isolate_set.bl_idname, text=name, icon='GROUP', translate=False).token = token


COMMANDS = dict.fromkeys(('isolate', 'add_isolate', 'remove_isolate', 'clear_isolate'), isolate)
