# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Protected in-place bounds and independent, current-frame bounding meshes."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from . import replace_options
from .custom_axis import text


# Blender's BLI_bounds.hh corner order, with outward winding.
_FACES = ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1),
          (1, 5, 6, 2), (2, 6, 7, 3), (4, 0, 3, 7))


def _common(context):
    undo = context.preferences.edit
    return (context.mode == 'OBJECT' and context.scene and context.scene.is_editable and
            not context.scene.override_library and undo.use_global_undo and undo.undo_steps and
            not (context.screen and context.screen.is_animation_playing) and bool(context.selected_objects))


def direct_allowed(context):
    """Cheap poll for the existing destructive, modifier-free command."""
    return bool(_common(context) and all(obj.type == 'MESH' and replace_options._plain(obj, False)
                                         for obj in context.selected_objects))


def _selection(context):
    layer = context.view_layer
    selected = set(context.selected_objects)
    if selected != {obj for obj in layer.objects if obj.select_get(view_layer=layer)}:
        return None
    return selected


def direct_ready(context):
    if not direct_allowed(context):
        return False
    selected = _selection(context)
    if not selected or selected != set(context.selected_editable_objects):
        return False
    users = bpy.data.user_map(subset=selected | {obj.data for obj in selected})
    for obj in selected:
        bounds = obj.bound_box
        if (tuple(obj.users_scene) != (context.scene,) or users[obj.data] - {obj} or
                not obj.visible_get(view_layer=context.view_layer) or
                any(slot.link != 'DATA' for slot in obj.material_slots) or
                any(attr.name.startswith('.axm_') for attr in obj.data.attributes) or
                not all(isfinite(value) for p in bounds for value in p) or
                any(high <= low for low, high in zip(bounds[0], bounds[6]))):
            return False
        for user in users[obj] - set(obj.users_collection) - {context.scene}:
            if (not isinstance(user, bpy.types.Object) or user.parent != obj or
                    user.parent_type != 'OBJECT' or user.user_of_id(obj) != 1):
                return False
    return not any(obj in selected for inst in bpy.data.objects if inst.instance_collection
                   for obj in inst.instance_collection.all_objects)


def allowed(context):
    view, collection = context.space_data, context.collection
    if (not _common(context) or getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            not collection or not collection.is_editable or collection.library or collection.override_library or
            collection.hide_select or collection.hide_viewport or
            not context.view_layer.active_layer_collection.visible_get()):
        return False
    return all(obj.type == 'MESH' and obj.mode == 'OBJECT' and not obj.data.is_editmode and
               obj.instance_type == 'NONE' and not any(mod.type == 'NODES' for mod in obj.modifiers) and
               obj.visible_get(view_layer=context.view_layer, viewport=view)
               for obj in context.selected_objects)


def _snapshot(context):
    from .menubar_runtime import source_token

    token = source_token(context)
    if not token or not allowed(context):
        return None
    selected = _selection(context)
    if not selected:
        return None
    collection = context.collection
    if collection != context.scene.collection:
        if any(collection in scene.collection.children_recursive for scene in bpy.data.scenes
               if scene != context.scene):
            return None
        if any(inst.instance_collection and (inst.instance_collection == collection or
               collection in inst.instance_collection.children_recursive) for inst in bpy.data.objects):
            return None
    rows = tuple(sorted((obj.session_uid, obj.name, obj.data.session_uid, len(obj.data.vertices),
                         tuple(map(tuple, obj.matrix_world)),
                         tuple((mod.persistent_uid, mod.show_viewport) for mod in obj.modifiers))
                        for obj in selected))
    return (token, collection.session_uid, context.view_layer.active_layer_collection.as_pointer(),
            context.scene.frame_current_final, rows)


