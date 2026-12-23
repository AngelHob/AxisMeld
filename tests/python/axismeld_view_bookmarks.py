# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise named view bookmarks in a real window, then reopen the fixture in a fresh process."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import traceback


def launch():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    program = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    source = output / 'views.blend'
    for stage in ('save', 'reopen'):
        root = output / stage
        root.mkdir()
        env = isolated_environment(root)
        command = [str(program), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
                   '--window-geometry', '20', '20', '1620', '960']
        if stage == 'reopen':
            command.append(str(source))
        command.extend(['--python-exit-code', '1', '--python', str(Path(__file__).resolve())])
        log = root / 'events.log'
        if os.name == 'nt':
            from axismeld_monitor_runner import run_private
            result = run_private(command, env, log, timeout=120)
            code = result['returncode']
            print(stage, result, flush=True)
        else:
            with log.open('wb') as out:
                code = subprocess.run(command, env=env, stdout=out, stderr=subprocess.STDOUT, timeout=120).returncode
        content = log.read_bytes()
        if code or b'Traceback' in content or ('BOOKMARKS_PASS ' + stage).encode() not in content:
            sys.stdout.buffer.write(content[-3500:])
            raise SystemExit('Failed ' + stage)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if stage == 'save':
            expected = digest
        assert digest == expected, 'Reopen changed the saved fixture'
        print('PASS', stage, digest, flush=True)
    print('AXISMELD_VIEW_BOOKMARKS_PASS', flush=True)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import view_bookmarks as views

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
FILE = ROOT.parent / 'views.blend'
STAGE = ROOT.name
assert __debug__ and not bpy.app.background
assert Path(bpy.utils.user_resource('CONFIG')).resolve() == ROOT / 'user/config'
C.preferences.use_preferences_save = False


def settle(n=7):
    for _ in range(n):
        yield


def override(window, area):
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=window, area=area, region=region)


def popup(window, area, shot, token='', *, menu='VIEW3D_MT_axismeld_view_bookmarks'):
    region = next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width // 2, region.y + region.height // 2
    window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from settle()
    with override(window, area):
        if token:
            assert bpy.ops.view3d.axismeld_view_bookmark('INVOKE_DEFAULT', token=token) == {'RUNNING_MODAL'}
        else:
            result = bpy.ops.wm.call_menu(name=menu)
            assert result in ({'FINISHED'}, {'INTERFACE'})
    yield from settle()
    with C.temp_override(window=window):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / (shot + '.png'))) == {'FINISHED'}
    for value in ('PRESS', 'RELEASE'):
        window.event_simulate(type='ESC', value=value, x=x, y=y)
        yield from settle(3)


def edit(action, token='', name=''):
    assert bpy.ops.view3d.axismeld_view_bookmark(action=action, token=token, name=name) == {'FINISHED'}


def restore(token):
    assert bpy.ops.view3d.axismeld_view_recall(token=token) == {'FINISHED'}


def linked_cameras():
    # Load a direct camera with the same name as the local render camera.
    # A second one comes indirectly from a linked collection.
    path = ROOT / 'camera-library.blend'
    original = C.scene.camera
    group = bpy.data.collections.new('Rig')
    extra = bpy.data.objects.new('RigCam', bpy.data.cameras.new('RigLens'))
    group.objects.link(extra)
    bpy.data.libraries.write(str(path), {original, group})
    digest = hashlib.sha256(path.read_bytes()).digest()
    with bpy.data.libraries.load(str(path), link=True) as (_, library):
        library.objects = [original.name]
        library.collections = [group.name]
    direct, = library.objects
    linked, = library.collections
    indirect, = linked.objects
    C.scene.collection.objects.link(direct)
    C.scene.collection.children.link(linked)
    C.view_layer.update()
    assert direct.name == original.name and direct != original and direct.library
    assert not direct.is_library_indirect and indirect.is_library_indirect
    space = C.space_data
    space.use_local_camera = True
    space.camera = direct
    space.region_3d.view_perspective = 'CAMERA'
    rows = getattr(C.scene, views.BOOKMARKS)
    edit('CREATE', name='Linked')
    token = rows[-1].token
    assert rows[-1].camera == direct
    space.camera = original
    restore(token)
    assert space.camera == direct and C.scene.camera == original
    # A SpaceView3D pointer can itself affect user counts. Test an already
    # active indirect camera without first writing that pointer via Python.
    from types import SimpleNamespace
    proxy = SimpleNamespace(type='VIEW_3D', region_quadviews=(), lock_camera=False,
                            lock_cursor=False, lock_object=None, camera=indirect,
                            lens=space.lens, region_3d=space.region_3d)
    ctx = SimpleNamespace(scene=C.scene, space_data=proxy, view_layer=C.view_layer)
    try:
        views.edit(ctx, 'UPDATE', token=token)
    except views.BookmarkError as error:
        assert str(error) == 'INDIRECT'
    else:
        raise AssertionError('Indirect camera unexpectedly stored')
    assert indirect.is_library_indirect and rows[-1].camera == direct
    assert hashlib.sha256(path.read_bytes()).digest() == digest
    print('VIEW_LINKED_CAMERA_PASS', flush=True)


