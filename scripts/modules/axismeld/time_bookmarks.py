# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Inclusive time bookmarks encoded only in ordinary timeline marker names."""
import re


_MAX_LENGTH = 2 * 1048574 + 1  # [-MAXFRAME, MAXFRAME], inclusive.
_PREFIX = re.compile(r'\[AM\+([1-9][0-9]{0,6})f\] (.+)').fullmatch


def encode(name, length):
    if (type(length) is not int or not 1 <= length <= _MAX_LENGTH or
            not isinstance(name, str) or not name or name.strip() != name or not name.isprintable()):
        raise ValueError('Invalid bookmark name or length')
    text = f'[AM+{length}f] {name}'
    if len(text.encode('utf8')) > 63:
        raise ValueError('Marker name exceeds 63 bytes')
    return text


def decode(text):
    match = _PREFIX(text)
    if not match:
        return None
    length, name = int(match[1]), match[2]
    try:
        encode(name, length)
    except ValueError:
        return None
    return name, length


def intervals(scene):
    prop = scene.bl_rna.properties['frame_current']
    result = []
    for marker in scene.timeline_markers:
        parsed = decode(marker.name)
        if not parsed or marker.camera:
            continue
        name, length = parsed
        end = marker.frame + length - 1
        if prop.hard_min <= marker.frame <= end <= prop.hard_max:
            result.append((marker.frame, end, name))
    return result


def current(entries, time):
    return next((entry for entry in reversed(entries) if entry[0] <= time <= entry[1]), None)


def jump(scene, entries, forward):
    starts = {start for start, _, _ in entries}
    if scene.lock_frame_selection_to_range:
        lo, hi = ((scene.frame_preview_start, scene.frame_preview_end) if scene.use_preview_range else
                  (scene.frame_start, scene.frame_end))
        starts = {frame for frame in starts if lo <= frame <= hi}
    if not starts:
        return None
    time = scene.frame_current + scene.frame_subframe
    if forward:
        return min((frame for frame in starts if frame > time), default=min(starts))
    return max((frame for frame in starts if frame < time), default=max(starts))
