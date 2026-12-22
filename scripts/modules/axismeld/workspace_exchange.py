# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Portable data for one saved AxisMeld layout. Native validation is mandatory."""

from hashlib import sha256
import json
import os
from pathlib import Path, PureWindowsPath
import stat

from . import panel_icon_bar, shelf_config, workspace_config as config
from .workflows.workspaces import ALL_PRESETS, RETIRED_PRESETS


SUFFIX = '.axmworkspace'
_FORMAT = 'AxisMeld.Workspace'
_MAX_BYTES = config.MAX_LAYOUT_BYTES + 1024
_EDITORS = frozenset("""
    VIEW_3D OUTLINER PROPERTIES SPREADSHEET PREFERENCES UV IMAGE_EDITOR
    GeometryNodeTree TextureNodeTree GRAPH_EDITOR DRIVERS DOPESHEET_EDITOR TIMELINE
    NLA_EDITOR ShaderNodeTree CompositorNodeTree SEQUENCE_EDITOR CLIP_EDITOR
    FILE_BROWSER ASSETS PROJECT TEXT_EDITOR CONSOLE INFO
""".split())
_DOCK = {'Channel Box', 'Attribute Editor', 'Modeling Toolkit', 'Tool'}
_SIDEBARS = _DOCK | {'', 'Item', 'View', 'Action', 'Animation', 'Node', 'Image', 'Strip',
                     'Cache', 'Proxy', 'Scopes', 'Mask', 'Track', 'Solve', 'Stabilization',
                     'Options', 'Group', 'Text', 'Navigation', 'Attributes', 'Bookmarks',
                     'Filter', 'Footage', 'Shape Key', 'Variables', 'Sets', 'General', 'NURBS Proto',
                     'Normal Toolkit'}
# DNA_space_enums.h: BCONTEXT_TOOL and BCONTEXT_TOT. Higher bits stay local to Blender.
_PROPERTIES_TOOL = 1 << 14
_PROPERTIES_MASK = (1 << 21) - 1
_PROPERTIES_BOOL = {'navigation_right', 'properties_tool', 'common_page', 'common_visible'}
_COMMON_SPLITS = {'common_layer_split', 'common_modifier_split'}
_BOOL = {'show_sidebar', 'tools', 'channels', 'header', 'bottom', 'tool_header', 'detached'} | _PROPERTIES_BOOL
_SIZES = {'sidebar_width', 'attribute_width', 'tools_width', 'channels_width', 'preview_height'}
_Q = {'q0', 'q1', 'q2', 'q3'}
OUTLINER_FILTERS = {'use_filter_object', 'use_filter_children', 'use_filter_collection', 'use_filter_object_content'}


class Changed(config.WorkspaceError):
    pass


def _require(condition):
    if not condition:
        raise config.WorkspaceError('Invalid or unsupported workspace layout')


def _fields(record, required, optional=()):
    _require(type(record) is dict and required <= record.keys() <= required.union(optional))


def _int(value, low=0, high=32767):
    _require(type(value) is int and low <= value <= high)


