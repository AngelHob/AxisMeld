# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two private viewports. Check one face scope before, during and after solid X-Ray."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--baseline', action='store_true')
    parser.add_argument('--route', choices=('auto', 'setting'), default='auto')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    helper = (fixtures / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, script = args.blender.resolve(strict=True), Path(__file__).resolve()
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(script), '--', str(helper), args.route, str(int(args.baseline)), 'filtered']
    r = run_private(cmd, env, log, timeout=180)
    data = log.read_bytes()
    with exe.open('rb') as f:
        r['binary'] = hashlib.file_digest(f, 'sha256').hexdigest()
    path = root / 'states.jsonl'
    rows = [json.loads(line) for line in path.read_text('utf8').splitlines()] if path.exists() else []
    completed = (r['returncode'] == r['foreground'] == 0 and r['samples'] > 0 and
                 b'XRAY_SCOPE_COMPLETE' in data and b'Traceback' not in data and data.rstrip().endswith(b'Blender quit')
                 and b'Not freed memory blocks' not in data and len(rows) == (5 if args.baseline else 10) and
                 all((root / (row['stage'] + '.png')).stat().st_size for row in rows))
    errors = {row['stage']:row['errors'] for row in rows if row['errors']}
    ok = completed and not errors
    r.update(script=hashlib.sha256(script.read_bytes()).hexdigest(), helper=hashlib.sha256(helper.read_bytes()).hexdigest(),
             completed=completed, route=args.route, baseline=args.baseline, failures=errors,
             baseline_reproduced=ok and args.baseline, passed=ok and not args.baseline)
    (root / 'result.json').write_text(json.dumps(r, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data[-2500:])
    if not ok:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bmesh
import bpy
import numpy as np

helper, route, old, mode = sys.argv[-4:]
assert old in ('0','1') and mode == 'filtered'
sys.path.insert(0, str(Path(helper).parent))
import axismeld_panel_isolate_window as panel

assert Path(panel.__file__).resolve() == Path(helper) and not bpy.app.timers.is_registered(panel.tick)
C, ROOT, baseline = bpy.context, panel.ROOT, old == '1'


def suite():
    yield from panel.settle(12)
    win = next(w for w in C.window_manager.windows if not w.parent)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(10)
    yield from panel.split(win)
    areas = panel.views(win)
    left, right = areas

    def context(area=left):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context():
        panel.seed()
        if not baseline:
            # A second in-scope face completely behind face 0. Face 1 covers both centers.
            bm = bmesh.from_edit_mesh(C.edit_object.data)
            back = bm.faces.new([bm.verts.new((x,y,-.6)) for x,y in
                                 ((-2.5,-.5),(-1.5,-.5),(-1.5,.5),(-2.5,.5))])
            back.select_set(True)
            bm.select_flush_mode()
            bm.normal_update()
            for domain, seq in (('POINT',bm.verts), ('EDGE',bm.edges), ('FACE',bm.faces)):
                attr = seq.layers.int['Artist'+domain]
                for i, elem in enumerate(seq):
                    elem[attr] = 100+i
            bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=True, destructive=True)
    scope = [0] if baseline else [0,3]
    for area in areas:
        with context(area):
            panel.configure(area)
            C.space_data.shading.xray_alpha = .5
    yield from panel.settle(16)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.4, 0))[0] - panel.project(area, (-3.4, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.84*r.width, 1.55*r.height)
        area.tag_redraw()
    yield from panel.settle(12)
    panel.layout(areas)
    with context():
        stable = panel.state()['stable']
    km = C.window_manager.keyconfigs.user.keymaps.get('3D View')
    keys = [k.type for k in km.keymap_items if k.active and k.idname == 'view3d.toggle_xray'
            and k.type in {'Z','X'} and k.value == 'PRESS' and k.alt and not (k.ctrl or k.shift or k.oskey or k.any)
            and k.key_modifier == 'NONE'] if km else []
    assert route == 'setting' or keys, 'No active Alt+X/Z view3d.toggle_xray binding'
    entry = 'setting' if route == 'setting' else 'Alt+'+keys[0]
    print('XRAY_ROUTE', entry, keys, flush=True)

    def pixel(area, xy):
        r = panel.region(area)
        x,y = panel.project(area, xy)
        assert 10 < x < r.width-10 and 10 < y < r.height-10
        return r.x+x, r.y+y

    def event(point, kind, value, **mods):
        win.event_simulate(type=kind, value=value, x=point[0], y=point[1], **mods)

    def key(modifier, name):
        pt = pixel(left, panel.SITES['empty'])
        event(pt, 'MOUSEMOVE', 'NOTHING')
        yield from panel.settle(4)
        mods = {modifier.lower():True}
        event(pt, 'LEFT_'+modifier, 'PRESS', **mods)
        event(pt, name, 'PRESS', **mods)
        event(pt, name, 'RELEASE', **mods)
        event(pt, 'LEFT_'+modifier, 'RELEASE')
        yield from panel.settle(14)

    def pick(area, box=False):
        start = pixel(area, panel.SITES['start'] if box else (1.2,0))
        end = pixel(area, panel.SITES['end']) if box else start
        event(start, 'MOUSEMOVE', 'NOTHING')
        yield from panel.settle(4)
        event(start, 'LEFTMOUSE', 'PRESS')
        yield from panel.settle(2)
        if box:
            for i in range(1,8):
                event(tuple(round(a+(b-a)*i/7) for a,b in zip(start,end)), 'MOUSEMOVE','NOTHING')
                yield from panel.settle(2)
        event(end, 'LEFTMOUSE', 'RELEASE')
        yield from panel.settle(10)

    def toggle(value):
        draws = []

        def drawn():
            if C.window == win and C.area == left and C.space_data.shading.show_xray == value:
                draws.append(True)
        token = bpy.types.SpaceView3D.draw_handler_add(drawn, (), 'WINDOW', 'POST_PIXEL')
        try:
            if entry.startswith('Alt+'):
                yield from key('ALT', keys[0])
            else:
                with context():
                    result = bpy.ops.object.axismeld_m3_setting(action='display.xray')
                    assert result == {'FINISHED'}, result
            left.tag_redraw()
            yield from panel.settle(12)
            assert draws and left.spaces.active.shading.show_xray == value, (entry, value)
            print('XRAY_DRAW', value, len(draws), flush=True)
        finally:
            bpy.types.SpaceView3D.draw_handler_remove(token, 'WINDOW')

    def inspect(stage, selected, xray=False, full=False, local=True):
        path = ROOT / (stage+'.png')
        with C.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            image.colorspace_settings.name = 'Non-Color'
            w,h = image.size
            assert (w,h) == (win.width,win.height)
            pixels = np.empty(w*h*4,dtype=np.float32)
            image.pixels.foreach_get(pixels)
            rgb = pixels.reshape(h,w,4)[:,:,:3]
        finally:
            bpy.data.images.remove(image)
        errors, views = [], []
        with context():
            result = panel.state()
            for k,v in stable.items():
                if k != 'dirty' and result['stable'][k] != v:
                    errors.append(k)
            if result['selection']['FACE'] != selected:
                errors.append('selection')
        for side,area in zip(('left','right'),areas):
            scoped = area == left and local
            with context(area):
                v = C.space_data
                mask = list(v.axismeld_isolate_faces() or ())
                counts = list(v.axismeld_isolate_counts() or ())
                if (bool(v.local_view) != scoped or v.shading.show_xray != (xray and area == left) or
                        mask != (scope if scoped and not full else []) or bool(counts) != bool(mask)):
                    errors.append(side+'-scope')
                if scoped and v.axismeld_isolate_session != serial:
                    errors.append('session')
                views.append(dict(side=side,local=bool(v.local_view),session=v.axismeld_isolate_session,
                                  xray=v.shading.show_xray,mask=mask,counts=counts))
            def sample(k):
                x,y = pixel(area,panel.SITES[k])
                return np.median(rgb[y-3:y+4,x-3:x+4],axis=(0,1))
            contrast = {}
            for k in ('rear','front','side','control'):
                shown = not scoped or (k!='control' and (full or k=='rear'))
                contrast[k] = float(np.max(abs(sample(k)-sample('empty'))))
                if not (contrast[k]>.10 if shown else contrast[k]<.06):
                    errors.append(side+'-'+k)
            views[-1]['contrast'] = contrast
        row = dict(stage=stage,errors=errors,expected=selected,actual=result['selection'],views=views,entry=entry)
        with (ROOT/'states.jsonl').open('a', encoding='utf8') as f:
            print(json.dumps(row),file=f)
        print(stage,errors,row['actual']['FACE'],flush=True)

    serial = 0
    inspect('initial',scope,local=False)
    yield from key('CTRL','ONE')
    serial = left.spaces.active.axismeld_isolate_session
    assert serial and left.spaces.active.local_view
    inspect('isolated',scope)
    yield from toggle(True)
    inspect('xray',scope,True,baseline)
    if not baseline:
        yield from pick(left)
        inspect('xray-side',[],True)
        yield from pick(left,box=True)
        inspect('xray-box',scope,True)
    yield from toggle(False)
    inspect('solid-again',scope,False,baseline)
    if not baseline:
        yield from pick(left,box=True)
        inspect('solid-box',[0])
        yield from pick(left)
        inspect('solid-side',[])
        yield from pick(right)
        inspect('right-side',[2])
    yield from key('CTRL','ONE')
    inspect('exit',scope if baseline else [2],local=False)


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('XRAY_SCOPE_COMPLETE',flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__':
    bpy.app.timers.register(tick, first_interval=1.)
