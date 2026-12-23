# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cloth experiments on new copies only. No changes to any source modifier."""

from array import array
from math import isfinite

import bpy
from bpy.props import BoolProperty, BoolVectorProperty, IntProperty, StringProperty

from . import context_view, layer_cleanup, menubar_runtime, muscle_bind, simulation_view, wire_rest
from .cleanup_selection import _text
from .object_shading import _read
from .translations import iface


MULTI = 'deform.muscle_multi'
SELF = 'deform.muscle_self_group'
_TITLES = {
    MULTI: ('Create Cloth Copy with Selected Colliders', '创建使用指定碰撞体的布料副本'),
    SELF: ('Create Cloth Copy with Self-Collision Exclusion', '创建带自碰撞排除组的布料副本'),
}
COMMANDS = frozenset(_TITLES)
_LIMIT = 32
_PAGE = 6
_MESH = 'Use a visible static local mesh with faces and no modifiers as the active object'
_COLLIDE = 'Also select two to 32 independent meshes with only an enabled Collision modifier'
_GROUP = 'Select one mesh with up to 32 vertex groups. One group must exclude some but not all triangles'
_START = 'Stop playback and return to the first scene frame with a non-empty simulation range'
_UNSAFE = 'Shared, hidden, instanced or degenerate inputs and protected simulations are unavailable'
_STALE = 'The selection, geometry, groups or simulation changed. Reopen the command.'
_FAILED = 'Could not create the cloth copy and its collision settings'
_ERRORS = (AttributeError, IndexError, KeyError, MemoryError, OverflowError, ReferenceError,
           RuntimeError, TypeError, ValueError)


def _scope(ctx, command):
    reason = layer_cleanup._reason(ctx, layer_cleanup.PATHS)
    if reason:
        raise ValueError(reason)
    scene = ctx.scene
    if (ctx.screen.is_scrubbing or scene.frame_current != scene.frame_start or
            scene.frame_subframe or scene.frame_end <= scene.frame_start or
            bpy.app.is_job_running('RENDER') or bpy.app.is_job_running('OBJECT_BAKE')):
        raise ValueError(_START)
    source = ctx.active_object
    selected = tuple(ctx.selected_objects)
    if (command not in COMMANDS or not source or source.type != 'MESH' or source not in selected or
            source.modifiers or not ctx.space_data.show_object_viewport_mesh or
            not ctx.space_data.show_object_select_mesh):
        raise ValueError(_MESH)
    others = tuple(sorted((o for o in selected if o != source), key=lambda o: (o.name.casefold(), o.session_uid)))
    if command == MULTI:
        if not 2 <= len(others) <= _LIMIT:
            raise ValueError(_COLLIDE)
    elif others or not 1 <= len(source.vertex_groups) <= _LIMIT:
        raise ValueError(_GROUP)
    records = []
    for obj in (source, *others):
        if (obj.type != 'MESH' or not wire_rest._static(obj) or obj.rigid_body_constraint or
                obj.data.users != 1 or obj.data.is_editmode or obj.hide_select or
                not obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) or
                context_view.camera_hidden(ctx, obj)):
            raise ValueError(_MESH if obj == source else _COLLIDE)
        collider = ()
        if obj != source:
            mod = obj.modifiers[0] if len(obj.modifiers) == 1 else None
            if (not mod or mod.type != 'COLLISION' or not mod.show_viewport or
                    not mod.settings or not mod.settings.use):
                raise ValueError(_COLLIDE)
            collider = mod.as_pointer(), mod.persistent_uid, mod.name, mod.settings.as_pointer()
        records.append((muscle_bind._identity(obj), muscle_bind._mesh_stamp(obj.data, False), collider))
    token = menubar_runtime.source_token(ctx)
    if not token:
        raise ValueError(_STALE)
    stamp = (command, token, ctx.workspace.session_uid, scene.session_uid, ctx.view_layer.as_pointer(),
             scene.frame_start, scene.frame_end, tuple(records), tuple(g.name for g in source.vertex_groups))
    return stamp, source, others


