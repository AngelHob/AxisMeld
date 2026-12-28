# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
import bpy
from bpy.types import Operator, KeyConfigPreferences, WindowManager
from bpy.props import StringProperty, BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty

from axismeld import adapter, runtime, hotbox_runtime, hotkey_keyboard, hotkey_assign, marking_editor, marking_files, viewport_actions
from axismeld import hotkey_inspector, hotkey_probe
from axismeld.context_hotbox import COMPONENT_HOTBOX
from axismeld import bezier_hotbox, control_hotbox, control_target
from axismeld.context_conversion_hotbox import CONVERSION_HOTBOX
from axismeld import pick_angle
from axismeld.tool_hotbox import CURRENT_TOOL_HOTBOX
from axismeld.creation_hotbox import CREATE_HOTBOX
from axismeld.context_modeling_hotbox import MODEL_HOTBOX, modeling_root
from axismeld.object_modeling_hotbox import OBJECT_ROOT
from axismeld import (object_modeling_ops, context_attributes, context_clips, context_history, context_instances,
                      context_materials, context_metadata, context_paint, context_uv_links, context_uv_sets)
from axismeld import context_history_table, face_material_assign, interaction_keys
from axismeld.commands import PRESET_NAME, VIEW_MODE_KEYS
from axismeld.modeling_mesh import SMOOTH_KEYS
from axismeld.hotbox_catalog import registered_menu_choices
from axismeld.media_preview import VIEW3D_OT_axismeld_view_media
from axismeld.hotbox_profiles import DEFAULT_APPEARANCE
from axismeld.tool_hotbox import TOOL_ROOTS
from axismeld import empty_tool_select, look_through, modeling_common_ops, modeling_mesh_ops, modeling_shapes_ops
from axismeld import append_polygon, construction_history, quad_draw, quad_reference_ui, tab_stroke
from axismeld import editor_scrub, graph_insert, key_mark, node_editor_ops, pick_walk_control, render_view_keys
from axismeld import lock_camera, panel_camera_create, skin_weight_ops, stereo_camera
from axismeld import edit_preselection, virtual_time
from axismeld.history_hotbox import HISTORY_TRIGGER
from axismeld import crash_ui, mcp_ui, navigation_options, property_navigation, translations


