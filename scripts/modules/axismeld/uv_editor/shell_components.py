# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Resolve shell seeds without turning sticky copies into new selections."""


def touched(groups, selected, outlines=None):
    """Return indices of shells reached by the original component selection.

    A shared point alone identifies all owners. Once a whole shell (or
    requested outline) accounts for it, other owners need an independent seed.
    """
    complete = set()
    covered = set()
    for index, group in enumerate(groups):
        if selected.isdisjoint(group):
            continue
        if group <= selected:
            complete.add(index)
            covered.update(group)
        elif outlines is not None and outlines[index] and outlines[index] <= selected:
            complete.add(index)
            covered.update(outlines[index])
    seeds = selected - covered
    return complete | {i for i, group in enumerate(groups) if not seeds.isdisjoint(group)}
