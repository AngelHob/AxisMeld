# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Delete only unkeyed vertices. Keep mesh and actions in one Object Mode undo step."""

from array import array
from hashlib import blake2b
import logging
import re
from uuid import uuid4

import bmesh
import bpy

from . import menubar_runtime
from .custom_axis import text
from .smart_extrude_geometry import _check_sculpt_grids, _require
from .vertex_key_curves import _local


_TRANSFORMS = {'location', 'rotation_quaternion', 'rotation_euler', 'rotation_axis_angle', 'scale',
               'delta_location', 'delta_rotation_euler', 'delta_rotation_quaternion', 'delta_scale'}


def _channels(owner):
    ad = owner.animation_data
    if not ad:
        return ()
    _require(not (ad.drivers or ad.nla_tracks or ad.use_tweak_mode),
             'Drivers and NLA are unsupported', '暂不支持驱动和非线性动画')
    action = ad.action
    if not action:
        return ()
    _require(_local(action) and action.users == 1 + int(action.use_fake_user) and
             len(action.slots) == 1 and action.slots[0] == ad.action_slot and
             ad.action_slot.target_id_type == owner.id_type and len(action.layers) == 1,
             'Use an unshared local action with one slot and layer', '请使用独占、单槽单层的本地动作')
    strips = action.layers[0].strips
    _require(len(strips) == 1 and strips[0].type == 'KEYFRAME' and len(strips[0].channelbags) == 1 and
             strips[0].channelbags[0].slot_handle == ad.action_slot.handle,
             'Unexpected animation channels', '动画通道与当前槽不匹配')
    return strips[0].channelbags[0].fcurves


def _motion(obj, selected):
    curves = {}
    for owner, prefix in ((obj.data, ''), (obj, 'data.')):
        for fc in _channels(owner):
            path = fc.data_path
            if owner == obj and path in _TRANSFORMS:
                continue
            match = re.fullmatch(r'vertices\[(0|[1-9][0-9]*)\]\.co', path.removeprefix(prefix))
            _require(match and path.startswith(prefix) and 0 <= fc.array_index < 3 and
                     fc.is_valid and not fc.lock and not (fc.group and fc.group.lock),
                     'Unsupported or locked animation channel', '存在不支持或已锁定的动画通道')
            i = int(match[1])
            key = i, fc.array_index
            _require(i < len(obj.data.vertices) and key not in curves,
                     'Missing or conflicting vertex address', '顶点动画地址失效或有冲突')
            _require(i not in selected, 'Deselect animated vertices first', '请先取消选中带动画的顶点')
            curves[key] = (fc, prefix)
    _require(curves, 'No vertex position curves found', '没有找到顶点位置曲线')
    return curves


def _geometry_stamp(me):
    # The dialog can span time changes. Keep no RNA references or Python tuples per edge/face.
    digest = blake2b(digest_size=24)
    for items, field, width, kind in ((me.vertices, 'co', 3, 'f'), (me.edges, 'vertices', 2, 'i'),
                                      (me.loops, 'vertex_index', 1, 'i'), (me.polygons, 'loop_start', 1, 'i')):
        data = array(kind, [0]) * (width * len(items))
        items.foreach_get(field, data)
        digest.update(len(items).to_bytes(8, 'little'))
        digest.update(data)
    return digest.digest()


# Resolve the owner *before* the subscript. Even a stale index may become
# meaningful again after a delete. RNA resolves quoted/escaped names and ID links.
_INDEX = re.compile(r'(?:^|\.)(?:vertices|edges|polygons|loops|loop_triangles|loop_triangle_polygons|'
                    r'corner_normals|vertex_normals|polygon_normals|data|uv|vertex_selection|edge_selection|pin)'
                    r'\[\s*-?[0-9]')


