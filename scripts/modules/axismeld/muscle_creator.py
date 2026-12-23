# SPDX-License-Identifier: GPL-2.0-or-later
"""Attach one tapered muscle belly to two existing Empty origins."""

from math import cos, isfinite, pi, sin
from struct import Struct

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty, StringProperty
from mathutils import Vector

from . import context_view, layer_cleanup, menubar_runtime, muscle_stretch as stretch, wire_rest
from .cleanup_selection import _text
from .translations import iface


KEY = 'deform.muscle_creator'
COMMANDS = (KEY,)
_TITLE = ('Attach Muscle Belly to Two Empties', '在两个空物体间附着肌腹')
_PICK = 'Select two visible local non-image empties in Object Mode'
_RANGE = 'Separate the empty origins by 0.001 to 1000 Blender units'
_STALE = 'The attachment points or frame changed. Reopen the command.'
_FAILURE = 'Could not attach the muscle belly'
_FLOAT = Struct('=f')
_ERRORS = stretch._ERRORS + (ArithmeticError,)


def _scope(ctx, command, full=False):
    reason = layer_cleanup._reason(ctx, layer_cleanup.PATHS)
    if reason:
        raise ValueError(reason)
    view = ctx.space_data
    active = ctx.active_object
    chosen = tuple(ctx.selected_objects)
    if (command != KEY or not view.show_object_viewport_mesh or not view.show_object_select_mesh or
            len(chosen) != 2 or active not in chosen or active != ctx.view_layer.objects.active or
            not set(chosen).issubset(context_view.selectable(ctx)) or
            any(o.type != 'EMPTY' or o.empty_display_type == 'IMAGE' or o.mode != 'OBJECT' or
                o.is_instancer or o.instance_type != 'NONE' or o.rigid_body_constraint or
                not wire_rest._local(o) or not o.visible_get(view_layer=ctx.view_layer, viewport=view)
                for o in chosen)):
        raise ValueError(_PICK)
    if full and layer_cleanup._shared(ctx, set(chosen)):
        raise ValueError('Use attachment points exclusive to this scene and outside collection instances')
    graph = ctx.evaluated_depsgraph_get() if full else ctx.view_layer.depsgraph
    if (not graph or graph.mode != 'VIEWPORT' or
            graph.scene_eval.frame_current_final != ctx.scene.frame_current_final):
        raise ValueError(_STALE)
    objects = (active, chosen[1] if chosen[0] == active else chosen[0])
    coords = []
    for obj in objects:
        evaluated = obj.evaluated_get(graph)
        if not evaluated.is_evaluated or evaluated.original != obj:
            raise ValueError(_STALE)
        coords.append(tuple(evaluated.matrix_world.translation))
    distance = (Vector(coords[1]) - Vector(coords[0])).length
    if not 0.001 <= distance <= 1000 or not all(isfinite(v) for p in coords for v in p):
        raise ValueError(_RANGE)
    # Match both the local mesh coordinates and Stretch To's RNA rest length.
    length = _FLOAT.unpack(_FLOAT.pack(distance))[0]
    stamp = (command, ctx.workspace.session_uid, ctx.scene.session_uid, ctx.view_layer.as_pointer(),
             view.as_pointer(), ctx.scene.frame_current_final,
             tuple((obj.session_uid, obj.name, point) for obj, point in zip(objects, coords)))
    return stamp, objects, tuple(coords), length


