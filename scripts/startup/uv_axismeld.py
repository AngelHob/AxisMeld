# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Register the isolated AxisMeld UV editor contribution."""
import bpy
from bpy.props import PointerProperty
from bl_ui.space_image import IMAGE_HT_header, IMAGE_HT_tool_header
from axismeld.workflows import uv

from axismeld.uv_editor import (
    actions, brush, checker, colors, display, double_select, header, icons, isolate, marking, material_control, material_filter,
    materials, options, overlay, picking, precision, presets, save, search, sets, settings, shelf, shortcuts,
    snapshot, solvers, surface, texture_links, toolkit, viewport, warp,
)
from axismeld.uv_editor.lightmap import UV_OT_axismeld_uv_lightmap
from axismeld.uv_editor.pack import UV_OT_axismeld_uv_pack_pixels

_classes = (
    settings.AXISMELD_PG_uv_row, settings.AXISMELD_PG_uv_fields,
    actions.UV_OT_axismeld_uv_view, actions.UV_OT_axismeld_uv_command, shelf.UV_OT_axismeld_uv_shelf,
    isolate.UV_OT_axismeld_uv_isolate_set, *options.classes, *solvers.classes,
    UV_OT_axismeld_uv_pack_pixels, UV_OT_axismeld_uv_lightmap, brush.UV_OT_axismeld_uv_stroke,
    materials.IMAGE_MT_axismeld_uv_materials, materials.IMAGE_MT_axismeld_uv_id_filter, *material_control.classes,
    colors.UV_OT_axismeld_uv_colors, display.AXISMELD_GT_uv_pointer, display.AXISMELD_GGT_uv_pointer,
    precision.UV_OT_axismeld_uv_hold_step, precision.UV_OT_axismeld_uv_precision,
    double_select.UV_OT_axismeld_uv_double_select,
    picking.UV_OT_axismeld_uv_pick, presets.UV_OT_axismeld_uv_preset, search.UV_OT_axismeld_uv_find,
    snapshot.UV_OT_axismeld_uv_snapshot, warp.UV_OT_axismeld_uv_warp, texture_links.UV_OT_axismeld_uv_link_texture,
    sets.UV_OT_axismeld_uv_sets, shortcuts.UV_OT_axismeld_uv_shortcut, marking.UV_OT_axismeld_uv_marking,
    viewport.UV_OT_axismeld_uv_viewport, viewport.UV_OT_axismeld_uv_preview, surface.UV_OT_axismeld_uv_surface,
    *header.classes, toolkit.AXISMELD_UL_uv_tools, toolkit.AXISMELD_UL_uv_objects, toolkit.AXISMELD_UL_uv_layers,
    toolkit.IMAGE_PT_axismeld_uv_sets, toolkit.IMAGE_PT_axismeld_uv_materials, toolkit.IMAGE_PT_axismeld_uv_tools,
)
_hooks = ((IMAGE_HT_header, header.menu_bar), (IMAGE_HT_tool_header, header.view_bar))
_registered = []


@bpy.app.handlers.persistent
def _discard_floating_restore_on_exit(_user_exit):
    # Normal script reload restores the headers we temporarily changed. During
    # shutdown, unregister() runs *after* ED_screen_exit. Writing visibility then
    # calls ED_area_init again and leaks the newly installed event handlers.
    header._defaults.clear()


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
        ('AxisMeldUV', 'Search UV Commands'): '搜索 UV 命令',
        ('AxisMeldUV', 'UV Step Snap'): 'UV 步进捕捉',
        ('AxisMeldUV', 'Temporary UV Step Snap'): '临时 UV 步进捕捉',
        ('AxisMeldUV', 'Constrained UV Selection'): 'UV 约束选择',
        ('AxisMeldUV', 'UV Value Preset'): 'UV 数值预设',
        ('AxisMeldUV', 'UV Snapshot'): 'UV 快照',
        ('AxisMeldUV', 'Warp Image'): '变形图像',
        ('AxisMeldUV', 'Link Texture to UV Set'): '将纹理链接到 UV 集',
        ('AxisMeldUV', 'UV Tool Options'): 'UV 工具选项',
        ('AxisMeldUV', '3D UV Brush'): '3D UV 笔刷',
        ('AxisMeldUV', 'Checker Preview in 3D'): '3D 棋盘格预览',
        ('AxisMeldUV', 'UV Marking Menu'): 'UV 热盒',
        ('AxisMeldUV', 'UV Editor View'): 'UV 编辑器视图',
        ('AxisMeldUV', 'Filter by Material ID'): '按材质 ID 过滤',
        ('AxisMeldUV', 'Lightmap Pack'): '光照贴图打包',
        ('AxisMeldUV', UV_OT_axismeld_uv_pack_pixels.bl_label): '按像素间距打包 UV 壳',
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
        bpy.app.handlers.exit_pre.append(_discard_floating_restore_on_exit)
        _registered.append((bpy.app.handlers.exit_pre.remove, (_discard_floating_restore_on_exit,)))
        bpy.app.handlers.load_pre.append(sets.clear_clipboard)
        _registered.append((bpy.app.handlers.load_pre.remove, (sets.clear_clipboard,)))
        overlay.register()
        _registered.append((overlay.unregister, ()))
        material_filter.register()
        _registered.append((material_filter.unregister, ()))
        save.register()
        _registered.append((save.unregister, ()))
        shortcuts.register()
        bpy.types.UI_MT_button_context_menu.append(options.extra_options)
        _registered.append((bpy.types.UI_MT_button_context_menu.remove, (options.extra_options,)))
        for owner, draw in _hooks:
            owner.prepend(draw)
            _registered.append((owner.remove, (draw,)))
    except Exception:
        unregister()
        raise


def unregister():
    sets.clear_clipboard()
    surface.clear()
    checker.clear()
    marking.clear()
    picking.clear()
    precision.clear()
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
