# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop, --enable-event-simulate. No user input files."""

import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

import bmesh
import bpy

C = bpy.context
COMMAND = 'mesh.delete_keep_motion'
FRAMES = tuple(i / 4 for i in range(4, 53))
POINTS = [(-2, 0, 0), (0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 0), (-1, 0, 0), (0, -1, 0)]
FACES = [(0, 1, 3), (1, 2, 3), (4, 5, 6)]


def log(event, **kw):
    with (OUT / 'events.jsonl').open('a', encoding='utf8') as file:
        print(json.dumps(dict(event=event, **kw)), file=file)
    print('MOTION017', event, flush=True)


def channels(owner):
    ad = owner.animation_data
    if not ad or not ad.action:
        return ()
    return ad.action.layers[0].strips[0].channelbags[0].fcurves


def select(indices):
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (True, False, False)
    me = C.edit_object.data
    bm = bmesh.from_edit_mesh(me)
    bpy.ops.mesh.select_all(action='DESELECT')
    for i, vert in enumerate(bm.verts):
        if i in indices:
            vert.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(me)
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert {v.index for v in me.vertices if v.select} == indices


def fixture(kind):
    bpy.ops.object.select_all(action='DESELECT')
    me = bpy.data.meshes.new('MotionMesh')
    me.from_pydata(POINTS, [], FACES)
    me.update()
    obj = bpy.data.objects.new('Motion_' + kind, me)
    C.collection.objects.link(obj)
    obj.select_set(True)
    C.view_layer.objects.active = obj
    for suffix in ('A', 'B'):
        layer = me.uv_layers.new(name=suffix)
        for i, uv in enumerate(layer.uv):
            uv.vector = (i / 16, .125 if suffix == 'A' else .375)
    select({0})
    # Blender id_action_ensure() reuses a related object's Action for its mesh.
    # Ask explicitly for two independent Actions in the supported case.
    if kind in {'mesh', 'guards'}:
        for owner in (obj, me):
            action = bpy.data.actions.new('Motion_' + owner.id_type)
            slot = action.slots.new(owner.id_type, owner.name)
            ad = owner.animation_data_create()
            ad.action = action
            ad.action_slot = slot
    for frame, height in ((1., 0.), (5.5, 1.25), (13., 0.)):
        obj.location.x = height
        assert obj.keyframe_insert(data_path='location', index=0, frame=frame)
        if kind == 'object':
            # Seed a distinct object channel for each point, retaining the transform.
            obj.location.z = height
            assert obj.keyframe_insert(data_path='location', index=2, frame=frame)
        else:
            for i, factor in ((1, 1.), (4, -2.)):
                me.vertices[i].co.z = height * factor
                assert me.vertices[i].keyframe_insert('co', index=2, frame=frame)
    if kind == 'object':
        bag = channels(obj)
        fc, = [f for f in bag if f.array_index == 2]
        fc.data_path = 'data.vertices[1].co'
        second = bag.new('data.vertices[4].co', index=2)
        for frame, height in ((1., 0.), (5.5, -2.5), (13., 0.)):
            second.keyframe_points.insert(frame, height)
    for owner in (obj, me):
        ad = owner.animation_data
        if ad and ad.action:
            action = ad.action
            info = dict(kind=kind, owner=owner.id_type, action=action.name, users=action.users,
                        fake=action.use_fake_user, layers=len(action.layers), slot=ad.action_slot_handle,
                        slots=[(s.handle, s.target_id_type, [o.name for o in s.users()]) for s in action.slots])
            log('binding', **info)
            print('MOTION017_BINDING', info, flush=True)
        if kind == 'related':
            continue
        for fc in channels(owner):
            for p in fc.keyframe_points:
                p.interpolation = 'BEZIER'
                p.handle_left_type = p.handle_right_type = 'FREE'
                p.handle_left = (p.co.x - .625, p.co.y - .125)
                p.handle_right = (p.co.x + .375, p.co.y + .25)
            fc.update()
    C.scene.frame_set(1)
    C.view_layer.update()
    return obj


