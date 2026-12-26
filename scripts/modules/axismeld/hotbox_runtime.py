# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Runtime construction of validated hotbox JSON snapshots."""
from copy import deepcopy
import json
import logging
from threading import Lock

from .commands import COMMANDS, PRESET_NAME
from . import create_object_entries, edit_by_type, edit_keys, hotbox_files, pane_renderer, window_preview
from .menubar_native import MEDIA_ROWS
from .workflows.workspaces import REMOVE_CURRENT, WORKSPACE_COMMANDS, WORKSPACE_FILES, WORKSPACE_MENU
from . import custom_axis, hotbox_sets, menubar_actions, symmetry, tool_actions, viewport_actions, viewport_hud, window_preferences
from .tool_hotbox import (DIRECTIONS, MENU_COMMANDS, ORIENTATIONS, TOOL_ROOTS,
                         ANGLE_OPTIONS, ANGLE_OPTION_ROWS,
                         TRANSFORM_OPTIONS, OPTION_ROWS, TOOL_SETTINGS, TOOL_SETTINGS_ITEMS,
                         COMPANION_ROOTS as TOOL_COMPANION_ROOTS,
                         UNAVAILABLE_INDICATORS as TOOL_UNAVAILABLE_INDICATORS)
from .creation_hotbox import CREATE_COMMANDS, CREATE_ROOT, CREATE_MENU, CREATE_WORKFLOW_ROWS
from .context_hotbox import (UV_MASKS, UV_ROWS, COMPONENT_ROOT, COMPONENT_MENU, COMPONENT_MENU_COMMANDS, TARGET_COMMANDS, TARGET_SELECTION,
                             target_provider, UNAVAILABLE_INDICATORS as COMPONENT_UNAVAILABLE_INDICATORS)
from .context_conversion_hotbox import CONVERSION_MENU, CONVERSION_ROOT
from .history_hotbox import HISTORY_LINKS, HISTORY_ROOT
from . import bezier_hotbox, context_face_mapping, control_hotbox, hotbox_generate, hotbox_materials, hotbox_uv
from .context_modeling_hotbox import (modeling_root, MODEL_ROOTS, MODEL_COMPANION_MAP,
                                     MODEL_COMPANION_ROOTS, MODEL_MENU_COMMANDS, requires_explicit_selection)
from .object_modeling_hotbox import (OBJECT_ROOT, OBJECT_MENU, OBJECT_TOOLS, OBJECT_ACTION_COMMANDS,
                                     OBJECT_MENU_COMMANDS, OBJECT_OPTION_COMMANDS, object_modeling_targets, snapshot_targets,
                                     PROJECTION_COMMANDS, projection_targets)
from .modeling_common import CAMERA_CLEAR
from .modeling_registry import SPECS as MODELING_SPECS
from .modeling_mesh import VERTEX_BAKE
from .hotbox_catalog import default_catalog, direct_catalog, command_policy, CONTROL_UNAVAILABLE_INDICATORS
from . import hotbox_tear, mask_menu
from .maya_menu_catalog import MAYA_ROW_IDS, MAYA_ROW_INDICATORS, MAYA_ADAPTATION_REASONS
from .maya_menu_reference import UNAVAILABLE_INDICATORS as MAYA_UNAVAILABLE_INDICATORS
from . import hotbox_custom, hotbox_workflow, hotbox_zones, marking_profile, menubar_visibility, toolbox_tools
from . import hotbox_edit
from .hotbox_profiles import (CANONICAL_ROWS, DEFAULT_APPEARANCE, DEFAULT_SETTINGS, MENU_IDS, MENU_SET_ROWS, MOUSE_BUTTONS,
                              load_hotbox_profiles, resolve_hotbox, save_hotbox_user,
                              validate_settings)


MAX_NODES = 4096
MAX_DEPTH = 8
MAX_JSON_BYTES = 1024 * 1024
MAX_WORKFLOW_BYTES = 1024 * 1024
MAX_WORKFLOW_NODES = 4096
MAX_TEXT = 128
NODE_KINDS = frozenset({'menu', 'command', 'separator', 'disabled', 'setting'})
WORKSPACE_FILE_ROWS = frozenset(WORKSPACE_COMMANDS[key] for key in WORKSPACE_FILES)
NODE_FIELDS = frozenset({'id', 'kind', 'label', 'command', 'enabled', 'reason', 'children'})
_MARQUEE_IDS = frozenset(root + '.select.marquee' for root in TOOL_ROOTS.values())
UNAVAILABLE_INDICATORS = {
    **MAYA_UNAVAILABLE_INDICATORS,
    **TOOL_UNAVAILABLE_INDICATORS,
    **COMPONENT_UNAVAILABLE_INDICATORS,
    **CONTROL_UNAVAILABLE_INDICATORS,
    **{identifier: 'checkbox' for identifier in CREATE_WORKFLOW_ROWS},
}
SETTING_VALUES = {
    'style': frozenset({'rows', 'zones', 'center'}),
    'transparency': frozenset({'0', '25', '50', '75', '100'}),
    'row.common': frozenset({'toggle'}),
    'row.pane': frozenset({'toggle'}),
    'row.custom': frozenset({'toggle'}),
    **{f'row.{domain}': frozenset({'toggle', 'only'}) for domain in MENU_SET_ROWS},
    'row.sets': frozenset({'all', 'none', 'restore'}),
    'center_rmb_popups': frozenset({'toggle'}),
    **{f'center.{button}': frozenset({'none', *MENU_IDS}) for button in MOUSE_BUTTONS},
}

_generation = 0
_generation_lock = Lock()
_settings = deepcopy(DEFAULT_SETTINGS)
diagnostics = []
_syncing_preferences = False
_session_document = {'schema_version': 1, 'settings': {}}

# Deliberately independent of the general adapter registry. Only the reviewed
# selectors, preferences pages and workspace routes are callable from Window and File.
SUPPORTED_COMMANDS = frozenset({
    *hotbox_edit.PARENTS,
    *viewport_hud.COMMANDS, *context_face_mapping.COMMANDS, *hotbox_uv.COMMANDS, *hotbox_generate.COMMANDS,
    *viewport_actions.COMMANDS,
    *viewport_actions.LISTS,
    *viewport_actions.POPOVERS,
    *viewport_actions.PANEL_ROWS,
    *viewport_actions.NAVIGATION_ROWS,
    *viewport_actions.NAVIGATION_OPTIONS,
    *pane_renderer.COMMANDS,
    viewport_actions.BOOKMARK_OPTIONS,
    *viewport_actions.IMAGE_ROWS,
    viewport_actions.CAMERA_ATTRIBUTES,
    *hotbox_sets.COMMANDS, *tool_actions.COMMANDS, *custom_axis.COMMANDS,
    *menubar_visibility.COMMANDS, *UV_ROWS, hotbox_custom.COMMAND, *TARGET_COMMANDS, *hotbox_zones.PARENTS,
    *menubar_actions.HOTBOX_WINDOWS,
    *menubar_actions.HOTBOX_CREATES,
    *WORKSPACE_COMMANDS,
    *window_preferences.COMMANDS, *window_preview.ROWS,
    'file.open', 'file.save_as', 'file.import_svg', 'tool.empty_poly_build', 'tool.empty_poly_build.options',
    *MEDIA_ROWS, *hotbox_files.ROWS, *edit_by_type.COMMANDS, *edit_keys.ROWS,
    *OBJECT_TOOLS,
    *OBJECT_ACTION_COMMANDS,
    *MODELING_SPECS,
    *CREATE_COMMANDS,
    ANGLE_OPTIONS, *TRANSFORM_OPTIONS, *MENU_COMMANDS, *mask_menu.COMMANDS, TOOL_SETTINGS, 'mode.object',
    'view.perspective', 'view.side', 'view.bottom', 'view.front', 'view.back',
    'view.top', 'view.left', 'view.focus_selected', 'view.frame_all', 'view.wireframe',
    'view.shaded', 'view.toggle_quad', 'selection.toggle_component', 'selection.vertex_mode',
    'selection.edge_mode', 'selection.face_mode', 'selection.select_all', 'selection.grow',
    'selection.shrink', 'transform.move', 'transform.rotate', 'transform.scale',
})


class RecentCommands:
    """Session-only semantic IDs; never retains object references or file paths."""
    def __init__(self):
        self._items = []

    def record(self, command):
        if not isinstance(command, str) or command not in SUPPORTED_COMMANDS or not command_policy(command)[1]:
            return
        self._items = [command] + [item for item in self._items if item != command]
        del self._items[10:]

    def items(self):
        return tuple(self._items)


recent = RecentCommands()


def _polygon_scope(identifier, command):
    if identifier.startswith((OBJECT_MENU + '.polygon_display.', CREATE_MENU + '.polygon_display_all.')):
        from .polygon_display_keys import POLYGON_ROWS
        prefix, _, suffix = identifier.rpartition('.')
        if POLYGON_ROWS.get(suffix) == command:
            if prefix == OBJECT_MENU + '.polygon_display':
                return 'SELECTED'
            if prefix == CREATE_MENU + '.polygon_display_all':
                return 'ALL'
    return None


def _camera_clear_source(context, command):
    scope = (context.scene.session_uid, context.view_layer.as_pointer())
    if command == 'display.camera_clear_all':
        return scope
    # Do not use selected_objects here: a filtered base may still be selected.
    layer = context.view_layer
    cameras = frozenset(obj.session_uid for obj in layer.objects
                        if obj.type == 'CAMERA' and obj.select_get(view_layer=layer))
    if cameras:
        return scope, 'selected', cameras
    if getattr(context.region_data, 'view_perspective', None) == 'CAMERA':
        camera = context.space_data.camera
        if camera and camera.type == 'CAMERA':
            return scope, 'view', camera.session_uid
    return None


def _focus_detached_tool(context):
    from bl_ui import space_axismeld_dock as dock
    from . import adapter
    from .tool_hotbox import current_tool_root

    # Native dispatch already checked the leaf against the live tool. Carry
    # only its owner and numeric identities across the key-release guard.
    root = current_tool_root(context)
    row = next((key for key, (owner, _) in TOOL_SETTINGS_ITEMS.items() if owner == root), None)
    if not row or not adapter.available(context, TOOL_SETTINGS, source_id=row)[0]:
        return {'CANCELLED'}
    mode = context.mode
    active = getattr(context.view_layer.objects.active, 'session_uid', None)

    def focus(ctx, _token):
        if (ctx.mode != mode or getattr(ctx.view_layer.objects.active, 'session_uid', None) != active or
                not getattr(ctx.area, 'axismeld_tool_settings_detached', False) or
                not adapter.available(ctx, TOOL_SETTINGS, source_id=row)[0]):
            return {'CANCELLED'}
        # The native panel editor resolves the unique matching workspace tab
        # and checks its lock. Never fall back to a local sidebar toggle.
        return {'FINISHED'} if dock._focus_existing(ctx.window, ctx.area, 'Tool') else {'CANCELLED'}

    return dock._after_hotbox_release(context, focus, defer=True)


