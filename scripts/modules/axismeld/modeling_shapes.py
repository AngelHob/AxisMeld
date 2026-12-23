# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed native curve, surface and deformation capabilities, with explicit differences."""
from .modeling_schema import op
from . import deformer_options, deformer_paint_entries, hook_weight_entries, shape_target_entries
from . import curve_direction_entries, curve_endpoint_entries, target_choice_entries
from . import curve_join_entries
from dataclasses import replace

_specs = []


def _curve(identifier, label, operator, *, surface=False, section='Control Points', maya=(),
           difference='', kwargs=None, invoke=False):
    category = 'Surfaces' if surface else 'Curves'
    prefix = 'surface.' if surface else 'curve.'
    _specs.append(op(prefix + identifier, label, category, operator,
                     modes=('EDIT_SURFACE',) if surface else ('EDIT_CURVE',),
                     kwargs=kwargs, invoke=invoke, section=(section,), maya=maya,
                     difference=difference or 'Native Blender control-point operation; NURBS parameterization follows Blender.',
                     source='scripts/startup/bl_ui/space_view3d.py:5317; source/blender/editors/curve/'))


for _surface in (False, True):
    _curve('duplicate', 'Duplicate Control Points', 'curve.duplicate_move', surface=_surface,
           invoke=True, maya=('DuplicateNURBSPatches',) if _surface else ())
    _curve('attach_segments', 'Connect Compatible Boundaries' if _surface else 'Connect Endpoints',
           'curve.make_segment', surface=_surface, section='Topology',
           maya=('AttachSurfaces', 'AttachSurfaceWithoutMoving') if _surface else ('AttachCurve',),
           difference='Connect selected compatible endpoints/control rows within the edit object; no Maya tangent-alignment or cross-object rebuild.')
    _curve('detach', 'Split Selected', 'curve.split', surface=_surface, section='Topology',
           maya=('DetachSurfaces',) if _surface else ('DetachCurve',))
    _curve('separate', 'Separate Selected to Object', 'curve.separate', surface=_surface, section='Topology')
    _curve('open_close', 'Toggle Cyclic U' if _surface else 'Toggle Cyclic', 'curve.cyclic_toggle',
           surface=_surface, kwargs={'direction': 'CYCLIC_U'}, section='Topology',
           maya=('OpenCloseSurfaces',) if _surface else ('OpenCloseCurve',))
    _curve('extrude', 'Extrude Control Row' if _surface else 'Extend Control Points',
           'curve.extrude_move', surface=_surface, invoke=True, section='Construct',
           maya=() if _surface else ('AddPointsTool', 'ExtendCurve'),
           difference='Interactive control-point extrusion; not a prescribed-length extension or a profile swept along a path.')
    _curve('subdivide', 'Subdivide Control Rows' if _surface else 'Subdivide Control Points',
           'curve.subdivide', surface=_surface, kwargs={'number_cuts': 1}, section='Topology',
           maya=('InsertIsoparms',) if _surface else ('InsertKnot',),
           difference='Blender control-net subdivision; not exact shape-preserving knot/isoparm insertion.')
    _curve('reverse', 'Reverse Direction', 'curve.switch_direction', surface=_surface,
           section='Topology', maya=('ReverseSurfaceDirection',) if _surface else ('ReverseCurve',),
           difference='Reverse native selected spline direction; surface U/V are not independent Maya direction modes.')
    _curve('smooth', 'Smooth Control Points (First U Row)' if _surface else 'Smooth Control Points',
           'curve.smooth', surface=_surface, maya=() if _surface else ('SmoothCurve',),
           difference='Native smoothing only visits the first U row of each patch.' if _surface else '')
    _specs.append(op(('surface.' if _surface else 'curve.') + 'nurbs_weight',
                     'Set NURBS Control Point Weight...', 'Surfaces' if _surface else 'Curves',
                     'curve.axismeld_nurbs_point_weight', modes=('EDIT_SURFACE' if _surface else 'EDIT_CURVE',),
                     section=('Control Points',), invoke=True, replayable=False, classification='blender',
                     difference='Set rational weight on visible selected controls. This can change the NURBS shape.',
                     source='scripts/modules/axismeld/nurbs_point_weight.py'))
    _curve('delete_points', 'Delete Selected Control Points', 'curve.delete', surface=_surface,
           kwargs={'type': 'VERT'}, section='Topology')

# The earlier Smooth beside Straighten is a distinct command from SmoothCurve above.
CURVE_OPTIONS = {}
for _body, _row, _rtc, _action, _label, _hint in (
        ('curve.subdivide', 'insert_knot', 'InsertKnot', 'CURVE', 'Subdivide Control Points',
         'Choose cuts between selected adjacent control points. NURBS shape may change.'),
        ('surface.subdivide', 'insert_isoparms', 'InsertIsoparms', 'SURFACE', 'Subdivide Control Rows',
         'Select adjacent complete rows or columns, or the entire patch for both directions. Shape may change.'),
        ('curve.smooth', 'smooth_a472376606_1', 'SmoothCurve', 'SMOOTH', 'Smooth Control Points',
         'Repeat native smoothing on selected control points. Open endpoints stay fixed.'),
        ('surface.revolve', 'revolve', 'Revolve', 'SPIN', 'Spin Selected NURBS Row',
         'Select an entire open NURBS row. Choose a center for one full turn about the view axis.')):
    _category = 'Surfaces' if _body.startswith('surface.') else 'Curves'
    _key = _body + '.options'
    CURVE_OPTIONS[_key] = (_body, 'maya.modeling.' + _category.lower() + '.' + _row, _rtc)
    _specs.append(op(_key, _label + ' Options', _category, 'curve.axismeld_curve_edit_options',
                     modes=('EDIT_SURFACE',) if _category == 'Surfaces' else ('EDIT_CURVE',),
                     section=('Control Points' if _action == 'SMOOTH' else
                              'Construct' if _action == 'SPIN' else 'Topology',),
                     kwargs={'action': _action}, invoke=True, replayable=False, maya=(_rtc + 'Options',),
                     difference=_hint, source='scripts/modules/axismeld/curve_edit_options.py'))

for _options in (False, True):
    _specs.append(op('surface.subdiv_copy' + ('.options' if _options else ''),
                     'NURBS to Subdivision Cage Copy' + (' Options...' if _options else ''),
                     'Modify', 'mesh.axismeld_subdiv_copy', section=('Convert',),
                     key='ACCENT_GRAVE', alt=True, shift=_options, kwargs={'use_last': not _options},
                     requires='object', invoke=True, replayable=False,
                     maya=('CreateSubdivSurface' + ('Options' if _options else ''),),
                     difference='Sample one open NURBS patch into an independent editable quad cage '
                                'with viewport subdivision. Keep the original. No legacy subdivision history.',
                     source='scripts/modules/axismeld/subdiv_copy.py'))


for _body, _row, _rtc, _action, _label, _section, _requires, _hint in (
        ('curve.intersect_poly', 'intersect', 'IntersectCurve', 'MARK', 'Mark Static Poly Intersection',
         'Edit', 'two_objects', 'Choose the display shape and size of the static intersection Empty.'),
        ('curve.cut_poly', 'cut', 'CutCurve', 'CUT', 'Cut Poly Copies at Intersection',
         'Edit', 'two_objects', 'Cut both copies or just the active curve copy. Keep both original curves.'),
        ('curve.offset_geometry', 'offset.offset_curve', 'OffsetCurve', 'OFFSET', '2D Curve Geometry Offset',
         'Geometry', 'object', 'Set a signed local offset on one unshared 2D curve. Affects viewport and render.'),
        ('surface.loft_linear', 'loft', 'Loft', 'LOFT', 'Linear Loft from Two Open NURBS Profiles',
         'Construct', 'two_objects', 'Set U and V sampling and optionally reverse V on the new linear loft.'),
        ('surface.boundary_linear', 'boundary', 'Boundary', 'BOUNDARY', 'Four-Curve Boundary with Straight Sides',
         'Create', 'selection', 'Set U and V sampling and optionally reverse V on the new boundary surface.'),
        ('surface.planar_polygon', 'planar', 'Planar', 'PLANAR', 'Planar Polygon from Closed Curve',
         'Construct', 'object', 'Flip output normals or adjust sampling on a curved boundary. Keep the original.'),
        ('surface.sweep_profile', 'extrude', 'Extrude', 'SWEEP', 'Sweep Selected Curve Profile',
         'Construct', 'two_objects', 'Sweep a closed profile along the active open 3D curve with optional caps. '
         'Changes the active curve in the viewport and render.')):
    _category = 'Surfaces' if _body.startswith('surface.') else 'Curves'
    _key = _body + '.options'
    CURVE_OPTIONS[_key] = (_body, 'maya.modeling.' + _category.lower() + '.' + _row, _rtc)
    _specs.append(op(_key, _label + ' Options', _category, 'curve.axismeld_curve_shape_options',
                     requires=_requires, section=(_section,), kwargs={'action': _action},
                     invoke=True, replayable=False, maya=(_rtc + 'Options',), difference=_hint,
                     source='scripts/modules/axismeld/curve_shape_options.py'))

