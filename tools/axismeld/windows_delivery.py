# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline Windows x64 build, packaging and independent archive verification.

See docs/development/2026-12-15-reproducible-windows.md. No publish step.
Use a trusted checkout and, for verify, a trusted out-of-band archive SHA-256.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
from types import SimpleNamespace
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/axismeld'))
import builtin_cad as cad
import cycles_delivery as gpu
import preview_version as preview

sys.path.insert(0, str(ROOT / 'tools/utils'))
sys.path.insert(0, str(ROOT / 'tests/python'))
from axismeld_native_preview_audit import (
    NATIVE_EXE, NATIVE_LAUNCHER, PUBLIC_EXE, audit, blobs, digest, git, need, runtime_binaries, safe,
)
from axismeld_test_environment import isolated_environment


UPSTREAM = '754ebe3c4b4e1402a159df6e1e58823cc93ef887'
SOURCE_URL = 'https://github.com/AngelHob/AxisMeld/tree/'
LIBRARY = 'lib/windows_x64'
PREFIX = 'AxisMeld-Preview'
MANIFEST = 'AxisMeld-build.json'
README = 'AxisMeld-README.txt'
SUITES = {
    'tool-handoff': 'AXISMELD_TOOL_HANDOFF_PASS',
    'knife-return': 'AXISMELD_KNIFE_RETURN_PASS',
    'tool-switch': 'AXISMELD_TOOL_SWITCH_PASS',
    'tools-modifiers': 'AXISMELD_TOOL_MODIFIER_EVENTS_PASS',
    'gesture-handoff': 'AXISMELD_GESTURE_HANDOFF_PASS',
    'tool-entry': 'AXISMELD_TOOL_ENTRY_PASS',
    'tool-chain': 'AXISMELD_TOOL_CHAIN_PASS',
    'unified-input': 'AXISMELD_UNIFIED_INPUT_PASS',
    'unified-ui': 'AXISMELD_UNIFIED_UI_PASS',
}


def save(path, data):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def command(args, label, argv, env=None):
    print('Running', label, flush=True)
    log = args.work / (label + '.log')
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('xb') as stream:
        result = subprocess.run(argv, cwd=args.repo, stdout=stream, stderr=subprocess.STDOUT, env=env)
    need(result.returncode == 0, f'{label} exited with {result.returncode}, see {log}')
    return dict(stage=label, command=list(map(str, argv)), exitCode=result.returncode,
                log=log.name, logSha256=digest(log))


def checked_path(root, name, expected):
    path = Path(name)
    path = path if path.is_absolute() else root / path
    need(path.is_file() and digest(path) == expected.lower(), 'Changed evidence file ' + path.name)
    return path


def git_paths(args, *options):
    return set(git(args.repo, *options).decode().rstrip('\0').split('\0')) - {''}


def check_source(args):
    need(re.fullmatch('[a-f0-9]{40}', args.source), 'Use the full source commit')
    git(args.repo, 'merge-base', '--is-ancestor', UPSTREAM, args.source)
    if args.action != 'verify':
        need(git(args.repo, 'rev-parse', 'HEAD').decode().strip() == args.source, 'Source HEAD differs')
        need(not git(args.repo, 'status', '--porcelain', '--ignore-submodules=none', '--',
                     'CMakeLists.txt', 'build_files', 'source', 'intern', 'extern', 'scripts', 'release',
                     'locale', LIBRARY, 'COPYING', 'tools/utils/axismeld_native_preview_audit.py',
                     'tools/axismeld/windows_delivery.py', 'tools/axismeld/verify_windows_build.ps1',
                     'tools/axismeld/preview_version.py', 'tools/axismeld/builtin_cad.py',
                     'tools/axismeld/cycles_delivery.py', 'tools/axismeld/cycles',
                     'tools/axismeld/prepare_nurbs_proto.py', cad.LOCK,
                     'tests/python/axismeld_hotbox_ui_runner.py', 'tests/python/axismeld_test_environment.py',
                     'tests/python/axismeld_scene_fixture.py'),
             'Uncommitted runtime, build or delivery changes')
    args.library = git(args.repo, 'rev-parse', args.source + ':' + LIBRARY).decode().strip()
    changes = git_paths(args, 'diff', '--no-renames', '--name-only', '-z', UPSTREAM, args.source, '--', 'scripts')
    tracked = git_paths(args, 'ls-tree', '-rz', '--name-only', args.source, '--', 'scripts',
                        'intern/cycles/blender/addon')
    # Older releases predate bundled CAD. Always verify against the selected revision.
    lock = git_paths(args, 'ls-tree', '-rz', '--name-only', args.source, '--', cad.LOCK)
    args.cad_digest = git(args.repo, 'show', args.source + ':' + cad.LOCK).decode().strip() if lock else None
    if 'scripts/modules/axismeld/cad_runtime.py' in tracked:
        need(args.cad_digest and re.fullmatch('[a-f0-9]{64}', args.cad_digest), 'Missing CAD runtime digest')
    args.changed = sorted(changes & tracked)
    args.removed = changes - tracked
    # The installed Cycles Python module has its own source directory.
    args.scripts = {p.replace('intern/cycles/blender/addon/', 'scripts/addons_core/cycles/'): p
                    for p in tracked if p.endswith('.py') and not p.startswith(
                        ('scripts/addons_core/bl_pkg/tests/', 'scripts/addons_core/bl_pkg/example_extension/',
                         'scripts/site/'))}
    need(set(args.changed) <= args.scripts.keys(), 'Review new non-installed or non-Python script changes')
    args.script_blobs = blobs(args.repo, args.source, args.scripts.values())


def version_directory(runtime):
    version, = (p for p in runtime.iterdir() if (p / 'scripts/modules').is_dir())
    return version