def _screen(screen):
    _fields(screen, {'width', 'height', 'areas'}, {'toolbox'})
    _require(type(screen.get('toolbox', True)) is bool)
    for key in ('width', 'height'):
        _int(screen[key], 1)
    _require(type(screen['areas']) is list and 1 <= len(screen['areas']) <= 128)
    for area in screen['areas']:
        _fields(area, {'x', 'y', 'w', 'h', 'spaces'}, {'side', 'fold', 'extent', 'quad_x', 'quad_y', 'container'})
        _int(area.get('container', 0), 0, 2)
        for key in ('x', 'y', 'w', 'h', 'side', 'fold', 'extent'):
            _int(area.get(key, 0))
        for key in ('quad_x', 'quad_y'):
            value = area.get(key, 0)
            _require(type(value) in (float, int) and 0 <= value <= 1)
        _require(type(area['spaces']) is list and 1 <= len(area['spaces']) <= 256)
        for page in area['spaces']:
            _fields(page, {'type'}, _BOOL | _SIZES | OUTLINER_FILTERS | {
                'sidebar', 'rank', 'views', 'sequencer_view', 'channel_split', 'shape_keys',
                'properties_visible_tabs', 'reference_editor', 'image_paint', 'clip_mask', 'grease_pencil',
                'physics_page'} | _COMMON_SPLITS)
            _require(page['type'] in _EDITORS and page.get('sidebar', '') in _SIDEBARS)
            if OUTLINER_FILTERS.intersection(page):
                _require(page['type'] == 'OUTLINER' and all(type(page.get(k)) is bool for k in OUTLINER_FILTERS))
            if _PROPERTIES_BOOL.intersection(page) or 'properties_visible_tabs' in page:
                _require(page['type'] == 'PROPERTIES')
            if 'common_page' in page or _COMMON_SPLITS.intersection(page):
                _require(page['type'] == 'PROPERTIES' and 'navigation_right' in page)
                lower = page.get('common_layer_split', 2600)
                upper = page.get('common_modifier_split', 5300)
                _int(lower, 1, 9998)
                _int(upper, 2, 9999)
                _require(lower < upper)
            if 'properties_visible_tabs' in page:
                mask = page['properties_visible_tabs']
                _int(mask, 0, _PROPERTIES_MASK)
                if 'properties_tool' in page:
                    _require(page['properties_tool'] is bool(mask & _PROPERTIES_TOOL))
            for key in _BOOL.intersection(page):
                _require(type(page[key]) is bool)
            for key in _SIZES.intersection(page):
                _int(page[key])
            _int(page.get('rank', 0))
            if 'reference_editor' in page:
                _require(page['type'] == 'OUTLINER' and type(page['reference_editor']) is bool)
            for field, editor in (('image_paint', 'IMAGE_EDITOR'), ('clip_mask', 'CLIP_EDITOR'),
                                  ('grease_pencil', 'DOPESHEET_EDITOR'), ('physics_page', 'PROPERTIES')):
                if field in page:
                    _require(page['type'] == editor and type(page[field]) is bool)
            _require(not (page.get('shape_keys') and page.get('grease_pencil')))
            _require(not (page.get('common_page') and page.get('physics_page')))
            if 'shape_keys' in page:
                _require(page['type'] == 'DOPESHEET_EDITOR' and type(page['shape_keys']) is bool)
            if 'channel_split' in page:
                _require(page['type'] == 'VIEW_3D')
                _int(page['channel_split'], 1, 9999)
            if page.get('detached'):
                _require(page['type'] == 'VIEW_3D' and page.get('sidebar') in _DOCK)
            if 'sequencer_view' in page:
                _require(page['sequencer_view'] in {'SEQUENCER', 'PREVIEW', 'SEQUENCER_PREVIEW'})
            if 'views' not in page:
                continue
            _require(type(page['views']) is list and len(page['views']) in (1, 4))
            for view in page['views']:
                _fields(view, {'axis', 'roll', 'locks', 'ortho'}, _Q)
                _require(type(view['ortho']) is bool)
                for key in ('axis', 'roll', 'locks'):
                    _int(view[key])
                if _Q.intersection(view):
                    _require(_Q <= view.keys() and
                             all(type(view[k]) is float and -1.001 <= view[k] <= 1.001 for k in _Q) and
                             abs(sum(view[k] ** 2 for k in _Q) - 1) < 0.001)


