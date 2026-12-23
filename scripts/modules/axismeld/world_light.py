# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Add an editable ambient branch to the current scene's World."""
from math import isfinite

import bpy
from bpy.props import BoolProperty, FloatProperty, FloatVectorProperty

from . import menubar_runtime
from .custom_axis import text


def _allowed(context):
    edit = context.preferences.edit
    scene = context.scene
    world = scene.world
    return bool(context.mode == 'OBJECT' and getattr(context.space_data, 'type', '') == 'VIEW_3D' and
                context.engine in {'BLENDER_EEVEE', 'CYCLES'} and edit.use_global_undo and edit.undo_steps and
                not context.screen.is_animation_playing and not context.window_manager.is_interface_locked and
                not bpy.app.is_job_running('RENDER') and scene.is_editable and
                not scene.library and not scene.override_library and
                (not world or (world.is_editable and not world.library and not world.override_library and
                               world.node_tree and world.node_tree.is_editable)))


def _surface(world, engine):
    # Avoid get_output_node() at menu time. Its native implementation retags outputs.
    tree = world.node_tree
    target = 'EEVEE' if engine == 'BLENDER_EEVEE' else 'CYCLES'
    outputs = [n for n in tree.nodes if n.type == 'OUTPUT_WORLD']
    eligible = [n for n in outputs if n.target == target] or [n for n in outputs if n.target == 'ALL']
    if not eligible:
        return None, None
    active = [n for n in eligible if n.is_active_output] or eligible
    if len(active) != 1 or active[0].mute:
        raise ValueError
    node = active[0]
    links = node.inputs['Surface'].links
    if links and (len(links) != 1 or links[0].is_muted or not links[0].is_valid):
        raise ValueError
    return node, links[0].from_socket if links else None


def _snapshot(context):
    if not _allowed(context):
        return None
    world = context.scene.world
    scene = context.scene.session_uid, context.engine
    if world is None:
        return (*scene, None)
    try:
        output, source = _surface(world, context.engine)
    except (AttributeError, KeyError, ValueError, RuntimeError):
        return None
    return (*scene, world.session_uid, world.name, world.users,
            output.as_pointer() if output else None, source.as_pointer() if source else None)


def _append(world, engine, color, intensity):
    tree = world.node_tree
    output, source = _surface(world, engine)
    active = tree.nodes.active
    selection = [(n, n.select) for n in tree.nodes]
    created = []

    def add(kind, x, y):
        node = tree.nodes.new(kind)
        created.append(node)
        node.location = x, y
        node.select = False
        return node

    try:
        if output is None:
            output = add('ShaderNodeOutputWorld', 300, 0)
            if any(n.type == 'OUTPUT_WORLD' for n, _ in selection):
                output.target = 'EEVEE' if engine == 'BLENDER_EEVEE' else 'CYCLES'
            output.is_active_output = True
        x, y = output.location_absolute
        # Place the addition below existing branches without moving framed nodes.
        lower = min((n.location_absolute.y - max(n.height, 160) for n, _ in selection), default=y)
        if source:
            y = lower - 60
        light = add('ShaderNodeBackground', x - (500 if source else 260), y)
        light.label = 'Ambient Light'
        light.inputs['Color'].default_value = (*color, 1)
        light.inputs['Strength'].default_value = intensity
        branch = light.outputs[0]
        if source:
            mix = add('ShaderNodeAddShader', x - 220, y)
            tree.links.new(source, mix.inputs[0])
            tree.links.new(branch, mix.inputs[1])
            branch = mix.outputs[0]
        # Replace the old link only once both independent inputs are ready.
        tree.links.new(branch, output.inputs['Surface'])
    except Exception:
        for node in reversed(created):
            tree.nodes.remove(node)
        if source and not output.inputs['Surface'].is_linked:
            tree.links.new(source, output.inputs['Surface'])
        raise
    finally:
        for node, selected in selection:
            if node.select != selected:
                node.select = selected
        tree.nodes.active = active


class OBJECT_OT_axismeld_world_light(bpy.types.Operator):
    bl_idname = 'object.axismeld_world_light'
    bl_label = 'Ambient Light (World)'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    color: FloatVectorProperty(subtype='COLOR', size=3, min=0, max=1, default=(1, 1, 1),
                               options={'SKIP_SAVE'})
    strength: FloatProperty(min=0, soft_max=10, default=0.5, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _allowed(context)

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        self._stamp = _snapshot(context)
        if not self._source or not self._stamp:
            self.report({'WARNING'}, text(context, 'Choose one active World Output with a valid surface.',
                                          '请为当前引擎指定有效的活动世界输出。'))
            return {'CANCELLED'}
        self._world = context.scene.world.name if context.scene.world else ''
        self._copy = bool(context.scene.world and context.scene.world.users > 1)
        title = text(context, 'Ambient Light (World)', '环境光（世界）')
        return context.window_manager.invoke_props_dialog(self, width=420, title=title, translate=False)

    def draw(self, context):
        layout = self.layout
        if self._world:
            layout.label(text=self._world, icon='WORLD', translate=False)
        layout.label(text=text(context, 'Add world lighting. This also brightens the background.',
                               '增加世界环境光，同时会提亮背景。'), translate=False)
        if self._copy:
            layout.label(text=text(context, 'Use a private copy for this scene.', '当前场景将使用独立的世界副本。'),
                         icon='DUPLICATE', translate=False)
        if self.show_options:
            layout.prop(self, 'color', text=text(context, 'Color', '颜色'), translate=False)
        layout.prop(self, 'strength', text=text(context, 'Strength', '强度'), translate=False)

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not owner or not all(map(isfinite, (*self.color, self.strength))):
            return {'CANCELLED'}
        with menubar_runtime._override(owner):
            view = bpy.context
            if not getattr(self, '_stamp', ()) or self._stamp != _snapshot(view):
                self.report({'WARNING'}, text(view, 'World changed. Reopen Ambient Light.',
                                              '世界环境已变化，请重新打开环境光。'))
                return {'CANCELLED'}
            scene = view.scene
            old = scene.world
            world = None
            try:
                world = bpy.data.worlds.new('World') if old is None else old.copy() if self._copy else old
                if world != old:
                    world.use_fake_user = False
                _append(world, view.engine, self.color, self.strength)
                if world != old:
                    scene.world = world
            except Exception:
                if world is not None and world != old:
                    if scene.world == world:
                        scene.world = old
                    if not world.users:
                        bpy.data.worlds.remove(world)
                self.report({'WARNING'}, text(view, 'Could not add ambient lighting to this World.',
                                              '无法为该世界添加环境光。'))
                return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = dict.fromkeys(('object.create_ambient_light', 'object.create_ambient_light.options'), _allowed)
classes = (OBJECT_OT_axismeld_world_light,)
