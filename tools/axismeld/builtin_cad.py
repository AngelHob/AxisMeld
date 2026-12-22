# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage the offline Windows CAD runtime and its matching, separately downloadable sources."""

from hashlib import file_digest, sha256
from io import BytesIO
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import prepare_nurbs_proto as proto

ROOT = Path(__file__).resolve().parents[2]
LOCK = 'tools/axismeld/cad-runtime.sha256'
PACKAGE = 'python/lib/site-packages/axismeld_nurbs'
KERNEL = 'kernel/_nproto_kernel.cp313-win_amd64.pyd'
WINDOWS = 'nurbs_modeling-0.20.1-windows_x64.zip'

# Pinned by the release's kernel.yml. Do not execute build scripts or install extensions.
_INPUTS = {
    'blender-nurbs.zip': (3_283_777, '4849c271136d1aa219498d7cff867043bdf4cd1ad7e61f40b8c20728ea8b7e69'),
    'brep.zip': (16_447_541, '542a430ff827946e0572e10b5db30bf0bfaf8cff40bec06c055b617a82b024ce'),
    'pybind11-2.13.6.zip': (919_719, 'd0a116e91f64a4a2d8fb7590c34242df92258a61ec644b79127951e821b47be6'),
    'eigen-3.4.0.zip': (3_704_940, 'eba3f3d414d2f8cba2919c78ec6daab08fc71ba2ba4ae502b7e5d4d99fc02cda'),
}

_NOTICE = """AxisMeld built-in CAD, 2026-12-22

NURBS Proto 0.20.1 by ckbrd and contributors, GPL-3.0-or-later.
https://github.com/cekuhnen/blender-nurbs/tree/4afc8fa8564d950b3ce0bd0b4f5f42e61e4ba404
Original kernel: Windows x64 release for CPython 3.13. No OpenUSD bindings.
AxisMeld loads a scoped subset of the UI and data handlers without installing an add-on.
The upstream manifest is omitted. Python adaptation details follow below.

USD BRep, Copyright (c) 2020-2026, NVIDIA CORPORATION & AFFILIATES. All rights reserved.
Apache-2.0. See the complete upstream notices for component-specific terms.
https://github.com/NVIDIA-Omniverse/usd-brep/tree/3fd5b9548d19aa8c12c29bc9637a96d42a06f8a5
pybind11 2.13.6, Copyright (c) 2016 Wenzel Jakob. BSD-3-Clause.
https://github.com/pybind/pybind11/tree/v2.13.6
Eigen 3.4.0, Eigen authors. MPL-2.0 and individual file terms.
https://gitlab.com/libeigen/eigen/-/tree/3.4.0

See notices/ in this directory. Download the matching CAD-Sources.zip and the full
AxisMeld source from the release listed in AxisMeld-README.txt, at no additional charge.
https://github.com/AngelHob/AxisMeld/releases
"""

_BUILD = """Rebuild on Windows x64 with Visual Studio C++, CMake and CPython 3.13 with development headers.
Unpack this archive into an empty directory. From that directory, use:
cmake -S kernel_build -B build -A x64 -DPython3_EXECUTABLE=C:/Python313/python.exe
cmake --build build --config Release --parallel 4

The unmodified upstream CMake project writes the library into blender_nurbs/kernel.
With AxisMeld closed, work on a separate copy of the portable package. Replace the
matching PYD under <version>/python/lib/site-packages/axismeld_nurbs/kernel.
The shipped Python source is editable there. The original Python and patched
files are also supplied here in blender_nurbs/ and axismeld_nurbs/ respectively.
The full host and the distribution steps are in the matching AxisMeld source.
See docs/development/2026-12-22-cad-delivery.md for the pinned offline inputs.
"""


def fingerprint(folder, *, after_run=False):
    """Cover each relative path and its bytes, independently of the release manifest."""
    digest = sha256()
    for path in sorted(folder.rglob('*'), key=lambda item: item.relative_to(folder).as_posix()):
        if path.is_symlink():
            raise ValueError(f'Unexpected link in CAD runtime: {path}')
        if path.is_dir():
            continue
        if after_run and path.parent.name == '__pycache__' and path.suffix == '.pyc':
            continue
        with path.open('rb') as handle:
            checksum = file_digest(handle, 'sha256').hexdigest()
        digest.update(f'{checksum}  {path.relative_to(folder).as_posix()}\n'.encode())
    return digest.hexdigest()


