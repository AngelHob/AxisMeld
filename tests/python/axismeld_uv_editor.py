# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the installed UV editor on real meshes, then reopen and optionally click its tools."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import traceback


SCRIPT = Path(__file__).resolve()
SOURCES = ('startup/uv_axismeld.py', 'modules/axismeld/workflows/uv.py', 'startup/bl_ui/space_axismeld_menubar.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False), encoding='utf8')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def launch():
    sys.path.insert(0, str(SCRIPT.parent))
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--click', action='store_true', help='Test the floating UV editor at 100%% UI scale')
    parser.add_argument('--keys', action='store_true', help='Replay UV shortcuts and marking menus')
    parser.add_argument('--menu', action='store_true', help='Test Modeling > UV and 3D brushes')
    parser.add_argument('--gpu-backend', choices=('opengl', 'vulkan', 'metal'))
    args = parser.parse_args()
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    if root.exists() or root.is_relative_to(exe.parent) or args.output.is_symlink():
        parser.error('Use a fresh output directory outside the install')
    root.mkdir(parents=True)
    startup = None
    if sys.platform == 'win32':
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
    report = dict(passed=False, binary=digest(exe), script=digest(SCRIPT), stages={})
    try:
        stages = ['create', 'reopen']
        if args.menu:
            stages.append('menu')
        if args.keys:
            stages.append('keys')
        if args.click:
            stages.append('click')
        for stage in stages:
            work = root / stage
            work.mkdir()
            flags = ['--background', '--factory-startup', '--threads', '4']
            if stage in {'menu', 'keys', 'click'}:
                flags = ['--enable-event-simulate', '--no-window-focus', '--window-border',
                         '--window-geometry', '25', '25', '1440', '960']
                if args.gpu_backend:
                    flags.extend(['--gpu-backend', args.gpu_backend])
            command = [str(exe), '--offline-mode', '--disable-autoexec', *flags,
                       '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage]
            log = work / 'events.log'
            with log.open('xb') as output:
                result = subprocess.run(command, cwd=work, env=isolated_environment(work), startupinfo=startup,
                                        stdout=output, stderr=subprocess.STDOUT, timeout=360)
            data = log.read_bytes()
            sys.stdout.buffer.write(data)
            assert result.returncode == 0 and data.rstrip().endswith(b'Blender quit'), log
            assert not any(w in data.lower() for w in (b'traceback', b'error: python', b'not freed memory blocks')), log
            assert ('UV_EDITOR_PASS ' + stage).encode() in data, log
            report['stages'][stage] = read(work / 'checks.json')
        assert report['binary'] == digest(exe) and report['script'] == digest(SCRIPT)
        created = report['stages']['create']
        assert all(stage['modules'] == created['modules'] for stage in report['stages'].values())
        assert created['blend'] == report['stages']['reopen']['blend'] == digest(root / 'uv.blend')
        report['passed'] = True
    finally:
        write(root / 'result.json', report)
        print('UV_EDITOR_RESULT', root / 'result.json', report['passed'])


if not __debug__:
    raise SystemExit('Run without Python optimization')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
import uv_axismeld as ui
from axismeld import uv_editor
from axismeld.uv_editor import actions, brush, buttons, display, isolate, sets
from axismeld.uv_editor.geometry import maps as edit_maps, selected_shells
from axismeld.workflows import uv
from bl_ui import space_axismeld_menubar as menubar_ui


C = bpy.context
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
BLEND = WORK.parent / 'uv.blend'
STAGE = sys.argv[sys.argv.index('--') + 1]
REPORT = dict(modules={})
DONE = {'FINISHED'}


def preflight():
    assert not bpy.app.online_access and not bpy.data.filepath and STAGE == WORK.name
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(WORK)
    assert Path(bpy.app.tempdir).resolve().is_relative_to(WORK)
    install = Path(bpy.app.binary_path).resolve().parent
    for module, relative in zip((ui, uv, menubar_ui), SOURCES, strict=True):
        path = Path(module.__file__).resolve(strict=True)
        source = SCRIPT.parents[2] / 'scripts' / relative
        assert path.is_relative_to(install) and path.read_text(encoding='utf8') == source.read_text(encoding='utf8')
        REPORT['modules'][relative] = digest(path)
    package = Path(uv_editor.__file__).parent.resolve()
    src = SCRIPT.parents[2] / 'scripts/modules/axismeld/uv_editor'
    assert package.is_relative_to(install)
    assert {p.name for p in package.glob('*.py')} == {p.name for p in src.glob('*.py')}
    for path in src.glob('*.py'):
        installed = package / path.name
        assert installed.read_text(encoding='utf8') == path.read_text(encoding='utf8')
        REPORT['modules']['uv_editor/' + path.name] = digest(installed)
    routes = (buttons.NATIVE, buttons.TOOLS, actions.COMMANDS, actions.VIEWS, brush.TOOLS, sets.ACTIONS)
    assert set(uv.TOOLKIT_ACTIONS) == set().union(*routes)
    assert sum(map(len, routes)) == len(uv.TOOLKIT_ACTIONS)
    for op_name, props in buttons.NATIVE.values():
        module, name = op_name.split('.')
        rna = getattr(getattr(bpy.ops, module), name).get_rna_type()
        assert props.keys() <= set(rna.properties.keys()), (op_name, props)
    REPORT['toolkit'] = len(uv.TOOLKIT_ACTIONS)
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = False


def passed():
    write(WORK / 'checks.json', REPORT)
    print('UV_EDITOR_PASS', STAGE, flush=True)


def editor(window, area):
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=window, area=area, region=region)


def fixture():
    # Two faces share edge 1-4. The third is a disconnected shell.
    assert bpy.ops.object.select_all(action='DESELECT') == DONE
    data = bpy.data.meshes.new('UV fixture')
    coords = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (0, 1, 0), (1, 1, 0), (2, 1, 0),
              (4, 0, 0), (5, 0, 0), (5, 1, 0), (4, 1, 0)]
    data.from_pydata(coords, [], [(0, 1, 4, 3), (1, 2, 5, 4), (6, 7, 8, 9)])
    data.update()
    data.uv_layers.new(name='Game UV')
    data.uv_layers.new(name='Baked')
    data.uv_layers.active_index = 0
    for loop in data.loops:
        x, y, _ = coords[loop.vertex_index]
        data.uv_layers[0].uv[loop.index].vector = (.08 + .16 * x, .14 + .21 * y)
        data.uv_layers[1].uv[loop.index].vector = (.2 + .09 * x, .23 + .11 * y)
    obj = bpy.data.objects.new('UV fixture', data)
    obj.location = (1, -2, 3)
    C.scene.collection.objects.link(obj)
    C.view_layer.objects.active = obj
    obj.select_set(True)
    ts = C.tool_settings
    ts.use_uv_select_sync = ts.use_uv_select_island = False
    ts.uv_select_mode = 'VERTEX'
    ts.uv_sticky_select_mode = 'SHARED_LOCATION'
    return obj


def edit():
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    assert bpy.ops.uv.select_all(action='DESELECT') == DONE


def mesh():
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    bm.faces.ensure_lookup_table()
    return bm


def flush():
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def select(*faces, points=(), edge=False):
    C.tool_settings.uv_select_mode = 'EDGE' if edge else 'VERTEX'
    bm = mesh()
    for i, face in enumerate(bm.faces):
        face.uv_select = i in faces
        for j, loop in enumerate(face.loops):
            loop.uv_select_vert = i in faces or (i, j) in points or (edge and loop.vert.index in {1, 4})
            loop.uv_select_edge = i in faces or (edge and {loop.vert.index, loop.link_loop_next.vert.index} == {1, 4})
    flush()


def selected():
    bm = mesh()
    return [sum(loop.uv_select_vert for loop in face.loops) for face in bm.faces]


def coords(name='Game UV'):
    bm = mesh()
    layer = bm.loops.layers.uv[name]
    return [tuple(loop[layer].uv) for face in bm.faces for loop in face.loops]


def reset(points):
    bm = mesh()
    layer = bm.loops.layers.uv.active
    for loop, point in zip((loop for f in bm.faces for loop in f.loops), points, strict=True):
        loop[layer].uv = point
    flush()


def action(key, *, expected=DONE, **kwargs):
    _, _, _, identifier, props = uv.EDITOR_ACTIONS[key]
    owner, name = identifier.split('.')
    op = getattr(getattr(bpy.ops, owner), name)
    args = {k: set(v) if k == 'delimit' else v for k, v in props.items()}
    assert op.poll() and op('EXEC_REGION_WIN', **args, **kwargs) == expected, key
    REPORT.setdefault('actions', []).append(key)


def seams():
    bm = mesh()
    return [sorted(v.index for v in e.verts) for e in bm.edges if e.seam]


