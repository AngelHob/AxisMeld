# SPDX-FileCopyrightText: Howard Trickey, author of HWTPYVEC
# SPDX-FileCopyrightText: 2026 AxisMeld Contributors
# SPDX-License-Identifier: GPL-2.0-or-later
# ##### BEGIN GPL LICENSE BLOCK #####
#
#  This program is free software; you can redistribute it and/or
#  modify it under the terms of the GNU General Public License
#  as published by the Free Software Foundation; either version 2
#  of the License, or (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software Foundation,
#  Inc., 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301, USA.
#
# ##### END GPL LICENSE BLOCK #####
"""Illustrator 8 path data only. Never evaluate PostScript or execute document resources.

Adapted from HWTPYVEC vec/geom.py and vec/vecfile.py by Howard Trickey.
https://github.com/scottvdp/HWTPYVEC/tree/23c8d293f38f9516305370f5617537a70bdbb81f/vec
AxisMeld, 2026-12-20: retain path, affine and compound-path handling. Replace the file
reader with a bounded Illustrator drawing reader. Omit PDF, SVG, paint and triangulation.
"""

import math
import re


class Art:

    def __init__(self):
        self.paths = []


class Path:

    def __init__(self):
        self.subpaths = []
        self.filled = False
        self.fillevenodd = False
        self.stroked = False

    def AddSubpath(self, subpath):
        self.subpaths.append(subpath)

    def Empty(self):
        return not self.subpaths


class Subpath:

    def __init__(self):
        self.segments = []

    def Empty(self):
        return not self.segments

    def AddSegment(self, seg):
        self.segments.append(seg)

    @staticmethod
    def SegStart(s):
        return s[1]


class TransformMatrix:

    def __init__(self, a=1.0, b=0.0, c=0.0, d=1.0, e=0.0, f=0.0):
        self.a = a
        self.b = b
        self.c = c
        self.d = d
        self.e = e
        self.f = f

    def Copy(self):
        return TransformMatrix(self.a, self.b, self.c, self.d, self.e, self.f)

    def ComposeTransform(self, a, b, c, d, e, f):
        newa = a * self.a + b * self.c
        newb = a * self.b + b * self.d
        newc = c * self.a + d * self.c
        newd = c * self.b + d * self.d
        newe = e * self.a + f * self.c + self.e
        newf = e * self.b + f * self.d + self.f
        self.a = newa
        self.b = newb
        self.c = newc
        self.d = newd
        self.e = newe
        self.f = newf

    def Apply(self, pt):
        (x, y) = pt
        return (self.a * x + self.c * y + self.e, \
            self.b * x + self.d * y + self.f)


class GState:

    def __init__(self):
        self.ctm = TransformMatrix()

    def Copy(self):
        gs = GState()
        gs.ctm = self.ctm.Copy()
        return gs


class _PathState:

    def __init__(self):
        self.art = Art()
        self.ResetPath()
        self.incompound = False
        self.gstate = GState()
        self.statestack = []

    def CloseSubpath(self):
        if not self.cursubpath.Empty():
            startp = Subpath.SegStart(self.cursubpath.segments[0])
            if startp != self.curpoint:
                self.cursubpath.AddSegment(("L", self.curpoint, startp))
                self.curpoint = startp
            self.curpath.AddSubpath(self.cursubpath)
            self.cursubpath = Subpath()

    def ResetPath(self):
        self.curpath = Path()
        self.cursubpath = Subpath()
        self.curpoint = None
        self.incompound = False

    def StartCompound(self):
        self.incompound = True

    def EndCompound(self):
        if not self.curpath.Empty():
            self.art.paths.append(self.curpath)
        self.ResetPath()

    def DrawPath(self, dofill, dostroke, fillevenodd=False):
        if not self.cursubpath.Empty():
            self.curpath.AddSubpath(self.cursubpath)
            self.cursubpath = Subpath()
        p = self.curpath
        if not p.Empty():
            p.filled = dofill
            p.fillevenodd = fillevenodd
            p.stroked = dostroke
            if not self.incompound:
                self.art.paths.append(p)
                self.ResetPath()
        elif not self.incompound:
            self.ResetPath()

    def MoveTo(self, x, y, relative=False):
        (xp, yp) = self.gstate.ctm.Apply((x, y))
        if relative and self.curpoint:
            xp += self.curpoint[0]
            yp += self.curpoint[1]
        p = (xp, yp)
        if not self.cursubpath.Empty():
            self.curpath.AddSubpath(self.cursubpath)
        self.cursubpath = Subpath()
        self.curpoint = p

    def LineTo(self, x, y, relative=False):
        if self.curpoint is None:
            raise ValueError('Missing start point')
        (xp, yp) = self.gstate.ctm.Apply((x, y))
        if relative and self.curpoint:
            xp += self.curpoint[0]
            yp += self.curpoint[1]
        p = (xp, yp)
        if p != self.curpoint:
            self.cursubpath.AddSegment(("L", self.curpoint, p))
            self.curpoint = p

    def Bezier3To(self, x, y, cp1x, cp1y, cp2x, cp2y,
                  use_start_as_cp=False, relative=False):

        if self.curpoint is None:
            raise ValueError('Missing start point')
        (rx, ry) = (0, 0)
        if relative and self.curpoint:
            (rx, ry) = self.curpoint
        if use_start_as_cp:
            cp1 = self.curpoint
        else:
            cp1 = self.gstate.ctm.Apply((cp1x + rx, cp1y + ry))
        cp2 = self.gstate.ctm.Apply((cp2x + rx, cp2y + ry))
        p = self.gstate.ctm.Apply((x + rx, y + ry))
        self.cursubpath.AddSegment(("B", self.curpoint, p, cp1, cp2))
        self.curpoint = p

    def PushGState(self):
        newgstate = self.gstate.Copy()
        self.statestack.append(self.gstate)
        self.gstate = newgstate

    def PopGState(self):
        if self.statestack:
            self.gstate = self.statestack.pop()