def verify_scripts(args, runtime, *, packaged=False, after_run=False):
    version = version_directory(runtime)
    if packaged and args.cad_digest:
        cad.verify(version / cad.PACKAGE, args.cad_digest, after_run=after_run)
    installed = {p.relative_to(version).as_posix() for p in (version / 'scripts').rglob('*.py')}
    need(installed == args.scripts.keys(), 'Installed Python file set differs: ' +
         ', '.join(sorted(installed ^ args.scripts.keys())[:6]))
    for rel, src in args.scripts.items():
        need((version / rel).read_bytes().replace(b'\r\n', b'\n') ==
             args.script_blobs[src].replace(b'\r\n', b'\n'), 'Installed script differs: ' + rel)
    for rel in args.removed:
        need(not os.path.lexists(version / rel), 'Removed script present: ' + rel)


def audit_install(args, root, phase, archive=None):
    print('Auditing', phase, flush=True)
    name = 'stage' if phase == 'staging' else phase
    report = args.tools / (name + '-static.json')
    # Old packages listed only a subset of the scripts. Independently compare
    # the complete installed set to Git even when verifying a legacy manifest.
    result = audit(SimpleNamespace(repo=args.repo, install=root, phase=phase, report=report,
                                   extra_resource=args.changed if phase == 'candidate' else [],
                                   archive=archive, archive_prefix=PREFIX))
    need(result['status'] == 'PASS' and result['binary_sha256'] == args.binary_sha256, 'EXE differs')
    if phase != 'candidate':
        need(result['source_commit'] == args.source, 'Manifest source differs')
        if args.action == 'package':
            need(result['executable'] == PUBLIC_EXE, 'Expected a single public executable')
    verify_scripts(args, root, packaged=phase != 'candidate')
    save(report, result)
    return result


def safe_member(name):
    path = PurePosixPath(name)
    if not safe(name) or len(path.parts) < 2 or path.parts[0] != PREFIX:
        return False
    for part in path.parts:
        if (part[-1] in '. ' or re.search(r'[<>"|?*\x00-\x1f]', part) or
                re.fullmatch(r'CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]|CONIN\$|CONOUT\$',
                             part.split('.')[0].rstrip().upper())):
            return False
    return True


def extract(archive, directory, sha256, source, binary):
    need(digest(archive) == sha256, 'Unexpected ZIP SHA-256')
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        names = set()
        for info in entries:
            name = info.filename
            need(info.orig_filename == name and safe_member(name) and name.casefold() not in names and
                 not (info.external_attr & 0x400) and not stat.S_ISLNK(info.external_attr >> 16) and
                 not (info.flag_bits & 1), 'Unsafe, encrypted or duplicate ZIP entry')
            names.add(name.casefold())
        for name in names:
            need(not any(str(parent) in names for parent in PurePosixPath(name).parents),
                 'ZIP file would be a directory')
        key = PREFIX + '/' + MANIFEST
        data = z.read(key)
        manifest = json.loads(data)
        need(manifest['sourceCommit'] == manifest['nativeSourceCommit'] == source and
             manifest['binarySha256'] == binary, 'Unexpected archive source or executable')
        runtime_binaries((row['path'] for row in manifest['files']), manifest)
        expected = {PREFIX + '/' + row['path']: row['size'] for row in manifest['files']}
        expected[key] = len(data)
        need(len(expected) == len(manifest['files']) + 1 and
             expected == {entry.filename: entry.file_size for entry in entries}, 'ZIP inventory differs')
        directory.mkdir()
        for entry in entries:
            path = directory / entry.filename
            path.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as src, path.open('xb') as dest:
                shutil.copyfileobj(src, dest)
    return directory / PREFIX


def validate_gui_log(path, suite, runtime, binary, executable=NATIVE_EXE):
    lines = path.read_text(encoding='utf-8-sig', errors='replace').splitlines()
    headers = [s for s in lines if s.startswith('AXISMELD_TEST_BINARY ')]
    expected = f"AXISMELD_TEST_BINARY {runtime / executable} SHA256 {binary} SUITE {suite}"
    need(len(headers) == 1 and headers[0].casefold() == expected.casefold() and
         any(s.split(' ', 1)[0] == SUITES[suite] for s in lines) and 'Blender quit' in lines and
         not any('Traceback' in s for s in lines), 'Missing GUI result or wrong binary for ' + suite)


def verify_install_log(runtime, log):
    # CMake prints both directories and files. Unlike a previous package's file
    # count this inventory follows the current install rules and library pin.
    inventory = set()
    for line in log.read_text(encoding='utf-8-sig', errors='replace').splitlines():
        match = re.fullmatch(r'-- (?:Installing|Up-to-date): (.+)', line)
        if match:
            path = Path(match[1])
            need(path.is_relative_to(runtime) and path.exists(), 'Missing or foreign installation entry')
            if path.is_file():
                inventory.add(path)
    actual = {p for p in runtime.rglob('*') if p.is_file()}
    need(inventory == actual and runtime / 'blender.exe' in inventory,
         'Installation differs from CMake log: ' + ', '.join(sorted(p.name for p in inventory ^ actual)[:5]))