def dispatch(context, command, *, file_release_token=0, polygon_row='', control_uid=''):
    """Recheck live availability and record only synchronous successful menu commands."""
    # Native release-only rows are never generic dispatch or replay targets.
    if (not isinstance(command, str) or
            (control_uid and command not in control_hotbox.COMMANDS) or
            (command not in SUPPORTED_COMMANDS and command not in control_hotbox.COMMANDS and
             command not in bezier_hotbox.COMMANDS and not hotbox_workflow.binding(command) and
             not toolbox_tools.mode_command(command)) or
            command in UV_ROWS or  # Only the native captured component/conversion session may submit.
            command in viewport_actions.NAVIGATION_ROWS or
            command in viewport_actions.IMAGE_ROWS or
            command in viewport_actions.PANE_ACTIONS or
            command in {viewport_actions.COPY_PANEL, viewport_actions.DETACH_PANEL,
                        viewport_actions.CAMERA_ATTRIBUTES}):
        return {'CANCELLED'}
    from . import adapter
    config = context.window_manager.keyconfigs.active
    if config is None or config.name != PRESET_NAME:
        return {'CANCELLED'}
    try:
        if command.startswith(toolbox_tools.MODE_PREFIX):
            return {'CANCELLED'} if polygon_row or file_release_token else toolbox_tools.run_mode_tool(context, command)
        if command in bezier_hotbox.COMMANDS:
            return bezier_hotbox.run(context, command, polygon_row)
        if command in control_hotbox.COMMANDS:
            return control_hotbox.run(context, command, polygon_row, control_uid)
        if command in hotbox_edit.PARENTS:
            return {'CANCELLED'} if polygon_row else hotbox_edit.run(context, command)
        if command in hotbox_zones.PARENTS:
            if polygon_row:
                return {'CANCELLED'}
            return hotbox_zones.run(context, command)
        if command.startswith(hotbox_workflow.PREFIX):
            return hotbox_workflow.run(context, command, _settings)
        if command in hotbox_generate.COMMANDS:
            return {'CANCELLED'} if polygon_row else hotbox_generate.run(context, command)
        if command in hotbox_uv.COMMANDS:
            return {'CANCELLED'} if polygon_row else hotbox_uv.run(context, command)
        if command in context_face_mapping.COMMANDS:
            if polygon_row and (not command.startswith(('mapping.object.', 'mapping.all.')) or
                                context_face_mapping.ALL_ROWS.get(polygon_row) != command):
                return {'CANCELLED'}
            return context_face_mapping.run(context, command)
        if command in TARGET_COMMANDS:
            if context.mode == 'EDIT_MESH':
                from . import face_material_assign
                if command in face_material_assign.COMMANDS and not polygon_row:
                    return face_material_assign.run(context, command)
                return {'CANCELLED'}
            provider = target_provider(command)
            if not provider or context.mode != 'OBJECT':
                return {'CANCELLED'}
            return provider.run(context, command)
        if command == hotbox_custom.COMMAND:
            if hotbox_custom.ROW not in _settings['rows']:
                return {'CANCELLED'}
            return hotbox_custom.run(context, command)
        if command in menubar_visibility.COMMANDS:
            return menubar_visibility.run(context, command)
        if command in custom_axis.COMMANDS:
            return custom_axis.run(context, command)
        if command == ANGLE_OPTIONS:
            from . import pick_angle
            return {'CANCELLED'} if polygon_row else pick_angle.run(context, command)
        if command in tool_actions.COMMANDS:
            return tool_actions.run(context, command)
        if polygon_row:
            from .polygon_display_keys import POLYGON_COMMANDS
            if command in POLYGON_COMMANDS:
                import bpy
                scope = _polygon_scope(polygon_row, command)
                if (not scope or context.mode != 'OBJECT' or
                        (scope == 'SELECTED' and not object_modeling_targets(context)) or
                        (scope == 'ALL' and context.selected_objects)):
                    return {'CANCELLED'}
                return bpy.ops.view3d.axismeld_polygon_guides('EXEC_DEFAULT', False, command=command, scope=scope)
        if command == 'color.attribute_editor':
            from . import context_colors
            return {'CANCELLED'} if polygon_row else context_colors.hotbox_editor(context)
        if command in edit_keys.ROWS:
            return {'CANCELLED'} if polygon_row else edit_keys.hotbox(context, command)
        if command in edit_by_type.COMMANDS:
            return {'CANCELLED'} if polygon_row else edit_by_type.hotbox(context, command)
        if command in hotbox_files.ROWS and command not in hotbox_files.SELECTORS:
            return {'CANCELLED'} if polygon_row else hotbox_files.run(context, command)
        if (command in menubar_actions.STEREO_ACTIONS or command in menubar_actions.STEREO_EDITS or
                command == viewport_actions.PANEL_STEREO):
            if polygon_row:
                return {'CANCELLED'}
            from . import stereo_camera
            key = menubar_actions.STEREO if command == viewport_actions.PANEL_STEREO else command
            return stereo_camera.after_release(context, key)
        if command in MEDIA_ROWS:
            import bpy
            return bpy.ops.view3d.axismeld_view_media('INVOKE_DEFAULT', sequence=command == 'file.view_sequence')
        if command in viewport_actions.PANEL_OBJECT_DIALOGS:
            if polygon_row:
                return {'CANCELLED'}
            command = viewport_actions.PANEL_OBJECT_DIALOGS[command]
        if command in menubar_actions.OBJECT_WINDOWS:
            from bl_ui import space_axismeld_dock
            if not menubar_actions.available(context, command, hotbox=True)[0]:
                return {'CANCELLED'}
            subject = menubar_actions.object_target(context, command)
            if not subject:
                return {'CANCELLED'}

            def object_after_release(ctx, _token):
                if menubar_actions.object_target(ctx, command) != subject:
                    return {'CANCELLED'}
                return menubar_actions.run(ctx, command, hotbox=True)

            return space_axismeld_dock._after_hotbox_release(context, object_after_release, defer=True)
        if command in {'preferences.panel_editor', 'preferences.marking_menu_editor', 'panel.panel_editor',
                       menubar_actions.MINIMIZE, 'window.raise_application_windows', 'window.raise_main_window',
                       'window.home', 'window.drivers', 'window.light_editor', *menubar_actions.RENDER_TABS}:
            # Opening a popup or changing the active window while the originating mouse/Space
            # release handler is live can leave a stale owner or immediately close the popup.
            from bl_ui import space_axismeld_dock

            render_target = (menubar_actions.render_target(context, command)
                             if command in menubar_actions.RENDER_TABS else None)

            def after_release(ctx, _token):
                if render_target is not None and render_target != menubar_actions.render_target(ctx, command):
                    return {'CANCELLED'}
                if command.startswith('window.') or command == 'properties.render':
                    return menubar_actions.run(ctx, command, hotbox=True)
                key = 'preferences.panel_editor' if command == 'panel.panel_editor' else command
                return window_preferences.run(ctx, key)

            return space_axismeld_dock._after_hotbox_release(context, after_release, defer=True)
        if command in {viewport_actions.BOOKMARK, viewport_actions.BOOKMARK_OPTIONS}:
            if polygon_row or not viewport_actions.available(context, command)[0]:
                return {'CANCELLED'}
            from bl_ui import space_axismeld_dock
            mode = context.mode

            def bookmark_after_release(ctx, _token):
                if ctx.mode != mode or not viewport_actions.available(ctx, command)[0]:
                    return {'CANCELLED'}
                return viewport_actions.run(ctx, command)

            return space_axismeld_dock._after_hotbox_release(context, bookmark_after_release, defer=True)
        if command in pane_renderer.COMMANDS:
            return {'CANCELLED'} if polygon_row else pane_renderer.run(context, command)
        if command in create_object_entries.OPTIONS:
            if polygon_row:
                return {'CANCELLED'}
            from bl_ui import space_axismeld_dock

            def create_after_release(ctx, _token):
                if not adapter.available(ctx, command)[0]:
                    return {'CANCELLED'}
                return adapter.run(ctx, command, invoke=True)

            return space_axismeld_dock._after_hotbox_release(context, create_after_release, defer=True)
        if command in viewport_actions.NAVIGATION_OPTIONS:
            if polygon_row:
                return {'CANCELLED'}
            from bl_ui import space_axismeld_dock
            from . import navigation_options
            return space_axismeld_dock._after_hotbox_release(
                context, lambda ctx, _token: navigation_options.run(ctx, command), defer=True)
        if command in CAMERA_CLEAR:
            from bl_ui import space_axismeld_dock as dock
            if (polygon_row or not dock.hotbox_editor_available(context) or
                    not adapter.available(context, command)[0]):
                return {'CANCELLED'}
            scope = _camera_clear_source(context, command)
            if not scope:
                return {'CANCELLED'}

            def clear_after_release(ctx, _token):
                if scope != _camera_clear_source(ctx, command) or not adapter.available(ctx, command)[0]:
                    return {'CANCELLED'}
                return adapter.run(ctx, command, invoke=True)

            return dock._after_hotbox_release(context, clear_after_release, defer=True)
        if command in window_preview.ROWS:
            return {'CANCELLED'} if polygon_row else window_preview.hotbox(context, command)
        if command in menubar_actions.WINDOW_EDITOR_ROWS:
            from bl_ui import space_axismeld_dock
            return space_axismeld_dock.hotbox_open_editor(context, command)
        if command in menubar_actions.PANEL_ROWS or command in menubar_actions.HOTBOX_CREATES:
            return menubar_actions.run(context, command, hotbox=True)
        if command in window_preferences.COMMANDS:
            return window_preferences.run(context, command)
        if command in WORKSPACE_FILES:
            from bl_ui import space_axismeld_workspace_exchange
            return {'CANCELLED'} if polygon_row else space_axismeld_workspace_exchange.after_release(context, command)
        if command in WORKSPACE_COMMANDS:
            from bl_ui import space_axismeld_workspaces
            return space_axismeld_workspaces.dispatch_hotbox(context, command)
        if command in hotbox_sets.COMMANDS:
            return hotbox_sets.run(context, command)
        if (command in viewport_actions.LISTS or command in viewport_actions.PANEL_NAMES or
                command in viewport_actions.PANEL_ROWS):
            return viewport_actions.run(context, command)
        if viewport_actions.shading_block(context, command):
            return {'CANCELLED'}
        if (command == TOOL_SETTINGS and getattr(context.area, 'axismeld_tool_settings_detached', False) and
                not getattr(context.area, 'axismeld_outliner_tool', False)):
            return {'CANCELLED'} if polygon_row else _focus_detached_tool(context)
        available, _reason = adapter.available(context, command)
        if not available:
            return {'CANCELLED'}
        if command in TRANSFORM_OPTIONS:
            return adapter.run(context, command, invoke=False)
        options = {'file_release_token': file_release_token} if command in {
            'file.open', 'file.save_as'} else {}
        result = adapter.run(context, command, invoke=True, **options)
    except Exception as error:
        logging.getLogger(__name__).error(
            'Hotbox command %s failed: %s: %s', command, type(error).__name__, error)
        return {'CANCELLED'}
    if (result == {'FINISHED'} and command not in OBJECT_TOOLS and command not in OBJECT_ACTION_COMMANDS and
            not (command in CREATE_COMMANDS and adapter.primitive_workflow.uses_placement(command))):
        recent.record(command)
    return result


# One session-local checkpoint for a run of Only / Show All / Hide All.
# A checkpoint with an empty starting set is valid.
_row_checkpoint = None


def _professional_rows(settings):
    return tuple(domain for domain in MENU_SET_ROWS if domain in settings['rows'])


def _can_restore_rows():
    return _row_checkpoint is not None and _professional_rows(_settings) == _row_checkpoint[1]


def apply_setting(context, setting, value):
    """Apply one setting through the shared Controls/Preferences persistence path."""
    if (not isinstance(setting, str) or setting not in SETTING_VALUES or
            not isinstance(value, str) or value not in SETTING_VALUES[setting]):
        raise ValueError('Unknown hotbox setting or option')
    global _row_checkpoint
    restoring = setting == 'row.sets' and value == 'restore'
    saved = _row_checkpoint if _can_restore_rows() else None
    if restoring and saved is None:
        raise ValueError('No previous menu rows')
    before = _professional_rows(_settings)
    candidate = _settings_with_change(_settings, setting, value)
    personal = setting.startswith('center.') and value in marking_profile.CUSTOM
    _commit_settings(context, candidate, [setting], previous=_settings if restoring or personal else None)
    after = _professional_rows(_settings)
    if restoring or after != _professional_rows(candidate):
        _row_checkpoint = None
    elif before != after:
        original = saved[0] if saved else before
        batch = setting == 'row.sets' or value == 'only'
        _row_checkpoint = (original, after) if batch and original != after else None


def marking_name(root):
    """Read one effective personal label for keymap display, never a dialog draft."""
    menus = _settings.get('marking_menus', DEFAULT_SETTINGS['marking_menus'])
    return menus[root]['label'] if root in marking_profile.CUSTOM else ''


def marking_settings():
    """The dialog never edits the active hotbox until the user accepts it."""
    result = deepcopy(_settings)
    for group in ('zone_buttons', 'marking_menus'):
        result.setdefault(group, deepcopy(DEFAULT_SETTINGS[group]))
    return result


def apply_marking(context, base, candidate):
    validate_settings(candidate)
    live = marking_settings()
    changed = []
    for group in ('center_buttons', 'zone_buttons', 'marking_menus'):
        for key, value in candidate[group].items():
            if value == base[group][key]:
                continue
            if live[group][key] != base[group][key]:
                raise ValueError('Marking menu assignments changed. Reopen the editor.')
            prefix = 'center' if group == 'center_buttons' else group
            changed.append(prefix + '.' + key)
            live[group][key] = deepcopy(value)
    if candidate.get('center_rmb_popups', False) != base.get('center_rmb_popups', False):
        if live.get('center_rmb_popups', False) != base.get('center_rmb_popups', False):
            raise ValueError('Marking menu assignments changed. Reopen the editor.')
        changed.append('center_rmb_popups')
        live['center_rmb_popups'] = candidate['center_rmb_popups']
    if changed:
        validate_settings(live)
        _commit_settings(context, live, changed, previous=base)


