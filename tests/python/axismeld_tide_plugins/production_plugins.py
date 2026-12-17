# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run Tide07 plugin checks in a new output directory, using no personal settings."""
import argparse
import hashlib
import io
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib
import zipfile

HERE = Path(__file__).resolve().parent
F2_SHA = 'dc8f19637a61c332b3eb937a6b86e2363511cbb29a9a22ea8571fe7d924ab05c'
MODELING_PACKAGES = {
    'looptools': ('4.7.7', 30534, 'ff1ca3b3fff73094379da8b1fa2c1acbc9d88d26b7dfc73bb9de5941a6b50108'),
    'extra_mesh_objects': ('0.4.1', 133442, 'c85ce4bb2820d5af26b4dad66bf1a0fdeb4bfeffc668c5e4f098f1e416ed434b'),
}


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


def verify_modeling_package(key, path):
    # Verify the exact bytes we will read again from memory, before staging either package.
    version, size, digest = MODELING_PACKAGES[key]
    if not path or not path.is_file() or path.stat().st_size != size:
        raise ValueError(f'Require original {key} {version} archive')
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f'Unexpected archive SHA-256 for {key} {version}')
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        manifest = tomllib.loads(archive.read('blender_manifest.toml').decode('utf8'))
        assert manifest['id'] == key and manifest['version'] == version and manifest['type'] == 'add-on'
        assert not manifest.get('permissions') and not manifest.get('wheels')
    return data


def stage_modeling_packages(profile, packages):
    root = Path(profile['BLENDER_USER_EXTENSIONS']) / 'user_default'
    for key, data in packages.items():
        folder = root / key
        folder.mkdir(parents=True)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for entry in archive.infolist():
                target = folder / entry.filename
                assert target.resolve().is_relative_to(folder) and target.suffix in {'.toml', '.py', '.xml'}
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open('xb') as stream:
                    stream.write(archive.read(entry))


def run():
    if not __debug__:
        raise ValueError('Do not use -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', required=True, choices=['cpu', 'asset', 'shot', 'gui', 'extensions', 'reuse'])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--project', type=Path)
    parser.add_argument('--f2', type=Path)
    parser.add_argument('--mwk', type=Path)
    parser.add_argument('--looptools', type=Path)
    parser.add_argument('--extra-mesh-objects', type=Path)
    parser.add_argument('--rounds', type=int, help='Cycles in one background process, default 240 in reuse mode')
    a = parser.parse_args()
    out = a.output.resolve()
    repo = a.repo.resolve(strict=True)
    exe = a.blender.resolve(strict=True)
    if a.mode == 'gui' and not a.f2:
        parser.error('--f2 required for GUI mode')
    if bool(a.project) != (a.mode in {'asset', 'shot', 'extensions', 'reuse'}):
        parser.error('Pass --project exactly in asset, shot, extensions or reuse mode')
    if a.rounds is not None and (a.mode != 'reuse' or a.rounds < 2):
        parser.error('--rounds requires reuse mode and at least two rounds')
    if a.mode != 'extensions' and (a.looptools or a.extra_mesh_objects):
        parser.error('Modeling packages require extensions mode')
    if a.mode == 'extensions':
        try:
            packages = {key: verify_modeling_package(key, getattr(a, key)) for key in MODELING_PACKAGES}
        except ValueError as exc:
            parser.error(str(exc))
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
              'extensions': ['extension_edit', 'extension_reopen'],
              'reuse': ['reuse', 'reuse_back'],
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
        if a.mode == 'reuse':
            cfg.update(TIDE_ROUNDS=str(a.rounds or 240), TIDE_TESTS=str(repo / 'tests' / 'python'))
        if stage == 'extension_edit':
            stage_modeling_packages(cfg, packages)
            info['extensions'] = {key: dict(version=version, size=size, sha256=digest)
                                  for key, (version, size, digest) in MODELING_PACKAGES.items()}
        gui = stage == 'tools'
        if gui:
            from axismeld_monitor_runner import run_private
            user_addon(cfg, a.f2)
            info['f2ArchiveSha256'] = F2_SHA
        if a.mwk and stage == 'rigify':
            cfg['TIDE_MWK'] = str(a.mwk.resolve(strict=True))
        if a.mode == 'extensions':
            script = HERE / 'modeling.py'
        else:
            script = HERE / {'tools': 'tools.py', 'nodes_back': 'cpu.py'}.get(stage, 'background.py')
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
            timeout = 130 + 8 * (a.rounds or 240) if stage == 'reuse' else 130
            with log.open('xb') as s:
                try:
                    p = subprocess.run(cmd, cwd=out, env=cfg, stdout=s, stderr=subprocess.STDOUT, timeout=timeout)
                    result = {'returncode': p.returncode}
                except subprocess.TimeoutExpired:
                    result = {'returncode': -1, 'timedOut': True}
        text = log.read_text('utf8', errors='replace')
        path = out / (stage + '.json')
        result.update(logSha256=sha(log))
        banned = ('Traceback (most recent call last)', 'EXCEPTION_ACCESS_VIOLATION',
                  'Not freed memory blocks', 'WARNING: embedding file', 'ResourceWarning',
                  'unregister fail:', 'BLI_assert failed')
        result['diagnostics'] = [token for token in banned if token in text]
        shutdown = re.search(r'Releasing Python references to (\d+) remaining ID', text)
        result['remainingIDsAtExit'] = int(shutdown[1]) if shutdown else text.count('ID: NTNTShader Nodetree Inlined')
        result['emptyEmitterWarning'] = "Mesh 'Bubble columns' has no primitives" in text
        result['armatureNameWarning'] = 'Armature must be the parent of skinned mesh' in text
        if path.exists():
            result['report'] = json.loads(path.read_text('utf8'))
        result['passed'] = (not result['returncode'] and not result.get('foreground') and path.exists() and
                            not result['diagnostics'] and
                            any(line.split()[:2] == ['TIDE_STAGE_OK', stage] for line in text.splitlines()) and
                            'Blender quit' in text)
        info['runs'][stage] = result
        print(stage, result['passed'], flush=True)
        if not result['passed']:
            errors.append(stage)
            print(text[-650:])
            if a.mode in {'extensions', 'reuse'}:
                break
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
