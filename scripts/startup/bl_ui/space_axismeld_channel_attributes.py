# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native scalar controls for the active object's or pose bone's custom properties."""

import bpy
from bpy.props import IntProperty, StringProperty
from bpy.types import Operator, Panel
from rna_prop_ui import draw as draw_properties, rna_idprop_quote_path

from . import space_axismeld_channel_controls as controls
from .space_axismeld_layout import _t


_PAGE_SIZE = 12
_pages = {}


def reset():
    _pages.clear()


# These attributes belong to the bundled CAD store, including the serialized shape.
# Exclude exact keys before reading values. Artists may also use the nproto_ prefix.
_CAD_STORAGE = frozenset({
    'nproto_brep', 'nproto_disp', 'nproto_hist', 'nproto_msig', 'nproto_rev',
    'nproto_waits', 'nproto_natural', 'nproto_untrimmed', 'nproto_tex',
    'nproto_base', 'nproto_stack', 'nproto_flipped', 'nproto_build_key',
    'nproto_feature_synced', 'nproto_place', 'nproto_home', 'nproto_peek', 'nproto_pending',
})


def _properties(target):
    registered = target.bl_rna.properties
    cad_surface = (getattr(target, 'type', None) == 'MESH' and
                   all(key in target for key in ('nproto_brep', 'nproto_disp', 'nproto_rev')))
    return tuple(key for key in target.keys()
                 if key and not key.startswith('_') and not (cad_surface and key in _CAD_STORAGE) and
                 registered.get(key) is None and isinstance(target[key], (float, int, bool, str)))


def _page(token, keys):
    return min(_pages.get(token, 0), max(0, (len(keys) - 1) // _PAGE_SIZE))


class UI_OT_axismeld_channel_attributes(Operator):
    bl_idname = 'ui.axismeld_channel_attributes'
    bl_label = 'Show Custom Attributes'
    bl_options = {'INTERNAL'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    step: IntProperty(default=0, min=-1, max=1, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.step:
            return _t(context, 'Change page of custom attributes', '切换自定义属性页')
        return _t(context, 'Show native scalar properties of the active item below transform channels',
                  '在变换行下方显示活动项的原生标量自定义属性')

    def execute(self, context):
        from .space_axismeld_dock import _channel_token, _target
        if not self.token:
            return {'CANCELLED'}
        if self.token != _channel_token(context) and (
                self.step or self.token != controls.empty_display_source(context)):
            return {'CANCELLED'}
        prefs = controls.settings(context)
        if not self.step:
            controls.save(context, prefs._replace(custom=not prefs.custom))
            return {'FINISHED'}
        if not prefs.custom:
            return {'CANCELLED'}
        keys = _properties(_target(context))
        page = _page(self.token, keys) + self.step
        if page < 0 or page * _PAGE_SIZE >= len(keys):
            return {'CANCELLED'}
        if len(_pages) >= 64 and self.token not in _pages:
            del _pages[next(iter(_pages))]
        _pages[self.token] = page
        context.area.tag_redraw()
        return {'FINISHED'}


class VIEW3D_PT_axismeld_channel_attributes(Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'WINDOW'
    bl_label = 'Custom Properties'
    bl_ui_units_x = 22

    @classmethod
    def poll(cls, context):
        from .space_axismeld_dock import _channel_token
        return bool(_channel_token(context))

    def draw(self, context):
        from .space_axismeld_dock import _target
        target = _target(context)
        if not target:
            return
        layout = self.layout
        bone = context.mode == 'POSE'
        layout.label(text=controls.display_name(context, target.name),
                     icon='BONE_DATA' if bone else 'OBJECT_DATA', translate=False)
        member, kind = (('active_pose_bone', bpy.types.PoseBone) if bone else
                        ('active_object', bpy.types.Object))
        draw_properties(layout, context, member, kind, use_edit=target.id_data.is_editable)


def draw_toggle(layout, context, token, *, separate=True):
    if separate:
        layout.separator()
    op = layout.operator('ui.axismeld_channel_attributes', text=_t(context, 'Custom Attributes', '自定义属性'),
                         translate=False, icon='CHECKBOX_HLT' if controls.settings(context).custom else 'CHECKBOX_DEHLT')
    op.token, op.step = token, 0


def draw_edit(layout, context):
    op = layout.operator('wm.call_panel', icon='PROPERTIES', translate=False,
                         text=_t(context, 'Manage Custom Attributes...', '管理自定义属性…'))
    op.name = 'VIEW3D_PT_axismeld_channel_attributes'
    op.keep_open = True


def draw(layout, context, target, token):
    if not controls.settings(context).custom:
        return
    keys = _properties(target)
    if not keys:
        return
    page = _page(token, keys)
    start = page * _PAGE_SIZE
    title = layout.row(align=True)
    title.label(text=_t(context, 'Custom Attributes', '自定义属性'), translate=False)
    if len(keys) > _PAGE_SIZE:
        total = (len(keys) + _PAGE_SIZE - 1) // _PAGE_SIZE
        title.label(text=f'{page + 1}/{total}', translate=False)
        for step, icon in ((-1, 'TRIA_LEFT'), (1, 'TRIA_RIGHT')):
            button = title.row(align=True)
            button.enabled = 0 <= page + step < total
            op = button.operator('ui.axismeld_channel_attributes', text='', icon=icon, emboss=False)
            op.token, op.step = token, step
    body = layout.column(align=True)
    body.use_property_split = False
    body.use_property_decorate = False
    for key in keys[start:start + _PAGE_SIZE]:
        path = rna_idprop_quote_path(key)
        row = body.split(factor=.4, align=True)
        row.label(text=key, translate=False)
        field = row.row(align=True)
        field.prop(target, path, text='')
        if not isinstance(target[key], str):
            field.prop_decorator(target, path)


classes = (UI_OT_axismeld_channel_attributes, VIEW3D_PT_axismeld_channel_attributes)