def cut_and_sew(base):
    select(edge=True)
    action('mark')
    assert seams() == [[1, 4]] and coords() == base
    select(points=[(0, 0)])
    action('bounded')
    assert selected() == [4, 0, 0]
    select(points=[(0, 0)])
    action('shell')
    assert selected() == [4, 4, 0]
    select(edge=True)
    action('clear')
    assert not seams() and coords() == base
    action('mark')
    action('cut', UV_OT_rip={'location': (.15, .22)}, TRANSFORM_OT_translate={'value': (.03, 0, 0)})
    split = coords()
    assert split[1] != split[4] and split[2] != split[7] and split[8:] == base[8:]
    select(edge=True)
    action('stitch')
    joined = coords()
    assert joined[1] == joined[4] and joined[2] == joined[7] and joined[8:] == base[8:]
    assert not seams()
    reset(base[:8] + base[:4])
    select()
    action('overlap')
    assert selected()[::2] == [4, 4]
    reset(base)


def area(points):
    return abs(sum(a * d - b * c for (a, b), (c, d) in zip(points, points[1:] + points[:1]))) / 2


def unwrap_and_align(base):
    select(0, 1)
    action('pin')
    select()
    action('pinned')
    assert selected() == [4, 4, 0]
    action('unpin')
    bm = mesh()
    assert not any(loop[bm.loops.layers.uv.active].pin_uv for f in bm.faces for loop in f.loops)
    for key in ('angle', 'conformal', 'stretch', 'smart'):
        reset(base)
        select(0, 1)
        action(key)
        result = coords()
        assert result != base and result[8:] == base[8:]
        assert all(area(result[i:i + 4]) > .01 for i in (0, 4))
    for axis, keys in enumerate((('left', 'mean_u', 'right'), ('bottom', 'mean_v', 'top'))):
        values = [p[axis] for p in base[8:11]]
        for key, target in zip(keys, (min(values), sum(values) / 3, max(values))):
            reset(base)
            select(points=[(2, i) for i in range(3)])
            action(key)
            result = coords()
            assert result[:8] == base[:8] and result[-1] == base[-1]
            for i in range(8, 11):
                assert abs(result[i][axis] - target) < 1e-6 and result[i][1 - axis] == base[i][1 - axis]
    reset(base)
    action('straight')
    assert area(coords()[8:11]) < 1e-6 and coords()[8:11] != base[8:11]
    reset(base[:8] + [(.5 + .8 * u - .6 * v, .6 * u + .8 * v) for u, v in base[8:]])
    select(2)
    action('orient')
    result = coords()
    assert result[:8] == base[:8] and min(abs(a - b) for a, b in zip(result[8], result[9])) < 1e-5
    reset(base[:8] + [(u * .5, v * .5) for u, v in base[8:]])
    select(0, 1, 2)
    action('average')
    result = coords()
    assert abs(area(result[:4]) - area(result[8:])) < 1e-5
    reset(base)


def gap(points, size):
    # The fixture has two rectangular shells, so one axis separates their extents.
    distances = []
    for axis in range(2):
        a, b = [p[axis] for p in points[:8]], [p[axis] for p in points[8:]]
        distances.extend((min(a) - max(b), min(b) - max(a)))
    return max(distances) * size


def tool(key, value=0, expected=DONE):
    if key in buttons.NATIVE:
        name, options = buttons.NATIVE[key]
        owner, method = name.split('.')
        op = getattr(getattr(bpy.ops, owner), method)
    elif key in sets.ACTIONS:
        op = bpy.ops.axismeld.uv_sets
        options = {'action': key, 'value': value}
    else:
        assert key in actions.VIEWS or key in actions.COMMANDS
        op = bpy.ops.axismeld.uv_view if key in actions.VIEWS else bpy.ops.axismeld.uv_command
        options = {'action': key, 'value': value}
    assert op.poll(), key
    result = op('EXEC_REGION_WIN', **options)
    assert result == expected, (key, expected, result)
    REPORT.setdefault('tools', []).append(key)


def shell_count():
    m = edit_maps(C)[0]
    return len(m.shells)


def selection_checks(base):
    ts = C.tool_settings
    for key in uv.MASKS:
        tool(key)
        assert buttons.active_mask(ts) == key
    tool('uv')
    select(points=((0, 0),))
    tool('uv')
    assert selected() == [1, 0, 0]
    select(0)
    tool('to_faces')
    assert selected() == [4, 4, 0]
    select(0)
    tool('contained')
    assert selected() == [4, 0, 0]
    for key, counts in (('boundary', [3, 3, 4]), ('to_border', [3, 3, 0]), ('to_perimeter', [4, 1, 0])):
        select(0)
        tool(key)
        bm = mesh()
        assert [sum(l.uv_select_edge for l in f.loops) for f in bm.faces] == counts
    for key, counts in (('loop_grow', [1, 1, 0]), ('loop_shrink', [0, 0, 0]),
                        ('to_loop', [1, 1, 0]), ('to_ring', [2, 0, 0])):
        select()
        ts.uv_select_mode = 'EDGE'
        bm = mesh()
        l = bm.faces[0].loops[0]
        l.uv_select_edge = l.uv_select_vert = l.link_loop_next.uv_select_vert = True
        flush()
        tool(key)
        assert [sum(l.uv_select_edge for l in f.loops) for f in bm.faces] == counts
    fields = C.window_manager.axismeld_uv_fields
    for constraint, expected in (('SHELL', [4, 4, 0]), ('FRONT', [4, 0, 0]), ('BACK', [0, 0, 0]),
                                 ('BORDER', [4, 0, 0]), ('GEOMETRY', [4, 0, 0])):
        select(0)
        fields.limit = constraint
        tool('constraint')
        assert selected() == expected
    fields.limit = 'OFF'
    reset(base[:8] + base[:4])
    select()
    tool('nonoverlap')
    assert selected() == [0, 4, 0]
    reset(base)
    select(0, 1)
    action('pin')
    tool('invert_pin')
    action('pin')
    select()
    tool('unpin_all')
    bm = mesh()
    assert not any(l[bm.loops.layers.uv.active].pin_uv for f in bm.faces for l in f.loops)
    for sync in (False, True):
        if sync:
            tool('vertex')
            tool('face')
            m = edit_maps(C)[0]
            m.select(faces=m.faces[:2])
        else:
            select(0, 1)
        tool('isolate')
        assert isolate.active(C) and shell_count() == 1
        tool('clear_isolate')
        assert not isolate.active(C) and shell_count() == 2
        tool('remove_isolate')
        assert shell_count() == 1
        tool('clear_isolate')
    ts.use_uv_select_sync = False
    ts.mesh_select_mode = (True, False, False)
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    select(0, 1)
    assert coords() == base


def conversion_checks(base):
    ts = C.tool_settings
    fields = C.window_manager.axismeld_uv_fields
    select(0)
    tool('to_vertices')
    assert not ts.use_uv_select_sync and selected() == [4, 2, 0]
    tool('vertex')
    m = edit_maps(C)[0]
    m.select(faces=m.faces[:1])
    tool('to_vertices')
    assert ts.use_uv_select_sync and [v.index for v in mesh().verts if v.select] == [0, 1, 3, 4]
    tool('to_uv')
    assert ts.use_uv_select_sync and selected() == [4, 2, 0] and len(edit_maps(C)[0].faces) == 3
    m = edit_maps(C)[0]
    m.select(faces=m.faces[:2])
    tool('vertex_perimeter')
    assert sum(v.select for v in mesh().verts) == 6
    tool('uv_perimeter')
    assert selected() == [4, 4, 0]
    tool('uv')
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    select(points=((0, 0), (0, 1)))
    tool('to_edges')
    bm = mesh()
    assert [sum(l.uv_select_edge for l in f.loops) for f in bm.faces] == [3, 2, 0]
    select(points=((0, 0), (0, 1)))
    tool('contained_edges')
    assert selected() == [2, 0, 0]
    tool('uv_loop')
    assert ts.uv_select_mode == 'VERTEX' and selected() == [2, 2, 0]
    select(edge=True)
    tool('direct_faces')
    assert selected() == [4, 4, 0]
    tool('face_perimeter')
    assert selected() == [4, 4, 0]
    tool('face_path')
    assert selected() == [4, 4, 0]
    select(0, 2)
    tool('face_path', 0, {'CANCELLED'})
    assert selected() == [4, 0, 4] and ts.uv_select_mode == 'VERTEX'
    select(points=((0, 0),))
    tool('symmetry_select', 0, {'CANCELLED'})
    fields.symmetry = 'U'
    fields.region_u = (0, .48)
    tool('symmetry_select')
    assert selected() == [1, 1, 0] and mesh().faces[1].loops[1].uv_select_vert
    fields.symmetry = 'V'
    fields.region_v = (0, .49)
    tool('symmetry_select')
    assert selected() == [2, 2, 0] and coords() == base
    fields.symmetry = 'OFF'
    fields.region_u = fields.region_v = (0, 1)