CURVE_OPTIONS['curve.project_mesh.options'] = (
    'curve.project_mesh', 'maya.modeling.edit_mesh.project_curve_on_mesh', 'ProjectCurveOnMesh')
for _options in (False, True):
    _specs.append(op('curve.project_mesh' + ('.options' if _options else ''),
                     'Curve Shrinkwrap Projection' + (' Options' if _options else ''),
                     'Edit Mesh', 'curve.axismeld_project_curve', section=('Curve',), requires='two_objects',
                     invoke=True, replayable=False,
                     maya=('ProjectCurveOnMesh' + ('Options' if _options else ''),),
                     difference='Project a new curve copy along one local axis with Shrinkwrap. '
                                'Only evaluated samples are projected. Missed samples stay in place.',
                     source='scripts/modules/axismeld/project_curve.py; source/blender/modifiers/intern/MOD_shrinkwrap.cc'))

for _id, _label, _action, _rtc, _hint in (
        ('curve.lock_length', 'Lock Control Polygon Length (Transform)', 'LOCK', 'LockCurveLength',
         'Keep the total local control polygon length during Edit Mode W/E/R. Unselected points may move. '
         'The first point stays fixed unless selected. Object and parent scale are ignored. Hidden points pause the lock.'),
        ('curve.unlock_length', 'Unlock Control Polygon Length (Transform)', 'UNLOCK', 'UnlockCurveLength',
         'Remove the saved transform lock from this curve without moving any control points.')):
    _specs.append(op(_id, _label, 'Curves', 'curve.axismeld_curve_length_lock',
                     modes=('OBJECT', 'EDIT_CURVE'), kwargs={'action': _action}, replayable=False,
                     maya=(_rtc,), difference=_hint, source='scripts/modules/axismeld/curve_length_lock.py'))

for _id, _label, _action, _maya, _difference in (
        ('curve.bend', 'Bend', 'BEND', 'BendCurves',
         'Bend one open 3D Poly or NURBS control span through the last point. Preserve segment lengths.'),
        ('curve.curl', 'Curl', 'CURL', 'CurlCurves',
         'Curl one open 3D Poly or NURBS control span through the last point. Segment lengths may change.'),
        ('curve.scale_curvature', 'Scale Curvature', 'CURVATURE', 'ScaleCurvature',
         'Scale turns of one open 3D Poly or NURBS control span through the last point. Preserve segment lengths.'),
        ('curve.smooth_span', 'Smooth Selected Span', 'SMOOTH', 'SmoothHairCurves',
         'Select a continuous span of at least three points on a single open Poly or NURBS spline. Five passes keep both ends fixed.'),
        ('curve.straighten', 'Straighten', 'STRAIGHTEN', 'StraightenCurves',
         'Select at least three consecutive points through the end of one open Poly or NURBS spline. Keeps local control segment lengths along the first segment.')):
    _key = _id + '.options'
    _row = 'maya.modeling.curves.' + ('smooth' if _action == 'SMOOTH' else _id.split('.')[1])
    CURVE_OPTIONS[_key] = (_id, _row, _maya)
    for _options in (False, True):
        _specs.append(op(_key if _options else _id, _label + (' Options' if _options else ''),
                         'Curves', 'curve.axismeld_curve_span', modes=('EDIT_CURVE',),
                         kwargs={'action': _action, **({'show_options': True} if _options else {})},
                         section=('Control Points',), maya=(_maya + ('Options' if _options else ''),),
                         invoke=_options, replayable=False,
                         difference=('Set parameters before modifying the selected curve control points.'
                                     if _options else _difference),
                         source='scripts/modules/axismeld/curve_smoothing.py'))


for _key, _label, _identity, _capped, _hint in (
        ('surface.bevel', 'Bevel', 'Bevel', False,
         'Create an open polygon wall with bevels at both ends from one convex local XY curve.'),
        ('surface.bevel_plus', 'Bevel Plus', 'BevelPlus', True,
         'Create a capped polygon solid with bevels at both ends from one convex local XY curve.')):
    CURVE_OPTIONS[_key + '.options'] = (_key, 'maya.modeling.surfaces.' + _key.split('.')[1], _identity)
    for _options in (False, True):
        _specs.append(op(_key + ('.options' if _options else ''), _label + (' Options' if _options else ''),
                         'Surfaces', 'curve.axismeld_surface_bevel', section=('Construct',), requires='object',
                         kwargs={'show_options': _options, 'capped': _capped, 'height': 0.25 if _capped else 1.0},
                         maya=(_identity + ('Options' if _options else ''),), invoke=_options,
                         replayable=False, difference=_hint, source='scripts/modules/axismeld/surface_bevel.py'))


for _options in (False, True):
    _specs.append(op('curve.sweep_copy' + ('.options' if _options else ''),
                     'Sweep Tube (Curve Copy)' + (' Options' if _options else ''),
                     'Create', 'curve.axismeld_sweep_curve', kwargs={'show_options': _options},
                     section=('Curve Tools',), requires='object', invoke=_options, replayable=False,
                     maya=('CreateSweepMesh' + ('Options' if _options else ''),),
                     difference='Sweep a round profile on an independent copy of one static 3D curve. '
                                'The result stays editable as a curve and does not follow the source.',
                     source='scripts/modules/axismeld/sweep_curve.py'))

CURVE_OPTIONS['curve.cv_hardness.options'] = ('curve.cv_hardness', 'maya.modeling.curves.cv_hardness', 'CVHardness')
for _options in (False, True):
    _specs.append(op('curve.cv_hardness' + ('.options' if _options else ''),
                     'Center CV Hardness (Reshape Copy)…' if _options else 'Harden Center CV (Reshape Copy)',
                     'Curves', 'curve.axismeld_cv_hardness', kwargs={'show_options': _options},
                     section=('Edit',), requires='object', invoke=_options, replayable=False,
                     maya=('CVHardness' + ('Options' if _options else ''),),
                     difference='Reshape a copy by changing knot multiplicity. Keep the open clamped NURBS original. Center CV only. '
                                'Five quadratic or seven cubic controls. Use Options to restore simple knots.',
                     source='scripts/modules/axismeld/curve_hardness.py'))

CURVE_OPTIONS['curve.align.options'] = ('curve.align', 'maya.modeling.curves.align', 'AlignCurve')
for _options in (False, True):
    _specs.append(op('curve.align' + ('.options' if _options else ''),
                     'Align Curve Copy' + (' Options' if _options else ''), 'Curves', 'curve.axismeld_align_curve_copy',
                     kwargs={'show_options': _options}, section=('Edit',), requires='two_objects',
                     invoke=_options, replayable=False, maya=('AlignCurve' + ('Options' if _options else ''),),
                     difference='Align a new copy to the start of the active curve. Use two open Bézier or clamped '
                                'NURBS curves. Both originals are kept. No curvature matching or attachment.',
                     source='scripts/modules/axismeld/curve_align.py'))


CURVE_OPTIONS['curve.duplicate_surface_curves.options'] = (
    'curve.duplicate_surface_curves', 'maya.modeling.curves.duplicate_surface_curves', 'DuplicateCurve')
for _options in (False, True):
    _specs.append(op('curve.duplicate_surface_curves' + ('.options' if _options else ''),
                     'Duplicate Surface Curves' + (' Options' if _options else ''), 'Curves',
                     'curve.axismeld_duplicate_surface_curves', kwargs={'show_options': _options},
                     section=('Construct',), requires='object', invoke=_options, replayable=False,
                     maya=('DuplicateCurve' + ('Options' if _options else ''),),
                     difference='Copy all four boundaries or one fixed U/V isoparm of a static open, '
                                'uniform endpoint-clamped NURBS patch into one independent 3D curve object.',
                     source='source/blender/editors/curve/curve_surface_copy.cc'))

CURVE_OPTIONS['curve.rebuild.options'] = ('curve.rebuild', 'maya.modeling.curves.rebuild', 'RebuildCurve')
for _options in (False, True):
    _specs.append(op('curve.rebuild' + ('.options' if _options else ''),
                     'Rebuild Curve' + (' Options' if _options else ''), 'Curves', 'curve.axismeld_rebuild_curve',
                     kwargs={'show_options': _options}, section=('Edit',), requires='object',
                     invoke=_options, replayable=False, maya=('RebuildCurve' + ('Options' if _options else ''),),
                     difference='Approximate an open curve with uniform NURBS spans. Keep the source and both endpoints.',
                     source='source/blender/editors/curve/curve_fit_bspline.cc'))


for _id, _label, _maya, _hint in (
        ('rebuild', 'Fit Rebuilt Surface Copy', 'RebuildSurfaces',
         'Fit an open NURBS surface with uniform spans. Keep the original and interpolate the four corners.'),
        ('extend', 'Linear Surface Extension', 'ExtendSurfaces',
         'Keep the original. Extend a linear copy or create separate strips for higher degrees.')):
    _cmd = 'surface.' + _id
    CURVE_OPTIONS[_cmd + '.options'] = (_cmd, 'maya.modeling.surfaces.' + _id, _maya)
    for _options in (False, True):
        _specs.append(op(_cmd + ('.options' if _options else ''),
                         _label + (' Options' if _options else ''), 'Surfaces', 'curve.axismeld_surface_copy_options',
                         kwargs={'action': _id.upper(), 'show_options': _options}, section=('Edit',),
                         requires='object', invoke=_options, replayable=False,
                         maya=(_maya + ('Options' if _options else ''),), difference=_hint,
                         source='source/blender/editors/curve/curve_surface_copy.cc'))


