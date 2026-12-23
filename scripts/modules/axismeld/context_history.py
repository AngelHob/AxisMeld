# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Browse configured modifier object references from an already resolved RMB target."""
import json

from . import context_view

ROWS = (
    ('inputs.nodes', 'context.modifier_inputs', 'Modifier Inputs…'),
    ('outputs.nodes', 'context.modifier_outputs', 'Modifier Users…'),
    ('dg_traversal.nodes', 'context.modifier_links', 'Direct Modifier Links…'),
)
_BULK = {
    'context.select_modifier_inputs': (False, None),
    'context.enable_modifier_inputs': (False, True),
    'context.disable_modifier_inputs': (False, False),
    'context.select_modifier_outputs': (True, None),
    'context.enable_modifier_outputs': (True, True),
    'context.disable_modifier_outputs': (True, False),
}
TABLES = {'context.modifier_input_table': False, 'context.modifier_output_table': True}
COMMANDS = frozenset(command for _, command, _ in ROWS).union(_BULK, TABLES)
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
                    obj.visible_get(view_layer=context.view_layer, viewport=view) and
                    not context_view.camera_hidden(context, obj)):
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


def _section(context, outgoing, *, include_modifier=False):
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
                row = label, mod.show_viewport, proof, target
                yield (*row, mod) if include_modifier else row
            if not outgoing and not found:
                if not include_modifier:
                    yield mod.name, mod.show_viewport, '', None


