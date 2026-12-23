# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Square texture padding in pixels on top of Blender's native island packer."""
from array import array
from math import floor, isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, IntProperty
from bpy.types import Operator

from . import can_edit, translate as _t


def _visible_uvs(bm, layer):
    # The native packer only visits selected, visible mesh faces. Let Blender handle
    # UV sync, partial selections and pins within that set. It leaves topology intact.
    for face in bm.faces:
        if face.select and not face.hide:
            for loop in face.loops:
                yield loop[layer].uv


def _snapshot(context):
    for obj in context.objects_in_mode_unique_data:
        bm = bmesh.from_edit_mesh(obj.data)
        layer = bm.loops.layers.uv.active
        before = array('f', (v for point in _visible_uvs(bm, layer) for v in point))
        yield obj.data, bm, layer, before


def _restore(snapshot):
    for data, bm, layer, before in snapshot:
        for i, point in enumerate(_visible_uvs(bm, layer)):
            if point.x != before[2 * i] or point.y != before[2 * i + 1]:
                point[:] = before[2 * i:2 * i + 2]
        bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)


def _fits_tile(snapshot, margin):
    # A fraction too large for the shell count can produce an out-of-bounds result
    # even when the native operator returns FINISHED. Ignore unmoved pins/other UVs.
    low = [float('inf'), float('inf')]
    high = [-float('inf'), -float('inf')]
    for _, bm, layer, before in snapshot:
        for i, (u, v) in enumerate(_visible_uvs(bm, layer)):
            if u == before[2 * i] and v == before[2 * i + 1]:
                continue
            if not (isfinite(u) and isfinite(v)):
                return False
            low[0], low[1] = min(low[0], u), min(low[1], v)
            high[0], high[1] = max(high[0], u), max(high[1], v)
    if not isfinite(low[0]):
        return None
    # Leave room for floating point error at tile edges, including nonzero UDIMs.
    return all(hi <= floor(lo - margin + 1e-5) + 1 - margin + 1e-5 for lo, hi in zip(low, high))


class UV_OT_axismeld_uv_pack_pixels(Operator):
    bl_idname = 'uv.axismeld_uv_pack_pixels'
    bl_label = 'Pack UV Shells by Pixel Gap'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'REGISTER', 'UNDO'}

    resolution: IntProperty(name='Texture Size (px)', default=2048, min=16, max=65536)
    gap_px: IntProperty(name='Shell Gap (px)', default=8, min=0, max=4096)
    rotate: BoolProperty(name='Allow 90° Rotation', default=True)
    lock_pinned: BoolProperty(name='Lock Pinned Shells', default=True)

    @classmethod
    def poll(cls, context):
        return can_edit(context)

    @classmethod
    def description(cls, context, properties):
        return _t(context, 'Pack selected shells on the closest tile with a gap in pixels for a square texture',
                  '将选中的壳打包到最近的 UV 块，按方形贴图的像素设置壳间距')

    def invoke(self, context, event):
        image = context.space_data.image
        if image and not self.properties.is_property_set('resolution'):
            width, height = image.size
            if 16 <= width == height <= 65536:
                self.resolution = width
        return context.window_manager.invoke_props_dialog(
            self, width=330, title=_t(context, self.bl_label, '按像素间距打包 UV 壳'),
            confirm_text=_t(context, 'Pack', '打包'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop(self, 'resolution', text=_t(context, 'Square Side (px)', '方形边长 (px)'), translate=False)
        layout.prop(self, 'gap_px', text=_t(context, 'Shell Gap (px)', '壳间距 (px)'), translate=False)
        layout.prop(self, 'rotate', text=_t(context, 'Allow 90° Rotation', '允许旋转 90°'), translate=False)
        layout.prop(self, 'lock_pinned', text=_t(context, 'Lock Pinned Shells', '锁定含固定点的壳'), translate=False)
        if self.gap_px >= self.resolution:
            layout.label(text=_t(context, 'Gap must be smaller than the texture', '间距需小于贴图边长'),
                         icon='ERROR', translate=False)
        else:
            pad = self.gap_px / 2
            layout.label(text=_t(context, f'Closest tile · {pad:g} px per side', f'最近 UV 块 · 单边留白 {pad:g} px'),
                         icon='INFO', translate=False)

    def execute(self, context):
        if self.gap_px >= self.resolution:
            self.report({'WARNING'}, _t(context, 'Gap must be smaller than the texture', '间距需小于贴图边长'))
            return {'CANCELLED'}
        # FRACTION expands each island on both sides. Two adjacent margins form one gap.
        # Use the fast bounding-box packer for this synchronous single-undo action.
        # The native Pack dialog still offers its full asynchronous shape search.
        margin = self.gap_px / (2 * self.resolution)
        snapshot = tuple(_snapshot(context))
        try:
            result = bpy.ops.uv.pack_islands(
                'EXEC_REGION_WIN', False, udim_source='CLOSEST_UDIM', shape_method='AABB',
                margin_method='FRACTION', margin=margin, scale=True, rotate=self.rotate,
                rotate_method='CARDINAL', pin=self.lock_pinned, pin_method='LOCKED', merge_overlap=False)
            fits = _fits_tile(snapshot, margin) if 'FINISHED' in result else None
        except Exception:
            _restore(snapshot)
            raise
        if fits is None:
            self.report({'INFO'}, _t(context, 'No UVs moved. Check selected faces and pins',
                                     'UV 未移动，请检查面选区和固定点'))
            return {'CANCELLED'}
        if not fits:
            _restore(snapshot)
            self.report({'WARNING'}, _t(context, 'Shells do not fit. Reduce the gap or check pins',
                                        '放不下所选壳，已恢复。请减小间距或检查固定点'))
            return {'CANCELLED'}
        return {'FINISHED'}
