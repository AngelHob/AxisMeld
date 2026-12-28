# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Ordered shelves. Presentation belongs to one slot and never changes its action."""
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import stat
import tempfile
import unicodedata

from _bpy_internal.filesystem.locking import mutex_lock_and_open

from . import shelf_plugins


MAX_TABS = 32
MAX_ITEMS = 160
MAX_NAME = 64
MAX_BYTES = 1024 * 1024
PAGE_SUFFIX = '.axmshelf'
MAX_LABEL = 48
MAX_TIP = 160
MAX_POPUP = 4
ICONS = (
    'MESH_CUBE', 'MESH_UVSPHERE', 'CURVE_DATA', 'MODIFIER', 'OBJECT_DATA', 'BONE_DATA',
    'BRUSH_DATA', 'MATERIAL', 'LIGHT', 'CAMERA_DATA', 'RENDER_STILL', 'NODE_MATERIAL',
    'ACTION', 'TIME', 'SNAP_ON', 'TOOL_SETTINGS', 'OUTLINER', 'FILE_FOLDER',
    'GREASEPENCIL', 'CHECKMARK', 'ERROR', 'SOLO_ON',
)


# Historical profile keys only. Never put these back into the execution registry.
def _retired_sculpt_keys():
    # Only the 22 previously registered menu bodies and their option cells.
    # The polygon Knife, deformers and surface tools have separate IDs.
    for stem in ('sculpt', 'smooth', 'relax', 'grab', 'pinch', 'flatten', 'foamy', 'spray',
                 'repeat', 'imprint', 'wax', 'scrape', 'fill', 'knife', 'smear', 'bulge',
                 'amplify', 'freeze', 'smooth_target', 'clone_target', 'mask_target', 'erase_target'):
        owner = 'maya.modeling.mesh_tools.sculpting_tools.' + stem + '_tool'
        command = 'detail_filter' if stem == 'amplify' else stem
        yield '#' + owner
        yield f'#axismeld.option:{owner}:command:sculpt.{command}.options'


RETIRED_KEYS = frozenset({
    *_retired_sculpt_keys(),
    '#maya.modeling.generate.character_generator',
    '#maya.modeling.generate.recap',
    '#maya.menubar.flow.open_web_monitor',
    '#maya.menubar.flow.flow_wedging.create_new_job',
    '#maya.menubar.flow.flow_wedging.open_job_monitor',
})


def action(item):
    return item['key'] if isinstance(item, dict) else item


def appearance(key, label='', tip='', icon='', badge=''):
    """Build a canonical item. Always replace whole records, including after a page copy."""
    if not isinstance(key, str) or not key or key == '|':
        raise ValueError('Invalid button')
    for text, limit in ((label, MAX_LABEL), (tip, MAX_TIP)):
        if (not isinstance(text, str) or len(text) > limit or text.strip() != text or
                any(unicodedata.category(c) in {'Cc', 'Cf', 'Cs', 'Zl', 'Zp'} for c in text)):
            raise ValueError('Invalid button text')
    if not isinstance(icon, str) or (icon and icon not in ICONS):
        raise ValueError('Invalid shelf icon')
    if not isinstance(badge, str) or (badge and (not icon or not (
            (len(badge) <= 2 and badge.isascii() and badge.isalnum()) or
            (len(badge) == 1 and '\u4e00' <= badge <= '\u9fff')))):
        raise ValueError('Invalid shelf badge')
    if not (label or tip or icon):
        return key
    return {
        'key': key,
        'label': label,
        'tip': tip,
        'icon': icon,
        'badge': badge,
    }


def popup(item):
    return tuple(item.get('popup', ())) if isinstance(item, dict) else ()


def double_click(item):
    return item.get('double_click', '') if isinstance(item, dict) else ''


def with_popup(item, commands, allowed):
    return _button(item, commands, double_click(item), allowed)


