# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Lifetimes of native search operators, independent of Blender screen drawing."""
from pathlib import Path
import gc
import sys
from types import SimpleNamespace as NS
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import popup_choices as popup


def context(window=1):
    return NS(window=NS(as_pointer=lambda: window), window_manager=NS(invoke_search_popup=lambda op: None),
              workspace=NS(session_uid=4), screen=NS(session_uid=5), scene=NS(session_uid=6),
              view_layer=NS(as_pointer=lambda: 7))


def open_search(ctx, value='one'):
    op = NS(bl_idname='axismeld.test')
    status = popup.search(op, ctx, (value,), choice=[(value, 'Option', '')])
    assert status == {'INTERFACE'}
    # Only RNA properties are copied when a separate execute operator is built.
    return NS(bl_idname=op.bl_idname, choice_request=op.choice_request, choice=value,
              properties=NS(is_property_set=lambda key: key == 'choice'))


class SearchRequestTest(unittest.TestCase):
    def tearDown(self):
        popup.clear_searches()

    def test_confirmation_recreates_operator_and_consumes_once(self):
        ctx = context()
        fresh = open_search(ctx)
        gc.collect()
        self.assertEqual(popup.items('choice')(fresh, ctx)[0][0], 'one')
        self.assertEqual(popup.take_search(fresh, ctx), (('one',), 'one'))
        self.assertIsNone(popup.take_search(fresh, ctx))
        gc.collect()
        self.assertFalse(popup.items('choice')(fresh, ctx))

    def test_stale_request_does_not_consume_replacement_or_other_window(self):
        a, b = context(), context(2)
        cancelled, current, other = open_search(a), open_search(a, 'two'), open_search(b)
        self.assertIsNone(popup.take_search(cancelled, a))
        self.assertIsNone(popup.take_search(current, b))
        current.bl_idname = 'axismeld.other'
        self.assertIsNone(popup.take_search(current, a))
        current.bl_idname = 'axismeld.test'
        self.assertEqual(popup.take_search(current, a), (('two',), 'two'))
        self.assertEqual(popup.take_search(other, b), (('one',), 'one'))

    def test_stale_source_or_unselected_value_refuses(self):
        ctx = context()
        changed = open_search(ctx)
        ctx.scene.session_uid += 1
        self.assertIsNone(popup.take_search(changed, ctx))
        unset = open_search(ctx)
        unset.properties.is_property_set = lambda key: False
        self.assertIsNone(popup.take_search(unset, ctx))
        wrong = open_search(ctx)
        wrong.choice = 'absent'
        self.assertIsNone(popup.take_search(wrong, ctx))

    def test_bounded_on_cancelled_and_closed_windows(self):
        pending = [(ctx, open_search(ctx)) for ctx in map(context, range(12))]
        self.assertEqual(len(popup._searches), 8)
        self.assertIsNone(popup.take_search(pending[0][1], pending[0][0]))
        popup.clear_searches()
        self.assertFalse(popup._searches)
        self.assertIsNone(popup.take_search(pending[-1][1], pending[-1][0]))

    def test_failed_popup_releases_request_without_invalidating_normal_dialog(self):
        ctx = context()
        dialog = NS()
        popup.bind(dialog, choice=[('x', 'X', '')])
        ctx.window_manager.invoke_search_popup = lambda op: self.fail('invoke failed')
        with self.assertRaisesRegex(AssertionError, 'invoke failed'):
            open_search(ctx)
        self.assertFalse(popup._searches)
        self.assertEqual(popup.items('choice')(dialog, ctx)[0][0], 'x')


if __name__ == '__main__':
    unittest.main()