for _id, _label, _rtc, _row, _hint in (
        ('square', 'Four-Curve Coons Patch', 'SquareSurface', 'square',
         'Select four exactly connected curves. Opposite sides must match in order and point count. Position only.'),
        ('birail1', 'Birail with One Scaled Profile', 'Birail1', 'birail.birail_1_tool',
         'Select two matching rails and one active start profile. Parallel rail chords scale the profile.'),
        ('birail2', 'Parallel-Chord Birail with Two Profiles', 'Birail2', 'birail.birail_2_tool',
         'Select two matching rails and matching end profiles. Make the start profile active. Parallel chords only.'),
        ('birail3', 'Multi-Profile Birail on Linear Rails', 'Birail3', 'birail.birail_3_tool',
         'Select two linear rails and at least three profiles at matching stations. Parallel chords only.')):
    _cmd = 'surface.' + _id
    CURVE_OPTIONS[_cmd + '.options'] = (_cmd, 'maya.modeling.surfaces.' + _row, _rtc)
    for _options in (False, True):
        _specs.append(op(_cmd + ('.options' if _options else ''),
                         _label + (' Options' if _options else ''), 'Surfaces', 'curve.axismeld_surface_rails',
                         kwargs={'mode': _id.upper(), 'show_options': _options}, requires='selection',
                         section=('Create',) if _id == 'square' else ('Create', 'Birail'),
                         invoke=_options, replayable=False, maya=(_rtc + ('Options' if _options else ''),),
                         difference=_hint + ' Active curve first. Keep the open unit-weight sources.',
                         source='scripts/modules/axismeld/surface_rails.py'))


for _id, _label, _rtc, _row, _mode, _hint in (
        ('offset_mesh', 'Offset Static Triangle Mesh Copy', 'OffsetSurfaces', 'offset', 'OFFSET',
         'Offset evaluated vertices along their world normals. Geometry only. Self-intersections are possible.'),
        ('align', 'Align Surface Edge on a Copy', 'AlignSurfaces', 'align', 'ALIGN',
         'Copy the other surface and match its specified edge to the active surface. Position only.'),
        ('global_stitch', 'Batch Stitch Complete Edges on Copies', 'GlobalStitch',
         'stitch.global_stitch', 'BATCH',
         'Select 2–16 compatible patches. Match full edges within a world gap and average shared corners. '
         'Position only. No welding or tangent matching.'),
        ('stitch_edges', 'Stitch Surface Edges on Copies', 'StitchEdgesTool', 'stitch.stitch_edges_tool', 'EDGE',
         'Move matching edges to their midpoint on two independent copies. No welding or tangent matching.'),
        ('stitch_corners', 'Stitch Surface Corners on Copies', 'StitchSurfacePoints',
         'stitch.stitch_surface_points', 'CORNER',
         'Move one specified corner per surface to the midpoint on independent copies. No welding.')):
    _cmd = 'surface.' + _id
    CURVE_OPTIONS[_cmd + '.options'] = (_cmd, 'maya.modeling.surfaces.' + _row, _rtc)
    for _options in (False, True):
        _specs.append(op(_cmd + ('.options' if _options else ''),
                         _label + (' Options' if _options else ''), 'Surfaces', 'curve.axismeld_surface_seams',
                         kwargs={'action': _mode},
                         requires='selection' if _mode == 'BATCH' else 'object' if _mode == 'OFFSET' else 'two_objects',
                         section=('Stitch',) if _row.startswith('stitch.') else ('Edit',),
                         invoke=True, replayable=False, maya=(_rtc + ('Options' if _options else ''),),
                         difference=_hint + ' Keep original open NURBS surfaces.',
                         source='scripts/modules/axismeld/surface_seams.py'))


for _id, _label, _rtc, _operation in (
        ('union', 'Surface Union as Mesh', 'SurfaceBooleanUnionTool', 'UNION'),
        ('difference', 'Surface Difference as Mesh', 'SurfaceBooleanSubtractTool', 'DIFFERENCE'),
        ('intersection', 'Surface Intersection as Mesh', 'SurfaceBooleanIntersectTool', 'INTERSECT')):
    _cmd = 'surface.boolean_' + _id
    CURVE_OPTIONS[_cmd + '.options'] = (_cmd, 'maya.modeling.surfaces.booleans.' + _id + '_tool', _rtc)
    for _options in (False, True):
        _specs.append(op(_cmd + ('.options' if _options else ''),
                         _label + (' Options' if _options else ''), 'Surfaces', 'curve.axismeld_surface_solid',
                         kwargs={'operation': _operation}, requires='two_objects', section=('Booleans',),
                         invoke=True, replayable=False, maya=(_rtc + ('Options' if _options else ''),),
                         difference='Select two crossing closed static NURBS surfaces. Active first. '
                                    'Keep originals and create a single triangle mesh at viewport resolution.',
                         source='scripts/modules/axismeld/surface_solid.py'))


for _cmd, _rtc, _title, _row, _hint in (
        ('surface.round_seam', 'RoundTool', 'Round Shared Straight Edge (Static Mesh Copy)',
         'round_tool', 'Weld and round the matching edge of two tessellated patches. '
         'Keep the input surfaces and create a separate mesh excluded from rendering.'),
        ('surface.freeform_fillet', 'FreeformFillet', 'Freeform Fillet Between Boundaries',
         'surface_fillet.freeform_fillet', 'Join matching complete clamped edges with a cubic blend. '
         'Set bias and tangent strength without trimming the source surfaces.'),
        ('surface.fillet_blend', 'FilletBlendTool', 'Blend Projected Curve Sets',
         'surface_fillet.fillet_blend_tool', 'Use two sets of registered open projected curves. '
         'Sampled linear boundaries, cubic across the gap. Static NURBS copy.')):
    CURVE_OPTIONS[_cmd + '.options'] = (_cmd, 'maya.modeling.surfaces.' + _row, _rtc)
    _round = _cmd == 'surface.round_seam'
    for _options in (False, True):
        _specs.append(op(_cmd + ('.options' if _options else ''),
                         _title + (' Options...' if _options else '...'), 'Surfaces',
                         'curve.axismeld_surface_round' if _round else 'curve.axismeld_surface_blend',
                         kwargs={} if _round else {'projected': _cmd == 'surface.fillet_blend'},
                         requires='two_objects', section=('Edit' if _round else 'Surface Fillet',),
                         invoke=True, replayable=False, maya=(_rtc + ('Options' if _options else ''),),
                         difference=_hint, source='scripts/modules/axismeld/' +
                         ('surface_round.py' if _round else 'surface_blend.py')))

CURVE_OPTIONS['surface.circular_fillet.options'] = (
    'surface.circular_fillet', 'maya.modeling.surfaces.surface_fillet.circular_fillet', 'CircularFillet')
for _options in (False, True):
    _specs.append(op('surface.circular_fillet' + ('.options' if _options else ''),
                     'Circular Fillet on a Shared Edge' + (' Options...' if _options else '...'),
                     'Surfaces', 'curve.axismeld_surface_circular_fillet', requires='two_objects',
                     section=('Surface Fillet',), invoke=True, replayable=False,
                     maya=('CircularFillet' + ('Options' if _options else ''),),
                     difference='Select two static clamped rectangular NURBS grids with unit weights '
                                'and a shared straight edge. Create an independent constant-radius '
                                'surface on the common interval. No trimming.',
                     source='scripts/modules/axismeld/surface_fillet.py'))


CURVE_OPTIONS['surface.intersect_polyline.options'] = (
    'surface.intersect_polyline', 'maya.modeling.surfaces.intersect', 'IntersectSurfaces')
for _options in (False, True):
    _specs.append(op('surface.intersect_polyline' + ('.options' if _options else ''),
                     'Surface Intersection as 3D Polyline' + (' Options' if _options else ''),
                     'Surfaces', 'curve.axismeld_surface_section', requires='two_objects',
                     section=('Create',), invoke=True, replayable=False,
                     maya=('IntersectSurfaces' + ('Options' if _options else ''),),
                     difference='Two static NURBS surfaces. Create independent 3D poly splines '
                                'at viewport sampling resolution. No curves on surface or trimming.',
                     source='scripts/modules/axismeld/surface_section.py'))


