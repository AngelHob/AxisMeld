# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session-only Playblast visibility. Never write a source viewport or Scene."""

from itertools import count

from .viewport_roles import LEGACY_MASK, PLAYBLAST_ROLES, supported_bits, supported_mask
from . import view_target_filters

TYPES = ('mesh', 'curve', 'surf', 'meta', 'font', 'curves', 'pointcloud', 'volume',
         'armature', 'lattice', 'empty', 'grease_pencil', 'camera', 'light', 'speaker', 'light_probe')
GROUPS = {
    'geometry': ('mesh', 'curve', 'surf', 'meta', 'font'),
    'effects': ('curves', 'volume', 'pointcloud'),
    'rigging': ('armature', 'lattice', 'empty'),
    'lighting': ('camera', 'light', 'light_probe'),
    'utilities': ('grease_pencil', 'speaker'),
}
_BITS = {'playblast.' + name: 1 << i for i, name in enumerate(TYPES)}
_BITS.update({'playblast.' + group: sum(_BITS['playblast.' + name] for name in names)
              for group, names in GROUPS.items()})
_ALL = (1 << len(TYPES)) - 1
_OVERRIDE = 'playblast.override'
_IMAGES = 'playblast.image_planes'
_NO_IMAGES = 'Image Empty overrides require an updated application and a Maya viewport'
_ATTACHED_HAIR = 'playblast.follicles'
_NO_HAIR = 'Enable Hair Curves in Playblast first'
_NO_EMPTIES = 'Enable Empties in Playblast first'
ROLES = tuple(PLAYBLAST_ROLES)
_ROLE_BITS = {'playblast.' + name: row[0] for name, row in PLAYBLAST_ROLES.items()}
_ROLE_ALL = sum(_ROLE_BITS.values())
_TARGETS = {'playblast.' + key.lower(): key for key in view_target_filters.ROWS}
_OVERLAY_FIELDS = ('show_floor', 'show_ortho_grid', 'show_object_origins', 'show_motion_paths',
                   'show_outline_selected', 'show_annotation')
_OVERLAY_ALL = (1 << len(_OVERLAY_FIELDS)) - 1
_GRID = 'playblast.grid'
_OVERLAYS = {
    _GRID: (3, 'Viewport Grid', '视区网格'),
    'playblast.pivots': (1 << 2, 'Object Origins', '物体原点'),
    'playblast.motion_trails': (1 << 3, 'Motion Paths', '运动路径'),
    'playblast.selection_highlighting': (1 << 4, 'Selection Outline', '选中轮廓'),
    'playblast.blue_pencil': (1 << 5, '3D Annotations', '三维标注'),
}
_EDIT_OVERLAYS = {
    'playblast.nurbs_cvs': (1, 'Surface Control Points', '曲面控制点'),
    'playblast.nurbs_hulls': (2, 'Surface Hulls', '曲面控制网格'),
    'playblast.clip_ghosts': (4, 'Grease Pencil Onion Skins', '蜡笔洋葱皮'),
    'playblast.dimensions': (8, 'Mesh Measurements', '网格测量值'),
}
_EDIT_ALL = sum(row[0] for row in _EDIT_OVERLAYS.values())
_EDIT_HINT = 'Allow an existing edit overlay in Playblast. Never turn on hidden labels or controls.'
_NEED_SURFACE = 'Enable surfaces in Playblast and show these controls in Surface Edit Mode first'
_NEED_GHOSTS = ('Enable Grease Pencil in Playblast, show onion skins in Solid or Material Preview '
                'and exit multi-frame editing')
