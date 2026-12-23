# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native effector collection and weights for one existing physics system."""

from typing import NamedTuple

import bpy
from bpy.app.translations import pgettext_iface as iface
from bpy.props import IntProperty, StringProperty

from . import menubar_runtime as runtime
from .commands import PRESET_NAME

KEY = 'window.field_weights'
_TITLE = 'Field Weights (Active Object)'
_SOURCE = 'Source window is unavailable'
_ERRORS = (AttributeError, IndexError, ReferenceError, RuntimeError, TypeError, ValueError)
# Only plain identities survive a popover redraw, never RNA references.
_opened = {}


class _System(NamedTuple):
    kind: str
    label: str
    name: str
    icon: str
    weights: object
    owner: object
    cache: object
    edited: bool = False

    def identity(self):
        return (self.kind, self.name, self.owner.session_uid, self.weights.as_pointer(),
                self.cache.as_pointer() if self.cache else 0)


def _systems(obj, engine):
    from bl_ui import properties_particle as particles
    from bl_ui import properties_physics_cloth as cloth
    from bl_ui import properties_physics_fluid as fluid
    from bl_ui import properties_physics_softbody as soft

    for md in obj.modifiers:
        if (md.type == 'CLOTH' and obj.type == 'MESH' and
                engine in cloth.PHYSICS_PT_cloth_field_weights.COMPAT_ENGINES and md.settings):
            yield _System('CLOTH', 'Cloth', md.name, 'MOD_CLOTH',
                          md.settings.effector_weights, obj, md.point_cache)
        elif (md.type == 'SOFT_BODY' and obj.type in soft.COMPAT_OB_TYPES and
              engine in soft.PHYSICS_PT_softbody_field_weights.COMPAT_ENGINES and md.settings):
            yield _System('SOFTBODY', 'Soft Body', md.name, 'MOD_PHYSICS',
                          md.settings.effector_weights, obj, md.point_cache)
        elif (md.type == 'FLUID' and obj.type == 'MESH' and md.fluid_type == 'DOMAIN' and
              engine in fluid.PHYSICS_PT_field_weights.COMPAT_ENGINES and md.domain_settings):
            domain = md.domain_settings
            yield _System('SMOKE', 'Fluid Domain', md.name, 'MOD_FLUIDSIM',
                          domain.effector_weights, obj, domain)

    if engine in particles.PARTICLE_PT_field_weights.COMPAT_ENGINES:
        for psys in obj.particle_systems:
            settings = psys.settings
            if settings and not settings.is_fluid:
                yield _System('PSYS', 'Particle System', f'{psys.name} · {settings.name_full}',
                              'PARTICLES', settings.effector_weights, settings,
                              psys.point_cache, psys.is_edited)


