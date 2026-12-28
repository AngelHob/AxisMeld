# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Preset loading; files and addon keymaps are read-only inputs."""
from pathlib import Path
import bpy
from bl_keymap_utils.io import keyconfig_init_from_data

from .commands import COMMANDS, PRESET_NAME
from .profiles import load_profiles, resolve_profiles
from .keymap import preset_keymaps, live_conflicts, validate_global_bindings

diagnostics = []
sources = {}


def profile_directory():
    # AxisMeld-only readers (including deferred save handlers) must never fall
    # through to the other profile when Blender's active CONFIG changes.
    directory = getattr(bpy.app, 'axismeld_config', None) or bpy.utils.user_resource('CONFIG')
    return Path(directory) / 'axismeld' if directory else None


def current_diagnostics(context, *, targets=None):
    """Keep file errors until reload, but use current shortcuts on each Preferences draw."""
    from .translations import iface
    messages = list(diagnostics)
    for shortcut, command, name, peer, addon, semantic in live_conflicts(context.window_manager.keyconfigs):
        label = iface(COMMANDS[command].label, 'Operator')
        target = iface(COMMANDS[peer].label, 'Operator') if semantic else peer
        source = (iface('Add-on') + ' · ' if addon else '') + iface(name)
        if targets is not None:
            targets[len(messages)] = repr((shortcut, command, name, peer, addon, semantic))
        messages.append(f'{shortcut} · {label} ↔ {source} / {target}')
    return messages


def load(*, session=None):
    global diagnostics, sources
    keyconfigs = bpy.context.window_manager.keyconfigs
    existing = keyconfigs.get(PRESET_NAME)
    # Preferences outlive their keyconfig, including on a fresh application startup.
    # Obtain the saved preference before deciding whether profile files are enabled.
    if existing is None:
        existing = keyconfigs.new(PRESET_NAME)
    use_overrides = existing.preferences.use_file_overrides
    directory = profile_directory()
    # Both files are shipped in the standard scripts tree and installed by upstream CMake.
    data_file = Path(__file__).resolve().parents[2] / 'presets/keyconfig/keymap_data/industry_compatible_data.py'
    industry = bpy.utils.execfile(str(data_file))
    base = industry.generate_keymaps(industry.Params(
        use_mouse_emulate_3_button=bpy.context.preferences.inputs.use_mouse_emulate_3_button))
    validate = lambda candidate: validate_global_bindings(base, candidate)
    resolved = (load_profiles(directory, session=session, validate=validate) if use_overrides and directory else
                resolve_profiles([('session', session)] if session is not None else [], validate=validate))
    validate_global_bindings(base, resolved.bindings)
    data = preset_keymaps(base, resolved.bindings)
    diagnostics = list(resolved.diagnostics)
    if bpy.context.preferences.inputs.use_mouse_emulate_3_button:
        diagnostics.append('Emulate 3 Button Mouse uses Alt+LMB; disable it for Maya tumble navigation')
    sources = resolved.sources
    for message in diagnostics:
        print('AxisMeld:', message)
    config = keyconfigs.new(PRESET_NAME)
    keyconfig_init_from_data(config, data)
    from . import hotbox_runtime
    hotbox_runtime.reload_settings(bpy.context)
    diagnostics.extend(hotbox_runtime.diagnostics)
    return config