_NEED_MEASUREMENTS = 'Enable meshes in Playblast and show measurements and text in Mesh Edit Mode first'
_NO_OVERLAYS = 'Playblast overlay overrides require an updated application'
_OVERLAYS_OFF = 'Enable overlays in the source viewport first'
_OVERLAY_HINT = 'Allow this overlay in Playblast without changing the source viewport.'
_PLUGINS = 'playblast.plugins'
_SHAPES = 'playblast.plugin_shapes'
_PLUGIN_ROWS = (_PLUGINS, _SHAPES)
_ANNOTATION = _OVERLAYS['playblast.blue_pencil'][0]
_LINE_HINT = 'Include static Custom Pose VR landmarks as foreground lines.'
_PLUGINS_HINT = 'Include static VR landmarks and allow 3D annotations in this Playblast.'
_NO_LINES = 'Show Custom Pose VR landmarks, gizmos and overlays in Object Mode, Solid or Wireframe'
_HANDLES = 'playblast.handles'
_HANDLES_HINT = 'Include marked selection handles in the Playblast copy only.'
_NO_HANDLES = 'Use Object Mode, Solid or Wireframe shading and overlays for Playblast handles'
_HUD = 'playblast.hud'
_NO_HUD = 'Playblast Frame HUD requires an updated application'
_STAMP_ON = 'Turn off Stamp Output before adding frame numbers to Playblast'
_HUD_HINT = 'Burn the frame number and timecode into the Playblast output copy.'
COMMANDS = (_OVERRIDE, _HUD, _HANDLES, *_PLUGIN_ROWS, 'playblast.all', 'playblast.none', *_BITS, *_ROLE_BITS, _IMAGES, *_OVERLAYS,
            *_EDIT_OVERLAYS, *_TARGETS)
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)
# (enabled, visible types, revision, hidden roles, image empties, overlays, frame HUD, allowed edit overlays, handles, VR lines).
_settings = {}
_revisions = count(1)


PARENT = 'maya.pane.show.playblast_display'
# Keep Maya row IDs for the matching entries. Extra native types have their own IDs.
ROWS = {
    'playblast.override': (PARENT + '.override_viewport', 'Override Viewport Display', '覆盖视口显示'),
    'playblast.all': (PARENT + '.all', 'Show All', '全部显示'),
    'playblast.none': (PARENT + '.none', 'Hide All', '全部隐藏'),
    'playblast.geometry': (PARENT + '.curves_surfaces', 'Geometry', '几何体'),
    'playblast.mesh': (PARENT + '.polygons', 'Meshes', '网格'),
    'playblast.curve': (PARENT + '.nurbs_curves', 'Curves', '曲线'),
    'playblast.surf': (PARENT + '.nurbs_surfaces', 'Surfaces', '曲面'),
    'playblast.meta': ('panel.playblast.meta', 'Metaballs', '融球'),
    'playblast.font': ('panel.playblast.font', 'Text', '文字'),
    'playblast.effects': (PARENT + '.fx', 'Effects', '特效'),
    'playblast.curves': (PARENT + '.hair_systems', 'Hair Curves', '毛发曲线'),
    'playblast.volume': ('panel.playblast.volume', 'Volumes', '体积'),
    'playblast.pointcloud': ('panel.playblast.pointcloud', 'Point Clouds', '点云'),
    'playblast.rigging': (PARENT + '.rigging_animation', 'Rigging', '绑定'),
    'playblast.armature': (PARENT + '.joints', 'Armatures', '骨架'),
    **{key: (PARENT + '.' + action.lower(), *view_target_filters.ROWS[action][3:])
       for key, action in _TARGETS.items()},
    'playblast.lattice': (PARENT + '.deformers', 'Lattices', '晶格'),
    'playblast.empty': (PARENT + '.locators', 'Empties', '空物体'),
    _IMAGES: (PARENT + '.image_planes', 'Image Empties', '图像空物体'),
    'playblast.lighting': (PARENT + '.lighting_shading_rendering', 'Cameras and Lighting', '摄影机和灯光'),
    'playblast.camera': (PARENT + '.cameras', 'Cameras', '摄影机'),
    'playblast.light': (PARENT + '.lights', 'Lights', '灯光'),
    'playblast.light_probe': ('panel.playblast.light_probe', 'Light Probes', '光照探头'),
    'playblast.utilities': (PARENT + '.viewport_utilities', 'Other Objects', '其他物体'),
    'playblast.grease_pencil': (PARENT + '.strokes', 'Grease Pencil', '蜡笔'),
    'playblast.speaker': ('panel.playblast.speaker', 'Speakers', '扬声器'),
    _PLUGINS: (PARENT + '.plugins', 'VR Landmarks and Annotations', 'VR 地标及批注'),
    _SHAPES: (PARENT + '.plugin_shapes', 'Static VR Landmarks', '静态 VR 地标'),
    **{key: (PARENT + '.' + key.partition('.')[2], en, zh) for key, (_, en, zh) in _OVERLAYS.items()},
    **{key: (PARENT + '.' + key.partition('.')[2], en, zh) for key, (_, en, zh) in _EDIT_OVERLAYS.items()},
    _HANDLES: (PARENT + '.handles', 'Selection Handles', '选择手柄'),
    _HUD: (PARENT + '.hud', 'Frame Number and Timecode', '帧号和时间码'),
    **{'playblast.' + name: (PARENT + '.' + name, row[3], row[4]) for name, row in PLAYBLAST_ROLES.items()},
}
_PLAIN = {'playblast.all', 'playblast.none'}
_GROUPS = {'playblast.' + name for name in GROUPS}
SECTIONS = {*_GROUPS, 'playblast.all', 'playblast.construction_planes', _GRID}
_ROLE_HINT = 'Allow this role in Playblast. Object types and other visibility filters still apply.'
_ROLE_UNAVAILABLE = 'Playblast role overrides require an updated application'
HINT = 'Playblast display only. Object, collection and overlay visibility still applies.'


