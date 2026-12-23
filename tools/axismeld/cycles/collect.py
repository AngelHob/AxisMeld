# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Collect and inspect device-only CMake targets without running GPU code. Python 3.14+."""
import argparse
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cycles_delivery import KERNELS, kernel_digests


def inspect_kernel(name, raw):
    if name.endswith('.cubin.zst'):
        sm = int(name.split('_')[2].split('.')[0])
        # CUDA 12.8 emits ABI 8 for Blackwell and ABI 7 for older targets.
        valid = (len(raw) >= 64 and raw.startswith(b'\x7fELF\x02\x01') and raw[18:20] == b'\xbe\x00'
                 and raw[8] in (7, 8) and raw[49 if raw[8] == 8 else 48] == sm and b'kernel_gpu_' in raw)
    elif name.endswith('.fatbin.zst'):
        arch = name.split('_')[1].split('.')[0]
        target = b'hipv4-amdgcn-amd-amdhsa--' + arch.encode()
        valid = (raw.startswith(b'__CLANG_OFFLOAD_BUNDLE__') and target + b'\0' in raw[:4096]
                 and raw[4096:4102] == b'\x7fELF\x02\x01' and b'kernel_gpu_' in raw)
    else:
        target = b'sm_75' if name == 'kernel_compute_75.ptx.zst' else b'sm_50'
        valid = (b'.target ' + target in raw[:1024] and b'.address_size 64' in raw[:1024]
                 and b'release 12.8,' in raw[:1024] and (b'.entry ' in raw or b'.func ' in raw))
    if not valid:
        raise ValueError('Incorrect kernel architecture or format: ' + name)


def collect(nvidia, amd, out):
    if out.exists():
        raise FileExistsError(out)
    report = {}
    with TemporaryDirectory(dir=out.parent) as folder:
        stage = Path(folder)
        for name in sorted(KERNELS):
            backend = 'hip' if 'gfx' in name else 'optix' if 'optix' in name else 'cuda'
            path = (amd if backend == 'hip' else nvidia) / backend / name
            raw = path.with_suffix('').read_bytes()
            if zstd.decompress(path.read_bytes()) != raw:
                raise ValueError('Zstandard round trip differs: ' + name)
            inspect_kernel(name, raw)
            report[name] = sha256(raw).hexdigest()
            shutil.copyfile(path, stage / name)
        compressed = kernel_digests(stage)
        if len(set(compressed.values())) != len(KERNELS):
            raise ValueError('Duplicated kernel binary')
        stage.rename(out)
    return {'uncompressed': report, 'compressed': compressed}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--nvidia', type=Path, required=True)
    parser.add_argument('--amd', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(collect(args.nvidia, args.amd, args.out), indent=2))
