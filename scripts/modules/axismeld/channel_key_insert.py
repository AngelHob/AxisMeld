# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Insert one channel using a shared clipboard time span and optional value matching."""

from math import fsum, isfinite
from struct import error as StructError

from .keyframe_records import COORDS

_LIMIT = 1048574
_GAP = 0.01  # BKE_fcurve.hh BEZT_BINARYSEARCH_THRESH, as in scale_keys.
_INVALID = 'Invalid channel keyframe data'
_COLLISION = 'Pasting would merge or reorder keyframes'
_RANGE = 'Use keys within the supported frame range'


def _time(x):
    if not -_LIMIT <= x <= _LIMIT:
        raise ValueError(_RANGE)
    return x


def _records(records):
    try:
        previous = -float('inf')
        for raw, style in records:
            coords = COORDS.unpack(raw)
            if not isinstance(style, tuple) or not all(map(isfinite, coords)):
                raise ValueError(_INVALID)
            x = _time(coords[0])
            if x - previous <= _GAP:
                raise ValueError(_COLLISION)
            previous = x
            yield (raw, style), coords
    except (TypeError, ArithmeticError, BufferError, StructError) as exc:
        raise ValueError(_INVALID) from exc


def bounds(records):
    """Validate the stored order and return the first and last key centers."""
    first = last = None
    for _, coords in _records(records):
        last = coords[0]
        if first is None:
            first = last
    if first is None:
        raise ValueError(_INVALID)
    return first, last


def insert(source, destination, span, frame, value, *, connect=True):
    """Return a new snapshot. The caller commits only after every channel succeeds."""
    try:
        start, end = span
        if not all(type(v) in (int, float) and isfinite(v) for v in (start, end, frame, value)):
            raise ValueError(_INVALID)
        if _time(start) > _time(end):
            raise ValueError(_RANGE)
        _time(frame)
        duration = end - start
        finish = _time(frame + duration)
        before, pasted, after = [], [], []
        for (_, style), (x, y, lx, ly, rx, ry) in _records(source):
            if not start <= x <= end:
                raise ValueError(_RANGE)
            if not pasted:
                first_value = y
            # Sum the three terms together so cancelling large source values
            # does not discard the target value or a small handle offset.
            if connect:
                y = fsum((value, y, -first_value))
                ly = fsum((value, ly, -first_value))
                ry = fsum((value, ry, -first_value))
            packed = COORDS.pack(fsum((frame, x, -start)), y,
                                 fsum((frame, lx, -start)), ly,
                                 fsum((frame, rx, -start)), ry)
            pasted.append((packed, style))
        if not pasted:
            raise ValueError(_INVALID)

        for record, (x, y, lx, ly, rx, ry) in _records(destination):
            if abs(x - frame) <= _GAP:
                raise ValueError(_COLLISION)
            if x < frame:
                before.append(record)
                continue
            if duration:
                packed = COORDS.pack(_time(x + duration), y, lx + duration, ly, rx + duration, ry)
                # Even a sparse channel reserves the full shared clipboard interval.
                if COORDS.unpack(packed)[0] <= finish:
                    raise ValueError(_COLLISION)
                record = packed, record[1]
            after.append(record)

        result = (*before, *pasted, *after)
        bounds(result)  # Check the actual float32 coordinates, including shifted handles.
        return result
    except (TypeError, ArithmeticError, BufferError, StructError) as exc:
        raise ValueError(_INVALID) from exc
