# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise timeline bookmarks, selection sets and protected rig channels on a Tide07 copy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys


SHOT = 'shots/Tide07.blend'
LIBRARY = 'assets/Tide07.blend'
REVIEW = 'shots/Reviewed.blend'
FRAMES = (1, 42, 43, 70, 96, 102, 103, 105, 122, 144)
FLIGHT = 'Tide07 • flight'
BOOKMARK = (43, 102, '取样验收')
SET_NAME = 'Tide07 联合验收'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False),
                    encoding='utf-8')


def inventory(root):
    """Refuse symlinks, junctions and special files before copying a project."""
    files = {}
    for path in sorted(root.rglob('*')):
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f'Unsupported link in project: {path}')
        if stat.S_ISREG(info.st_mode):
            files[path.relative_to(root).as_posix()] = digest(path)
        elif not stat.S_ISDIR(info.st_mode):
            raise ValueError(f'Unsupported project entry: {path}')
    return files


def launch():
    script = Path(__file__).resolve()
    helpers = script.parent if (script.parent / 'axismeld_test_environment.py').is_file() else Path.cwd() / 'tests/python'
    sys.path.insert(0, str(helpers))
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, required=True, help='Original Tide07 project directory')
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='New directory outside the source project')
    args = parser.parse_args()
    source = args.project.resolve(strict=True)
    binary = args.blender.resolve(strict=True)
    output = args.output.resolve()
    # Check the literal path too, before resolving an existing junction inside the source tree.
    requested = Path(os.path.abspath(args.output))
    if output.is_relative_to(source) or requested.is_relative_to(Path(os.path.abspath(args.project))):
        parser.error('Output must be outside the source project')
    if output.exists() or args.output.is_symlink():
        parser.error('Output must be a new directory')
    if not binary.is_file() or not source.is_dir():
        parser.error('Expected an executable and a project directory')
    before = inventory(source)
    if not {SHOT, LIBRARY, 'textures/HullMark.png'} <= before.keys() or (source / REVIEW).exists():
        parser.error('Expected an unmodified Tide07 project without an existing Reviewed.blend')

    output.mkdir(parents=True, exist_ok=False)
    write_json(output / 'source-before.json', before)
    project = output / 'project'
    log = output / 'events.log'
    evidence = output / 'evidence.json'
    command = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '4', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    result = dict(command=command, binarySha256=digest(binary), scriptSha256=digest(script), sourceFiles=len(before),
                  sourceShotSha256=before[SHOT], sourceLibrarySha256=before[LIBRARY], passed=False)
    try:
        shutil.copytree(source, project, symlinks=True)
        if inventory(project) != before:
            raise RuntimeError('The project copy does not match the source')
        with log.open('xb') as stream:
            run = subprocess.run(command, env=isolated_environment(output), cwd=output,
                                 stdout=stream, stderr=subprocess.STDOUT, timeout=180)
        result['returncode'] = run.returncode
    finally:
        after = inventory(source)
        write_json(output / 'source-after.json', after)
        copies = inventory(project)
        result['sourceUnchanged'] = before == after
        result['cloneUnchanged'] = all(copies.get(name) == value for name, value in before.items())
        result['newFiles'] = sorted(copies.keys() - before.keys())
        text = log.read_bytes() if log.exists() else b''
        sys.stdout.buffer.write(text)
        if evidence.is_file():
            result['checks'] = json.loads(evidence.read_text(encoding='utf-8'))
        lines = text.decode('utf8', errors='replace').rstrip().splitlines()
        result['normalExit'] = bool(lines and lines[-1] == 'Blender quit' and 'TIDE_PANELS_PASS' in lines[:-1])
        result['exitMemoryWarnings'] = [line for line in lines if 'not freed memory blocks' in line.lower()]
        result['inputsUnchanged'] = result['binarySha256'] == digest(binary) and result['scriptSha256'] == digest(script)
        result['passed'] = (result.get('returncode') == 0 and result['normalExit'] and result['inputsUnchanged'] and
                            not result['exitMemoryWarnings'] and b'Traceback' not in text and b'Error: Python' not in text and
                            result['sourceUnchanged'] and result['cloneUnchanged'] and result['newFiles'] == [REVIEW]
                            and 'checks' in result and result['checks']['reviewSha256'] == copies[REVIEW])
        write_json(output / 'result.json', result)
        print('TIDE_PANELS_RESULT', output / 'result.json', result['passed'])
    if not result['passed']:
        raise SystemExit(1)


