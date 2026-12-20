# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reopen one reviewed top-bar entry in the palette's original 3D View."""

import sys

import bpy
from axismeld import menubar_native as native
from axismeld.translations import iface
from axismeld.workflows import rendering
from axismeld.workspace_native_groups import GROUPS


_KINDS = {'native', 'native_group', 'animation_native', 'rigging_native',
          'skin_weight', 'help_operator', 'engine_selector'}


def supports(node):
    return isinstance(node, dict) and node.get('kind') in _KINDS


def caption(context, node):
    from . import space_axismeld_menubar as bar

    if not supports(node):
        return ''
    if node['kind'] == 'native_group':
        group = GROUPS.get(node.get('group_key'))
        if group:
            return iface(group['label'])
    return iface(node.get('label', ''), bar._caption_context(node))


def _original(bar, context, node):
    """Return the host's own record, including its original options or filtered item IDs."""
    kind = node['kind']
    if kind == 'engine_selector':
        return rendering.ENGINE_SELECTOR_ROW if node == rendering.ENGINE_SELECTOR_ROW else None
    if kind == 'animation_native':
        for modes, host, label, icon in bar._ANIMATION_MENUS.values():
            row = dict(kind=kind, host=host, label=label, icon=icon)
            if context.mode in modes and node == row:
                return row
        return None
    if kind == 'help_operator':
        root = bar.local_tutorials.ROOT if 'tutorial' in node else 'menubar.help'
        if node.get('id') in bar._HELP_LINKS:
            root = node['id'].rpartition('.')[0]
        return next((row for row in bar._menu_nodes(context, root) if row == node), None)
    if kind == 'native' and 'id' not in node:
        return next((row for rows in rendering.ENGINE_MENUS.values() for row in rows
                     if row == node), None)
    row = bar._NODES.get(node.get('id'))
    return row if row == node else None


def _menu(context, host):
    cls = getattr(bpy.types, host, None)
    if not cls or (getattr(cls, 'poll', None) and not cls.poll(context)):
        return {'CANCELLED'}
    return bpy.ops.wm.call_menu('INVOKE_REGION_WIN', name=host)


def open_in_view(context, node):
    from . import space_axismeld_menubar as bar

    if (not supports(node) or getattr(context.area, 'type', '') != 'VIEW_3D' or
            getattr(context.region, 'type', '') != 'WINDOW' or context.window_manager.is_interface_locked):
        return {'CANCELLED'}
    try:
        row = _original(bar, context, node)
        if row is None:
            return {'CANCELLED'}
        kind = row['kind']
        if kind == 'engine_selector':
            return _menu(context, bar._MENU_NAMES[rendering.ENGINE_SELECTOR])
        if kind == 'animation_native':
            return _menu(context, row['host'])
        if kind == 'rigging_native':
            from . import space_axismeld_native_rigging as rigging
            host, errors = rigging.resolve_entry(context, row['native_key'])
            if host and not errors:
                return _menu(context, host)
        if kind == 'native':
            key = row['native_key']
            # Mirror draw_native's hidden rows rather than displaying a title-only popup.
            if (key not in native.NATIVE_KEYS or
                    (key in native._DEVELOPER and not context.preferences.view.show_developer_ui) or
                    (key == 'windows.console' and sys.platform != 'win32') or
                    (key == 'windows.stereo' and not context.scene.render.use_multiview) or
                    (key in {'render.sequence_image', 'render.sequence_animation'} and
                     not native.sequence_available(context))):
                return {'CANCELLED'}
            # File submenus and defaults inherit INVOKE_AREA and extra guards from draw_native.
            if (not row.get('options') and key in native._MENUS and
                    not key.startswith('file.') and key != 'windows.defaults'):
                return _menu(context, native._MENUS[key])

        def draw(menu, ctx):
            menu.layout.operator_context = 'INVOKE_REGION_WIN'
            bar._draw_item(menu.layout, ctx, row)

        context.window_manager.popup_menu(draw, title=caption(context, row), icon=bar._icon(row))
        return {'FINISHED'}
    except (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError):
        return {'CANCELLED'}
