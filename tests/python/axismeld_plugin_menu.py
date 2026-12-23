# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Open LoopTools via the native context menu in two real, isolated layouts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


ROUTES = {'both': ('maya', 'blender'), 'mouse': ('mouse-zh', 'mouse-en')}


def routes(key):
    return ROUTES.get(key, (key,))


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--looptools', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--only', choices=('maya', 'blender', 'both', 'mouse', 'mouse-zh', 'mouse-en', 'split', 'history-zh'),
                        default='both')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires assertions and the Windows private desktop runner')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    from axismeld_tide_plugins.production_plugins import verify_modeling_package, stage_modeling_packages

    binary = args.blender.resolve(strict=True)
    package = verify_modeling_package('looptools', args.looptools)
    out = args.output.resolve()
    assert not out.is_relative_to(binary.parent)
    out.mkdir(parents=True)
    env = isolated_environment(out)
    stage_modeling_packages(env, {'looptools': package})
    env.update(MENU_FIXTURES=str(fixtures), MENU_ONLY=args.only)
    script = Path(__file__).resolve()
    command = [str(binary), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-geometry', '40', '40', '1680', '980', '--python-exit-code', '1',
               '--python', str(script)]
    log = out / 'events.log'
    status = run_private(command, env, log, timeout=120)
    text = log.read_bytes()
    with binary.open('rb') as stream:
        status['binary'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    trace = out / 'states.jsonl'
    steps = [json.loads(s)['stage'] for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
    expected = (['split-enabled-source', 'split-disabled-source', 'split-compat-hidden', 'split-complete']
                if args.only == 'split' else [key + '-undo' for key in routes(args.only)])
    if args.only == 'history-zh':
        expected = ['history-zh-' + step for step in (
            'initial', 'copy', 'source', 'applied', 'flat', 'undo-plugin', 'undo-copy', 'redo-copy', 'redo-plugin')]
        expected.append('disabled')
    status.update(script=hashlib.sha256(script.read_bytes()).hexdigest(),
                  archive=hashlib.sha256(package).hexdigest(), steps=steps, only=args.only,
                  passed=(status['returncode'] == status['foreground'] == 0 and status['samples'] > 0
                          and all(name in steps for name in expected)
                          and b'PLUGIN_MENU_OK' in text and b'Traceback' not in text
                          and b'Not freed memory blocks' not in text and text.rstrip().endswith(b'Blender quit')))
    (out / 'result.json').write_text(json.dumps(status, indent=2), encoding='utf8')
    sys.stdout.buffer.write(text[-4000:])
    if not status['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import addon_utils
import blf
import bmesh
import bpy
import imbuf
import numpy as np
from axismeld.commands import PRESET_NAME
from bl_ui import space_axismeld_layout as layout

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.app.factory_startup and not bpy.app.online_access
C = bpy.context
assert not C.preferences.filepaths.use_scripts_auto_execute and not bpy.data.filepath
for location in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir, os.environ['BLENDER_USER_EXTENSIONS']):
    assert Path(location).resolve().is_relative_to(ROOT)
sys.path.insert(0, os.environ['MENU_FIXTURES'])
from axismeld_hotbox_image_fixture import menu_background_mask, observed_menu_rectangles

C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
C.preferences.edit.use_global_undo = True
ADDON = 'bl_ext.user_default.looptools'
MENU = bpy.types.VIEW3D_MT_edit_mesh_context_menu
OP = 'MESH_OT_looptools_flatten'
DRAWS = []
SOURCES = []


def record(stage, **data):
    print(stage, data, flush=True)
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        stream.write(json.dumps(dict(stage=stage, **data)) + '\n')


def settle(n=10):
    for _ in range(n):
        yield


def observe_menu(self, context):
    DRAWS.append((self.bl_rna.identifier, context.mode, context.area.type))
    SOURCES.append((context.window.as_pointer(), context.area.as_pointer(), context.region.type))


def callbacks():
    return [f.__name__ for f in getattr(MENU.draw, '_draw_funcs', ()) if f.__module__ == ADDON]


# Same screenshot and BLF correlation as axismeld_bilingual_events.
class Observer:
    def __init__(self, window):
        self.win = window
        self.position = [0, 0]
        self.templates = {}
        self.offsets = {}
        self.refresh()

    def refresh(self):
        self.area = max((a for a in self.win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width*a.height)
        self.region = next(r for r in self.area.regions if r.type == 'WINDOW')
        self.scale = bpy.context.preferences.system.ui_scale

    def override(self):
        return bpy.context.temp_override(window=self.win, area=self.area, region=self.region)

    def rect(self):
        r = self.region
        return (r.x, r.y, r.x+r.width, r.y+r.height)

    def origin(self):
        r = self.region
        return (r.x+r.width/2, r.y+r.height/2)

    def event(self, kind, value='PRESS', point=None, **kwargs):
        if point is not None:
            self.position[:] = map(round, point)
        self.win.event_simulate(type=kind, value=value, x=self.position[0], y=self.position[1], **kwargs)

    def shot(self, name):
        path = ROOT / (name + '.png')
        with self.override():
            bpy.ops.screen.screenshot(filepath=str(path))
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            w, h = image.size
            pixels = np.asarray(image.pixels[:], dtype=np.float32).reshape(h, w, 4).copy()
        finally:
            bpy.data.images.remove(image)
        print('SCREENSHOT', path, flush=True)
        return pixels

    def glyph(self, label, factor=1):
        blf.disable(0, blf.WORD_WRAP)
        blf.size(0, bpy.context.preferences.ui_styles[0].widget.points * self.scale * factor)
        key = (self.scale, factor, label)
        if key not in self.templates:
            blf.color(0, 1, 1, 1, 1)
            blf.position(0, 4, 10*self.scale, 0)
            canvas = imbuf.new((int(blf.dimensions(0, label)[0])+16, int(45*self.scale)))
            with blf.bind_imbuf(0, canvas):
                blf.draw_buffer(0, label)
            path = ROOT / ('menu-glyph-' + str(len(self.templates)) + '.png')
            imbuf.write(canvas, filepath=str(path))
            canvas.free()
            image = bpy.data.images.load(str(path), check_existing=False)
            try:
                w, h = image.size
                alpha = np.asarray(image.pixels[:], dtype=np.float32).reshape(h, w, 4)[:, :, 3] > .35
                yy, xx = np.nonzero(alpha)
                assert len(xx), ('BLF could not rasterize actual caption', label)
                self.templates[key] = alpha[yy.min():yy.max()+1, xx.min():xx.max()+1].copy()
                self.offsets[key] = int(yy.min())
            finally:
                bpy.data.images.remove(image)
        return self.templates[key]

    def match(self, ink, label, factor=1):
        reference = self.glyph(label, factor)
        gh, gw = reference.shape
        if ink.shape[0] < gh or ink.shape[1] < gw:
            return 0.0, (0, 0, gw, gh)
        shape = (ink.shape[0]+gh-1, ink.shape[1]+gw-1)
        hits = np.fft.irfft2(np.fft.rfft2(ink, s=shape)*np.fft.rfft2(reference[::-1, ::-1], s=shape), s=shape)
        hits = hits[gh-1:ink.shape[0], gw-1:ink.shape[1]]
        summed = np.pad(ink.astype(np.int32), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        counts = summed[gh:, gw:]-summed[:-gh, gw:]-summed[gh:, :-gw]+summed[:-gh, :-gw]
        scores = 2*hits/(counts+np.count_nonzero(reference))
        y, x = np.unravel_index(np.argmax(scores), scores.shape)
        return float(scores[y, x]), (int(x), int(y), int(x+gw), int(y+gh))

    def locate(self, pixels, label, rect=None, factor=1, required=True, green=False, excluded=()):
        x0, y0, x1, y1 = map(int, rect or (0, 0, pixels.shape[1], pixels.shape[0]))
        rgb = pixels[y0:y1, x0:x1, :3]
        best = (0, (0, 0, 0, 0))
        for level in (.18, .3, .5):
            ink = ((rgb[:, :, 1] > .35) & (rgb[:, :, 1] > 2*np.maximum(rgb[:, :, 0], rgb[:, :, 2]))
                   if green else np.min(rgb, axis=2) > level)
            for ex0, ey0, ex1, ey1 in excluded:
                ink[max(0, ey0-y0):min(y1-y0, ey1-y0), max(0, ex0-x0):min(x1-x0, ex1-x0)] = False
            candidate = self.match(ink, label, factor)
            if candidate[0] > best[0]:
                best = candidate
        if best[0] <= .75 and not required:
            return None
        assert best[0] > .75, ('Full rendered caption missing or clipped', label, factor, best[0], rect)
        a, b, c, d = best[1]
        box = [a+x0, b+y0, c+x0, d+y0]
        baseline = box[1]-self.offsets[(self.scale, factor, label)]
        return {'label': label, 'text': box, 'baseline_y': baseline, 'score': best[0],
                'blf_advance_width': float(blf.dimensions(0, label)[0]), 'font_factor': factor}

    def boxes(self, pixels, minimum_width=10, minimum_height=10):
        return observed_menu_rectangles(menu_background_mask(pixels), minimum_width*self.scale, minimum_height*self.scale)

    def target(self, name, label):
        pixels = self.shot(name)
        boxes = self.boxes(pixels, 65, 44)
        found = [self.locate(pixels, label, rect, required=False) for rect in boxes]
        hit = max(filter(None, found), key=lambda row: row['score'], default=None)
        record(name, caption=label, boxes=boxes, match=hit, draws=DRAWS[:])
        assert hit, (name, label, boxes)
        l, b, r, t = hit['text']
        return ((l+r)/2, (b+t)/2)


def seed_history(mesh):
    from axismeld import component_sets as sets

    bm = bmesh.from_edit_mesh(mesh)
    bpy.ops.mesh.select_all(action='DESELECT')
    for v in bm.verts:
        if tuple(v.co) in {(1, 1, 1.125), (-1, -1, -1)}:
            v.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh, destructive=False)
    sets.edit(C, 'CREATE', name='Corners')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(mesh)
    for v in bm.verts:
        if v.co.z > 0:
            v.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh, destructive=False)


def history_state(stage, *, copied, flat=False):
    from axismeld import component_evidence as evidence, component_sets as sets

    C.view_layer.update()
    obj = C.edit_object
    assert obj == C.active_object and tuple(C.tool_settings.mesh_select_mode) == (True, False, False)
    (token, name, _, _, entry), = sets._read(obj)
    members = sets.members(C, token)
    assert set(members) == {obj} and name == 'Corners'
    bm = bmesh.from_edit_mesh(obj.data)
    bm.verts.index_update()
    state = snapshot()
    layers = {}
    for seq, store, vector in ((bm.verts, bm.verts.layers.float_vector, True),
                               (bm.edges, bm.edges.layers.int, False), (bm.faces, bm.faces.layers.int, False)):
        for key in store.keys():
            if key.startswith('.axm_'):
                layer = store[key]
                layers[key] = [tuple(e[layer]) if vector else e[layer] for e in seq]
    # The original upper corners each have a direct edge down to the bottom.
    # The duplicated face is disconnected, even when coordinates coincide.
    bottom = {v for v in bm.verts if v.co.z < 0}
    upper = {e.other_vert(v) for v in bottom for e in v.link_edges} - bottom
    island = set(bm.verts) - bottom - upper
    selected = {v for v in bm.verts if v.select}
    coords = [tuple(round(x, 5) for x in v.co) for v in bm.verts]
    state.update(objects=sorted(o.name for o in bpy.data.objects), coords=coords, token=token,
                 directory=getattr(obj, sets.DIRECTORY), layers=layers, members=members[obj],
                 island=sorted(v.index for v in island), selected=sorted(v.index for v in selected),
                 edge_selection=sorted(tuple(sorted(v.index for v in e.verts)) for e in bm.edges if e.select),
                 face_selection=sorted(tuple(sorted(v.index for v in f.verts)) for f in bm.faces if f.select))
    record('history-zh-' + stage, state=state)
    assert state['size'] == ([12, 16, 7] if copied else [8, 12, 6])
    assert set(layers) == evidence.layers(token, entry) and layers
    assert selected == (island if copied else upper)
    assert not any(v.hide for v in bm.verts)
    assert len(state['edge_selection']) == 4 and state['face_selection'] == [tuple(state['selected'])]
    assert all((e.verts[0] in island) == (e.verts[1] in island) for e in bm.edges)
    corners = {(x, y) for x in (-1, 1) for y in (-1, 1)}
    expected = []
    for group, xy in ((bottom, (-1, -1)), (upper, (1, 1)), (island, (1, 1))):
        if group is island and not copied:
            assert not group
            continue
        by_xy = {coords[v.index][:2]: v.index for v in group}
        assert len(group) == 4 and by_xy.keys() == corners
        for (x, y), index in by_xy.items():
            z = -1 if group is bottom else 1 if group is island and flat else 1 + .125 * x * y
            assert coords[index][2] == z, (index, coords[index], z)
        expected.append(by_xy[xy])
    assert members[obj] == {'POINT': tuple(sorted(expected))}, (members[obj], expected)
    return state


def history_key(ui, key, *, redo=False):
    ui.refresh()
    ui.event('MOUSEMOVE', 'NOTHING', ui.origin())
    yield from settle(4)
    modifier, flags = ('LEFT_SHIFT', dict(shift=True)) if redo else ('LEFT_CTRL', dict(ctrl=True))
    record('history-zh-key', key=key, modifier=modifier, area=ui.area.type, region=ui.region.type,
           bounds=ui.rect(), position=tuple(ui.position))
    ui.event(modifier, **flags)
    ui.event(key, **flags)
    ui.event(key, 'RELEASE', **flags)
    ui.event(modifier, 'RELEASE')
    yield from settle(12)


def seed(*, history=False):
    cube = bpy.data.objects['Cube']
    assert C.mode == 'OBJECT' and C.active_object == cube
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.mesh.select_mode(type='VERT')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(cube.data)
    for v in bm.verts:
        if v.co.z > 0:
            v.co.z += .125 * v.co.x * v.co.y
            v.select_set(True)
    bm.select_flush_mode()
    bm.normal_update()
    bmesh.update_edit_mesh(cube.data, destructive=False)
    if history:
        seed_history(cube.data)
    assert bpy.ops.ed.undo_push(message='Before LoopTools menu') == {'FINISHED'}
    before = snapshot()
    assert before['size'] == [8, 12, 6]
    assert sorted(v[2] for v in before['points'] if v[3]) == [.875, .875, 1.125, 1.125]
    return before


def snapshot():
    assert C.mode == 'EDIT_MESH' and C.edit_object.name == 'Cube'
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    return dict(size=[len(s) for s in (bm.verts, bm.edges, bm.faces)],
                points=sorted((*[round(x, 5) for x in v.co], v.select, v.hide) for v in bm.verts),
                edges=sorted(tuple(sorted(v.index for v in e.verts)) for e in bm.edges),
                faces=sorted(tuple(sorted(v.index for v in f.verts)) for f in bm.faces))


def open_view_menu(ui, name, *, compatibility=False):
    english = name == 'mouse-en'
    header = next(r for r in ui.area.regions if r.type == ('HEADER' if compatibility else 'TOOL_HEADER'))
    assert header.height > 1
    bounds = (header.x, header.y, header.x + header.width, header.y + header.height)
    match = ui.locate(ui.shot(name + '-header'), 'View' if english else '视图', bounds)
    record(name + '-header', bounds=bounds, match=match)
    l, b, r, t = match['text']
    point = ((l+r)/2, (b+t)/2)
    for level in ('view', 'context'):
        ui.event('MOUSEMOVE', 'NOTHING', point)
        yield from settle(3)
        ui.event('LEFTMOUSE')
        yield from settle(2)
        ui.event('LEFTMOUSE', 'RELEASE')
        yield from settle(12)
        if level == 'view':
            if compatibility:
                return
            point = ui.target(name + '-more', 'More View Options' if english else '更多视图选项')
            ui.event('MOUSEMOVE', 'NOTHING', point)
            yield from settle(22)
            point = ui.target(name + '-view', 'Mesh Context Menu' if english else '网格上下文菜单')
            assert not DRAWS, DRAWS


def exercise(ui, name, before):
    win = ui.win
    native = name == 'blender'
    history = name == 'history-zh'
    # Maya leaves the legacy APP key unbound. Open the native menu through
    # the viewport header and test the actual plug-in target region.
    use_view_menu = not native
    language = 'en_US' if name == 'mouse-en' else 'zh_HANS'
    if C.preferences.view.language != language:
        C.preferences.view.language = language
        for area in win.screen.areas:
            area.tag_redraw()
        yield from settle(16)
    ui.refresh()
    with ui.override():
        assert layout.is_maya(C) == (not native)
        assert C.preferences.view.use_axismeld_blender_ui == native
        configs = C.window_manager.keyconfigs
        assert configs.active.name == ('Blender' if native else PRESET_NAME)
        assert bpy.app.translations.locale == language and C.preferences.view.use_translate_interface
        assert snapshot() == before
        bindings = [i.type for i in configs.user.keymaps['Mesh'].keymap_items
                    if i.active and i.idname == 'wm.call_menu' and i.properties.name == MENU.__name__]
        record(name + '-ready', workspace=win.workspace.name, keymap=configs.active.name,
               bindings=bindings, locale=bpy.app.translations.locale, before=before)
        if native:
            assert 'RIGHTMOUSE' in bindings, bindings
        else:
            assert 'APP' not in bindings, bindings
    ui.event('MOUSEMOVE', 'NOTHING', ui.origin())
    yield from settle()
    DRAWS.clear()
    if name == 'maya':
        ui.event('RIGHTMOUSE')
        yield from settle()
        modals = [o.bl_idname for o in win.modal_operators]
        ui.shot('maya-hotbox')
        record('maya-hotbox', modals=modals, draws=DRAWS[:])
        assert modals.count('VIEW3D_OT_axismeld_hotbox') == 1 and not DRAWS
        ui.event('ESC')
        yield from settle(3)
        ui.event('ESC', 'RELEASE')
        ui.event('RIGHTMOUSE', 'RELEASE')
        yield from settle()
        assert not list(win.modal_operators)
        with ui.override():
            assert snapshot() == before
    if history:
        with ui.override():
            initial = history_state('initial', copied=False)
        ui.refresh()
        ui.event('MOUSEMOVE', 'NOTHING', ui.origin())
        yield from settle(4)
        with ui.override():
            record('history-zh-command', command='mesh.duplicate_components', area=C.area.type,
                   region=C.region.type, bounds=ui.rect(), position=tuple(ui.position))
            assert bpy.ops.wm.axismeld_command('EXEC_DEFAULT', True, command='mesh.duplicate_components') == {'FINISHED'}
        yield from settle(12)
        with ui.override():
            duplicate = history_state('copy', copied=True)
            assert duplicate['token'] == initial['token'] and duplicate['objects'] == initial['objects']
            before = snapshot()
    DRAWS.clear()
    SOURCES.clear()
    if use_view_menu:
        yield from open_view_menu(ui, name)
    else:
        ui.event('RIGHTMOUSE')
        yield from settle(3)
        ui.event('RIGHTMOUSE', 'RELEASE')
        yield from settle(12)
    point = ui.target(name + '-context', 'LoopTools')
    assert (MENU.__name__, 'EDIT_MESH', 'VIEW_3D') in DRAWS
    ui.event('MOUSEMOVE', 'NOTHING', point)
    yield from settle(22)
    label = bpy.app.translations.pgettext_iface('Flatten', 'Operator')
    point = ui.target(name + '-submenu', label)
    assert ('VIEW3D_MT_edit_mesh_looptools', 'EDIT_MESH', 'VIEW_3D') in DRAWS
    if use_view_menu:
        source = (win.as_pointer(), ui.area.as_pointer())
        observed = [(w == source[0], a == source[1], region) for w, a, region in SOURCES]
        record(name + '-source', windowAreaRegion=observed)
        assert observed and all(item == (True, True, 'WINDOW') for item in observed), observed
    ui.event('MOUSEMOVE', 'NOTHING', point)
    yield from settle(3)
    ui.event('LEFTMOUSE')
    yield from settle(2)
    ui.event('LEFTMOUSE', 'RELEASE')
    yield from settle(12)
    with ui.override():
        after = snapshot()
        recent = [o.bl_idname for o in C.window_manager.operators][-5:]
        record(name + '-applied', recent=recent, after=after)
        assert recent and recent[-1] == OP, recent
        expected = dict(before, points=sorted((x, y, 1.0 if s else z, s, h)
                                              for x, y, z, s, h in before['points']))
        assert after == expected, (after, expected)
    if history:
        with ui.override():
            flat = history_state('flat', copied=True, flat=True)
            assert all(flat[k] == duplicate[k] for k in duplicate if k not in {'points', 'coords'})
        for step, target, redo in (('undo-plugin', duplicate, False), ('undo-copy', initial, False),
                                   ('redo-copy', duplicate, True), ('redo-plugin', flat, True)):
            yield from history_key(ui, 'Z', redo=redo)
            with ui.override():
                actual = history_state(step, copied=target is not initial, flat=target is flat)
                assert actual == target, (step, [k for k in target if actual[k] != target[k]])
        return
    ui.event('MOUSEMOVE', 'NOTHING', ui.origin())
    yield from settle(3)
    ui.event('LEFT_CTRL', ctrl=True)
    ui.event('Z', ctrl=True)
    ui.event('Z', 'RELEASE', ctrl=True)
    ui.event('LEFT_CTRL', 'RELEASE')
    yield from settle(12)
    with ui.override():
        restored = snapshot()
        assert restored == before, (restored, before)
        record(name + '-undo', restored=restored)


def compatibility_layout(ui):
    with ui.override():
        assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
    yield from settle(15)
    pref, area = next((w, a) for w in C.window_manager.windows for a in w.screen.areas
                      if a.type == 'PREFERENCES')
    with C.temp_override(window=pref, area=area):
        assert bpy.ops.wm.axismeld_interface_mode(native=True) == {'FINISHED'}
    yield from settle(16)
    with C.temp_override(window=pref, area=area):
        assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from settle(14)


def close_popup(ui, levels):
    for _ in range(levels):
        ui.event('ESC')
        ui.event('ESC', 'RELEASE')
        yield from settle(5)
    ui.event('MOUSEMOVE', 'NOTHING', ui.origin())
    yield from settle()
    assert not list(ui.win.modal_operators)


def check_popup(ui, tag, required, absent):
    pixels = ui.shot(tag)
    boxes = ui.boxes(pixels, 65, 44)
    matches = {word: [match for rect in boxes if (match := ui.locate(pixels, word, rect, required=False))]
               for word in (required, absent)}
    record(tag, boxes=boxes, matches=matches, draws=DRAWS[:])
    # A missing popup or unreadable screenshot must not pass the absence check.
    assert matches[required] and not matches[absent], matches


def split_suite(ui, before, child):
    win = ui.win
    with ui.override():
        mesh_uid = C.edit_object.data.session_uid
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.60) == {'FINISHED'}
    yield from settle(15)
    main, other = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'),
                         key=lambda a: -a.width * a.height)
    assert other.width < main.width
    for area in (main, other):
        area.spaces.active.show_region_tool_header = True
        area.spaces.active.show_region_ui = False
        area.tag_redraw()
    yield from settle(12)
    ui.refresh()
    assert ui.area == main
    ui.area = other
    ui.region = next(r for r in other.regions if r.type == 'WINDOW')

    def check_views():
        for area in (main, other):
            window = next(r for r in area.regions if r.type == 'WINDOW')
            with C.temp_override(window=win, area=area, region=window):
                assert layout.is_maya(C) and bpy.ops.mesh.axismeld_mesh_context_menu.poll()
                assert snapshot() == before and C.edit_object.data.session_uid == mesh_uid

    def bounds(area):
        return [area.x, area.y, area.width, area.height]

    check_views()
    record('split-ready', main=bounds(main), target=bounds(other), meshUid=mesh_uid,
           windowRegion=ui.rect())
    observed = []

    def observe_source(self, context):
        observed.append((self.bl_rna.identifier, context.window == win, context.area == other,
                         context.region == ui.region, context.region.type,
                         context.edit_object.data.session_uid == mesh_uid))

    MENU.append(observe_source)
    child.append(observe_source)
    for enabled in (True, False):
        tag = 'split-enabled' if enabled else 'split-disabled'
        if not enabled:
            child.remove(observe_source)
            child.remove(observe_menu)
            addon_utils.disable(ADDON, default_set=True)
            yield from settle()
            assert not callbacks() and not addon_utils.check(ADDON)[1]
            assert not hasattr(bpy.types, OP) and not hasattr(bpy.types, 'VIEW3D_MT_edit_mesh_looptools')
        check_views()
        DRAWS.clear()
        observed.clear()
        yield from open_view_menu(ui, tag)
        if enabled:
            point = ui.target(tag + '-context', 'LoopTools')
            ui.event('MOUSEMOVE', 'NOTHING', point)
            yield from settle(22)
            ui.target(tag + '-submenu', '展平')
            assert ('VIEW3D_MT_edit_mesh_looptools', 'EDIT_MESH', 'VIEW_3D') in DRAWS
        else:
            check_popup(ui, tag + '-context', '细分', 'LoopTools')
            assert all(menu == MENU.__name__ for menu, _, _ in DRAWS)
        record(tag + '-source', callbacks=callbacks(), windowAreaRegionMesh=observed, draws=DRAWS[:])
        assert (MENU.__name__, 'EDIT_MESH', 'VIEW_3D') in DRAWS
        assert [row[0] for row in observed] == [row[0] for row in DRAWS]
        assert all(row[1:] == (True, True, True, 'WINDOW', True) for row in observed), observed
        yield from close_popup(ui, 2 if enabled else 1)
        check_views()
    MENU.remove(observe_source)
    MENU.remove(observe_menu)
    yield from compatibility_layout(ui)
    ui.refresh()
    with ui.override():
        assert C.preferences.view.use_axismeld_blender_ui and not layout.is_maya(C)
        assert C.window_manager.keyconfigs.active.name == 'Blender'
        assert not bpy.ops.mesh.axismeld_mesh_context_menu.poll()
        assert snapshot() == before
    DRAWS.clear()
    yield from open_view_menu(ui, 'split-compat', compatibility=True)
    check_popup(ui, 'split-compat-hidden', '侧栏', '网格上下文菜单')
    yield from close_popup(ui, 1)
    with ui.override():
        assert snapshot() == before and C.edit_object.data.session_uid == mesh_uid
    record('split-complete', callbacks=callbacks(), geometryUnchanged=True)


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    yield from settle(18)
    win, = (w for w in C.window_manager.windows if not w.parent)
    C.preferences.view.language = 'zh_HANS'
    C.preferences.view.use_translate_interface = True
    theme = C.preferences.themes[0].user_interface
    for item in (theme.wcol_menu_back, theme.wcol_menu_item):
        item.inner = item.inner_sel = (.8, .04, .65, 1)
    assert not callbacks() and not hasattr(bpy.types, OP)
    module = addon_utils.enable(ADDON, default_set=True)
    assert module and Path(module.__file__).resolve().parent == (
        ROOT / 'user/extensions/user_default/looptools')
    child = bpy.types.VIEW3D_MT_edit_mesh_looptools
    assert callbacks() == ['menu_func'] and hasattr(bpy.types, OP)
    record('enabled', callbacks=callbacks(), panel=bpy.types.VIEW3D_PT_tools_looptools.bl_category,
           version=bpy.app.version_string)
    MENU.append(observe_menu)
    child.append(observe_menu)
    yield from settle(15)
    ui = Observer(win)
    with ui.override():
        before = seed(history=os.environ['MENU_ONLY'] == 'history-zh')
    yield from settle()
    cases = routes(os.environ['MENU_ONLY'])
    if cases == ('split',):
        yield from split_suite(ui, before, child)
        return
    for name in cases:
        if name != 'blender':
            yield from exercise(ui, name, before)
    if 'blender' in cases:
        yield from compatibility_layout(ui)
        yield from exercise(ui, 'blender', before)
    MENU.remove(observe_menu)
    child.remove(observe_menu)
    addon_utils.disable(ADDON, default_set=True)
    assert not callbacks() and not hasattr(bpy.types, OP) and not addon_utils.check(ADDON)[1]
    record('disabled', callbacks=callbacks())


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('PLUGIN_MENU_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.6)
