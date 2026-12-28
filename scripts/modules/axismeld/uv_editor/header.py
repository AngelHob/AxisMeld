# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Additive hooks for the UV editor. Never replace an existing header or menu."""
import bpy
from bpy.types import Menu

from axismeld.workflows import uv
from . import display, image_view, in_editor, isolate, materials, search, sets, sharing, shelf, unavailable
from . import translate as t
from .buttons import VIEW_ACTIONS, button


class _UVMenu:
    @classmethod
    def poll(cls, context):
        return in_editor(context)


def _menu_id(key):
    return 'IMAGE_MT_axismeld_uv_' + key


def _menu_class(key, spec):
    def draw(self, context):
        if not in_editor(context):
            return
        layout = self.layout
        can_edit = unavailable(context) is None
        for item in spec[2]:
            if item is None:
                layout.separator()
                continue
            if key == 'isolation' and item == 'add_isolate':
                layout.menu(_menu_id('isolate_sets'), text=t(context, 'Load Set', '加载集'), translate=False)
            row = layout.row()
            row.enabled = item in VIEW_ACTIONS or can_edit
            if item in uv.SUBMENUS:
                en, zh, _ = uv.SUBMENUS[item]
                row.enabled = can_edit or item in {'copy_sets', 'links', 'texture_links', 'sharing', 'hud',
                                                   'whats_new', 'external', 'references'}
                row.menu(_menu_id(item), text=t(context, en, zh), translate=False)
            else:
                toggle = key in {'view', 'hud', 'image', 'textures', 'create'}
                button(row, context, item, settings_button=True, pressed=toggle and display.pressed(context, item))
        obj = context.active_object
        if key == 'whats_new':
            layout.separator()
            layout.prop(context.window_manager.axismeld_uv_fields, 'highlight_new',
                        text=t(context, 'Highlight New Tools', '突出显示新工具'), translate=False)
        if key == 'external':
            search.external(layout, context)
        if key == 'references':
            search.references(layout, context)
        if key == 'shelf_items':
            shelf.draw(layout, context, menu=True)
        if key == 'isolate_sets':
            isolate.draw_sets(layout, context)
        if key in {'links', 'texture_links'}:
            from . import texture_links
            texture_links.draw(layout, context, textures=key == 'texture_links')
        if key == 'copy_sets':
            layers = obj.data.uv_layers if obj and obj.type == 'MESH' else ()
            button(layout, context, 'duplicate_set', text=t(context, 'Copy into New UV Set…', '复制到新 UV 集…'))
            if len(layers) > 1:
                layout.separator()
            for i, layer in enumerate(layers):
                if i != layers.active_index:
                    button(layout, context, 'copy_to_set', value=i, text=layer.name)
        if key == 'sharing' and obj and obj.type == 'MESH':
            layout.separator()
            layout.label(text=t(context, 'Make Current', '设为当前实例'), translate=False)
            objects = sets.objects(context)
            family = set(sharing.family(obj, objects))
            for i, other in enumerate(objects):
                if other in family:
                    button(layout, context, 'active_mesh', value=i, text=other.name,
                           icon='CHECKMARK' if obj == other else 'BLANK1')
        if key == 'sets' and obj and obj.type == 'MESH':
            layout.separator()
            layers = context.active_object.data.uv_layers
            for i, layer in enumerate(layers):
                button(layout, context, 'activate_sets', text=layer.name, value=i,
                       icon='CHECKMARK' if layers.active_index == i else 'BLANK1')
        if key == 'view':
            layout.separator()
            layout.menu('IMAGE_MT_axismeld_uv_id_filter', text=t(context, 'Material ID', '材质 ID'),
                        icon='FILTER', translate=False)
            layout.prop(context.window_manager.axismeld_uv_fields, 'use_shortcuts',
                        text=t(context, 'Maya UV Hotkeys and Marking Menus', 'Maya UV 快捷键和热盒'), translate=False)
        if key == 'textures':
            image = image_view.source_image(context.space_data)
            entries = {}
            for ob in sets.objects(context):
                for _, material, texture, _ in sets.texture_links(ob):
                    entries.setdefault(texture.session_uid, (texture, material.name))
            if entries:
                layout.separator()
                for uid, (texture, name) in entries.items():
                    button(layout, context, 'show_texture', value=uid, text=f'{texture.name}   ·   {name}',
                           icon='CHECKMARK' if texture == image else 'TEXTURE')
            layout.separator()
            layout.template_ID(context.space_data, 'image')
    return type(_menu_id(key), (_UVMenu, Menu), {'__module__': __name__, 'bl_label': spec[0],
                                        'bl_translation_context': 'AxisMeldUV', 'draw': draw})


def _menus(layout, context):
    for key, (en, zh, _) in uv.MENUS.items():
        layout.menu(_menu_id(key), text=t(context, en, zh), translate=False)