def evidence(args):
    result = {}
    for label, path in (('build', args.build_receipt), ('gui', args.gui_receipt)):
        if path is None:
            continue
        result[label] = digest(path)
        data = read(path)
        need(data['status'] == 'PASS' and data['sourceCommit'] == data['nativeSourceCommit'] == args.source
             and data['binarySha256'].lower() == args.binary_sha256, 'Mismatched ' + label + ' receipt')
        if args.previous_source and 'previousSourceCommit' in data:
            need(data['previousSourceCommit'] == args.previous_source, 'Wrong previous source')
        runtime = (path.parent / data['candidate']).resolve()
        need(digest(runtime / 'blender.exe') == args.binary_sha256, 'Receipt runtime EXE differs')
        if label == 'build':
            need(runtime == args.candidate, 'Expected the actual clean candidate recorded at install time')
            steps = {s['stage']: s for s in data['steps']}
            need(len(steps) == len(data['steps']) and {'build', 'install'} <= steps.keys(), 'Invalid build steps')
            if 'buildPlan' in data:
                verify_build_plan(data['buildPlan'], steps)
            for name, step in steps.items():
                need(step['exitCode'] == 0, 'Failed build step')
                log = checked_path(path.parent, step['log'], step['logSha256'])
                if name == 'ctest' and 'buildPlan' in data:
                    verify_native_tests(log)
                if name in {'build', 'install'}:
                    argv = step['command']
                    need('--' + name in argv and argv[argv.index('--config') + 1] == 'Release',
                         'Expected a Release build and install')
                    content = log.read_text(encoding='utf-8-sig', errors='replace').replace('\\', '/').lower()
                    need('cmake error' not in content and 'blender.exe' in content, 'Incomplete ' + name + ' log')
                    if name == 'build':
                        build_dir = Path(argv[argv.index('--build') + 1])
                        if not args.rehearsal:
                            need(digest(build_dir / 'bin/Release/blender.exe') == args.binary_sha256,
                                 'Build output differs from installed EXE')
                        result['nativeBuildLog'] = digest(log)
                    else:
                        need(Path(argv[argv.index('--prefix') + 1]).resolve() == runtime and
                             (runtime / 'blender.exe').as_posix().lower() in content.replace('/./', '/'),
                             'Install prefix differs')
                        verify_install_log(runtime, log)
                        result['nativeInstallLog'] = digest(log)
        else:
            need(runtime != args.candidate, 'GUI checks require a separate runtime')
            verify_scripts(args, runtime)
            report = read(checked_path(path.parent, data['report'], data['reportSha256']))
            need(report['status'] == 'PASS' and len(report['cases']) == data['caseCount'] and
                 report['cases'][-1]['case'] == 'complete', 'GUI report incomplete')
            found = set()
            for item in data['evidenceFiles']:
                log = checked_path(path.parent, item['path'], item['sha256'])
                suite = log.parent.name
                if suite in SUITES and log.name == 'run.log':
                    validate_gui_log(log, suite, runtime, args.binary_sha256)
                    found.add(suite)
            need(found == SUITES.keys(), 'Missing GUI evidence for ' + ', '.join(sorted(SUITES.keys() - found)))
        need(result[label] == digest(path), 'Receipt changed during validation')
    return result


def make_manifest(args, selected, stage, proof, *, cad_bundle=None):
    source = args.source
    url = SOURCE_URL + source
    readme = f"""AxisMeld Windows x64
{args.tag}
AxisMeld {args.project_version}
Source / 源码 {url}
Blender upstream / Blender 基线 {UPSTREAM}
Windows libraries / Windows 依赖 {args.library}

完整解压到独立可写目录，启动 {PUBLIC_EXE}。首次正常启动默认使用 Maya 界面和 AxisMeld Maya 2026 键位。
点击顶栏右侧的 Blender 或 AxisMeld 切换界面、偏好和快捷键，保留当前工程。重启会沿用上次切换。
在 3D 视窗中，Q、W、E、R 分别对应选择、移动、旋转、缩放。改绑后使用实际快捷键。
已落段的多切割可直接切换工具确认。拖拽操纵器时，请先松开鼠标再按工具键。
保留旧版本和原项目，使用副本验证扩展、保存、重开、恢复和导入导出。
安装版和便携版默认使用 文档/AxisMeld/5.4。config 保存 AxisMeld 偏好和工具架，blender 单独保存 Blender 偏好。
首次运行复制旧便携版的已知配置，保留原件。独立安装的 Blender 配置不会被改写。
可通过 AXISMELD_USER_CONFIG 指定绝对目录。已有 BLENDER_USER_CONFIG 或 BLENDER_USER_RESOURCES 隔离设置仍受支持。
本预览基于 Blender 开发版。请查阅 copying.txt 及 license 目录中的许可。

Extract to a separate writable directory. Run {PUBLIC_EXE}. First launch uses the Maya interface and AxisMeld Maya 2026 keymap.
Click Blender or AxisMeld at the top right to switch the interface, keymap and preferences. Your project stays open. The last choice persists.
In a 3D viewport, Q/W/E/R select, move, rotate and scale. Use your own bindings if customized.
Switch tools to commit a placed Multi-Cut segment. Release a dragged handle before switching.
Keep originals and the previous version. Check extensions, save, reopen, recovery and interchange on copies.
Both editions use Documents/AxisMeld/5.4 by default. The config directory holds the AxisMeld profile and shelves. The blender directory holds independent Blender preferences.
Known settings from the previous portable installation are copied on first launch. Originals and separately installed Blender preferences are preserved.
Set AXISMELD_USER_CONFIG to an absolute directory to override the location. Isolated BLENDER_USER_CONFIG or BLENDER_USER_RESOURCES also remain supported.
This preview is based on a Blender development build. See copying.txt and license for terms.
https://angelhob.github.io/AxisMeld/
"""
    if cad_bundle:
        readme += (
            '\nCAD Mode is built in. No extension installation is required.\n'
            'CAD 模式已内置，无需安装插件。对应源码和第三方许可 / Sources and terms\n'
            f'https://github.com/AngelHob/AxisMeld/releases/download/{args.tag}/{cad_bundle["sourceFile"]}\n'
            f'<version>/{cad.PACKAGE}/AXISMELD.txt\n')
    (stage / README).write_text(readme, encoding='utf-8', newline='\n')
    manifest = {
        'schemaVersion': 1, 'buildId': args.tag, 'sourceCommit': source, 'nativeSourceCommit': source,
        'projectVersion': args.project_version,
        'nativeSourceCommitMeaning': 'Matching native and Python source identified by the build receipt.',
        'nativeSource': url, 'nativeBuildId': args.tag, 'previousBuildId': args.previous_tag,
        'previousSourceCommit': args.previous_source, 'upstreamCommit': UPSTREAM, 'source': url,
        'executable': PUBLIC_EXE, 'binarySha256': args.binary_sha256,
        'build': {'upstreamCommit': UPSTREAM, 'windowsLibraryCommit': args.library,
                  'flags': args.build_flags, 'buildinfo': {'ON': True, 'OFF': False}.get(
                      args.build_flags.get('WITH_BUILDINFO')),
                  'receiptSha256': proof, 'rehearsal': args.rehearsal,
                  'provenance': 'Windows Release installation and external build evidence verified.'},
        'resources': selected['resources'], 'resourceFingerprint': selected['resource_fingerprint'],
        'embeddedSourceAssets': [{'path': 'release/datafiles/startup.blend',
                                  'sha256': selected['startup_source_sha256']}],
        'files': [{'path': p.relative_to(stage).as_posix(), 'sha256': digest(p), 'size': p.stat().st_size}
                  for p in sorted(stage.rglob('*')) if p.is_file()],
    }
    if cad_bundle:
        manifest['cad'] = cad_bundle
    if requires_gpu(args.project_version):
        manifest['cycles'] = gpu.inventory(stage, version_directory(stage), PUBLIC_EXE)
        need(manifest['cycles'] == args.cycles_inventory, 'GPU payload changed during staging')
    save(stage / MANIFEST, manifest)


