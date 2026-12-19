# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Navigate native Properties without changing scene data, pins or layouts."""
from . import menubar_runtime

# Matches buttons_context_path_modifier in space_buttons/buttons_context.cc.
# In particular EMPTY has a native Modifier context; ARMATURE and META do not.
_MODIFIER_TYPES = frozenset({'EMPTY', 'MESH', 'CURVE', 'FONT', 'SURFACE', 'LATTICE',
                             'GREASEPENCIL', 'CURVES', 'POINTCLOUD', 'VOLUME'})
REASONS = {
    'mode': 'Use a 3D View in Object, Edit Mesh, Edit Armature or Pose mode',
    'channel_only': 'Showing Item channels because there is no compatible Properties editor in this window',
    'target': 'Unknown property navigation target',
    'background': 'Property navigation requires the graphical application',
    'source': 'Property navigation requires a live 3D viewport in the source window',
    'selection': 'Requires an active selected object in the source view layer',
    'modifier': 'The active object has no native Modifier Properties context',
    'editor': 'No visible unpinned or same-object-pinned Properties editor in this window',
    'unavailable': 'Property navigation source or editor is unavailable',
}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _plan(context, target):
    import bpy
    if target not in {'OBJECT', 'MODIFIER'}:
        return None, REASONS['target']
    if bpy.app.background:
        return None, REASONS['background']
    source = menubar_runtime.resolve_source(context)
    if source is None or not menubar_runtime._same(source.view_layer, context.view_layer):
        return None, REASONS['source']
    obj = source.view_layer.objects.active
    if obj is None or not obj.select_get(view_layer=source.view_layer):
        return None, REASONS['selection']
    if target == 'MODIFIER' and obj.type not in _MODIFIER_TYPES:
        return None, REASONS['modifier']
    candidates = []
    for area in source.screen.areas:
        if (area.type != 'PROPERTIES' or not menubar_runtime._visible(area) or
                not menubar_runtime._regions(area)):
            continue
        space = area.spaces.active
        # Native buttons_context_path uses pinid as its root even if the UI
        # SB_PIN_CONTEXT flag is off. A flag-only "unpin" is not unpinned RNA.
        if ((space.pin_id is None and not space.use_pin_id) or
                menubar_runtime._same(space.pin_id, obj)):
            candidates.append(area)
    current = getattr(context, 'area', None)
    area = next((item for item in candidates if menubar_runtime._same(item, current)), None)
    if area is None and candidates:
        area = min(candidates, key=menubar_runtime._order)
    if area is None:
        return None, REASONS['editor']
    return (source, area), ''


def available(context, target):
    """Read eligibility only; selection, mode and pin state are never repaired."""
    try:
        plan, reason = _plan(context, target)
        return plan is not None, reason
    except _ERRORS:
        return False, REASONS['unavailable']


def run(context, target):
    """Change only a compatible editor's tab/search, restoring both on failure."""
    try:
        plan, _reason = _plan(context, target)
        if plan is None:
            return {'CANCELLED'}
        source, area = plan
        return _set_tab(source, area, target)
    except _ERRORS:
        return {'CANCELLED'}


def _set_tab(source, area, target, search=''):
    import bpy
    space = area.spaces.active
    previous_context, previous_search = space.context, space.search_filter
    try:
        with bpy.context.temp_override(window=source.window, area=area,
                                       region=menubar_runtime._regions(area)[0],
                                       scene=source.scene, view_layer=source.view_layer):
            space.context = target
            space.search_filter = search
            if space.context != target or space.search_filter != search:
                raise RuntimeError('Properties navigation did not apply')
        return {'FINISHED'}
    except _ERRORS:
        # RNA may reject a write after applying an earlier field. Restore each
        # independently so one unavailable field cannot prevent the other.
        for field, value in (('context', previous_context), ('search_filter', previous_search)):
            try:
                setattr(space, field, value)
            except _ERRORS:
                pass
        return {'CANCELLED'}


# Transient UI only. Never hold RNA objects across redraws, file loads or window closure.
_return_tabs = {}
_pending = {}


def clear_navigation(*_args):
    _return_tabs.clear()
    _pending.clear()


def swap_context(context):
    from .commands import PRESET_NAME
    return (getattr(context.area, 'type', '') == 'VIEW_3D' and
            getattr(context.region, 'type', '') == 'WINDOW' and
            context.mode in {'OBJECT', 'EDIT_MESH', 'EDIT_ARMATURE', 'POSE'} and
            getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME)


def _panel_plan(context):
    if not swap_context(context):
        return None, REASONS['mode']
    # Reuse the same source, pin and active selection checks as Object Properties.
    plan, reason = _plan(context, 'OBJECT')
    if plan is None and reason != REASONS['editor']:
        return None, reason
    sidebar = next((r for r in context.area.regions if r.type == 'UI'), None)
    if sidebar is None:
        return None, REASONS['source']
    target = ('BONE' if context.mode in {'EDIT_ARMATURE', 'POSE'} and context.active_bone
              else 'OBJECT')
    return (plan, sidebar, target), ''


def _workspace_dock(context):
    workspace = getattr(context, 'workspace', None)
    if not (getattr(workspace, 'get', lambda *_: None)('axismeld_maya_layout') and swap_context(context)):
        return None
    from bl_ui import space_axismeld_dock
    return space_axismeld_dock if space_axismeld_dock.is_maya(context) else None