def snapshot():
    obj = C.active_object
    me = obj.data
    curves = {}
    for owner in (obj, me):
        for fc in channels(owner):
            address = (owner.id_type, fc.data_path, fc.array_index)
            curves[address] = (fc.id_data.name, owner.animation_data.action_slot_handle, fc.extrapolation,
                               tuple((tuple(k.co), k.handle_left_type, tuple(k.handle_left),
                                      k.handle_right_type, tuple(k.handle_right), k.interpolation)
                                     for k in fc.keyframe_points),
                               tuple(fc.evaluate(t) for t in FRAMES))
    return dict(curves=curves, vertices=tuple((tuple(v.co), v.select) for v in me.vertices),
                edges=tuple(tuple(e.vertices) for e in me.edges), faces=tuple(tuple(f.vertices) for f in me.polygons),
                uv={layer.name: tuple(tuple(p.vector) for p in layer.uv) for layer in me.uv_layers},
                attrs=tuple(sorted(me.attributes.keys())), meshes=tuple(sorted(bpy.data.meshes.keys())),
                actions=tuple(sorted(bpy.data.actions.keys())))


def playback(indices):
    obj = C.active_object
    result = []
    for t in FRAMES:
        C.scene.frame_set(int(t), subframe=t % 1)
        evaluated = obj.evaluated_get(C.evaluated_depsgraph_get())
        result.append((evaluated.location.x, *(evaluated.data.vertices[i].co.z for i in indices)))
    C.scene.frame_set(1)
    assert result[0][1:] == (0., 0.) and result[18] == (1.25, 1.25, -2.5), result[18]
    return result


def verify(before, after):
    expected = {(kind, path.replace('vertices[1]', 'vertices[0]').replace('vertices[4]', 'vertices[3]'), axis): data
                for (kind, path, axis), data in before['curves'].items()}
    assert len(expected) == len(before['curves']) and after['curves'] == expected
    assert after['vertices'] == before['vertices'][1:]
    assert after['faces'] == ((0, 1, 2), (3, 4, 5))
    assert after['uv'] == {name: values[3:] for name, values in before['uv'].items()}
    assert after['meshes'] == before['meshes'] and after['actions'] == before['actions']
    assert not any(n.startswith('.axm_motion_') for n in after['attrs'])


def send(key, xy):
    for value in ('PRESS', 'RELEASE'):
        C.window.event_simulate(type=key, value=value, **xy)


def run(kind):
    from axismeld import menubar_runtime as menu

    with view():
        log(kind + '.prepare')
        fixture(kind)
        original = playback((1, 4))
        assert bpy.ops.ed.undo_push(message='Before motion delete') == {'FINISHED'}
        xy = dict(x=C.region.x + C.region.width // 2, y=C.region.y + C.region.height // 2)
        C.window.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
    yield from wait()
    with view():
        before = snapshot()
    for key in ('ESC', 'RET'):
        with view():
            log(kind + '.' + key)
            token = menu.source_token(C)
            ok, reason = menu.available(C, 'command', COMMAND, token)
            assert token and ok, reason
            assert menu.run(C, 'command', COMMAND, token) == {'RUNNING_MODAL'}
        yield from wait()
        with view():
            assert snapshot() == before
            send(key, xy)
        yield from wait(10)
        with view():
            if key == 'ESC':
                assert snapshot() == before
            else:
                after = snapshot()
                verify(before, after)
                assert playback((0, 3)) == original
    for step, state, ids in (('undo', before, (1, 4)), ('redo', after, (0, 3))):
        with view():
            log(kind + '.' + step)
            assert getattr(bpy.ops.ed, step)() == {'FINISHED'}
        yield from wait()
        with view():
            assert snapshot() == state
            assert playback(ids) == original
    log(kind + '.save')
    path = OUT / (kind + '.blend')
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False) == {'FINISHED'}
    yield from wait()
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    yield from wait()
    with view():
        assert Path(bpy.data.filepath).resolve() == path
        assert snapshot() == after
        assert playback((0, 3)) == original
        log(kind + '.pass', samples=original)