def _supported():
    import bpy
    try:
        prop = bpy.ops.render.opengl.get_rna_type().properties.get('axismeld_playblast_types')
        return bool(prop and prop.type == 'INT' and prop.hard_min <= 0 and prop.hard_max >= _ALL)
    except _ERRORS:
        return False


def _key(window, area):
    return (window.as_pointer(), window.workspace.session_uid, window.screen.session_uid,
            window.scene.session_uid, window.view_layer.as_pointer(), area.as_pointer(),
            area.spaces.active.as_pointer())


def _source(context):
    window, area = context.window, context.area
    if (not window or window.screen != context.screen or window.scene != context.scene or
            window.workspace != context.workspace or window.view_layer != context.view_layer or
            not area or area.type != 'VIEW_3D' or area.spaces.active != context.space_data or
            not context.region or context.region.type != 'WINDOW' or not context.region_data or
            context.region.width < 2 or context.region.height < 2 or
            area not in tuple(window.screen.areas) or context.region not in tuple(area.regions)):
        return None
    return _key(window, area)


def _prune(context):
    if not _settings:
        return
    import bpy
    # Inactive workspaces and inactive editors still own their views. They must not
    # lose their saved filter just because another viewport started a Playblast.
    windows = {win.as_pointer() for win in context.window_manager.windows}
    workspaces = {ws.session_uid for ws in bpy.data.workspaces}
    screens = {screen.session_uid: screen for screen in bpy.data.screens}
    scenes = {scene.session_uid: scene for scene in bpy.data.scenes}
    for key in tuple(_settings):
        window, workspace, screen, scene, layer, area, space = key
        owner, stage = screens.get(screen), scenes.get(scene)
        if (window not in windows or workspace not in workspaces or not owner or not stage or
                not any(v.as_pointer() == layer for v in stage.view_layers) or
                not any(a.as_pointer() == area and any(
                    s.type == 'VIEW_3D' and s.as_pointer() == space for s in a.spaces) for a in owner.areas)):
            del _settings[key]


def _viewport(view):
    return sum(1 << i for i, name in enumerate(TYPES) if getattr(view, 'show_object_viewport_' + name))


def capture(context):
    """Confirmation state. A hidden custom value is never sent in follow mode."""
    key = _source(context)
    if not key:
        raise ValueError('Source window is unavailable')
    enabled, bits, revision = _settings.get(key, (False, 0, 0))[:3]
    view = context.space_data
    return (bits if enabled and _supported() else -1, _viewport(view), revision,
            bool(view.region_quadviews))


def capture_roles(context, override):
    """Return the override, source bits and the mask supported by both RNA properties."""
    import bpy
    view = context.space_data
    source = getattr(view, 'axismeld_hidden_roles', -1)
    if not isinstance(source, int) or not 0 <= source <= _ROLE_ALL:
        return -1, -1, 0
    supported = 0
    try:
        prop = bpy.ops.render.opengl.get_rna_type().properties.get('axismeld_playblast_hidden_roles')
        if prop and prop.type == 'INT' and prop.hard_min <= -1 and prop.hard_max >= LEGACY_MASK:
            supported = supported_mask(view) & supported_bits(prop.hard_max)
    except _ERRORS:
        pass
    previous = _settings.get(_source(context)) if supported and override >= 0 else None
    hidden = previous[3] if previous and previous[0] else -1
    return (hidden & supported if hidden >= 0 else -1), source, supported


def capture_images(context, override):
    """Only a type override can replace the viewport's separate image-empty filter."""
    import bpy
    from .modeling_common_ops import image_filter_supported
    if not image_filter_supported(context):
        return -1, 1, False
    source = int(context.space_data.axismeld_show_image_empties)
    try:
        prop = bpy.ops.render.opengl.get_rna_type().properties.get('axismeld_playblast_image_empties')
        supported = bool(prop and prop.type == 'INT' and prop.hard_min <= -1 and prop.hard_max >= 1)
    except _ERRORS:
        supported = False
    previous = _settings.get(_source(context)) if supported and override >= 0 else None
    return (previous[4] if previous and previous[0] else -1), source, supported