def menu_panel(context, destination, *, hotbox=False, show=False, windows=False, activating_tool=False):
    """Use a captured 3D source; preserve the original main-menu Properties fallback."""
    from .commands import PRESET_NAME
    try:
        workspace = getattr(context, 'workspace', None)
        if (getattr(workspace, 'get', lambda *_: None)('axismeld_maya_layout') and
                getattr(context.area, 'type', '') == 'VIEW_3D' and
                getattr(context.region, 'type', '') == 'WINDOW' and
                getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME):
            from bl_ui import space_axismeld_dock as dock
            if dock.is_maya(context):
                if windows:
                    return dock.windows_panel(context, destination, show=show, hotbox=hotbox)
                if activating_tool:
                    return dock.menu_panel(context, destination, show=show, activating_tool=True)
                return dock.menu_panel(context, destination, show=show)
        if hotbox or destination == 'TOOL':
            return False, 'Requires a Maya workspace sidebar'
        if show:
            result, reason = switch_panel(context, destination)
            return 'FINISHED' in result, reason
        return panel_available(context, destination)
    except _ERRORS:
        return False, REASONS['unavailable']


def panel_available(context, destination):
    try:
        if _workspace_dock(context):
            return destination in {'ATTRIBUTE', 'CHANNEL'}, ''
        panels, reason = _panel_plan(context)
        if panels is None:
            return False, reason
        if destination == 'ATTRIBUTE' and panels[0] is None:
            return False, REASONS['editor']
        return destination in {'ATTRIBUTE', 'CHANNEL'}, ''
    except _ERRORS:
        return False, REASONS['unavailable']


def _item_open(context, sidebar):
    if not context.space_data.show_region_ui or sidebar.width <= 1:
        return False
    # A collapsed strip still reports the active tab, but contains no channels.
    prefs = context.preferences
    limit = 32 if prefs.system.show_panel_tabs_compact else 26
    return (sidebar.width > round(limit * prefs.system.ui_scale) and
            sidebar.active_panel_category == 'Item')


def _activate_item(area, sidebar):
    if sidebar.width <= 1 or sidebar.is_property_readonly('active_panel_category'):
        return False
    try:
        sidebar.active_panel_category = 'Item'
    except TypeError:  # The dynamic enum is rebuilt during the first visible panel draw.
        return False
    area.tag_redraw()
    return True


def _reveal_channel(context, sidebar, key):
    import bpy
    context.space_data.show_region_ui = True  # Native setter also expands a tabs-only strip.
    context.area.tag_redraw()
    if _activate_item(context.area, sidebar):
        return

    # A never-drawn sidebar has no category enum yet. A newer request supersedes
    # this one. Re-resolve the captured window and area instead of using focus.
    token = menubar_runtime.source_token(context)
    owner = context.active_object.session_uid
    mode = context.mode
    ticket = object()
    _pending[key] = ticket
    attempts = 0

    def after_draw():
        nonlocal attempts
        if _pending.get(key) is not ticket:
            return None
        attempts += 1
        try:
            window = next((w for w in bpy.context.window_manager.windows if w.as_pointer() == key[0]), None)
            if window is not None:
                with bpy.context.temp_override(window=window):
                    source = menubar_runtime._from_token(bpy.context, token, True)
                if source is not None and source.area.spaces.active.as_pointer() == key[2]:
                    with menubar_runtime._override(source):
                        ctx = bpy.context
                        if (swap_context(ctx) and ctx.mode == mode and ctx.space_data.show_region_ui and
                                ctx.active_object and ctx.active_object.session_uid == owner):
                            ui = next(r for r in ctx.area.regions if r.type == 'UI')
                            if not _activate_item(ctx.area, ui) and attempts < 20:
                                return .025
        except _ERRORS + (StopIteration,):
            pass
        _pending.pop(key, None)
        return None

    bpy.app.timers.register(after_draw, first_interval=.025)


def switch_panel(context, destination='SWAP'):
    """Switch existing UI only. Return a non-empty notice for the Item-only fallback."""
    try:
        dock = _workspace_dock(context)
        if dock:
            if dock.switch_panel(context, destination):
                return {'FINISHED'}, ''
            return {'CANCELLED'}, REASONS['unavailable']
        panels, reason = _panel_plan(context)
        if panels is None:
            return {'CANCELLED'}, reason
        plan, sidebar, target = panels
        key = (context.window.as_pointer(), context.area.as_pointer(), context.space_data.as_pointer())
        pending = _pending.pop(key, None) is not None
        item = pending or _item_open(context, sidebar)
        if plan is None:
            if destination == 'ATTRIBUTE':
                return {'CANCELLED'}, REASONS['editor']
            _reveal_channel(context, sidebar, key)
            return {'FINISHED'}, REASONS['channel_only'] if destination == 'SWAP' else ''

        source, area = plan
        properties = area.spaces.active
        identity = (properties.as_pointer(), context.active_object.session_uid,
                    menubar_runtime._id(properties.pin_id), properties.use_pin_id)
        current = properties.context, properties.search_filter
        if destination == 'SWAP':
            destination = 'CHANNEL' if not item and current == (target, '') else 'ATTRIBUTE'

        saved = _return_tabs.pop(key, None)
        if destination == 'ATTRIBUTE':
            if current != (target, ''):
                if 'FINISHED' not in _set_tab(source, area, target):
                    return {'CANCELLED'}, REASONS['unavailable']
                _return_tabs[key] = identity, target, current
            elif saved and saved[:2] == (identity, target):
                _return_tabs[key] = saved
            if item:
                context.space_data.show_region_ui = False
            return {'FINISHED'}, ''

        if destination == 'CHANNEL':
            _reveal_channel(context, sidebar, key)
            # Restore only our own change. A pin, new target, manual tab choice
            # or new search belongs to the user and must win.
            if saved and saved[:2] == (identity, target) and current == (target, ''):
                _set_tab(source, area, *saved[2])
            return {'FINISHED'}, ''
        return {'CANCELLED'}, REASONS['target']
    except _ERRORS:
        return {'CANCELLED'}, REASONS['unavailable']