class IMAGE_MT_axismeld_uv_editor(_UVMenu, Menu):
    bl_label = 'AxisMeld UV'

    def draw(self, context):
        _menus(self.layout, context)


classes = tuple(_menu_class(k, spec) for k, spec in {**uv.SUBMENUS, **uv.MENUS}.items()) + (
    IMAGE_MT_axismeld_uv_editor,
)


def _set_category(side):
    if not side or side.is_property_readonly('active_panel_category'):
        return False
    try:
        side.active_panel_category = 'UV Toolkit'
    except TypeError:
        # The dynamic enum may still describe the previous editor mode.
        return False
    return True


def show_toolkit(area, *, toggle=False):
    space = area.spaces.active
    side = next((r for r in area.regions if r.type == 'UI'), None)
    if not side:
        return
    if toggle and space.show_region_ui and side.active_panel_category == 'UV Toolkit':
        space.show_region_ui = False
        return
    was_visible = space.show_region_ui
    space.show_region_ui = True
    if not was_visible or not _set_category(side):
        # Category selection becomes writable on the first sidebar layout pass.
        _activate[_token(bpy.context.window, area)] = 10
        if not bpy.app.timers.is_registered(_select_tab):
            bpy.app.timers.register(_select_tab, first_interval=.05)
    area.tag_redraw()


# A new floating UV editor has no existing sidebar layout to preserve. Defer until
# its regions exist, look it up again and never keep RNA objects across window closes.
_initialized = set()
_pending = set()
_activate = {}


def _token(window, area):
    return window.as_pointer(), area.as_pointer(), area.spaces.active.as_pointer()


def _select_tab():
    live = {_token(w, a): (w, a) for w in bpy.context.window_manager.windows
            for a in w.screen.areas if a.ui_type == 'UV'}
    for token in tuple(_activate):
        retries = _activate.pop(token)
        if token not in live:
            continue
        window, area = live[token]
        with bpy.context.temp_override(window=window, area=area):
            if not in_editor(bpy.context) or not area.spaces.active.show_region_ui:
                continue
            region = next((r for r in area.regions if r.type == 'UI'), None)
            if _set_category(region):
                area.tag_redraw()
            elif retries:
                _activate[token] = retries - 1
    return .05 if _activate else None


def _init_floating():
    windows = bpy.context.window_manager.windows
    live = {_token(w, a): (w, a) for w in windows if w.parent for a in w.screen.areas if a.ui_type == 'UV'}
    _initialized.intersection_update(live)
    for token in _defaults.keys() - live.keys():
        _defaults.pop(token)
    for token in tuple(_pending):
        _pending.discard(token)
        if token not in live:
            continue
        window, area = live[token]
        with bpy.context.temp_override(window=window, area=area):
            if not in_editor(bpy.context) or len(window.screen.areas) != 1:
                continue
            _initialized.add(token)
            space = area.spaces.active
            if not space.show_region_ui:
                _defaults[token] = [area.show_menus, space.show_region_tool_header, True]
                space.show_region_tool_header = True
                area.show_menus = False
                show_toolkit(area)
    return None


_defaults = {}


def _restore(window, area):
    token = _token(window, area)
    original = _defaults.pop(token, None)
    _initialized.discard(token)
    if original is None:
        return
    space = area.spaces.active
    if not area.show_menus:
        area.show_menus = original[0]
    if space.show_region_tool_header:
        space.show_region_tool_header = original[1]
    if original[2]:
        space.show_region_ui = False


def _restore_inactive():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'IMAGE_EDITOR' and _token(window, area) in _defaults:
                with bpy.context.temp_override(window=window, area=area):
                    if not in_editor(bpy.context):
                        _restore(window, area)


# Sync belongs to the scene, not to a UV area. Apply the Maya default
# once, then respect explicit changes even across multiple editors.
_sync_seen = set()
_sync_pending = set()


def _sync_editors():
    # Defer ToolSettings writes out of the draw callback. Re-check ownership
    # because a floating window can close before this one-shot timer runs.
    from .geometry import mesh_busy
    from .selection import enable_sync

    ctx = bpy.context
    if mesh_busy(ctx):
        return .1
    pending = _sync_pending.copy()
    _sync_pending.clear()
    for window in ctx.window_manager.windows:
        uid = window.scene.session_uid
        if uid not in pending or uid in _sync_seen:
            continue
        for area in window.screen.areas:
            if area.ui_type != 'UV':
                continue
            with ctx.temp_override(window=window, area=area):
                if in_editor(ctx):
                    enable_sync(ctx)
                    _sync_seen.add(uid)
                    break
    return None