def available(context, command):
    try:
        _scope(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _PICK


def target(context, command):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


def _belly(mesh, length, op):
    # Split the axial sampling at the actual peak so the widest ring is always present.
    n, sides = op.sections, op.sides
    verts = [(0.0, 0.0, 0.0)]
    faces = []
    for i in range(1, 2 * n):
        t = op.peak * i / n if i <= n else op.peak + (1.0 - op.peak) * (i - n) / n
        radius = op.radius * sin(pi * i / (2 * n)) ** op.taper
        for j in range(sides):
            angle = 2 * pi * j / sides
            verts.append((radius * sin(angle), length * t, radius * cos(angle)))
    tip = len(verts)
    verts.append((0.0, length, 0.0))
    for j in range(sides):
        a, b = 1 + j, 1 + (j + 1) % sides
        faces.append((0, b, a))
        for _ in range(2 * n - 2):
            faces.append((a, b, b + sides, a + sides))
            a += sides
            b += sides
        faces.append((a, b, tip))
    mesh.from_pydata(verts, [], faces, shade_flat=False)
    mesh.update()


def _create(ctx, op, objects, coords, length):
    start, end = objects[::-1] if op.reverse else objects
    first, last = map(Vector, coords[::-1] if op.reverse else coords)
    mesh = bpy.data.meshes.new('Attached Muscle Belly')
    obj = None
    try:
        _belly(mesh, length, op)
        obj = bpy.data.objects.new('Attached Muscle Belly', mesh)
        obj.hide_render = True
        obj.location = first
        obj.rotation_mode = 'QUATERNION'
        obj.rotation_quaternion = Vector((0, 1, 0)).rotation_difference((last - first).normalized())
        obj.shape_key_add(name='Basis', from_mix=False)
        key = obj.shape_key_add(name='Belly Radius', from_mix=False)
        key.slider_min = -0.9
        for point in key.points:
            x, y, z = point.co
            point.co = (2 * x, y, 2 * z)

        follow = obj.constraints.new('COPY_LOCATION')
        follow.target = start
        follow.owner_space = follow.target_space = 'WORLD'
        aim = obj.constraints.new('STRETCH_TO')
        aim.target = end
        aim.owner_space = aim.target_space = 'WORLD'
        aim.keep_axis = 'SWING_Y'
        aim.use_bulge_max = True
        aim.bulge_max = 4
        aim.bulge_smooth = 0
        stretch._set(aim, length, op)
        ctx.scene.collection.objects.link(obj)
        ctx.view_layer.update()
        if (not follow.is_valid or not aim.is_valid or follow.target != start or aim.target != end or
                obj not in context_view.selectable(ctx)):
            raise ValueError(_FAILURE)
    except Exception:
        try:
            if obj is not None:
                bpy.data.objects.remove(obj, do_unlink=True)
            if mesh.users:
                raise RuntimeError
            bpy.data.meshes.remove(mesh)
        except _ERRORS:
            raise stretch._Incomplete
        raise


class OBJECT_OT_axismeld_muscle_creator(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_creator'
    bl_label = _TITLE[0]
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    reverse: BoolProperty(default=False, options={'SKIP_SAVE'})
    radius: FloatProperty(min=0.0001, max=500, default=0.2, subtype='DISTANCE', options={'SKIP_SAVE'})
    peak: FloatProperty(min=0.1, max=0.9, default=0.5, subtype='FACTOR', options={'SKIP_SAVE'})
    taper: FloatProperty(min=0.5, max=2.0, default=1.0, options={'SKIP_SAVE'})
    sections: IntProperty(min=2, max=32, default=8, options={'SKIP_SAVE'})
    sides: IntProperty(min=3, max=64, default=16, options={'SKIP_SAVE'})
    volume: BoolProperty(default=True, options={'SKIP_SAVE'})
    bulge: FloatProperty(min=0.0, max=2.0, default=1.0, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, objects, _, self._length = _scope(context, self.command, True)
            self._names = tuple(obj.name for obj in objects)
            self.radius = self._length * 0.15
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _PICK))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=470, title=_text(context, *_TITLE), translate=False)

    def draw(self, context):
        ui = self.layout

        def prop(name, en, zh):
            ui.prop(self, name, text=_text(context, en, zh), translate=False)

        first, last = self._names[::-1] if self.reverse else self._names
        ui.label(text=_text(context, 'Start', '起点') + ' · ' + first, translate=False)
        ui.label(text=_text(context, 'End', '终点') + ' · ' + last, translate=False)
        prop('reverse', 'Swap Attachments', '交换起止')
        ui.label(text=_text(context, 'Rest length (Blender units)', '静止长度（Blender 单位）')
                 + f' · {self._length:.6g}', translate=False)
        prop('radius', 'Belly Radius', '肌腹半径')
        prop('peak', 'Peak from Start', '腹峰位置（自起点）')
        prop('taper', 'Taper Exponent', '收尖指数')
        prop('sections', 'Segments on Each Side of Peak', '腹峰每侧分段')
        prop('sides', 'Around', '周向段数')
        prop('volume', 'Volume Compensation', '体积补偿')
        if self.volume:
            prop('bulge', 'Bulge', '膨胀')
        ui.label(text=_text(context, 'Follows both origins. Avoid coincident endpoints during animation.',
                            '跟随两端原点，动画过程中请避免两端重合。'), translate=False, icon='INFO')
        ui.label(text=_text(context, 'Rendering off. Adjust the Belly Radius shape key after creation.',
                            '关闭渲染。创建后可用 Belly Radius 形态键调整半径。'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, objects, coords, length = _scope(ctx, self.command, True)
                if stamp != self._stamp or not all(map(isfinite, (self.radius, self.peak, self.taper, self.bulge))):
                    raise ValueError(_STALE)
                _create(ctx, self, objects, coords, length)
        except stretch._Incomplete:
            self.report({'ERROR'}, _text(context, 'Incomplete rollback. Undo this operation.',
                                       '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _FAILURE))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_creator('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {KEY: lambda context: available(context, KEY)[0]}
classes = (OBJECT_OT_axismeld_muscle_creator,)
