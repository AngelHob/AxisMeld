# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only menu bindings and selection checks for confirmed object cleanup."""

CONSTRAINTS = 'edit.clear_object_constraints'
PATHS = 'edit.clear_motion_paths'
STATIC = 'edit.clear_static_channels'
STATIC_OPTIONS = STATIC + '.options'
ASSET = 'edit.clear_collection_asset'
ASSETS = 'edit.clear_all_collection_assets'
CHANNELS = 'edit.unlink_object_action'
CHANNEL_OPTIONS = CHANNELS + '.options'
LAYER_CLIPS = 'edit.unlink_layer_clips'
SEL_CLOTH = 'edit.clear_selected_cloth'
SEL_COLLISION = 'edit.clear_selected_collision'
SEL_SPH = 'edit.clear_selected_sph'
SEL_EMITTERS = 'edit.clear_selected_emitters'
SEL_FLUID = 'edit.clear_selected_fluid_inputs'
SEL_IK = 'edit.clear_selected_ik'
SEL_CONTROLS = 'edit.clear_selected_controls'
SEL_SCULPT = 'edit.clear_selected_sculpt'
SEL_MATERIALS = 'edit.detach_selected_materials'
PAIR_SPRINGS = 'edit.clear_pair_springs'
LAYER_CHANNELS = 'edit.unlink_layer_actions'
LAYER_STATIC = 'edit.clear_layer_static_channels'
EXPRESSIONS = 'edit.clear_object_expressions'
SCENE_EXPRESSIONS = 'edit.clear_scene_expressions'
RIGID = 'edit.clear_rigid_bodies'
LAYER_RIGID = 'edit.clear_layer_rigid_bodies'
LAYER_JOINTS = 'edit.clear_layer_rigid_constraints'
EXPRESSION_OPTIONS = EXPRESSIONS + '.options'
OPTIONS = {CHANNELS: CHANNEL_OPTIONS, STATIC: STATIC_OPTIONS, EXPRESSIONS: EXPRESSION_OPTIONS}
LAYER_PATHS = 'edit.clear_layer_motion_paths'
LAYER_CONSTRAINTS = 'edit.clear_layer_constraints'
STATIC_COMMANDS = frozenset((STATIC, STATIC_OPTIONS))
_UNLINK_HINT = ('Review visible selectable objects in this view layer. Unlink from collections and keep data '
                'with a fake user. Affects all view layers and rendering in this scene')