def stage_payload(candidate, stage, cleanup):
    """Copy the CMake tree without editing it or dropping nested tools and runtime files."""
    excluded = set(cleanup)
    stage.mkdir(parents=True)
    for path in candidate.rglob('*'):
        rel = path.relative_to(candidate)
        if not path.is_file() or rel.as_posix() in excluded:
            continue
        if rel.as_posix() == NATIVE_LAUNCHER or (len(rel.parts) == 1 and rel.suffix.lower() in {'.cmd', '.bat'}):
            excluded.add(rel.as_posix())
            continue
        target = stage / (PUBLIC_EXE if rel.as_posix() == NATIVE_EXE else rel)
        need(not os.path.lexists(target), 'Staging collision: ' + rel.as_posix())
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    runtime_binaries((path.name for path in stage.iterdir() if path.is_file()), {'executable': PUBLIC_EXE})
    need(digest(stage / PUBLIC_EXE) == digest(candidate / NATIVE_EXE), 'Executable changed during staging')
    return sorted(excluded)


def committed_version(repo, source, *, historical=False):
    identity = git(repo, 'show', source + ':' + preview.IDENTITY).decode('utf-8')
    return preview.source_version(identity, historical=historical)


def check_package_version(args):
    version = committed_version(args.repo, args.source)
    need(args.tag == preview.tag_for(version), 'Expected --tag ' + preview.tag_for(version))
    if not args.rehearsal:
        need(args.previous_source and args.previous_tag, 'Supply the previous release source and tag')
        previous = (preview.LAST_LEGACY_VERSION if args.previous_source == preview.LAST_LEGACY_SOURCE
                    else committed_version(args.repo, args.previous_source))
        need(args.previous_tag == preview.tag_for(previous), 'Previous source and tag differ')
        tags = git(args.repo, 'tag', '--list', 'axismeld-*-preview').decode().splitlines()
        # A source checkout may lack tags. The committed testing site still identifies its release.
        site = json.loads(git(args.repo, 'show', args.source + ':tools/testing_site/config.json'))
        if site.get('releaseUrl'):
            need(site['buildId'] == preview.tag_for(preview.LAST_LEGACY_VERSION) or
                 preview.TAG_PATTERN.fullmatch(site['buildId']), 'Unexpected published preview tag')
            tags.append(site['buildId'])
        preview.check_increase(version, args.previous_tag, tags)
    return version


def check_candidate_version(args):
    temp = args.work / 'candidate-identity'
    temp.mkdir()
    command(args, 'candidate-version', [args.candidate / NATIVE_EXE, '--version'], isolated_environment(temp))
    lines = (args.work / 'candidate-version.log').read_text(encoding='utf-8', errors='replace').splitlines()
    need(lines and preview.line_pattern(args.project_version).fullmatch(lines[0]),
         'Candidate --version differs from ' + args.project_version)


def stage_cad(args, stage, release):
    if not args.cad_digest:
        return None
    need(args.cad_inputs, 'Supply --cad-inputs with the pinned offline CAD archives')
    sources = release / f'AxisMeld-{args.project_version}-CAD-Sources.zip'
    runtime = version_directory(stage) / cad.PACKAGE
    cad.stage(args.cad_inputs, runtime, sources)
    cad.verify(runtime, args.cad_digest)
    checksum = digest(sources)
    sources.with_suffix('.zip.sha256').write_text(f'{checksum}  {sources.name}\n', encoding='ascii', newline='\n')
    return dict(runtimeSha256=args.cad_digest, sourceFile=sources.name, sourceSha256=checksum)


