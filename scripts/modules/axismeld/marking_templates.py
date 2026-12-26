# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A single portable personal page. References always point to local slot numbers."""

from copy import deepcopy

from . import hotbox_profiles, marking_exchange, marking_profile

SUFFIX = '.axmtemplate'


def _validate(menu):
    # A standalone page has no destination yet. Resolve links only on placement.
    marking_profile.validate_menus({marking_profile.CUSTOM[0]: menu}, partial=True)


def read(path):
    document, revision = marking_exchange._read_document(path, SUFFIX)
    if (not isinstance(document, dict) or document.keys() != {'schema_version', 'menu'} or
            type(document['schema_version']) is not int or document['schema_version'] != 1):
        raise ValueError('Unsupported personal menu template')
    _validate(document['menu'])
    return document['menu'], revision


def write(path, settings, slot, *, name=''):
    if slot not in marking_profile.CUSTOM or not isinstance(name, str):
        raise ValueError('Invalid source page or name')
    destination = marking_exchange._path(path, exporting=True, suffix=SUFFIX)
    menu = deepcopy(marking_exchange._complete(settings)['marking_menus'][slot])
    if name:
        menu['label'] = name
    _validate(menu)
    return marking_exchange._write_document(destination, {'schema_version': 1, 'menu': menu})


def place(base, menu, slot):
    if slot not in marking_profile.CUSTOM:
        raise ValueError('Invalid destination page')
    _validate(menu)
    hotbox_profiles.validate_settings(base)
    result = deepcopy(base)
    result.setdefault('marking_menus', marking_profile.default_menus())[slot] = deepcopy(menu)
    hotbox_profiles.validate_settings(result)
    return result
