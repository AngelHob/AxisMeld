# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Option boxes for the two existing native Deform actions."""
from .modeling_schema import op


HOOK = 'deform.hook_selected.options'
MIRROR = 'deform.vertex_group_mirror.options'
OPTIONS = {
    HOOK: ('deform.hook_selected', 'maya.modeling.deform.cluster', 'CreateCluster'),
    MIRROR: ('deform.vertex_group_mirror', 'maya.modeling.deform.mirror_deformer_weights',
             'MirrorDeformerWeights'),
}

SPECS = tuple(
    op(key, label, 'Deform', 'object.axismeld_hook_weight_options', modes=modes,
       section=('Membership and Hooks',), kwargs={'command': key}, invoke=True, replayable=False,
       maya=(OPTIONS[key][2] + 'Options',), difference=hint,
       source='scripts/modules/axismeld/hook_weight_options.py')
    for key, label, modes, hint in (
        (HOOK, 'Hook Selected Points Options', ('EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE'),
         'Bind selected points to a new Empty and move it along world Z.'),
        (MIRROR, 'Mirror Active Group Weights Options', ('OBJECT', 'EDIT_MESH'),
         'Swap paired weights of one unlocked group by local X position or topology.'),
    )
)
