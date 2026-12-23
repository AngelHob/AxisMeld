# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed hotbox actions. User names, paths and revisions stay in the panel."""
from types import MappingProxyType

from . import playblast_display, sequence_view
from .cycle_rig import KEY as CYCLE_RIG
from .panel_camera_entries import ROWS as NEW_CAMERAS


SCENE_LIGHTS = 'view.scene_lights'
NO_SCENE_LIGHTS = 'view.no_scene_lights'
SELECTED_LIGHTS = 'view.selected_lights'
_LAMP_COMMANDS = frozenset({SCENE_LIGHTS, SELECTED_LIGHTS, NO_SCENE_LIGHTS})
_LIGHTING = {'view.default_lighting': 'STUDIO', 'view.flat_lighting': 'FLAT'}
_SHADOWS = 'view.shadows'
_LIGHTING_COMMANDS = frozenset((*_LIGHTING, _SHADOWS, *_LAMP_COMMANDS))
BOOKMARK = 'display.isolation_bookmark'
BOOKMARK_OPTIONS = BOOKMARK + '.options'
BOOKMARK_ROW = 'maya.pane.show.isolate_select.bookmarks.bookmark_current_objects'
SELECT_CAMERA = 'view.select_camera'
CAMERA_ATTRIBUTES = 'view.camera_attribute_editor'
LOCK_CAMERA = 'view.lock_camera'
IMAGE_PARENT = 'maya.pane.view.image_plane'
IMAGE_ATTRIBUTES = 'view.image_plane_attributes'
IMAGE_ROWS = MappingProxyType({
    'view.import_image': (IMAGE_PARENT + '.import_image', 'Import Image...'),
    'view.import_movie': (IMAGE_PARENT + '.import_movie', 'Import Movie...'),
    IMAGE_ATTRIBUTES: (IMAGE_PARENT + '.image_plane_attributes', 'Image Plane Attributes'),
})
ATTRIBUTES_HINT = 'Edit existing viewport backgrounds of a local, unshared camera in Camera View. Changes apply immediately.'
IMAGE_HINT = 'Add a viewport reference to one local, unshared camera in Camera View. Not rendered.'
CREATE_CAMERA = 'view.create_camera_from_view'
CYCLE_CAMERAS = 'view.cycle_through_cameras'
LOOK_THROUGH = 'view.look_through_selected'
LOOK_OPTIONS = 'view.look_through_selected.options'
DETACH_PANEL = 'panel.tear_off'
COPY_PANEL = 'panel.tear_off_copy'
REFERENCE_PANEL = 'panel.reference_editor'
EDIT_LAYOUTS = 'panel.edit_layouts'
PANEL_EDITORS = MappingProxyType({
    'panel.camera_sequencer': 'SEQUENCE_EDITOR',
    'panel.outliner': 'OUTLINER',
    'panel.graph_editor': 'GRAPH_EDITOR',
    'panel.dope_sheet': 'DOPESHEET_EDITOR',
    'panel.content_browser': 'ASSETS',
    'panel.render_view': 'RENDER_RESULT',
    'panel.hypershade': 'ShaderNodeTree',
    'panel.node_editor': 'NODE_CHOICES',
    'panel.create_node': 'CREATE_NODE_CHOICES',
    'panel.script_editor': 'SCRIPT_CHOICES',
    'panel.shape_editor': 'SHAPEKEY',
    'panel.time_editor': 'NLA_EDITOR',
    'panel.trax_editor': 'NLA_EDITOR',
    'panel.uv_editor': 'UV',
})
PANEL_EDITOR_LABELS = MappingProxyType({
    'panel.camera_sequencer': '',  # Use the exact Blender editor name on the captured row.
    'panel.content_browser': 'Asset Browser',
    'panel.render_view': 'Render Result',
    'panel.hypershade': 'Material Shader',
    'panel.node_editor': 'Geometry / Compositing…',
    'panel.create_node': '',
    'panel.script_editor': 'Text / Python Console…',
    'panel.shape_editor': 'Shape Key Editor',
    'panel.time_editor': 'Nonlinear Animation',
    'panel.trax_editor': 'Nonlinear Animation',
    'panel.uv_editor': '',  # The captured label already names Blender's exact subtype.
})
PANE_ACTIONS = MappingProxyType({
    'panel.two_panes_side_by_side': ('axismeld_side_by_side', 'TwoSideBySideViewArrangement'),
    'panel.two_panes_stacked': ('axismeld_stacked', 'TwoStackedViewArrangement'),
    'panel.three_panes_split_top': ('axismeld_split_top', 'ThreeTopSplitViewArrangement'),
    'panel.three_panes_split_bottom': ('axismeld_split_bottom', 'ThreeBottomSplitViewArrangement'),
    'panel.three_panes_split_left': ('axismeld_split_left', 'ThreeLeftSplitViewArrangement'),
    'panel.three_panes_split_right': ('axismeld_split_right', 'ThreeRightSplitViewArrangement'),
    'panel.previous_arrangement': ('axismeld_previous_arrangement', 'PreviousViewArrangement'),
    'panel.next_arrangement': ('axismeld_next_arrangement', 'NextViewArrangement'),
})
PANEL_LAYOUTS = MappingProxyType({
    **PANE_ACTIONS,
    'panel.single_pane': (1, 'SingleViewArrangement'),
    'panel.four_panes': (4, 'FourViewArrangement'),
})
PANEL_STEREO = 'panel.create_stereo_camera'
# Separate capture identities from Windows. These dialogs never replace an area.
PANEL_RELATIONSHIPS = MappingProxyType({
    'panel.hypergraph_hierarchy': 'window.hypergraph_hierarchy',
    'panel.hypergraph_connections': 'window.hypergraph_connections',
    'panel.relationship_editor': 'window.collection_membership',
})
PANEL_OBJECT_DIALOGS = MappingProxyType({
    **PANEL_RELATIONSHIPS,
    'panel.modifier_profiler': 'window.modifier_profiler',
    'panel.field_weights': 'window.field_weights',
    'panel.pose_assets': 'window.pose_assets',
    'panel.stroke_paint': 'window.stroke_paint',
    'panel.create_stereo_layer': 'window.create_stereo_layer',
    'panel.stereo_eye_preview': 'window.stereo_eye_preview',
})
PANEL_ROWS = MappingProxyType({
    'panel.modifier_profiler': 'maya.pane.panels.panel.profiler',
    'panel.field_weights': 'maya.pane.panels.panel.dynamic_relationships_editor',
    'panel.pose_assets': 'maya.pane.panels.panel.pose_editor',
    'panel.stroke_paint': 'maya.pane.panels.panel.paint_effects',
    'panel.create_stereo_layer': 'maya.pane.panels.stereo.create_stereo_layer',
    'panel.stereo_eye_preview': 'maya.pane.panels.stereo.axismeld_eye_preview',
    'panel.hypergraph_hierarchy': 'maya.pane.panels.hypergraph_panel.new_scene_hierarchy',
    'panel.hypergraph_connections': 'maya.pane.panels.hypergraph_panel.new_input_and_output_connections',
    'panel.relationship_editor': 'maya.pane.panels.panel.relationship_editor',
    PANEL_STEREO: 'maya.pane.panels.stereo.create_stereo_camera',
    **{key: row for key, (row, _) in NEW_CAMERAS.items()},
    **{key: 'maya.pane.panels.layouts.' + key.split('.')[1] for key in PANEL_LAYOUTS},
    **{key: 'maya.pane.panels.' + key for key in PANEL_EDITORS},
    REFERENCE_PANEL: 'maya.pane.panels.panel.reference_editor',
    EDIT_LAYOUTS: 'maya.pane.panels.saved_layouts.edit_layouts',
    LOOK_THROUGH: 'maya.pane.panels.look_through_selected',
    LOOK_OPTIONS: 'maya.pane.panels.look_through_selected.options',
    'panel.panel_editor': 'maya.pane.panels.panel_editor',
    DETACH_PANEL: 'maya.pane.panels.tear_off',
    COPY_PANEL: 'maya.pane.panels.tear_off_copy',
})
PAN_ZOOM = 'view.camera_pan_zoom'
PAN_ZOOM_VALUES = 'view.camera_pan_zoom_values'
VIEW_CLIP = 'view.clip_range'
SEQUENCE_TIME = sequence_view.KEY
IGNORE_PAN_ZOOM = 'view.ignore_2d_pan_zoom'
PAN_ZOOM_LABEL = '2D Pan/Zoom Tool'
PAN_ZOOM_VALUES_LABEL = '2D Pan/Zoom (Numeric)...'
CLIP_LABEL = 'Viewport Clipping Range...'
PERSP_ORTHO = 'view.persportho'
UNDOABLE_MOVEMENT = 'view.undoable_movement'
VIEW_BACK = 'view.undo_view_change'
VIEW_FORWARD = 'view.redo_view_change'
VIEW_HOME = 'view.default_view'
VIEWPORT_HUD = 'view.viewport_hud'
VIEWPORT_HUD_LABEL = 'HUD (Text and Statistics)'
CAMERA_SEARCH = MappingProxyType({
    'view.find_perspective_camera': ('PERSP', 'perspective', 'Perspective', 'Find Perspective Camera...', '查找透视摄影机…'),
    'view.find_orthographic_camera': ('ORTHO', 'orthographic', 'Orthographic', 'Find Orthographic Camera...', '查找正交摄影机…'),
})
ISOLATION_PREVIOUS = 'display.isolation_previous'
PREVIEW_MATERIAL = 'view.preview_material'
SCENE_WORLD = 'view.scene_world'
_EXTRA_ROWS = MappingProxyType({
    ISOLATION_PREVIOUS: ('maya.pane.show.isolate_select', 'Previous Isolated Objects', '上一组隔离对象'),
    PREVIEW_MATERIAL: ('pane.shading', 'Material Preview', '材质预览'),
    SCENE_WORLD: ('pane.lighting', 'Use Scene World', '使用场景世界'),
})
VIEW_CONTROL_ROWS = MappingProxyType({
    **{key: ('panel.' + key, row[0]) for key, row in _EXTRA_ROWS.items()},
    **{key: (row[0], playblast_display.PARENT) for key, row in playblast_display.ROWS.items()},
    **{key: ('panel.find.' + row[1], 'maya.pane.panels.' + row[1]) for key, row in CAMERA_SEARCH.items()},
    VIEW_HOME: ('maya.pane.view.default_view', 'pane.view'),
    SEQUENCE_TIME: ('maya.pane.view.view_sequence_time', 'pane.view'),
    **{key: ('panel.' + key, sequence_view.CUT_MENU) for key in sequence_view.CUTS},
    VIEWPORT_HUD: ('maya.pane.show.viewport.hud', 'maya.pane.show.viewport'),
    UNDOABLE_MOVEMENT: ('maya.pane.view.camera_settings.undoable_movement', 'maya.pane.view.camera_settings'),
    VIEW_CLIP: ('panel.view.clip_range', 'maya.pane.view.camera_settings'),
    IGNORE_PAN_ZOOM: ('maya.pane.view.camera_settings.ignore_2d_pan_zoom', 'maya.pane.view.camera_settings'),
    PAN_ZOOM: ('maya.pane.view.camera_tools.2d_pan_zoom_tool', 'maya.pane.view.camera_tools'),
    PAN_ZOOM_VALUES: ('maya.pane.view.camera_tools.2d_pan_zoom_tool.options',
                      'maya.pane.view.camera_tools.2d_pan_zoom_tool'),
})
VIEW_CONTROL_IDS = frozenset(row[0] for row in VIEW_CONTROL_ROWS.values())
VIEW_STEPS = MappingProxyType({VIEW_BACK: 'axismeld_view_back', VIEW_FORWARD: 'axismeld_view_forward'})
DRAG_NAVIGATION = MappingProxyType({'view.tumble': 'Tumble Tool', 'view.track': 'Track Tool',
                                    'view.dolly': 'Dolly Tool', 'view.zoom_box': 'Zoom Tool',
                                    'view.roll': 'Roll Tool',
                                    'view.azimuth_elevation': 'Azimuth Elevation Tool',
                                    'view.yaw_pitch': 'Yaw-Pitch Tool'})
