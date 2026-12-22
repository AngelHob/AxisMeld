# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya context menus; target identity and dispatch stay runtime-owned."""
COMPONENT_ROOT = 'context.components'
COMPONENT_HOTBOX = 'context.component_hotbox'
EMPTY_ROOT = 'context.empty'
UV_MASKS = {'context.components.uv.uv': 'uv', 'context.components.uv.shell': 'island'}
UV_CONVERSIONS = {
    'context.convert.uv.uv': 'to_uv',
    'context.convert.uv.perimeter': 'uv_perimeter',
    'context.convert_menu.uv_shell': 'shell',
}
UV_ROWS = {**UV_MASKS, **UV_CONVERSIONS}


def empty_menu(node):
    """Background RMB with no selection, in Maya's captured creation order."""
    return node(EMPTY_ROOT, 'menu', 'Empty Context', presentation='radial', children=(
        node(EMPTY_ROOT + '.select_all', 'command', 'Select All',
             command='selection.select_all', direction='S'),
        node(EMPTY_ROOT + '.complete_tool', 'disabled', 'Complete Tool', enabled=False,
             reason='Complete is available when the active creation preview has valid dimensions.', direction='N'),
    ))


def component_menu(node):
    children = [node(COMPONENT_ROOT + '.' + name, 'command', label,
                     command=command, direction=direction)
                for name, label, command, direction in (
                    ('edge', 'Edge', 'selection.edge_mode', 'N'),
                    ('vertex', 'Vertex', 'selection.vertex_mode', 'W'),
                    ('face', 'Face', 'selection.face_mode', 'S'),
                    ('object', 'Object Mode', 'mode.object', 'NE'))]
    children.append(node(COMPONENT_ROOT + '.vertex_face', 'command', 'Vertex Face',
                         command='selection.vertex_face_pick', direction='SW'))
    children.append(node(COMPONENT_ROOT + '.multi', 'command', 'Multi',
                         command='selection.multi_component', direction='SE'))
    children.insert(4, node(COMPONENT_ROOT + '.uv', 'menu', 'UV', direction='E',
                            presentation='radial', children=[
        node(identifier, 'command', label, command=identifier, direction=direction)
        for identifier, label, direction in (('context.components.uv.uv', 'UV', 'E'),
                                             ('context.components.uv.shell', 'UV Shell', 'S'))]))
    return node(COMPONENT_ROOT, 'menu', 'Active Mesh Components', children=children,
                presentation='radial')