for _action, _name, _title, _rtc, _path in (
        ('EXTEND', 'curve.extend_on_surface', 'Extend on Surface (Parameter Copy)', 'ExtendCurveOnSurface',
         'maya.modeling.curves.extend.extend_curve_on_surface'),
        ('OFFSET', 'curve.offset_on_surface', 'Offset on Surface (Parameter Copy)', 'OffsetCurveOnSurface',
         'maya.modeling.curves.offset.offset_curve_on_surface')):
    CURVE_OPTIONS[_name + '.options'] = (_name, _path, _rtc)
    for _options in (False, True):
        _specs.append(op(_name + ('.options' if _options else ''),
                         _title + (' Options...' if _options else '...'),
                         'Curves', 'curve.axismeld_surface_curve_edit', section=(_action.title(),),
                         kwargs={'action': _action}, requires='two_objects', invoke=True, replayable=False,
                         maya=(_rtc + ('Options' if _options else ''),),
                         difference='Select an open patch and its registered projected curve. '
                                    'Distance is in normalized surface parameters. Create a static polyline.',
                         source='scripts/modules/axismeld/surface_curve_edit.py'))

for _pause, _name, _title, _rtc, _path in (
        (False, 'surface.trim', 'Trim Mesh Copy or Resume Trim', 'TrimTool', 'maya.modeling.surfaces.trim_tool'),
        (True, 'surface.untrim', 'Pause Viewport Trim', 'UntrimSurfaces', 'maya.modeling.surfaces.untrim')):
    CURVE_OPTIONS[_name + '.options'] = (_name, _path, _rtc)
    for _options in (False, True):
        _specs.append(op(_name + ('.options' if _options else ''),
                         _title + (' Options...' if _options else '...'),
                         'Surfaces', 'curve.axismeld_surface_trim', section=('Edit',), kwargs={'pause': _pause},
                         requires='object', invoke=True, replayable=False,
                         maya=(_rtc + ('Options' if _options else ''),),
                         difference='Mask an independent tessellated patch using one closed projected curve. '
                                    'Pause or resume the viewport modifier on a trim copy. Keep the original.',
                         source='scripts/modules/axismeld/surface_trim.py'))

CURVE_OPTIONS['surface.sculpt_mesh_copy.options'] = (
    'surface.sculpt_mesh_copy', 'maya.modeling.surfaces.sculpt_geometry_tool', 'SculptGeometryTool')
for _options in (False, True):
    _specs.append(op('surface.sculpt_mesh_copy' + ('.options' if _options else ''),
                     'Sculpt on a Mesh Copy Options...' if _options else 'Sculpt on a Mesh Copy...',
                     'Surfaces', 'curve.axismeld_surface_sculpt_copy', kwargs={'show_options': _options},
                     requires='object', section=('Edit',), invoke=True, replayable=False,
                     maya=('SculptGeometryTool' + ('Options' if _options else ''),),
                     difference='Sculpt a non-rendering mesh copy at viewport resolution. Keep the NURBS surface.',
                     source='scripts/modules/axismeld/surface_sculpt.py'))

CURVE_OPTIONS['surface.edit_handles.options'] = (
    'surface.edit_handles', 'maya.modeling.surfaces.surface_editing.surface_editing_tool', 'SurfaceEditingTool')
for _options in (False, True):
    _specs.append(op('surface.edit_handles' + ('.options' if _options else ''),
                     'Surface Editing Tool Options' if _options else 'Surface Editing Tool',
                     'Surfaces', 'curve.axismeld_surface_handle_options' if _options else 'curve.axismeld_surface_handles',
                     requires='object', section=('Surface Editing',), invoke=True, undo=not _options,
                     replayable=False, maya=('SurfaceEditingTool' + ('Options' if _options else ''),),
                     difference='Edit one point, tangents and normal on a single open NURBS patch. '
                                'Apply updates local control positions on the original surface.',
                     source='scripts/modules/axismeld/surface_handles.py'))

CURVE_OPTIONS['surface.project_curve.options'] = (
    'surface.project_curve', 'maya.modeling.surfaces.project_curve_on_surface', 'ProjectCurveOnSurface')
for _options in (False, True):
    _specs.append(op('surface.project_curve' + ('.options' if _options else ''),
                     'Project Curve onto NURBS as 3D Polyline' + (' Options...' if _options else '...'),
                     'Surfaces', 'curve.axismeld_surface_project', requires='two_objects',
                     section=('Create',), invoke=True, replayable=False,
                     maya=('ProjectCurveOnSurface' + ('Options' if _options else ''),),
                     difference='Parallel projection onto one open equal-weight patch. Only sampled '
                                'points lie on the surface. Static polyline, no construction history.',
                     source='scripts/modules/axismeld/surface_project.py'))


CURVE_OPTIONS['curve.project_tangent.options'] = (
    'curve.project_tangent', 'maya.modeling.curves.project_tangent', 'ProjectTangent')
for _options in (False, True):
    _specs.append(op('curve.project_tangent' + ('.options' if _options else ''),
                     'Align Curve Copy to Surface Tangent' + (' Options' if _options else ''),
                     'Curves', 'curve.axismeld_surface_tangent', kwargs={'show_options': _options},
                     requires='two_objects', section=('Edit',), invoke=_options, replayable=False,
                     maya=('ProjectTangent' + ('Options' if _options else ''),),
                     difference='Select a clamped surface, then a clamped NURBS curve with at least four controls. '
                                'Its endpoint must touch a surface corner or a 2 by 2 parallelogram. '
                                'Tangent only. Keep both originals.',
                     source='scripts/modules/axismeld/surface_tangent.py'))


for _options in (False, True):
    _specs.append(op('surface.from_subdiv' + ('.options' if _options else ''),
                     'Subdivision Cage to Approximate NURBS Copy' + (' Options...' if _options else '...'),
                     'Modify', 'mesh.axismeld_subdiv_surface_copy', section=('Convert',),
                     requires='object', invoke=True, replayable=False,
                     maya=('SubdivToNURBS' + ('Options' if _options else ''),),
                     difference='Use one rectangular Catmull-Clark cage without creases. '
                                'Copy the controls into a single approximate NURBS patch. Keep the source.',
                     source='scripts/modules/axismeld/subdiv_surface.py'))


def curve_option(reference, command):
    if not command:
        return None
    key = command + '.options'
    if key in CURVE_OPTIONS:
        body, row, identity = CURVE_OPTIONS[key]
        if command == deformer_options.SINE_OPTION[0] and reference.get('id') == deformer_options.SINE_OPTION[1]:
            body, row, identity = deformer_options.SINE_OPTION
        elif command == shape_target_entries.BODY:
            body, row, identity = shape_target_entries.ALIASES.get(reference.get('id'), (body, row, identity))
        option = reference.get('options') or {}
        if (command == body and reference.get('id') == row and reference.get('maya_command') == identity and
                option.get('id') == row + '.options' and option.get('maya_command') == identity + 'Options'):
            return key
    return None


_specs.append(op('curve.lock_anchor_tangents', 'Lock Equal Lengths', 'Curves',
                 'curve.axismeld_lock_tangents', modes=('EDIT_CURVE',), section=('Bezier Handles',),
                 maya=('BezierSetAnchorEven',), replayable=False,
                 difference='Match the selected handle to its opposite or average both at a selected anchor. '
                            'Keep lengths equal during subsequent transforms.',
                 source='source/blender/editors/curve/: CURVE_OT_axismeld_lock_tangents'))
_specs.append(op('curve.unlock_anchor_tangents', 'Unlock Lengths', 'Curves',
                 'curve.axismeld_unlock_tangents', modes=('EDIT_CURVE',), section=('Bezier Handles',),
                 maya=('BezierSetAnchorUneven',), replayable=False,
                 difference='Remove the equal-length lock without moving handles or changing their type.',
                 source='source/blender/editors/curve/: CURVE_OT_axismeld_unlock_tangents'))
_specs.append(op('curve.even_anchor_tangents', 'Match Length Once', 'Curves',
                 'curve.axismeld_even_tangents', modes=('EDIT_CURVE',), section=('Bezier Handles',),
                 replayable=False,
                 difference='Select one handle of a free or aligned pair on an interior Bézier anchor. '
                            'Match the opposite handle length once in local space, keeping both directions.',
                 source='source/blender/editors/curve/editcurve.cc: CURVE_OT_axismeld_even_tangents'))
_specs.append(op('curve.move_seam', 'Move Seam', 'Curves', 'curve.axismeld_move_seam', modes=('EDIT_CURVE',),
                 section=('Topology',), maya=('MoveCurveSeam',), replayable=False,
                 difference='Move the seam to one selected control point on a cyclic Poly or Bézier spline. Keep the direction and handles.',
                 source='source/blender/editors/curve/editcurve.cc'))
_specs.append(op('surface.move_seam', 'Move Seam', 'Surfaces', 'curve.axismeld_surface_seam',
                 modes=('EDIT_SURFACE',), section=('Topology',), maya=('MoveSurfaceSeam',),
                 replayable=False,
                 difference='Move the seam by whole spans on a uniform periodic NURBS surface. '
                            'Select a complete control column for U or row for V.',
                 source='source/blender/editors/curve/editcurve.cc: CURVE_OT_axismeld_surface_seam'))
_specs.append(op('curve.fit_bspline', 'Fit B-spline', 'Curves', 'curve.axismeld_fit_bspline_options',
                 invoke=True, requires='object', section=('Edit',), maya=('FitBSpline',),
                 difference='Fit a new cubic NURBS curve to one open Poly or uniform linear NURBS '
                            'spline. Keep the original.',
                 source='source/blender/editors/curve/curve_fit_bspline.cc'))