NAVIGATION_RTC = MappingProxyType({'view.tumble': 'TumbleTool', 'view.track': 'TrackTool',
                                   'view.dolly': 'DollyTool', 'view.zoom_box': 'ZoomTool', 'view.roll': '',
                                   'view.azimuth_elevation': '', 'view.yaw_pitch': '',
                                   'view.walk': 'WalkTool'})
NAVIGATION_ROWS = MappingProxyType({**{key: 'maya.pane.view.camera_tools.' + label.lower().replace(' ', '_').replace('-', '_')
                                       for key, label in DRAG_NAVIGATION.items()},
                                    'view.fly': 'maya.pane.view.camera_tools.fly_tool',
                                    'view.walk': 'maya.pane.view.camera_tools.walk_tool'})
NAVIGATION_OPTIONS = MappingProxyType({body + '.options': NAVIGATION_ROWS[body] + '.options'
                                       for body in NAVIGATION_RTC})
FRAME_CHILDREN = 'view.frame_children'
CENTER_SELECTED = 'view.center_selected'
AXIS_PARENT = 'maya.pane.view.view_along_axis'
AXIS_VIEWS = MappingProxyType({
    'view.along_pos_x': ('X', 'POS_X', AXIS_PARENT + '.x'),
    'view.along_pos_y': ('Y', 'POS_Y', AXIS_PARENT + '.y'),
    'view.along_pos_z': ('Z', 'POS_Z', AXIS_PARENT + '.z'),
    'view.along_neg_x': ('-X', 'NEG_X', AXIS_PARENT + '.x_5085433e20_2'),
    'view.along_neg_y': ('-Y', 'NEG_Y', AXIS_PARENT + '.y_00f71fe0b8_2'),
    'view.along_neg_z': ('-Z', 'NEG_Z', AXIS_PARENT + '.z_29d532c96c_2'),
})
AXIS_ROWS = MappingProxyType({row: key for key, (_, _, row) in AXIS_VIEWS.items()})
LOOK_AT_SELECTION = 'view.look_at_selection'
ALIGN_TO_FACE = 'view.align_camera_to_polygon'
GATE_MASK = 'view.gate_mask'
FILM_GATE = 'view.film_gate'
NO_GATE = 'view.no_gate'
RESOLUTION_GATE = 'view.resolution_gate'
FRAME_CHOICES = MappingProxyType({NO_GATE: False, RESOLUTION_GATE: True})
SAFE_AREAS = 'view.safe_areas'
THIRDS = 'view.camera_thirds'
FRAME_CENTER = 'view.camera_frame_center'
FIELD_CHART = 'view.field_chart'
FILM_ORIGIN = 'view.film_origin'
FILM_PIVOT = 'view.film_pivot'
VIEW_GUIDES = MappingProxyType({
    FIELD_CHART: 'axismeld_field_chart',
    FILM_ORIGIN: 'axismeld_film_origin',
    FILM_PIVOT: 'axismeld_film_pivot',
})
COMPOSITION_GUIDES = (*VIEW_GUIDES, THIRDS, FRAME_CENTER)
FILM_FITS = MappingProxyType({
    'view.film_fit_fill': (1, 'fill', 'Film Fit Preview: Fill'),
    'view.film_fit_horizontal': (2, 'horizontal', 'Film Fit Preview: Horizontal'),
    'view.film_fit_vertical': (3, 'vertical', 'Film Fit Preview: Vertical'),
    'view.film_fit_overscan': (4, 'overscan', 'Film Fit Preview: Overscan'),
})
_CAMERA_GUIDES = MappingProxyType({FILM_GATE: 'show_sensor', SAFE_AREAS: 'show_safe_areas',
                                   THIRDS: 'show_composition_thirds', FRAME_CENTER: 'show_composition_center'})
DEFAULT_MATERIAL = 'view.use_default_material'
TEXTURES = 'view.hardware_texturing'
SOLID_COLORS = MappingProxyType({DEFAULT_MATERIAL: 'SINGLE', TEXTURES: 'TEXTURE'})
XRAY_JOINTS = 'view.x_ray_joints'
XRAY_COMPONENTS = 'view.x_ray_active_components'
BOUNDS = 'view.mesh_bounds'
BOUNDS_LABEL = 'Bounding Box (Meshes)'
FLAT_MESH = 'view.flat_shade_all'
SHADED_SELECTION = 'view.shaded_selected'
FLAT_SELECTION = 'view.flat_shade_selected'
SELECTION_LABELS = MappingProxyType({
    SHADED_SELECTION: 'Shaded Selected Meshes',
    FLAT_SELECTION: 'Flat Shade Selected Meshes (Triangles)',
})
FLAT_MESH_LABEL = 'Flat Shade All (Mesh Triangles)'
SMOOTH_WIRE = 'view.smooth_wireframe'
SMOOTH_WIRE_LABEL = 'Smooth Wireframe (Preferences)...'
TWO_SIDED = 'view.two_sided_lighting'
FOG = 'view.hardware_fog'
FOG_OPTIONS = FOG + '.options'
FOG_ROW = 'maya.pane.shading.hardware_fog'
DEPTH_OF_FIELD = 'view.depth_of_field'
APPLY_SHADING = 'view.apply_shading'
SHADING_ROWS = MappingProxyType({BOUNDS: 'maya.pane.shading.bounding_box',
                                 FLAT_MESH: 'maya.pane.shading.flat_shade_all',
                                 SHADED_SELECTION: 'maya.pane.shading.smooth_shade_selected_items',
                                 FLAT_SELECTION: 'maya.pane.shading.flat_shade_selected_items',
                                 DEFAULT_MATERIAL: 'maya.pane.shading.use_default_material',
                                 XRAY_JOINTS: 'maya.pane.shading.x_ray_joints',
                                 XRAY_COMPONENTS: 'maya.pane.shading.x_ray_active_components',
                                 CYCLE_RIG: 'maya.pane.shading.cycle_rig_display_mode',
                                 SMOOTH_WIRE: 'maya.pane.shading.smooth_wireframe',
                                 TEXTURES: 'maya.pane.shading.hardware_texturing',
                                 DEPTH_OF_FIELD: 'maya.pane.shading.depth_of_field',
                                 APPLY_SHADING: 'maya.pane.shading.apply_current_to_all'})
CAMERA_ROWS = MappingProxyType({CAMERA_ATTRIBUTES: 'maya.pane.view.camera_attribute_editor',
                                LOCK_CAMERA: 'maya.pane.view.lock_camera',
                                FILM_GATE: 'maya.pane.view.camera_settings.film_gate',
                                NO_GATE: 'maya.pane.view.camera_settings.no_gate',
                                RESOLUTION_GATE: 'maya.pane.view.camera_settings.resolution_gate',
                                GATE_MASK: 'maya.pane.view.camera_settings.gate_mask',
                                **{key: 'maya.pane.view.camera_settings.' + suffix
                                   for key, (_, suffix, _) in FILM_FITS.items()},
                                FIELD_CHART: 'maya.pane.view.camera_settings.field_chart',
                                FILM_ORIGIN: 'maya.pane.view.camera_settings.film_origin',
                                FILM_PIVOT: 'maya.pane.view.camera_settings.film_pivot',
                                THIRDS: 'axismeld.pane.view.camera_settings.thirds',
                                FRAME_CENTER: 'axismeld.pane.view.camera_settings.frame_center',
                                SAFE_AREAS: 'maya.pane.view.camera_settings.safe_action'})