def capture_overlays(context, override):
    """Read both grid flags. The overlay master switch always belongs to the source."""
    import bpy
    overlay = context.space_data.overlay
    master = bool(overlay.show_overlays)
    try:
        source = sum(1 << i for i, field in enumerate(_OVERLAY_FIELDS) if getattr(overlay, field))
    except _ERRORS:
        return -1, -1, False, master
    try:
        prop = bpy.ops.render.opengl.get_rna_type().properties.get('axismeld_playblast_overlays')
        supported = bool(prop and prop.type == 'INT' and prop.hard_min <= -1 and prop.hard_max >= _OVERLAY_ALL)
    except _ERRORS:
        supported = False
    previous = _settings.get(_source(context)) if supported and override >= 0 else None
    return (previous[5] if previous and previous[0] else -1), source, supported, master


def capture_edit_overlays(context, override):
    """Allowed mask, available source overlays, native support and exact measurement settings."""
    import bpy
    from .modeling_common_ops import MEASUREMENT_FIELDS
    try:
        prop = bpy.ops.render.opengl.get_rna_type().properties.get('axismeld_playblast_edit_overlays')
        if not (prop and prop.type == 'INT' and prop.hard_min <= -1 and prop.hard_max >= _EDIT_ALL):
            return -1, 0, False, 0
        view, source, measures = context.space_data, 0, 0
        overlay = view.overlay
        if overlay.show_overlays:
            if context.mode == 'EDIT_SURFACE':
                source = int(view.axismeld_surface_cvs) | (int(overlay.show_surface_hulls) << 1)
            elif context.mode == 'EDIT_MESH' and overlay.show_text:
                measures = sum(1 << i for i, field in enumerate(MEASUREMENT_FIELDS) if getattr(overlay, field))
                if measures:
                    source = 8
            if (view.shading.type in {'SOLID', 'MATERIAL'} and overlay.use_gpencil_onion_skin and
                    (context.mode == 'OBJECT' or not context.tool_settings.use_grease_pencil_multi_frame_editing)):
                source |= 4
        previous = _settings.get(_source(context)) if override >= 0 else None
        allowed = previous[7] if previous and previous[0] else -1
        return allowed, source, True, measures
    except _ERRORS:
        return -1, 0, False, 0


def _edit_row(command, types, captured):
    allowed, source, supported, _measures = captured
    if not supported:
        return False, _NO_OVERLAYS, False
    bit = _EDIT_OVERLAYS[command][0]
    if command == 'playblast.dimensions':
        parent, reason = 'playblast.mesh', _NEED_MEASUREMENTS
    elif command == 'playblast.clip_ghosts':
        parent, reason = 'playblast.grease_pencil', _NEED_GHOSTS
    else:
        parent, reason = 'playblast.surf', _NEED_SURFACE
    if not (source & bit and types & _BITS[parent]):
        return False, reason, False
    return True, _EDIT_HINT, bool(allowed & bit)


def edit_overlay_changes(types, captured):
    if types < 0:
        return ()
    return tuple((label, False) for key, (_, label, _) in _EDIT_OVERLAYS.items()
                 if (status := _edit_row(key, types, captured))[0] and not status[2])


def capture_handles(context, override):
    """Explicit output choice and current eligibility. Never use the interactive show bit."""
    import bpy
    try:
        prop = bpy.ops.render.opengl.get_rna_type().properties.get('axismeld_playblast_handles')
        view = context.space_data
        can_draw = bool(prop and prop.type == 'BOOLEAN' and context.mode == 'OBJECT' and
                        view.shading.type in {'SOLID', 'WIREFRAME'} and view.overlay.show_overlays)
        previous = _settings.get(_source(context)) if override >= 0 else None
        return bool(previous and previous[0] and previous[8]), can_draw
    except _ERRORS:
        return False, False


def capture_lines(context, override):
    """Only an explicit per-view choice can include extension guides in output."""
    import bpy
    previous = _settings.get(_source(context)) if override >= 0 else None
    selected = bool(previous and len(previous) > 9 and previous[0] and previous[9])
    if override < 0:
        return False, False
    try:
        view = context.space_data
        if context.mode != 'OBJECT' or view.shading.type not in {'SOLID', 'WIREFRAME'}:
            return selected, False
        prop = bpy.ops.render.opengl.get_rna_type().properties.get('axismeld_playblast_lines')
        if prop and prop.type == 'STRING' and hasattr(view.shading, 'vr_show_landmarks'):
            from . import plugin_vr_shapes
            return selected, plugin_vr_shapes.available(context)
    except _ERRORS:
        pass
    return selected, False