def selection_modes(base):
    ts = C.tool_settings
    second = coords('Baked')
    for sticky in ('SHARED_LOCATION', 'DISABLED', 'SHARED_VERTEX'):
        for sync in (False, True):
            ts.uv_sticky_select_mode = sticky
            ts.use_uv_select_sync = sync
            m = edit_maps(C)[0]
            m.faces[2].hide_set(True)
            m.update()
            tool('boundary')
            tool('nonoverlap')
            tool('nudge', 1)
            assert coords()[0] != base[0] and coords()[8:] == base[8:]
            assert coords('Baked') == second and mesh().faces[2].hide
            assert ts.use_uv_select_sync == sync and ts.uv_sticky_select_mode == sticky
            reset(base)
            bm = mesh()
            bm.faces[2].hide_set(False)
            flush()
            ts.use_uv_select_sync = False
            ts.mesh_select_mode = (True, False, False)
            assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    ts.uv_sticky_select_mode = 'SHARED_LOCATION'
    select(0, 1)


def seam_checks(base):
    fields = C.window_manager.axismeld_uv_fields
    fields.cut_gap = .02
    for key in ('sew', 'sew_ab', 'sew_ba', 'move_sew', 'join'):
        reset(base)
        select(edge=True)
        bm = mesh()
        bm.faces.active = bm.faces[1]
        tool('split')
        assert seams() == [[1, 4]] and shell_count() == 3
        cut = coords()
        tool(key)
        assert shell_count() == 2 and not seams()
        merged = coords()
        if key == 'sew_ab':
            assert merged[4:] == cut[4:]
        if key == 'sew_ba':
            assert merged[:4] == cut[:4]
        assert merged[8:] == base[8:]
    reset(base)
    select(0)
    tool('separate')
    assert shell_count() == 3
    reset(base)
    tool('create_shell')
    assert shell_count() == 3 and seams() == [[1, 4]]
    select(edge=True)
    action('clear')
    select(0, 1)
    tool('auto_seams')
    assert seams() and [1, 4] not in seams()
    action('clear')
    assert not seams()
    reset(base)


def transform_checks(base):
    fields = C.window_manager.axismeld_uv_fields
    select(0, 1)
    tool('pivot', 4)
    tool('get_position')
    assert math.dist(fields.position, (.24, .245)) < 1e-5
    fields.move_step = .18
    fields.move_snap = 'STEP'
    tool('nudge', 2)
    assert math.dist(coords()[0], (.08, .34)) < 1e-5
    fields.move_snap = 'OFF'
    fields.position = (.24, .245)
    tool('move')
    tool('rotate_left')
    assert math.dist(coords()[0], (.345, .085)) < 1e-5
    tool('rotate_right')
    tool('scale', 1)
    assert math.dist(coords()[0], (-.08, .14)) < 1e-5
    fields.scale = .5
    tool('scale', 1)
    for key in ('flip_u', 'flip_v', 'mirror'):
        tool(key)
        assert math.dist(coords()[0], (.08, .35) if key == 'flip_v' else (.4, .14)) < 1e-5
        tool(key)
    fields.scale = -1
    before = coords()
    tool('scale', 0, {'CANCELLED'})
    assert coords() == before
    fields.move_snap = 'ABS'
    fields.move_step = .117
    tool('nudge', 1)
    assert math.dist(coords()[0], (.24, .14)) < 1e-5
    tool('reset_pivot')
    reset(base)
    obj = C.edit_object
    original = obj.scale.copy()
    obj.scale = (2, 3, 4)
    C.view_layer.update()
    fields.texture_size = 1024
    tool('density_get')
    assert math.isclose(fields.density, 1024 * math.sqrt(.16 * .21 / 6), rel_tol=.00001)
    fields.density = 256
    tool('density_set')
    tool('density_get')
    assert abs(fields.density - 256) < .001 and coords()[8:] == base[8:]
    reset(base)
    select(edge=True)
    for mode, expected in (('UV', .21), ('PIXEL', 215.04), ('WORLD', 3),
                           ('U', 0), ('V', .21), ('ANGLE', 90)):
        fields.measure_mode = mode
        tool('measure')
        assert math.isclose(fields.distance, expected, rel_tol=1e-5)
    obj.scale = original
    C.view_layer.update()
    tool('reset_ui')
    assert fields.scale == 2 and not fields.custom_pivot


def mapping_checks(base):
    for key in ('planar', 'best_plane', 'camera', 'contour', 'unitize', 'normal',
                'cylinder', 'sphere', 'grid_shell', 'straight_shell', 'randomize'):
        reset(base)
        select(0, 1)
        tool(key)
        result = coords()
        assert result[8:] == base[8:] and all(math.isfinite(x) for p in result for x in p)
        if key in {'grid_shell', 'contour', 'planar', 'best_plane'}:
            assert result[:3] == [(0, 0), (.5, 0), (.5, 1)]
    reset(base)
    select(0, 2)
    for key in ('grid_shell', 'contour'):
        tool(key, expected={'CANCELLED'})
        assert coords() == base
    select(0, 1)
    bent = [(.06, .18)] + base[1:]
    for key in ('unfold_u', 'unfold_v', 'straight_uv', 'straight_border'):
        reset(bent)
        before = coords()
        tool(key)
        after = coords()
        assert before[8:] == after[8:] and before != after and area(after[:4]) > .01
        if key.startswith('unfold_'):
            axis = int(key == 'unfold_u')
            assert all(a[axis] == b[axis] for a, b in zip(before, after))
        else:
            assert abs(after[0][1] - after[1][1]) < 1e-6
    reset(base)


def layout_checks(base):
    def shells():
        return selected_shells(C, edit_maps(C))

    fields = C.window_manager.axismeld_uv_fields
    for key in ('snap', 'snap_pair', 'snap_ab', 'snap_ba', 'snap_stack', 'stack', 'stack_orient'):
        reset(base)
        select(0, 1, 2)
        bm = mesh()
        bm.faces.active = bm.faces[2]
        tool(key, 8 if key == 'snap' else 0)
        a, b = shells()
        if key == 'snap':
            assert math.dist(a.box[1], (1, 1)) < 1e-6 and math.dist(b.box[1], (1, 1)) < 1e-6
        else:
            assert (a.center - b.center).length < 1e-5
        if key in {'snap_ab', 'snap_stack'}:
            assert coords()[8:] == base[8:]
        if key == 'snap_ba':
            assert coords()[:8] == base[:8]
    fields.gap = .04
    for key, d in (('unstack', 0), ('distribute', 1)):
        tool(key, 2)
        a, b = sorted(shells(), key=lambda s: s.center[d])
        assert abs(b.box[0][d] - a.box[1][d] - .04) < .00001
    tool('target')
    reset([(u + 2, v - 1) for u, v in base])
    tool('gather')
    assert all(0 <= v <= 1 for p in coords() for v in p)
    tool('similar', expected={'CANCELLED'})
    select(edge=True)
    tool('split')
    select(0, 1, 2)
    tool('similar')
    group = shells()
    assert len(group) == 3 and all((s.center - group[0].center).length < 1e-5 for s in group)
    for d, key in enumerate(('layout_u', 'layout_v')):
        tool(key)
        ordered = sorted(shells(), key=lambda s: s.box[0][d])
        assert all(a.box[1][d] < b.box[0][d] for a, b in zip(ordered, ordered[1:]))
    select(edge=True)
    action('clear')
    for key in ('map_border', 'circularize', 'match_grid', 'normalize'):
        reset(base)
        select(0, 1)
        tool(key)
        assert coords()[:8] != base[:8] and coords()[8:] == base[8:]
    reset(base[:8] + [(.081, .14)] + base[9:])
    select(0, 1, 2)
    tool('match_uvs')
    assert coords()[0] == coords()[8]
    reset(base)


def set_checks(base):
    select(0)
    tool('unmap')
    assert coords()[:4] == [(0, 0)] * 4 and coords()[4:] == base[4:]
    tool('unmapped')
    assert selected() == [4, 0, 0]
    reset(base)
    data = C.edit_object.data
    tool('active_set', 1)
    other = coords('Baked')
    select(points=((2, 0),))
    tool('cycle', expected={'CANCELLED'})
    select(2)
    tool('cycle')
    assert coords() == base and coords('Baked') == other[:8] + other[-1:] + other[8:11]
    for _ in range(3):
        tool('cycle')
    assert coords('Baked') == other
    tool('new_set')
    assert len(data.uv_layers) == 3 and coords(data.uv_layers.active.name) == [(0, 0)] * len(base)
    tool('active_set', 0)
    tool('copy_to_set', 2)
    assert coords(data.uv_layers[2].name) == base
    tool('duplicate_set')
    assert len(data.uv_layers) == 4 and coords(data.uv_layers.active.name) == base
    tool('remove_set')
    tool('active_set', 2)
    tool('remove_set')
    assert len(data.uv_layers) == 2
    tool('active_set', 0)
    assert coords() == base