def _plan(context, key):
    from bl_ui.space_axismeld_layout import is_maya_panel

    win = context.window
    wm = context.window_manager
    if (key != KEY or not win or win.screen != context.screen or win.workspace != context.workspace or
            win.scene != context.scene or win.view_layer != context.view_layer or
            context.area.type != 'VIEW_3D' or context.area.spaces.active != context.space_data or
            context.region.type != 'WINDOW' or wm.is_interface_locked or
            wm.keyconfigs.active.name != PRESET_NAME or not is_maya_panel(context)):
        return None, (), _SOURCE
    token = runtime.source_token(context)
    if not token:
        return None, (), _SOURCE
    obj = context.active_object
    if (context.mode != 'OBJECT' or not obj or obj != context.view_layer.objects.active or
            obj.library or obj.override_library or not obj.is_editable or
            not obj.select_get(view_layer=context.view_layer) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return None, (), 'Select an editable local active object in Object Mode'
    systems = tuple(s for s in _systems(obj, context.engine) if s.weights and s.weights.id_data == s.owner)
    if not systems:
        return None, (), 'No supported field weights on the active object for this engine'
    stamp = (token, context.workspace.session_uid, context.space_data.as_pointer(), obj.session_uid,
             context.engine, tuple(s.identity() for s in systems))
    return stamp, systems, ''


def target(context, key):
    try:
        return _plan(context, key)[0]
    except _ERRORS:
        return None


def available(context, key):
    try:
        stamp, _, reason = _plan(context, key)
        if not stamp:
            return False, reason
        if not bpy.ops.wm.call_panel.poll():
            return False, 'Native operation is unavailable'
        return True, ''
    except _ERRORS:
        return False, _SOURCE


def _locked(obj, system, scene):
    if tuple(obj.users_scene) != (scene,):
        return 'Object shared between scenes'
    owner = system.owner
    if system.kind == 'PSYS':
        if owner.library or owner.override_library or not owner.is_editable or owner.users != 1:
            return 'Shared or linked particle settings'
        if system.edited:
            return 'Edited particle system'
    cache = system.cache
    if not cache:
        return 'Cache state unavailable'
    if system.kind == 'SMOKE':
        if cache.is_cache_baking_any or cache.has_cache_baked_any:
            return 'Baking or baked simulation'
    else:
        for item in (cache, *cache.point_caches):
            if item.is_baking or item.is_baked:
                return 'Baking or baked simulation'
            if item.use_external:
                return 'External point cache'
    return ''


def _resolve(context, stamp, index):
    source = runtime._from_token(context, stamp[0], True)
    if source and source.area == context.area:
        with runtime._override(source):
            current, systems, _ = _plan(bpy.context, KEY)
            if current == stamp and 0 <= index < len(systems):
                return source.view_layer.objects.active, systems[index]
    return None


def _label(system):
    return f'{iface(system.label)} · {system.name}'


class VIEW3D_PT_axismeld_field_weights(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = _TITLE
    bl_ui_units_x = 25

    @classmethod
    def unregister(cls):
        _opened.clear()

    def draw(self, context):
        from bl_ui.properties_physics_common import effector_weights_ui

        layout = self.layout
        try:
            entry = _opened.get(context.window.as_pointer())
            source = entry and _resolve(context, *entry)
            if not source:
                layout.label(text='Reopen to refresh', icon='ERROR')
                return
            obj, system = source
            reason = _locked(obj, system, context.scene)
        except _ERRORS:
            layout.label(text='Reopen to refresh', icon='ERROR')
            return
        layout.label(text=obj.name_full, icon='OBJECT_DATA', translate=False)
        layout.label(text=_label(system), icon=system.icon, translate=False)
        if reason:
            layout.label(text=reason, icon='LOCKED')
        else:
            layout.label(text='Changes apply immediately and may reset the simulation preview', icon='INFO')
        layout.context_pointer_set('object', obj)
        layout.enabled = not reason
        effector_weights_ui(self, system.weights, system.kind)


def _open(context, stamp, index):
    window_id = context.window.as_pointer()
    _opened[window_id] = stamp, index
    try:
        result = bpy.ops.wm.call_panel('EXEC_DEFAULT', False,
                                       name=VIEW3D_PT_axismeld_field_weights.__name__, keep_open=True)
        if 'INTERFACE' in result or 'FINISHED' in result:
            return {'FINISHED'}
    except _ERRORS:
        pass
    _opened.pop(window_id, None)
    return {'CANCELLED'}


class OBJECT_OT_axismeld_select_field_weights(bpy.types.Operator):
    bl_idname = 'object.axismeld_select_field_weights'
    bl_label = _TITLE
    bl_options = {'INTERNAL'}

    origin: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    index: IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        try:
            source = runtime._from_token(context, self.origin, True)
            if source and source.area == context.area:
                with runtime._override(source):
                    current, systems, _ = _plan(bpy.context, KEY)
                    if current and repr(current) == self.stamp and 0 <= self.index < len(systems):
                        return _open(bpy.context, current, self.index)
        except _ERRORS:
            pass
        return {'CANCELLED'}


def run(context, key):
    try:
        stamp, systems, _ = _plan(context, key)
        if not stamp or not bpy.ops.wm.call_panel.poll():
            return {'CANCELLED'}
        if len(systems) == 1:
            return _open(context, stamp, 0)

        # No change to active modifier or active particle index, even for the chosen system.
        labels = tuple((_label(s), s.icon) for s in systems)
        identity = repr(stamp)

        def draw(menu, _ctx):
            menu.layout.operator_context = 'EXEC_DEFAULT'
            for index, (name, icon) in enumerate(labels):
                op = menu.layout.operator('object.axismeld_select_field_weights', text=name, icon=icon, translate=False)
                op.origin, op.stamp, op.index = stamp[0], identity, index

        context.window_manager.popup_menu(draw, title=iface(_TITLE))
        return {'FINISHED'}
    except _ERRORS:
        return {'CANCELLED'}


classes = (VIEW3D_PT_axismeld_field_weights, OBJECT_OT_axismeld_select_field_weights)