def _references_mesh(root, path, mesh):
    if root is None:
        return False
    for key in _INDEX.finditer(path):
        try:
            owner = root.path_resolve(path[:key.start()]) if key.start() else root
        except (ValueError, TypeError, AttributeError):
            # A quoted name may contain what looks like an index, or the referenced ID is absent.
            continue
        if getattr(owner, 'id_data', None) == mesh:
            return True
    return False


def _reads_mesh(driver, obj):
    for var in driver.variables:
        for target in var.targets:
            if var.type == 'CONTEXT_PROP':
                if target.context_property == 'ACTIVE_SCENE':
                    roots = bpy.data.scenes
                else:
                    roots = (layer for scene in bpy.data.scenes for layer in scene.view_layers)
                if any(_references_mesh(root, target.data_path, obj.data) for root in roots):
                    return True
            elif target.id in (obj, obj.data) or (var.type == 'SINGLE_PROP' and
                                                  _references_mesh(target.id, target.data_path, obj.data)):
                return True
    return False


def _bindings(ad):
    yield ad
    pending = [s for track in ad.nla_tracks for s in track.strips]
    while pending:
        strip = pending.pop()
        if strip.type == 'META':
            pending.extend(strip.strips)
        elif strip.type == 'CLIP':
            yield strip


def _external_paths(obj):
    mesh = obj.data
    for scene in bpy.data.scenes:
        for keying_set in scene.keying_sets:
            _require(not any(_references_mesh(p.id, p.data_path, mesh) for p in keying_set.paths),
                     'A keying set addresses this mesh by index', '有关键帧集按索引引用此网格')
    # Context variables have no ID link. Embedded tree users are attributed to
    # their parent ID, so inspecting the direct users alone misses both cases.
    for block in bpy.data.user_map():
        for owner in (block, getattr(block, 'node_tree', None)):
            ad = getattr(owner, 'animation_data', None)
            if not ad or owner in (obj, mesh):
                continue  # The two edited IDs have stricter checks in _channels.
            for fc in ad.drivers:
                _require(not (_references_mesh(owner, fc.data_path, mesh) or _reads_mesh(fc.driver, obj)),
                         'A driver references this object or mesh', '有驱动引用此物体或网格')
            for binding in _bindings(ad):
                action = binding.action
                if not action:
                    continue
                for layer in action.layers:
                    for strip in layer.strips:
                        for bag in strip.channelbags:
                            if bag.slot_handle == binding.action_slot_handle:
                                _require(not any(_references_mesh(owner, fc.data_path, mesh) for fc in bag.fcurves),
                                         'Another action addresses this mesh by index',
                                         '其他动作按索引引用此网格')


def _sizes(me):
    return len(me.vertices), len(me.edges), len(me.polygons), len(me.loops)


def _validate(scratch, sizes):
    # Mesh.validate can repair input. Never let repaired geometry become the user's edit.
    _require(not scratch.validate() and _sizes(scratch) == sizes,
             'Invalid mesh topology. Check the original mesh first.', '拓扑异常，请先检查原始网格')


def _affected(me, selected):
    edges = sum(not selected.isdisjoint(e.vertices) for e in me.edges)
    faces = corners = 0
    for face in me.polygons:
        if not selected.isdisjoint(face.vertices):
            faces += 1
            corners += face.loop_total
    return len(selected), edges, faces, corners


def _preview(me, selected, curves):
    scratch = me.copy()
    try:
        _validate(scratch, _sizes(me))
        return (*_affected(scratch, selected)[:3], len(curves))
    finally:
        bpy.data.meshes.remove(scratch, do_unlink=False)


