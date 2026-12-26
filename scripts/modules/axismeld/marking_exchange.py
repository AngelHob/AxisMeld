# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exchange only complete, non-executable marking menus and button assignments."""

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import stat

from . import hotbox_profiles, shelf_config


SUFFIX = '.axmmenu'
_MAX_BYTES = 64 * 1024
_ASSIGNMENTS = ('zone_buttons', 'center_buttons', 'center_rmb_popups')
_FIELDS = ('marking_menus', *_ASSIGNMENTS)


def _path(path, *, exporting=False, suffix=SUFFIX):
    try:
        raw = os.fspath(path)
    except TypeError as exc:
        raise ValueError('Expected a local marking menu path') from exc
    if not isinstance(raw, str) or not raw or raw.endswith(('/', '\\')) or '\0' in raw:
        raise ValueError('Expected a marking menu file name')
    path = Path(raw)
    if (not path.is_absolute() or path.anchor.startswith(('\\\\', '//')) or
            not path.name or '..' in path.parts):
        raise ValueError('Choose a local absolute marking menu path')
    if exporting and path.suffix.lower() != suffix:
        path = path.with_name(path.name + suffix)
    if path.suffix.lower() != suffix:
        raise ValueError(f'Expected a {suffix} file')
    if os.name == 'nt':
        import ctypes
        reserved = getattr(os.path, 'isreserved', lambda part: PureWindowsPath(part).is_reserved())
        if (ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in {2, 3, 5, 6} or
                any(':' in part or reserved(part) for part in path.parts[1:])):
            raise ValueError('Choose a local drive and a regular file name')
    for parent in reversed(path.parents):
        if not stat.S_ISDIR(shelf_config._plain_stat(parent).st_mode):
            raise ValueError('Expected a local directory')
    return path


def _validate(payload):
    if not isinstance(payload, dict) or payload.keys() != set(_FIELDS):
        raise ValueError('Expected complete marking menus and assignments')
    # Use the same complete graph and command allowlists as the live editor.
    hotbox_profiles.validate_settings({**hotbox_profiles.DEFAULT_SETTINGS, **payload})


def _complete(settings):
    hotbox_profiles.validate_settings(settings)
    return {**hotbox_profiles.DEFAULT_SETTINGS, **settings}


def read(path):
    """Return the complete payload and a revision of the original bytes for confirmation."""
    document, revision = _read_document(path, SUFFIX)
    if (not isinstance(document, dict) or document.keys() != {'schema_version', 'payload'} or
            type(document['schema_version']) is not int or document['schema_version'] != 1):
        raise ValueError('Unsupported marking menu document')
    payload = document['payload']
    _validate(payload)
    return payload, revision


def _read_document(path, suffix):
    source = _path(path, suffix=suffix)
    info = shelf_config._plain_stat(source)
    if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_BYTES:
        raise ValueError('Expected a regular marking menu file of at most 64 KiB')
    with source.open('rb') as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError('Marking menu file changed while opening')
        data = stream.read(_MAX_BYTES + 1)
    if len(data) > _MAX_BYTES:
        raise ValueError('Marking menu file exceeds 64 KiB')
    try:
        document = json.loads(data.decode('utf-8-sig'), object_pairs_hook=hotbox_profiles._unique_object)
    except RecursionError as exc:
        raise ValueError('Excessively nested marking menu file') from exc
    return document, hashlib.sha256(data).hexdigest()


def write(path, settings):
    """Publish a new file, including the extension in the returned path."""
    destination = _path(path, exporting=True)
    complete = _complete(settings)
    payload = {key: complete[key] for key in _FIELDS}
    document = {'schema_version': 1, 'payload': payload}
    return _write_document(destination, document)


def _write_document(destination, document):
    data = (json.dumps(document, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode('utf-8')
    if len(data) > _MAX_BYTES:
        raise ValueError('Marking menu file exceeds 64 KiB')
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    shelf_config._atomic_write(destination, data, exclusive=True)
    return destination


def merge(base, payload, *, include_menus=True, include_assignments=True):
    """Return a detached draft. Assignment-only import keeps local personal page contents."""
    if (type(include_menus) is not bool or type(include_assignments) is not bool or
            not (include_menus or include_assignments)):
        raise ValueError('Choose marking menus, button assignments or both')
    _validate(payload)
    result = _complete(base)
    if include_menus:
        result['marking_menus'] = payload['marking_menus']
    if include_assignments:
        for key in _ASSIGNMENTS:
            result[key] = payload[key]
    return deepcopy(hotbox_profiles.validate_settings(result))