def apply_appearance(context, field, value):
    """Typed preferences boundary, separate from executable menu setting commands."""
    if not isinstance(field, str) or field not in DEFAULT_APPEARANCE:
        raise ValueError('Unknown appearance field')
    candidate = deepcopy(_settings)
    candidate['appearance'][field] = deepcopy(value)
    validate_settings(candidate)
    _commit_settings(context, candidate, [f'appearance.{field}'])


def reset_appearance(context):
    candidate = deepcopy(_settings)
    candidate['appearance'] = deepcopy(DEFAULT_APPEARANCE)
    candidate['transparency'] = DEFAULT_SETTINGS['transparency']
    _commit_settings(context, candidate,
                     ['transparency', *(f'appearance.{key}' for key in DEFAULT_APPEARANCE)])


def _commit_settings(context, candidate, changed, *, previous=None):
    global _settings
    if _file_overrides_enabled(context):
        from . import runtime
        directory = runtime.profile_directory()
        if directory is None:
            raise ValueError('No configuration directory for hotbox_user.json')
        persisted, _errors = load_hotbox_profiles(directory)
        persisted_settings = deepcopy(persisted['settings'])
        if previous is not None:
            current, errors = load_hotbox_profiles(directory, session=_session_document)
            if errors:
                raise ValueError(errors[0])
            for setting in changed:
                if setting == 'row.sets':
                    if current['settings']['rows'] != previous['rows']:
                        raise ValueError('Menu rows changed. Reload the hotbox profile.')
                    continue
                group, _, key = setting.partition('.')
                group = 'center_buttons' if group == 'center' else group
                active = current['settings'][group]
                before = previous[group]
                if (active[key] if key else active) != (before[key] if key else before):
                    raise ValueError('Marking menu assignments changed. Reopen the editor.')
                if group == 'center_buttons':
                    slot = candidate[group][key]
                    if slot in marking_profile.CUSTOM:
                        original = previous.get('marking_menus', DEFAULT_SETTINGS['marking_menus'])
                        if current['settings']['marking_menus'][slot] != original[slot]:
                            raise ValueError('Marking menu assignments changed. Reopen the editor.')
        for setting in changed:
            if setting.startswith(('center.', 'appearance.', 'zone_buttons.', 'marking_menus.')):
                group, key = setting.split('.', 1)
                model_key = 'center_buttons' if group == 'center' else group
                persisted_settings[model_key][key] = deepcopy(candidate[model_key][key])
            else:
                model_key = 'rows' if setting.startswith('row.') else setting
                persisted_settings[model_key] = deepcopy(candidate[model_key])
        try:
            save_hotbox_user(directory, persisted_settings)
        except (OSError, ValueError) as error:
            raise ValueError(str(error)) from error
        for setting in changed:
            _remove_session_setting(setting)
        reload_settings(context, _commit=True)
    else:
        for setting in changed:
            _store_session_setting(setting, candidate)
        _settings = candidate
        _sync_preferences(context)


def _settings_with_change(base, setting, value):
    candidate = deepcopy(base)
    if setting == 'center_rmb_popups':
        candidate[setting] = not candidate.get(setting, False)
    elif setting.startswith('row.'):
        row = setting.removeprefix('row.')
        rows = set(candidate['rows'])
        if value == 'toggle':
            rows.symmetric_difference_update({row})
        else:
            # Keep independent common and pane choices, including previously hidden rows.
            rows.difference_update(MENU_SET_ROWS)
            if value == 'only':
                rows.add(row)
            elif value == 'all':
                rows.update(MENU_SET_ROWS)
            elif value == 'restore':
                if not _can_restore_rows() or _professional_rows(base) != _row_checkpoint[1]:
                    raise ValueError('No previous menu rows')
                rows.update(_row_checkpoint[0])
        candidate['rows'] = [item for item in CANONICAL_ROWS if item in rows]
    elif setting.startswith('center.'):
        candidate['center_buttons'][setting.removeprefix('center.')] = (
            None if value == 'none' else value)
    else:
        candidate[setting] = int(value) if setting == 'transparency' else value
    validate_settings(candidate)
    return candidate


def _store_session_setting(setting, settings):
    patch = _session_document['settings']
    if setting.startswith('row.'):
        patch['rows'] = deepcopy(settings['rows'])
    elif setting.startswith(('zone_buttons.', 'marking_menus.')):
        group, key = setting.split('.', 1)
        patch.setdefault(group, {})[key] = deepcopy(settings[group][key])
    elif setting.startswith('appearance.'):
        key = setting.removeprefix('appearance.')
        patch.setdefault('appearance', {})[key] = deepcopy(settings['appearance'][key])
    elif setting.startswith('center.'):
        button = setting.removeprefix('center.')
        patch.setdefault('center_buttons', {})[button] = settings['center_buttons'][button]
    else:
        patch[setting] = deepcopy(settings[setting])


def _remove_session_setting(setting):
    patch = _session_document['settings']
    if setting.startswith('row.'):
        patch.pop('rows', None)
    elif setting.startswith(('zone_buttons.', 'marking_menus.')):
        group, key = setting.split('.', 1)
        items = patch.get(group, {})
        items.pop(key, None)
        if not items:
            patch.pop(group, None)
    elif setting.startswith('appearance.'):
        appearance = patch.get('appearance', {})
        appearance.pop(setting.removeprefix('appearance.'), None)
        if not appearance:
            patch.pop('appearance', None)
    elif setting.startswith('center.'):
        buttons = patch.get('center_buttons', {})
        buttons.pop(setting.removeprefix('center.'), None)
        if not buttons:
            patch.pop('center_buttons', None)
    else:
        patch.pop(setting, None)


def reload_settings(context, *, session=None, _commit=False):
    """Resolve baseline/file/session layers and update non-owning Preferences controls."""
    global _settings, diagnostics, _session_document, _row_checkpoint
    if not _commit:
        _row_checkpoint = None
    session_errors = []
    if session is not None:
        _candidate, session_errors = resolve_hotbox([('session', session)])
        if not session_errors:
            _session_document = deepcopy(session)
    active_session = _session_document
    if _file_overrides_enabled(context):
        from . import runtime
        directory = runtime.profile_directory()
        if directory is not None:
            value, errors = load_hotbox_profiles(directory, session=active_session)
        else:
            value, errors = resolve_hotbox([('session', active_session)])
    else:
        value, errors = resolve_hotbox([('session', active_session)])
    _settings = value['settings']
    diagnostics = session_errors + errors
    _sync_preferences(context)


def current_settings():
    return deepcopy(_settings)


def preferences_are_syncing():
    return _syncing_preferences


def settings_storage_note(context):
    if not _file_overrides_enabled(context):
        return 'Session only: file overrides are disabled; Controls changes are not saved'
    from . import runtime
    directory = runtime.profile_directory()
    return f'User settings: {directory / "hotbox_user.json"}' if directory else 'No configuration directory'


def _preferences(context):
    try:
        configs = context.window_manager.keyconfigs
        config = configs.get(PRESET_NAME)
        return config.preferences if config is not None else None
    except (AttributeError, RuntimeError):
        return None


def _file_overrides_enabled(context):
    preferences = _preferences(context)
    return True if preferences is None else bool(preferences.use_file_overrides)


def _sync_preferences(context):
    global _syncing_preferences
    preferences = _preferences(context)
    if preferences is None or not hasattr(preferences, 'hotbox_style'):
        return
    _syncing_preferences = True
    try:
        preferences.hotbox_style = _settings['style']
        preferences.hotbox_center_rmb_popups = _settings.get('center_rmb_popups', False)
        preferences.hotbox_transparency = str(_settings['transparency'])
        for key, value in _settings['appearance'].items():
            if isinstance(value, list):
                value = tuple(channel/255 for channel in value)
            setattr(preferences, f'hotbox_{key}', value)
        for row in CANONICAL_ROWS:
            setattr(preferences, f'hotbox_row_{row}', row in _settings['rows'])
        for button in MOUSE_BUTTONS:
            setattr(preferences, f'hotbox_center_{button.lower()}',
                    _settings['center_buttons'][button] or 'none')
    finally:
        _syncing_preferences = False


def _next_generation():
    global _generation
    with _generation_lock:
        _generation += 1
        return _generation


def _validate_text(value, name, *, ascii_only=False, nonempty=False, max_length=None):
    if not isinstance(value, str):
        raise ValueError(f'{name} must be a string')
    if nonempty and not value:
        raise ValueError(f'{name} must not be empty')
    if max_length is not None and len(value) > max_length:
        raise ValueError(f'{name} exceeds {max_length} characters')
    if ascii_only and not value.isascii():
        raise ValueError(f'{name} must contain ASCII characters only')


class _SnapshotBudget(ValueError):
    """Only bounded optional items can be removed on this error."""


