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
WINDOW_STAGES = ('tools', 'menu', 'keys', 'click', 'manage', 'shell', 'rings', 'branches')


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
    parser.add_argument('--tools', action='store_true', help='Replay UV tool options and brushes')
    parser.add_argument('--click', action='store_true', help='Test the floating UV editor at 100%% UI scale')
    parser.add_argument('--manage', action='store_true', help='Check UV sync, the split dock and ID filter')
    parser.add_argument('--keys', action='store_true', help='Replay UV shortcuts and marking menus')
    parser.add_argument('--menu', action='store_true', help='Test Modeling > UV and 3D brushes')
    parser.add_argument('--only', nargs='+', choices=WINDOW_STAGES,
                        help='Run only independent window stages, without recreating the project')
    parser.add_argument('--gpu-backend', choices=('opengl', 'vulkan', 'metal'))
    args = parser.parse_args()
    if args.only and (len(set(args.only)) != len(args.only) or
                      any((args.tools, args.menu, args.keys, args.click, args.manage))):
        parser.error('--only requires distinct stages and cannot be mixed with full-run switches')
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
        if args.tools:
            stages.append('tools')
        if args.menu:
            stages.append('menu')
        if args.keys:
            stages.append('keys')
        if args.click:
            stages.append('click')
        if args.manage:
            stages.append('manage')
        if args.only:
            stages = args.only
            report['partial'] = True
        for stage in stages:
            work = root / stage
            work.mkdir()
            flags = ['--background', '--factory-startup', '--threads', '4']
            if stage in WINDOW_STAGES:
                flags = ['--enable-event-simulate', '--no-window-focus', '--window-border',
                         '--window-geometry', '25', '25', '1440', '960']
                if stage in {'shell', 'rings', 'branches'}:
                    flags.append('--factory-startup')
                if args.gpu_backend:
                    flags.extend(['--gpu-backend', args.gpu_backend])
            command = [str(exe), '--offline-mode', '--disable-autoexec', *flags,
                       '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage]
            log = work / 'events.log'
            env = isolated_environment(work)
            if stage in {'shell', 'rings', 'branches'} and sys.platform == 'win32':
                from axismeld_monitor_runner import run_private
                (work / 'local').mkdir()
                env['LOCALAPPDATA'] = str(work / 'local')
                stats = run_private(command, env, log, timeout=120)
                report['desktop'] = stats
                assert stats['samples'] and not stats['foreground'], stats
                returncode = stats['returncode']
            else:
                with log.open('xb') as output:
                    returncode = subprocess.run(command, cwd=work, env=env, startupinfo=startup, stdout=output,
                                                stderr=subprocess.STDOUT, timeout=360).returncode
            data = log.read_bytes()
            sys.stdout.buffer.write(data)
            assert returncode == 0 and data.rstrip().endswith(b'Blender quit'), log
            assert not any(w in data.lower() for w in (b'traceback', b'error: python', b'not freed memory blocks')), log
            assert ('UV_EDITOR_PASS ' + stage).encode() in data, log
            report['stages'][stage] = read(work / 'checks.json')
        assert report['binary'] == digest(exe) and report['script'] == digest(SCRIPT)
        first = report['stages'][stages[0]]
        assert list(report['stages']) == stages
        assert all(stage['modules'] == first['modules'] for stage in report['stages'].values())
        if not args.only:
            assert first['blend'] == report['stages']['reopen']['blend'] == digest(root / 'uv.blend')
        report['passed'] = True
    finally:
        target = root / ('partial.json' if args.only else 'result.json')
        write(target, report)
        print('UV_EDITOR_PARTIAL' if args.only else 'UV_EDITOR_RESULT', target, report['passed'])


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
    from axismeld.uv_editor import options
    assert set(options.SPECS) <= uv.TOOLKIT_ACTIONS.keys() | uv.EDITOR_ACTIONS.keys()
    assert set(options.LABELS) == {name for keys in options.SPECS.values() for name in keys}
    icons = bpy.types.UILayout.bl_rna.functions['operator'].parameters['icon'].enum_items.keys()
    for action, (_, _, icon, *_) in {**uv.TOOLKIT_ACTIONS, **uv.EDITOR_ACTIONS}.items():
        assert icon in icons, (action, icon)
    REPORT['toolkit'] = len(uv.TOOLKIT_ACTIONS)
    REPORT['optionActions'] = len(options.SPECS)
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
    ts.use_uv_select_island = False
    ts.use_uv_select_sync = STAGE in {'click', 'keys', 'manage', 'tools'}
    if not ts.use_uv_select_sync:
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
    ts = C.tool_settings
    if ts.use_uv_select_sync:
        from axismeld.uv_editor.selection import select_mask
        select_mask(C, 'edge' if edge else 'uv', 0)
    else:
        ts.uv_select_mode = 'EDGE' if edge else 'VERTEX'
    bm = mesh()
    if ts.use_uv_select_sync and not bm.uv_select_sync_valid:
        bm.uv_select_sync_from_mesh(sticky_select_mode=ts.uv_sticky_select_mode)
    for i, face in enumerate(bm.faces):
        face.uv_select = i in faces
        for j, loop in enumerate(face.loops):
            loop.uv_select_vert = i in faces or (i, j) in points or (edge and loop.vert.index in {1, 4})
            loop.uv_select_edge = i in faces or (edge and {loop.vert.index, loop.link_loop_next.vert.index} == {1, 4})
    if ts.use_uv_select_sync:
        bm.uv_select_sync_to_mesh()
    flush()


def selected():
    bm = mesh()
    ts = C.tool_settings
    if ts.use_uv_select_sync and (not bm.uv_select_sync_valid or ts.uv_sticky_select_mode == 'SHARED_VERTEX'):
        # Native Select All, Invert and 3D clicks can invalidate corner flags.
        if ts.mesh_select_mode[2]:
            return [len(face.loops) if face.select else 0 for face in bm.faces]
        if ts.mesh_select_mode[1]:
            return [sum(l.edge.select or l.link_loop_prev.edge.select for l in f.loops) for f in bm.faces]
        return [sum(l.vert.select for l in f.loops) for f in bm.faces]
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


def material_checks(base):
    ts = C.tool_settings
    fields = C.window_manager.axismeld_uv_fields
    obj = C.edit_object
    original = tuple(ts.mesh_select_mode)

    def ids():
        return [f.material_index + 1 for f in mesh().faces]

    assert ids() == [1, 2, 1]
    tool('mat_active', 1)
    assert fields.select_id == fields.assign_id == 2
    select(2)
    tool('mat_shells')
    assert selected() == [4, 4, 0] and buttons.active_mask(ts) == 'face'
    tool('mat_faces')
    assert selected() == [0, 4, 0]
    assert [f.select for f in mesh().faces] == [False, True, False] and ts.use_uv_select_sync
    fields.clear_mat_selection = False
    fields.select_id = 1
    tool('mat_faces')
    assert selected() == [4, 4, 4]
    fields.clear_mat_selection = True
    fields.select_id = 3
    select(points=[(2, 0)])
    for key in ('mat_faces', 'mat_shells', 'mat_assign', 'mat_pick'):
        tool(key, expected={'CANCELLED'})
        assert selected() == [0, 0, 1] and ids() == [1, 2, 1] and buttons.active_mask(ts) == 'uv'
    select(0)
    tool('mat_pick')
    assert fields.select_id == fields.assign_id == 1 and obj.active_material_index == 0
    select(0, 1)
    tool('mat_pick', expected={'CANCELLED'})
    select(0, points=[(2, 0)])
    fields.assign_id = 3
    tool('mat_assign', expected={'CANCELLED'})
    assert ids() == [1, 2, 1]
    fields.assign_id = 2
    tool('mat_assign')
    assert ids() == [2, 2, 1] and selected() == [4, 0, 1]
    tool('active_set', 1)
    assert ids() == [2, 2, 1]
    tool('active_set', 0)
    select(0)
    fields.assign_id = 1
    tool('mat_assign')
    # With the 3D selection synchronized the native mesh faces must agree.
    ts.use_uv_select_sync = True
    fields.select_id = 2
    tool('mat_shells')
    assert [f.select for f in mesh().faces] == [True, True, False]
    tool('mat_faces')
    assert [f.select for f in mesh().faces] == [False, True, False]
    tool('mat_assign')
    assert ids() == [1, 1, 1]
    fields.assign_id = 2
    tool('mat_assign')
    assert ids() == [1, 2, 1] and ts.use_uv_select_sync
    ts.use_uv_select_sync = False
    ts.mesh_select_mode = original
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    select()
    assert coords() == base
    REPORT['materialIDs'] = dict(wholeShell=True, mixed=True, partialRejected=True, additive=True, sync=True)


def filter_checks(base):
    from axismeld.uv_editor import material_filter as mask
    data = C.edit_object.data
    ts = C.tool_settings
    previous = tuple(ts.mesh_select_mode)
    fields = C.window_manager.axismeld_uv_fields
    def hidden():
        return [f.hide for f in mesh().faces]

    tool('face')
    tool('none')
    mesh().faces[2].hide_set(True)
    flush()
    assert mask.used(C) == {1: 'Body', 2: 'Trim'}
    tool('mat_filter', 2)
    assert hidden() == [True, False, True] and mask.filter_id(C) == 2
    tool('mat_filter', 3, expected={'CANCELLED'})
    assert hidden() == [True, False, True] and set(mask.used(C)) == {1, 2}
    tool('mat_filter', 1)
    assert hidden() == [False, True, True]
    tool('mat_filter', 0)
    assert hidden() == [False, False, True] and mask._LAYER not in data.attributes
    tool('mat_filter', 2)
    tool('mat_shells')
    assert [f.select for f in mesh().faces] == [True, True, False]
    assert hidden() == [False, False, True] and not mask.filter_id(C)
    mesh().faces[2].hide_set(False)
    flush()
    # Switching filters must not resurrect invisible UV flags when a newer
    # face selection is made, then the assignment removes that ID.
    tool('mat_filter', 1)
    tool('mat_faces')
    tool('mat_filter', 2)
    tool('mat_faces')
    fields.assign_id = 1
    tool('mat_assign')
    assert not any(hidden()) and selected() == [0, 4, 0]
    assert [f.select for f in mesh().faces] == [False, True, False] and set(mask.used(C)) == {1}
    fields.assign_id = 2
    tool('mat_assign')
    assert [f.material_index for f in mesh().faces] == [0, 1, 0]
    ts.use_uv_select_sync = False
    ts.mesh_select_mode = previous
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    select()
    assert coords() == base
    REPORT['materialFilter'] = dict(usedOnly=True, retainedHide=True, crossMaterialShell=True, staleUV=False)


def menu_edit_checks(base):
    """Run toolbar routes with the same arguments as the UV button wrappers."""
    from axismeld.uv_editor import shortcuts

    def dispatch(key):
        result = shortcuts.run(C, key, direct=True)
        assert result == DONE, (key, result, selected())
        REPORT.setdefault('menuEdits', []).append(key)

    fields = C.window_manager.axismeld_uv_fields
    tool('uv')
    dispatch('all')
    assert selected() == [4, 4, 4]
    dispatch('inverse')
    assert sum(selected()) == 0
    select(points=((0, 0),))
    dispatch('grow')
    assert sum(selected()) > 1
    dispatch('shrink')
    assert sum(selected()) <= 1
    flipped = base[:8] + list(reversed(base[8:]))
    reset(flipped)
    tool('face')
    dispatch('front')
    assert selected() == [4, 4, 0]
    dispatch('back')
    assert selected() == [0, 0, 4]
    reset(base)
    select(points=((0, 0), (1, 1)))
    dispatch('shortest')
    assert selected() == [2, 2, 0]
    select(2)
    dispatch('copy')
    reset(base[:8] + [(x + 1, y + .25) for x, y in base[8:]])
    dispatch('paste')
    assert coords()[:8] == base[:8] and set(coords()[8:]) == set(base[8:])
    reset(base)
    for action in ('align_selected', 'flip', 'turn', 'distribute_points', 'distribute_u', 'distribute_v'):
        select(0, 1)
        fields.align_direction = 'left'
        fields.manual_spacing = True
        fields.step_distance = .023
        dispatch(action)
        points = coords()
        assert points[:8] != base[:8] and points[8:] == base[8:]
        if action == 'align_selected':
            assert max(v[0] for v in points[:8]) == base[0][0]
        if action.startswith('distribute_'):
            axis = int(action == 'distribute_v')
            size = max(v[axis] for v in points[:8]) - min(v[axis] for v in points[:8])
            assert abs(size - .023 * 5) < .000001, (action, size)
        reset(base)
    fields.property_unset('manual_spacing')
    fields.property_unset('step_distance')
    select(points=((0, 0), (0, 3)))
    dispatch('weld')
    assert coords()[0] == coords()[3]
    reset(base)
    select(0, 1, 2)
    fields.gap = .035
    dispatch('space_shells')
    left, right = sorted(selected_shells(C, edit_maps(C)), key=lambda s: s.center[0])
    assert abs(right.box[0][0] - left.box[1][0] - fields.gap) < 1e-6
    fields.property_unset('gap')
    for command in ('layout_along', 'layout'):
        reset(base)
        select(0, 1, 2)
        dispatch(command)
        assert coords() != base and shell_count() == 2
    reset(base)
    select(0, 1)
    bent = base[:5] + [(.42, .095)] + base[6:]
    reset(bent)
    dispatch('optimize')
    assert coords()[:8] != bent[:8] and coords()[8:] == base[8:] and not seams()
    reset(base)
    select(edge=True)
    dispatch('orient_edge')
    assert coords()[8:] == base[8:]
    reset(base)
    dispatch('reset_soft')
    assert not C.tool_settings.use_proportional_edit
    select(0, 1, 2)
    C.tool_settings.use_uv_select_sync = False
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE


def color_checks():
    """Display adjustments must stay out of the material, image and render settings."""
    from axismeld.uv_editor import colors, image_view
    space, scene = C.space_data, C.scene
    view = scene.view_settings
    settings = (view.view_transform, view.gamma, view.exposure, scene.display_settings.display_device)
    original = space.image
    image = bpy.data.images.new('Scene linear sample', 4, 2, alpha=True, float_buffer=True)
    image.pixels[:] = [.18, .125, .5, .625] * 8
    data = tuple(image.pixels)
    space.image = image
    op = bpy.ops.uv.axismeld_uv_colors
    assert op.poll()
    assert op(exposure=1., gamma=1.) == DONE
    assert abs(space.image.pixels[0] - .36) < .0001 and space.image.pixels[3] == .625
    assert colors.active(C, 'exposure') and image_view.source_image(space) == image
    tool('exposure')
    assert space.image == image
    tool('exposure')
    assert abs(space.image.pixels[0] - .36) < .0001
    assert op(exposure=0., gamma=2.) == DONE
    assert .39 < space.image.pixels[0] < .44 and space.image.pixels[3] == .625
    tool('gamma')
    assert space.image == image
    assert op(use_view_transform=True, view_transform='Raw') == DONE
    assert .025 < space.image.pixels[0] < .03
    tool('view_transform')
    assert space.image == image
    tool('view_transform')
    assert .025 < space.image.pixels[0] < .03
    assert op(use_view_transform=True, view_transform='AgX') == DONE
    assert tuple(space.image.pixels) != data
    tool('view_transform')
    assert space.image == image and tuple(image.pixels) == data
    assert (view.view_transform, view.gamma, view.exposure, scene.display_settings.display_device) == settings
    image_view.assign(space, original)
    bpy.data.images.remove(image)
    assert not image_view._previews
    REPORT['displayAdjustments'] = True


def route_checks(base):
    """Exercise the registered operator property contracts, including changed defaults."""
    from axismeld.uv_editor import options

    fields = C.window_manager.axismeld_uv_fields
    names = [p for p in options.LABELS if not fields.is_property_set(p)]
    old_brush = C.tool_settings.uv_sculpt.size, C.tool_settings.uv_sculpt.strength
    for name in names:
        prop = fields.bl_rna.properties[name]
        value = getattr(fields, name)
        setattr(fields, name, tuple(value) if getattr(prop, 'is_array', False) else value)
    entries = uv.TOOLKIT_ACTIONS.keys() | uv.EDITOR_ACTIONS.keys()
    for key in entries:
        name, defaults = buttons.route(key)
        args = options.arguments(C, key, defaults)
        module, op = name.split('.')
        rna = getattr(getattr(bpy.ops, module), op).get_rna_type().properties
        assert args.keys() <= set(rna.keys()), (key, name, args)
        for prop, value in args.items():
            spec = rna[prop]
            if spec.type == 'ENUM' and spec.enum_items:
                values = value if isinstance(value, set) else {value}
                assert values <= set(spec.enum_items.keys()), (key, prop, value)
            if spec.type in {'FLOAT', 'INT'}:
                values = tuple(value) if spec.is_array else (value,)
                assert len(values) == (spec.array_length or 1)
                assert all(spec.hard_min <= item <= spec.hard_max for item in values), (key, prop, value)
    for name in names:
        fields.property_unset(name)
    C.tool_settings.uv_sculpt.size, C.tool_settings.uv_sculpt.strength = old_brush
    REPORT['validatedRoutes'] = len(entries)


def native_toolkit_checks(base):
    # The active rectangle seeds Follow Active Quads. The last quad is separate.
    bent = list(base)
    bent[5], bent[6] = (.47, .23), (.43, .43)
    reset(bent)
    select(0, 1)
    bm = mesh()
    bm.faces.active = bm.faces[0]
    tool('follow_quads')
    assert all(math.dist(a, b) < 1e-6 for a, b in zip(base, coords()))
    split = list(base)
    split[4], split[7] = (.31, .14), (.31, .35)
    reset(split)
    before = coords()
    tool('uv_seams')
    assert not seams() and coords() == before
    assert [sorted(v.index for v in e.verts) for e in mesh().edges if e.select] == [[1, 4]]
    assert [sum(l.uv_select_edge for l in f.loops) for f in mesh().faces] == [1, 1, 0]
    reset(base)
    C.tool_settings.use_uv_select_sync = False
    C.tool_settings.mesh_select_mode = (True, False, False)
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE

    # UV-only selection differs from the underlying mesh face selection.
    data = C.edit_object.data
    meshes = len(bpy.data.meshes)
    select()
    tool('lightmap', expected={'CANCELLED'})
    assert data.uv_layers.keys() == ['Game UV', 'Baked']
    select(0, 1)
    tool('lightmap')
    assert len(bpy.data.meshes) == meshes and data.uv_layers.active.name == 'Lightmap'
    assert coords() == base and coords('Lightmap')[8:] == base[8:]
    assert data.uv_layers['Game UV'].active_render and selected() == [4, 4, 0]
    result = coords('Lightmap')
    assert result[:8] != base[:8] and all(0 < x < 1 for co in result[:8] for x in co)
    assert shell_count() == 3
    assert gap(result[:4] * 2 + result[4:8], 1) > 0
    tool('remove_set')
    tool('active_set', 0)
    assert coords() == base


def cut_and_sew(base):
    # A contradictory legacy mark cannot limit UV shell selection or stitching.
    shared = next(e for e in mesh().edges if {v.index for v in e.verts} == {1, 4})
    shared.seam = True
    flush()
    select(points=[(0, 0)])
    action('shell')
    assert selected() == [4, 4, 0] and shell_count() == 2 and seams() == [[1, 4]]
    select(edge=True)
    action('cut', UV_OT_rip={'location': (.15, .22)}, TRANSFORM_OT_translate={'value': (.03, 0, 0)})
    split = coords()
    assert split[1] != split[4] and split[2] != split[7] and split[8:] == base[8:]
    select(edge=True)
    action('stitch')
    joined = coords()
    assert joined[1] == joined[4] and joined[2] == joined[7] and joined[8:] == base[8:]
    assert seams() == [[1, 4]]
    for e in mesh().edges:
        e.seam = False
    flush()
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
        op = bpy.ops.uv.axismeld_uv_sets
        options = {'action': key, 'value': value}
    else:
        assert key in actions.VIEWS or key in actions.COMMANDS
        op = bpy.ops.uv.axismeld_uv_view if key in actions.VIEWS else bpy.ops.uv.axismeld_uv_command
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
        assert ts.use_uv_select_sync and buttons.active_mask(ts) == key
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
        tool('edge')
        m = edit_maps(C)[0]
        m.select(edges=[m.faces[0].loops[0]])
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
    from axismeld.uv_editor.shortcuts import run
    reset(base[:8] + base[:4])
    select()
    for mask in ('uv', 'vertex', 'edge', 'face', 'island'):
        tool(mask)
        assert run(C, 'overlap') == DONE
        if mask == 'island':
            assert selected() == [4, 4, 4]
        elif mask == 'face':
            # Native sticky selection keeps shared vertices on the middle face.
            assert [f.uv_select for f in mesh().faces] == [True, False, True]
            assert [f.select for f in mesh().faces] == [True, False, True]
        else:
            assert selected() == [4, 2, 4], (mask, selected())
        tool('nonoverlap')
        if mask in {'uv', 'vertex'}:
            assert selected() == [0, 2, 0]
        elif mask == 'edge':
            assert selected() == [0, 4, 0]
        elif mask == 'face':
            assert selected() == [0, 4, 0]
        else:
            assert selected() == [0, 0, 0]
    tool('edge')
    reset(base[:8] + [(u + .08, v) for u, v in base[:4]])
    assert run(C, 'overlap') == DONE
    assert [sum(l.uv_select_edge for l in f.loops) for f in mesh().faces] == [2, 2, 2]
    tool('uv')
    assert run(C, 'overlap') == DONE and selected() == [0, 0, 0]
    tool('face')
    assert run(C, 'overlap') == DONE and selected() == [4, 4, 4]
    tool('uv')
    reset(base)
    select(0, 1)
    action('pin')
    tool('invert_pin')
    action('pin')
    select()
    tool('unpin_all')
    bm = mesh()
    assert not any(l[bm.loops.layers.uv.active].pin_uv for f in bm.faces for l in f.loops)
    fields.pin_scope = 'SHELL'
    select(points=[(0, 0)])
    assert run(C, 'pin') == DONE
    bm = mesh()
    assert [sum(l[bm.loops.layers.uv.active].pin_uv for l in face.loops) for face in bm.faces] == [4, 4, 0]
    assert run(C, 'unpin') == DONE
    fields.pin_scope = 'SELECTED'
    for sync in (False, True):
        ts.use_uv_select_sync = sync
        if not sync:
            assert bpy.ops.mesh.select_all(action='SELECT') == DONE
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
    from axismeld import component_sets
    m = edit_maps(C)[0]
    m.select(faces=m.faces[2:])
    token = component_sets.edit(C, 'CREATE', name='UV faces')
    m = edit_maps(C)[0]
    m.select(faces=m.faces[:2])
    tool('isolate')
    assert bpy.ops.uv.axismeld_uv_isolate_set(token='expired') == {'CANCELLED'}
    assert [f.index for f in edit_maps(C)[0].faces] == [0, 1]
    assert bpy.ops.uv.axismeld_uv_isolate_set(token=token) == DONE
    assert [f.index for f in edit_maps(C)[0].faces] == [2]
    tool('clear_isolate')
    assert shell_count() == 2
    component_sets.edit(C, 'DELETE', token=token)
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
    assert ts.use_uv_select_sync and selected() == [4, 2, 0]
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
    assert buttons.active_mask(ts) == 'uv' and selected() == [2, 2, 0]
    select(edge=True)
    tool('direct_faces')
    assert selected() == [4, 4, 0]
    tool('face_perimeter')
    assert selected() == [4, 4, 0]
    tool('face_path')
    assert selected() == [4, 4, 0]
    select(0, 2)
    tool('face_path', 0, {'CANCELLED'})
    assert selected() == [4, 0, 4] and buttons.active_mask(ts) == 'uv'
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
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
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
            assert ts.use_uv_select_sync and ts.uv_sticky_select_mode == 'SHARED_LOCATION'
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
        assert not seams() and shell_count() == 3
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
    assert shell_count() == 3 and not seams()
    reset(base)
    select(0, 1)
    tool('auto_seams', expected={'CANCELLED'})
    assert coords() == base and not seams()
    fields.seam_angle = 0
    tool('auto_seams')
    fields.seam_angle = 60
    assert shell_count() == 3 and not seams()
    tool('split', expected={'CANCELLED'})
    assert shell_count() == 3 and not seams()
    reset(base)


def solver_checks(base):
    # A legacy model mark can disagree with either UV set. Test both
    # directions, including cancellation before a solver has written any UVs.
    from axismeld.uv_editor.boundaries import solver_input
    reset(base)
    bm = mesh()
    bm.faces.active = bm.faces[0]
    shared = next(e for e in bm.edges if e.is_manifold)
    shared.seam = True
    flush()
    try:
        with solver_input(C):
            assert not shared.seam
            raise ValueError('cancel')
    except ValueError as exc:
        assert str(exc) == 'cancel'
    assert seams() == [[1, 4]]
    for key in ('angle', 'conformal', 'stretch', 'smart', 'follow_quads', 'layout_u', 'layout_v', 'straight'):
        select(0, 1)
        (action if key in uv.EDITOR_ACTIONS else tool)(key)
        assert seams() == [[1, 4]] and shell_count() == 2, key
        reset(base)
    shared.seam = False
    select(edge=True)
    tool('split')
    assert not seams() and shell_count() == 3
    with solver_input(C):
        assert shared.seam
    assert not seams()
    tool('active_set', 1)
    with solver_input(C):
        assert not shared.seam
    tool('active_set', 0)
    select(0, 1)
    action('angle')
    assert not seams() and shell_count() == 3
    select(edge=True)
    action('stitch')
    assert not seams() and shell_count() == 2
    reset(base)
    REPORT['solverInput'] = dict(ignoreLegacy=True, restoreOnCancel=True, perUVSet=True)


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
                'cylinder', 'sphere', 'box_project', 'grid_shell', 'straight_shell', 'randomize'):
        reset(base)
        select(0, 1)
        tool(key)
        result = coords()
        assert result[8:] == base[8:] and all(math.isfinite(x) for p in result for x in p)
        if key in {'grid_shell', 'contour', 'planar', 'best_plane'}:
            assert result[:3] == [(0, 0), (.5, 0), (.5, 1)]
    reset(base)
    fields = C.window_manager.axismeld_uv_fields
    select(0, 1)
    tool('normal')
    assert coords()[:3] == [(0., .25), (.5, .25), (.5, .75)]
    fields.project_keep_ratio = False
    tool('normal')
    assert coords()[:3] == [(0., 0.), (.5, 0.), (.5, 1.)]
    fields.property_unset('project_keep_ratio')
    # Two planes bent across the common edge. Compare normalized extents and
    # shared UVs, independent of the host's up axis.
    bm = mesh()
    bm.verts.ensure_lookup_table()
    saved = [bm.verts[i].co.copy() for i in (2, 5)]
    for i in (2, 5):
        bm.verts[i].co.x, bm.verts[i].co.z = 1.26, 1.
    bm.normal_update()
    tool('normal')
    p = coords()
    assert p[1] == p[4] and p[2] == p[7] and p[8:] == base[8:]
    assert abs(math.dist(p[0], p[1]) - .492) < .001
    assert abs(math.dist(p[0], p[3]) - .622) < .002
    for i, old in zip((2, 5), saved):
        bm.verts[i].co = old
    bm.normal_update()
    REPORT['normalProjection'] = True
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
    across = [(u + 2.8, v - 2) for u, v in base]
    reset(across)
    tool('gather')
    # The first shell's center is at 3.04. Its lowest U stays at -0.12.
    assert abs(coords()[0][0] + .12) < .00001
    reset(base)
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
    assert not seams()
    reset(base)
    select(points=[(1, 1)])
    tool('map_border')
    mapped = coords()
    assert mapped[5] == (0., 0.) and mapped[8:] == base[8:]
    assert all(u in (0, 1) or v in (0, 1) for u, v in mapped[:8])
    reset(base)
    fields.border_shape = 'CIRCLE'
    select(0, 1, 2)
    tool('map_border')
    assert all(abs(math.dist(p, (.5, .5)) - .5) < 1.e-6 for p in coords())
    fields.border_shape = 'SQUARE'
    reset(base)
    select(points=[(0, 0), (1, 1)])
    tool('straight_border', expected={'CANCELLED'})
    assert coords() == base
    fields.border_fill, fields.border_curve = True, 2
    tool('straight_border')
    assert abs(abs(coords()[1][1] - base[1][1]) - .02) < 1.e-6
    assert coords()[1] == coords()[4] and coords()[8:] == base[8:]
    fields.border_fill, fields.border_curve = False, 0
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
    bm = mesh()
    bm.faces[0].loops[0][bm.loops.layers.uv.active].pin_uv = True
    tool('copy_layer')
    tool('active_set', 2)
    tool('paste_layer')
    assert coords(data.uv_layers[2].name) == base and coords('Baked') == other
    bm = mesh()
    assert bm.faces[0].loops[0][bm.loops.layers.uv.active].pin_uv
    tool('active_set', 0)
    mesh().faces[0].loops[0][mesh().loops.layers.uv.active].pin_uv = False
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
    # Gizmo classes expose registration through their own RNA descriptor.
    assert all('bl_rna' not in vars(cls) for cls in ui._classes)
    for _ in range(2):
        ui.register()
    for owner, draw, callbacks in before:
        assert tuple(owner.draw._draw_funcs) == callbacks
    assert all('bl_rna' in vars(cls) for cls in ui._classes)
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
    assert not bpy.ops.uv.axismeld_uv_pack_pixels.poll() and uv_editor.unavailable(C)
    assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    assert maps(obj) == first and not other.data.uv_layers
    obj.select_set(False)
    C.view_layer.objects.active = other
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    assert uv_editor.unavailable(C) and not bpy.ops.uv.axismeld_uv_pack_pixels.poll()
    assert bpy.ops.mesh.uv_texture_add() == DONE
    assert len(other.data.uv_layers) == 1 and bpy.ops.uv.axismeld_uv_pack_pixels.poll()
    panel = ui.toolkit.IMAGE_PT_axismeld_uv_tools
    C.preferences.view.use_axismeld_blender_ui = True
    assert not panel.poll(C) and not bpy.ops.uv.axismeld_uv_pack_pixels.poll()
    C.preferences.view.use_axismeld_blender_ui = False
    assert panel.poll(C) and bpy.ops.uv.axismeld_uv_pack_pixels.poll()
    C.space_data.mode = 'VIEW'
    assert not panel.poll(C) and not bpy.ops.uv.axismeld_uv_pack_pixels.poll()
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
    tool('copy_layer')
    tool('duplicate_set')
    name = obj.data.uv_layers.active.name
    obj.data.uv_layers.active.data[0].pin_uv = False
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    tool('paste_layer')
    tool('copy_layer')
    assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    assert obj.data.uv_layers.active.name == name and obj.data.uv_layers.active.data[0].pin_uv
    obj.data.uv_layers.active.data[0].pin_uv = False
    tool('paste_layer')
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
    tool('share_instances', expected={'CANCELLED'})
    assert not target.modifiers and not incompatible.modifiers
    tool('activate_sets', 0, expected={'CANCELLED'})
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
    tool('activate_sets', 1)
    assert layers.active.name == obj.data.uv_layers.active.name == 'Baked'
    tool('activate_sets', 0)
    tool('share_instances')
    assert len(target.modifiers) == len(linked.modifiers) == 1
    assert target.modifiers[0].layers_uv_select_dst == 'NAME'
    assert target.data.uv_layers.active_index != obj.data.uv_layers.active_index
    def evaluated():
        C.view_layer.update()
        return target.evaluated_get(C.evaluated_depsgraph_get()).data.uv_layers['Game UV'].uv[0].vector[:]
    assert evaluated() == obj.data.uv_layers.active.uv[0].vector[:]
    original = obj.data.uv_layers.active.uv[0].vector[:]
    obj.data.uv_layers.active.uv[0].vector = (.25, .125)
    obj.data.update()
    assert evaluated() == (.25, .125) and layers.active.uv[0].vector[:] == (.5, .5)
    tool('move_set_down')
    assert evaluated() == (.25, .125) and target.modifiers[0].layers_uv_select_src == 'Game UV'
    tool('remove_set', expected={'CANCELLED'})
    assert bpy.ops.uv.axismeld_uv_sets(action='rename_set', set_name='Moved') == {'CANCELLED'}
    tool('move_set_up')
    obj.data.uv_layers.active.uv[0].vector = original
    obj.data.update()
    target.select_set(False)
    linked.select_set(False)
    tool('select_instances')
    assert set(C.selected_objects) == {obj, linked, target}
    tool('unshare_instances')
    assert not target.modifiers and not linked.modifiers and evaluated() == (.5, .5)
    REPORT['liveShare'] = True
    tool('copy_layer')
    layers.active.uv[0].vector = (.5, .5)
    C.view_layer.objects.active = target
    tool('paste_layer')
    assert layers.active.uv[0].vector[:] == obj.data.uv_layers.active.uv[0].vector[:]
    incompatible.data.uv_layers.new()
    C.view_layer.objects.active = incompatible
    tool('paste_layer', expected={'CANCELLED'})
    C.view_layer.objects.active = obj
    linked.select_set(False)
    target.select_set(False)
    REPORT.update(setClipboard=True, matchingSets=True)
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
    tool('show_texture', image_node.image.session_uid)
    assert C.space_data.image == image_node.image and obj.data.uv_layers.active.name == 'Game UV'
    tool('show_link', 0)
    assert obj.data.uv_layers.active.name == 'Baked'
    op = bpy.ops.uv.axismeld_uv_link_texture
    args = dict(owner=C.active_object.session_uid, image=image_node.image.session_uid,
                node=image_node.name, material=material.session_uid)
    assert op(layer='Game UV', **args) == {'CANCELLED'}
    assert source_node.uv_map == 'Baked'
    # Editing a private material can create an explicit UV map link. Do not
    # overwrite a shared or routed vector network.
    C.view_layer.objects.active = target
    private = bpy.data.materials.new('Unshared')
    target.data.materials.append(private)
    slot = target.material_slots[-1]
    slot.link = 'OBJECT'
    slot.material = private
    target.data.materials[-1] = None
    tree = private.node_tree
    node = tree.nodes.new('ShaderNodeTexImage')
    node.image = image_node.image
    args.update(owner=target.session_uid, material=private.session_uid, node=node.name)
    assert op(layer='Game UV', **args) == DONE
    link = node.inputs['Vector'].links[0].from_node
    assert link.type == 'UVMAP' and link.uv_map == 'Game UV'
    assert op(layer='Baked', **args) == DONE and link.uv_map == 'Baked'
    assert op(use_render=True, **args) == DONE and not link.uv_map
    assert op(layer='Missing', **args) == {'CANCELLED'} and not link.uv_map
    node2 = tree.nodes.new('ShaderNodeTexImage')
    tree.links.new(link.outputs[0], node2.inputs['Vector'])
    assert op(layer='Baked', **args) == {'CANCELLED'} and not link.uv_map
    other = tree.nodes.new('ShaderNodeTexCoord')
    tree.links.new(other.outputs['Generated'], node.inputs['Vector'])
    assert op(layer='Baked', **args) == {'CANCELLED'}
    assert node.inputs['Vector'].links[0].from_node == other
    assert not list(sets.texture_links(target))[-1][0]
    REPORT['textureLinks'] = True
    REPORT.update(propagate=True, rejectIncompatible=True, preserveShared=True, linkedTexture=True)


