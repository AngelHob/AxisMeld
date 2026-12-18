# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Browse configured modifier object references from an already resolved RMB target."""
import json

ROWS = (
    ('inputs.nodes', 'context.modifier_inputs', 'Modifier Inputs…'),
    ('outputs.nodes', 'context.modifier_outputs', 'Modifier Users…'),
    ('dg_traversal.nodes', 'context.modifier_links', 'Direct Modifier Links…'),
)
COMMANDS = frozenset(command for _, command, _ in ROWS)
_INPUTS, _OUTPUTS, _LINKS = (command for _, command, _ in ROWS)
_ERRORS = (AttributeError, RuntimeError, ReferenceError, TypeError, ValueError)
_OBJECT_LIMIT, _STACK_LIMIT, _ROW_LIMIT = 2048, 4096, 12

# Explicit RNA fields only. No traversal inside ID properties, node groups or collections.
_SLOTS = {
    'ARMATURE': ('object',),
    'ARRAY': ('offset_object', 'start_cap', 'end_cap', 'curve'),
    'BOOLEAN': ('object',),
    'CAST': ('object',),
    'CURVE': ('object',),
    'DATA_TRANSFER': ('object',),
    'HOOK': ('object',),
    'LATTICE': ('object',),
    'MESH_DEFORM': ('object',),
    'MIRROR': ('mirror_object',),
    'NORMAL_EDIT': ('target',),
    'SCREW': ('object',),
    'SHRINKWRAP': ('target', 'auxiliary_target'),
    'SIMPLE_DEFORM': ('origin',),
    'SURFACE_DEFORM': ('target',),
    'WARP': ('object_from', 'object_to'),
}


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def available(context, command, *, cache=None):
    if command in COMMANDS and getattr(context, 'mode', '') == 'OBJECT':
        try:
            view = context.space_data
            obj = context.view_layer.objects.active
            if (view.type == 'VIEW_3D' and context.region.type == 'WINDOW' and
                    obj == context.active_object and obj.type == 'MESH' and
                    obj.select_get(view_layer=context.view_layer) and
                    obj.visible_get(view_layer=context.view_layer, viewport=view)):
                return True, ''
        except _ERRORS:
            pass
    return False, 'Requires an active selected mesh in Object Mode'


def _identity(obj):
    def key(item):
        return (item.session_uid, item.as_pointer(), item.name_full)
    return key(obj), key(obj.data) if obj.data else None


def _proof(*values):
    return json.dumps(values, separators=(',', ':'))


def _section(context, outgoing):
    """Yield plain display fields plus a transient target. Never retain RNA in a popup."""
    active = context.active_object
    owners = context.view_layer.objects if outgoing else (active,)
    visited = 0
    for index, owner in enumerate(owners):
        if index >= _OBJECT_LIMIT:
            yield None
            return
        if outgoing and owner == active:
            continue
        for mod in owner.modifiers:
            visited += 1
            if visited > _STACK_LIMIT:
                yield None
                return
            found = False
            for slot in _SLOTS.get(mod.type, ()):
                if mod.type == 'BOOLEAN' and mod.operand_type != 'OBJECT':
                    continue
                if mod.type == 'ARRAY' and (
                        (slot == 'offset_object' and not mod.use_object_offset) or
                        (slot == 'curve' and mod.fit_type != 'FIT_CURVE')):
                    continue
                if slot == 'auxiliary_target' and mod.wrap_method != 'PROJECT':
                    continue
                ref = getattr(mod, slot, None)
                if not ref or ref == owner or (outgoing and ref != active):
                    continue
                found = True
                target = owner if outgoing else ref
                label = f'{target.name_full}  ·  {mod.name}'
                if len(_SLOTS[mod.type]) > 1:
                    label += '  ·  ' + mod.bl_rna.properties[slot].name
                proof = ('OUT' if outgoing else 'IN') + _proof(
                    _identity(target), mod.persistent_uid, mod.as_pointer(),
                    mod.type, mod.name, slot)
                yield label, mod.show_viewport, proof, target
            if not outgoing and not found:
                yield mod.name, mod.show_viewport, '', None


