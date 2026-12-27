# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""On-demand occupancy for one proposed keyboard press. Never retain live RNA."""

from . import keymap
from .hotkey_keyboard import binding_command


def _scope(km, item, command, configs):
    modes = keymap._map_modes(km)
    if not modes:
        return modes
    if km.name in keymap.command_targets(command):
        pose_space = (item is not None and command == 'hotbox.open' and item.id == keymap._pose_space_owner(configs))
        return modes.intersection(keymap._command_modes(command, pose_space=pose_space))
    # These supplemental maps are added after the primary profile bindings.
    if ((command == keymap.MASK_TOGGLE and km.name in keymap.MASK_MAPS.values()) or
            (command == 'selection.invert' and km.name in keymap.BONE_MAPS) or
            (km.name in keymap.CONTROL_SELECTION and
             (command == 'selection.clear' or command in keymap.CONTROL_SELECTION[km.name]))):
        return modes
    return frozenset()


def matches_chord(item, key, mods):
    """Include inactive matches for diagnostics. Callers decide whether they occupy a key."""
    # A press can also eat the start of a release, click or key-modifier gesture.
    # WM checks a key_modifier only on the item that explicitly requests it.
    if item.type == 'NONE' or (item.type != key and item.key_modifier != key):
        return False
    if item.any:
        return True
    ctrl, shift, alt = mods
    return (item.ctrl in (-1, ctrl) and item.shift in (-1, shift) and item.alt in (-1, alt) and
            item.oskey != 1 and item.hyper != 1)


def _overlaps(item, key, mods):
    return item.active and matches_chord(item, key, mods)


def _running_maps(wm, modes):
    # RNA identifies modal operators per window, not per editor. Never infer a
    # 3D context for shared operators such as TRANSFORM_OT_translate.
    for window in wm.windows:
        if not window.screen or not any(area.type == 'VIEW_3D' for area in window.screen.areas):
            continue
        for op in window.modal_operators:
            name = getattr(op, 'bl_idname', '')
            if not (name.startswith('VIEW3D_OT_') or
                    ('Mesh' in modes and name.startswith('MESH_OT_')) or
                    ('Curve' in modes and name.startswith('CURVE_OT_')) or
                    ('Sculpt' in modes and name.startswith('SCULPT_OT_'))):
                continue
            modal = wm.keyconfigs.user.keymaps.find_modal(name)
            if modal is not None:
                yield modal.active(), name


def _describe(details, km, item, label):
    # WM's shortcut text omits wildcard modifiers and does not distinguish release.
    wildcards = tuple(name for name in ('Ctrl', 'Shift', 'Alt', 'OSKey', 'Hyper')
                      if getattr(item, name.lower()) == -1)
    identity = keymap.conflict_row(km, item)
    details[identity] = (km.name, label, item.to_string() or item.type, item.value,
                         item.key_modifier, wildcards, item.propvalue if km.is_modal else '')


def conflicts(context, km, item, command, key, modifiers, *, details=None):
    """Return distinct (map name, English command label or operator ID) in map order.

    Call after a chord change and again before writing. Unsupported sources must
    stay in the native editor. This function neither polls nor executes operators.
    Pass an empty dict for per-event descriptions alongside the compact result.
    """
    wm = context.window_manager
    configs = wm.keyconfigs
    if item is None:
        from . import hotkey_new
        valid = km.name in hotkey_new.targets(command)
    else:
        source = binding_command(km, item)
        valid = source is not None and source.id == command
    if not configs.user or getattr(configs.active, 'name', '') != keymap.PRESET_NAME or not valid:
        raise ValueError('Unsupported keymap source')
    scope = _scope(km, item, command, configs)
    if not scope:
        raise ValueError('Unsupported keymap scope')

    identity = keymap.conflict_row(km, item) if item is not None else None
    rows = {}
    for base in configs.user.keymaps:
        other = base.active()
        modes = keymap._map_modes(other)
        if scope.isdisjoint(modes):
            continue
        for peer in other.keymap_items:
            if not _overlaps(peer, key, modifiers) or keymap.conflict_row(other, peer) == identity:
                continue
            bound = binding_command(other, peer)
            if bound:
                # A manually copied binding outside its declared maps is still
                # a potential owner in its actual map. Do not assume it passes.
                narrower = _scope(other, peer, bound.id, configs)
                if narrower and scope.isdisjoint(narrower):
                    continue
            label = bound.label if bound else peer.idname
            rows[other.name, label] = None
            if details is not None:
                _describe(details, other, peer, label)
    for modal, operator in _running_maps(wm, scope):
        for peer in modal.keymap_items:
            if not _overlaps(peer, key, modifiers):
                continue
            rows[modal.name, operator] = None
            if details is None:
                break
            _describe(details, modal, peer, operator)
    return tuple(rows)