AUTO_LOAD = MappingProxyType({
    'display.isolate_auto_new': ('axismeld_isolate_auto_new', 'Auto Load New Objects', '自动加载新对象'),
    'display.isolate_auto_selected': ('axismeld_isolate_auto_selected', 'Auto Load Selected Objects', '自动加载选定对象'),
})
COMMANDS = MappingProxyType({
    ISOLATION_PREVIOUS: (ISOLATION_PREVIOUS, ('Show', 'Isolate Select', _EXTRA_ROWS[ISOLATION_PREVIOUS][1]),
                         'Requires a previous group of isolated objects in this viewport.'),
    PREVIEW_MATERIAL: (PREVIEW_MATERIAL, ('Shading', _EXTRA_ROWS[PREVIEW_MATERIAL][1]),
                       'Switch to Material Preview without changing scene lights or world settings.'),
    SCENE_WORLD: (SCENE_WORLD, ('Lighting', _EXTRA_ROWS[SCENE_WORLD][1]),
                  'Use the scene world in Material Preview or Rendered mode in this viewport.'),
    **{key: (key, ('Show', 'Playblast Display', row[1]), playblast_display.HINT)
       for key, row in playblast_display.ROWS.items()},
    **{key: (key, ('Panels', row[2], row[3]),
             'Find a visible camera by name in one unlocked viewport. Keep selection and the render camera.')
       for key, row in CAMERA_SEARCH.items()},
    APPLY_SHADING: (APPLY_SHADING, ('Shading', 'Apply Current to All'),
                    'Apply this shading to other Solid and Wireframe viewports in the scene. Keep rendered, preview and face-isolated views unchanged.'),
    DEFAULT_MATERIAL: (DEFAULT_MATERIAL, ('Shading', 'Use default material'),
                       'Show one color in Solid mode. Toggle again to restore the previous source.'),
    TEXTURES: (TEXTURES, ('Shading', 'Hardware Texturing'),
               'Show active image textures in Solid mode. Turn off Use default material first.'),
    XRAY_COMPONENTS: (XRAY_COMPONENTS, ('Shading', 'X-Ray Active Components'),
                      'Show occluded selected mesh components in this view without enabling selection through surfaces.'),
    XRAY_JOINTS: (XRAY_JOINTS, ('Shading', 'X-Ray Joints'),
                  'Toggle bone selection X-Ray in Pose Mode with overlays and bones visible.'),
    CYCLE_RIG: (CYCLE_RIG, ('Shading', 'Cycle rig display mode'),
                'Cycle bone selection X-Ray, normal display and hidden bones in this Pose viewport. X-Ray affects picking.'),
    SHADED_SELECTION: (SHADED_SELECTION, ('Shading', 'Smooth Shade Selected Items'),
                       'Use original normals on selected meshes. Other ordinary meshes show as wires. Press 5 to reset.'),
    FLAT_SELECTION: (FLAT_SELECTION, ('Shading', 'Flat Shade Selected Items'),
                     'Use triangle normals on selected meshes. Other ordinary meshes show as wires. Press 5 to reset.'),
    BOUNDS: (BOUNDS, ('Shading', 'Bounding Box'),
             'Show and pick ordinary meshes by their box edges in this viewport. Click again to return to Solid. Instances and special displays keep their current appearance.'),
    FLAT_MESH: (FLAT_MESH, ('Shading', 'Flat Shade All'),
                'Use triangle normals on meshes in this Solid viewport. Smooth Shade All restores native normals.'),
    SMOOTH_WIRE: (SMOOTH_WIRE, ('Shading', 'Smooth Wireframe'),
                  'Open global wire smoothing preferences. Edit Mode changes require a restart.'),
    FOG: (FOG, ('Shading', 'Hardware Fog'),
          'Preview depth fog on solid surfaces in this viewport. The world, overlays and final render stay unchanged.'),
    FOG_OPTIONS: (FOG_OPTIONS, ('Shading', 'Hardware Fog', 'Hardware Fog Options'),
                  'Adjust fog falloff, color and maximum opacity in this viewport.'),
    TWO_SIDED: (TWO_SIDED, ('Lighting', 'Two Sided Lighting'),
                'Flip back face normals on opaque meshes for Studio lighting in this viewport. Keep back faces visible.'),
    DEPTH_OF_FIELD: (DEPTH_OF_FIELD, ('Shading', 'Depth of Field'),
                     'Use a single Solid camera view with camera depth of field enabled and no transparent X-Ray.'),
    'view.default_lighting': ('view.default_lighting', ('Lighting', 'Use Default Lighting'),
                              'Use the current studio light in Solid mode.'),
    'view.flat_lighting': ('view.flat_lighting', ('Lighting', 'Use Flat Lighting'),
                           'Use flat lighting in Solid mode.'),
    _SHADOWS: (_SHADOWS, ('Lighting', 'Shadows'),
               'Toggle Solid shadows outside face isolation and transparent X-Ray.'),
    NO_SCENE_LIGHTS: (NO_SCENE_LIGHTS, ('Lighting', 'Disable Scene Lights'),
                      'Disable scene lights in this preview or rendered viewport. Environment and emission are unchanged.'),
    SELECTED_LIGHTS: (SELECTED_LIGHTS, ('Lighting', 'Use Selected Lights'),
                      'Use selected light objects in Material Preview or the EEVEE viewport. World, emission and final render stay unchanged.'),
    SCENE_LIGHTS: (SCENE_LIGHTS, ('Lighting', 'Use All Lights'),
                   'Enable Scene Lights in Material Preview or an existing Eevee or Cycles rendered viewport.'),
    **{key: (key, ('Show', 'Isolate Select', name),
             'Requires Isolate Select in Object Mode. Auto Load Selected Objects takes priority.')
       for key, (_, name, _) in AUTO_LOAD.items()},
    BOOKMARK: ('BOOKMARK', ('Show', 'Isolate Select', 'Bookmarks', 'Bookmark Current Objects'),
               'Save the isolated objects from this viewport in an editable scene.'),
    LOCK_CAMERA: (LOCK_CAMERA, ('View', 'Lock Camera'),
                  'Lock or unlock all transform channels of the camera object in every view and scene that uses it. '
                  'Animation, constraints and parent motion still apply.'),
    CREATE_CAMERA: (CREATE_CAMERA, ('View', 'Create Camera From View'),
                    'Create a local camera from a free view or a static camera. The render camera stays unchanged.'),
    CYCLE_CAMERAS: (CYCLE_CAMERAS, ('View', 'Cycle Through Cameras'),
                    'Switch between visible cameras in this unlocked viewport without changing selection.'),
    SELECT_CAMERA: (SELECT_CAMERA, ('View', 'Select Camera'),
                    'Requires Object Mode and a selectable camera in the current camera view.'),
    PERSP_ORTHO: (PERSP_ORTHO, ('View', 'Camera Settings', 'Perspective/Orthographic'),
                  'Toggle a single unlocked free view. Checked means orthographic. Cameras stay unchanged.'),
    PAN_ZOOM: (PAN_ZOOM, ('View', 'Camera Tools', PAN_ZOOM_LABEL),
               'In an unlocked camera view, drag to pan or Ctrl-drag horizontally to zoom. Esc cancels.'),
    PAN_ZOOM_VALUES: (PAN_ZOOM_VALUES, ('View', 'Camera Tools', PAN_ZOOM_VALUES_LABEL),
               'Set or reset the viewport offset and zoom in a single unlocked camera view. Camera data stays unchanged.'),
    IGNORE_PAN_ZOOM: (IGNORE_PAN_ZOOM, ('View', 'Camera Settings', 'Ignore 2D Pan/Zoom'),
                      'Temporarily reset a shifted or zoomed camera view. Toggle again before saving to restore the same unchanged frame.'),
    VIEW_CLIP: (VIEW_CLIP, ('View', 'Camera Settings', CLIP_LABEL),
                'Set near and far clipping for one unlocked free perspective viewport. Camera data stays unchanged.'),
    UNDOABLE_MOVEMENT: (UNDOABLE_MOVEMENT, ('View', 'Camera Settings', 'Undoable Movement (Free View)'),
                        'Record free view navigation in this viewport. Turning off clears its history.'),
    VIEW_BACK: (VIEW_BACK, ('View', 'Undo View Change'),
                'Go back one step in this free view without undoing scene edits.'),
    VIEW_FORWARD: (VIEW_FORWARD, ('View', 'Redo View Change'),
                   'Go forward one step in this free view without redoing scene edits.'),
    VIEWPORT_HUD: (VIEWPORT_HUD, ('Show', 'Viewport', 'HUD'),
                   'Toggle viewport text, statistics, performance and AxisMeld readouts. Keep individual settings.'),
    **{key: (key, ('View', 'Camera Cuts', row[1]), sequence_view.CUT_HINT)
       for key, row in sequence_view.CUTS.items()},
    SEQUENCE_TIME: (SEQUENCE_TIME, ('View', 'Follow Scene Camera (Sequence Time)'),
                    'Follow camera cuts in this viewport. Turn off to restore the previous view or keep the current camera here.'),
    VIEW_HOME: (VIEW_HOME, ('View', 'Default View'),
                'Restore the initial AxisMeld angle and distance in one unlocked free perspective view. Keep the lens.'),
    FRAME_CHILDREN: (FRAME_CHILDREN, ('View', 'Frame Selection with Children'),
                     'Include visible object descendants in this viewport. Edit Mode uses selected components.'),
    CENTER_SELECTED: (CENTER_SELECTED, ('View', 'Center View of Selection'),
                      'Center on the selection and visible descendants without changing the view distance.'),
    **{key: (key, ('View', 'View Along Axis', label),
             'Look along a world axis in one unlocked free view without changing projection.')
       for key, (label, _, _) in AXIS_VIEWS.items()},
    LOOK_AT_SELECTION: (LOOK_AT_SELECTION, ('View', 'Look at Selection'),
                        'Aim a single free perspective view at the selection without moving the eye or changing the lens.'),
    ALIGN_TO_FACE: (ALIGN_TO_FACE, ('View', 'Align Camera To Polygon'),
                    'Face one selected polygon from its normal side in a single unlocked free view. Use Face Select on one mesh without modifiers or shape keys.'),
    NO_GATE: (NO_GATE, ('View', 'Camera Settings', 'Hide Resolution Frame and Guides'),
              'Hide the resolution frame and camera guides in this viewport. Keep the mask and camera settings.'),
    RESOLUTION_GATE: (RESOLUTION_GATE, ('View', 'Camera Settings', 'Show Resolution Frame and Guides'),
                      'Show the resolution frame and enabled camera guides in this viewport without reframing.'),
    FILM_GATE: (FILM_GATE, ('View', 'Camera Settings', 'Film Gate (Sensor, Shared Camera)'),
                'Toggle the shared camera sensor outline without changing framing. Requires Object Mode, camera view, overlays, camera guides and editable local camera data without animation.'),
    GATE_MASK: (GATE_MASK, ('View', 'Camera Settings', 'Gate Mask'),
                'Requires camera view with camera Passepartout enabled and opacity above 0.000001. Only this viewport changes.'),
    **{key: (key, ('View', 'Camera Settings', label),
             'Choose the checked guide again to turn off the preview in this viewport, even when hidden. Camera and output stay unchanged.')
       for key, (_, _, label) in FILM_FITS.items()},
    FIELD_CHART: (FIELD_CHART, ('View', 'Camera Settings', 'Field Chart (12 Fields)'),
                  'Show 12 proportional fields in this viewport. Field 12 matches the output resolution gate.'),
    FILM_ORIGIN: (FILM_ORIGIN, ('View', 'Camera Settings', 'Film Origin (Optical Axis)'),
                  'Mark the optical axis in this viewport, accounting for camera lens shift.'),
    FILM_PIVOT: (FILM_PIVOT, ('View', 'Camera Settings', 'Film Pivot (Viewport Center)'),
                 'Mark the fixed roll pivot at the center of this viewport without changing the camera.'),
    THIRDS: (THIRDS, ('View', 'Camera Settings', 'Rule of Thirds (Shared Camera)'),
             'Requires Object Mode, camera view, overlays, camera guides and editable local camera data without animation.'),
    FRAME_CENTER: (FRAME_CENTER, ('View', 'Camera Settings', 'Frame Center Cross (Shared Camera)'),
                   'Requires Object Mode, camera view, overlays, camera guides and editable local camera data without animation.'),
    SAFE_AREAS: (SAFE_AREAS, ('View', 'Camera Settings', 'Safe Action and Title (Shared Camera)'),
                 'Requires Object Mode, camera view, overlays, camera guides and editable local camera data without animation.'),
    'display.preset_save': ('SAVE', ('Show', 'Save Current Selection...'),
                            'Save a new combination of visible object types in this viewport.'),
    'display.preset_reset': ('RESET', ('Show', 'Reset Current Preset'),
                             'Restore the last named preset after changing visible object types.'),
    'display.preset_delete': ('DELETE', ('Show', 'Delete Current Preset'),
                              'Select a named viewport preset to delete it with confirmation.'),
})


