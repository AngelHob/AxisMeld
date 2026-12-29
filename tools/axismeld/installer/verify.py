# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the local Windows installer using private paths and an isolated HKCU test key."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid
import winreg
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import preview_version as preview
from installer.registry_poll import registration_pending


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def need(ok, message):
    if not ok:
        raise RuntimeError(message)


def inventory(directory):
    return {p.relative_to(directory).as_posix(): digest(p) for p in directory.rglob('*') if p.is_file()}


def test_registration(key):
    try:
        handle = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
    except FileNotFoundError:
        return None
    with handle:
        return {name: value for name, value, _ in
                (winreg.EnumValue(handle, i) for i in range(winreg.QueryInfoKey(handle)[1]))}


@contextmanager
def deny_rename(path):
    """Allow hash checks, but block moving the file to force rollback after the launcher moves."""
    import ctypes
    from ctypes import wintypes as wt
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.restype = wt.HANDLE
    create.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE]
    handle = create(str(path), 0x80000000, 1, None, 3, 0, None)  # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING
    if handle == wt.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield
    finally:
        kernel.CloseHandle.argtypes = [wt.HANDLE]
        kernel.CloseHandle(handle)


def check_shortcut(link, dest, env, *, customize=False):
    """Read the shell link without running its target. Optionally simulate a user's arguments."""
    need(link.is_file() and link.stat().st_size > 0 and link.resolve() == link, 'Missing or redirected link')
    ps = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    script = """
$ErrorActionPreference = 'Stop'
$item = (New-Object -ComObject WScript.Shell).CreateShortcut($env:AXM_LINK)
if ($item.TargetPath -ne $env:AXM_TARGET -or $item.WorkingDirectory -ne $env:AXM_DIR -or $item.Arguments) {
    throw 'Wrong shortcut target, working directory or arguments'
}
if ($env:AXM_CUSTOM -eq '1') {
    $item.Arguments = '--factory-startup'
    $item.Save()
}
"""
    subprocess.run([ps, '-NoProfile', '-NoLogo', '-NonInteractive', '-Command', script],
                   cwd=link.parent, check=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW,
                   env=dict(env, AXM_LINK=str(link), AXM_TARGET=str(dest / 'AxisMeld.exe'),
                            AXM_DIR=str(dest), AXM_CUSTOM=str(int(customize))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--installer', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    exe = args.installer.resolve(strict=True)
    archive = args.archive.resolve(strict=True)
    receipt = json.loads((exe.parent / 'receipt.json').read_text(encoding='utf8'))
    sha = digest(exe)
    need(receipt['status'] == 'passed' and receipt['archiveSha256'] == digest(archive)
         and receipt['installerSha256'] == sha and receipt['installerBytes'] == exe.stat().st_size
         and receipt['installerFile'] == exe.name, 'Installer receipt mismatch')
    need(exe.with_suffix('.exe.sha256').read_bytes() == f'{sha}  {exe.name}\n'.encode('ascii'),
         'Incorrect checksum file')
    need(re.fullmatch('[a-f0-9]{64}', receipt['uninstallerSha256']), 'Missing uninstaller receipt')
    version = exe.name.removeprefix('AxisMeld-').removesuffix('-Setup.exe')
    with zipfile.ZipFile(archive) as z:
        raw = z.read('AxisMeld-Preview/AxisMeld-build.json')
    manifest = json.loads(raw)
    preview.check_installer_identity(version, receipt, manifest)
    files = {row['path']: row['sha256'] for row in manifest['files']}
    files['AxisMeld-build.json'] = hashlib.sha256(raw).hexdigest()
    need(len(files) == receipt['fileCount'] and 'Uninstall.exe' not in files, 'Wrong ZIP inventory')
    need(manifest['sourceCommit'] == receipt['sourceCommit'] and manifest['binarySha256'] ==
         receipt['binarySha256'] == files['AxisMeld.exe'], 'Source mismatch')
    managed = files | {'Uninstall.exe': receipt['uninstallerSha256']}
    changed, collision = 'AxisMeld-README.txt', 'portable/README.txt'
    need(changed in files and collision in files, 'Missing release README fixtures')

    # Both rejection probes remain under this fresh output even if containment fails.
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    root = output / 't'
    root.mkdir()
    dest, legacy = root / '安装 (A)', root / '升级 旧版'
    shortcuts = root / 'links'
    shortcuts.mkdir()
    link = shortcuts / 'AxisMeld.lnk'
    token = uuid.uuid4().hex
    key = 'Software\\AxisMeldInstallerTests-' + token
    need(test_registration(key) is None, 'Test key collision')
    env = dict(os.environ, TMP=str(root), TEMP=str(root), TMPDIR=str(root), AXISMELD_INSTALL_TEST_ID=token)

    def run(binary, *argv, expected=0):
        print('Testing', binary.name, *argv, flush=True)
        status = subprocess.run([binary, *argv], cwd=root, env=env, timeout=300)
        need(status.returncode == expected, f'Unexpected result {status.returncode} for {argv}')

    def installed(path, extra):
        need(inventory(path) == (managed | extra), 'Installed file mismatch')
        registration = test_registration(key)
        need(registration is not None, 'Missing private test registration')
        uninstaller = path / 'Uninstall.exe'
        need(registration['DisplayName'] == 'AxisMeld' and registration['DisplayVersion'] == version
             and Path(registration['InstallLocation']) == path and registration['Publisher']
             and registration['EstimatedSize'] > 0 and re.fullmatch(r'\d{8}', registration['InstallDate'])
             and Path(registration['DisplayIcon'].removesuffix(',0').strip('"')) == path / 'AxisMeld.exe'
             and registration['ManifestSha256'] == files['AxisMeld-build.json']
             and registration['HelperSha256'] == receipt['uninstallerSha256']
             and Path(registration['Shortcut']) == link and registration['ShortcutSha256'] == digest(link)
             and registration['UninstallString'] == f'"{uninstaller}"'
             and registration['QuietUninstallString'] == f'"{uninstaller}" --quiet',
             'Unexpected private uninstall registration')
        need(list(shortcuts.glob('*.lnk')) == [link], 'Expected exactly one unversioned shortcut')
        check_shortcut(link, path, env)
        return registration

    def uninstall(path, expected, keep_link=False):
        # Never pass a registry string to a shell or allow it to select an arbitrary executable.
        quiet = test_registration(key)['QuietUninstallString']
        need(quiet == f'"{path / "Uninstall.exe"}" --quiet', 'Refusing an unexpected uninstall command')
        binary = Path(quiet.split('"')[1])
        need(path in (dest, legacy) and binary.resolve(strict=True) == binary and binary.parent.parent == root
             and digest(binary) == receipt['uninstallerSha256'], 'Refusing a foreign uninstaller')
        link_hash = digest(link) if keep_link else None
        run(binary, '--quiet')
        deadline = time.monotonic() + 300
        # Registration is removed before the worker prunes its backup. A second install
        # while that worker still owns the maintenance mutex would be rejected.
        while (binary.exists() or (path / 'AxisMeld.exe').exists() or any(root.glob('.am-*'))
               or (not keep_link and link.exists()) or registration_pending(test_registration, key)):
            need(time.monotonic() < deadline, 'Timed out waiting for asynchronous uninstall')
            time.sleep(0.25)
        need(inventory(path) == expected, 'Uninstall removed user data or left managed files')
        need(digest(link) == link_hash if keep_link else not link.exists(), 'Incorrect shortcut cleanup')

    try:
        run(exe, '--verify')
        empty = root / 'empty'
        empty.mkdir()
        foreign = root / 'foreign'
        foreign.mkdir()
        (foreign / 'project.blend').write_bytes(b'keep')
        outside = output / 'outside'
        run(exe, '--install', outside, expected=1)
        run(exe, '--install', empty, expected=1)
        run(exe, '--install', foreign, expected=1)
        run(exe, '--install', str(root) + r'\nested\..\unused', expected=1)
        run(exe, '--install', root / 'NUL.txt', expected=1)
        need(not outside.exists() and not list(empty.iterdir()) and not (root / 'unused').exists()
             and inventory(foreign) == {'project.blend': hashlib.sha256(b'keep').hexdigest()}
             and test_registration(key) is None, 'A rejected destination was changed')

        # Test damage without a registered path, so an unrelated refusal cannot mask corruption.
        copy = root / 'corrupt.exe'
        shutil.copyfile(exe, copy)
        with archive.open('rb') as f:
            marker = f.read(128)
        with copy.open('r+b') as f, mmap.mmap(f.fileno(), 0) as buf:
            offset = buf.find(marker)
            need(offset >= 0, 'Original ZIP not embedded')
            buf[offset + 128] ^= 1
        run(copy, '--verify', expected=1)
        run(copy, '--install', root / 'reject', expected=1)
        need(not (root / 'reject').exists() and test_registration(key) is None, 'Damaged installer accepted')

        run(exe, '--install', dest, '--shortcut-in', shortcuts)
        initial = installed(dest, {})
        run(exe, '--install', root / 'second', expected=1)
        need(not (root / 'second').exists() and test_registration(key) == initial, 'Second install replaced first')

        outside_links = output / 'outside-links'
        outside_links.mkdir()
        run(exe, '--install', dest, '--shortcut-in', outside_links, expected=1)
        need(not list(outside_links.iterdir()), 'Shortcut escaped test TMP')
        installed(dest, {})

        # Model an unregistered pre-uninstaller layout with all ZIP files, and no registry writes.
        shutil.copytree(dest, legacy, ignore=shutil.ignore_patterns('Uninstall.exe'))
        need(inventory(legacy) == files, 'Legacy fixture differs from ZIP')
        extras = {}
        for name in ('portable/sentinel.txt', 'portable/config/userpref.blend',
                     'portable/scripts/addons/本地插件.py', '项目 文件.blend'):
            item = dest / name
            item.parent.mkdir(parents=True, exist_ok=True)
            with item.open('xb') as stream:
                stream.write(b'untouched')
            extras[name] = digest(item)
        run(exe, '--install', dest, '--shortcut-in', shortcuts)
        active = installed(dest, extras)
        with deny_rename(dest / collision):
            run(exe, '--install', dest, expected=1)
        need(installed(dest, extras) == active, 'Locked upgrade changed registration')
        need(not any(root.glob('.am-*')), 'Locked upgrade left a backup or staging folder')

        # Preserve deliberate local changes on failed upgrade AND successful uninstall.
        (dest / changed).write_bytes(b'customized program file')
        extras[changed] = digest(dest / changed)
        run(exe, '--install', dest, expected=1)
        need(installed(dest, extras) == active, 'Conflict changed registration')
        uninstall(dest, extras)

        # One previously managed file has older contents. Another is introduced by this update
        # and conflicts with a user file until we move that file aside inside our fixture.
        old_manifest = legacy / 'AxisMeld-build.json'
        older = json.loads(raw)
        older['files'] = [row for row in older['files'] if row['path'] != collision]
        row, = [entry for entry in older['files'] if entry['path'] == changed]
        (legacy / changed).write_bytes(b'previous version')
        row.update(size=(legacy / changed).stat().st_size, sha256=digest(legacy / changed))
        old_manifest.write_text(json.dumps(older, ensure_ascii=False), encoding='utf8')
        conflict = legacy / collision
        conflict.write_bytes(b'private file at new path')
        before = inventory(legacy)
        run(exe, '--install', legacy, expected=1)
        need(inventory(legacy) == before and test_registration(key) is None, 'Overwrote a non-manifest file')
        saved = 'portable/自定义 文本.txt'
        conflict.rename(legacy / saved)
        preserved = {saved: before[collision]}

        # A local legacy inventory cannot authorize removal of old-only files.
        # Use the current archive's module layout without relying on a particular Python version.
        marker, = [name for name in files if name.endswith('/scripts/modules/axismeld/__init__.py')]
        retired = marker.rsplit('/', 1)[0] + '/old_probe.py'
        note = 'Previous-README.txt'
        for name, content in ((retired, b'# retired module only in old ZIP'), (note, b'previous release notes')):
            item = legacy / name
            with item.open('xb') as stream:
                stream.write(content)
            older['files'].append(dict(path=name, sha256=digest(item), size=len(content)))
        old_manifest.write_text(json.dumps(older, ensure_ascii=False), encoding='utf8')
        before = inventory(legacy)
        run(exe, '--install', legacy, expected=1)
        need(inventory(legacy) == before and test_registration(key) is None and not list(root.glob('.am-*')),
             'Unverified obsolete program file not rejected cleanly')
        # Removing the retired entry from disk should unblock the upgrade without editing the old table.
        moved = root / 'retired.txt'
        (legacy / retired).rename(moved)
        preserved[note] = before[note]
        run(exe, '--install', legacy, '--shortcut-in', shortcuts)
        installed(legacy, preserved)
        check_shortcut(link, legacy, env, customize=True)
        uninstall(legacy, preserved, keep_link=True)
        need(digest(moved) == before[retired], 'Retired fixture changed')
        need(not list(root.glob('.am-*')), 'Staging files remain')
        need(digest(exe) == sha and digest(archive) == receipt['archiveSha256'], 'Input package changed')
    finally:
        # Failure cleanup is confined to the UUID test key, never the Windows applications list.
        if test_registration(key) is not None:
            winreg.DeleteKeyEx(winreg.HKEY_CURRENT_USER, key, winreg.KEY_WOW64_64KEY)

    result = dict(status='passed', sourceCommit=receipt['sourceCommit'], installerSha256=sha,
                  files=len(files), protected=True, corruptionRejected=True, shortcut=link.name,
                  uninstallerSha256=receipt['uninstallerSha256'], legacyUpgrade=True, repeatedUpgrade=True,
                  untrustedObsoleteRejected=True, legacyNotesPreserved=True,
                  uninstall=True, lockedFileRejected=True, registryRemoved=True, customShortcutPreserved=True)
    (output / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