def line_snapshot(context, override):
    """Empty means off. None means requested but not drawable in this view."""
    selected, eligible = capture_lines(context, override)
    if not selected:
        return ''
    if not eligible:
        return None
    from . import plugin_vr_shapes
    return ';'.join(','.join(format(value, '.9g') for value in line)
                    for line in plugin_vr_shapes.segments(context))


def _plugin_mark(command, lines, overlays):
    return bool(lines and (command == _SHAPES or (overlays >= 0 and overlays & _ANNOTATION)))


def capture_hud(context, override):
    """Only an explicit session choice can burn a frame into the output."""
    import bpy
    stamp = bool(context.scene.render.use_stamp)
    try:
        prop = bpy.ops.render.opengl.get_rna_type().properties.get('axismeld_playblast_frame_hud')
        supported = bool(prop and prop.type == 'BOOLEAN')
    except _ERRORS:
        supported = False
    previous = _settings.get(_source(context)) if supported and override >= 0 else None
    return bool(previous and previous[0] and previous[6]), stamp, supported


def overlay_changes(context, state):
    custom, source, supported, master = state
    if not supported or not master or custom < 0:
        return ()
    return tuple((label, bool(custom & bit)) for key, (_, label, _) in _OVERLAYS.items()
                 if (custom ^ source) & (bit := _overlay_mask(context, key)))


def _overlay_mask(context, command):
    if command not in _PLAIN and command != _GRID:
        return _OVERLAYS[command][0]
    region = context.region_data
    grid = 2 if region.is_orthographic_side_view and not region.is_perspective else 1
    return grid if command == _GRID else (_OVERLAY_ALL & ~_OVERLAYS[_GRID][0]) | grid


def mask(context):
    try:
        return capture(context)[0]
    except _ERRORS:
        return -1


def available(context, command):
    try:
        key = _source(context)
        if command not in COMMANDS or not key:
            return False, 'Source window is unavailable'
        if not _supported():
            return False, 'Playblast display overrides require an updated application'
        if command in _ROLE_BITS and not (_ROLE_BITS[command] & capture_roles(context, -1)[2]):
            return False, _ROLE_UNAVAILABLE
        if context.window_manager.is_interface_locked:
            return False, 'Stop playback or rendering before starting a Playblast'
        if command != _OVERRIDE and not _settings.get(key, (False,))[0]:
            return False, 'Enable the Playblast display override first'
        if command in _TARGETS and not view_target_filters.editable(context):
            return False, view_target_filters.UNAVAILABLE
        if command == _ATTACHED_HAIR and not (_settings[key][1] & _BITS['playblast.curves']):
            return False, _NO_HAIR
        if command in _PLUGIN_ROWS:
            selected, eligible = capture_lines(context, _settings[key][1])
            if command == _PLUGINS:
                _, _, supported, master = capture_overlays(context, _settings[key][1])
                eligible = eligible and supported and master
            if not eligible and not (selected and command == _SHAPES):
                return False, _NO_LINES
        if command == _HANDLES:
            selected, can_draw = capture_handles(context, _settings[key][1])
            if not selected and not can_draw:
                return False, _NO_HANDLES
        if command == _HUD:
            selected, stamp, supported = capture_hud(context, _settings[key][1])
            if not supported:
                return False, _NO_HUD
            if stamp and not selected:
                return False, _STAMP_ON
        if command in _EDIT_OVERLAYS:
            active = _settings[key][1]
            ok, why, _mark = _edit_row(command, active, capture_edit_overlays(context, active))
            return ok, '' if ok else why
        if command in _OVERLAYS:
            _, _, supported, master = capture_overlays(context, -1)
            if not supported:
                return False, _NO_OVERLAYS
            if not master:
                return False, _OVERLAYS_OFF
        if command == _IMAGES:
            if not capture_images(context, -1)[2]:
                return False, _NO_IMAGES
            if not (_settings[key][1] & _BITS['playblast.empty']):
                return False, _NO_EMPTIES
        return True, ''
    except _ERRORS:
        return False, 'Source window is unavailable'