# Hotbox-only launchers. Keep them out of static Maya rows, shelf and shortcut bindings.
LISTS = MappingProxyType({
    'display.isolation_list': ('maya.pane.show.isolate_select.bookmarks', 'Recall Isolated Objects…', '载入独立显示书签…'),
    'display.preset_list': ('maya.pane.show.viewport_presets', 'Apply Viewport Preset…', '应用视口预设…'),
    'view.bookmark_list': ('maya.pane.view.bookmarks', 'Edit Bookmarks...', '编辑书签…'),
})


EDIT_OVERLAYS = MappingProxyType({
    'EDIT_MESH': 'view.mesh_edit_overlays',
    'EDIT_CURVE': 'view.curve_edit_overlays',
})


# Same native panels as the compact viewport menus. Panel names never enter the snapshot.
POPOVERS = MappingProxyType({
    'view.shading_settings': ('pane.shading', 'VIEW3D_PT_shading', 'Shading Settings', '着色设置'),
    'view.lighting_settings': ('pane.lighting', 'VIEW3D_PT_shading_lighting', 'Lighting Settings', '照明设置'),
    'view.overlay_settings': ('pane.show', 'VIEW3D_PT_overlay', 'Overlays', '叠加层'),
    'view.mesh_edit_overlays': ('pane.show', 'VIEW3D_PT_overlay_edit_mesh',
                                'Mesh Edit Overlays', '网格编辑叠加层'),
    'view.curve_edit_overlays': ('pane.show', 'VIEW3D_PT_overlay_edit_curve',
                                 'Curve Edit Overlays', '曲线编辑叠加层'),
    'view.gizmo_settings': ('pane.show', 'VIEW3D_PT_gizmo_display', 'Gizmos', '操纵器'),
    'view.object_types': ('maya.pane.show.viewport', 'VIEW3D_PT_object_type_visibility', 'Object Types', '对象类型'),
})
POPOVER_IDS = frozenset('panel.' + key for key in POPOVERS)
# Smooth Wireframe already has its own captured Maya row.
PANEL_NAMES = MappingProxyType({
    **{key: item[1] for key, item in POPOVERS.items()},
    SMOOTH_WIRE: 'VIEW3D_PT_axismeld_smooth_wire',
})


def _popover_ready(context, command):
    from .commands import PRESET_NAME
    from . import menubar_runtime
    try:
        if (context.area.type != 'VIEW_3D' or context.region.type != 'WINDOW' or
                context.space_data != context.area.spaces.active or
                context.window_manager.keyconfigs.active.name != PRESET_NAME):
            return False
        source = menubar_runtime.resolve_source(context)
        if not source or source.area != context.area or source.region != context.region:
            return False
        import bpy
        if not bpy.ops.wm.call_panel.poll():
            return False
        if command in EDIT_OVERLAYS.values():
            from bl_ui import space_view3d
            panel = getattr(space_view3d, PANEL_NAMES[command], None)
            return bool(command == EDIT_OVERLAYS.get(context.mode) and
                        context.space_data.overlay.show_overlays and panel and panel.poll(context))
        if command == SMOOTH_WIRE:
            system = context.preferences.system
            return (hasattr(bpy.types, PANEL_NAMES[command]) and hasattr(system, 'use_overlay_smooth_wire') and
                    hasattr(system, 'use_edit_mode_smooth_wire'))
        if command == 'view.lighting_settings':
            from bl_ui.space_view3d import VIEW3D_PT_shading_lighting
            return VIEW3D_PT_shading_lighting.poll(context)
        return True
    except (AttributeError, ImportError, ReferenceError, RuntimeError, TypeError):
        return False


def _open_popover(context, command):
    if not _popover_ready(context, command):
        return {'CANCELLED'}
    from bl_ui import space_axismeld_dock

    def open_panel(ctx, _token):
        if not _popover_ready(ctx, command):
            return {'CANCELLED'}
        import bpy
        return bpy.ops.wm.call_panel('EXEC_DEFAULT', False, name=PANEL_NAMES[command], keep_open=True)

    return space_axismeld_dock._after_hotbox_release(context, open_panel, defer=True)


def insert_lists(context, menus):
    """Insert fixed launchers into a fresh runtime tree. Never enumerate user data here."""
    view = getattr(getattr(context, 'preferences', None), 'view', None)
    chinese = getattr(view, 'use_translate_interface', False) and view.language.startswith('zh')
    pane = next(root for root in menus if root['id'] == 'pane')
    from .hotbox_catalog import _view_items
    panels = next((node for node in pane['children'] if node['id'] == 'pane.panels'), None)
    if panels:
        # Native free views, before the divider. Never treat Maya's New as a viewpoint.
        views = _view_items('panel.axis')
        for entry in panels['children']:
            if entry['id'] in {'maya.pane.panels.perspective', 'maya.pane.panels.orthographic'}:
                axes = views[:1] if entry['id'].endswith('.perspective') else views[1:]
                key = next(key for key in CAMERA_SEARCH if VIEW_CONTROL_ROWS[key][1] == entry['id'])
                _, _, _, en, zh = CAMERA_SEARCH[key]
                search = dict(id=VIEW_CONTROL_ROWS[key][0], kind='command', command=key,
                              label=zh if chinese else en, enabled=True, reason=COMMANDS[key][2], children=[])
                entry['children'][:0] = [*axes, search]
                entry['reason'] = ''
    pending = [node for node in pane['children'] if node['id'] in {'pane.show', 'pane.view'}]
    parents = {}
    while pending:
        children = pending.pop()['children']
        for child in children:
            parents[child['id']] = (child, children)
            if child['kind'] == 'menu':
                pending.append(child)
    if playblast_display.PARENT in parents:
        playblast_display.populate(context, parents[playblast_display.PARENT][0], chinese)
    destinations = {node['id']: node for node in pane['children']}
    if 'maya.pane.show.viewport' in parents:
        destinations['maya.pane.show.viewport'] = parents['maya.pane.show.viewport'][0]
    for key, (parent, en, zh) in _EXTRA_ROWS.items():
        menu = destinations.get(parent) or parents.get(parent, (None,))[0]
        identifier = VIEW_CONTROL_ROWS[key][0]
        if not menu or menu['kind'] != 'menu' or any(
                child['id'] == identifier or child.get('command') == key for child in menu['children']):
            continue
        row = dict(id=identifier, kind='command', command=key, label=zh if chinese else en,
                   enabled=True, reason='', children=[])
        state = command_state(context, key)
        if state:
            row['indicator'], row['checked'] = state
        items = menu['children']
        before = {ISOLATION_PREVIOUS: 'maya.pane.show.isolate_select.bookmarks',
                  PREVIEW_MATERIAL: 'maya.pane.shading.flat_shade_all'}.get(key)
        items.insert(next((i for i, item in enumerate(items) if item['id'] == before), len(items)), row)
    for key, (parent, _, en, zh) in POPOVERS.items():
        if key in EDIT_OVERLAYS.values() and key != EDIT_OVERLAYS.get(getattr(context, 'mode', None)):
            continue
        menu = destinations.get(parent)
        if (menu and menu['kind'] == 'menu' and
                not any(item.get('command') == key for item in menu['children'])):
            menu['children'].append(dict(id='panel.' + key, kind='command', command=key,
                                         label=zh if chinese else en, enabled=True, reason='', children=[]))
    sequence = parents.get(VIEW_CONTROL_ROWS[SEQUENCE_TIME][0])
    if (sequence and sequence[0].get('command') == SEQUENCE_TIME and
            sequence_view.CUT_MENU not in parents and sequence_view.checked(context)):
        rows = [dict(id=VIEW_CONTROL_ROWS[key][0], kind='command', command=key, label=zh if chinese else en,
                     enabled=True, reason=sequence_view.CUT_HINT, children=[])
                for key, (_, en, zh) in sequence_view.CUTS.items()]
        row, items = sequence
        items.insert(items.index(row) + 1, dict(
            id=sequence_view.CUT_MENU, kind='menu', command='', label='切镜' if chinese else 'Camera Cuts',
            presentation='list', enabled=True, reason='', children=rows))
    pan = parents.get('maya.pane.view.camera_tools.2d_pan_zoom_tool')
    if pan and pan[0].get('command') == PAN_ZOOM:
        pan[0]['label'] = '二维平移/缩放工具' if chinese else PAN_ZOOM_LABEL
    settings = parents.get('maya.pane.view.camera_settings')
    if settings:
        items = settings[0]['children']
        if not any(item.get('command') == VIEW_CLIP for item in items):
            items.append(dict(id='panel.view.clip_range', kind='command', command=VIEW_CLIP,
                              label='视区裁剪范围…' if chinese else CLIP_LABEL,
                              enabled=True, reason=COMMANDS[VIEW_CLIP][2], children=[]))
        rows = settings[0]['children']
        # The sensor setting belongs to the camera. The two frame presets gate all
        # camera guides in the viewport without changing that shared setting.
        frame_rows = {CAMERA_ROWS[key]: key for key in (*FRAME_CHOICES, *FILM_FITS)}
        guides = {CAMERA_ROWS[key]: key for key in (FILM_GATE, *COMPOSITION_GUIDES)}
        for row in rows:
            if row['id'] in frame_rows and row['kind'] == 'disabled' and not row['children']:
                key = frame_rows[row['id']]
                row.update(kind='command', command=key, enabled=True, reason='',
                           label=COMMANDS[key][1][-1], indicator='radio', checked=False)
            if row['id'] in guides and row['kind'] == 'disabled' and not row['children']:
                key = guides[row['id']]
                row.update(kind='command', command=key, enabled=True, reason='',
                           label=COMMANDS[key][1][-1], indicator='checkbox', checked=False)
        for i, (action, title) in enumerate(zip(rows, rows[1:])):
            if (action['id'] == CAMERA_ROWS[SAFE_AREAS] and
                    title['id'] == 'maya.pane.view.camera_settings.safe_title' and
                    action['kind'] == title['kind'] == 'disabled'):
                action.update(kind='command', command=SAFE_AREAS, enabled=True, reason='',
                              label=COMMANDS[SAFE_AREAS][1][-1])
                del rows[i + 1]
                break
    for key, (anchor, en, zh) in LISTS.items():
        child, siblings = parents[anchor]
        row = dict(id='panel.' + key, kind='command', label=zh if chinese else en,
                   command=key, enabled=True, reason='', children=[])
        if key == 'view.bookmark_list':
            # Reuse the single native popup and the existing launcher ID, not two menu rows.
            for i, item in enumerate(child['children']):
                if item['id'] == anchor + '.edit_bookmarks' and item['kind'] == 'disabled':
                    child['children'][i] = row
                    break
        elif child['kind'] == 'separator':
            siblings.insert(siblings.index(child) + 1, row)
        else:
            child['children'].append(row)