class VIEW3D_OT_axismeld_panel_display(Operator):
    """Use Blender's own maximize/restore pair and never hold area pointers across the swap."""
    bl_idname = 'view3d.axismeld_panel_display'
    bl_label = 'Toggle Panel Display'
    bl_description = 'Maximize the current 3D View or hide its panels. Press the same shortcut to restore'
    bl_options = {'INTERNAL'}

    command: StringProperty(name='Semantic command', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        # 3D View Generic is also installed on the header, shelf and sidebar.
        return (getattr(context.area, 'type', '') == 'VIEW_3D' and
                getattr(context.region, 'type', '') == 'WINDOW' and
                getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME)

    def invoke(self, context, event):
        if event.is_repeat:
            return {'CANCELLED'}
        return self.execute(context)

    def execute(self, context):
        if self.command not in {'view.maximize_panel', 'view.focus_panel'}:
            return {'CANCELLED'}
        toggle = bpy.ops.screen.screen_full_area
        if not toggle.poll():
            return {'CANCELLED'}
        # The native operator rejects a mismatched exit, temporary screens and
        # an already-singleton maximize. Consume the chord even when rejected.
        return toggle('EXEC_DEFAULT', False, use_hide_panels=self.command == 'view.focus_panel')


class UI_OT_axismeld_swap_attribute_channel(Operator):
    bl_idname = 'ui.axismeld_swap_attribute_channel'
    bl_label = 'Swap Attribute Editor and Channel Box'
    bl_description = 'Switch between active object or bone properties and the 3D View Item sidebar'
    bl_options = {'INTERNAL'}

    command: StringProperty(name='Semantic command', default='view.swap_attribute_channel',
                            options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return property_navigation.swap_context(context)

    def execute(self, context):
        if self.command != 'view.swap_attribute_channel':
            return {'CANCELLED'}
        result, notice = property_navigation.switch_panel(context)
        if notice:
            self.report({'INFO'}, translations.iface(notice))
        return result


class OBJECT_OT_axismeld_object_transform_properties(Operator):
    bl_idname = 'object.axismeld_object_transform_properties'
    bl_label = 'Object Transform Properties'
    bl_description = 'Show the active selected object in an existing Properties editor'
    # No REGISTER/UNDO: navigation is UI state, not a scene or Recent command.
    bl_options = set()

    @classmethod
    def poll(cls, context):
        allowed, reason = property_navigation.available(context, 'OBJECT')
        if not allowed:
            cls.poll_message_set(translations.tip(reason))
        return allowed

    def execute(self, context):
        return property_navigation.run(context, 'OBJECT')


class OBJECT_OT_axismeld_modifier_properties(Operator):
    bl_idname = 'object.axismeld_modifier_properties'
    bl_label = 'Modifier Properties'
    bl_description = 'Show native modifiers in an existing Properties editor'
    bl_options = set()

    @classmethod
    def poll(cls, context):
        allowed, reason = property_navigation.available(context, 'MODIFIER')
        if not allowed:
            cls.poll_message_set(translations.tip(reason))
        return allowed

    def execute(self, context):
        return property_navigation.run(context, 'MODIFIER')


class POSE_OT_axismeld_select_all_bones(Operator):
    bl_idname = 'pose.axismeld_select_all_bones'
    bl_label = 'Select All Bones'
    bl_options = {'INTERNAL'}

    command: StringProperty(name='Semantic command', default='selection.select_all', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        # The Pose keymap can be live in Weight Paint, where the native entries must still work.
        return context.mode in {'EDIT_ARMATURE', 'POSE'} and adapter.available(context, 'selection.select_all')[0]

    def execute(self, context):
        if self.command != 'selection.select_all':
            return {'CANCELLED'}
        return adapter.run(context, self.command, invoke=False)


class ANIM_OT_axismeld_playback_fallback(Operator):
    bl_idname = 'anim.axismeld_playback_fallback'
    bl_label = 'Play or Pause in Other 3D Modes'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        from axismeld.keymap import PLAYBACK_MAPS
        from bl_ui.space_axismeld_layout import is_maya_panel
        return (getattr(context.area, 'type', '') == 'VIEW_3D' and
                getattr(context.region, 'type', '') == 'WINDOW' and
                context.mode in PLAYBACK_MAPS and is_maya_panel(context))

    def invoke(self, context, event):
        from axismeld import viewport_time
        from axismeld.keymap import PLAYBACK, playback_key_free
        if (event.value != 'PRESS' or event.is_repeat or context.window.modal_operators or
                not playback_key_free(context, event) or not viewport_time.available(context, PLAYBACK)[0]):
            return {'PASS_THROUGH'}
        return viewport_time.run(context, PLAYBACK)


class POSE_OT_axismeld_bone_command(Operator):
    """Restrict Pose shortcuts to bone commands, timeline navigation and native pies."""
    bl_idname = 'pose.axismeld_bone_command'
    bl_label = 'AxisMeld Bone Command'
    bl_options = {'INTERNAL'}

    command: StringProperty(name='Semantic command', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        from bl_ui.space_axismeld_layout import is_maya_panel
        return adapter.bone_tool_context(context) and is_maya_panel(context)

    def invoke(self, context, event):
        from axismeld.keymap import interaction_key_free
        time_action = self.command in interaction_keys.VIEW_TIME and context.mode == 'POSE'
        if ((not time_action and self.command not in interaction_keys.BONE_COMMANDS) or event.value != 'PRESS' or
                (event.is_repeat and self.command not in interaction_keys.REPEAT) or context.window.modal_operators or
                not adapter.available(context, self.command)[0] or
                not interaction_key_free(context, self.command, event)):
            return {'PASS_THROUGH'}
        return adapter.run(context, self.command, invoke=True)


class WM_OT_axismeld_command(Operator):
    bl_idname = 'wm.axismeld_command'
    bl_label = 'AxisMeld Workflow Command'
    bl_description = 'Run a Maya-style modeling command through the AxisMeld adapter'
    # Native operators own undo; wrapping modal navigation must not add another undo entry.
    bl_options = {'INTERNAL'}

    command: StringProperty(name='Semantic command')
    axismeld_tool_target: BoolProperty(
        options={'HIDDEN', 'SKIP_SAVE'},
        get=lambda props: adapter.is_tool_target(bpy.context, props.command),
    )

    axismeld_tool_menu: BoolProperty(
        options={'HIDDEN', 'SKIP_SAVE'},
        get=lambda props: (
            props.command in {'hotbox.open', MODEL_HOTBOX, CURRENT_TOOL_HOTBOX} and
            adapter.available(bpy.context, props.command)[0]),
    )

    @classmethod
    def poll(cls, context):
        return (not context.preferences.view.use_axismeld_blender_ui and
                adapter.modeling_adapter.menu_context(context))

    def _run(self, context, invoke, keyboard_tool_session=False, select_event=None):
        try:
            result = adapter.run(context, self.command, invoke=invoke,
                                 keyboard_tool_session=keyboard_tool_session, select_event=select_event)
        except (ValueError, RuntimeError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        # Nested native modal operators own their handlers and subsequent mouse events.
        return {'FINISHED'} if 'RUNNING_MODAL' in result else result

    def _native_component(self, context, event):
        right = event.type == 'RIGHTMOUSE'
        background = right and context.mode == 'OBJECT'
        # A plain object RMB can hit a different shape. Defer the snapshot until
        # the native press has resolved its target, with no change to selection.
        properties = {}
        if not background:
            control = control_hotbox.rmb_domain(context) if right else None
            if context.mode in control_hotbox.MODES.values() and not control:
                return {'PASS_THROUGH'}
            properties['menu_json'] = hotbox_runtime.snapshot(
                context, include_workflows=False, component_actions=True, control_shape=control)
        result = bpy.ops.view3d.axismeld_hotbox(
            'INVOKE_DEFAULT', tool_menu='context.components', **properties)
        return {'FINISHED'} if 'RUNNING_MODAL' in result else result

    def execute(self, context):
        return self._run(context, False)

    def invoke(self, context, event):
        proxy_grave = self.command in interaction_keys.PROXY_KEYS and event.type == 'ACCENT_GRAVE'
        if proxy_grave and (not (event.ctrl or event.shift) or event.alt or event.oskey or event.hyper):
            return {'PASS_THROUGH'}
        if self.command in interaction_keys.KEYS or proxy_grave:
            from axismeld.keymap import interaction_key_free
            from bl_ui.space_axismeld_layout import is_maya_panel
            if (self.command == interaction_keys.CYCLE_BACKGROUND and event.type == 'B' and
                    event.alt and not (event.ctrl or event.shift or event.oskey or event.hyper) and
                    getattr(context.region_data, 'use_clip_planes', False)):
                # Alt+B must still clear a native clipping region in this view.
                return {'PASS_THROUGH'}
            if (event.value != 'PRESS' or (event.is_repeat and self.command not in interaction_keys.REPEAT) or
                    not is_maya_panel(context) or
                    context.window.modal_operators or not interaction_key_free(context, self.command, event)):
                return {'PASS_THROUGH'}
            if self.command in interaction_keys.PERSONAL:
                if (event.hyper or context.mode not in {'OBJECT', 'EDIT_MESH'} or
                        getattr(context.region, 'type', '') != 'WINDOW'):
                    return {'PASS_THROUGH'}
                result = bpy.ops.view3d.axismeld_hotbox(
                    'INVOKE_DEFAULT', use_trigger_event=True, tool_menu=interaction_keys.PERSONAL[self.command])
                return {'FINISHED'} if 'RUNNING_MODAL' in result else result
            if self.command == interaction_keys.displacement_preview.KEY:
                # Resolve users, modifiers and animated paths only once on the actual press.
                return interaction_keys.displacement_preview.run(context, self.command)
            if self.command in interaction_keys.KEY_STEPS:
                # This action resolves a potentially large key selection only once, at execution.
                return interaction_keys.step_selected_key.run(context, self.command)
            if self.command == interaction_keys.repeat_pointer.KEY:
                try:
                    return interaction_keys.repeat_pointer.invoke(context, event)
                except (ValueError, RuntimeError) as error:
                    self.report({'INFO'}, str(error))
                    return {'CANCELLED'}
            allowed, hint = adapter.available(context, self.command)
            if not allowed:
                if self.command in interaction_keys.WALK or self.command in interaction_keys.viewport_time.ACTIONS:
                    # At a hierarchy boundary, do not let native arrow or pie shortcuts run instead.
                    return {'CANCELLED'}
                if self.command == interaction_keys.ISOLATE_SELECTED:
                    # Never replay an invalid selection or stale isolation into a different command.
                    if hint:
                        self.report({'INFO'}, translations.tip(hint))
                    return {'CANCELLED'}
                return {'PASS_THROUGH'}
        # Keep native Curve and Lattice actions available when the Maya tool cannot run.
        if self.command in TOOL_ROOTS and context.mode in adapter.CONTROL_MODES:
            if (event.value != 'PRESS' or
                    event.type in {'LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE', 'BUTTON4MOUSE', 'BUTTON5MOUSE'} or
                    not adapter.available(context, self.command)[0]):
                return {'PASS_THROUGH'}
        if (event.type == SMOOTH_KEYS.get(self.command) and
                not (event.ctrl or event.shift or event.alt or event.oskey or event.hyper)):
            from axismeld.keymap import smooth_key_free
            from bl_ui.space_axismeld_layout import is_maya_panel
            if (event.value != 'PRESS' or event.is_repeat or not is_maya_panel(context)
                    or context.window.modal_operators or not adapter.available(context, self.command)[0]
                    or not smooth_key_free(context.window_manager.keyconfigs, context.mode, self.command)):
                return {'PASS_THROUGH'}
        if self.command in VIEW_MODE_KEYS and not adapter.available(context, self.command)[0]:
            return {'PASS_THROUGH'}
        if self.command in {CONVERSION_HOTBOX, CURRENT_TOOL_HOTBOX} and (
                event.value != 'PRESS' or event.is_repeat or event.alt or event.oskey or
                not adapter.available(context, self.command)[0]):
            return {'PASS_THROUGH'}
        if self.command == MODEL_HOTBOX and context.mode in {'EDIT_CURVE', 'EDIT_SURFACE'}:
            if (event.type != 'RIGHTMOUSE' or event.value != 'PRESS' or event.is_repeat or
                    not event.shift or event.alt or event.ctrl or event.oskey or event.hyper):
                return {'PASS_THROUGH'}
            root = bezier_hotbox.selection_root(context)
            if not root:
                return {'PASS_THROUGH'}
            result = bpy.ops.view3d.axismeld_hotbox(
                'INVOKE_DEFAULT', menu_json=hotbox_runtime.snapshot(
                    context, include_workflows=False, direct_root=root), tool_menu=root)
            return {'FINISHED'} if 'RUNNING_MODAL' in result else result
        if (self.command == MODEL_HOTBOX and context.mode in {'EDIT_MESH', 'OBJECT'} and
                event.type in {'LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE'}):
            if event.value != 'PRESS' or event.is_repeat or event.alt or event.oskey:
                return {'PASS_THROUGH'}
            root = OBJECT_ROOT if context.mode == 'OBJECT' else modeling_root(context, allow_empty=True)
            if not root or not bpy.ops.view3d.axismeld_hotbox.poll():
                return {'PASS_THROUGH'}
            # Let the native picker decide which snapshot is actually needed.
            result = bpy.ops.view3d.axismeld_hotbox('INVOKE_DEFAULT', tool_menu=root)
            return {'FINISHED'} if 'RUNNING_MODAL' in result else result
        if self.command in {CREATE_HOTBOX, MODEL_HOTBOX} and (
                event.value != 'PRESS' or event.is_repeat or event.alt or event.oskey or
                not adapter.available(context, self.command)[0]):
            return {'PASS_THROUGH'}
        if self.command == COMPONENT_HOTBOX and (
                event.value != 'PRESS' or event.is_repeat or
                event.alt or event.ctrl or event.shift or event.oskey or
                (event.type not in {'LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE'} and
                 not adapter.available(context, self.command)[0])):
            return {'PASS_THROUGH'}
        if self.command == COMPONENT_HOTBOX and event.type in {'LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE'}:
            # Native PRESS performs a read-only GPU pick before deciding whether to pass through.
            return self._native_component(context, event)
        keyboard = event.value == 'PRESS' and event.type not in {
            'LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE', 'BUTTON4MOUSE', 'BUTTON5MOUSE',
            'ACTIONZONE_AREA', 'ACTIONZONE_REGION', 'NONE'}
        if (self.command in TOOL_ROOTS or self.command == HISTORY_TRIGGER) and event.is_repeat:
            return {'CANCELLED'}
        if keyboard and self.command == 'display.wire_overlay' and viewport_actions.shading_block(context, self.command):
            return {'PASS_THROUGH'}
        if (self.command == 'tool.select' and keyboard and event.type == 'Q' and
                not (event.ctrl or event.shift or event.alt or event.oskey or event.hyper) and
                context.mode in {'OBJECT', 'EDIT_MESH'} and context.window_manager.keyconfigs.active.name == PRESET_NAME):
            from bl_ui.space_axismeld_layout import is_maya_panel
            if is_maya_panel(context):
                return self._run(context, True, keyboard_tool_session=True, select_event=event)
        return self._run(context, True, keyboard_tool_session=keyboard)


class WM_OT_axismeld_reload_profile(Operator):
    bl_idname = 'wm.axismeld_reload_profile'
    bl_label = 'Reload AxisMeld Profiles'
    bl_description = 'Reload studio.json and user.json; native keymap edits remain managed by Blender'

    @classmethod
    def poll(cls, context):
        return context.window_manager.keyconfigs.active.name == PRESET_NAME

    def execute(self, context):
        runtime.load()
        context.window_manager.keyconfigs.update()
        messages = runtime.current_diagnostics(context)
        self.report({'WARNING'} if messages else {'INFO'},
                    '; '.join(messages) or 'AxisMeld profiles loaded')
        return {'FINISHED'}


def _title_history(title):
    if title in {'pane.view', 'pane.shading', 'pane.lighting', 'pane.show'}:
        from axismeld import hotbox_panel_repeat
        return hotbox_panel_repeat
    if title.startswith(('common.', 'modeling.')):
        from axismeld import hotbox_repeat
        return hotbox_repeat
    return None


_HISTORY_ERRORS = (AttributeError, ImportError, KeyError, RuntimeError, ReferenceError, TypeError, ValueError)


class WM_OT_axismeld_hotbox_history(Operator):
    """Resolve an existing menu record without invoking its action"""
    bl_idname = 'wm.axismeld_hotbox_history'
    bl_label = 'Resolve Hotbox Menu History'
    bl_options = {'INTERNAL'}

    title: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    clear: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        wm = context.window_manager
        wm.axismeld_hotbox_repeat_row = ''
        wm.axismeld_hotbox_repeat_command = ''
        try:
            provider = _title_history(self.title)
            if not provider:
                return {'CANCELLED'}
            if self.clear:
                provider.clear(context, self.title)
            else:
                result = provider.lookup(context, self.title)
                if not result:
                    return {'CANCELLED'}
                wm.axismeld_hotbox_repeat_row, wm.axismeld_hotbox_repeat_command = result
            return {'FINISHED'}
        except _HISTORY_ERRORS:
            return {'CANCELLED'}


class WM_OT_axismeld_hotbox_dispatch(Operator):
    bl_idname = 'wm.axismeld_hotbox_dispatch'
    bl_label = 'AxisMeld Hotbox Command'
    bl_options = {'INTERNAL'}
    command: StringProperty(name='Semantic command')
    title: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    title_row: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    file_release_token: IntProperty(default=0, min=0, options={'HIDDEN', 'SKIP_SAVE'})
    polygon_row: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    control_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_tool_target: BoolProperty(
        options={'HIDDEN', 'SKIP_SAVE'},
        get=lambda props: (hotbox_runtime.hotbox_workflow.is_tool_target(bpy.context, props.command)
                           if props.command.startswith('flow.') else
                           adapter.is_tool_target(bpy.context, props.command, menu=True)),
    )

    def execute(self, context):
        ticket = None
        provider = None
        if self.title and self.title_row and not self.polygon_row and not self.control_uid:
            try:
                provider = _title_history(self.title)
                if provider:
                    ticket = provider.capture(context, self.title, self.title_row, self.command)
            except _HISTORY_ERRORS:
                pass
        result = hotbox_runtime.dispatch(context, self.command,
                                        file_release_token=self.file_release_token, polygon_row=self.polygon_row,
                                        control_uid=self.control_uid)
        if ticket is not None and result == {'FINISHED'}:
            try:
                provider.commit(context, ticket)
            except _HISTORY_ERRORS:
                # A command may have replaced its own source area or file.
                pass
        # Only the child owns a modal handler. A running child is not successful history yet.
        return {'FINISHED'} if 'RUNNING_MODAL' in result else result


class WM_OT_axismeld_hotbox_setting(Operator):
    bl_idname = 'wm.axismeld_hotbox_setting'
    bl_label = 'AxisMeld Hotbox Setting'
    bl_options = {'INTERNAL'}
    setting: StringProperty(name='Setting')
    value: StringProperty(name='Option')

    def execute(self, context):
        try:
            hotbox_runtime.apply_setting(context, self.setting, self.value)
        except ValueError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        # Maya Only explicitly chooses the menu set, even when its row is already
        # the only visible one. Preferences and ordinary row toggles stay independent.
        domain = self.setting.removeprefix('row.')
        if (self.value == 'only' and domain in hotbox_runtime.MENU_SET_ROWS and
                getattr(context.window_manager, 'axismeld_viewport_menus', 'BLENDER') != 'BLENDER' and
                bpy.ops.wm.axismeld_menu_set.poll()):
            rows = hotbox_runtime.current_settings()['rows']
            if [key for key in rows if key in hotbox_runtime.MENU_SET_ROWS] == [domain]:
                try:
                    result = bpy.ops.wm.axismeld_menu_set(
                        'EXEC_DEFAULT', False, command='view.menu_set_' + domain)
                except RuntimeError:
                    result = {'CANCELLED'}
                if 'FINISHED' not in result:
                    self.report({'WARNING'}, 'Hotbox rows updated. Use the status line to switch menu sets.')
        return {'FINISHED'}


class WM_OT_axismeld_hotbox_refresh(Operator):
    bl_idname = 'wm.axismeld_hotbox_refresh'
    bl_label = 'Refresh AxisMeld Hotbox'
    bl_options = {'INTERNAL'}
    include_workflows: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})
    component_rmb: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    control_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    personal_menu: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    requested_page: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    modeling_menu: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        wm = context.window_manager
        # A chord can end with Q release too. Opening its popup breaks the tap sequence.
        from axismeld.toolbox_tools import end_select_sequence
        end_select_sequence()
        wm.axismeld_hotbox_snapshot = ''
        try:
            if self.requested_page:
                if self.component_rmb or self.control_uid or self.modeling_menu or self.personal_menu:
                    return {'CANCELLED'}
                if self.include_workflows:
                    wm.axismeld_hotbox_snapshot = hotbox_runtime.snapshot(context, space_page=self.requested_page)
                else:
                    if self.requested_page not in {'tools.select', 'tools.move', 'tools.rotate', 'tools.scale',
                                                    'tools.component_mask', 'tools.polygon_mask', 'context.history'}:
                        return {'CANCELLED'}
                    wm.axismeld_hotbox_snapshot = hotbox_runtime.snapshot(
                        context, include_workflows=False, direct_root=self.requested_page)
            elif self.modeling_menu:
                if (self.include_workflows or self.component_rmb or self.control_uid or self.personal_menu or
                        self.modeling_menu != (OBJECT_ROOT if context.mode == 'OBJECT' else
                                               modeling_root(context, allow_empty=True))):
                    return {'CANCELLED'}
                wm.axismeld_hotbox_snapshot = hotbox_runtime.snapshot(
                    context, include_workflows=False, direct_root=self.modeling_menu)
            elif self.personal_menu:
                from bl_ui.space_axismeld_layout import is_maya_panel
                if (self.include_workflows or self.component_rmb or self.control_uid or
                        self.personal_menu not in interaction_keys.PERSONAL.values() or
                        context.mode not in {'OBJECT', 'EDIT_MESH'} or not is_maya_panel(context)):
                    return {'CANCELLED'}
                wm.axismeld_hotbox_snapshot = hotbox_runtime.snapshot(
                    context, include_workflows=False, personal_menu=self.personal_menu)
            elif self.component_rmb:
                if self.include_workflows or context.mode != 'OBJECT':
                    return {'CANCELLED'}
                target = None
                if self.control_uid:
                    target = control_target.resolve(context, self.control_uid)
                    if target is None:
                        return {'CANCELLED'}
                shape = control_hotbox.shape_for(target) if target else control_hotbox.rmb_domain(context)
                wm.axismeld_hotbox_snapshot = hotbox_runtime.snapshot(
                    context, include_empty_rmb=True, include_workflows=False,
                    component_actions=True, control_shape=shape, control_target=target)
            elif self.control_uid:
                return {'CANCELLED'}
            else:
                wm.axismeld_hotbox_snapshot = hotbox_runtime.snapshot(context, include_workflows=self.include_workflows)
        except Exception as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


class WM_OT_axismeld_hotbox_reset_appearance(Operator):
    bl_idname = 'wm.axismeld_hotbox_reset_appearance'
    bl_label = 'Restore Appearance Defaults'
    bl_description = 'Restore public hotbox colors and 75% opacity; keep keymaps, layout and mouse mappings'

    def execute(self, context):
        try:
            hotbox_runtime.reset_appearance(context)
        except ValueError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


def _appearance_update(field):
    def update(self, context):
        if hotbox_runtime.preferences_are_syncing():
            return
        value = getattr(self, f'hotbox_{field}')
        if isinstance(DEFAULT_APPEARANCE[field], list):
            value = [round(channel*255) for channel in value]
        try:
            hotbox_runtime.apply_appearance(context, field, value)
        except ValueError as error:
            print('AxisMeld:', error)
            hotbox_runtime.reload_settings(context)
    return update


def _appearance_color(field, name):
    return FloatVectorProperty(
        name=name, size=3, subtype='COLOR_GAMMA', min=0, max=1,
        default=tuple(channel/255 for channel in DEFAULT_APPEARANCE[field]),
        options={'SKIP_SAVE'}, update=_appearance_update(field))


def _update_profile(self, context):
    runtime.load()


def _hotbox_update(setting, attribute=None):
    def update(self, context):
        if hotbox_runtime.preferences_are_syncing():
            return
        value = 'toggle' if attribute is None else getattr(self, attribute)
        try:
            hotbox_runtime.apply_setting(context, setting, value)
        except ValueError as error:
            print('AxisMeld:', error)
            hotbox_runtime.reload_settings(context)
    return update


class AXISMELD_Preferences(KeyConfigPreferences):
    bl_idname = PRESET_NAME

    hotkey_keyboard: BoolProperty(name='Visual Keyboard', default=False, options={'SKIP_SAVE'})
    hotkey_modified: BoolProperty(
        name='Edited Only', default=False, options={'SKIP_SAVE'},
        description='Show added or modified bindings, including disabled edits. Export scope stays unchanged')
    hotkey_scope: EnumProperty(
        name='Keyboard Scope', default='VIEW', options={'SKIP_SAVE'},
        items=(('VIEW', '3D View', 'Common 3D View and shared maps, excluding modal maps'),
               ('AXIS', 'AxisMeld', 'Only AxisMeld operators in all keymaps'),
               ('ALL', 'All', 'All keymaps, including modal maps')))
    hotkey_ctrl: BoolProperty(options={'SKIP_SAVE'})
    hotkey_shift: BoolProperty(options={'SKIP_SAVE'})
    hotkey_alt: BoolProperty(options={'SKIP_SAVE'})
    hotkey_extra: BoolProperty(name='Numpad', options={'SKIP_SAVE'})

    use_file_overrides: BoolProperty(
        name='Use Studio and User Profile Files', default=True, update=_update_profile,
        description='Disable to use the public Maya baseline; Blender native keymap edits remain separate')

    hotbox_tap_quad: BoolProperty(
        name='Tap Hotbox Key to Toggle Single / Quad View', default=True,
        description='Turn off to dismiss a quick tap without switching views. Playback shortcuts stay unchanged')

    hotbox_tap_seconds: FloatProperty(
        name='Hotbox Tap Threshold', default=0.4, min=0.1, max=1.0,
        description='Maximum tap duration for switching views')

    hotbox_style: EnumProperty(
        name='Hotbox Style', items=(('rows', 'Zones and Menu Rows', ''),
                                    ('zones', 'Zones Only', ''),
                                    ('center', 'Center Zone Only', '')),
        default='rows', options={'SKIP_SAVE'}, update=_hotbox_update('style', 'hotbox_style'))
    hotbox_transparency: EnumProperty(
        name='Primary Hotbox Opacity', items=tuple((str(value), f'{100-value}%', '')
                                                for value in (100, 75, 50, 25, 0)),
        default='25', options={'SKIP_SAVE'},
        description='Legacy profile setting retained for compatibility. Hotbox buttons are always opaque',
        update=_hotbox_update('transparency', 'hotbox_transparency'))
    hotbox_theme_background: BoolProperty(
        name='Use Theme Background', default=True, options={'SKIP_SAVE'},
        update=_appearance_update('theme_background'))
    hotbox_background: _appearance_color('background', 'Background Color')
    hotbox_brightness: IntProperty(
        name='Background Brightness', default=-13, min=-128, max=128, options={'SKIP_SAVE'},
        description='RGB offset for idle primary backgrounds; zero keeps the chosen color unchanged',
        update=_appearance_update('brightness'))
    hotbox_text: _appearance_color('text', 'Normal Text')
    hotbox_placeholder: _appearance_color('placeholder', 'Placeholder Text')
    hotbox_theme_hover_text: BoolProperty(
        name='Use Theme Hover Text', default=True, options={'SKIP_SAVE'},
        update=_appearance_update('theme_hover_text'))
    hotbox_hover_text: _appearance_color('hover_text', 'Hover Text')
    hotbox_row_common: BoolProperty(
        name='Show Common Menus', default=True, options={'SKIP_SAVE'},
        update=_hotbox_update('row.common'))
    hotbox_row_pane: BoolProperty(
        name='Show Pane Specific Menus', default=True, options={'SKIP_SAVE'},
        update=_hotbox_update('row.pane'))
    hotbox_row_modeling: BoolProperty(
        name='Show Modeling', default=True, options={'SKIP_SAVE'},
        update=_hotbox_update('row.modeling'))
    hotbox_row_rigging: BoolProperty(
        name='Show Rigging', default=False, options={'SKIP_SAVE'},
        update=_hotbox_update('row.rigging'))
    hotbox_row_animation: BoolProperty(
        name='Show Animation', default=False, options={'SKIP_SAVE'},
        update=_hotbox_update('row.animation'))
    hotbox_row_fx: BoolProperty(
        name='Show FX', default=False, options={'SKIP_SAVE'},
        update=_hotbox_update('row.fx'))
    hotbox_row_rendering: BoolProperty(
        name='Show Rendering', default=False, options={'SKIP_SAVE'},
        update=_hotbox_update('row.rendering'))
    _center_items = tuple((value, label, '') for value, label in registered_menu_choices())
    hotbox_row_custom: BoolProperty(
        name='Show Custom Menu Set Menus', default=False, options={'SKIP_SAVE'},
        description='Show Quick Favorites when the current mode has available entries',
        update=_hotbox_update('row.custom'))
    hotbox_center_rmb_popups: BoolProperty(
        name='Center Zone RMB Popups', default=False, options={'SKIP_SAVE'},
        description='Move enabled menu sets to the center right mouse button without replacing its binding',
        update=_hotbox_update('center_rmb_popups'))
    hotbox_center_leftmouse: EnumProperty(
        name='Left Mouse Button', items=_center_items, default='views',
        options={'SKIP_SAVE'}, update=_hotbox_update('center.LEFTMOUSE',
                                                     'hotbox_center_leftmouse'))
    hotbox_center_middlemouse: EnumProperty(
        name='Middle Mouse Button', items=_center_items, default='views',
        options={'SKIP_SAVE'}, update=_hotbox_update('center.MIDDLEMOUSE',
                                                     'hotbox_center_middlemouse'))
    hotbox_center_rightmouse: EnumProperty(
        name='Right Mouse Button', items=_center_items, default='views',
        options={'SKIP_SAVE'}, update=_hotbox_update('center.RIGHTMOUSE',
                                                     'hotbox_center_rightmouse'))

    def draw(self, layout):
        layout.label(text='Maya 2026 - Modeling baseline (adapted)')
        layout.label(text='Click a transform axis, then middle-drag in empty viewport space')
        layout.prop(self, 'hotbox_tap_quad')
        layout.prop(self, 'hotbox_tap_seconds')
        layout.prop(self, 'use_file_overrides')
        layout.operator('wm.axismeld_reload_profile')
        layout.label(text=str(runtime.profile_directory() or 'No configuration directory'))
        layout.label(text=hotbox_runtime.settings_storage_note(bpy.context))
        layout.prop(self, 'hotbox_style')
        appearance = layout.box()
        appearance.label(text='Hotbox Appearance', icon='COLOR')
        appearance.use_property_split = True
        appearance.use_property_decorate = False
        appearance.prop(self, 'hotbox_theme_background')
        color = appearance.column()
        color.enabled = not self.hotbox_theme_background
        color.prop(self, 'hotbox_background')
        appearance.prop(self, 'hotbox_brightness', slider=True)
        appearance.prop(self, 'hotbox_text')
        appearance.prop(self, 'hotbox_placeholder')
        appearance.prop(self, 'hotbox_theme_hover_text')
        color = appearance.column()
        color.enabled = not self.hotbox_theme_hover_text
        color.prop(self, 'hotbox_hover_text')
        appearance.operator('wm.axismeld_hotbox_reset_appearance', icon='LOOP_BACK')
        appearance.label(text='Next hotbox open applies changes; secondary menus use the opaque Blender theme')
        row = layout.row(align=True)
        row.prop(self, 'hotbox_row_common')
        row.prop(self, 'hotbox_row_pane')
        rows = layout.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
        for domain in hotbox_runtime.MENU_SET_ROWS:
            rows.prop(self, 'hotbox_row_' + domain)
        rows.prop(self, 'hotbox_row_custom')
        layout.prop(self, 'hotbox_center_leftmouse')
        layout.prop(self, 'hotbox_center_middlemouse')
        layout.prop(self, 'hotbox_center_rightmouse')
        layout.prop(self, 'hotbox_center_rmb_popups')
        buttons = layout.row(align=True)
        buttons.operator_context = 'INVOKE_DEFAULT'
        buttons.operator('wm.axismeld_marking_editor', icon='PREFERENCES')
        buttons.menu('AXISMELD_MT_marking_files', text='', icon='FILE_FOLDER')
        layout.label(text='Modeling menus use Blender operations; unavailable Maya features link to plans')
        targets = {}
        for index, message in enumerate(runtime.current_diagnostics(bpy.context, targets=targets)):
            row = layout.row(align=True)
            if index in targets:
                row.operator('wm.axismeld_hotkey_related', text='', icon='VIEWZOOM').conflict = targets[index]
            row.label(text=message, icon='ERROR')


classes = (*append_polygon.classes, *quad_draw.classes, *quad_reference_ui.classes,
           *construction_history.classes, *tab_stroke.classes, *editor_scrub.classes, *graph_insert.classes, *key_mark.classes, *node_editor_ops.classes,
           *pick_walk_control.classes, *render_view_keys.classes,
           *interaction_keys.displacement_preview.classes,
           *interaction_keys.step_selected_key.classes, *control_target.classes, *pick_angle.classes, VIEW3D_OT_axismeld_view_media, VIEW3D_OT_axismeld_panel_display, UI_OT_axismeld_swap_attribute_channel,
           OBJECT_OT_axismeld_object_transform_properties, OBJECT_OT_axismeld_modifier_properties,
           POSE_OT_axismeld_select_all_bones, POSE_OT_axismeld_bone_command, ANIM_OT_axismeld_playback_fallback, WM_OT_axismeld_command,
           WM_OT_axismeld_reload_profile, WM_OT_axismeld_hotbox_dispatch, WM_OT_axismeld_hotbox_history,
           WM_OT_axismeld_hotbox_setting, WM_OT_axismeld_hotbox_refresh, WM_OT_axismeld_hotbox_reset_appearance,
           *hotkey_keyboard.classes, *hotkey_assign.classes, *hotkey_inspector.classes,
           *marking_files.classes, *marking_editor.classes, *modeling_common_ops.classes, *modeling_mesh_ops.classes, *modeling_shapes_ops.classes,
           *context_attributes.classes, *context_clips.classes, *context_history.classes, *context_history_table.classes,
           *context_instances.classes, *context_materials.classes, *face_material_assign.classes,
           *context_metadata.classes, *context_paint.classes,
           *context_uv_links.classes, *context_uv_sets.classes,
           *look_through.classes, *navigation_options.classes, *panel_camera_create.classes,
           *stereo_camera.classes, *lock_camera.classes, *virtual_time.classes,
           *object_modeling_ops.classes, *skin_weight_ops.classes, *edit_preselection.classes, *crash_ui.classes,
           *mcp_ui.classes)


def register():
    from bpy.utils import register_class
    from axismeld import translations
    # Macro lacks the Operator metaclass used by bl_operators' generic unregister loop.
    for cls in empty_tool_select.classes:
        register_class(cls)
    translations.register()
    crash_ui.register()
    mcp_ui.register()
    quad_draw.register()
    construction_history.register_runtime()
    append_polygon.register()
    bpy.app.handlers.load_pre.append(bpy.app.handlers.persistent(hotkey_probe.reset))
    bpy.app.handlers.load_pre.append(bpy.app.handlers.persistent(key_mark.key_mark_edit.reset))
    bpy.app.handlers.load_pre.append(bpy.app.handlers.persistent(property_navigation.clear_navigation))
    bpy.app.handlers.load_pre.append(bpy.app.handlers.persistent(context_materials.clear_favorites))
    bpy.app.handlers.load_pre.append(bpy.app.handlers.persistent(modeling_common_ops.face_corners.clear_session))
    clear_parameters = bpy.app.handlers.persistent(modeling_common_ops.parameter_pick.clear_session)
    for handlers in (bpy.app.handlers.load_pre, bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre):
        handlers.append(clear_parameters)
    register_class(AXISMELD_Preferences)
    WindowManager.axismeld_hotbox_repeat_row = StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    WindowManager.axismeld_hotbox_repeat_command = StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    WindowManager.axismeld_hotbox_snapshot = StringProperty(
        name='AxisMeld Hotbox Snapshot', options={'HIDDEN', 'SKIP_SAVE'})


def unregister():
    from bpy.utils import unregister_class
    from axismeld import translations
    append_polygon.unregister()
    construction_history.unregister_runtime()
    quad_draw.unregister()
    mcp_ui.unregister()
    crash_ui.unregister()
    unregister_class(AXISMELD_Preferences)
    del WindowManager.axismeld_hotbox_repeat_row
    del WindowManager.axismeld_hotbox_repeat_command
    del WindowManager.axismeld_hotbox_snapshot
    bpy.app.handlers.load_pre.remove(hotkey_probe.reset)
    hotkey_probe.reset()
    bpy.app.handlers.load_pre.remove(key_mark.key_mark_edit.reset)
    key_mark.key_mark_edit.reset()
    bpy.app.handlers.load_pre.remove(property_navigation.clear_navigation)
    bpy.app.handlers.load_pre.remove(context_materials.clear_favorites)
    context_materials.clear_favorites()
    bpy.app.handlers.load_pre.remove(modeling_common_ops.face_corners.clear_session)
    modeling_common_ops.face_corners.clear_session()
    for handlers in (bpy.app.handlers.load_pre, bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre):
        handlers.remove(modeling_common_ops.parameter_pick.clear_session)
    modeling_common_ops.parameter_pick.clear_session()
    property_navigation.clear_navigation()
    translations.unregister()
    for cls in reversed(empty_tool_select.classes):
        if "bl_rna" in cls.__dict__:
            unregister_class(cls)
