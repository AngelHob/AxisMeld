# SPDX-License-Identifier: GPL-2.0-or-later
"""A native one-index Hook per CV, on a separate curve."""
import bpy
from mathutils import Vector

from . import point_on_curve
from .translations import iface


def _curve(context):
    obj = point_on_curve._curve(context)
    if obj and 2 <= len(obj.data.splines[0].points) <= 32:
        return obj


def _state(context, obj):
    identity = point_on_curve._identity(context, obj)
    if identity:
        return identity, tuple((tuple(point.co), point.weight) for point in obj.data.splines[0].points)


class CURVE_OT_axismeld_cluster_curve(bpy.types.Operator):
    bl_idname = 'curve.axismeld_cluster_curve'
    bl_label = 'Hook Each CV on a Curve Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return not bpy.app.background and _curve(context) is not None

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        obj = _curve(context)
        self._origin = runtime.source_token(context)
        self._identity = _state(context, obj) if obj else None
        if not self._origin or not self._identity:
            self.report({'WARNING'}, 'Use a clamped NURBS curve with 2 to 32 visible CVs and positive weights')
            return {'CANCELLED'}
        self._name = obj.name
        return context.window_manager.invoke_props_dialog(self, width=430)

    def draw(self, _context):
        layout = self.layout
        layout.label(text=self._name, icon='CURVE_DATA', translate=False)
        layout.label(text=iface('Hooks and Empty controllers') + ' × ' + str(len(self._identity[1])),
                     icon='MOD_HOOK', translate=False)
        layout.label(text='The copy overlaps the original and is disabled for rendering.')
        layout.label(text='Move the world-space controllers to shape the copy.')

    def execute(self, context):
        from . import menubar_runtime as runtime
        origin = runtime._from_token(context, getattr(self, '_origin', ''), True)
        if origin is None:
            return {'CANCELLED'}
        with runtime._override(origin):
            obj = _curve(context)
            if not obj or _state(context, obj) != self._identity:
                self.report({'WARNING'}, 'Curve changed. Reopen Hook Each CV.')
                return {'CANCELLED'}
            return self._create(context, obj)

    def _create(self, context, obj):
        layer = context.view_layer
        data = copy = None
        controls = []
        try:
            data = obj.data.copy()
            copy = bpy.data.objects.new('Hook Curve ' + obj.name, data)
            copy.hide_render = True
            copy.matrix_world = obj.matrix_world.copy()
            context.collection.objects.link(copy)
            positions = [Vector(p.co[:3]) for p in data.splines[0].points]
            size = max(0.001, obj.dimensions.length * 0.025)
            for i, co in enumerate(positions, 1):
                target = bpy.data.objects.new(f'CV {i:02d} ' + obj.name, None)
                controls.append(target)
                target.location = obj.matrix_world @ co
                target.empty_display_size = size
                context.collection.objects.link(target)
            layer.update()
            if not all(item.visible_get(view_layer=layer, viewport=context.space_data)
                       for item in (copy, *controls)):
                raise RuntimeError('The active collection must display the copy and all controllers')
            for i, (target, co) in enumerate(zip(controls, positions)):
                hook = copy.modifiers.new(f'CV {i + 1:02d}', 'HOOK')
                hook.object = target
                hook.use_apply_on_spline = True
                hook.vertex_indices_set((i,))
                hook.center = co
                hook.falloff_type = 'NONE'
                hook.strength = 1.0
                hook.matrix_inverse = target.matrix_world.inverted() @ copy.matrix_world
            controls[0].select_set(True, view_layer=layer)
            layer.objects.active = controls[0]
            if not controls[0].select_get(view_layer=layer) or layer.objects.active != controls[0]:
                raise RuntimeError('Cannot select the first controller')
            obj.select_set(False, view_layer=layer)
        except Exception as error:
            try:
                for item in (copy, *controls):
                    if item is not None:
                        bpy.data.objects.remove(item, do_unlink=True)
                if data is not None and not data.users:
                    bpy.data.curves.remove(data)
                obj.select_set(True, view_layer=layer)
                layer.objects.active = obj
            except Exception as cleanup:
                self.report({'WARNING'}, f'Hook cleanup incomplete, undo required: {cleanup}')
                return {'FINISHED'}
            self.report({'WARNING'}, iface(str(error)))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (CURVE_OT_axismeld_cluster_curve,)
