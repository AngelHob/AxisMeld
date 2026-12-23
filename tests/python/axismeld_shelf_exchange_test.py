# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Single-page shelf exchange, using only temporary local data."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_shelf_separator_test import load_shelf, shelf_config as config


class ShelfExchange(unittest.TestCase):
    def test_page(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            page = root / '工具.axmshelf'
            items = ['move', '|', '|', 'move']
            allowed = {'move', '|'}
            config.export_page(page, '工具', items, allowed)
            original = page.read_bytes()
            name, loaded, digest = config.read_page(page, allowed)
            self.assertEqual((name, loaded), ('工具', items))
            with self.assertRaises(FileExistsError):
                config.export_page(page, '其他', [], allowed)
            self.assertEqual(page.read_bytes(), original)
            with self.assertRaises(ValueError):
                config.export_page(root / 'wrong.json', name, items, allowed)
            page.write_bytes(original + b' ')
            with self.assertRaises(config.ShelfChangedError):
                config.read_page(page, allowed, expected=digest)
            for raw in [original.replace(b'1', b'true', 1), original.replace(b'1', b'2', 1),
                        original.replace(b'move', b'unknown'), b'{"name":"A","name":"B","schema_version":1,"items":[]}',
                        b' ' * (config.MAX_BYTES + 1)]:
                page.write_bytes(raw)
                with self.assertRaises(ValueError):
                    config.read_page(page, allowed)

    def test_new_tab_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            shelf = load_shelf(root / 'shelves.json')
            legacy = {**shelf._DEFAULTS, '建模': [], '建模（自定义）': [], 'É': []}
            config.save(shelf.path(), legacy, shelf._DEFAULTS, shelf._ALLOWED)
            shelf._reload()
            wm = SimpleNamespace(windows=[], axismeld_shelf='Poly Modeling')
            ctx = SimpleNamespace(chinese=True, maya=True, area=None, window_manager=wm)
            self.assertEqual(len({shelf._title(ctx, key) for key in legacy}), len(legacy))
            self.assertEqual(config.suggested_name('建模', legacy, shelf._NAMES), '建模 2')
            self.assertEqual(config.suggested_name('e\u0301', legacy, shelf._NAMES), 'e\u0301 2')
            long_name = '长' * config.MAX_NAME
            self.assertEqual(config.suggested_name(long_name, {long_name: []}, {}), long_name[:-2] + ' 2')
            page = root / 'empty.axmshelf'
            config.export_page(page, 'Empty', [], shelf._ALLOWED)
            digest = config.read_page(page, shelf._ALLOWED)[2]
            op = SimpleNamespace(action='import_page', source_path=str(page), expected=digest,
                                 report=lambda *args: None, tab=wm.axismeld_shelf, revision=shelf._revision_token())
            execute = shelf.WM_OT_axismeld_shelf_edit.execute
            before = shelf.path().read_bytes()
            for op.name in ('建模', 'e\u0301', 'POLY MODELING'):
                self.assertEqual(execute(op, ctx), {'CANCELLED'})
            self.assertEqual(shelf.path().read_bytes(), before)
            op.name = '新页'
            self.assertEqual(execute(op, ctx), {'FINISHED'})
            self.assertEqual(wm.axismeld_shelf, '新页')
            self.assertEqual(config.load(shelf.path(), shelf._DEFAULTS, shelf._ALLOWED), {**legacy, '新页': []})
            self.assertEqual(shelf.path().with_suffix('.json.bak').read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
