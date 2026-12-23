# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create rest copies and measure coverage without toggling an existing surface bind."""

from array import array
from math import isfinite
from uuid import uuid4

import bpy
from bpy.props import FloatProperty, StringProperty
from mathutils import Vector

from . import context_view, layer_cleanup, menubar_runtime, muscle_bind as bind, wire_rest
from .cleanup_selection import _text
from .translations import iface


BASE = 'deform.muscle_base'
RESET = 'deform.muscle_reset_pose'
REBIND = 'deform.muscle_rebind'
RANGE = 'deform.muscle_range'
_LABELS = {
    BASE: ('Keep a Wire Copy of the Current Driver', '保留当前驱动面的线框基准'),
    RESET: ('Bind a New Skin at Its Current Shape', '以当前外形重设蒙皮副本基准'),
    REBIND: ('Rebind a Copy of the Underlying Mesh', '以底网重绑新副本'),
    RANGE: ('Current Skin Coverage Sphere', '当前蒙皮覆盖球'),
}
COMMANDS = frozenset(_LABELS)
_PAIR = 'Select one bound skin copy and optionally its own visible surface driver'
_DRIVER = 'Select one visible managed surface driver or its bound skin copy'
_FULL = 'Use an intact, fully bound local skin with no group mask or tracked mesh selections'
_LIMIT = 'Use at most two million vertices and eight million corners per mesh'
_EMPTY = 'Enable Empty visibility and selection and use a nonzero coverage radius'
_ERRORS = bind._ERRORS + (ArithmeticError,)


def _mesh(mesh):
    if len(mesh.vertices) > 2_000_000 or len(mesh.loops) > 8_000_000:
        raise ValueError(_LIMIT)
    return bind._mesh_stamp(mesh, True)


def _coverage(skin, data, target):
    center = target.matrix_world @ (sum((Vector(p) for p in target.bound_box), Vector()) / 8.0)
    matrix = skin.matrix_world
    radius = max((matrix @ v.co - center).length_squared for v in data.vertices) ** 0.5
    if not all(map(isfinite, (*center, radius))) or radius <= 1e-8 or radius > 1e10:
        raise ValueError(_EMPTY)
    return tuple(center), radius


