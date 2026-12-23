# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Resolve bookmark manual URLs in a private offline host. Never execute a help operator."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys

SCRIPT = Path(__file__).resolve()
PAGE = 'GUID-A15B3808-D3C4-482F-98DD-BC7F45E13A36'
ANCHOR = PAGE + '__GUID-5C4AFBBE-8393-4A8F-A44D-0988BA112EDD'
OPS = {'isolation_bookmark': 'action', 'isolation_recall': 'token'}
IDS = tuple('bpy.ops.view3d.axismeld_' + op for op in OPS)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    exe, fixtures, root = args.blender.resolve(True), args.fixtures.resolve(True), args.output.resolve()
    if (sys.platform != 'win32' or not __debug__ or os.path.lexists(args.output)
            or any(root.is_relative_to(p) for p in (exe.parent, fixtures, SCRIPT.parent))):
        parser.error('Use Windows with assertions and a fresh external output directory')
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    root.mkdir(parents=True)
    log = root / 'events.log'
    cmd = [str(exe), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
           '--python-exit-code', '1', '--python', str(SCRIPT)]
    status = run_private(cmd, isolated_environment(root), log, timeout=120)
    for key, path in (('binary', exe), ('script', SCRIPT)):
        with path.open('rb') as source:
            status[key] = file_digest(source, 'sha256').hexdigest()
    (root / 'monitor.json').write_text(json.dumps(status, indent=2), encoding='utf8')
    data = log.read_bytes()
    sys.stdout.buffer.write(data[-1800:])
    assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0
    assert b'BOOKMARK_HELP_OK' in data and data.rstrip().endswith(b'Blender quit')
    assert not any(s in data for s in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
    assert json.loads((root / 'result.json').read_text('utf8'))['restored']


def lookup(rna):
    return wm.WM_OT_doc_view_manual._lookup_rna_url(rna, verbose=False)


def f1():
    keys = bpy.context.window_manager.keyconfigs.user
    return sorted((km.name, item.idname, item.to_string(), item.value, item.active)
                  for km in keys.keymaps for item in km.keymap_items if item.type == 'F1') if keys else []


def language(code):
    prefix, pairs = ui._isolation_manual()
    expected = f'https://help.autodesk.com/cloudhelp/2026/{code}/Maya-Basics/files/{PAGE}.htm#{ANCHOR}'
    assert sorted((pattern, prefix + path) for pattern, path in pairs) == sorted((i, expected) for i in IDS)
    resolved = {}
    for name, prop in OPS.items():
        assert prop in getattr(bpy.ops.view3d, 'axismeld_' + name).get_rna_type().properties
        for doc in ('view3d.axismeld_' + name, f'VIEW3D_OT_axismeld_{name}.{prop}'):
            rna = wm._wm_doc_get_id(doc, do_url=False)
            assert rna == 'bpy.ops.view3d.axismeld_' + name, (doc, rna)
            resolved[doc] = lookup(rna)
            assert resolved[doc] == expected, (doc, resolved[doc])
    return resolved


def run():
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
    prefs = bpy.context.preferences
    assert not prefs.filepaths.use_scripts_auto_execute and not bpy.data.filepath
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
    assert all(Path(m.__file__).resolve().is_relative_to(Path(bpy.app.binary_path).resolve().parent) for m in (ui, wm))
    prefs.use_preferences_save = False
    view = prefs.view
    original = view.language, view.use_translate_interface
    report = dict(f1=f1(), mappings={})
    native = 'bpy.ops.view3d.localview'
    controls = (native, 'bpy.ops.view3d.axismeld_view_bookmark', 'bpy.ops.object.axismeld_quick_set',
                'bpy.ops.view3d.axismeld_isolate_members', IDS[0] + '_extra', IDS[1] + '.token')

    def plugin():
        return 'https://example.invalid/', ((IDS[0], 'plugin'),)

    try:
        for locale, code in (('zh_HANS', 'CHS'), ('en_US', 'ENU')):
            view.language = locale
            view.use_translate_interface = True
            assert view.language == locale
            report['mappings'][locale] = language(code)
        before = report['controls'] = {key: lookup(key) for key in controls}
        assert before[native].startswith('https://docs.blender.org/manual/')
        bpy.utils.register_manual_map(plugin)
        try:
            assert lookup(IDS[0]) == 'https://example.invalid/plugin'
            assert lookup(IDS[1]) == report['mappings']['en_US']['view3d.axismeld_isolation_recall']
        finally:
            bpy.utils.unregister_manual_map(plugin)
        assert language('ENU') == report['mappings']['en_US']
        ui.unregister_props()
        try:
            assert all(lookup(key) is None for key in IDS)
            assert {key: lookup(key) for key in controls} == before
        finally:
            ui.register_props()
        assert language('ENU') == report['mappings']['en_US']
    finally:
        view.language, view.use_translate_interface = original
    assert f1() == report['f1']
    report['restored'] = True
    (root / 'result.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf8')
    print('BOOKMARK_HELP_OK', report['f1'], flush=True)


if __name__ == '__main__':
    if 'bpy' in sys.modules:
        import bpy
        from bl_operators import wm
        from bl_ui import space_axismeld_view as ui
        run()
    else:
        launch()
