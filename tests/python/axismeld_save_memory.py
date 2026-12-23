# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare raw and compressed saves in one isolated Windows session. This is a diagnostic, not a leak test."""
import hashlib
import json
import os
from pathlib import Path
import re
from statistics import median
import sys
import tempfile
import time
import traceback


# Use the same scene and destination for the whole ABA sequence.
PHASES = (('plain', False, 32), ('compressed', True, 160), ('plain_after', False, 32), ('idle', None, 20))
KEYS = ('blenderMiB', 'privateMiB', 'rssMiB', 'handles', 'gdi', 'user')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    import argparse
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('Requires the Windows private desktop runner')
    exe = args.blender.resolve(strict=True)
    script = Path(__file__).resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    log = out / 'window.log'
    identity = digest(exe), digest(script)
    with tempfile.TemporaryDirectory(dir=out, prefix='profile-') as profile:
        env = isolated_environment(profile)
        env.update(LOCALAPPDATA=str(Path(profile) / 'local'), AXISMELD_MEMORY_DIR=str(out))
        cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--python-exit-code', '1',
               '--window-geometry', '80', '80', '1420', '850', '--python', str(script)]
        proc = run_private(cmd, env, log, timeout=300)
    text = log.read_text(encoding='utf8', errors='replace')
    assert proc['returncode'] == proc['foreground'] == 0 and proc['samples'] > 0, proc
    assert 'SAVE_OBSERVATION_COMPLETE' in text and 'Blender quit' in text, text[-600:]
    assert 'Traceback' not in text and 'Not freed memory blocks' not in text
    assert identity == (digest(exe), digest(script))
    rows = [json.loads(s) for s in (out / 'samples.jsonl').read_bytes().splitlines()]
    assert len({r['pid'] for r in rows}) == 1
    assert [(r['phase'], r['index']) for r in rows] == [
        (phase, i) for phase, _, count in PHASES for i in range(1, count + 1)]
    phases = {}
    for phase, _, count in PHASES:
        group = [r for r in rows if r['phase'] == phase]
        phases[phase] = {k: [round(median(r[k] for r in group[i * count // 4:(i + 1) * count // 4]), 2)
                             for i in range(4)] for k in KEYS}
        print(phase, phases[phase], flush=True)
    result = dict(status='OBSERVED', binarySha256=identity[0], scriptSha256=identity[1],
                  samplesSha256=digest(out / 'samples.jsonl'), process=proc, quarterMedians=phases)
    (out / 'summary.json').write_text(json.dumps(result, indent=2), encoding='utf8')


def observe(bpy, directory):
    import gpu
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    from axismeld_tool_endurance import resources

    print('ENDURANCE_GRAPHICS', os.getpid(), gpu.platform.backend_type_get(), time.time_ns(), flush=True)
    ctx = bpy.context
    assert not bpy.app.background and not bpy.app.online_access and os.environ['AXISMELD_TEST_DESKTOP']
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert directory == root.parent and Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
    assert not bpy.data.filepath
    prefs = ctx.preferences
    prefs.use_preferences_save = False
    prefs.view.use_translate_interface = False
    prefs.view.show_splash = False
    prefs.filepaths.use_auto_save_temporary_files = False
    prefs.filepaths.save_version = 0
    target = root / 'snapshot.blend'
    win = ctx.window_manager.windows[0]
    yield 1.0
    with ctx.temp_override(window=win):
        ensure_factory_objects()
        scene, layer = ctx.scene, ctx.view_layer
        original = {obj.session_uid for obj in scene.objects}
    assert original
    start = time.monotonic()
    with (directory / 'samples.jsonl').open('x', encoding='utf8') as stream:
        for phase, compress, count in PHASES:
            for i in range(1, count + 1):
                if compress is not None:
                    with ctx.temp_override(window=win):
                        assert bpy.ops.wm.save_as_mainfile(
                            filepath=str(target), copy=True, check_existing=False, compress=compress,
                        ) == {'FINISHED'}
                    assert not bpy.data.filepath
                    with target.open('rb') as saved:
                        magic = saved.read(7)
                    assert magic.startswith(bytes.fromhex('28b52ffd') if compress else b'BLENDER'), magic
                yield 1.0 if compress is None else 0.075
                assert {obj.session_uid for obj in scene.objects} == original
                stats = scene.statistics(layer)
                match = re.search(r'Memory:\s*([\d.]+)\s*(KiB|MiB|GiB)', stats)
                assert match, stats
                memory = float(match[1]) * {'KiB': 1 / 1024, 'MiB': 1, 'GiB': 1024}[match[2]]
                row = dict(phase=phase, index=i, pid=os.getpid(), elapsed=round(time.monotonic() - start, 3),
                           bytes=target.stat().st_size, blenderMiB=memory, **resources())
                stream.write(json.dumps(row) + '\n')
                stream.flush()
    print('SAVE_OBSERVATION_COMPLETE', flush=True)


def window(bpy):
    iterator = observe(bpy, Path(os.environ['AXISMELD_MEMORY_DIR']).resolve(strict=True))

    def tick():
        try:
            return next(iterator)
        except StopIteration:
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except Exception:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)

    bpy.app.timers.register(tick, first_interval=1.5)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    if 'bpy' in sys.modules:
        import bpy
        window(bpy)
    else:
        launch()
