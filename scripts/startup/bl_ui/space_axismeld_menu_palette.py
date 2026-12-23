# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reusable top-bar menus. Keep window identity and catalog paths, never a button or live RNA."""

from dataclasses import dataclass
from itertools import count
from types import SimpleNamespace

import blf
import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty
from bpy.types import Menu, Operator, Panel

from axismeld import hotbox_tear, menu_repeat, menubar_runtime as runtime
from axismeld.translations import iface, tip
from . import space_axismeld_palette_host as host

_serial = count(1)
_windows = {}
_FILES = 'palette.window_files'
_ERRORS = (AttributeError, IndexError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


@dataclass(frozen=True)
class _Palette:
    token: str
    root: str
    parent: int
    source: str
    identity: tuple
    revision: int


@bpy.app.handlers.persistent
def clear(*_):
    hotbox_tear.clear()
    _windows.clear()


def _token(window):
    if not window or not window.parent or not window.screen or not window.screen.is_temporary:
        return ''
    areas = window.screen.areas
    if len(areas) != 1 or areas[0].type != 'INFO':
        return ''
    return next((getattr(region, 'axismeld_menu_token', '') for region in areas[0].regions
                 if region.type == 'WINDOW'), '')


def _identity(source):
    return (source.window.workspace.session_uid, source.screen.session_uid, source.scene.session_uid,
            source.area.spaces.active.as_pointer())


def _capture(context, token, root, source_token):
    from .space_axismeld_layout import is_maya
    from . import space_axismeld_menubar as bar

    if not is_maya(context) or not bar.enabled(context) or root not in bar._MENU_NAMES:
        return None
    source = runtime._from_token(context, source_token, True)
    if not source:
        return None
    return _Palette(token, root, source.window.as_pointer(), source_token, _identity(source), next(_serial))


def _parent(context, palette):
    window = context.window
    if not palette or _token(window) != palette.token or window.parent.as_pointer() != palette.parent:
        return None
    return window.parent


def _source(context, palette):
    from .space_axismeld_layout import is_maya
    from . import space_axismeld_menubar as bar

    try:
        parent = _parent(context, palette)
        if not parent or context.window_manager.is_interface_locked:
            return None
        # Pass the window only. A temporary screen cannot be switched to a different layout.
        with context.temp_override(window=parent, area=None, region=None):
            if not is_maya(bpy.context) or not bar.enabled(bpy.context):
                return None
            source = runtime._from_token(bpy.context, palette.source, True)
            return source if source and _identity(source) == palette.identity else None
    except _ERRORS:
        return None


def _menu_in_tree(bar, root, identifier):
    if identifier == _FILES:
        return root == 'common.windows'
    if root == identifier:
        return True
    children = bar._NODES[root].get('children', ())
    return any(child['kind'] == 'menu' and child['id'] in bar._MENU_NAMES and
               _menu_in_tree(bar, child['id'], identifier) for child in children)


def _special(bar, identifier):
    return identifier in {bar._QUICK_SELECT, bar._rendering.ENGINE_SELECTOR, bar.WORKSPACE_MENU}


def _in_view(bar, context, node):
    # Keep complete native menus, live sets, workspace actions and dynamic providers intact.
    if host.supports(node):
        return True
    if node['kind'] == 'menu':
        return _special(bar, node['id'])
    if node.get('id') in bar.WORKSPACE_ROWS or node.get('id') == 'maya.common.edit.recent_commands_list':
        return True
    if node['kind'] == 'disabled':
        from axismeld.uv_editor import viewport
        return viewport.handles(node)
    return False


def _title(bar, context, identifier):
    if identifier == bar._rendering.ENGINE_MENU:
        return bar._engine_title(context)
    node = bar._NODES[identifier]
    return iface(node['label'], bar._workspace_context(node) or bar._caption_context(node))


def _window_entries(context, identifier):
    """Project the same editor and dock providers into source-checked palette rows."""
    if identifier not in {'common.windows', _FILES} and not identifier.startswith('maya.common.windows.'):
        return []
    from . import space_axismeld_layout as layout
    if identifier == 'common.windows':
        from . import space_axismeld_dock as dock
        rows = [dict(kind='return_view', label=text, icon='SCREEN_BACK', enabled=dock._panel_enabled(context),
                     token=dock._panel_token(context, area)) for area, text in dock.return_menu_rows(context)]
        if rows:
            rows.append(dict(kind='separator', label=''))
        en, zh, editors = layout._GROUPS[4]
        return [*rows, dict(kind='window_files', label=layout._t(context, en, zh), icon=editors[0][3])]
    keys = layout.window_file_keys() if identifier == _FILES else layout.window_editor_keys(identifier)
    return [dict(kind='window_editor', editor=key, label=layout._t(context, *layout._TARGETS[key][:2]),
                 icon=layout._TARGETS[key][2]) for key in keys]


def _contents(bar, context, identifier):
    # Catalog indices remain stable when a dynamic panel return entry appears or disappears.
    nodes = [] if identifier == _FILES else bar._menu_nodes(context, identifier)
    extra = _window_entries(context, identifier)
    if extra and nodes and (nodes[0]['kind'] != 'separator' or nodes[0].get('label')):
        extra.append(dict(kind='separator', label=''))
    return nodes, extra


def _size(bar, context, identifier):
    nodes, extra = _contents(bar, context, identifier)
    columns = bar.menu_columns(nodes, context, grip=True)
    scale = max(.5, context.preferences.system.ui_scale)
    blf.size(0, context.preferences.ui_styles[0].widget.points * scale)

    def width(group):
        return max((blf.dimensions(0, iface(n.get('label', ''), bar._caption_context(n)))[0] / scale +
                    (24 if n.get('options') else 0) + (20 if n.get('indicator') else 0)
                    for n in group), default=0) + 72

    def rows(group):
        return sum(bar.menu_row_units(n, compact=True) for n in group)

    total = max(width(extra), sum(max(210, width(group)) for group in columns))
    height = (rows(extra) + max(map(rows, columns), default=0)) * 22 + 32
    limit = max(150, int(context.window.height / scale - 48))
    return min(2048, max(246, int(total))), min(2048, max(150, int(height)), limit)


def draw_grip(layout, context, identifier, nodes):
    from .space_axismeld_layout import is_maya
    from . import space_axismeld_menubar as bar

    if (getattr(context, 'is_menu_search', False) or not context.window or context.window.parent or
            not is_maya(context) or not bar.enabled(context) or identifier not in bar._MENU_NAMES or
            _special(bar, identifier) or not any(n['kind'] in {'menu', 'command', 'action'} for n in nodes) or
            'axismeld_menu_token' not in bpy.types.Region.bl_rna.properties or not runtime.resolve_source(context)):
        return False
    grip = layout.row(align=True)
    grip.scale_y = .55
    grip.alignment = 'EXPAND'
    grip.operator_context = 'INVOKE_DEFAULT'
    op = grip.operator('screen.axismeld_tear_off_menu', text=iface('Tear Off Menu'), translate=False, icon='NONE')
    op.identifier = identifier
    op.source = runtime.source_token(context)
    return True


class SCREEN_OT_axismeld_tear_off_menu(Operator):
    bl_idname = 'screen.axismeld_tear_off_menu'
    bl_label = 'Tear Off Menu'
    bl_description = 'Click to keep this menu open. Drag its title bar to move it between screens'
    bl_options = {'INTERNAL'}
    identifier: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    source: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    def invoke(self, context, event):
        from . import space_axismeld_menubar as bar

        live = {_token(window) for window in context.window_manager.windows}
        for stale in _windows.keys() - live:
            del _windows[stale]
        token = 'palette.' + str(next(_serial))
        palette = _capture(context, token, self.identifier, self.source)
        if (not palette or _special(bar, self.identifier) or context.window_manager.is_interface_locked or
                not bpy.ops.wm.axismeld_menu_window.poll()):
            return {'CANCELLED'}
        prior = next((entry for entry in _windows.values()
                      if entry.source == palette.source and entry.identity == palette.identity and
                      entry.root == palette.root), None)
        if prior:
            token, palette = prior.token, prior
        title = _title(bar, context, self.identifier).replace('\n', ' ').strip()
        width, height = _size(bar, context, self.identifier)
        _windows[token] = palette
        try:
            result = bpy.ops.wm.axismeld_menu_window(
                'INVOKE_DEFAULT', False, title=title.encode('utf8')[:248].decode('utf8', 'ignore'),
                token=token, width=width, height=height)
        except _ERRORS:
            result = {'CANCELLED'}
        if 'FINISHED' not in result:
            if not prior:
                _windows.pop(token, None)
            self.report({'WARNING'}, iface('Could not open the detached menu.'))
        return result


class SCREEN_OT_axismeld_tear_hotbox(Operator):
    bl_idname = 'screen.axismeld_tear_hotbox'
    bl_label = 'Tear Off Menu'
    bl_options = {'INTERNAL'}
    identifier: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    def execute(self, context):
        target = hotbox_tear.target(self.identifier, context)
        source = runtime.source_token(context) if target else ''
        if not source:
            return {'CANCELLED'}
        return bpy.ops.screen.axismeld_tear_off_menu(
            'INVOKE_DEFAULT', False, identifier=target, source=source)


class WM_OT_axismeld_relink_menu(Operator):
    bl_idname = 'wm.axismeld_relink_menu'
    bl_label = 'Connect to Current View'
    bl_description = 'Use the main window’s current 3D view for this menu'
    bl_options = {'INTERNAL'}
    revision: IntProperty(options={'SKIP_SAVE', 'HIDDEN'})

    def execute(self, context):
        palette = _windows.get(_token(context.window))
        parent = _parent(context, palette)
        if not parent or palette.revision != self.revision or _source(context, palette):
            return {'CANCELLED'}
        with context.temp_override(window=parent, area=None, region=None):
            new = _capture(bpy.context, palette.token, palette.root, runtime.source_token(bpy.context))
        if not new:
            self.report({'WARNING'}, iface('Open a 3D view in the main AxisMeld window.'))
            return {'CANCELLED'}
        _windows[new.token] = new
        context.area.tag_redraw()
        return {'FINISHED'}


def _route(bar, context, node, options):
    target = node.get('options') if options else node
    if not target:
        return None
    kind = target.get('kind')
    key = target.get('command') if kind == 'command' else target.get('action_key')
    if not key or kind not in {'command', 'action'}:
        return None
    if options:
        if kind == 'action':
            if key not in bar.menubar_actions.ACTION_OPTIONS or key != node.get('action_key', '') + '.options':
                return None
        elif key not in bar.OPTION_COMMANDS:
            return None
    return kind, key


def _stamp(node, mode):
    # Include the projected row, not just its ordinal. Dynamic rows may replace a menu item.
    return str(hash((mode, repr(node))))


def _open_original(bar, context, node):
    if host.supports(node):
        return host.open_in_view(context, node)
    if node['kind'] == 'menu':
        return bpy.ops.wm.call_menu('INVOKE_REGION_WIN', name=bar._MENU_NAMES[node['id']])

    def draw(menu, ctx):
        menu.layout.operator_context = 'INVOKE_REGION_WIN'
        bar._draw_item(menu.layout, ctx, node)

    context.window_manager.popup_menu(draw, title=iface(node['label'], bar._caption_context(node)))
    return {'FINISHED'}


def _add_to_shelf(op, context, palette, node):
    from . import space_axismeld_shelf as shelf

    owner = node.get('id', '')
    key = '#' + owner
    if op.side == 'OPTIONS':
        from . import space_axismeld_menubar as bar
        route = _route(bar, context, node, True)
        if not route or bar._NODES.get(owner) is not node:
            return {'CANCELLED'}
        kind, command = route
        if kind == 'action' and (not op.subject or
                                 op.subject != runtime.editor_stamp(context, command, palette.source)):
            return {'CANCELLED'}
        key = shelf._option_key(owner, command)
        node = node['options']
    original = shelf._COMMANDS.get(key)
    kind = node.get('kind')
    field = 'command' if kind == 'command' else 'action_key'
    if (kind not in {'command', 'action'} or not original or key not in shelf._ALLOWED or
            kind != original.get('kind') or not node.get(field) or node[field] != original.get(field) or
            not runtime.available(context, kind, node[field], palette.source)[0] or shelf._problem or
            not bpy.ops.wm.axismeld_shelf_drop.poll()):
        op.report({'WARNING'}, iface('This menu item cannot be added to the shelf.'))
        return {'CANCELLED'}
    tab = shelf.active(context)
    return bpy.ops.wm.axismeld_shelf_drop('EXEC_DEFAULT', False, key=key, destination=tab,
                                       route='add', drag_token=shelf._drag_token(tab))


class WM_OT_axismeld_palette_action(Operator):
    bl_idname = 'wm.axismeld_palette_action'
    bl_label = 'Menu Action'
    bl_options = {'INTERNAL'}
    identifier: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    index: IntProperty(default=-1, options={'SKIP_SAVE', 'HIDDEN'})
    side: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    stamp: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    revision: IntProperty(options={'SKIP_SAVE', 'HIDDEN'})
    subject: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    hint: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    add_to_shelf: BoolProperty(options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        return tip(properties.hint or 'Run this menu command in its captured source viewport', 'Operator')

    def execute(self, context):
        from . import space_axismeld_menubar as bar

        palette = _windows.get(_token(context.window))
        source = _source(context, palette)
        if (not source or self.revision != palette.revision or
                not _menu_in_tree(bar, palette.root, self.identifier)):
            return {'CANCELLED'}
        try:
            with runtime._override(source):
                view = bpy.context
                if view.window.modal_operators:
                    self.report({'INFO'}, iface('Finish the current action in the source view first.'))
                    return {'CANCELLED'}
                nodes, extra = _contents(bar, view, self.identifier)
                nodes = [*nodes, *extra]
                if not (0 <= self.index < len(nodes)):
                    return {'CANCELLED'}
                node = nodes[self.index]
                if self.stamp != _stamp(node, view.mode):
                    return {'CANCELLED'}
                if node['kind'] in {'window_editor', 'return_view'}:
                    if self.side != 'WINDOW' or self.add_to_shelf or not node.get('enabled', True):
                        return {'CANCELLED'}
                    if node['kind'] == 'window_editor':
                        result = bpy.ops.screen.axismeld_open_editor('EXEC_DEFAULT', False, editor=node['editor'])
                    else:
                        result = bpy.ops.screen.axismeld_change_panel(
                            'EXEC_DEFAULT', False, editor='VIEW_3D', token=node['token'])
                elif self.add_to_shelf:
                    if self.side not in {'BODY', 'OPTIONS'} or _in_view(bar, view, node):
                        self.report({'INFO'}, iface('This menu item cannot be added to the shelf.'))
                        return {'CANCELLED'}
                    return _add_to_shelf(self, view, palette, node)
                elif self.side == 'SKIN_OPTIONS' and node['kind'] == 'skin_weight':
                    if not host.enabled(view, node):
                        return {'CANCELLED'}
                    if node['skin_operation'] == 'NORMALIZE':
                        result = bpy.ops.object.axismeld_skin_normalize_weights(
                            'INVOKE_REGION_WIN', True, show_options=True, lock_active=False)
                    else:
                        result = bpy.ops.object.axismeld_skin_prune_weights(
                            'INVOKE_REGION_WIN', True, show_options=True, threshold=.01, keep_strongest=True)
                elif _in_view(bar, view, node) and not (self.side == 'OPTIONS' and node['kind'] == 'native'):
                    if self.side != 'HOST' or not host.visible(view, node) or not host.enabled(view, node):
                        return {'CANCELLED'}
                    menu_repeat.reset_group(view, self.identifier, palette.source)
                    result = _open_original(bar, view, node)
                else:
                    if self.side not in {'BODY', 'OPTIONS'}:
                        return {'CANCELLED'}
                    route = _route(bar, view, node, self.side == 'OPTIONS')
                    if not route or not host.visible(view, node):
                        return {'CANCELLED'}
                    kind, key = route
                    if not runtime.available(view, kind, key, palette.source)[0]:
                        return {'CANCELLED'}
                    if kind == 'action' and key in bar.menubar_actions.OBJECT_WINDOWS:
                        if not self.subject or self.subject != runtime.editor_stamp(view, key, palette.source):
                            return {'CANCELLED'}
                    # Neither dispatcher owns undo. Suppressing it here would block native
                    # undo registration for every tool invoked from a detached menu.
                    result = bpy.ops.wm.axismeld_menubar_execute(
                        'EXEC_REGION_WIN', True, kind=kind, key=key, token=palette.source,
                        editor_subject=self.subject, repeat_owner=self.identifier,
                        axismeld_shelf_key=('#' + node['id'] if self.side == 'BODY' and node.get('id') else ''))
        except _ERRORS as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        if context.area:
            context.area.tag_redraw()
        return {'FINISHED'} if 'RUNNING_MODAL' in result else result


def _row(layout, bar, context, palette, identifier, index, node, *, popup=True):
    kind = node['kind']
    if kind == 'separator':
        if node.get('label'):
            bar._draw_item(layout, context, node)
        else:
            # AUTO draws a line in a popup, but only blank space in a Panel.
            # Aligned panels don't add the padding a popup supplies on both sides.
            layout.separator(factor=.3 if popup else .8, type='LINE')
        return
    if kind == 'window_files':
        layout.menu(AXISMELD_MT_palette_files.bl_idname, text=node['label'], translate=False, icon=node['icon'])
        return

    def button(cell, side, **kwargs):
        cell.operator_context = 'EXEC_DEFAULT'
        if side == 'OPTIONS':
            cell.ui_units_x = 1.25
        op = cell.operator('wm.axismeld_palette_action', **kwargs)
        op.identifier, op.index, op.side = identifier, index, side
        op.stamp, op.revision = _stamp(node, context.mode), palette.revision
        return op

    if kind in {'window_editor', 'return_view'}:
        row = layout.row(align=True)
        row.enabled = node.get('enabled', True)
        button(row, 'WINDOW', text=node['label'], translate=False, icon=node['icon'])
        return
    if _in_view(bar, context, node):
        if not host.visible(context, node):
            return
        row = layout.row(align=True)
        body = row.row(align=True)
        body.enabled = host.enabled(context, node)
        caption = host.caption(context, node) or iface(node['label'], bar._caption_context(node))
        icon = 'TIME' if node.get('id') == 'maya.common.edit.recent_commands_list' else bar._icon(node)
        if node.get('native_key') == 'render.lock_interface':
            body.label(text='', icon='CHECKBOX_HLT' if context.scene.render.use_lock_interface else 'CHECKBOX_DEHLT')
        op = button(body, 'HOST', text=caption, translate=False, icon=icon)
        op.hint = 'Open the original controls in the source viewport'
        if host.submenu(node):
            row.label(text='', icon='TRIA_RIGHT')
        if (kind == 'native' and node.get('options')) or kind == 'skin_weight':
            cell = row.row(align=True)
            cell.ui_units_x = 1.25
            if kind == 'skin_weight':
                cell.enabled = body.enabled
                side = 'SKIN_OPTIONS'
            else:
                side = 'OPTIONS'
                route = _route(bar, context, node, True)
                cell.enabled = bool(route and runtime.available(context, *route, palette.source)[0])
            button(cell, side, **bar.gear_button(context, node['label'], bar._caption_context(node)))
        return
    if kind == 'menu' and any(child['kind'] != 'separator' for child in node.get('children', ())):
        # Do not attach a source window's repeat or component header handlers to a child window.
        layout.menu(bar._MENU_NAMES[node['id']], text=node['label'], text_ctxt=bar._caption_context(node),
                    icon=bar._icon(node))
        return

    # All regular rows use the original menu renderer. Copy only the hint and editor guard
    # from its transient settings. Execution always resolves the live catalog entry again.
    buttons = []

    def command_button(cell, side, **kwargs):
        properties = SimpleNamespace(reason='', editor_subject='')
        buttons.append((button(cell, side, **kwargs), properties))
        return properties

    bar._draw_item(layout, context, node, command_button=command_button)
    for op, properties in buttons:
        op.hint, op.subject = properties.reason, properties.editor_subject


def _draw(layout, context, identifier, palette, *, popup):
    from . import space_axismeld_menubar as bar

    source = _source(context, palette)
    if not source or not _menu_in_tree(bar, palette.root, identifier):
        layout.label(text=iface('The source view has changed.'), translate=False, icon='INFO')
        if palette and not popup:
            layout.operator('wm.axismeld_relink_menu', icon='LINKED').revision = palette.revision
        return
    with runtime._override(source):
        view = bpy.context
        nodes, extra = _contents(bar, view, identifier)
        if not popup:
            layout.emboss = 'PULLDOWN_MENU'
            layout = layout.column(align=True)
            # Match the dropdown's 20-unit button plus its two-unit row spacing.
            layout.scale_y = 1.1
        for index, node in enumerate(extra, len(nodes)):
            _row(layout, bar, view, palette, identifier, index, node, popup=popup)
        columns = bar.menu_columns(nodes, view, grip=True)
        container = layout.row() if len(columns) > 1 else layout
        offset = 0
        for chunk in columns:
            body = container.column(align=not popup)
            for index, node in enumerate(chunk, offset):
                _row(body, bar, view, palette, identifier, index, node, popup=popup)
            offset += len(chunk)


class AXISMELD_MT_palette_files(Menu):
    bl_idname = 'AXISMELD_MT_palette_files'
    bl_label = 'Files and Projects'

    def draw(self, context):
        _draw(self.layout, context, _FILES, _windows.get(_token(context.window)), popup=True)


def draw_submenu(layout, context, identifier):
    token = _token(context.window)
    if not token:
        return False
    _draw(layout, context, identifier, _windows.get(token), popup=True)
    return True


class INFO_PT_axismeld_menu(Panel):
    bl_label = 'Detached Menu'
    bl_space_type = 'INFO'
    bl_region_type = 'WINDOW'
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls, context):
        return bool(getattr(context.region, 'axismeld_menu_token', ''))

    def draw(self, context):
        palette = _windows.get(_token(context.window))
        if palette:
            _draw(self.layout, context, palette.root, palette, popup=False)
        else:
            self.layout.label(text=iface('Close this menu and tear it off again.'), translate=False)


classes = (SCREEN_OT_axismeld_tear_off_menu, SCREEN_OT_axismeld_tear_hotbox, WM_OT_axismeld_relink_menu, WM_OT_axismeld_palette_action,
           AXISMELD_MT_palette_files, INFO_PT_axismeld_menu)
