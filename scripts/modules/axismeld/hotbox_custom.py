# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One context-sensitive shortcut to Blender's own Quick Favorites."""

COMMAND = 'hotbox.quick_favorites'
ROW = 'custom'
ITEM = 'custom.quick_favorites'


def available(context, command):
    if (command != COMMAND or getattr(getattr(context, 'area', None), 'type', None) != 'VIEW_3D' or
            getattr(getattr(context, 'region', None), 'type', None) != 'WINDOW'):
        return False, 'Requires a 3D viewport'
    try:
        import bpy
        if bpy.ops.screen.axismeld_quick_favorites.poll():
            return True, ''
    except (ImportError, AttributeError, RuntimeError):
        pass
    return False, 'No menu items found'


def root(context):
    if not available(context, COMMAND)[0]:
        return None
    from .hotbox_catalog import _node
    view = getattr(getattr(context, 'preferences', None), 'view', None)
    chinese = getattr(view, 'use_translate_interface', False) and view.language.startswith('zh')
    item = _node(ITEM, 'command', '快速收藏' if chinese else 'Quick Favorites', command=COMMAND)
    return _node(ROW, 'menu', '自定义' if chinese else 'Custom', presentation='list', children=(item,))


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    import bpy
    return bpy.ops.screen.axismeld_quick_favorites('EXEC_DEFAULT', False)