def validate_snapshot(value):
    """Strictly validate the complete Python-to-native snapshot contract."""
    if not isinstance(value, dict) or set(value) != {
            'schema_version', 'generation', 'settings', 'menus'}:
        raise ValueError('snapshot contains unknown or missing fields')
    if type(value['schema_version']) is not int or value['schema_version'] != 1:
        raise ValueError('schema_version must be integer 1')
    if type(value['generation']) is not int or value['generation'] <= 0:
        raise ValueError('generation must be a positive integer')
    validate_settings(value['settings'])
    menus = value['menus']
    if not isinstance(menus, list):
        raise ValueError('menus must be an array')
    if not all(isinstance(node, dict) for node in menus):
        raise ValueError('root menu groups must be objects')
    canonical = ['common', 'pane', 'center', 'modeling']
    complete = [*canonical, OBJECT_MENU, CREATE_MENU, COMPONENT_MENU,
                *MODEL_COMPANION_ROOTS, *TOOL_COMPANION_ROOTS.values()]
    ids = [node.get('id') for node in menus]
    extra = hotbox_workflow.rows(value['settings'])
    if ids and ids[-1] == hotbox_custom.ROW:
        if (hotbox_custom.ROW not in value['settings']['rows'] or
                menus[-1].get('presentation') != 'list' or len(menus[-1].get('children') or ()) != 1):
            raise ValueError('Unexpected custom group')
        extra.append(hotbox_custom.ROW)
    if extra and ids != [*complete, CONVERSION_MENU, 'internal', *extra]:
        raise ValueError('workflow groups must match visible menu sets')
    if not extra and ids not in (canonical, [*canonical, OBJECT_MENU],
                                [*canonical, OBJECT_MENU, CREATE_MENU], complete,
                                [*complete, 'internal'],
                                [*complete, CONVERSION_MENU, 'internal']):
        raise ValueError('root menus must match a canonical catalog or the complete companion catalog')
    if not all(node.get('kind') == 'menu' for node in menus):
        raise ValueError('root menu groups must have menu kind')

    identifiers = set()
    menu_ids = set()
    center_setting_menu_ids = set()
    active = set()
    count = 0
    current_row = ''
    menu_path = []

    def visit(node, depth, parent_presentation='', parent_command='', parent_id=''):
        nonlocal count
        if depth > MAX_DEPTH:
            raise ValueError(f'menu depth exceeds {MAX_DEPTH}')
        identity = id(node)
        if identity in active:
            raise ValueError('menu tree contains a cycle')
        if not isinstance(node, dict):
            raise ValueError('menu node must be an object')
        fields = set(node)
        if not NODE_FIELDS <= fields or fields - (NODE_FIELDS | {'value', 'direction', 'presentation',
                                                                  'indicator', 'checked', 'tear_off'}):
            raise ValueError('menu node contains unknown or missing fields')

        identifier = node['id']
        _validate_text(identifier, 'node id', ascii_only=True, nonempty=True, max_length=MAX_TEXT)
        if identifier.startswith(('@scroll:', '@tear:')):
            raise ValueError('node id uses reserved layout control prefix')
        if identifier in identifiers:
            raise ValueError(f'duplicate menu node id: {identifier}')
        identifiers.add(identifier)
        count += 1
        limit = MAX_WORKFLOW_NODES if current_row else MAX_NODES
        if count > limit:
            raise _SnapshotBudget(f'menu tree exceeds {limit} nodes')
        custom = current_row == hotbox_custom.ROW
        if custom and depth > 1 and (identifier != hotbox_custom.ITEM or node['kind'] != 'command'):
            raise ValueError('Unexpected custom entry')
        if depth > 1 and (bool(current_row) and not custom) != identifier.startswith(hotbox_workflow.PREFIX):
            raise ValueError('Unexpected workflow node placement')
        if current_row and not custom and depth > 1 and not identifier.startswith('flow.' + current_row + '.'):
            raise ValueError('Unexpected workflow group')

        kind = node['kind']
        if identifier.startswith(hotbox_edit.PREFIX) or node['command'].startswith(hotbox_edit.PREFIX):
            if identifier in hotbox_edit.GROUPS.values():
                if kind != 'menu' or parent_id != 'common.edit' or node.get('presentation') != 'list':
                    raise ValueError('Invalid Edit popup group')
            elif (kind != 'command' or identifier != node['command'] or
                  hotbox_edit.PARENTS.get(identifier) != parent_id or node['children']):
                raise ValueError('Invalid Edit popup')
        elif parent_id in hotbox_edit.GROUPS.values():
            raise ValueError('Unknown Edit popup')
        if 'indicator' in node or 'checked' in node:
            disabled_workflow = (kind == 'disabled' and
                                 node.get('indicator') == (hotbox_workflow.placeholder_indicator(identifier)
                                                           if current_row else UNAVAILABLE_INDICATORS.get(identifier)) and
                                 node.get('enabled') is False and node.get('command') == '' and
                                 (node.get('checked') is False or
                                  identifier == CREATE_MENU + '.exit_on_completion'))
            if ((kind != 'command' and not disabled_workflow) or node.get('indicator') not in {'radio', 'checkbox'} or
                    type(node.get('checked')) is not bool):
                raise ValueError('Invalid read-only command indicator')
        if not isinstance(kind, str) or kind not in NODE_KINDS:
            raise ValueError('unknown menu node kind')
        personal_parent = marking_profile.branch(parent_id)
        if 'direction' in node or (parent_presentation == 'radial' and not personal_parent):
            if (not isinstance(node.get('direction'), str) or node['direction'] not in DIRECTIONS or
                    parent_presentation != 'radial' or kind == 'separator'):
                raise ValueError('invalid direction or placement')
        if 'presentation' in node:
            if kind != 'menu' or node['presentation'] not in ('radial', 'list'):
                raise ValueError('invalid menu presentation')
        _validate_text(node['label'], 'node label', max_length=MAX_TEXT)
        _validate_text(node['command'], 'node command')
        _validate_text(node['reason'], 'node reason')
        if type(node['enabled']) is not bool:
            raise ValueError('node enabled must be boolean')
        children = node['children']
        if not isinstance(children, list):
            raise ValueError('node children must be an array')
        # These two actions also appear elsewhere, including in the M3 menu.
        if identifier in CREATE_WORKFLOW_ROWS or (parent_id == CREATE_MENU and
                                                   node['command'] in CREATE_WORKFLOW_ROWS.values()):
            if (parent_id != CREATE_MENU or children or node.get('indicator') != 'checkbox' or
                    kind not in {'command', 'disabled'} or
                    (kind == 'command' and CREATE_WORKFLOW_ROWS.get(identifier) != node['command'])):
                raise ValueError('Invalid creation workflow toggle')
        mode_item = parent_id == toolbox_tools.MODE_MENU
        if mode_item:
            if (kind != 'command' or identifier != node['command'] or children or
                    not toolbox_tools.mode_command(identifier)):
                raise ValueError('Invalid mode tool')
        elif identifier == toolbox_tools.MODE_MENU:
            if (kind != 'menu' or node.get('presentation') != 'list' or
                    parent_id not in {'pane', 'pane.panels'} or not children):
                raise ValueError('Invalid mode tool menu')
        elif identifier.startswith(toolbox_tools.MODE_PREFIX) or node['command'].startswith(toolbox_tools.MODE_PREFIX):
            raise ValueError('Unexpected mode tool')
        quick_material = hotbox_materials.binding(identifier)
        if quick_material and (depth != 3 or kind != 'command' or fields != NODE_FIELDS or
                               node['command'] != quick_material or children or parent_presentation != 'list' or
                               identifier.rpartition('.')[0] != parent_id or
                               not hotbox_materials.displayable(node['label'])):
            raise ValueError('Invalid material shortcut')
        if identifier == viewport_actions.sequence_view.CUT_MENU:
            if (kind != 'menu' or parent_id != 'pane.view' or node.get('presentation') != 'list' or
                    tuple(child.get('command') if isinstance(child, dict) else None for child in children)
                    != tuple(viewport_actions.sequence_view.CUTS)):
                raise ValueError('Invalid camera cuts menu')
        if 'tear_off' in node and not hotbox_tear.valid_flag(node, menu_path):
            raise ValueError('Invalid tear-off menu')
        snap_rows = tool_actions.tool_snap.VIEW_ROWS
        if identifier in snap_rows or node['command'] in snap_rows.values():
            if (kind != 'command' or snap_rows.get(identifier) != node['command'] or
                    identifier.rpartition('.')[0] != parent_id or parent_presentation != 'list' or
                    children or node.get('indicator') != 'checkbox' or 'direction' in node or 'value' in node):
                raise ValueError('Invalid viewport snap toggle')
        gestures = tool_actions.transform_gestures
        if identifier in gestures.UV_ROWS or node['command'] == gestures.PRESERVE_UV:
            if (kind != 'command' or node['command'] != gestures.PRESERVE_UV or
                    gestures.UV_ROWS.get(identifier) != parent_id or parent_presentation != 'list' or
                    children or node.get('indicator') != 'checkbox'):
                raise ValueError('Invalid Preserve UVs row')
        if not bezier_hotbox.valid_slot(node, parent_id, depth):
            raise ValueError('Invalid Bezier marking menu row')
        if not control_hotbox.valid_slot(node, parent_id, depth):
            raise ValueError('Invalid control point menu row')
        if not mask_menu.valid_slot(node, parent_id):
            raise ValueError('Invalid selection mask row')
        item_value = node.get('value', '')
        if not isinstance(item_value, str):
            raise ValueError('node value must be a string')

        if children and kind != 'menu':
            if (kind not in {'command', 'disabled'} or len(children) != 1 or
                    not isinstance(children[0], dict) or children[0].get('id') != identifier + '.options' or
                    children[0].get('kind') not in {'command', 'disabled'} or children[0].get('children') or
                    'direction' in children[0] or 'presentation' in children[0]):
                raise ValueError('only menu nodes or a single strict options cell can have children')
        personal = (kind == 'setting' and node['command'].startswith('center.') and
                    item_value in marking_profile.CUSTOM)
        if identifier.startswith(_PERSONAL_PREFIX) or personal:
            if not personal or _PERSONAL_ROWS.get(identifier) != (parent_id, node['command'], item_value):
                raise ValueError('Invalid personal center assignment')
        restore = kind == 'setting' and node['command'] == 'row.sets' and item_value == 'restore'
        if (restore != (identifier == 'center.controls.restore_sets') or
                (restore and (parent_id != 'center.controls' or children))):
            raise ValueError('Invalid menu row restore entry')
        if personal_parent:
            if parent_presentation != 'radial' or 'value' in node:
                raise ValueError('Invalid personal marking menu branch')
            if 'direction' in node:
                if (identifier != parent_id + '.' + node['direction'] or
                        kind not in {'menu', 'command'}):
                    raise ValueError('Invalid personal marking slot')
                if kind == 'menu' and (not marking_profile.branch(identifier) or not children or
                                       node.get('presentation') != 'radial' or not node['enabled']):
                    raise ValueError('Invalid personal marking submenu')
            elif (not marking_profile.list_slot(identifier, parent_id) or children or
                  kind not in {'command', 'separator'} or
                  (kind == 'separator' and (node['label'] or node['reason']))):
                raise ValueError('Invalid personal marking list entry')
        elif identifier.startswith('zone.custom') and (
                identifier not in marking_profile.CUSTOM or kind != 'menu' or
                node.get('presentation') != 'radial' or depth != 2 or
                parent_id != 'internal' or parent_presentation != 'list'):
            raise ValueError('Invalid personal marking root')
        if kind == 'menu':
            if node['command'] or item_value:
                raise ValueError('menu nodes cannot carry command or value')
            if marking_profile.branch(identifier):
                marking_profile.validate_children(identifier, children)
            if not personal_parent:
                menu_ids.add(identifier)
        elif kind == 'command':
            panels = menubar_actions.HOTBOX_WINDOWS
            creates = menubar_actions.HOTBOX_CREATES
            views = viewport_actions.PANEL_ROWS
            cameras = viewport_actions.CAMERA_ROWS
            shading = viewport_actions.SHADING_ROWS
            navigation = viewport_actions.NAVIGATION_ROWS
            if custom or identifier == hotbox_custom.ITEM or node['command'] == hotbox_custom.COMMAND:
                if (not custom or identifier != hotbox_custom.ITEM or node['command'] != hotbox_custom.COMMAND or
                        parent_id != hotbox_custom.ROW or children):
                    raise ValueError('Invalid Quick Favorites entry')
            elif current_row:
                target = hotbox_workflow.binding(identifier)
                if (not target or node['command'] != identifier or target.parent != parent_id or
                        target.row != current_row):
                    raise ValueError('Invalid workflow command placement')
            elif identifier.startswith('zone.') or node['command'].startswith('zone.'):
                if children or not hotbox_zones.command_allowed(
                        identifier, parent_id, node.get('direction'), node['command']):
                    raise ValueError('Invalid hotbox zone action')
            elif identifier in hotbox_generate.ROWS or node['command'] in hotbox_generate.COMMANDS:
                if not hotbox_generate.valid_node(identifier, node['command'], parent_id, parent_command, children):
                    raise ValueError('Unexpected Generate hotbox command')
            elif identifier in hotbox_uv.ROWS or node['command'] in hotbox_uv.COMMANDS:
                key = node['command']
                option = key.endswith('.options')
                if (hotbox_uv.ROWS.get(identifier) != key or
                        (option and (parent_id != identifier.removesuffix('.options') or
                                     parent_command != key.removesuffix('.options') or children)) or
                        (not option and (parent_id != 'modeling.uv' or parent_command or
                                         bool(children) != (identifier + '.options' in hotbox_uv.ROWS)))):
                    raise ValueError('Invalid UV hotbox row')
            elif identifier in context_face_mapping.ALL_ROWS or node['command'] in context_face_mapping.COMMANDS:
                key = node['command']
                if (context_face_mapping.ALL_ROWS.get(identifier) != key or
                        parent_id != identifier.rpartition('.')[0] or
                        (key.endswith('.options') and parent_command != key.removesuffix('.options')) or
                        [child.get('command') for child in children] !=
                        ([key + '.options'] if identifier + '.options' in context_face_mapping.ALL_ROWS else [])):
                    raise ValueError('Invalid projection or texture border row')
            elif identifier in UV_ROWS or node['command'] in UV_ROWS:
                if (identifier not in UV_ROWS or node['command'] != identifier or children or
                        parent_id != identifier.rpartition('.')[0]):
                    raise ValueError('Invalid UV marking command')
            elif identifier in HISTORY_LINKS:
                if HISTORY_LINKS[identifier] != node['command'] or parent_id != HISTORY_ROOT or children:
                    raise ValueError('Invalid history modifier link')
            elif (identifier.startswith(COMPONENT_MENU + '.') or node['command'] in TARGET_COMMANDS or
                  node['command'] == 'context.select_target'):
                if ((quick_material or COMPONENT_MENU_COMMANDS.get(identifier)) != node['command'] or
                        identifier.rpartition('.')[0] != parent_id or
                        (children and identifier != COMPONENT_MENU + '.select_similar')):
                    raise ValueError('Invalid target command placement')
            elif node['command'] in menubar_visibility.COMMANDS or identifier in menubar_visibility.ROWS:
                if (parent_id != 'center.controls.window' or children or
                        menubar_visibility.ROWS.get(identifier) != node['command']):
                    raise ValueError('Invalid window controls row')
            elif node['command'] in edit_keys.ROWS or identifier in edit_keys.ROWS.values():
                key = node['command']
                if edit_keys.ROWS.get(key) != identifier:
                    raise ValueError('Invalid Edit Keys command')
                options = edit_keys.OPTIONS
                if key in options.values():
                    if (options.get(parent_command) != key or
                            parent_id != edit_keys.ROWS[parent_command] or children):
                        raise ValueError('Invalid Edit Keys options')
                elif (parent_id != edit_keys.PARENT or len(children) != 1 or
                      (key in options and children[0].get('command') != options[key]) or
                      (key not in options and children[0]['kind'] != 'disabled')):
                    raise ValueError('Invalid Edit Keys row')
            elif node['command'] in edit_by_type.ROWS or identifier in edit_by_type.ROWS.values():
                key = node['command']
                options = edit_by_type.OPTIONS
                if edit_by_type.ROWS.get(key) != identifier:
                    raise ValueError('Invalid Delete by Type command')
                if key in options.values():
                    if (options.get(parent_command) != key or children or
                            parent_id != edit_by_type.ROWS[parent_command]):
                        raise ValueError('Invalid Delete by Type option')
                elif (parent_command or parent_id != identifier.rpartition('.')[0] or
                      len(children) != int(key in options) or
                      (key in options and children[0].get('command') != options[key])):
                    raise ValueError('Invalid Delete by Type row')
            elif node['command'] in hotbox_files.ROWS or identifier in hotbox_files.ROWS.values():
                if not hotbox_files.valid_row(identifier, node['command'], parent_id, parent_command, children):
                    raise ValueError('Invalid File row')
            elif node['command'] in MEDIA_ROWS or identifier in MEDIA_ROWS.values():
                if parent_id != 'common.file' or children or MEDIA_ROWS.get(node['command']) != identifier:
                    raise ValueError('Invalid media preview row')
            elif node['command'] == ANGLE_OPTIONS.removesuffix('.options') or identifier + '.options' in ANGLE_OPTION_ROWS:
                if (identifier + '.options' not in ANGLE_OPTION_ROWS or
                        node['command'] != ANGLE_OPTIONS.removesuffix('.options') or
                        parent_id != identifier.removesuffix('.angle') or parent_command or
                        node.get('indicator') != 'radio' or len(children) != 1 or
                        children[0].get('command') != ANGLE_OPTIONS):
                    raise ValueError('Invalid angle constraint row')
            elif node['command'] == ANGLE_OPTIONS or identifier in ANGLE_OPTION_ROWS:
                if (identifier not in ANGLE_OPTION_ROWS or node['command'] != ANGLE_OPTIONS or
                        parent_id != identifier.removesuffix('.options') or
                        parent_command != ANGLE_OPTIONS.removesuffix('.options') or children or 'indicator' in node):
                    raise ValueError('Invalid linked face angle option cell')
            elif node['command'] in TRANSFORM_OPTIONS or identifier in OPTION_ROWS:
                if (OPTION_ROWS.get(identifier) != node['command'] or children or
                        TRANSFORM_OPTIONS[node['command']][0] != parent_command):
                    raise ValueError('Invalid transformation option cell')
            elif (node['command'] in viewport_actions.VIEW_CONTROL_ROWS or
                  identifier in viewport_actions.VIEW_CONTROL_IDS):
                row = viewport_actions.VIEW_CONTROL_ROWS.get(node['command'])
                if (not row or (identifier, parent_id) != row or
                        (node['command'] == viewport_actions.PREVIEW_MATERIAL and node.get('indicator') != 'radio') or
                        (node['command'] in {viewport_actions.SCENE_WORLD, viewport_actions.SEQUENCE_TIME} and
                         node.get('indicator') != 'checkbox') or
                        (node['command'] == viewport_actions.ISOLATION_PREVIOUS and 'indicator' in node) or
                        (node['command'] in viewport_actions.sequence_view.CUTS and 'indicator' in node) or
                        (node['command'] == viewport_actions.PAN_ZOOM and
                         (len(children) != 1 or children[0].get('command') != viewport_actions.PAN_ZOOM_VALUES)) or
                        (node['command'] != viewport_actions.PAN_ZOOM and children)):
                    raise ValueError('Invalid viewport control row')
            elif node['command'] == viewport_actions.BOOKMARK or identifier == viewport_actions.BOOKMARK_ROW:
                if (identifier != viewport_actions.BOOKMARK_ROW or node['command'] != viewport_actions.BOOKMARK or
                        parent_id != viewport_actions.BOOKMARK_ROW.rsplit('.', 1)[0] or len(children) != 1 or
                        children[0].get('kind') != 'command' or
                        children[0].get('command') != viewport_actions.BOOKMARK_OPTIONS):
                    raise ValueError('Invalid isolation bookmark')
            elif (node['command'] == viewport_actions.BOOKMARK_OPTIONS or
                  identifier == viewport_actions.BOOKMARK_ROW + '.options'):
                if (identifier != viewport_actions.BOOKMARK_ROW + '.options' or
                        node['command'] != viewport_actions.BOOKMARK_OPTIONS or
                        parent_command != viewport_actions.BOOKMARK or
                        parent_id != viewport_actions.BOOKMARK_ROW or children):
                    raise ValueError('Invalid isolation bookmark options')
            elif node['command'] == pane_renderer.MENU or identifier == pane_renderer.ROW:
                if (identifier != pane_renderer.ROW or node['command'] != pane_renderer.MENU or
                        parent_id != 'pane.renderer' or 'indicator' in node or len(children) != 1 or
                        children[0].get('kind') != 'command' or children[0].get('command') != pane_renderer.OPTIONS):
                    raise ValueError('Invalid scene renderer menu')
            elif node['command'] == pane_renderer.OPTIONS or identifier == pane_renderer.ROW + '.options':
                if (identifier != pane_renderer.ROW + '.options' or node['command'] != pane_renderer.OPTIONS or
                        parent_command != pane_renderer.MENU or parent_id != pane_renderer.ROW or children):
                    raise ValueError('Invalid scene renderer options')
            elif node['command'] in navigation or identifier in navigation.values():
                body = node['command']
                if (parent_id != 'maya.pane.view.camera_tools' or navigation.get(body) != identifier or
                        (body == 'view.fly' and children) or
                        (body in viewport_actions.NAVIGATION_RTC and
                         (len(children) != 1 or children[0].get('kind') != 'command' or
                          children[0].get('command') != body + '.options'))):
                    raise ValueError('Invalid navigation row')
            elif (node['command'] in viewport_actions.NAVIGATION_OPTIONS or
                  identifier in viewport_actions.NAVIGATION_OPTIONS.values()):
                if (children or viewport_actions.NAVIGATION_OPTIONS.get(node['command']) != identifier or
                        navigation.get(parent_command) != parent_id or node['command'] != parent_command + '.options'):
                    raise ValueError('Invalid navigation option')
            elif (node['command'] in viewport_actions.IMAGE_ROWS or
                  identifier in {row for row, _ in viewport_actions.IMAGE_ROWS.values()}):
                if (parent_id != viewport_actions.IMAGE_PARENT or children or
                        viewport_actions.IMAGE_ROWS.get(node['command'], (None,))[0] != identifier):
                    raise ValueError('Invalid Image Plane row')
            elif node['command'] in viewport_actions.POPOVERS or identifier in viewport_actions.POPOVER_IDS:
                popover = viewport_actions.POPOVERS.get(node['command'])
                if not popover or identifier != 'panel.' + node['command'] or parent_id != popover[0] or children:
                    raise ValueError('Invalid viewport popover')
            elif (node['command'] == viewport_actions.FOG or identifier == viewport_actions.FOG_ROW):
                if (node['command'] != viewport_actions.FOG or identifier != viewport_actions.FOG_ROW or
                        parent_id != 'pane.shading' or node.get('indicator') != 'checkbox' or
                        len(children) != 1 or children[0].get('command') != viewport_actions.FOG_OPTIONS):
                    raise ValueError('Invalid Hardware Fog entry')
            elif (node['command'] == viewport_actions.FOG_OPTIONS or
                  identifier == viewport_actions.FOG_ROW + '.options'):
                if (node['command'] != viewport_actions.FOG_OPTIONS or identifier != viewport_actions.FOG_ROW + '.options'
                        or parent_id != viewport_actions.FOG_ROW or parent_command != viewport_actions.FOG or
                        children or 'indicator' in node):
                    raise ValueError('Invalid Hardware Fog options')
            elif (node['command'] == viewport_actions.TWO_SIDED or identifier == 'maya.pane.lighting.two_sided_lighting'):
                if (node['command'] != viewport_actions.TWO_SIDED or identifier != 'maya.pane.lighting.two_sided_lighting'
                        or parent_id != 'pane.lighting' or children or node.get('indicator') != 'checkbox'):
                    raise ValueError('Invalid Two Sided Lighting entry')
            elif node['command'] in shading or identifier in shading.values():
                if (parent_id != 'pane.shading' or shading.get(node['command']) != identifier or children or
                        (node['command'] == viewport_actions.BOUNDS and node.get('indicator') != 'radio')):
                    raise ValueError('Invalid Shading row')
            elif node['command'] == viewport_actions.ALIGN_TO_FACE or identifier == 'maya.pane.view.align_camera_to_polygon':
                if (node['command'] != viewport_actions.ALIGN_TO_FACE or parent_id != 'pane.view' or
                        identifier != 'maya.pane.view.align_camera_to_polygon' or children):
                    raise ValueError('Invalid Align Camera To Polygon row')
            elif node['command'] in viewport_actions.AXIS_VIEWS or identifier in viewport_actions.AXIS_ROWS:
                if (parent_id != viewport_actions.AXIS_PARENT or children or
                        viewport_actions.AXIS_ROWS.get(identifier) != node['command']):
                    raise ValueError('Invalid View Along Axis row')
            elif node['command'] == viewport_actions.LOOK_AT_SELECTION or identifier == 'maya.pane.view.look_at_selection':
                if (node['command'] != viewport_actions.LOOK_AT_SELECTION or parent_id != 'pane.view' or
                        identifier != 'maya.pane.view.look_at_selection' or children):
                    raise ValueError('Invalid Look at Selection row')
            elif node['command'] in cameras or identifier in cameras.values():
                if (cameras.get(node['command']) != identifier or children or
                        ((node['command'] == viewport_actions.FILM_GATE or
                          node['command'] in viewport_actions.COMPOSITION_GUIDES or
                          node['command'] in viewport_actions.FILM_FITS or
                          node['command'] in viewport_actions.FRAME_CHOICES) and
                         parent_id != 'maya.pane.view.camera_settings') or
                        (node['command'] in {viewport_actions.CAMERA_ATTRIBUTES, viewport_actions.LOCK_CAMERA} and
                         parent_id != 'pane.view')):
                    raise ValueError('Invalid camera display row')
            elif (node['command'] in menubar_actions.STEREO_ACTIONS or
                  any(identifier == creates[key] for key in menubar_actions.STEREO_ACTIONS)):
                if (creates.get(node['command']) != identifier or parent_id != identifier.rpartition('.')[0] or
                        parent_command or children):
                    raise ValueError('Invalid Stereo Camera row')
            elif node['command'] in creates or identifier in creates.values():
                if (creates.get(node['command']) != identifier or parent_id != identifier.rpartition('.')[0] or
                        not children or children[0]['kind'] != 'command' or
                        children[0].get('command') != create_object_entries.ACTION_OPTIONS[node['command']]):
                    raise ValueError('Invalid Create row')
            elif (node['command'] in create_object_entries.ACTION_OPTIONS.values() or
                  (identifier.endswith('.options') and identifier[:-8] in creates.values())):
                if (children or creates.get(parent_command) != parent_id or identifier != parent_id + '.options' or
                        node['command'] != create_object_entries.ACTION_OPTIONS.get(parent_command)):
                    raise ValueError('Invalid Create option')
            elif node['command'] in views or identifier in views.values():
                if (views.get(node['command']) != identifier or
                        ((node['command'] in viewport_actions.NEW_CAMERAS or
                          node['command'] in viewport_actions.PANEL_OBJECT_DIALOGS or
                          node['command'] == viewport_actions.PANEL_STEREO) and
                         (parent_command or parent_id != identifier.rpartition('.')[0])) or
                        (node['command'] in {viewport_actions.COPY_PANEL, viewport_actions.DETACH_PANEL, 'panel.panel_editor'}
                         and parent_id != 'pane.panels') or
                        ((node['command'] in viewport_actions.PANEL_EDITOR_LABELS or
                          node['command'] == viewport_actions.REFERENCE_PANEL) and
                         parent_id != 'maya.pane.panels.panel') or
                        (node['command'] == viewport_actions.EDIT_LAYOUTS and
                         parent_id != 'maya.pane.panels.saved_layouts') or
                        (node['command'] in viewport_actions.PANE_ACTIONS and parent_id != 'maya.pane.panels.layouts') or
                        (node['command'] == viewport_actions.LOOK_THROUGH and
                         (parent_id != 'pane.panels' or len(children) != 1 or
                          children[0].get('command') != viewport_actions.LOOK_OPTIONS)) or
                        (node['command'] == viewport_actions.LOOK_OPTIONS and
                         (parent_id != views[viewport_actions.LOOK_THROUGH] or
                          parent_command != viewport_actions.LOOK_THROUGH)) or
                        (node['command'] != viewport_actions.LOOK_THROUGH and children)):
                    raise ValueError('Invalid Panels row')
            elif (node['command'] in WORKSPACE_FILES or identifier in WORKSPACE_FILE_ROWS or
                  node['command'] == REMOVE_CURRENT or identifier == WORKSPACE_COMMANDS[REMOVE_CURRENT]):
                if parent_id != WORKSPACE_MENU or children or WORKSPACE_COMMANDS.get(node['command']) != identifier:
                    raise ValueError('Invalid workspace file row')
            elif node['command'] in window_preview.ROWS or identifier in window_preview.ROWS.values():
                if not window_preview.valid_row(identifier, node['command'], parent_id, parent_command, children):
                    raise ValueError('Invalid Windows preview command')
            elif node['command'] in menubar_actions.GRAPH_OPTIONS or identifier in menubar_actions.GRAPH_OPTIONS.values():
                key = node['command']
                if (menubar_actions.GRAPH_OPTIONS.get(key) != identifier or children or
                        parent_command != key.removesuffix('.options') or parent_id != identifier.removesuffix('.options')):
                    raise ValueError('Invalid object graph options')
            elif node['command'] in menubar_actions.GRAPH_WINDOWS or identifier in menubar_actions.GRAPH_ROWS:
                if (panels.get(node['command']) != identifier or parent_id != 'maya.common.windows.general_editors' or
                        parent_command or len(children) != 1 or children[0].get('kind') != 'command' or
                        children[0].get('command') != node['command'] + '.options'):
                    raise ValueError('Invalid object graph row')
            elif node['command'] in panels or identifier in panels.values():
                target_parent = identifier.rpartition('.')[0]
                if target_parent == 'maya.common.windows':
                    target_parent = 'common.windows'
                if (panels.get(node['command']) != identifier or children or
                        ((node['command'] in menubar_actions.WINDOW_EDITOR_ROWS or
                          node['command'] == menubar_actions.MINIMIZE) and parent_id != target_parent) or
                        (node['command'] == 'properties.render' and
                         parent_id != 'maya.common.windows.rendering_editors')):
                    raise ValueError('Invalid Windows editor row')
            elif (not mode_item and identifier not in hotbox_edit.PARENTS and node['command'] not in control_hotbox.COMMANDS and
                    node['command'] not in bezier_hotbox.COMMANDS and
                    node['command'] not in COMMANDS and node['command'] not in viewport_actions.LISTS and
                    node['command'] not in custom_axis.COMMANDS and node['command'] not in hotbox_sets.COMMANDS and
                    node['command'] not in tool_actions.COMMANDS and node['command'] not in mask_menu.COMMANDS and
                    window_preferences.ROWS.get(node['command']) != identifier and
                    WORKSPACE_COMMANDS.get(node['command']) != identifier):
                raise ValueError(f'unknown command ID: {node["command"]}')
            if node['command'] == TOOL_SETTINGS:
                if identifier not in TOOL_SETTINGS_ITEMS or children:
                    raise ValueError('invalid tool settings row')
            elif identifier in TOOL_SETTINGS_ITEMS:
                raise ValueError('unexpected tool settings command')
            if item_value:
                raise ValueError('non-setting value must be empty')
        elif kind == 'setting':
            if current_row:
                raise ValueError('Menu set rows cannot change hotbox settings')
            if node['command'] not in SETTING_VALUES or item_value not in SETTING_VALUES[node['command']]:
                raise ValueError('unknown setting ID or option')
            # Unassigned personal rings are resolved after applying the setting.
            if node['command'].startswith('center.') and item_value != 'none' and not personal:
                center_setting_menu_ids.add(item_value)
        else:
            if node['command'] or item_value:
                raise ValueError('non-setting value and command must be empty')
            if kind in {'separator', 'disabled'} and node['enabled']:
                raise ValueError(f'{kind} nodes cannot be enabled')
            if kind == 'disabled' and not node['reason']:
                raise ValueError('disabled nodes require a reason')

        active.add(identity)
        menu_path.append(identifier)
        try:
            directions = [child.get('direction') for child in children
                          if isinstance(child, dict) and 'direction' in child]
            if any(directions.count(direction) > 1 for direction in directions):
                raise ValueError('duplicate direction in ring')
            for child in children:
                visit(child, depth + 1, node.get('presentation', ''), node['command'], identifier)
        finally:
            menu_path.pop()
            active.remove(identity)

    for root in menus:
        if root['id'] in extra:
            if not current_row:
                count = 0
            current_row = root['id']
        visit(root, 1)
    bezier = menu_ids & bezier_hotbox.ROOTS
    if bezier:
        if (menu_ids & control_hotbox.ROOTS or
                bezier not in ({bezier_hotbox.ANCHOR, bezier_hotbox.MENU}, {bezier_hotbox.HANDLE})):
            raise ValueError('Invalid Bezier marking menu combination')
        menu_ids.difference_update(bezier)
        menu_ids.discard('internal')
    if menu_ids & control_hotbox.ROOTS:
        if not control_hotbox.ROOTS <= menu_ids:
            raise ValueError('Missing control point menu')
        menu_ids.difference_update(control_hotbox.ROOTS)
        menu_ids.discard('internal')
    if not center_setting_menu_ids <= menu_ids:
        raise ValueError('center setting references an unresolved menu ID')
    for button, menu_id in value['settings'].get('zone_buttons', {}).items():
        if menu_id is not None and menu_id not in menu_ids:
            raise ValueError(f'{button} references an unresolved zone menu')
    for button, menu_id in value['settings']['center_buttons'].items():
        if menu_id is not None and menu_id not in menu_ids:
            raise ValueError(f'{button} references an unresolved menu ID')
    return value


