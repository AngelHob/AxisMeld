# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A background context override must not create the redo HUD."""
import bpy

ctx = bpy.context
assert __debug__ and bpy.app.background and bpy.app.factory_startup
assert not bpy.data.filepath and not bpy.app.online_access
area = next(a for a in ctx.window.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in area.regions if r.type == 'WINDOW')
# The factory screen may already contain a serialized, inactive HUD region.
def hud_regions():
    return [(r.as_pointer(), r.width, r.height) for r in area.regions if r.type == 'HUD']


initial = hud_regions()
print('BACKGROUND_HUD_COUNT', len(initial))
with ctx.temp_override(area=area, region=region):
    for undo, light in ((False, 'POINT'), (True, 'SUN'), (True, 'SPOT'), (False, 'AREA')):
        before = len(ctx.scene.objects)
        assert bpy.ops.object.light_add('EXEC_DEFAULT', undo, type=light) == {'FINISHED'}
        assert ctx.active_object.data.type == light and len(ctx.scene.objects) == before + 1
        assert hud_regions() == initial
        print('BACKGROUND_LIGHT', undo, light, flush=True)
print('AXISMELD_BACKGROUND_HUD_PASS', flush=True)
