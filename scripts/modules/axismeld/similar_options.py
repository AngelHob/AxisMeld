# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native object and mesh similarity criteria."""

from functools import cache
from hashlib import sha256

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty
from bpy.types import Operator

from .cleanup_selection import _text

_DOMAINS = ('VERT', 'EDGE', 'FACE')
# Follow the actual comparisons in editmesh_select_similar.cc. In particular,
# the edge face-angle test always uses SIM_CMP_EQ.
_SCALARS = {'VERT_CREASE', 'EDGE_LENGTH', 'EDGE_CREASE', 'EDGE_BEVEL', 'FACE_AREA', 'FACE_PERIMETER'}
_COMPARE = _SCALARS | {'VERT_FACES', 'VERT_EDGES', 'EDGE_FACES', 'FACE_SIDES'}
_DIRECTIONS = {'VERT_NORMAL', 'EDGE_DIR', 'FACE_NORMAL'}
_THRESHOLD = _SCALARS | _DIRECTIONS | {'EDGE_FACE_ANGLE', 'FACE_COPLANAR'}


@cache
def _items(prop, prefix=''):
    # Keep strings alive for Python enum callbacks. The static list includes
    # exactly the optional criteria compiled into this Blender build.
    definition = bpy.ops.mesh.select_similar.get_rna_type().properties[prop]
    return [(item.identifier, item.name, item.description)
            for item in definition.enum_items_static if item.identifier.startswith(prefix)]


def _criteria(self, context):
    return _items('type', _DOMAINS[self.domain_index] + '_')


def _source(context):
    view = context.space_data
    obj = context.edit_object
    if (context.mode != 'EDIT_MESH' or getattr(view, 'type', '') != 'VIEW_3D' or
            not obj or obj != context.active_object or
            (view.local_view is not None and view.axismeld_isolate_counts()) or
            not bpy.ops.mesh.select_similar.poll()):
        return None
    mode = tuple(context.tool_settings.mesh_select_mode)
    if not any(mode):
        return None
    index = mode.index(True)
    objects = tuple(context.objects_in_mode_unique_data)
    if not any((ob.data.total_vert_sel, ob.data.total_edge_sel, ob.data.total_face_sel)[index]
               for ob in objects):
        return None
    return (index, mode, context.window.as_pointer(), context.screen.session_uid,
            context.area.as_pointer(), view.as_pointer(), context.scene.session_uid,
            context.view_layer.as_pointer(), bool(view.local_view), obj.session_uid,
            tuple(sorted((ob.session_uid, ob.data.session_uid) for ob in context.objects_in_mode)))


def _snapshot(context):
    source = _source(context)
    if source is None:
        return None
    index, mode = source[:2]
    meshes = []
    for obj in context.objects_in_mode_unique_data:
        bm = bmesh.from_edit_mesh(obj.data)
        if bm.select_mode != {domain for domain, enabled in zip(_DOMAINS, mode) if enabled}:
            return None
        elements = (bm.verts, bm.edges, bm.faces)[index]
        flags = bytes(elem.select | (elem.hide << 1) for elem in elements)
        if 3 in flags:
            return None
        meshes.append((obj.data.session_uid, len(bm.verts), len(bm.edges), len(bm.faces),
                       sha256(flags).digest()))
    return source, sorted(meshes)