def with_double_click(item, command, allowed):
    return _button(item, popup(item), command, allowed)


def _button(item, commands, command, allowed):
    """Replace the entire slot. Do not mutate a copied page or its undo snapshot."""
    key = action(item)
    if key == '|' or key not in allowed:
        raise ValueError('Invalid button')
    choices = getattr(allowed, 'popup_choices', None)
    if commands and (not choices or len(commands) > MAX_POPUP or
                     any(type(cmd) is not str or cmd not in choices(key) for cmd in commands) or
                     len(set(commands)) != len(commands)):
        raise ValueError('Invalid popup commands')
    if type(command) is not str:
        raise ValueError('Invalid double-click command')
    if command:
        choices = getattr(allowed, 'double_choices', None)
        permitted = choices(key) if callable(choices) else ()
        if not permitted or isinstance(permitted, str) or command not in permitted:
            raise ValueError('Invalid double-click command')
    style = item if isinstance(item, dict) else {}
    base = appearance(key, *(style.get(k, '') for k in ('label', 'tip', 'icon', 'badge')))
    if not commands and not command:
        return base
    if isinstance(base, str):
        base = dict(key=key, label='', tip='', icon='', badge='')
    if commands:
        base['popup'] = list(commands)
    if command:
        base['double_click'] = command
    return base


def _version(shelves):
    if any(action(item).startswith(shelf_plugins.PREFIX) for items in shelves.values() for item in items):
        return 5
    if any(double_click(item) for items in shelves.values() for item in items):
        return 4
    if any(popup(item) for items in shelves.values() for item in items):
        return 3
    return 2 if any(isinstance(item, dict) for items in shelves.values() for item in items) else 1


def _item(item, allowed, version):
    key = item.get('key') if isinstance(item, dict) else item
    if isinstance(key, str) and key.startswith(shelf_plugins.PREFIX):
        if version != 5 or not shelf_plugins.identity(key):
            raise ValueError('Invalid sidebar destination')
    if isinstance(item, str) and item in allowed:
        return item
    if version in (2, 3, 4, 5) and isinstance(item, dict):
        fields = {'key', 'label', 'tip', 'icon', 'badge'}
        if version >= 3 and type(item.get('popup')) is list and item['popup']:
            fields.add('popup')
        if version >= 4 and type(item.get('double_click')) is str and item['double_click']:
            fields.add('double_click')
        if item.keys() == fields and isinstance(item['key'], str) and item['key'] in allowed:
            value = with_popup(item, item.get('popup', ()), allowed)
            if value == item:
                return value
    raise ValueError('Unregistered shelf action')


class ShelfChangedError(ValueError):
    """The on-disk profile no longer matches the shelf that was edited."""


class ShelfBusyError(OSError):
    """Another writer owns the lock or it cannot be created."""


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate shelf field')
        result[key] = value
    return result


def _validate(shelves, defaults, allowed, *, version=5):
    if not isinstance(shelves, dict) or not 1 <= len(shelves) <= MAX_TABS:
        raise ValueError('Expected 1 to 32 shelf tabs')
    if not defaults.keys() <= shelves.keys():
        raise ValueError('Missing built-in shelf')
    names = set()
    result = {}
    for tab, items in shelves.items():
        if (not isinstance(tab, str) or not 1 <= len(tab) <= MAX_NAME or tab.strip() != tab or
                any(unicodedata.category(char) in {'Cc', 'Cf', 'Cs', 'Zl', 'Zp'} for char in tab)):
            raise ValueError('Invalid shelf name')
        identity = _identity(tab)
        if identity in names:
            raise ValueError('Duplicate shelf name')
        names.add(identity)
        if not isinstance(items, list) or len(items) > MAX_ITEMS:
            raise ValueError('Expected a list of at most 160 shelf items')
        result[tab] = [_item(item, allowed, version) for item in items]
    return result