def stage_package(args):
    need(re.fullmatch('axismeld-[a-z0-9][a-z0-9.-]*-preview', args.tag), 'Unexpected tag format')
    need(bool(args.previous_tag) == bool(args.previous_source), 'Supply both previous tag and source')
    if args.previous_source:
        need(re.fullmatch('[a-f0-9]{40}', args.previous_source) and
             re.fullmatch('axismeld-[a-z0-9][a-z0-9.-]*-preview', args.previous_tag), 'Invalid previous release')
        git(args.repo, 'merge-base', '--is-ancestor', args.previous_source, args.source)
    args.project_version = check_package_version(args)
    proof = evidence(args)
    build_record = read(args.build_receipt)
    build_step = next(step for step in build_record['steps'] if step['stage'] == 'build')
    args.build_flags = {key: value for key, value in build_record.get('flags', build_step.get('flags', {})).items()
                        if (key in BUILD_FLAGS or key in gpu.FLAGS) and value in ('ON', 'OFF')}
    candidate = args.candidate
    if requires_gpu(args.project_version):
        need(gpu.FLAGS.items() <= args.build_flags.items(), 'Missing Cycles device build flags')
        args.cycles_inventory = gpu.inventory(candidate, version_directory(candidate), NATIVE_EXE)
        need(build_record.get('cycles') == args.cycles_inventory, 'GPU payload differs from build receipt')
    need(not (candidate / MANIFEST).exists() and not (candidate / README).exists(), 'Old package in candidate')
    selected = audit_install(args, candidate, 'candidate')
    check_candidate_version(args)
    cleanup = set(selected['staging_todo']) - {'ADD copying.txt FROM source COPYING'}
    stage = args.tools / 'stage' / PREFIX
    excluded = stage_payload(candidate, stage, cleanup)
    shutil.copy2(args.repo / 'COPYING', stage / 'copying.txt')
    release = args.work / 'release'
    release.mkdir()
    cad_bundle = stage_cad(args, stage, release)
    make_manifest(args, selected, stage, proof, cad_bundle=cad_bundle)
    staged = audit_install(args, stage, 'staging')
    archive = release / ('AxisMeld-' + args.tag.removeprefix('axismeld-') + '-windows-x64.zip')
    print('Writing', archive.name, flush=True)
    with zipfile.ZipFile(archive, 'x', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path in sorted(stage.rglob('*')):
            if path.is_file():
                z.write(path, PREFIX + '/' + path.relative_to(stage).as_posix())
    sha256 = digest(archive)
    archive.with_suffix('.zip.sha256').write_text(f'{sha256}  {archive.name}\n', encoding='ascii', newline='\n')
    args.archive, args.sha256 = archive, sha256
    return staged, proof, excluded


def readback(args):
    extracted = extract(args.archive, args.tools / 'extracted', args.sha256, args.source, args.binary_sha256)
    result = audit_install(args, extracted, 'extract', args.archive)
    manifest = read(extracted / MANIFEST)
    if args.cad_digest:
        info = manifest.get('cad', {})
        need(info.get('runtimeSha256') == args.cad_digest and
             info.get('sourceFile') == 'AxisMeld-' + manifest['projectVersion'] + '-CAD-Sources.zip' and
             re.fullmatch('[a-f0-9]{64}', info.get('sourceSha256', '')), 'Invalid CAD release record')
        if args.action == 'package':
            need(digest(args.archive.parent / info['sourceFile']) == info['sourceSha256'], 'CAD sources changed')
    need(result['archive']['sha256'] == args.sha256 and manifest['upstreamCommit'] == UPSTREAM
         and manifest['build']['windowsLibraryCommit'] == args.library and (extracted / README).is_file(),
         'Archive, dependency pin or README differs')
    return extracted, result, manifest


def regression(args, extracted, executable):
    runtime = args.work / 'extracted-run'
    shutil.copytree(extracted, runtime)
    binary = runtime / executable
    need(digest(binary) == args.binary_sha256, 'Changed disposable binary')
    verify_scripts(args, runtime, packaged=True)
    temp = args.work / 'isolated'
    temp.mkdir()
    env = isolated_environment(temp)
    command(args, 'windows-identity', ['pwsh', '-NoProfile', '-NonInteractive', '-File',
            ROOT / 'tools/axismeld/verify_windows_build.ps1', '-InstallDir', runtime,
            '-SourceDir', args.repo, '-ExpectedVersion', args.project_version], env)
    expression = ("import bpy, axismeld, os; from pathlib import Path; "
                  "root=Path(bpy.app.binary_path).resolve().parent; "
                  "assert Path(axismeld.__file__).resolve().is_relative_to(root); "
                  "assert Path(bpy.utils.user_resource('CONFIG')).resolve()==Path(os.environ['BLENDER_USER_CONFIG']); "
                  "assert bpy.context.scene and bpy.app.background; print('AXISMELD_FACTORY_PASS')")
    command(args, 'factory', [binary, '--background', '--factory-startup', '--disable-autoexec',
            '--python-exit-code', '1', '--python-expr', expression], env)
    factory = (args.work / 'factory.log').read_bytes()
    need(b'AXISMELD_FACTORY_PASS' in factory and b'Blender quit' in factory and b'Traceback' not in factory,
         'Factory startup failed')
    results = {}
    suites = args.suite or SUITES
    for suite in suites:
        label = 'extracted-check/' + suite + '/run'
        info = command(args, label, [sys.executable, '-B', args.repo / 'tests/python/axismeld_hotbox_ui_runner.py',
                                    '--blender', binary, '--suite', suite], env)
        validate_gui_log(args.work / (label + '.log'), suite, runtime, args.binary_sha256, executable)
        results[suite] = info['logSha256']
    verify_scripts(args, runtime, packaged=True, after_run=True)
    need(digest(binary) == args.binary_sha256, 'Executable changed during regression')
    return results


def deliver(args):
    args.tools = args.work / 'package-tools'
    args.tools.mkdir()
    if args.action == 'package':
        staged, proof, excluded = stage_package(args)
    extracted, result, manifest = readback(args)
    if args.action == 'verify':
        args.project_version = committed_version(args.repo, args.source, historical=True)
    if args.project_version != preview.LEGACY_BINARY:
        preview.check_manifest(manifest, args.project_version)
    if requires_gpu(args.project_version):
        need(gpu.FLAGS.items() <= manifest['build']['flags'].items() and
             manifest.get('cycles') == gpu.inventory(extracted, version_directory(extracted), PUBLIC_EXE),
             'Archive Cycles payload differs from release inventory')
    if args.action == 'package':
        check_source(args)
        need(staged['manifest_sha256'] == result['manifest_sha256'] and
             staged['files_count'] == result['files_count'] and manifest['buildId'] == args.tag and
             proof == evidence(args), 'Changed input during packaging')
        package = dict(status='REHEARSAL_PASS' if args.rehearsal else 'STATIC_PACKAGE_PASS', tag=args.tag,
                       projectVersion=args.project_version,
                       sourceCommit=args.source, nativeSourceCommit=args.source, binarySha256=args.binary_sha256,
                       executable=result['executable'],
                       previousSourceCommit=args.previous_source, upstreamCommit=UPSTREAM, archive=str(args.archive),
                       archiveBytes=args.archive.stat().st_size, archiveSha256=args.sha256,
                       manifestSha256=result['manifest_sha256'], files=result['files_count'],
                       resources=len(result['resources']), resourceFingerprint=result['resource_fingerprint'],
                       extracted=str(extracted), excluded=excluded, evidenceSha256=proof,
                       auditSha256={p.name: digest(p) for p in args.tools.glob('*-static.json')},
                       createdAt=datetime.now(timezone.utc).isoformat())
        save(args.tools / 'package-receipt.json', package)
    gui = regression(args, extracted, result['executable'])
    need(digest(args.archive) == args.sha256 and digest(extracted / MANIFEST) == result['manifest_sha256'],
         'Artifact changed during verification')
    return dict(status='PASS' if set(gui) == SUITES.keys() else 'PARTIAL_PASS',
                action=args.action, rehearsal=manifest['build'].get('rehearsal', False), tag=manifest['buildId'],
                projectVersion=args.project_version,
                sourceCommit=args.source, binarySha256=args.binary_sha256, archiveSha256=args.sha256,
                executable=result['executable'],
                manifestSha256=result['manifest_sha256'], resourceFingerprint=result['resource_fingerprint'],
                files=result['files_count'], licenses=len(result['licenses']), resources=len(result['resources']),
                pythonScripts=len(args.scripts), changedScripts=len(args.changed), removedScripts=len(args.removed),
                windowsLibraryCommit=args.library, factory='PASS', windowsIdentity='PASS', guiLogSha256=gui)


NATIVE_TESTS = (
    'editor_hotbox_icons_hotbox_icons', 'editor_hotbox_hotbox_model',
    'axismeld_hotbox_menu', 'axismeld_hotbox_state',
    'editor_isolate_axismeld_isolate',
    'editor_masked_copy_axismeld_masked_copy',
)
# CMake installs these standalone Windows DLLs without linking them into blender.exe.
DELIVERY_LIBRARIES = {
    'bf_intern_draco_bridge': 'blender.shared',
    'bf_intern_meshopt_bridge': 'blender.shared',
    'BlendThumb': '.',
}
BUILD_FLAGS = {
    'WITH_DRACO': 'ON',
    'WITH_MESHOPTIMIZER': 'ON',
    'WITH_BLENDER_THUMBNAILER': 'ON',
    'WITH_GTESTS': 'ON',
    'WITH_TESTS_SINGLE_BINARY': 'OFF',
    'WITH_WINDOWS_BUNDLE_CRT': 'ON',
    'WITH_CYCLES': 'ON',
    'WITH_CYCLES_OSL': 'ON',
    'WITH_CYCLES_NATIVE_ONLY': 'OFF',
    'WITH_ASSERT_RELEASE': 'OFF',
    'WITH_PYTHON_SAFETY': 'ON',
    'WITH_BUILDINFO': 'OFF',
}


def check_lfs(root, *filters):
    records = json.loads(git(root, 'lfs', 'ls-files', '--json', *filters))['files']
    need(records, 'No Git LFS objects listed')
    for item in records:
        path = root / item['name']
        need(item['checkout'] and item['oid_type'] == 'sha256' and path.is_file() and
             path.stat().st_size == item['size'] and digest(path) == item['oid'],
             'Missing or incorrect LFS content: ' + item['name'])
    return len(records)


def cache_values(build_dir):
    entries = {}
    for line in (build_dir / 'CMakeCache.txt').read_text(encoding='utf-8').splitlines():
        if not line.startswith(('//', '#')) and '=' in line:
            key, value = line.split('=', 1)
            entries[key.split(':', 1)[0]] = value
    return entries


def requires_gpu(version):
    return version != preview.LEGACY_BINARY and preview.version_key(version) >= (0, 1, 6)


def build_flags(args):
    # The developer preset forces expensive assertions even for Release.
    # Keep that diagnostic build available without changing future packages.
    enabled = getattr(args, 'developer_asserts', False)
    extra = gpu.FLAGS if getattr(args, 'cycles_kernels', None) else {}
    return {**BUILD_FLAGS, **extra, 'WITH_ASSERT_RELEASE': 'ON' if enabled else 'OFF'}


def configure_command(args, build_dir, release):
    presets = args.repo / 'build_files/cmake/config'
    paths = []
    if getattr(args, 'cycles_kernels', None):
        paths = ['-DAXISMELD_CYCLES_PREBUILT_DIR:PATH=' + args.cycles_kernels.as_posix(),
                 '-DOCLOC_INSTALL_DIR:PATH=' + args.ocloc_dir.as_posix(),
                 '-DCYCLES_ONEAPI_INTEL_BINARIES_ARCH:STRING=' + ';'.join(gpu.INTEL),
                 '-DCYCLES_ONEAPI_SYCL_TARGETS:STRING=spir64;spir64_gen',
                 '-DSYCL_OFFLINE_COMPILER_PARALLEL_JOBS:STRING=1',
                 '-DOPTIX_ROOT_DIR:PATH=' + args.optix_root.as_posix(),
                 '-DOPTIX_INCLUDE_DIR:PATH=' + (args.optix_root / 'include').as_posix()]
    return [args.cmake, '-S', args.repo, '-B', build_dir, '-G', args.generator, '-A', 'x64',
            '-C', presets / 'blender_full.cmake', '-C', presets / 'blender_developer.cmake',
            '-DCMAKE_INSTALL_PREFIX:PATH=' + release.as_posix(), *paths,
            *(f'-D{name}:BOOL={value}' for name, value in build_flags(args).items())]


def check_build_cache(args, directory, *, previous=False):
    cache = cache_values(directory)
    expected = {'CMAKE_HOME_DIRECTORY': args.repo, 'CMAKE_COMMAND': args.cmake,
                'CMAKE_CACHEFILE_DIR': directory, 'CMAKE_INSTALL_PREFIX': directory / 'bin/Release'}
    flags = build_flags(args)
    if getattr(args, 'cycles_kernels', None):
        if previous:
            flags = {key: value for key, value in flags.items() if key not in gpu.FLAGS}
        else:
            expected.update(AXISMELD_CYCLES_PREBUILT_DIR=args.cycles_kernels,
                            OCLOC_INSTALL_DIR=args.ocloc_dir,
                            OPTIX_INCLUDE_DIR=args.optix_root / 'include')
    need(all(cache.get(key) and Path(cache[key]) == Path(value) for key, value in expected.items()) and
         cache.get('CMAKE_GENERATOR') == args.generator and cache.get('CMAKE_GENERATOR_PLATFORM') == 'x64' and
         all(cache.get(key) == value for key, value in flags.items()),
         'Unexpected generated CMake cache')


def build_directory(args):
    if args.reuse_build is None:
        return args.work / 'build'
    directory = args.reuse_build.resolve(strict=True)
    need(args.delivery_targets and not directory.is_relative_to(args.repo) and
         not args.repo.is_relative_to(directory) and not args.work.is_relative_to(directory) and
         not directory.is_relative_to(args.work), 'Use a separate --delivery-targets build cache')
    check_build_cache(args, directory, previous=True)
    return directory


def build_plan(args, build_dir):
    """One source for the logged and executed commands, including the matching CTest filter."""
    need(type(args.jobs) is int and args.jobs > 0, 'Expected positive build parallelism')
    need(NATIVE_TESTS and len(set(NATIVE_TESTS)) == len(NATIVE_TESTS) and
         all(re.fullmatch('[A-Za-z0-9_]+', name) for name in NATIVE_TESTS), 'Invalid native suite list')
    targeted = getattr(args, 'delivery_targets', False)
    jobs = 1 if targeted else args.jobs
    targets = []
    cmake = Path(args.cmake)
    build = [str(cmake), '--build', str(build_dir), '--config', 'Release', '--parallel', str(jobs)]
    if targeted:
        targets = ['blender-launcher', 'locales', *DELIVERY_LIBRARIES, 'cycles_osl_shaders',
                   *(name + '_test' for name in NATIVE_TESTS), 'blender']
        build.extend(['--target', *targets])
    build.extend(['--', '/p:CL_MPCount=2'])
    test = [str(cmake.with_name('ctest.exe')), '--test-dir', str(build_dir), '-C', 'Release',
            '--no-tests=error', '--output-on-failure', '-R', '^(' + '|'.join(NATIVE_TESTS) + ')$']
    return dict(mode='delivery-targets' if targeted else 'all', requestedJobs=args.jobs, jobs=jobs,
                targets=targets, nativeTests=list(NATIVE_TESTS), buildCommand=build, ctestCommand=test)


def verify_build_plan(plan, steps):
    """Check new receipts without imposing this schema on historical external installs."""
    need(isinstance(plan, dict) and plan.get('mode') in ('all', 'delivery-targets') and
         type(plan.get('jobs')) is int and {'configure', 'build', 'test-install', 'ctest', 'install'} <= steps.keys(),
         'Incomplete build plan')
    argv = steps['build']['command']
    need(isinstance(argv, list) and len(argv) >= 3 and argv[1] == '--build', 'Invalid build command')
    options = SimpleNamespace(cmake=argv[0], jobs=plan.get('requestedJobs'),
                              delivery_targets=plan['mode'] == 'delivery-targets')
    expected = build_plan(options, Path(argv[2]))
    need(plan == expected and argv == expected['buildCommand'] and
         steps['ctest']['command'] == expected['ctestCommand'], 'Recorded build differs from plan')


def verify_delivery_libraries(build_dir, candidate=None):
    for name, directory in DELIVERY_LIBRARIES.items():
        library = build_dir / 'lib' / 'Release' / (name + '.dll')
        need(library.is_file() and library.stat().st_size > 0, 'Missing delivery library: ' + name)
        if candidate is not None:
            installed = candidate / directory / library.name
            need(installed.is_file() and digest(library) == digest(installed), 'Wrong installed library: ' + name)


def verify_native_tests(log):
    tests = log.read_text(encoding='utf-8', errors='replace')
    need(all(re.search(r'Test\s+#\d+:\s+' + name + r'\s+.*Passed', tests) for name in NATIVE_TESTS),
         'Missing native test result')


def compiler_environment(args, build_dir):
    if not args.cycles_kernels:
        return None
    # DPC++ offload tools pass temporary file names through a narrow encoding.
    for path in (args.repo, args.work, build_dir, args.cycles_kernels, args.optix_root, args.ocloc_dir):
        need(str(path).isascii(), f'Cycles DPC++ 编译路径须使用 ASCII 字符，请换用英文目录: {path}')
    temp = args.work / 'compiler-temp'
    temp.mkdir(exist_ok=True)
    return dict(os.environ, TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))


