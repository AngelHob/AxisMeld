# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build the offline Windows installer from a trusted, already published-format ZIP."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from windows_delivery import MANIFEST, PREFIX, PUBLIC_EXE, digest, need, runtime_binaries, safe_member
from axismeld_native_preview_audit import file_map
import preview_version as preview


def inspect_zip(path, source, version):
    with zipfile.ZipFile(path) as archive:
        members = {}
        for entry in archive.infolist():
            name = entry.filename
            need(name == entry.orig_filename and safe_member(name) and not entry.is_dir()
                 and not entry.flag_bits & 1 and not entry.external_attr & 0x400
                 and not stat.S_ISLNK(entry.external_attr >> 16), 'Unsafe entry: ' + name)
            members[name[len(PREFIX) + 1:]] = entry
        names = {key.casefold() for key in members}
        need(len(names) == len(archive.infolist()), 'Duplicate path')
        for name in names:
            need(not any(str(parent) in names for parent in PurePosixPath(name).parents),
                 'File and directory overlap')
        need(members[MANIFEST].file_size < 32 * 1024 * 1024, 'Oversize build manifest')
        raw = archive.read(members[MANIFEST])
        manifest = json.loads(raw)
        need(manifest['sourceCommit'] == manifest['nativeSourceCommit'] == source, 'Wrong source commit')
        need(manifest['build']['rehearsal'] is False, 'Cannot install a rehearsal package')
        preview.check_manifest(manifest, version)
        expected = file_map(manifest['files'], 'Package')
        need('uninstall.exe' not in names, 'Reserved installer filename')
        need(MANIFEST not in expected and runtime_binaries(expected, manifest) == (PUBLIC_EXE,),
             'Expected one public launcher')
        need(expected[PUBLIC_EXE]['sha256'] == manifest['binarySha256'], 'Wrong executable')
        expected[MANIFEST] = dict(size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        need(set(expected) == set(members), 'ZIP inventory differs')
        lines = []
        for name, info in sorted(members.items()):
            row = expected[name]
            need(info.file_size == row['size'], 'Size mismatch: ' + name)
            lines.append(f"{row['sha256']}\t{row['size']}\t{name}\n")
        return manifest['binarySha256'], lines


def compile_exe(work, compiler, filename):
    base = Path(os.environ['ProgramFiles(x86)'])
    if not compiler:
        vswhere = base / 'Microsoft Visual Studio/Installer/vswhere.exe'
        hits = subprocess.check_output([str(vswhere), '-latest', '-products', '*', '-utf8',
                                        '-find', r'MSBuild\Current\Bin\Roslyn\csc.exe'],
                                       encoding='utf-8-sig').splitlines()
        need(hits, 'Roslyn compiler missing. Pass --csc or install Visual Studio Build Tools.')
        compiler = Path(hits[0])
    compiler = compiler.resolve(strict=True)
    refs = base / 'Reference Assemblies/Microsoft/Framework/.NETFramework/v4.8'
    assemblies = ['mscorlib', 'System', 'System.Core', 'System.Windows.Forms', 'System.Drawing',
                  'System.IO.Compression', 'Microsoft.CSharp', 'System.Web', 'System.Web.Extensions']
    for item in ('Setup.cs', 'Uninstall.cs', 'Maintenance.cs', 'app.manifest'):
        shutil.copyfile(HERE / item, work / item)
    cmd = [str(compiler), '/noconfig', '/nostdlib+', '/nologo', '/target:winexe', '/platform:x64',
           '/codepage:65001', '/deterministic+', '/optimize+', '/debug-', '/highentropyva+',
           '/win32manifest:app.manifest',
           *['/reference:' + str(refs / (a + '.dll')) for a in assemblies], 'Maintenance.cs']
    env = dict(os.environ, TEMP=str(work), TMP=str(work))
    subprocess.run([*cmd, '/out:Uninstall.exe', 'Uninstall.cs'], cwd=work, check=True, env=env)
    helper = digest(work / 'Uninstall.exe')
    with (work / 'inventory.txt').open('a', encoding='utf8', newline='\n') as inventory:
        inventory.write(f"{helper}\t{(work / 'Uninstall.exe').stat().st_size}\tUninstall.exe\n")
    subprocess.run([*cmd, '/out:' + filename, '/resource:payload.zip,payload', '/resource:inventory.txt,inventory',
                    '/resource:Uninstall.exe,uninstaller', 'Setup.cs'], cwd=work, check=True, env=env)
    return digest(compiler), helper


def rename_output(source, destination):
    """Allow a short Windows lock on the just-verified EXE or its parent to clear."""
    for attempt in range(9):
        if os.path.lexists(destination):
            raise FileExistsError(destination)
        try:
            source.rename(destination)
            return
        except OSError as error:
            if attempt == 8 or getattr(error, 'winerror', None) not in {5, 32, 33}:
                raise
            time.sleep(min(0.1 * 2 ** attempt, 1.0))


def output_path(path):
    # Resolving a dangling final link would silently redirect the release.
    need(path.name not in {'', '..'} and not os.path.lexists(path), 'Use a new output directory')
    return path.parent.resolve() / path.name


def build(args):
    match = re.fullmatch(rf'AxisMeld-({preview.SEMVER})-Setup', args.name)
    need(match and re.fullmatch('[a-f0-9]{40}', args.source_commit), 'Invalid name or commit')
    need(re.fullmatch('[a-f0-9]{64}', args.sha256), 'Expected trusted ZIP SHA-256')
    dest = output_path(args.output)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix='setup-') as temp:
        work = Path(temp)
        payload = work / 'payload.zip'
        shutil.copyfile(args.archive, payload)
        need(digest(payload) == args.sha256, 'Unexpected ZIP SHA-256')
        binary, lines = inspect_zip(payload, args.source_commit, match[1])
        (work / 'inventory.txt').write_text(match[1] + '\n' + args.sha256 + '\n' + ''.join(lines),
                                             encoding='utf-8', newline='\n')
        filename = args.name + '.exe'
        csc_sha, helper_sha = compile_exe(work, args.csc, filename)
        exe = work / filename
        subprocess.run([str(exe), '--verify'], cwd=work, check=True, timeout=300)
        sha = digest(exe)
        receipt = dict(status='passed', sourceCommit=args.source_commit, archiveSha256=args.sha256,
                       projectVersion=match[1], buildId=preview.tag_for(match[1]),
                       installerFile=filename, installerSha256=sha, installerBytes=exe.stat().st_size,
                       binarySha256=binary, fileCount=len(lines), compilerSha256=csc_sha,
                       uninstallerSha256=helper_sha)
        result = work / 'result'
        result.mkdir()
        rename_output(exe, result / filename)
        (result / (filename + '.sha256')).write_text(f'{sha}  {filename}\n', encoding='ascii', newline='\n')
        (result / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n',
                                              encoding='utf-8', newline='\n')
        rename_output(result, dest)
        print(json.dumps(receipt, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--sha256', type=str.lower, required=True)
    parser.add_argument('--source-commit', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--name', required=True)
    parser.add_argument('--csc', type=Path)
    build(parser.parse_args())


if __name__ == '__main__':
    main()
