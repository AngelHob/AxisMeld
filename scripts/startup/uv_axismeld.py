# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Register the isolated AxisMeld UV editor contribution."""
import bpy
from bpy.props import PointerProperty
from bl_ui.space_image import IMAGE_HT_header, IMAGE_HT_tool_header
from axismeld.workflows import uv

from axismeld.uv_editor import actions, brush, checker, display, header, icons, isolate, marking, materials, overlay, save, sets, settings, shortcuts, solvers, surface, viewport
from axismeld.uv_editor.lightmap import AXISMELD_OT_uv_lightmap
from axismeld.uv_editor.pack import AXISMELD_OT_uv_pack_pixels
from axismeld.uv_editor import material_control, material_filter, toolkit

_classes = (settings.AXISMELD_PG_uv_row, settings.AXISMELD_PG_uv_fields, actions.AXISMELD_OT_uv_view, actions.AXISMELD_OT_uv_command,
            *solvers.classes, AXISMELD_OT_uv_pack_pixels, AXISMELD_OT_uv_lightmap, brush.AXISMELD_OT_uv_stroke,
            materials.IMAGE_MT_axismeld_uv_materials, materials.IMAGE_MT_axismeld_uv_id_filter, *material_control.classes,
            sets.AXISMELD_OT_uv_sets, shortcuts.AXISMELD_OT_uv_shortcut,
            marking.AXISMELD_OT_uv_marking, viewport.AXISMELD_OT_uv_viewport,
            viewport.AXISMELD_OT_uv_preview, surface.AXISMELD_OT_uv_surface, *header.classes,
            toolkit.AXISMELD_UL_uv_tools, toolkit.AXISMELD_UL_uv_objects, toolkit.AXISMELD_UL_uv_layers,
            toolkit.IMAGE_PT_axismeld_uv_sets, toolkit.IMAGE_PT_axismeld_uv_materials, toolkit.IMAGE_PT_axismeld_uv_tools)
_hooks = ((IMAGE_HT_header, header.menu_bar), (IMAGE_HT_tool_header, header.view_bar))
_registered = []


def _remove_fields():
    del bpy.types.WindowManager.axismeld_uv_fields


def register():
    if _registered:
        return
    dictionary = {
        **settings.TEXT,
        **{('AxisMeldUV', en): zh for menu in (uv.MENUS, uv.SUBMENUS) for en, zh, _ in menu.values()},
        ('AxisMeldUV', 'UV Sets'): 'UV 集',
        ('AxisMeldUV', 'Material IDs'): '材质 ID',
        ('AxisMeldUV', 'Unfold UV Shells'): '展开 UV 壳',
        ('AxisMeldUV', 'Automatic UV Projection'): '自动 UV 投影',
        ('AxisMeldUV', 'Follow Active Quads'): '跟随活动四边面',
        ('AxisMeldUV', 'Arrange UV Shells'): '排列 UV 壳',
        ('AxisMeldUV', 'Stitch UV Borders'): '缝合 UV 边界',
        ('AxisMeldUV', 'Linear Align'): '线性对齐',
        ('*', 'UV Toolkit'): 'UV 工具包',
        ('AxisMeldUV', 'UV Toolkit'): 'UV 工具包',
        ('AxisMeldUV', '3D UV Brush'): '3D UV 笔刷',
        ('AxisMeldUV', 'Checker Preview in 3D'): '3D 棋盘格预览',
        ('AxisMeldUV', 'UV Marking Menu'): 'UV 热盒',
        ('AxisMeldUV', 'UV Editor View'): 'UV 编辑器视图',
        ('AxisMeldUV', 'Filter by Material ID'): '按材质 ID 过滤',
        ('AxisMeldUV', 'Lightmap Pack'): '光照贴图打包',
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
        overlay.register()
        _registered.append((overlay.unregister, ()))
        material_filter.register()
        _registered.append((material_filter.unregister, ()))
        save.register()
        _registered.append((save.unregister, ()))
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
    toolkit.clear()
    icons.clear()
    brush.clear()
    display.clear()
    isolate.clear()
    while _registered:
        cleanup, args = _registered.pop()
        cleanup(*args)