def _display(context, outgoing):
    rows = []
    for item in _section(context, outgoing):
        if item is None or len(rows) == _ROW_LIMIT:
            return rows, True
        label, shown, proof, target = item
        if target and (target.hide_select or target.mode != 'OBJECT' or
                       context_view.camera_hidden(context, target) or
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
    if command in TABLES:
        import bpy
        return bpy.ops.object.axismeld_modifier_table('INVOKE_DEFAULT', command=command)
    if command in _BULK:
        import bpy
        return bpy.ops.object.axismeld_modifier_bulk('INVOKE_DEFAULT', command=command)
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
                op = layout.operator('object.axismeld_select_modifier_link', text=label, icon=icon, translate=False)
                op.source, op.anchor, op.link = source, anchor, proof
            if limited:
                layout.label(text=_text(ctx, 'Limit reached · Partial list', '达到上限，仅显示部分内容'),
                             icon='INFO', translate=False)
        if properties:
            layout.separator()
            op = layout.operator('object.axismeld_link_modifier_properties', icon='PROPERTIES',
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
        eligible = context_view.selectable(context)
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


def _bulk_plan(context, command):
    """Compute only on invocation and confirmation, not for every RMB opening."""
    from . import menubar_runtime
    source = menubar_runtime.source_token(context)
    if not source or not available(context, command)[0]:
        return None, ()
    outgoing, desired = _BULK[command]
    active = context.active_object
    layer = context.view_layer
    eligible = context_view.selectable(context)
    if active not in eligible:
        return None, ()
    selection = sorted(_identity(obj) for obj in context.selected_objects)
    evidence, targets, labels, seen = [], [], [], set()
    skipped = 0
    for item in _section(context, outgoing, include_modifier=True):
        if item is None:
            raise OverflowError
        _, shown, proof, endpoint, mod = item
        owner = endpoint if outgoing else active
        evidence.append((proof, shown, mod.show_render))
        obj = endpoint if desired is None else owner
        key = obj.session_uid if desired is None else mod.as_pointer()
        if key in seen:
            continue
        seen.add(key)
        if desired is not None and shown == desired:
            continue
        if (obj not in eligible or obj.mode != 'OBJECT' or obj.hide_select or
                not obj.visible_get(view_layer=layer, viewport=context.space_data)):
            skipped += 1
            continue
        if desired is None:
            labels.append(obj.name_full)
            targets.append(obj)
        else:
            if (owner.library or owner.override_library or not owner.is_editable or
                    owner.animation_data or mod.is_property_readonly('show_viewport')):
                skipped += 1
                continue
            labels.append(f'{owner.name_full}  ·  {mod.name}')
            targets.append(mod)
    snapshot = (source, context.workspace.session_uid, _identity(active), selection,
                evidence, labels, skipped, tuple(item.as_pointer() for item in targets))
    return snapshot, targets


def _bulk_apply(op, context, targets, desired):
    return _apply_changes(op, context, targets, select=desired is None)


def _apply_changes(op, context, targets, *, select):
    """Replace selection, or flip only the modifiers whose requested state differs."""
    layer = context.view_layer
    active = context.active_object
    changes = []
    if select:
        previous = context_view.selectable(context).intersection(context.selected_objects)
        wanted = set(targets)
        changes = [(obj, obj in previous) for obj in previous ^ wanted]
        if not changes and active == targets[0]:
            return {'CANCELLED'}
    else:
        changes = [(mod, mod.show_viewport) for mod in targets]

    def write(item, value):
        if select:
            item.select_set(value, view_layer=layer)
            result = item.select_get(view_layer=layer)
        else:
            item.show_viewport = value
            result = item.show_viewport
        if result != value:
            raise RuntimeError('Change rejected')

    touched = []
    try:
        for item, old in changes:
            touched.append((item, old))
            write(item, not old)
        if select:
            layer.objects.active = targets[0]
            if layer.objects.active != targets[0]:
                raise RuntimeError('Active object rejected')
    except _ERRORS:
        failed = False
        for item, old in reversed(touched):
            try:
                write(item, old)
            except _ERRORS:
                failed = True
        if select:
            try:
                layer.objects.active = active
                failed |= layer.objects.active != active
            except _ERRORS:
                failed = True
        if failed:
            op.report({'ERROR'}, _text(context, 'Incomplete recovery. Use Undo.', '未能完全恢复，请撤销。'))
            return {'FINISHED'}
        raise
    return {'FINISHED'}


def _operators():
    # The static hotbox catalog also imports ROWS outside Blender.
    try:
        from bpy.props import IntProperty, StringProperty
        from bpy.types import Operator
    except ImportError:
        return ()

    class OBJECT_OT_axismeld_select_modifier_link(Operator):
        bl_idname = 'object.axismeld_select_modifier_link'
        bl_label = 'Select Linked Object'
        bl_options = {'INTERNAL', 'UNDO'}

        source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
        anchor: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
        link: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

        def execute(self, context):
            return _execute(self, context, self.link)

    class OBJECT_OT_axismeld_link_modifier_properties(Operator):
        bl_idname = 'object.axismeld_link_modifier_properties'
        bl_label = 'Modifier Properties'
        bl_options = {'INTERNAL'}

        source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
        anchor: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

        def execute(self, context):
            return _execute(self, context)

    class OBJECT_OT_axismeld_modifier_bulk(Operator):
        bl_idname = 'object.axismeld_modifier_bulk'
        bl_label = 'Direct Modifier Links'
        bl_options = {'INTERNAL', 'UNDO'}

        command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
        page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})

        def invoke(self, context, event):
            if self.command not in _BULK:
                return {'CANCELLED'}
            try:
                self._snapshot, targets = _bulk_plan(context, self.command)
            except OverflowError:
                self.report({'WARNING'}, _text(context, 'Link scan limit exceeded', '关联查询超出上限'))
                return {'CANCELLED'}
            except _ERRORS:
                targets = ()
            if not targets:
                self.report({'INFO'}, _text(context, 'No eligible targets to change', '没有可操作的关联目标'))
                return {'CANCELLED'}
            self._command = self.command
            return context.window_manager.invoke_props_dialog(
                self, width=450, title=_text(context, 'Direct Modifier Links', '修改器直接关联'))

        def draw(self, context):
            layout = self.layout
            _, _, anchor, _, _, labels, skipped, _ = self._snapshot
            outgoing, desired = _BULK[self._command]
            heading = (_text(context, 'Modifier Users', '引用方') if outgoing else
                       _text(context, 'Modifier Inputs', '修改器输入'))
            layout.label(text=f'{heading} · {anchor[0][2]}', translate=False)
            if desired is None:
                action = _text(context, 'Replace selectable selection · First active', '替换可选范围内的选择，首项为活动项')
            else:
                action = (_text(context, 'Enable in Viewport', '启用视窗效果') if desired else
                          _text(context, 'Disable in Viewport', '禁用视窗效果'))
                layout.label(text=_text(context, 'Whole modifiers · All views · Render unchanged',
                                        '作用于整个修改器，所有视图共享，渲染开关不变'), translate=False)
            layout.label(text=f'{action} ({len(labels)})', translate=False)
            if skipped:
                layout.label(text=_text(context, 'Skipped', '跳过') + f' · {skipped}', icon='INFO', translate=False)
            pages = (len(labels) + _ROW_LIMIT - 1) // _ROW_LIMIT
            if pages > 1:
                layout.prop(self, 'page', text=_text(context, 'Page', '页码') + f' / {pages}', translate=False)
            start = (min(self.page, pages) - 1) * _ROW_LIMIT
            for name in labels[start:start + _ROW_LIMIT]:
                layout.label(text=name, translate=False)

        def check(self, context):
            pages = (len(self._snapshot[5]) + _ROW_LIMIT - 1) // _ROW_LIMIT
            if self.page > pages:
                self.page = pages
            return True

        def execute(self, context):
            import bpy
            from . import menubar_runtime
            if self.command != getattr(self, '_command', None):
                return {'CANCELLED'}
            try:
                source = menubar_runtime._from_token(context, self._snapshot[0], True)
                if source:
                    with menubar_runtime._override(source):
                        current, targets = _bulk_plan(bpy.context, self.command)
                        if current == self._snapshot and targets:
                            return _bulk_apply(self, bpy.context, targets, _BULK[self.command][1])
            except (_ERRORS + (OverflowError,)):
                pass
            self.report({'WARNING'}, _text(context, 'Links changed or unavailable. Reopen the menu.',
                                          '关联已变化或不可用，请重新打开菜单。'))
            return {'CANCELLED'}

    return OBJECT_OT_axismeld_select_modifier_link, OBJECT_OT_axismeld_link_modifier_properties, OBJECT_OT_axismeld_modifier_bulk


classes = _operators()
