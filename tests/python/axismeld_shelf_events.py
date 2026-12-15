# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""End-to-end shelf edits in three independent, isolated Blender sessions."""
import argparse
from pathlib import Path
import json
import os
import subprocess
import sys
import traceback


def main():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    startup = None
    if os.name == 'nt':
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
    for step in ('edit', 'reopen', 'damaged'):
        env['SHELF_TEST_STEP'] = step
        result = subprocess.run(
            [str(args.blender), '--offline-mode', '--disable-autoexec', '--factory-startup', '--window-border',
             '--window-geometry', '20', '20', '1920', '1017', '--enable-event-simulate',
             '--python-exit-code', '1', '--python', str(Path(__file__).resolve())],
            env=env, capture_output=True, startupinfo=startup, timeout=110)
        transcript = result.stdout + result.stderr
        (root / (step + '.log')).write_bytes(transcript)
        if result.returncode or b'AXISMELD_SHELF_STEP_PASS' not in transcript or b'Traceback' in transcript:
            sys.stdout.buffer.write(transcript[-1800:])
            raise SystemExit(1)
        print('PASS', step, flush=True)
    print('AXISMELD_SHELF_PASS')


if 'bpy' not in sys.modules:
    main()
    raise SystemExit(0)


import bpy
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
C = bpy.context
assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
assert not bpy.data.filepath and C.preferences.system.ui_scale == 1.0
C.preferences.view.show_splash = False
C.preferences.use_preferences_save = False
C.preferences.view.language = 'zh_HANS'
C.preferences.view.use_translate_interface = True
C.preferences.view.show_tooltips = False


def wait(n=10):
    for _ in range(n):yield
def report(name):
    w=C.window
    print(name,w.workspace.name,w.width,w.height,[(a.type,a.x,a.y,a.width,a.height,[(r.type,r.width,r.height) for r in a.regions if r.width>2 and r.height>2]) for a in w.screen.areas],flush=True)
    bpy.ops.screen.screenshot(filepath=str(root/(name+'.png')))