def _validate(layout, *, packed, menus, shelves, status_keys, bar_mask):
    config._check_layout(layout)
    _fields(layout, {'main', 'windows', 'settings'}, {'builtin', 'menu', 'shelf'})
    _require(layout.get('builtin', '') in ('', *ALL_PRESETS))
    _require(layout.get('menu', 'MAYA') in ('MAYA', *menus))
    _require('shelf' not in layout or layout['shelf'] in shelves)
    settings = layout['settings']
    masks = {'axismeld_layout_locked': 1, 'axismeld_hidden_bars': bar_mask,
             'axismeld_status_collapsed': 0x7fffffff, 'axismeld_quick_mode': 3, **panel_icon_bar.MASKS}
    _fields(settings, set(), set(masks) | {'axismeld_status_hidden'})
    for key, mask in masks.items():
        value = settings.get(key, 0)
        _require(type(value) is int and value & ~mask == 0)
    hidden = settings.get('axismeld_status_hidden', '')
    _require(type(hidden) is str and set(hidden.split()) <= set(status_keys))
    windows = layout['windows']
    _require(type(windows) is list and len(windows) <= 16)
    _screen(layout['main'])
    for item in windows:
        _fields(item, {'x', 'y', 'width', 'height', 'screen'})
        for key in ('x', 'y'):
            _int(item[key], -32768)
        for key in ('width', 'height'):
            _int(item[key], 1)
        _screen(item['screen'])
    # Restore encodes each validated child as a JSON string inside the main screen.
    packed(layout['main'])
    children = [packed(item['screen']) for item in windows]
    config._check_layout(dict(layout['main'], children=children))


def _path(filepath):
    path = Path(filepath)
    _require(path.is_absolute() and not path.anchor.startswith(('\\\\', '//')) and
             '..' not in path.parts and path.suffix.lower() == SUFFIX)
    if os.name == 'nt':
        import ctypes
        reserved = getattr(os.path, 'isreserved', lambda part: PureWindowsPath(part).is_reserved())
        _require(ctypes.windll.kernel32.GetDriveTypeW(path.anchor) in {2, 3, 5, 6} and
                 all(':' not in part and not reserved(part) for part in path.parts[1:]))
    for parent in reversed(path.parents):
        _require(stat.S_ISDIR(shelf_config._plain_stat(parent).st_mode))
    return path


def _project_legacy(layout):
    # Keep the actual screen and its editor modes, even for discontinued presets.
    if isinstance(layout, dict):
        if layout.get('builtin') in RETIRED_PRESETS:
            layout.pop('builtin')
        if layout.get('shelf') == 'Sculpting':
            layout['shelf'] = 'Poly Modeling'
        settings = layout.get('settings')
        if isinstance(settings, dict):
            hidden = settings.get('axismeld_status_hidden')
            if isinstance(hidden, str) and 'pick_mask' in hidden.split():
                # Export shares the nested settings with the saved workspace.
                keys = ' '.join(key for key in hidden.split() if key != 'pick_mask')
                layout['settings'] = dict(settings, axismeld_status_hidden=keys)


def read(filepath, *, expected=None, **rules):
    path = _path(filepath)
    _require(stat.S_ISREG(shelf_config._plain_stat(path).st_mode))
    with path.open('rb') as stream:
        raw = stream.read(_MAX_BYTES + 1)
    _require(len(raw) <= _MAX_BYTES)
    digest = sha256(raw).hexdigest()
    if expected is not None and digest != expected:
        raise Changed('Workspace file changed')
    doc = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=config._unique_fields)
    _fields(doc, {'format', 'version', 'name', 'layout'})
    _require(doc['format'] == _FORMAT and type(doc['version']) is int and doc['version'] == 1)
    name = config.clean_name(doc['name'])
    _require(name == doc['name'] and not any(ch in name for ch in '/\\:'))
    _project_legacy(doc['layout'])
    _validate(doc['layout'], **rules)
    return name, doc['layout'], digest


def export(filepath, name, saved, **rules):
    path = _path(filepath)
    _require(config.clean_name(name) == name and not any(ch in name for ch in '/\\:'))
    layout = dict(saved)
    layout.pop('name', None)
    _project_legacy(layout)
    if layout.get('shelf') not in rules['shelves']:
        layout.pop('shelf', None)
    _validate(layout, **rules)
    data = config._encode(dict(format=_FORMAT, version=1, name=name, layout=layout)) + b'\n'
    _require(len(data) <= _MAX_BYTES)
    shelf_config._atomic_write(path, data, exclusive=True)
