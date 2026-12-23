# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Windows crash observer. Standalone, stdlib only. Never import bpy here."""

import ctypes as ct
from contextlib import contextmanager
import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import struct
import sys
import time
import uuid

JOURNAL = struct.Struct('<68I')  # WM_axismeld_crash.hh
TARGET = 'AxisMeld/GitHub/AngelHob-AxisMeld/crash-v1'
REPO = 'AngelHob/AxisMeld'
FAULTS = {
    0x40000015: 'STATUS_FATAL_APP_EXIT',
    0xC0000005: 'ACCESS_VIOLATION',
    0xC0000006: 'IN_PAGE_ERROR',
    0xC000001D: 'ILLEGAL_INSTRUCTION',
    0xC0000094: 'INTEGER_DIVIDE_BY_ZERO',
    0xC00000FD: 'STACK_OVERFLOW',
    0xC0000374: 'HEAP_CORRUPTION',
    0xC0000409: 'FAIL_FAST',
    0xC0000417: 'INVALID_CRUNTIME_PARAMETER',
    0xE06D7363: 'UNHANDLED_CPP_EXCEPTION',
}


def root():
    return Path(os.environ['LOCALAPPDATA']) / 'AxisMeld' / 'CrashReports'


def key(name):
    value = 2166136261
    for byte in name.encode('ascii'):
        value = ((value ^ byte) * 16777619) & 0xffffffff
    return value


# Resolve only public built-in commands. No plugin IDs, labels, values or input events.
COMMANDS = {key(op): op for op in """
WM_OT_open_mainfile WM_OT_read_homefile WM_OT_recover_auto_save WM_OT_save_as_mainfile
WM_OT_save_mainfile WM_OT_append WM_OT_link WM_OT_tool_set_by_id WM_OT_tool_set_by_index
WM_OT_obj_import WM_OT_obj_export WM_OT_fbx_import WM_OT_fbx_export
SCREEN_OT_axismeld_dock SCREEN_OT_area_split SCREEN_OT_area_join SCREEN_OT_screen_full_area
SCREEN_OT_animation_play SCREEN_OT_frame_jump WORKSPACE_OT_duplicate WORKSPACE_OT_delete
WORKSPACE_OT_axismeld_maya_layout WM_OT_axismeld_menu_set SCREEN_OT_axismeld_dock_page WM_OT_axismeld_command
WM_OT_axismeld_hotbox_dispatch UI_OT_axismeld_swap_attribute_channel VIEW3D_OT_axismeld_panel_display
ED_OT_undo ED_OT_redo ED_OT_undo_history RENDER_OT_render RENDER_OT_view_show RENDER_OT_view_cancel
OBJECT_OT_mode_set OBJECT_OT_editmode_toggle OBJECT_OT_delete OBJECT_OT_select_all OBJECT_OT_join
OBJECT_OT_duplicate OBJECT_OT_duplicate_move OBJECT_OT_modifier_add OBJECT_OT_modifier_apply
OBJECT_OT_transform_apply OBJECT_OT_parent_set OBJECT_OT_convert OBJECT_OT_shade_smooth
VIEW3D_OT_select VIEW3D_OT_select_box VIEW3D_OT_select_lasso VIEW3D_OT_select_circle
VIEW3D_OT_localview VIEW3D_OT_view_selected VIEW3D_OT_view_axis VIEW3D_OT_view_camera
VIEW3D_OT_rotate VIEW3D_OT_move VIEW3D_OT_zoom VIEW3D_OT_toggle_shading
TRANSFORM_OT_translate TRANSFORM_OT_rotate TRANSFORM_OT_resize TRANSFORM_OT_transform
TRANSFORM_OT_edge_slide TRANSFORM_OT_vert_slide TRANSFORM_OT_shrink_fatten
MESH_OT_primitive_cube_add MESH_OT_primitive_plane_add MESH_OT_primitive_cylinder_add
MESH_OT_select_all MESH_OT_select_mode MESH_OT_knife_tool MESH_OT_loopcut_slide MESH_OT_inset
MESH_OT_extrude_region_move MESH_OT_extrude_region MESH_OT_bevel MESH_OT_merge MESH_OT_subdivide
MESH_OT_delete MESH_OT_separate MESH_OT_dissolve_mode MESH_OT_bridge_edge_loops
UV_OT_unwrap UV_OT_smart_project UV_OT_pack_islands UV_OT_select_box
ANIM_OT_keyframe_insert ANIM_OT_keyframe_delete POSE_OT_select_all ARMATURE_OT_extrude
NODE_OT_add_node NODE_OT_link NODE_OT_delete SCULPT_OT_brush_stroke PAINT_OT_image_paint
""".split()}