def packing(base):
    cancel = {'CANCELLED'}
    select()
    action('pixels', expected=cancel)
    select(points=[(0, 0)])
    action('pixels', expected=cancel)
    select(0, 1, 2)
    action('pixels', expected=cancel, resolution=32, gap_px=32)
    action('pixels', expected=cancel, resolution=32, gap_px=24)
    assert coords() == base
    action('pack', shape_method='AABB', margin_method='FRACTION', margin=.01)
    assert coords() != base
    for size, requested in ((512, 0), (2048, 7), (1024, 16)):
        reset(base)
        action('pixels', resolution=size, gap_px=requested)
        packed = coords()
        measured = gap(packed, size)
        assert abs(measured - requested) < .02, (requested, measured)
        assert min(min(v, 1 - v) for uv in packed for v in uv) * size >= requested / 2 - .02
        REPORT.setdefault('gaps', []).append(dict(size=size, requested=requested, measured=measured))
    reset(base)
    select(2)
    action('pin')
    select(0, 1, 2)
    action('pixels')
    assert coords()[8:] == base[8:] and coords()[:8] != base[:8]
    action('pixels', lock_pinned=False)
    assert coords()[8:] != base[8:]
    action('pin')
    pinned = coords()
    action('pixels', expected=cancel)
    assert coords() == pinned
    action('unpin')
    C.tool_settings.use_uv_select_sync = True
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    action('pixels', resolution=1024, gap_px=12, rotate=False)
    assert abs(gap(coords(), 1024) - 12) < .02
    assert C.tool_settings.use_uv_select_sync and C.tool_settings.uv_sticky_select_mode == 'SHARED_LOCATION'
    C.tool_settings.use_uv_select_sync = False


def geometry(obj):
    data = obj.data
    return dict(transform=[list(row) for row in obj.matrix_world], vertices=[list(v.co) for v in data.vertices],
                edges=[[list(e.vertices), e.use_seam] for e in data.edges],
                faces=[list(f.vertices) for f in data.polygons],
                materials=[slot.name for slot in obj.material_slots],
                assignments=[f.material_index for f in data.polygons],
                maps=[layer.name for layer in data.uv_layers], active=data.uv_layers.active.name,
                baked=[list(p.vector) for p in data.uv_layers['Baked'].uv])


def registration():
    before = [(owner, draw, tuple(owner.draw._draw_funcs)) for owner, draw in ui._hooks]
    assert all(callbacks.count(draw) == 1 for _, draw, callbacks in before)
    config = C.window_manager.keyconfigs.active
    bindings = [(km.name, len(km.keymap_items)) for km in config.keymaps]
    for _ in range(2):
        ui.unregister()
    for owner, draw, callbacks in before:
        assert tuple(owner.draw._draw_funcs) == tuple(f for f in callbacks if f != draw)
    assert not hasattr(bpy.types.WindowManager, 'axismeld_uv_fields')
    assert not display._handlers and not isolate._hidden and not brush._active
    assert all(not cls.is_registered for cls in ui._classes)
    for _ in range(2):
        ui.register()
    for owner, draw, callbacks in before:
        assert tuple(owner.draw._draw_funcs) == callbacks
    assert C.window_manager.keyconfigs.active == config
    assert [(km.name, len(km.keymap_items)) for km in config.keymaps] == bindings


def contexts(obj):
    # Each mesh keeps its own active map. A missing map must not lead to a partial edit.
    other = bpy.data.objects.new('Second fixture', obj.data.copy())
    C.scene.collection.objects.link(other)
    other.data.uv_layers.active_index = 1
    other.select_set(True)

    def maps(item):
        return [[list(p.vector) for p in layer.uv] for layer in item.data.uv_layers]

    first, second = maps(obj), maps(other)
    edit()
    assert len(C.objects_in_mode_unique_data) == 2
    assert bpy.ops.uv.select_all(action='SELECT') == DONE
    action('pixels', gap_px=21)
    assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    assert maps(obj)[1] == first[1] and maps(obj)[0] != first[0]
    assert maps(other)[0] == second[0] and maps(other)[1] != second[1]
    first = maps(obj)
    for layer in reversed(list(other.data.uv_layers)):
        other.data.uv_layers.remove(layer)
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    assert not bpy.ops.axismeld.uv_pack_pixels.poll() and uv_editor.unavailable(C)
    assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    assert maps(obj) == first and not other.data.uv_layers
    obj.select_set(False)
    C.view_layer.objects.active = other
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    assert uv_editor.unavailable(C) and not bpy.ops.axismeld.uv_pack_pixels.poll()
    assert bpy.ops.mesh.uv_texture_add() == DONE
    assert len(other.data.uv_layers) == 1 and bpy.ops.axismeld.uv_pack_pixels.poll()
    panel = ui.IMAGE_PT_axismeld_uv_tools
    C.preferences.view.use_axismeld_blender_ui = True
    assert not panel.poll(C) and not bpy.ops.axismeld.uv_pack_pixels.poll()
    C.preferences.view.use_axismeld_blender_ui = False
    assert panel.poll(C) and bpy.ops.axismeld.uv_pack_pixels.poll()
    C.space_data.mode = 'VIEW'
    assert not panel.poll(C) and not bpy.ops.axismeld.uv_pack_pixels.poll()
    REPORT.update(multiObject=True, emptyMap=True, compatibility=True)


def object_sets(obj):
    # Independent throwaway data after the persistence checks. Never overwrite
    # a named destination or merge an existing mesh to implement UV sharing.
    if C.mode != 'OBJECT':
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    C.space_data.mode = 'UV'
    assert bpy.ops.object.select_all(action='DESELECT') == DONE
    obj.select_set(True)
    C.view_layer.objects.active = obj
    source = obj.data.uv_layers.active
    source.data[0].pin_uv = True
    tool('duplicate_set')
    assert obj.data.uv_layers.active.data[0].pin_uv
    tool('active_set', 0)
    target = bpy.data.objects.new('UV target', obj.data.copy())
    C.scene.collection.objects.link(target)
    layers = target.data.uv_layers
    layers.remove(layers[0])
    target.select_set(True)
    incompatible = bpy.data.objects.new('Not matching', bpy.data.meshes.new('Empty'))
    C.scene.collection.objects.link(incompatible)
    incompatible.select_set(True)
    C.view_layer.update()
    tool('propagate', expected={'CANCELLED'})
    assert 'Game UV' not in layers and not incompatible.data.uv_layers
    incompatible.select_set(False)
    linked = bpy.data.objects.new('Unselected shared user', target.data)
    C.scene.collection.objects.link(linked)
    C.view_layer.update()
    tool('propagate', expected={'CANCELLED'})
    assert 'Game UV' not in layers
    linked.select_set(True)
    tool('propagate')
    assert layers.active.name == 'Game UV' and layers.active.data[0].pin_uv
    layers.active.uv[0].vector = (.5, .5)
    tool('propagate')
    assert layers.active.uv[0].vector[:] == (.5, .5)
    linked.select_set(False)
    target.select_set(False)
    tool('instance')
    assert C.active_object != obj and C.active_object.data == obj.data
    tool('select_instances')
    assert len(C.selected_objects) == 2
    material = bpy.data.materials.new('UV display')
    obj.data.materials.append(material)
    tree = material.node_tree
    source_node = tree.nodes.new('ShaderNodeUVMap')
    source_node.uv_map = 'Baked'
    image_node = tree.nodes.new('ShaderNodeTexImage')
    image_node.image = bpy.data.images.new('UV image', 64, 64)
    tree.links.new(source_node.outputs[0], image_node.inputs[0])
    tool('auto_load')
    tool('active_set', 1)
    assert C.space_data.image == image_node.image
    tool('active_set', 0)
    tool('show_link', 0)
    assert obj.data.uv_layers.active.name == 'Baked'
    REPORT.update(propagate=True, rejectIncompatible=True, preserveShared=True, linkedTexture=True)


