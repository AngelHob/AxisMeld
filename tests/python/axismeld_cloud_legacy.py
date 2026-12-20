# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One background shelf migration. Run with external python -B --blender PATH and --output NEWDIR."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

MARKER = 'AXISMELD_CLOUD_LEGACY_PASS'


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    log = root / 'host.log'
    print(log, flush=True)
    with log.open('xb') as stream:
        result = subprocess.run([str(exe), '--background', '--factory-startup', '--disable-autoexec',
                                 '--offline-mode', '--python-exit-code', '1', '--python', str(Path(__file__).resolve()),
                                 '--', 'isolated-shelf'], cwd=root, env=env, stdout=stream,
                                stderr=subprocess.STDOUT, timeout=120)
    if result.returncode or MARKER.encode() not in log.read_bytes().splitlines():
        raise SystemExit(f'Failed or missing completion marker ({result.returncode}). See {log}')
    print(MARKER)


def host():
    import bpy
    from bl_ui import space_axismeld_shelf as shelf

    if not __debug__ or not bpy.app.background or not bpy.app.factory_startup:
        raise RuntimeError('Requires factory background process with assertions enabled')
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_cloud_retirement_test import RETIRED as retired
    keys = tuple('#' + key for key in retired)
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    config = root / 'user' / 'config'
    assert Path.cwd().resolve() == root and Path(bpy.app.tempdir).resolve().is_relative_to(root)
    assert config.resolve(strict=True) == config == Path(bpy.utils.user_resource('CONFIG')).resolve()
    profile = shelf.path()
    assert profile.resolve() == config / 'axismeld' / 'shelves.json'
    assert not profile.is_symlink() and not profile.exists()
    profile.parent.mkdir(exist_ok=True)
    assert not list(profile.parent.glob('shelves.json*'))
    bpy.context.preferences.use_preferences_save = False
    tab = 'Local Migration'
    neighbor = '#maya.common.select.all'
    move = dict(key='move', label='ReCap', tip='Local move', icon='', badge='',
                popup=['selection.clear'], double_click='selection.grow')
    former = dict(key=keys[0], label='Move', tip='', icon='', badge='', popup=['selection.clear'])
    pages = deepcopy(shelf._DEFAULTS)
    pages[tab] = [move, '|', former, *keys[1:], '|', neighbor, 'rotate']
    pages['Retired Only'] = list(keys)
    raw = json.dumps({'schema_version': 4, 'shelves': pages}, ensure_ascii=False).encode()
    with profile.open('xb') as stream:
        stream.write(raw)
    expected = deepcopy(pages)
    expected[tab] = [move, '|', '|', neighbor, 'rotate']
    expected['Retired Only'] = []

    def check_loaded():
        shelf._reload()
        assert not shelf._problem, shelf._problem
        assert list(shelf.pages().items()) == list(expected.items())
        assert shelf._revision == hashlib.sha256(profile.read_bytes()).digest()
        assert shelf._COMMANDS[neighbor]['command'] == 'selection.select_all'
        assert shelf._binding_id(neighbor, tab) == 'selection.select_all'
        for key in keys:
            assert key not in shelf._COMMANDS and key not in shelf._ALLOWED, key
            assert not shelf._binding_id(key, tab), key
        assert all(node.get('command') not in {'generate.character_generator', 'generate.recap'}
                   for node in shelf._COMMANDS.values())

    check_loaded()
    backup = profile.with_name('shelves.json.bak')
    assert profile.read_bytes() == raw and not backup.exists()

    class Report:
        @staticmethod
        def report(level, message):
            raise RuntimeError(f'{level} {message}')

    edit = deepcopy(shelf.pages())
    edit[tab].append('scale')
    assert shelf._save(Report(), bpy.context, edit, tab) == {'FINISHED'}
    expected[tab].append('scale')
    assert backup.read_bytes() == raw
    saved = profile.read_bytes()
    assert json.loads(saved) == {'schema_version': 4, 'shelves': expected}
    check_loaded()
    assert profile.read_bytes() == saved and backup.read_bytes() == raw
    print(MARKER, flush=True)


if __name__ == '__main__':
    if sys.argv[-2:] == ['--', 'isolated-shelf']:
        host()
    else:
        launch()