def suite():
    yield from settle(12)
    window = next(w for w in C.window_manager.windows if not w.parent)
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    assert C.scene.bl_rna.properties[views.BOOKMARKS].is_hidden
    print('VIEW_BUILD', STAGE, bpy.app.binary_path, bpy.app.build_hash, flush=True)
    if STAGE == 'save':
        with override(window, area):
            rows = getattr(C.scene, views.BOOKMARKS)
            assert not rows
            space = C.space_data
            region = space.region_3d
            original = C.scene.camera
            assert original
            region.view_perspective = 'PERSP'
            region.view_distance = 12
            region.view_location = (1, 2, 3)
            space.lens = 65
            edit('CREATE', name='Front')
            first = rows[0].token
            edit('RENAME', first, '透视')
            edit('CREATE', name='Orthographic')
            region.view_perspective = 'ORTHO'
            region.view_distance = 5
            space.lens = 35
            edit('UPDATE', rows[1].token)
            camera = bpy.data.objects.new('Target', bpy.data.cameras.new('Lens'))
            C.scene.collection.objects.link(camera)
            C.view_layer.update()
            space.use_local_camera = True
            space.camera = camera
            region.view_perspective = 'CAMERA'
            region.view_camera_zoom = 23
            region.view_camera_offset = (.125, -.25)
            region.view_camera_roll = .125
            edit('CREATE', name='取景')
            camera.name = 'Renamed'
            camera.data.lens = 81
            camera.location.x = 9
            restore(first)
            assert space.use_local_camera and space.camera == camera
            assert C.scene.camera == original
            space.use_local_camera = False
            assert space.camera == original
        for language in ('en_US', 'zh_HANS'):
            C.preferences.view.language = language
            C.preferences.view.use_translate_interface = True
            yield from settle()
            yield from popup(window, area, 'view-' + language, menu='VIEW3D_MT_view')
            yield from popup(window, area, 'menu-' + language)
            yield from popup(window, area, 'edit-' + language, first)
        with override(window, area):
            assert bpy.ops.wm.save_as_mainfile(filepath=str(FILE)) == {'FINISHED'}
        return

    assert Path(bpy.data.filepath).resolve() == FILE
    with override(window, area):
        rows = getattr(C.scene, views.BOOKMARKS)
        assert [row.title for row in rows] == ['透视', 'Orthographic', '取景']
        first, second, third = [item.token for item in rows]
        assert bpy.ops.ed.undo_push(message='Bookmark fixture') == {'FINISHED'}
        assert bpy.ops.view3d.axismeld_view_bookmark('EXEC_DEFAULT', True, action='DELETE', token=third) == {'FINISHED'}
        assert len(getattr(C.scene, views.BOOKMARKS)) == 2
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from settle()
    with override(window, area):
        rows = getattr(C.scene, views.BOOKMARKS)
        camera = bpy.data.objects['Renamed']
        original = C.scene.camera
        assert original and original != camera and rows[2].camera == camera
        space = C.space_data
        region = space.region_3d
        selected = set(C.selected_objects)
        restore(second)
        assert region.view_perspective == 'ORTHO' and space.lens == 35 and region.view_distance == 5
        restore(first)
        assert region.view_perspective == 'PERSP' and space.lens == 65 and region.view_distance == 12
        assert tuple(region.view_location) == (1, 2, 3)
        space.lock_camera = True
        assert not bpy.ops.view3d.axismeld_view_recall.poll()
        assert bpy.ops.view3d.axismeld_view_bookmark(action='UPDATE', token=third) == {'CANCELLED'}
        space.lock_camera = False
        region.view_camera_zoom = 0
        region.view_camera_offset = (0, 0)
        region.view_camera_roll = 0
        restore(third)
        assert C.scene.camera == original and space.camera == camera and space.use_local_camera
        assert region.view_perspective == 'CAMERA' and region.view_camera_zoom == 23
        assert tuple(region.view_camera_offset) == (.125, -.25) and region.view_camera_roll == .125
        assert camera.data.lens == 81 and camera.location.x == 9 and selected == set(C.selected_objects)
        restore(first)
        space.use_local_camera = False
        bpy.data.objects.remove(camera, do_unlink=True)
        replacement = bpy.data.objects.new('Renamed', bpy.data.cameras.new('Replacement'))
        C.scene.collection.objects.link(replacement)
        C.view_layer.update()
        assert rows[2].camera is None
        assert bpy.ops.view3d.axismeld_view_recall(token=third) == {'CANCELLED'}
        assert region.view_perspective == 'PERSP' and space.camera == C.scene.camera == original
        assert not space.use_local_camera
        edit('DELETE', third)
        assert len(rows) == 2
        print('VIEW_UNDO_STALE_CAMERA_PASS', flush=True)

        # Undo inside mesh edit mode must restore the scene entry and keep component selection.
        import bmesh
        cube = bpy.data.objects['Cube']
        C.view_layer.objects.active = cube
        cube.select_set(True)
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        if tuple(C.tool_settings.mesh_select_mode) != (True, False, False):
            assert bpy.ops.mesh.select_mode(type='VERT') == {'FINISHED'}
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        mesh = bmesh.from_edit_mesh(cube.data)
        mesh.verts.ensure_lookup_table()
        mesh.verts[0].select_set(True)
        bmesh.update_edit_mesh(cube.data, loop_triangles=False, destructive=False)
        assert bpy.ops.ed.undo_push(message='Bookmark edit selection') == {'FINISHED'}
        assert bpy.ops.view3d.axismeld_view_bookmark('EXEC_DEFAULT', True, action='DELETE', token=first) == {'FINISHED'}
        assert [item.token for item in getattr(C.scene, views.BOOKMARKS)] == [second]
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from settle()
    with override(window, area):
        assert C.mode == 'EDIT_MESH'
        assert [item.token for item in getattr(C.scene, views.BOOKMARKS)] == [first, second]
        mesh = bmesh.from_edit_mesh(C.edit_object.data)
        assert [i for i, v in enumerate(mesh.verts) if v.select] == [0]
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        print('VIEW_EDIT_UNDO_SELECTION_PASS', flush=True)
        linked_cameras()


steps = suite()


def tick():
    try:
        next(steps)
        return .03
    except StopIteration:
        print('BOOKMARKS_PASS', STAGE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.6)
