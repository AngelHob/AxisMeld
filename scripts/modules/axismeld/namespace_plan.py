# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only object namespace planning. No Blender state or name allocation."""

_INVALID = "物体列表无效，请刷新"
_UID = "物体标识重复，请刷新"
_ACTION = "命名空间操作无效"
_PATH = "命名空间各段须非空、可打印，不能含竖线或首尾空白"
_SECTION = "请输入一个有效名称，不能含冒号"
_ROOT = "不能重命名或合并根命名空间"
_NAME = "目标物体名称格式异常，请先单独重命名"
_READONLY = "存在无法重命名的只读物体"
_TAKEN = "目标命名空间已存在，请另取名称"
_CONFLICT = "目标物体名称重复或已被占用"
_LONG = "物体名称超过 UTF-8 字节上限"

ERRORS = {
    _INVALID: "Invalid object list. Refresh and try again.",
    _UID: "Duplicate object ID. Refresh and try again.",
    _ACTION: "Invalid namespace operation",
    _PATH: "Use nonempty printable segments without vertical bars or leading or trailing spaces",
    _SECTION: "Enter one valid name without a colon",
    _ROOT: "Cannot rename or merge the root namespace",
    _NAME: "Rename the affected object with an invalid name first",
    _READONLY: "Cannot rename read-only objects",
    _TAKEN: "The target namespace already exists. Choose another name.",
    _CONFLICT: "A target object name is duplicated or already in use",
    _LONG: "Object name exceeds the UTF-8 byte limit",
}


class NameIssue(ValueError):
    """The UI can name the conflicting member without parsing a translated message."""
    def __init__(self, reason, name):
        super().__init__(reason)
        self.name = name


def _segment(text):
    return bool(text and text.isprintable() and text.strip() == text and
                ':' not in text and '|' not in text)


def scope(name: str) -> str | None:
    """Parse a full object name. A bare leaf belongs to the empty root."""
    if not isinstance(name, str) or not all(map(_segment, name.split(':'))):
        return None
    return name.rpartition(':')[0]


def parents(path: str) -> tuple[str, ...]:
    """Return every namespace prefix including the root and the path itself."""
    if path == '':
        return ('',)
    if scope(path) is None:
        raise ValueError(_PATH)
    return ('', *(path[:i] for i, c in enumerate(path) if c == ':'), path)


def _join(path, tail):
    return path + ':' + tail if path else tail


def plan(rows, source: str, action: str, value: str, nested: bool,
         limit: int) -> tuple[tuple[int, str, str], ...]:
    """Return atomic (uid, old, new) changes for the active scene, sorted by uid.

    Rows include all file objects as (uid, name, in_scene, writable, selected).
    Never rely on another object being moved out of the way during execution.
    """
    if (action not in ('ASSIGN', 'RENAME', 'PARENT', 'ROOT') or
            type(nested) is not bool or type(limit) is not int or limit < 1 or
            not isinstance(value, str)):
        raise ValueError(_ACTION)
    if source != '' and scope(source) is None:
        raise ValueError(_PATH)
    if action == 'ASSIGN':
        if value and scope(value) is None:
            raise ValueError(_PATH)
        destination = value
    else:
        if not source:
            raise ValueError(_ROOT)
        parent = source.rpartition(':')[0]
        if action == 'RENAME':
            if not _segment(value):
                raise ValueError(_SECTION)
            destination = _join(parent, value)
        else:
            destination = parent if action == 'PARENT' else ''

    seen = set()
    occupied = set()
    changes = []
    prefix = source + ':'
    try:
        iterator = iter(rows)
    except TypeError:
        raise ValueError(_INVALID) from None
    for row in iterator:
        if not isinstance(row, (tuple, list)) or len(row) != 5:
            raise ValueError(_INVALID)
        uid, name, in_scene, writable, selected = row
        if (type(uid) is not int or not isinstance(name, str) or
                any(type(flag) is not bool for flag in (in_scene, writable, selected))):
            raise ValueError(_INVALID)
        if uid in seen:
            raise ValueError(_UID)
        seen.add(uid)
        occupied.add(name)
        if not in_scene:
            continue
        if action == 'ASSIGN':
            if not selected:
                continue
            tail = name.rpartition(':')[2]
        else:
            if not name.startswith(prefix):
                continue
            tail = name[len(prefix):]
            if not nested and ':' in tail:
                continue
        if scope(name) is None:
            raise NameIssue(_NAME, name)
        new = _join(destination, tail)
        if new == name:
            continue
        if not writable:
            raise NameIssue(_READONLY, name)
        if len(new.encode('utf-8')) > limit:
            raise NameIssue(_LONG, new)
        changes.append((uid, name, new))

    if changes and action == 'RENAME':
        target = destination + ':'
        if any(name.startswith(target) for name in occupied):
            raise NameIssue(_TAKEN, destination)
    for _, _, new in changes:
        if new in occupied:
            raise NameIssue(_CONFLICT, new)
        occupied.add(new)
    return tuple(sorted(changes))
