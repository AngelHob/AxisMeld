# SPDX-FileCopyrightText: 2026 AxisMeld Contributors
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Prepare a local NURBS Proto extension for AxisMeld. No downloads or installation."""

import argparse
import ast
import hashlib
import io
import os
from pathlib import Path
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


# Only accept the official Windows release. In particular, never extract,
# import, or execute Python or a compiled library supplied by the caller.
SOURCE = 'https://github.com/cekuhnen/blender-nurbs/releases/tag/v0.20.1'
SOURCE_SIZE = 7_105_852
SOURCE_SHA256 = '90a61fe343e035cd755cf0272ec34c59d1539627d51b395d5029ff9f0295f834'
KEYMAP_FILES = frozenset(('movetool.py', 'toolpie.py', 'toolpopup.py', 'cvs.py', 'removeedges.py'))

_PANEL_CONTROLS = """        if self.group == "CURVES" and context.mode == 'EDIT_CURVE':
            from . import curvesel
            self.layout.row(align=True).prop(context.window_manager.nproto_view,
                                             "curve_sel_mode", expand=True)
            curvesel.ensure_running()
        elif self.group == "SURFACES" and context.mode == 'OBJECT':
            from . import subsel
            self.layout.row(align=True).prop(context.window_manager.nproto_view,
                                             "sel_mode", expand=True)
            subsel.ensure_running()
"""

_STEP_DOMAIN = """    # The kernel can pad the support surface on Thicken. Only allow a
    # superset when the actual trims stay on the original offset (checked below).
    uv = np.array([surf.u_domain(), surf.v_domain()])
    base = np.array([Eb.u_domain, Eb.v_domain])
    if not np.isfinite(uv).all() or not np.isfinite(base).all():
        return None
    padded = np.max(np.abs(uv - base)) > 1e-12
    if padded and (face is None or h["op"] != "thicken" or
                   np.any(uv[:, 0] > base[:, 0] + 1e-12) or
                   np.any(uv[:, 1] < base[:, 1] - 1e-12)):
        return None
"""

_STEP_BOUNDARY = """    if not np.isfinite(dist):
        return None
    if padded:
        from .square import _foot
        checked = False
        for loop in face.boundary_loops():
            for edge, _ in loop:
                guess = None
                # Match the exporter's analytic edge sampling and linear tolerance.
                for parameter in np.linspace(*edge.parameter_range(), 49):
                    p = np.asarray(edge.point_at(parameter), dtype=float)
                    guess = _foot(surf, p, guess)
                    u, v = np.clip(guess, base[:, 0], base[:, 1])
                    deriv = Eb.at([u], [v], 1)
                    normal = np.cross(deriv[1, 0][0], deriv[0, 1][0])
                    length = np.linalg.norm(normal)
                    if not np.isfinite(length) or length == 0:
                        return None
                    ref = deriv[0, 0][0] + dist * (normal / length)
                    if not np.linalg.norm(ref - p) <= tol:
                        return None
                    checked = True
        if not checked:
            return None
    return Eb, dist
"""

_EXPORT_START = """    import tempfile
    destination = os.path.abspath(path)
    with tempfile.TemporaryDirectory(prefix=".nproto-", dir=os.path.dirname(destination)) as folder:
        staged = os.path.join(folder, os.path.basename(destination))
        stats = ex.write(staged, [o for o in objects if exportable(o, curves)])
        if stats["failed"]:
            details = ", ".join(f"{name}: {reason}" for name, reason in stats["failed"][:3])
            raise ValueError(f"{len(stats['failed'])} object(s) failed: {details}")
        if not (stats["bodies"] or stats["wires"]):
            raise ValueError("No bodies or wires exported")
"""

_EXPORT_FINISH = """        os.replace(staged, destination)
    return stats
"""

_STEP_WRITE = _EXPORT_START + """        with open(staged, encoding="utf-8") as fh:
            stats["open_loops"] = loop_problems(fh.read())
        if stats["open_loops"]:
            raise ValueError(f"{len(stats['open_loops'])} open edge loop(s)")
""" + _EXPORT_FINISH

_IGES_CALL = """        try:
            stats = export_iges(self.filepath, objs, unit=self.unit, scale=self.global_scale * sc, mode=self.mode,
                                uv_curves=self.uv_curves, curves=self.curves, offsets=self.offsets)
        except (ValueError, OSError) as error:
            self.report({'ERROR'}, f"IGES export failed: {error}")
            return {'CANCELLED'}
"""

_STEP_CALL = """        try:
            stats = export_step(self.filepath, objs, unit=self.unit, scale=self.global_scale * sc,
                                analytic=self.analytic, curves=self.curves)
        except (ValueError, OSError) as error:
            self.report({'ERROR'}, f"STEP export failed: {error}")
            return {'CANCELLED'}