for _action, _id, _label, _maya, _difference in (
        ('MARK', 'curve.intersect_poly', 'Mark Static Poly Intersection', 'IntersectCurve',
         'Create one static Empty at a single interior 3D crossing of two open Poly curves. No history.'),
        ('CUT', 'curve.cut_poly', 'Cut Poly Copies at Intersection', 'CutCurve',
         'Split copies of two open Poly curves at a single interior 3D crossing. Keep both sources and select four pieces.')):
    _specs.append(op(_id, _label, 'Curves', 'curve.axismeld_poly_crossing', requires='two_objects',
                     kwargs={'action': _action}, section=('Edit',), maya=(_maya,), replayable=False,
                     difference=_difference, source='source/blender/python/mathutils/mathutils_geometry.cc'))
_specs.append(op('curve.fillet_segments', 'Fillet Two Touching Segments', 'Curves',
                 'curve.axismeld_curve_fillet_segments', requires='two_objects', section=('Construct',),
                 maya=('CurveFillet',), invoke=True, replayable=False,
                 difference='Create a separate cubic Bézier arc between two touching Poly segments. The source curves are not trimmed.',
                 source='source/blender/nodes/geometry/nodes/node_geo_curve_fillet.cc'))
_specs.append(op('surface.boundary_linear', 'Four-Curve Boundary with Straight Sides', 'Surfaces',
                 'curve.axismeld_surface_boundary_linear', requires='selection', section=('Create',),
                 maya=('Boundary',), replayable=False,
                 difference='Choose four exactly connected curves. The active and opposite Poly or clamped NURBS '
                            'profiles must match in order, point count and weights. Two straight sides close the loop.',
                 source='scripts/modules/axismeld/surface_loft.py; source/blender/editors/curve/editcurve.cc'))
_specs.append(op('surface.loft_linear', 'Linear Loft from Two Open NURBS Profiles', 'Surfaces',
                 'curve.axismeld_surface_loft_linear', requires='two_objects', section=('Construct',), maya=('Loft',),
                 difference='Create a linear NURBS surface from two compatible open profiles on parallel planes.',
                 source='source/blender/editors/curve/editcurve.cc: extrudeflagNurb'))
_specs.append(op('surface.planar_polygon', 'Planar Polygon from Closed Curve', 'Surfaces',
                 'curve.axismeld_surface_planar_polygon', requires='object', section=('Construct',),
                 maya=('Planar',), replayable=False,
                 difference='Create a separate triangulated mesh from one closed planar curve. '
                            'No holes or trimmed NURBS. The source curve stays unchanged.',
                 source='scripts/modules/axismeld/surface_planar.py'))
_curve('choose_open_close', 'Toggle Cyclic U or V', 'curve.cyclic_toggle', surface=True,
       section='Topology', invoke=True, maya=('OpenCloseSurfaces',),
       difference='Choose U or V to toggle the selected NURBS surfaces. Each selected patch is affected as a whole.')
_curve('open_close_v', 'Toggle Cyclic V', 'curve.cyclic_toggle', surface=True,
       kwargs={'direction': 'CYCLIC_V'}, section='Topology', maya=('OpenCloseSurfaces',))
_curve('revolve', 'Spin Selected NURBS Row', 'curve.spin', surface=True, section='Construct',
       kwargs={'center': (0.0, 0.0, 0.0), 'axis': (0.0, 0.0, 1.0)}, maya=('Revolve',),
       difference='Native full rotation of a selected NURBS control row about world origin/Z; select a valid open row. Adjust Last Operation exposes axis/center.')
for _key, _label, _type, _maya in (
        ('auto', 'Automatic Handles', 'AUTOMATIC', ('BezierPresetBezier',)),
        ('vector', 'Vector Corner Handles', 'VECTOR', ('BezierPresetCorner',)),
        ('aligned', 'Aligned Handles', 'ALIGNED', ('BezierSetAnchorSmooth',)),
        ('free', 'Free Handles', 'FREE_ALIGN', ('BezierPresetBezierCorner', 'BezierSetAnchorBroken'))):
    _curve('handle_' + _key, _label, 'curve.handle_type_set', kwargs={'type': _type},
           section='Bezier Handles', maya=_maya,
           difference='Bezier handle constraint; Blender aligned/free handles do not reproduce all Maya anchor-length and NURBS CV-hardness rules.')
for _id, _label, _target, _maya, _difference in (
        ('nurbs_to_bezier', 'NURBS Curve to Bezier', 'BEZIER', 'NurbsCurveToBezier',
         'Convert one open cubic NURBS with Blender Bézier knots and unit weights to free handles. Clears the active point.'),
        ('bezier_to_nurbs', 'Bezier Curve to NURBS', 'NURBS', 'BezierCurveToNurbs',
         'Convert one open Bézier spline to three NURBS points per anchor. Handle constraints and the active point are lost.')):
    _specs.append(op('curve.' + _id, _label, 'Modify', 'curve.axismeld_convert_curve_triples',
                     modes=('EDIT_CURVE',), kwargs={'target': _target}, section=('Objects', 'Convert'),
                     maya=(_maya,), difference=_difference, replayable=False,
                     source='source/blender/blenkernel/intern/curve.cc: BKE_nurb_type_convert'))
for _type in ('BEZIER', 'NURBS', 'POLY'):
    _curve('spline_' + _type.lower(), 'Convert Spline to ' + _type.title(), 'curve.spline_type_set',
           kwargs={'type': _type}, section='Spline Type', difference='Spline-type conversion, not fitting or shape-preserving rebuilding.')
for _suffix in ('tilt', 'radius'):
    _curve('smooth_' + _suffix, 'Smooth ' + _suffix.title(), 'curve.smooth_' + _suffix)
_curve('smooth_weight', 'Smooth Soft Body Goal Weights', 'curve.smooth_weight')
_curve('tilt', 'Tilt Selected', 'transform.tilt', invoke=True)
_curve('clear_tilt', 'Clear Tilt', 'curve.tilt_clear')
_curve('recalculate_handles', 'Recalculate Curve Normals', 'curve.normals_make_consistent')
_curve('radius', 'Set Point Radius', 'curve.radius_set', kwargs={'radius': 1.25})
_curve('weight', 'Set Soft Body Goal Weight (0.75)', 'curve.spline_weight_set', kwargs={'weight': 0.75})
for _field, _action, _label, _hint in (
        ('radius', 'RADIUS', 'Set Point Radius Options', 'Set the radius of selected curve points for bevel tapering.'),
        ('weight', 'GOAL', 'Set Soft Body Goal Weight Options', 'Set soft body goal weight without changing NURBS shape weights.')):
    _specs.append(op('curve.' + _field + '.options', _label, 'Curves', 'curve.axismeld_curve_value_options',
                     modes=('EDIT_CURVE',), kwargs={'action': _action}, section=('Control Points',),
                     invoke=True, replayable=False, classification='blender', difference=_hint,
                     source='scripts/modules/axismeld/curve_value_options.py'))
_curve('decimate', 'Decimate Bezier Points', 'curve.decimate', kwargs={'ratio': 0.5}, section='Topology')
_curve('dissolve_points', 'Dissolve Selected Points', 'curve.dissolve_verts', section='Topology')
_curve('delete_segments', 'Delete Selected Segments', 'curve.delete', kwargs={'type': 'SEGMENT'}, section='Topology')
_specs.append(op('curve.pen', 'Curve Pen Tool', 'Curves', 'wm.tool_set_by_id',
                 modes=('EDIT_CURVE',), kwargs={'name': 'builtin.pen'}, undo=False, replayable=False,
                 section=('Construct',), maya=('CurveEditTool', 'CVCurveTool', 'CreateBezierCurveTool'),
                 difference='First create a Curve and enter Edit; choose NURBS for BPoint CV extension or Bezier for anchor/handle editing. Native Pen extends selected spline endpoints; no automatic new-object lifecycle, EP interpolation or arc solver.',
                 source='scripts/startup/bl_ui/space_toolsystem_toolbar.py:1357; source/blender/editors/curve/editcurve_pen.cc:936'))
_specs.append(op('curve.draw', 'Draw Freehand Curve', 'Curves', 'wm.tool_set_by_id',
                 modes=('EDIT_CURVE',), kwargs={'name': 'builtin.draw'}, undo=False, replayable=False,
                 section=('Construct',), maya=('PencilCurveTool',),
                 difference='First create a Curve and enter Edit. Native Draw creates a freehand Bezier fit or Poly spline using native paint settings and error tolerance; it does not create a Maya EP-interpolated NURBS curve. Strokes own confirmation and undo.',
                 source='scripts/startup/bl_ui/space_toolsystem_toolbar.py:1317; source/blender/editors/curve/editcurve_paint.cc:810,1010,1211'))
_specs.append(op('surface.sweep_profile', 'Sweep Selected Curve Profile', 'Surfaces',
                 'curve.axismeld_m3_curve_geometry', kwargs={'kind': 'PROFILE'}, requires='two_objects',
                 section=('Construct',), maya=('Extrude',),
                 difference='Active path curve uses the other selected curve as a bevel profile; creates evaluated curve geometry, not a Maya NURBS surface patch or its path parameterization.',
                 source='source/blender/makesrna/intern/rna_curve.cc'))