def _state(key, bits, enabled, hidden):
    if key in _ROLE_BITS:
        return not (hidden & _ROLE_BITS[key]) if hidden >= 0 else None
    if key in _PLAIN:
        return None
    if key == _OVERRIDE:
        return enabled
    selected = _BITS[key]
    return (bits & selected) == selected


def menu_state(context):
    """Read the source once for the whole menu. Execution always re-resolves it."""
    ok, reason = available(context, _OVERRIDE)
    try:
        active, source, _revision, _quad = capture(context)
        custom, viewport, supported = capture_roles(context, active)
        hidden = custom if custom >= 0 else viewport
        handles, can_draw = capture_handles(context, active)
        lines, can_draw_lines = capture_lines(context, active)
        frame_hud, stamp, hud_supported = capture_hud(context, active)
        image_override, view_images, can_override = capture_images(context, active)
        target_mask = view_target_filters.capture(context, active >= 0)[0]
        target_editable = target_mask >= 0 and view_target_filters.editable(context)
        edit_overlays = capture_edit_overlays(context, active)
        saved, inherited, can_overlay, master = capture_overlays(context, active)
        overlays = saved if saved >= 0 else inherited
    except _ERRORS:
        active, source, hidden, supported = -1, 0, -1, False
        image_override, view_images, can_override = -1, 1, False
        overlays, can_overlay, master = 0, False, False
        target_mask, target_editable = -1, False
        edit_overlays = -1, 0, False, 0
        handles, can_draw = False, False
        lines, can_draw_lines = False, False
        frame_hud, stamp, hud_supported = False, False, False
        ok, reason = False, 'Source window is unavailable'
    enabled = active >= 0
    bits = active if enabled else source
    status = {}
    for key in ROWS:
        editable = ok and (key == _OVERRIDE or enabled)
        why = HINT if editable else reason or 'Enable the Playblast display override first'
        if key in _PLUGIN_ROWS:
            allowed = can_draw_lines and (key == _SHAPES or (can_overlay and master))
            if editable:
                why = (_PLUGINS_HINT if key == _PLUGINS else _LINE_HINT) if allowed else _NO_LINES
            mark = _plugin_mark(key, lines, overlays)
            status[key] = editable and (allowed or (key == _SHAPES and lines)), why, mark
            continue
        if key == _HANDLES:
            if editable:
                why = _HANDLES_HINT if can_draw else _NO_HANDLES
            status[key] = editable and (can_draw or handles), why, handles
            continue
        if key == _HUD:
            if not hud_supported:
                editable, why = False, reason or _NO_HUD
            elif editable and stamp:
                editable, why = frame_hud, _STAMP_ON
            elif editable:
                why = _HUD_HINT
            status[key] = editable, why, frame_hud
            continue
        if key in _TARGETS:
            bit = view_target_filters.ROWS[_TARGETS[key]][0]
            if editable:
                why = (view_target_filters.PLAYBLAST_HINT if target_editable else
                       view_target_filters.UNAVAILABLE)
            status[key] = editable and target_editable, why, target_mask >= 0 and not (target_mask & bit)
            continue
        if key in _EDIT_OVERLAYS:
            allowed, hint, mark = _edit_row(key, bits, edit_overlays)
            status[key] = editable and allowed, hint if editable else why, mark
            continue
        if key in _OVERLAYS:
            if not can_overlay:
                editable, why = False, reason or _NO_OVERLAYS
            elif editable and not master:
                editable, why = False, _OVERLAYS_OFF
            elif editable:
                why = _OVERLAY_HINT
            mark = master and overlays >= 0 and bool(overlays & _overlay_mask(context, key))
            status[key] = editable, why, mark
            continue
        if key in _ROLE_BITS:
            if not (supported & _ROLE_BITS[key]):
                status[key] = False, reason or _ROLE_UNAVAILABLE, None
                continue
            if key == _ATTACHED_HAIR and not bits & _BITS['playblast.curves']:
                status[key] = False, _NO_HAIR if editable else why, False
                continue
            if editable:
                why = _ROLE_HINT
        if key == _IMAGES:
            parent = bool(bits & _BITS['playblast.empty'])
            if not can_override:
                editable, why = False, reason or _NO_IMAGES
            elif editable and not parent:
                editable, why = False, _NO_EMPTIES
            elif editable:
                why = 'Allow image empties in Playblast without changing camera backgrounds.'
            status[key] = editable, why, parent and bool(image_override if image_override >= 0 else view_images)
            continue
        status[key] = editable, why, _state(key, bits, enabled, hidden)
    return status


