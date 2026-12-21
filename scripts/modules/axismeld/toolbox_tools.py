# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Project a single native toolbar traversal into a narrow, grouped tool column."""


def project(tools, fixed, active, group_active):
    """Keep native tuple indices, even when fixed buttons absorb some group members.

    Return the native ID lookup for this draw and ordered (button, submenu) pairs.
    None between pairs or submenu items is a separator. Never retain ToolDefs across draws.
    """
    items = {}
    rows = []
    gap = False
    for entry in tools:
        if entry is None:
            gap = bool(rows)
            continue
        group = entry if type(entry) is tuple else (entry,)
        members = []
        selected = previous = None
        first = getattr(group[0], 'idname', '') if group else ''
        remembered = group_active.get(first, 0)
        for index, tool in enumerate(group):
            if tool is None:
                if members and members[-1] is not None:
                    members.append(None)
                continue
            name = getattr(tool, 'idname', '')
            if not name or name in items:
                continue
            items[name] = tool
            if name in fixed:
                continue
            if name == active:
                selected = tool
                if first and type(entry) is tuple:
                    group_active[first] = index
            if index == remembered:
                previous = tool
            members.append(tool)
        if not members:
            continue
        if members[-1] is None:
            members.pop()
        if gap:
            rows.append(None)
            gap = False
        rows.append((selected or previous or members[0], tuple(members) if len(members) > 1 else ()))
    return items, rows
