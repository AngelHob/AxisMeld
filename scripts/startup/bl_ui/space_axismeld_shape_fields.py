# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compact native shape/data controls for the active Attribute Editor tab."""

from .space_axismeld_layout import _t


def _props(layout, owner, *names):
    for name in names:
        if hasattr(owner, name):
            layout.prop(owner, name)


class _Page:
    """Keep panel headers expandable even when the underlying ID is read-only."""

    def __init__(self, layout, context, obj, pinned):
        self.pinned = pinned
        self.layout = layout
        self.context = context
        self.obj = obj
        self.data = data = obj.data
        self.editable = bool(data.is_editable and not data.is_evaluated and
                             not (pinned and (data.library or data.override_library)))
        self.main = self.column(layout)

    def column(self, layout):
        col = layout.column(align=True)
        col.enabled = self.editable
        return col

    def section(self, key, en, zh):
        header, body = self.layout.panel('AXISMELD_PT_shape_' + key, default_closed=True)
        header.label(text=_t(self.context, en, zh), translate=False)
        return self.column(body) if body else None

    def prop(self, layout, name, en, zh, *, owner=None):
        if owner is None:
            owner = self.data
        if hasattr(owner, name):
            layout.prop(owner, name, text=_t(self.context, en, zh), translate=False)


def _camera(page):
    from .properties_data_camera import camera_dof_panorama_unsupported

    cam, main = page.data, page.main
    main.prop(cam, 'type')
    if cam.type == 'ORTHO':
        main.prop(cam, 'ortho_scale')
    elif cam.type == 'PERSP':
        main.prop(cam, 'angle' if cam.lens_unit == 'FOV' else 'lens')
        main.prop(cam, 'lens_unit')
    elif cam.type == 'PANO' and page.context.engine in {'CYCLES', 'BLENDER_EEVEE'}:
        _props(main, cam, 'panorama_type')
        panorama = getattr(cam, 'panorama_type', '')
        if panorama == 'FISHEYE_EQUISOLID':
            _props(main, cam, 'fisheye_lens')
        if panorama.startswith('FISHEYE_'):
            _props(main, cam, 'fisheye_fov')
    else:
        main.prop(cam, 'lens')
    _props(main, cam, 'clip_start', 'clip_end')

    film = page.section('film', 'Sensor & Shift', '传感器与移轴')
    if film:
        _props(film, cam, 'shift_x', 'shift_y', 'sensor_fit')
        if cam.sensor_fit == 'VERTICAL':
            page.prop(film, 'sensor_height', 'Height', '高度')
        else:
            page.prop(film, 'sensor_width', 'Width', '宽度')
        # Keep the original millimeter field accessible even in a special projection.
        if cam.type == 'PANO' and page.context.engine in {'CYCLES', 'BLENDER_EEVEE'}:
            page.prop(film, 'lens', 'Perspective Lens', '透视焦距')
        elif cam.type == 'PERSP' and cam.lens_unit == 'FOV':
            film.prop(cam, 'lens')

    depth = page.section('dof', 'Depth of Field', '景深')
    if depth:
        dof = cam.dof
        if camera_dof_panorama_unsupported(page.context, cam):
            depth.label(text=_t(page.context, 'Unavailable in EEVEE panorama', 'EEVEE 全景不支持景深'),
                        icon='INFO', translate=False)
            depth.enabled = False
        depth.prop(dof, 'use_dof')
        values = depth.column(align=True)
        values.active = dof.use_dof
        page.prop(values, 'focus_object', 'Focus Object', '对焦物体', owner=dof)
        focus = dof.focus_object
        if focus is None:
            page.prop(values, 'focus_distance', 'Distance', '对焦距离', owner=dof)
        elif focus.type == 'ARMATURE':
            values.prop_search(dof, 'focus_subtarget', focus.data, 'bones',
                               text=_t(page.context, 'Bone', '骨骼'), translate=False)
        page.prop(values, 'aperture_fstop', 'F-Stop', '光圈值', owner=dof)
        _props(values, dof, 'aperture_blades', 'aperture_rotation', 'aperture_ratio')

    display = page.section('camera_display', 'Viewport Display', '视口显示')
    if display:
        _props(display, cam, 'display_size', 'show_limits', 'show_sensor', 'show_mist', 'show_passepartout')
        if cam.show_passepartout:
            page.prop(display, 'passepartout_alpha', 'Opacity', '不透明度')