# Maya 2026 dagMenuProc.mel:2618-2806; buildShaderMenus.mel:501-557.
# Only these fixed rows can dispatch. Source/target eligibility remains runtime-owned.
COMPONENT_MENU = 'context.component_menu'
COMPONENT_MENU_COMMANDS = {COMPONENT_MENU + '.' + suffix: command for suffix, command in (
    ('object', 'context.object_attributes'),
    ('select', 'context.select_target'),
    ('make_live', 'snap.live_target'),
    ('dg_traversal.nodes', 'context.modifier_links'),
    ('inputs.select_all', 'context.select_modifier_inputs'),
    ('inputs.enable_all', 'context.enable_modifier_inputs'),
    ('inputs.disable_all', 'context.disable_modifier_inputs'),
    ('outputs.select_all', 'context.select_modifier_outputs'),
    ('outputs.enable_all', 'context.enable_modifier_outputs'),
    ('outputs.disable_all', 'context.disable_modifier_outputs'),
    ('inputs.nodes', 'context.modifier_inputs'),
    ('outputs.nodes', 'context.modifier_outputs'),
    ('inputs.all', 'context.modifier_input_table'),
    ('outputs.all', 'context.modifier_output_table'),
    ('paint.select', 'selection.paint'),
    ('paint.3d', 'context.object.paint_3d'),
    ('paint.attributes', 'context.paint_color_attribute'),
    ('metadata.edit', 'context.mesh_attributes'),
    ('metadata.visualize', 'context.attribute_distribution'),
    ('metadata.stream.data', 'context.attribute_values'),
    ('actions.bounds', 'context.object.bounds'),
    ('uv_sets.linking', 'context.uv_links'),
    ('uv_sets.editor', 'context.uv_set_editor'),
    ('uv_sets.data', 'context.choose_uv_set'),
    ('color_sets.editor', 'context.color_editor'),
    ('color_sets.data', 'context.color_sets'),
    ('material_attributes', 'context.material_attributes'),
    ('scene_assembly.data', 'context.collection_instances'),
    ('assign_new_material.new', 'context.assign_new_material'),
    ('assign_new_material.plugins', 'context.assign_surface_material'),
    ('assign_favorite_material.data', 'context.assign_favorite_material'),
    ('assign_favorite_material.manage', 'context.material_favorites'),
    ('assign_existing_material.data', 'context.assign_existing_material'),
    ('select_all', 'selection.select_all'), ('deselect_all', 'selection.clear'),
    ('select_hierarchy', 'selection.hierarchy'), ('invert_selection', 'selection.invert'),
    ('select_similar', 'selection.similar'),
    ('select_similar.options', 'selection.similar.options'),
    ('actions.template', 'display.template'), ('actions.untemplate', 'display.untemplate'),
    ('actions.unparent', 'edit.unparent'),
)}
COMPONENT_MENU_COMMANDS.update({
    f'{COMPONENT_MENU}.time_editor.select_clip.{scope}.{match}':
        f'context.object.time_editor.select_clip.{scope}.{match}'
    for scope in ('include_parent', 'exclude_parent')
    for match in ('exact', 'all', 'any', 'none')
})
TARGET_SELECTION = frozenset({'context.select_target', 'selection.hierarchy'})
TARGET_COMMANDS = frozenset(command for command in COMPONENT_MENU_COMMANDS.values()
                            if command.startswith('context.') and command not in TARGET_SELECTION)
UNAVAILABLE_INDICATORS = {}


def target_provider(command):
    # The menu catalog is also built outside Blender. Import the operators only on demand.
    from . import (context_attributes, context_clips, context_colors, context_history, context_instances,
                   context_materials, context_metadata, context_object_actions, context_uv_links, context_uv_sets)
    return next((module for module in (context_attributes, context_clips, context_colors, context_history,
                                       context_instances, context_materials, context_metadata, context_object_actions,
                                       context_uv_links, context_uv_sets)
                 if command in module.COMMANDS), None)


