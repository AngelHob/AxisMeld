# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise a locally built installer in a fresh directory. No desktop or registry setup."""
import argparse
import hashlib
import json
import mmap
import os
from pathlib import Path
import shutil
import subprocess
import zipfile


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def need(ok, message):
    if not ok:
        raise RuntimeError(message)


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
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    dest = root / '安装 (A)'
    shortcuts = root / 'links'
    shortcuts.mkdir()
    env = dict(os.environ, TMP=str(root), TEMP=str(root), TMPDIR=str(root))

    def run(binary, *argv, expected=0):
        status = subprocess.run([binary, *argv], cwd=root, env=env, timeout=300)
        need(status.returncode == expected, f'Unexpected result {status.returncode} for {argv}')

    run(exe, '--verify')
    run(exe, '--install', dest, '--shortcut-in', shortcuts)
    links = list(shortcuts.glob('*.lnk'))
    need(len(links) == 1 and links[0].stat().st_size, 'Expected one shortcut in the test directory')
    with zipfile.ZipFile(archive) as z:
        prefix = 'AxisMeld-Preview/'
        manifest = json.loads(z.read(prefix + 'AxisMeld-build.json'))
        files = {row['path']: row['sha256'] for row in manifest['files']}
        files['AxisMeld-build.json'] = hashlib.sha256(z.read(prefix + 'AxisMeld-build.json')).hexdigest()
        need(manifest['sourceCommit'] == receipt['sourceCommit'] and manifest['binarySha256'] ==
             receipt['binarySha256'] == digest(dest / 'AxisMeld.exe'), 'Source mismatch')
    actual = {p.relative_to(dest).as_posix(): digest(p) for p in dest.rglob('*') if p.is_file()}
    need(actual == files and len(actual) == receipt['fileCount'], 'Installed file mismatch')
    keep = dest / 'portable' / 'sentinel.txt'
    keep.write_bytes(b'untouched')
    run(exe, '--install', dest, expected=1)
    empty = root / 'empty'
    empty.mkdir()
    run(exe, '--install', empty, expected=1)
    need(not list(empty.iterdir()), 'Changed an existing empty directory')
    run(exe, '--install', str(root) + r'\nested\..\unused', expected=1)
    run(exe, '--install', root / 'NUL.txt', expected=1)
    need(keep.read_bytes() == b'untouched' and not (root / 'unused').exists(), 'Changed an existing destination')

    # Mutate only the embedded ZIP in a private copy to exercise rejection before installation.
    copy = root / 'corrupt.exe'
    shutil.copyfile(exe, copy)
    with archive.open('rb') as f:
        marker = f.read(128)
    with copy.open('r+b') as f, mmap.mmap(f.fileno(), 0) as buf:
        offset = buf.find(marker)
        need(offset >= 0, 'Original ZIP not embedded')
        buf[offset + 128] ^= 1
    run(copy, '--install', root / 'reject', expected=1)
    need(not (root / 'reject').exists() and not list(root.glob('.am-*')), 'Staging files remain')
    result = dict(status='passed', sourceCommit=receipt['sourceCommit'], installerSha256=sha,
                  files=len(files), protected=True, corruptionRejected=True, shortcut=links[0].name)
    (root / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
