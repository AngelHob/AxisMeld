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