def shading_block(context, command):
    """Recheck existing M3 settings on hotbox release without changing their native operators."""
    if command not in {'display.wire_overlay', 'display.xray', 'display.backface_culling'}:
        return ''
    view = getattr(context, 'space_data', None)
    mode = getattr(getattr(view, 'shading', None), 'type', None)
    if command == 'display.wire_overlay':
        if mode not in {'SOLID', 'MATERIAL', 'RENDERED'} or not getattr(getattr(view, 'overlay', None), 'show_overlays', False):
            return 'Enable overlays in a shaded viewport'
    elif command == 'display.xray':
        if mode not in {'SOLID', 'WIREFRAME'}:
            return 'Use Solid or Wireframe mode for X-Ray'
    elif mode != 'SOLID':
        return 'Use Solid mode for backface culling'
    return ''


def _lighting_target(context, command):
    """Return the current viewport owner, its RNA property and a fixed radio value or toggle."""
    if command in _LAMP_COMMANDS:
        target = _scene_lights(context)
        if not target or (command == SELECTED_LIGHTS and not selected_light_field(context)):
            return None
        return (*target, command != NO_SCENE_LIGHTS)
    view = getattr(context, 'space_data', None)
    shading = getattr(view, 'shading', None)
    if getattr(shading, 'type', None) != 'SOLID':
        return None
    if command in _LIGHTING:
        return (shading, 'light', _LIGHTING[command]) if hasattr(shading, 'light') else None
    if command != _SHADOWS or not hasattr(shading, 'show_shadows'):
        return None
    if shading.show_xray and shading.xray_alpha != 1.0:
        return None
    # Shadows invalidate a live edit-face mask; don't silently reveal excluded faces.
    if context.mode == 'EDIT_MESH' and view.local_view is not None and view.axismeld_isolate_counts():
        return None
    return shading, 'show_shadows', None


def selected_light_field(context):
    """Material preview and interactive EEVEE have independent local light filters."""
    view = getattr(context, 'space_data', None)
    mode = getattr(getattr(view, 'shading', None), 'type', None)
    if mode == 'MATERIAL':
        name = 'axismeld_selected_lights'
    elif mode == 'RENDERED' and getattr(context, 'engine', '') == 'BLENDER_EEVEE':
        name = 'axismeld_selected_lights_render'
    else:
        return None
    if type(getattr(view, name, None)) is not bool:
        return None
    from bl_ui.space_axismeld_layout import is_maya_panel
    from .commands import PRESET_NAME
    return name if (is_maya_panel(context) and
                    getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME) else None


def _scene_lights(context):
    # Match the two independent switches in VIEW3D_MT_axismeld_lighting.
    shading = getattr(getattr(context, 'space_data', None), 'shading', None)
    mode = getattr(shading, 'type', None)
    if mode == 'MATERIAL':
        key = 'use_scene_lights'
    elif mode == 'RENDERED' and getattr(context, 'engine', '') in {'BLENDER_EEVEE', 'CYCLES'}:
        key = 'use_scene_lights_render'
    else:
        return None
    return (shading, key) if type(getattr(shading, key, None)) is bool else None


def _shading_property(context, command):
    view = getattr(context, 'space_data', None)
    owner, key = ((getattr(view, 'overlay', None), 'show_xray_bone') if command == XRAY_JOINTS else
                  (getattr(view, 'shading', None), 'use_dof'))
    return (owner, key) if type(getattr(owner, key, None)) is bool else None


def _shading_allowed(context, command):
    view = context.space_data
    if command == XRAY_JOINTS:
        return (context.mode == 'POSE' and getattr(context.pose_object, 'type', None) == 'ARMATURE' and
                view.overlay.show_overlays and view.overlay.show_bones)
    shading = view.shading
    if (shading.type != 'SOLID' or (shading.show_xray and shading.xray_alpha != 1.0) or
            view.region_quadviews or getattr(context.region_data, 'view_perspective', None) != 'CAMERA'):
        return False
    camera = view.camera
    return bool(camera and camera.type == 'CAMERA' and camera.data and camera.data.dof.use_dof)


def _camera_display(context, command):
    view = getattr(context, 'space_data', None)
    if getattr(getattr(context, 'region_data', None), 'view_perspective', None) != 'CAMERA':
        return None
    camera = getattr(view, 'camera', None)
    if getattr(camera, 'type', None) != 'CAMERA' or camera.data is None:
        return None
    data = camera.data
    overlay = view.overlay
    if command in FRAME_CHOICES:
        return overlay, 'show_camera_guides'
    if command == GATE_MASK:
        # The viewport mask is drawn independently of the overlays master switch.
        if data.show_passepartout and data.passepartout_alpha > 0.000001:
            return overlay, 'show_camera_passepartout'
    elif command in _CAMERA_GUIDES:
        key = _CAMERA_GUIDES[command]
        if (context.mode == 'OBJECT' and overlay.show_overlays and overlay.show_camera_guides and
                all(id_.is_editable and not id_.library and not id_.override_library for id_ in (camera, data)) and
                not data.animation_data and not data.is_property_readonly(key)):
            return data, key
    return None


def frame_available(context, *, all_panes=False):
    """A fit command must never change a locked render camera."""
    if context.mode == 'OBJECT' and not context.selected_objects:
        return False
    view = context.space_data
    if not all_panes:
        return bool(context.region_data and context.region_data.view_perspective != 'CAMERA')
    panes = tuple(view.region_quadviews) or (view.region_3d,)
    return any(r.view_perspective != 'CAMERA' for r in panes) and not (
        view.lock_camera and any(r.view_perspective == 'CAMERA' for r in panes))


def _viewport_context(context):
    return (getattr(getattr(context, 'space_data', None), 'type', None) == 'VIEW_3D' and
            getattr(getattr(context, 'area', None), 'type', None) == 'VIEW_3D' and
            getattr(getattr(context, 'region', None), 'type', None) == 'WINDOW')


def _scene_world(context):
    shading = getattr(getattr(context, 'space_data', None), 'shading', None)
    field = {'MATERIAL': 'use_scene_world', 'RENDERED': 'use_scene_world_render'}.get(
        getattr(shading, 'type', None))
    return (shading, field) if field and type(getattr(shading, field, None)) is bool else None


def _extra_available(context, command):
    if not _viewport_context(context):
        return False, 'Requires a 3D viewport'
    from bl_ui.space_axismeld_layout import is_maya_panel
    from .commands import PRESET_NAME
    window = context.window
    if (not window or window.screen != context.screen or window.scene != context.scene or
            window.view_layer != context.view_layer or context.area.spaces.active != context.space_data or
            context.space_data.id_data != context.screen or not is_maya_panel(context) or
            getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME):
        return False, 'Requires a supported Maya viewport'
    if command == PREVIEW_MATERIAL:
        from . import adapter
        return adapter.available(context, 'view.material_preview')
    if command == ISOLATION_PREVIOUS:
        from . import view_isolation
        ready = (context.mode == 'OBJECT' and context.space_data.local_view is not None and
                 view_isolation.has_previous(context))
    else:
        ready = _scene_world(context) is not None
    return (True, '') if ready else (False, COMMANDS[command][2])


