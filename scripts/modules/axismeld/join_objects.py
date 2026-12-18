# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Plan whole-object membership changes for a single native mesh Join."""
from collections import defaultdict
from hashlib import sha256
import json

from . import object_partitions
from . import quick_sets as quick, set_management as sets, set_origins as origins, view_isolation as iso


def _require(ok):
    if not ok:
        raise sets.SetError('JOIN_MEMBERS')


def _stamp(scene):
    values = [getattr(scene, key, '') for key in (quick.SETS, iso.BOOKMARKS, origins.OBJECT_LINKS, object_partitions.FIELD)]
    return sha256(json.dumps(values, ensure_ascii=False).encode('utf8')).hexdigest()


def _owners(scene, tokens):
    # Include hidden objects. Bookmarks have no ordinal slots and may have extra copies.
    members = {token: [] for token in tokens}
    if members:
        for obj in scene.objects:
            raw = getattr(obj, iso.TAGS, '')
            if not members.keys().isdisjoint(raw.split()):
                for token in iso._tags(raw):
                    if token in members:
                        members[token].append(obj.session_uid)
    return {token: sorted(ids) for token, ids in members.items()}


def _verify_pins(scene, token, ids):
    known = quick._known.get((scene.session_uid, token))
    if known is not None:
        _require(all(known.get(i) == uid for i, uid in enumerate(ids)))


def prepare(data, scene, objects):
    """Snapshot only the touched slots, without keeping RNA handles or pinning new identities."""
    if len(objects) < 2:
        return {}
    others = objects[1:]
    quick_tokens = {tag.partition(':')[0] for obj in others for tag in getattr(obj, quick.TAGS, '').split()}
    marks = {tag for obj in others for tag in getattr(obj, iso.TAGS, '').split()}
    touched = [r for r in quick.rows(scene) if r[0] in quick_tokens] if quick_tokens else []
    labels = {t for t, _, _ in iso.bookmarks(scene) if t in marks} if marks else set()
    if not touched and not labels:
        return {}
    _require(sets.writable(scene) and len(set(objects)) == len(objects)
             and set(objects).issubset(scene.objects) and all(map(sets.writable, objects)))
    slots = {}
    if touched:
        candidates = quick._candidates(scene, touched)
        for token, _, names in touched:
            owners = candidates[token]
            _require(None not in names and all(owners) and len(set(owners)) == len(owners))
            slots[token] = [o.session_uid for o in owners]
            _verify_pins(scene, token, slots[token])
    return dict(scene=scene.session_uid, active=objects[0].session_uid, stamp=_stamp(scene),
                others=[o.session_uid for o in others], slots=slots, marks=_owners(scene, labels))


def _retag(data, scene, moves):
    # A separate scene may still own a tag on a shared object. Keep it alongside
    # the new scene-specific tag, as for explicit quick set updates.
    if not moves:
        return []
    shared = set()
    for other in data.scenes:
        if other != scene and getattr(other, quick.SETS, ''):
            shared.update(token for token, _, _ in quick.rows(other))
    changes = []
    for obj, replacements in moves.items():
        tags = getattr(obj, quick.TAGS).split()
        _require(sets.writable(obj) and all(quick._tag(tag) for tag in tags))
        kept = [tag for tag in tags if tag[:32] not in replacements or tag[:32] in shared]
        changes.append((obj, quick.TAGS, ' '.join(kept + list(replacements.values()))))
    return changes


def _compact(data, scene, slots, removed):
    rows = quick.rows(scene)
    touched = [r for r in rows if r[0] in slots]
    _require(len(touched) == len(slots))
    candidates = quick._candidates(scene, touched)
    links = origins.object_links(scene)
    reserved = {r[0] for r in rows} | set(links) | set(links.values())
    pins, moves = {}, defaultdict(dict)
    revisions = {}
    dirty = linked = False
    for row in touched:
        token, _, names = row
        old = slots[token]
        _verify_pins(scene, token, old)
        current = candidates[token]
        _require(len(old) == len(current))
        kept = []
        for i, (uid, obj) in enumerate(zip(old, current)):
            if uid in removed:
                _require(obj is None)
            else:
                _require(obj and obj.session_uid == uid)
                kept.append(i)
        if len(kept) == len(old):
            continue
        dirty = True
        # A missing last member remains repairable via UPDATE. Preserve old
        # pins for undo, including indices past the new end of a trimmed row.
        key = scene.session_uid, token
        if key not in quick._known:
            pins[key] = dict(enumerate(old))
        row[2] = [names[i] for i in kept] or [None] * len(old)
        if not kept:
            continue
        # Even a removed tail slot can be reused by a later Separate/Duplicate.
        # A new revision keeps the original identity intact across multiple undo steps.
        revision = sets.new_token()
        _require(sets.valid_token(revision) and revision not in reserved)
        reserved.add(revision)
        revisions[token] = revision
        row[0] = revision
        pins[scene.session_uid, revision] = {j: old[i] for j, i in enumerate(kept)}
        for j, i in enumerate(kept):
            moves[current[i]][token] = f'{revision}:{j}'
        if token in links:
            links[revision] = links.pop(token)
            linked = True
    changes = _retag(data, scene, moves)
    changes.extend(object_partitions.revisions(scene, revisions))
    if linked:
        changes.append(origins._change(scene, links))
    if dirty:
        changes.append((scene, quick.SETS, quick._encode(rows)))
    return changes, pins


def finish(data, scene, active, plan):
    """Return uncommitted writes and pins. Apply pins only after the complete transaction succeeds."""
    if not plan:
        return [], {}
    _require(sets.writable(scene) and plan['scene'] == scene.session_uid
             and plan['active'] == active.session_uid and plan['stamp'] == _stamp(scene))
    live = {obj.session_uid for obj in data.objects}
    _require(active.session_uid in live and active in set(scene.objects))
    removed = set(plan['others']) - live
    if not removed:
        return [], {}
    slots, marks = plan['slots'], plan['marks']
    changes, pins = _compact(data, scene, slots, removed) if slots else ([], {})
    if marks:
        actual = _owners(scene, marks)
        rows = iso.bookmarks(scene)
        dirty = False
        for i, (token, name, count) in enumerate(rows):
            if token not in marks:
                continue
            previous, remaining = marks[token], actual[token]
            _require(remaining == [uid for uid in previous if uid not in removed])
            if remaining:
                # Excess tags from prior duplicates need no reduction of the
                # lower bound. Do not silently repair pre-existing missing tags.
                lower = min(count, len(remaining) + max(0, count - len(previous)))
                if lower != count:
                    rows[i] = (token, name, lower)
                    dirty = True
        if dirty:
            changes.append((scene, iso.BOOKMARKS, json.dumps(dict(version=1, sets=rows), ensure_ascii=False)))
    return changes, pins