def _light(page):
    light, main = page.data, page.main
    engine = page.context.engine
    kind = light.type
    main.prop(light, 'type')
    portal = (engine == 'CYCLES' and kind == 'AREA' and
              getattr(getattr(light, 'cycles', None), 'is_portal', False))
    emission = main.column(align=True)
    emission.active = not portal
    if getattr(light, 'use_temperature', False):
        page.prop(emission, 'color', 'Tint', '色调')
    else:
        emission.prop(light, 'color')
    _props(emission, light, 'energy')
    if engine in {'BLENDER_EEVEE', 'CYCLES'}:
        _props(emission, light, 'exposure', 'normalize')
    if kind in {'POINT', 'SPOT'}:
        page.prop(main, 'shadow_soft_size', 'Radius', '半径')
        _props(main, light, 'use_soft_falloff')
        if kind == 'SPOT':
            page.prop(main, 'spot_size', 'Angle', '锥角')
            page.prop(main, 'spot_blend', 'Blend', '混合')
            _props(main, light, 'show_cone')
    elif kind == 'SUN':
        _props(main, light, 'angle')
    elif kind == 'AREA':
        _props(main, light, 'shape')
        if light.shape in {'RECTANGLE', 'ELLIPSE'}:
            page.prop(main, 'size', 'Size X', '尺寸 X')
            page.prop(main, 'size_y', 'Size Y', '尺寸 Y')
        else:
            _props(main, light, 'size')
        if engine == 'CYCLES' and not portal:
            _props(main, light, 'spread')

    if engine not in {'BLENDER_EEVEE', 'CYCLES'} or portal:
        return
    lighting = page.section('lighting', 'Light Settings', '灯光设置')
    if lighting:
        _props(lighting, light, 'use_temperature')
        if getattr(light, 'use_temperature', False):
            _props(lighting, light, 'temperature')
        if engine == 'BLENDER_EEVEE' and kind != 'SUN':
            _props(lighting, light, 'use_custom_distance')
            if light.use_custom_distance:
                page.prop(lighting, 'cutoff_distance', 'Distance', '距离')
    shadow = page.section('shadow', 'Shadow', '阴影')
    if shadow:
        page.prop(shadow, 'use_shadow', 'Cast Shadow', '投射阴影')
        if engine == 'BLENDER_EEVEE' and light.use_shadow:
            detail = shadow.column(align=True)
            detail.active = page.context.scene.eevee.use_shadows
            _props(detail, light, 'use_shadow_jitter')
            if light.use_shadow_jitter:
                page.prop(detail, 'shadow_jitter_overblur', 'Overblur', '过度模糊')
            page.prop(detail, 'shadow_filter_radius', 'Filter', '滤波')
            page.prop(detail, 'shadow_maximum_resolution', 'Resolution Limit', '分辨率限制')


def _curve(page):
    data, main = page.data, page.main
    kind = page.obj.type
    if kind == 'CURVE':
        _props(main, data, 'dimensions')
    elif kind == 'FONT':
        _props(main, data, 'size')
    page.prop(main, 'resolution_u', 'Preview U', '预览 U')
    if kind == 'SURFACE':
        page.prop(main, 'resolution_v', 'Preview V', '预览 V')
    # Retain the original fields, including stored values unused by the current mode.
    _props(main, data, 'extrude', 'bevel_depth')

    shape = page.section('sampling', 'Shape & Sampling', '形状与采样')
    if shape:
        page.prop(shape, 'render_resolution_u', 'Render U', '渲染 U')
        if kind == 'SURFACE':
            page.prop(shape, 'render_resolution_v', 'Render V', '渲染 V')
        if kind == 'CURVE':
            _props(shape, data, 'twist_mode', 'twist_smooth')
        if kind != 'SURFACE' and (data.dimensions == '2D' or data.bevel_mode != 'OBJECT'):
            _props(shape, data, 'fill_mode', 'fill_solver')
            if getattr(data, 'fill_solver', '') == 'CDT':
                _props(shape, data, 'fill_rule')
    if kind == 'SURFACE':
        return
    geometry = page.section('bevel', 'Geometry & Bevel', '几何与倒角')
    if geometry:
        _props(geometry, data, 'offset', 'bevel_mode')
        if data.bevel_mode == 'OBJECT':
            _props(geometry, data, 'bevel_object')
        else:
            page.prop(geometry, 'bevel_resolution', 'Resolution', '倒角分辨率')
        _props(geometry, data, 'use_fill_caps', 'taper_object')
        if data.taper_object:
            _props(geometry, data, 'taper_radius_mode')
            if kind == 'CURVE':
                _props(geometry, data, 'use_map_taper')
    if kind == 'FONT':
        text = page.section('type', 'Text Layout', '文字排版')
        if text:
            page.prop(text, 'align_x', 'Horizontal', '水平对齐')
            page.prop(text, 'align_y', 'Vertical', '垂直对齐')
            _props(text, data, 'space_character', 'space_word', 'space_line', 'shear',
                   'offset_x', 'offset_y', 'follow_curve', 'use_fast_edit')


