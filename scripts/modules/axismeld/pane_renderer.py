# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Open the existing scene renderer menu or Render Properties after hotbox release."""

ROW = 'maya.pane.renderer.viewport_2_0'
MENU = 'view.renderer_menu'
OPTIONS = MENU + '.options'
COMMANDS = frozenset((MENU, OPTIONS))
_MENU_TYPE = 'VIEW3D_MT_axismeld_renderer'


def label(context):
    from bl_ui.space_axismeld_menubar import _engine_title
    from .custom_axis import text

    title = ''.join(c for c in _engine_title(context) if c.isprintable()).strip()[:36]
    caption = text(context, 'Scene Renderer', '场景渲染器')
    return (caption + ' · ' + title if title else caption) + '…'


def available(context, key):
    if key not in COMMANDS:
        return False, 'Unknown viewport command'
    if key == OPTIONS:
        from . import menubar_actions
        return menubar_actions.available(context, 'properties.render', hotbox=True)

    import bpy
    from bl_ui import space_axismeld_dock as dock
    if (bpy.app.background or not dock.hotbox_editor_available(context) or
            not hasattr(bpy.types, _MENU_TYPE) or not bpy.ops.wm.call_menu.poll()):
        return False, 'Source window is unavailable'
    return True, ''


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    from bl_ui import space_axismeld_dock as dock
    from . import menubar_actions

    scene_uid = context.scene.session_uid
    target = menubar_actions.render_target(context) if key == OPTIONS else None

    def after_release(ctx, _token):
        if ctx.scene.session_uid != scene_uid or not available(ctx, key)[0]:
            return {'CANCELLED'}
        if key == OPTIONS:
            if menubar_actions.render_target(ctx) != target:
                return {'CANCELLED'}
            return menubar_actions.run(ctx, 'properties.render', hotbox=True)
        import bpy
        return bpy.ops.wm.call_menu('INVOKE_DEFAULT', False, name=_MENU_TYPE)

    return dock._after_hotbox_release(context, after_release, defer=True)