def _run_extra(context, command):
    if not _extra_available(context, command)[0]:
        return {'CANCELLED'}
    if command == ISOLATION_PREVIOUS:
        import bpy
        from bl_ui import space_axismeld_view as ui
        panel = ui._isolation_panel(context)
        if not panel or not bpy.ops.view3d.axismeld_isolation_recall.poll():
            return {'CANCELLED'}
        return bpy.ops.view3d.axismeld_isolation_recall('EXEC_DEFAULT', False, kind='ISOLATE', token='',
                                                source=ui._isolation_source(panel))
    if command == PREVIEW_MATERIAL:
        # The header changes only the shading mode. Shortcut 6 also disables scene lights.
        shading = context.space_data.shading
        if shading.type != 'MATERIAL':
            shading.type = 'MATERIAL'
        if shading.type != 'MATERIAL':
            return {'CANCELLED'}
        from . import flat_viewport
        flat_viewport.exit_bounds(context.space_data)
        return {'FINISHED'}
    shading, field = _scene_world(context)
    value = not getattr(shading, field)
    setattr(shading, field, value)
    return {'FINISHED'} if getattr(shading, field) == value else {'CANCELLED'}


def _call(context, command, *, execute):
    if (command not in COMMANDS and command not in LISTS) or not _viewport_context(context):
        return {'CANCELLED'} if execute else False
    if command == IGNORE_PAN_ZOOM:
        from . import panel_views
        state = panel_views.ignore_camera_frame(context, execute=execute)
        return state if execute else state is not None
    if command in {PAN_ZOOM, PAN_ZOOM_VALUES, VIEW_CLIP}:
        import bpy
        from . import panel_views
        camera = command != VIEW_CLIP
        allowed = panel_views._snapshot(context, camera) is not None
        if not execute:
            return allowed
        if not allowed:
            return {'CANCELLED'}
        if command == PAN_ZOOM:
            return bpy.ops.anim.axismeld_camera_frame_drag('INVOKE_DEFAULT', False)
        return bpy.ops.view3d.axismeld_panel_view_values('INVOKE_DEFAULT', False, camera=camera)
    if command in VIEW_STEPS or command in {VIEW_HOME, LOOK_AT_SELECTION, ALIGN_TO_FACE} or command in AXIS_VIEWS:
        if getattr(context, 'mode', None) not in {'OBJECT', 'EDIT_MESH'}:
            return {'CANCELLED'} if execute else False
        import bpy
        try:
            kwargs = {}
            if command in AXIS_VIEWS:
                op = bpy.ops.view3d.axismeld_view_along_axis
                kwargs['axis'] = AXIS_VIEWS[command][1]
            elif command == VIEW_HOME:
                op = bpy.ops.view3d.axismeld_view_home
            elif command == ALIGN_TO_FACE:
                op = bpy.ops.view3d.axismeld_align_to_face
            elif command == LOOK_AT_SELECTION:
                op = bpy.ops.view3d.axismeld_look_at_selection
            else:
                op = getattr(bpy.ops.view3d, VIEW_STEPS[command])
            if op.poll():
                return op('EXEC_DEFAULT', False, **kwargs) if execute else True
        except (AttributeError, RuntimeError):
            pass
        return {'CANCELLED'} if execute else False
    if command in {FRAME_CHILDREN, CENTER_SELECTED}:
        import bpy
        allowed = (context.mode in {'OBJECT', 'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE', 'EDIT_LATTICE'} and
                   frame_available(context) and bpy.ops.view3d.view_selected.poll())
        if not execute:
            return allowed
        if not allowed:
            return {'CANCELLED'}
        return bpy.ops.view3d.view_selected('EXEC_DEFAULT', False, use_all_regions=False,
                                            use_axismeld_children=True, use_axismeld_center=command == CENTER_SELECTED)
    if command == APPLY_SHADING:
        from .pane_shading import apply_current
        return apply_current(context, execute=execute)
    if command in SOLID_COLORS:
        import bpy
        toggle = bpy.ops.view3d.axismeld_solid_color
        allowed = toggle.poll() and (command != TEXTURES or context.space_data.shading.color_type != 'SINGLE')
        if not execute:
            return allowed
        result = toggle('EXEC_DEFAULT', False, texture=command == TEXTURES) if allowed else {'CANCELLED'}
        if 'FINISHED' in result:
            from . import flat_viewport
            flat_viewport.exit_bounds(context.space_data)
        return result
    if command in SHADING_ROWS:
        target = _shading_property(context, command)
        allowed = target is not None and _shading_allowed(context, command)
        if not execute:
            return allowed
        if not allowed:
            return {'CANCELLED'}
        owner, key = target
        setattr(owner, key, not getattr(owner, key))
        return {'FINISHED'}
    if command in _LIGHTING_COMMANDS:
        target = _lighting_target(context, command)
        if not execute:
            return target is not None
        if not target:
            return {'CANCELLED'}
        shading, key, value = target
        current = getattr(shading, key)
        if command in _LAMP_COMMANDS:
            field = selected_light_field(context)
            if field:
                view = context.space_data
                # Enable native lighting before filtering it. The native off switch clears the filter.
                filtered = command == SELECTED_LIGHTS
                if current != value:
                    setattr(shading, key, value)
                if value and getattr(view, field) != filtered:
                    setattr(view, field, filtered)
                if getattr(shading, key) != value or getattr(view, field) != filtered:
                    if current != getattr(shading, key):
                        setattr(shading, key, current)
                    return {'CANCELLED'}
                from . import flat_viewport
                flat_viewport.exit_bounds(view)
                return {'FINISHED'}
        if value is None:
            value = not current
        if current != value:
            setattr(shading, key, value)
        if getattr(shading, key) != value:
            return {'CANCELLED'}
        if command != _SHADOWS:
            from . import flat_viewport
            flat_viewport.exit_bounds(context.space_data)
        return {'FINISHED'}
    if command == GATE_MASK or command in _CAMERA_GUIDES:
        target = _camera_display(context, command)
        if not execute:
            return target is not None
        if not target:
            return {'CANCELLED'}
        if command in _CAMERA_GUIDES:
            import bpy
            return bpy.ops.wm.context_toggle('EXEC_DEFAULT', True,
                                             data_path='space_data.camera.data.' + _CAMERA_GUIDES[command])
        overlay, key = target
        setattr(overlay, key, not getattr(overlay, key))
        return {'FINISHED'}
    if command in CAMERA_SEARCH:
        import bpy
        from bl_ui.space_axismeld_view import _view_origin
        operator = bpy.ops.view3d.axismeld_find_panel_camera
        if not execute:
            return operator.poll()
        source = _view_origin(context)
        if not source or not operator.poll():
            return {'CANCELLED'}
        return operator('INVOKE_DEFAULT', False, source=source, projection=CAMERA_SEARCH[command][0])
    if command in {CREATE_CAMERA, CYCLE_CAMERAS}:
        from . import camera_views
        if command == CYCLE_CAMERAS:
            return camera_views.cycle(context) if execute else camera_views.next_camera(context) is not None
        if not execute:
            return camera_views.can_create(context)
        import bpy
        op = bpy.ops.view3d.axismeld_camera_from_view
        return op('EXEC_DEFAULT', True) if op.poll() else {'CANCELLED'}
    if command == SELECT_CAMERA:
        # Match object.select_camera before it clears the old selection.
        if (getattr(context, 'mode', None) != 'OBJECT' or
                getattr(getattr(context, 'region_data', None), 'view_perspective', None) != 'CAMERA'):
            return {'CANCELLED'} if execute else False
        from . import modeling_adapter
        space = context.space_data
        camera = space.camera if space.use_local_camera else context.scene.camera
        valid = (camera is not None and camera.type == 'CAMERA' and camera == space.camera and
                 camera.visible_get(view_layer=context.view_layer, viewport=space) and
                 camera in context.selectable_objects and
                 modeling_adapter.available(context, 'selection.active_camera')[0])
        if not execute:
            return valid
        return modeling_adapter.run(context, 'selection.active_camera', invoke=False) if valid else {'CANCELLED'}
    if command == PERSP_ORTHO:
        from . import view_bookmarks
        region = getattr(context, 'region_data', None)
        if (getattr(region, 'view_perspective', None) not in {'PERSP', 'ORTHO'} or
                not view_bookmarks.available(context.space_data)):
            return {'CANCELLED'} if execute else False
        import bpy
        op = bpy.ops.view3d.view_persportho
        if not execute:
            return op.poll()
        previous = region.view_perspective
        if op.poll() and 'FINISHED' in op('EXEC_DEFAULT') and previous != region.view_perspective:
            return {'FINISHED'}
        return {'CANCELLED'}
    if command in LISTS:
        if not execute:
            return True
        from bl_ui.space_axismeld_view import open_named_list
        return open_named_list(context, command)
    from bl_ui.space_axismeld_view import panel_action
    return panel_action(context, COMMANDS[command][0], execute=execute)


def _view_toggle(command):
    if command == UNDOABLE_MOVEMENT:
        from . import view_history_toggle
        return view_history_toggle
    if command == LOCK_CAMERA:
        from . import lock_camera
        return lock_camera
    from . import xray_components
    return xray_components