def make_snapshot(*, generation, settings=None, menus=None):
    """Build and validate an independent snapshot document."""
    if menus is None:
        menus = list(_catalog_with_recent())
        active = DEFAULT_SETTINGS if settings is None else settings
        _insert_personal_buttons(menus, active, False)
        hotbox_zones.attach(None, menus, active)
        menus.extend(hotbox_workflow.groups(None, active))
    value = {
        'schema_version': 1,
        'generation': generation,
        'settings': deepcopy(DEFAULT_SETTINGS if settings is None else settings),
        'menus': list(deepcopy(menus)),
    }
    validate_snapshot(value)
    return value


def serialize_snapshot(value):
    """Validate and serialize a snapshot within the native boundary limit."""
    validate_snapshot(value)
    try:
        # Only resolved nodes and button bindings cross the native boundary.
        native = dict(value, settings=dict(value['settings']))
        native['settings'].pop('marking_menus', None)
        payload = json.dumps(native, ensure_ascii=False, allow_nan=False,
                             separators=(',', ':'), sort_keys=True)
    except (TypeError, ValueError, RecursionError) as error:
        raise ValueError(f'snapshot is not JSON serializable: {error}') from error
    limit = MAX_JSON_BYTES
    if hotbox_workflow.rows(value['settings']):
        limit += MAX_WORKFLOW_BYTES
    if len(payload.encode('utf-8')) > limit:
        raise _SnapshotBudget('snapshot exceeds the active hotbox menu budget')
    return payload