def _mesh(page):
    mesh, main = page.data, page.main
    if not page.pinned and mesh.uv_layers:
        main.label(text=_t(page.context, 'UV Maps', 'UV 贴图'), translate=False)
        main.template_list('MESH_UL_uvmaps', 'axismeld', mesh, 'uv_layers',
                           mesh.uv_layers, 'active_index', rows=2)
    if not page.pinned and mesh.color_attributes:
        colors = page.section('colors', 'Color Attributes', '颜色属性')
        if colors:
            colors.template_list('MESH_UL_color_attributes_selector', 'axismeld_colors',
                                 mesh, 'color_attributes', mesh.color_attributes, 'active_color_index', rows=3)
    texture = page.section('texture_space', 'Texture Space', '纹理空间')
    if texture:
        _props(texture, mesh, 'texture_mesh', 'use_auto_texspace')
        if not mesh.use_auto_texspace:
            _props(texture, mesh, 'texspace_location', 'texspace_size')
    remesh = page.section('remesh', 'Remesh Settings', '重构网格设置')
    if remesh:
        _props(remesh, mesh, 'remesh_mode')
        if mesh.remesh_mode == 'VOXEL':
            page.prop(remesh, 'remesh_voxel_size', 'Voxel Size', '体素尺寸')
            page.prop(remesh, 'remesh_voxel_adaptivity', 'Adaptivity', '自适应')
            _props(remesh, mesh, 'use_remesh_fix_poles')
            page.prop(remesh, 'use_remesh_preserve_volume', 'Keep Volume', '保持体积')
            page.prop(remesh, 'use_remesh_preserve_attributes', 'Keep Attributes', '保留属性')


def _lattice(page):
    data, main = page.data, page.main
    for axis in 'UVW':
        page.prop(main, 'interpolation_type_' + axis.lower(), 'Interpolation ' + axis, '插值 ' + axis)
    _props(main, data, 'use_outside')
    main.prop_search(data, 'vertex_group', page.obj, 'vertex_groups')
    points = page.section('lattice_grid', 'Lattice Resolution', '晶格分辨率')
    if points:
        locked = data.shape_keys is not None
        hint = (_t(page.context, 'Locked by shape keys', '形态键已锁定点数') if locked else
                _t(page.context, 'Resizes the cage', '更改点数会重排晶格'))
        points.label(text=hint, icon='LOCKED' if locked else 'INFO', translate=False)
        values = points.column(align=True)
        values.active = not locked
        for axis in 'UVW':
            page.prop(values, 'points_' + axis.lower(), 'Points ' + axis, '点数 ' + axis)


def draw(layout, context, obj, *, pinned=False):
    """Use the current data ID only. The caller retains tab and full-properties navigation."""
    if not obj or (not pinned and obj != context.active_object) or obj.data is None:
        return
    data = obj.data
    users = data.users - int(data.use_fake_user)
    if users > 1:
        label = _t(context, 'Shared data · {} users', '共享数据 · {} 个用户')
        layout.label(text=label.format(users), icon='LINKED', translate=False)
    page = _Page(layout, context, obj, pinned)
    if not page.editable:
        page.main.label(text=_t(context, 'Read only', '只读'), translate=False, icon='LOCKED')
    page.main.prop(data, 'name', text='Data')
    if obj.type == 'LIGHT':
        _light(page)
    elif obj.type == 'CAMERA':
        _camera(page)
    elif obj.type in {'CURVE', 'SURFACE', 'FONT'}:
        _curve(page)
    elif obj.type == 'MESH':
        _mesh(page)
    elif obj.type == 'LATTICE':
        _lattice(page)
    elif obj.type == 'ARMATURE':
        _props(page.main, data, 'display_type', 'show_names', 'show_axes')
        if data.show_axes:
            page.prop(page.main, 'axes_position', 'Axis Position', '轴位置')
        _props(page.main, data, 'show_bone_custom_shapes', 'show_bone_colors', 'relation_line_position')
    elif obj.type == 'META':
        page.prop(page.main, 'resolution', 'Preview', '预览分辨率')
        page.prop(page.main, 'render_resolution', 'Render', '渲染分辨率')
        _props(page.main, data, 'threshold', 'update_method')
    elif obj.type == 'SPEAKER':
        _props(page.main, data, 'muted')
        sound = page.main.column(align=True)
        sound.active = not data.muted
        _props(sound, data, 'volume', 'pitch', 'attenuation', 'distance_reference', 'distance_max')
    elif obj.type == 'CURVES':
        _props(page.main, data, 'surface')
