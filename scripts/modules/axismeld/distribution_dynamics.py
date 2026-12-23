# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native Bullet worlds and single-shell distribution snapshots in separate scenes."""

from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from mathutils import Vector

from . import context_view, distribution_copy as copies, layer_cleanup as layer, menubar_runtime
from .cleanup_selection import _text
from .translations import iface


SHELL = 'mash.shell_dynamics'
WORLD = 'mash.add_solver'
ASSIGN = 'mash.assign_solver'
COMMANDS = frozenset((SHELL, WORLD, ASSIGN))
_DONOR = 'Create a rigid body world in another local scene first'
_SETTINGS = ('time_scale', 'substeps_per_frame', 'solver_iterations', 'use_split_impulse')
_WORLD = 'Use a scene without a rigid body world, rigid bodies or rigid body constraints'
_MESH = 'Use Instances output with one closed, connected mesh shell and positive scale'
_STALE = 'The source, frame or rigid body state changed. Reopen the command.'
_BUSY = 'Requires Bullet in an idle Maya 3D Viewport with Auto Keying off'
_ERRORS = copies._ERRORS + (ArithmeticError,)


def _solvers(source):
    for scene in bpy.data.scenes:
        if scene == source or scene.library or scene.override_library:
            continue
        world = scene.rigidbody_world
        if world is None:
            continue
        values = tuple(getattr(world, name) for name in _SETTINGS)
        speed, substeps, iterations, _ = values
        if 0 <= speed <= 100 and 1 <= substeps <= 32767 and 1 <= iterations <= 1000:
            yield str(scene.session_uid), (layer._id(scene), world.as_pointer(), values)


def _solver_items(self, context):
    return getattr(self, '_choices', ())


def _solver_changed(self, context):
    self.confirm = False


def _copy_solver(context, scene, donor, known):
    # Setting these RNA fields invalidates the receiving cache. Only touch our fresh world.
    world = scene.rigidbody_world
    identity, pointer, values = donor
    if (scene == context.scene or world.id_data != scene or world.as_pointer() == pointer or
            world.collection.session_uid in known):
        raise ValueError(_STALE)
    for name, value in zip(_SETTINGS, values):
        setattr(world, name, value)
    if tuple(getattr(world, name) for name in _SETTINGS) != values:
        raise ValueError(_STALE)
    scene['_axismeld_distribution_snapshot'] = {
        'scene': context.scene.name,
        'distribution': context.active_object.name,
        'frame': context.scene.frame_current_final,
        'solver_scene': identity[2],
        **dict(zip(_SETTINGS, values)),
    }



def _state(context, key):
    reason = layer._reason(context, layer.PATHS)
    if reason:
        raise ValueError(reason)
    if (key not in COMMANDS or not bpy.app.build_options.bullet or
            context.screen.is_scrubbing or context.tool_settings.use_keyframe_insert_auto or
            bpy.app.is_job_running('RENDER') or bpy.app.is_job_running('OBJECT_BAKE')):
        raise ValueError(_BUSY)
    scene = context.scene
    token = menubar_runtime.source_token(context)
    if not token:
        raise ValueError(_STALE)
    stamp = (key, token, layer._id(scene), context.workspace.session_uid, context.view_layer.as_pointer(),
             context.space_data.as_pointer(), scene.frame_current_final,
             scene.rigidbody_world.as_pointer() if scene.rigidbody_world else 0)
    if key == WORLD:
        if scene.rigidbody_world or not bpy.ops.rigidbody.world_add.poll():
            raise ValueError(_WORLD)
        return stamp
    info, _, matrix, sample = copies._state(context, copies.BAKE)
    obj = context.active_object
    if (obj.hide_select or context_view.camera_hidden(context, obj) or not sample.data.polygons or
            not matrix.to_3x3().determinant() > 1e-10 or min(matrix.to_scale()) < 1e-5):
        raise ValueError(_MESH)
    if key == ASSIGN and next(_solvers(scene), None) is None:
        raise ValueError(_DONOR)
    return stamp + (info,)


def available(context, key):
    try:
        _state(context, key)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _BUSY


def target(context, key):
    try:
        return _state(context, key)
    except _ERRORS:
        return None


def _closed(mesh):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        if (not bm.faces or any(not v.is_manifold or v.hide for v in bm.verts) or
                any(not e.is_manifold or not e.is_contiguous or e.hide for e in bm.edges) or
                any(f.hide or not f.calc_area() > 0 for f in bm.faces)):
            raise ValueError(_MESH)
        first = next(iter(bm.faces))
        seen, stack = {first}, [first]
        while stack:
            for edge in stack.pop().edges:
                for other in edge.link_faces:
                    if other not in seen:
                        seen.add(other)
                        stack.append(other)
        volume = bm.calc_volume(signed=True)
        if len(seen) != len(bm.faces) or not isfinite(volume) or volume <= 0:
            raise ValueError(_MESH)
    finally:
        bm.free()