_UNLINK = {
    'cameras': ('DeleteAllCameras', 'Unlink Cameras from Scene...', 'CAMERA_DATA'),
    'lights': ('DeleteAllLights', 'Unlink Lights from Scene...', 'LIGHT_DATA'),
    'image_planes': ('DeleteAllImagePlanes', 'Unlink Image Empties from Scene...', 'IMAGE_DATA'),
    'sounds': ('DeleteAllSounds', 'Unlink Speakers from Scene...', 'SPEAKER'),
    'joints': ('DeleteAllJoints', 'Unlink Independent Static Armatures from Scene...', 'ARMATURE_DATA'),
    'strokes': ('DeleteAllStrokes', 'Unlink Static Grease Pencil Objects from Scene...', 'GREASEPENCIL'),
}
_UNLINK_COMMANDS = {'edit.unlink_layer_' + name: data for name, data in _UNLINK.items()}
BINDINGS = {
    ('maya.common.edit.delete_all_by_type.clips', 'DeleteAllClips'): (
        LAYER_CLIPS, 'Review visible independent objects including unselected ones. Unlink plain NLA clips, keeping tracks and Actions'),
    ('maya.common.edit.delete_all_by_type.ncloths', 'DeleteAllNCloths'): (
        SEL_CLOTH, 'Review cloth on selected isolated meshes at the cache start or earlier. All views and rendering are affected'),
    ('maya.common.edit.delete_all_by_type.nrigids', 'DeleteAllNRigids'): (
        SEL_COLLISION, 'Review Collision modifiers on selected meshes with no dependent simulations'),
    ('maya.common.edit.delete_all_by_type.nparticles', 'DeleteAllNParticles'): (
        SEL_SPH, 'Review independent SPH fluid emitters on selected meshes. Keep other particle types and baked caches'),
    ('maya.common.edit.delete_all_by_type.particles', 'DeleteAllParticles'): (
        SEL_EMITTERS, 'Review independent emitter particle systems on selected meshes. Hair and baked caches are protected'),
    ('maya.common.edit.delete_all_by_type.fluids', 'DeleteAllFluids'): (
        SEL_FLUID, 'Review selected mesh flows and effectors only in scenes without a fluid domain'),
    ('maya.common.edit.delete_all_by_type.ik_handles', 'DeleteAllIKHandles'): (
        SEL_IK, 'Review selected IK constraints on a static armature and keep all Empty targets, poles and bones'),
    ('maya.common.edit.delete_all_by_type.controllers', 'DeleteAllControllers'): (
        SEL_CONTROLS, 'Review bone Copy Location, Rotation, Scale and Transforms constraints with Empty targets. Keep the controllers'),
    ('maya.common.edit.delete_all_by_type.sculpt_objects', 'DeleteAllSculptObjects'): (
        SEL_SCULPT, 'Remove a managed Sphere Cast modifier on the selected mesh and keep its group and control object'),
    ('maya.common.edit.delete_all_by_type.shading_groups_and_materials', 'DeleteAllShadingGroupsAndMaterials'): (
        SEL_MATERIALS, 'Review slot links before clearing. Keep materials, slots and indices. Protect the last reference explicitly'),
    ('maya.common.edit.delete_all_by_type.dynamic_constraints', 'DeleteAllDynamicConstraints'): (
        PAIR_SPRINGS, 'Review enabled visible spring constraints between two selected rigid bodies. Remove checked components including limits, keep objects, and resimulate the world'),
    ('maya.common.edit.delete_by_type.non_particle_expressions', 'DeleteExpressions'): (
        EXPRESSIONS, 'Review scripted drivers on selected object transforms and custom numbers. Keep other drivers'),
    ('maya.common.edit.delete_all_by_type.non_particle_expressions', 'DeleteAllExpressions'): (
        SCENE_EXPRESSIONS, 'Review scene object expression drivers and skipped targets. Hidden and shared objects are protected'),
    ('maya.common.edit.delete_by_type.rigid_bodies', 'DeleteRigidBodies'): (
        RIGID, 'Remove rigid body components from selected objects. Keep the objects and recalculate physics'),
    ('maya.common.edit.delete_all_by_type.rigid_bodies', 'DeleteAllRigidBodies'): (
        LAYER_RIGID, 'Review all visible selectable rigid bodies in this layer. Keep objects and recalculate physics'),
    ('maya.common.edit.delete_all_by_type.rigid_constraints', 'DeleteAllRigidConstraints'): (
        LAYER_JOINTS, 'Review all visible selectable rigid body constraints. Remove components and keep controller objects'),
    ('maya.common.edit.delete_all_by_type.static_channels', 'DeleteAllStaticChannels'): (
        LAYER_STATIC, 'Review all objects in this view layer, including unselected objects. Remove only constant XYZ curves matching stored and evaluated values. Automatic action ranges may shrink'),
    **{('maya.common.edit.delete_all_by_type.' + name, data[0]): (
        'edit.unlink_layer_' + name,
        'Review visible independent static armatures including unselected ones. Unlink entire rigs from this scene and keep all bones with a fake user'
        if name == 'joints' else _UNLINK_HINT) for name, data in _UNLINK.items()},
    ('maya.common.edit.delete_by_type.channels', 'DeleteChannels'): (
        CHANNELS, 'Review selected objects and detach whole transform actions. Keep actions and keys for reassignment'),
    ('maya.common.edit.delete_all_by_type.channels', 'DeleteAllChannels'): (
        LAYER_CHANNELS, 'Review transform actions in the current view layer, including unselected objects. Keep keys'),
    ('maya.common.edit.delete_by_type.assets', 'DeleteSelectedContainers'): (
        ASSET, 'Review removal of the active collection asset mark and metadata, keeping its members'),
    ('maya.common.edit.delete_all_by_type.assets', 'DeleteAllContainers'): (
        ASSETS, 'Review local collection asset marks in this scene, including hidden and excluded collections'),
    ('maya.common.edit.delete_all_by_type.motion_paths', 'DeleteAllMotionPaths'): (
        LAYER_PATHS, 'Review visible selectable local objects in this layer, including unselected ones. Keep animation'),
    ('maya.common.edit.delete_all_by_type.constraints', 'DeleteAllConstraints'): (
        LAYER_CONSTRAINTS, 'Review visible selectable local objects in this layer, including unselected ones. No baking, poses may change'),
    ('maya.common.edit.delete_by_type.static_channels', 'DeleteStaticChannels'): (
        STATIC, 'Confirm removing constant XYZ transform curves from unshared actions on selected objects'),
    ('maya.common.edit.delete_by_type.constraints', 'DeleteConstraints'): (
        CONSTRAINTS, 'Confirm clearing all object constraints on selected objects, including Follow Path'),
    ('maya.common.edit.delete_by_type.motion_paths', 'DeleteMotionPaths'): (
        PATHS, 'Confirm clearing selected object motion path caches without removing animation'),
}
ROWS = {value[0]: row for (row, _), value in BINDINGS.items()}
ROWS.update({option: ROWS[body] + '.options' for body, option in OPTIONS.items()})
COMMANDS = frozenset(ROWS)
LABELS = {**{key: data[1] for key, data in _UNLINK_COMMANDS.items()},
          LAYER_CLIPS: 'Unlink Plain NLA Clips…',
          SEL_CLOTH: 'Remove Selected Cloth Modifiers…',
          SEL_COLLISION: 'Remove Selected Collision Modifiers…',
          SEL_SPH: 'Remove Selected SPH Emitter Systems…',
          SEL_EMITTERS: 'Remove Selected Emitter Systems…',
          SEL_FLUID: 'Remove Selected Fluid Sources and Effectors…',
          SEL_IK: 'Remove Empty-Target IK on Selected Armature…',
          SEL_CONTROLS: 'Remove Empty Copy Constraints on Selected Armature…',
          SEL_SCULPT: 'Remove Managed Sphere Cast…',
          SEL_MATERIALS: 'Detach Selected Mesh Materials…',
          PAIR_SPRINGS: 'Remove Spring Constraints Between Selected Bodies…',
          EXPRESSIONS: 'Remove Selected Object Expression Drivers…',
          SCENE_EXPRESSIONS: 'Remove Scene Object Expression Drivers…',
          RIGID: 'Remove Selected Rigid Bodies…',
          LAYER_RIGID: 'Remove View Layer Rigid Bodies…',
          LAYER_JOINTS: 'Remove View Layer Rigid Body Constraints…',
          LAYER_STATIC: 'View Layer Static Transform Channels...',
          CHANNELS: 'Detach Object Transform Actions...', LAYER_CHANNELS: 'Detach View Layer Transform Actions...',
          ASSET: 'Active Collection Asset Mark...', ASSETS: 'Scene Collection Asset Marks...',
          LAYER_PATHS: 'View Layer Object Motion Path Caches...',
          LAYER_CONSTRAINTS: 'View Layer Object Constraints...',
          STATIC: 'Static Transform Channels...',
          CONSTRAINTS: 'Object Constraints...', PATHS: 'Object Motion Path Caches...'}