def checked(context, command):
    if command not in COMMANDS:
        return False
    try:
        active, source, _revision, _quad = capture(context)
        custom, viewport, supported = capture_roles(context, active)
        if command in _ROLE_BITS and not (supported & _ROLE_BITS[command]):
            return False
        if command in _TARGETS or command == 'playblast.all':
            target_mask = view_target_filters.capture(context, active >= 0)[0]
            if command in _TARGETS:
                return target_mask >= 0 and not (target_mask & view_target_filters.ROWS[_TARGETS[command]][0])
            if target_mask > 0:
                return False
        if command == _ATTACHED_HAIR and not (active if active >= 0 else source) & _BITS['playblast.curves']:
            return False
        if command in _PLUGIN_ROWS or command == 'playblast.none':
            lines = capture_lines(context, active)[0]
            if command in _PLUGIN_ROWS:
                saved, inherited, _supported, _master = capture_overlays(context, active)
                return _plugin_mark(command, lines, saved if saved >= 0 else inherited)
            if lines:
                return False
        if command == _HANDLES or command in _PLAIN:
            handles, can_draw = capture_handles(context, active)
            if command == _HANDLES:
                return handles
            if (handles or can_draw) and handles != (command == 'playblast.all'):
                return False
        if command == _HUD:
            return capture_hud(context, active)[0]
        if command == 'playblast.none' and capture_hud(context, active)[0]:
            return False
        if command in _EDIT_OVERLAYS or command in _PLAIN:
            edits = capture_edit_overlays(context, active)
            if command in _EDIT_OVERLAYS:
                return _edit_row(command, active if active >= 0 else source, edits)[2]
            if edits[2] and edits[0] >= 0 and edits[0] != (_EDIT_ALL if command == 'playblast.all' else 0):
                return False
        if command in _OVERLAYS or command in _PLAIN:
            saved, inherited, can_overlay, master = capture_overlays(context, active)
            overlays = saved if saved >= 0 else inherited
            selected = _overlay_mask(context, command)
            if command in _OVERLAYS:
                return master and overlays >= 0 and bool(overlays & selected)
            if can_overlay and (overlays & selected) != (selected if command == 'playblast.all' else 0):
                return False
        if command == _IMAGES or command in _PLAIN:
            images, inherited, supported_images = capture_images(context, active)
            visible = bool(images if images >= 0 else inherited)
            if command == _IMAGES:
                return visible and bool((active if active >= 0 else source) & _BITS['playblast.empty'])
            if supported_images and visible != (command == 'playblast.all'):
                return False
    except _ERRORS:
        return False
    bits = active if active >= 0 else source
    hidden = custom if custom >= 0 else viewport
    if command in _PLAIN:
        show = command == 'playblast.all'
        return bits == (_ALL if show else 0) and (hidden & supported) == (0 if show else supported)
    return bool(_state(command, bits, active >= 0, hidden))


def populate(context, menu, chinese):
    """Resolve authored slots once, retaining unrelated filters and existing matching bindings."""
    if menu.get('id') != PARENT or menu.get('kind') != 'menu':
        return
    current = {row['id']: row for row in menu['children']}
    if 'panel.playblast.more' in current or 'panel.separator.playblast.all' in current:
        return
    # Some captured labels (Cameras, Lights) already resolve through PATH_BINDINGS.
    # They belong to this group. An unrelated action on a reserved row still wins.
    for command, (row_id, _, _) in ROWS.items():
        row = current.get(row_id)
        if row and row['kind'] != 'disabled' and not (
                row['kind'] == 'command' and row.get('command') == command and not row.get('children')):
            return
    menu['label'] = '拍屏显示' if chinese else 'Playblast Display'
    state = menu_state(context)
    items = []
    for key, (row_id, en, zh) in ROWS.items():
        if key in SECTIONS:
            items.append(dict(id='panel.separator.' + key, kind='separator', label='', command='',
                              enabled=False, reason='', children=[]))
        allowed, why, mark = state[key]
        row = dict(id=row_id, kind='command', label=zh if chinese else en, command=key,
                   enabled=allowed, reason=why, children=[])
        if mark is not None:
            row.update(indicator='checkbox', checked=mark)
        items.append(row)
        current.pop(row_id, None)
    # Preserve the Maya-only entries and their sections without adding a second
    # full-height list to everyday use. Omit consecutive or trailing dividers.
    extra = []
    for old in current.values():
        if old['kind'] == 'separator' and (not extra or extra[-1]['kind'] == 'separator'):
            continue
        extra.append(old)
    if extra and extra[-1]['kind'] == 'separator':
        extra.pop()
    if extra:
        items.append(dict(id='panel.playblast.more', kind='menu', command='', enabled=True,
                          label='其他 Maya 过滤项' if chinese else 'Other Maya Filters',
                          reason='', children=extra))
    menu['children'] = items