def _read(context, *, preview=False):
    obj = context.active_object
    edit = context.preferences.edit
    _require(context.mode == 'OBJECT' and obj and obj.type == 'MESH' and
             context.selected_objects == [obj] and obj.visible_get() and edit.use_global_undo and
             edit.undo_steps and context.scene.is_editable and not context.screen.is_animation_playing and
             not context.window_manager.is_interface_locked and not bpy.app.is_job_running('RENDER') and
             not bpy.app.is_job_running('OBJECT_BAKE'),
             'Stop playback and select one mesh in Object Mode with Global Undo enabled',
             '请停止播放、启用全局撤销，并在物体模式单选一个网格')
    me = obj.data
    _require(_local(obj) and _local(me) and me.users == 1 and len(obj.users_scene) == 1 and
             not (me.is_editmode or me.shape_keys or me.has_custom_normals or obj.modifiers or
                  obj.vertex_groups or any(c.parent_type in {'VERTEX', 'VERTEX_3'} for c in obj.children)),
             'Use a local single-user mesh without shape keys, custom normals, modifiers, groups or vertex parenting',
             '仅支持独占的本地网格，请检查形态键、自定义法线、修改器、顶点组和顶点父级')
    _check_sculpt_grids(me)
    _external_paths(obj)
    allowed = {'position', '.edge_verts', '.corner_vert', '.corner_edge', 'material_index',
               'sharp_face', 'sharp_edge', 'uv_seam', '.select_vert', '.select_edge', '.select_poly',
               '.uv_select_vert', '.uv_select_edge', '.uv_select_face', *me.uv_layers.keys(),
               *('.pn.' + name for name in me.uv_layers.keys())}
    _require(not set(me.attributes.keys()) - allowed,
             'Check for hidden components or unsupported attributes', '请检查隐藏组件或暂不支持的属性')
    selected = frozenset(v.index for v in me.vertices if v.select)
    _require(0 < len(selected) < len(me.vertices), 'Select some vertices in Edit Mode, then return to Object Mode',
             '请先在编辑模式选中部分顶点，再切回物体模式')
    curves = _motion(obj, selected)
    addresses = tuple((key, fc.id_data.session_uid, prefix) for key, (fc, prefix) in curves.items())
    stamp = (obj.session_uid, obj.name, me.session_uid, _geometry_stamp(me), selected, addresses)
    counts = _preview(me, selected, curves) if preview else None
    return stamp, counts, selected, curves


def _mapping(total, selected, origins):
    result = {}
    for new, old in enumerate(origins):
        _require(0 <= old < total and old not in selected and old not in result,
                 'Ambiguous vertex origin', '无法确认顶点来源')
        result[old] = new
    _require(len(result) == total - len(selected), 'Lost a surviving vertex', '缺少保留点的来源')
    return result


def _stage(me, bm, selected):
    # Attach the witnesses to the Mesh before conversion. Neither BMesh indices nor
    # coordinates identify which input vertex survived a delete and compaction.
    scratch = me.copy()
    try:
        sizes = _sizes(me)
        _validate(scratch, sizes)
        survivors = tuple(n - drop for n, drop in zip(sizes, _affected(scratch, selected)))
        name = '.axm_motion_' + uuid4().hex
        attr = scratch.attributes.new(name, 'INT', 'POINT')
        total = len(me.vertices)
        attr.data.foreach_set('value', array('i', range(1, total + 1)))
        bm.from_mesh(scratch)
        _require((len(bm.verts), len(bm.edges), len(bm.faces), sum(len(f.loops) for f in bm.faces)) == sizes,
                 'Input topology changed during conversion', '输入网格转换时拓扑发生变化')
        layer = bm.verts.layers.int[name]
        _require(len(bm.verts) == total and all(v[layer] == i + 1 for i, v in enumerate(bm.verts)),
                 'Invalid input vertex markers', '输入顶点标记异常')
        removed = [v for v in bm.verts if v[layer] - 1 in selected]
        _require(len(removed) == len(selected) and all(v.select and not v.hide for v in removed),
                 'Selection changed', '顶点选区已变化')
        bmesh.ops.delete(bm, geom=removed, context='VERTS')
        bm.to_mesh(scratch)
        _validate(scratch, survivors)
        output = scratch.attributes[name].data
        origins = [a.value - 1 for a in output]
        _require(origins == [v[layer] - 1 for v in bm.verts],
                 'Vertex order changed during conversion', '网格转换时顶点顺序发生变化')
        mapping = _mapping(total, selected, origins)
        bm.verts.layers.int.remove(layer)
        return mapping
    finally:
        bpy.data.meshes.remove(scratch, do_unlink=False)