class _ReadActions:
    """Recognize obsolete slots only while decoding. Secondary commands stay restricted."""

    def __init__(self, allowed):
        self.allowed = allowed
        self.popup_choices = getattr(allowed, 'popup_choices', None)
        self.double_choices = getattr(allowed, 'double_choices', None)

    def __contains__(self, key):
        return key in RETIRED_KEYS or key in self.allowed


def _decode_pages(shelves, defaults, allowed, version, error):
    pages = _validate(shelves, defaults, _ReadActions(allowed), version=version)
    # A retired slot may be the only decorated item in the entire file. Check the
    # original schema before projecting its surviving slots, including separators.
    if _version(pages) != version:
        raise ValueError(error)
    return {tab: [item for item in items if action(item) not in RETIRED_KEYS]
            for tab, items in pages.items()}


def _read_json(path):
    with path.open('rb') as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('Shelf configuration exceeds 1 MiB')
    try:
        document = json.loads(data.decode('utf-8-sig'), object_pairs_hook=_unique_object)
    except RecursionError as exc:
        raise ValueError('Excessively nested shelf configuration') from exc
    return document, data


def _read(path, defaults, allowed):
    try:
        document, data = _read_json(path)
    except FileNotFoundError:
        return None, None
    if (not isinstance(document, dict) or document.keys() != {'schema_version', 'shelves'} or
            type(document['schema_version']) is not int or document['schema_version'] not in (1, 2, 3, 4, 5)):
        raise ValueError('Unsupported shelf configuration')
    version = document['schema_version']
    pages = _decode_pages(document['shelves'], defaults, allowed, version,
                          'Unsupported shelf configuration')
    # Retire the old stock page only in a full profile. Keep customized pages
    # (including decorated buttons) under their existing name as personal tabs.
    if ('Poly Modeling' in defaults and 'Sculpting' not in defaults and
            pages.get('Sculpting') == ['@ASSETS', '@PROPERTIES']):
        del pages['Sculpting']
    return pages, data


def load_snapshot(path, defaults, allowed):
    """Return ordered tabs and a revision, distinguishing defaults from a missing file."""
    shelves, raw = _read(Path(path), defaults, allowed)
    if raw is None:
        return _validate(defaults, defaults, allowed), None
    return shelves, hashlib.sha256(raw).digest()


def load(path, defaults, allowed):
    """Return independent ordered tabs. Missing profiles use defaults without writing anything."""
    return load_snapshot(path, defaults, allowed)[0]


def _atomic_write(path, data, *, exclusive=False):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.' + path.name + '.',
                                         suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if not exclusive:
            os.replace(temporary, path)
        elif os.name == 'nt':
            os.rename(temporary, path)  # Windows rename refuses an existing destination.
        else:
            os.link(temporary, path)
            return
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def save(path, shelves, defaults, allowed, *, expected=...):
    """Check the caller's revision under the write lock and return the saved revision.
    Pass None when the file was missing. Omit expected for explicit, unconditional saves.
    """
    path = Path(path)
    value = _validate(shelves, defaults, allowed)
    document = {'schema_version': _version(value), 'shelves': value}
    data = (json.dumps(document, ensure_ascii=False, indent=2) + '\n').encode()
    if len(data) > MAX_BYTES:
        # An existing compact profile may fit only without pretty-print whitespace.
        data = json.dumps(document, ensure_ascii=False, separators=(',', ':')).encode()
    if len(data) > MAX_BYTES:
        raise ValueError('Shelf configuration exceeds 1 MiB')
    path.parent.mkdir(parents=True, exist_ok=True)
    # Lock a persistent sibling. Replacing the profile must not drop the lock.
    lock, release = mutex_lock_and_open(path.with_name(path.name + '.lock'), 'ab')
    if lock is None:
        raise ShelfBusyError('Shelf configuration is busy or read-only')
    try:
        previous, raw = _read(path, defaults, allowed)
        revision = hashlib.sha256(raw).digest() if raw is not None else None
        if expected is not ... and revision != expected:
            raise ShelfChangedError('File changed. Reload shelves first.')
        if previous is not None and list(previous.items()) == list(value.items()):
            return revision
        if raw is not None:
            backup = path.with_name(path.name + '.bak')
            # Do not rotate a valid backup when the primary file is read-only.
            for target in (path, backup):
                if target.exists() and not target.stat().st_mode & 0o222:
                    raise PermissionError('Read-only shelf configuration')
            _atomic_write(backup, raw)
        _atomic_write(path, data)
        return hashlib.sha256(data).digest()
    finally:
        release(lock)


