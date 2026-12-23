# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""3D-only MoveUp/Down/Left/Right defaults."""

from .modeling_schema import op


DIRECTIONS = {'UP': (0, 1), 'DOWN': (0, -1), 'LEFT': (-1, 0), 'RIGHT': (1, 0)}
SPECS = tuple(
    op('transform.pixel_' + direction.lower(), 'Move One Pixel ' + direction.title(),
       'Modify', 'transform.axismeld_pixel_move', modes=('OBJECT', 'EDIT_MESH'), kwargs={'direction': direction},
       requires='selection', section=('Transformation Tools',), replayable=False,
       key=direction + '_ARROW', alt=True, maya=('Move' + direction.title(),),
       difference='Translate at the mean selection depth in this viewport. Native locks and constraints apply.',
       source='scripts/modules/axismeld/pixel_move.py')
    for direction in DIRECTIONS
)