def _apply_paths(mapping, curves, commit):
    paths = [(fc, fc.data_path, f'{prefix}vertices[{mapping[i]}].co')
             for (i, _axis), (fc, prefix) in curves.items()]
    try:
        for fc, old, new in paths:
            if old != new:
                fc.data_path = new
        for fc, _, new in paths:
            _require(fc.data_path == new, 'Cannot retarget vertex curve', '无法更新顶点动画路径')
        commit()
    except Exception as exc:
        # One broken RNA setter must not prevent restoration of any other channel.
        log = logging.getLogger(__name__)
        for fc, old, _ in reversed(paths):
            try:
                if fc.data_path == old:
                    continue
            except Exception as error:
                log.warning("Unable to read %s before restoring it: %s", old, error)
            try:
                fc.data_path = old
            except Exception as error:
                # A setter can apply the value and still raise. Check every path below.
                log.warning("Unable to confirm write while restoring %s: %s", old, error)
        restored = True
        for fc, old, _ in paths:
            try:
                if fc.data_path != old:
                    log.error("Wrong path after restoring %s", old)
                    restored = False
            except Exception as error:
                log.error("Unable to verify restored path %s: %s", old, error)
                restored = False
        if not restored:
            error = ValueError(text(bpy.context, 'Vertex curve recovery incomplete. Undo this operation.',
                                    '顶点动画曲线未能完整恢复，请撤销此次操作。'))
            error.rollback_incomplete = True
            raise error from exc
        raise


def _delete(me, selected, curves):
    bm = bmesh.new()
    try:
        mapping = _stage(me, bm, selected)
        _apply_paths(mapping, curves, lambda: bm.to_mesh(me))
    finally:
        bm.free()


class MESH_OT_axismeld_delete_keep_motion(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_delete_keep_motion'
    bl_label = 'Delete Vertices and Keep Motion...'
    bl_options = {'INTERNAL', 'UNDO'}

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._stamp, self._counts, _, _ = _read(context, preview=True)
        except (ValueError, RuntimeError, ReferenceError, LookupError, TypeError, MemoryError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=410, title=text(context, 'Delete Vertices and Keep Motion', '删除顶点并保留动画'),
            confirm_text=text(context, 'Delete', '删除'))

    def draw(self, context):
        n, e, f, curves = self._counts
        col = self.layout.column()
        col.label(text=self._stamp[1], translate=False, icon='MESH_DATA')
        col.label(text=text(context, 'Using the last vertex selection from Edit Mode',
                            '使用上次编辑模式保留的顶点选区'), icon='INFO', translate=False)
        col.label(text=text(context, f'Delete {n} vertices, {e} edges and {f} faces',
                            f'删除 {n} 个顶点、{e} 条边和 {f} 个面'), translate=False)
        col.label(text=text(context, f'Keep {curves} vertex position curves',
                            f'保留 {curves} 条顶点位置曲线'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                stamp, _, selected, curves = _read(bpy.context)
                _require(stamp == self._stamp, 'Mesh or selection changed. Reopen the menu.',
                         '网格或选区已变化，请重新打开菜单')
                _delete(bpy.context.active_object.data, selected, curves)
        except (ValueError, RuntimeError, ReferenceError, LookupError, TypeError, MemoryError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'FINISHED'} if getattr(exc, 'rollback_incomplete', False) else {'CANCELLED'}
        return {'FINISHED'}


classes = (MESH_OT_axismeld_delete_keep_motion,)