VIEW_STYLES = ('DEFAULT', 'ICONS', 'TEXT', 'BOTH')


def load_view(profile):
    """Independent of page validation and exchange, even on older versions."""
    path = Path(profile).with_name('shelf-view.json')
    try:
        info = _plain_stat(path)
    except FileNotFoundError:
        return 'DEFAULT', 'missing'
    if not stat.S_ISREG(info.st_mode) or info.st_size > 512:
        raise ValueError('Invalid shelf display file')
    document, raw = _read_json(path)
    if (not isinstance(document, dict) or document.keys() != {'schema_version', 'style'} or
            type(document['schema_version']) is not int or document['schema_version'] != 1 or
            document['style'] not in VIEW_STYLES):
        raise ValueError('Unsupported shelf display settings')
    return document['style'], hashlib.sha256(raw).hexdigest()


def save_view(profile, style, *, expected):
    if style not in VIEW_STYLES:
        raise ValueError('Invalid shelf display style')
    profile = Path(profile)
    path = profile.with_name('shelf-view.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    lock, release = mutex_lock_and_open(profile.with_name(profile.name + '.lock'), 'ab')
    if lock is None:
        raise ShelfBusyError('Shelf configuration is busy or read-only')
    try:
        current, revision = load_view(profile)
        if revision != expected:
            raise ShelfChangedError('Shelf display changed')
        if style == current:
            return revision
        if revision != 'missing' and not _plain_stat(path).st_mode & 0o222:
            raise PermissionError('Read-only shelf display settings')
        data = (json.dumps({'schema_version': 1, 'style': style}) + '\n').encode()
        _atomic_write(path, data, exclusive=revision == 'missing')
        return hashlib.sha256(data).hexdigest()
    finally:
        release(lock)


def _identity(tab):
    return unicodedata.normalize('NFC', tab).casefold()


def name_taken(tab, pages, translations):
    key = _identity(tab)
    return any(key == _identity(name) for name in (*pages, *translations.values()))


def suggested_name(tab, pages, translations):
    if not name_taken(tab, pages, translations):
        return tab
    # There are at most this many reserved and stored names. One suffix will fit.
    for number in range(2, len(pages) + len(translations) + 3):
        tail = ' ' + str(number)
        candidate = tab[:MAX_NAME - len(tail)].rstrip() + tail
        if not name_taken(candidate, pages, translations):
            return candidate
    raise ValueError('Cannot choose a unique shelf name')


def _page_path(filepath):
    path = Path(filepath)
    if (not path.is_absolute() or path.anchor.startswith(('\\\\', '//')) or '..' in path.parts or
            path.suffix.lower() != PAGE_SUFFIX):
        raise ValueError('Choose a local .axmshelf file')
    if os.name == 'nt':
        import ctypes
        # Disallow mapped network drives, DOS devices and alternate streams.
        reserved = getattr(os.path, 'isreserved', lambda part: PureWindowsPath(part).is_reserved())
        if (ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in {2, 3, 5, 6} or
                any(':' in part or reserved(part) for part in path.parts[1:])):
            raise ValueError('Choose a local drive and a regular file name')
    for parent in reversed(path.parents):
        if not stat.S_ISDIR(_plain_stat(parent).st_mode):
            raise ValueError('Expected a local directory')
    return path


def _plain_stat(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError('Shelf links are not supported')
    return info


def read_page(filepath, allowed, *, expected=None):
    """Preview a single page, or revalidate the same bytes on confirmation."""
    path = _page_path(filepath)
    if not stat.S_ISREG(_plain_stat(path).st_mode):
        raise ValueError('Expected a regular shelf file')
    document, raw = _read_json(path)
    digest = hashlib.sha256(raw).hexdigest()
    if expected is not None and expected != digest:
        raise ShelfChangedError('Shelf source changed')
    if (not isinstance(document, dict) or document.keys() != {'schema_version', 'name', 'items'} or
            type(document['schema_version']) is not int or document['schema_version'] not in (1, 2, 3, 4, 5) or
            not isinstance(document['name'], str)):
        raise ValueError('Unsupported shelf page')
    tab = document['name']
    version = document['schema_version']
    items = _decode_pages({tab: document['items']}, {}, allowed, version, 'Unsupported shelf page')[tab]
    return tab, items, digest


def export_page(filepath, tab, items, allowed, *, legacy=False):
    """Atomically publish a new file. Never replace a destination, even after a race."""
    path = _page_path(filepath)
    items = _validate({tab: items}, {}, allowed)[tab]
    if type(legacy) is not bool:
        raise ValueError('Invalid shelf export mode')
    if legacy:
        # Validate decorated records first. Never strip malformed data into a valid action.
        if any(action(item).startswith(shelf_plugins.PREFIX) for item in items):
            raise ValueError('Sidebar buttons require shelf format v5')
        items = [action(item) for item in items]
    document = {
        'schema_version': _version({tab: items}),
        'name': tab,
        'items': items,
    }
    data = (json.dumps(document, ensure_ascii=False, indent=2) + '\n').encode()
    if len(data) > MAX_BYTES:
        raise ValueError('Shelf page exceeds 1 MiB')
    if os.path.lexists(path):
        raise FileExistsError(path)
    _atomic_write(path, data, exclusive=True)


def position_tab(shelves, tab, index):
    """Move a whole shelf to its final zero-based position, keeping all items."""
    if (not isinstance(tab, str) or tab not in shelves or type(index) is not int or
            not 0 <= index < len(shelves)):
        raise ValueError('Invalid shelf position')
    names = list(shelves)
    names.remove(tab)
    names.insert(index, tab)
    return {name: shelves[name].copy() for name in names}


def insert(shelves, tab, index, key, source=None, *, copy=False, count=1):
    """Place consecutive items at an original-list gap. The source key identifies the first slot."""
    if type(count) is not int or not 1 <= count <= MAX_ITEMS or (source is None and count != 1):
        raise ValueError('Invalid shelf item count')
    if (not isinstance(tab, str) or tab not in shelves or type(index) is not int or
            not 0 <= index <= len(shelves[tab]) or not isinstance(key, str) or not key):
        raise ValueError('Invalid shelf drop')
    result = {name: items.copy() for name, items in shelves.items()}
    block = [key]
    if source is not None:
        if not isinstance(source, tuple) or len(source) != 2:
            raise ValueError('Invalid shelf drag source')
        origin, position = source
        if (not isinstance(origin, str) or origin not in result or type(position) is not int or
                not 0 <= position <= len(result[origin]) - count or action(result[origin][position]) != key):
            raise ValueError('Shelf item changed during drag')
        block = result[origin][position:position + count]
        for i, item in enumerate(block):
            if isinstance(item, dict):
                block[i] = item.copy()
                if 'popup' in item:
                    block[i]['popup'] = item['popup'].copy()
        if not copy:
            del result[origin][position:position + count]
            if origin == tab and position < index:
                index -= min(count, index - position)
    if len(result[tab]) + count > MAX_ITEMS:
        raise ValueError('Shelf is full')
    result[tab][index:index] = block
    return result
