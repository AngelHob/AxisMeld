# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Trusted native menu drawing. No configuration-supplied operators or context overrides."""
import sys
from types import SimpleNamespace

MEDIA_ROWS = {
    'file.view_image': 'maya.common.file.view_image',
    'file.view_sequence': 'maya.common.file.view_sequence',
}

_MENUS = {
    'file.new': 'TOPBAR_MT_file_new',
    'file.recent': 'TOPBAR_MT_file_open_recent',
    'file.recent_increments': 'TOPBAR_MT_axismeld_recent_increments',
    'file.recent_projects': 'AXISMELD_MT_recent_projects',
    'file.recover': 'TOPBAR_MT_file_recover',
    'file.previews': 'TOPBAR_MT_file_previews',
    'file.project': 'TOPBAR_MT_file_project',
    'file.import': 'TOPBAR_MT_file_import',
    'file.export': 'TOPBAR_MT_file_export',
    'file.export_selection': 'AXISMELD_MT_export_selection',
    'file.external_data': 'TOPBAR_MT_file_external_data',
    'file.cleanup': 'TOPBAR_MT_file_cleanup',
    'edit.undo_history': 'TOPBAR_MT_undo_history',
    'windows.defaults': 'TOPBAR_MT_file_defaults',
    'help.system': 'TOPBAR_MT_blender_system',
}
_OPERATORS = {
    **dict.fromkeys(MEDIA_ROWS, 'view3d.axismeld_view_media'),
    'file.new_scene': 'wm.read_homefile',
    'file.save_preferences': 'wm.save_userpref',
    'file.open': 'wm.open_mainfile',
    'file.revert': 'wm.revert_mainfile',
    'file.link': 'wm.link',
    'file.append': 'wm.append',
    'file.quit': 'wm.quit_blender',
    'edit.undo': 'ed.undo',
    'edit.redo': 'ed.redo',
    'edit.adjust_last': 'screen.redo_last',
    'edit.repeat_last': 'screen.repeat_last',
    'edit.repeat_history': 'screen.repeat_history',
    'edit.search': 'wm.search_menu',
    'edit.operator_search': 'wm.search_operator',
    'modify.rename': 'wm.call_panel',
    'modify.batch_rename': 'wm.batch_rename',
    'windows.preferences': 'screen.userpref_show',
    'windows.install_template': 'preferences.app_template_install',
    'windows.new': 'wm.window_new',
    'windows.new_main': 'wm.window_new_main',
    'windows.fullscreen': 'wm.window_fullscreen_toggle',
    'windows.workspace_next': 'screen.workspace_cycle',
    'windows.workspace_previous': 'screen.workspace_cycle',
    'windows.screenshot': 'screen.screenshot',
    'windows.screenshot_editor': 'screen.screenshot_area',
    'windows.console': 'wm.console_toggle',
    'windows.stereo': 'wm.set_stereo_3d',
    'render.mixdown': 'sound.mixdown',
    'render.view_render': 'render.view_show',
    'render.play_animation': 'render.play_rendered_anim',
    'help.splash': 'wm.splash',
    'help.about': 'wm.splash_about',
    'help.cheat_sheet': 'wm.operator_cheat_sheet',
    'help.sysinfo': 'wm.sysinfo',
}
_PRESETS = {'help.manual': 'MANUAL', 'help.release_notes': 'RELEASE_NOTES',
            'help.api': 'API', 'help.report_bug': 'BUG'}
_URLS = {
    'help.support': 'https://www.blender.org/support',
    'help.community': 'https://www.blender.org/community/',
    'help.get_involved': 'https://www.blender.org/get-involved/',
    'help.developer_docs': 'https://developer.blender.org/docs/',
    'help.developer_community': 'https://devtalk.blender.org',
}
_DEVELOPER = frozenset({'edit.operator_search', 'help.developer_docs',
                        'help.developer_community', 'help.api', 'help.cheat_sheet'})
_SAVES = frozenset({'file.save', 'file.save_as', 'file.save_copy', 'file.save_incremental'})
_ANIMATION = {
    'animation.set_key': ('anim.keyframe_insert', {}),
    'animation.set_key_translate': ('anim.keyframe_insert_by_name', {'type': 'Location'}),
    'animation.set_key_rotate': ('anim.keyframe_insert_by_name', {'type': 'Rotation'}),
    'animation.set_key_scale': ('anim.keyframe_insert_by_name', {'type': 'Scaling'}),
    'animation.play': ('screen.animation_play', {'reverse': False}),
    'animation.reverse': ('screen.animation_play', {'reverse': True}),
    'animation.stop': ('screen.animation_pause', {}),
    'animation.next_key': ('screen.keyframe_jump', {'next': True}),
    'animation.prev_key': ('screen.keyframe_jump', {'next': False}),
    'animation.next_frame': ('screen.frame_offset', {'delta': 1}),
    'animation.prev_frame': ('screen.frame_offset', {'delta': -1}),
    'animation.start': ('screen.frame_jump', {'end': False}),
    'animation.end': ('screen.frame_jump', {'end': True}),
}
_RENDERS = frozenset({'render.image', 'render.animation', 'render.sequence_image',
                      'render.sequence_animation'})
