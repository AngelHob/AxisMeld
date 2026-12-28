# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bind trusted Blender commands to an independently captured Maya menu tree.

The operation registry describes capabilities, not Maya's visible hierarchy.
No command text from Maya or from a user profile is evaluated here.
"""
from hashlib import sha256

from . import muscle_entries
from . import asset_control_entries, bezier_hotbox, hotbox_generate, hotbox_uv
from .context_hotbox import COMPONENT_ROOT
from .context_modeling_hotbox import MODEL_ROOTS
from .creation_hotbox import CREATE_ROOT, PLACEMENT, PLACEMENT_HINT
from .object_modeling_hotbox import OBJECT_ROOT
from .panel_camera_entries import HINTS as PANEL_CAMERA_HINTS
from . import color_preview, mask_menu
from .tool_hotbox import TOOL_ROOTS
from . import edit_by_type, edit_keys, file_workflows, hotbox_files, hotbox_sets, maya_options, pane_renderer
from .modeling_mesh import FACE_MATERIAL_COMMANDS, SMOOTH_DISPLAY, VERTEX_BAKE
from .polygon_display_keys import POLYGON_COMMANDS, RESET as RESET_POLYGON
from .modeling_registry import SPECS
from .viewport_actions import (BOUNDS, BOUNDS_LABEL, CAMERA_ROWS, THIRDS, FRAME_CENTER, COMMANDS as PANEL_ACTIONS, COPY_PANEL, DETACH_PANEL, DRAG_NAVIGATION, LOOK_THROUGH,
                               ATTRIBUTES_HINT, IMAGE_ATTRIBUTES, IMAGE_HINT, IMAGE_ROWS,
                               PANE_ACTIONS, PANEL_LAYOUTS, PANEL_OBJECT_DIALOGS, PANEL_ROWS,
                               PANEL_STEREO, CYCLE_RIG, FLAT_MESH, FLAT_MESH_LABEL,
                               SELECTION_LABELS, SEQUENCE_TIME, VIEWPORT_HUD, VIEWPORT_HUD_LABEL,
                               SMOOTH_WIRE, SMOOTH_WIRE_LABEL, UNDOABLE_MOVEMENT, NO_SCENE_LIGHTS)
from .viewport_hud import COMMANDS as HUD_COMMANDS
from .workflows.workspaces import RETIRED_ROWS as RETIRED_WORKSPACES, WORKSPACE_MENU
from .window_preferences import BINDINGS as PREFERENCE_BINDINGS
from . import window_preview
from .menubar_actions import (ACTIONS, CREATE_BINDINGS, PANEL_BINDINGS, STEREO, STEREO_ACTIONS,
                              WINDOW_ADAPTERS, graph_option)
from .modeling_common import (ADAPTED_VIEWPORT_FILTERS, CAMERA_VISIBILITY, FILTER_REASON, ISOLATE_ACTIONS, ISOLATE_REASON,
                              ISOLATE_VIEW_REASON, VIEWPORT_FILTERS, VIEWPORT_SETTINGS)


# Reviewed explicitly; dictionary order is never a choice among different actions.
PREFERRED_BINDINGS = {
    'PrefixHierarchyNames': 'modify.prefix_hierarchy_names',
    'SearchAndReplaceNames': 'modify.search_replace_names',
    'SelectSimilar': 'selection.similar',
    'EnterConnectTool': 'tool.mesh_connect',
    'PolyCreaseTool': 'tool.mesh_crease',
    'UnsmoothPolygon': 'mesh.object_unsmooth',
    'SplitMeshWithProjectedCurve': 'mesh.split_projected_copy',
    'PolyRemesh': 'mesh.remesh_surface',
    'FlipTriangleEdge': 'mesh.flip_triangle_edge',
    'DetachComponent': 'mesh.detach_components',
    'DeletePolyElements': 'mesh.delete_edge_vertex',
    'SeparatePolygon': 'mesh.separate_shells',
    'OpenCloseSurfaces': 'surface.choose_open_close',
    'FillHole': 'mesh.fill_holes',
    'ReducePolygon': 'mesh.reduce_modifier',
    'SmoothPolygon': 'mesh.subdivision_modifier',
    'PolyExtrude': 'mesh.extrude_region',
    'PolyMerge': 'mesh.merge_distance',
    'ConnectComponents': 'mesh.connect_path',
    'AveragePolygonNormals': 'normals.average_custom',
    'PolygonNormalEditTool': 'normals.rotate',
    'SetVertexNormal': 'normals.set_vector',
    'TransferAttributes': 'mesh.transfer_attributes',
    'CleanupPolygon': 'mesh.cleanup_selection',
}
UNAVAILABLE_BINDINGS = {}
CORE_BINDINGS = {
    'ViewImage': ('file.view_image', 'Preview one image in the built-in player'),
    'ViewSequence': ('file.view_sequence', 'Play numbered images from the chosen file to the first gap'),
    'CreatePolygonSVG': ('file.import_svg', 'Use the registered SVG curve importer or Grease Pencil file selector'),
    'OpenScene': ('file.open', 'Blender native Open file selector; confirms explicitly'),
    'SaveSceneAs': ('file.save_as', 'Blender native Save As file selector; confirms explicitly'),
    'SelectAll': ('selection.select_all', ''),
    'SelectVertexMask': ('selection.vertex_mode', ''),
    'SelectEdgeMask': ('selection.edge_mode', ''),
    'SelectFacetMask': ('selection.face_mode', ''),
    'SelectNone': ('selection.clear', 'Deselect eligible objects, components or control points in the source viewport'),
    'SelectToggleMode': ('selection.toggle_component', 'Toggle Object and Edit modes on the active mesh, curve, surface or lattice'),
    'GrowPolygonSelectionRegion': ('selection.grow', 'Grow across mesh elements or curve and surface control points'),
    'ShrinkPolygonSelectionRegion': ('selection.shrink', 'Shrink across mesh elements or curve and surface control points'),
    'MoveTool': ('transform.move', ''),
    'RotateTool': ('transform.rotate', ''),
    'ScaleTool': ('transform.scale', ''),
    'SelectTool': ('tool.select', ''),
    'DisplayWireframe': ('view.wireframe', 'Blender Wireframe viewport'),
    'FrameAll': ('view.frame_all', 'Frame the source Blender viewport'),
    'FrameSelectedWithoutChildren': ('view.focus_selected', 'Frame selected items in the source viewport'),
    **{'CreatePolygon' + name.title(): (
        'mesh.create_' + name,
        PLACEMENT_HINT if 'mesh.create_' + name in PLACEMENT else
        'Create a Blender primitive at the 3D Cursor with Blender dimensions, topology and mode rules')
       for name in ('sphere', 'cube', 'cylinder', 'cone', 'torus', 'plane', 'disc')},
}
PATH_BINDINGS = {
    ('pane.view', ('View', 'View Sequence Time')):
        (SEQUENCE_TIME, PANEL_ACTIONS[SEQUENCE_TIME][2]),
    ('pane.view', ('View', 'Camera Settings', 'Undoable Movement')):
        (UNDOABLE_MOVEMENT, PANEL_ACTIONS[UNDOABLE_MOVEMENT][2]),
    **{('pane.view', ('View', 'Camera Tools', label)):
       (key, 'Drag with the left mouse button. Q switches to selection. Esc exits')
       for key, label in DRAG_NAVIGATION.items()},
    **{('pane.view', ('View', 'Image Plane', label)):
       (key, ATTRIBUTES_HINT if key == IMAGE_ATTRIBUTES else IMAGE_HINT)
       for key, (_, label) in IMAGE_ROWS.items()},
    ('pane.view', ('View', 'Camera Attribute Editor...')):
        ('view.camera_attribute_editor', 'Show the data of this viewport camera without changing selection.'),
    **{('pane.view', ('View', 'Camera Tools', label)):
       (key, 'Release the hotbox key to navigate. Esc restores the view. Enter confirms.')
       for label, key in (('Fly Tool', 'view.fly'), ('Walk Tool', 'view.walk'))},
    **{('pane.' + path[0].lower(), path): (key, reason)
       for key, (_, path, reason) in PANEL_ACTIONS.items() if key != NO_SCENE_LIGHTS},
    ('pane.lighting', ('Lighting', 'Use No Lights')):
        (NO_SCENE_LIGHTS, PANEL_ACTIONS[NO_SCENE_LIGHTS][2]),
    **{('pane.view', ('View', 'Predefined Bookmarks', label)):
       ('view.' + action, 'Use the existing AxisMeld perspective or orthographic view preset.')
       for label, action in (('Perspective', 'perspective'), ('Front', 'front'), ('Top', 'top'),
                             ('Right Side', 'side'), ('Left Side', 'left'), ('Back', 'back'), ('Bottom', 'bottom'))},
    **{('common.display', ('Display', 'Heads Up Display', label)): (key, reason)
       for key, (label, _, reason) in HUD_COMMANDS.items()},
    ('pane.show', ('Show', 'Isolate Select', 'View Selected')):
        ('display.isolate', ISOLATE_VIEW_REASON),
    **{('pane.show', ('Show', 'Isolate Select', label)): (command, ISOLATE_REASON)
       for command, label in ISOLATE_ACTIONS.values()},
    **{('pane.show', ('Show', 'Viewport', label) if attribute else ('Show', label)):
       ('display.viewport_' + action.lower(), FILTER_REASON)
       for action, (label, attribute) in VIEWPORT_FILTERS.items()
       if action != 'CURVE' and action not in ADAPTED_VIEWPORT_FILTERS},
    ('pane.shading', ('Shading', 'Smooth Shade All')):
        ('view.shaded', 'Blender Solid viewport; uses Blender object shading'),
    ('pane.shading', ('Shading', 'Wireframe on Shaded')):
        ('display.wire_overlay', 'Toggle the wire overlay on shaded surfaces in this viewport.'),
    ('pane.shading', ('Shading', 'X-Ray')):
        ('display.xray', 'Toggle X-Ray for the current Solid or Wireframe mode.'),
    ('pane.shading', ('Shading', 'Backface Culling')):
        ('display.backface_culling', 'Toggle backface culling in Solid mode.'),
}

# Filled from the trusted reference during construction. The runtime uses these
# to show only real Maya state affordances and to keep adaptation reasons visible.
# Captured Maya rows are usually plain. The exceptions below control real, reversible
# session or viewport state that would otherwise have no visible feedback.
_VIEWPORT_ADAPTATIONS = {
    ('maya.pane.show.viewport.' + suffix, ('Show', 'Viewport', original)): action
    for action, (suffix, original, _, _) in ADAPTED_VIEWPORT_FILTERS.items()
}
_VIEWPORT_SETTINGS = {
    ('maya.pane.show.viewport.' + suffix, ('Show', 'Viewport', source)): (command, label)
    for suffix, (source, command, label, _) in VIEWPORT_SETTINGS.items()
}
LIVE_INDICATORS = {
    'modify.snapshots': '',
    'generate.preset_blending': '',
    'modify.rigid_bodies': '',
    'modify.dynamic_constraints': '',
    'modify.expressions': '',
    'modify.fluids': '',
    'modify.nucleuses': '',
    'modify.nrigids': '',
    'modify.nparticles': '',
    'modify.ncloths': '',
    'modify.particles': '',
    # Selection-scoped review dialogs do not represent a scene-wide on/off switch.
    'modify.constraints': '',
    'modify.ik_solvers': '',
    'color.display_active': 'checkbox',
    **{key: 'radio' for key in color_preview.CHOICES},
    VIEWPORT_HUD: 'checkbox',
    SEQUENCE_TIME: 'checkbox',
    'display.origins': 'checkbox',
    'display.handle_visibility': 'checkbox',
    **{'display.viewport_' + key.lower(): 'checkbox' for key in ADAPTED_VIEWPORT_FILTERS},
    'display.bone_names': 'checkbox',
    'display.surface_hulls': 'checkbox',
    'display.surface_origin': 'checkbox',
    'display.surface_cvs': 'checkbox',
    'display.subdiv_hull': 'radio',
    'display.subdiv_rough': 'radio',
    'display.subdiv_medium': 'radio',
    'display.subdiv_fine': 'radio',
    'display.lattice_points': 'checkbox',
    'display.surface_cage_only': 'checkbox',
    'surface.evaluate_stitch': 'checkbox',
    'display.keep_wire': 'checkbox',
    'display.keep_hard_edges': 'checkbox',
    'display.keep_vertices': 'checkbox',
    'display.subdiv_cage_points': 'checkbox',
    'display.subdiv_cage_edges': 'checkbox',
    'display.subdiv_cage_centers': 'checkbox',
    'display.hole_faces': 'checkbox',
    'display.surface_edit_points': 'checkbox',
    'display.surface_patch_centers': 'checkbox',
    'display.lattice_shape': 'checkbox',
    'display.highlight_affected': 'checkbox',
    'display.transform_center': 'checkbox',
    'display.fast_interaction': 'checkbox',
    **{key: 'checkbox' for key in POLYGON_COMMANDS if key != RESET_POLYGON},
    **{'transform.default_manipulator_' + choice: 'radio'
       for choice in ('none', 'move', 'rotate', 'scale', 'transform')},
    'snap.live_target': 'checkbox',
    'mesh.primitive_interactive': 'checkbox',
    'mesh.primitive_exit': 'checkbox',
    'surface.primitive_interactive': 'checkbox',
    'surface.primitive_exit': 'checkbox',
    'display.viewport_curve': 'checkbox',
}
MAYA_ROW_INDICATORS = {}
MAYA_ADAPTATION_REASONS = {}
MAYA_ROW_IDS = set()
# Normalized list ID -> (direct menu, original menubar row ID, body command).
MAYA_SHELF_ROWS = {}
# Option cell -> (normalized body row, original option ID, exact option command).
# Keep this separate from the body-only repeat and tear-off sources.
MAYA_SHELF_OPTIONS = {}
# Preserve the captured identity when an adapted command gets a stable runtime ID.
# Shared across surfaces for reporting only, never used as permission to dispatch.
MAYA_SOURCE_ROWS = {}


def _walk(nodes):
    for entry in nodes:
        yield entry
        yield from _walk(entry['children'])


_LIGHT_MENU = 'maya.modeling.mesh_display.color_material_channel'
_STUDIO_CHOICE = _LIGHT_MENU + '.studio'
_BAKE_MENU = 'maya.modeling.mesh_display.assign_existing_set'
_BAKE_CHOICE = _BAKE_MENU + '.choose'
_CONTROLS = 'maya.common.modify.asset.axismeld_controls'
_ASSET_MENU = 'maya.common.modify.asset.advanced_assets.set_current_asset'
_ASSET_CHOICE = _ASSET_MENU + '.choose'


_STROKE_PREVIEWS = {
    'maya.common.display.rendering.stroke_display_quality.' + level: 'display.stroke_display_quality.' + level
    for level in ('0', '25', '50', '75', '100', 'custom')
}


# Explicit boundaries for the first interactive release. Keep these visible
# with actionable explanations, without offering destructive substitutes.
HELD_MENU_ROWS = {
    'maya.modeling.deform.muscle.caching.delete_per_point_skin_jiggle_cache':
        'Blender has no separate per-point skin jiggle cache. Clearing the bake would affect other frames.',
    'maya.modeling.deform.muscle.muscles_bones.delete_muscle_jiggle_cache':
        'Blender has no separate muscle jiggle cache. The full simulation cache is preserved.',
    'maya.modeling.deform.muscle.skin_setup.auto_fix_invalid_sticky_bind_points':
        'Surface Deform cannot repair individual bind points without rebinding the entire mesh.',
    'maya.modeling.deform.muscle.skin_setup.re_initialize_setup_data_on_muscle_system':
        'Blender Surface Deform has no muscle smoothing or relaxation data to reinitialize.',
    'maya.common.windows.animation_editors.motionmaker_editor':
        'MotionMaker needs the Maya plug-in and its local motion model. Blender does not include them.',
}


def _binding(reference, root_id, candidates):
    identity = reference.get('maya_command', '')
    if (root_id == 'common.display' and not identity and reference.get('kind') == 'item' and
            not reference.get('children') and not reference.get('indicator') and not reference.get('options')):
        preview = _STROKE_PREVIEWS.get(reference.get('id'))
        if preview:
            return preview, SPECS[preview].difference
    if (root_id == 'common.modify' and reference.get('kind') == 'item' and not reference.get('children') and
            reference.get('id') == 'maya.common.modify.convert.convert_xgen_primitives_to_polygons' and
            reference.get('maya_command') == '' and tuple(reference.get('path', ())) ==
            ('Modify', 'Convert', 'Convert XGen Primitives to Polygons')):
        return 'object.hair_to_polygons', SPECS['object.hair_to_polygons'].difference
    if (root_id == 'common.modify' and reference.get('id') == _CONTROLS and
            reference.get('kind') == 'item' and not identity and not reference.get('children')):
        return 'asset.controls', SPECS['asset.controls'].difference
    if (root_id == 'common.modify' and reference.get('id') == _ASSET_CHOICE and
            reference.get('kind') == 'item' and not identity and not reference.get('children')):
        return 'asset.choose_current', SPECS['asset.choose_current'].difference
    if (root_id == 'modeling.mesh_display' and reference.get('id') == _STUDIO_CHOICE and
            reference.get('kind') == 'item' and not identity and not reference.get('children')):
        return 'color.lighting_diffuse', SPECS['color.lighting_diffuse'].difference
    if (root_id == 'modeling.mesh_display' and reference.get('id') == _BAKE_CHOICE and
            reference.get('kind') == 'item' and not identity and not reference.get('children')):
        return 'color.bake_set_assign', SPECS['color.bake_set_assign'].difference
    if (root_id == 'menubar.mash' and identity == 'AddMashJiggleDeformer' and
            reference.get('id') == 'maya.menubar.mash.utilities.create_jiggle_deformer' and
            reference.get('kind') == 'item' and not reference.get('children')):
        return 'deform.jiggle', SPECS['deform.jiggle'].difference
    if root_id == 'modeling.deform':
        command = muscle_entries.binding(reference)
        if command:
            return command, SPECS[command].difference
    if (root_id == 'modeling.deform' and identity == 'PoseEditor' and
            reference.get('id') == 'maya.modeling.deform.pose_space_deformation.pose_editor' and
            reference.get('kind') == 'item' and not reference.get('children')):
        return 'deform.pose_correction', SPECS['deform.pose_correction'].difference
    if identity in {'LockCurveLength', 'UnlockCurveLength'}:
        suffix = 'lock_length' if identity == 'LockCurveLength' else 'unlock_length'
        if (root_id != 'modeling.curves' or reference.get('kind') != 'item' or
                reference.get('id') != 'maya.modeling.curves.' + suffix):
            return '', 'Maya command adapter not implemented'
        command = 'curve.' + suffix
        return command, SPECS[command].difference
    if (root_id == 'common.create' and reference.get('kind') == 'item' and
            reference.get('maya_command') == '' and not reference.get('children')):
        for suffix, label in (('assembly_definition', 'Assembly Definition...'),
                              ('assembly_reference', 'Assembly Reference...')):
            if (reference.get('id') == 'maya.common.create.scene_assembly.' + suffix and
                    tuple(reference.get('path', ())) == ('Create', 'Scene Assembly', label)):
                return 'object.' + suffix, SPECS['object.' + suffix].difference
    if (root_id == 'common.create' and reference.get('id') == 'maya.common.create.sweep_mesh' and
            reference.get('kind') == 'item' and reference.get('maya_command') == '' and
            tuple(reference.get('path', ())) == ('Create', 'Sweep Mesh')):
        return 'curve.sweep_copy', SPECS['curve.sweep_copy'].difference
    if (root_id == 'common.display' and reference.get('kind') == 'item' and
            reference.get('id') == 'maya.common.display.rendering.camera_light_manipulator.select_camera_or_light' and
            reference.get('maya_command') == '' and tuple(reference.get('path', ())) ==
            ('Display', 'Rendering', 'Camera/Light Manipulator', 'Select Camera or Light')):
        return 'display.camera_light_controls', SPECS['display.camera_light_controls'].difference
    if (root_id == 'common.display' and reference.get('kind') == 'item' and
            reference.get('id') == 'maya.common.display.animation.highlight_affected' and
            reference.get('maya_command') == '' and tuple(reference.get('path', ())) ==
            ('Display', 'Animation', 'Highlight Affected')):
        return 'display.highlight_affected', SPECS['display.highlight_affected'].difference
    selection_set = hotbox_sets.BINDINGS.get((root_id, reference.get('id'), identity))
    if selection_set:
        return selection_set
    if root_id == 'common.edit':
        key_entry = edit_keys.BINDINGS.get((reference.get('id'), identity))
        if key_entry:
            return key_entry
        delete_entry = edit_by_type.BINDINGS.get((reference.get('id'), identity))
        if delete_entry:
            return delete_entry
    if root_id == 'common.file':
        file_entry = file_workflows.BINDINGS.get((reference.get('id'), identity))
        if file_entry is not None:
            return file_entry
    if root_id == 'common.windows':
        pair = reference.get('id'), identity
        if pair == (window_preview.ROW, 'PlayblastWindow'):
            return window_preview.BINDINGS[pair]
        destination = PREFERENCE_BINDINGS.get(pair)
        if destination:
            return destination
    if identity == 'SnapPointToPoint' and candidates.get(identity) != ['snap.point_to_point']:
        return '', 'Point to Point requires a whole-object translation adapter'
    if identity in {'Snap2PointsTo2Points', 'Snap3PointsTo3Points'}:
        expected = 'snap.two_points' if identity == 'Snap2PointsTo2Points' else 'snap.three_points'
        if candidates.get(identity) != [expected]:
            return '', 'Point pairs require a confirmed whole-object alignment'
    if identity == 'DuplicateSpecial' and candidates.get(identity) != ['edit.duplicate_special']:
        return '', 'Duplicate Special requires an explicit copy or instance adapter'
    if identity in UNAVAILABLE_BINDINGS:
        return '', UNAVAILABLE_BINDINGS[identity]
    if identity in PREFERRED_BINDINGS:
        command = PREFERRED_BINDINGS[identity]
    elif identity in CORE_BINDINGS:
        return CORE_BINDINGS[identity]
    elif (root_id, tuple(reference.get('path', ()))) in PATH_BINDINGS:
        return PATH_BINDINGS[root_id, tuple(reference['path'])]
    elif len(candidates.get(identity, ())) == 1:
        command = candidates[identity][0]
    elif identity and candidates.get(identity):
        return '', 'Maya command has multiple Blender adaptations; no implicit default'
    else:
        return '', HELD_MENU_ROWS.get(reference.get('id'), 'Maya command adapter not implemented')
    spec = SPECS[command]
    return command, spec.difference or 'Uses Blender operation semantics'


# The two Maya commands use one Blender setting. Keep both names in menu search.
def _preview_menu():
    # The legacy subdivision group is absent from the default Maya workspace.
    # Place the four independently mapped preview levels together in Display.
    from .modeling_mesh import SUBDIV_COMPONENTS, SUBDIV_SMOOTHNESS
    prefix = 'axismeld.common.display.subdivision_preview'
    path = ('Display', 'Subdivision Preview')
    entries = tuple(dict(id=prefix + '.' + key.removeprefix('display.subdiv_'),
                         kind='item', label=label, path=(*path, label),
                         maya_command=rtc, indicator='checkbox', children=())
                    for key, (_, label, rtc) in SUBDIV_COMPONENTS.items())
    entries += tuple(dict(id=prefix + '.' + key.split('.')[-1], kind='item', label=label,
                         path=(*path, label), maya_command=rtc, indicator='radio', children=())
                    for key, (_, label, rtc) in SUBDIV_SMOOTHNESS.items())
    return dict(id=prefix, kind='menu', label=path[-1], path=path,
                maya_command='', indicator='', children=entries)


def visible_children(reference):
    children = reference.get('children', ())
    if reference.get('id') == 'common.file':
        return file_workflows.visible_file_rows(children)
    if reference.get('id') == 'modeling.mesh_tools':
        return tuple(child for child in children if child['id'] != 'maya.modeling.mesh_tools.sculpting_tools')
    if reference.get('id') == WORKSPACE_MENU:
        return tuple(child for child in children if child['id'] not in RETIRED_WORKSPACES)
    if reference.get('id') == 'modeling.generate':
        return tuple(child for child in children if child['id'] not in {
            'maya.modeling.generate.cloud_services',
            'maya.modeling.generate.character_generator',
            'maya.modeling.generate.recap',
        })
    if reference.get('id') == 'maya.menubar.help.services_and_support':
        return tuple(child for child in children
                     if child['id'] != 'maya.menubar.help.services_and_support.autodesk_account')
    if (reference.get('id') == _LIGHT_MENU and reference.get('kind') == 'menu' and
            not any(row['id'] == _STUDIO_CHOICE for row in children)):
        label = SPECS['color.lighting_diffuse'].label
        return (*children, dict(id=_STUDIO_CHOICE, kind='item', label=label,
                                path=(*reference['path'], label), maya_command='',
                                indicator='radio', children=()))
    if reference.get('id') == 'maya.common.select.all_by_type':
        from .selection_by_type import unique_type_rows
        return unique_type_rows(children, SPECS)
    if reference.get('id') == 'menubar.rendering.stereo' and len(children) == 12:
        # Maya's plugin initialized the entire menu twice at capture time. Preserve
        # source rows and only project once while the two groups remain identical.
        def content(node):
            return ({k: v for k, v in node.items() if k not in {'id', 'children'}},
                    tuple(content(child) for child in node.get('children', ())))

        if all(content(left) == content(right) for left, right in zip(children[:6], children[6:])):
            return children[:6]
    if reference.get('id') == 'maya.common.display.heads_up_display':
        # XGen was present only in the top menu capture. Share its fixed checkbox.
        xgen = 'maya.common.display.heads_up_display.xgen_info'
        if not any(row['id'] == xgen for row in children):
            from .menubar_reference import REFERENCE_MENUS as menubar
            item = next((row for root in menubar if root['id'] == 'common.display'
                         for menu in root['children'] if menu['id'] == reference['id']
                         for row in menu['children'] if row['id'] == xgen), None)
            if item:
                index = next((i + 1 for i, row in enumerate(children)
                              if row['id'] == 'maya.common.display.heads_up_display.viewport_renderer'),
                             len(children))
                children = (*children[:index], item, *children[index:])
        if any(row['id'] == 'axismeld.display.hud_pick_order' for row in children):
            return children
        # Both menu builders consume this local extension. Keep the Maya capture unchanged.
        title = HUD_COMMANDS['display.hud_pick_order'][1]
        row = dict(id='axismeld.display.hud_pick_order', kind='item', label=title,
                   path=('Display', 'Heads Up Display', title), maya_command='',
                   indicator='checkbox', children=())
        after = next((i + 1 for i, child in enumerate(children)
                      if child['id'] == 'maya.common.display.heads_up_display.select_details'), len(children))
        return (*children[:after], row, *children[after:])
    if (reference.get('id') == 'maya.common.modify.asset' and reference.get('kind') == 'menu' and
            not any(row.get('id') == _CONTROLS for row in children)):
        label = SPECS['asset.controls'].label
        pos = next((i for i, row in enumerate(children) if row.get('maya_command') == 'PublishAttributes'),
                   len(children))
        return (*children[:pos], dict(id=_CONTROLS, kind='item', label=label, indicator='',
                                      path=(*reference['path'], label), maya_command='', children=()),
                *children[pos:])
    if (reference.get('id') == _ASSET_MENU and reference.get('kind') == 'menu' and
            len(children) == 1 and children[0].get('maya_command') == 'ClearCurrentContainer'):
        # Never turn the names in a .blend into executable commands in the menu.
        label = SPECS['asset.choose_current'].label
        return (*children, dict(id=_ASSET_CHOICE, kind='item', label=label,
                                path=(*reference['path'], label), maya_command='',
                                indicator='radio', children=()))
    if (reference.get('id') == _BAKE_MENU and reference.get('kind') == 'menu' and
            not children and not reference.get('maya_command')):
        # Only the dialog reads the scene. The menu carries a single fixed action.
        label = SPECS['color.bake_set_assign'].label
        return (dict(id=_BAKE_CHOICE, kind='item', label=label, path=(*reference['path'], label),
                     maya_command='', indicator='', children=()),)
    if reference.get('id') == 'modeling.deform' and not any(
            row['id'] == muscle_entries.ROOT for row in children):
        from .menubar_reference import REFERENCE_MENUS as menubar
        source = next((row for root in menubar if root['id'] == 'modeling.deform'
                       for row in root['children'] if row['id'] == muscle_entries.ROOT), None)
        branch = muscle_entries.hotbox_branch(source) if source else None
        if branch:
            anchor = 'maya.modeling.deform.pose_space_deformation'
            index = next((i + 1 for i, row in enumerate(children) if row['id'] == anchor), len(children))
            children = (*children[:index], branch, *children[index:])
    if reference.get('id') == 'modeling.deform' and not any(
            row.get('maya_command') == 'CurveWarp' for row in children):
        # Maya adds this plug-in row dynamically. Use the captured top menu identity.
        from .menubar_reference import REFERENCE_MENUS as menubar
        warp = next((row for root in menubar if root['id'] == 'modeling.deform'
                     for row in root['children'] if row['id'] == 'maya.modeling.deform.curve_warp'), None)
        if warp:
            index = next((i for i, row in enumerate(children)
                          if row['id'] == 'maya.modeling.deform.delta_mush'), len(children))
            return (*children[:index], warp, *children[index:])
    if reference.get('id') == 'maya.pane.panels.stereo' and any(
            row['id'] == 'maya.pane.panels.stereo.create_stereo_layer' for row in children):
        preview_id = PANEL_ROWS['panel.stereo_eye_preview']
        if not any(row['id'] == preview_id for row in children):
            label = ACTIONS['window.stereo_eye_preview']['label']
            return (*children, dict(id=preview_id, kind='item', label=label, path=(*reference['path'], label),
                                    maya_command='', indicator='', children=()))
    if reference.get('id') == 'common.create':
        # The hotbox capture may contain an empty dynamic placeholder. Use the same
        # fixed entries as the top menu, without replacing populated plug-in rows.
        assembly_id = 'maya.common.create.scene_assembly'
        slot = next((i for i, row in enumerate(children) if row['id'] == assembly_id), None)
        if slot is None or (children[slot].get('kind') == 'menu' and not children[slot].get('children')):
            from .menubar_reference import REFERENCE_MENUS as menubar
            assembly = next((row for root in menubar if root['id'] == 'common.create'
                             for row in root['children'] if row['id'] == assembly_id), None)
            if assembly and assembly.get('children'):
                if slot is None:
                    slot = next((i for i, row in enumerate(children) if row['id'] == 'maya.common.create.asset'),
                                len(children))
                    children = (*children[:slot], assembly, *children[slot:])
                else:
                    children = (*children[:slot], assembly, *children[slot + 1:])
    if reference.get('id') == 'common.create' and not any(
            row['id'] == 'maya.common.create.sweep_mesh' for row in children):
        # The hotbox capture omits this row. Reuse the menubar entry including its option box.
        from .menubar_reference import REFERENCE_MENUS as menubar
        sweep = next((row for root in menubar if root['id'] == 'common.create'
                      for row in root['children'] if row['id'] == 'maya.common.create.sweep_mesh'), None)
        if sweep:
            index = next((i for i, row in enumerate(children)
                          if row['id'] == 'maya.common.create.polygon_type'), len(children))
            return (*children[:index], sweep, *children[index:])
    if reference.get('id') in {'maya.common.display.hide', 'maya.common.display.show'}:
        verb = reference['id'].rsplit('.', 1)[-1]
        command = verb.title() + 'SubdivSurfaces'
        if not any(child.get('maya_command') == command for child in children):
            label = SPECS['display.' + verb + '_subdiv_previews'].label
            item = dict(id='axismeld.common.display.' + verb + '.subdivision_preview',
                        kind='item', label=label, path=(*reference['path'], label),
                        maya_command=command, indicator='', children=())
            index = next((i for i, child in enumerate(children)
                          if child['id'].endswith('.construction_planes')), len(children))
            return (*children[:index], item, *children[index:])
    if reference.get('id') == 'common.display':
        index = next((i for i, child in enumerate(children) if child['id'] == 'maya.common.display.animation'),
                     len(children))
        return (*children[:index], _preview_menu(), *children[index:])
    if not any(child.get('maya_command') == 'ToggleRotationPivots' for child in children):
        return children
    return tuple(child for child in children if child.get('maya_command') != 'ToggleScalePivots')


# The label must describe the result actually produced by the Blender operation.
ADAPTED_LABELS = frozenset({
    'selection.loaded_brushes',
    'modify.snapshots',
    'modify.paint_spheres',
    'deform.ml_deformer',
    'display.paint_effects_mesh_display',
    'display.stroke_display_quality.0',
    'display.stroke_display_quality.25',
    'display.stroke_display_quality.50',
    'display.stroke_display_quality.75',
    'display.stroke_display_quality.100',
    'display.stroke_display_quality.custom',
    'modify.rigid_bodies',
    'modify.dynamic_constraints',
    'display.hide_stroke_control_curves',
    'display.hide_stroke_path_curves',
    'display.show_stroke_control_curves',
    'display.show_stroke_path_curves',
    'modify.expressions',
    'modify.nucleuses', 'modify.nrigids', 'modify.nparticles', 'modify.fluids', 'modify.ncloths', 'modify.particles',
    *muscle_entries.ICONS,
    *asset_control_entries.ICONS,
    'modify.constraints', 'modify.ik_solvers', 'deform.sculpt', 'deform.wrinkle',
    'deform.prune_cluster', 'deform.prune_lattice', 'deform.prune_sculpt', 'deform.prune_wire',
    'deform.jiggle_cache', 'deform.jiggle_cache_attributes',
    'deform.pose_correction', 'deform.pose_interpolator', 'deform.jiggle', 'deform.paint_jiggle',
    'display.object_color_preview', 'display.restore_material_color',
    'object.assembly_definition', 'object.assembly_reference', 'display.joint_size',
    'display.ik_handle_size', 'display.ik_joint_size',
    'display.cut_slider',
    'transform.type_layout',
    'modify.paint_color_attribute',
    *VERTEX_BAKE, 'color.key_selected',
    *CAMERA_VISIBILITY,
    *color_preview.CHOICES,
    'curve.lock_length', 'curve.unlock_length',
    'display.camera_light_controls', 'display.highlight_affected',
    'selection.visible_bones', 'selection.ik_targets', 'display.bone_names',
    'object.create_ambient_light', 'object.create_volume_light',
    'object.volume_sphere', 'object.volume_cube', 'object.volume_cone',
    'display.hide_rigid_constraints', 'display.show_rigid_constraints',
    'display.hide_particle_emitters', 'display.show_particle_emitters',
    'display.hide_fluid_domains', 'display.show_fluid_domains',
    'display.hide_cloth_objects', 'display.show_cloth_objects',
    'selection.collision_meshes', 'display.hide_collision_meshes', 'display.show_collision_meshes',
    'display.hide_hair_curves', 'display.show_hair_curves',
    'selection.grease_pencil_objects', 'display.hide_grease_pencil_objects', 'display.show_grease_pencil_objects',
    'display.hide_ik_targets', 'display.show_ik_targets',
    'display.hide_kinematics', 'display.show_kinematics',
    'display.hide_sphere_cast_controls', 'display.show_sphere_cast_controls',
    'display.hide_skin_rigs', 'display.show_skin_rigs',
    'display.hide_bone_controls', 'display.show_bone_controls',
    'display.hide_texture_controls', 'display.show_texture_controls',
    'object.nparticle_to_polygons', 'object.hair_to_polygons',
    'object.fluid_to_polygons', 'object.create_illustrator',
    'object.type_to_curves', 'object.displacement_to_polygons', 'object.displacement_to_polygons_with_history',
    'object.strokes_to_mesh', 'object.strokes_to_curves', 'object.strokes_to_nurbs',
    'selection.fluid_domains', 'selection.particle_emitters', 'selection.rigid_bodies',
    'selection.rigid_constraints', 'selection.cloth_objects', 'selection.attached_hair',
    'display.hide_attached_hair', 'display.show_attached_hair',
    'transform.align_tool', 'mesh.conform', 'mesh.flip', 'mesh.paint_transfer_attributes',
    'curve.sweep_copy',
    *FACE_MATERIAL_COMMANDS,
    'snap.live_target', 'display.surface_hulls', 'display.surface_cvs', 'display.lattice_points',
    'display.transform_center', 'selection.hook_targets', 'selection.sphere_cast_targets', 'mesh.crease_set_weight',
    'display.hide_type_armature', 'display.show_type_armature',
    'display.fast_interaction', 'curve.intersect_poly', 'curve.cut_poly', 'surface.boundary_linear',
    'mesh.make_hole_copy', 'color.select_shared_instances', 'object.generate_lods', 'transform.bake_pivot',
    'deform.cluster_curve', 'display.surface_origin',
    'display.surface_cage_only',
    'color.link_preview',
    'transform.reset_d_pivot',
    'surface.evaluate_stitch', 'deform.tension_copy', 'deform.wire_holder',
    'deform.display_input_wire', 'deform.hide_input_wire',
    'deform.shape_mask_groups', 'deform.bake_topology_targets',
    'deform.rigid_translation_copy', 'deform.wire_parent', 'deform.wire_falloff',
    'deform.shrinkwrap_inner', 'deform.shrinkwrap_inner_clear',
    'surface.circular_fillet', 'surface.freeform_fillet', 'surface.fillet_blend',
    'surface.round_seam', 'display.attribute_samples',
    'surface.edit_handles', 'surface.sculpt_mesh_copy',
    'surface.break_tangent', 'surface.smooth_tangent', 'curve.cv_hardness',
    'surface.project_curve', 'curve.offset_on_surface', 'curve.extend_on_surface', 'surface.trim',
    'surface.untrim', 'deform.import_weights', 'deform.export_weights',
    'surface.from_subdiv', 'deform.wrap_add_influence', 'deform.wrap_remove_influence',
    'modify.pause_modifiers', 'modify.resume_modifiers',
    'selection.curve_point', 'selection.edit_point', 'selection.surface_point',
    'selection.isoparm', 'display.hide_position_markers', 'display.show_position_markers',
    'deform.add_tweak', 'surface.subdiv_copy',
    'display.keep_wire', 'display.keep_hard_edges', 'display.keep_vertices',
    'display.custom_nurbs', 'deform.wire_reference', 'deform.wire_reset', 'deform.wire_detach',
    'display.selection_handles', 'display.hide_subdiv_previews', 'display.show_subdiv_previews',
    'display.subdiv_cage_points', 'display.subdiv_cage_edges', 'display.subdiv_cage_centers',
    'display.hole_faces',
    'display.subdiv_hull', 'display.subdiv_rough', 'display.subdiv_medium', 'display.subdiv_fine',
    'mesh.object_unsmooth', 'mesh.split_projected_copy',
    'mesh.transform_components',
    'mesh.retopologize_copy', 'mesh.wedge_face', 'mesh.transfer_vertex_order', 'mesh.reorder_vertices',
    'mesh.create_spherical_harmonics', 'mesh.create_ultra_shape', 'display.show_surface_cvs',
    'display.hide_unselected_surface_cvs',
    'selection.object_partition', 'mesh.unmirror_smooth_proxy', 'selection.surface_hull',
    'selection.vertex_face_pick', 'selection.vertex_face_convert',
    'display.surface_edit_points', 'display.surface_patch_centers',
    'mesh.subdiv_hole_copy',
    'surface.intersect_polyline',
    'surface.boolean_union', 'surface.boolean_difference', 'surface.boolean_intersection',
    *(key for key in SPECS if key.startswith('deform.paint_') and not key.endswith('.options')),
    'curve.duplicate_surface_curves', 'deform.edit_members', 'display.hide_wrap_influences',
    'display.show_wrap_influences',
    'select.polygon_filter', 'transform.reorder_rotation',
    'deform.soft_mod', 'deform.curve_warp',
    'surface.global_stitch',
    'curve.project_tangent',
    'surface.offset_mesh', 'surface.align', 'surface.stitch_edges', 'surface.stitch_corners',
    'surface.square', 'surface.birail1', 'surface.birail2', 'surface.birail3',
    'surface.rebuild', 'surface.extend', 'deform.shape_key_swap',
    'object.group_lods', 'object.ungroup_lods',
    'curve.align', 'normals.store_free', 'normals.clear_free',
    'display.lattice_shape', 'selection.curve_deform_targets', 'mesh.smooth_proxy',
    'mesh.toggle_smooth_proxy', 'mesh.show_smooth_proxy', 'display.hide_hook_controls',
    'display.hide_nonlinear_controls', 'display.hide_deformer_controls',
    'display.show_hook_controls', 'display.show_nonlinear_controls',
    'display.show_deformer_controls',
})


def rebuild_maya_menus(roots, node):
    """Replace 22 visible menus; retain marking and Blender-only access separately."""
    from .maya_menu_reference import REFERENCE_MENUS

    roots = list(roots)
    old = {entry['id']: entry for entry in _walk(roots)}
    panel_commands = {row: key for key, row in PANEL_ROWS.items()}
    candidates = {}
    for spec in SPECS.values():
        for identity in spec.maya:
            candidates.setdefault(identity, []).append(spec.id)
    used_ids = set()
    used_commands = set()
    MAYA_ROW_INDICATORS.clear()
    MAYA_ADAPTATION_REASONS.clear()
    MAYA_ROW_IDS.clear()
    MAYA_SHELF_ROWS.clear()
    MAYA_SHELF_OPTIONS.clear()
    MAYA_SOURCE_ROWS.clear()

    def convert(reference, root_id, parent_id=''):
        kind = reference['kind']
        identifier = reference['id']
        label = reference['label']
        reason = reference.get('dynamic', '')
        if root_id == 'common.file' and file_workflows.recent(reference):
            kind = 'item'
        if (identifier == IMAGE_ROWS[IMAGE_ATTRIBUTES][0] and kind == 'menu' and
                not reference.get('children')):
            # The live camera slots are enumerated only after the hotbox has closed.
            kind = 'item'
        if identifier == _BAKE_MENU:
            reason = SPECS['color.bake_set_assign'].difference
        if identifier == _ASSET_MENU:
            reason = SPECS['asset.choose_current'].difference
        if identifier in {'maya.pane.panels.hypergraph_panel', 'maya.common.create.scene_assembly'}:
            reason = ''
        if identifier == 'maya.pane.show.isolate_select.bookmarks':
            reason = 'Manage named bookmarks in the viewport Show menu.'
        if not isinstance(reason, str):
            reason = 'Dynamic Maya members are not connected to Blender'
        if kind == 'menu':
            children = [convert(child, root_id, identifier) for child in visible_children(reference)]
            if identifier == 'maya.pane.view.camera_settings':
                # Keep Blender's shared camera guides after restoring the two
                # original Maya positions to independent viewport guides.
                for key in (THIRDS, FRAME_CENTER):
                    row = CAMERA_ROWS[key]
                    _, path, hint = PANEL_ACTIONS[key]
                    if row in used_ids:
                        raise ValueError('Duplicate camera guide row')
                    children.append(node(row, 'command', path[-1], command=key, reason=hint))
                    used_ids.add(row)
                    MAYA_ROW_IDS.add(row)
                    MAYA_ROW_INDICATORS[row] = 'checkbox'
                    MAYA_ADAPTATION_REASONS[row] = hint
            extra = {'maya.modeling.mesh.smooth_proxy': (*SMOOTH_DISPLAY, 'mesh.mirror_smooth_proxy'),
                     'modeling.edit_mesh': ('mesh.create_crease_set', 'mesh.smart_bevel',
                                            'mesh.smart_bevel_sharp', 'mesh.smart_bevel_angle',
                                            'mesh.arrange_vertices', 'mesh.match_vertex_pairs')}.get(identifier)
            if extra:
                # Retain the captured Maya entries; append explicit Blender extensions.
                for command in extra:
                    spec = SPECS[command]
                    key = 'm3.' + command
                    children.append(node(key, 'command', spec.label, command=command, reason=spec.difference))
                    used_ids.add(key)
                    used_commands.add(command)
            result = node(identifier, 'menu', label, children=children, presentation='list',
                          enabled=bool(children), reason=reason if reason else (
                              '' if children else 'Maya dynamic menu adapter not implemented'))
        elif kind == 'separator':
            result = node(identifier, 'separator', label, enabled=False)
        else:
            action = None
            reused_setting = False
            if root_id in {'common.windows', 'common.create'}:
                bindings = PANEL_BINDINGS if root_id == 'common.windows' else CREATE_BINDINGS
                action = bindings.get((identifier, reference.get('maya_command')))
            if root_id == 'modeling.generate' and identifier in hotbox_generate.ROWS:
                command, label, unavailable = hotbox_generate.binding(reference)
            elif root_id == 'modeling.uv' and identifier in hotbox_uv.ROWS:
                command = hotbox_uv.ROWS[identifier]
                label = hotbox_uv.LABELS.get(command, label)
                unavailable = ('Open the UV Editor in a new window' if command == hotbox_uv.EDITOR else '')
            elif root_id == 'pane.panels' and identifier in panel_commands:
                command = panel_commands[identifier]
                if command in PANEL_OBJECT_DIALOGS:
                    if (parent_id != identifier.rpartition('.')[0] or kind != 'item' or
                            reference.get('maya_command') or reference.get('children') or reference.get('options')):
                        raise ValueError('Invalid panel object dialog')
                    editor = ACTIONS[PANEL_OBJECT_DIALOGS[command]]
                    label, unavailable = editor['label'], editor['reason']
                elif command in PANEL_CAMERA_HINTS or command == PANEL_STEREO:
                    if (parent_id != identifier.rpartition('.')[0] or kind != 'item' or
                            reference.get('maya_command') or reference.get('children') or reference.get('options')):
                        raise ValueError('Invalid new panel camera action')
                    unavailable = PANEL_CAMERA_HINTS.get(command, ACTIONS[STEREO]['reason'])
                elif command in {'panel.camera_sequencer', 'panel.time_editor', 'panel.trax_editor', 'panel.uv_editor',
                                 'panel.reference_editor', 'panel.edit_layouts', 'panel.create_node'}:
                    if (parent_id != identifier.rpartition('.')[0] or reference.get('maya_command') or
                            reference.get('children') or reference.get('options') or kind != 'item'):
                        raise ValueError('Invalid fixed panel action')
                    if command == 'panel.camera_sequencer':
                        label = 'Video Sequencer'
                    unavailable = {
                        'panel.create_node': 'Choose an existing node tree and open its Add menu in this panel.',
                        'panel.camera_sequencer': 'Show the Blender Video Sequencer in this panel. Keep existing shots and strips.',
                        'panel.time_editor': 'Show Nonlinear Animation in this panel.',
                        'panel.trax_editor': 'Show Nonlinear Animation in this panel.',
                        'panel.uv_editor': 'Show the UV Editor in this panel.',
                        'panel.reference_editor': 'Show linked libraries in a dedicated Outliner.',
                        'panel.edit_layouts': 'Open the workspace menu to manage saved layouts.',
                    }[command]
                elif command in PANEL_LAYOUTS:
                    unavailable = 'Switch this 3D viewport between single and quad view'
                    if command in PANE_ACTIONS:
                        unavailable = ('Close the added panes and keep the original view.' if
                                       command == 'panel.previous_arrangement' else
                                       'Reopen the last merged panes with their views. Keep the current original view.' if
                                       command == 'panel.next_arrangement' else
                                       'Split the named side again. Restore from the opposite original pane.' if
                                       command.startswith('panel.three_panes_split_') else
                                       'Split this viewport in half. Restore from the right or upper pane.')
                    if reference.get('maya_command') != PANEL_LAYOUTS[command][1]:
                        command, unavailable = '', 'Maya command adapter not implemented'
                elif command == DETACH_PANEL:
                    unavailable = 'Move this view to a window. Dock it back from either panel'
                elif command == COPY_PANEL:
                    unavailable = 'Open a copy of this 3D viewport in a new window'
                elif command == 'panel.panel_editor':
                    unavailable = 'Activate an existing panel, docked tab or floating window'
                elif command == 'panel.content_browser':
                    unavailable = 'Browse Blender asset libraries in this panel.'
                elif command == 'panel.render_view':
                    unavailable = 'Show the existing Render Result in this panel without rendering.'
                elif command == 'panel.hypershade':
                    unavailable = 'Show the material shader in this panel.'
                elif command == 'panel.node_editor':
                    unavailable = 'Choose Geometry Nodes or Compositor for this panel.'
                elif command == 'panel.script_editor':
                    unavailable = 'Choose Text Editor or Python Console for this panel.'
                elif command == 'panel.shape_editor':
                    unavailable = 'Show existing shape key channels in this panel.'
                else:
                    unavailable = ('Look through the selected camera, light or object in this view only'
                                   if command == LOOK_THROUGH else 'Show the editor in this panel')
            elif (root_id == 'common.file' and
                  (identifier, reference.get('maya_command')) in hotbox_files.BINDINGS):
                command, unavailable = hotbox_files.BINDINGS[identifier, reference['maya_command']]
            elif (root_id == 'common.windows' and
                  (identifier, reference.get('maya_command')) in window_preview.BINDINGS):
                command, unavailable = window_preview.BINDINGS[identifier, reference['maya_command']]
            elif root_id == 'pane.renderer' and identifier == pane_renderer.ROW:
                if (parent_id != 'pane.renderer' or reference.get('maya_command') != 'ActivateViewport20' or
                        reference.get('children') or kind != 'item'):
                    raise ValueError('Invalid renderer row')
                label, command = 'Scene Renderer...', pane_renderer.MENU
                unavailable = 'Open the scene renderer menu. Changing the engine affects the scene.'
            elif action:
                if action in STEREO_ACTIONS:
                    if (kind != 'item' or parent_id != identifier.rpartition('.')[0] or
                            reference.get('options') or reference.get('children')):
                        raise ValueError('Invalid Create Stereo Camera action')
                    label = ACTIONS[action]['label']
                command, unavailable = action, ACTIONS[action]['reason']
                if action in WINDOW_ADAPTERS:
                    label = ACTIONS[action]['label'].removesuffix(' (New Window)')
            elif (root_id == 'pane.show' and reference.get('maya_command') == '' and
                  (setting := _VIEWPORT_SETTINGS.get((identifier, tuple(reference.get('path', ())))))):
                # This alias may not steal the original Display row's ID or menu position.
                command, label = setting
                reused_setting = True
                if command == 'display.handle_visibility':
                    # This setting only lives here. Marking the objects is a separate command.
                    used_commands.add(command)
                unavailable = SPECS[command].difference
            elif (root_id == 'pane.show' and
                  (filter_key := _VIEWPORT_ADAPTATIONS.get((identifier, tuple(reference.get('path', ()))))) and
                  reference.get('maya_command') == ('ToggleImagePlaneOptionCmd' if filter_key == 'IMAGE_PLANES' else '')):
                command = 'display.viewport_' + filter_key.lower()
                label = VIEWPORT_FILTERS[filter_key][0]
                unavailable = SPECS[command].difference
            elif (root_id == 'pane.show' and identifier == 'maya.pane.show.viewport.nurbs_curves' and
                  tuple(reference.get('path', ())) == ('Show', 'Viewport', 'NURBS Curves') and
                  reference.get('maya_command') == 'ToggleNurbsCurvesOptionCmd'):
                # Keep the scope visible. The native type bit affects every spline in a Curve.
                label = VIEWPORT_FILTERS['CURVE'][0]
                command, unavailable = 'display.viewport_curve', FILTER_REASON
            elif (root_id == 'common.edit' and identifier == 'maya.common.edit.repeat' and
                  reference.get('maya_command') == 'RepeatLast'):
                # Hotbox only. The menubar keeps its native row and draggable shelf source.
                command = 'edit.repeat_native'
                unavailable = SPECS[command].difference
            else:
                command, unavailable = _binding(reference, root_id, candidates)
                label = bezier_hotbox.MENU_LABELS.get(reference.get('maya_command'), label)
            if root_id == 'common.file':
                label = file_workflows.LABELS.get(command, label)
            if command == CYCLE_RIG:
                label = 'Cycle Bone Display'
            if command in {UNDOABLE_MOVEMENT, NO_SCENE_LIGHTS, SEQUENCE_TIME}:
                label = PANEL_ACTIONS[command][1][-1]
            if command in SELECTION_LABELS:
                label = SELECTION_LABELS[command]
            if command == BOUNDS:
                label = BOUNDS_LABEL
            if command == FLAT_MESH:
                label = FLAT_MESH_LABEL
            if command == VIEWPORT_HUD:
                label = VIEWPORT_HUD_LABEL
            if command == SMOOTH_WIRE:
                label = SMOOTH_WIRE_LABEL
            if command == edit_keys.BAKE:
                label = edit_keys.BAKE_LABEL
            if command in edit_by_type.COMMANDS:
                label = edit_by_type.LABELS[command]
            if command in SPECS and not reused_setting:
                if command in ADAPTED_LABELS:
                    label = SPECS[command].label
                stable = 'm3.' + command
                if stable not in used_ids and identifier != 'maya.common.modify.paint_attributes_tool':
                    identifier = stable
                used_commands.add(command)
            result = node(identifier, 'command' if command else 'disabled', label,
                          command=command, enabled=bool(command),
                          reason=unavailable)
            if command:
                MAYA_ADAPTATION_REASONS[identifier] = unavailable
            indicator = LIVE_INDICATORS.get(command, reference.get('indicator', ''))
            if indicator and command not in {pane_renderer.MENU, SMOOTH_WIRE}:
                result.update(indicator=indicator, checked=False)
                MAYA_ROW_INDICATORS[identifier] = indicator
            options = reference.get('options')
            resolved = maya_options.resolve(root_id, reference, command)
            if command in hotbox_generate.COMMANDS and options:
                key, title, hint = hotbox_generate.binding(options)
                if options['id'] != identifier + '.options' or key != command + '.options':
                    raise ValueError('Unexpected Generate option')
                result['children'] = [node(options['id'], 'command', title, command=key, reason=hint)]
                MAYA_ADAPTATION_REASONS[options['id']] = hint
            elif command in hotbox_uv.COMMANDS and options and identifier + '.options' in hotbox_uv.ROWS:
                result['children'] = [node(identifier + '.options', 'command', 'Options',
                                           command=hotbox_uv.ROWS[identifier + '.options'],
                                           reason='Change UV tool settings without applying')]
            elif graph_key := graph_option(reference, action):
                result['children'] = [node(identifier + '.options', 'command', 'Options', command=graph_key,
                                           enabled=True, reason=ACTIONS[graph_key]['reason'])]
                MAYA_ADAPTATION_REASONS[identifier + '.options'] = ACTIONS[graph_key]['reason']
            elif resolved:
                key, hint = resolved
                used_commands.add(key)
                result['children'] = [node(identifier + '.options', 'command', 'Options',
                                           command=key, enabled=True, reason=hint)]
            elif options:
                # A real options affordance is never the main action a second time.
                result['children'] = [node(identifier + '.options', 'disabled', 'Options',
                                           enabled=False,
                                           reason='Maya parameter adapter not implemented; main action is not invoked')]
        if result['id'] in used_ids:
            raise ValueError('Duplicate normalized Maya node ID: ' + result['id'])
        used_ids.add(result['id'])
        MAYA_ROW_IDS.add(result['id'])
        if result['id'] != reference['id']:
            MAYA_SOURCE_ROWS[result['id']] = reference['id']
            original_option = reference.get('options')
            if original_option and any(child['id'] == result['id'] + '.options'
                                       for child in result.get('children', ())):
                MAYA_SOURCE_ROWS[result['id'] + '.options'] = original_option['id']
        if (root_id.startswith(('common.', 'modeling.')) and parent_id and
                result['kind'] == 'command' and result['command']):
            MAYA_SHELF_ROWS[result['id']] = (parent_id, reference['id'], result['command'])
            cells = result.get('children', ())
            option = reference.get('options')
            if (option and option.get('id') and len(cells) == 1 and
                    cells[0]['id'] == result['id'] + '.options' and
                    cells[0]['kind'] == 'command' and cells[0].get('command')):
                MAYA_SHELF_OPTIONS[cells[0]['id']] = (result['id'], option['id'], cells[0]['command'])
        return result

    for reference in REFERENCE_MENUS:
        root_id = reference['id']
        target = old[root_id]
        replacement = convert(dict(reference, kind='menu'), root_id)
        target.clear()
        target.update(replacement)

    # Marking roots are internal invocation targets, not entries in Maya's Select,
    # Create or Modify menus. Keep their IDs and gestures without invented parents.
    marking_ids = (COMPONENT_ROOT, CREATE_ROOT, *MODEL_ROOTS, OBJECT_ROOT, *TOOL_ROOTS.values())
    marking = node('internal.marking', 'menu', 'Marking Menus', presentation='list',
                   children=tuple(old[identifier] for identifier in marking_ids) + tuple(mask_menu.menus(node)))
    extensions = []
    categories = {}
    sections = {}
    cells = maya_options.extension_options(used_commands)
    used_commands.update(option.id for option in cells.values())
    for spec in SPECS.values():
        if spec.id in used_commands:
            continue
        if spec.category not in categories:
            category_id = 'internal.blender.' + spec.category.lower().replace(' ', '_')
            categories[spec.category] = node(category_id, 'menu', spec.category,
                                             presentation='list')
            extensions.append(categories[spec.category])
        parent = categories[spec.category]
        for depth, label in enumerate(spec.section):
            path = tuple(spec.section[:depth + 1])
            key = (spec.category, path)
            if key not in sections:
                # Labels are trusted registry data; hash the complete path to keep
                # IDs bounded and stable without ambiguity from punctuation.
                suffix = sha256('\0'.join((spec.category, *path)).encode('utf-8')).hexdigest()[:16]
                section = node(categories[spec.category]['id'] + '.section.' + suffix,
                               'menu', label, presentation='list')
                parent['children'].append(section)
                sections[key] = section
            parent = sections[key]
        option = cells.get(spec.id)
        children = (node('m3.' + option.id, 'command', 'Options', command=option.id,
                         reason=option.difference),) if option else ()
        parent['children'].append(
            node('m3.' + spec.id, 'command', spec.label, command=spec.id,
                 reason=spec.difference, children=children))
    if 'common.modify.view_orientations' in old:
        extensions.append(old['common.modify.view_orientations'])
    if 'pane.panels.views' in old:
        extensions.append(old['pane.panels.views'])
    if 'pane.panels.toggle_quad' in old:
        extensions.append(old['pane.panels.toggle_quad'])
    extensions.append(node('internal.blender.select_tool', 'command', 'Blender Select Tool',
                           command='tool.select', reason='Activate the Blender Box Select tool'))
    if 'center.controls.buttons' in old:
        extensions.append(old['center.controls.buttons'])
        controls = old['center.controls']
        controls['children'] = [child for child in controls['children']
                                if child['id'] not in {'center.controls.buttons',
                                                       'center.controls.separator.axismeld'}]
    blender = node('internal.blender', 'menu', 'Blender Extensions', presentation='list',
                   children=extensions)
    roots.append(node('internal', 'menu', 'AxisMeld Internal Menus', presentation='list',
                      children=(marking, blender)))
    identifiers = [entry['id'] for entry in _walk(roots)]
    if len(identifiers) != len(set(identifiers)):
        from collections import Counter
        duplicates = [key for key, count in Counter(identifiers).items() if count > 1]
        raise ValueError('Duplicate catalog node IDs after Maya hierarchy conversion: ' + ', '.join(duplicates))
    return tuple(roots)
