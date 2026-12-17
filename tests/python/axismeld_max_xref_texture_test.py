# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Max bitmap transfer boundaries. Run without 3ds Max or image decoders."""

import importlib.util
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch


class TextureLinks(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.master = self.root / 'master'
        self.relative = Path('maps') / 'shared.png'
        for folder in ('master', 'object', 'scene'):
            (self.root / folder / 'maps').mkdir(parents=True)
        self.rt = NS(classOf=lambda obj: obj.kind, XRefObject='object', maxFilePath=str(self.master),
                     isKindOf=lambda node, kind: node.role == kind)
        pymxs = NS(runtime=self.rt, animate=None, attime=None, byref=None, redraw=None)
        file = Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/exchange/max_direct.py'
        spec = importlib.util.spec_from_file_location('_xref_worker', file)
        self.worker = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, pymxs=pymxs, max_named_sets=NS()):
            spec.loader.exec_module(self.worker)

    def transfer(self, role, path):
        tex = NS(filename=str(path))
        slot = NS(name='Paint', kind='XRef_Material' if role == 'object' else 'Standardmaterial',
                  diffuseMap=tex, diffuse=NS(r=255, g=0, b=0))
        node = NS(material=slot, role=role)
        table, warnings = {}, set()
        names, ids = self.worker._materials(node, table, warnings, preview=role == 'scene')
        self.assertEqual((names, ids), (['Paint'], {1: 0}))
        self.assertEqual(table['Paint']['color'], [1, 0, 0, 1])
        self.assertIs(node.material, slot)
        self.assertIs(slot.diffuseMap, tex)
        self.assertEqual(tex.filename, str(path))
        return table['Paint']['image'], ' '.join(warnings)

    def test_no_master_hit_does_not_guess_either_library(self):
        for role in ('object', 'scene'):
            (self.root / role / self.relative).write_text(role, encoding='ascii')
        for role in ('object', 'scene'):
            image, notes = self.transfer(role, self.relative)
            self.assertEqual(image, '')
            self.assertIn('Relative XRef bitmap omitted', notes)
            self.assertIn('已省略', notes)
        image, notes = self.transfer('local', self.relative)
        self.assertEqual(image, str(self.master / self.relative))
        self.assertIn('Check relative texture links', notes)

    def test_master_hit_only_for_local_and_object(self):
        for folder in ('master', 'object', 'scene'):
            (self.root / folder / self.relative).write_text(folder, encoding='ascii')
        for role in ('local', 'object'):
            image, notes = self.transfer(role, self.relative)
            self.assertEqual(image, str(self.master / self.relative))
            self.assertNotIn('omitted', notes)
        self.assertEqual(self.transfer('scene', self.relative)[0], '')

    def test_authored_absolute_links_remain_relinkable(self):
        with patch.object(Path, 'is_file', side_effect=AssertionError('Probed authored path')):
            for role in ('local', 'object', 'scene'):
                path = self.root / role / 'offline.png'
                self.assertEqual(self.transfer(role, path)[0], str(path))

    def test_unverified_object_paths(self):
        self.assertEqual(self.transfer('object', 'maps')[0], '')
        with patch.object(Path, 'is_file', side_effect=PermissionError):
            self.assertEqual(self.transfer('object', self.relative)[0], '')
        self.rt.maxFilePath = ''
        with patch.object(Path, 'is_file', side_effect=AssertionError('Used current directory')):
            self.assertEqual(self.transfer('object', self.relative)[0], '')


if __name__ == '__main__':
    unittest.main()
