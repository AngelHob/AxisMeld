# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Value selection in the active local-coordinate page. Never stores scene handles."""

from functools import lru_cache
import re

from .quick_transform import _NUMBER, _single, _t


def visible(rows, flat):
    return sum((3 if flat else 7) << (3 * i) for i in range(len(rows)))


def rectangle(first, last):
    top, bottom = sorted((first // 3, last // 3))
    left, right = sorted((first % 3, last % 3))
    return sum(1 << (3 * i + j) for i in range(top, bottom + 1)
               for j in range(left, right + 1))


def select(mask, anchor, allowed, first, last, *, ctrl, shift):
    """A same-endpoint call is a click. A drag always has its own origin."""
    if not 0 <= first < 18 or not 0 <= last < 18 or not (allowed >> first & allowed >> last & 1):
        raise ValueError
    mask &= allowed
    if first == last and shift and 0 <= anchor < 18 and allowed & (1 << anchor):
        first = anchor
    bits = rectangle(first, last) & allowed
    if ctrl and mask & (1 << first):
        result = mask & ~bits
        return result, (anchor if anchor >= 0 and result & (1 << anchor) else
                        (result & -result).bit_length() - 1)
    return (mask | bits if ctrl else bits), first


def unit_key(context):
    units = context.scene.unit_settings
    return units.system, units.length_unit, units.scale_length


_METRIC = {'KILOMETERS': 'km', 'HECTOMETERS': 'hm', 'DEKAMETERS': 'dam', 'METERS': 'm',
           'DECIMETERS': 'dm', 'CENTIMETERS': 'cm', 'MILLIMETERS': 'mm',
           'MICROMETERS': 'um', 'NANOMETERS': 'nm', 'PICOMETERS': 'pm'}
_IMPERIAL = {'MILES': 'mi', 'YARDS': 'yd', 'FEET': 'ft', 'INCHES': 'in', 'THOU': 'thou'}
_OPERAND = re.compile(r'([+*/-]=)?\s*(' + _NUMBER.pattern + r')\s*([A-Za-zµ]*)')


@lru_cache(maxsize=24)
def _metres(suffix):
    import bpy
    if suffix in _METRIC.values():
        system = 'METRIC'
    elif suffix in _IMPERIAL.values():
        system = 'IMPERIAL'
    else:
        raise ValueError
    # Only a known constant enters the native unit evaluator, never the user's input.
    return bpy.utils.units.to_value(system, 'LENGTH', '1' + suffix)


def operand(context, text):
    match = _OPERAND.fullmatch(text.strip()) if text and len(text) <= 64 else None
    try:
        if not match:
            raise ValueError
        operation, number, suffix = match.groups()
        value = float(number)
        if not value and any(c in '123456789' for c in number.lower().partition('e')[0]):
            raise ValueError
        if operation in {'*=', '/='}:
            if suffix or (operation == '/=' and abs(value) < 1.17549435e-38):
                raise ValueError
        else:
            system, length, scale = unit_key(context)
            if system == 'NONE':
                if suffix:
                    raise ValueError
            else:
                default = (_METRIC.get(length, 'm') if system == 'METRIC'
                           else _IMPERIAL.get(length, 'ft'))
                value *= _metres(suffix.replace('µ', 'u') or default) / scale
        _single(context, value)
        return operation, value
    except (ValueError, ArithmeticError):
        raise ValueError(_t(context, 'Use a number or +=, -=, *=, /= followed by a number',
                            '请输入数值，或在 +=、-=、*=、/= 后输入数值')) from None


def calculate(context, before, operation, value):
    if operation == '+=':
        value = before + value
    elif operation == '-=':
        value = before - value
    elif operation == '*=':
        value = before * value
    elif operation == '/=':
        value = before / value
    return _single(context, value)


def changes(context, rows, mask, text):
    operation, value = operand(context, text)
    result = []
    for i, (key, _, before) in enumerate(rows):
        axes = (mask >> (i * 3)) & 7
        if axes:
            xyz = tuple(calculate(context, coordinate, operation, value)
                        if axes & (1 << j) else coordinate for j, coordinate in enumerate(before))
            # Include even unchanged targets so a stale row prevents the whole edit.
            result.append((key, xyz))
    return result
