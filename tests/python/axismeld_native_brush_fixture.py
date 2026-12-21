# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native Essentials brushes for historical regression cases on an isolated desktop."""


def check_retirement():
    from axismeld.maya_options import OPTION_COMMANDS
    from axismeld.modeling_registry import SPECS
    from axismeld.menubar_runtime import CORE_COMMANDS
    for commands in (SPECS, OPTION_COMMANDS, CORE_COMMANDS):
        assert not any(key.startswith('sculpt.') for key in commands)
        assert not {'object.modeling_sculpt', 'object.modeling_sculpt_options'}.intersection(commands)


def activate(ctx, name):
    import bpy
    assert ctx.mode == 'SCULPT' and ctx.sculpt_object == ctx.active_object
    path = 'brushes/essentials_brushes-mesh_sculpt.blend/Brush/' + name
    assert bpy.ops.brush.asset_activate('EXEC_DEFAULT', False, asset_library_type='ESSENTIALS',
                                        relative_asset_identifier=path, use_toggle=False) == {'FINISHED'}
    paint = ctx.tool_settings.sculpt
    ref = paint.brush_asset_reference
    assert paint.brush and ref and ref.asset_library_type == 'ESSENTIALS'
    assert ref.relative_asset_identifier.replace('\\', '/') == path, name
    return paint.brush
