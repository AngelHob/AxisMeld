# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Top-menu access to explicitly selected subjects. Never read a hover or preselection."""
from functools import cache as cached
from hashlib import sha256
import logging

from . import context_hotbox, context_view


EQUIVALENTS = {
    'context.object.bounds': ('display.bounds', 'display.hide_bounds'),
    'context.color_editor': ('color.attribute_editor',),
    'context.color_sets': ('color.attribute_active',),
    'context.paint_color_attribute': ('modify.paint_color_attribute',),
    'context.uv_set_editor': ('maya.modeling.uv.uv_set_editor',),
}

_CLIP = 'object.time_editor.select_clip.'
_MATERIALS = ('material_attributes', 'assign_new_material', 'assign_surface_material',
              'assign_existing_material', 'assign_favorite_material', 'material_favorites')
_GROUPS = (
    ('common.modify', 'Selected Object', '选中的物体',
     ('object_attributes', 'mesh_attributes', 'attribute_distribution', 'attribute_values',
      'collection_instances', 'modifier_links')),
    ('common.modify', 'Modifier Inputs', '修改器输入',
     ('modifier_inputs', 'modifier_input_table', 'select_modifier_inputs',
      'enable_modifier_inputs', 'disable_modifier_inputs')),
    ('common.modify', 'Modifier Users', '修改器引用方',
     ('modifier_outputs', 'modifier_output_table', 'select_modifier_outputs',
      'enable_modifier_outputs', 'disable_modifier_outputs')),
    ('menubar.rendering.lighting_shading', 'Materials on Selection', '所选项的材质', _MATERIALS),
    ('menubar.rendering.texturing', 'Paint Selected Mesh', '绘制所选网格', ('object.paint_3d',)),
    ('modeling.uv', 'Selected Mesh UV Sets', '所选网格的 UV 集', ('choose_uv_set', 'uv_links')),
    *(('menubar.animation.playback', en, zh, tuple(
        _CLIP + scope + '.' + match for match in ('exact', 'all', 'any', 'none')))
      for scope, en, zh in (
          ('exclude_parent', 'Select NLA Strips by Source · Exclude Parents', '按来源选择 NLA 片段 · 不含父级'),
          ('include_parent', 'Select NLA Strips by Source · Include Parents', '按来源选择 NLA 片段 · 包含父级'))),
)
COMMON = {
    'common.channels': ('Channels and Filters…', '通道与筛选…'),
    'common.display_layers': ('Display Layers…', '显示层…'),
    'common.animation_layers': ('Animation Layers…', '动画层…'),
}
_COMMON_HINT = 'Open the Common tab in Properties beside this 3D viewport'
COMMANDS = frozenset('context.' + name for *_, group in _GROUPS for name in group) | COMMON.keys()
_ERRORS = (AttributeError, ReferenceError, RuntimeError, ValueError, TypeError, KeyError, IndexError)
_TARGET = 'Select the active object in Object Mode'
_VIEW = 'Use an active 3D viewport'


@cached
def _labels():
    """Use the same localized labels as the provider catalog, without importing bpy."""
    labels = {}

    def collect(identifier, kind, label, *, command='', **kwargs):
        if command in COMMANDS:
            labels[command] = label
        return {}

    context_hotbox.component_companion(collect)
    return labels


def contributions():
    labels = _labels()
    yield 'common.windows', 'Common', '常用', tuple(('subject', key, titles[0]) for key, titles in COMMON.items())
    for root, en, zh, group in _GROUPS:
        yield root, en, zh, tuple(('subject', key, labels[key]) for key in ('context.' + name for name in group))


def _identity(block):
    return (block.session_uid, block.as_pointer()) if block else None


