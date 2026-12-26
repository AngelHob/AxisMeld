# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise production UV modal, hit tests and draw arguments without a Blender process."""
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld.workflows import uv
from axismeld import uv_editor


def load_operator(context, paint, dispatch):
    ignore = lambda *a, **kw: None
    editor = NS(draw_handler_add=ignore, draw_handler_remove=ignore)
    bpy = NS(context=context, app=NS(handlers=NS(load_pre=[])),
             ops=NS(wm=NS(tool_set_by_id=lambda *a, **kw: {'FINISHED'})))
    modules = {
        '_bpy': NS(axismeld_uv_marking_draw=lambda *args: paint.append(args)),
        'bpy': bpy, 'bpy.types': NS(Operator=object, SpaceImageEditor=editor),
        'bpy.props': NS(StringProperty=ignore),
        'blf': NS(size=ignore, dimensions=lambda _, label: (len(label) * 7 * context.preferences.system.ui_scale, 10)),
        'axismeld.uv_editor.geometry': NS(edit_source=ignore),
        'axismeld.uv_editor.navigation': NS(visible_bounds=lambda *a: (0, 0, 1200, 760)),
    }
    helpers = dict(buttons=NS(active_mask=lambda _: context.mask, INVOKE=set()),
                   shortcuts=NS(enabled=lambda _: True, reserved=ignore,
                                run=lambda _, key: dispatch.append(key) or {'FINISHED'}))
    spec = importlib.util.spec_from_file_location('axismeld.uv_editor.marking',
                                                  Path(uv_editor.__file__).with_name('marking.py'))
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules), patch.multiple(uv_editor, create=True, **helpers):
        spec.loader.exec_module(module)
    return module


class UVModal(unittest.TestCase):
    def setUp(self):
        ignore = lambda *a, **kw: None
        wm = NS(event_timer_add=ignore, event_timer_remove=ignore, modal_handler_add=ignore)
        item = NS(as_pointer=lambda: 1, tag_redraw=ignore)
        prefs = NS(system=NS(ui_scale=1), ui_styles=[NS(widget=NS(points=11))],
                   view=NS(use_translate_interface=False, language='en_US'))
        self.ctx = NS(window=item, area=item, region=item, preferences=prefs,
                      window_manager=wm, tool_settings=None, mask='uv')
        self.draws, self.sent = [], []
        self.mod = load_operator(self.ctx, self.draws, self.sent)
        self.now = 10
        self.mod.monotonic = lambda: self.now

    def event(self, key, value='PRESS', at=None):
        x, y = at or self.pos
        self.pos = x, y
        scale = self.ctx.preferences.system.ui_scale
        return NS(type=key, value=value, mouse_region_x=x * scale, mouse_region_y=y * scale,
                  ctrl=False, shift=False, alt=False, oskey=False)

    def send(self, *args):
        return self.op.modal(self.ctx, self.event(*args))

    def begin(self, name, pos=(600, 380)):
        self.op = op = self.mod.UV_OT_axismeld_uv_marking()
        op.root = 'context' if name in uv.MASKS else name
        if op.root == 'context':
            self.ctx.mask = name
        trigger, _, held, _ = next(row for row in uv.MARKING_KEYS if row[3] == op.root)
        self.hold = held if held != 'NONE' else trigger
        self.assertEqual(op.invoke(self.ctx, self.event(self.hold, at=pos)), {'RUNNING_MODAL'})
        if held != 'NONE' or trigger == 'SPACE':
            self.assertEqual(self.send('LEFTMOUSE'), {'RUNNING_MODAL'})
        op._draw()
        self.assertTrue(self.mod._active)

    def hover(self, box):
        if self.op.parked and abs(self.op.parked[0] - box.x) <= 3 and abs(self.op.parked[1] - box.y) <= 3:
            self.send('MOUSEMOVE', 'NOTHING', (box.x + 8, box.y))
        self.send('MOUSEMOVE', 'NOTHING', (box.x, box.y))
        self.op._draw()
        self.assertEqual(self.op.hot, box)
        buttons, rows, centers, cursor, *_ = self.draws[-1]
        self.assertEqual(len(centers), len(self.op.stack))
        self.assertEqual(cursor, self.pos)
        self.assertEqual(sum(b[5] for b in (*buttons, *rows)), 1)

    def enter(self, box):
        self.hover(box)
        self.now += .079
        self.send('TIMER', 'NOTHING')
        self.assertEqual(len(self.op.stack), 1)
        self.now += .002
        self.send('TIMER', 'NOTHING')
        self.assertEqual(len(self.op.stack), 2)
        self.op._draw()
        self.assertEqual(self.op.stack[-1][0], box.key[1:])
        self.assertFalse(self.op.hot)

    def test_keyboard_first(self):
        for name in ('pick', 'move', 'rotate_tool', 'scale_tool', 'space'):
            with self.subTest(name=name):
                self.begin(name)
                self.assertEqual(self.send(self.hold, 'RELEASE'), {'RUNNING_MODAL'})
                self.assertTrue(self.mod._active)
                box = next(b for b in self.op.stack[-1][1].buttons if b.key and not b.key.startswith(':'))
                self.hover(box)
                self.assertEqual(self.send('LEFTMOUSE', 'RELEASE'), {'FINISHED'})
                self.assertEqual(self.sent.pop(), box.key)
                self.assertFalse(self.mod._active)

    def test_all_branches(self):
        count = 0
        for scale in (1, 1.25, 1.5, 2):
            self.ctx.preferences.system.ui_scale = scale
            for name in ('convert', *uv.MASKS, 'pick', 'move'):
                keys = [*uv.RINGS[name].values(), *(uv.CONTEXT_TAIL if name in uv.MASKS else ())]
                for key in keys:
                    if not key.startswith(':'):
                        continue
                    for point in ((3, 3), (1197, 757), (600, 380), (3, 757), (1197, 3)):
                        self.begin(name, point)
                        parent = self.op.stack[-1][1]
                        branch = next(b for b in (*parent.buttons, *parent.rows) if b.key == key)
                        self.enter(branch)
                        ring = self.op.stack[-1][1]
                        for box in (*ring.buttons, *ring.rows):
                            if box.key:
                                self.hover(box)
                        self.send('MOUSEMOVE', 'NOTHING', (ring.center.x, ring.center.y))
                        self.op._draw()
                        self.assertEqual(len(self.draws[-1][2]), 1)
                        self.assertIs(self.op.stack[-1][1], parent)
                        self.send('MOUSEMOVE', 'NOTHING', (parent.center.x, parent.center.y))
                        self.enter(branch)
                        if name in ('pick', 'move'):
                            self.assertEqual(self.send(self.hold, 'RELEASE'), {'RUNNING_MODAL'})
                        target = next(b for b in self.op.stack[-1][1].buttons if b.key)
                        self.hover(target)
                        self.assertEqual(self.send(self.op.trigger, 'RELEASE'), {'FINISHED'})
                        self.assertEqual(self.sent, [target.key])
                        self.sent.clear()
                        self.assertFalse(self.mod._active)
                        count += 1
        print('UV branch paths x positions x scales', count)
        self.assertGreaterEqual(count, 600)


if __name__ == '__main__':
    unittest.main()
