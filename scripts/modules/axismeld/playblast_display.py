# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session-only Playblast visibility. Never write a source viewport or Scene."""

from itertools import count

from .viewport_roles import PLAYBLAST_ROLES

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
_NO_EMPTIES = 'Enable Empties in Playblast first'
ROLES = tuple(PLAYBLAST_ROLES)
_ROLE_BITS = {'playblast.' + name: row[0] for name, row in PLAYBLAST_ROLES.items()}
_ROLE_ALL = sum(_ROLE_BITS.values())
COMMANDS = (_OVERRIDE, 'playblast.all', 'playblast.none', *_BITS, *_ROLE_BITS, _IMAGES)
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)
# (enabled, visible types, revision, hidden roles, image empties). No RNA wrappers survive a call.
_settings = {}
_revisions = count(1)


PARENT = 'maya.pane.show.playblast_display'
# Keep Maya row IDs for the matching entries. Extra native types have their own IDs.
ROWS = {
    'playblast.override': (PARENT + '.override_viewport', 'Override Viewport Types', '覆盖视口类型'),
    'playblast.all': (PARENT + '.all', 'Show All Types', '显示全部类型'),
    'playblast.none': (PARENT + '.none', 'Hide All Types', '隐藏全部类型'),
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
    **{'playblast.' + name: (PARENT + '.' + name, row[3], row[4]) for name, row in PLAYBLAST_ROLES.items()},
}
_PLAIN = {'playblast.all', 'playblast.none'}
_GROUPS = {'playblast.' + name for name in GROUPS}
SECTIONS = {*_GROUPS, 'playblast.all', 'playblast.construction_planes'}
_ROLE_HINT = 'Allow this role in Playblast. Object types and other visibility filters still apply.'
_ROLE_UNAVAILABLE = 'Playblast role overrides require an updated application'
HINT = 'Playblast object types only. Object and collection visibility still applies.'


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
    enabled, bits, revision, _hidden, _images = _settings.get(key, (False, 0, 0, -1, -1))
    view = context.space_data
    return (bits if enabled and _supported() else -1, _viewport(view), revision,
            bool(view.region_quadviews))


def capture_roles(context, override):
    """Return the effective override (-1 inherits), source hidden bits and native support."""
    import bpy
    source = getattr(context.space_data, 'axismeld_hidden_roles', -1)
    if not isinstance(source, int) or not 0 <= source <= _ROLE_ALL:
        return -1, -1, False
    try:
        prop = bpy.ops.render.opengl.get_rna_type().properties.get('axismeld_playblast_hidden_roles')
        supported = bool(prop and prop.type == 'INT' and prop.hard_min <= -1 and prop.hard_max >= _ROLE_ALL)
    except _ERRORS:
        supported = False
    previous = _settings.get(_source(context)) if supported and override >= 0 else None
    return (previous[3] if previous and previous[0] else -1), source, supported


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
        if command in _ROLE_BITS and not capture_roles(context, -1)[2]:
            return False, _ROLE_UNAVAILABLE
        if context.window_manager.is_interface_locked:
            return False, 'Stop playback or rendering before starting a Playblast'
        if command != _OVERRIDE and not _settings.get(key, (False,))[0]:
            return False, 'Enable the Playblast display override first'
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
        image_override, view_images, can_override = capture_images(context, active)
    except _ERRORS:
        active, source, hidden, supported = -1, 0, -1, False
        image_override, view_images, can_override = -1, 1, False
        ok, reason = False, 'Source window is unavailable'
    enabled = active >= 0
    bits = active if enabled else source
    status = {}
    for key in ROWS:
        editable = ok and (key == _OVERRIDE or enabled)
        why = HINT if editable else reason or 'Enable the Playblast display override first'
        if key in _ROLE_BITS:
            if not supported:
                editable, why = False, reason or _ROLE_UNAVAILABLE
            elif editable:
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
        return bits == (_ALL if show else 0) and (not supported or hidden == (0 if show else _ROLE_ALL))
    return bool(_state(command, bits, active >= 0, hidden))


def populate(context, menu, chinese):
    """Only replace the authored placeholders. Keep the remaining filter entries reachable."""
    if menu.get('id') != PARENT or menu.get('kind') != 'menu':
        return
    current = {row['id']: row for row in menu['children']}
    if any(row_id in current and current[row_id]['kind'] != 'disabled'
           for row_id, _, _ in ROWS.values()):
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
        _, source_roles, supported = capture_roles(context, -1)
        _, source_images, can_override = capture_images(context, -1)
        images = previous[4] if previous else -1
        if can_override and images < 0:
            images = source_images
        if previous is None:
            enabled, bits, hidden = False, _viewport(context.space_data), -1
        else:
            enabled, bits, _, hidden, _images = previous
        if supported and hidden < 0:
            hidden = source_roles
        if command == _OVERRIDE:
            enabled = not enabled
        elif command == 'playblast.all':
            bits = _ALL
            if can_override:
                images = 1
            if supported:
                hidden = 0
        elif command == 'playblast.none':
            bits = 0
            if can_override:
                images = 0
            if supported:
                hidden = _ROLE_ALL
        elif command == _IMAGES:
            if not can_override or not (bits & _BITS['playblast.empty']):
                return {'CANCELLED'}
            images ^= 1
        elif command in _ROLE_BITS:
            if not supported:
                return {'CANCELLED'}
            hidden ^= _ROLE_BITS[command]
        else:
            selected = _BITS[command]
            bits = bits & ~selected if bits & selected == selected else bits | selected
        if previous is None or previous[:2] != (enabled, bits) or previous[3:] != (hidden, images):
            context.area.tag_redraw()
            _settings[key] = (enabled, bits, next(_revisions), hidden, images)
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
