# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Validate and resolve non-executable, delta-only profile layers without bpy."""
from dataclasses import dataclass
import json
from pathlib import Path

from . import interaction_keys
from .context_hotbox import COMPONENT_HOTBOX
from .context_conversion_hotbox import CONVERSION_HOTBOX
from .tool_hotbox import CURRENT_TOOL_HOTBOX
from .creation_hotbox import CREATE_HOTBOX
from .context_modeling_hotbox import MODEL_HOTBOX
from .commands import COMMANDS, VIEW_STEP_KEYS, baseline_bindings, binding_events
from .modeling_mesh import SMOOTH_KEYS

MODIFIERS = ('ctrl', 'shift', 'alt', 'oskey')
KEY_TYPES = frozenset((*'ABCDEFGHIJKLMNOPQRSTUVWXYZ', *(f'F{i}' for i in range(1, 25)),
                       'ZERO', 'ONE', 'TWO', 'THREE', 'FOUR', 'FIVE', 'SIX', 'SEVEN', 'EIGHT', 'NINE',
                       'SPACE', 'TAB', 'RET', 'BACK_SPACE', 'DEL', 'INSERT', 'HOME', 'END',
                       'PAGE_UP', 'PAGE_DOWN', 'LEFT_ARROW', 'RIGHT_ARROW', 'UP_ARROW', 'DOWN_ARROW',
                       'LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE', 'COMMA', 'PERIOD', 'SLASH', 'BACK_SLASH',
                       'SEMI_COLON', 'QUOTE', 'LEFT_BRACKET', 'RIGHT_BRACKET', 'MINUS', 'EQUAL'))


@dataclass
class ResolvedProfile:
    bindings: dict
    sources: dict
    diagnostics: list


def normalize_event(event, *, keyboard_only=False, proxy=False):
    if not isinstance(event, dict) or set(event) - {'type', 'value', *MODIFIERS}:
        raise ValueError('event must contain only type, value and boolean modifiers')
    grave = (proxy and event.get('type') == 'ACCENT_GRAVE' and
             (event.get('ctrl') or event.get('shift')) and not event.get('alt') and not event.get('oskey'))
    if not isinstance(event.get('type'), str) or (event['type'] not in KEY_TYPES and not grave):
        raise ValueError('unsupported event type')
    if keyboard_only and event['type'].endswith('MOUSE'):
        raise ValueError('hotbox.open requires a keyboard event')
    if event.get('value', 'PRESS') != 'PRESS':
        raise ValueError('this profile version supports PRESS only')
    if any(type(event.get(key, False)) is not bool for key in MODIFIERS):
        raise ValueError('modifiers must be boolean')
    return {'type': event['type'], 'value': 'PRESS', **{key: event.get(key, False) for key in MODIFIERS}}


def event_signature(event):
    return (event['type'], *(event.get(key, False) for key in MODIFIERS))


# Existing profiles may already own newly introduced panel keys. Only the
# implicit defaults yield. Two explicitly assigned shortcuts must still fail.
_PANEL_DEFAULTS = frozenset({*interaction_keys.KEYS, *interaction_keys.PROXY_KEYS, *VIEW_STEP_KEYS,
                            *SMOOTH_KEYS, 'display.viewport_curve', 'display.viewport_mesh',
                            'display.viewport_image_planes',
                            'display.wire_overlay', 'view.persportho', 'selection.soft', 'transform.edit_pivot',
                            interaction_keys.TOGGLE_PIVOT})