def _common(context, key, token):
    # Only the live, uniquely adjacent Properties editor owns these row selections.
    from bl_ui import space_axismeld_dock as dock, space_axismeld_layer_bar as layers
    host = dock.channel_host
    area = host.properties_for(context, context.area)
    region = host.host_region(area)
    if (not host.is_common(area) or area.spaces.active.pin_id is not None or
            not region or region.width <= 1 or region.height <= 1):
        return None, '', _COMMON_HINT
    obj = context.active_object
    if key != 'common.display_layers' and (
            not obj or obj != context.view_layer.objects.active or obj != context.object or obj.hide_select or
            not obj.select_get(view_layer=context.view_layer) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
            context_view.camera_hidden(context, obj)):
        return None, '', 'Select a visible active object'
    with context.temp_override(area=area, region=region):
        channel = dock._channel_token(context)
        if key == 'common.channels':
            if not channel:
                return None, '', _TARGET
            state = (channel, dock._channel_view(context, channel))
        elif key == 'common.display_layers':
            state = layers._menu_row(layers._display(context))
        else:
            state = dock.track_bar._target(context)
        proof = (key, token, _identity(context.workspace), dock._panel_token(context, area),
                 region.as_pointer(), context.mode, _identity(obj), state,
                 dock._attribute_view(context) in dock._anim_views)
    return (area, region), sha256(repr(proof).encode()).hexdigest(), ''


def _show_common(context, key, host):
    import bpy
    from bl_ui import space_axismeld_dock as dock, space_axismeld_layer_bar as layers
    from bl_ui.space_axismeld_layout import _t

    def popup(menu, ctx):
        layout = menu.layout
        if key == 'common.channels':
            token = dock._channel_token(ctx)
            if token:
                dock._channel_titles(layout, ctx, token, dock._channel_view(ctx, token))
        elif key == 'common.animation_layers':
            dock.track_bar._menus(layout, ctx)
        else:
            layout.context_string_set('axismeld_display_source', repr(layers._source(ctx)))
            layout.context_string_set('axismeld_display_row', layers._menu_row(layers._display(ctx)))
            layout.context_string_set('axismeld_display_compact', '1')
            layers._titles(layout, ctx)

    area, region = host
    with context.temp_override(area=area, region=region):
        if key != 'common.channels':
            animation = key == 'common.animation_layers'
            if animation != (dock._attribute_view(context) in dock._anim_views):
                status = bpy.ops.outliner.axismeld_layer_tab('EXEC_DEFAULT', False, animation=animation,
                                                    token=dock._panel_token(context, area))
                if 'FINISHED' not in status:
                    return {'CANCELLED'}
        context.window_manager.popup_menu(popup, title=_t(context, *COMMON[key]))
    return {'FINISHED'}


def _subject(context, key, token, cache):
    """Return a live provider and a comparable proof. Only the proof survives the menu."""
    from bl_ui import space_axismeld_layout as ui
    if (key not in COMMANDS or not token or not ui.is_maya(context) or
            context.window_manager.is_interface_locked or getattr(context.region, 'type', None) != 'WINDOW' or
            getattr(context.area, 'type', None) != 'VIEW_3D' or context.area.spaces.active != context.space_data):
        return None, '', _VIEW
    if key in COMMON:
        return _common(context, key, token)
    obj = context.active_object
    layer = context.view_layer
    if (not obj or obj != layer.objects.active or obj != context.object or obj.hide_select or
            not obj.select_get(view_layer=layer) or
            not obj.visible_get(view_layer=layer, viewport=context.space_data) or
            context_view.camera_hidden(context, obj)):
        return None, '', _TARGET
    if context.mode == 'EDIT_MESH' and obj == context.edit_object:
        from . import face_material_assign as provider
        if key not in provider.COMMANDS:
            return None, '', _TARGET
    elif context.mode == 'OBJECT' and obj.mode == 'OBJECT':
        provider = context_hotbox.target_provider(key)
    else:
        return None, '', _TARGET
    if not provider:
        return None, '', 'Native operation is unavailable'
    allowed, reason = provider.available(context, key, cache=cache)
    if not allowed:
        if reason and reason.startswith('Right-click'):
            reason = 'Requires an active selected mesh in Object Mode' if 'mesh' in reason else _TARGET
        return None, '', reason or _TARGET

    # The native dialogs also check their own secondary selections at confirmation.
    extra = None
    if context.mode == 'EDIT_MESH':
        if 'subject_faces' not in cache:
            # Same geometry, visibility, slot and face-selection proof for all six rows.
            cache['subject_faces'] = provider._capture(context, provider.MANAGE, False)
        extra = cache['subject_faces']
        if not extra:
            return None, '', 'Select visible faces on one local single-user mesh with data-linked slots'
    elif key.startswith('context.object.time_editor.select_clip.'):
        if 'subject_clips' not in cache:
            cache['subject_clips'] = tuple(sorted(
                _identity(item) for item in context.selected_objects
                if item.visible_get(view_layer=layer, viewport=context.space_data)
                and not context_view.camera_hidden(context, item)))
        extra = cache['subject_clips']
        if _identity(obj) not in extra:
            return None, '', _TARGET
    elif key.removeprefix('context.') in _MATERIALS:
        if key.startswith('context.assign_'):
            # The RMB provider accepts a whole view-layer selection. A top-menu
            # command bound to one active subject must never write to its peers.
            if 'subject_single' not in cache:
                cache['subject_single'] = not any(
                    item != obj and item.select_get(view_layer=layer) for item in layer.objects)
            if not cache['subject_single']:
                return None, '', 'Select a single editable mesh object'
        extra = (obj.active_material_index, tuple(_identity(slot.material) for slot in obj.material_slots))
    proof = (key, token, _identity(context.workspace), _identity(context.scene), context.space_data.as_pointer(),
             context.mode, _identity(obj), _identity(obj.data), extra)
    return provider, sha256(repr(proof).encode()).hexdigest(), ''