def warp_checks():
    assert bpy.ops.object.select_all(action='DESELECT') == DONE
    data = bpy.data.meshes.new('Warp test')
    data.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
    data.update()
    data.uv_layers.new(name='Before')
    data.uv_layers.new(name='After')
    for index, (u, v) in enumerate(((0., 0.), (1., 0.), (1., 1.), (0., 1.))):
        data.uv_layers['Before'].uv[index].vector = (u, v)
        data.uv_layers['After'].uv[index].vector = (1. - u, v)
    obj = bpy.data.objects.new('Warp fixture', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.objects.active = obj
    obj.select_set(True)
    C.view_layer.update()
    before = [sets._copy(data, i) for i in range(2)]
    image = bpy.data.images.new('Warp input', 4, 2, alpha=True)
    for i in range(8):
        image.pixels[4 * i:4 * i + 4] = (i / 8, 1 - i / 8, .3, (i + 1) / 8)
    original = [image.pixels[i:i + 4] for i in range(0, 32, 4)]
    args = dict(source=image.name, output='Test warp', from_set='Before', to_set='After',
                width=4, height=2, padding=0)
    op = bpy.ops.uv.axismeld_uv_warp
    assert op(**args) == DONE
    result = C.space_data.image
    assert result.packed_file and result != image and not result.filepath and tuple(result.size) == (4, 2)
    assert [result.pixels[i:i + 4] for i in range(0, 32, 4)] == original[:4][::-1] + original[4:][::-1]
    assert len(obj.material_slots) == 0
    count = len(bpy.data.images)
    assert op(**args, tile=1002) == {'CANCELLED'} and len(bpy.data.images) == count
    edit()
    assert op(**args, only_selected=True) == {'CANCELLED'}
    select(0)
    assert op(**dict(args, width=8, height=4), tiled=False, bilinear=False, alpha=False, only_selected=True) == DONE
    nearest = C.space_data.image
    assert nearest != result and tuple(nearest.size) == (8, 4)
    assert all(a == 1. for a in nearest.pixels[3::4])
    assert nearest.pixels[:3] == original[3][:3] and nearest.pixels[4:7] == original[3][:3]
    assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    assert [sets._copy(data, i) for i in range(2)] == before
    assert [image.pixels[i:i + 4] for i in range(0, 32, 4)] == original
    # Place a half-width island in tile 1002. Expand only into the next column.
    for point in data.uv_layers['After'].uv:
        point.vector.x = 1. + point.vector.x / 2.
    assert op(**dict(args, width=8, height=2, padding=1), tile=1002,
              background=(.5, .25, .75), background_alpha=.25) == DONE
    pad = C.space_data.image
    for row in range(2):
        i = 32 * row
        assert pad.pixels[i:i + 4] == original[row * 4 + 3]
        assert pad.pixels[i + 12:i + 16] == pad.pixels[i + 16:i + 20] == original[row * 4]
        for col in range(5, 8):
            j = i + 4 * col
            assert math.dist(pad.pixels[j:j + 4], (.5, .25, .75, .25)) < .009
    assert [image.pixels[i:i + 4] for i in range(0, 32, 4)] == original
    REPORT.update(warpTexture=True, warpPadding=True)
    C.space_data.image = None
    for img in (image, result, nearest, pad):
        bpy.data.images.remove(img)


def batch_set_checks():
    if C.mode != 'OBJECT':
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    obj = fixture()
    data = obj.data
    data.uv_layers[0].data[0].pin_uv = True
    data.uv_layer_clone_index = 1
    target = bpy.data.objects.new('Set batch', data.copy())
    C.scene.collection.objects.link(target)
    target.select_set(True)
    C.view_layer.update()
    second = target.data
    second.attributes.new('Reserved', 'INT', 'FACE')

    for mode in ('OBJECT', 'EDIT'):
        if mode == 'EDIT':
            assert bpy.ops.object.mode_set(mode=mode) == DONE
        data.attributes.active = data.attributes['Game UV']
        layers = data.uv_layers
        roles = sets._roles(data)
        names = list(layers.keys())
        copies = [sets._copy(data, i) for i in range(2)]
        tool('remove_set', expected={'CANCELLED'})
        tool('move_set_up', expected={'CANCELLED'})
        tool('move_set_down')
        assert layers.keys() == ['Baked', 'Game UV'] + names[2:]
        assert layers.active.name == data.attributes.active.name == 'Game UV'
        assert [sets._copy(data, i) for i in range(2)] == copies[::-1]
        assert sets._roles(data)[:4] == tuple(1 - i for i in roles[:4])
        tool('move_set_up')
        assert sets._roles(data) == roles and layers.keys() == names
        assert [sets._copy(data, i) for i in range(2)] == copies
        op = bpy.ops.uv.axismeld_uv_sets
        assert op(action='duplicate_set', set_name='复制') == DONE
        assert sets._copy(data, len(layers) - 1) == copies[0]
        assert op(action='rename_set', set_name='Baked') == {'CANCELLED'}
        assert layers.active.name == '复制'
        assert op(action='rename_set', set_name='副本') == DONE
        assert layers.active.name == '副本'
        if mode == 'OBJECT':
            tool('remove_set')
        tool('active_set', 0)
        before = (layers.keys(), second.uv_layers.keys())
        assert op(action='new_set', all_selected=True, set_name='Reserved') == {'CANCELLED'}
        assert before == (layers.keys(), second.uv_layers.keys())
        label = '地图 ' + mode
        assert op(action='new_set', all_selected=True, set_name=label) == DONE
        assert layers.active.name == second.uv_layers.active.name == label
        tool('active_set', 0)
    assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    assert data.uv_layers[0].data[0].pin_uv and not data.uv_layers[1].data[0].pin_uv
    REPORT['setManagement'] = dict(multiObject=True, edit=True, preservedPins=True, preservedRoles=True)


def viewport_checks():
    from axismeld import menubar_runtime
    from axismeld.uv_editor import viewport

    def execute(key, **options):
        args = dict(action=key, source=menubar_runtime.source_token(C), stamp=viewport._stamp(C))
        args.update(options)
        return bpy.ops.uv.axismeld_uv_viewport('EXEC_DEFAULT', **args)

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
                'planar', 'best_plane', 'unmap'):
        reset(original)
        assert execute(key) == DONE, key
        assert coords()[4:] == original[4:] and coords('Baked') == other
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
            assert not seams() and (coords()[1] != coords()[4]) == (key == 'split')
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
    assert viewport.ready(C, 'map_list')
    assert bpy.ops.uv.axismeld_uv_sets(action='remove_set') == {'CANCELLED'}
    REPORT.update(viewportRows=len(disabled), staleRejected=True, meshSelection=True)


