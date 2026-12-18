# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Detach native receipts and resolve object-level memberships at duplication time."""
from collections import defaultdict
import json
from types import SimpleNamespace

from . import component_sets as components
from . import quick_sets as quick, set_management as sets, set_origins, view_isolation as isolate
from .exchange import direct


def _manifest(raw, receipt):
    # Never remove a similarly named string on prefix alone. Only the anchor
    # carries this manifest and all receipts carry its canonical digest.
    if 'quickSetManifest' not in receipt or not raw.startswith(set_origins.MANIFEST_PREFIX):
        return False
    try:
        data = json.loads(raw[len(set_origins.MANIFEST_PREFIX):], object_pairs_hook=direct.unique_mapping)
        return (isinstance(data, dict) and type(data.get('version')) is int and data['version'] == 1
                and data.get('batch') == receipt['batch'] and isinstance(data.get('sets'), list)
                and direct.fingerprint(data) == receipt['quickSetManifest'])
    except (ValueError, TypeError, RecursionError, OverflowError):
        return False


def _detach(original, copy):
    raw = copy.get(direct.TAG)
    receipt = direct.source_tag(raw)
    if receipt is None or original.get(direct.TAG) != raw:
        return False
    del copy[direct.TAG]
    manifest = getattr(copy, set_origins.MANIFEST, '')
    if (isinstance(manifest, str) and manifest and manifest == getattr(original, set_origins.MANIFEST, '')
            and _manifest(manifest, receipt)):
        copy.property_unset(set_origins.MANIFEST)
    return True


def _detach_all(pairs):
    """An unavailable or rejected receipt must not authorize any later copy."""
    error, detached = None, 0
    for old, new in pairs:
        try:
            if not sets.writable(new):
                raise RuntimeError('Read-only copy')
            detached += _detach(old, new)
        except Exception as exc:
            if error is None:
                error = exc
    if error is not None:
        raise error
    return detached


def _copied(old, new, key):
    raw = getattr(new, key, '')
    return raw if isinstance(raw, str) and raw and raw == getattr(old, key, '') else ''


def _components(copies):
    """Register another occurrence of each role without changing its mesh or source."""
    changes = []
    for old, new in copies.items():
        if getattr(new, 'type', None) != 'MESH':
            continue
        quick_raw = _copied(old, new, components.DIRECTORY)
        face_raw = _copied(old, new, components.FACE_DIRECTORY)
        if not quick_raw and not face_raw:
            continue
        try:
            normal = components._decode(quick_raw)
            faces = components._decode(face_raw, directory=components.FACE_DIRECTORY)
            components._validate_pair(normal, faces)
        except sets.SetError:
            continue
        if faces:
            from . import face_bookmarks
            if not face_bookmarks.available():
                continue
        for directory, rows in ((components.DIRECTORY, normal), (components.FACE_DIRECTORY, faces)):
            if rows:
                for *_, record in rows:
                    record['copy'] = sets.new_token()
                changes.append((new, directory, components._encode(rows, directory=directory)))
    return changes


def _bookmarks(scene, copies):
    try:
        tokens = {token for token, _, count in isolate.bookmarks(scene) if count}
    except (AttributeError, TypeError, ValueError):
        return [], 0
    changes, removed = [], 0
    for old, new in copies.items():
        try:
            tags = isolate._tags(_copied(old, new, isolate.TAGS))
        except isolate.IsolationError:
            continue
        kept = [tag for tag in tags if tag not in tokens]
        if len(tags) != len(kept):
            changes.append((new, isolate.TAGS, ' '.join(kept)))
            removed += len(tags) - len(kept)
    return changes, removed


def _conflicts(data, scene, tokens, copies):
    # A shared Collection may put the same copy in another scene with the
    # same directory. Never append an out-of-range slot to that scene.
    conflicts = defaultdict(set)
    for other in data.scenes:
        if other == scene or not getattr(other, quick.SETS, ''):
            continue
        try:
            common = tokens.intersection(row[0] for row in quick.rows(other))
        except sets.SetError:
            common = {token for token in tokens if token in getattr(other, quick.SETS)}
        if common:
            shared = copies.intersection(other.objects)
            for token in common:
                conflicts[token].update(shared)
    return conflicts