for _id, _label, _kind, _category, _maya in (
        ('curve.offset_geometry', '2D Curve Geometry Offset', 'OFFSET', 'Curves', ('OffsetCurve',)),
        ('curve.bevel_geometry', 'Curve Round Bevel Geometry', 'BEVEL', 'Curves', ()),
        ('curve.resolution', 'Curve Sampling Resolution', 'RESOLUTION', 'Curves', ()),
        ('surface.resolution', 'Surface Sampling Resolution', 'RESOLUTION', 'Surfaces', ())):
    _specs.append(op(_id, _label, _category, 'curve.axismeld_m3_curve_geometry',
                     kwargs={'kind': _kind}, requires='object', section=('Geometry',), maya=_maya,
                     source='source/blender/makesrna/intern/rna_curve.cc',
                     difference='Edits native curve data. Offset affects 2D output geometry rather than creating an independent Maya offset curve; resolution only changes sampling.'))

for _id, _label, _kind, _maya, _difference in (
        ('bend', 'Bend', 'BEND', ('Bend',), 'Simple Deform uses the object local axis and bounding-box limits.'),
        ('twist', 'Twist', 'TWIST', ('Twist',), 'Simple Deform uses the object local axis and bounding-box limits.'),
        ('taper', 'Taper / Flare', 'TAPER', ('Flare',), 'Linear native taper; not independent Maya start/end flare factors.'),
        ('stretch', 'Stretch / Squash', 'STRETCH', ('Squash',), 'Native stretch and volume compensation; Maya squash bounds differ.'),
        ('wave', 'Static Wave', 'WAVE', ('Wave', 'Sine'), 'Static native XY wave with speed zero; not Maya axial Sine or animated Wave.'),
        ('lattice', 'Create Enclosing Lattice', 'LATTICE', ('CreateLattice',), 'Creates a 3 by 3 by 3 cage in object space and offsets its upper region; edit cage control points for further shaping.'),
        ('shrinkwrap', 'Shrinkwrap to Selected Mesh', 'SHRINKWRAP', ('CreateShrinkWrap',), 'Active source, one selected mesh target; nearest surface point with 0.05 offset.'),
        ('curve', 'Deform Along Selected Curve', 'CURVE', ('WireTool',), 'Active mesh and one selected curve; native local-axis curve deformation, not multi-wire/dropoff nodes.'),
        ('surface_bind', 'Bind to Selected Surface Mesh', 'SURFACE_DEFORM', ('CreateWrap',), 'Binds active mesh to one selected target mesh. Target deformation drives source after binding; topology must remain stable.'),
        ('mesh_bind', 'Bind to Selected Closed Mesh Cage', 'MESH_DEFORM', ('ProximityWrap',), 'Select a closed mesh cage around the active mesh. Large meshes are checked at execution before binding.'),
        ('corrective_smooth', 'Bind Corrective Smooth (Smooth Only)', 'CORRECTIVE_SMOOTH', ('DeltaMush',), 'Native bind with Smooth Only initially enabled for observable smoothing; disable it in modifier settings for corrective deformation.'),
        ('laplacian', 'Bind Laplacian / Offset Anchors', 'LAPLACIANDEFORM', (), 'Selected mesh vertices become anchors; at least one unselected vertex is required. Anchors move on local Z after binding.'),
        ('smooth', 'Smooth Modifier', 'SMOOTH', (), 'Native iterative vertex smoothing.'),
        ('laplacian_smooth', 'Laplacian Smooth Modifier', 'LAPLACIANSMOOTH', (), 'Native Laplacian smoothing, volume preservation disabled.'),
        ('cast', 'Cast to Sphere', 'CAST', (), 'Native spherical coordinate cast, radius 1.'),
        ('displace', 'Texture Displace', 'DISPLACE', ('CreateTextureDeformer',), 'Creates a linked Clouds texture in global coordinates; no UV dependency.'),
        ('warp', 'Warp Between Selected Empties', 'WARP', (), 'Two distinct empty transforms are ordered by object name: from, then to; no falloff.'),
        ('solidify', 'Add Shell Thickness', 'SOLIDIFY', (), 'Native surface shell thickness; not Maya Deform Solidify rigid-region preservation.')):
    _specs.append(op('deform.' + _id, _label, 'Deform', 'object.axismeld_m3_deform',
                     kwargs={'kind': _kind}, requires='mesh', maya=_maya,
                     section=('Targets and Binding',) if _kind in {'LATTICE', 'SHRINKWRAP', 'CURVE', 'SURFACE_DEFORM', 'MESH_DEFORM', 'WARP'} else ('Nonlinear and Smooth',),
                     difference=_difference + ' Parameters: Edit > Adjust Last Operation and native Modifier properties.',
                     source='source/blender/makesrna/intern/rna_modifier.cc; scripts/startup/bl_ui/properties_data_modifier.py'))
_specs.append(op('deform.curve_warp', 'Curve Warp on Copies…', 'Deform', 'curve.axismeld_curve_warp_copy',
                 requires='mesh', invoke=True, replayable=False, maya=('CurveWarp',),
                 section=('Targets and Binding',),
                 difference='Fit a mesh copy to an editable open poly, Bezier or endpoint NURBS guide copy. Viewport only.',
                 source='source/blender/modifiers/intern/MOD_curve.cc; scripts/modules/axismeld/curve_warp.py'))
for _show, _verb in ((True, 'Display'), (False, 'Hide')):
    _specs.append(op('deform.' + _verb.lower() + '_input_wire', _verb + ' Pre-Deform Mesh Wire', 'Deform',
                     'object.axismeld_input_wire', requires='selection', section=('Intermediate Objects',),
                     maya=(_verb + 'IntermediateObjects',), kwargs={'show': _show},
                     undo=False, replayable=False,
                     difference='Selected meshes in this view only. Show the original mesh or shape key Basis '
                                'without creating, selecting or changing any objects.',
                     source='scripts/modules/axismeld/intermediate_source.py'))
CURVE_OPTIONS['deform.tension_copy.options'] = (
    'deform.tension_copy', 'maya.modeling.deform.tension', 'Tension')
for _options in (False, True):
    _specs.append(op('deform.tension_copy' + ('.options' if _options else ''),
                     'One-Time Edge Length Correction Copy' + (' Options...' if _options else '...'),
                     'Deform', 'object.axismeld_tension_copy', requires='mesh', section=('Nonlinear and Smooth',),
                     invoke=True, replayable=False, maya=('Tension' + ('Options' if _options else ''),),
                     difference='Reduce relative edge length error on a static, non-rendering copy. '
                                'Use one unmasked Simple Deform mesh with up to 50000 vertices.',
                     source='scripts/modules/axismeld/tension_copy.py'))

_specs.append(op('deform.rigid_translation_copy', 'Rigid Group Copy (Translation Only, No Rotation)...', 'Deform',
                 'object.axismeld_rigid_translation_copy', requires='mesh', section=('Nonlinear and Smooth',),
                 maya=('Solidify',), invoke=True, replayable=False,
                 difference='Keep one binary group rigid on a non-rendering Simple Deform copy. '
                            'Follow mean displacement only, without following rotation or separate islands.',
                 source='scripts/modules/axismeld/rigid_translation.py'))
CURVE_OPTIONS['deform.rigid_translation_copy.options'] = (
    'deform.rigid_translation_copy', 'maya.modeling.deform.solidify', 'Solidify')
_specs.append(op('deform.rigid_translation_copy.options', 'Rigid Group Copy Strength...', 'Deform',
                 'object.axismeld_rigid_translation_copy', requires='mesh', section=('Nonlinear and Smooth',),
                 kwargs={'show_options': True}, maya=('SolidifyOptions',), invoke=True, replayable=False,
                 difference='Blend the Simple Deform result with the group mean translation on an independent copy.',
                 source='scripts/modules/axismeld/rigid_translation.py'))
_specs.append(op('deform.add_tweak', 'Add Relative Tweak Shape Key...', 'Deform',
                 'object.axismeld_add_tweak', requires='mesh', section=('Shape Keys',),
                 maya=('AddTweak',), invoke=True, replayable=False,
                 difference='Create Basis and an editable relative shape key on one static mesh '
                            'without existing keys. No deformer history node.',
                 source='scripts/modules/axismeld/tweak_layer.py'))
for _action, _label, _rtc in (
        ('export_weights', 'Export Active Vertex Group (Local Snapshot)...', 'ExportDeformerWeights'),
        ('import_weights', 'Import Vertex Group (Local Snapshot)...', 'ImportDeformerWeights')):
    _specs.append(op('deform.' + _action, _label, 'Deform', 'object.axismeld_' + _action,
                     requires='mesh', section=('Weights',), maya=(_rtc,),
                     invoke=True, undo=False, replayable=False,
                     difference='One Blender vertex group on identical indexed local geometry. '
                                'Import to a new group or replace the matching unlocked active group. '
                                'AxisMeld snapshots only, no Maya file support.',
                     source='scripts/modules/axismeld/weight_io.py'))