def _plan(ctx, command, full=False):
    reason = layer_cleanup._reason(ctx, layer_cleanup.PATHS)
    selected = tuple(ctx.selected_objects)
    view = ctx.space_data
    pick = _DRIVER if command == BASE else _PAIR
    if (reason or command not in COMMANDS or not 1 <= len(selected) <= 2 or
            ctx.active_object not in selected or ctx.active_object != ctx.view_layer.objects.active or
            not view.show_object_viewport_mesh or not view.show_object_select_mesh or
            any(o.type != 'MESH' or o.mode != 'OBJECT' for o in selected)):
        raise ValueError(reason or pick)
    if command == RANGE and (not view.show_object_viewport_empty or not view.show_object_select_empty):
        raise ValueError(_EMPTY)
    skin = next((o for o in selected if bind.is_skin(o)), None)
    mod = bind._binding(skin) if skin else None
    target = bind.driver(skin) if skin else selected[0]
    if (not target or not bind.is_proxy(target) or (not skin and command != BASE) or
            any(o not in {skin, target} for o in selected) or
            ctx.view_layer.objects.get(target.name) != target):
        raise ValueError(pick)
    members = set(selected) | {target}
    if any(o.hide_select or not wire_rest._static(o) or o.asset_data or o.data.asset_data or
           o.rigid_body_constraint or o.data.users != 1 or
           not o.visible_get(view_layer=ctx.view_layer, viewport=view) for o in members):
        raise ValueError(pick)
    if skin and (not mod or not mod.show_viewport or not mod.is_bound or mod.vertex_group or
                 mod.use_sparse_bind or mod.invert_vertex_group or mod.strength != 1.0 or
                 any(slot.link != 'DATA' for slot in skin.material_slots)):
        raise ValueError(_FULL)
    stamp = (command, ctx.scene.session_uid, ctx.workspace.session_uid, ctx.view_layer.as_pointer(),
             view.as_pointer(), ctx.scene.frame_current_final, ctx.active_object.session_uid,
             tuple(sorted(o.session_uid for o in selected)), bind._identity(target), bind._identity(skin),
             (mod.as_pointer(), mod.falloff, mod.show_render, bind._tag(skin, 'S')) if skin else ())
    if not full:
        return stamp, (skin, target), None
    if not members.issubset(context_view.selectable(ctx)) or layer_cleanup._shared(ctx, members):
        raise ValueError(pick)
    if (any(o.select_get(view_layer=ctx.view_layer) and o not in selected for o in ctx.view_layer.objects) or
            any(a.name.startswith('.axm_') for o in members for a in o.data.attributes) or
            any(k != bind._TAG and k.startswith(('_axismeld_', '.axm_', 'axismeld_'))
                for k in (skin.data.keys() if skin else ()))):
        raise ValueError(_FULL)
    graph = ctx.view_layer.depsgraph
    driver_eval = target.evaluated_get(graph)
    if len(driver_eval.data.vertices) > 2_000_000 or len(driver_eval.data.loops) > 8_000_000:
        raise ValueError(_LIMIT)
    stamp += (bind._source(ctx, target, skin, True),)
    coords = None
    if skin:
        original = _mesh(skin.data)
        result = skin.evaluated_get(graph)
        if not result.is_evaluated or result.original != skin:
            raise ValueError(bind._STALE)
        current = _mesh(result.data)
        if current[0] != original[0]:
            raise ValueError(_FULL)
        stamp += (original, current)
        if command == RANGE:
            coords = _coverage(skin, result.data, driver_eval)
            stamp += (coords,)
        elif command != REBIND:
            coords = array('f', [0]) * (3 * len(result.data.vertices))
            result.data.vertices.foreach_get('co', coords)
    return stamp, (skin, target), coords


