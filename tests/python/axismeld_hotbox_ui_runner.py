# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run native hotbox acceptance in a disposable hidden GUI process."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument('--blender', required=True)
parser.add_argument('--artifacts', help='Optional directory for isolated factory-scene screenshots')
parser.add_argument('--suite', choices=('docking', 'maya-range', 'layout-lock', 'maya-timeline', 'maya-layout', 'maya-dock', 'unified-ui', 'tool-entry', 'tool-chain', 'unified-input', 'knife-return', 'tool-switch', 'tool-handoff', 'gesture-handoff', 'panel-display', 'property-navigation', 'attribute-channel', 'viewport-menu-keys', 'viewport-menu-switch', 'tool-sidebar', 'radial-dwell', 'radial-dwell-release', 'bilingual', 'compact-companion', 'hotbox-repost', 'modeling-disabled-reason', 'menu-shortcuts', 'menu-options-navigation', 'menu-options-access', 'hotbox-reasons', 'file-window', 'history-hotbox', 'workspace-menu-layout', 'context-entries', 'temporary-snap', 'menu-options-geometry', 'modeling-viewport', 'workspace-bar', 'menubar-alignment', 'menubar-actions', 'menubar-sets', 'menubar-layout', 'menubar', 'maya-hierarchy', 'full-menu-entry', 'full-menu-lifecycle', 'fully-expanded', 'maya-content', 'maya-content-state', 'maya-companion', 'icons', 'object-menu', 'object-modeling', 'context-modeling', 'modeling', 'create', 'components', 'pick-timers', 'tools', 'tools-modifiers', 'hotbox', 'menus', 'native-style', 'mappings', 'release', 'release-cross-window', 'profiles', 'selection', 'appearance'), default='hotbox')
args = parser.parse_args()
binary = Path(args.blender).resolve()
with binary.open("rb") as stream:
    digest = hashlib.file_digest(stream, "sha256").hexdigest().upper()