def capture(context, key, *, cache=None):
    import bpy
    from . import menubar_runtime as runtime
    if key not in COMMANDS:
        return '', '', 'Unknown AxisMeld command'
    try:
        token = runtime.source_token(context)
        source = runtime._from_token(context, token, True)
        if source:
            with runtime._override(source):
                _, proof, reason = _subject(bpy.context, key, token, cache if cache is not None else {})
                return token, proof, reason
    except _ERRORS:
        logging.getLogger(__name__).exception('Cannot capture application subject for %s', key)
    return '', '', _VIEW


def run(context, key, token, proof):
    import bpy
    from . import menubar_runtime as runtime
    if key not in COMMANDS or not token or not proof:
        return {'CANCELLED'}
    try:
        source = runtime._from_token(context, token, True)
        if source:
            with runtime._override(source):
                provider, current, _ = _subject(bpy.context, key, token, {})
                if provider and proof == current:
                    if key in COMMON:
                        return _show_common(bpy.context, key, provider)
                    result = provider.run(bpy.context, key)
                    return {'FINISHED'} if result & {'RUNNING_MODAL', 'INTERFACE'} else result
    except _ERRORS:
        logging.getLogger(__name__).exception('Cannot execute application subject %s', key)
    return {'CANCELLED'}


def draw(layout, context, key, label, *, cache=None):
    from .translations import iface, tip
    token, proof, reason = capture(context, key, cache=cache)
    row = layout.row()
    row.enabled = bool(proof)
    from bl_ui.space_axismeld_layout import _t
    title = _t(context, *COMMON[key]) if key in COMMON else iface(label, 'Operator')
    if reason == _COMMON_HINT:
        hint = _t(context, reason, '请在此三维视口旁的属性编辑器中打开常用页')
    else:
        hint = tip(reason, 'Operator') if reason else title
    row.context_string_set('axismeld_help', hint)
    op = row.operator('wm.axismeld_application_subject', text=title, translate=False)
    op.key, op.token, op.proof, op.hint = key, token, proof, hint


def operator_classes():
    import bpy
    from bpy.props import StringProperty

    class WM_OT_axismeld_application_subject(bpy.types.Operator):
        bl_idname = 'wm.axismeld_application_subject'
        bl_label = ''
        bl_options = {'INTERNAL'}
        key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
        token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
        proof: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
        hint: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

        @classmethod
        def description(cls, context, properties):
            return properties.hint

        def execute(self, context):
            return run(context, self.key, self.token, self.proof)

    return (WM_OT_axismeld_application_subject,)
