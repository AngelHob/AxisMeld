# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Register the isolated AxisMeld UV editor contribution."""
import bpy
from bpy.props import PointerProperty
from bl_ui.space_image import IMAGE_HT_header, IMAGE_HT_tool_header

from axismeld.uv_editor import actions, brush, checker, display, header, icons, isolate, marking, sets, settings, shortcuts, surface, viewport
from axismeld.uv_editor.pack import AXISMELD_OT_uv_pack_pixels
from axismeld.uv_editor.toolkit import IMAGE_PT_axismeld_uv_tools

_classes = (settings.AXISMELD_PG_uv_fields, actions.AXISMELD_OT_uv_view, actions.AXISMELD_OT_uv_command,
            AXISMELD_OT_uv_pack_pixels, brush.AXISMELD_OT_uv_stroke,
            sets.AXISMELD_OT_uv_sets, shortcuts.AXISMELD_OT_uv_shortcut,
            marking.AXISMELD_OT_uv_marking, viewport.AXISMELD_OT_uv_viewport,
            viewport.AXISMELD_OT_uv_preview, surface.AXISMELD_OT_uv_surface, *header.classes, IMAGE_PT_axismeld_uv_tools)
_hooks = ((IMAGE_HT_header, header.menu_bar), (IMAGE_HT_tool_header, header.view_bar))
_registered = []


def _remove_fields():
    del bpy.types.WindowManager.axismeld_uv_fields


def register():
    if _registered:
        return
    dictionary = {
        **settings.TEXT,
        ('AxisMeldUV', 'UV Sets'): 'UV 集',
        ('*', 'UV Toolkit'): 'UV 工具包',
        ('AxisMeldUV', 'UV Toolkit'): 'UV 工具包',
        ('AxisMeldUV', '3D UV Brush'): '3D UV 笔刷',
        ('AxisMeldUV', 'Checker Preview in 3D'): '3D 棋盘格预览',
        ('AxisMeldUV', 'UV Marking Menu'): 'UV 热盒',
        ('AxisMeldUV', 'UV Editor View'): 'UV 编辑器视图',
        ('AxisMeldUV', AXISMELD_OT_uv_pack_pixels.bl_label): '按像素间距打包 UV 壳',
    }
    try:
        bpy.app.translations.register(__name__, {'zh_HANS': dictionary})
        _registered.append((bpy.app.translations.unregister, (__name__,)))
        for cls in _classes:
            bpy.utils.register_class(cls)
            _registered.append((bpy.utils.unregister_class, (cls,)))
        bpy.types.WindowManager.axismeld_uv_fields = PointerProperty(
            type=settings.AXISMELD_PG_uv_fields, options={'SKIP_SAVE'})
        _registered.append((_remove_fields, ()))
        shortcuts.register()
        for owner, draw in _hooks:
            owner.prepend(draw)
            _registered.append((owner.remove, (draw,)))
    except Exception:
        unregister()
        raise


def unregister():
    surface.clear()
    checker.clear()
    marking.clear()
    shortcuts.clear()
    header.clear()
    icons.clear()
    brush.clear()
    display.clear()
    isolate.clear()
    while _registered:
        cleanup, args = _registered.pop()
        cleanup(*args)
