# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise registered and portable upgrades with two independently pinned AxisMeld releases."""
import argparse
from dataclasses import dataclass
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time
import uuid
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import preview_version as preview
from installer.registry_poll import registration_pending

PREFIX = 'AxisMeld-Preview/'
MANIFEST = 'AxisMeld-build.json'
EXE = 'AxisMeld.exe'
HELPER = 'Uninstall.exe'
TARGET = '原位 升级'
TRACKS = ('registered', 'portable')
USER_FILES = ('portable/config/axismeld/shelves.json', 'portable/config/axismeld/workspaces.json',
              'portable/scripts/addons/local_addon.py', '本地资产/场景.blend')


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def pin(value):
    need(isinstance(value, str) and re.fullmatch('[0-9a-fA-F]{64}', value), 'Expected SHA-256')
    return value.lower()


def unique(pairs):
    data = dict(pairs)
    need(len(data) == len(pairs), 'Duplicate JSON fields')
    return data


def plain(path):
    info = path.lstat()
    need(not stat.S_ISLNK(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400,
         'Redirected path: ' + str(path))
    return info


def local(path):
    path = path.absolute()
    if sys.platform == 'win32':
        need(re.fullmatch('[A-Za-z]:', path.drive) and path.root, 'Expected local drive path')
    need('..' not in path.parts and path.resolve(strict=True) == path, 'Noncanonical path: ' + str(path))
    for p in (path, *path.parents):
        plain(p)
    return path


def fresh(path):
    path = path.absolute()
    need(path.name not in ('', '.', '..') and not os.path.lexists(path), 'Expected fresh directory')
    local(path.parent)
    path.mkdir()
    return local(path)


def entry_path(entry):
    name = entry.filename
    need(name == entry.orig_filename and name.startswith(PREFIX) and not entry.is_dir()
         and not entry.flag_bits & 1 and not entry.external_attr & 0x400
         and not stat.S_ISLNK(entry.external_attr >> 16), 'Unsafe ZIP entry: ' + name)
    relative = name[len(PREFIX):]
    for part in relative.split('/'):
        need(part and not part.endswith(('.', ' ')) and not re.search(r'[<>:"\\|?*\x00-\x1f]', part)
             and not re.fullmatch(r'CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³]|CONIN\$|CONOUT\$',
                                  part.split('.')[0].rstrip().upper()), 'Unsafe path: ' + name)
    return relative


@dataclass
class Release:
    setup: Path
    archive: Path
    receipt: Path
    version: str
    files: dict
    evidence: dict

    @property
    def installed(self):
        return self.files | {HELPER: self.evidence['helper']}

    def check_inputs(self):
        for path, key in ((self.setup, 'setup'), (self.archive, 'zip'), (self.receipt, 'receipt')):
            need(digest(local(path)) == self.evidence[key], 'Input changed: ' + str(path))


def release(setup, archive, setup_sha256, zip_sha256, receipt=None):
    setup, archive = local(setup), local(archive)
    receipt = local(receipt or setup.with_name('receipt.json'))
    need(setup.is_file() and archive.is_file() and receipt.is_file(), 'Expected regular files')
    match = re.fullmatch(r'AxisMeld-([A-Za-z0-9.-]+)-Setup\.exe', setup.name)
    need(match and archive.suffix.lower() == '.zip', 'Invalid release names')
    setup_hash, zip_hash = pin(setup_sha256), pin(zip_sha256)
    need(digest(setup) == setup_hash and digest(archive) == zip_hash, 'Package pin mismatch')
    raw = receipt.read_bytes()
    data = json.loads(raw, object_pairs_hook=unique)
    need(data['status'] == 'passed' and data['installerFile'] == setup.name
         and data['installerBytes'] == setup.stat().st_size and data['installerSha256'] == setup_hash
         and data['archiveSha256'] == zip_hash, 'Installer receipt mismatch')
    helper = pin(data['uninstallerSha256'])
    with zipfile.ZipFile(archive) as z:
        entries = {entry_path(e): e for e in z.infolist()}
        folded = {name.casefold() for name in entries}
        need(len(folded) == len(z.infolist()) and HELPER.casefold() not in folded, 'Duplicate or reserved path')
        for name in folded:
            parts = name.split('/')
            need(not any('/'.join(parts[:i]) in folded for i in range(1, len(parts))), 'ZIP path overlap')
        need(entries[MANIFEST].file_size < 32 * 1024 ** 2, 'Oversize manifest')
        content = z.read(entries[MANIFEST])
        manifest = json.loads(content, object_pairs_hook=unique)
        source = data['sourceCommit']
        need(re.fullmatch('[0-9a-f]{40}', source) and manifest['schemaVersion'] == 1
             and source == manifest['sourceCommit'] == manifest['nativeSourceCommit']
             and manifest['executable'] == EXE and manifest['build']['rehearsal'] is False
             and manifest['buildId'] == 'axismeld-' + match[1].lower() + '-preview', 'Wrong release identity')
        preview.check_installer_identity(match[1], data, manifest)
        rows = {row['path']: row for row in manifest['files']}
        need(len(rows) == len(manifest['files']) and set(rows) == set(entries)-{MANIFEST}
             and len(entries) == data['fileCount'], 'ZIP inventory differs')
        files = {MANIFEST: sha256(content).hexdigest()}
        for name, row in rows.items():
            with z.open(entries[name]) as stream:
                value = file_digest(stream, 'sha256').hexdigest()
            need(value == row['sha256'] and entries[name].file_size == row['size'], 'Bad payload: ' + name)
            files[name] = value
    need(files[EXE] == manifest['binarySha256'] == data['binarySha256'], 'Program mismatch')
    evidence = dict(setup=setup_hash, zip=zip_hash, receipt=sha256(raw).hexdigest(), helper=helper,
                    program=files[EXE], manifest=files[MANIFEST], source=source, count=len(files),
                    previousBuild=manifest.get('previousBuildId'),
                    previousSource=manifest.get('previousSourceCommit'),
                    build=manifest['buildId'], installer=setup.name, archive=archive.name)
    return Release(setup, archive, receipt, match[1], files, evidence)


def unpack(old, dest):
    need(digest(local(old.archive)) == old.evidence['zip'], 'Old ZIP changed')
    fresh(dest)
    with zipfile.ZipFile(old.archive) as z:
        for entry in z.infolist():
            name = entry_path(entry)
            path = dest/name
            need(name in old.files and path.is_relative_to(dest), 'Unexpected extraction path')
            path.parent.mkdir(parents=True, exist_ok=True)
            need(path.parent.resolve(strict=True) == path.parent, 'Redirected extraction directory')
            with z.open(entry) as source, path.open('xb') as target:
                shutil.copyfileobj(source, target)


def inventory(dest):
    files = {}
    pending = [local(dest)]
    while pending:
        for path in pending.pop().iterdir():
            mode = plain(path).st_mode
            if stat.S_ISDIR(mode):
                pending.append(path)
            else:
                need(stat.S_ISREG(mode), 'Unexpected non-file: ' + str(path))
                files[path.relative_to(dest).as_posix()] = digest(path)
    return files


def compare(actual, wanted, row, label):
    missing = sorted(wanted.keys()-actual.keys())
    unexpected = sorted(actual.keys()-wanted.keys())
    changed = sorted(k for k in actual.keys() & wanted.keys() if actual[k] != wanted[k])
    row[label] = dict(files=len(actual), missing=missing, unexpected=unexpected, changed=changed,
                      inventorySha256=sha256(json.dumps(actual, sort_keys=True).encode()).hexdigest())
    need(not (missing or unexpected or changed), 'Inventory mismatch at ' + label)


def add_users(dest, token):
    extras = {}
    for i, name in enumerate(USER_FILES):
        path = dest/name
        path.parent.mkdir(parents=True, exist_ok=True)
        local(path.parent)
        content = json.dumps(dict(fixture=token, index=i)).encode()
        with path.open('xb') as f:
            f.write(content)
        extras[name] = sha256(content).hexdigest()
    return extras


def private_key(token):
    need(re.fullmatch('[a-f0-9]{32}', token), 'Invalid installer test ID')
    return 'Software\\AxisMeldInstallerTests-' + token


def registration(token):
    import winreg
    try:
        handle = winreg.OpenKey(winreg.HKEY_CURRENT_USER, private_key(token), 0,
                                winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
    except FileNotFoundError:
        return None
    with handle:
        return {name: value for name, value, _ in
                (winreg.EnumValue(handle, i) for i in range(winreg.QueryInfoKey(handle)[1]))}


def registered(token, dest, package):
    reg = registration(token)
    helper = dest/HELPER
    need(reg and reg.get('DisplayName') == 'AxisMeld' and reg.get('DisplayVersion') == package.version
         and reg.get('InstallLocation') == str(dest) and reg.get('ManifestSha256') == package.files[MANIFEST]
         and reg.get('HelperSha256') == package.evidence['helper']
         and reg.get('UninstallString') == f'"{helper}"'
         and reg.get('QuietUninstallString') == f'"{helper}" --quiet'
         and not reg.get('Shortcut'), 'Unexpected private registration')
    need(digest(local(dest/MANIFEST)) == package.files[MANIFEST]
         and digest(local(helper)) == package.evidence['helper'], 'Installed manifest or helper changed')
    return {k: reg[k] for k in ('DisplayVersion', 'InstallLocation', 'HelperSha256', 'ManifestSha256')}


def invoke(root, token, package, row, *, uninstall=False, expected=0):
    need(sys.platform == 'win32' and root.name in TRACKS, 'Windows private test directory required')
    private_key(token)
    dest = local(root)/TARGET
    need(dest.parent == root and root.name == row['track'] and token == row['testId']
         and str(dest) == row['destination'], 'Unexpected test destination')
    if os.path.lexists(dest):
        need(local(dest).is_dir(), 'Destination is not a directory')
    env = {k: v for k, v in os.environ.items() if k.upper() not in
           {'TMP', 'TEMP', 'TMPDIR', 'AXISMELD_INSTALL_TEST_ID'}}
    env.update(TMP=str(root), TEMP=str(root), TMPDIR=str(root), AXISMELD_INSTALL_TEST_ID=token)
    if uninstall:
        registered(token, dest, package)
        command = [str(dest/HELPER), '--quiet']
    else:
        need(digest(local(package.setup)) == package.evidence['setup'], 'Installer changed before launch')
        command = [str(package.setup), '--install', str(dest)]
    step = dict(version=package.version, action=command[1], returncode=None)
    row['calls'].append(step)
    status = subprocess.run(command, env=env, cwd=root, stdin=subprocess.DEVNULL, timeout=300,
                            creationflags=subprocess.CREATE_NO_WINDOW, check=False)
    step['returncode'] = status.returncode
    need(status.returncode == expected, f'Unexpected {command[1]} exit {status.returncode}, expected {expected}')


def check_retired_script(root, token, new, row, seeded, name):
    """A genuine portable manifest does not authorize removal of an edited module."""
    dest = local(root/TARGET)
    path = local(dest/name)
    need(path.is_relative_to(dest) and digest(path) == seeded[name], 'Unexpected retired module')
    original = path.read_bytes()
    changed = original + b'\n# local customization\n'
    path.write_bytes(changed)
    invoke(root, token, new, row, expected=1)
    need(registration(token) is None and not any(root.glob('.am-*')),
         'Rejected upgrade left a registration or staging directory')
    compare(inventory(dest), seeded | {name: sha256(changed).hexdigest()}, row, 'protectedEdit')
    path.write_bytes(original)
    need(digest(path) == seeded[name], 'Could not restore retired test module')


def remove_test_install(root, token, package, row):
    need(not any(root.glob('AxisMeld-Uninstall-*.exe')), 'Preexisting worker')
    invoke(root, token, package, row, uninstall=True)
    wait_for_uninstall(root, token, package, row)


def wait_for_uninstall(root, token, package, row):
    """Finish checking an already dispatched uninstall without invoking it twice."""
    dest = root/TARGET
    deadline = time.monotonic()+300
    while ((dest/EXE).exists() or (dest/HELPER).exists() or any(root.glob('.am-*'))
           or registration_pending(registration, token)):
        need(time.monotonic() < deadline, 'Asynchronous uninstall incomplete')
        time.sleep(.25)
    row['registryRemoved'] = True
    # The native async worker copies itself into TEMP. Remove only its verified disposable copy.
    for worker in root.glob('AxisMeld-Uninstall-*.exe'):
        need(re.fullmatch(r'AxisMeld-Uninstall-[0-9a-f]{32}\.exe', worker.name)
             and local(worker).parent == root and digest(worker) == package.evidence['helper'],
             'Unexpected temporary worker')
        while True:
            try:
                worker.unlink()
                break
            except PermissionError:
                need(time.monotonic() < deadline, 'Worker did not exit')
                time.sleep(.25)
    row['uninstalled'] = True


def exercise(root, old, new, row, checkpoint):
    token = uuid.uuid4().hex
    dest = root/TARGET
    row.update(testId=token, destination=str(dest), track=root.name, passed=False, calls=[],
               uninstalled=False, registryRemoved=False)
    need(registration(token) is None, 'Test key already exists')
    need(not list(root.iterdir()), 'Expected empty private directory')
    checkpoint()
    extras = {}
    try:
        if root.name == 'registered':
            invoke(root, token, old, row)
            row['previousRegistration'] = registered(token, dest, old)
            previous = old.installed
        else:
            need(root.name == 'portable', 'Unknown test route')
            unpack(old, dest)
            need(registration(token) is None, 'Unexpected registration during extraction')
            previous = old.files
        compare(inventory(dest), previous, row, 'before')
        extras = row['userFiles'] = add_users(dest, token)
        seeded = previous | extras
        compare(inventory(dest), seeded, row, 'seeded')
        checkpoint()
        if root.name == 'portable':
            retired = sorted(k for k in old.files.keys() - new.files.keys() if k.endswith('.py'))
            if retired:
                check_retired_script(root, token, new, row, seeded, retired[0])
                checkpoint()
        invoke(root, token, new, row)
        row['currentRegistration'] = registered(token, dest, new)
        compare(inventory(dest), new.installed | extras, row, 'upgraded')
        need(not any(root.glob('.am-*')), 'Leftover upgrade staging')
    except Exception as exc:
        row['error'] = str(exc)
    finally:
        try:
            reg = registration(token)
            if reg is not None:
                known = {item.version: item for item in (old, new)}
                package = known.get(reg.get('DisplayVersion'))
                need(package is not None, 'Unknown installed version')
                remove_test_install(root, token, package, row)
                compare(inventory(root), {TARGET+'/'+k: v for k, v in extras.items()}, row, 'afterUninstall')
                need(registration(token) is None, 'Private registration returned')
            else:
                row['registryRemoved'] = True
                need('currentRegistration' not in row, 'Private registration disappeared before uninstall')
        except Exception as exc:
            row['cleanupError'] = str(exc)
    row['passed'] = ('error' not in row and 'cleanupError' not in row and row['registryRemoved']
                     and row['uninstalled'] and 'upgraded' in row and 'afterUninstall' in row)


def load_release(args, prefix):
    return release(*(getattr(args, prefix+'_'+k) for k in
                     ('setup', 'zip', 'setup_sha256', 'zip_sha256', 'receipt')))


def run(args):
    output = fresh(args.output)
    result = dict(passed=False, runs={})

    def checkpoint():
        temp = output/'pending.json'
        with temp.open('x', encoding='utf8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
        temp.replace(output/'result.json')

    checkpoint()
    try:
        old, new = (load_release(args, side) for side in ('old', 'new'))
        result.update(old=old.evidence, new=new.evidence)
        need(old.version.casefold() != new.version.casefold(), 'Expected distinct releases')
        if re.fullmatch(preview.SEMVER, old.version):
            need(preview.version_key(new.version) > preview.version_key(old.version), 'Expected newer release')
        # Older starting versions may skip releases. Bind an exact predecessor to its source.
        if new.evidence['previousBuild'] == old.evidence['build']:
            need(new.evidence['previousSource'] == old.evidence['source'], 'Previous release source mismatch')
        reserved = {name.casefold() for name in USER_FILES}
        for package in (old, new):
            need(reserved.isdisjoint(k.casefold() for k in package.files), 'User fixture conflicts with payload')
        result['removed'] = sorted(old.files.keys()-new.files.keys())
        result['added'] = sorted(new.files.keys()-old.files.keys())
        result['changed'] = sorted(k for k in new.files.keys() & old.files.keys() if new.files[k] != old.files[k])
        for track in TRACKS:
            row = result['runs'][track] = dict(passed=False)
            checkpoint()
            exercise(fresh(output/track), old, new, row, checkpoint)
            checkpoint()
            if not row['passed']:
                break
        old.check_inputs()
        new.check_inputs()
        result['passed'] = (set(result['runs']) == set(TRACKS)
                            and all(r['passed'] for r in result['runs'].values()))
    except Exception as exc:
        result['error'] = str(exc)
    finally:
        checkpoint()
    print('PASS' if result['passed'] else 'FAIL', output/'result.json')
    return 0 if result['passed'] else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for side in ('old', 'new'):
        for kind in ('setup', 'zip'):
            parser.add_argument(f'--{side}-{kind}', required=True, type=Path)
            parser.add_argument(f'--{side}-{kind}-sha256', required=True, type=pin)
        parser.add_argument(f'--{side}-receipt', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if sys.platform != 'win32' or sys.version_info < (3, 11):
        parser.error('Windows and Python 3.11 or later required')
    return run(args)


if __name__ == '__main__':
    raise SystemExit(main())
