# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Inventory the Windows preview GPU payload without loading any executable."""
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree

CUDA = ('50', '52', '60', '70', '75', '86', '120')
HIP = ('1010', '1011', '1012', '1030', '1031', '1032', '1034', '1035', '1036',
       '1100', '1101', '1102', '1103', '1150', '1151', '1152', '1153', '1200', '1201')
OPTIX = ('optix', 'optix_mnee', 'optix_shader_raytrace', 'optix_osl', 'optix_osl_mnee',
         'optix_osl_shader_raytrace', 'optix_osl_shadow', 'optix_osl_shadow_curve',
         'optix_osl_volume', 'optix_osl_camera', 'optix_osl_services')
KERNELS = {f'kernel_sm_{arch}.cubin.zst' for arch in CUDA} | {'kernel_compute_75.ptx.zst'} | {
    f'kernel_gfx{arch}.fatbin.zst' for arch in HIP} | {f'kernel_{name}.ptx.zst' for name in OPTIX}
SHARED = ('sycl9.dll', 'ur_loader.dll', 'ur_adapter_level_zero_v2.dll',
          'ur_win_proxy_loader.dll', 'embree4.dll', 'tbb12.dll', 'ze_loader.dll')
CRT = ('msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll')
INTEL = ('dg2', 'mtl', 'arl-h', 'bmg', 'lnl', 'ptl')
FLAGS = {
    'WITH_CYCLES_DEVICE_CUDA': 'ON', 'WITH_CYCLES_DEVICE_HIP': 'ON',
    'WITH_CYCLES_DEVICE_OPTIX': 'ON', 'WITH_CYCLES_DEVICE_ONEAPI': 'ON',
    'WITH_CYCLES_CUDA_BINARIES': 'OFF', 'WITH_CYCLES_HIP_BINARIES': 'OFF',
    'WITH_CYCLES_ONEAPI_BINARIES': 'ON', 'WITH_NANOVDB': 'ON', 'WITH_CYCLES_DEBUG': 'OFF',
}


def kernel_digests(directory):
    actual = {p.name for p in directory.iterdir() if p.is_file()}
    if actual != KERNELS:
        raise ValueError('Unexpected Cycles kernels: ' + ', '.join(sorted(KERNELS ^ actual)))
    result = {}
    for name in sorted(actual):
        content = (directory / name).read_bytes()
        if len(content) < 16 or not content.startswith(b'\x28\xb5\x2f\xfd'):
            raise ValueError('Invalid Zstandard kernel: ' + name)
        result[name] = sha256(content).hexdigest()
    return result


def inventory(runtime, version, executable):
    kernels = kernel_digests(version / 'scripts/addons_core/cycles/lib')
    name = 'cycles_kernel_oneapi_aot.dll'
    if sorted(p.name for p in runtime.glob('cycles_kernel_oneapi*.dll')) != [name]:
        raise ValueError('Expected one Cycles oneAPI AOT library')
    binaries = [runtime / name, *(runtime / 'blender.shared' / dll for dll in SHARED),
                *(runtime / 'blender.crt' / dll for dll in CRT)]
    libraries = {}
    for path in binaries:
        content = path.read_bytes()
        offset = int.from_bytes(content[60:64], 'little')
        if not content.startswith(b'MZ') or content[offset:offset + 6] != b'PE\0\0\x64\x86':
            raise ValueError('Expected x64 DLL: ' + path.name)
        libraries[path.relative_to(runtime).as_posix()] = sha256(content).hexdigest()
    if name.encode() + b'\0' not in (runtime / executable).read_bytes():
        raise ValueError('Missing oneAPI library reference in native executable')
    assemblies = {}
    for folder, names in (('blender.shared', SHARED), ('blender.crt', CRT)):
        manifest = runtime / folder / (folder + '.manifest')
        data = manifest.read_bytes()
        files = {node.attrib['name'].lower() for node in ElementTree.fromstring(data).findall('{*}file')}
        if missing := set(names) - files:
            raise ValueError(f'{folder} assembly missing: {sorted(missing)}')
        assemblies[folder] = sha256(data).hexdigest()
    return {'oneAPI': 'AOT', 'kernels': kernels, 'libraries': libraries, 'assemblies': assemblies}


if __name__ == '__main__':
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runtime', type=Path)
    root = parser.parse_args().runtime
    version, = (p for p in root.iterdir() if (p / 'scripts/modules').is_dir())
    exe, = (name for name in ('blender.exe', 'AxisMeld.exe') if (root / name).is_file())
    print(json.dumps(inventory(root, version, exe), indent=2))
