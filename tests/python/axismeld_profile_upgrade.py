# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Selection -> candidate -> restart, with separate disposable Maya and Industry profiles."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


MAYA = 'AxisMeld_Maya_2026'
INDUSTRY = 'Industry_Compatible'
PLUGIN = 'axm_upgrade_probe'
PERSONAL = {'schema_version': 1, 'bindings': {
    'selection.vertex_mode': {'type': 'ONE', 'alt': True},
    'selection.edge_mode': {'type': 'TWO', 'alt': True},
    'selection.face_mode': {'type': 'FIVE', 'alt': True},
    'selection.clear': {'type': 'Z', 'alt': True},
}}

# A private legacy add-on, not an extension downloaded into a shared repository.
ADDON = """
bl_info = {'name': 'RC key probe', 'blender': (4, 0, 0), 'category': '3D View'}
import bpy
items = []
hits = 0

class WM_OT_axm_upgrade_probe(bpy.types.Operator):
    bl_idname = 'wm.axm_upgrade_probe'
    bl_label = 'RC key probe'

    def execute(self, context):
        global hits
        hits += 1
        return {'FINISHED'}

def register():
    bpy.utils.register_class(WM_OT_axm_upgrade_probe)
    km = bpy.context.window_manager.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    items.append((km, km.keymap_items.new('wm.axm_upgrade_probe', 'F19', 'PRESS', ctrl=True, shift=True)))

def unregister():
    for km, item in items:
        km.keymap_items.remove(item)
    items.clear()
    bpy.utils.unregister_class(WM_OT_axm_upgrade_probe)
"""


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment, gpu_backend_args

    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('previous', 'blender', 'output'):
        parser.add_argument('--' + arg, required=True, type=Path)
    parser.add_argument('--profile', choices=('maya', 'industry', 'both'), default='both')
    args = parser.parse_args()
    old, new = (path.resolve(strict=True) for path in (args.previous, args.blender))
    assert old != new and digest(old) != digest(new), 'Expected two different builds'
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    script = Path(__file__).resolve()
    report = dict(passed=False, script=digest(script), previous=digest(old), candidate=digest(new), steps=[])
    try:
        for profile in ('maya', 'industry'):
            if args.profile not in (profile, 'both'):
                continue
            folder = root / profile
            folder.mkdir()
            env = isolated_environment(folder)
            addon = folder / 'user/scripts/addons' / (PLUGIN + '.py')
            addon.parent.mkdir()
            addon.write_text(ADDON, encoding='utf8')
            files = [folder / 'user/config/userpref.blend', addon]
            if profile == 'maya':
                files.append(folder / 'user/config/axismeld/user.json')
            for stage, binary in (('seed', old), ('upgrade', new), ('restart', new)):
                assert not (root / 'STOP').exists()
                env.update(AXM_PROFILE_KIND=profile, AXM_PROFILE_STAGE=stage)
                log = folder / (stage + '.log')
                command = [str(binary), *gpu_backend_args(env), '--disable-autoexec', '--offline-mode', '--enable-event-simulate',
                           '--window-geometry', '80', '80', '1440', '896',
                           '--python-exit-code', '1', '--python', str(script)]
                entry = dict(profile=profile, stage=stage, binary=digest(binary))
                report['steps'].append(entry)
                assert entry['binary'] == report['previous' if stage == 'seed' else 'candidate']
                # A cold launch from the prior package can spend minutes in disk I/O.
                entry.update(run_private(command, env, log, timeout=420))
                lines = log.read_text('utf8', errors='replace').splitlines()
                entry['checks'] = [line for line in lines if line.startswith('PROFILE_CHECK ')]
                marker = f'PROFILE_STAGE_PASS {profile} {stage}'
                assert (entry['returncode'] == 0 and entry['foreground'] == 0 and entry['samples'] > 0
                        and marker in lines and not any('Traceback' in line for line in lines)), log
                entry['files'] = {p.name: digest(p) for p in files}
                if stage == 'seed':
                    saved = entry['files']
                assert saved == entry['files'], (stage, saved, entry['files'])
                print(marker, flush=True)
        report['passed'] = True
    finally:
        (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print('AXISMELD_PROFILE_UPGRADE_PASS', args.profile, flush=True)


def suite(bpy):
    import addon_utils
    import gpu

    ctx = bpy.context
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    for kind in ('SCRIPTS', 'DATAFILES', 'EXTENSIONS'):
        assert Path(bpy.utils.user_resource(kind)).resolve() == root / 'user' / kind.lower()
    profile, stage = os.environ['AXM_PROFILE_KIND'], os.environ['AXM_PROFILE_STAGE']
    preset = {'maya': MAYA, 'industry': INDUSTRY}[profile]
    assert stage in ('seed', 'upgrade', 'restart')
    config = root / 'user/config'
    separate = preset == INDUSTRY and stage != 'seed' and hasattr(bpy.app, 'axismeld_config')
    active_config = config / 'blender' if separate else config
    assert Path(bpy.utils.user_resource('CONFIG')).resolve() == active_config
    prefs = active_config / 'userpref.blend'
    user = config / 'axismeld/user.json'
    addon = root / 'user/scripts/addons' / (PLUGIN + '.py')
    assert addon.read_text(encoding='utf8') == ADDON
    keys = ctx.window_manager.keyconfigs
    ctx.preferences.use_preferences_save = False
    ctx.preferences.view.show_splash = False
    print('PROFILE_CHECK startup', profile, stage, keys.active.name, gpu.platform.backend_type_get(),
          os.getpid(), flush=True)

    def activate(name):
        assert bpy.utils.keyconfig_set(bpy.utils.preset_find(name, 'keyconfig'))
        keys.update()
        expected = 'Blender' if separate and name == MAYA else name
        assert keys.active.name == expected, (keys.active.name, expected)

    if stage == 'seed':
        assert not prefs.exists() and not user.exists()
        if preset == INDUSTRY:
            # Selecting a keymap alone does not opt into native startup.
            # Choose the compatible interface on the old version first.
            main = ctx.window
            with ctx.temp_override(window=main):
                assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
            yield .35
            dialog, pane = next((w, a) for w in ctx.window_manager.windows
                                for a in w.screen.areas if a.type == 'PREFERENCES')
            with ctx.temp_override(window=dialog, area=pane):
                switch = (bpy.ops.wm.axismeld_interface_mode if 'axismeld_interface_mode' in dir(bpy.ops.wm)
                          else getattr(bpy.ops, 'axismeld').interface_mode)
                assert switch(native=True) == {'FINISHED'}
            yield .35
            with ctx.temp_override(window=dialog, area=pane):
                assert bpy.ops.wm.window_close() == {'FINISHED'}
            yield .35
            assert ctx.window == main and keys.active.name == 'Blender'
        activate(preset)
        if preset == MAYA:
            from axismeld import runtime
            assert runtime.profile_directory().resolve() == user.parent
            user.parent.mkdir(exist_ok=True)
            user.write_text(json.dumps(PERSONAL, indent=2), encoding='utf8')
            keys.active.preferences.use_file_overrides = True
            runtime.load()
        assert addon_utils.enable(PLUGIN, default_set=True) is not None
        keys.update()
    else:
        assert prefs.is_file()
    yield .4
    assert ctx.preferences.view.use_axismeld_blender_ui == (preset == INDUSTRY)
    assert bool(ctx.window.workspace.get('axismeld_maya_layout')) == (preset == MAYA)
    assert keys.active.name == preset, (keys.active.name, preset)
    assert PLUGIN in ctx.preferences.addons and addon_utils.check(PLUGIN) == (True, True)
    module = sys.modules[PLUGIN]
    assert Path(module.__file__).resolve() == addon and module.hits == 0
    win = ctx.window
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    view = area.spaces.active
    point = dict(x=region.x + region.width // 2, y=region.y + region.height // 2)

    def tap(key, **kwargs):
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **point)
        yield .12
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type=key, value=value, **point, **kwargs)
            yield .15

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    def history_keys(personal):
        commands = {'view.undo_view_change', 'view.redo_view_change'}
        found = [(k.properties.command, k.type, bool(k.alt)) for k in keys.user.keymaps['3D View'].keymap_items
                 if k.active and k.idname == 'wm.axismeld_command' and k.properties.command in commands
                 and k.value == 'PRESS' and not (k.ctrl or k.shift or k.oskey or k.any)]
        expected = [('view.undo_view_change', 'LEFT_BRACKET', False),
                    ('view.redo_view_change', 'RIGHT_BRACKET', False), ('view.redo_view_change', 'Y', True)]
        if not personal:
            expected.append(('view.undo_view_change', 'Z', True))
        print('PROFILE_CHECK history-bindings', found, flush=True)
        assert sorted(found) == sorted(expected)

    def display():
        return (view.show_object_viewport_curve, view.show_object_viewport_mesh,
                view.overlay.show_wireframes, view.shading.show_xray)

    yield from tap('F19', ctrl=True, shift=True)
    assert module.hits == 1
    print('PROFILE_CHECK addon', PLUGIN, module.hits, flush=True)
    obj = win.view_layer.objects.active
    assert obj.type == 'MESH' and obj.select_get() and ctx.mode == 'OBJECT'
    assert view.shading.type == 'SOLID' and view.overlay.show_overlays
    before = display()
    if preset == MAYA:
        from axismeld import runtime
        assert keys.active.preferences.use_file_overrides and json.loads(user.read_text('utf8')) == PERSONAL
        print('PROFILE_CHECK personal', runtime.diagnostics, runtime.sources.get('selection.clear'), flush=True)
        assert all(runtime.sources.get(key) == 'user' for key in PERSONAL['bindings'])
        if stage != 'seed':
            history_keys(True)
        with override():
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            assert bpy.ops.mesh.select_mode(type='FACE') == {'FINISHED'}
            assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
        yield .25
        for i, key in enumerate(('ONE', 'TWO', 'FIVE')):
            yield from tap(key, alt=True)
            mode = tuple(ctx.tool_settings.mesh_select_mode)
            print('PROFILE_CHECK component', key, mode, display(), flush=True)
            assert mode == tuple(j == i for j in range(3)) and display() == before
        assert obj.data.total_face_sel > 0
        yield from tap('Z', alt=True)
        assert obj.data.total_face_sel == 0 and display() == before
        with override():
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        yield .2
        print('PROFILE_CHECK personal-alt-z deselected', flush=True)
    else:
        assert not user.exists()
        child = obj.copy()
        win.scene.collection.objects.link(child)
        child.parent = obj
        child.select_set(False)
        yield .3
        yield from tap('RIGHT_BRACKET')
        assert child.select_get() and not obj.select_get()
        yield from tap('LEFT_BRACKET')
        assert obj.select_get() and not child.select_get()
        print('PROFILE_CHECK native-hierarchy', keys.active.name, flush=True)
        if stage == 'upgrade':
            # Native profiles cannot activate AxisMeld's keymap independently.
            # The previous single-profile build used that temporary map for view history.
            activate(MAYA)
            yield .4
            if separate:
                assert ctx.preferences.view.use_axismeld_blender_ui
                assert keys.active.name == 'Blender'
                print('PROFILE_CHECK native-preset-guard', flush=True)
            else:
                history_keys(False)
            for index, key in enumerate(('ONE', 'TWO', 'FIVE')):
                yield from tap(key, alt=True)
                if separate:
                    # Blender's own Alt+number bindings must not toggle Maya display filters.
                    assert display() == before, (key, display())
                else:
                    assert display() == tuple(value ^ (j == index) for j, value in enumerate(before)), (key, display())
                    yield from tap(key, alt=True)
                    assert display() == before
            print('PROFILE_CHECK native-display' if separate else 'PROFILE_CHECK unclaimed-display-keys restored',
                  flush=True)

    if stage == 'upgrade' and separate:
        activate(INDUSTRY)
        yield .3
        assert obj.select_get() and not child.select_get()
    elif stage == 'upgrade':
        rv = view.region_3d
        distance = rv.view_distance
        rv.view_distance *= .75
        yield .5
        moved = rv.view_distance
        assert moved != distance
        for key, alt, expected in (('LEFT_BRACKET', False, distance), ('Y', True, moved),
                                   ('LEFT_BRACKET' if preset == MAYA else 'Z', preset != MAYA, distance),
                                   ('RIGHT_BRACKET', False, moved)):
            yield from tap(key, alt=alt)
            print('PROFILE_CHECK history-step', key, rv.view_distance, expected, flush=True)
            assert rv.view_distance == expected and display() == before
        if preset == INDUSTRY:
            activate(INDUSTRY)
            yield .3
            assert obj.select_get() and not child.select_get()
    assert keys.active.name == preset and module.hits == 1
    if stage == 'seed':
        assert bpy.ops.wm.save_userpref() == {'FINISHED'} and prefs.is_file()
    print('PROFILE_STAGE_PASS', profile, stage, flush=True)


def main():
    import bpy
    steps = suite(bpy)

    def tick():
        try:
            return next(steps)
        except StopIteration:
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except Exception:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
        return None

    bpy.app.timers.register(tick, first_interval=1)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if 'bpy' in sys.modules:
        main()
    else:
        launch()
