# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Display > Hide and Show entries for viewport manipulators, independent of bpy."""
from .modeling_schema import op


MODES = ('OBJECT', 'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE', 'EDIT_LATTICE')
SPECS = tuple(
    op('display.' + verb.lower() + '_' + kind.lower() + '_manipulators',
       verb + ' ' + kind + ' Manipulators', 'Display', 'axismeld.display_gizmos',
       modes=MODES,
       kwargs={'kind': kind.upper(), 'show': verb == 'Show'},
       section=('Viewport Settings',), undo=False, replayable=False,
       maya=(verb + kind + 'Manipulators',),
       difference=('Enable' if verb == 'Show' else 'Disable') +
                  ' both ' + controls + ' in this viewport. The main gizmo switches stay unchanged.',
       source='scripts/modules/axismeld/display_gizmos.py')
    for verb in ('Hide', 'Show')
    for kind, controls in (('Light', 'light size and look-at controls'),
                           ('Camera', 'camera lens and focus distance controls'))
)