def mixed_topology_checks(obj, base):
    """Mix alternating diagonals, insert an extra boundary vertex, then pin four UV corners."""
    fields = C.window_manager.axismeld_uv_fields
    edit()
    reset(base)
    select(0)
    tool('rectangularize')
    quad_result = {}
    bm = mesh()
    layer = bm.loops.layers.uv.active
    for face in bm.faces:
        for l in face.loops:
            quad_result.setdefault(l.vert.index, set()).add(tuple(l[layer].uv))
    reset(base)
    bm = mesh()
    bmesh.ops.triangulate(bm, faces=list(bm.faces)[::2], quad_method='FIXED')
    flush()
    select(0)
    assert shell_count() == 1 and len(mesh().faces) == 48
    tool('rectangularize')
    mix = coords()
    assert len(set(mix)) == 45
    bm = mesh()
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.loops) == 4], quad_method='ALTERNATE')
    flush()
    select(0)
    assert len(mesh().faces) == 64
    tool('rectangularize')
    bm = mesh()
    layer = bm.loops.layers.uv.active
    for f in bm.faces:
        for l in f.loops:
            co = l[layer].uv
            expected = quad_result[l.vert.index]
            assert min(math.dist(p, co) for p in expected) < 2e-6, (l.vert.index, expected, tuple(co))
    assert not seams()
    # Split just one boundary segment, producing unequal vertex counts and
    # non-grid connectivity. No topology edits are allowed inside the tool.
    edge = next(e for e in bm.edges if {v.index for v in e.verts} == {2, 3})
    _, extra = bmesh.utils.edge_split(edge, edge.verts[0], .36)
    bmesh.update_edit_mesh(obj.data)
    bm = mesh()
    extra_uv = next(iter(extra.link_loops))[bm.loops.layers.uv.active].uv.copy()
    before = coords()
    assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    original = geometry(obj)
    edit()
    select(1)
    tool('rectangularize')
    result = coords()
    assert len(set(result)) == 46 and shell_count() == 1
    closest = min(result, key=lambda co: math.dist(co, extra_uv))
    assert math.dist(extra_uv, closest) < .01, (tuple(extra_uv), closest, (min(result), max(result)))
    lo, hi = [min(p[d] for p in result) for d in (0, 1)], [max(p[d] for p in result) for d in (0, 1)]
    assert len({co for co in result if co[0] in (lo[0], hi[0]) or co[1] in (lo[1], hi[1])}) == 25
    # Select the four UVs at the corners. The two sides of the pipe seam
    # share mesh vertices but are different UV nodes.
    fields.rect_corners = True
    tool('rectangularize', expected={'CANCELLED'})
    assert coords() == result
    bm = mesh()
    layer = bm.loops.layers.uv.active
    points = [(i, j) for i, face in enumerate(bm.faces) for j, l in enumerate(face.loops)
              if l[layer].uv.x in (lo[0], hi[0]) and l[layer].uv.y in (lo[1], hi[1])]
    select(points=points)
    reset(before)
    sel = selected()
    fields.rect_axis = 'V'
    tool('rectangularize')
    assert coords() != result and selected() == sel
    assert bpy.ops.object.mode_set(mode='OBJECT') == DONE and geometry(obj) == original
    fields.rect_corners = False
    fields.rect_axis = 'AUTO'
    REPORT['tube'].update(mixed=True, triangulated=True, unevenBoundary=True, manualCorners=True)