_PERSONAL_PREFIX = 'center.controls.personal.'
_PERSONAL_ROWS = {
    _PERSONAL_PREFIX + button + '.' + slot:
        ('center.controls.buttons.' + button.lower(), 'center.' + button, slot)
    for button in MOUSE_BUTTONS for slot in marking_profile.CUSTOM
}


def _insert_personal_buttons(menus, settings, chinese):
    from .hotbox_catalog import _setting

    internal = next(node for node in menus if node['id'] == 'internal')
    extensions = next(node for node in internal['children'] if node['id'] == 'internal.blender')
    buttons = next(node for node in extensions['children'] if node['id'] == 'center.controls.buttons')
    targets = {node['id']: node['children'] for node in buttons['children']}
    personal = settings.get('marking_menus', DEFAULT_SETTINGS['marking_menus'])
    for identifier, (parent, command, slot) in _PERSONAL_ROWS.items():
        name = personal[slot]['label']
        short = name if len(name) <= 14 else name[:13] + '…'
        fallback = command == 'center.RIGHTMOUSE' and settings.get('center_rmb_popups')
        label = ('备用 ' if chinese else 'Fallback ') if fallback else ('个人 ' if chinese else 'Personal ')
        targets[parent].append(_setting(identifier, f'{label}{slot[-1]} · {short}', command, slot))


def _catalog_with_recent(*, include_empty_rmb=False):
    menus = default_catalog(include_empty_rmb=include_empty_rmb)
    center = next(node for node in menus if node['id'] == 'center')
    recent_menu = next(node for node in center['children'] if node['id'] == 'center.recent')
    recent_menu['children'] = [{
        'id': f'center.recent.{index}.{command.replace(".", "_")}',
        'kind': 'command',
        'label': COMMANDS[command].label,
        'command': command,
        'enabled': True,
        'reason': '',
        'children': [],
    } for index, command in enumerate(recent.items())]
    recent_menu['enabled'] = bool(recent_menu['children'])
    recent_menu['reason'] = '' if recent_menu['enabled'] else 'No recent commands in this session'
    # Both visual routes show the same session history. Native node IDs stay unique.
    group = next(node for node in menus if node['id'] == 'common')
    edit = next(node for node in group['children'] if node['id'] == 'common.edit')
    entry = next(node for node in edit['children'] if node['id'] == 'maya.common.edit.recent_commands_list')
    entry.update(kind='menu', presentation='list', enabled=recent_menu['enabled'], reason=recent_menu['reason'],
                 children=[dict(item, id=item['id'].replace('center.', 'edit.', 1), children=[])
                           for item in recent_menu['children']])
    return menus


# Exact, equivalent context diagnostics keep the full catalog within the fixed JSON budget.
# Unique disabled-gap explanations and unknown errors are never shortened or truncated.
_CAPABILITY_REASONS = {
    'Requires a supported modeling mode in a 3D View window': 'Requires modeling view',
    'Unavailable in the current object or component mode': 'Unavailable mode',
    'Requires an editable scene': 'Scene is not editable',
    'Select eligible editable targets or components for this operation': 'Select editable items',
    'Select the required editable source and target objects': 'Select source + target',
    'Native operation requires a valid target or selection': 'Select valid targets',
    'Native operation is unavailable': 'Operation unavailable',
    'Requires a 3D View window in Object or mesh Edit Mode': 'Requires modeling view',
    'Requires a single Edit Mesh domain with visible editable component selection': 'Select one Mesh domain',
    'Component modeling hotbox is unavailable in this context': 'Unavailable mode',
    'Primitive creation requires an editable scene': 'Scene is not editable',
    'Creation hotbox requires Object Mode with no selected objects': 'Empty Object Mode only',
    'Creation hotbox is unavailable in this context': 'Unavailable mode',
    'Primitive creation requires Object Mode': 'Requires Object Mode',
    'Native primitive creation is unavailable in this context': 'Creation unavailable',
    'Select a visible, editable mesh first': 'Select editable Mesh',
    'Blender selection operator is unavailable in this context': 'Selection unavailable',
    'Blender view operator is unavailable in this context': 'View unavailable',
    'AxisMeld view operator is unavailable in this context': 'View unavailable',
    'AxisMeld hotbox is unavailable in this context': 'Hotbox unavailable',
    'Requires selected editable Mesh Objects': 'Select editable Meshes',
    'Requires an active selected editable Mesh with faces': 'Select Mesh with faces',
    'Select eligible Mesh Objects first; this action does not commit pointer preselection': 'Select Mesh Objects',
}


