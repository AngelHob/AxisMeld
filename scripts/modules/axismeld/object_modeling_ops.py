# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One undo boundary for Object selection, Edit entry and persistent tool activation."""
import bpy
from bpy.props import StringProperty, IntProperty, FloatProperty, BoolProperty, EnumProperty
from bpy.types import Operator
from . import shelf_mesh_entry
from .modeling_tool_entries import QUAD_HINT, quad_target
from .object_modeling_hotbox import (EDGE_DISPLAY, OBJECT_TOOLS, OBJECT_ACTIONS,
                                     OBJECT_ACTION_COMMANDS, OBJECT_SHADING, OBJECT_SURFACE_ACTIONS,
                                     object_modeling_targets)


def _tool(context, mode):
    tool = context.workspace.tools.from_space_view3d_mode(mode, create=False)
    return tool.idname if tool else ''


def _set_tool(context, identifier):
    result = bpy.ops.wm.tool_set_by_id('EXEC_DEFAULT', False, name=identifier)
    if result != {'FINISHED'} or _tool(context, context.mode) != identifier:
        raise RuntimeError('Persistent tool activation did not complete')


def _restore_tool(context, identifier):
    # RNA exposes no removal for an absent mode slot; native mode entry initializes its default.
    identifier = identifier or 'builtin.select_box'
    if _tool(context, context.mode) != identifier:
        _set_tool(context, identifier)


_WELD = 'tool.mesh_target_weld'
_ENTRY = {'tool.mesh_knife': OBJECT_TOOLS['tool.object_mesh_knife'],
          'tool.mesh_connect': 'builtin.axismeld_connect',
          'tool.mesh_crease': 'builtin.axismeld_crease',
          _WELD: 'builtin.axismeld_target_weld'}
_COMPONENT_TOOLS = {'tool.mesh_connect', 'tool.mesh_crease'}
_DOMAINS = ('VERT', 'EDGE', 'FACE')