def _limits(mesh, matrix):
    """Transform actual vertices in blocks for a tight world box."""
    import numpy as np

    count = len(mesh.vertices)
    if not count:
        raise ValueError
    coords = np.empty(count * 3, dtype=np.float32)
    mesh.vertices.foreach_get('co', coords)
    coords.shape = (count, 3)
    if matrix is None:
        return coords.min(axis=0), coords.max(axis=0)
    low, high = np.full(3, np.inf), np.full(3, -np.inf)
    for start in range(0, count, 65536):
        block = coords[start:start + 65536] @ matrix[:3, :3].T + matrix[:3, 3]
        low = np.minimum(low, block.min(axis=0))
        high = np.maximum(high, block.max(axis=0))
    return low, high


def _box(low, high, matrix=None):
    import numpy as np

    if not (np.isfinite(low).all() and np.isfinite(high).all() and (high > low).all()):
        raise ValueError
    x, y, z = low
    a, b, c = high
    points = np.array(((x, y, z), (x, y, c), (x, b, c), (x, b, z),
                       (a, y, z), (a, y, c), (a, b, c), (a, b, z)), dtype=np.float64)
    faces = _FACES
    if matrix is not None:
        points = points @ matrix[:3, :3].T + matrix[:3, 3]
        if np.linalg.det(matrix[:3, :3]) < 0:
            faces = tuple(face[::-1] for face in faces)
    return points, faces


def _geometry(name, boxes):
    import numpy as np

    points = np.concatenate([points for points, _ in boxes])
    center = (points.min(axis=0) + points.max(axis=0)) * 0.5
    local = (points - center).astype(np.float32)
    if not (np.isfinite(local).all() and np.isfinite(center.astype(np.float32)).all()):
        raise ValueError
    for corners in local.reshape(-1, 8, 3):
        edges = corners[[4, 3, 1]].astype(np.float64) - corners[0]
        lengths = np.linalg.norm(edges, axis=1)
        if lengths.min() <= 0 or abs(np.linalg.det(edges)) <= 1e-7 * lengths.prod():
            raise ValueError
    faces = [tuple(index + 8 * i for index in face)
             for i, (_, shell) in enumerate(boxes) for face in shell]
    return name, center.tolist(), local.tolist(), faces


def _plan(context, op):
    import numpy as np

    suffix = op.suffix
    if not suffix or not suffix.isprintable() or suffix.strip() != suffix or len(suffix.encode('utf8')) > 48:
        raise ValueError

    def output_name(base):
        # Reserve the suffix when a Unicode source already fills Blender's ID name.
        budget = 63 - len(suffix.encode('utf8'))
        return base.encode('utf8')[:budget].decode('utf8', errors='ignore') + suffix

    objects = sorted(context.selected_objects, key=lambda obj: obj.session_uid)
    graph = context.evaluated_depsgraph_get()
    world = op.space == 'WORLD'
    low, high = np.full(3, np.inf), np.full(3, -np.inf)
    boxes = []
    for obj in objects:
        evaluated = obj.evaluated_get(graph)
        matrix = np.array(evaluated.matrix_world, dtype=np.float64)
        if not np.isfinite(matrix).all() or not evaluated.data:
            raise ValueError
        lo, hi = _limits(evaluated.data, matrix if world else None)
        if world:
            low, high = np.minimum(low, lo), np.maximum(high, hi)
        else:
            boxes.append(_box(lo, hi, matrix))
    if world:
        boxes.append(_box(low, high))
    if world or op.combine:
        base = objects[0].name if len(objects) == 1 else 'Selection'
        return [_geometry(output_name(base), boxes)]
    return [_geometry(output_name(obj.name), [box]) for obj, box in zip(objects, boxes)]