def _apply_runtime_capabilities(context, menus, *, preselection=None, component_actions=False, direct_root=None):
    # Importing adapter imports bpy, so keep it out of module initialization and pure tests.
    from . import adapter

    # One construction only: aliases share selected-domain counts. Dispatch does
    # not receive this cache and always validates the current scene/selection.
    capability_cache = {'mesh_selection': [preselection['counts']]} if preselection else {}
    active_model_root = preselection['root'] if preselection else direct_root
    model_root_resolved = active_model_root is not None
    mixed_projection = projection_targets(context)
    pending = list(menus)
    while pending:
        node = pending.pop()
        identifier = node.get('id', '')
        if identifier == 'center.controls.transparency':
            # Keep the profile and IDs readable without offering an ineffective control.
            for item in (node, *node['children']):
                item.update(enabled=False, reason='Hotbox buttons are always opaque')
            continue
        if identifier == 'center.controls.restore_sets':
            node['enabled'] = _can_restore_rows()
            node['reason'] = '' if node['enabled'] else 'No previous menu rows'
            continue
        if identifier in {menubar_actions.ANIMATION_MENU, menubar_actions.PANEL_MENU}:
            node['children'] = menubar_actions.clip_rows(
                node['children'], hotbox=True, panel=identifier == menubar_actions.PANEL_MENU)
        if identifier == WORKSPACE_MENU and getattr(context, 'window', None):
            from bl_ui import space_axismeld_workspaces
            space_axismeld_workspaces.populate_hotbox(context, node)
        pending.extend(node['children'])
        # The Playblast menu read all filters in one pass under this exact source.
        if node.get('command') in viewport_actions.playblast_display.ROWS:
            continue
        if symmetry.decorate(context, node, capability_cache):
            continue
        if identifier == COMPONENT_MENU + '.object':
            active = getattr(context, 'active_object', None)
            if active is not None:
                label = ''.join(' ' if ord(character) < 32 else character for character in active.name)
                node['label'] = label[:MAX_TEXT - 3] + '...'
            else:
                # With no captured user name this is a fixed placeholder. The
                # native drawing boundary protects this row as scene data.
                from .translations import iface
                node['label'] = iface(node['label'])
        if (node['kind'] != 'command' or not node['enabled'] or
                node['command'] in WORKSPACE_COMMANDS):
            continue
        if identifier in UV_ROWS:
            # RMB resolves its hovered object natively after parsing this snapshot.
            meshes = getattr(context, 'objects_in_mode_unique_data', ()) if context.mode == 'EDIT_MESH' else ()
            ready = ((identifier in UV_MASKS and context.mode == 'OBJECT') or
                     (meshes and all(o.data.is_editable and o.data.uv_layers.active for o in meshes)))
            node.update(enabled=bool(ready), reason='' if ready else 'Requires editable meshes with active UV maps')
            continue
        if identifier in HISTORY_LINKS:
            command = HISTORY_LINKS[identifier]
            provider = target_provider(command)
            if provider and command == node['command']:
                node['enabled'], node['reason'] = provider.available(context, command, cache=capability_cache)
            else:
                node.update(enabled=False, reason='Native operation is unavailable')
            continue
        if identifier in COMPONENT_MENU_COMMANDS:
            command = node['command']
            if command in TARGET_SELECTION:
                # The native session resolves the object under the cursor after parsing the catalog.
                node['enabled'] = component_actions and context.mode == 'OBJECT'
                node['reason'] = '' if node['enabled'] else 'Requires Object Mode'
                continue
            if command in TARGET_COMMANDS:
                if component_actions and context.mode == 'EDIT_MESH':
                    from . import face_material_assign
                    if command in face_material_assign.COMMANDS:
                        node['enabled'], node['reason'] = face_material_assign.available(
                            context, command, cache=capability_cache)
                        continue
                if not component_actions or context.mode != 'OBJECT':
                    node.update(enabled=False, reason='Requires Object Mode')
                    continue
                provider = target_provider(command)
                if provider:
                    node['enabled'], node['reason'] = provider.available(
                        context, command, cache=capability_cache)
                else:
                    node.update(enabled=False, reason='Native operation is unavailable')
                continue
        if node['command'] in menubar_visibility.COMMANDS:
            command = node['command']
            node['enabled'], node['reason'] = menubar_visibility.available(context, command)
            node['indicator'], node['checked'] = menubar_visibility.state(context, command)
            continue
        if node['command'] in custom_axis.COMMANDS:
            command = node['command']
            allowed, reason = custom_axis.available(context, command)
            node.update(label=custom_axis.label(context, command), enabled=allowed,
                        reason=custom_axis.hint(context, command) if allowed else reason)
            state = custom_axis.state(context, command)
            if state is not None:
                node['indicator'], node['checked'] = state
            continue
        if node['command'] == ANGLE_OPTIONS:
            from . import pick_angle
            if ANGLE_OPTIONS not in capability_cache:
                capability_cache[ANGLE_OPTIONS] = pick_angle.available(context, ANGLE_OPTIONS)
            allowed, reason = capability_cache[ANGLE_OPTIONS]
            node.update(enabled=allowed, reason='Set the angle for this view without selecting faces.' if allowed else reason)
            continue
        if node['command'] in tool_actions.COMMANDS:
            command = node['command']
            if command == ANGLE_OPTIONS.removesuffix('.options'):
                angle = getattr(context.space_data, 'axismeld_pick_angle', -1.0)
                if angle >= 0:
                    from math import degrees
                    from .translations import iface
                    value = f'{degrees(angle):.3f}'.rstrip('0').rstrip('.')
                    node['label'] = f"{iface('Angle')} ({value}°)"
            if command == tool_actions.soft_selection.COLOR:
                if command not in capability_cache:
                    capability_cache[command] = tool_actions.soft_selection.color_row(context)
                enabled, hint, checked = capability_cache[command]
                node.update(enabled=enabled, reason=hint, indicator='checkbox', checked=checked)
                continue
            if command == tool_actions.transform_gestures.PRESERVE_UV:
                if command not in capability_cache:
                    capability_cache[command] = tool_actions.available(context, command)
                allowed, reason = capability_cache[command]
            else:
                allowed, reason = tool_actions.available(context, command)
            node['enabled'] = allowed
            node['reason'] = (node['reason'] or tool_actions.hint(command)) if allowed else reason
            state = tool_actions.state(context, command)
            if state is not None:
                node['indicator'], node['checked'] = state
            continue
        if identifier == 'm3.edit.repeat_native' and node['command'] == 'edit.repeat_native':
            from .menubar_native import repeat_caption
            node['label'] = repeat_caption(context) or node['label']
        if node['command'] == 'display.restore_material_color' and not context.selected_objects:
            from .translations import iface
            node['label'] = iface('Restore All Material Colors in This Viewport')
        if node['command'] == 'file.import_svg':
            from . import svg_creation
            node['label'] = svg_creation.label(context)
        if node['command'] in viewport_hud.COMMANDS:
            node['label'] = viewport_hud.COMMANDS[node['command']][1]
        if node['command'] == viewport_actions.LOCK_CAMERA:
            from .translations import iface
            node['label'] = iface('Lock Camera Transforms')
        if node['command'] == viewport_actions.DETACH_PANEL:
            from bl_ui.space_axismeld_layout import _t
            node['label'] = _t(context, 'Tear Off...', '脱离面板…')
        if node['command'] == 'panel.previous_arrangement':
            from .translations import iface
            count = sum(a.type == 'VIEW_3D' for a in context.screen.areas) if getattr(context, 'screen', None) else 0
            hint = 'Close Both Added Panes' if count == 3 else 'Close Added Pane'
            node['label'] = iface('Previous Arrangement') + ' (' + iface(hint) + ')'
        if node['command'] in viewport_actions.PANEL_EDITOR_LABELS:
            from .translations import iface
            target = viewport_actions.PANEL_EDITOR_LABELS[node['command']]
            node['label'] = iface(node['label']) + (' (' + iface(target) + ')' if target else '')
        elif node['command'] in {viewport_actions.REFERENCE_PANEL, viewport_actions.EDIT_LAYOUTS}:
            from .translations import iface
            node['label'] = iface('Linked Libraries' if node['command'] == viewport_actions.REFERENCE_PANEL
                                  else 'Manage Workspace Layouts...')
        scope = _polygon_scope(identifier, node['command'])
        if scope:
            from . import polygon_display
            enabled = (context.mode == 'OBJECT' and (scope != 'ALL' or not context.selected_objects) and
                       polygon_display.allowed(context, node['command'], scope, cache=capability_cache))
            reason = '' if enabled else polygon_display.unavailable_reason(
                context, node['command'], scope, cache=capability_cache)
        elif node['command'] in hotbox_generate.COMMANDS:
            enabled, reason = hotbox_generate.available(context, node['command'], cache=capability_cache)
        elif node['command'] in hotbox_uv.COMMANDS:
            enabled, reason = hotbox_uv.available(context, node['command'], cache=capability_cache)
        elif node['command'] in context_face_mapping.COMMANDS:
            enabled, reason = context_face_mapping.available(context, node['command'], cache=capability_cache)
        elif node['command'] in MODELING_SPECS:
            enabled, reason = adapter.modeling_adapter.available(
                context, node['command'], cache=capability_cache)
        elif (node['command'] in menubar_actions.HOTBOX_WINDOWS or
              node['command'] in menubar_actions.HOTBOX_CREATES):
            if (node['command'] in menubar_actions.WINDOW_EDITOR_ROWS and
                    node['command'].startswith('editor.') and node['command'] != 'editor.outliner'):
                from .translations import iface
                node['label'] = iface(node['label']) + ' (' + iface('New Window') + ')'
            enabled, reason = menubar_actions.available(context, node['command'], hotbox=True)
        elif node['command'] in window_preview.ROWS:
            enabled, reason = window_preview.available(context, node['command'])
        elif node['command'] in hotbox_files.ROWS and node['command'] not in hotbox_files.SELECTORS:
            enabled, reason = hotbox_files.available(context, node['command'])
        elif node['command'] in MEDIA_ROWS:
            enabled = getattr(context, 'window', None) is not None
            reason = '' if enabled else 'Source window is unavailable'
        elif node['command'] in edit_keys.ROWS:
            enabled, reason = edit_keys.available(context, node['command'])
        elif node['command'] in edit_by_type.COMMANDS:
            enabled, reason = edit_by_type.available(context, node['command'])
        elif node['command'] in hotbox_sets.COMMANDS:
            enabled, reason = hotbox_sets.available(context, node['command'])
        elif node['command'] in window_preferences.COMMANDS:
            enabled, reason = window_preferences.available(context, node['command'])
        elif node['command'] in pane_renderer.COMMANDS:
            if node['command'] == pane_renderer.MENU:
                node['label'] = pane_renderer.label(context)
            enabled, reason = pane_renderer.available(context, node['command'])
        elif node['command'] in viewport_actions.NAVIGATION_OPTIONS:
            enabled, reason = viewport_actions.available(context, node['command'].removesuffix('.options'))
        elif (node['command'] == viewport_actions.BOOKMARK_OPTIONS or
              node['command'] in viewport_actions.LISTS or node['command'] in viewport_actions.PANEL_ROWS or
              node['command'] in viewport_actions.POPOVERS or
              node['command'] in viewport_actions.NAVIGATION_ROWS or
              node['command'] in viewport_actions.IMAGE_ROWS or
              node['command'] == viewport_actions.CAMERA_ATTRIBUTES):
            enabled, reason = viewport_actions.available(context, node['command'])
        elif node['command'] == mask_menu.PIVOT:
            from . import mask_pivot
            from .translations import iface
            node['label'] = iface(mask_pivot.label(context))
            enabled, reason = adapter.available(context, node['command'])
        elif node['command'] == mask_menu.MISC:
            enabled, reason = adapter.available(context, node['command'])
            if enabled:
                from .translations import iface
                node['label'] = iface(mask_menu.MISC_IGNORE if adapter.misc_pick_enabled(context.space_data)
                                      else mask_menu.MISC_PICK)
        elif node['command'] in mask_menu.PICK_FIELDS:
            enabled, reason = adapter.available(context, node['command'])
            if enabled:
                from .translations import iface
                field, pick, ignore = mask_menu.PICK_FIELDS[node['command']]
                node['label'] = iface(ignore if getattr(context.space_data, field) else pick)
        elif node['command'] == TOOL_SETTINGS:
            enabled, reason = adapter.available(context, TOOL_SETTINGS, source_id=identifier)
        else:
            enabled, reason = adapter.available(context, node['command'], cache=capability_cache)
        if mixed_projection and identifier.startswith((OBJECT_MENU + '.', OBJECT_ROOT + '.')):
            if node['command'] not in PROJECTION_COMMANDS:
                enabled, reason = False, 'Use the projection commands for a curve and mesh selection'
        elif identifier.startswith(OBJECT_MENU + '.') and node['command'] not in OBJECT_ACTION_COMMANDS and node['command'] not in OBJECT_TOOLS:
            if not snapshot_targets(context, capability_cache):
                enabled, reason = False, 'Select eligible Mesh Objects first; this action does not commit pointer preselection'
        if identifier in MODEL_MENU_COMMANDS:
            if not model_root_resolved:
                active_model_root = modeling_root(context)
                model_root_resolved = True
            menu_root = MODEL_COMPANION_MAP.get(active_model_root)
            if not menu_root or not identifier.startswith(menu_root + '.'):
                enabled, reason = False, 'Requires the matching selected Mesh component domain'
        if (preselection and requires_explicit_selection(node['command']) and
                identifier.startswith(tuple(root + '.' for root in (*MODEL_ROOTS, *MODEL_COMPANION_ROOTS)))):
            enabled = False
            reason = ('Select visible faces first. Pointer preselection is not supported'
                      if node['command'] in context_face_mapping.COMMANDS
                      else 'Select components before opening an options dialog')
        blocked = viewport_actions.shading_block(context, node['command'])
        if blocked:
            enabled, reason = False, blocked
        node['enabled'] = bool(enabled)
        node['reason'] = (node['reason'] if identifier.startswith((OBJECT_MENU + '.', OBJECT_ROOT + '.',
                                                                  CREATE_MENU + '.', CREATE_ROOT + '.',
                                                                  COMPONENT_MENU + '.', 'maya.modeling.uv.',
                                                                  'maya.modeling.generate.',
                                                                  CONVERSION_MENU + '.', CONVERSION_ROOT + '.',
                                                                  HISTORY_ROOT + '.',
                                                                  *(root + '.' for root in (*MODEL_ROOTS, *MODEL_COMPANION_ROOTS))))
                          else '') if enabled else _CAPABILITY_REASONS.get(str(reason), str(reason))
        if node['command'] in MODELING_SPECS:
            if enabled and node['command'] in VERTEX_BAKE:
                node['reason'] = MODELING_SPECS[node['command']].difference
            state = (polygon_display.state(context, node['command'], scope, cache=capability_cache) if scope else
                     adapter.modeling_adapter.command_state(context, node['command']))
            if state is not None:
                node['indicator'], node['checked'] = state
                if identifier == COMPONENT_MENU + '.make_live' and state[1]:
                    node['label'] = 'Clear Live Surface'
                if node['command'] == 'display.modeling_toolkit':
                    node['label'] = 'Hide Modeling Toolkit' if state[1] else 'Show Modeling Toolkit'
        elif node['command'] in ORIENTATIONS:
            slot, orientation = ORIENTATIONS[node['command']]
            slots = context.scene.transform_orientation_slots
            effective = slots[slot] if slots[slot].use else slots[0]
            node['indicator'] = 'checkbox'
            surface_command = adapter.surface_axis.SCALE if slot == 3 else adapter.surface_axis.NORMAL
            overridden = (slot in {1, 3} and context.mode == 'EDIT_SURFACE' and
                          adapter.surface_axis.state(context, surface_command) == ('radio', True))
            node['checked'] = (not overridden and effective.type == orientation and
                               getattr(effective, 'custom_orientation', None) is None)
        elif identifier in _MARQUEE_IDS:
            active_tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
            node['indicator'] = 'checkbox'
            node['checked'] = active_tool is not None and active_tool.idname == 'builtin.select_box'
        if identifier in MAYA_ROW_IDS:
            # The reference supplies the affordance, never Maya's captured state.
            # Blender-only state embellishments do not belong on plain Maya rows.
            indicator = MAYA_ROW_INDICATORS.get(identifier)
            if node['command'] in viewport_actions.COMPOSITION_GUIDES or node['command'] == viewport_actions.FILM_GATE:
                indicator = 'checkbox'
            if not indicator:
                node.pop('indicator', None)
                node.pop('checked', None)
            else:
                state = None
                if node['command'] in MODELING_SPECS:
                    state = adapter.modeling_adapter.command_state(context, node['command'])
                elif node['command'] in viewport_actions.COMMANDS:
                    state = viewport_actions.command_state(context, node['command'])
                elif node['command'] in hotbox_generate.COMMANDS:
                    state = hotbox_generate.state(context, node['command'])
                elif node['command'] in viewport_hud.COMMANDS:
                    state = viewport_hud.command_state(context, node['command'])
                elif node['command'] in {'view.wireframe', 'view.shaded'}:
                    space = getattr(context, 'space_data', None)
                    shading = getattr(space, 'shading', None)
                    if shading is not None:
                        expected = 'WIREFRAME' if node['command'] == 'view.wireframe' else 'SOLID'
                        special = (expected == 'SOLID' and shading.type == 'SOLID' and
                                   any(viewport_actions.command_state(context, key)[1]
                                       for key in (viewport_actions.BOUNDS, viewport_actions.FLAT_MESH,
                                                   *viewport_actions.SELECTION_LABELS)))
                        state = (indicator, shading.type == expected and not special)
                node['indicator'] = indicator
                node['checked'] = bool(state[1]) if state is not None and not blocked else False
                if state is None and node['enabled']:
                    node['enabled'] = False
                    node['reason'] = 'Maya state adapter not implemented; current state is unavailable'
            if node['enabled']:
                if (node['command'] in viewport_actions.sequence_view.CUTS or
                        node['command'] in viewport_actions.FILM_FITS or
                        node['command'] in viewport_actions.FRAME_CHOICES or
                        node['command'] in viewport_actions.COMPOSITION_GUIDES):
                    node['reason'] = viewport_actions.COMMANDS[node['command']][2]
                else:
                    node['reason'] = MAYA_ADAPTATION_REASONS.get(identifier, '')
    if component_actions and not preselection:
        hotbox_materials.attach(context, menus, capability_cache)
    return menus