print("AXISMELD_TEST_BINARY", str(binary), "SHA256", digest, "SUITE", args.suite, flush=True)
suite_script, pass_marker = {
    'knife-return': ('axismeld_knife_return_events.py', b'AXISMELD_KNIFE_RETURN_PASS'),
    'tool-switch': ('axismeld_tool_switch_events.py', b'AXISMELD_TOOL_SWITCH_PASS'),
    'docking': ('axismeld_docking_events.py', b'AXISMELD_DOCKING_PASS'),
    'layout-lock': ('axismeld_layout_lock_events.py', b'AXISMELD_LAYOUT_LOCK_PASS'),
    'maya-range': ('axismeld_maya_range_events.py', b'AXISMELD_RANGE_PASS'),
    'maya-timeline': ('axismeld_maya_timeline_events.py', b'AXISMELD_TIMELINE_PASS'),
    'maya-layout': ('axismeld_maya_layout_events.py', b'AXISMELD_LAYOUT_PASS'),
    'maya-dock': ('axismeld_maya_dock_events.py', b'AXISMELD_DOCK_PASS'),
    'unified-ui': ('axismeld_unified_ui_events.py', b'AXISMELD_UNIFIED_UI_PASS'),
    'tool-entry': ('axismeld_tool_entry_events.py', b'AXISMELD_TOOL_ENTRY_PASS'),
    'tool-chain': ('axismeld_knife_return_events.py', b'AXISMELD_TOOL_CHAIN_PASS'),
    'unified-input': ('axismeld_unified_input_events.py', b'AXISMELD_UNIFIED_INPUT_PASS'),
    'tool-handoff': ('axismeld_tool_handoff_events.py', b'AXISMELD_TOOL_HANDOFF_PASS'),
    'gesture-handoff': ('axismeld_gesture_handoff_events.py', b'AXISMELD_GESTURE_HANDOFF_PASS'),
    'panel-display': ('axismeld_panel_display_events.py', b'AXISMELD_PANEL_DISPLAY_EVENTS_PASS'),
    'property-navigation': ('axismeld_property_navigation_gui.py', b'AXISMELD_PROPERTY_NAVIGATION_GUI_PASS'),
    'attribute-channel': ('axismeld_attribute_channel_events.py', b'AXISMELD_ATTRIBUTE_CHANNEL_EVENTS_PASS'),
    'tool-sidebar': ('axismeld_tool_sidebar_events.py', b'AXISMELD_TOOL_SIDEBAR_EVENTS_PASS'),
    'bilingual': ('axismeld_bilingual_events.py', b'AXISMELD_BILINGUAL_EVENTS_PASS'),
    'compact-companion': ('axismeld_compact_companion_events.py', b'AXISMELD_COMPACT_COMPANION_EVENTS_PASS'),
    'radial-dwell': ('axismeld_radial_dwell_events.py', b'AXISMELD_RADIAL_DWELL_EVENTS_PASS'),
    'radial-dwell-release': ('axismeld_radial_dwell_events.py', b'AXISMELD_RADIAL_DWELL_RELEASE_PASS'),
    'hotbox-repost': ('axismeld_hotbox_repost_events.py', b'AXISMELD_HOTBOX_REPOST_EVENTS_PASS'),
    'modeling-disabled-reason': ('axismeld_modeling_disabled_reason_events.py', b'AXISMELD_MODELING_DISABLED_REASON_PASS'),
    'menu-shortcuts': ('axismeld_menu_shortcut_events.py', b'AXISMELD_MENU_SHORTCUT_EVENTS_PASS'),
    'menu-options-navigation': ('axismeld_menu_options_navigation_events.py', b'AXISMELD_MENU_OPTIONS_NAVIGATION_PASS'),
    'menu-options-access': ('axismeld_menu_options_access_events.py', b'AXISMELD_MENU_OPTIONS_ACCESS_PASS'),
    'hotbox-reasons': ('axismeld_hotbox_reason_events.py', b'AXISMELD_HOTBOX_REASON_EVENTS_PASS'),
    'file-window': ('axismeld_file_window_events.py', b'AXISMELD_FILE_WINDOW_EVENTS_PASS'),
    'history-hotbox': ('axismeld_history_hotbox_events.py', b'AXISMELD_HISTORY_HOTBOX_EVENTS_PASS'),
    'viewport-menu-keys': ('axismeld_modeling_viewport_events.py', b'AXISMELD_VIEWPORT_MENU_KEYS_PASS'),
    'viewport-menu-switch': ('axismeld_modeling_viewport_events.py', b'AXISMELD_VIEWPORT_MENU_SWITCH_PASS'),
    'workspace-menu-layout': ('axismeld_modeling_viewport_events.py', b'AXISMELD_WORKSPACE_MENU_LAYOUT_PASS'),
    'context-entries': ('axismeld_context_entries_events.py', b'AXISMELD_CONTEXT_ENTRIES_EVENTS_PASS'),
    'temporary-snap': ('axismeld_temporary_snap_events.py', b'AXISMELD_TEMPORARY_SNAP_EVENTS_PASS'),
    'menu-options-geometry': ('axismeld_menu_options_geometry_events.py', b'AXISMELD_MENU_OPTIONS_GEOMETRY_PASS'),
    'modeling-viewport': ('axismeld_modeling_viewport_events.py', b'AXISMELD_MODELING_VIEWPORT_PASS'),
    # Historical two-row candidate only; superseded by modeling-viewport.
    'workspace-bar': ('axismeld_workspace_bar_events.py', b'AXISMELD_WORKSPACE_BAR_PASS'),
    'menubar-alignment': ('axismeld_menubar_alignment_events.py', b'AXISMELD_MENUBAR_ALIGNMENT_PASS'),
    # Historical application-bar suites; current workspace menus use modeling-viewport.
    'menubar-actions': ('axismeld_menubar_events.py', b'AXISMELD_MENUBAR_ACTIONS_PASS'),
    'menubar-sets': ('axismeld_menubar_events.py', b'AXISMELD_MENUBAR_SETS_PASS'),
    'menubar-layout': ('axismeld_menubar_events.py', b'AXISMELD_MENUBAR_LAYOUT_PASS'),
    'menubar': ('axismeld_menubar_events.py', b'AXISMELD_MENUBAR_EVENTS_PASS'),
    'maya-hierarchy': ('axismeld_maya_hierarchy_events.py', b'AXISMELD_MAYA_HIERARCHY_EVENTS_PASS'),
    'full-menu-entry': ('axismeld_full_menu_entry_events.py', b'AXISMELD_FULL_MENU_ENTRY_PASS'),
    'full-menu-lifecycle': ('axismeld_full_menu_lifecycle_events.py', b'AXISMELD_FULL_MENU_LIFECYCLE_PASS'),
    'fully-expanded': ('axismeld_fully_expanded_events.py', b'AXISMELD_FULLY_EXPANDED_UI_EVENTS_PASS'),
    'maya-content-state': ('axismeld_maya_content_ui_events.py', b'AXISMELD_MAYA_CONTENT_STATE_EVENTS_PASS'),
    'maya-content': ('axismeld_maya_content_ui_events.py', b'AXISMELD_MAYA_CONTENT_UI_EVENTS_PASS'),
    'maya-companion': ('axismeld_maya_companion_events.py', b'AXISMELD_MAYA_COMPANION_UI_TEST_PASS'),
    'icons': ('axismeld_hotbox_icons_events.py', b'AXISMELD_HOTBOX_ICONS_EVENTS_PASS'),
    'object-menu': ('axismeld_object_menu_events.py', b'AXISMELD_OBJECT_MENU_EVENTS_PASS'),
    'object-modeling': ('axismeld_object_modeling_events.py', b'AXISMELD_OBJECT_MODELING_EVENTS_PASS'),
    'context-modeling': ('axismeld_context_modeling_events.py', b'AXISMELD_CONTEXT_MODELING_EVENTS_PASS'),
    'modeling': ('axismeld_modeling_events.py', b'AXISMELD_MODELING_EVENTS_PASS'),
    'create': ('axismeld_create_hotbox_events.py', b'AXISMELD_CREATE_HOTBOX_EVENTS_PASS'),
    'pick-timers': ('axismeld_picking_timer_events.py', b'AXISMELD_PICK_TIMERS_PASS'),
    'components': ('axismeld_component_hotbox_events.py', b'AXISMELD_COMPONENT_HOTBOX_EVENTS_PASS'),
    'tools': ('axismeld_tool_hotbox_events.py', b'AXISMELD_TOOL_HOTBOX_EVENTS_PASS'),
    'tools-modifiers': ('axismeld_tool_modifier_events.py', b'AXISMELD_TOOL_MODIFIER_EVENTS_PASS'),
    'hotbox': ('axismeld_hotbox_events.py', b'AXISMELD_HOTBOX_EVENTS_PASS'),
    'menus': ('axismeld_hotbox_menu_events.py', b'AXISMELD_HOTBOX_MENU_EVENTS_PASS'),
    'native-style': ('axismeld_hotbox_native_style_events.py', b'AXISMELD_HOTBOX_NATIVE_STYLE_PASS'),
    'mappings': ('axismeld_hotbox_native_style_events.py', b'AXISMELD_HOTBOX_MAPPING_LISTS_PASS'),
    'release': ('axismeld_hotbox_release_events.py', b'AXISMELD_HOTBOX_RELEASE_EVENTS_PASS'),
    'release-cross-window': ('axismeld_hotbox_release_events.py', b'AXISMELD_HOTBOX_CROSS_WINDOW_PASS'),
    'profiles': ('axismeld_hotbox_profiles_blender.py', b'AXISMELD_HOTBOX_PROFILES_PASS'),
    'selection': ('axismeld_selection_events.py', b'AXISMELD_SELECTION_EVENTS_PASS'),
    'appearance': ('axismeld_hotbox_appearance_events.py', b'AXISMELD_HOTBOX_APPEARANCE_PASS'),
}[args.suite]
startup = None
if sys.platform == 'win32':
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
with tempfile.TemporaryDirectory(prefix='axismeld-hotbox-') as directory:
    from axismeld_test_environment import isolated_environment, gpu_backend_args
    env = isolated_environment(directory)
    env['AXISMELD_TEST_SUITE'] = args.suite
    if args.artifacts:
        artifacts = Path(args.artifacts).resolve()
        artifacts.mkdir(parents=True, exist_ok=True)
        env['AXISMELD_TEST_ARTIFACTS'] = str(artifacts)
    blender_args = [args.blender, '--factory-startup', *gpu_backend_args(env)]
    if '--gpu-backend' in blender_args:
        print('AXISMELD_TEST_GPU_BACKEND', blender_args[-1], flush=True)
    if args.suite in {'docking', 'maya-range', 'layout-lock', 'maya-timeline', 'maya-layout', 'maya-dock', 'bilingual', 'compact-companion', 'workspace-bar', 'hotbox-reasons'} and os.environ.get('AXISMELD_TEST_WINDOW_SIZE'):
        width, height = map(int, os.environ['AXISMELD_TEST_WINDOW_SIZE'].split('x'))
        blender_args += ['--window-border', '--window-geometry', '100', '100', str(width), str(height)]
    if args.suite == 'profiles':
        blender_args.append('--background')
    else:
        blender_args.append('--enable-event-simulate')
    result = subprocess.run(
        [*blender_args, '--python-exit-code', '1',
         '--python', str(Path(__file__).with_name(suite_script))],
        env=env, startupinfo=startup, capture_output=True, timeout=900 if args.suite == 'bilingual' else 240)
    sys.stdout.buffer.write(result.stdout)
    sys.stderr.buffer.write(result.stderr)
    if result.returncode or pass_marker not in result.stdout:
        raise SystemExit(result.returncode or 1)
    if b"empty keymap 'AxisMeld Hotbox'" in result.stdout + result.stderr:
        raise SystemExit('Empty optional hotbox keymap must not warn on normal input')
    if b'Traceback (most recent call last):' in result.stdout + result.stderr:
        raise SystemExit('Python traceback reported during hotbox or Keymap preferences draw')