def available(context, command):
    try:
        _scope(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _MESH


def target(context, command):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


def _groups(source):
    # Match Cloth's positive-weight test and triangle-wise three-corner AND.
    groups = source.vertex_groups
    mask = array('I')
    for vertex in source.data.vertices:
        bits = 0
        for item in vertex.groups:
            if not 0 <= item.group < len(groups) or not isfinite(item.weight):
                raise ValueError(_GROUP)
            if item.weight > 0:
                bits |= 1 << item.group
        mask.append(bits)
    counts = [0] * len(groups)
    triangles = source.data.loop_triangles
    for tri in triangles:
        a, b, c = tri.vertices
        common = mask[a] & mask[b] & mask[c]
        while common:
            index = common.bit_length() - 1
            counts[index] += 1
            common ^= 1 << index
    if not any(0 < n < len(triangles) for n in counts):
        raise ValueError(_GROUP)
    return mask.tobytes(), tuple((g.name, counts[g.index]) for g in groups)


def _plan(ctx, command):
    stamp, source, others = _scope(ctx, command)
    selected = {source, *others}
    if (not selected.issubset(context_view.selectable(ctx)) or layer_cleanup._shared(ctx, selected) or
            any(scene.background_set == ctx.scene for scene in bpy.data.scenes)):
        raise ValueError(_UNSAFE)
    cache, blocker = simulation_view._guard(ctx.scene)
    if blocker:
        raise ValueError(_UNSAFE)
    geometry = []
    for obj in (source, *others):
        mesh = obj.data
        if (any(any(_read(mesh, key, domain) or ()) for key, domain in (
                ('.hide_vert', 'POINT'), ('.hide_edge', 'EDGE'), ('.hide_poly', 'FACE'))) or
                any(not tri.area > 0 or not isfinite(tri.area) for tri in mesh.loop_triangles)):
            raise ValueError(_UNSAFE)
        geometry.append(muscle_bind._mesh_stamp(mesh, True))
    if command == SELF:
        mask, rows = _groups(source)
    else:
        mask, rows = b'', tuple((o.name, len(o.data.loop_triangles)) for o in others)
    return (stamp, cache, tuple(geometry), mask, rows), source, others


def _create(op, ctx, source, colliders, exclusion):
    obj = mesh = collection = None
    try:
        if colliders:
            # Cloth collision collections are non-owning ID references. Keep this
            # dedicated list across saves without linking it into the scene tree.
            collection = bpy.data.collections.new(source.name + ' Cloth Colliders')
            collection.use_fake_user = True
            for collider in colliders:
                collection.objects.link(collider)
        mesh = source.data.copy()
        mesh.use_fake_user = False
        obj = bpy.data.objects.new(source.name + ' Cloth', mesh)
        obj.rotation_mode = 'QUATERNION'
        obj.matrix_world = source.matrix_world.copy()
        obj.hide_render = True
        obj.display_type = 'WIRE'
        obj.show_in_front = True
        mod = obj.modifiers.new('Cloth', 'CLOTH')
        settings = mod.collision_settings
        settings.use_collision = bool(colliders)
        settings.use_self_collision = bool(exclusion)
        if collection:
            settings.collection = collection
        else:
            settings.vertex_group_self_collisions = exclusion
        cache = mod.point_cache
        cache.frame_end = ctx.scene.frame_end
        cache.frame_start = ctx.scene.frame_start
        if (settings.use_collision != bool(colliders) or settings.use_self_collision != bool(exclusion) or
                settings.collection != collection or settings.vertex_group_self_collisions != exclusion or
                cache.use_disk_cache or cache.use_external or cache.is_baked or
                cache.frame_start != ctx.scene.frame_start or cache.frame_end != ctx.scene.frame_end):
            raise ValueError(_FAILED)
        ctx.scene.collection.objects.link(obj)
        obj.update_tag()
        return {'FINISHED'}
    except Exception:
        incomplete = False
        for owner, item in ((bpy.data.objects, obj), (bpy.data.meshes, mesh),
                            (bpy.data.collections, collection)):
            if item is not None:
                try:
                    owner.remove(item, do_unlink=True)
                except _ERRORS:
                    incomplete = True
        if incomplete:
            op.report({'ERROR'}, _text(ctx, 'Cleanup incomplete. Undo this operation.',
                                       '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        op.report({'WARNING'}, iface(_FAILED))
        return {'CANCELLED'}


class OBJECT_OT_axismeld_muscle_multi(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_multi'
    bl_label = 'Cloth Collision Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    flags: BoolVectorProperty(size=_LIMIT, options={'SKIP_SAVE'}, update=simulation_view._reset)
    confirmed: BoolProperty(options={'SKIP_SAVE'})
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp, source, _ = _plan(context, self.command)
            self._name = source.name
            self._total = len(source.data.loop_triangles)
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
            return {'CANCELLED'}
        self._pages = (len(self._stamp[-1]) + _PAGE - 1) // _PAGE
        self.flags = (False,) * _LIMIT
        self.page, self.confirmed = 1, False
        return context.window_manager.invoke_props_dialog(
            self, width=550, title=_text(context, *_TITLES[self.command]),
            confirm_text=_text(context, 'Create', '创建'), translate=False)

    def check(self, context):
        self.page = min(self.page, self._pages)
        return True

    def _chosen(self, rows):
        indices = tuple(i for i, enabled in enumerate(self.flags) if enabled)
        if not indices or indices[-1] >= len(rows):
            return ()
        if self.command == MULTI:
            return indices if len(indices) >= 2 else ()
        return indices if len(indices) == 1 and 0 < rows[indices[0]][1] < self._total else ()

    def draw(self, context):
        layout = self.layout
        rows = self._stamp[-1]
        multi = self.command == MULTI

        def line(en, zh):
            layout.label(text=_text(context, en, zh), translate=False)

        layout.label(text=self._name, icon='MESH_DATA', translate=False)
        if multi:
            line('Choose at least two colliders. Only the cloth copy responds.',
                 '勾选至少两个碰撞体。仅布料副本响应，不互推。')
            line('The new collider collection is saved outside the scene tree.',
                 '新碰撞集合不加入场景树，使用假用户保留。')
        else:
            line('Choose one exclusion group. Object collision stays off.',
                 '勾选一个自碰撞排除组。物体碰撞保持关闭。')
            line('Excluded triangles have positive weight at all three vertices.',
                 '三个顶点的权重均大于零才排除该三角形。')
        if self._pages > 1:
            layout.prop(self, 'page', text=_text(context, 'Page', '页') + f' / {self._pages}', translate=False)
        box = layout.box()
        start = (min(self.page, self._pages) - 1) * _PAGE
        for i in range(start, min(start + _PAGE, len(rows))):
            name, count = rows[i]
            row = box.row()
            row.enabled = multi or 0 < count < self._total
            row.prop(self, 'flags', index=i, text=name, translate=False)
            row.label(text=(f'{count} △' if multi else f'{count} / {self._total} △'), translate=False)
        first, last = self._stamp[0][5:7]
        line(f'Frames {first}–{last} · New memory cache · Scene gravity and fields apply.',
             f'帧 {first}–{last} · 新内存缓存 · 受场景重力和力场影响。')
        line('Wire copy at the original position. No rendering, baking or auto-play.',
             '原位线框副本，不参与渲染，不烘焙，不自动播放。')
        row = layout.row()
        row.enabled = bool(self._chosen(rows))
        row.prop(self, 'confirmed', text=_text(context, 'Create with checked items', '按勾选项创建') +
                 f' ({sum(self.flags)})', translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not stamp or stamp[0][0] != self.command or not self.confirmed:
            return {'CANCELLED'}
        chosen = self._chosen(stamp[-1])
        if not chosen:
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, stamp[0][1], True)
        if source:
            with menubar_runtime._override(source):
                ctx = bpy.context
                try:
                    actual, obj, others = _plan(ctx, self.command)
                    if actual == stamp:
                        if self.command == MULTI:
                            return _create(self, ctx, obj, tuple(others[i] for i in chosen), '')
                        return _create(self, ctx, obj, (), stamp[-1][chosen[0]][0])
                except _ERRORS:
                    pass
        self.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_multi('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_muscle_multi,)