ICONS = {**{key: data[2] for key, data in _UNLINK_COMMANDS.items()},
         LAYER_CLIPS: 'NLA',
         SEL_CLOTH: 'MOD_CLOTH',
         SEL_COLLISION: 'MOD_PHYSICS',
         SEL_SPH: 'PARTICLE_POINT',
         SEL_EMITTERS: 'MOD_PARTICLES',
         SEL_FLUID: 'MOD_FLUIDSIM',
         SEL_IK: 'CON_KINEMATIC',
         SEL_CONTROLS: 'CON_TRANSFORM',
         SEL_SCULPT: 'MOD_CAST',
         SEL_MATERIALS: 'MATERIAL',
         PAIR_SPRINGS: 'CONSTRAINT',
         EXPRESSIONS: 'DRIVER',
         SCENE_EXPRESSIONS: 'DRIVER_TRANSFORM',
         RIGID: 'RIGID_BODY',
         LAYER_RIGID: 'PHYSICS',
         LAYER_JOINTS: 'RIGID_BODY_CONSTRAINT',
         LAYER_STATIC: 'FCURVE', CHANNELS: 'ACTION', LAYER_CHANNELS: 'ACTION', ASSET: 'ASSET_MANAGER', ASSETS: 'ASSET_MANAGER', LAYER_PATHS: 'TRACKING',
         LAYER_CONSTRAINTS: 'CONSTRAINT', STATIC: 'FCURVE', CONSTRAINTS: 'CONSTRAINT', PATHS: 'TRACKING'}