_specs.append(op('deform.bake_topology_targets', 'Bake Subdivision to a Shape Key Copy…', 'Deform',
                 'anim.axismeld_bake_topology_targets', requires='mesh', section=('Shape Keys',),
                 maya=('BakeTopologyToTargets',), invoke=True, replayable=False,
                 difference='Apply the same fixed subdivision to Basis and each static relative target. '
                            'A non-rendering copy contains only geometry and keys, offset along world X.',
                 source='scripts/modules/axismeld/shape_bake.py'))
_specs.append(op('deform.shape_mask_groups', 'Shape Key Mask Groups and Manual Normalization...', 'Deform',
                 'object.axismeld_shape_mask_groups', requires='mesh', section=('Shape Keys',),
                 maya=('EditNormalizationGroups',), invoke=True, replayable=False,
                 difference='Assign group numbers to static relative shape keys with separate masks. '
                            'Normalize a chosen group once per vertex on copies. No slider or animation edits.',
                 source='scripts/modules/axismeld/shape_mask_groups.py'))
_specs.append(op('deform.shape_key_swap', 'Swap Shape Key Target Geometry...', 'Deform',
                 'object.axismeld_shape_swap', requires='selection', section=('Shape Keys',),
                 maya=('SwapBlendShape',), invoke=True, replayable=False,
                 difference='Swap two compatible relative target geometries. Names, weights and animation stay on their channels.',
                 source='scripts/modules/axismeld/shape_swap.py'))
CURVE_OPTIONS['deform.shape_key_swap.options'] = (
    'deform.shape_key_swap', 'maya.modeling.deform.blend_shape_c35452f3a4_1.swap', 'SwapBlendShape')
_specs.append(op('deform.shape_key_swap.options', 'Choose Two Shape Key Targets...', 'Deform',
                 'object.axismeld_shape_swap_options', requires='selection', section=('Shape Keys',),
                 maya=('SwapBlendShapeOptions',), invoke=True, replayable=False,
                 difference='Swap the geometry of two compatible targets on one mesh without changing the active key.',
                 source='scripts/modules/axismeld/shape_swap.py'))
_specs.append(op('deform.shape_key_join', 'Selected Targets to Shape Keys', 'Deform',
                 'object.axismeld_m3_shape_targets', requires='two_mesh', section=('Shape Keys',),
                 maya=('CreateBlendShape', 'AddBlendShape', 'Morph'),
                 difference='Active mesh receives relative keys from equal indexed topology; first target influence is 1. Source targets remain. World-space target coordinates are converted to source local space.',
                 source='source/blender/editors/object/object_shapekey.cc'))
CURVE_OPTIONS['deform.point_on_curve.options'] = (
    'deform.point_on_curve', 'maya.modeling.deform.point_on_curve', 'PointOnCurve')
for _options in (False, True):
    _specs.append(op('deform.point_on_curve' + ('.options' if _options else ''),
                     'Curve Endpoint Hook' + (' Options' if _options else ''),
                     'Deform', 'curve.axismeld_point_on_curve', section=('Membership and Hooks',),
                     requires='object', invoke=True, replayable=False,
                     maya=('PointOnCurve' + ('Options' if _options else ''),),
                     difference='Control one endpoint of a clamped NURBS copy with an Empty. '
                                'Interior parameter constraints are unavailable.',
                     source='scripts/modules/axismeld/point_on_curve.py; source/blender/modifiers/intern/MOD_hook.cc'))

for _options in (False, True):
    _specs.append(op('deform.soft_mod' + ('.options' if _options else ''),
                     'Soft Modification Controller' + (' Options' if _options else ''),
                     'Modify', 'object.axismeld_soft_mod', modes=('OBJECT', 'EDIT_MESH'),
                     section=('Transformation Tools',), invoke=True, replayable=False,
                     maya=('SoftModTool' + ('Options' if _options else ''),),
                     difference='Bind unhidden base vertices of a single local mesh to a new Hook before the stack. '
                                'Use selected bounds or the 3D cursor for falloff. Enter Object Mode with the controller selected.',
                     source='scripts/modules/axismeld/soft_mod.py; source/blender/modifiers/intern/MOD_hook.cc'))

_specs.extend(deformer_options.SPECS)
CURVE_OPTIONS.update(deformer_options.OPTIONS)
_specs.extend(deformer_paint_entries.SPECS)
CURVE_OPTIONS.update(deformer_paint_entries.OPTIONS)
CURVE_OPTIONS['deform.paint_membership.options'] = (
    'deform.paint_membership', 'maya.modeling.deform.paint_membership', 'PaintSetMembershipTool')
for _options in (False, True):
    _specs.append(op('deform.paint_membership' + ('.options' if _options else ''),
                     'Paint Modifier Mask Weights' + (' Options…' if _options else '…'),
                     'Deform', 'object.axismeld_paint_membership', requires='mesh',
                     kwargs={'show_options': _options}, invoke=True, replayable=False,
                     maya=('PaintSetMembershipTool' + ('Options' if _options else ''),),
                     difference=('Choose one existing modifier mask and open Weight Paint with Tool Settings.'
                                 if _options else
                                 'Choose one existing modifier mask for Weight Paint. Zero does not remove membership.'),
                     source='scripts/modules/axismeld/paint_membership.py'))
_specs.extend(shape_target_entries.SPECS)
CURVE_OPTIONS.update(shape_target_entries.OPTIONS)
_specs.extend(hook_weight_entries.SPECS)
CURVE_OPTIONS.update(hook_weight_entries.OPTIONS)
for _entries in (curve_direction_entries, curve_endpoint_entries, target_choice_entries, curve_join_entries):
    _specs.extend(_entries.SPECS)
    CURVE_OPTIONS.update(_entries.OPTIONS)

_specs.append(op('deform.edit_members', 'Edit Deformer Members...', 'Deform',
                 'object.axismeld_deformer_members', modes=('EDIT_MESH',), requires='mesh',
                 section=('Membership and Hooks',), invoke=True, replayable=False, maya=('EditMembershipTool',),
                 difference='Add or remove selected visible vertices once. Hooks finish in Object Mode. '
                            'Mask changes affect all users of the group.',
                 source='scripts/modules/axismeld/deformer_members.py'))

_specs.append(op('deform.hook_selected', 'Hook Selected Points / New Controller', 'Deform',
                 'object.axismeld_m3_hook', modes=('EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE'),
                 section=('Membership and Hooks',), maya=('CreateCluster',),
                 difference='Native Hook with selected point membership, a new empty controller and 0.25 world Z offset; not the complete Maya Cluster node system.',
                 source='source/blender/editors/object/object_hook.cc'))
for _id, _label, _operator, _kwargs, _modes, _maya in (
        ('lattice_reset', 'Reset Lattice Grid', 'lattice.make_regular', {}, ('EDIT_LATTICE',), ('ResetLattice', 'RemoveLatticeTweaks')),
        ('lattice_flip_x', 'Flip Lattice X', 'lattice.flip', {'axis': 'U'}, ('EDIT_LATTICE',), ()),
        ('shape_key_remove', 'Remove Active Shape Key', 'object.shape_key_remove', {'all': False}, ('OBJECT',), ('RemoveBlendShape',)),
        ('shape_key_mirror', 'Mirror Active Shape Key', 'object.shape_key_mirror', {'use_topology': False}, ('OBJECT',), ()),
        ('vertex_group_assign', 'Assign Selected to Active Group', 'object.vertex_group_assign', {}, ('EDIT_MESH',), ()),
        ('vertex_group_remove', 'Remove Selected from Active Group', 'object.vertex_group_remove_from', {'use_all_groups': False}, ('EDIT_MESH',), ()),
        ('vertex_group_normalize', 'Normalize Active Group', 'object.vertex_group_normalize', {}, ('OBJECT', 'EDIT_MESH'), ()),
        ('vertex_group_mirror', 'Mirror Active Group Weights', 'object.vertex_group_mirror', {'mirror_weights': True, 'flip_group_names': False}, ('OBJECT', 'EDIT_MESH'), ('MirrorDeformerWeights',)),
        ('vertex_group_clean', 'Clean Active Group Weights', 'object.vertex_group_clean', {'limit': 0.01}, ('OBJECT', 'EDIT_MESH'), ())):
    _specs.append(op('deform.' + _id, _label, 'Deform', _operator, kwargs=_kwargs, modes=_modes,
                     maya=_maya, section=('Shape Keys',) if _id.startswith('shape_key') else ('Membership and Hooks',),
                     difference='Native Blender active key / vertex group / lattice operation; indexed topology, group naming and weight semantics differ from Maya deformer nodes.',
                     source='scripts/startup/bl_ui/space_view3d.py; source/blender/editors/object/'))