def verify(folder, expected, *, after_run=False):
    if not folder.is_dir() or folder.is_symlink() or fingerprint(folder, after_run=after_run) != expected:
        raise ValueError(f'Built-in CAD runtime differs from the pinned source: {folder}')


def _write(archive, name, content):
    entry = ZipInfo(name)
    entry.create_system = 3
    entry.external_attr = 0o100644 << 16
    archive.writestr(entry, content, compress_type=ZIP_DEFLATED, compresslevel=6)


def _source(inputs, name):
    size, checksum = _INPUTS[name]
    with (inputs / name).open('rb') as handle:
        raw = handle.read(size + 1)
    if len(raw) != size or sha256(raw).hexdigest() != checksum:
        raise ValueError(f'Expected pinned CAD source archive: {name}')
    return ZipFile(BytesIO(raw))


def _sources(inputs, files, output):
    # Keep the exact include layout used by the upstream CMake build. No compiled
    # library, add-on installer, unrelated sample models or integration fixtures.
    groups = (
        ('blender-nurbs.zip', '', ('kernel_build/', 'blender_nurbs/', 'README.md', '.github/workflows/kernel.yml')),
        ('brep.zip', 'third_party/usd-brep/', ('source/', 'LICENSE', 'THIRD_PARTY_NOTICES.md')),
        ('pybind11-2.13.6.zip', 'third_party/pybind11_pkg/pybind11/', ('include/', 'LICENSE')),
        ('eigen-3.4.0.zip', 'third_party/eigen/', ('Eigen/', 'COPYING.')),
    )
    for archive_name, prefix, keep in groups:
        with _source(inputs, archive_name) as source:
            for item in source.infolist():
                name = item.filename.partition('/')[2]
                if item.is_dir() or not name.startswith(keep):
                    continue
                data = source.read(item)
                _write(output, prefix + name, data)
                if name.startswith(('COPYING.', 'LICENSE', 'THIRD_PARTY_NOTICES.md')):
                    component = archive_name.removesuffix('.zip')
                    files[f'notices/{component}/{name}'] = data
    for script in ('builtin_cad.py', 'prepare_nurbs_proto.py'):
        _write(output, 'tools/axismeld/' + script, Path(__file__).with_name(script).read_bytes().replace(b'\r\n', b'\n'))
    files['notices/GPL-3.0-or-later.txt'] = (ROOT / 'release/license/spdx/GPL-3.0-or-later.txt').read_bytes().replace(
        b'\r\n', b'\n')
    _write(output, 'README.txt', _BUILD.encode())


def stage(inputs, runtime, sources):
    """Create in new directories only. Never import the payload or modify the CMake candidate."""
    if runtime.exists() or runtime.is_symlink() or sources.exists() or sources.is_symlink():
        raise FileExistsError('Use new paths for built-in CAD and corresponding sources')
    with tempfile.TemporaryDirectory(dir=sources.parent) as work:
        files = {name: data for name, data in proto.adapted_files(inputs / WINDOWS)
                 if name != 'blender_manifest.toml'}
        if KERNEL not in files:
            raise ValueError('Missing Windows x64 CAD kernel')
        changes = sorted(name for name, data in files.items()
                         if name.endswith('.py') and data.startswith(b'# Modified for AxisMeld'))
        files['AXISMELD.txt'] = (_NOTICE + f'\nOriginal SHA256 {proto.SOURCE_SHA256}\n' +
                                 'Preserve Blender hotkeys, selection and grid. Check offset faces and STEP/IGES writes.\n'
                                 'Adaptation: tools/axismeld/prepare_nurbs_proto.py\nModified files:\n' +
                                 '\n'.join(changes) + '\n').encode()
        bundle = Path(work) / 'sources.zip'
        with ZipFile(bundle, 'x') as output:
            _sources(inputs, files, output)
            for name, data in sorted(files.items()):
                if name != KERNEL:
                    _write(output, 'axismeld_nurbs/' + name, data)
        runtime.mkdir(parents=True)
        for name, data in files.items():
            path = runtime / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)
        bundle.rename(sources)