MAX_BYTES = 16 * 1024 * 1024
MAX_PATHS = 1024
MAX_SEGMENTS = 100000
_NUMBER = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z')
_OPERANDS = {
    'm': 2, 'l': 2, 'L': 2, 'v': 4, 'V': 4, 'y': 4, 'Y': 4, 'c': 6, 'C': 6,
    'translate': 2, 'scale': 2, 'cm': 6, 'concat': 6,
}
_UNSUPPORTED = frozenset((
    'W', 'W*', 'clip', 'eoclip', 'To', 'Tx', 'Tj', 'TX', 'T*', 'image', 'imagemask',
    'colorimage', 'XI', 'XG', 'XH', 'rotate', 'rlineto', 'rmoveto', 'rcurveto',
))
_DRAW = frozenset(('f', 'F', 'b', 'B', 's', 'S', 'n', 'N', 'f*', 'B*', 'b*'))


class IllustratorFormatError(ValueError):
    """The drawing requires a different file format or object type."""


def _drawing(data):
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError('File size')
    if not data.startswith(b'%!PS-Adobe-') or b'Illustrator' not in data[:32768]:
        raise IllustratorFormatError
    lines = data.decode('latin-1').replace('\r\n', '\n').replace('\r', '\n')
    start = lines.find('\n%%EndSetup')
    if start == -1 or '\0' in lines:
        raise IllustratorFormatError
    # Illustrator exports independent drawing commands after its resource setup.
    # Read linearly. Parenthesized strings are labels, never drawing data.
    depth = 0
    escaped = False
    for line in lines[start + 11:].split('\n'):
        if not depth:
            if line.startswith(('%%Trailer', '%%PageTrailer', '%%EOF')):
                break
            if line.startswith(('%%BeginDocument', '%%BeginBinary', '%%BeginData', '%AI5_BeginRaster')):
                raise IllustratorFormatError
        clean = []
        for char in line:
            if depth:
                if escaped:
                    escaped = False
                elif char == '\\':
                    escaped = True
                elif char == '(':
                    depth += 1
                elif char == ')':
                    depth -= 1
                continue
            if char == '%':
                break
            if char == '(':
                depth = 1
                clean.append(' ')
            elif char in '{}<>':
                raise IllustratorFormatError
            else:
                clean.append(char)
        escaped = False
        yield from ''.join(clean).replace('[', ' ').replace(']', ' ').split()
    if depth:
        raise ValueError('Incomplete string')


def _operator(state, name, args):
    if name == 'm':
        state.MoveTo(*args)
    elif name in {'l', 'L'}:
        state.LineTo(*args)
    elif name in {'c', 'C'}:
        state.Bezier3To(args[4], args[5], *args[:4])
    elif name in {'v', 'V'}:
        state.Bezier3To(args[2], args[3], 0.0, 0.0, args[0], args[1], use_start_as_cp=True)
    elif name in {'y', 'Y'}:
        state.Bezier3To(args[2], args[3], *args)
    elif name in {'h', 'H'}:
        state.CloseSubpath()
    elif name in _DRAW:
        if name[0] in 'fbsn':
            state.CloseSubpath()
        # Preserve non-painted paths as editable controls, as well as painted outlines.
        state.DrawPath(name[0] in 'fFbB', name[0] in 'sSbB', name.endswith('*'))
    elif name == '*u':
        if state.incompound:
            raise IllustratorFormatError
        state.StartCompound()
    elif name == '*U':
        if not state.incompound:
            raise ValueError('Compound path')
        state.DrawPath(False, False)
        state.EndCompound()
    elif name in {'q', 'gsave'}:
        if len(state.statestack) >= 128:
            raise ValueError('Group depth')
        state.PushGState()
    elif name in {'Q', 'grestore'}:
        state.PopGState()
    elif name in {'cm', 'concat'}:
        state.gstate.ctm.ComposeTransform(*args)
    elif name == 'translate':
        state.gstate.ctm.ComposeTransform(1, 0, 0, 1, *args)
    elif name == 'scale':
        state.gstate.ctm.ComposeTransform(args[0], 0, 0, args[1], 0, 0)


def parse(data):
    state = _PathState()
    args = []
    commands = 0
    for word in _drawing(data):
        if word in _UNSUPPORTED:
            raise IllustratorFormatError
        if len(word) <= 64 and _NUMBER.fullmatch(word):
            if len(args) < 7:
                args.append(float(word))
            continue
        if word in _OPERANDS:
            if len(args) != _OPERANDS[word] or not all(abs(value) <= 1.0e8 for value in args):
                raise ValueError('Invalid path coordinates')
            commands += 1
            if commands > MAX_SEGMENTS:
                raise ValueError('Too many drawing commands')
        _operator(state, word, args)
        args.clear()
        if len(state.art.paths) > MAX_PATHS:
            raise ValueError('Too many paths')
    if (state.incompound or not state.cursubpath.Empty() or not state.curpath.Empty() or
            not state.art.paths):
        raise ValueError('Missing or incomplete paths')
    for path in state.art.paths:
        for sub in path.subpaths:
            for segment in sub.segments:
                if any(not math.isfinite(value) or abs(value) > 1.0e8
                       for point in segment[1:] for value in point):
                    raise ValueError('Invalid transformed position')
    return state.art.paths