def tube_checks():
    """A bent tube with a split UV seam, shared mesh vertices and unequal segments."""
    assert bpy.ops.object.select_all(action='DESELECT') == DONE
    count = 8
    steps = (0., .17, .55, .8, 1.)
    points, faces, uv = [], [], []

    def index(col, row):
        return col * count + row % count

    for col, step in enumerate(steps):
        angle = (step - .5) * 1.8
        for row in range(count):
            phi = math.tau * row / count
            r = 3. + .35 * math.cos(phi)
            points.append((r * math.sin(angle), r * math.cos(angle), .35 * math.sin(phi)))
            if col:
                corners = ((col - 1, row), (col, row), (col, row + 1), (col - 1, row + 1))
                faces.append(tuple(index(i, j) for i, j in corners))
                for i, j in corners:
                    a, radius = (steps[i] - .5) * 1.25, .61 - .28 * j / count
                    uv.append((2.5 + radius * math.sin(a), .82 - radius * math.cos(a)))
    data = bpy.data.meshes.new('Bent tube')
    data.from_pydata(points, [], faces)
    data.update()
    data.uv_layers.new(name='Game UV')
    for item, co in zip(data.uv_layers.active.uv, uv, strict=True):
        item.vector = co
    data.uv_layers.new(name='Baked')
    data.uv_layers.active_index = 0
    obj = bpy.data.objects.new('Bent tube', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.objects.active = obj
    obj.select_set(True)
    C.view_layer.update()
    original = geometry(obj)
    edit()
    select(points=[(0, 0)])
    base, baked = coords(), coords('Baked')
    before = selected()
    assert shell_count() == 1 and not seams()
    fields = C.window_manager.axismeld_uv_fields

    def area(src):
        total = 0
        for i in range(0, len(src), 4):
            a, b, c, d = src[i:i + 4]
            total += ((c[0] - a[0]) * (d[1] - b[1]) - (d[0] - b[0]) * (c[1] - a[1])) * .5
        return total

    def check(vertical, even):
        tool('rectangularize')
        result = coords()
        axes = [sorted({p[d] for p in result}) for d in range(2)]
        u, v = axes[::-1] if vertical else axes
        assert (len(u), len(v)) == (len(steps), count + 1) and len(set(result)) == len(u) * len(v)
        assert all(2 <= x <= 3 and 0 <= y <= 1 for x, y in result)
        assert math.isclose(area(result), area(base), rel_tol=3e-6)
        assert selected() == before and shell_count() == 1 and coords('Baked') == baked and not seams()
        lengths = [abs(result[i][vertical] - result[i + 1][vertical]) for i in range(0, len(result), 4 * count)]
        expected = [2 * 3. * math.sin(.9 * (b - a)) for a, b in zip(steps, steps[1:])]
        if even:
            assert max(lengths) - min(lengths) < 1e-6
        else:
            assert all(abs(v / sum(lengths) - w / sum(expected)) < 2e-6 for v, w in zip(lengths, expected))
        width = 2 * count * .35 * math.sin(math.pi / count)
        assert math.isclose((u[-1] - u[0]) / (v[-1] - v[0]), sum(expected) / width, rel_tol=3e-6)
        return result

    rectangle = check(False, False)
    # Three interior UVs form a guide. A displaced middle point and adjacent
    # interior points should respond, while the shell boundary stays fixed.
    bm = mesh()
    layer = bm.loops.layers.uv.active
    guide = {index(col, 4) for col in (1, 2, 3)}
    chosen = [(i, j) for i, face in enumerate(bm.faces) for j, l in enumerate(face.loops)
              if l.vert.index in guide]
    select(points=chosen)
    for face in bm.faces:
        for loop in face.loops:
            if loop.vert.index == index(2, 4):
                loop[layer].uv.y += .013
    flush()
    bent = coords()
    tool('straight_shell')
    guided = coords()
    assert guided != bent and coords('Baked') == baked and not seams()
    assert len({guided[4 * i + j][1] for i, j in chosen}) == 1
    for i, face in enumerate(bm.faces):
        for j, l in enumerate(face.loops):
            if l.vert.index % count == 0 or l.vert.index // count in {0, 4}:
                assert guided[4 * i + j] == rectangle[4 * i + j]
    select(points=chosen + [(0, 0)])
    tool('straight_shell', expected={'CANCELLED'})
    assert coords() == guided
    reset(base)
    select(*range(32))
    tool('straight_shell')
    assert shell_count() == 1 and coords('Baked') == baked and not seams()
    reset(base)
    fields.border_shape, fields.border_relax = 'CIRCLE', True
    tool('map_border')
    assert all(0 <= x <= 1 for p in coords() for x in p) and coords('Baked') == baked
    fields.border_shape, fields.border_relax = 'SQUARE', False
    select(points=[(0, 0)])
    REPORT['internalGuide'] = True
    reset(base)
    fields.rect_axis = 'V'
    fields.rect_spacing = 'EVEN'
    check(True, True)
    fields.rect_spacing = 'LENGTH'
    fields.rect_axis = 'AUTO'
    base = [(u, 1. - v) for u, v in base]
    reset(base)
    check(False, False)
    reset(base)
    bm = mesh()
    bm.faces[0].loops[0][bm.loops.layers.uv.active].pin_uv = True
    bm.faces[10].loops[2][bm.loops.layers.uv.active].pin_uv = True
    flush()
    saved = coords()
    tool('rectangularize', expected={'CANCELLED'})
    assert coords() == saved and selected() == before
    for f in bm.faces:
        for l in f.loops:
            l[bm.loops.layers.uv.active].pin_uv = False
    # Close the UV seam by matching its endpoints. There is no rectangle
    # without a cut. The operator must not create any seam or partial result.
    for i in range(0, len(bm.faces), count):
        for src, dst in ((0, 3), (1, 2)):
            layer = bm.loops.layers.uv.active
            bm.faces[i + count - 1].loops[dst][layer].uv = bm.faces[i].loops[src][layer].uv
    flush()
    closed = coords()
    tool('rectangularize', expected={'CANCELLED'})
    assert coords() == closed and selected() == before
    assert bpy.ops.object.mode_set(mode='OBJECT') == DONE and geometry(obj) == original
    REPORT['tube'] = dict(columns=len(steps) - 1, sides=count, uneven=True, mirrored=True, closedRejected=True)
    mixed_topology_checks(obj, base)


def save_scope():
    """Real saves with a shared edit mesh, hidden object, no UVs and a link."""
    from axismeld.uv_editor import material_filter, save

    obj = fixture()
    obj.name = 'Save scope'
    data = obj.data
    for name in ('Base', 'Detail'):
        data.materials.append(bpy.data.materials.new(name))
    data.polygons[1].material_index = 1
    for edge in data.edges:
        edge.use_seam = True

    def link(name, mesh_data):
        other = bpy.data.objects.new(name, mesh_data)
        C.scene.collection.objects.link(other)
        other.select_set(False)
        return other

    shadow = link('Hidden scope', data.copy())
    link('Shared scope', data)
    no_uv = data.copy()
    no_uv.name = 'Scope without UVs'
    no_uv.use_fake_user = True
    while no_uv.uv_layers:
        no_uv.uv_layers.remove(no_uv.uv_layers[-1])
    source = data.copy()
    source.name = 'Read only scope'
    path = str(WORK / 'library.blend')
    bpy.data.libraries.write(path, {source}, fake_user=True)
    bpy.data.meshes.remove(source)
    with bpy.data.libraries.load(path, link=True) as (_, linked):
        linked.meshes = ['Read only scope']
    external = linked.meshes[0]
    link('External scope', external)
    C.view_layer.update()
    shadow.hide_set(True)
    edit()
    select(edge=True)
    tool('split')
    assert shell_count() == 3
    mesh().faces[2].hide_set(True)
    flush()
    tool('mat_filter', 2)
    assert [face.hide for face in mesh().faces] == [True, False, True]
    count = len(data.edges)

    def flags():
        return [len(seams())] + [sum(e.use_seam for e in m.edges) for m in (shadow.data, no_uv, external)]

    assert flags() == [count] * 4 and save._enabled(C)
    # Trigger a save failure after save_pre, without using any existing path.
    invalid = WORK / 'not-a-folder'
    invalid.write_bytes(b'')
    try:
        assert bpy.ops.wm.save_as_mainfile(filepath=str(invalid / 'fail.blend')) == {'CANCELLED'}
    except RuntimeError as exc:
        assert 'fail.blend' in str(exc)
    assert flags() == [count] * 4 and not save._pending and not material_filter._suspended
    assert material_filter.filter_id(C) == 2
    for name, native, copy in (('native', True, True), ('copy', False, True), ('save', False, False)):
        C.preferences.view.use_axismeld_blender_ui = native
        assert bpy.ops.wm.save_as_mainfile(filepath=str(WORK / (name + '.blend')), copy=copy) == DONE
        assert flags() == ([count] * 4 if copy else [0, 0, count, count])
        assert [f.hide for f in mesh().faces] == [True, False, True] and not save._pending
    tool('mat_filter', 0)
    assert not material_filter._active and [face.hide for face in mesh().faces] == [False, False, True]
    REPORT.update(saveFailureRestored=True, saveCopyRestored=True, nativeModePreserved=True)


def reopen_scope():
    for name in ('native', 'copy', 'save'):
        path = WORK.parent / 'create' / (name + '.blend')
        assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == DONE
        if C.mode != 'OBJECT':
            assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
        objects = bpy.data.objects
        data = objects['Save scope'].data
        assert data == objects['Shared scope'].data
        other, no_uv = objects['Hidden scope'].data, bpy.data.meshes['Scope without UVs']
        external = objects['External scope'].data
        assert external.library and not external.is_editable
        expected = [name == 'native'] * 2 + [True, True]
        for item, marked in zip((data, other, no_uv, external), expected):
            assert bool(item.attributes.get('uv_seam')) == marked, (name, item.name)
            assert all(edge.use_seam == marked for edge in item.edges)
        assert not any(attr.name.startswith('.uv_filter_') for attr in data.attributes)
        assert [p.hide for p in data.polygons] == [False, False, True]
        assert [p.material_index for p in data.polygons] == [0, 1, 0]
        assert data.uv_layers.keys() == ['Game UV', 'Baked']
        assert [tuple(l.uv[1].vector) != tuple(l.uv[4].vector) for l in data.uv_layers] == [True, False]
    REPORT.update(shared=True, hidden=True, external=True, noUV=True, transientFilter=True, independentCuts=True)


def create():
    panel = ui.toolkit.IMAGE_PT_axismeld_uv_tools
    registration()
    target = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    target.ui_type = 'UV'
    with editor(C.window, target):
        assert not panel.poll(C)
        C.workspace['axismeld_maya_layout'] = 1
        assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
        assert panel.poll(C) and not bpy.ops.uv.axismeld_uv_pack_pixels.poll()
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
        assert bpy.ops.uv.axismeld_uv_pack_pixels.poll()
        base, baked = coords(), coords('Baked')
        for test in (route_checks, menu_edit_checks, material_checks, filter_checks, native_toolkit_checks,
                     cut_and_sew, unwrap_and_align, selection_checks, conversion_checks, selection_modes,
                     seam_checks, solver_checks, transform_checks,
                     mapping_checks, layout_checks, set_checks, packing):
            test(base)
            assert coords('Baked') == baked
        assert set(REPORT['actions']) == set(uv.EDITOR_ACTIONS)
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
        assert geometry(obj) == original
        write(WORK / 'geometry.json', dict(**original, uv=[list(p.vector) for p in obj.data.uv_layers.active.uv]))
        # Save during a non-square texture preview, with the source image
        # explicitly packed. A reopen must see only that original image.
        from axismeld.uv_editor import image_view
        color_checks()
        source = bpy.data.images.new('Preview fixture', width=8, height=4, alpha=True)
        source.pixels[:] = [0., 0., 0., 1., 1., .5, .25, 1.] * 16
        source.pack()
        source.use_fake_user = True
        C.space_data.image = source
        C.space_data.use_image_pin = False
        pixels = tuple(source.pixels)
        tool('image_ratio')
        tool('unfiltered')
        preview = C.space_data.image
        assert preview != source and image_view.source_image(C.space_data) == source
        assert len(image_view._previews) == 1 and preview.is_runtime_data and not preview.is_dirty
        assert tuple(preview.size) == (8, 4) and tuple(preview.display_aspect) == (4., 8.)
        assert .21 < preview.pixels[0] < .3
        assert bpy.ops.uv.axismeld_uv_colors(exposure=-1.) == DONE
        preview = C.space_data.image
        assert preview.is_float and .02 < preview.pixels[0] < .03
        assert tuple(preview.display_aspect) == (4., 8.)
        C.space_data.uv_editor.stretch_opacity = .625
        C.space_data.uv_editor.show_stretch = False
        C.window_manager.axismeld_uv_fields.distortion_mode = 'SHELL'
        tool('distortion')
        assert C.space_data.uv_editor.stretch_opacity == 0.
        assert not BLEND.exists() and bpy.ops.wm.save_as_mainfile(filepath=str(BLEND)) == DONE
        assert C.space_data.uv_editor.stretch_opacity == 0.
        tool('distortion')
        assert C.space_data.uv_editor.stretch_opacity == .625
        assert C.space_data.image == preview and tuple(source.pixels) == pixels
        tool('exposure')
        assert .21 < C.space_data.image.pixels[0] < .3
        tool('unfiltered')
        assert tuple(C.space_data.image.pixels) == pixels
        tool('image_ratio')
        assert C.space_data.image == source and not C.space_data.use_image_pin
        assert not image_view._previews and not image_view._paused
        assert not any(i.name.startswith('.UV Display') for i in bpy.data.images)
        C.space_data.image = None
        REPORT['temporaryTextureView'] = True
        REPORT['blend'] = digest(BLEND)
        contexts(obj)
        object_sets(obj)
        batch_set_checks()
        warp_checks()
        tube_checks()
    target.ui_type = 'VIEW_3D'
    with editor(C.window, target):
        viewport_checks()
    target.ui_type = 'UV'
    with editor(C.window, target):
        save_scope()


def reopen():
    REPORT['blend'] = digest(BLEND)
    assert bpy.ops.wm.open_mainfile(filepath=str(BLEND), load_ui=True, use_scripts=False) == DONE
    obj = C.active_object
    assert not any(i.name.startswith('.UV Display') for i in bpy.data.images)
    source = bpy.data.images['Preview fixture']
    assert tuple(source.size) == (8, 4) and tuple(source.display_aspect) == (1., 1.)
    assert tuple(source.pixels[:5]) == (0., 0., 0., 1., 1.)
    assert any(space.image == source and space.uv_editor.stretch_opacity == .625
               for screen in bpy.data.screens for area in screen.areas
               for space in area.spaces if space.type == 'IMAGE_EDITOR')
    expected = read(WORK.parent / 'create/geometry.json')
    assert expected.pop('uv') == [list(p.vector) for p in obj.data.uv_layers.active.uv]
    assert geometry(obj) == expected
    reopen_scope()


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
    assert not seams() and coords() == original
    yield from send(window, side.x + 60, top - 267)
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
        yield from send(window, side.x + 180, top - 267)
        assert any(op.bl_idname == 'UV_OT_stitch' for op in window.modal_operators)
        yield from send(window, region.x + 100, region.y + 100, key)
        if key == 'ESC':
            assert coords() == split and not seams()
    joined = coords()
    assert joined[1] == joined[4] and joined[2] == joined[7] and not seams()
    assert joined[8:] == original[8:] and coords('Baked') == other
    REPORT.update(ripDelta=split[1][0] - split[4][0], stitchCancel=True, stitchConfirm=True)


def stroke(window, target, key, start, end, *, cancel=False, shift=False):
    with editor(window, target):
        view = C.region.view2d
        p = view.view_to_region(*start, clip=False)
        q = view.view_to_region(*end, clip=False)
        assert bpy.ops.uv.axismeld_uv_stroke('INVOKE_REGION_WIN', action=key) == {'RUNNING_MODAL'}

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
        with editor(window, target):
            assert not seams() and shell_count() == (3 if key == 'cut_brush' else 2)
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
        f = C.window_manager.axismeld_uv_fields
        f.checker_mode = 'MULTI'
        f.checker_labels = True
        f.hud_used = True
        f.grid_mode = 'FIXED'
        f.grid_u, f.grid_v = 2, 3
        f.grid_divisions, f.grid_subdivisions = 4, 2
        f.grid_numbers = f.grid_lines = True
        if not display.pressed(C, 'grid'):
            tool('grid')
        assert display.apply_settings(C, 'grid')
        assert tuple(space.uv_editor.custom_grid_subdivisions) == (8, 8)
        assert tuple(space.uv_editor.tile_grid_shape) == (2, 3)
        old_alpha = space.uv_editor.stretch_opacity
        for key in ('wire', 'shade', 'distortion', 'wire', 'border', 'shell_border', 'stats', 'checker',
                    'uv_position', 'hud_isolate'):
            tool(key)
        assert space.uv_editor.stretch_opacity == old_alpha
        assert len(display._handlers) == 2
    yield from wait(10)
    window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=360, y=452)
    yield from wait(6)
    screenshot('overlays')
    with editor(window, target):
        state = display.state(C)
        assert state['cache'][3] == (2, 3, 10)
        assert state['cache'][4]['shells'] == (1, 2)
        assert state['cache'][4]['overlap'] == state['cache'][4]['reversed'] == (0, 0)
        assert 9.9 < state['cache'][4]['used'] < 10.3, state['cache'][4]
        assert state.get('pointer'), state.keys()
        tool('checker')
        f.shade_mode = 'MULTI'
        f.shade_3d = True
        tool('shade')
        assert display.shaded_3d(C)
    yield from wait(8)
    screenshot('colored-shells')
    with editor(window, target):
        assert any(display.state(C)['cache'][6])
        tool('distortion')
        assert not display.shaded_3d(C)
    yield from wait(6)
    with editor(window, target):
        assert any(display.state(C)['cache'][6])
        f.distortion_mode = 'ANGLE'
        assert display.apply_settings(C, 'distortion')
        assert space.uv_editor.display_stretch_type == 'ANGLE'
        assert space.uv_editor.stretch_opacity == f.distortion_alpha
        tool('wire')
        tool('checker')
        assert space.uv_editor.stretch_opacity == old_alpha
        assert coords() == original and geometry(C.edit_object) == before
        REPORT['hud'] = True
        image = bpy.data.images.new('UV check', width=512, height=256, alpha=True)
        image.generated_type = 'COLOR_GRID'
        space.image = image
        f.image_range = 'CUSTOM'
        f.image_u, f.image_v = (-.25, 1.25), (-.2, 1.2)
        tool('image_range')
        assert space.show_repeat and display.state(C)['range_mask'][:1] == (-.25,)
        tool('checker')
        tool('unfiltered')
        tool('image_ratio')
        assert space.image.is_runtime_data and space.image.display_aspect[1] / space.image.display_aspect[0] == 2.
        assert bpy.ops.image.view_all(fit_view=True) == DONE
    yield from wait(8)
    screenshot('image-range')
    with editor(window, target):
        assert not display.pressed(C, 'unfiltered') and not display.pressed(C, 'image_ratio')
        tool('unfiltered')
        tool('image_ratio')
        assert space.image == image
        f.image_range = 'GRID'
        tool('image_range')
        assert display.state(C)['range_mask'] == (0, 0, 2, 3)
        f.image_range = 'UNIT'
        tool('image_range')
        assert not space.show_repeat and not display.state(C).get('range_mask')
        tool('checker')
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
        tool('active_set', 1)
        assert bpy.ops.uv.axismeld_uv_sets('INVOKE_REGION_WIN', action='remove_set') == {'RUNNING_MODAL'}
    yield from wait(4)
    yield from send(window, 400, 420, 'ESC')
    with editor(window, target):
        assert len(C.edit_object.data.uv_layers) == 2
        assert bpy.ops.uv.axismeld_uv_sets('EXEC_REGION_WIN', action='remove_set', stamp='old-layer') == {'CANCELLED'}
        assert len(C.edit_object.data.uv_layers) == 2
        tool('active_set', 0)
        path = WORK / 'snapshot.svg'
        assert bpy.ops.uv.export_layout('EXEC_REGION_WIN', filepath=str(path), mode='SVG', size=(512, 512)) == DONE
        assert '<svg' in path.read_text(encoding='utf8')
        for fmt in ('tga', 'png', 'tif'):
            path = WORK / ('layout.' + fmt)
            assert bpy.ops.uv.axismeld_uv_snapshot('EXEC_REGION_WIN', filepath=str(path), format=fmt, width=128, height=64,
                                                smooth=fmt != 'png', custom=True, u=(0., .5), v=(0., .5),
                                                color=(1., .25, .125)) == DONE
            assert path.is_file()
            check = bpy.data.images.load(str(path), check_existing=False)
            assert tuple(check.size) == (128, 64) and check.channels == 4
            assert max(check.pixels[::4]) > .85 and 0 < max(check.pixels[1::4]) < .4
            assert min(check.pixels[3::4]) == 0. and max(check.pixels[3::4]) > .85
            bpy.data.images.remove(check)
        assert coords() == original
        REPORT['rangeSnapshot'] = True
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
        assert not ui.toolkit.IMAGE_PT_axismeld_uv_tools.poll(C)
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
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
        assert ui.toolkit.IMAGE_PT_axismeld_uv_tools.poll(C) and uv_editor.unavailable(C)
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
    yield from send(window, side.x + 38, top - 287)
    screenshot('select-by-type')
    yield from send(window, side.x + 60, top - 367)
    with editor(window, target):
        assert selected() == [4, 4, 0] and C.window_manager.operators[-1].bl_idname == 'UV_OT_select_linked'
        select(0, 1, 2)
        before = coords()
        assert bpy.ops.ed.undo_push(message='Before pixel pack') == DONE
    yield from wait()
    yield from send(window, side.x + 38, top - 47)
    yield from send(window, side.x + 38, top - 167)
    screenshot('arrange')
    x, y = side.x + 120, top - 447
    yield from send(window, x, y)
    screenshot('pixel-dialog')
    yield from send(window, x, y, 'ESC')
    with editor(window, target):
        assert coords() == before
    yield from send(window, x, y)
    yield from send(window, x, y, 'RET')
    with editor(window, target):
        packed = coords()
        assert C.window_manager.operators[-1].bl_idname == 'UV_OT_axismeld_uv_pack_pixels'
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
    yield from send(window, side.x + 38, top - 167)
    yield from send(window, side.x + 38, top - 107)
    screenshot('cut-and-sew')
    yield from drag_cut(window, target, side)
    yield from send(window, side.x + 38, top - 107)
    yield from send(window, side.x + 38, top - 47)
    with editor(window, target):
        reset(before)
    yield from brush_checks(window, target)
    yield from display_checks(window, target, side, screenshot)
    assert view.type == 'VIEW_3D' and window.workspace == main.workspace
    REPORT.update(shell=[4, 4, 0], cancel=True, undo=True, redo=True, measured=gap(packed, 2048))


