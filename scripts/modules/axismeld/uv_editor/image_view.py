# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Image presentation without changing the original, its users or global sampling.

The image engine uses nearest-neighbor sampling. Filtering, display curves
and square views use a disposable image. Keep the pixel dimensions unchanged for
Blender's native pixel snapping, density and measurement tools.
"""
import bpy

from . import translate as t

_previews = {}
_paused = {}


def find(uid):
    return next((image for image in bpy.data.images if image.session_uid == uid), None)


def source_image(space):
    image = space.image
    if not image:
        return None
    entry = _previews.get(image.session_uid)
    return find(entry[0]) if entry else image


def _filter(pixels):
    # Separable tent prefilter in stripes. Peak scratch space stays bounded,
    # even for large, non-square textures. Clamp at the outermost texels.
    import numpy as np

    for values in (pixels, pixels.swapaxes(0, 1)):
        for i in range(0, len(values), 32):
            stripe = values[i:i + 32]
            scratch = stripe.copy()
            stripe *= .5
            stripe[:, 1:] += .25 * scratch[:, :-1]
            stripe[:, :-1] += .25 * scratch[:, 1:]
            stripe[:, 0] += .25 * scratch[:, 0]
            stripe[:, -1] += .25 * scratch[:, -1]


def _create(context, image, square, smooth, adjustments):
    width, height = image.size
    if width < 1 or height < 1:
        raise ValueError(t(context, 'The image has no pixel buffer', '图像没有可用的像素'))
    if image.source == 'TILED':
        if adjustments:
            raise ValueError(t(context, 'Choose a still image', '请选择静态图像'))
        if image.is_dirty or smooth:
            raise ValueError(t(context, 'UDIM previews use native unfiltered tiles. Save edits before switching ratio',
                               'UDIM 使用原生未过滤平铺，请先保存编辑再切换比例'))
        preview = image.copy()
        preview.use_fake_user = False
        preview.is_runtime_data = True
        preview.name = '.UV Display'
        preview.display_aspect = height, width
        return preview
    if image.source not in {'FILE', 'GENERATED'} or image.channels != 4:
        raise ValueError(t(context, 'Choose a still RGBA texture for this display mode',
                           '请为此显示模式选择静态 RGBA 贴图'))
    import numpy as np

    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    if smooth:
        _filter(pixels.reshape(height, width, 4))
    if adjustments:
        from . import colors
        colors.transform(context, image, pixels, adjustments)
    preview = bpy.data.images.new('.UV Display', width, height, alpha=True,
                                  float_buffer=bool(adjustments or image.is_float),
                                  is_data=not adjustments and image.colorspace_settings.is_data)
    try:
        preview.is_runtime_data = True
        if not adjustments:
            preview.colorspace_settings.name = image.colorspace_settings.name
        preview.alpha_mode = image.alpha_mode
        preview.display_aspect = (height, width) if square else tuple(image.display_aspect)
        preview.pixels.foreach_set(pixels)
        del pixels
        # Packing in memory clears Blender's unsaved-image flag. This runtime
        # ID has no source path and is never a target of Save All Images.
        preview.pack()
        return preview
    except Exception:
        bpy.data.images.remove(preview)
        raise


def _spaces():
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == 'IMAGE_EDITOR':
                    yield space


def _drop(uid):
    _previews.pop(uid, None)
    preview = find(uid)
    if not preview or not preview.is_runtime_data:
        return
    if bpy.data.user_map(subset=[preview]).get(preview):
        # A deliberate, independent data-block reference takes ownership.
        preview.is_runtime_data = False
    else:
        bpy.data.images.remove(preview)
    if not _previews:
        _handlers(False)


def release(space):
    if not space.image or space.image.session_uid not in _previews:
        return
    uid = space.image.session_uid
    original, pin = _previews[uid][:2]
    space.image = find(original)
    space.use_image_pin = pin
    if not any(s.image and s.image.session_uid == uid for s in _spaces()):
        _drop(uid)


def enabled(space, key):
    entry = _previews.get(space.image.session_uid) if space.image else None
    index = 2 if key == 'image_ratio' else 3
    return not entry or not entry[index]


def adjustment(space):
    entry = _previews.get(space.image.session_uid) if space.image else None
    return entry[4] if entry else None


def toggle(context, key):
    present(context, key, adjustment(context.space_data))


def present(context, key=None, adjustments=None):
    space = context.space_data
    image = source_image(space)
    if not image:
        raise ValueError(t(context, 'Choose an image in Textures', '请先在纹理菜单中选择图像'))
    entry = _previews.get(space.image.session_uid, (None, space.use_image_pin, False, False))
    square, smooth = entry[2:4]
    if key == 'image_ratio':
        square = not square
    elif key == 'unfiltered':
        smooth = not smooth
    if not square and not smooth and not adjustments:
        release(space)
        return
    try:
        preview = _create(context, image, square, smooth, adjustments)
    except (RuntimeError, MemoryError) as error:
        raise ValueError(t(context, 'Cannot build a temporary image preview', '无法创建临时图像预览')) from error
    release(space)
    _previews[preview.session_uid] = image.session_uid, entry[1], square, smooth, adjustments
    space.image = preview
    _handlers(True)


def assign(space, image):
    release(space)
    space.image = image


def prune(live):
    if not _previews or _paused:
        return
    active = set()
    for space in _spaces():
        if space.image and space.image.session_uid in _previews:
            if space.as_pointer() in live and source_image(space):
                active.add(space.image.session_uid)
            else:
                release(space)
    for uid in set(_previews) - active:
        _drop(uid)


def _before_save(*_):
    # Serialize the real image pointer even with the preview on screen.
    for space in _spaces():
        if space.image and space.image.session_uid in _previews:
            uid = space.image.session_uid
            original, pin = _previews[uid][:2]
            _paused[space.as_pointer()] = uid
            space.image = find(original)
            space.use_image_pin = pin


def _after_save(*_):
    for space in _spaces():
        uid = _paused.get(space.as_pointer())
        if uid in _previews and space.image and space.image.session_uid == _previews[uid][0]:
            preview = find(uid)
            if preview:
                space.image = preview
    _paused.clear()


def clear(*_):
    _paused.clear()
    prune(set())
    _handlers(False)


def _handlers(enabled):
    for group, callback in ((bpy.app.handlers.save_pre, _before_save), (bpy.app.handlers.save_post, _after_save),
                            (bpy.app.handlers.save_post_fail, _after_save), (bpy.app.handlers.undo_pre, clear),
                            (bpy.app.handlers.redo_pre, clear)):
        if enabled and callback not in group:
            group.append(callback)
        elif not enabled and callback in group:
            group.remove(callback)
