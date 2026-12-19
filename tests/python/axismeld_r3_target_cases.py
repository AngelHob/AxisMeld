# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Window cases for relationship, family and deferred editor targets."""

from contextlib import contextmanager

import bpy

from axismeld import menubar_actions as menus, modeling_adapter, window_light_linking as linking
from axismeld_r3_lighting_cases import _objects


def _select(obj):
    c = bpy.context
    for item in c.selected_objects:
        item.select_set(False)
    obj.select_set(True)
    c.view_layer.objects.active = obj


def _links(api):
    c = bpy.context
    collections = []
    try:
        with _objects(api) as add:
            with api['view']():
                receiver = add('Receiver', bpy.data.meshes.new('Receiver'), bpy.data.meshes)
                lamps = [add(name, bpy.data.lights.new(name, 'POINT'), bpy.data.lights)
                         for name in ('Included', 'Excluded', 'Indirect')]
                for lamp in lamps:
                    group = bpy.data.collections.new('Receivers')
                    collections.append(group)
                    lamp.light_linking.receiver_collection = group
                for group, state in zip(collections, ('INCLUDE', 'EXCLUDE')):
                    group.objects.link(receiver)
                    group.collection_objects[0].light_linking.link_state = state
                child = bpy.data.collections.new('Nested')
                collections.append(child)
                child.objects.link(receiver)
                collections[2].children.link(child)
                c.view_layer.update()
                _select(receiver)
                rows = list(linking._links(c.view_layer, receiver))
                assert {(r[1], r[-1]) for r in rows} == {
                    (lamps[0].session_uid, 'INCLUDE'), (lamps[1].session_uid, 'EXCLUDE')}, rows
                assert menus.run(c, linking.OBJECT) == {'RUNNING_MODAL'}
            yield from api['wait'](5)
            yield from api['tap']('ESC')
            with api['view']():
                assert set(c.selected_objects) == {receiver}
                _select(lamps[0])
                stamp = menus.object_target(c, linking.LIGHT)
                receiver.select_set(True)
                assert stamp and menus.object_target(c, linking.LIGHT) != stamp
                assert menus.run(c, linking.LIGHT) == {'RUNNING_MODAL'}
            yield from api['wait'](5)
            yield from api['tap']('ESC')
            with api['view']():
                assert list(linking._links(c.view_layer, receiver)) == rows
                assert c.active_object == lamps[0] and set(c.selected_objects) == {receiver, lamps[0]}
                lamps[2].light_linking.receiver_collection = collections[0]
                assert not menus.object_target(c, linking.LIGHT)
                assert menus.run(c, linking.LIGHT) == {'CANCELLED'}
    finally:
        for group in collections:
            bpy.data.collections.remove(group)


@contextmanager
def _family_scene(api):
    # Family-wide show includes objects hidden manually, including those in an earlier case.
    win = api['win']
    original = win.scene
    scene = bpy.data.scenes.new('R3 Target Families')
    hidden = bpy.data.collections.new('R3 Hidden Branch')
    try:
        win.scene = scene
        yield hidden
    finally:
        win.scene = original
        bpy.data.scenes.remove(scene)
        bpy.data.collections.remove(hidden)


