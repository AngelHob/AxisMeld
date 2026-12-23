# SPDX-License-Identifier: GPL-2.0-or-later
"""Carry a managed displacement's signed height to a separate bump material."""

from hashlib import blake2b
from array import array
from math import isfinite
from uuid import uuid4

import bpy
from bpy.props import FloatProperty, StringProperty
from mathutils import Vector

from . import menubar_runtime, muscle_displace as displacement, surface_shaders
from .cleanup_selection import _text
from .translations import iface


KEY = 'deform.create_muscle_shader'
COMMANDS = (KEY,)
_TITLE = ('Displacement-Driven Bump Shading Copy', '位移驱动凹凸着色副本')
_IMAGE = 'Use a loaded local still image with a render UV map'
_ERRORS = displacement._ERRORS + (StopIteration, ArithmeticError)
_COUNTS = ('Point Count', 'Edge Count', 'Face Corner Count', 'Face Count')


def _scope(ctx, command, full=False):
    engine = ctx.scene.render.engine
    if command != KEY or not surface_shaders.supported(engine):
        raise ValueError('Use EEVEE or Cycles with a connected displacement copy')
    stamp, (owner, _, fields, _) = displacement._scope(ctx, displacement.ALL, full=full)
    guides = tuple(displacement._guide_stamp(field.value, full) for field in fields)
    mesh = owner.data
    uv = next((layer for layer in mesh.uv_layers if layer.active_render), None)
    uv_name = uv.name if uv else ''
    uv_digest = None
    if full and uv:
        coords = array('f', [0.0]) * (2 * len(mesh.loops))
        uv.uv.foreach_get('vector', coords)
        uv_digest = blake2b(coords, digest_size=16).digest()
    return (command, stamp, engine, guides, uv_name, uv_digest), owner, uv_name, fields


def target(context, command):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