def guards():
    from axismeld import point_motion as motion

    obj = fixture('guards')
    me = obj.data
    passed = []

    def reject(name):
        before = snapshot()
        assert bpy.ops.mesh.axismeld_delete_keep_motion('INVOKE_DEFAULT') == {'CANCELLED'}, name
        assert snapshot() == before
        passed.append(name)

    motion._read(C)
    for label, ids in (('animated', {1}), ('empty', set()), ('all', set(range(7)))):
        select(ids)
        reject(label)
    select({0})
    ad = me.animation_data
    curve = channels(me)[0]
    path = curve.data_path
    curve.data_path = 'vertices[11].co'
    reject('missing')
    curve.data_path = path
    curve.lock = True
    reject('locked')
    curve.lock = False
    sibling = bpy.data.meshes.new('Shared')
    sibling.animation_data_create().action = ad.action
    reject('shared')
    sibling.animation_data_clear()
    bpy.data.meshes.remove(sibling)
    track = ad.nla_tracks.new()
    track.mute = True
    reject('nla')
    ad.nla_tracks.remove(track)
    fc = obj.driver_add('scale', 0)
    fc.mute = True
    reject('driver')
    obj.driver_remove('scale', 0)
    other = channels(obj)[0]
    other.data_path = 'data.vertices[1].co'
    other.array_index = 2
    reject('conflict')
    other.data_path = 'location'
    other.array_index = 0
    motion._read(C)
    for name, origins in [('merge', (1,)), ('duplicate', (1, 1)), ('unknown', (-1, 2)), ('removed', (0, 2))]:
        try:
            motion._mapping(3, {0}, origins)
        except ValueError:
            passed.append(name)
        else:
            raise AssertionError(name)
    assert motion._mapping(3, {0}, (2, 1)) == {2: 0, 1: 1}
    log('guards.pass', checks=passed)
    return passed


def related():
    obj = fixture('related')
    action = obj.animation_data.action
    assert action == obj.data.animation_data.action and len(action.slots) == 2
    assert action.users - int(action.use_fake_user) == 2
    before = snapshot()
    assert bpy.ops.mesh.axismeld_delete_keep_motion('INVOKE_DEFAULT') == {'CANCELLED'}
    assert snapshot() == before
    log('related.pass')


def references():
    """Exercise actual second owners, shared scenes and muted external reads after file reload."""
    from axismeld import point_motion as motion

    path = OUT / 'references.blend'
    with view():
        obj = fixture('guards')
        motion._read(C)
        scene = bpy.data.scenes.new('MotionOtherScene')
        scene.collection.objects.link(obj)
        sibling = bpy.data.objects.new('MotionOtherOwner', obj.data)
        scene.collection.objects.link(sibling)
        reader = bpy.data.objects.new('MotionReader', None)
        scene.collection.objects.link(reader)
        fc = reader.driver_add('location', 0)
        fc.mute = True
        fc.driver.type = 'AVERAGE'
        target = fc.driver.variables.new()
        target.type = 'SINGLE_PROP'
        target.targets[0].id = obj
        target.targets[0].data_path = 'data.vertices[1].co[2]'
        name = obj.name
        before = snapshot()
        del scene, sibling, reader, fc, target, obj
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False) == {'FINISHED'}
    yield from wait()
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    yield from wait()
    with view():
        assert Path(bpy.data.filepath).resolve() == path and before == snapshot()
        obj = bpy.data.objects[name]
        scene = bpy.data.scenes['MotionOtherScene']
        sibling = bpy.data.objects['MotionOtherOwner']
        reader = bpy.data.objects['MotionReader']
        assert len(obj.users_scene) == 2 and obj.data == sibling.data and obj.data.users == 2
        assert reader.animation_data.drivers[0].mute
        bpy.data.objects.remove(sibling, do_unlink=True)
        scene.collection.objects.unlink(obj)
        assert obj.data.users == 1 and len(obj.users_scene) == 1
        for reason in ('external_driver', 'other_scene', 'other_owner'):
            if reason == 'other_scene':
                scene.collection.objects.link(obj)
                assert len(obj.users_scene) == 2
            if reason == 'other_owner':
                sibling = bpy.data.objects.new('MotionOtherOwner', obj.data)
                scene.collection.objects.link(sibling)
                assert obj.data.users == 2
            assert bpy.ops.mesh.axismeld_delete_keep_motion('INVOKE_DEFAULT') == {'CANCELLED'}, reason
            assert snapshot() == before
            if reason == 'external_driver':
                assert reader.driver_remove('location', 0)
            elif reason == 'other_scene':
                scene.collection.objects.unlink(obj)
            else:
                bpy.data.objects.remove(sibling, do_unlink=True)
            motion._read(C)
            log(reason + '.pass')