def manage():
    """Exercise the two independent regions and the material filter in a real window."""
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    from mathutils import Quaternion, Vector
    from axismeld.uv_editor import material_filter, overlay

    yield from wait(12)
    main = next(w for w in C.window_manager.windows if not w.parent)
    view = max((a for a in main.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    with editor(main, view):
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from wait(12)
    window = next(w for w in C.window_manager.windows if w.parent == main)
    area = window.screen.areas[0]
    side = next(r for r in area.regions if r.type == 'UI')
    left, top = side.x, side.y + side.height
    C.preferences.view.show_tooltips = False
    C.preferences.view.language = 'zh_HANS'
    C.preferences.view.use_translate_interface = True
    with editor(window, area):
        obj = fixture()
        for name in ('Wood', 'Metal', 'Body'):
            obj.data.materials.append(bpy.data.materials.new(name))
        obj.data.polygons[1].material_index = 1
        obj.active_material_index = 1
        edit()
        assert bpy.ops.image.view_all(fit_view=True) == DONE
        assert bpy.ops.ed.undo_push(message='UV Set and Material ID test') == DONE
        uv_view = C.space_data.uv_editor
        uv_view.use_live_unwrap = True
        C.tool_settings.use_edge_path_live_unwrap = True
        area.tag_redraw()
    yield from wait(16)
    assert abs(C.preferences.system.ui_scale - 1) < .01 and side.width == 280
    assert side.active_panel_category == 'UV Toolkit'
    assert not uv_view.use_live_unwrap and not C.tool_settings.use_edge_path_live_unwrap

    def capture(name):
        with editor(window, area):
            path = WORK / (name + '.png')
            assert bpy.ops.screen.screenshot(filepath=str(path)) == DONE
            REPORT.setdefault('screenshots', {})[name] = digest(path)

    def panel(x, y):
        return send(window, left + x, top - y)

    with editor(window, area):
        select(0, 1)
    for shift in (True, False):
        steps = [('LEFT_CTRL', 'PRESS')]
        if shift:
            steps.append(('LEFT_SHIFT', 'PRESS'))
        steps += [('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')]
        if shift:
            steps.append(('LEFT_SHIFT', 'RELEASE'))
        steps.append(('LEFT_CTRL', 'RELEASE'))
        for kind, state in steps:
            window.event_simulate(type=kind, value=state, x=left + 77, y=top - 67,
                                  ctrl=(kind, state) != ('LEFT_CTRL', 'RELEASE'),
                                  shift=shift and (kind != 'LEFT_CTRL') and (kind, state) != ('LEFT_SHIFT', 'RELEASE'))
            yield from wait(3)
        with editor(window, area):
            assert buttons.active_mask(C.tool_settings) == 'edge'
            assert sum(e.select for e in mesh().edges) == (6 if shift else 7)
            select(0, 1)
    REPORT['convertModifiers'] = True
    # Real component buttons, real selection tools. Count the actual 3D flags,
    # including the distinction between a UV corner and a geometric vertex.
    sync = {}
    for key, x, co, expected in (
            ('uv', 145, (.08, .14), [1, 0, 0]), ('vertex', 44, (.08, .14), [1, 0, 0]),
            ('edge', 77, (.16, .14), [2, 1, 0]), ('face', 110, (.16, .22), [4, 4, 1]),
            ('island', 178, (.16, .22), [6, 7, 2])):
        yield from panel(x, 67)
        with editor(window, area):
            assert buttons.active_mask(C.tool_settings) == key and C.tool_settings.use_uv_select_sync, key
            assert bpy.ops.uv.select_all(action='DESELECT') == DONE
            u, v = C.region.view2d.view_to_region(*co, clip=False)
            u, v = C.region.x + u, C.region.y + v
        yield from send(window, u, v)
        with editor(window, area):
            bm = mesh()
            sync[key] = [sum(elem.select for elem in group) for group in (bm.verts, bm.edges, bm.faces)]
            assert sync[key] == expected, (key, sync[key])
    with editor(window, area):
        tool('face')
        tool('none')
    with editor(main, view):
        rv = C.region_data
        rv.view_perspective = 'ORTHO'
        rv.view_rotation = Quaternion((1, 0, 0, 0))
        rv.view_distance = 6.5
        rv.view_location = obj.matrix_world @ Vector((2.5, .5, 0))
        view.tag_redraw()
    yield from wait(12)
    with editor(main, view):
        x, y = location_3d_to_region_2d(C.region, C.region_data, obj.matrix_world @ Vector((4.5, .5, 0)))
        x, y = C.region.x + int(x), C.region.y + int(y)
    yield from send(main, x, y)
    with editor(window, area):
        m = edit_maps(C)[0]
        assert [m.face(face) for face in m.faces] == [False, False, True]
        assert selected() == [0, 0, 4]
        before, other = coords(), coords('Baked')
        select(edge=True)
        C.window_manager.axismeld_uv_fields.cut_gap = .05
        tool('split')
        tool('none')
        assert shell_count() == 3 and not seams()
    yield from wait(8)
    with editor(main, view):
        assert len(overlay._points(obj.data, None)) == 2
    with editor(window, area):
        tool('uv')
        u, v = C.region.view2d.view_to_region(.24, .14, clip=False)
        u, v = C.region.x + u, C.region.y + v
    yield from send(window, u, v)
    with editor(window, area):
        assert sum(selected()) == 1 and sum(v.select for v in mesh().verts) == 1
    capture('split-corner')
    # Switching the visible set changes the derived 3D seam overlay, and
    # moving either row must carry its coordinates and render role along.
    yield from panel(170, 643)
    with editor(main, view):
        assert not overlay._points(obj.data, None)
    with editor(window, area):
        assert obj.data.uv_layers.active.name == 'Baked' and coords('Baked') == other
    yield from panel(170, 573)
    assert obj.data.uv_layers.keys() == ['Baked', 'Game UV']
    yield from panel(190, 573)
    assert obj.data.uv_layers.keys() == ['Game UV', 'Baked']
    yield from panel(48, 573)
    capture('new-set')
    yield from send(window, left + 48, top - 619, 'RET')
    assert obj.data.uv_layers.keys() == ['Game UV', 'Baked', 'map1']
    yield from panel(170, 623)
    with editor(window, area):
        assert obj.data.uv_layers.active.name == 'Game UV' and coords('Baked') == other
        reset(before)
        tool('face')
        tool('none')
        assert bpy.ops.ed.undo_push(message='Before ID filter') == DONE
    yield from wait(8)
    REPORT.update(sync=sync, reverse=True, splitCorner=True, setList=True, overlay=True)

    def check_filter(number, hidden):
        with editor(window, area):
            assert material_filter.filter_id(C) == number
            assert [f.hide for f in mesh().faces] == hidden
            assert set(material_filter.used(C)) == {1, 2}

    # In the bottom popup, the third, unused slot is not a filter entry.
    def menu():
        return send(window, left - 63, 22)

    yield from menu()
    capture('id-menu')
    yield from send(window, left - 113, 74)
    check_filter(2, [True, False, True])
    capture('id-2')
    with editor(window, area):
        assert bpy.ops.ed.undo() == DONE
    yield from wait()
    check_filter(0, [False, False, False])
    with editor(window, area):
        assert bpy.ops.ed.redo() == DONE
    yield from wait()
    check_filter(2, [True, False, True])
    yield from menu()
    yield from send(window, left - 113, 112)
    check_filter(0, [False, False, False])
    yield from menu()
    yield from send(window, left - 113, 74)
    yield from menu()
    yield from send(window, left - 94, 28)
    capture('id-actions')
    yield from send(window, left - 233, 74)
    check_filter(0, [False, False, False])
    with editor(window, area):
        assert selected() == [4, 4, 0]
    yield from send(window, left - 93, 74)
    with editor(window, area):
        assert selected() == [0, 4, 0]
        C.window_manager.axismeld_uv_fields.assign_id = 3
    yield from wait(4)
    yield from send(window, left - 104, 29)
    with editor(window, area):
        assert [f.material_index + 1 for f in mesh().faces] == [1, 3, 1]
    yield from send(window, left - 104, 29, 'ESC')
    REPORT.update(filterMenu=True, filterUndo=True, filterRedo=True, assignID=True)

    # The same bottom list coordinates must work after both sections are
    # expanded and the top scroller has moved. The lower list has its own scroll.
    yield from panel(44, 47)
    yield from panel(44, 147)
    yield from panel(44, 447)
    fields = C.window_manager.axismeld_uv_fields
    assert not fields.expanded[0] and fields.expanded[5] and fields.expanded[6] and fields.expanded[-1]
    for _ in range(5):
        window.event_simulate(type='WHEELDOWNMOUSE', value='PRESS', x=left + 142, y=top - 220)
        yield from wait(3)
    capture('toolkit-zh')
    yield from panel(170, 643)
    with editor(window, area):
        assert C.edit_object.data.uv_layers.active.name == 'Baked'
    C.preferences.view.language = 'en_US'
    yield from wait()
    capture('toolkit-en')
    # Drag the native separator upward and hit the first set in its new
    # position. On the reference window each list row occupies 20 pixels.
    x = left + 140
    window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=top - 529)
    yield from wait(3)
    window.event_simulate(type='LEFTMOUSE', value='PRESS', x=x, y=top - 529)
    yield from wait(3)
    for delta in range(0, 80, 10):
        window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=top - 529 + delta)
        yield from wait(2)
    window.event_simulate(type='LEFTMOUSE', value='RELEASE', x=x, y=top - 449)
    yield from wait(6)
    capture('resized')
    yield from panel(170, 568)
    with editor(window, area):
        assert C.edit_object.data.uv_layers.active.name == 'Game UV'
    REPORT['resized'] = True
    C.preferences.view.use_axismeld_blender_ui = True
    yield from wait(16)
    assert area.spaces.active.uv_editor.use_live_unwrap and C.tool_settings.use_edge_path_live_unwrap
    assert not overlay._live_uv and not overlay._live_path and not overlay._hidden
    REPORT.update(independentScroll=True, restoredNativePreferences=True)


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

    # Centers measured in the 1440 x 960 Chinese menu, including its tear-off grip.
    row_centers = dict(sets=69, checker=113, automatic=139, cut=569, grab=591)

    def choose(row, *, option=False, capture_menu=False):
        yield from send(win, 655, 948)
        if capture_menu:
            capture('modeling-uv')
        yield from send(win, 880 if option else 715, win.height - row_centers[row])

    def point(x, y):
        p = location_3d_to_region_2d(C.region, C.region_data, C.edit_object.matrix_world @ Vector((x, y, 0)))
        return int(p.x + C.region.x), int(p.y + C.region.y)

    yield from wait(18)
    yield from choose('checker', capture_menu=True)
    assert checker._handle and len(checker._views) == 1
    capture('checker')
    for tool_name, row, cancel, ctrl in (
            ('cancel-cut', 'cut', True, False), ('cut', 'cut', False, False), ('sew', 'cut', False, True),
            ('cancel-grab', 'grab', True, False), ('grab', 'grab', False, False)):
        with editor(win, area):
            old = coords()
            a, b = (point(.984, .3), point(1.02, .7)) if row == 'cut' else (point(.92, .92), point(1.2, .7))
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
            assert not seams() and (coords()[1] != coords()[4]) == (tool_name == 'cut'), tool_name
            assert (coords() == old) == cancel, tool_name
            if tool_name == 'grab':
                assert [i for i, (p, q) in enumerate(zip(old, coords())) if p != q] == [2, 7]
    yield from press('Z', b, ctrl=True)
    with editor(win, area):
        assert coords() == old and coords('Baked') == other and geometry(C.edit_object) == before
        assert not C.edit_object.material_slots
    yield from choose('checker')
    assert not checker._views and checker._handle is None
    assert checker._dirty not in bpy.app.handlers.depsgraph_update_post
    yield from choose('automatic', option=True)
    capture('automatic-options')
    yield from press('ESC', (880, win.height - row_centers['automatic']))
    with editor(win, area):
        assert coords() == old
    yield from choose('automatic')
    with editor(win, area):
        assert coords() != old and coords('Baked') == other
    yield from choose('sets')
    capture('uv-sets')
    yield from press('ESC', (715, win.height - row_centers['sets']))
    with editor(win, area):
        assert len(C.edit_object.data.uv_layers) == 2
        assert not surface._handles and not win.modal_operators
        assert not checker._views and not bpy.app.timers.is_registered(checker._prune)
        assert not C.edit_object.material_slots
    REPORT.update(brushCommit=True, cancel=True, undo=True, checker=True, automatic=True)


