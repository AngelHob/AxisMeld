# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare installed AxisMeld interface entries in two offline factory processes.

Use trusted local builds. The report covers registry keys and bindings. It cannot
prove that a control is visible, can be clicked, or acts on the correct area.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def inventory():
    # Import the installation being measured, never the source checkout.
    from axismeld.commands import COMMANDS
    from axismeld.menubar_actions import ACTIONS
    from axismeld.hotbox_catalog import default_catalog
    from bl_ui import space_axismeld_menubar as bar, space_axismeld_shelf as shelf

    def walk(nodes):
        for node in nodes:
            yield node
            yield from walk(node.get('children', ()))

    def destination(row):
        return row.get('command') or row.get('action_key') or row.get('native_key')

    return {
        'commands': sorted(COMMANDS),
        'menu_actions': sorted(ACTIONS),
        'panels': sorted(shelf._TARGETS),
        'tools': sorted(set(shelf._TOOLS) | set(shelf._PRIMITIVES)),
        'shelf': sorted(shelf._ALLOWED),
        'hotbox_commands': sorted({row['command'] for row in walk(default_catalog()) if row.get('command')}),
        'menu_ids': sorted(bar._NODES),
        'menu_entries': sorted(key + '=' + destination(row) for key, row in bar._NODES.items() if destination(row)),
        'shortcuts': sorted(str((key, cmd.key, cmd.ctrl, cmd.alt, cmd.shift, cmd.oskey))
                            for key, cmd in COMMANDS.items() if cmd.key),
    }


def save(path, data):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def measure(executable, output, label):
    # Keep add-ons, settings, caches and temporary files out of the other installation.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tests/python'))
    from axismeld_test_environment import isolated_environment

    with tempfile.TemporaryDirectory(dir=output, prefix=label + '-') as temp:
        root = Path(temp)
        log = output / (label + '.log')
        with log.open('xb') as stream:
            run = subprocess.run(
                [str(executable), '--background', '--offline-mode', '--factory-startup', '--disable-autoexec',
                 '--python-exit-code', '1', '--python', str(Path(__file__).resolve())],
                cwd=root, env=isolated_environment(root), timeout=180, stdout=stream, stderr=subprocess.STDOUT)
        if run.returncode or not (root / 'keys.json').is_file():
            raise RuntimeError(f'Cannot inspect {executable}. See {log}')
        data = json.loads((root / 'keys.json').read_text(encoding='utf-8'))
        if not all(data.values()):
            raise RuntimeError(f'Empty registry in {executable}')
        save(output / (label + '.json'), data)
        return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', required=True, type=Path)
    parser.add_argument('--blender', required=True, type=Path, help='Candidate AxisMeld executable')
    parser.add_argument('--output', required=True, type=Path, help='New report directory')
    args = parser.parse_args()
    previous, candidate = (path.resolve(strict=True) for path in (args.previous, args.blender))
    if previous.samefile(candidate):
        parser.error('Choose two different installations')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    before = measure(previous, output, 'previous')
    after = measure(candidate, output, 'candidate')
    report = {}
    for key, old in before.items():
        new = after[key]
        missing = sorted(set(old) - set(new))
        added = sorted(set(new) - set(old))
        report[key] = dict(previous=len(old), current=len(new), missing=missing, added=added)
        print(f'{key}  {len(old)} -> {len(new)}  missing {len(missing)}  added {len(added)}')
    save(output / 'inventory.json', report)
    return int(any(row['missing'] for row in report.values()))


if 'bpy' in sys.modules:
    import bpy
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    if not bpy.app.background or not bpy.app.factory_startup or not Path(bpy.app.tempdir).resolve().is_relative_to(root):
        raise RuntimeError('Use the standalone inventory runner')
    save(root / 'keys.json', inventory())
elif __name__ == '__main__':
    sys.exit(main())