"""


def _replace_block(text, first, after, replacement):
    """Replace one complete block without embedding the upstream implementation."""
    if text.count(first) != 1 or text.count(after) != 1:
        raise ValueError(f'Unexpected exporter block: {first}')
    return text[:text.index(first)] + replacement + text[text.index(after, text.index(first)):]


def _step_exporter(text):
    text = _replace_block(text, '    if (np.abs(np.subtract(surf.u_domain(),', '    us, vs = np.linspace(*Eb.u_domain, 9)', _STEP_DOMAIN)
    text = _replace_block(text, '    return Eb, dist\n', '\n\ndef _interp_cubic(', _STEP_BOUNDARY)
    text = _replace_block(text, '    stats = ex.write(path,', '\n\ndef loop_problems(', _STEP_WRITE)
    return _replace_block(text, '        stats = export_step(self.filepath,', '        msg = (f"STEP:', _STEP_CALL)


# Keep command implementations, menus and the native library intact. Move
# opt-in selection to the extension panel instead of patching the host header.
_CHANGES = {
    'iges_export.py': (
        ('    return ex.write(path, [o for o in objects if exportable(o, curves)])\n',
         _EXPORT_START + _EXPORT_FINISH),
    ),
    'step_export.py': (
        ('def _offset_basis(obj, surf, tol, depth=0):', 'def _offset_basis(obj, surf, tol, depth=0, face=None):'),
        ('off = _offset_basis(obj, surf, tol / float(np.linalg.norm(A, 2)))',
         'off = _offset_basis(obj, surf, tol / float(np.linalg.norm(A, 2)), face=f)'),
        ('h.get("op") != "offset"', 'h.get("op") not in {"offset", "thicken"}'),
    ),
    'blender_manifest.toml': (
        ('name = "NURBS Proto"', 'name = "NURBS Proto (AxisMeld)"'),
    ),
    'ui.py': (
        ('name="Fine Grid", default=True', 'name="Fine Grid", default=False'),
        ('    bpy.types.VIEW3D_HT_header.append(header_analyze)\n    _hook_tool_settings()\n', ''),
        ('    _unhook_tool_settings()\n    bpy.types.VIEW3D_HT_header.remove(header_analyze)\n', ''),
        ('default="CV", update=lambda s, c: _curve_sel_mode', 'default="NATIVE", update=lambda s, c: _curve_sel_mode'),
        ('items=[("CV", "CV",',
         'items=[("NATIVE", "Native", "Use Blender curve selection", \'CURVE_DATA\', 3),\n'
         '               ("CV", "CV",'),
        ('X / Delete removes them', 'Delete Faces removes them'),
    ),
    'curvesel.py': (
        ('"curve_sel_mode", "CV") if v is not None else "CV"',
         '"curve_sel_mode", "NATIVE") if v is not None else "NATIVE"'),
        ("if ctx.mode != 'EDIT_CURVE':", "if ctx.mode != 'EDIT_CURVE' or mode(ctx) == 'NATIVE':"),
        ('if not RUN["on"] or context.mode != \'EDIT_CURVE\':',
         'if not RUN["on"] or context.mode != \'EDIT_CURVE\' or mode(context) == "NATIVE":'),
        ('if RUN["on"] or bpy.context.mode != \'EDIT_CURVE\':',
         'if RUN["on"] or bpy.context.mode != \'EDIT_CURVE\' or mode() == "NATIVE":'),
        ('if (not RUN["on"] and bpy.context.mode == \'EDIT_CURVE\'',
         'if (not RUN["on"] and bpy.context.mode == \'EDIT_CURVE\' and mode() != "NATIVE"'),
        ('def mode_changed(view, context):', 'def mode_changed(view, context):\n    ensure_running()'),
    ),
    'toolgroups.py': (
        ('        draw_panel(self.layout, self.group, context)',
         _PANEL_CONTROLS + '        draw_panel(self.layout, self.group, context)'),
        ('# Tab on the surface does it: the menus only', '# Also available in the panel'),
        ('MenuOnly((_t("nproto.edit_cvs", "Edit CVs (Tab)", \'EDITMODE_HLT\'),)),',
         '(_t("nproto.edit_cvs", "Edit CVs", \'EDITMODE_HLT\'),),'),
        ('_t("nproto.remove_faces", icon=\'FACESEL\')),',
         '_t("nproto.remove_faces", icon=\'FACESEL\')),\n'
         '            (_t("nproto.delete_faces", icon=\'X\'),),'),
        ('For the Selection (F)', 'For the Selection'),
    ),
    'hints.py': (
        ('        row = self.layout.row()\n        row.prop(self, "hold_transform")\n'
         '        sub = row.row()\n        sub.active = self.hold_transform\n'
         '        sub.prop(self, "hold_ms")\n', ''),
    ),
    'pivottool.py': (
        ('            _after_transform(t.bl_context_mode)\n', ''),
        ('. Also: hold .', '.'),
        (' · or hold the . key, any tool', ''),
    ),
    'aligntool.py': (
        ("        _after_pivot('OBJECT')\n", ''),
        ('. Also: hold A', '.'),
        (' · or hold A', ''),
    ),
    'movetool.py': tuple((f'. Hold {key} to start it', '.') for key in 'GRS'),
    'toolpopup.py': (('The NURBS tools for what is selected (F)', 'The NURBS tools for what is selected'),),
    'cvnudge.py': (("CVs (Tab on it)", "CVs (Edit CVs)"),),
    'cvtweak.py': (('Edit CVs again (Tab)', 'Edit CVs again'),),
    'cvs.py': (
        ('Tab on a NURBS surface: edit its CVs (Tab again = Done).\n    Other objects keep Blender\'s normal Tab',
         'Edit control points on a NURBS surface'),
        ('Edit CVs (Tab)', 'Edit CVs'),
    ),
    'facecvs.py': (('and Tab to sculpt it again', 'and use Edit CVs again'),),
    'ops_trim.py': (('. X / Delete in Face mode does this', '.'),),
    'removeedges.py': (
        ('Shift+X / Shift+Delete in Face mode. Delete Faces (X)', 'Delete Faces'),
        ('Delete Faces (X) opens', 'Delete Faces opens'),
        (' (X / Delete in Edge mode)', ''),
        (' (Shift+X / Shift+Delete in Face mode)', ''),
        (' (X / Delete in Face mode)', ''),
    ),
}


def _adapt(name, data):
    text = data.decode('utf-8')
    if name == 'step_export.py':
        text = _step_exporter(text)
    elif name == 'iges_export.py':
        text = _replace_block(text, '        stats = export_iges(self.filepath,', '        msg = f"IGES:', _IGES_CALL)
    changes = _CHANGES.get(name, ())
    if name in KEYMAP_FILES:
        changes += (('kc = bpy.context.window_manager.keyconfigs.addon',
                     'kc = None  # AxisMeld keeps the active key configuration.'),)
    for old, new in changes:
        if text.count(old) != 1:
            raise ValueError(f'Unexpected NURBS Proto source in {name}: {old[:60]!r}')
        text = text.replace(old, new)
    if name.endswith('.py'):
        ast.parse(text, filename=name)
        changed = '2026-12-22' if name == 'iges_export.py' else '2026-12-21'
        text = f'# Modified for AxisMeld on {changed}. See AXISMELD.txt.\n' + text
    return text.encode('utf-8')


def _write(archive, name, content):
    # ZipInfo's fixed epoch keeps preparation independent of local time.
    entry = ZipInfo(name)
    entry.create_system = 3
    entry.external_attr = 0o100644 << 16
    archive.writestr(entry, content, compress_type=ZIP_DEFLATED, compresslevel=9)


def adapted_files(source):
    """Yield only verified upstream files using one adaptation for both package formats."""
    with source.open('rb') as handle:
        raw = handle.read(SOURCE_SIZE + 1)
    if len(raw) != SOURCE_SIZE or hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError(f'Expected the unmodified 0.20.1 Windows x64 ZIP from {SOURCE}')

    modified = KEYMAP_FILES.union(_CHANGES)
    with ZipFile(io.BytesIO(raw)) as original:
        missing = modified.difference(original.namelist())
        if missing:
            raise ValueError(f'Missing extension files: {sorted(missing)}')
        for name in original.namelist():
            data = original.read(name)
            yield name, _adapt(name, data) if name in modified else data


def prepare(source, destination):
    if destination.suffix.lower() != '.zip':
        raise ValueError('Choose a new .zip file for the local extension')
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    files = dict(adapted_files(source))
    modified = KEYMAP_FILES.union(_CHANGES)
    with tempfile.TemporaryDirectory(dir=destination.parent) as work:
        result = Path(work) / 'local.zip'
        with ZipFile(result, 'x') as output:
            for name, data in files.items():
                _write(output, name, data)
            notice = (
                f'Local integration, 2026-12-22. Upstream {SOURCE}\nOriginal SHA256 {SOURCE_SHA256}\n'
                'Keep Blender selection, grid and hotkeys. Use the NURBS Proto sidebar for enhanced picking, '
                'Edit CVs and Delete Faces. Validate offset faces from Thicken and stage STEP/IGES writes. '
                'Original extension ID, license and binary are unchanged.\n'
                'Integration script: tools/axismeld/prepare_nurbs_proto.py\nModified files:\n' +
                '\n'.join(sorted(modified)) + '\n')
            _write(output, 'AXISMELD.txt', notice.encode('utf-8'))
        with ZipFile(result) as check:
            problem = check.testzip()
            if problem:
                raise ValueError(f'ZIP verification failed: {problem}')
        digest = hashlib.sha256(result.read_bytes()).hexdigest()
        # Never replace an existing file, including one created during preparation.
        if os.name == 'nt':
            result.rename(destination)
        else:
            os.link(result, destination)
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Official 0.20.1 Windows x64 ZIP')
    parser.add_argument('destination', type=Path, help='New local .zip in an existing directory')
    args = parser.parse_args()
    try:
        digest = prepare(args.source, args.destination)
    except (OSError, SyntaxError, ValueError) as exc:
        parser.error(str(exc))
    print(f'{digest}  {args.destination.name}')


if __name__ == '__main__':
    main()
