# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Windows only. Verify a trusted local AxisMeld package on Intel/AMD. Python 3.14+."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BACKENDS = ('ONEAPI', 'HIP')


def fingerprint(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def archive(blob):
    pos = 8
    targets = set()
    while pos < len(blob):
        head = blob[pos:pos+60]
        if len(head) != 60 or head[58:] != b'`\n':
            raise ValueError('Truncated device archive')
        name = head[:16].decode('ascii').strip().rstrip('/')
        length = int(head[48:58])
        pos += 60
        if length < 0 or pos + length > len(blob):
            raise ValueError('Truncated member ' + name)
        if not name.startswith('pad_'):
            if name in targets or blob[pos:pos+4] != b'\x7fELF':
                raise ValueError('Duplicate or invalid device ELF ' + name)
            targets.add(name)
        pos += length + length % 2
    return targets


def payload(binary, backend):
    from compression import zstd
    sys.path.insert(0, str(HERE.parents[1] / 'tools/axismeld'))
    from cycles_delivery import HIP, INTEL
    from cycles.collect import inspect_kernel

    if backend == 'HIP':
        lib, = binary.parent.glob('*/scripts/addons_core/cycles/lib')
        files = {}
        for arch in HIP:
            path = lib / ('kernel_gfx' + arch + '.fatbin.zst')
            inspect_kernel(path.name, zstd.decompress(path.read_bytes()))
            files[path.name] = fingerprint(path)
        return dict(architectures=list(HIP), files=files)
    dll = binary.parent / 'cycles_kernel_oneapi_aot.dll'
    contents = dll.read_bytes()
    # ocloc 2026.2.3 "ids arl-h" reports 12.74.4. The archive stores this numeric spelling.
    expected = {'64.' + ('12.74.4' if name == 'arl-h' else name) for name in INTEL} | {'generic_ir'}
    counts = Counter()
    for match in re.finditer(re.escape(b'\x28\xb5\x2f\xfd'), contents):
        decoder = zstd.ZstdDecompressor()
        try:
            blob = decoder.decompress(memoryview(contents)[match.start():], max_length=64 << 20)
        except zstd.ZstdError:
            continue  # A coincidental magic value inside a compressed frame.
        if not decoder.eof:
            raise ValueError('Unfinished or oversized device frame')
        if blob.startswith(b'!<arch>\n'):
            found = archive(blob)
            if found != expected:
                raise ValueError('Incorrect Intel targets ' + str(sorted(found)))
            counts['archives'] += 1
        elif blob.startswith(b'\x03\x02#\x07'):
            counts['spirv'] += 1
    if not counts['archives'] or not counts['spirv']:
        raise ValueError('Missing AOT archives or portable SPIR-V')
    return dict(library=fingerprint(dll), members=sorted(expected), **counts)


def probe():
    import bpy
    import ctypes as ct
    from ctypes import wintypes as wt

    root = Path(os.environ['AXISMELD_TEST_ROOT'])
    assert bpy.app.factory_startup and bpy.app.background and not bpy.app.online_access
    assert Path(bpy.utils.user_resource('CONFIG')).resolve() == root / 'user/config'
    binary = Path(bpy.app.binary_path).resolve()
    backend = os.environ['AXM_GPU_BACKEND']
    system = ct.WinDLL('kernel32', use_last_error=True)
    system.GetModuleHandleW.argtypes = [wt.LPCWSTR]
    system.GetModuleHandleW.restype = wt.HMODULE
    system.GetModuleFileNameW.argtypes = [wt.HMODULE, wt.LPWSTR, wt.DWORD]
    system.GetModuleFileNameW.restype = wt.DWORD

    def loaded(name):
        handle = system.GetModuleHandleW(name)
        if not handle:
            return None
        buf = ct.create_unicode_buffer(32768)
        if not 0 < system.GetModuleFileNameW(handle, buf, len(buf)) < len(buf):
            raise ct.WinError(ct.get_last_error())
        return str(Path(buf.value).resolve())

    libraries = (['cycles_kernel_oneapi_aot.dll', 'sycl9.dll', 'ur_loader.dll',
                  'ur_adapter_level_zero_v2.dll', 'ze_loader.dll', 'ur_win_proxy_loader.dll',
                  'embree4.dll', 'tbb12.dll'] if backend == 'ONEAPI' else ['amdhip64_7.dll', 'amdhip64_6.dll'])
    prefs = bpy.context.preferences.addons['cycles'].preferences
    info = dict(path=os.environ['PATH'], backend=backend, devices=[], modules={}, errors=[])
    handles = []
    try:
        info['compiled'] = backend in {row[0] for row in prefs.get_device_types(bpy.context)}
        devices = prefs.get_devices_for_type(backend)
        info['devices'] = [dict(name=d.name, driver_ok=d.meets_driver_requirement)
                           for d in devices if d.type == backend]
        observed = {name: loaded(name) for name in libraries}
        for name in libraries:
            entry = info['modules'][name] = dict(after_enumeration=observed[name])
            expected = binary.parent / ('' if name.startswith('cycles_') else 'blender.shared') / name
            if backend == 'HIP':
                # Driver-owned libraries are optional only when there is no AMD GPU.
                continue
            try:
                handles.append(ct.WinDLL(str(expected.resolve(strict=True)), winmode=0))
                entry['after_load'] = loaded(name)
                if (not entry['after_load'] or Path(entry['after_load']) != expected.resolve() or
                        (observed[name] and Path(observed[name]) != expected.resolve())):
                    info['errors'].append('Incorrect module path: ' + name)
            except OSError as error:
                info['errors'].append(f'{name}: {error}')
        if backend == 'ONEAPI' and not info['errors']:
            # Compare the exact UR 0.12 ABI shipped with this version. This checks
            # function pointers only. It does not initialize a compute queue.
            adapter = ct.WinDLL(loaded('ur_adapter_level_zero_v2.dll'), winmode=0)
            get_table = adapter.urGetAdapterProcAddrTable
            get_table.argtypes = [ct.c_uint32, ct.c_void_p]
            get_table.restype = ct.c_uint32
            table = (ct.c_void_p * 32)()
            info['ur_ddi_0_12'] = get_table(12, table)
            info['adapter_entries'] = sum(bool(x) for x in table[:7])
            if info['ur_ddi_0_12'] or info['adapter_entries'] != 7:
                info['errors'].append('UR 0.12 adapter interface not available')
            ze = ct.WinDLL(loaded('ze_loader.dll'), winmode=0)
            ze.zeInit.argtypes = [ct.c_uint32]
            ze.zeInit.restype = ct.c_uint32
            info['ze_init_gpu_only'] = hex(ze.zeInit(1))
    finally:
        (root / 'probe.json').write_text(json.dumps(info, indent=2), encoding='utf8')


def adapters():
    system = Path(os.environ['SystemRoot']) / 'System32'
    command = ("$ErrorActionPreference='Stop'; Get-CimInstance Win32_VideoController | "
               "ForEach-Object { if ($_.PNPDeviceID -match '^PCI.+VEN_(8086|1002)&') { $Matches[1] } }")
    query = subprocess.run([str(system / 'WindowsPowerShell/v1.0/powershell.exe'), '-NoProfile',
                            '-NonInteractive', '-Command', command], capture_output=True, timeout=45, check=True)
    return set(query.stdout.decode('ascii').split())


def classify(backend, present, info, *, render=None, log=''):
    if info['errors'] or not info['compiled']:
        return 'DEPENDENCY_FAILED'
    if not info['devices']:
        return 'DEVICE_FAILED' if present else 'NO_DEVICE'
    if backend == 'ONEAPI' and info.get('ze_init_gpu_only') != '0x0':
        return 'DEVICE_FAILED'
    if not any(device['driver_ok'] for device in info['devices']):
        return 'DEVICE_FAILED'
    if render is None:
        return 'ENUMERATED'
    if re.search(r'fall(?:ing)? back to CPU|device:\s*CPU\s*\(', log, re.I):
        return 'CPU_FALLBACK'
    if not render.get('passed') or render.get('backend') != backend:
        return 'DEVICE_FAILED'
    if backend == 'HIP' and 'Using precompiled kernel.' not in log:
        return 'KERNEL_UNCONFIRMED'
    if not any(d['name'] == render['device'] and d['driver_ok'] for d in info['devices']):
        return 'DEVICE_FAILED'
    if not all(sum(render.get('batches', {}).get(stage, [])) >= 2 for stage in ('preview', 'final')):
        return 'DEVICE_FAILED'
    return 'GPU_RENDERED'


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--backend', choices=BACKENDS, required=True)
    parser.add_argument('--render', action='store_true', help='Run private preview and final only on a detected GPU')
    args = parser.parse_args()
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    system = Path(os.environ['SystemRoot'])
    for key in list(env):
        if key.upper().startswith(('ONEAPI', 'SYCL_', 'ZE_', 'ZES_', 'UR_', 'HIP_', 'ROCM_', 'CYCLES_')):
            del env[key]
    env.update(PATH=os.pathsep.join(map(str, (system / 'System32', system))), AXM_GPU_BACKEND=args.backend,
               LOCALAPPDATA=str(root / 'local'), APPDATA=str(root / 'roaming'), SYCL_CACHE_DIR=str(root / 'sycl'))
    for folder in ('local', 'roaming', 'sycl'):
        (root / folder).mkdir()
    report = dict(backend=args.backend, binary=fingerprint(binary), status='PROBE_FAILED')
    try:
        report['payload'] = payload(binary, args.backend)
        present = report['pci_present'] = {'ONEAPI': '8086', 'HIP': '1002'}[args.backend] in adapters()
        cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--log', 'cycles', '--log-level', 'info', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
        probe_env = env.copy()
        if args.backend == 'ONEAPI':
            # Enable driver diagnostics in the disposable enumeration child only.
            probe_env.update(SYCL_UR_TRACE='-1', UR_LOG_LOADER='level:debug', UR_LOG_LEVEL_ZERO='level:debug',
                             ZEL_ENABLE_LOADER_LOGGING='1', ZEL_LOADER_LOGGING_LEVEL='debug',
                             ZEL_LOADER_LOG_CONSOLE='1')
        with (root / 'probe.log').open('wb') as out:
            subprocess.run(cmd, env=probe_env, cwd=root, stdout=out, stderr=subprocess.STDOUT, timeout=100, check=True)
        info = report['probe'] = json.loads((root / 'probe.json').read_bytes())
        report['diagnostics'] = [line for line in (root / 'probe.log').read_text('utf8', errors='replace').splitlines()
                                 if re.search('error|failed|warning|fallback|drivers discovered', line, re.I)]
        status = report['status'] = classify(args.backend, present, info)
        if args.render and status == 'ENUMERATED':
            directory = root / 'render'
            command = [sys.executable, '-B', '-X', 'utf8', str(HERE / 'axismeld_016_cycles_gpu.py'),
                       '--blender', str(binary), '--output', str(directory), '--backend', args.backend]
            report['status'] = 'DEVICE_FAILED'
            result = subprocess.run(command, env=env, cwd=root, check=False)
            report['runner_exit'] = result.returncode
            log = directory / 'render.log'
            record = directory / 'result.json'
            rendered = json.loads(record.read_bytes()) if record.exists() and result.returncode == 0 else {}
            report['status'] = classify(args.backend, present, info, render=rendered,
                                        log=log.read_text('utf8', errors='replace') if log.exists() else '')
    finally:
        (root / 'verification.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print('AXISMELD_GPU_012', args.backend, report['status'])
    if report['status'] == 'NO_DEVICE':
        raise SystemExit(2)
    if report['status'] != ('GPU_RENDERED' if args.render else 'ENUMERATED'):
        raise SystemExit(1)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if 'bpy' in sys.modules:
        probe()
    else:
        launch()