def decode(data, exit_code, version, build):
    magic, fault, online, count, *ring = JOURNAL.unpack(data)
    code = fault or exit_code
    if magic != 0x41584d31 or code not in FAULTS:
        return None
    steps = [COMMANDS[ring[i % 64]] for i in range(max(0, count - 64), count) if ring[i % 64] in COMMANDS]
    return dict(version=version, build=build, fault=FAULTS[code], steps=steps[-24:]), online == 1


def payload(report):
    """Rebuild from allowlisted fields even on retries. Ignore any other local data."""
    version, build, fault, steps = (report[k] for k in ('version', 'build', 'fault', 'steps'))
    if not (re.fullmatch(r'\d{1,2}\.\d{1,2}\.\d{1,3}', version) and
            re.fullmatch(r'[0-9a-f]{7,40}|unknown', build) and fault in FAULTS.values() and
            isinstance(steps, list) and len(steps) <= 24 and all(op in COMMANDS.values() for op in steps)):
        raise ValueError('Invalid report')
    summary = f'AxisMeld · Windows x64 · Blender {version} · {build}\n{fault}'
    trace = '\n'.join(f'{i}. {op}' for i, op in enumerate(steps, 1)) or '无可识别操作'
    fingerprint = hashlib.sha256((summary + trace).encode()).hexdigest()[:16]
    return {'title': f'[Crash] {fault} · {steps[-1] if steps else "Windows"} · {fingerprint}',
            'body': f'{summary}\n\n崩溃前的命令顺序（可能包含未完成的操作）\n\n```text\n{trace}\n```'}


class Credential(ct.Structure):
    _fields_ = [('flags', ct.c_uint32), ('type', ct.c_uint32), ('target', ct.c_wchar_p),
                ('comment', ct.c_wchar_p), ('written', ct.c_uint32 * 2), ('size', ct.c_uint32),
                ('blob', ct.c_void_p), ('persist', ct.c_uint32), ('count', ct.c_uint32),
                ('attributes', ct.c_void_p), ('alias', ct.c_wchar_p), ('user', ct.c_wchar_p)]