def available(context, command):
    try:
        _plan(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else bind._STALE


def target(context, command):
    try:
        return _plan(context, command)[0]
    except _ERRORS:
        return None


def _create(ctx, command, skin, driver, coords, falloff):
    # Link and bind only new data. The original modifier remains live throughout.
    objects, meshes = [], []

    def link(name, mesh=None, role=''):
        obj = bpy.data.objects.new(name, mesh)
        objects.append(obj)
        obj.hide_render = True
        if role:
            mesh.name = obj.name
            mesh.use_fake_user = False
            obj[bind._TAG] = mesh[bind._TAG] = role + '.' + uuid4().hex
        ctx.scene.collection.objects.link(obj)
        return obj

    try:
        if command == RANGE:
            center, radius = coords
            mark = link('Skin Coverage · ' + skin.name)
            mark.location = center
            mark.empty_display_type = 'SPHERE'
            mark.empty_display_size = 1.0
            mark.scale = (radius,) * 3
            mark.show_in_front = True
            mark.color = (1.0, 0.68, 0.04, 1.0)
        if command == BASE:
            graph = ctx.view_layer.depsgraph
            mesh = bpy.data.meshes.new_from_object(driver.evaluated_get(graph), depsgraph=graph)
            if not mesh:
                raise ValueError(bind._STALE)
            meshes.append(mesh)
            base = link('Driver Rest · ' + driver.name, mesh, 'D')
            base.matrix_world = driver.matrix_world.copy()
            base.display_type = 'WIRE'
            base.show_in_front = True
        if skin and command != RANGE:
            mesh = skin.data.copy()
            meshes.append(mesh)
            if coords is not None:
                mesh.vertices.foreach_set('co', coords)
                mesh.update()
            obj = link(('Rebound · ' if command == REBIND else 'Rest · ') + skin.name, mesh, 'S')
            obj.matrix_world = skin.matrix_world.copy()
            ctx.view_layer.update()
            if obj not in context_view.selectable(ctx):
                raise ValueError(bind._STALE)
            # Do not change the user's active base or replace their selection.
            with ctx.temp_override(active_object=obj, object=obj, selected_objects=[obj],
                                   selected_editable_objects=[obj]):
                bind._connect(bpy.context, obj, driver, falloff)
        ctx.view_layer.update()
        if not set(objects).issubset(context_view.selectable(ctx)):
            raise ValueError(bind._STALE)
        return tuple(o.name for o in objects)
    except Exception as exc:
        failed = False
        for obj in reversed(objects):
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except _ERRORS:
                failed = True
        for mesh in reversed(meshes):
            try:
                if mesh.users:
                    failed = True
                else:
                    bpy.data.meshes.remove(mesh)
            except _ERRORS:
                failed = True
        if failed:
            raise bind._Incomplete from exc
        raise ValueError(str(exc) if isinstance(exc, ValueError) else bind._FAILED) from exc


class OBJECT_OT_axismeld_muscle_rest(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_rest'
    bl_label = 'Surface Rest and Bind Copies'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    falloff: FloatProperty(name='Interpolation Falloff', min=2.0, max=16.0, default=4.0,
                           options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._stamp, (skin, driver), coords = _plan(context, self.command, full=True)
            self._skin = skin.name if skin else ''
            self._driver = driver.name
            if self.command == RANGE:
                self._center, self._radius = coords
            elif skin:
                self.falloff = bind._binding(skin).falloff
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else bind._STALE))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=490, title=_text(context, *_LABELS[self.command]), translate=False)

    def draw(self, context):
        col = self.layout
        col.label(text=self._driver, icon='MOD_MESHDEFORM', translate=False)
        if self._skin:
            col.label(text=self._skin, icon='MESH_DATA', translate=False)
        if self.command == RANGE:
            center = ', '.join(f'{value:.6g}' for value in self._center)
            col.label(text=_text(context, 'World Center', '世界中心') + '  (' + center + ')', translate=False)
            col.label(text=_text(context, 'Radius in Blender Units', '半径（Blender 单位）') +
                      f'  {self._radius:.6g}', translate=False)
            col.label(text=_text(context, 'Static guide enclosing the current skin, measured from the driver center.',
                                 '从驱动面中心到当前蒙皮最远点画静态球，不调整绑定阈值。'), translate=False)
            return
        if self.command == BASE:
            col.label(text=_text(context, 'Keep a separate wire mesh at the current driver shape.',
                                 '将驱动面当前形状保留为独立线框网格。'), translate=False)
        if self._skin:
            if self.command == REBIND:
                col.label(text=_text(context, 'The new skin starts at the undeformed mesh shape.',
                                     '新蒙皮从未变形的原始底网形状开始。'), icon='INFO', translate=False)
            else:
                col.label(text=_text(context, 'The new skin starts at the current evaluated shape.',
                                     '新蒙皮从当前变形后的外形开始。'), translate=False)
            col.label(text=_text(context, 'Bind the new skin to the original live driver.',
                                 '新蒙皮仍绑定到原驱动面。'), translate=False)
            col.prop(self, 'falloff', text=_text(context, 'Interpolation Falloff', '插值衰减'))
        col.label(text=_text(context, 'Copies overlap the originals and do not render. Keep existing binds.',
                             '在原位创建禁渲染副本，保留旧绑定。'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, (skin, driver), coords = _plan(ctx, self.command, full=True)
                if stamp != self._stamp or not isfinite(self.falloff):
                    raise ValueError(bind._STALE)
                names = _create(ctx, self.command, skin, driver, coords, self.falloff)
        except bind._Incomplete:
            self.report({'WARNING'}, _text(context, 'Cleanup incomplete. Undo this operation.',
                                           '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else bind._STALE))
            return {'CANCELLED'}
        self.report({'INFO'}, ' · '.join(names))
        return {'FINISHED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_rest('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {key: (lambda ctx, command=key: available(ctx, command)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_muscle_rest,)