def run():
    win=C.window
    cfg=next(Path(d)/'AxisMeld_Maya_2026.py' for d in bpy.utils.preset_paths('keyconfig') if (Path(d)/'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(cfg))
    yield from wait()
    old=win.workspace
    print('NEW',bpy.ops.axismeld.maya_layout(),flush=True)
    yield from wait(22)
    from bl_ui import space_axismeld_shelf as shelf
    def info(label):
        print('STATE',label,shelf.active(C),shelf.pages()[shelf.active(C)][:6],len(shelf.pages()[shelf.active(C)]),win.workspace.tools.from_space_view3d_mode("OBJECT").idname,len(C.scene.objects),shelf.path().exists(),flush=True)
    def ev(x,y,key="MOUSEMOVE",val="NOTHING",**kwargs):
        win.event_simulate(type=key,value=val,x=x,y=win.height-y,**kwargs)
        yield from wait(4)
    def click(x,y,**kwargs):
        yield from ev(x,y)
        yield from ev(x,y,'LEFTMOUSE','PRESS',**kwargs)
        yield from ev(x,y,'LEFTMOUSE','RELEASE',**kwargs)
    def drag(x,y,a,b,cancel=False):
        yield from ev(x,y)
        yield from ev(x,y,'MIDDLEMOUSE','PRESS')
        yield from ev((x+a)//2,(y+b)//2)
        yield from ev(a,b)
        if cancel:
            yield from ev(a,b,'ESC','PRESS')
            yield from ev(a,b,'ESC','RELEASE')
        yield from ev(a,b,'MIDDLEMOUSE','RELEASE')
    step = os.environ['SHELF_TEST_STEP']
    file = shelf.path()
    assert file.is_relative_to(root)
    edit = bpy.ops.axismeld.shelf_edit
    drop = bpy.ops.axismeld.shelf_drop
    page = bpy.ops.axismeld.shelf_tab
    ok = {'FINISHED'}
    tab = '我的建模'
    if step == 'damaged':
        assert shelf._problem and shelf.pages() == shelf._DEFAULTS
        before = file.read_bytes()
        assert drop(key='move') == {'CANCELLED'}
        assert file.read_bytes() == before
        file.write_bytes((root / 'verified.json').read_bytes())
        assert edit(action='reload') == ok
        assert shelf.pages()[tab] == ['rotate', '#maya.common.select.all']
    elif step == 'reopen':
        assert file.read_bytes() == (root / 'verified.json').read_bytes()
        assert page(tab=tab) == ok
        yield from wait(7)
        assert shelf.pages()[tab] == ['rotate', '#maya.common.select.all']
        assert len(C.selected_objects) == 1
        yield from click(57, 100)
        assert len(C.selected_objects) == 3, len(C.selected_objects)
        assert edit(action='rename', name='验证') == ok
        assert shelf.active(C) == '验证'
        assert edit(action='delete') == ok
        assert tab not in shelf.pages() and '验证' not in shelf.pages()
        file.write_text('{"schema_version":1,"shelves":{"Broken":["unknown"]}}', encoding='utf8')
    else:
        assert step == 'edit' and not file.exists()
        default = shelf._DEFAULTS['Poly Modeling']
        assert shelf.pages()['Poly Modeling'] == default
        assert drop(key='unregistered') == {'CANCELLED'}
        assert not file.exists()
        yield from drag(22, 240, 5, 100)
        info('drop')
        assert shelf.pages()['Poly Modeling'] == ['move'] + default
        assert file.exists()
        first = file.read_bytes()
        yield from drag(18, 100, 106, 100)
        info('reorder')
        assert shelf.pages()['Poly Modeling'] == default[:2] + ['move'] + default[2:]
        assert file.with_name('shelves.json.bak').read_bytes() == first
        before = file.read_bytes()
        yield from drag(22, 274, 10, 100, True)
        yield from drag(22, 274, 452, 433)
        assert file.read_bytes() == before
        assert edit(action='reset') == ok
        assert shelf.pages()['Poly Modeling'] == default
        yield from click(570, 64)
        assert shelf.active(C) == 'Custom'
        assert edit(action='new', name=tab) == ok
        yield from wait()
        yield from drag(22, 274, 30, 100)
        assert shelf.pages()[tab] == ['rotate']
        assert win.workspace.tools.from_space_view3d_mode('OBJECT').idname == 'builtin.select_box'
        yield from click(172, 13)
        yield from click(230, 35, ctrl=True, shift=True)
        assert shelf.pages()[tab] == ['rotate', '#maya.common.select.all']
        yield from click(172, 13)
        yield from drag(206, 35, 8, 100)
        assert shelf.pages()[tab] == ['#maya.common.select.all', 'rotate', '#maya.common.select.all']
        assert len(C.selected_objects) == 1 and len(C.scene.objects) == 3
        assert edit(action='remove', index=0, expected='#maya.common.select.all') == ok
        assert edit(action='separator') == ok
        assert edit(action='remove', index=2, expected='|') == ok
        assert edit(action='right', index=0, expected='rotate') == ok
        assert edit(action='left', index=1, expected='rotate') == ok
        yield from wait()
        yield from click(20, 100)
        assert win.workspace.tools.from_space_view3d_mode('OBJECT').idname == 'builtin.rotate'
        assert shelf.pages()[tab] == ['rotate', '#maya.common.select.all']
        assert json.loads(file.read_bytes())['shelves'] == shelf.pages()
        (root / 'verified.json').write_bytes(file.read_bytes())
        report('my-shelf')
        yield from click(15, 65)
        report('edit-menu')
        yield from ev(15, 65, 'ESC', 'PRESS')
        yield from ev(15, 65, 'ESC', 'RELEASE')
        assert not win.modal_operators
    print('AXISMELD_SHELF_STEP_PASS',step,flush=True)


steps=run()
def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc();sys.stdout.flush();sys.stderr.flush();os._exit(1)
bpy.app.timers.register(tick,first_interval=.6)