def _capture(context, key):
    stamp = _state(context, key)
    if key == WORLD:
        if any(o.rigid_body or o.rigid_body_constraint for o in context.scene.objects):
            raise ValueError(_WORLD)
        return stamp, None
    if context.active_object not in context_view.selectable(context):
        raise ValueError(_MESH)
    info, matrix, points, sample = copies._capture(context, copies.BAKE)
    if info[:-2] != stamp[-1]:
        raise ValueError(_STALE)
    _closed(sample.data)
    return stamp + (info[-2:],), (matrix, points, sample.data)


def _geometry(mesh, matrix):
    # Duplicate geometry only. The new native bodies start at unit scale.
    coords = [v.co.copy() for v in mesh.vertices]
    low = Vector(tuple(min(v[i] for v in coords) for i in range(3)))
    high = Vector(tuple(max(v[i] for v in coords) for i in range(3)))
    center = (low + high) * 0.5
    scale = matrix.to_scale()
    if min((high - low) * scale) < 1e-5:
        raise ValueError(_MESH)
    verts = [(v - center) * scale for v in coords]
    if not all(isfinite(value) for v in verts for value in v):
        raise ValueError(_MESH)
    return verts, [tuple(f.vertices) for f in mesh.polygons], center


def _add_bodies(context, scene, objects):
    view_layer = scene.view_layers[0]
    first = objects[0]
    with context.temp_override(scene=scene, view_layer=view_layer, collection=scene.collection,
                               layer_collection=view_layer.layer_collection,
                               active_object=first, object=first, selected_objects=objects,
                               selected_editable_objects=objects):
        ctx = bpy.context
        op = bpy.ops.rigidbody.objects_add
        if (ctx.scene != scene or ctx.view_layer != view_layer or ctx.active_object != first or
                ctx.object != first or tuple(ctx.selected_objects) != tuple(objects) or
                scene.rigidbody_world or not op.poll()):
            raise ValueError(_STALE)
        if 'FINISHED' not in op('EXEC_DEFAULT', False, type='ACTIVE'):
            raise ValueError(_STALE)
    world = scene.rigidbody_world
    if (not world or not world.collection or set(world.collection.objects) != set(objects) or
            any(not o.rigid_body or o.rigid_body.type != 'ACTIVE' for o in objects)):
        raise ValueError(_STALE)
    for obj in objects:
        obj.rigid_body.collision_shape = 'CONVEX_HULL'


def _rollback(scene, objects, meshes, known):
    # Only the newly created world's private group is eligible for cleanup.
    group = None
    if scene is not None:
        if any(w.scene == scene for w in bpy.context.window_manager.windows):
            return False
        if scene.rigidbody_world:
            group = scene.rigidbody_world.collection
            if group and (group.session_uid in known or group.users > 1 or
                          group.children or not set(group.objects).issubset(objects)):
                return False
        bpy.data.scenes.remove(scene, do_unlink=True)
    if group is not None:
        if group.users:
            return False
        bpy.data.collections.remove(group, do_unlink=False)
    for obj in reversed(objects):
        if obj.users:
            return False
        bpy.data.objects.remove(obj, do_unlink=False)
    for mesh in reversed(meshes):
        if mesh.users:
            return False
        bpy.data.meshes.remove(mesh)
    return True


def _failed(op, context, incomplete):
    if incomplete:
        op.report({'ERROR'}, _text(context, 'Creation incomplete. Undo this operation.',
                                   '创建未完成，请撤销本次操作。'))
        return {'FINISHED'}
    op.report({'WARNING'}, _text(context, 'Could not create the rigid body world.',
                                 '无法创建刚体世界。'))
    return {'CANCELLED'}


def _create(op, context, sample, donor=None):
    if sample is None:
        scene = context.scene
        try:
            if scene.rigidbody_world or not bpy.ops.rigidbody.world_add.poll():
                return {'CANCELLED'}
            if 'FINISHED' in bpy.ops.rigidbody.world_add('EXEC_DEFAULT', False) and scene.rigidbody_world:
                return {'FINISHED'}
        except _ERRORS:
            pass
        return _failed(op, context, bool(scene.rigidbody_world))

    matrix, points, mesh = sample
    verts, faces, center = _geometry(mesh, matrix)
    rotation = matrix.to_quaternion()
    origins = [matrix @ (Vector(point) + center) for point in points]
    if not all(isfinite(v) for origin in origins for v in origin):
        raise ValueError(_MESH)
    known = {c.session_uid for c in bpy.data.collections}
    scene, objects, meshes = None, [], []
    try:
        scene = bpy.data.scenes.new('Distribution Dynamics')
        for origin in origins:
            if meshes:
                item = meshes[0].copy()
                meshes.append(item)
            else:
                item = bpy.data.meshes.new('Distribution Shell')
                meshes.append(item)
                item.from_pydata(verts, [], faces)
                item.update()
            obj = bpy.data.objects.new('Distribution Shell', item)
            objects.append(obj)
            obj.rotation_mode = 'QUATERNION'
            obj.rotation_quaternion = rotation
            obj.location = origin
            scene.collection.objects.link(obj)
        _add_bodies(context, scene, objects)
        if donor is not None:
            _copy_solver(context, scene, donor, known)
    except Exception:
        try:
            complete = _rollback(scene, objects, meshes, known)
        except Exception:
            complete = False
        return _failed(op, context, not complete)
    op.report({'INFO'}, _text(context, 'Switch scenes to play', '切换场景后播放') + ' · ' + scene.name)
    return {'FINISHED'}