def run(context, command):
    try:
        _prune(context)
        if not available(context, command)[0]:
            return {'CANCELLED'}
        key = _source(context)
        if key is None:
            return {'CANCELLED'}
        previous = _settings.get(key)
        if command in _TARGETS:
            if not view_target_filters.toggle(context, _TARGETS[command], playblast=True):
                return {'CANCELLED'}
            # The native target revision participates in the Playblast confirmation.
            return {'FINISHED'}
        _, source_roles, supported = capture_roles(context, -1)
        _, source_images, can_override = capture_images(context, -1)
        _, source_overlays, can_overlay, master = capture_overlays(context, -1)
        overlays = previous[5] if previous else -1
        if can_overlay and overlays < 0:
            overlays = source_overlays
        images = previous[4] if previous else -1
        if can_override and images < 0:
            images = source_images
        hud = handles = lines = False
        edit_overlays = _EDIT_ALL
        if previous is None:
            enabled, bits, hidden = False, _viewport(context.space_data), -1
        else:
            enabled, bits, _, hidden, _images, _overlays, hud, edit_overlays, handles = previous[:9]
            lines = len(previous) > 9 and previous[9]
        if supported and hidden < 0:
            hidden = source_roles & supported
        if command == _OVERRIDE:
            if previous is None:
                initial = view_target_filters.capture(context)[0]
                if initial >= 0 and (initial or view_target_filters.capture(context, True)[0] > 0):
                    if not view_target_filters.replace(context, initial, playblast=True):
                        return {'CANCELLED'}
            enabled = not enabled
            hud = handles = lines = False
        elif command == _SHAPES:
            lines = not lines
        elif command == _PLUGINS:
            if not can_overlay or not master:
                return {'CANCELLED'}
            lines = not _plugin_mark(command, lines, overlays)
            overlays = overlays | _ANNOTATION if lines else overlays & ~_ANNOTATION
        elif command == _HANDLES:
            handles = not handles
        elif command == _HUD:
            hud = not hud
        elif command == 'playblast.all':
            if (view_target_filters.capture(context, True)[0] > 0 and
                    not view_target_filters.replace(context, 0, playblast=True)):
                return {'CANCELLED'}
            bits, edit_overlays = _ALL, _EDIT_ALL
            handles = capture_handles(context, bits)[1]
            if can_overlay:
                overlays |= _overlay_mask(context, command)
            if can_override:
                images = 1
            if supported:
                hidden = 0
        elif command == 'playblast.none':
            bits, hud, edit_overlays, handles, lines = 0, False, 0, False, False
            if can_overlay:
                overlays &= ~_overlay_mask(context, command)
            if can_override:
                images = 0
            if supported:
                hidden = supported
        elif command in _EDIT_OVERLAYS:
            edit_overlays ^= _EDIT_OVERLAYS[command][0]
        elif command in _OVERLAYS:
            if not can_overlay or not master:
                return {'CANCELLED'}
            overlays ^= _overlay_mask(context, command)
        elif command == _IMAGES:
            if not can_override or not (bits & _BITS['playblast.empty']):
                return {'CANCELLED'}
            images ^= 1
        elif command in _ROLE_BITS:
            if not (supported & _ROLE_BITS[command]):
                return {'CANCELLED'}
            hidden ^= _ROLE_BITS[command]
        else:
            selected = _BITS[command]
            bits = bits & ~selected if bits & selected == selected else bits | selected
        tail = (hidden, images, overlays, hud, edit_overlays, handles, lines)
        if previous is None or previous[:2] != (enabled, bits) or previous[3:] != tail:
            context.area.tag_redraw()
            _settings[key] = (enabled, bits, next(_revisions), *tail)
        return {'FINISHED'}
    except _ERRORS:
        return {'CANCELLED'}


def _clear(*_args):
    _settings.clear()


def register():
    import bpy
    unregister()
    bpy.app.handlers.load_pre.append(bpy.app.handlers.persistent(_clear))


def unregister():
    import bpy
    handlers = bpy.app.handlers.load_pre
    if _clear in handlers:
        handlers.remove(_clear)
    _clear()