def token_for(grant):
    store = ct.WinDLL('Advapi32', use_last_error=True)
    ref = ct.POINTER(Credential)()
    if store.CredReadW(TARGET, 1, 0, ct.byref(ref)):
        try:
            item = ref.contents
            if item.user == grant and 1 < item.size <= 1024:
                return ct.wstring_at(item.blob, item.size // 2)
        finally:
            store.CredFree(ref)
    return None


def removal_pending():
    return (root() / 'revoking').is_file()


def grant_id():
    try:
        if removal_pending():
            return None
        value = (root() / 'consent').read_text('ascii')
        return value if re.fullmatch('[0-9a-f]{32}', value) else None
    except (OSError, ValueError):
        return None


@contextmanager
def _locked(name):
    """Never block a second observer or UI. Closing the handle releases the byte lock."""
    import msvcrt
    with (root() / name).open('a+b') as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            yield None
        else:
            yield lock


def _revoke(lock):
    marker = root() / 'revoking'
    marker.touch()
    (root() / 'consent').unlink(missing_ok=True)
    if not ct.WinDLL('Advapi32', use_last_error=True).CredDeleteW(TARGET, 1, 0):
        if ct.get_last_error() != 1168:  # ERROR_NOT_FOUND
            raise OSError('Credential removal failed')
    # Increment the decision generation even if the grant is absent both before
    # and after another window's authorize/revoke cycle. No credential data.
    lock.write(b'\0')
    lock.flush()
    marker.unlink(missing_ok=True)


def revoke():
    root().mkdir(parents=True, exist_ok=True)
    with _locked('authorization.lock') as acquired:
        if not acquired:
            raise OSError('Authorization busy')
        _revoke(acquired)


def _decision(lock):
    if removal_pending():
        raise OSError('Credential removal pending')
    return grant_id(), os.fstat(lock.fileno()).st_size


def authorize(chinese):
    root().mkdir(parents=True, exist_ok=True)
    with _locked('authorization.lock') as acquired:
        if not acquired:
            raise OSError('Authorization busy')
        before = _decision(acquired)
    # Keep credentials out of operator properties, Blender undo, Info and .blend files.
    class Prompt(ct.Structure):
        _fields_ = [('size', ct.c_uint32), ('owner', ct.c_void_p), ('message', ct.c_wchar_p),
                    ('caption', ct.c_wchar_p), ('banner', ct.c_void_p)]

    message = ('在密码栏粘贴 GitHub 令牌。确认后允许本机以你的账号自动公开提交崩溃报告。'
               if chinese else 'Paste a GitHub token in Password to authorize automatic public crash issues.')
    prompt = Prompt(ct.sizeof(Prompt), None, message, 'AxisMeld · ' + REPO, None)
    name, secret = ct.create_unicode_buffer('GitHub', 514), ct.create_unicode_buffer(257)
    try:
        code = ct.windll.credui.CredUIPromptForCredentialsW(
            ct.byref(prompt), TARGET, None, 0, name, len(name), secret, len(secret),
            ct.byref(ct.c_int()), 0x40000 | 0x80 | 0x2)  # Generic, always prompt, do not persist.
        if code == 1223:
            return False
        if code or not re.fullmatch(r'(?:github_pat_|ghp_)[A-Za-z0-9_]{24,200}', secret.value):
            raise ValueError('Invalid GitHub token format')
        grant = uuid.uuid4().hex
        item = Credential(type=1, target=TARGET, size=len(secret.value) * 2, blob=ct.addressof(secret),
                          persist=2, user=grant)
        with _locked('authorization.lock') as acquired:
            if not acquired or removal_pending() or before != _decision(acquired):
                return False
            if not ct.windll.advapi32.CredWriteW(ct.byref(item), 0):
                raise OSError('Credential storage failed')
            try:
                (root() / 'consent').write_text(grant, encoding='ascii')
            except OSError:
                _revoke(acquired)
                raise
        return True
    finally:
        ct.memset(secret, 0, ct.sizeof(secret))


def post_issue(body, token):
    import http.client
    connection = http.client.HTTPSConnection('api.github.com', timeout=12)
    try:
        connection.request('POST', f'/repos/{REPO}/issues', json.dumps(body).encode('utf8'), {
            'Content-Type': 'application/json', 'Accept': 'application/vnd.github+json',
            'User-Agent': 'AxisMeld-Crash-Reporter', 'Authorization': 'Bearer ' + token})
        response = connection.getresponse()  # No redirects and no automatic POST replay.
        if response.status == 201:
            number = json.loads(response.read(65536))['number']
            if type(number) is int and number > 0:
                return 'sent', number
        if 300 <= response.status < 500:
            return 'rejected', None
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        pass
    finally:
        connection.close()
    return 'unknown', None


def save(path, data):
    temp = path.with_suffix('.' + uuid.uuid4().hex + '.tmp')
    try:
        temp.write_text(json.dumps(data, indent=2), encoding='ascii')
        temp.replace(path)
    except OSError:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _read_report(path):
    if path.is_file() and not path.is_symlink() and path.stat().st_size <= 8192:
        return json.loads(path.read_text('ascii'))


def recent():
    reports = []
    for path in root().glob('crash-*.json'):
        if not re.fullmatch(r'crash-[0-9]{19}-[0-9a-f]{8}\.json', path.name):
            continue
        try:
            item = _read_report(path)
            if not isinstance(item, dict) or set(item) - {
                    'version', 'build', 'fault', 'steps', 'state', 'grant', 'issue'}:
                continue
            if item['state'] not in ('local', 'pending', 'unknown', 'sent', 'suppressed', 'rejected'):
                continue
            if item['grant'] is not None and not re.fullmatch('[0-9a-f]{32}', item['grant']):
                continue
            payload(item)
        except (KeyError, OSError, TypeError, ValueError, RecursionError):
            continue
        reports.append(path)
    return sorted(reports, reverse=True)


def _expire(stamp, now, interval):
    try:
        stat = stamp.stat()
        if stat.st_size == 0 and now - stat.st_mtime >= interval and not stamp.is_symlink():
            stamp.unlink(missing_ok=True)
    except FileNotFoundError:
        pass


def _claim(path, grant):
    report = _read_report(path)
    if not isinstance(report, dict) or report.get('state') != 'pending' or report.get('grant') != grant:
        return
    body = payload(report)
    token = token_for(grant)
    if not token or grant_id() != grant:
        return
    now = time.time()
    signature = body['title'].rsplit(' ', 1)[-1]
    claimed = []
    try:
        for name, interval in (('signature-' + signature, 86400), ('rate', 1800)):
            stamp = root() / (name + '.stamp')
            try:
                _expire(stamp, now, interval)
                stamp.touch(exist_ok=False)
                claimed.append(stamp)
            except FileExistsError:
                report['state'] = 'suppressed'
                save(path, report)
                return
        report['state'] = 'unknown'
        save(path, report)
        if grant_id() != grant:
            report.update(state='local', grant=None)
            save(path, report)
            return
        claimed.clear()  # Only an actual attempt consumes these slots.
        return report, body, token
    finally:
        for stamp in claimed:
            stamp.unlink(missing_ok=True)


def deliver(path):
    """Serialize state transitions, not network requests. Close releases the byte lock."""
    grant = grant_id()
    if not grant:
        return
    with _locked('delivery.lock') as acquired:
        if not acquired:
            return
        claim = _claim(path, grant)
    if not claim:
        return
    report, body, token = claim
    status, number = post_issue(body, token)
    with _locked('delivery.lock') as acquired:
        if not acquired or _read_report(path) != report:
            return
        report['state'] = status
        if number:
            report['issue'] = number
        save(path, report)


def record(data, code, version, build):
    decoded = decode(data, code, version, build)
    if not decoded:
        return
    report, online = decoded
    # Some Release builds omit the git hash. Hash only the shipped executable,
    # after a fault, so the issue still identifies the exact binary.
    if build == 'unknown':
        for exe in ('AxisMeld.exe', 'blender.exe'):
            try:
                with (Path(__file__).resolve().parents[4] / exe).open('rb') as stream:
                    report['build'] = hashlib.file_digest(stream, 'sha256').hexdigest()[:16]
                break
            except OSError:
                continue
    payload(report)
    root().mkdir(parents=True, exist_ok=True)
    path = root() / f'crash-{time.time_ns()}-{uuid.uuid4().hex[:8]}.json'
    grant = grant_id()
    report.update(state='pending' if grant else 'local', grant=grant)
    save(path, report)
    # Without a handler notification, the last observed online flag may be
    # stale. Defer that case until the next explicitly online launch.
    if grant and online and JOURNAL.unpack(data)[1]:
        deliver(path)
    with _locked('delivery.lock') as acquired:
        if acquired:
            for old in recent()[20:]:
                old.unlink(missing_ok=True)
            for old in root().glob('signature-*.stamp'):
                if re.fullmatch(r'signature-[0-9a-f]{16}\.stamp', old.name):
                    _expire(old, time.time(), 86400)
    return path


def watch(pid, version, build):
    from ctypes import wintypes as w
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.restype = w.HANDLE
    kernel.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    kernel.GetExitCodeProcess.argtypes = [w.HANDLE, ct.POINTER(w.DWORD)]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    # Only observe the launcher. Never inspect the Blender process address space.
    if os.getppid() != pid:
        return
    handle = kernel.OpenProcess(0x101000, False, pid)  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
    if not handle:
        return
    try:
        with mmap.mmap(-1, JOURNAL.size, tagname=f'Local\\AxisMeldCrashV1-{pid}') as page:
            if JOURNAL.unpack(page)[0] != 0x41584d31:
                return
            # Only retry reports that predate this session and have the same explicit grant.
            if JOURNAL.unpack(page)[2] == 1 and grant_id():
                for path in recent()[:20]:
                    try:
                        deliver(path)
                    except (KeyError, OSError, TypeError, ValueError, AttributeError):
                        continue
            code = w.DWORD()
            if kernel.WaitForSingleObject(handle, 0xffffffff) == 0 and kernel.GetExitCodeProcess(handle, ct.byref(code)):
                record(page[:], code.value, version, build)
    finally:
        kernel.CloseHandle(handle)


if __name__ == '__main__' and sys.platform == 'win32' and len(sys.argv) == 4:
    watch(int(sys.argv[1]), sys.argv[2], sys.argv[3])