def component_companion(node):
    """Screenshot's 22 main rows and seven visible group separators.

    The fixed companion rows only act on a checked selection or a captured object.
    Availability is resolved by the corresponding provider when opening the menu.
    """
    def row(suffix, label, reason='', *, options=False, checked=None):
        identifier = COMPONENT_MENU + '.' + suffix
        command = COMPONENT_MENU_COMMANDS.get(identifier, '')
        children = ()
        if options:
            children = (row(suffix + '.options', 'Options'),)
        item = node(identifier, 'command' if command else 'disabled', label,
                    command=command, enabled=bool(command), children=children,
                    reason=reason or ('' if command else 'Target-bound Maya operation not implemented'))
        if checked is not None:
            item.update(indicator='checkbox', checked=checked)
        return item

    def menu(suffix, label, children):
        return node(COMPONENT_MENU + '.' + suffix, 'menu', label,
                    presentation='list', children=children)

    def sep(suffix):
        return node(COMPONENT_MENU + '.separator_' + suffix, 'separator', '', enabled=False)

    # historyPopupFill.mel:248-262,367-377; dynamic node options need real node IDs.
    def history(suffix, label):
        return menu(suffix, label, (
            row(suffix+'.select_all', 'Select Visible Input Objects…' if suffix == 'inputs'
                else 'Select Visible Modifier Users…'),
            row(suffix+'.enable_all', 'Enable Input Modifiers in Viewport…' if suffix == 'inputs'
                else 'Enable Referencing Modifiers in Viewport…'),
            row(suffix+'.disable_all', 'Disable Input Modifiers in Viewport…' if suffix == 'inputs'
                else 'Disable Referencing Modifiers in Viewport…'), sep(suffix),
            row(suffix+'.nodes', 'Modifier Inputs…' if suffix == 'inputs' else 'Modifier Users…'),
            row(suffix+'.all', 'Full Modifier Stack…' if suffix == 'inputs' else 'All Direct Modifier Users…'),
        ))

    # dagMenuProc.mel:2153-2177. English labels checked in resources/MayaStrings.
    clips = menu('time_editor.select_clip', 'Select NLA Strips by Action Source', tuple(
        menu('time_editor.select_clip.'+parent, label, tuple(
            row('time_editor.select_clip.'+parent+'.'+match, 'Match '+word)
            for match, word in (('exact', 'Exact'), ('all', 'All'), ('any', 'Any'), ('none', 'None'))))
        for parent, label in (('exclude_parent', 'Exclude Parent Strips'), ('include_parent', 'Include Parent Strips'))))
    return node(
        COMPONENT_MENU, 'menu', 'Object Context', presentation='list', children=(
            row('object', 'Object...'), sep('object'),
            row('select', 'Select'),
            row('select_all', 'Select All', 'Select all in the current Blender selection domain'),
            row('deselect_all', 'Deselect All', 'Clear the current Blender selection domain'),
            row('select_hierarchy', 'Select Hierarchy'),
            row('invert_selection', 'Invert Selection', 'Invert the current Blender selection domain'), sep('selection'),
            row('select_similar', 'Select Similar', 'Add objects of the active type or choose a mesh component criterion',
                options=True), sep('similar'),
            row('make_live', 'Make Live'), sep('live'),
            menu('dg_traversal', 'DG Traversal', (row('dg_traversal.nodes', 'Direct Modifier Links…'),)),
            history('inputs', 'Inputs'), history('outputs', 'Outputs'),
            menu('paint', 'Paint', (row('paint.select', 'Paint Select'), row('paint.3d', '3D Paint (Texture Paint)'),
                                  row('paint.attributes', 'Vertex Paint Color Attribute…'))),
            menu('metadata', 'Metadata', (
                row('metadata.edit', 'Mesh Attributes…'),
                row('metadata.visualize', 'Attribute Sample Distribution…'),
                menu('metadata.stream', 'Inspect Mesh Attribute', (
                    row('metadata.stream.data', 'Browse Attribute Values…'),)),
            )),
            menu('actions', 'Actions', (
                row('actions.template', 'Template', 'Selected Object display only; no preselection commit'),
                row('actions.untemplate', 'Untemplate', 'Existing Object selection required; target identity checked before dispatch'),
                row('actions.unparent', 'Unparent', 'Blender Keep Transform on current Object selection only'),
                row('actions.bounds', 'Bounding Box'),
            )),
            menu('uv_sets', 'UV Sets', (row('uv_sets.linking', 'Inspect UV Links…'),
                row('uv_sets.editor', 'UV Set Editor'), sep('uv_sets'), row('uv_sets.data', 'Choose UV Set…'))),
            menu('color_sets', 'Color Sets', (row('color_sets.editor', 'Color Set Editor'),
                sep('color_sets'), row('color_sets.data', 'Choose Color Set…'))),
            menu('time_editor', 'Time Editor', (clips,)), sep('time_editor'),
            menu('scene_assembly', 'Scene Assembly', (row('scene_assembly.data', 'Select Referencing Collection Instances…'),)),
            sep('assembly'), row('material_attributes', 'Material Attributes...'),
            sep('material'),
            menu('assign_new_material', 'Assign New Material', (row('assign_new_material.new', 'New Material...'),
                row('assign_new_material.plugins', 'New from Surface Shader…'))),
            menu('assign_favorite_material', 'Assign Favorite Material',
                 (row('assign_favorite_material.data', 'Assign Session Favorite…'),
                  row('assign_favorite_material.manage', 'Manage Session Favorites…'))),
            menu('assign_existing_material', 'Assign Existing Material',
                 (row('assign_existing_material.data', 'Choose Scene Material…'),)),
        ))