def menu_bar(self, context):
    if not in_editor(context):
        if (_defaults and _token(context.window, context.area) in _defaults and
                not bpy.app.timers.is_registered(_restore_inactive)):
            bpy.app.timers.register(_restore_inactive)
        return
    area = context.area
    uid = context.scene.session_uid
    if uid not in _sync_seen:
        _sync_seen.intersection_update(scene.session_uid for scene in bpy.data.scenes)
        if context.tool_settings.use_uv_select_sync:
            _sync_seen.add(uid)
        else:
            _sync_pending.add(uid)
            if not bpy.app.timers.is_registered(_sync_editors):
                bpy.app.timers.register(_sync_editors)
    if context.mode == 'EDIT_MESH' and (context.space_data.uv_editor.use_live_unwrap or
                                        context.tool_settings.use_edge_path_live_unwrap):
        from .overlay import resume
        resume()
    display.observe(context)
    if context.window.parent and len(context.screen.areas) == 1:
        token = _token(context.window, area)
        if token in _defaults and token not in _activate and context.space_data.show_region_ui:
            # Native category fallback can have run by the time a mode change
            # is drawn. Only restore a sidebar we still own on the last UV draw.
            side = next((r for r in area.regions if r.type == 'UI'), None)
            if side and side.active_panel_category:
                _defaults[token][2] = side.active_panel_category == 'UV Toolkit'
        if token not in _initialized and token not in _pending:
            _pending.add(token)
            if not bpy.app.timers.is_registered(_init_floating):
                bpy.app.timers.register(_init_floating)
    row = self.layout.row(align=True)
    if area.width < 980 * context.preferences.system.ui_scale:
        row.menu('IMAGE_MT_axismeld_uv_editor', text='UV', translate=False)
    else:
        _menus(row, context)
    row.separator()
    button(row, context, 'toggle_tools', text='', pressed=context.space_data.show_region_ui)
    button(row, context, 'view_bar', text='', pressed=context.space_data.show_region_tool_header)
    shelf.draw(row, context)
    self.layout.separator_spacer()


def view_bar(self, context):
    if not in_editor(context):
        return
    space = context.space_data
    editor = space.uv_editor
    state = {
        **display.state(context),
        'isolate': isolate.active(context),
        'wire': not editor.show_faces and not editor.show_stretch,
        'shade': editor.show_faces and not editor.show_stretch,
        'distortion': editor.show_stretch,
        'grid': editor.show_grid_over_image if space.image else space.overlay.show_grid_background,
        'pixel_snap': editor.pixel_round_mode != 'DISABLED',
    }
    row = self.layout.row(align=True)
    for key in uv.VIEW_BAR:
        if key == 'grid':
            button(row, context, 'match_grid', text='')
        if key in {'border', 'grid', 'snapshot'}:
            row.separator(factor=.6)
        button(row, context, key, text='', pressed=state.get(key, False))
    self.layout.separator_spacer()
    row = self.layout.row(align=True)
    button(row, context, 'show_image', text='', pressed=bool(space.image))
    obj = context.active_object
    layer = obj.data.uv_layers.active if obj and obj.type == 'MESH' else None
    checker = 'assign_checker' if layer and (state.get('assign_checker') or not state.get('checker')) else 'checker'
    button(row, context, checker, text='', pressed=bool(state.get(checker)))
    source = image_view.source_image(space)
    row.menu(_menu_id('textures'), text=(source.name if source else
                                       t(context, 'No texture', '未找到纹理')), translate=False)
    for name in ('unfiltered', 'image_ratio'):
        button(row, context, name, text='', pressed=bool(space.image) and image_view.enabled(space, name))
    button(row, context, 'image_channel', text='')
    button(row, context, 'dim', text='', pressed=state.get('dim', False))
    if context.area.width > 1050 * context.preferences.system.ui_scale:
        slider = row.row(align=True)
        slider.ui_units_x = 4
        slider.prop(context.window_manager.axismeld_uv_fields, 'image_dim', text='', slider=True)
    button(row, context, 'pixel_snap', text='', pressed=state['pixel_snap'])
    row.separator(factor=.6)
    width = context.area.width / context.preferences.system.ui_scale
    if width > 1150:
        for key in ('exposure', 'gamma', 'view_transform'):
            button(row, context, key, text='')
    button(row, context, 'colors', text='', icon='SEQ_LUMA_WAVEFORM')
    row.separator(factor=.6)
    wide = width > 1260
    button(row, context, 'manage_sets', text=(layer.name if layer and wide else 'UV'))
    if not space.show_gizmo and context.mode == 'EDIT_MESH':
        materials.filter_bar(row, context)
    self.layout.separator()


def clear(*, keep_sync=False):
    if _defaults:
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == 'IMAGE_EDITOR':
                    _restore(window, area)
        _defaults.clear()
    for fn in (_init_floating, _select_tab, _restore_inactive, _sync_editors):
        if bpy.app.timers.is_registered(fn):
            bpy.app.timers.unregister(fn)
    _activate.clear()
    if not keep_sync:
        _sync_seen.clear()
    _sync_pending.clear()
    _initialized.clear()
    _pending.clear()