def indirect():
    from axismeld import point_motion as motion

    passed = []
    obj = fixture('guards')
    obj.name = 'Quoted"Motion'
    other = bpy.data.objects.new('UnrelatedMotion', bpy.data.meshes.new('UnrelatedMesh'))
    other.data.from_pydata(POINTS, [], FACES)
    group = bpy.data.collections.new('SecondaryCollection')
    C.scene.collection.children.link(group)
    for item in (obj, other):
        group.objects.link(item)
    scene = bpy.data.scenes.new('OtherKeyingScene')
    reader = bpy.data.objects.new('Reader', None)
    scene.collection.objects.link(reader)
    reader.parent = obj
    mat = bpy.data.materials.new('EmbeddedDriver')
    obj.data.materials.append(mat)
    socket = mat.node_tree.nodes.new('ShaderNodeMath').inputs[0]
    C.view_layer.update()
    point = 'data.vertices[1].co'
    named = f'objects["{bpy.utils.escape_identifier(obj.name)}"].{point}'
    unrelated = f'objects["{other.name}"].{point}'
    motion._read(C)

    def reject(label):
        before = snapshot()
        try:
            motion._external_paths(obj)
        except ValueError:
            pass
        else:
            raise AssertionError('missing path guard: ' + label)
        assert bpy.ops.mesh.axismeld_delete_keep_motion('INVOKE_DEFAULT') == {'CANCELLED'}, label
        assert snapshot() == before
        passed.append(label)
        log(label + '.pass')

    for label, owner, path in (('embedded', obj, point), ('scene', C.scene, named),
                               ('collection', group, named), ('ACTIVE_SCENE', None, named),
                               ('ACTIVE_VIEW_LAYER', None, named)):
        fc = socket.driver_add('default_value')
        fc.mute = True
        fc.driver.type = 'AVERAGE'
        var = fc.driver.variables.new()
        var.type = 'SINGLE_PROP' if owner else 'CONTEXT_PROP'
        target = var.targets[0]
        if owner:
            target.id_type = owner.id_type
            target.id = owner
            root = owner
        else:
            target.context_property = label
            root = C.scene if label == 'ACTIVE_SCENE' else C.view_layer
        target.data_path = path + '[2]'
        assert root.path_resolve(target.data_path) == obj.data.vertices[1].co.z
        assert fc.id_data == mat.node_tree
        reject(label)
        if owner == obj:
            target.id = other
        else:
            target.data_path = unrelated + '[2]'
        assert (other if owner == obj else root).path_resolve(target.data_path) == other.data.vertices[1].co.z
        motion._read(C)
        assert socket.driver_remove('default_value')

    ks = scene.keying_sets.new(idname='MotionPaths', name='Motion Paths')
    for label, owner, path in (('key_object', obj, point), ('key_mesh', obj.data, 'vertices[1].co'),
                               ('key_scene', C.scene, named)):
        p = ks.paths.add(owner, path, index=2)
        assert p.id == owner and p.data_path == path
        reject(label)
        ks.paths.remove(p)
        motion._read(C)
    ks.paths.add(other, point, index=2)
    ks.paths.add(obj, 'location', index=0)
    motion._read(C)
    write = reader.driver_add('location', 2)
    write.mute = True
    write.data_path = 'parent.' + point
    reject('driver_output')
    write.data_path = 'location'
    assert reader.driver_remove('location', 2)
    assert reader.keyframe_insert(data_path='location', index=2, frame=1)
    fc, = channels(reader)
    fc.data_path = 'parent.' + point
    reject('external_action')
    ad = reader.animation_data
    track = ad.nla_tracks.new()
    track.mute = True
    strip = track.strips.new('Read parent', 1, ad.action)
    strip.action_slot = ad.action_slot
    ad.action = None
    reject('external_nla')
    ad.nla_tracks.remove(track)
    motion._read(C)
    return passed


