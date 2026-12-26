# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Preview-local query reuse, including misses and failed callbacks."""
from contextlib import ExitStack
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import cad_sketch_preview


class Shape:
    def __init__(self):
        self.calls = []
        self.result = None
        self.active = True

    def _shape(self, context, event, final=False):
        self.calls.append((context, event, final))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

    def _preview(self, context, event):
        return (self._shape(context, event), self._shape(context, event),
                self._shape(context, event, final=True), self._shape(context, event, False),
                self._shape(context, object()), self._shape(object(), event))


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.query = Shape()
        self.original = Shape._preview
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        cad_sketch_preview.once_per_preview(Shape, '_shape', lambda obj: obj.active, self.stack)

    def test_hit_miss_and_new_event(self):
        ctx, event = object(), object()
        tool = self.query
        for answer in (None, object()):
            tool.result = answer
            tool.calls.clear()
            self.assertEqual(tool._preview(ctx, event), (answer,)*6)
            self.assertEqual(len(tool.calls), 5)
            self.assertEqual(tool.calls[:3], [(ctx, event, False), (ctx, event, True), (ctx, event, False)])
            self.assertNotIn('_shape', vars(tool))
            tool._shape(ctx, event)
            self.assertEqual(len(tool.calls), 6)

    def test_exception_does_not_keep_query_or_hide_error(self):
        self.query.result = ValueError('bad radius')
        with self.assertRaisesRegex(ValueError, 'bad radius'):
            self.query._preview(None, object())
        self.assertNotIn('_shape', vars(self.query))
        self.stack.close()
        self.assertIs(Shape._preview, self.original)

    def test_inactive_tool_and_local_override(self):
        tool = self.query
        tool.active = False
        tool._preview(None, object())
        self.assertEqual(len(tool.calls), 6)
        tool.active = True
        own = tool._shape
        tool._shape = own
        tool._preview(None, object())
        self.assertIs(tool._shape, own)
        self.assertEqual(len(tool.calls), 12)


if __name__ == '__main__':
    unittest.main()
