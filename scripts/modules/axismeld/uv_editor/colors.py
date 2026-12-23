# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Local diagnostics over the host's active OpenColorIO configuration."""
from typing import NamedTuple

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, StringProperty

from . import display, image_view, in_editor, translate as t

CONTROLS = ('exposure', 'gamma', 'view_transform')
_enum_items = {}


class Adjustment(NamedTuple):
    exposure: float = 0.
    gamma: float = 1.
    view_transform: str = ''
    use_exposure: bool = True
    use_gamma: bool = True
    use_view_transform: bool = False

    def enabled(self, key):
        return getattr(self, 'use_' + key) and getattr(self, key) != getattr(Adjustment(), key)

    def applied(self):
        return any(self.enabled(k) for k in CONTROLS)


def _config(context):
    import PyOpenColorIO as ocio

    config = ocio.GetCurrentConfig()
    device = context.scene.display_settings.display_device
    if device not in config.getDisplays():
        raise ValueError(t(context, 'No matching OCIO display', '当前色彩配置中未找到此显示设备'))
    return config, device


def _views(self, context):
    if context is None:
        return []
    try:
        config, device = _config(context)
        names = tuple(config.getViews(device))
    except (ValueError, RuntimeError, ImportError):
        return []
    # Dynamic enum strings must outlive the layout that references them.
    if names not in _enum_items:
        _enum_items[names] = [(name, name, '', i) for i, name in enumerate(names)]
    return _enum_items[names]


def transform(context, image, pixels, settings):
    """Convert to linear, expose, apply a display view and finally display gamma.

    The image engine applies the default display view to generated images.
    Invert it on the way back to a scene-linear preview, to avoid two passes.
    Process small strips of RGB. OCIO display LUTs must not transform alpha.
    """
    import numpy as np
    import PyOpenColorIO as ocio

    config, device = _config(context)
    default = config.getDefaultView(device)
    view = settings.view_transform if settings.use_view_transform else default
    if not view or view not in config.getViews(device):
        raise ValueError(t(context, 'Select a current display view', '请选择当前显示设备的视图变换'))
    linear = 'scene_linear'
    decode = forward = inverse = None
    if not image.is_float and not image.colorspace_settings.is_data:
        decode = config.getProcessor(image.colorspace_settings.name, linear).getDefaultCPUProcessor()
    gamma = settings.gamma if settings.use_gamma else 1.
    if view != default or gamma != 1.:
        forward = config.getProcessor(linear, device, view, ocio.TRANSFORM_DIR_FORWARD).getDefaultCPUProcessor()
        inverse = config.getProcessor(linear, device, default, ocio.TRANSFORM_DIR_INVERSE).getDefaultCPUProcessor()
    scale = 2. ** settings.exposure if settings.use_exposure else 1.
    pixels = pixels.reshape(-1, 4)
    for start in range(0, len(pixels), 65536):
        rgba = pixels[start:start + 65536]
        rgb = np.ascontiguousarray(rgba[:, :3])
        if image.alpha_mode == 'PREMUL':
            alpha = rgba[:, 3:]
            np.divide(rgb, alpha, out=rgb, where=alpha > 0.)
        if decode:
            decode.applyRGB(rgb)
        rgb *= scale
        if forward:
            forward.applyRGB(rgb)
            if gamma != 1.:
                np.maximum(rgb, 0., out=rgb)
                np.power(rgb, 1. / gamma, out=rgb)
            inverse.applyRGB(rgb)
        if image.alpha_mode == 'PREMUL':
            rgb *= alpha
        rgba[:, :3] = rgb


def active(context, key):
    current = image_view.adjustment(context.space_data)
    return bool(current and current.enabled(key))


def _current(context):
    space = context.space_data
    current = image_view.adjustment(space)
    if current:
        return current
    previous = display.state(context).get('color_memory')
    if previous and previous[0] == image_view.source_image(space).session_uid:
        # Switching/reloading images ends a preview. Remember values, but
        # do not turn unrelated corrections back on with the next toggle.
        old = previous[1]
        return old._replace(use_exposure=old.exposure == 0., use_gamma=old.gamma == 1.,
                            use_view_transform=False)
    return Adjustment(view_transform=context.scene.view_settings.view_transform)


class UV_OT_axismeld_uv_colors(bpy.types.Operator):
    bl_idname = 'uv.axismeld_uv_colors'
    bl_label = 'UV Image Display'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL'}

    action: StringProperty(default='colors', options={'SKIP_SAVE', 'HIDDEN'})
    exposure: FloatProperty(default=0., min=-32., max=32., soft_min=-5., soft_max=5., options={'SKIP_SAVE'})
    gamma: FloatProperty(default=1., min=.01, max=10., soft_min=.1, soft_max=3., options={'SKIP_SAVE'})
    view_transform: EnumProperty(items=_views, options={'SKIP_SAVE'})
    use_exposure: BoolProperty(default=True, options={'SKIP_SAVE'})
    use_gamma: BoolProperty(default=True, options={'SKIP_SAVE'})
    use_view_transform: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        if not in_editor(context):
            return False
        image = image_view.source_image(context.space_data)
        return bool(image and image.source in {'FILE', 'GENERATED'})

    def invoke(self, context, event):
        items = _views(self, context)
        if not items:
            self.report({'WARNING'}, t(context, 'No OCIO views for this display', '当前显示设备没有可用视图变换'))
            return {'CANCELLED'}
        current = _current(context)
        if self.action in CONTROLS and getattr(current, self.action) != getattr(Adjustment(), self.action):
            return self.execute(context)
        for key, value in current._asdict().items():
            if key == 'view_transform' and value not in {item[0] for item in items}:
                value = items[0][0]
            setattr(self, key, value)
        if self.action in CONTROLS:
            setattr(self, 'use_' + self.action, True)
        self.action = 'colors'
        self.target = image_view.source_image(context.space_data).session_uid
        return context.window_manager.invoke_props_dialog(
            self, width=340, title=t(context, 'UV Image Display', 'UV 图像显示'))

    def draw(self, context):
        from axismeld.workflows import uv
        layout = self.layout
        image = image_view.source_image(context.space_data)
        if not image or image.session_uid != getattr(self, 'target', image.session_uid):
            layout.label(text=t(context, 'Image changed', '图像已更改'), icon='ERROR', translate=False)
            return
        layout.label(text=image.name, icon='IMAGE_DATA', translate=False)
        for key in CONTROLS:
            row = layout.row(align=True)
            row.prop(self, 'use_' + key, text='')
            cell = row.row(align=True)
            cell.active = getattr(self, 'use_' + key)
            cell.prop(self, key, text=t(context, *uv.TOOLKIT_ACTIONS[key][:2]), translate=False)
        layout.label(text=t(context, 'Editor preview only. Rendering is unchanged.',
                            '只调整此处的预览。场景渲染保持原样。'), icon='INFO', translate=False)

    def execute(self, context):
        image = image_view.source_image(context.space_data)
        if not image or getattr(self, 'target', image.session_uid) != image.session_uid:
            return {'CANCELLED'}
        if self.action in CONTROLS:
            current = _current(context)
            values = current._replace(**{'use_' + self.action: not active(context, self.action)})
        else:
            values = Adjustment(*(getattr(self, name) for name in Adjustment._fields))
        try:
            image_view.present(context, adjustments=values if values.applied() else None)
        except (ValueError, ImportError, RuntimeError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        display.observe(context)
        display.state(context)['color_memory'] = image.session_uid, values
        context.area.tag_redraw()
        return {'FINISHED'}