def topology():
    from axismeld import point_motion as motion

    obj = fixture('guards')
    before = snapshot()
    for kind in ('duplicate_corner', 'invalid_corner'):
        # Never expose corrupt geometry to the renderer or convert it to an edit mesh.
        bad = obj.data.copy()
        try:
            bad.loops[3].vertex_index = bad.loops[4].vertex_index if kind == 'duplicate_corner' else 1000
            source = tuple(loop.vertex_index for loop in bad.loops)
            try:
                motion._stage(bad, None, {0})  # A call to bm.from_mesh would fail this test.
            except ValueError:
                pass
            else:
                raise AssertionError(kind)
            assert tuple(loop.vertex_index for loop in bad.loops) == source
        finally:
            bpy.data.meshes.remove(bad, do_unlink=False)
        assert snapshot() == before
        log(kind + '.pass')


def rollback():
    from axismeld import point_motion as motion

    class Fault:
        def __init__(self, i):
            self.old = self.path = f'vertices[{i}].co'
            self.mode = ''

        @property
        def data_path(self):
            return self.path

        @data_path.setter
        def data_path(self, value):
            if value == self.old and self.mode == 'broken_restore':
                raise RuntimeError('restore')
            if self.mode == 'ignore':
                return
            self.path = value
            if self.mode == 'corrupt_neighbor' and value != self.old:
                a.path = 'unexpected'
            if self.mode == 'write_and_raise':
                raise RuntimeError('after write')

    for fault in ('ignore', 'write_and_raise', 'corrupt_neighbor', 'broken_restore'):
        a, b, c = (Fault(i) for i in range(1, 4))
        if fault == 'broken_restore':
            b.mode = fault
            c.mode = 'write_and_raise'
        else:
            c.mode = fault
        curves = {(i, 2): (fc, '') for i, fc in enumerate((a, b, c), 1)}
        commits = []
        try:
            motion._apply_paths({1: 0, 2: 1, 3: 2}, curves, lambda: commits.append(True))
        except (ValueError, RuntimeError) as exc:
            assert bool(getattr(exc, 'rollback_incomplete', False)) == (fault == 'broken_restore')
        else:
            raise AssertionError(fault)
        assert not commits and a.path == a.old and c.path == c.old
        assert (b.path != b.old) == (fault == 'broken_restore')
        log(fault + '.pass')


def recovery_reads():
    from axismeld import point_motion as motion

    class BrokenReader:
        old = 'vertices[3].co'
        path = old
        reads_left = 0

        @property
        def data_path(self):
            if self.reads_left:
                self.reads_left -= 1
                raise RuntimeError('Injected path read failure')
            return self.path

        @data_path.setter
        def data_path(self, path):
            self.path = path

    for failures in (1, 2):
        curve = BrokenReader()

        def rejected():
            assert curve.path == 'vertices[2].co'
            curve.reads_left = failures
            raise RuntimeError('Commit refused')

        try:
            motion._apply_paths({3: 2}, {(3, 1): (curve, '')}, rejected)
        except (ValueError, RuntimeError) as exc:
            assert bool(getattr(exc, 'rollback_incomplete', False)) == (failures == 2)
            if failures == 1:
                assert str(exc) == 'Commit refused'
        else:
            raise AssertionError(failures)
        assert not curve.reads_left and curve.path == curve.old
    log('recovery_reads.pass')


