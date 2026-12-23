# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One armature, two selection domains and a complete Pose Alt+A cycle."""
import bpy
from axismeld import modeling_adapter


def _bones(api):
    ctx = bpy.context
    with api['view']():
        assert ctx.mode == 'OBJECT'
        view = ctx.space_data
        overlay = view.overlay
        previous = overlay.show_bones, overlay.show_xray_bone
        overlay.show_bones = overlay.show_xray_bone = True
        for obj in ctx.selected_objects:
            obj.select_set(False)
        arm = bpy.data.armatures.new('R3 Bones')
        rig = bpy.data.objects.new('R3 Rig', arm)
        ctx.collection.objects.link(rig)
        targets = []
        for i, name in enumerate(('Goal', 'Pole', 'Hidden goal', 'Muted goal')):
            obj = bpy.data.objects.new('R3 ' + name, None)
            ctx.collection.objects.link(obj)
            obj.location = (i, 1, 2)
            targets.append(obj)
        goal, pole, hidden, muted = targets
        ctx.view_layer.update()
        hidden.hide_set(True)
        rig.select_set(True)
        ctx.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode='EDIT')
        for i, name in enumerate(('Root', 'Other', 'Hidden', 'Locked')):
            bone = arm.edit_bones.new(name)
            bone.head, bone.tail = (i, 0, 0), (i, 0, 1)
            bone.select = bone.select_head = bone.select_tail = False
        arm.edit_bones['Hidden'].hide = True
        arm.edit_bones['Locked'].hide_select = True
        status = modeling_adapter.run(ctx, 'selection.visible_bones')
        selected = {b.name for b in arm.edit_bones if b.select or b.select_head or b.select_tail}
        assert status == {'FINISHED'} and selected == {'Root', 'Other'}, ('edit', status, selected)
        bpy.ops.object.mode_set(mode='POSE')
        bones = rig.pose.bones
        bpy.ops.pose.select_all(action='DESELECT')
        bones['Hidden'].hide = True
        bones['Locked'].bone.hide_select = True
        status = modeling_adapter.run(ctx, 'selection.visible_bones')
        assert status == {'FINISHED'} and {b.name for b in bones if b.select} == {'Root', 'Other'}, status
        assert not arm.show_names
        status = modeling_adapter.run(ctx, 'display.bone_names')
        assert status == {'FINISHED'} and arm.show_names, status
        assert modeling_adapter.command_state(ctx, 'display.bone_names') == ('checkbox', True)
        objects = [(o, o.hide_get(), o.select_get(), tuple(o.location)) for o in (rig, *targets)]

    yield from api['wait'](6)
    for expected in ((True, False), (False, False), (True, True)):
        yield from api['tap']('A', alt=True, count=6)
        with api['view']():
            actual = overlay.show_bones, overlay.show_xray_bone
            api['log']('Alt+A', actual, [b.name for b in bones if b.select])
            assert actual == expected and ctx.mode == 'POSE' and ctx.active_object == rig, (expected, actual)
            assert arm.show_names and bones['Hidden'].hide and bones['Locked'].bone.hide_select
            assert {b.name for b in bones if b.select} == {'Root', 'Other'}
            assert [(o, o.hide_get(), o.select_get(), tuple(o.location)) for o in (rig, *targets)] == objects
            assert bpy.ops.pose.axismeld_select_visible_bones.poll() == expected[0]

    with api['view']():
        status = modeling_adapter.run(ctx, 'display.bone_names')
        assert status == {'FINISHED'} and not arm.show_names, status
        overlay.show_bones, overlay.show_xray_bone = previous
        bpy.ops.object.mode_set(mode='OBJECT')
        for name, target in (('Root', goal), ('Other', hidden), ('Locked', muted)):
            constraint = rig.pose.bones[name].constraints.new('IK')
            constraint.target = target
            constraint.mute = target == muted
            if target == goal:
                constraint.pole_target = pole
        ctx.view_layer.update()
    yield from api['wait'](6)
    with api['view']():
        assert ctx.mode == 'OBJECT' and rig.pose.bones['Root'].constraints[0].is_valid
        status = modeling_adapter.run(ctx, 'selection.ik_targets')
        api['log']('IK targets', status, [o.name for o in ctx.selected_objects])
        assert status == {'FINISHED'} and ctx.active_object == goal and set(ctx.selected_objects) == {goal}
        assert hidden.hide_get() and not rig.hide_get() and not muted.hide_get()
        goal.hide_set(True)
        pole.select_set(True)
        ctx.view_layer.objects.active = pole
        status = modeling_adapter.run(ctx, 'selection.ik_targets')
        assert status == {'CANCELLED'} and ctx.active_object == pole and set(ctx.selected_objects) == {pole}
        assert ctx.mode == 'OBJECT'


def cases():
    return [('bones', _bones)]