def _memberships(data, scene, pairs, inherit):
    # Separate can produce several new objects from the same source in one operation.
    remove, dropped = ([], 0) if inherit else _bookmarks(scene, dict(pairs))
    pending, tags = defaultdict(list), {}
    for old, new in pairs:
        parts = _copied(old, new, quick.TAGS).split()
        if not parts or not all(len(p) <= 45 and quick._tag(p) for p in parts):
            continue
        tags[new] = parts
        for pos, part in enumerate(parts):
            pending[part[:32]].append((int(part[33:]), pos, old, new))
    if not pending:
        return remove, dropped, {}
    try:
        rows = quick.rows(scene)
        touched = [row for row in rows if row[0] in pending]
        if not touched:
            return remove, dropped, {}
        # Resolve once with only this operation's exact outputs excluded.
        before = SimpleNamespace(objects=(obj for obj in scene.objects if obj not in tags))
        slots = quick._candidates(before, touched)
    except (AttributeError, TypeError, ValueError):
        return remove, dropped, {}
    conflicts = _conflicts(data, scene, set(slots), set(tags)) if inherit else {}
    pins, changed = {}, set()
    for token, _, names in touched:
        members = slots[token]
        key = scene.session_uid, token
        known = quick._known.get(key)
        if (not all(members) or len(set(members)) != len(members) or None in names or
                (known is not None and any(known.get(i) != o.session_uid for i, o in enumerate(members)))):
            continue
        additions = []
        for i, pos, old, new in sorted(pending[token], key=lambda item: item[0]):
            if i >= len(members) or members[i] != old:
                continue
            changed.add(new)
            if not inherit or new in conflicts.get(token, ()):
                tags[new][pos] = ''
                dropped += 1
            else:
                tags[new][pos] = f'{token}:{len(members) + len(additions)}'
                additions.append(new)
        if additions:
            # Display labels may have gone stale or been reused. No lookup by name.
            names.extend(obj.name for obj in additions)
            if len(set(names)) != len(names):
                names[:] = [obj.name for obj in members + additions]
            pins[key] = {i: obj.session_uid for i, obj in enumerate(members + additions)}
    changes = remove + [(obj, quick.TAGS, ' '.join(filter(None, tags[obj]))) for obj in changed]
    if pins:
        changes.append((scene, quick.SETS, quick._encode(rows)))
    return changes, dropped, pins


def from_editor(objects, linked):
    """Called synchronously after the editor has remapped the new parent pointers."""
    import bpy
    from bl_ui.space_axismeld_layout import is_maya_panel

    context = bpy.context
    return apply(bpy.data, context.scene, zip(objects[::2], objects[1::2], strict=True),
                 linked=linked, maya=is_maya_panel(context))


def apply(data, scene, pairs, *, linked, maya):
    """Exact (original, new) object pairs from one completed linking operation.

    Return detached receipts, appended slots and dropped tags. Native authority
    must never be restored by a later membership failure. No Mesh writes.
    """
    pairs = tuple(pairs)
    copies = dict(pairs)
    outputs = set(copies.values())
    if len(copies) != len(pairs) or len(outputs) != len(pairs) or not outputs.isdisjoint(copies):
        raise ValueError('Invalid duplicate pairs')
    copies = {old: new for old, new in pairs if sets.writable(new)}
    detached = _detach_all(copies.items())
    from . import lod_members
    lod_members.detach_copies(scene, copies)
    sets.replace(_components(copies))
    inherit = not (maya and linked)
    copies = {old: new for old, new in copies.items()
              if _copied(old, new, quick.TAGS) or (not inherit and _copied(old, new, isolate.TAGS))}
    if not copies or not sets.writable(scene):
        return detached, 0, 0
    present = (set(copies) | set(copies.values())).intersection(scene.objects)
    copies = {old: new for old, new in copies.items() if old in present and new in present}
    changes, dropped, pins = _memberships(data, scene, copies.items(), inherit)
    sets.replace(changes)
    quick._known.update(pins)
    new_ids = {obj.session_uid for obj in copies.values()}
    added = sum(uid in new_ids for slots in pins.values() for uid in slots.values())
    return detached, added, dropped