def _create(context, op, plan):
    objects, meshes = [], []
    try:
        for name, center, vertices, faces in plan:
            mesh = bpy.data.meshes.new(name)
            meshes.append(mesh)
            mesh.from_pydata(vertices, [], faces)
            mesh.update()
            obj = bpy.data.objects.new(name, mesh)
            objects.append(obj)
            obj.location = center
            obj.hide_render = True
            obj.display_type = 'WIRE'
        for obj in objects:
            context.collection.objects.link(obj)
        context.view_layer.update()
        selectable = set(context.selectable_objects)
        if any(not obj.hide_render or obj not in selectable or
               not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) for obj in objects):
            raise RuntimeError(text(context, 'The collection hides or locks the result', '结果在当前集合中隐藏或不可选'))
    except Exception as error:
        restored = True
        for obj in reversed(objects):
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except Exception:
                restored = False
        for mesh in meshes:
            try:
                if mesh.users:
                    restored = False
                else:
                    bpy.data.meshes.remove(mesh, do_unlink=False)
            except Exception:
                restored = False
        if not restored:
            op.report({'ERROR'}, text(context, 'Incomplete rollback. Undo this operation.',
                                      '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        op.report({'WARNING'}, str(error))
        return {'CANCELLED'}
    return {'FINISHED'}


class VIEW3D_OT_axismeld_bounds_options(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_bounds_options'
    bl_label = 'Geometry to Bounding Box Options'
    bl_options = {'INTERNAL', 'UNDO'}

    space: EnumProperty(items=(('WORLD', 'One World Box', ''), ('LOCAL', 'Local Boxes', '')),
                        default='WORLD', options={'SKIP_SAVE'})
    combine: BoolProperty(options={'SKIP_SAVE'})
    suffix: StringProperty(default='_BBox', options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        self._stamp = _snapshot(context)
        if not self._stamp:
            self.report({'WARNING'}, text(context, 'Select visible meshes and a local, unshared collection',
                                          '请选择可见网格以及本地、未共享的集合'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=470, title=text(context, 'Geometry to Bounding Box Options', '几何体转包围盒选项'),
            translate=False, confirm_text=text(context, 'Create', '创建'))

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        row.prop_enum(self, 'space', 'WORLD', text=text(context, 'One World Box', '全选世界包围盒'), translate=False)
        row.prop_enum(self, 'space', 'LOCAL', text=text(context, 'Local Boxes', '逐物体局部包围盒'), translate=False)
        if self.space == 'LOCAL':
            layout.prop(self, 'combine', text=text(context, 'Combine as separate shells in one mesh',
                                                   '合为一张网格，保留独立壳'), translate=False)
        layout.prop(self, 'suffix', text=text(context, 'Name suffix', '名称后缀'), translate=False)
        count = len(self._stamp[-1])
        layout.label(text=text(context, f'Keep {count} sources. Current frame, selected meshes only.',
                               f'保留 {count} 个原件。只取当前帧的选中网格。'), translate=False)
        layout.label(text=text(context, 'Wire display, no rendering, no materials or hierarchy.',
                               '线框显示，不参与渲染，不继承材质或层级。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime

        stamp = getattr(self, '_stamp', None)
        source = menubar_runtime._from_token(context, stamp[0], True) if stamp else None
        if source:
            with menubar_runtime._override(source):
                if stamp == _snapshot(bpy.context):
                    try:
                        plan = _plan(bpy.context, self)
                    except (ValueError, RuntimeError, OverflowError, MemoryError):
                        self.report({'WARNING'}, text(bpy.context, 'Use non-degenerate boxes and a valid suffix '
                                                      '(1–48 UTF-8 bytes)', '请使用非退化包围盒及有效后缀（1–48 UTF-8 字节）'))
                        return {'CANCELLED'}
                    return _create(bpy.context, self, plan)
        self.report({'WARNING'}, text(context, 'Selection, frame or collection changed. Confirm again.',
                                      '选择、帧或集合已更改，请重新确认。'))
        return {'CANCELLED'}


COMMAND_POLLS = {'object.geometry_to_bounds.options': allowed}
classes = (VIEW3D_OT_axismeld_bounds_options,)
