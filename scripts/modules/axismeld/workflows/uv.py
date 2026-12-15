# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""UV contributions to the Maya workspace. No bpy or registration side effects."""

EXTEND_SET = 'MODELING'

ROOTS = (
    'modeling.uv',
)

SHELVES = {
    50: ('UV Editing', 'UV 编辑', '@UV @IMAGE_EDITOR'),
}

EDITORS = {
    100: ('uv', 'UV Editor', 'IMAGE_EDITOR', 'UV', 'UV'),
}