_DIRECT_MENUS = {**MODEL_COMPANION_MAP, OBJECT_ROOT: OBJECT_MENU, CREATE_ROOT: CREATE_MENU}


def _direct_snapshot(context, root, preselection):
    # Shift-RMB never displays Space rows, recent items, workspace lists or
    # personal zones. Resolve only the menu that native hit-testing can reach.
    if root in TOOL_COMPANION_ROOTS and root in TOOL_ROOTS.values():
        # A nested Select or Snap page owns a separate companion group.
        groups = tuple(group for page, group in TOOL_COMPANION_ROOTS.items()
                       if page == root or page.startswith(root + '.'))
        menus = direct_catalog(root, groups)
        _apply_runtime_capabilities(context, menus)
    elif root in (HISTORY_ROOT, CONVERSION_ROOT, *mask_menu.TOOLS.values()):
        menus = direct_catalog(root, CONVERSION_MENU if root == CONVERSION_ROOT else None)
        _apply_runtime_capabilities(context, menus)
    elif root in _DIRECT_MENUS:
        menus = direct_catalog(root, _DIRECT_MENUS[root])
        _apply_runtime_capabilities(context, menus, preselection=preselection, direct_root=root)
    elif root in (bezier_hotbox.ANCHOR, bezier_hotbox.HANDLE):
        menus = direct_catalog(None, None)
        bezier_hotbox.attach(context, menus, root)
    else:
        raise ValueError('Unknown direct modeling menu')
    settings = dict(_settings, center_rmb_popups=False,
                    rows=[row for row in _settings['rows'] if row not in hotbox_workflow.EXTRA_ROWS],
                    center_buttons=dict.fromkeys(marking_profile.BUTTONS))
    settings.pop('zone_buttons', None)
    # The document is already private. Serialize once through the normal, strict
    # validator. The public make_snapshot still makes a defensive copy.
    return serialize_snapshot({'schema_version': 1, 'generation': _next_generation(),
                               'settings': settings, 'menus': menus})


def snapshot(context, *, preselection=None, include_empty_rmb=False, include_workflows=True,
             component_actions=False, control_shape=None, control_target=None, bezier_root=None,
             personal_menu=None, direct_root=None, space_page=None):
    """Return a capability-resolved snapshot for a live Blender context."""
    if space_page is not None and (not include_workflows or include_empty_rmb or preselection or
                                   direct_root or personal_menu or component_actions):
        raise ValueError('Invalid Space page request')
    if direct_root is not None:
        if (include_workflows or include_empty_rmb or component_actions or control_shape is not None or
                control_target is not None or personal_menu is not None or bezier_root is not None or
                (preselection is not None and (direct_root not in MODEL_ROOTS or
                                               preselection.get('root') != direct_root))):
            raise ValueError('Invalid direct modeling menu request')
        return _direct_snapshot(context, direct_root, preselection)
    if personal_menu is not None and (
            personal_menu not in marking_profile.CUSTOM or include_workflows or
            preselection is not None or include_empty_rmb or component_actions or
            control_shape is not None or control_target is not None or bezier_root is not None):
        raise ValueError('Invalid personal marking menu request')
    # The native RMB pick may still switch between the hovered mesh, background
    # and control object. Keep those targets live, omit unreachable Space trees.
    if personal_menu is not None:
        # Personal branches are attached below from the current live profile.
        catalog = direct_catalog(None, None)
        settings = _settings
    elif component_actions and not include_workflows and preselection is None:
        catalog = direct_catalog(COMPONENT_ROOT, COMPONENT_MENU, include_empty_rmb=include_empty_rmb)
        # Preserve bindings whose targets are still present, including the two
        # parent directories. The source settings always remain untouched.
        available = set()
        pending = list(catalog)
        while pending:
            item = pending.pop()
            if item['kind'] == 'menu':
                available.add(item['id'])
            pending.extend(item['children'])
        settings = dict(_settings, center_buttons={button: key if key in available else None
                                                  for button, key in _settings['center_buttons'].items()})
    else:
        catalog = _catalog_with_recent(include_empty_rmb=include_empty_rmb)
        viewport_actions.insert_lists(context, catalog)
        hotbox_sets.insert(context, catalog)
        settings = _settings
    space_menu = include_workflows and not preselection and not include_empty_rmb
    if space_menu:
        from . import hotbox_cad
        view = getattr(getattr(context, 'preferences', None), 'view', None)
        chinese = getattr(view, 'use_translate_interface', False) and view.language.startswith('zh')
        settings = hotbox_cad.project(catalog, settings, chinese)
        # Keep the ordinary title rows, Views and zones. Non-standard center bindings
        # can target arbitrary descendants and therefore use the complete catalog.
        if (space_page is not None and not settings.get('center_rmb_popups') and
                all(key in (None, 'views') or key in marking_profile.MENU_LABELS
                    for key in settings['center_buttons'].values()) and
                all(key is None or key in marking_profile.MENU_LABELS
                    for key in settings.get('zone_buttons', {}).values())):
            for group in catalog:
                if group['id'] in ('common', 'pane', 'modeling', 'center'):
                    for title in group['children']:
                        if title['kind'] == 'menu' and title['id'] not in ('views', space_page):
                            title['children'] = []
                else:
                    group['children'] = []
        else:
            space_page = None
    menus = _apply_runtime_capabilities(context, catalog, preselection=preselection,
                                        component_actions=component_actions)
    if control_shape and component_actions and not include_workflows and not preselection:
        control_hotbox.attach(context, menus, control_shape, target=control_target)
    elif bezier_root and not include_workflows and not component_actions and not preselection:
        bezier_hotbox.attach(context, menus, bezier_root)
    mode_menu = None
    if space_menu:
        mode_menu = toolbox_tools.insert_mode_menu(context, menus)
        if space_page in (None, 'common.edit'):
            hotbox_edit.insert(context, menus)
        if not component_actions and control_shape is None and control_target is None and bezier_root is None:
            hotbox_tear.attach(context, menus)
        if space_page is None:
            _insert_personal_buttons(menus, settings, chinese)
        if (settings['style'] != 'center' or
                any(key in marking_profile.MENU_LABELS for key in settings['center_buttons'].values())):
            hotbox_zones.attach(context, menus, settings)
        else:
            settings = {key: item for key, item in settings.items() if key != 'zone_buttons'}
        menus = [*menus, *hotbox_workflow.groups(context, settings)]
        if hotbox_custom.ROW in settings['rows']:
            custom = hotbox_custom.root(context)
            if custom is not None:
                menus.append(custom)
    else:
        # Menu sessions for tools and context clicks never include Space-only radial trees.
        settings = dict(settings, center_rmb_popups=False,
                        rows=[row for row in settings['rows'] if row not in hotbox_workflow.EXTRA_ROWS],
                        center_buttons={button: None if key in marking_profile.MENU_LABELS else key
                                        for button, key in settings['center_buttons'].items()})
        settings.pop('zone_buttons', None)
        if personal_menu is not None:
            # A held key can open a ring with no Space binding. Only this snapshot changes.
            settings.setdefault('marking_menus', DEFAULT_SETTINGS['marking_menus'])
            settings['center_buttons'] = {button: personal_menu if button == 'LEFTMOUSE' else None
                                          for button in marking_profile.BUTTONS}
            hotbox_zones.attach(context, menus, settings, personal_only=True)
    # As in _direct_snapshot, this tree is private to one invocation. The
    # serializer reads settings synchronously and validates the entire document.
    document = {'schema_version': 1, 'generation': _next_generation(),
                'settings': settings, 'menus': list(menus)}
    try:
        return serialize_snapshot(document)
    except _SnapshotBudget:
        # Retain the complete original catalog even in files with many long material names.
        if mode_menu:
            # The first row searches every tool without exceeding the native budget.
            del mode_menu['children'][1:]
        elif not component_actions or not hotbox_materials.remove(menus):
            raise
        return serialize_snapshot(document)