def branch_checks(win, area):
    """Replay every Ctrl/Shift UV branch. Observe the real dispatch, including refusals."""
    from time import perf_counter
    from axismeld.uv_editor import marking, shortcuts
    from axismeld.uv_editor.navigation import visible_bounds

    names = ('convert', *uv.MASKS)
    groups = os.environ.get('AM_UV_RINGS012_GROUPS', ','.join(names)).split(',')
    assert set(groups) <= set(names)
    requested = os.environ.get('AM_UV_RINGS012_BRANCH')
    entry = dict(edges='to_edges', vertices='to_vertices', faces='direct_faces', uvs='to_uv',
                 grow='grow', shrink='shrink', unfold='unfold_u', layout='layout_u', align='mean_v',
                 snap='match_grid', rotate='rotate_right', straight='straight_uv', mapping='planar',
                 pin='pin', display='stats')
    samples = REPORT['branches'] = []
    original = marking._bpy.axismeld_uv_marking_draw
    run = shortcuts.run
    draws, calls = [], []

    def draw(*args):
        result = original(*args)
        draws.append((perf_counter(), args))
        return result

    def observe(context, key, **kwargs):
        result = run(context, key, **kwargs)
        calls.append([key, sorted(result)])
        return result

    def send(key, value, position, **mods):
        start = perf_counter()
        win.event_simulate(type=key, value=value, x=position[0], y=position[1], **mods)
        return start

    def target(start, depth, key, highlighted=False):
        with editor(win, area):
            name = marking._label(C, key)
        for _ in range(25):
            yield
            for when, args in draws:
                buttons_, rows, centers, cursor, _, scale, _ = args
                if when < start or len(centers) != depth:
                    continue
                cells = (*buttons_, *rows)
                found = next((b for b in cells if b[0] == name and b[5] == highlighted), None)
                if found:
                    if highlighted:
                        assert sum(b[5] for b in cells) == 1
                    sample['ms'].append(round((when - start) * 1000, 3))
                    sample['centers'] = centers
                    return (rx + round(found[1] * scale), ry + round(found[2] * scale))
        raise AssertionError((key, sample, draws[-1:]))

    with editor(win, area):
        rx, ry = C.region.x, C.region.y
        left, bottom, right, top = visible_bounds(C)
        origins = [(round(rx + x), round(ry + y)) for x, y in (
            ((left + right) / 2, (bottom + top) / 2), (left + 12, bottom + 12),
            (right - 12, top - 12), (left + 12, top - 12), (right - 12, bottom + 12))]
    marking._bpy.axismeld_uv_marking_draw = draw
    shortcuts.run = observe
    try:
        for group in groups:
            rows = () if group == 'convert' else uv.CONTEXT_TAIL
            for branch in (*uv.RINGS[group].values(), *rows):
                if not branch.startswith(':'):
                    continue
                name = branch[1:]
                if requested and requested != name:
                    continue
                leaf = entry[name]
                assert leaf in uv.RINGS[name].values() and leaf not in buttons.INVOKE
                with editor(win, area):
                    assert run(C, 'uv' if group == 'convert' else group, direct=True) == DONE
                    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
                    if name == 'unfold':
                        # A previous Pin command can otherwise leave this test without movable UVs.
                        assert bpy.ops.uv.pin(clear=True) == DONE
                yield from wait(2)
                origin = origins[len(samples) % len(origins)]
                sample = dict(group=group, branch=name, leaf=leaf, origin=origin, ms=[])
                print('UV012_BRANCH', sample, flush=True)
                draws.clear()
                calls.clear()
                send('MOUSEMOVE', 'NOTHING', origin)
                yield from wait(2)
                ctrl = group == 'convert'
                mod = 'LEFT_CTRL' if ctrl else 'LEFT_SHIFT'
                flags = {'ctrl': ctrl, 'shift': not ctrl}
                send(mod, 'PRESS', origin, **flags)
                start = send('RIGHTMOUSE', 'PRESS', origin, **flags)
                turn = yield from target(start, 1, branch)
                start = send('MOUSEMOVE', 'NOTHING', turn, **flags)
                end = yield from target(start, 2, leaf)
                send(mod, 'RELEASE', turn)
                yield from wait(2)
                assert marking._active and not calls
                if math.dist(turn, end) <= 3:
                    end = (end[0] + 8, end[1])
                start = send('MOUSEMOVE', 'NOTHING', end)
                yield from target(start, 2, leaf, True)
                assert not calls
                with editor(win, area):
                    path = WORK / f'{group}-{name}.png'
                    assert bpy.ops.screen.screenshot(filepath=str(path)) == DONE
                    sample['png'] = digest(path)
                start = send('RIGHTMOUSE', 'RELEASE', end)
                yield from wait(3)
                assert not marking._active and not win.modal_operators
                assert len(calls) == 1 and calls[0][0] == leaf, (sample, calls)
                sample.update(outcome=calls[0][1], turn=turn, end=end)
                samples.append(sample)
                write(WORK / 'branches.json', samples)
        assert samples and all(row['outcome'] == ['FINISHED'] for row in samples), [
            row for row in samples if row['outcome'] != ['FINISHED']]
    finally:
        marking._bpy.axismeld_uv_marking_draw = original
        shortcuts.run = run



def ring_checks(win, area):
    """Probe only the UV key-first handoff and the newly timed branch transitions."""
    from time import perf_counter
    from axismeld.uv_editor import marking
    from axismeld.uv_editor.navigation import visible_bounds

    original = marking._bpy.axismeld_uv_marking_draw
    draws = []
    samples = REPORT['samples'] = []

    def capture(*args):
        result = original(*args)
        draws.append((perf_counter(), args))
        return result

    def send(kind, value, pos):
        start = perf_counter()
        win.event_simulate(type=kind, value=value, x=pos[0], y=pos[1])
        return start

    def expect(start, stage, depth, highlighted=False):
        for _ in range(30):
            yield
            for when, data in draws:
                buttons_, rows, centers, cursor, _, factor, _ = data
                hot = [b[0] for b in (*buttons_, *rows) if b[5]]
                if when >= start and len(centers) == depth and bool(hot) == highlighted:
                    assert len(hot) <= 1 and all(b[4] == 21 for b in buttons_)
                    samples.append(dict(stage=stage, key=key, scale=factor, theme=palette,
                                        elapsed_ms=1000 * (when - start), center=centers, cursor=cursor, hot=hot))
                    return data
        raise AssertionError((key, stage, depth, draws[-1:]))

    def point(box):
        return rx + round(box[1] * scale), ry + round(box[2] * scale)

    marking._bpy.axismeld_uv_marking_draw = capture
    try:
        for palette, factor in (('dark', 1), ('light', 1.25)):
            C.preferences.view.ui_scale = factor
            if palette == 'light':
                theme = C.preferences.themes[0].user_interface
                for colors in (theme.wcol_menu, theme.wcol_menu_back, theme.wcol_menu_item):
                    colors.inner = (.91, .91, .91, 1)
                    colors.text = (.08, .08, .08)
                    colors.inner_sel = (.12, .34, .77, 1)
            yield from wait(10)
            with editor(win, area):
                scale = C.preferences.system.ui_scale
                left, bottom, right, top = visible_bounds(C)
                rx, ry = C.region.x, C.region.y
                origin = (rx + round((left + right) / 2), ry + round((bottom + top) / 2))
            for key in ('Q', 'W', 'E', 'R', 'SPACE'):
                draws.clear()
                send('MOUSEMOVE', 'NOTHING', origin)
                yield from wait(2)
                start = send(key, 'PRESS', origin)
                yield from wait(2)
                click = send('LEFTMOUSE', 'PRESS', origin)
                first = yield from expect(start if key == 'SPACE' else click, 'open', 1)
                depth = 1
                current = first
                pos = origin
                if key in ('Q', 'W'):
                    pos = point(next(b for b in first[0] if b[7]))
                    start = send('MOUSEMOVE', 'NOTHING', pos)
                    depth = 2
                    current = yield from expect(start, 'branch', 2)
                send(key, 'RELEASE', pos)
                yield from wait(2)
                assert marking._active, (palette, key)
                target = next(b for b in current[0] if b[0] and (key != 'Q' or b[2] > current[2][-1][1] + 40))
                pos = point(target)
                start = send('MOUSEMOVE', 'NOTHING', pos)
                final = yield from expect(start, 'highlight', depth, True)
                assert final[2] == current[2] and next(b[0] for b in final[0] if b[5]) == target[0]
                if depth == 2:
                    with editor(win, area):
                        path = WORK / f'{palette}-{key}.png'
                        assert bpy.ops.screen.screenshot(filepath=str(path)) == DONE
                        REPORT.setdefault('screenshots', {})[path.name] = digest(path)
                        REPORT.setdefault('regions', {})[path.name] = [rx, ry]
                if key != 'Q':
                    send('MOUSEMOVE', 'NOTHING', point(('', *current[2][-1])))
                    yield from wait(3)
                    if depth == 2:
                        assert len(draws[-1][1][2]) == 1
                    pos = origin
                    send('MOUSEMOVE', 'NOTHING', origin)
                    yield from wait(2)
                send('LEFTMOUSE', 'RELEASE', pos)
                yield from wait(4)
                assert not marking._active and not win.modal_operators, (key, win.modal_operators[:])
                with editor(win, area):
                    assert buttons.active_mask(C.tool_settings) == 'edge'
    finally:
        marking._bpy.axismeld_uv_marking_draw = original