class OBJECT_OT_axismeld_similar_options(Operator):
    bl_idname = 'object.axismeld_similar_options'
    bl_label = 'Select Similar Options'
    bl_options = {'INTERNAL', 'UNDO'}

    domain_index: IntProperty(min=0, max=2, options={'HIDDEN', 'SKIP_SAVE'})
    criterion: EnumProperty(items=_criteria, translation_context='Mesh', options={'SKIP_SAVE'})
    compare: EnumProperty(items=lambda self, context: _items('compare'), options={'SKIP_SAVE'})
    set_threshold: BoolProperty(default=False, options={'SKIP_SAVE'})
    threshold: FloatProperty(default=0.01, min=0.0, max=100000.0, soft_max=1.0,
                             step=0.01, precision=5, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _source(context) is not None

    def invoke(self, context, event):
        self._original = _snapshot(context)
        if self._original is None:
            self.report({'WARNING'}, _text(context, 'Select visible mesh components', '请选择可见网格组件'))
            return {'CANCELLED'}
        self.domain_index = self._original[0][0]
        self.criterion = _criteria(self, context)[0][0]
        self.compare = 'EQUAL'
        return context.window_manager.invoke_props_dialog(
            self, width=400, title=_text(context, 'Select Similar Options', '选择相似选项'),
            confirm_text=_text(context, 'Select', '选择'), translate=False)

    def check(self, context):
        return True

    def draw(self, context):
        layout = self.layout
        domain = (('Vertex', '顶点'), ('Edge', '边'), ('Face', '面'))[self.domain_index]
        layout.prop(self, 'criterion', text=_text(context, *domain), translate=False)
        if self.criterion in _COMPARE:
            layout.prop(self, 'compare', text=_text(context, 'Compare', '比较'), translate=False)
        if self.criterion in _THRESHOLD:
            layout.prop(self, 'set_threshold', text=_text(
                context, 'Set threshold and update native default', '设置阈值并更新原生默认值'), translate=False)
            if self.set_threshold:
                layout.prop(self, 'threshold', text=_text(context, 'Threshold', '阈值'), translate=False)
                if self.criterion in _DIRECTIONS:
                    layout.label(text=_text(context, '1.0 corresponds to 180°', '1.0 对应 180°'), translate=False)
                elif self.criterion == 'EDGE_FACE_ANGLE':
                    layout.label(text=_text(context, 'Radians', '弧度'), translate=False)

    def execute(self, context):
        if (not getattr(self, '_original', None) or self.domain_index != self._original[0][0] or
                _snapshot(context) != self._original):
            self.report({'WARNING'}, _text(context, 'View, mesh or selection changed', '视图、网格或选区已变化'))
            return {'CANCELLED'}
        kind = self.criterion
        if not any(kind == item[0] for item in _criteria(self, context)):
            return {'CANCELLED'}
        kwargs = {'type': kind, 'compare': self.compare if kind in _COMPARE else 'EQUAL'}
        if kind in _THRESHOLD and self.set_threshold:
            kwargs['threshold'] = self.threshold
        return bpy.ops.mesh.select_similar('EXEC_DEFAULT', False, **kwargs)


_OBJECT_MATCHES = (
    ('TYPE', 'Same object type', '相同物体类型'),
    ('COLOR', 'Similar object display color (RGB)', '相近的物体显示色（RGB）'),
    ('OBDATA', 'Shared object data', '共用物体数据'),
    ('MATERIAL', 'Active material in any slot', '任一槽使用活动材质'),
)


def _object_source(context):
    from .context_view import camera_hidden

    obj = context.active_object
    if (context.mode == 'OBJECT' and obj and obj == context.view_layer.objects.active and
            getattr(context.space_data, 'type', '') == 'VIEW_3D' and
            getattr(context.region, 'type', '') == 'WINDOW' and obj.select_get() and
            not obj.hide_select and obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) and
            not camera_hidden(context, obj)):
        return obj
    return None


def _reference(context, obj):
    from .menubar_runtime import source_token

    return (source_token(context), context.workspace.session_uid, context.space_data.as_pointer(),
            obj.session_uid, obj.type, obj.name, tuple(obj.color),
            getattr(obj.data, 'session_uid', 0), getattr(obj.active_material, 'session_uid', 0),
            frozenset(item.session_uid for item in context.selected_objects))


class OBJECT_OT_axismeld_similar_objects(Operator):
    bl_idname = 'object.axismeld_similar_objects'
    bl_label = 'Select Similar Objects'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    criterion: EnumProperty(items=[(key, label, '') for key, label, _ in _OBJECT_MATCHES],
                            default='TYPE', options={'SKIP_SAVE'})
    same_type: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _object_source(context) is not None

    def invoke(self, context, event):
        obj = _object_source(context)
        if obj is None:
            return {'CANCELLED'}
        if not self.show_options:
            return self.execute(context)
        self._source = _reference(context, obj)
        self._name = obj.name
        self._has_data = obj.data is not None
        self._has_material = obj.active_material is not None
        if not self._source[0]:
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=380, title=_text(context, 'Select Similar Objects', '选择相似物体'),
            confirm_text=_text(context, 'Add to Selection', '追加选择'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=_text(context, 'Reference', '参考物体') + ' · ' + self._name,
                     translate=False)
        for key, en, zh in _OBJECT_MATCHES:
            row = layout.row()
            row.enabled = {'OBDATA': self._has_data, 'MATERIAL': self._has_material}.get(key, True)
            row.prop_enum(self, 'criterion', key, text=_text(context, en, zh), translate=False)
        if self.criterion in {'COLOR', 'MATERIAL'}:
            layout.prop(self, 'same_type', text=_text(
                context, 'Only the same object type', '仅限相同物体类型'), translate=False)

    def execute(self, context):
        from .context_view import selectable

        obj = _object_source(context)
        if obj is None or (self.show_options and
                           getattr(self, '_source', None) != _reference(context, obj)):
            self.report({'WARNING'}, _text(context, 'View, reference or selection changed',
                                         '视图、参考物体或选区已变化'))
            return {'CANCELLED'}
        kind = self.criterion if self.show_options else 'TYPE'
        candidates = selectable(context)
        if (obj not in candidates or (kind == 'OBDATA' and obj.data is None) or
                (kind == 'MATERIAL' and obj.active_material is None)):
            return {'CANCELLED'}
        limit = self.same_type and kind in {'COLOR', 'MATERIAL'}
        objects = [item for item in candidates if not limit or item.type == obj.type]
        # Grouped reads selectable_bases, linked reads visible_bases.
        select = (bpy.ops.object.select_grouped if kind in {'TYPE', 'COLOR'}
                  else bpy.ops.object.select_linked)
        with context.temp_override(selectable_objects=objects, visible_objects=objects):
            return select('EXEC_DEFAULT', False, type=kind, extend=True)


classes = (OBJECT_OT_axismeld_similar_options, OBJECT_OT_axismeld_similar_objects)