def mode_transition():
    from axismeld import menubar_runtime as menu
    from bpy_extras.view3d_utils import location_3d_to_region_2d

    with view():
        obj = fixture('guards')
        # Exercise both owners with point channels, keeping the object transform curve.
        obj_curve = channels(obj).new('data.vertices[4].co', index=0)
        obj_curve.keyframe_points.insert(1, 0.)
        obj_curve.keyframe_points.insert(10, 1.)
        C.scene.frame_set(1)
        assert bpy.ops.object.editmode_toggle('EXEC_DEFAULT', True) == {'FINISHED'}
        assert bpy.ops.mesh.select_all('EXEC_DEFAULT', True, action='DESELECT') == {'FINISHED'}
    yield from wait()
    with view():
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        bm.verts.ensure_lookup_table()
        p = location_3d_to_region_2d(C.region, C.region_data, C.edit_object.matrix_world @ bm.verts[0].co)
        loc = tuple(round(n) for n in p)
        assert 'FINISHED' in bpy.ops.view3d.select('EXEC_DEFAULT', True, location=loc, deselect_all=True)
        assert [v.index for v in bm.verts if v.select] == [0]
        del bm, obj
        assert bpy.ops.object.editmode_toggle('EXEC_DEFAULT', True) == {'FINISHED'}
    yield from wait()
    with view():
        assert C.mode == 'OBJECT'
        before = snapshot()
        assert [i for i, (_, selected) in enumerate(before['vertices']) if selected] == [0]
        assert len(before['curves']) == 4
        xy = dict(x=C.region.x + C.region.width // 2, y=C.region.y + C.region.height // 2)
        C.window.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
    yield from wait()
    with view():
        token = menu.source_token(C)
        assert menu.run(C, 'command', COMMAND, token) == {'RUNNING_MODAL'}
    yield from wait()
    with view():
        send('RET', xy)
    yield from wait(10)
    with view():
        after = snapshot()
        verify(before, after)
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    with view():
        assert C.mode == 'OBJECT' and snapshot() == before
        log('mode.pass')


def suite():
    print('MOTION017_OUTPUT', OUT, flush=True)
    names = ('related', 'mesh', 'object', 'guards', 'references', 'indirect', 'topology', 'rollback', 'recovery_reads', 'mode')
    selected = os.environ.get('AXISMELD_017_MOTION_CASES', ','.join(names)).split(',')
    assert selected and set(selected) <= set(names), selected
    checks = []
    for kind in selected:
        if kind in ('mesh', 'object'):
            yield from run(kind)
        elif kind == 'mode':
            yield from mode_transition()
        elif kind == 'references':
            yield from references()
        else:
            with view():
                if kind == 'topology':
                    topology()
                elif kind == 'rollback':
                    rollback()
                elif kind == 'recovery_reads':
                    recovery_reads()
                elif kind == 'related':
                    related()
                elif kind == 'indirect':
                    checks.extend(indirect())
                else:
                    checks.extend(guards())
        checks.append(kind)
    (OUT / 'result.json').write_text(json.dumps(dict(passed=checks,
                                                     samples_per_pass=len(FRAMES) if {'mesh', 'object'} & set(selected) else 0)), 'utf8')
    print('AXISMELD_017_MOTION_PASS', flush=True)


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        log('fail', traceback=traceback.format_exc())
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_015_keys import ART, view, wait
    OUT = Path(tempfile.mkdtemp(prefix='motion017-', dir=ART))
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1., persistent=True)