def shell_checks():
    """#99: check the marking menu, its release and the subsequent UV hits independently."""
    from axismeld.uv_editor import marking, shortcuts
    from axismeld.uv_editor.navigation import visible_bounds

    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(12)
    main = next(w for w in C.window_manager.windows if not w.parent)
    if not main.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == DONE
        yield from wait(20)
    view = max((a for a in main.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    with editor(main, view):
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from wait(18)
    win = next(w for w in C.window_manager.windows if w.parent == main)
    area = win.screen.areas[0]
    with editor(win, area):
        for item in C.selected_objects:
            item.select_set(False)
        data = bpy.data.meshes.new('Connected strip')
        data.from_pydata([(x, y, 0) for y in range(2) for x in range(5)], [],
                         [(i, i + 1, i + 6, i + 5) for i in range(4)])
        data.update()
        layer = data.uv_layers.new(name='Game UV')
        # Faces 1 and 2 share a mesh edge, with two different UV endpoints on each side.
        spans = ((.08, .32), (.32, .56), (.58, .62), (.62, .66))
        for face, (left, right) in zip(data.polygons, spans, strict=True):
            corners = ((left, .3), (right, .3), (right, .7), (left, .7))
            for i, uv_point in zip(face.loop_indices, corners, strict=True):
                layer.uv[i].vector = uv_point
        obj = bpy.data.objects.new('Two UV shells', data)
        C.scene.collection.objects.link(obj)
        C.view_layer.objects.active = obj
        obj.select_set(True)
        C.tool_settings.use_uv_select_sync = True
        edit()
        assert shortcuts.enabled(C), (C.window_manager.keyconfigs.active.name, C.mode, uv_editor.unavailable(C))
        assert shell_count() == 2
        assert bpy.ops.image.view_all(fit_view=True) == DONE
        fields = C.window_manager.axismeld_uv_fields
        assert fields.limit == fields.symmetry == 'OFF'
        base = coords()
    if STAGE == 'branches':
        yield from branch_checks(win, area)
        return
    if STAGE == 'rings':
        yield from ring_checks(win, area)
        return
    yield from wait(6)
    with editor(win, area):
        left, bottom, right, top = visible_bounds(C)
        x = C.region.x + round((left + right) / 2)
        y = C.region.y + round((bottom + top) / 2)
        scale = C.preferences.system.ui_scale
    events = REPORT['events'] = []

    def gesture(dx, dy, *, fast=False):
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        yield from wait(2)
        win.event_simulate(type='RIGHTMOUSE', value='PRESS', x=x, y=y)
        if not fast:
            yield from wait(5)
            assert marking._active, 'UV marking menu not active while holding RMB'
        pos = dict(x=x + round(dx * scale), y=y + round(dy * scale))
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **pos)
        if not fast:
            yield from wait(3)
        win.event_simulate(type='RIGHTMOUSE', value='RELEASE', **pos)
        yield from wait(4)
        assert not marking._active
        mask = buttons.active_mask(C.tool_settings)
        events.append(dict(stroke=(dx, dy), queued=fast, mask=mask))
        print('UV_RELEASE', events[-1], flush=True)

    def pick(point, expected):
        with editor(win, area):
            assert bpy.ops.uv.select_all(action='DESELECT') == DONE
            assert selected() == [0] * 4
            u, v = C.region.view2d.view_to_region(*point, clip=False)
            assert left < u < right and bottom < v < top, (point, u, v)
            actual = tuple(C.region.view2d.region_to_view(u, v))
            assert math.dist(actual, point) < .01, (point, actual)
            px, py = C.region.x + u, C.region.y + v
        yield from send(win, px, py)
        with editor(win, area):
            events.append(dict(point=point, actual=actual, mask=buttons.active_mask(C.tool_settings),
                               selected=selected(), expected=expected))
            print('UV_HIT', events[-1], flush=True)
            assert coords() == base

    # Queue before a redraw, then replay the same stroke with the menu visible.
    yield from gesture(-82, 28, fast=True)
    yield from gesture(-82, 28)
    assert events[-1]['mask'] == 'island', events
    yield from pick((.2, .5), [4, 4, 0, 0])
    yield from pick((.6, .5), [0, 0, 4, 4])
    # Inside the left shell, but closer to the right shell's face center.
    yield from pick((.55, .5), [4, 4, 0, 0])
    yield from gesture(96, 0)
    assert events[-1]['mask'] == 'uv', events
    yield from pick((.08, .3), [1, 0, 0, 0])
    yield from gesture(-82, 28)
    assert events[-1]['mask'] == 'island', events
    yield from pick((.64, .5), [0, 0, 4, 4])
    write(WORK / 'hits.json', events)
    failures = [e for e in events if 'expected' in e and e['selected'] != e['expected']]
    assert not failures, failures

    # #100: start each object-mode stroke with clean UVs, never reset after RMB.
    object_menu = REPORT['objectMenu'] = []

    def leave_edit():
        assert bpy.ops.uv.select_all(action='DESELECT') == DONE
        assert selected() == [0] * 4
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE

    def activate(target):
        for item in C.selected_objects:
            item.select_set(False)
        target.select_set(True)
        C.view_layer.objects.active = target

    def snapshot(target):
        data = target.data
        return ([tuple(p.vector) for p in data.uv_layers['Game UV'].uv],
                [item.select for items in (data.vertices, data.edges, data.polygons) for item in items])

    with editor(win, area):
        select()
        leave_edit()
        a = obj.copy()
        a.data = obj.data.copy()
        C.scene.collection.objects.link(a)
        activate(a)
        assert C.active_object == a and a.data != obj.data
        untouched = snapshot(a)
    yield from wait(3)
    with editor(win, area):
        activate(obj)
    yield from wait(3)

    def object_stroke(case, dx, dy, mask=None):
        with editor(win, area):
            assert C.mode == 'OBJECT' and C.active_object == obj
            previous = buttons.active_mask(C.tool_settings)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        yield from wait(2)
        win.event_simulate(type='RIGHTMOUSE', value='PRESS', x=x, y=y)
        yield from wait(4)
        assert marking._active, case
        pos = dict(x=x + round(dx * scale), y=y + round(dy * scale))
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **pos)
        yield from wait(3)
        with editor(win, area):
            assert marking._active and C.mode == 'OBJECT' and C.active_object == obj, case
            assert buttons.active_mask(C.tool_settings) == previous
            if case == 'switch':
                activate(a)
        if case == 'escape':
            win.event_simulate(type='ESC', value='PRESS', **pos)
            yield from wait(2)
            assert not marking._active
            win.event_simulate(type='ESC', value='RELEASE', **pos)
        win.event_simulate(type='RIGHTMOUSE', value='RELEASE', **pos)
        yield from wait(4)
        assert not marking._active, case
        with editor(win, area):
            target = a if case == 'switch' else obj
            assert C.active_object == target and C.selected_objects == [target], case
            actual = buttons.active_mask(C.tool_settings)
            object_menu.append(dict(case=case, stroke=(dx, dy), mode=C.mode, mask=actual, target=target.name))
            assert snapshot(a) == untouched, case
            if mask is None:
                assert C.mode == 'OBJECT' and actual == previous, object_menu[-1]
                if case == 'switch':
                    activate(obj)
            else:
                assert C.mode == 'EDIT_MESH' and C.edit_object == obj and actual == mask, object_menu[-1]
                assert selected() == [0] * 4 and coords() == base

    yield from object_stroke('center', 0, 0)
    yield from object_stroke('empty_slot', 82, 29)
    yield from object_stroke('disabled_edge', 0, 55)
    yield from object_stroke('escape', -82, 28)
    yield from object_stroke('switch', -82, 28)
    for mask, dx, dy, point, expected in (
            ('island', -82, 28, (.2, .5), [4, 4, 0, 0]),
            ('uv', 96, 0, (.08, .3), [1, 0, 0, 0])):
        yield from object_stroke(mask, dx, dy, mask)
        with editor(win, area):
            u, v = C.region.view2d.view_to_region(*point, clip=False)
            assert left < u < right and bottom < v < top, (point, u, v)
            actual = tuple(C.region.view2d.region_to_view(u, v))
            assert math.dist(actual, point) < .01, (point, actual)
            px, py = C.region.x + u, C.region.y + v
        yield from send(win, px, py)
        with editor(win, area):
            assert C.edit_object == obj and buttons.active_mask(C.tool_settings) == mask
            object_menu[-1].update(point=point, actual=actual, selected=selected(), expected=expected)
            assert object_menu[-1]['selected'] == expected, object_menu[-1]
            assert coords() == base and snapshot(a) == untouched
            if mask == 'island':
                leave_edit()
        yield from wait(3)
    write(WORK / 'objectMenu.json', object_menu)