if not __debug__:
    raise SystemExit('Run without Python optimization')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import channel_actions, menubar_runtime, quick_sets, time_bookmarks
from bl_ui import space_time
from bpy_extras.anim_utils import action_get_channelbag_for_slot


C = bpy.context
D = bpy.data
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
PROJECT = ROOT / 'project'


def check_runtime():
    assert bpy.app.background and not bpy.app.online_access and not D.filepath
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    runtime = Path(bpy.app.binary_path).resolve().parent
    modules = channel_actions, menubar_runtime, quick_sets, time_bookmarks, space_time
    paths = {module.__name__: Path(module.__file__).resolve(strict=True) for module in modules}
    assert all(path.is_relative_to(runtime) for path in paths.values()), paths
    C.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    return {name: digest(path) for name, path in paths.items()}


def open_copy(name):
    path = PROJECT / name
    assert name in (SHOT, REVIEW) and path.resolve(strict=True) == path
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert Path(D.filepath).resolve() == path
    library, = D.libraries
    assert not library.is_missing and library.filepath.startswith('//')
    assert Path(bpy.path.abspath(library.filepath)).resolve(strict=True) == PROJECT / LIBRARY
    assert D.objects[FLIGHT].instance_collection.library == library
    for image in D.images:
        if image.source == 'FILE' and image.filepath:
            file = Path(bpy.path.abspath(image.filepath, library=image.library)).resolve(strict=True)
            assert file.is_relative_to(PROJECT) and file.is_file(), file
    scene = C.scene
    assert (scene.render.fps, scene.frame_start, scene.frame_end) == (24, 1, 144)
    print('TIDE_LOAD', name, flush=True)


def identity(item):
    return (item.name, item.library.filepath if item.library else '') if item else None


def matrix(value):
    return [round(number, 6) for row in value for number in row]


def sampled_poses(scene):
    time = scene.frame_current, scene.frame_subframe
    rig = D.objects['RIG_Sub']
    assert rig.library == D.libraries[0] and len(rig.pose.bones) == 7
    samples = {}
    for frame in FRAMES:
        scene.frame_set(frame)
        depsgraph = C.evaluated_depsgraph_get()
        assert scene.camera.name[0] == ('A' if frame < 43 else 'B' if frame < 103 else 'C')
        # Copy each RNA value immediately. Iteration invalidates instance wrappers.
        rows = [(item.object.name, matrix(item.matrix_world)) for item in depsgraph.object_instances
                if item.is_instance and item.parent and item.parent.name == FLIGHT]
        instances = dict(rows)
        assert len(rows) == len(instances) == 171, (frame, len(rows), len(instances))
        samples[frame] = {
            'camera': identity(scene.camera),
            'instances': instances,
            'world': {obj.name: matrix(obj.evaluated_get(depsgraph).matrix_world) for obj in scene.objects},
            'bones': {bone.name: matrix(bone.matrix) for bone in rig.evaluated_get(depsgraph).pose.bones},
        }
    scene.frame_set(time[0], subframe=time[1])
    assert samples[96]['bones']['Finger.A'] != samples[105]['bones']['Finger.A']
    assert len({tuple(item['bones']['Rotor.L']) for item in samples.values()}) == len(samples)
    return samples


