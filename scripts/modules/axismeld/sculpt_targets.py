# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shape-authoring rows reuse native Smooth and the existing shape-key weight painter."""
from dataclasses import replace


# Keep the source rows separate from the ordinary sculpt-brush asset list.
ROWS = {
    'sculpt.smooth_target': ('smooth_target_tool', 'SmoothTarget', 'sculpt.smooth',
                             'Smooth Active Shape Key',
                             'Sculpt Mode: activate Smooth for the isolated active shape key.'),
    'sculpt.mask_target': ('mask_target_tool', 'Mask', 'deform.paint_blend_shape',
                           'Paint Active Shape Key Mask Weights',
                           'Object Mode: paint the assigned vertex group. Zero hides the deformation.'),
}
VERTEX_ROWS = {
    'sculpt.clone_target': ('clone_target_tool', 'CloneTarget', 'Copy Shape to Selected Vertices',
                            'Edit Mode: copy positions from a sibling shape key to the active target once.'),
    'sculpt.erase_target': ('erase_target_tool', 'Erase', 'Restore Selected Vertices to Basis',
                            'Edit Mode: blend selected vertices of the active shape key toward Basis once.'),
}
DELEGATES = {key + suffix: row[2] + suffix
             for key, row in ROWS.items() for suffix in ('', '.options')}
OPTIONS = frozenset(key for key in DELEGATES if key.endswith('.options'))


def declarations(mesh):
    from .deformer_paint_entries import SPECS
    native = {spec.id: spec for spec in (*mesh, *SPECS) if spec.id in DELEGATES.values()}
    for command, (_, stem, source, title, hint) in ROWS.items():
        for suffix in ('', '.options'):
            yield replace(native[source + suffix], id=command + suffix, category='Mesh Tools',
                          section=('Sculpting Tools',), label=title + (' Options' if suffix else ''),
                          maya=(('ShowMesh' + stem + 'ToolOptions' if suffix else 'SetMesh' + stem + 'Tool'),),
                          difference=hint + (' Show Tool Settings.' if suffix else ''),
                          source='scripts/modules/axismeld/sculpt_targets.py')


def smooth_target(context):
    if context.mode != 'SCULPT':
        return False
    obj = context.sculpt_object
    if (not obj or obj != context.active_object or obj.type != 'MESH' or obj.data.users != 1 or
            obj.modifiers or obj.use_dynamic_topology_sculpting or context.screen.is_animation_playing):
        return False
    keys = obj.data.shape_keys
    key = obj.active_shape_key
    if (not keys or not keys.use_relative or not key or key == keys.reference_key or
            key.relative_key != keys.reference_key or key.lock_shape or key.mute or key.vertex_group or
            any(id_.library or id_.override_library or not id_.is_editable or id_.animation_data
                for id_ in (obj, obj.data, keys))):
        return False
    pinned = obj.show_only_shape_key
    if not pinned and key.value != 1.0:
        return False
    # Native sculpt propagates translations even to muted children of the active key.
    return not any(other.relative_key == key or (not pinned and not other.mute and other.value != 0.0)
                   for other in keys.key_blocks if other != key and other != keys.reference_key)