NATIVE_KEYS = frozenset({
    *_MENUS, *_OPERATORS, *_PRESETS, *_URLS, *_SAVES, *_RENDERS, *_ANIMATION,
    'windows.lock_object_mode', 'windows.statusbar', 'render.lock_interface', 'render.native',
})


def playback_enabled(context, key):
    """Play is a native toggle, so never let it silently pause an active session."""
    playing = context.screen.is_animation_playing
    if key == 'animation.stop':
        return playing
    return not playing and not (key == 'animation.reverse' and context.scene.sync_mode == 'AUDIO_SYNC'
                                and context.preferences.system.audio_device == 'JACK')


def sequence_available(context):
    seq_scene = context.sequencer_scene
    return bool(seq_scene and seq_scene.render.use_sequencer and
                getattr(context, 'strips', ()) and seq_scene != context.scene)


# Display only. Do not derive captions from operator arguments or invoke label callbacks.
_REPEAT_NAMES = {
    'TRANSFORM_OT_translate': ('Move', '移动'),
    'TRANSFORM_OT_rotate': ('Rotate', '旋转'),
    'TRANSFORM_OT_resize': ('Scale', '缩放'),
    'TRANSFORM_OT_edge_slide': ('Edge Slide', '滑移边'),
    'TRANSFORM_OT_vert_slide': ('Vertex Slide', '滑移顶点'),
    'OBJECT_OT_duplicate': ('Duplicate Objects', '复制物体'),
    'OBJECT_OT_duplicate_move': ('Duplicate and Move', '复制并移动物体'),
    'MESH_OT_duplicate': ('Duplicate Mesh Elements', '复制网格组件'),
    'MESH_OT_duplicate_move': ('Duplicate and Move', '复制并移动组件'),
    'MESH_OT_extrude_region': ('Extrude Region', '挤出区域'),
    'MESH_OT_extrude_region_move': ('Extrude Region and Move', '挤出区域并移动'),
    'MESH_OT_extrude_context_move': ('Extrude and Move', '挤出并移动'),
    'MESH_OT_inset': ('Inset Faces', '内插面'),
    'MESH_OT_bevel': ('Bevel', '倒角'),
    'MESH_OT_subdivide': ('Subdivide', '细分'),
    'MESH_OT_loopcut': ('Loop Cut', '环切'),
    'MESH_OT_loopcut_slide': ('Loop Cut and Slide', '环切并滑移'),
    'MESH_OT_merge': ('Merge', '合并顶点'),
    'MESH_OT_bridge_edge_loops': ('Bridge Edge Loops', '桥接循环边'),
    'MESH_OT_primitive_cube_add': ('Add Cube', '添加立方体'),
    'MESH_OT_primitive_plane_add': ('Add Plane', '添加平面'),
    'MESH_OT_primitive_cylinder_add': ('Add Cylinder', '添加圆柱体'),
    'MESH_OT_primitive_uv_sphere_add': ('Add UV Sphere', '添加经纬球'),
}


def repeat_caption(context):
    """Preview screen.repeat_last's native candidate without retaining any history."""
    try:
        import bpy
        for entry in reversed(tuple(context.window_manager.operators)):
            # rna_Operator_refine yields a distinct subtype for Python extensions.
            if type(entry) is not bpy.types.Operator:
                return None
            flags = entry.bl_options
            if 'REGISTER' not in flags or 'DEPENDS_ON_CURSOR' in flags:
                continue
            names = _REPEAT_NAMES.get(entry.bl_idname)
            if not names:
                return None
            view = context.preferences.view
            if view.use_translate_interface and view.language.startswith('zh'):
                return '重复“' + names[1] + '”'
            return 'Repeat “' + names[0] + '”'
    except (ImportError, AttributeError, ReferenceError, RuntimeError, TypeError):
        return None
    return None


def file_menu(key):
    """Only live, non-writing selectors for the File hotbox."""
    return _MENUS[key] if key in {
        'file.import', 'file.export', 'file.export_selection', 'file.recent', 'file.new', 'file.cleanup',
        'file.recent_increments', 'file.recent_projects',
    } else None