def object_state(obj):
    data = obj.animation_data
    binding = None
    if data:
        binding = {
            'action': identity(data.action),
            'slot': data.action_slot_handle,
            'drivers': [(d.data_path, d.array_index, d.driver.expression) for d in data.drivers],
            'nla': [(track.name, [(strip.name, identity(strip.action), strip.frame_start, strip.frame_end)
                                 for strip in track.strips]) for track in data.nla_tracks],
        }
    return {
        'object': identity(obj), 'type': obj.type, 'data': identity(obj.data),
        'parent': identity(obj.parent), 'bone': obj.parent_bone, 'instance': identity(obj.instance_collection),
        'collections': sorted(identity(c) for c in obj.users_collection),
        'hidden': (obj.hide_render, obj.hide_viewport),
        'modifiers': [(m.name, m.type) for m in obj.modifiers],
        'constraints': [(c.name, c.type, c.mute) for c in obj.constraints],
        'materials': [identity(slot.material) for slot in obj.material_slots],
        'binding': binding,
    }


def curve_state(curve):
    return {
        'channel': (curve.data_path, curve.array_index, curve.group.name if curve.group else ''),
        'flags': (curve.lock, curve.mute),
        'keys': [(tuple(k.co), tuple(k.handle_left), tuple(k.handle_right), k.interpolation, k.type,
                  k.handle_left_type, k.handle_right_type) for k in curve.keyframe_points],
        'sampled': [tuple(point.co) for point in curve.sampled_points],
        'modifiers': [(m.type, m.mute) for m in curve.modifiers],
    }


def snapshot():
    scene = C.scene
    samples = sampled_poses(scene)
    actions = []
    for action in sorted(D.actions, key=lambda item: item.name_full):
        for slot in action.slots:
            bag = action_get_channelbag_for_slot(action, slot)
            curves = [curve_state(fc) for fc in bag.fcurves] if bag else []
            actions.append((identity(action), slot.identifier, curves))
    return {
        'objects': [object_state(obj) for obj in sorted(D.objects, key=lambda item: item.name_full)],
        'animation': actions,
        'samples': samples,
        'markers': [(m.name, m.frame, m.select, identity(m.camera)) for m in scene.timeline_markers],
        'links': sorted((lib.name, lib.filepath) for lib in D.libraries),
        'textures': sorted((identity(image), image.filepath) for image in D.images if image.source == 'FILE'),
        'timeline': (scene.frame_current, scene.frame_subframe, identity(scene.camera), scene.frame_start,
                     scene.frame_end, scene.render.fps, scene.use_preview_range, scene.frame_preview_start,
                     scene.frame_preview_end),
    }


def editor(kind):
    area = next(a for a in C.screen.areas if a.ui_type == kind)
    return C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW'))


def select(names, active):
    for obj in C.view_layer.objects:
        if obj.select_get() != (obj.name in names):
            obj.select_set(obj.name in names)
    C.view_layer.objects.active = D.objects[active] if active else None


def check_set(names, token=None):
    with editor('VIEW_3D'):
        original = {obj.name for obj in C.view_layer.objects if obj.select_get()}
        active = C.active_object.name if C.active_object else None
        source = menubar_runtime.source_token(C)
        if not token:
            assert set(names) <= {obj.name for obj in C.selectable_objects if quick_sets.writable(obj)}
            select(names, names[0])
            assert bpy.ops.object.axismeld_quick_set(action='CREATE', name=SET_NAME, source=source) == {'FINISHED'}
            token = next(row[0] for row in quick_sets.rows(C.scene) if row[1] == SET_NAME)
        select([], None)
        assert bpy.ops.object.axismeld_quick_set(action='SELECT', token=token, source=source) == {'FINISHED'}
        assert {obj.name for obj in C.selected_objects} == set(names) and C.active_object.name == names[0]
        select(original, active)
        return token