def entry_available(context, command, *, preview=False, target_uid=''):
    from .commands import PRESET_NAME
    if (command not in _ENTRY or not context.scene or not context.scene.is_editable or
            context.preferences.view.use_axismeld_blender_ui or
            getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME or
            context.space_data.local_view is not None):
        return False
    if target_uid:
        targets = object_modeling_targets(context, target_uid)
        if len(targets) != 1:
            return False
        obj = targets[0]
    else:
        obj = context.active_object
    if not (obj and obj.type == 'MESH' and obj.data
            and obj.is_editable and obj.data.is_editable and not obj.library and not obj.data.library
            and not obj.override_library and not obj.data.override_library
            and not obj.hide_select and obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return False
    if context.mode == 'OBJECT':
        if (obj.mode != 'OBJECT' or obj.data.is_editmode or
                (not target_uid and tuple(context.selected_objects) != (obj,)) or
                (not preview and object_modeling_targets(context, target_uid) != (obj,))):
            return False
    elif (context.mode != 'EDIT_MESH' or command != _WELD or obj != context.edit_object or
          tuple(context.objects_in_mode) != (obj,)):
        return False
    if not preview:
        from bl_ui.space_toolsystem_toolbar import VIEW3D_PT_tools_active as tools
        registered = tools._tools_flatten(tools.tools_from_context(context, mode='EDIT_MESH'))
        if not any(item is not None and item.idname == _ENTRY[command] for item in registered):
            return False
    if command in _COMPONENT_TOOLS:
        mesh = obj.data
        return bool(context.workspace.get('axismeld_maya_layout') == 1 and mesh.users == 1 and
                    not mesh.shape_keys and not mesh.use_mirror_x and not mesh.use_mirror_y and
                    not mesh.use_mirror_z and getattr(context.space_data, 'axismeld_isolate_session', 0) == 0)
    if command == _WELD:
        shading = context.space_data.shading
        xray = shading.show_xray_wireframe if shading.type == 'WIREFRAME' else shading.show_xray
        return (not xray and obj.data.users == 1 and not obj.data.shape_keys
                and sum(context.tool_settings.mesh_select_mode) == 1)
    return True


def _component_flags(elements):
    """Snapshot two bytes per element, without retaining RNA references through a mode change."""
    result = []
    for name in ('select', 'hide'):
        if len(elements) and hasattr(elements, 'foreach_get'):
            flags = bytearray(len(elements))
            elements.foreach_get(name, memoryview(flags).cast('?'))
        else:
            flags = bytearray(getattr(e, name) for e in elements)
        result.append(flags)
    return result


def _selection(mesh):
    import bmesh
    bm = bmesh.from_edit_mesh(mesh)
    flags = []
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.index_update()
        flags.append(bytes(item.select for item in seq))
    history = tuple((0 if isinstance(item, bmesh.types.BMVert) else
                     1 if isinstance(item, bmesh.types.BMEdge) else 2, item.index)
                    for item in bm.select_history)
    return flags, history, bm.faces.active.index if bm.faces.active else -1


def _restore_selection(mesh, state):
    import bmesh
    bm = bmesh.from_edit_mesh(mesh)
    flags, history, active = state
    seqs = (bm.verts, bm.edges, bm.faces)
    if any(len(seq) != len(saved) for seq, saved in zip(seqs, flags)):
        raise RuntimeError('Unexpected topology change during tool activation')
    bm.select_history.clear()
    for seq, saved in zip(seqs, flags):
        seq.ensure_lookup_table()
        for item, selected in zip(seq, saved):
            if item.select != selected:
                item.select = bool(selected)
    for domain, index in history:
        bm.select_history.add(seqs[domain][index])
    bm.faces.active = bm.faces[active] if active >= 0 else None
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    if _selection(mesh) != state:
        raise RuntimeError('Selection or history could not be restored')


def _activate_weld(context):
    if not entry_available(context, _WELD):
        raise RuntimeError('Target Weld source changed')
    mesh = context.edit_object.data
    mode = tuple(context.tool_settings.mesh_select_mode)
    old_tool = _tool(context, 'EDIT_MESH')
    # A second viewport may have changed the scene setting without changing this edit mesh.
    import bmesh
    if bmesh.from_edit_mesh(mesh).select_mode != {_DOMAINS[mode.index(True)]}:
        raise RuntimeError('Mesh and scene selection modes disagree')
    state = _selection(mesh) if mode[2] else None
    try:
        if state:
            result = bpy.ops.mesh.select_mode('EXEC_DEFAULT', False, type='VERT',
                                              use_extend=False, use_expand=False)
            if result != {'FINISHED'} or tuple(context.tool_settings.mesh_select_mode) != (True, False, False):
                raise RuntimeError('Could not enter Vertex mode')
        if not bpy.ops.mesh.axismeld_target_weld.poll():
            raise RuntimeError('Native Target Weld is unavailable')
        _set_tool(context, _ENTRY[_WELD])
    except Exception:
        try:
            _restore_tool(context, old_tool)
        finally:
            if state:
                if tuple(context.tool_settings.mesh_select_mode) != mode:
                    bpy.ops.mesh.select_mode('EXEC_DEFAULT', False, type=_DOMAINS[mode.index(True)],
                                             use_extend=False, use_expand=False)
                _restore_selection(mesh, state)
                if tuple(context.tool_settings.mesh_select_mode) != mode:
                    raise RuntimeError('Could not restore selection mode')
        raise


class AXISMELD_OT_edit_target_weld(Operator):
    bl_idname = 'axismeld.edit_target_weld'
    bl_label = 'Target Weld'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(context.area and context.area.type == 'VIEW_3D' and context.region and
                    context.region.type == 'WINDOW' and context.mode == 'EDIT_MESH')

    def execute(self, context):
        try:
            _activate_weld(context)
        except Exception as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


class AXISMELD_OT_object_modeling_tool(Operator):
    bl_idname = 'axismeld.object_modeling_tool'
    bl_label = 'Object Modeling Tool'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN'})
    target_uid: StringProperty(options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return bool(context.area and context.area.type == 'VIEW_3D' and context.region and
                    context.region.type == 'WINDOW' and context.mode == 'OBJECT')

    def execute(self, context):
        special = self.command in _ENTRY
        shelf_key = shelf_mesh_entry.KEYS.get(self.command)
        if shelf_key and (self.target_uid or not shelf_mesh_entry.allowed(context, shelf_key)):
            return {'CANCELLED'}
        if special and not entry_available(context, self.command, preview=True, target_uid=self.target_uid):
            return {'CANCELLED'}
        if not special and not shelf_key and self.command not in OBJECT_TOOLS:
            self.report({'WARNING'}, 'Unknown Object modeling tool')
            return {'CANCELLED'}
        targets = object_modeling_targets(context, self.target_uid)
        if self.command == 'tool.object_mesh_poly_build':
            from .object_modeling_hotbox import quad_edit_reason, quad_entry
            reference, reason = quad_entry(context, targets, self.target_uid, validate=True)
            if reason:
                self.report({'WARNING'}, reason)
                return {'CANCELLED'}
            if reference is not None:
                from .empty_poly_build import AXISMELD_OT_empty_poly_build
                return AXISMELD_OT_empty_poly_build.start(context, self, reference=reference)
        if not targets or (special and not self.target_uid and targets != (context.active_object,)):
            self.report({'WARNING'}, 'Object modeling targets changed or are not eligible')
            return {'CANCELLED'}
        objects = tuple(context.view_layer.objects)
        selected = tuple(obj for obj in objects if obj.select_get(view_layer=context.view_layer))
        active = context.view_layer.objects.active
        select_mode = tuple(context.tool_settings.mesh_select_mode)
        old_tools = {mode: _tool(context, mode) for mode in ('OBJECT', 'EDIT_MESH')}
        meshes = {obj.data.session_uid: obj.data for obj in targets}
        components = {uid: tuple(_component_flags(elements)
                                 for elements in (mesh.vertices, mesh.edges, mesh.polygons))
                      for uid, mesh in meshes.items()}
        try:
            if self.target_uid:
                targets[0].select_set(True, view_layer=context.view_layer)
                context.view_layer.objects.active = targets[0]
            result = bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='EDIT')
            if result != {'FINISHED'} or context.mode != 'EDIT_MESH':
                raise RuntimeError('Mesh Edit Mode entry did not complete')
            editing = tuple(context.objects_in_mode)
            expected = {obj.session_uid for obj in targets}
            # Blender enters one representative per shared Mesh data, preserving other instances.
            if (not editing or context.active_object not in editing or
                    not {obj.session_uid for obj in editing} <= expected or
                    {obj.data.session_uid for obj in editing} != set(meshes)):
                raise RuntimeError('Native Edit Mode did not enter the complete target set')
            if self.command == 'tool.object_mesh_poly_build':
                if not quad_target(editing):
                    raise RuntimeError(QUAD_HINT)
                reason = quad_edit_reason(context, editing, validate=True)
                if reason:
                    raise RuntimeError(reason)
            if shelf_key:
                shelf_mesh_entry.activate(context, shelf_key, active, _set_tool)
            elif self.command in _COMPONENT_TOOLS:
                if (sum(select_mode) != 1 or (self.command == 'tool.mesh_crease' and select_mode[2])):
                    bpy.ops.mesh.select_mode('EXEC_DEFAULT', False, type='EDGE', use_extend=False, use_expand=False)
                    if tuple(context.tool_settings.mesh_select_mode) != (False, True, False):
                        raise RuntimeError('Could not enter edge mode')
                bpy.ops.mesh.select_all('EXEC_DEFAULT', False, action='DESELECT')
                if any((obj.data.total_vert_sel or obj.data.total_edge_sel or obj.data.total_face_sel)
                       for obj in editing):
                    raise RuntimeError('Reveal hidden components before using a component tool')
                _set_tool(context, _ENTRY[self.command])
            elif self.command == _WELD:
                _activate_weld(context)
            elif self.command == 'tool.object_mesh_append':
                from .modeling_tool_entries import append_tool
                _set_tool(context, append_tool(context))
            else:
                _set_tool(context, _ENTRY[self.command] if special else OBJECT_TOOLS[self.command])
        except Exception as error:
            rollback_errors = []
            # Restore both slots: leaving Edit alone does not reset its persistent tool.
            if context.mode == 'EDIT_MESH':
                try:
                    _restore_tool(context, old_tools['EDIT_MESH'])
                except Exception as rollback_error:
                    rollback_errors.append(str(rollback_error))
            if context.mode != 'OBJECT':
                try:
                    result = bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT')
                    if result != {'FINISHED'} or context.mode != 'OBJECT':
                        raise RuntimeError('Could not restore Object Mode')
                except Exception as rollback_error:
                    rollback_errors.append(str(rollback_error))
            if context.mode == 'OBJECT':
                try:
                    for uid, mesh in meshes.items():
                        for elements, states in zip((mesh.vertices, mesh.edges, mesh.polygons), components[uid]):
                            if len(elements) != len(states[0]):
                                raise RuntimeError('Tool activation unexpectedly changed mesh topology')
                            for element, select, hide in zip(elements, *states):
                                if element.select != select:
                                    element.select = bool(select)
                                if element.hide != hide:
                                    element.hide = bool(hide)
                        mesh.update()
                    if not special:
                        context.tool_settings.mesh_select_mode = select_mode
                    elif tuple(context.tool_settings.mesh_select_mode) != select_mode:
                        rollback_errors.append('Selection mode was not restored in Edit Mode')
                    for obj in objects:
                        should_select = obj in selected
                        if obj.select_get(view_layer=context.view_layer) != should_select:
                            obj.select_set(should_select, view_layer=context.view_layer)
                    context.view_layer.objects.active = active
                    _restore_tool(context, old_tools['OBJECT'])
                except Exception as rollback_error:
                    rollback_errors.append(str(rollback_error))
            if rollback_errors:
                self.report({'ERROR'}, 'Object tool failed: ' + str(error) +
                            '; rollback incomplete: ' + '; '.join(rollback_errors))
            else:
                self.report({'WARNING'}, 'Object tool cancelled and restored: ' + str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


def _action_signature(context, target_uid):
    """Read-only identity token retained through the options dialog, never an executable payload."""
    targets = object_modeling_targets(context, target_uid)
    if not targets:
        return None
    selected = tuple(sorted((obj.session_uid, obj.data.session_uid) for obj in context.view_layer.objects
                            if obj.select_get(view_layer=context.view_layer)))
    active = context.view_layer.objects.active
    return (context.scene.session_uid, context.view_layer.as_pointer(), context.window.as_pointer(),
            context.area.as_pointer(), context.region.as_pointer(), context.mode,
            active.session_uid if active else 0, selected,
            tuple(sorted((obj.session_uid, obj.data.session_uid) for obj in targets)))


def surface_available(context, command, targets):
    if len(targets) != 1:
        return False, 'Use one selected mesh or point to a single mesh with nothing selected'
    obj = targets[0]
    body = command.removesuffix('_options')
    if body == EDGE_DISPLAY:
        from . import polygon_display
        valid = polygon_display.in_maya(context) and polygon_display.can_draw(context)
        return (True, '') if valid else (False, 'Enable overlays outside Local View')
    if body in OBJECT_SHADING:
        from . import object_shading
        return (True, '') if object_shading.allowed(obj) else (
            False, 'Use a single local mesh without custom normals')
    if body in {'object.modeling_triangulate', 'object.modeling_quadrangulate'}:
        from . import object_polygons
        return (True, '') if object_polygons.allowed(obj) else (
            False, 'Use one visible, local, unshared mesh without protected data')
    if body == 'object.modeling_extrude':
        from . import object_extrude
        return (True, '') if object_extrude.allowed(obj) else (
            False, 'Use a single editable open patch without hidden components')
    if body == 'object.modeling_fill_holes':
        from . import object_fill
        return (True, '') if object_fill.allowed(obj) else (
            False, 'Use one editable single-user mesh with a simple opening')
    if body == 'object.modeling_sculpt':
        from . import object_sculpt
        return (True, '') if object_sculpt.allowed(context, obj) else (
            False, 'Use one local sculptable mesh without pending dynamic topology')
    return False, 'Unknown AxisMeld command'


class AXISMELD_OT_object_edge_display(Operator):
    bl_idname = 'axismeld.object_edge_display'
    bl_label = 'Toggle Soft Edge Display'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        from . import polygon_display
        targets = object_modeling_targets(context, self.target_uid)
        if self.command != EDGE_DISPLAY or not surface_available(context, self.command, targets)[0]:
            return {'CANCELLED'}
        polygon_display.toggle_object_edges(context, targets[0])
        return {'FINISHED'}


class AXISMELD_OT_object_modeling_action(Operator):
    bl_idname = 'axismeld.object_modeling_action'
    bl_label = 'Object Modeling Options'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN'})
    target_uid: StringProperty(options={'HIDDEN'})
    smooth_levels: IntProperty(name='Subdivision Levels', default=1, min=1, max=6)
    mirror_axis: EnumProperty(name='Axis', items=[(axis, axis, '') for axis in ('X', 'Y', 'Z')], default='X')
    mirror_bisect: BoolProperty(name='Bisect', default=True)
    mirror_merge: BoolProperty(name='Merge', default=True)
    reduce_ratio: FloatProperty(name='Ratio', default=.5, min=.001, max=1.0, subtype='FACTOR')
    remesh_voxel_size: FloatProperty(name='Voxel Size', default=.1, min=.0001, soft_max=10, subtype='DISTANCE')
    face_threshold: FloatProperty(name='Face Angle', subtype='ANGLE', default=.6981317008, min=0.0,
                                  max=3.141592653589793, options={'SKIP_SAVE'})
    shape_threshold: FloatProperty(name='Shape Angle', subtype='ANGLE', default=.6981317008, min=0.0,
                                   max=3.141592653589793, options={'SKIP_SAVE'})
    extrusion_direction: EnumProperty(
        name='Direction', items=[('NORMAL', 'Average Normal', ''), ('X', 'Local X', ''),
                                 ('Y', 'Local Y', ''), ('Z', 'Local Z', '')],
        default='NORMAL', options={'SKIP_SAVE'})
    extrusion_distance: FloatProperty(name='Local Distance', subtype='DISTANCE', default=.1, options={'SKIP_SAVE'})
    extrusion_divisions: IntProperty(name='Divisions', min=1, max=32, default=1, options={'SKIP_SAVE'})
    edge_angle: FloatProperty(name='Angle', default=0.5235987755982988, min=0.0, max=3.141592653589793,
                              subtype='ANGLE', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return AXISMELD_OT_object_modeling_tool.poll(context)

    def invoke(self, context, _event):
        if self.command not in OBJECT_ACTION_COMMANDS:
            return {'CANCELLED'}
        self._target_signature = _action_signature(context, self.target_uid)
        if self._target_signature is None:
            self.report({'WARNING'}, 'Select an eligible Mesh or a valid pointer target')
            return {'CANCELLED'}
        if self.command == 'object.modeling_sculpt_options':
            # The options gesture opens the native Tool tab after entering Sculpt Mode.
            return self.execute(context)
        if self.command == EDGE_DISPLAY:
            return {'CANCELLED'}
        if self.command in OBJECT_SURFACE_ACTIONS:
            valid, message = surface_available(context, self.command, object_modeling_targets(context, self.target_uid))
            if not valid:
                self.report({'WARNING'}, message)
                return {'CANCELLED'}
        if self.command == 'object.modeling_extrude':
            from .translations import iface
            return context.window_manager.invoke_props_dialog(self, width=300, title=iface('Extrude Open Mesh'),
                                                             translate=False)
        # No selection, modifier or mode changes while the user reviews parameters.
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        targets = object_modeling_targets(context, self.target_uid)
        active = targets[0] if self.target_uid and targets else context.view_layer.objects.active
        if self.command == 'object.modeling_extrude':
            self.layout.label(text=targets[0].name if len(targets) == 1 else '', icon='MESH_DATA', translate=False)
            self.layout.prop(self, 'extrusion_direction')
            self.layout.prop(self, 'extrusion_distance')
            self.layout.prop(self, 'extrusion_divisions')
            return
        if self.command == 'object.modeling_quadrangulate_options':
            from .translations import iface
            self.layout.label(text=targets[0].name if len(targets) == 1 else '', icon='MESH_DATA', translate=False)
            self.layout.prop(self, 'face_threshold')
            self.layout.prop(self, 'shape_threshold')
            self.layout.label(text=iface('Protect seams, sharp edges, colors, materials and UVs'), translate=False)
            return
        if self.command == 'object.modeling_edge_angle_options':
            from bl_ui.space_axismeld_layout import _t
            self.layout.label(text=active.name if active else '', icon='MESH_DATA', translate=False)
            self.layout.prop(self, 'edge_angle')
            self.layout.label(text=_t(context, 'Replace sharp edges on the whole mesh',
                                      '重新计算整个网格的锐边'), translate=False)
            return
        self.layout.label(text='Active Mesh: ' + (active.name if active else 'Unavailable'))
        command = self.command.removesuffix('_options')
        fields = {
            'object.modeling_smooth': ('smooth_levels',),
            'object.modeling_mirror': ('mirror_axis', 'mirror_bisect', 'mirror_merge'),
            'object.modeling_reduce': ('reduce_ratio',),
            'object.modeling_remesh': ('remesh_voxel_size',),
        }.get(command, ())
        for field in fields:
            self.layout.prop(self, field)
        self.layout.label(text='Other selected objects remain unchanged')

    def execute(self, context):
        if self.command not in OBJECT_ACTION_COMMANDS:
            return {'CANCELLED'}
        signature = _action_signature(context, self.target_uid)
        if signature is None or signature != getattr(self, '_target_signature', signature):
            self.report({'WARNING'}, 'Object modeling context or target identity changed')
            return {'CANCELLED'}
        targets = object_modeling_targets(context, self.target_uid)
        target = targets[0] if self.target_uid else context.view_layer.objects.active
        if self.command in OBJECT_SURFACE_ACTIONS:
            if self.command == EDGE_DISPLAY:
                return {'CANCELLED'}
            valid, message = surface_available(context, self.command, targets)
            if not valid:
                self.report({'WARNING'}, message)
                return {'CANCELLED'}
            body = self.command.removesuffix('_options')
            if body in OBJECT_SHADING:
                from . import object_shading
                return object_shading.run(context, target, self, OBJECT_SHADING[body], self.edge_angle)
            if body in {'object.modeling_triangulate', 'object.modeling_quadrangulate'}:
                from . import object_polygons
                return object_polygons.run(context, targets[0], self, triangulate=body == 'object.modeling_triangulate',
                                           face_threshold=self.face_threshold, shape_threshold=self.shape_threshold)
            if body == 'object.modeling_extrude':
                from . import object_extrude
                if getattr(self, '_target_signature', None) != signature:
                    return {'CANCELLED'}
                return object_extrude.run(context, targets[0], self, self.extrusion_distance,
                                          self.extrusion_divisions, self.extrusion_direction)
            if body == 'object.modeling_fill_holes':
                from . import object_fill
                return object_fill.run(context, target, self)
            if body == 'object.modeling_sculpt':
                from . import object_sculpt
                return object_sculpt.run(context, target, self, options=self.command.endswith('_options'))
            return {'CANCELLED'}
        if not target.data.polygons:
            self.report({'WARNING'}, 'Modifier requires Mesh faces')
            return {'CANCELLED'}
        command = self.command.removesuffix('_options')
        if command not in OBJECT_ACTIONS:
            return {'CANCELLED'}
        if command == 'object.modeling_smooth':
            properties = {'levels': self.smooth_levels, 'render_levels': self.smooth_levels}
        elif command == 'object.modeling_mirror':
            axes = tuple(axis == self.mirror_axis for axis in ('X', 'Y', 'Z'))
            properties = {'use_axis': axes, 'use_bisect_axis': tuple(self.mirror_bisect and axis for axis in axes),
                          'use_mirror_merge': self.mirror_merge, 'use_clip': self.mirror_merge}
        elif command == 'object.modeling_reduce':
            properties = {'ratio': self.reduce_ratio}
        else:
            properties = {'mode': 'VOXEL', 'voxel_size': self.remesh_voxel_size}
        selected = tuple(obj for obj in context.view_layer.objects if obj.select_get(view_layer=context.view_layer))
        old_active = context.view_layer.objects.active
        modifier = None
        try:
            if self.target_uid:
                target.select_set(True, view_layer=context.view_layer)
                context.view_layer.objects.active = target
            modifier = target.modifiers.new('AxisMeld ' + command.removeprefix('object.modeling_').title(),
                                            OBJECT_ACTIONS[command])
            for field, value in properties.items():
                setattr(modifier, field, value)
            from .modeling_mesh_ops import _evaluated_mesh
            _evaluated_mesh(context, target)
        except Exception as error:
            failures = []
            try:
                if modifier is not None:
                    target.modifiers.remove(modifier)
                context.view_layer.update()
            except Exception as rollback_error:
                failures.append(str(rollback_error))
            try:
                for obj in context.view_layer.objects:
                    state = obj in selected
                    if obj.select_get(view_layer=context.view_layer) != state:
                        obj.select_set(state, view_layer=context.view_layer)
                context.view_layer.objects.active = old_active
            except Exception as rollback_error:
                failures.append(str(rollback_error))
            self.report({'ERROR'} if failures else {'WARNING'}, str(error) +
                        ('; rollback incomplete: ' + '; '.join(failures) if failures else '; original state restored'))
            return {'CANCELLED'}
        return {'FINISHED'}


from . import modeling_tool_settings

classes = (*modeling_tool_settings.classes, AXISMELD_OT_object_modeling_tool, AXISMELD_OT_object_modeling_action,
           AXISMELD_OT_object_edge_display, AXISMELD_OT_edit_target_weld)