def build(args):
    paths = (args.cycles_kernels, args.optix_root, args.ocloc_dir)
    if requires_gpu(committed_version(args.repo, args.source)) or any(paths):
        need(all(paths), 'Supply --cycles-kernels, --optix-root and --ocloc-dir')
        args.cycles_kernels = args.cycles_kernels.resolve()
        args.optix_root = args.optix_root.resolve(strict=True)
        args.ocloc_dir = args.ocloc_dir.resolve(strict=True)
        need((args.optix_root / 'include/optix.h').is_file(), 'Missing OptiX headers')
    need(args.jobs > 0, 'Expected positive build parallelism')
    lib = args.repo / LIBRARY
    need(git(lib, 'rev-parse', 'HEAD').decode().strip() == args.library and
         not git(lib, 'status', '--porcelain'), 'Initialize the pinned Windows x64 library submodule')
    cmake = shutil.which(args.cmake)
    need(cmake, 'Supply --cmake or add the Visual Studio CMake bin directory to PATH')
    args.cmake = Path(cmake).resolve()
    ctest = args.cmake.with_name('ctest.exe')
    need(ctest.is_file(), 'Missing matching ctest')
    help_text = subprocess.check_output([args.cmake, '--help'])
    need(args.generator.encode() in help_text, 'CMake does not support the requested generator')
    print('Checking build assets and library LFS content', flush=True)
    build_dir = build_directory(args)
    compiler_env = compiler_environment(args, build_dir)
    plan = build_plan(args, build_dir)
    # None of the selected native suites or UI scripts read the upstream
    # render/regression fixture collection under tests/files.
    identity = dict(sourceCommit=args.source, nativeSourceCommit=args.source, windowsLibraryCommit=args.library,
                    generator=args.generator, cmake=subprocess.check_output([args.cmake, '--version']).decode().splitlines()[0],
                    sourceLfs=check_lfs(args.repo, '-X', 'tests/files/**'), libraryLfs=check_lfs(lib))
    identity['buildPlan'] = plan
    if args.reuse_build is not None:
        identity['previousCacheSha256'] = digest(build_dir / 'CMakeCache.txt')
    save(args.work / 'preflight.json', identity)
    if args.stop_after == 'preflight':
        return dict(status='PREFLIGHT_PASS', **identity)
    release = build_dir / 'bin/Release'
    candidate = args.work / 'candidate'
    steps = [command(args, 'configure', configure_command(args, build_dir, release), compiler_env)]
    check_build_cache(args, build_dir)
    identity.update(flags=build_flags(args), cacheSha256=digest(build_dir / 'CMakeCache.txt'))
    if args.stop_after == 'configure':
        return dict(status='CONFIGURE_PASS', steps=steps, **identity)
    if args.cycles_kernels:
        project = build_dir / 'intern/cycles/kernel/device/oneapi/cycles_kernel_oneapi.vcxproj'
        config = project.read_text(encoding='utf-8-sig')
        need('cycles_kernel_oneapi_aot.dll' in config and '-device ' + ','.join(gpu.INTEL) in config
             and '-fsycl-targets=spir64,spir64_gen' in config, 'Missing Intel AOT architectures')
        kernel_hashes = gpu.kernel_digests(args.cycles_kernels)
    steps.append(command(args, 'build', plan['buildCommand'], compiler_env))
    if plan['mode'] == 'delivery-targets':
        need((release / NATIVE_EXE).is_file() and (release / NATIVE_LAUNCHER).is_file(),
             'Missing delivery executable or launcher')
        verify_delivery_libraries(build_dir)
        need(digest(build_dir / 'CMakeCache.txt') == identity['cacheSha256'], 'CMake cache changed during build')
    install = [args.cmake, '--install', build_dir, '--config', 'Release', '--prefix']
    steps.append(command(args, 'test-install', [*install, release]))
    test_home = args.work / 'ctest-environment'
    test_home.mkdir()
    steps.append(command(args, 'ctest', plan['ctestCommand'], isolated_environment(test_home)))
    verify_native_tests(args.work / 'ctest.log')
    need(not candidate.exists(), 'Candidate must be a fresh installation')
    steps.append(command(args, 'install', [*install, candidate]))
    binary = digest(candidate / 'blender.exe')
    need(digest(release / 'blender.exe') == binary, 'Executable changed on install')
    check_source(args)
    verify_scripts(args, candidate)
    if args.cycles_kernels:
        identity['cycles'] = gpu.inventory(candidate, version_directory(candidate), NATIVE_EXE)
        need(identity['cycles']['kernels'] == kernel_hashes, 'Installed Cycles kernels differ')
    if plan['mode'] == 'delivery-targets':
        verify_install_log(candidate, args.work / 'install.log')
        verify_delivery_libraries(build_dir, candidate)
    receipt = dict(status='PASS', binarySha256=binary, candidate='candidate', steps=steps, **identity)
    save(args.work / 'build-receipt.json', receipt)
    return receipt