def _families(api):
    c = bpy.context
    with _family_scene(api) as hidden:
        yield from api['wait'](6)
        with _objects(api) as add:
            with api['view']():
                strokes, locked = [add(n, bpy.data.grease_pencils.new(n), bpy.data.grease_pencils)
                                   for n in ('Strokes', 'Locked')]
                locked.hide_select = True
                blocked = add('Blocked', bpy.data.grease_pencils.new('Blocked'), bpy.data.grease_pencils)
                c.scene.collection.children.link(hidden)
                hidden.objects.link(blocked)
                c.scene.collection.objects.unlink(blocked)
                c.view_layer.update()
                blocked.hide_set(True)
                c.view_layer.layer_collection.children[hidden.name].hide_viewport = True
                c.view_layer.update()
                assert blocked.hide_get() and not c.view_layer.layer_collection.children[hidden.name].visible_get()
                arm = bpy.data.armatures.new('Controls')
                rig = add('Rig', arm, bpy.data.armatures)
                goal, pole, muted = (add(n, None) for n in ('Goal', 'Pole', 'Muted'))
                goal.location, pole.location = (1, 1, 0), (0, 2, 0)
                c.view_layer.update()
                _select(rig)
                bpy.ops.object.mode_set(mode='EDIT')
                for i, name in enumerate(('Solve', 'Muted')):
                    bone = arm.edit_bones.new(name)
                    bone.head, bone.tail = (i, 0, 0), (i, 0, 1)
                bpy.ops.object.mode_set(mode='OBJECT')
                for name, target in (('Solve', goal), ('Muted', muted)):
                    ik = rig.pose.bones[name].constraints.new('IK')
                    ik.target, ik.pole_target, ik.mute = target, pole, target == muted
                c.view_layer.update()
            yield from api['wait'](6)
            for suffix, target, family in (('grease_pencil_objects', strokes, {strokes, locked}),
                                           ('ik_targets', goal, {goal})):
                with api['view']():
                    assert modeling_adapter.run(c, 'selection.' + suffix) == {'FINISHED'}
                    assert set(c.selected_objects) == {target} and c.active_object == target
                    assert modeling_adapter.run(c, 'display.hide_' + suffix) == {'FINISHED'}
                    objects = (strokes, locked, rig, goal, pole, muted)
                    assert {o for o in objects if o.hide_get()} == family, suffix
                    status = modeling_adapter.run(c, 'display.show_' + suffix)
                    assert status == {'RUNNING_MODAL'}, (suffix, status)
                yield from api['wait'](5)
                assert all(o.hide_get() for o in family)
                yield from api['tap']('RET', count=6)
                with api['view']():
                    assert not any(o.hide_get() or o.hide_render or o.hide_viewport for o in objects)
                    assert blocked.hide_get() and c.view_layer.layer_collection.children[hidden.name].hide_viewport
                    assert locked.hide_select and rig.pose.bones['Muted'].constraints[0].mute


def _properties(api):
    c = bpy.context
    key = 'window.shading_group'
    materials = []
    try:
        with _objects(api) as add:
            with api['view']():
                obj = add('Slot Target', bpy.data.meshes.new('Slots'), bpy.data.meshes)
                c.view_layer.update()
                _select(obj)
                assert not menus.object_target(c, key)
                for name in ('Original', 'Replacement'):
                    materials.append(bpy.data.materials.new(name))
                    obj.data.materials.append(materials[-1])
                obj.active_material_index = 0
                # Keep the tested destination in the foreground window for the deferred callback.
                existing = menus._render_editor(c, key)
                if existing:
                    area = existing[1]
                    previous = area.spaces.active.context
                else:
                    area = max((a for a in c.screen.areas if a.type in {'OUTLINER', 'DOPESHEET_EDITOR'}),
                               key=lambda a: a.width * a.height)
                    previous = area.ui_type
                    area.type = 'PROPERTIES'
            try:
                yield from api['wait'](8)
                with api['view']():
                    editor = menus._render_editor(c, key)
                    assert editor and editor[1] == area
                    space = area.spaces.active
                    assert menus.run(c, 'properties.render') == {'FINISHED'}
                    assert space.context == 'RENDER'
                    windows = set(c.window_manager.windows)
                    stamp = menus.render_target(c, 'window.render_layers')
                    assert stamp and api['dispatch']('window.render_layers') == {'FINISHED'}
                    space.pin_id = c.scene
                    space.use_pin_id = True
                    assert menus.render_target(c, 'window.render_layers') != stamp
                yield from api['wait'](8)
                with api['view']():
                    assert space.pin_id == c.scene and space.use_pin_id and space.context == 'RENDER'
                    assert set(c.window_manager.windows) == windows
                    space.use_pin_id = False
                    space.pin_id = None
                    stamp = menus.object_target(c, key)
                    assert stamp and api['dispatch'](key) == {'FINISHED'}
                    obj.active_material_index = 1
                    assert menus.object_target(c, key) != stamp
                yield from api['wait'](8)
                with api['view']():
                    assert space.context == 'RENDER' and obj.active_material == materials[1]
                    assert api['dispatch'](key) == {'FINISHED'}
                yield from api['wait'](8)
                with api['view']():
                    assert space.context == 'MATERIAL' and c.active_object == obj
                    assert list(obj.data.materials) == materials and set(c.window_manager.windows) == windows
            finally:
                with api['view']():
                    area.spaces.active.use_pin_id = False
                    area.spaces.active.pin_id = None
                    if existing:
                        area.spaces.active.context = previous
                    else:
                        area.ui_type = previous
    finally:
        for material in materials:
            if not material.users:
                bpy.data.materials.remove(material)


def cases():
    return [('light_links', _links), ('gp_ik', _families), ('render_targets', _properties)]