def _display(context, outgoing):
    rows = []
    for item in _section(context, outgoing):
        if item is None or len(rows) == _ROW_LIMIT:
            return rows, True
        label, shown, proof, target = item
        if target and (target.hide_select or target.mode != 'OBJECT' or
                       not target.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            proof = ''
        rows.append((label, shown, proof))
    return rows, False


def run(context, command):
    from . import menubar_runtime, property_navigation
    if not available(context, command)[0]:
        return {'CANCELLED'}
    source = menubar_runtime.source_token(context)
    if not source:
        return {'CANCELLED'}
    active = context.active_object
    anchor = _proof(_identity(active))
    title = _text(context, 'Modifier Links', '修改器关联') + ' · ' + active.name_full
    sections = []
    if command != _OUTPUTS:
        sections.append((_text(context, 'Inputs · Modifier Stack', '输入 · 修改器栈'), *_display(context, False)))
    if command != _INPUTS:
        sections.append((_text(context, 'Users · Current View Layer', '引用方 · 当前视层'), *_display(context, True)))
    properties = command != _OUTPUTS and property_navigation.available(context, 'MODIFIER')[0]

    def draw(menu, ctx):
        layout = menu.layout
        layout.operator_context = 'EXEC_DEFAULT'
        for heading, rows, limited in sections:
            layout.label(text=heading, translate=False, icon='MODIFIER')
            if not rows and not limited:
                layout.label(text=_text(ctx, 'No matching entries', '无匹配项'), translate=False)
            for label, shown, proof in rows:
                icon = 'RESTRICT_VIEW_OFF' if shown else 'RESTRICT_VIEW_ON'
                if not proof:
                    layout.label(text=label, icon=icon, translate=False)
                    continue
                op = layout.operator('axismeld.select_modifier_link', text=label, icon=icon, translate=False)
                op.source, op.anchor, op.link = source, anchor, proof
            if limited:
                layout.label(text=_text(ctx, 'Limit reached · Partial list', '达到上限，仅显示部分内容'),
                             icon='INFO', translate=False)
        if properties:
            layout.separator()
            op = layout.operator('axismeld.link_modifier_properties', icon='PROPERTIES',
                                 text=_text(ctx, 'Modifier Properties', '修改器属性'), translate=False)
            op.source, op.anchor = source, anchor

    context.window_manager.popup_menu(draw, title=title, icon='MODIFIER')
    return {'FINISHED'}


def _select(context, proof):
    layer = context.view_layer
    active = context.active_object
    outgoing = proof.startswith('OUT')
    for index, item in enumerate(_section(context, outgoing)):
        if item is None or index >= _ROW_LIMIT:
            break
        if not proof or proof != item[2]:
            continue
        target = item[3]
        eligible = set(context.selectable_objects)
        if (target not in eligible or active not in eligible or target.mode != 'OBJECT' or
                not target.visible_get(view_layer=layer, viewport=context.space_data)):
            break
        previous = eligible.intersection(context.selected_objects)
        changed = previous ^ {target}
        try:
            for obj in changed:
                obj.select_set(obj == target, view_layer=layer)
            layer.objects.active = target
            if layer.objects.active != target or not target.select_get(view_layer=layer):
                raise RuntimeError('Selection failed')
        except _ERRORS:
            for obj in changed:
                obj.select_set(obj in previous, view_layer=layer)
            layer.objects.active = active
            raise
        return {'FINISHED'}
    return {'CANCELLED'}


def _execute(operator, context, link=None):
    import bpy
    from . import menubar_runtime, property_navigation
    try:
        source = menubar_runtime._from_token(context, operator.source, True)
        if source is not None:
            with menubar_runtime._override(source):
                ctx = bpy.context
                if available(ctx, _LINKS)[0] and _proof(_identity(ctx.active_object)) == operator.anchor:
                    if link is None:
                        return property_navigation.run(ctx, 'MODIFIER')
                    if _select(ctx, link) == {'FINISHED'}:
                        return {'FINISHED'}
    except _ERRORS:
        pass
    operator.report({'WARNING'}, _text(context, 'Link changed or unavailable. Reopen the menu.',
                                        '关联已变化或不可用，请重新打开菜单。'))
    return {'CANCELLED'}


def _operators():
    # The static hotbox catalog also imports ROWS outside Blender.
    try:
        from bpy.props import StringProperty
        from bpy.types import Operator
    except ImportError:
        return ()

    class AXISMELD_OT_select_modifier_link(Operator):
        bl_idname = 'axismeld.select_modifier_link'
        bl_label = 'Select Linked Object'
        bl_options = {'INTERNAL', 'UNDO'}

        source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
        anchor: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
        link: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

        def execute(self, context):
            return _execute(self, context, self.link)

    class AXISMELD_OT_link_modifier_properties(Operator):
        bl_idname = 'axismeld.link_modifier_properties'
        bl_label = 'Modifier Properties'
        bl_options = {'INTERNAL'}

        source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
        anchor: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

        def execute(self, context):
            return _execute(self, context)

    return AXISMELD_OT_select_modifier_link, AXISMELD_OT_link_modifier_properties


classes = _operators()
