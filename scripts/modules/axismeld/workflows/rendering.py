# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Rendering contributions to the Maya workspace. No bpy or registration side effects."""

MENU_SET = ('RENDERING', 'Rendering', '渲染', 'Show Lighting/Shading, Texturing and Render in the 3D View')

ROOTS = (
    'menubar.rendering.lighting_shading',
    'menubar.rendering.texturing',
    'menubar.rendering.render',
    'menubar.rendering.toon',
    'menubar.rendering.stereo',
)

SHELVES = {
    80: ('Rendering', '渲染', 'camera light | @ShaderNodeTree @CompositorNodeTree'),
}

PRIMITIVES = {
    'camera': ('Camera', '摄影机', 'OUTLINER_OB_CAMERA', 'object.camera_add'),
    'light': ('Light', '灯光', 'LIGHT_POINT', 'object.light_add'),
}

CREATES = {
    10: ('camera', 'Camera', 'camera_add', {}, 'Cameras', 'OUTLINER_OB_CAMERA', 'CreateCameraOnly'),
    20: ('light_sun', 'Sun Light', 'light_add', {'type': 'SUN'}, 'Lights', 'LIGHT_SUN', 'CreateDirectionalLight'),
    30: ('light_point', 'Point Light', 'light_add', {'type': 'POINT'}, 'Lights', 'LIGHT_POINT', 'CreatePointLight'),
    40: ('light_spot', 'Spot Light', 'light_add', {'type': 'SPOT'}, 'Lights', 'LIGHT_SPOT', 'CreateSpotLight'),
    50: ('light_area', 'Area Light', 'light_add', {'type': 'AREA'}, 'Lights', 'LIGHT_AREA', 'CreateAreaLight'),
}

EDITORS = {
    20: ('shader', 'Shader Editor', 'NODE_EDITOR', 'ShaderNodeTree', 'NODE_MATERIAL'),
    40: ('compositor', 'Compositor', 'NODE_EDITOR', 'CompositorNodeTree', 'NODE_COMPOSITING'),
}

# Retain the captured positions and menu class IDs. The runtime projection only
# references native keys and actions that already have working Blender hosts.
ENGINE_MENU = 'menubar.arnold'
ENGINE_SELECTOR = 'maya.menubar.rendering.render.render_using'
_LIGHTS = 'maya.menubar.arnold.lights'
_UTILITIES = 'maya.menubar.arnold.utilities'
ENGINE_SELECTOR_ROW = {'id': ENGINE_SELECTOR, 'kind': 'engine_selector', 'label': 'Render Using', 'icon': 'SCENE'}
ENGINE_MENUS = {
    ENGINE_MENU: (
        ENGINE_SELECTOR_ROW,
        {'kind': 'native', 'native_key': 'render.image', 'label': 'Render Current Frame', 'icon': 'RENDER_STILL'},
        {'kind': 'native', 'native_key': 'render.animation', 'label': 'Render Animation', 'icon': 'RENDER_ANIMATION'},
        {'kind': 'native', 'native_key': 'render.view_render', 'label': 'View Render', 'icon': 'IMAGE_DATA'},
        {'id': 'maya.common.windows.rendering_editors.render_settings'},
        {'kind': 'separator', 'label': ''},
        {'kind': 'native', 'native_key': 'file.export', 'label': 'Scene Export', 'icon': 'EXPORT'},
        {'id': _LIGHTS, 'icon': 'LIGHT'},
        {'id': 'menubar.action.editor.shader'},
        {'id': 'menubar.action.create.volume'},
        {'id': _UTILITIES, 'icon': 'TOOL_SETTINGS'},
        {'kind': 'separator', 'label': ''},
        {'kind': 'native', 'native_key': 'help.manual', 'label': 'Blender Manual', 'icon': 'HELP'},
        {'kind': 'native', 'native_key': 'help.about', 'label': 'About Blender', 'icon': 'INFO'},
    ),
    _LIGHTS: (
        {'id': 'maya.common.create.lights.ambient_light'},
        {'id': 'maya.common.create.lights.directional_light'},
        {'id': 'maya.common.create.lights.point_light'},
        {'id': 'maya.common.create.lights.spot_light'},
        {'id': 'maya.common.create.lights.area_light'},
        {'id': 'maya.common.create.lights.volume_light'},
    ),
    _UTILITIES: (
        {'id': 'menubar.action.editor.compositor'},
        {'kind': 'native', 'native_key': 'render.play_animation', 'label': 'View Animation', 'icon': 'PLAY'},
        {'kind': 'native', 'native_key': 'render.lock_interface', 'label': 'Lock Interface', 'icon': 'LOCKED'},
    ),
}