def viewport_checks():
    from axismeld import menubar_runtime
    from axismeld.uv_editor import viewport

    def execute(key, **options):
        args = dict(action=key, source=menubar_runtime.source_token(C), stamp=viewport._stamp(C))
        args.update(options)
        return bpy.ops.axismeld.uv_viewport('EXEC_DEFAULT', **args)

    nodes = menubar_ui._menu_nodes(C, 'modeling.uv')
    disabled = {n['id'].removeprefix('maya.modeling.uv.') for n in nodes if n['kind'] == 'disabled'}
    assert set(uv.VIEWPORT_ACTIONS) == disabled, disabled
    obj = fixture()
    assert viewport.ready(C, 'map_list') and not viewport.ready(C, 'smart')
    edit()
    C.tool_settings.mesh_select_mode = (False, False, True)
    assert bpy.ops.mesh.select_all(action='DESELECT') == DONE
    bm = mesh()
    bm.faces[0].select_set(True)
    bm.select_flush_mode()
    # Make the UV-only selection disagree with the 3D selection.
    select(2)
    original, other = coords(), coords('Baked')
    for kw in ({'source': 'old'}, {'stamp': 'old'}, {'options_only': True}):
        assert execute('smart', **kw) == {'CANCELLED'}
    assert coords() == original and not seams()
    for key in ('smart', 'camera', 'contour', 'normal', 'cylinder', 'sphere',
                'planar', 'best_plane', 'auto_seams', 'unmap'):
        reset(original)
        assert execute(key) == DONE, key
        assert coords()[4:] == original[4:] and coords('Baked') == other
        if key != 'auto_seams':
            assert coords()[:4] != original[:4], key
    assert coords()[:4] == [(0., 0.)] * 4
    C.tool_settings.mesh_select_mode = (False, True, False)
    assert bpy.ops.mesh.select_all(action='DESELECT') == DONE
    bm = mesh()
    edge = next(e for e in bm.edges if {v.index for v in e.verts} == {1, 4})
    edge.select_set(True)
    bm.select_flush_mode()
    flush()
    for key in ('sew', 'split', 'merge', 'separate', 'sew'):
        before = coords()
        assert execute(key) == DONE, key
        assert coords()[:8] != before[:8] and coords()[8:] == original[8:]
        assert coords('Baked') == other
        if key in {'sew', 'split'}:
            assert ([1, 4] in seams()) == (key == 'split')
    # Isolation is per view. Its hidden faces intentionally stay mesh-selected.
    C.tool_settings.mesh_select_mode = (False, False, True)
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    assert bpy.ops.view3d.localview('EXEC_DEFAULT', False, frame_selected=False) == DONE
    assert C.space_data.axismeld_restore_faces((0,))
    kept = coords()
    assert execute('smart') == {'CANCELLED'} and coords() == kept
    assert execute('planar') == DONE
    assert coords()[:4] != kept[:4] and coords()[4:] == kept[4:] and coords('Baked') == other
    assert all(f.select and not f.hide for f in mesh().faces)
    assert tuple(C.space_data.axismeld_isolate_faces()) == (0,)
    assert C.space_data.axismeld_clear_isolated_faces()
    assert bpy.ops.view3d.localview('EXEC_DEFAULT', False, frame_selected=False) == DONE
    assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    for layer in reversed(list(obj.data.uv_layers)):
        obj.data.uv_layers.remove(layer)
    assert viewport.ready(C, 'map_list') and not viewport.ready(C, 'remove_map')
    assert execute('remove_map') == {'CANCELLED'}
    REPORT.update(viewportRows=len(disabled), staleRejected=True, meshSelection=True)


def create():
    panel = ui.IMAGE_PT_axismeld_uv_tools
    registration()
    target = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    target.ui_type = 'UV'
    with editor(C.window, target):
        assert not panel.poll(C)
        C.workspace['axismeld_maya_layout'] = 1
        assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
        assert panel.poll(C) and not bpy.ops.axismeld.uv_pack_pixels.poll()
        obj = fixture()
        for name in ('Body', 'Trim'):
            obj.data.materials.append(bpy.data.materials.new(name))
        obj.data.polygons[1].material_index = 1
        obj.active_material_index = 1
        C.view_layer.update()
        original = geometry(obj)
        assert original['assignments'] == [0, 1, 0]
        edit()
        previous = tuple(C.tool_settings.mesh_select_mode)
        C.tool_settings.mesh_select_mode = (False, False, True)
        assert bpy.ops.mesh.select_all(action='DESELECT') == DONE
        assert bpy.ops.object.material_slot_select() == DONE
        assert [f.select for f in mesh().faces] == [False, True, False]
        C.tool_settings.mesh_select_mode = previous
        assert bpy.ops.mesh.select_all(action='SELECT') == DONE
        REPORT['materialSlots'] = True
        assert bpy.ops.axismeld.uv_pack_pixels.poll()
        base, baked = coords(), coords('Baked')
        for test in (cut_and_sew, unwrap_and_align, selection_checks, conversion_checks, selection_modes,
                     seam_checks, transform_checks,
                     mapping_checks, layout_checks, set_checks, packing):
            test(base)
            assert coords('Baked') == baked
        assert set(REPORT['actions']) == set(uv.EDITOR_ACTIONS)
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
        assert geometry(obj) == original
        write(WORK / 'geometry.json', dict(**original, uv=[list(p.vector) for p in obj.data.uv_layers.active.uv]))
        assert not BLEND.exists() and bpy.ops.wm.save_as_mainfile(filepath=str(BLEND)) == DONE
        REPORT['blend'] = digest(BLEND)
        contexts(obj)
        object_sets(obj)
    target.ui_type = 'VIEW_3D'
    with editor(C.window, target):
        viewport_checks()


def reopen():
    REPORT['blend'] = digest(BLEND)
    assert bpy.ops.wm.open_mainfile(filepath=str(BLEND), load_ui=False, use_scripts=False) == DONE
    obj = C.active_object
    expected = read(WORK.parent / 'create/geometry.json')
    assert expected.pop('uv') == [list(p.vector) for p in obj.data.uv_layers.active.uv]
    assert geometry(obj) == expected


def wait(frames=8):
    for _ in range(frames):
        yield


def send(window, x, y, key='LEFTMOUSE'):
    window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from wait(2)
    window.event_simulate(type=key, value='PRESS', x=x, y=y)
    yield from wait(2)
    window.event_simulate(type=key, value='RELEASE', x=x, y=y)
    yield from wait(6)


def drag_cut(window, target, side):
    top = side.y + side.height
    with editor(window, target):
        select(edge=True)
        original, other = coords(), coords('Baked')
    yield from wait()
    yield from send(window, side.x + 60, top - 258)
    assert seams() == [[1, 4]] and coords() == original
    yield from send(window, side.x + 60, top - 298)
    region = next(r for r in target.regions if r.type == 'WINDOW')

    def event(key, state, step):
        x, y = region.view2d.view_to_region(.14 - step * .006, .23 + step * .002, clip=False)
        window.event_simulate(type=key, value=state, x=region.x + x, y=region.y + y)

    # Rip waits for a side to be picked. Drag from that side, without mutating
    # the edit mesh or querying its custom layers while the transform is modal.
    event('MOUSEMOVE', 'NOTHING', 0)
    yield from wait()
    event('LEFTMOUSE', 'PRESS', 0)
    yield from wait()
    assert any(op.bl_idname == 'UV_OT_rip_move' for op in window.modal_operators)
    for step in range(1, 11):
        event('MOUSEMOVE', 'NOTHING', step)
        yield from wait(3)
    event('LEFTMOUSE', 'RELEASE', 10)
    yield from wait()
    with editor(window, target):
        split = coords()
        assert split[1][0] < split[4][0] - .04 and split[2][0] < split[7][0] - .04
        assert split[4:] == original[4:]
        select(edge=True)
    for key in ('ESC', 'RET'):
        yield from send(window, side.x + 180, top - 298)
        assert any(op.bl_idname == 'UV_OT_stitch' for op in window.modal_operators)
        yield from send(window, region.x + 100, region.y + 100, key)
        if key == 'ESC':
            assert coords() == split and seams() == [[1, 4]]
    joined = coords()
    assert joined[1] == joined[4] and joined[2] == joined[7] and not seams()
    assert joined[8:] == original[8:] and coords('Baked') == other
    REPORT.update(ripDelta=split[1][0] - split[4][0], stitchCancel=True, stitchConfirm=True)


def stroke(window, target, key, start, end, *, cancel=False, shift=False):
    with editor(window, target):
        view = C.region.view2d
        p = view.view_to_region(*start, clip=False)
        q = view.view_to_region(*end, clip=False)
        assert bpy.ops.axismeld.uv_stroke('INVOKE_REGION_WIN', action=key) == {'RUNNING_MODAL'}

    def event(kind, state, pos):
        window.event_simulate(type=kind, value=state, x=pos[0], y=pos[1], shift=shift)

    yield from wait(3)
    event('MOUSEMOVE', 'NOTHING', p)
    yield from wait(2)
    event('LEFTMOUSE', 'PRESS', p)
    yield from wait(2)
    for i in range(1, 7):
        event('MOUSEMOVE', 'NOTHING', [int(a + (b - a) * i / 6) for a, b in zip(p, q)])
        yield from wait(2)
    if cancel:
        event('ESC', 'PRESS', q)
        yield from wait(3)
        event('ESC', 'RELEASE', q)
    event('LEFTMOUSE', 'RELEASE', q)
    yield from wait(5)
    assert not brush._active
    REPORT.setdefault('strokes', []).append([key, cancel, shift])