def command_state(context, command):
    if command == BOUNDS:
        return 'radio', bool(getattr(getattr(context, 'space_data', None), 'axismeld_mesh_bounds', False))
    if command == TWO_SIDED:
        value = getattr(getattr(context, 'space_data', None), 'axismeld_two_sided_lighting', None)
        return ('checkbox', value) if type(value) is bool else None
    if command in {FOG, FOG_OPTIONS}:
        from . import viewport_fog
        return viewport_fog.command_state(context, command)
    if command == SEQUENCE_TIME:
        return 'checkbox', sequence_view.checked(context)
    if command == PREVIEW_MATERIAL:
        shading = getattr(getattr(context, 'space_data', None), 'shading', None)
        return 'radio', getattr(shading, 'type', None) == 'MATERIAL'
    if command == SCENE_WORLD:
        target = _scene_world(context)
        return 'checkbox', bool(target and getattr(*target))
    if command in playblast_display.ROWS:
        return 'checkbox', playblast_display.checked(context, command)
    if command in VIEW_GUIDES:
        value = getattr(getattr(context, 'space_data', None), VIEW_GUIDES[command], None)
        return ('checkbox', value) if type(value) is bool else None
    if command in FILM_FITS:
        value = getattr(getattr(context, 'space_data', None), 'axismeld_film_fit_preview', None)
        return ('radio', value == FILM_FITS[command][0]) if value is not None else None
    if command in FRAME_CHOICES:
        target = _camera_display(context, command)
        return ('radio', getattr(*target) == FRAME_CHOICES[command]) if target else None
    if command == VIEWPORT_HUD:
        value = getattr(getattr(context, 'space_data', None), 'axismeld_viewport_hud', None)
        return ('checkbox', value) if value is not None else None
    if command == FLAT_MESH or command in SELECTION_LABELS:
        from . import flat_viewport
        return 'radio', flat_viewport.state(context, command)
    if command in {LOCK_CAMERA, UNDOABLE_MOVEMENT, XRAY_COMPONENTS}:
        return 'checkbox', _view_toggle(command).state(context)
    if command == IGNORE_PAN_ZOOM:
        from . import panel_views
        state = panel_views.ignore_camera_frame(context)
        return ('checkbox', state) if state is not None else None
    if command in {APPLY_SHADING, SMOOTH_WIRE, CYCLE_RIG}:
        return None
    if command in SOLID_COLORS:
        shading = getattr(getattr(context, 'space_data', None), 'shading', None)
        return ('checkbox', getattr(shading, 'type', None) == 'SOLID' and
                shading.color_type == SOLID_COLORS[command]) if shading else None
    if command in SHADING_ROWS:
        target = _shading_property(context, command)
        return ('checkbox', getattr(*target)) if target else None
    if command == GATE_MASK or command in _CAMERA_GUIDES:
        target = _camera_display(context, command)
        return ('checkbox', getattr(*target)) if target else None
    if command in _LIGHTING_COMMANDS:
        target = _lighting_target(context, command)
        if not target:
            return None
        shading, key, value = target
        current = getattr(shading, key)
        if command in _LAMP_COMMANDS:
            active = NO_SCENE_LIGHTS
            if current:
                field = selected_light_field(context)
                active = SELECTED_LIGHTS if field and getattr(context.space_data, field) else SCENE_LIGHTS
            return 'radio', command == active
        return ('checkbox', current) if value is None else ('radio', current == value)
    if command not in AUTO_LOAD:
        if command == PERSP_ORTHO:
            region = getattr(context, 'region_data', None)
            return ('checkbox', getattr(region, 'view_perspective', None) == 'ORTHO')
        return None
    view = getattr(context, 'space_data', None)
    value = getattr(view, AUTO_LOAD[command][0], None)
    return ('checkbox', value) if type(value) is bool else None


def _layout_available(context, command):
    from . import adapter
    from bl_ui import space_axismeld_dock as dock
    if not dock.hotbox_panel_available(context) or context.mode not in {'OBJECT', 'EDIT_MESH'}:
        return False, 'Requires an unlocked panel outside modal editing'
    if command in PANE_ACTIONS:
        import bpy
        from bl_ui import space_axismeld_workspaces as workspaces
        op = getattr(bpy.ops.view3d, PANE_ACTIONS[command][0])
        if context.window.as_pointer() not in workspaces._pending and op.poll():
            return True, ''
        if command == 'panel.next_arrangement':
            return False, 'Requires a previous merge in this unchanged, unlocked layout.'
        return False, ('Return from the original unsplit pane with the same layout.' if
                       command == 'panel.previous_arrangement' else
                       'Requires one free 3D viewport in an unlocked main window in Object Mode.')
    view = context.space_data
    source = context.region_data
    if (not source or view != context.area.spaces.active or view.local_view is not None or
            view.lock_camera or getattr(view, 'mirror_xr_session', False)):
        return False, 'Leave Local View, camera view or XR before changing the panel layout'
    # Query the live source. A stale target must never invert a completed request.
    panes = tuple(view.region_quadviews) or (view.region_3d,)
    windows = tuple(r for r in context.area.regions if r.type == 'WINDOW')
    if (len(panes) not in {1, 4} or len(panes) != len(windows) or
            context.region not in windows or source not in panes):
        return False, 'Requires a 3D viewport'
    if any(pane.view_perspective == 'CAMERA' for pane in panes):
        return False, 'Leave Local View, camera view or XR before changing the panel layout'
    if len(panes) == PANEL_LAYOUTS[command][0]:
        return False, 'This panel layout is already active'
    return adapter.available(context, 'view.toggle_quad')


def background_target(context, *, attributes=False):
    view = getattr(context, 'space_data', None)
    camera = getattr(view, 'camera', None)
    if (getattr(context, 'mode', None) != 'OBJECT' or getattr(view, 'type', None) != 'VIEW_3D' or
            getattr(getattr(context, 'region', None), 'type', None) != 'WINDOW' or
            getattr(getattr(context, 'region_data', None), 'view_perspective', None) != 'CAMERA' or
            view.region_quadviews or view.local_view or getattr(camera, 'type', None) != 'CAMERA' or
            context.scene.render.use_multiview or not camera.data or
            not camera.visible_get(view_layer=context.view_layer, viewport=view)):
        return None
    data = camera.data
    if attributes and not data.background_images:
        return None
    if (data.users != 1 or data.animation_data or data.is_property_readonly('show_background_images') or
            (not attributes and data.background_images and not data.show_background_images) or
            any(not id_.is_editable or id_.library or id_.override_library for id_ in (camera, data))):
        return None
    return camera


_VIEW_OPERATORS = frozenset({CYCLE_RIG, FLAT_MESH, *SELECTION_LABELS, LOCK_CAMERA, UNDOABLE_MOVEMENT, XRAY_COMPONENTS,
                             PANEL_STEREO, *NEW_CAMERAS})