def configure_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='action', required=True)
    for mode in ('build', 'package', 'verify'):
        p = modes.add_parser(mode)
        p.add_argument('--repo', type=Path, default=ROOT, help='Trusted AxisMeld source checkout')
        p.add_argument('--source', '--source-commit', type=str.lower, required=True, help='Full source commit')
        p.add_argument('--work', type=Path, required=True, help='New directory outside the checkout')
        if mode == 'build':
            p.add_argument('--cmake', default='cmake', help='cmake executable, on PATH or absolute')
            p.add_argument('--generator', choices=['Visual Studio 17 2022', 'Visual Studio 18 2026'],
                           default='Visual Studio 18 2026')
            p.add_argument('--jobs', type=int, default=2)
            p.add_argument('--cycles-kernels', type=Path, help='Matching offline Cycles installation directory')
            p.add_argument('--optix-root', type=Path, help='OptiX SDK root used by the kernel build')
            p.add_argument('--ocloc-dir', type=Path, help='Directory containing Intel ocloc.exe and IGC')
            p.add_argument('--delivery-targets', action='store_true',
                           help='Build only delivery targets and required native suites with --parallel 1 '
                                '(overrides --jobs)')
            p.add_argument('--reuse-build', type=Path, metavar='DIRECTORY',
                           help='Reconfigure a matching --delivery-targets cache. Still requires a new --work')
            p.add_argument('--developer-asserts', action='store_true',
                           help='Enable expensive native assertions in an independent diagnostic build')
            p.add_argument('--stop-after', choices=['preflight', 'configure'])
            continue
        p.add_argument('--binary-sha256', type=str.lower, required=True)
        p.add_argument('--suite', action='append', choices=SUITES, help='Subset for diagnostics only')
        if mode == 'package':
            p.add_argument('--candidate', type=Path, required=True)
            p.add_argument('--cad-inputs', type=Path, help='Local pinned CAD archives for this source revision')
            p.add_argument('--build-receipt', type=Path, required=True)
            p.add_argument('--gui-receipt', type=Path)
            p.add_argument('--tag', required=True)
            p.add_argument('--previous-source')
            p.add_argument('--previous-tag')
            p.add_argument('--rehearsal', action='store_true', help='Old build no longer available, never for release')
        else:
            p.add_argument('--archive', type=Path, required=True)
            p.add_argument('--sha256', type=str.lower, required=True, help='Trusted archive digest')
    return parser