def brush_checks(window, target):
    def pins():
        bm = mesh()
        layer = bm.loops.layers.uv.active
        return sum(l[layer].pin_uv for f in bm.faces for l in f.loops)

    with editor(window, target):
        select()
        base, baked = coords(), coords('Baked')
    for key in ('cut_brush', 'sew_tool'):
        before = coords()
        yield from stroke(window, target, key, (.24, .20), (.24, .30), cancel=True)
        assert before == coords()
        yield from stroke(window, target, key, (.24, .20), (.24, .30))
        assert (coords()[1] != coords()[4]) == (key == 'cut_brush')
        assert seams() == ([[1, 4]] if key == 'cut_brush' else [])
        assert coords()[8:] == base[8:]
    with editor(window, target):
        reset(base)
        select(0, 1, 2)
    point = base[0]
    yield from stroke(window, target, 'pin_tool', point, point, cancel=True)
    assert pins() == 0
    yield from stroke(window, target, 'pin_tool', point, point)
    assert pins() == 1
    yield from stroke(window, target, 'pin_tool', point, point, shift=True)
    assert pins() == 0
    yield from stroke(window, target, 'edit_pivot', point, point)
    assert math.dist(target.spaces.active.cursor_location, point) < .003
    for key in ('smear', 'lattice'):
        with editor(window, target):
            reset(base)
        yield from stroke(window, target, key, point, (.12, .17), cancel=True)
        assert base == coords()
        yield from stroke(window, target, key, point, (.12, .17))
        assert base != coords() and base[8:] == coords()[8:]
    with editor(window, target):
        assert baked == coords('Baked')
        reset(base)
        tool('reset_pivot')


def display_checks(window, target, side, screenshot):
    space = target.spaces.active
    with editor(window, target):
        before = geometry(C.edit_object)
        original = coords()
        select(0, 1)
        for key in ('wire', 'shade', 'distortion', 'wire', 'border', 'shell_border', 'stats', 'checker'):
            tool(key)
        assert len(display._handlers) == 2
    yield from wait(10)
    screenshot('overlays')
    with editor(window, target):
        assert display.state(C)['cache'][3] == (2, 3, 10)
        image = bpy.data.images.new('UV check', width=512, height=512, alpha=True)
        image.generated_type = 'COLOR_GRID'
        space.image = image
        for key, channel in (('rgba', 'COLOR_ALPHA'), ('alpha', 'ALPHA'), ('rgb', 'COLOR')):
            tool(key)
            assert space.display_channels == channel
        for key in ('checker', 'image_channel', 'dim', 'repeat', 'pixel_snap', 'grid'):
            tool(key)
        C.window_manager.axismeld_uv_fields.image_dim = .68
        assert space.show_repeat
        tool('show_image')
    yield from wait(5)
    with editor(window, target):
        assert not space.image
        tool('show_image')
        assert space.image == image
        for key in ('repeat', 'pixel_snap', 'grid', 'reset_ui'):
            tool(key)
        assert not display._handlers
        space.image = None
        bpy.data.images.remove(image)
        assert bpy.ops.axismeld.uv_sets('INVOKE_REGION_WIN', action='remove_set') == {'RUNNING_MODAL'}
    yield from wait(4)
    yield from send(window, 400, 420, 'ESC')
    with editor(window, target):
        assert len(C.edit_object.data.uv_layers) == 2
        assert bpy.ops.axismeld.uv_sets('EXEC_REGION_WIN', action='remove_set', stamp='old-layer') == {'CANCELLED'}
        assert len(C.edit_object.data.uv_layers) == 2
        path = WORK / 'snapshot.svg'
        assert bpy.ops.uv.export_layout('EXEC_REGION_WIN', filepath=str(path), mode='SVG', size=(512, 512)) == DONE
        assert '<svg' in path.read_text(encoding='utf8')
    for key, name in buttons.TOOLS.items():
        with editor(window, target):
            assert bpy.ops.wm.tool_set_by_id('EXEC_REGION_WIN', name=name, space_type='IMAGE_EDITOR') == DONE
        yield from wait(3)
        with editor(window, target):
            assert C.workspace.tools.from_space_image_mode('UV').idname == name
    with editor(window, target):
        assert bpy.ops.wm.tool_set_by_id('EXEC_REGION_WIN', name=buttons.TOOLS['pick'],
                                         space_type='IMAGE_EDITOR') == DONE
        assert geometry(C.edit_object) == before and coords() == original
    for key in (*uv.MENUS, *uv.SUBMENUS):
        with editor(window, target):
            assert bpy.ops.wm.call_menu(name='IMAGE_MT_axismeld_uv_' + key) == {'INTERFACE'}
        yield from wait(3)
        yield from send(window, 420, 360, 'ESC')
    with editor(window, target):
        space.mode = 'VIEW'
    yield from wait(12)
    assert not space.show_region_ui and target.show_menus
    with editor(window, target):
        assert not uv_editor.in_editor(C)
        space.mode = 'UV'
    yield from wait(15)
    assert space.show_region_ui and side.active_panel_category == 'UV Toolkit'
    C.preferences.view.use_axismeld_blender_ui = True
    yield from wait(12)
    assert not space.show_region_ui and target.show_menus
    C.preferences.view.use_axismeld_blender_ui = False
    yield from wait(16)
    assert space.show_region_ui and side.active_panel_category == 'UV Toolkit'
    C.preferences.view.ui_scale = 1.5
    yield from wait(12)
    screenshot('chinese-150')
    with editor(window, target):
        tool('hotkeys')
    yield from wait(5)
    screenshot('hotkeys-150')
    yield from send(window, 400, 420, 'ESC')
    REPORT.update(uvModeSwitch=True, display=True, menuCount=len(uv.MENUS), submenus=len(uv.SUBMENUS))