def available(context, command):
    if command == BOUNDS:
        from . import flat_viewport
        return flat_viewport.bounds_available(context)
    if command == TWO_SIDED:
        from . import flat_viewport
        view = flat_viewport._view(context)
        if (not view or not hasattr(view, 'axismeld_two_sided_lighting') or
                view.is_property_readonly('axismeld_two_sided_lighting')):
            return False, 'Use a 3D viewport with the Maya layout and keymap'
        shading = view.shading
        if (shading.type != 'SOLID' or shading.light != 'STUDIO' or
                (shading.color_type == 'VERTEX' and context.mode in {'OBJECT', 'EDIT_MESH'} and
                 getattr(view, 'axismeld_vertex_lighting', 0) == 1)):
            return False, 'Use Solid shading with Studio lighting'
        if shading.show_backface_culling or shading.show_xray:
            return False, 'Turn off Backface Culling and X-Ray to preview back face lighting'
        return True, ''
    if command in {FOG, FOG_OPTIONS}:
        from . import viewport_fog
        return viewport_fog.available(context, command)
    if command == SEQUENCE_TIME:
        return sequence_view.available(context)
    if command in sequence_view.CUTS:
        from . import camera_cuts
        return camera_cuts.view_available(context, command)
    if command in _EXTRA_ROWS:
        return _extra_available(context, command)
    if command in playblast_display.ROWS:
        return playblast_display.available(context, command)
    if command in FILM_FITS or command in VIEW_GUIDES:
        from bl_ui.space_axismeld_layout import is_maya
        from .commands import PRESET_NAME
        view = getattr(context, 'space_data', None)
        guide = VIEW_GUIDES.get(command)
        reason = ('Use a perspective or orthographic camera view in a Maya layout' if guide else
                  'Use a perspective camera view in a Maya layout')
        if (not _viewport_context(context) or context.area.spaces.active != view or
                not hasattr(view, guide or 'axismeld_film_fit_preview') or not is_maya(context) or
                context.screen.show_fullscreen or
                getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME):
            return False, reason
        # The current choice only clears the viewport flag, even if drawing is suspended.
        if guide:
            value = getattr(view, guide)
            if type(value) is not bool or view.is_property_readonly(guide):
                return False, 'This viewport guide is unavailable'
            if value:
                return True, ''
            if context.scene.render.use_multiview:
                return False, 'Camera guides require single-view output'
        elif view.axismeld_film_fit_preview == FILM_FITS[command][0]:
            return True, ''
        types = {'PERSP', 'ORTHO'} if guide else {'PERSP'}
        if not _camera_display(context, NO_GATE) or view.camera.data.type not in types:
            return False, reason
        if not (view.overlay.show_overlays and view.overlay.show_camera_guides):
            return False, 'Enable overlays and the resolution frame with camera guides'
        return True, ''
    if command in FRAME_CHOICES:
        if (not _viewport_context(context) or context.area.spaces.active != context.space_data or
                not _camera_display(context, command)):
            return False, 'Use a camera view to change the resolution frame and guides.'
        if not context.space_data.overlay.show_overlays:
            return False, 'Enable overlays in this viewport first'
        if command == NO_GATE and (context.space_data.lock_camera or context.scene.render.use_border):
            return False, 'Keep camera warnings visible while the camera is locked or a render region is enabled.'
        return True, ''
    if command == VIEWPORT_HUD:
        if not _viewport_context(context) or command_state(context, command) is None:
            return False, 'This HUD setting requires a supported 3D viewport'
        from bl_ui.space_axismeld_layout import is_maya_panel
        if not is_maya_panel(context) or context.area.spaces.active != context.space_data:
            return False, 'Requires a supported Maya viewport'
        if not context.space_data.overlay.show_overlays:
            return False, 'Enable overlays in this viewport first'
        return True, ''
    if command in _VIEW_OPERATORS and not _viewport_context(context):
        return False, 'Requires a 3D viewport'
    if command == CYCLE_RIG:
        from . import cycle_rig
        return cycle_rig.available(context)
    if command == FLAT_MESH or command in SELECTION_LABELS:
        from . import flat_viewport
        return flat_viewport.available(context, command)
    if command in {LOCK_CAMERA, UNDOABLE_MOVEMENT, XRAY_COMPONENTS}:
        return _view_toggle(command).available(context)
    if command == PANEL_STEREO:
        from . import stereo_camera
        return stereo_camera.available(context)
    if command in NEW_CAMERAS:
        from . import panel_camera_create
        return panel_camera_create.available(context, command)
    if command == BOOKMARK_OPTIONS:
        return available(context, BOOKMARK)
    if command in PANEL_NAMES:
        if _popover_ready(context, command):
            return True, ''
        if (command in EDIT_OVERLAYS.values() and _viewport_context(context) and
                not context.space_data.overlay.show_overlays):
            return False, 'Enable overlays in this viewport first'
        if command == 'view.lighting_settings':
            return False, 'Use Solid, Material Preview or EEVEE Rendered shading'
        return False, 'Requires a 3D viewport'
    if command in IMAGE_ROWS:
        attributes = command == IMAGE_ATTRIBUTES
        if available(context, CAMERA_ATTRIBUTES)[0] and background_target(context, attributes=attributes):
            return True, ''
        return False, ATTRIBUTES_HINT if attributes else IMAGE_HINT
    if command == CAMERA_ATTRIBUTES:
        window = getattr(context, 'window', None)
        view = getattr(context, 'space_data', None)
        camera = getattr(view, 'camera', None)
        if (window and getattr(context, 'mode', None) == 'OBJECT' and
                getattr(view, 'type', None) == 'VIEW_3D' and
                getattr(getattr(context, 'region', None), 'type', None) == 'WINDOW' and
                getattr(getattr(context, 'region_data', None), 'view_perspective', None) == 'CAMERA' and
                getattr(camera, 'type', None) == 'CAMERA' and camera.data and
                tuple(op.bl_idname for op in window.modal_operators) in ((), ('VIEW3D_OT_axismeld_hotbox',))):
            return True, ''
        return False, 'Requires a camera view in Object Mode with no other modal tool.'
    if command in NAVIGATION_ROWS:
        from . import view_bookmarks
        window = getattr(context, 'window', None)
        if (window and getattr(context, 'mode', None) == 'OBJECT' and
                getattr(getattr(context, 'area', None), 'type', None) == 'VIEW_3D' and
                getattr(getattr(context, 'region', None), 'type', None) == 'WINDOW' and
                getattr(getattr(context, 'region_data', None), 'view_perspective', None) == 'PERSP' and
                view_bookmarks.available(context.space_data) and
                tuple(op.bl_idname for op in window.modal_operators) in ((), ('VIEW3D_OT_axismeld_hotbox',))):
            return True, ''
        return False, 'Use one unlocked perspective view in Object Mode with no other modal tool.'
    if command in PANEL_OBJECT_DIALOGS:
        from . import menubar_actions
        return menubar_actions.available(context, PANEL_OBJECT_DIALOGS[command], hotbox=True)
    if command == 'panel.panel_editor':
        from . import window_preferences
        return window_preferences.available(context, 'preferences.panel_editor')
    if command in PANEL_ROWS:
        if not getattr(context, 'window', None) or not getattr(context, 'area', None):
            return False, 'Requires a 3D viewport'
        if command in PANEL_LAYOUTS:
            return _layout_available(context, command)
        from bl_ui import space_axismeld_dock as dock
        if command in {REFERENCE_PANEL, EDIT_LAYOUTS}:
            if not dock.hotbox_editor_available(context):
                return False, 'Requires a 3D viewport'
            if command == REFERENCE_PANEL:
                from . import file_references
                return file_references.available(context, file_references.EDITOR)
            return (True, '') if dock.can_manage_layouts(context) else (
                False, 'Use the main window after workspace restoration finishes')
        if command == DETACH_PANEL:
            import bpy
            from bl_ui import space_axismeld_workspaces as workspaces
            if (context.window.as_pointer() not in workspaces._pending and
                    dock._panel_enabled(context, allow_hotbox=True) and
                    bpy.ops.view3d.axismeld_detach_panel.poll()):
                return True, ''
            return False, 'Requires one free 3D viewport in an unlocked main window in Object Mode.'
        if command == COPY_PANEL:
            return (True, '') if dock.panel_copy_available(context, hotbox=True) else (
                False, 'Requires an unlocked single view without local, rendered or XR display')
        if command == LOOK_THROUGH:
            return (True, '') if dock.look_target(context) else (
                False, 'Select one visible camera, light or object in an unlocked single view')
        if command == LOOK_OPTIONS:
            from . import look_through
            return (True, '') if look_through.can_set(context) else (
                False, 'Select a light or object. Existing cameras use their own clipping range.')
        if command in PANEL_EDITOR_LABELS and dock.hotbox_panel_available(context):
            if dock.panel_target_id(context, PANEL_EDITORS[command]) is None:
                return False, {
                    'panel.content_browser': 'Keep the existing file browser in this panel.',
                    'panel.render_view': 'Requires an existing Render Result and no other image in this panel.',
                    'panel.uv_editor': 'Keep the existing Image Editor mode in this panel.',
                    'panel.hypershade': 'Requires an active material and a free material editor in this panel.',
                    'panel.shape_editor': 'Requires existing shape keys and no other Dope Sheet mode in this panel.',
                    'panel.node_editor': 'Keep the existing node editor in this panel.',
                    'panel.create_node': 'Choose an editable material, Geometry Nodes modifier or compositor effect. Keep pinned editors.',
                }.get(command, 'Requires an unlocked panel outside modal editing')
        return (True, '') if dock.hotbox_panel_available(context) else (
            False, 'Requires an unlocked panel outside modal editing')
    if command in LISTS:
        return (True, '') if _call(context, command, execute=False) else (False, 'Requires a 3D viewport')
    if command in VIEW_STEPS:
        if _call(context, command, execute=False):
            return True, ''
        return False, ('No previous view available in this viewport' if command == VIEW_BACK else
                       'No next view available in this viewport')
    if command not in COMMANDS:
        return False, ''
    return (True, '') if _call(context, command, execute=False) else (False, COMMANDS[command][2])


def run(context, command):
    if command == BOUNDS:
        from . import flat_viewport
        return flat_viewport.toggle_bounds(context)
    if command == TWO_SIDED:
        if not available(context, command)[0]:
            return {'CANCELLED'}
        view = context.space_data
        target = not view.axismeld_two_sided_lighting
        view.axismeld_two_sided_lighting = target
        return {'FINISHED'} if view.axismeld_two_sided_lighting == target else {'CANCELLED'}
    if command in {FOG, FOG_OPTIONS}:
        from . import viewport_fog
        return viewport_fog.run(context, command)
    if command == SEQUENCE_TIME:
        return sequence_view.execute(context)
    if command in sequence_view.CUTS:
        from . import camera_cuts
        return camera_cuts.view_execute(context, command)
    if command in _EXTRA_ROWS:
        return _run_extra(context, command)
    if command in playblast_display.ROWS:
        return playblast_display.run(context, command)
    if command in FILM_FITS or command in VIEW_GUIDES:
        if not available(context, command)[0]:
            return {'CANCELLED'}
        view = context.space_data
        if command in VIEW_GUIDES:
            guide = VIEW_GUIDES[command]
            value = not getattr(view, guide)
            setattr(view, guide, value)
            return {'FINISHED'} if getattr(view, guide) == value else {'CANCELLED'}
        value = FILM_FITS[command][0]
        view.axismeld_film_fit_preview = 0 if view.axismeld_film_fit_preview == value else value
        return {'FINISHED'}
    if command in FRAME_CHOICES:
        if not available(context, command)[0]:
            return {'CANCELLED'}
        overlay = context.space_data.overlay
        if overlay.show_camera_guides != FRAME_CHOICES[command]:
            overlay.show_camera_guides = FRAME_CHOICES[command]
        return {'FINISHED'}
    if command == VIEWPORT_HUD:
        if not available(context, command)[0]:
            return {'CANCELLED'}
        view = context.space_data
        view.axismeld_viewport_hud = not view.axismeld_viewport_hud
        context.area.tag_redraw()
        return {'FINISHED'}
    if command in _VIEW_OPERATORS and not _viewport_context(context):
        return {'CANCELLED'}
    if command == CYCLE_RIG:
        from . import cycle_rig
        return cycle_rig.run(context)
    if command == FLAT_MESH or command in SELECTION_LABELS:
        from . import flat_viewport
        return flat_viewport.run(context, command)
    if command in {LOCK_CAMERA, UNDOABLE_MOVEMENT, XRAY_COMPONENTS}:
        return _view_toggle(command).run(context)
    if command == PANEL_STEREO:
        from . import stereo_camera
        return stereo_camera.run(context)
    if command in NEW_CAMERAS:
        from . import panel_camera_create
        return panel_camera_create.run(context, command)
    if command == BOOKMARK_OPTIONS:
        from bl_ui.space_axismeld_view import panel_action
        return panel_action(context, 'BOOKMARK_OPTIONS', execute=True)
    if command in PANEL_NAMES:
        return _open_popover(context, command)
    if command in {COPY_PANEL, DETACH_PANEL} or command in PANE_ACTIONS:
        return {'CANCELLED'}  # Window creation is restricted to the native release handler.
    if command in PANEL_LAYOUTS:
        if not available(context, command)[0]:
            return {'CANCELLED'}
        from . import adapter
        return adapter.run(context, 'view.toggle_quad', invoke=False)
    if command in PANEL_OBJECT_DIALOGS:
        return {'CANCELLED'}  # Only the object-window release path may dispatch these aliases.
    if command == 'panel.panel_editor':
        from . import window_preferences
        return window_preferences.run(context, 'preferences.panel_editor')
    if command in PANEL_ROWS:
        from bl_ui import space_axismeld_dock as dock
        if command in {REFERENCE_PANEL, EDIT_LAYOUTS}:
            def open_after_release(ctx, _token):
                if not available(ctx, command)[0]:
                    return {'CANCELLED'}
                if command == REFERENCE_PANEL:
                    from . import file_references
                    return file_references.run(ctx, file_references.EDITOR)
                import bpy
                return bpy.ops.wm.call_menu('INVOKE_DEFAULT', False, name='AXISMELD_MT_general_workspace')

            return dock._after_hotbox_release(context, open_after_release, defer=True)
        if command == LOOK_THROUGH:
            return dock.look_through_selected(context)
        if command == LOOK_OPTIONS:
            if not available(context, command)[0]:
                return {'CANCELLED'}
            uid = str(context.active_object.session_uid)

            def open_clipping(ctx, token):
                import bpy
                if not available(ctx, command)[0] or str(ctx.active_object.session_uid) != uid:
                    return {'CANCELLED'}
                return bpy.ops.view3d.axismeld_look_through_options('INVOKE_DEFAULT', False,
                                                            source_panel=token, target_uid=uid)

            return dock._after_hotbox_release(context, open_clipping, defer=True)
        return dock.hotbox_change_panel(context, PANEL_EDITORS[command])
    return _call(context, command, execute=True)
