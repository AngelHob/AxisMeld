# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run Tide07 plugin checks in a new output directory, using no personal settings."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
F2_SHA = 'dc8f19637a61c332b3eb937a6b86e2363511cbb29a9a22ea8571fe7d924ab05c'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def user_addon(profile, path):
    if sha(path) != F2_SHA:
        raise ValueError("Require verified F2 1.8.5 archive")
    with zipfile.ZipFile(path) as z:
        names = sorted(z.namelist())
        assert names == ['__init__.py', 'blender_manifest.toml']
        root = Path(profile['BLENDER_USER_EXTENSIONS']) / 'user_default' / 'f2'
        root.mkdir(parents=True)
        for name in names:
            (root / name).write_bytes(z.read(name))


def run():
    if not __debug__:
        raise ValueError('Do not use -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', required=True, choices=['cpu', 'asset', 'shot', 'gui'])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--project', type=Path)
    parser.add_argument('--f2', type=Path)
    parser.add_argument('--mwk', type=Path)
    a = parser.parse_args()
    out = a.output.resolve()
    repo = a.repo.resolve(strict=True)
    exe = a.blender.resolve(strict=True)
    if a.mode == 'gui' and not a.f2:
        parser.error('--f2 required for GUI mode')
    if a.mode in {'asset', 'shot'} and not a.project:
        parser.error('--project required for asset or shot mode')
    if a.project and a.mode not in {'asset', 'shot'}:
        parser.error('--project is only used in asset or shot mode')
    if a.project and out.is_relative_to(a.project.resolve()):
        parser.error('Output must be outside the source project')
    out.mkdir(parents=True)
    info = dict(mode=a.mode, binarySha256=sha(exe), launcherSha256=sha(Path(__file__)),
                scripts={}, runs={}, originals={})
    sys.path.insert(0, str(repo / 'tests' / 'python'))
    from axismeld_test_environment import isolated_environment
    if a.project:
        project = a.project.resolve(strict=True)
        files = [project / 'assets' / 'Tide07.blend', project / 'textures' / 'HullMark.png']
        if a.mode == 'shot':
            files.append(project / 'shots' / 'Tide07.blend')
        for path in files:
            rel = path.relative_to(project)
            copy = out / 'project' / rel
            copy.parent.mkdir(parents=True, exist_ok=True)
            info['originals'][rel.as_posix()] = sha(path)
            shutil.copyfile(path, copy)
            assert sha(path) == sha(copy)
    stages = {'cpu': ['rigify', 'rig_back', 'export', 'glb', 'fbx', 'svg', 'open'],
              'asset': ['export', 'glb', 'fbx', 'svg', 'open', 'bvh', 'bvh_back', 'pose_make', 'pose_back'],
              'shot': ['shot_glb', 'shot_glb_back', 'shot_fbx', 'shot_fbx_back', 'gn_glb', 'gn_glb_back'],
              'gui': ['tools', 'nodes_back']}[a.mode]
    errors = []
    for stage in stages:
        log = out / (stage + '.log')
        temp = out / ('profile-' + stage)
        temp.mkdir()
        cfg = isolated_environment(temp)
        cfg.pop('TIDE_MWK', None)
        cfg.update(TIDE_STAGE=stage, TIDE_MODE=a.mode, TIDE_DIR=str(out))
        gui = stage == 'tools'
        if gui:
            from axismeld_monitor_runner import run_private
            user_addon(cfg, a.f2)
            info['f2ArchiveSha256'] = F2_SHA
        if a.mwk and stage == 'rigify':
            cfg['TIDE_MWK'] = str(a.mwk.resolve(strict=True))
        script = HERE / ('tools.py' if gui else ('cpu.py' if stage == 'nodes_back' else 'background.py'))
        info['scripts'].setdefault(script.name, sha(script))
        assert sha(script) == info['scripts'][script.name]
        flags = ['--window-border', '--window-geometry', '80', '80', '1440', '900',
                 '--enable-event-simulate'] if gui else ['--background', '--factory-startup', '--threads', '2']
        cmd = [str(exe), *flags, '--offline-mode', '--disable-autoexec',
               '--python-exit-code', '1', '--python', str(script)]
        print('BEGIN', stage, flush=True)
        if gui:
            result = run_private(cmd, cfg, log, timeout=120)
        else:
            with log.open('xb') as s:
                p = subprocess.run(cmd, cwd=out, env=cfg, stdout=s, stderr=subprocess.STDOUT, timeout=130)
            result = {'returncode': p.returncode}
        text = log.read_text('utf8', errors='replace')
        path = out / (stage + '.json')
        result.update(logSha256=sha(log))
        banned = ('Traceback (most recent call last)', 'EXCEPTION_ACCESS_VIOLATION',
                  'Not freed memory blocks', 'WARNING: embedding file', 'ResourceWarning')
        result['diagnostics'] = [token for token in banned if token in text]
        shutdown = re.search(r'Releasing Python references to (\d+) remaining ID', text)
        result['remainingIDsAtExit'] = int(shutdown[1]) if shutdown else text.count('ID: NTNTShader Nodetree Inlined')
        result['emptyEmitterWarning'] = "Mesh 'Bubble columns' has no primitives" in text
        result['armatureNameWarning'] = 'Armature must be the parent of skinned mesh' in text
        if path.exists():
            result['report'] = json.loads(path.read_text('utf8'))
        result['passed'] = (not result['returncode'] and not result.get('foreground') and path.exists() and
                            not result['diagnostics'] and
                            'TIDE_STAGE_OK ' + stage in text and 'Blender quit' in text)
        info['runs'][stage] = result
        print(stage, result['passed'], flush=True)
        if not result['passed']:
            errors.append(stage)
            print(text[-650:])
    assert all(sha(HERE / name) == value for name, value in info['scripts'].items())
    assert sha(exe) == info['binarySha256'] and sha(Path(__file__)) == info['launcherSha256']
    if a.project:
        for name, value in info['originals'].items():
            assert sha(project / name) == sha(out / 'project' / name) == value
    info.update(status='FAIL' if errors else 'PASS', errors=errors)
    (out / 'summary.json').write_text(json.dumps(info, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print('TIDE_PLUGIN_SUMMARY', info['status'], errors)
    return int(bool(errors))


if __name__ == '__main__':
    raise SystemExit(run())