def available(context, command):
    try:
        _scope(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else displacement._ALL


def _geometry(tree, owner, name):
    tree.is_modifier = True
    for side in ('INPUT', 'OUTPUT'):
        tree.interface.new_socket(name='Geometry', in_out=side, socket_type='NodeSocketGeometry')
    link = tree.links.new

    def node(kind, x, y, **values):
        n = tree.nodes.new(kind)
        n.location = (x * 215, y)
        for key, value in values.items():
            setattr(n, key, value)
        return n

    base = node('NodeGroupInput', 0, 170).outputs['Geometry']
    info = node('GeometryNodeObjectInfo', 0, 620, transform_space='ORIGINAL')
    info.inputs['Object'].default_value = owner
    info.inputs['As Instance'].default_value = False
    source = info.outputs['Geometry']
    position = node('GeometryNodeInputPosition', 1, -300).outputs['Position']
    sample = node('GeometryNodeSampleIndex', 2, -100, data_type='FLOAT_VECTOR', domain='POINT', clamp=False)
    link(source, sample.inputs['Geometry'])
    link(position, sample.inputs['Value'])
    link(node('GeometryNodeInputIndex', 1, -440).outputs[0], sample.inputs['Index'])
    diff = node('ShaderNodeVectorMath', 3, -160, operation='SUBTRACT')
    link(sample.outputs['Value'], diff.inputs[0])
    link(position, diff.inputs[1])
    height = node('ShaderNodeVectorMath', 4, -160, operation='DOT_PRODUCT')
    link(diff.outputs['Vector'], height.inputs[0])
    link(node('GeometryNodeInputNormal', 3, -400).outputs['Normal'], height.inputs[1])

    # Bypass sampling if either object no longer has the captured domain sizes.
    expected = displacement.muscle_bind._mesh_stamp(owner.data, False)
    valid = None
    for i, geo in enumerate((source, base)):
        size = node('GeometryNodeAttributeDomainSize', 1, 1800 - 900 * i, component='MESH')
        link(geo, size.inputs['Geometry'])
        for j, (label, count) in enumerate(zip(_COUNTS, expected)):
            y = 1800 - 900 * i - 215 * j
            same = node('FunctionNodeCompare', 2, y, data_type='INT', operation='EQUAL')
            link(size.outputs[label], same.inputs['A'])
            same.inputs['B'].default_value = count
            if valid is None:
                valid = same.outputs[0]
            else:
                both = node('FunctionNodeBooleanMath', 3, y, operation='AND')
                link(valid, both.inputs[0])
                link(same.outputs[0], both.inputs[1])
                valid = both.outputs[0]
    safe = node('GeometryNodeSwitch', 5, 80, input_type='FLOAT')
    link(valid, safe.inputs['Switch'])
    safe.inputs['False'].default_value = 0.0
    link(height.outputs['Value'], safe.inputs['True'])
    store = node('GeometryNodeStoreNamedAttribute', 6, 250, data_type='FLOAT', domain='POINT')
    store.inputs['Name'].default_value = name
    link(base, store.inputs['Geometry'])
    link(safe.outputs[0], store.inputs['Value'])
    link(store.outputs['Geometry'], node('NodeGroupOutput', 7, 250).inputs['Geometry'])


def _shader(mat, name, strength, image, uv_name):
    tree = mat.node_tree
    shader = next(n for n in tree.nodes if n.bl_idname == 'ShaderNodeBsdfPrincipled')
    link = tree.links.new

    def node(kind, x, y):
        n = tree.nodes.new(kind)
        n.location = (shader.location.x + x, shader.location.y + y)
        return n

    attr = node('ShaderNodeAttribute', -690, 10)
    attr.attribute_type = 'GEOMETRY'
    attr.attribute_name = name
    height = next(s for s in attr.outputs if s.identifier == 'Fac')
    if image:
        uv = node('ShaderNodeUVMap', -1210, -300)
        uv.uv_map = uv_name
        texture = node('ShaderNodeTexImage', -980, -300)
        texture.image = image
        link(uv.outputs['UV'], texture.inputs['Vector'])
        bw = node('ShaderNodeRGBToBW', -680, -300)
        link(texture.outputs['Color'], bw.inputs['Color'])
        multiply = node('ShaderNodeMath', -450, -50)
        multiply.operation = 'MULTIPLY'
        link(height, multiply.inputs[0])
        link(bw.outputs[0], multiply.inputs[1])
        height = multiply.outputs[0]
    bump = node('ShaderNodeBump', -220, -90)
    bump.inputs['Distance'].default_value = 1.0
    bump.inputs['Strength'].default_value = strength
    link(height, bump.inputs['Height'])
    link(bump.outputs['Normal'], shader.inputs['Normal'])
    tree.nodes.active = bump


def _loaded(image):
    return (image.library is None and image.override_library is None and image.has_data and
            image.source in {'FILE', 'GENERATED'} and image.type in {'IMAGE', 'UV_TEST'})


def _publish(ctx, owner, image, uv_name, strength):
    name = 'Displacement Bump'
    attr = 'axm_height_' + uuid4().hex
    obj = mesh = tree = material = None
    try:
        mesh = owner.data.copy()
        mesh.use_fake_user = False
        mesh.name = name
        del mesh[displacement._TAG]
        mesh.materials.clear()
        material = bpy.data.materials.new(name)
        _shader(material, attr, strength, image, uv_name)
        mesh.materials.append(material)
        obj = bpy.data.objects.new(name, mesh)
        obj.hide_render = True
        matrix = owner.matrix_world.copy()
        xmin, xmax = min(v.co.x for v in mesh.vertices), max(v.co.x for v in mesh.vertices)
        matrix.translation += matrix.to_3x3() @ Vector((max(0.1, 1.2 * (xmax - xmin)), 0, 0))
        if not all(isfinite(v) for v in matrix.translation):
            raise ValueError(displacement._BAD)
        obj.matrix_world = matrix
        tree = bpy.data.node_groups.new(name, 'GeometryNodeTree')
        _geometry(tree, owner, attr)
        obj.modifiers.new(name, 'NODES').node_group = tree
        ctx.scene.collection.objects.link(obj)
        ctx.view_layer.update()
        if obj not in displacement.context_view.selectable(ctx):
            raise ValueError(displacement._BAD)
    except Exception:
        incomplete = False
        for collection, block in ((bpy.data.objects, obj), (bpy.data.node_groups, tree),
                                  (bpy.data.meshes, mesh), (bpy.data.materials, material)):
            if block is None:
                continue
            try:
                if block is not obj and block.users:
                    raise RuntimeError
                collection.remove(block, do_unlink=True)
            except _ERRORS:
                incomplete = True
        if incomplete:
            raise displacement._Incomplete
        raise


class OBJECT_OT_axismeld_muscle_shader(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_shader'
    bl_label = _TITLE[0]
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    strength: FloatProperty(min=0.001, max=1.0, default=1.0, options={'SKIP_SAVE'})
    image_name: StringProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, owner, self._uv, fields = _scope(context, self.command, True)
            self._owner = owner.name
            self._guides = tuple(field.value.name for field in fields)
            self._images = {i.name: i.session_uid for i in bpy.data.images if _loaded(i)} if self._uv else {}
            self.image_name = ''
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else displacement._BAD))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=500, title=_text(context, *_TITLE), translate=False)

    def draw(self, context):
        ui = self.layout
        ui.label(text=self._owner, icon='MESH_DATA', translate=False)
        for name in self._guides:
            ui.label(text=name, icon='MOD_DISPLACE', translate=False)
        ui.prop(self, 'strength', text=_text(context, 'Bump Strength', '凹凸强度'), slider=True, translate=False)
        if self._images:
            ui.prop_search(self, 'image_name', bpy.data, 'images',
                           text=_text(context, 'Image (optional)', '图像（可选）'), translate=False)
            ui.label(text=_text(context, 'Loaded local still images only. UV', '仅已载入的本地静态图像，UV')
                     + ' · ' + self._uv, translate=False)
        else:
            ui.label(text=_text(context, 'No render UV or loaded image. Use height alone.',
                                '无渲染 UV 或可用图像，仅使用位移高度。'), translate=False)
        ui.label(text=_text(context, 'New base copy beside the source. Rendering off. Use Material Preview.',
                            '在源旁创建基底副本，关闭渲染。请用材质预览查看。'), translate=False)
        ui.label(text=_text(context, 'Only varying height affects shading. Keep base positions and vertex order.',
                            '仅高度变化产生凹凸。请保持双方基底坐标与点序。'), translate=False, icon='INFO')

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, owner, uv_name, _ = _scope(ctx, self.command, True)
                if stamp != self._stamp or not isfinite(self.strength) or self.strength <= 0:
                    raise ValueError(displacement._STALE)
                image = None
                if self.image_name:
                    matches = [i for i in bpy.data.images if i.name == self.image_name]
                    if len(matches) != 1:
                        raise ValueError(_IMAGE)
                    image = matches[0]
                    if not _loaded(image) or self._images.get(image.name) != image.session_uid:
                        raise ValueError(_IMAGE)
                _publish(ctx, owner, image, uv_name, self.strength)
        except displacement._Incomplete:
            self.report({'ERROR'}, _text(context, 'Incomplete rollback. Undo this operation.',
                                       '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else displacement._BAD))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_shader('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {KEY: lambda context: available(context, KEY)[0]}
classes = (OBJECT_OT_axismeld_muscle_shader,)