def click():
    yield from wait(12)
    main = next(w for w in C.window_manager.windows if not w.parent)
    view = max((a for a in main.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    with editor(main, view):
        assert not ui.IMAGE_PT_axismeld_uv_tools.poll(C)
        assert bpy.ops.axismeld.open_editor(editor='UV') == DONE
    yield from wait()
    window = next(w for w in C.window_manager.windows if w.parent == main)
    target = window.screen.areas[0]
    assert target.ui_type == 'UV' and window.workspace == main.workspace
    yield from wait(18)
    assert target.spaces.active.show_region_ui and target.spaces.active.show_region_tool_header
    side = next(r for r in target.regions if r.type == 'UI')
    assert side.active_panel_category == 'UV Toolkit'
    C.preferences.view.language = 'en_US'
    with editor(window, target):
        assert ui.IMAGE_PT_axismeld_uv_tools.poll(C) and uv_editor.unavailable(C)
        fixture()
        edit()
        select(points=[(0, 0)])
        assert bpy.ops.ed.undo_push(message='UV fixture') == DONE
        assert bpy.ops.image.view_all(fit_view=True) == DONE

    def screenshot(name):
        with editor(window, target):
            path = WORK / (name + '.png')
            assert bpy.ops.screen.screenshot(filepath=str(path)) == DONE
            REPORT.setdefault('screenshots', {})[name] = digest(path)

    yield from wait(12)
    assert side.width >= 245 and side.height >= 540
    assert abs(C.preferences.system.ui_scale - 1) < .01
    screenshot('english')
    C.preferences.view.language = 'zh_HANS'
    C.preferences.view.use_translate_interface = True
    yield from wait()
    screenshot('chinese')
    # Coordinates are relative to the sidebar, not to the desktop.
    top = side.y + side.height
    yield from send(window, side.x + 38, top - 336)
    screenshot('select-by-type')
    yield from send(window, side.x + 60, top - 432)
    with editor(window, target):
        assert selected() == [4, 4, 0] and C.window_manager.operators[-1].bl_idname == 'UV_OT_select_linked'
        select(0, 1, 2)
        before = coords()
        assert bpy.ops.ed.undo_push(message='Before pixel pack') == DONE
    yield from wait()
    yield from send(window, side.x + 38, top - 44)
    yield from send(window, side.x + 38, top - 164)
    screenshot('arrange')
    x, y = side.x + 120, top - 473
    yield from send(window, x, y)
    screenshot('pixel-dialog')
    yield from send(window, x, y, 'ESC')
    with editor(window, target):
        assert coords() == before
    yield from send(window, x, y)
    yield from send(window, x, y, 'RET')
    with editor(window, target):
        packed = coords()
        assert C.window_manager.operators[-1].bl_idname == 'AXISMELD_OT_uv_pack_pixels'
        assert packed != before and abs(gap(packed, 2048) - 8) < .02
        assert bpy.ops.ed.undo() == DONE
    yield from wait()
    with editor(window, target):
        assert coords() == before and bpy.ops.ed.redo() == DONE
    yield from wait()
    with editor(window, target):
        assert coords() == packed
    screenshot('packed')
    with editor(window, target):
        reset(before)
    yield from send(window, side.x + 38, top - 164)
    yield from send(window, side.x + 38, top - 104)
    screenshot('cut-and-sew')
    yield from drag_cut(window, target, side)
    yield from send(window, side.x + 38, top - 104)
    yield from send(window, side.x + 38, top - 44)
    with editor(window, target):
        reset(before)
    yield from brush_checks(window, target)
    yield from display_checks(window, target, side, screenshot)
    assert view.type == 'VIEW_3D' and window.workspace == main.workspace
    REPORT.update(shell=[4, 4, 0], cancel=True, undo=True, redo=True, measured=gap(packed, 2048))


def menu_checks():
    """Click the actual Modeling > UV rows in the isolated Chinese 1440 x 960 layout."""
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    from mathutils import Vector
    from axismeld.uv_editor import checker, surface

    yield from wait(12)
    win = next(w for w in C.window_manager.windows if not w.parent)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    assert (win.width, win.height) == (1440, 960) and abs(C.preferences.system.ui_scale - 1) < .01
    C.preferences.view.language = 'zh_HANS'
    C.preferences.view.use_translate_interface = True
    with editor(win, area):
        obj = fixture()
        bpy.data.objects['Cube'].hide_set(True)
        edit()
        C.tool_settings.mesh_select_mode = (False, False, True)
        original, other = coords(), coords('Baked')
        C.view_layer.update()
        before = geometry(obj)
        assert bpy.ops.view3d.view_axis(type='TOP') == DONE
        assert bpy.ops.view3d.view_selected() == DONE
        assert bpy.ops.ed.undo_push(message='UV fixture') == DONE

    def event(key, phase, point, **mods):
        win.event_simulate(type=key, value=phase, x=point[0], y=point[1], **mods)
        yield from wait(4)

    def press(key, point, **mods):
        yield from event(key, 'PRESS', point, **mods)
        yield from event(key, 'RELEASE', point, **mods)

    def capture(tag):
        with editor(win, area):
            path = WORK / (tag + '.png')
            assert bpy.ops.screen.screenshot(filepath=str(path)) == DONE
            REPORT.setdefault('screenshots', {})[tag] = digest(path)

    def choose(y, *, option=False, capture_menu=False):
        yield from send(win, 655, 948)
        if capture_menu:
            capture('modeling-uv')
        yield from send(win, 880 if option else 715, win.height - y)

    def point(x, y):
        p = location_3d_to_region_2d(C.region, C.region_data, C.edit_object.matrix_world @ Vector((x, y, 0)))
        return int(p.x + C.region.x), int(p.y + C.region.y)

    yield from wait(18)
    yield from choose(102, capture_menu=True)
    assert checker._handle and len(checker._views) == 1
    capture('checker')
    for tool_name, row, cancel, ctrl in (
            ('cancel-cut', 557, True, False), ('cut', 557, False, False), ('sew', 557, False, True),
            ('cancel-grab', 580, True, False), ('grab', 580, False, False)):
        with editor(win, area):
            old = coords()
            a, b = (point(.984, .3), point(1.02, .7)) if row == 557 else (point(.92, .92), point(1.2, .7))
        yield from choose(row)
        assert len(surface._handles) == 1, tool_name
        yield from event('MOUSEMOVE', 'NOTHING', a, ctrl=ctrl)
        yield from event('LEFTMOUSE', 'PRESS', a, ctrl=ctrl)
        yield from event('MOUSEMOVE', 'NOTHING', b, ctrl=ctrl)
        with editor(win, area):
            assert coords() == old
        if cancel:
            yield from press('ESC', b)
        else:
            capture(tool_name)
        yield from event('LEFTMOUSE', 'RELEASE', b, ctrl=ctrl)
        with editor(win, area):
            assert not surface._handles and not win.modal_operators
            assert coords('Baked') == other and coords()[8:] == original[8:]
            assert seams() == ([[1, 4]] if tool_name == 'cut' else []), tool_name
            assert (coords() == old) == cancel, tool_name
            if tool_name == 'grab':
                assert [i for i, (p, q) in enumerate(zip(old, coords())) if p != q] == [2, 7]
    yield from press('Z', b, ctrl=True)
    with editor(win, area):
        assert coords() == old and coords('Baked') == other and geometry(C.edit_object) == before
        assert not C.edit_object.material_slots
    yield from choose(102)
    assert not checker._views and checker._handle is None
    assert checker._dirty not in bpy.app.handlers.depsgraph_update_post
    yield from choose(128, option=True)
    capture('automatic-options')
    yield from press('ESC', (880, 832))
    with editor(win, area):
        assert coords() == old
    yield from choose(128)
    with editor(win, area):
        assert coords() != old and coords('Baked') == other
    yield from choose(58)
    capture('uv-sets')
    yield from press('ESC', (715, 902))
    with editor(win, area):
        assert len(C.edit_object.data.uv_layers) == 2
        assert not surface._handles and not win.modal_operators
        assert not checker._views and not bpy.app.timers.is_registered(checker._prune)
        assert not C.edit_object.material_slots
    REPORT.update(brushCommit=True, cancel=True, undo=True, checker=True, automatic=True)


def key_checks():
    """Replay in a real floating UV editor, with a new user profile and no system input."""
    from axismeld.uv_editor import marking, shortcuts

    yield from wait(12)
    main = next(w for w in C.window_manager.windows if not w.parent)
    view = max((a for a in main.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    with editor(main, view):
        assert not shortcuts.enabled(C)
        assert bpy.ops.axismeld.open_editor(editor='UV') == DONE
    yield from wait(18)
    win = next(w for w in C.window_manager.windows if w.parent == main)
    area = win.screen.areas[0]
    space = area.spaces.active
    with editor(win, area):
        assert not shortcuts.enabled(C)
        fixture()
        edit()
        select(points=((0, 0),))
        base = coords()
        second = coords('Baked')
        assert shortcuts.enabled(C) and bpy.ops.image.view_all(fit_view=True) == DONE
        fields = C.window_manager.axismeld_uv_fields
        assert abs(C.preferences.system.ui_scale - 1) < .01

    def event(key, value, dx=0, dy=0, **mods):
        win.event_simulate(type=key, value=value, x=510 + dx, y=440 + dy, **mods)
        yield from wait(3)

    def press(key, **mods):
        yield from event(key, 'PRESS', **mods)
        yield from event(key, 'RELEASE', **mods)

    def gesture(dx, dy, **mods):
        yield from event('RIGHTMOUSE', 'PRESS', **mods)
        assert marking._active
        yield from event('MOUSEMOVE', 'NOTHING', dx, dy, **mods)
        yield from event('RIGHTMOUSE', 'RELEASE', dx, dy, **mods)
        assert not marking._active

    def screenshot(tag):
        with editor(win, area):
            path = WORK / (tag + '.png')
            assert bpy.ops.screen.screenshot(filepath=str(path)) == DONE
            REPORT.setdefault('screenshots', {})[tag] = digest(path)

    yield from event('MOUSEMOVE', 'NOTHING')
    with editor(win, area):
        tool('hotkeys')
    yield from wait(6)
    screenshot('hotkeys')
    yield from press('ESC')
    from axismeld.uv_editor import navigation

    def view_position():
        with editor(win, area):
            return navigation._position(C)[0]

    def same_view(a, b):
        return max(abs(x - y) for x, y in zip(a, b)) < .0001

    with editor(win, area):
        reset(base[:8] + [(u + 2, v) for u, v in base[8:]])
        off_tile = coords()  # Compare Blender's stored single-precision values.
        select(2)
    yield from press('A')
    yield from wait(7)
    framed = view_position()
    screenshot('frame-all')
    with editor(win, area):
        left, bottom, right, top = navigation.visible_bounds(C)
        for point in off_tile:
            x, y = C.region.view2d.view_to_region(*point, clip=False)
            assert left <= x <= right and bottom <= y <= top, (x, y)
    yield from press('F')
    focused = view_position()
    assert focused[0] > framed[0] and focused[1] > 2.
    yield from press('LEFT_BRACKET')
    assert same_view(framed, view_position())
    yield from press('RIGHT_BRACKET')
    assert same_view(focused, view_position())
    yield from press('LEFT_BRACKET')
    with editor(win, area):
        assert bpy.ops.image.view_pan('EXEC_REGION_WIN', offset=(25.25, -34.5)) == DONE
    yield from wait(7)
    moved = view_position()
    assert not same_view(moved, framed)
    yield from press('RIGHT_BRACKET')
    assert same_view(moved, view_position())
    yield from press('LEFT_BRACKET')
    assert same_view(framed, view_position())
    with editor(win, area):
        assert coords() == off_tile and coords('Baked') == second and selected() == [0, 0, 4]
        reset(base)
        select(points=((0, 0),))
        assert bpy.ops.image.view_all(fit_view=True) == DONE
    yield from wait(6)
    REPORT['viewHistory'] = True
    # Use the native slide operators away from the transform gizmo. Leave
    # overlays on and only observe modal ownership until release. Fetching a
    # writable BMesh mid-drag can detach the native cancel buffer.
    yield from press('W')
    yield from wait(8)
    with editor(win, area):
        tool('stats')
        tool('border')
    for intent, cancel in (('vert', True), ('vert', False), ('edge', True), ('edge', False)):
        with editor(win, area):
            if intent == 'vert':
                select(points=((0, 0),))
            else:
                select(edge=True)
            assert bpy.ops.ed.undo_push(message='UV slide') == DONE
        yield from wait(6)
        mods = dict(ctrl=True, shift=True)
        yield from event('LEFT_CTRL', 'PRESS', 220, 71, ctrl=True)
        yield from event('LEFT_SHIFT', 'PRESS', 220, 71, **mods)
        yield from event('MOUSEMOVE', 'NOTHING', 220, 71, **mods)
        yield from event('LEFTMOUSE', 'PRESS', 220, 71, **mods)
        yield from event('MOUSEMOVE', 'NOTHING', 234, 72, **mods)
        yield from event('MOUSEMOVE', 'NOTHING', 268, 72, **mods)
        assert any(op.bl_idname == 'TRANSFORM_OT_' + intent + '_slide' for op in win.modal_operators)
        if cancel:
            yield from event('ESC', 'PRESS', 268, 72, **mods)
            yield from event('ESC', 'RELEASE', 268, 72, **mods)
        yield from event('LEFTMOUSE', 'RELEASE', 268, 72, **mods)
        yield from event('LEFT_SHIFT', 'RELEASE', 268, 72, ctrl=True)
        yield from event('LEFT_CTRL', 'RELEASE', 268, 72)
        with editor(win, area):
            assert not win.modal_operators and coords('Baked') == second
            changes = [i for i, (x, y) in enumerate(zip(coords(), base)) if x != y]
            assert changes == ([] if cancel else [0] if intent == 'vert' else [1, 2, 4, 7]), changes
        if not cancel:
            yield from press('Z', ctrl=True)
            with editor(win, area):
                assert coords() == base and coords('Baked') == second
    with editor(win, area):
        tool('stats')
        tool('border')
        select(points=((0, 0),))
    REPORT['nativeSlides'] = True
    for key, name in zip('QWER', ('select_box', 'move', 'rotate', 'scale')):
        yield from event(key, 'PRESS')
        assert not marking._active
        assert win.workspace.tools.from_space_image_mode('UV').idname == 'builtin.' + name
        for _ in range(2):
            yield from event('LEFTMOUSE', 'PRESS')
            assert len(marking._active) == 1
            yield from event('LEFTMOUSE', 'RELEASE')
            assert not marking._active
        yield from event(key, 'RELEASE')
        assert not win.modal_operators
    with editor(win, area):
        assert selected() == [1, 0, 0] and coords() == base
    yield from event('SPACE', 'PRESS')
    assert marking._active and not win.screen.is_animation_playing
    screenshot('space')
    yield from event('SPACE', 'RELEASE')
    assert not marking._active and not win.screen.is_animation_playing
    yield from gesture(22, 0)
    yield from gesture(80, 28)  # Empty NE slot.
    assert buttons.active_mask(C.tool_settings) == 'uv'
    yield from event('RIGHTMOUSE', 'PRESS')
    screenshot('components')
    yield from event('MOUSEMOVE', 'NOTHING', -82, 28)
    yield from press('ESC')
    yield from event('RIGHTMOUSE', 'RELEASE', -82, 28)
    assert not marking._active and buttons.active_mask(C.tool_settings) == 'uv'
    yield from event('RIGHTMOUSE', 'PRESS', ctrl=True)
    screenshot('convert')
    yield from event('MOUSEMOVE', 'NOTHING', 0, 56, ctrl=True)
    yield from wait(8)
    screenshot('edge-conversions')
    yield from event('MOUSEMOVE', 'NOTHING', 0, 0, ctrl=True)
    yield from event('RIGHTMOUSE', 'RELEASE', 0, 0, ctrl=True)
    assert not marking._active and buttons.active_mask(C.tool_settings) == 'uv'
    yield from gesture(80, -28, ctrl=True)
    with editor(win, area):
        assert selected() == [4, 4, 0]
    yield from gesture(0, 56)
    assert buttons.active_mask(C.tool_settings) == 'edge'
    with editor(win, area):
        select(edge=True)
        assert bpy.ops.ed.undo_push(message='Selected seam') == DONE
    C.preferences.view.language = 'zh_HANS'
    C.preferences.view.use_translate_interface = True
    yield from wait()
    yield from event('RIGHTMOUSE', 'PRESS', shift=True)
    screenshot('edge-tools')
    yield from event('MOUSEMOVE', 'NOTHING', -82, -28, shift=True)
    yield from event('RIGHTMOUSE', 'RELEASE', -82, -28, shift=True)
    with editor(win, area):
        assert shell_count() == 3 and seams() and coords() != base
    yield from press('Z', ctrl=True)
    with editor(win, area):
        assert not seams() and shell_count() == 2 and coords() == base
    yield from press('X', shift=True)
    with editor(win, area):
        assert seams() and shell_count() == 3
    yield from press('S', shift=True)
    with editor(win, area):
        assert not seams() and shell_count() == 2
        select(0)
        C.tool_settings.uv_select_mode = 'FACE'
    yield from press('X', shift=True, ctrl=True)
    with editor(win, area):
        assert shell_count() == 3
    yield from press('A', shift=True, ctrl=True)
    with editor(win, area):
        assert selected() == [4, 4, 4]
    yield from press('I', shift=True, ctrl=True)
    with editor(win, area):
        assert selected() == [0, 0, 0]
        select(points=((0, 0),))
    yield from press('PERIOD', ctrl=True)
    with editor(win, area):
        assert sum(selected()) > 1
    yield from press('COMMA', ctrl=True)
    with editor(win, area):
        assert sum(selected()) <= 1
        select(0, 1, 2)
        previous = coords()
    yield from press('U', ctrl=True)
    with editor(win, area):
        unfolded = coords()
        assert unfolded != previous
    yield from press('L', ctrl=True)
    yield from wait(6)
    with editor(win, area):
        assert coords() != unfolded and coords('Baked') == second
        original = coords()
        image = bpy.data.images.new('Key test', width=128, height=128)
        space.image = image
        tool('checker')
    yield from press('UP_ARROW', ctrl=True)
    with editor(win, area):
        assert display.state(C)['tiles'] == 32
    yield from press('DOWN_ARROW', ctrl=True)
    with editor(win, area):
        assert display.state(C)['tiles'] == 16
        tool('checker')
    yield from press('SIX')
    assert not space.image
    yield from press('SIX')
    assert space.image == image
    yield from press('FOUR')
    assert not space.uv_editor.show_faces and not C.tool_settings.use_uv_select_island
    yield from press('FIVE')
    assert space.uv_editor.show_faces
    yield from press('SEVEN')
    assert space.uv_editor.show_stretch
    yield from press('SEVEN')
    assert not space.uv_editor.show_stretch
    # The native Image maps run after UV Editor. A real custom item on either
    # must still receive the event. This profile is private to the subprocess.
    configs = C.window_manager.keyconfigs
    for cfg, name in ((configs.user, 'Image'), (configs.addon, 'Image Generic')):
        with editor(win, area):
            km = cfg.keymaps.get(name) or cfg.keymaps.new(name=name, space_type='IMAGE_EDITOR')
            item = km.keymap_items.new('wm.context_toggle', 'FIVE', 'PRESS', head=True)
            item.properties.data_path = 'space_data.uv_editor.show_stretch'
            space.uv_editor.show_faces = space.uv_editor.show_stretch = False
        yield from wait(4)
        yield from press('FIVE')
        assert not space.uv_editor.show_faces and space.uv_editor.show_stretch
        km = cfg.keymaps[name]
        custom = next(i for i in km.keymap_items if i.type == 'FIVE' and i.idname == 'wm.context_toggle'
                      and i.properties.data_path == 'space_data.uv_editor.show_stretch')
        km.keymap_items.remove(custom)
        yield from wait(4)
    space.uv_editor.show_stretch = False
    yield from press('FIVE')
    assert space.uv_editor.show_faces and not space.uv_editor.show_stretch
    REPORT['customKeys'] = True
    fields.use_shortcuts = False
    yield from press('FOUR')
    assert C.tool_settings.use_uv_select_island and space.uv_editor.show_faces
    yield from press('FOUR')
    fields.use_shortcuts = True
    with editor(win, area):
        assert not win.modal_operators and coords() == original and coords('Baked') == second
        assert not display._handlers and not marking._active
        C.preferences.view.use_axismeld_blender_ui = True
        assert not shortcuts.enabled(C)
    yield from wait(8)
    yield from press('FOUR')
    assert C.tool_settings.use_uv_select_island and space.uv_editor.show_faces
    REPORT.update(shortcuts=len(uv.SHORTCUTS), marking=len(uv.MARKING_KEYS), undo=True,
                  compatible=True, modalCleanup=True, playback=False)


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        passed()
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


preflight()
if STAGE in {'menu', 'click', 'keys'}:
    assert not bpy.app.background
    steps = {'menu': menu_checks, 'click': click, 'keys': key_checks}[STAGE]()
    bpy.app.timers.register(tick, first_interval=.6)
else:
    assert bpy.app.background
    {'create': create, 'reopen': reopen}[STAGE]()
    passed()