class OBJECT_OT_axismeld_distribution_dynamics(bpy.types.Operator):
    bl_idname = 'object.axismeld_distribution_dynamics'
    bl_label = 'Distribution Dynamics'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    solver: EnumProperty(items=_solver_items, update=_solver_changed, options={'SKIP_SAVE'})
    confirm: BoolProperty(default=False, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp, sample = _capture(context, self.command)
            self._label = context.active_object.name if sample else context.scene.name
            self._count = len(sample[1]) if sample else 0
            if self.command == ASSIGN:
                self._solvers = dict(_solvers(context.scene))
                if not self._solvers:
                    raise ValueError(_DONOR)
                prompt = _text(context, 'Choose a source scene', '选择求解参数来源场景')
                # Keep the strings alive and enum numbers stable for the life of the dialog.
                self._choices = [('NONE', prompt, '', 0)]
                self._choices.extend((uid, data[0][2], '', i)
                                     for i, (uid, data) in enumerate(self._solvers.items(), 1))
                self.solver = 'NONE'
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _MESH))
            return {'CANCELLED'}
        self.confirm = False
        title = (_text(context, 'Distribution Rigid Bodies in New Scene', '分布刚体副本（新场景）')
                 if self._count else _text(context, 'Add Empty Rigid Body World', '新建空刚体世界'))
        if self.command == ASSIGN:
            title = _text(context, 'Copy Solver Settings to New Distribution Scene', '复制求解参数到新分布场景')
        return context.window_manager.invoke_props_dialog(
            self, width=530, title=title, confirm_text=_text(context, 'Create', '创建'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._label, translate=False)
        if self._count:
            count = self._count
            if self.command == ASSIGN:
                layout.label(text=_text(context, 'New scene · Distribution Dynamics (unique name)',
                                        '新场景 · Distribution Dynamics（自动避重名）'), translate=False)
                layout.prop(self, 'solver', text=_text(context, 'Settings from', '参数来源'), translate=False)
                donor = self._solvers.get(self.solver)
                if donor is None:
                    return
                speed, steps, iterations, split = donor[2]
                state = _text(context, 'On', '开') if split else _text(context, 'Off', '关')
                box = layout.box()
                box.label(text=_text(context, f'Time scale {speed:.9g} · Substeps per frame {steps}',
                                     f'时间倍率 {speed:.9g} · 每帧子步数 {steps}'), translate=False)
                box.label(text=_text(context, f'Solver iterations {iterations} · Split impulse {state}',
                                     f'求解迭代次数 {iterations} · 分离冲量 {state}'), translate=False)
                layout.label(text=_text(context, 'Four current values only. No shared world, cache or animation.',
                                        '只复制这四项当前值，不共享世界、缓存或动画。'), translate=False)
            layout.label(text=_text(context, f'{count} single-shell copies · Active convex hulls',
                                    f'{count} 个单闭壳副本 · 活动刚体 · 凸包碰撞'), translate=False)
            layout.label(text=_text(context, 'Current geometry only. No materials or live link.',
                                    '仅复制当前帧几何，不带材质，不跟随源更新。'), translate=False)
            layout.label(text=_text(context, 'Default gravity, no floor. Overlaps may push bodies apart.',
                                    '默认重力，无地面，重叠刚体可能弹开。'), icon='INFO', translate=False)
            confirm = _text(context, 'Create a separate scene. Switch to it manually to play.',
                            '创建独立场景，稍后手动切换到该场景播放')
        else:
            layout.label(text=_text(context, 'Scene-wide solver. No bodies are added.',
                                    '场景级求解器，不自动添加刚体。'), icon='INFO', translate=False)
            confirm = _text(context, 'Add an empty world to this scene', '在当前场景新建空刚体世界')
        layout.prop(self, 'confirm', text=confirm, translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not stamp or not self.confirm or self.command != stamp[0]:
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, stamp[1], True)
        if source:
            with menubar_runtime._override(source):
                ctx = bpy.context
                try:
                    actual, sample = _capture(ctx, self.command)
                    if actual == stamp:
                        donor = None
                        if self.command == ASSIGN:
                            donor = self._solvers.get(self.solver)
                            if donor is None or dict(_solvers(ctx.scene)).get(self.solver) != donor:
                                raise ValueError(_STALE)
                        return _create(self, ctx, sample, donor)
                except _ERRORS as exc:
                    self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
                    return {'CANCELLED'}
        self.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_distribution_dynamics('INVOKE_DEFAULT', True, command=key)


classes = (OBJECT_OT_axismeld_distribution_dynamics,)