def _cleanup(command):
    if command == LAYER_CLIPS:
        from . import clip_unlink
        return clip_unlink
    if command in {SEL_CLOTH, SEL_COLLISION, SEL_EMITTERS, SEL_SPH, SEL_FLUID}:
        from . import simulation_cleanup
        return simulation_cleanup
    if command in {SEL_IK, SEL_CONTROLS, SEL_SCULPT}:
        from . import rig_cleanup
        return rig_cleanup
    if command in {SEL_MATERIALS}:
        from . import material_detach
        return material_detach
    if command in {PAIR_SPRINGS}:
        from . import dynamic_links
        return dynamic_links
    if command in {EXPRESSIONS, EXPRESSION_OPTIONS, SCENE_EXPRESSIONS}:
        from . import driver_cleanup
        return driver_cleanup
    if command in {RIGID, LAYER_RIGID, LAYER_JOINTS}:
        from . import rigid_cleanup
        return rigid_cleanup
    if command == LAYER_STATIC:
        from . import layer_static
        return layer_static
    if command in _UNLINK_COMMANDS:
        from . import type_unlink
        return type_unlink
    if command in {CHANNELS, CHANNEL_OPTIONS, LAYER_CHANNELS}:
        from . import channel_cleanup
        return channel_cleanup
    if command in {ASSET, ASSETS}:
        from . import asset_cleanup
        return asset_cleanup
    if command in {LAYER_PATHS, LAYER_CONSTRAINTS}:
        from . import layer_cleanup
        return layer_cleanup
    return None


def _selection(context, command):
    if command not in {STATIC, STATIC_OPTIONS, CONSTRAINTS, PATHS}:
        return (), 'Unknown object cleanup command'
    if (context.mode != 'OBJECT' or context.area.type != 'VIEW_3D' or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing):
        return (), 'Requires an idle 3D Viewport in Object Mode'
    undo = context.preferences.edit
    if not undo.use_global_undo or not undo.undo_steps:
        return (), 'Enable Global Undo before clearing object data'
    selected = tuple(context.selected_objects)
    if not selected or context.active_object not in selected:
        return (), 'Select the active object'
    if (any(obj.library or obj.override_library or not obj.is_editable or obj.mode != 'OBJECT' or
            not obj.select_get(view_layer=context.view_layer) for obj in selected) or
            set(selected) != set(context.selected_editable_objects)):
        return (), 'Select only editable local objects'
    if command in STATIC_COMMANDS:
        if any(not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)
               for obj in selected):
            return (), 'Source selection is unavailable'
        from . import static_channels
        return static_channels.selection(selected)
    import bpy
    if command == CONSTRAINTS:
        if not any(obj.constraints for obj in selected):
            return (), 'Selected objects have no object constraints'
        op = bpy.ops.object.constraints_clear
    else:
        if not any(obj.motion_path for obj in selected):
            return (), 'Selected objects have no cached object motion paths'
        op = bpy.ops.object.paths_clear
    if not op.poll():
        return (), 'Object cleanup is unavailable in this context'
    return selected, ''


def available(context, command):
    try:
        backend = _cleanup(command)
        if backend:
            return backend.available(context, command)
        selected, reason = _selection(context, command)
        return bool(selected), reason
    except (AttributeError, ReferenceError, RuntimeError, TypeError):
        return False, 'Source selection is unavailable'


def run(context, command):
    backend = _cleanup(command)
    if backend:
        return backend.run(context, command)
    if not available(context, command)[0]:
        return {'CANCELLED'}
    import bpy
    return bpy.ops.object.axismeld_edit_by_type('INVOKE_DEFAULT', True, command=command)


def hotbox(context, command):
    from bl_ui import space_axismeld_dock as dock
    from .edit_by_type_ui import _targets
    if not available(context, command)[0] or not dock.hotbox_editor_available(context):
        return {'CANCELLED'}
    backend = _cleanup(command)

    def snapshot(ctx):
        return backend.target(ctx, command) if backend else _targets(ctx, command)[0]

    source = snapshot(context)

    def after_release(ctx, _token):
        if not source or source != snapshot(ctx):
            return {'CANCELLED'}
        return run(ctx, command)

    return dock._after_hotbox_release(context, after_release, defer=True)