def key_checks():
    """Replay in a real floating UV editor, with a new user profile and no system input."""
    from axismeld.uv_editor import marking, shortcuts

    yield from wait(12)
    main = next(w for w in C.window_manager.windows if not w.parent)
    view = max((a for a in main.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    with editor(main, view):
        assert not shortcuts.enabled(C)
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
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
    for function, alt, expected in (('F9', False, 'vertex'), ('F10', False, 'edge'), ('F11', False, 'face'),
                                    ('F12', False, 'uv'), ('F12', True, 'island'), ('F12', False, 'uv')):
        yield from press(function, alt=alt)
        with editor(win, area):
            mask = buttons.active_mask(C.tool_settings)
            assert mask == expected, (function, alt, mask)
            assert coords() == base and coords('Baked') == second
    REPORT['functionKeys'] = True
    with editor(win, area):
        from axismeld.uv_editor import search
        entries = {key for key, *_ in search._entries(None, C)}
        assert len(entries) > 100 and {'rectangularize', 'warp_image', 'image_range',
                                      'share_instances', 'unfold'} <= entries
        assert bpy.ops.uv.axismeld_uv_find('EXEC_REGION_WIN', command='edge') == DONE
        assert buttons.active_mask(C.tool_settings) == 'edge'
        tool('uv')
        REPORT['searchCommands'] = len(entries)
    yield from press('F', ctrl=True)
    yield from wait(4)
    screenshot('uv-search')
    yield from press('ESC')
    from axismeld.uv_editor import picking

    def canvas(point):
        with editor(win, area):
            x, y = C.region.view2d.view_to_region(*point, clip=False)
            return x + C.region.x, y + C.region.y

    def pick(point, shift=False):
        x, y = canvas(point)
        yield from event('MOUSEMOVE', 'NOTHING', x - 510, y - 440)
        yield from event('LEFTMOUSE', 'PRESS', x - 510, y - 440, shift=shift)
        yield from event('LEFTMOUSE', 'RELEASE', x - 510, y - 440, shift=shift)
        yield from wait(4)

    def marquee(start, end, cancel=False):
        a, b = canvas(start)
        x, y = canvas(end)
        for key, state, u, v in [('MOUSEMOVE', 'NOTHING', a, b), ('LEFTMOUSE', 'PRESS', a, b),
                                  ('MOUSEMOVE', 'NOTHING', x, y)]:
            yield from event(key, state, u - 510, v - 440)
        with editor(win, area):
            assert picking._boxes, (buttons.active_tool(C), [op.bl_idname for op in C.window.modal_operators])
        screenshot('constrained-box')
        if cancel:
            yield from event('ESC', 'PRESS', x - 510, y - 440)
            yield from event('ESC', 'RELEASE', x - 510, y - 440)
        yield from event('LEFTMOUSE', 'RELEASE', x - 510, y - 440)
        assert not picking._boxes

    with editor(win, area):
        assert shortcuts.run(C, 'pick') == DONE
        select()
        fields.limit = 'SHELL'
    yield from pick(base[0])
    with editor(win, area):
        assert selected() == [4, 4, 0], ('shell', selected())
        assert buttons.active_mask(C.tool_settings) == 'uv'
    yield from pick(base[8], True)
    with editor(win, area):
        assert selected() == [4, 4, 4], ('add', selected())
    yield from pick(base[8], True)
    with editor(win, area):
        assert selected() == [4, 4, 0], ('toggle', selected())
    yield from marquee((.66, .09), (.78, .21), True)
    with editor(win, area):
        assert selected() == [4, 4, 0]
    yield from marquee((.66, .09), (.78, .21))
    with editor(win, area):
        assert selected() == [0, 0, 4], ('box', selected())
        fields.limit = 'BORDER'
        tool('edge')
    yield from pick((.24, .245))
    with editor(win, area):
        assert sum(selected()) == 0, ('border', selected())
        fields.limit = 'TO_LOOP'
    yield from pick((.16, .14))
    with editor(win, area):
        assert selected() == [2, 2, 0], ('loop', selected())
        tool('uv')
        fields.region_u = (0., .48)
        fields.symmetry, fields.limit = 'U', 'OFF'
    yield from pick(base[0])
    with editor(win, area):
        assert selected() == [1, 1, 0], ('mirror', selected())
        fields.symmetry = 'OFF'
        fields.region_u = (0., 1.)
    yield from pick(base[0])
    with editor(win, area):
        assert selected() == [1, 0, 0] and coords() == base and coords('Baked') == second
        REPORT['constrainedPicks'] = True
    yield from pick(base[8])
    yield from pick(base[0], True)
    with editor(win, area):
        assert selected() == [1, 0, 1]
        tool('snap_ab')
        assert coords()[:8] == base[:8] and math.dist(coords()[8], base[0]) < 1e-6, (
            coords()[0], coords()[8], list(mesh().select_history), mesh().faces.active)
        reset(base)
    yield from pick(base[0])
    yield from pick(base[8], True)
    with editor(win, area):
        assert selected() == [1, 0, 1]
        tool('snap_ba')
        assert coords()[:8] == base[:8] and math.dist(coords()[8], base[0]) < 1e-6, (
            coords()[0], coords()[8], list(mesh().select_history), mesh().faces.active)
        reset(base)
        tool('target')
        assert coords()[8:] == base[8:]
        # Split the shared edge and click only the copy on the right.
        reset(base[:4] + [(u + .13, v) for u, v in base[4:8]] + base[8:])
        before_sew = coords()
        tool('edge')
    yield from pick((.37, .245))
    with editor(win, area):
        tool('sew_ab')
        assert coords()[4:] == before_sew[4:] and coords()[1] == coords()[4]
        reset(before_sew)
    yield from pick((.24, .245))
    with editor(win, area):
        tool('sew_ab')
        assert coords()[:4] == base[:4] and coords()[1] == coords()[4]
        reset(base)
        tool('uv')
        REPORT['shellOrder'] = True
    yield from event('MOUSEMOVE', 'NOTHING')
    with editor(win, area):
        select(points=((0, 0),))
        assert shortcuts.run(C, 'pick') == DONE
    yield from press('TAB')
    with editor(win, area):
        assert buttons.active_tool(C) == 'drag'
    yield from press('TAB')
    with editor(win, area):
        assert buttons.active_tool(C) == 'pick'
    for early in (False, True):
        with editor(win, area):
            select(points=((0, 0),))
        a, b = canvas(base[8])
        x, y = canvas(base[9])
        yield from event('MOUSEMOVE', 'NOTHING', a - 510, b - 440)
        yield from event('TAB', 'PRESS', a - 510, b - 440)
        with editor(win, area):
            assert buttons.active_tool(C) == 'drag'
        yield from event('LEFTMOUSE', 'PRESS', a - 510, b - 440, shift=True, key_modifier='TAB')
        yield from event('MOUSEMOVE', 'NOTHING', x - 510, y - 440, shift=True, key_modifier='TAB')
        if early:
            yield from event('TAB', 'RELEASE', x - 510, y - 440)
        yield from event('LEFTMOUSE', 'RELEASE', x - 510, y - 440, shift=True, key_modifier='NONE' if early else 'TAB')
        if not early:
            yield from event('TAB', 'RELEASE', x - 510, y - 440)
        yield from wait(4)
        with editor(win, area):
            assert buttons.active_tool(C) == 'pick' and selected() == [1, 0, 2], (buttons.active_tool(C), selected())
            assert coords() == base
            assert not shortcuts._paint_timers and not win.modal_operators
    REPORT['temporaryPaint'] = True
    from axismeld.uv_editor import precision

    def stepped(tool_key, start, end, *, held=False, cancel=False):
        yield from press(tool_key)
        a, b = canvas(start)
        x, y = canvas(end)
        yield from event('MOUSEMOVE', 'NOTHING', a - 510, b - 440)
        if held:
            yield from event('J', 'PRESS', a - 510, b - 440)
        # Simulated mouse events need the held non-modifier key explicitly.
        mods = {'key_modifier': 'J'} if held else {}
        yield from event('LEFTMOUSE', 'PRESS', a - 510, b - 440, **mods)
        yield from event('MOUSEMOVE', 'NOTHING', x - 510, y - 440, **mods)
        with editor(win, area):
            assert precision._active, (tool_key, buttons.active_tool(C),
                                      [op.bl_idname for op in C.window.modal_operators])
            assert coords() == base
        screenshot('step-' + tool_key)
        if cancel:
            yield from event('ESC', 'PRESS', x - 510, y - 440)
            yield from event('ESC', 'RELEASE', x - 510, y - 440)
        yield from event('LEFTMOUSE', 'RELEASE', x - 510, y - 440, **mods)
        if held:
            yield from event('J', 'RELEASE', x - 510, y - 440)
        with editor(win, area):
            assert not precision._active and not precision._held and coords('Baked') == second

    with editor(win, area):
        select(0, 1)
        tool('reset_pivot')
        fields.move_snap, fields.move_increment = 'OFF', .1
    yield from stepped('W', (.56, .5), (.674, .58), held=True, cancel=True)
    with editor(win, area):
        assert coords() == base
    yield from stepped('W', (.56, .5), (.674, .58), held=True)
    with editor(win, area):
        assert math.dist(coords()[0], (.18, .24)) < 1e-6 and fields.move_snap == 'OFF', coords()[0]
        reset(base)
        fields.axis, fields.move_snap = 'U', 'STEP'
    yield from stepped('W', (.56, .5), (.674, .58))
    with editor(win, area):
        assert math.dist(coords()[0], (.18, .14)) < 1e-6 and coords()[8:] == base[8:]
        reset(base)
        fields.axis, fields.move_snap = 'OFF', 'OFF'
        fields.angle_snap, fields.angle_increment = 'STEP', 30.
    yield from stepped('E', (.5, .245), (.5, .37))
    with editor(win, area):
        assert math.dist(coords()[0], (.24 - .16 * math.cos(math.pi / 6) + .105 / 2,
                                      .245 - .16 / 2 - .105 * math.cos(math.pi / 6))) < .00001, coords()[0]
        reset(base)
        fields.angle_snap, fields.angle_increment = 'OFF', 15.
        fields.scale_snap, fields.scale_increment = 'STEP', .5
    yield from stepped('R', (.5, .245), (.65, .245))
    with editor(win, area):
        assert math.dist(coords()[0], (0., .0875)) < 1e-6, coords()[0]
        reset(base)
    yield from stepped('R', (.5, .245), (.025, .245))
    with editor(win, area):
        assert coords() == base
        fields.scale_snap, fields.scale_increment = 'OFF', 1.
        REPORT['stepSnapDrags'] = True
    yield from press('Q')
    yield from event('MOUSEMOVE', 'NOTHING')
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
        assert shell_count() == 3 and not seams() and coords() != base
    yield from press('Z', ctrl=True)
    with editor(win, area):
        assert not seams() and shell_count() == 2 and coords() == base
    yield from press('X', shift=True)
    with editor(win, area):
        assert not seams() and shell_count() == 3
    yield from press('S', shift=True)
    with editor(win, area):
        assert not seams() and shell_count() == 2
        select(0)
        tool('face')
    yield from press('X', shift=True, ctrl=True)
    with editor(win, area):
        assert shell_count() == 3
    yield from press('A', shift=True, ctrl=True)
    with editor(win, area):
        assert selected() == [4, 4, 4] and all(face.select for face in mesh().faces)
    yield from press('I', shift=True, ctrl=True)
    with editor(win, area):
        assert selected() == [0, 0, 0] and not any(face.select for face in mesh().faces)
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
        assert display.state(C).get('shade') and not marking._active
        C.preferences.view.use_axismeld_blender_ui = True
        display._sync(C)
        assert not display._handlers
        assert not shortcuts.enabled(C)
    yield from wait(8)
    yield from press('FOUR')
    assert C.tool_settings.use_uv_select_island and space.uv_editor.show_faces
    REPORT.update(shortcuts=len(uv.SHORTCUTS), marking=len(uv.MARKING_KEYS), undo=True,
                  compatible=True, modalCleanup=True, playback=False)


def tools_checks():
    """Exercise menu options, action modifiers and canvas tools in a clean window."""
    from axismeld.uv_editor import options
    yield from wait(12)
    main = next(w for w in C.window_manager.windows if not w.parent)
    view = max((a for a in main.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    with editor(main, view):
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from wait(12)
    window = next(w for w in C.window_manager.windows if w.parent == main)
    area = window.screen.areas[0]
    side = next(r for r in area.regions if r.type == 'UI')
    left, top = side.x, side.y + side.height
    C.preferences.view.show_tooltips = False
    C.preferences.view.language = 'zh_HANS'
    C.preferences.view.use_translate_interface = True
    with editor(window, area):
        obj = fixture()
        for name in ('Wood', 'Metal', 'Body'):
            obj.data.materials.append(bpy.data.materials.new(name))
        obj.data.polygons[1].material_index = 1
        obj.active_material_index = 1
        edit()
        assert bpy.ops.image.view_all(fit_view=True) == DONE
        assert bpy.ops.ed.undo_push(message='UV Set and Material ID test') == DONE
        base = coords()
        select(0, 1, 2)
        area.tag_redraw()
    yield from wait(16)
    assert abs(C.preferences.system.ui_scale - 1) < .01 and side.width == 280
    assert side.active_panel_category == 'UV Toolkit'

    def capture(name):
        with editor(window, area):
            path = WORK / (name + '.png')
            assert bpy.ops.screen.screenshot(filepath=str(path)) == DONE
            REPORT.setdefault('screenshots', {})[name] = digest(path)

    def panel(x, y):
        return send(window, left + x, top - y)

    fields = C.window_manager.axismeld_uv_fields
    fields.expanded = tuple(i in {5, 11} for i in range(12))
    area.tag_redraw()
    yield from wait()
    capture('align')
    with editor(window, area):
        from axismeld.uv_editor import checker, display
        materials = list(obj.data.materials)
        tool('assign_checker')
        assert display.pressed(C, 'assign_checker') and display.pressed(C, 'checker')
        assert len(checker._views) == 1
    yield from wait(8)
    capture('checker-shader')
    with editor(main, view):
        assert tuple(checker._views.values())[0].get('batch')
        path = WORK / 'checker-viewport.png'
        assert bpy.ops.screen.screenshot(filepath=str(path)) == DONE
        REPORT.setdefault('screenshots', {})['checker-viewport'] = digest(path)
    with editor(window, area):
        tool('assign_checker')
        assert not checker._views and not display.pressed(C, 'checker')
        tool('checker')
        tool('assign_checker')
        tool('assign_checker')
        assert not checker._views and display.pressed(C, 'checker')
        tool('checker')
        assert list(obj.data.materials) == materials and coords() == base
        REPORT['linkedChecker'] = True
    yield from wait()
    yield from send(window, left + 62, top - 407, 'RIGHTMOUSE')
    capture('button-options')
    yield from send(window, left + 62, top - 407, 'ESC')
    with editor(window, area):
        for field in ('density', 'move_step', 'angle', 'scale'):
            old = getattr(fields, field)
            preset = bpy.ops.uv.axismeld_uv_preset
            args = dict(field=field, number=2.0)
            assert preset(operation='ADD', **args) == DONE
            assert preset(operation='ADD', **args) == {'CANCELLED'}
            assert preset(operation='USE', **args) == DONE and getattr(fields, field) == 2.0
            assert preset(operation='REMOVE', **args) == DONE and not fields.value_presets
            setattr(fields, field, old)
        REPORT['presets'] = True

    def settings_click(x, y, *, shelf=False):
        if shelf:
            window.event_simulate(type='LEFT_CTRL', value='PRESS', ctrl=True, x=left + x, y=top - y)
            yield from wait(3)
        # Menu operators read the held keyboard state, not the mouse event's own flags.
        for kind, state in [('LEFT_SHIFT', 'PRESS'), ('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'),
                            ('LEFTMOUSE', 'RELEASE'), ('LEFT_SHIFT', 'RELEASE')]:
            window.event_simulate(type=kind, value=state, x=left + x, y=top - y,
                                  ctrl=shelf, shift=(kind, state) != ('LEFT_SHIFT', 'RELEASE'))
            yield from wait(4)
        if shelf:
            window.event_simulate(type='LEFT_CTRL', value='RELEASE', x=left + x, y=top - y)
            yield from wait(4)

    yield from settings_click(62, 407, shelf=True)
    with editor(window, area):
        from axismeld.uv_editor import shelf
        assert shelf.items(C) == [('normalize', 0)] and coords() == base
        assert shelf.update(C, 'split', 0) == DONE
        assert bpy.ops.uv.axismeld_uv_shelf(action='normalize', operation='DIVIDER') == DONE
        assert shelf.items(C) == [('normalize', 0), None, ('split', 0)]
        assert shelf.update(C, 'mat_assign', 3) == {'CANCELLED'}
        assert shelf.update(C, 'activate_sets', 1) == {'CANCELLED'}
        assert bpy.ops.uv.axismeld_uv_shelf(action='normalize', operation='DIVIDER') == DONE
        assert bpy.ops.uv.axismeld_uv_shelf(action='split', operation='LEFT') == DONE
        assert shelf.items(C) == [('split', 0), ('normalize', 0)]
    yield from wait(6)
    capture('custom-shelf')
    yield from settings_click(62, 407, shelf=True)
    with editor(window, area):
        assert shelf.items(C) == [('split', 0)] and coords() == base
        tool('shelf')
        assert not display.state(C)['shelf']
        REPORT['shelf'] = True
    yield from settings_click(62, 407)
    capture('normalize-dialog')
    yield from send(window, left - 150, top - 240, 'ESC')
    with editor(window, area):
        assert coords() == base and not fields.is_property_set('fill_square')
        assert bpy.ops.wm.call_menu('INVOKE_DEFAULT', name='IMAGE_MT_axismeld_uv_modify') == {'INTERFACE'}
    yield from wait()
    capture('menu-options')
    yield from send(window, left - 150, top - 240, 'ESC')
    yield from settings_click(62, 407)
    yield from send(window, left + 62, top - 407, 'RET')
    with editor(window, area):
        assert fields.is_property_set('fill_square') and coords() == base
    yield from panel(62, 407)
    with editor(window, area):
        assert coords() != base
    REPORT['options'] = True
    with editor(window, area):
        reset(base)
        baked = coords('Baked')
        select(0, 1, 2)
        fields.lattice_u, fields.lattice_v = 5, 4
        fields.lattice_smooth = True
    for key, a, b in (
            ('lattice', base[0], (.12, .17)), ('smooth', base[0], (.17, .14)),
            ('smudge', base[0], (.12, .16)), ('unfold_tool', base[0], (.11, .14))):
        with editor(window, area):
            reset(base)
            if key == 'smooth':
                select(0, 1)
        yield from stroke(window, area, key, a, b, cancel=True)
        assert coords() == base, key
        yield from stroke(window, area, key, a, b)
        current = coords()
        assert current[:8] != base[:8] and current[8:] == base[8:] and current[1] == current[4], key
    with editor(window, area):
        reset(base)
        select()
        fields.shell_gap = .02
    yield from stroke(window, area, 'move_shell', (.12, .18), (.74, .18))
    result = coords()
    assert result[8:] == base[8:] and abs(result[8][0] - result[5][0] - .02) < .001, result
    with editor(window, area):
        reset(base)
        fields.shell_collision = False
    yield from stroke(window, area, 'move_shell', (.12, .18), (.74, .18))
    assert coords()[5][0] > .95
    with editor(window, area):
        reset(base)
        select(edge=True)
        bent = base[:5] + [(.47, .11)] + base[6:]
        reset(bent)
        assert bpy.ops.uv.axismeld_uv_stroke('INVOKE_REGION_WIN', action='symmetrize') == DONE
        assert math.dist(coords()[5], base[5]) < .00001
        reset(bent)
        fields.brush_strength = 1
        fields.symmetry_flood = True
    yield from stroke(window, area, 'symmetry_brush', bent[5], bent[5])
    assert math.dist(coords()[5], base[5]) < .00001 and coords('Baked') == baked
    with editor(window, area):
        reset(base)
        select(0, 1)
        fields.measure_mode = 'PIXEL'
        tool('measure')
        assert abs(fields.distance - math.hypot(.32, .21) * fields.texture_size) < .001
    yield from wait(4)
    capture('measure')
    yield from send(window, 310, 430, 'ESC')
    with editor(window, area):
        from axismeld.uv_editor import shortcuts
        assert bpy.ops.image.view_all(fit_view=True) == DONE
        # Exercise Blender's real active tools as well as the catalog labels.
        for command, tool_id in buttons.TOOLS.items():
            assert shortcuts.run(C, command) == DONE, (command, tool_id)
            active = C.workspace.tools.from_space_image_mode('UV', create=False)
            assert active and active.idname == tool_id, (command, active and active.idname)
        assert shortcuts.run(C, 'pick') == DONE
        REPORT['activeTools'] = len(buttons.TOOLS)
        fields.symmetry = fields.limit = 'OFF'
        select(2)
    yield from wait()

    def point_click(i):
        with editor(window, area):
            x, y = C.region.view2d.view_to_region(*base[i], clip=False)
            x, y = x + C.region.x, y + C.region.y
        return send(window, x, y)

    for cancel in (True, False):
        with editor(window, area):
            assert shortcuts.run(C, 'path_tool') == {'RUNNING_MODAL'}
        yield from point_click(0)
        yield from point_click(5)
        yield from point_click(8)  # Separate shell must not connect to a coincident guide.
        yield from point_click(2)
        yield from send(window, 440, 385, 'BACK_SPACE')
        yield from point_click(6)
        with editor(window, area):
            assert selected() == [0, 0, 4] and brush._active
        capture('path-preview')
        yield from send(window, 440, 385, 'ESC' if cancel else 'RET')
        with editor(window, area):
            assert not brush._active and coords() == base and coords('Baked') == baked
            if cancel:
                assert selected() == [0, 0, 4] and buttons.active_mask(C.tool_settings) == 'uv'
            else:
                assert buttons.active_mask(C.tool_settings) == 'edge'
                assert [sum(l.uv_select_edge for l in f.loops) for f in mesh().faces] == [1, 2, 0]
    capture('path-edges')
    REPORT['shortestPath'] = True
    with editor(window, area):
        material = C.edit_object.data.materials[0]
        node = material.node_tree.nodes.new('ShaderNodeTexImage')
        node.image = bpy.data.images.new('Pattern', 64, 32, alpha=True)
        C.space_data.image = node.image
        links = dict(owner=C.active_object.session_uid, image=node.image.session_uid,
                     node=node.name, material=material.session_uid)
        tool('by_image')
        assert selected() == [4, 0, 4]
        pictures = len(bpy.data.images)
    for dialog, op, args in (
            ('color-preview', bpy.ops.uv.axismeld_uv_colors, {}),
            ('warp', bpy.ops.uv.axismeld_uv_warp, {}),
            ('texture-link', bpy.ops.uv.axismeld_uv_link_texture, links),
            ('display-options', bpy.ops.uv.axismeld_uv_options, {'action': 'shade'}),
            ('uv-unfold', bpy.ops.uv.axismeld_uv_options, {'action': 'unfold'})):
        with editor(window, area):
            assert op('INVOKE_REGION_WIN', **args) == {'RUNNING_MODAL'}, dialog
        yield from wait(5)
        capture(dialog)
        yield from send(window, 440, 385, 'ESC')
        with editor(window, area):
            assert not node.inputs['Vector'].is_linked and len(bpy.data.images) == pictures
            assert coords() == base and coords('Baked') == baked
    with editor(window, area):
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
        obj, fields = C.active_object, C.window_manager.axismeld_uv_fields
        saved = geometry(obj), [tuple(p.vector) for p in obj.data.uv_layers.active.uv]
        fields.object_wire_color = (.05, .92, .72)
        fields.object_wire_alpha = .8
        fields.wire_color = (.1, .5, .9)
        fields.wire_tint = True
        tool('wire')
        tool('stats')
        tool('view_all')
    yield from wait(7)
    capture('object-wire')
    with editor(window, area):
        cache = display.state(C)['cache']
        assert cache[3] == (2, 3, 10) and cache[4]['selected'] == 0
        assert len(cache[5]) == 22
        assert fields.object_wire_color[0] != fields.wire_color[0]
        from axismeld.uv_editor.navigation import visible_bounds
        left, bottom, right, top = visible_bounds(C)
        for point in cache[5]:
            x, y = C.region.view2d.view_to_region(*point, clip=False)
            assert left <= x <= right and bottom <= y <= top, (x, y, left, right, bottom, top)
        tool('shade')
    yield from wait(6)
    with editor(window, area):
        assert any(display.state(C)['cache'][6])
        assert saved == (geometry(obj), [tuple(p.vector) for p in obj.data.uv_layers.active.uv])
        assert C.mode == 'OBJECT'
        tool('wire')
        tool('stats')
        REPORT['objectOverlay'] = True
        assert bpy.ops.uv.axismeld_uv_options('INVOKE_REGION_WIN', action='checker') == {'RUNNING_MODAL'}
    yield from wait()
    capture('object-preview-settings')
    yield from send(window, 440, 385, 'ESC')
    REPORT['dialogCancellation'] = True
    REPORT.update(shellCollision=True, topologyMirror=True, pixelDistances=True)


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
if STAGE in WINDOW_STAGES:
    assert not bpy.app.background
    steps = {'menu': menu_checks, 'click': click, 'keys': key_checks, 'manage': manage,
             'tools': tools_checks, 'shell': shell_checks, 'rings': shell_checks, 'branches': shell_checks}[STAGE]()
    bpy.app.timers.register(tick, first_interval=.6)
else:
    assert bpy.app.background
    {'create': create, 'reopen': reopen}[STAGE]()
    passed()
