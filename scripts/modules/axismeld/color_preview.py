# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya menu identities and per-viewport vertex color preview choices."""

BLENDS = {
    'color.blend_overwrite': (0, 'SetMBSOverwrite', 'Overwrite with Vertex Color'),
    'color.blend_add': (1, 'SetMBSAdd', 'Add Material and Vertex Color'),
    'color.blend_subtract': (2, 'SetMBSSubtract', 'Subtract Vertex Color from Material'),
    'color.blend_multiply': (3, 'SetMBSMultiply', 'Multiply Material and Vertex Color'),
    'color.blend_divide': (4, 'SetMBSDivide', 'Divide Material by Vertex Color'),
    'color.blend_average': (5, 'SetMBSAverage', 'Average Material and Vertex Color'),
    'color.blend_modulate_2x': (6, 'SetMBSModulate2', 'Multiply Material and Vertex Color × 2'),
}
LIGHTING = {
    'color.lighting_none': (1, 'SetCMCNone', 'None (Unlit Vertex Colors)'),
    # Value 2 is the original full Studio preview, including ambient and specular.
    'color.lighting_diffuse': (2, '', 'Studio Lighting (All Channels)'),
    'color.lighting_ambient': (3, 'SetCMCAmbient', 'Ambient'),
    'color.lighting_ambient_diffuse': (4, 'SetCMCAmbientDiffuse', 'Ambient + Diffuse'),
    'color.lighting_specular': (5, 'SetCMCSpecular', 'Specular'),
    'color.lighting_emission': (6, 'SetCMCEmission', 'Diffuse + Emission'),
    'color.lighting_diffuse_only': (7, 'SetCMCDiffuse', 'Diffuse Only'),
}
CHOICES = {**BLENDS, **LIGHTING}
BLEND_HINT = ('Current Solid viewport: blend vertex colors with each material slot’s viewport RGB. '
              'Empty slots keep vertex colors.')
LIGHT_HINT = ('Override lighting for vertex colors in this Solid viewport. '
              'Restore viewport lighting in the Color Set Editor or turn off vertex colors.')
EMISSION_HINT = ('Show direct diffuse and self-emission in this Solid viewport. '
                 'The preview does not light other objects.')
STUDIO_HINT = ('Show the selected Studio lighting channel on vertex colors in this Solid viewport. '
               'Lights with no energy in that channel can appear black.')
OVERWRITE_HINT = 'Use vertex colors without material blending in this Solid viewport.'
MATERIAL_REQUIRED = 'Select a mesh with an active color attribute and at least one populated material slot'
COLOR_REQUIRED = 'Select a mesh with an active color attribute in a Maya viewport'


def view(context):
    from . import flat_viewport
    space = flat_viewport._view(context)
    if (context.mode in {'OBJECT', 'EDIT_MESH'} and hasattr(space, 'axismeld_vertex_blend') and
            hasattr(space, 'axismeld_vertex_lighting')):
        return space
    return None


def needs_material(command):
    return command in BLENDS and BLENDS[command][0] != 0


def allowed(context, command):
    space = view(context)
    obj = context.object
    if (not space or command not in CHOICES or not obj or obj.type != 'MESH' or
            obj.display_type not in {'SOLID', 'TEXTURED'} or not obj.data.color_attributes.active_color or
            not obj.visible_get(view_layer=context.view_layer, viewport=space)):
        return False
    if command in LIGHTING:
        prop = space.bl_rna.properties.get('axismeld_vertex_lighting')
        return bool(prop and prop.hard_max >= LIGHTING[command][0])
    return not needs_material(command) or any(slot.material for slot in obj.material_slots)


def state(context, command):
    space = view(context)
    if not space or space.shading.type != 'SOLID' or space.shading.color_type != 'VERTEX':
        return 'radio', False
    value = space.axismeld_vertex_blend if command in BLENDS else space.axismeld_vertex_lighting
    return 'radio', value == CHOICES[command][0]


def apply(context, command):
    from . import flat_viewport
    if not allowed(context, command):
        return {'CANCELLED'}
    space = context.space_data
    flat_viewport.reset(context)
    space.shading.type = 'SOLID'
    space.shading.color_type = 'VERTEX'
    if command in BLENDS:
        space.axismeld_vertex_blend = BLENDS[command][0]
    else:
        space.axismeld_vertex_lighting = LIGHTING[command][0]
    if not state(context, command)[1]:
        return {'CANCELLED'}
    flat_viewport.exit_bounds(space)
    context.area.tag_redraw()
    return {'FINISHED'}