def draw_native(layout, context, key, *, text, icon, text_ctxt=None):
    """Draw one fixed native entry, preserving the caller's source context.

    Child layouts isolate per-entry invocation modes and enabled flags. Original
    dynamic Menu classes retain add-on append hooks and their own live conditions.
    """
    if key not in NATIVE_KEYS:
        raise ValueError('Unknown native menubar key: ' + str(key))
    if key in _DEVELOPER and not context.preferences.view.show_developer_ui:
        return
    if key == 'windows.console' and sys.platform[:3] != 'win':
        return
    if key == 'windows.stereo' and not context.scene.render.use_multiview:
        return
    if key in {'render.sequence_image', 'render.sequence_animation'} and not sequence_available(context):
        return

    # item_align() only descends into aligned children. Keep a native body in
    # its parent's alignment group with the independent Options cell.
    row = layout.column() if key == 'render.native' else layout.row(align=True)
    kwargs = {'text': text, 'icon': icon}
    if key in _ANIMATION:
        # The native Play operator toggles. A Play menu item must never stop
        # the current playback; Pause stops at the current frame.
        if key in {'animation.play', 'animation.reverse', 'animation.stop'}:
            row.enabled = playback_enabled(context, key)
        if text_ctxt:
            kwargs['text_ctxt'] = text_ctxt
        name, values = _ANIMATION[key]
        props = row.operator(name, **kwargs)
        for prop, value in values.items():
            setattr(props, prop, value)
    elif key == 'render.native':
        from bl_ui.space_topbar import TOPBAR_MT_render
        TOPBAR_MT_render.draw(SimpleNamespace(layout=row), context)
    elif key in _MENUS:
        if key.startswith('file.') or key == 'windows.defaults':
            row.operator_context = 'INVOKE_AREA'
        if key == 'file.export_selection':
            from . import export_selection
            row.enabled = export_selection.available(context)
        row.menu(_MENUS[key], **kwargs)
    elif key in _SAVES:
        row.operator_context = 'INVOKE_AREA'
        if key == 'file.save' and context.blend_data.is_saved:
            row.operator_context = 'EXEC_AREA'
        elif key == 'file.save_incremental':
            row.operator_context = 'EXEC_AREA'
            row.enabled = context.blend_data.is_saved
        props = row.operator('wm.save_as_mainfile' if key in {'file.save_as', 'file.save_copy'}
                             else 'wm.save_mainfile', **kwargs)
        props.show_save_modified_images_dialog = True
        if key == 'file.save_copy':
            props.copy = True
        elif key == 'file.save_incremental':
            props.incremental = True
    elif key in _RENDERS:
        props = row.operator('render.render', **kwargs)
        props.use_viewport = True
        if key in {'render.animation', 'render.sequence_animation'}:
            props.animation = True
        if key in {'render.sequence_image', 'render.sequence_animation'}:
            props.use_sequencer_scene = True
    elif key == 'windows.lock_object_mode':
        row.prop(context.tool_settings, 'lock_object_mode', **kwargs)
    elif key == 'windows.statusbar':
        row.prop(context.screen, 'show_statusbar', **kwargs)
    elif key == 'render.lock_interface':
        row.prop(context.scene.render, 'use_lock_interface', **kwargs)
    elif key in _PRESETS:
        row.operator('wm.url_open_preset', **kwargs).type = _PRESETS[key]
    elif key in _URLS:
        row.operator('wm.url_open', **kwargs).url = _URLS[key]
    else:
        if key == 'file.save_preferences':
            row.operator_context = 'EXEC_AREA'
        elif key.startswith('file.') and key != 'file.new_scene':
            row.operator_context = 'INVOKE_AREA'
        elif key == 'file.new_scene':
            row.operator_context = 'INVOKE_DEFAULT'
        elif key == 'windows.screenshot_editor':
            row.operator_context = 'INVOKE_SCREEN'
        if key in {'edit.repeat_last', 'edit.adjust_last'}:
            row.context_string_set('axismeld_history', key)
        if key == 'edit.repeat_last':
            caption = repeat_caption(context)
            if caption:
                kwargs.update(text=caption, translate=False)
        props = row.operator(_OPERATORS[key], **kwargs)
        if key in MEDIA_ROWS:
            props.sequence = key == 'file.view_sequence'
        if key == 'windows.preferences':
            props.section = 'INTERFACE'
        if key == 'modify.rename':
            props.name = 'TOPBAR_PT_name'
            props.keep_open = False
        elif key == 'windows.workspace_next':
            props.direction = 'NEXT'
        elif key == 'windows.workspace_previous':
            props.direction = 'PREV'