def run(args):
    need(sys.platform == 'win32' and sys.version_info >= (3, 11), 'Requires Windows and Python 3.11+')
    os.environ.update(GIT_NO_LAZY_FETCH='1', GIT_OPTIONAL_LOCKS='0', GIT_TERMINAL_PROMPT='0',
                      PYTHONDONTWRITEBYTECODE='1', PYTHONUTF8='1')
    args.repo = args.repo.resolve(strict=True)
    args.work = args.work.resolve()
    need(not args.work.is_relative_to(args.repo), 'Keep output outside the source checkout')
    if args.action != 'build':
        need(re.fullmatch('[a-f0-9]{64}', args.binary_sha256), 'Invalid EXE SHA-256')
        need(not args.suite or len(args.suite) == len(set(args.suite)), 'Duplicate suite')
    if args.action == 'package':
        args.candidate = args.candidate.resolve(strict=True)
        need(not args.work.is_relative_to(args.candidate), 'Keep output outside the candidate')
    if args.action == 'verify':
        args.archive = args.archive.resolve(strict=True)
        need(re.fullmatch('[a-f0-9]{64}', args.sha256), 'Invalid ZIP SHA-256')
    args.work.mkdir(parents=True)
    check_source(args)
    result = build(args) if args.action == 'build' else deliver(args)
    save(args.work / 'summary.json', result)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    run(configure_parser().parse_args())