for _id, _label, _kind, _action, _maya in (
        ('surface_bind_existing', 'Bind Existing Surface Deform', 'SURFACE_DEFORM', 'BIND', ()),
        ('surface_unbind_existing', 'Unbind Surface Deform', 'SURFACE_DEFORM', 'UNBIND', ()),
        ('mesh_bind_existing', 'Bind Existing Mesh Deform', 'MESH_DEFORM', 'BIND', ()),
        ('mesh_unbind_existing', 'Unbind Mesh Deform', 'MESH_DEFORM', 'UNBIND', ()),
        ('shrinkwrap_target', 'Set Shrinkwrap Target', 'SHRINKWRAP', 'SET_TARGET', ('SetShrinkWrapTarget', 'AddShrinkWrapSurfaces')),
        ('shrinkwrap_clear', 'Clear Shrinkwrap Target', 'SHRINKWRAP', 'CLEAR_TARGET', ('RemoveShrinkWrapTarget', 'RemoveShrinkWrapSurfaces')),
        ('curve_target', 'Set Curve Deform Target', 'CURVE', 'SET_TARGET', ('AddWire',)),
        ('hook_assign', 'Assign Selected to Hook', 'HOOK', 'ASSIGN', ()),
        ('hook_reset', 'Reset Hook Rest Transform', 'HOOK', 'RESET', ())):
    _specs.append(op('deform.' + _id, _label, 'Deform', 'object.axismeld_m3_deform_manage',
                     modes=('EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE') if _kind == 'HOOK' else ('OBJECT',),
                     kwargs={'kind': _kind, 'action': _action}, maya=_maya,
                     section=('Targets and Binding',),
                     difference='Uses active modifier of this type, or the sole matching modifier. Native target and binding semantics; no Maya multi-influence arrays.',
                     source='source/blender/editors/object/object_modifier.cc; source/blender/editors/object/object_hook.cc'))
for _id, _label, _action, _rtc, _hint in (
        ('wire_reference', 'Show Curve Deform Reference Copy', 'SHOW', 'ShowBaseWire',
         'Show and select a non-rendering copy of the original control curve.'),
        ('wire_reset', 'Reset Curve Deform on a New Copy…', 'RESET', 'ResetWire',
         'Retarget to a new rest curve. Existing curves are not edited.'),
        ('wire_detach', 'Detach Curve Deform Target…', 'REMOVE', 'RemoveWire',
         'Keep the modifier and curves. Clear only the registered target.')):
    _specs.append(op('deform.' + _id, _label, 'Deform', 'object.axismeld_wire_rest',
                     kwargs={'action': _action}, requires='mesh', invoke=True, replayable=False,
                     maya=(_rtc,), section=('Wire',),
                     difference=_hint + ' This session only. Use a single local Curve modifier created with '
                     'Deform Along Selected Curve and a static open 3D Poly or NURBS curve.',
                     source='scripts/modules/axismeld/wire_rest.py'))

for _suffix, _label, _rtc, _hint in (
        ('add', 'Add Serial Surface Deform Layer…', 'AddWrapInfluence',
         'Bind one additional driver after the original Surface Deform.'),
        ('remove', 'Unbind Additional Surface Deform Layer…', 'RemoveWrapInfluence',
         'Unbind only the added layer. Keep both modifiers and targets.')):
    _specs.append(op('deform.wrap_' + _suffix + '_influence', _label, 'Deform', 'object.axismeld_wrap_influence',
                     kwargs={'remove': _suffix == 'remove'}, requires='two_mesh', invoke=True,
                     replayable=False, maya=(_rtc,), section=('Wrap',),
                     difference=_hint + ' Select the active driven mesh and one driver. Session only. '
                     'Serial Blender modifiers do not blend Maya influence weights.',
                     source='scripts/modules/axismeld/wrap_influences.py'))

for _suffix, _label, _rtc, _hint in (
        ('break', 'Break Midpoint Tangent on a Copy…', 'BreakTangent',
         'Split a single cubic span at its midpoint without changing the surface shape.'),
        ('smooth', 'Restore Midpoint Tangent on a Copy…', 'SmoothTangent',
         'Remove a triple midpoint knot only if the original cubic span can be recovered.')):
    _specs.append(op('surface.' + _suffix + '_tangent', _label, 'Surfaces',
                     'curve.axismeld_surface_tangent_edit_options', section=('Surface Editing',),
                     kwargs={'smooth': _suffix == 'smooth'}, requires='object', invoke=True,
                     replayable=False, maya=(_rtc,),
                     difference=_hint + ' One clamped NURBS patch with equal weights along the chosen direction.',
                     source='source/blender/editors/curve/curve_surface_copy.cc'))

_specs.append(op('deform.shrinkwrap_inner', 'Project a Copy Toward Inner Object…', 'Deform',
                 'object.axismeld_inner_shrinkwrap', kwargs={'action': 'CREATE'}, requires='mesh',
                 invoke=True, replayable=False, maya=('SetShrinkWrapInnerObject',),
                 section=('ShrinkWrap',),
                 difference='Select a matching inner mesh and an active outer mesh with one Shrinkwrap '
                            'modifier. Make a zero-offset wire copy with live rays and render disabled.',
                 source='scripts/modules/axismeld/inner_shrinkwrap.py'))
_specs.append(op('deform.shrinkwrap_inner_clear', 'Disable Inner Projection…', 'Deform',
                 'object.axismeld_inner_shrinkwrap', kwargs={'action': 'DISABLE'}, requires='mesh',
                 invoke=True, replayable=False, maya=('RemoveShrinkWrapInnerObject',),
                 section=('ShrinkWrap',),
                 difference='Disable the modifier on this session’s projection copy. Nodes and '
                            'object links stay intact. Re-enable in the modifier panel.',
                 source='scripts/modules/axismeld/inner_shrinkwrap.py'))

_specs.append(op('deform.wire_parent', 'Group Control Curve and Reference Copy…', 'Deform',
                 'object.axismeld_wire_controls', kwargs={'action': 'GROUP'}, requires='mesh',
                 invoke=True, replayable=False, maya=('ParentBaseWire',), section=('Wire',),
                 difference='Use Show Curve Deform Reference Copy first. Group the two independent '
                            'curves under a new Empty. Only the control curve drives the original mesh.',
                 source='scripts/modules/axismeld/wire_controls.py'))

_specs.append(op('surface.evaluate_stitch', 'Stitch Shape Keys on Selected Copies', 'Modify',
                 'object.axismeld_stitch_evaluation', requires='selection', section=('Nodes', 'Evaluate Nodes'),
                 invoke=True, replayable=False, maya=('EnableGlobalStitch',),
                 difference='Toggle a stored stitch shape on selected batch copies. Affects viewport and '
                            'render. No dynamic link to the original surfaces.',
                 source='scripts/modules/axismeld/stitch_evaluation.py'))

for _suffix, _row, _rtc, _action, _label in (
        ('parent', 'parent_base_wire', 'ParentBaseWire', 'GROUP', 'Choose Wire Pair to Group…'),
        ('detach', 'remove', 'RemoveWire', 'REMOVE', 'Choose Wire Binding to Detach…'),
        ('reset', 'reset', 'ResetWire', 'RESET', 'Choose Wire Binding to Reset on a Copy…')):
    _body = 'deform.wire_' + _suffix
    CURVE_OPTIONS[_body + '.options'] = (_body, 'maya.modeling.deform.wire_10bc1ffd33_1.' + _row, _rtc)
    _specs.append(op(_body + '.options', _label, 'Deform', 'object.axismeld_wire_choice',
                     kwargs={'action': _action}, requires='mesh', invoke=True, replayable=False,
                     maya=(_rtc + 'Options',), section=('Wire',),
                     difference='Choose one registered Curve modifier from selected meshes in this session.',
                     source='scripts/modules/axismeld/wire_choice.py'))

CURVE_OPTIONS['deform.wire_holder.options'] = (
    'deform.wire_holder', 'maya.modeling.deform.wire_10bc1ffd33_1.add_holder', 'AddHolder')
for _options in (False, True):
    _specs.append(op('deform.wire_holder' + ('.options' if _options else ''),
                     'Bake Static Curve Protection Mask' + (' Options…' if _options else '…'),
                     'Deform', 'object.axismeld_wire_holder', requires='two_objects', section=('Wire',),
                     invoke=True, replayable=False, maya=('AddHolder' + ('Options' if _options else ''),),
                     difference='Use a separate curve and an active bound mesh. Bake relative distances to '
                                'a new group once. Moving the holder curve does not update the mask.',
                     source='scripts/modules/axismeld/wire_holder.py'))

CURVE_OPTIONS['deform.wire_falloff.options'] = (
    'deform.wire_falloff', 'maya.modeling.deform.wire_10bc1ffd33_1.wire_dropoff_locator', 'WireDropoffLocator')
for _options in (False, True):
    _specs.append(op('deform.wire_falloff' + ('.options' if _options else ''),
                     'Bake Axial Curve Falloff to New Vertex Group' + (' Options…' if _options else '…'),
                     'Deform', 'object.axismeld_wire_controls', kwargs={'action': 'MASK'},
                     requires='mesh', invoke=True, replayable=False, section=('Wire',),
                     maya=('WireDropoffLocator' + ('Options' if _options else ''),),
                     difference='This session only. Bake a static mask for an unmasked Curve modifier '
                                'using deformation bounds. Up to 200000 visible vertices. No live locator.',
                     source='scripts/modules/axismeld/wire_controls.py'))


SPECS = tuple(replace(spec, classification='adapted' if spec.maya else 'blender') for spec in _specs)