def _apply(bindings, document, implicit, follow_frame):
    if not isinstance(document, dict) or set(document) != {'schema_version', 'bindings'}:
        raise ValueError('expected schema_version and bindings')
    if type(document['schema_version']) is not int or document['schema_version'] != 1:
        raise ValueError('unsupported schema_version; expected 1')
    changes = document['bindings']
    if not isinstance(changes, dict) or changes.keys() - COMMANDS.keys():
        raise ValueError('unknown command or invalid bindings object')
    candidate = {key: (dict(value) if value else None) for key, value in bindings.items()}
    for command, event in changes.items():
        candidate[command] = (normalize_event(event, keyboard_only=command == 'hotbox.open',
                                              proxy=command in interaction_keys.PROXY_KEYS)
                              if event is not None else None)
        if command in interaction_keys.KEYS and candidate[command] and candidate[command]['type'].endswith('MOUSE'):
            raise ValueError('This command requires a keyboard event')
        if (command in {'selection.soft', 'transform.edit_pivot', interaction_keys.TOGGLE_PIVOT} and
                candidate[command] and candidate[command]['type'].endswith('MOUSE')):
            raise ValueError('The held gesture requires a keyboard shortcut')
        if command == COMPONENT_HOTBOX and candidate[command] and any(
                candidate[command][key] for key in MODIFIERS):
            raise ValueError('Component hotbox requires an unmodified PRESS event')
        if command in {CREATE_HOTBOX, MODEL_HOTBOX, CONVERSION_HOTBOX, CURRENT_TOOL_HOTBOX} and candidate[command] and any(
                candidate[command][key] for key in ('alt', 'oskey')):
            raise ValueError('Context hotbox cannot capture Alt or OSKey navigation')
    # Ctrl+Shift+F formerly followed Shift+F as an alias. A pre-existing remap or
    # disable keeps releasing that chord until the user binds the new action itself.
    if follow_frame and 'display.frame_selected_all' in changes and 'display.frame_children_all' not in changes:
        defaults = baseline_bindings()
        original = candidate['display.frame_selected_all'] == defaults['display.frame_selected_all']
        candidate['display.frame_children_all'] = defaults['display.frame_children_all'] if original else None
    optional = implicit.keys() - changes.keys()
    if optional:
        occupied = {event_signature(event) for key, event in binding_events(candidate)
                    if key not in optional and event is not None}
        for key in optional:
            default = implicit[key]
            candidate[key] = None if event_signature(default) in occupied else default.copy()
    seen = {}
    for command, event in binding_events(candidate):
        if event is None:
            continue
        signature = event_signature(event)
        # Only this exact pair has mutually exclusive runtime context predicates.
        # Compare every previous owner; a third binding must never inherit the exemption.
        for owner in seen.get(signature, ()):
            if frozenset({owner, command}) != frozenset({CREATE_HOTBOX, MODEL_HOTBOX}):
                raise ValueError(f'input conflict: {owner} and {command}')
        seen.setdefault(signature, []).append(command)
    return candidate


def resolve_profiles(layers=(), *, validate=None):
    defaults = baseline_bindings()
    result = ResolvedProfile(defaults, {key: 'maya2026-default' for key in defaults}, [])
    # Optional bone actions can be assigned by a user but ship without a shortcut.
    implicit = {key: defaults[key] for key in _PANEL_DEFAULTS.intersection(defaults)}
    for name, document in layers:
        try:
            candidate = _apply(result.bindings, document, implicit,
                               result.sources.get('display.frame_children_all') == 'maya2026-default')
            if validate is not None:
                validate(candidate)
        except (ValueError, TypeError) as error:
            result.diagnostics.append(f'{name}: {error}; using the previous valid layer')
            continue
        result.bindings = candidate
        for key in document['bindings']:
            implicit.pop(key, None)
        result.sources.update({key: name for key in document['bindings']})
    return result


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate JSON key: {key}')
        result[key] = value
    return result


def load_profiles(config_dir, session=None, *, validate=None):
    layers, diagnostics = [], []
    for name in ('studio', 'user'):
        path = Path(config_dir) / f'{name}.json'
        try:
            with path.open('rb') as stream:
                data = stream.read(65537)
            if len(data) > 65536:
                raise ValueError('profile exceeds 64 KiB')
            layers.append((name, json.loads(data.decode('utf-8-sig'), object_pairs_hook=_unique_object)))
        except FileNotFoundError:
            pass
        except (OSError, ValueError, RecursionError) as error:
            diagnostics.append(f'{name}: {error}; file left unchanged')
    if session is not None:
        layers.append(('session', session))
    result = resolve_profiles(layers, validate=validate)
    result.diagnostics[:0] = diagnostics
    return result