def check_bookmark(create):
    # The background process has no mouse. Seed only the editor's transient
    # selection and layout flag, and exercise the installed operators.
    scene = C.scene
    time = scene.frame_current, scene.frame_subframe
    workspace = C.workspace
    key = 'axismeld_maya_layout'
    previous = workspace.get(key)
    workspace[key] = 1
    start, end, label = BOOKMARK
    try:
        with editor('TIMELINE'):
            if create:
                owner = space_time._time_owner(C)
                space_time._time_ranges[owner] = (start, end)
                try:
                    assert bpy.ops.action.axismeld_add_bookmark(name=label) == {'FINISHED'}
                finally:
                    space_time._time_ranges.pop(owner, None)
            assert time_bookmarks.intervals(scene) == [BOOKMARK]
            scene.frame_set(1)
            assert bpy.ops.action.axismeld_jump_bookmark(direction='NEXT') == {'FINISHED'}
            assert scene.frame_current == start
            state = space_time.ACTION_OT_axismeld_preview_range._state
            before = state(scene)
            result = bpy.ops.action.axismeld_frame_bookmark(
                start=start, end=end, name=label, owner=str(scene.session_uid))
            assert result == {'FINISHED'} and state(scene) == (True, start, end)
            assert bpy.ops.action.axismeld_before_selection() == {'FINISHED'}
            assert state(scene) == before
    finally:
        scene.frame_set(time[0], subframe=time[1])
        if previous is None:
            del workspace[key]
        else:
            workspace[key] = previous


def check_linked_rig():
    bones = list(D.objects['RIG_Sub'].pose.bones)

    def channels():
        return [(channel_actions.snapshot(bone, 1023), tuple(bone.lock_location)) for bone in bones]

    original = channels()
    for op in ('RESET', 'LOCK', 'KEY', 'PASTE'):
        result = channel_actions.apply(bones, op, {('location', 0): 5}, frame=96, options=set())
        assert not result.changed and result.skipped == len(bones), (op, result)
        assert channels() == original
    print('TIDE_LINKED_RIG_PROTECTED', len(bones), flush=True)


def suite():
    modules = check_runtime()
    open_copy(SHOT)
    baseline = snapshot()
    write_json(ROOT / 'baseline.json', baseline)
    assert [m[1] for m in baseline['markers']] == [1, 43, 103] and all(m[3] for m in baseline['markers'])
    curves = [curve for _, _, bag in baseline['animation'] for curve in bag]
    key_count = sum(len(curve['keys']) for curve in curves)
    assert len(baseline['objects']) == 525 and len(baseline['animation']) == 9
    assert len(curves) == 39 and key_count == 283
    check_linked_rig()
    names = (FLIGHT, 'Specimen • lantern', C.scene.camera.name)
    token = check_set(names)
    check_bookmark(create=True)
    target = PROJECT / REVIEW
    assert target.resolve() == target and not target.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(target), relative_remap=True) == {'FINISHED'}

    # Reacquire every RNA reference after reopening.
    open_copy(REVIEW)
    check_linked_rig()
    check_set(names, token)
    check_bookmark(create=False)
    after = snapshot()
    write_json(ROOT / 'reopened.json', after)
    assert after['markers'].pop() == ('[AM+60f] 取样验收', 43, False, None)
    differences = [key for key, value in baseline.items() if after[key] != value]
    assert not differences, differences
    samples = after['samples']
    write_json(ROOT / 'evidence.json', {
        'moduleHashes': modules, 'reviewSha256': digest(target), 'members': names, 'bookmark': BOOKMARK,
        'compared': list(after), 'objects': len(after['objects']), 'markers': len(after['markers']),
        'sampleFrames': list(samples), 'instancesPerFrame': 171, 'actionSlots': len(after['animation']),
        'uniqueInstancesPerFrame': {frame: len(sample['instances']) for frame, sample in samples.items()},
        'curves': len(curves), 'keys': key_count,
        'rigUniqueSamples': {name: len({tuple(f['bones'][name]) for f in samples.values()})
                             for name in samples[1]['bones']},
    })
    print('TIDE_PANELS_PASS', flush=True)


suite()
