/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <algorithm>
#include <cmath>

#include "MEM_guardedalloc.h"

#include "DNA_collection_types.h"
#include "DNA_curve_types.h"
#include "DNA_layer_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_userdef_types.h"
#include "DNA_view3d_types.h"

#include "BLI_array.hh"
#include "BLI_listbase.hh"
#include "BLI_math_solvers.hh"
#include "BLI_vector.hh"
#include "BLI_math_vector.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_rect.hh"
#include "BLI_string.hh"

#include "BKE_collection.hh"
#include "BKE_context.hh"
#include "BKE_curve.hh"
#include "BKE_curves.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_main.hh"
#include "BKE_object.hh"
#include "BKE_report.hh"
#include "BKE_screen.hh"

#include "DEG_depsgraph.hh"

#include "ED_axismeld_point_history.hh"
#include "ED_axismeld_snap_keys.hh"
#include "ED_object.hh"
#include "ED_screen.hh"
#include "ED_space_api.hh"
#include "ED_transform_snap_object_context.hh"
#include "ED_view3d.hh"

#include "GPU_immediate.hh"
#include "GPU_state.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"

#include "UI_axismeld_dock.hh"

#include "WM_api.hh"
#include "WM_event_types.hh"
#include "WM_tool_handoff.hh"
#include "WM_types.hh"

#include "curve_intern.hh"

namespace blender {
namespace {

constexpr float arc_pi = 3.14159265358979323846f;
constexpr int arc_samples = 96;

struct CircularArc {
  float3 center, radial, tangent;
  float sweep;

  float3 offset(const float angle) const
  {
    return radial * std::cos(angle) + tangent * std::sin(angle);
  }
};

struct CurveStroke {
  ARegion *region = nullptr;
  ARegionType *type = nullptr;
  void *draw = nullptr;
  unsigned int collection_uid, scene_uid;
  ViewLayer *layer = nullptr;
  float3 normal;
  float4 plane;
  Vector<float3, 4> points;
  float3 hover = float3(0);
  /* Arcs require exactly two or three points. EP is open-ended. */
  int required = 0;
  int minimum_spans = 1;
  int resolution_u = 12;
  bool ep() const
  {
    return required == 0;
  }
  int limit() const
  {
    return ep() ? 512 : required;
  }
  int count() const
  {
    return int(points.size());
  }
  int drag = -1;
  float center_offset = 0;
  bool flipped = false;
  bool hovering = false;
  bool maya = false;
  bool snapped = false;
  float2 last_mouse = float2(0);
  ed::transform::AxisMeldSnapKeys keys{};
};

/* Keep history out of the temporary CurveStroke copies used to validate and draw arcs. */
struct StrokeSession : CurveStroke {
  struct Edit {
    int point_count = 0;
    int index = -1; /* -1 for arc controls, point_count for a removed endpoint. */
    float3 point = float3(0);
    float offset = 0;
    bool flip = false;
  };

  Vector<Edit> adjustments;
  Vector<Edit> redo;
  Edit pending;
  float4 first_plane = float4(0);

  Edit snapshot(const int index) const
  {
    return {count(), index, index >= 0 ? points[index] : float3(0), center_offset, flipped};
  }

  void remember(const Edit &edit)
  {
    if (adjustments.size() == 128) {
      adjustments.remove(0);
    }
    adjustments.append(edit);
  }

  void end_drag()
  {
    if (pending.point_count != 0) {
      const Edit now = snapshot(pending.index);
      if (now.point != pending.point || now.offset != pending.offset) {
        remember(pending);
        redo.clear();
      }
      pending = {};
    }
    drag = -1;
  }

  void after_press(const int previous_count, const bool previous_flip)
  {
    if (count() > previous_count) {
      /* Dragging a newly placed point remains part of the placement. */
      redo.clear();
    }
    else if (flipped != previous_flip) {
      Edit edit = snapshot(-1);
      edit.flip = previous_flip;
      remember(edit);
      redo.clear();
    }
    else if (drag >= 0) {
      pending = snapshot(drag < count() ? drag : -1);
    }
  }

  void restore(const Edit &edit)
  {
    if (edit.index >= 0) {
      points[edit.index] = edit.point;
    }
    center_offset = edit.offset;
    flipped = edit.flip;
  }

  void undo_step(const bool allow_adjustment)
  {
    if (allow_adjustment && !adjustments.is_empty() && adjustments.last().point_count == count()) {
      const Edit edit = adjustments.pop_last();
      redo.append(snapshot(edit.index));
      restore(edit);
    }
    else {
      /* Explicit point removal keeps edits to the remaining points, but invalidates
       * adjustments dependent on the old endpoint count. */
      while (!adjustments.is_empty() && adjustments.last().point_count == count()) {
        adjustments.remove_last();
      }
      if (count() == 1) {
        first_plane = plane;
      }
      redo.append(Edit{count() - 1, count() - 1, points.last(), center_offset, flipped});
      points.remove_last();
      center_offset = 0;
      flipped = false;
    }
    hovering = snapped = false;
  }

  void redo_step()
  {
    if (redo.is_empty() || redo.last().point_count != count()) {
      return;
    }
    const Edit edit = redo.pop_last();
    if (edit.index == count()) {
      if (points.is_empty()) {
        plane = first_plane;
        normal = plane.xyz();
      }
      points.append(edit.point);
    }
    else {
      remember(snapshot(edit.index));
    }
    restore(edit);
    hovering = snapped = false;
  }
};

static bool stroke_poll(bContext *C)
{
  if (!ED_operator_objectmode_with_view3d_poll_msg(C) || !ED_operator_scene_editable(C)) {
    return false;
  }
  const View3D *view = CTX_wm_view3d(C);
  const ARegion *region = CTX_wm_region(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  Scene *scene = CTX_data_scene(C);
  if (!view || !region || region->regiontype != RGN_TYPE_WINDOW || !CTX_wm_region_view3d(C) ||
      view->localvd || (view->flag & V3D_LOCAL_COLLECTIONS) ||
      ((view->object_type_exclude_viewport | view->object_type_exclude_select) &
       (1 << OB_CURVES_LEGACY)) ||
      !scene || !layer || !BKE_view_layer_synced_ensure(*CTX_data_main(C), scene, layer))
  {
    return false;
  }
  LayerCollection *lc = BKE_layer_collection_get_active(layer);
  return lc && lc == CTX_data_layer_collection(C) && lc->collection &&
         lc->collection == CTX_data_collection(C) && !ID_IS_OVERRIDE_LIBRARY(lc->collection) &&
         BKE_collection_is_content_editable(lc->collection) &&
         (lc->collection == scene->master_collection ||
          (lc->runtime_flag & LAYER_COLLECTION_VISIBLE_VIEW_LAYER)) &&
         !(lc->collection->flag & (COLLECTION_HIDE_SELECT | COLLECTION_HIDE_VIEWPORT));
}

static bool arc_geometry(const CurveStroke &state, CircularArc &arc)
{
  if (state.ep() || state.count() != state.required) {
    return false;
  }
  const float3 first = state.points[0];
  const float3 chord = state.points[state.count() - 1] - first;
  const float length = math::length(chord);
  if (!(length > 1e-6f && length < 1e8f)) {
    return false;
  }
  const float3 along = chord / length;
  const float3 left = math::cross(state.normal, along);
  const float half = length * 0.5f;
  float height = state.center_offset;
  bool complement = state.flipped;
  if (state.required == 3) {
    const float3 middle = state.points[1] - first;
    const float x = math::dot(middle, along);
    const float y = math::dot(middle, left);
    if (!(std::abs(y) > length * 1e-5f)) {
      return false;
    }
    height = (x * (x - length) + y * y) / (2 * y);
    /* A positive sweep travels on the right-hand side of the directed chord. */
    complement = y > 0;
  }
  if (!(std::abs(height) <= length * 1000.0f)) {
    return false;
  }
  arc.center = first + chord * 0.5f + left * height;
  arc.radial = first - arc.center;
  arc.tangent = math::cross(state.normal, arc.radial);
  arc.sweep = 2 * std::atan2(half, height) - (complement ? 2 * arc_pi : 0);
  const float radius = math::length(arc.radial);
  return radius > 0 && radius < 1e8f && std::abs(arc.sweep) > 1e-5f &&
         math::length(arc.offset(arc.sweep) - arc.radial - chord) <= length * 0.001f;
}

static Nurb *arc_spline(const CurveStroke &state, const CircularArc &arc)
{
  const int automatic = std::clamp(int(std::ceil(std::abs(arc.sweep) / (arc_pi / 2))), 1, 4);
  const int spans = std::max(automatic, state.minimum_spans);
  const float step = arc.sweep / (2 * spans);
  Nurb *nu = MEM_new<Nurb>(__func__);
  nu->type = CU_NURBS;
  nu->flagu = CU_NURB_ENDPOINT | CU_NURB_BEZIER;
  nu->orderu = 3;
  nu->orderv = 1;
  nu->pntsu = 2 * spans + 1;
  nu->pntsv = 1;
  nu->resolu = state.resolution_u;
  nu->resolv = 1;
  nu->bp = MEM_new_array_zeroed<BPoint>(nu->pntsu, __func__);
  for (int i = 0; i < nu->pntsu; i++) {
    BPoint &bp = nu->bp[i];
    /* Tangent intersections have weight cos(half the span angle). */
    const float w = (i & 1) ? std::cos(step) : 1.0f;
    const float3 co = i == 2 * spans ? state.points[state.count() - 1] - arc.center :
                                      arc.offset(i * step) / w;
    copy_v3_v3(bp.vec, co);
    bp.vec[3] = w;
    bp.weight = bp.radius = 1;
    bp.f1 = SELECT;
  }
  BKE_nurb_knot_calc_u(nu);
  if (!nu->knotsu || !BKE_nurb_check_valid_u(nu)) {
    BKE_nurb_free(nu);
    return nullptr;
  }
  return nu;
}

/* One third of the natural cubic derivatives gives the two handle offsets on
 * either side of every edit point. The uniform system has natural ends and
 * continuity of the second derivative at every interior point. */
static Vector<float3> ep_controls(const Span<float3> points)
{
  const int n = int(points.size());
  if (n < 2) {
    return {};
  }
  for (int i = 1; i < n; i++) {
    const float gap = math::distance(points[i], points[i - 1]);
    if (!(gap > 1e-6f && gap < 1e8f)) {
      return {};
    }
  }
  Array<float, 32> off(n, 1.0f);
  Array<float, 32> diag(n, 4.0f);
  diag[0] = diag[n - 1] = 2.0f;
  Array<float, 32> rhs(n);
  Array<float3, 32> handle(n);
  for (int axis = 0; axis < 3; axis++) {
    for (int i = 0; i < n; i++) {
      rhs[i] = points[std::min(i + 1, n - 1)][axis] - points[std::max(i - 1, 0)][axis];
    }
    if (!BLI_tridiagonal_solve(off.data(), diag.data(), off.data(), rhs.data(), rhs.data(), n)) {
      return {};
    }
    for (int i = 0; i < n; i++) {
      handle[i][axis] = rhs[i];
    }
  }
  Vector<float3> controls;
  controls.reserve(3 * n - 2);
  controls.append(points[0]);
  for (int i = 1; i < n; i++) {
    controls.append(points[i - 1] + handle[i - 1]);
    controls.append(points[i] - handle[i]);
    controls.append(points[i]);
  }
  return controls;
}

static Nurb *ep_spline(const Span<float3> controls, const int resolution_u)
{
  Nurb *nu = MEM_new<Nurb>(__func__);
  nu->type = CU_NURBS;
  nu->flagu = CU_NURB_ENDPOINT | CU_NURB_BEZIER;
  nu->orderu = 4;
  nu->orderv = 1;
  nu->pntsu = int(controls.size());
  nu->pntsv = 1;
  nu->resolu = resolution_u;
  nu->resolv = 1;
  nu->bp = MEM_new_array_zeroed<BPoint>(nu->pntsu, __func__);
  for (int i = 0; i < nu->pntsu; i++) {
    BPoint &bp = nu->bp[i];
    const float3 local = controls[i] - controls[0];
    copy_v3_v3(bp.vec, local);
    bp.vec[3] = bp.weight = bp.radius = 1.0f;
    bp.f1 = SELECT;
  }
  BKE_nurb_knot_calc_u(nu);
  if (!nu->knotsu || !BKE_nurb_check_valid_u(nu)) {
    BKE_nurb_free(nu);
    return nullptr;
  }
  return nu;
}

static void ep_draw(const uint pos, const Span<float3> controls)
{
  /* evaluate_segment omits the end, which is the next segment's first sample. */
  constexpr int resolution = 20;
  Array<float3, resolution> line(resolution);
  immUniformColor3f(1.0f, 0.65f, 0.12f);
  immBegin(GPU_PRIM_LINE_STRIP, int((controls.size() - 1) / 3) * resolution + 1);
  for (int i = 0; i + 3 < controls.size(); i += 3) {
    bke::curves::bezier::evaluate_segment<float3>(
        controls[i], controls[i + 1], controls[i + 2], controls[i + 3], line.as_mutable_span());
    for (const float3 &point : line) {
      immVertex3fv(pos, point);
    }
  }
  immVertex3fv(pos, controls.last());
  immEnd();
}

static bool arc_project(const ARegion *region, const float3 &point, float2 &screen)
{
  return ED_view3d_project_float_global(
             region, point, screen, eV3DProjTest(V3D_PROJ_TEST_CLIP_NEAR | V3D_PROJ_TEST_CLIP_FAR)) ==
         V3D_PROJ_RET_OK;
}

static bool arc_near(const ARegion *region, const float2 &mouse, const float3 &point)
{
  float2 screen;
  return arc_project(region, point, screen) && math::distance(mouse, screen) <= 9.0f;
}

static bool arc_hit(const ARegion *region, const float2 &mouse, const CircularArc &arc)
{
  float2 first;
  bool visible = arc_project(region, arc.center + arc.radial, first);
  for (int i = 1; i <= arc_samples; i++) {
    float2 last;
    const bool next = arc_project(
        region, arc.center + arc.offset(arc.sweep * i / arc_samples), last);
    if (visible && next) {
      const float2 segment = last - first;
      const float t = math::dot(mouse - first, segment) /
                      std::max(1e-8f, math::dot(segment, segment));
      if (math::distance(mouse, first + segment * std::clamp(t, 0.0f, 1.0f)) < 7) {
        return true;
      }
    }
    if (next) {
      first = last;
    }
    visible = next;
  }
  return false;
}

static void stroke_draw(const bContext *C, ARegion *region, void *arg)
{
  const CurveStroke &state = *static_cast<CurveStroke *>(arg);
  if (state.region != region || (!state.count() && !(state.hovering && state.snapped)) ||
      CTX_data_view_layer(C) != state.layer ||
      !CTX_data_scene(C) || CTX_data_scene(C)->id.session_uid != state.scene_uid)
  {
    return;
  }
  const auto *rv3d = static_cast<const RegionView3D *>(region->regiondata);
  if (!rv3d) {
    return;
  }
  CurveStroke preview = state;
  if (state.hovering && state.count() < state.limit()) {
    preview.points.append(state.hover);
  }
  CircularArc arc;
  const bool valid = arc_geometry(preview, arc);
  const Vector<float3> controls = preview.ep() ? ep_controls(preview.points) : Vector<float3>();
  GPUVertFormat *format = immVertexFormat();
  const uint pos = GPU_vertformat_attr_add(format, "pos", gpu::VertAttrType::SFLOAT_32_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  if (!controls.is_empty()) {
    ep_draw(pos, controls);
  }
  else if (valid) {
    immUniformColor3f(1.0f, 0.65f, 0.12f);
    immBegin(GPU_PRIM_LINE_STRIP, arc_samples + 1);
    for (int i = 0; i <= arc_samples; i++) {
      const float3 co = arc.center + arc.offset(arc.sweep * i / arc_samples);
      immVertex3fv(pos, co);
    }
    immEnd();
  }
  else if (preview.count() > 1) {
    immUniformColor3f(0.9f, 0.5f, 0.3f);
    immBegin(GPU_PRIM_LINE_STRIP, preview.count());
    for (int i = 0; i < preview.count(); i++) {
      immVertex3fv(pos, preview.points[i]);
    }
    immEnd();
  }

  auto handle = [&](const float3 &point) {
    const float size = 6 * ED_view3d_pixel_size(rv3d, point);
    immBegin(GPU_PRIM_LINES, 4);
    for (int i = 0; i < 2; i++) {
      float3 axis;
      copy_v3_v3(axis, rv3d->viewinv[i]);
      const float3 a = point - axis * size;
      const float3 b = point + axis * size;
      immVertex3fv(pos, a);
      immVertex3fv(pos, b);
    }
    immEnd();
  };
  immUniformColor3f(1.0f, 1.0f, 1.0f);
  for (int i = 0; i < state.count(); i++) {
    handle(state.points[i]);
  }
  if (state.hovering && state.snapped && state.count() < state.limit()) {
    immUniformColor3f(0.2f, 1.0f, 0.45f);
    handle(state.hover);
  }
  if (state.required == 2 && state.count() == 2 && valid) {
    immUniformColor3f(0.25f, 0.9f, 1.0f);
    handle(arc.center);
  }
  immUnbindProgram();
}

static void stroke_cancel(bContext *C, wmOperator *op)
{
  auto *state = static_cast<StrokeSession *>(op->customdata);
  if (state) {
    ED_region_draw_cb_exit(state->type, state->draw);
    if (CTX_wm_region(C) == state->region) {
      ED_region_tag_redraw(state->region);
    }
    MEM_delete(state);
    op->customdata = nullptr;
  }
}

static wmOperatorStatus stroke_invoke(bContext *C, wmOperator *op, const int required)
{
  CurveStroke *state = MEM_new<CurveStroke>(__func__);
  auto *state = MEM_new<StrokeSession>(__func__);
  state->maya = CTX_wm_window(C) && screen_maya_view_interface(CTX_wm_window(C)) &&
                STREQ(U.keyconfigstr, "AxisMeld_Maya_2026");
  if (state->maya) {
    state->keys.fallback = ed::transform::axismeld_view_snap_target(C);
  }
  state->resolution_u = RNA_int_get(op->ptr, "resolution_u");
  if (!state->ep()) {
    state->minimum_spans = RNA_int_get(op->ptr, "minimum_spans");
  }
  state->region = CTX_wm_region(C);
  state->type = state->region->runtime->type;
  state->collection_uid = CTX_data_collection(C)->id.session_uid;
  state->scene_uid = CTX_data_scene(C)->id.session_uid;
  state->layer = CTX_data_view_layer(C);
  state->draw = ED_region_draw_cb_activate(
      state->type, stroke_draw, static_cast<CurveStroke *>(state), REGION_DRAW_POST_VIEW);
  op->customdata = state;
  WM_modal_tool_handoff_set(
      WM_event_add_modal_handler(C, op), [](wmOperator *step, int /*action*/) {
        const auto *live = static_cast<const StrokeSession *>(step->customdata);
        CircularArc arc;
        const bool ready = live && (live->ep() ? !ep_controls(live->points).is_empty() :
                                               arc_geometry(*live, arc));
        return ready ? wmToolHandoff::Confirm : wmToolHandoff::Discard;
      });
  return OPERATOR_RUNNING_MODAL;
}

static wmOperatorStatus stroke_finish(
    bContext *C, wmOperator *op, Nurb *spline, const float3 origin, const char *name)
{
  stroke_cancel(C, op);
  if (!spline) {
    BKE_report(op->reports, RPT_WARNING, "Cannot construct a valid NURBS curve");
    return OPERATOR_CANCELLED;
  }
  Object *obj = ed::object::add_type(
      C, OB_CURVES_LEGACY, name, origin, nullptr, false, 0);
  Curve *curve = id_cast<Curve *>(obj->data);
  curve->flag |= CU_3D;
  curve->resolu = spline->resolu;
  BLI_addtail(&curve->nurb, spline);
  DEG_id_tag_update(&curve->id, ID_RECALC_GEOMETRY);
  DEG_id_tag_update(&obj->id, ID_RECALC_TRANSFORM | ID_RECALC_GEOMETRY);
  WM_event_add_notifier(C, NC_GEOM | ND_DATA, curve);
  return OPERATOR_FINISHED;
}

static void stroke_press(CurveStroke &state, const float2 &mouse, const float3 &point)
{
  state.hovering = false;
  for (int i = 0; i < state.count(); i++) {
    if (arc_near(state.region, mouse, state.points[i])) {
      state.drag = i;
      return;
    }
  }
  if (state.ep()) {
    if (state.count() < state.limit() && (state.points.is_empty() ||
                                       math::distance(state.points.last(), point) > 1e-6f))
    {
      state.points.append(point);
    }
    return;
  }
  if (state.count() < state.required) {
    CurveStroke next = state;
    next.points.append(point);
    CircularArc arc;
    if (next.count() < next.required || arc_geometry(next, arc)) {
      state.points.append(point);
    }
    return;
  }
  CircularArc arc;
  if (state.required == 2 && arc_geometry(state, arc)) {
    if (arc_near(state.region, mouse, arc.center)) {
      state.drag = 2;
    }
    else if (arc_hit(state.region, mouse, arc)) {
      state.flipped = !state.flipped;
    }
  }
}

static void stroke_move(CurveStroke &state, const float3 &point)
{
  if (state.drag < 0) {
    state.hover = point;
    state.hovering = true;
    return;
  }
  if (state.ep()) {
    const int i = state.drag;
    if ((i == 0 || math::distance(point, state.points[i - 1]) > 1e-6f) &&
        (i + 1 == state.count() || math::distance(point, state.points[i + 1]) > 1e-6f))
    {
      state.points[i] = point;
    }
    return;
  }
  CurveStroke next = state;
  if (state.required == 2 && state.drag == 2) {
    const float3 chord = state.points[1] - state.points[0];
    const float3 side = math::cross(state.normal, math::normalize(chord));
    next.center_offset = math::dot(point - state.points[0], side);
  }
  else {
    next.points[state.drag] = point;
  }
  CircularArc arc;
  if (next.count() < next.required || arc_geometry(next, arc)) {
    state = next;
  }
}

using ed::transform::AxisMeldSnapKey;

static AxisMeldSnapKey stroke_key(const wmEventType type, const int modifiers)
{
  if (modifiers & (KM_ALT | KM_CTRL | KM_OSKEY)) {
    return AxisMeldSnapKey::None;
  }
  switch (type) {
    case EVT_XKEY:
      return AxisMeldSnapKey::Grid;
    case EVT_CKEY:
      return (modifiers & KM_SHIFT) ? AxisMeldSnapKey::None : AxisMeldSnapKey::Curve;
    case EVT_VKEY:
      return AxisMeldSnapKey::Vertex;
    default:
      return AxisMeldSnapKey::None;
  }
}

static bool stroke_snap_event(CurveStroke &state, const wmEvent *event)
{
  if (!state.maya) {
    return false;
  }
  if (event->val == KM_RELEASE) {
    /* A modifier pressed afterwards must not strand a held key. */
    return state.keys.release(stroke_key(event->type, 0));
  }
  return event->val == KM_PRESS && !(event->flag & WM_EVENT_IS_REPEAT) &&
         state.keys.press(stroke_key(event->type, event->modifier));
}

static bool stroke_snap_point(bContext *C,
                              const CurveStroke &state,
                              const float2 &mouse,
                              float3 &point)
{
  const AxisMeldSnapKey key = state.keys.active();
  float3 hit;
  float2 screen;
  if (key == AxisMeldSnapKey::None ||
      !ed::transform::axismeld_snap_draw_point(C, key, mouse, point, hit) ||
      !is_finite_v3(hit) || !arc_project(state.region, hit, screen))
  {
    return false;
  }
  if (state.ep()) {
    point = hit;
    return true;
  }

  /* Preserve the projected target in perspective too. An orthogonal projection
   * onto the original arc plane would shift the point away from the hit. */
  float3 planar;
  if (!ED_view3d_win_to_3d_on_plane(state.region, state.plane, screen, true, planar) ||
      !is_finite_v3(planar) || !arc_project(state.region, planar, screen))
  {
    return false;
  }
  point = planar;
  return true;
}

static void stroke_update(bContext *C, CurveStroke &state, const wmEvent *event, const bool press)
{
  state.hovering = state.snapped = false;
  if (!BLI_rcti_isect_pt_v(&state.region->winrct, event->xy)) {
    return;
  }
  if (!state.count()) {
    if (!press && state.keys.active() == AxisMeldSnapKey::None) {
      return;
    }
    copy_v3_v3(state.normal, CTX_wm_region_view3d(C)->viewinv[2]);
    state.normal = math::normalize(state.normal);
    copy_v3_v3(state.plane, state.normal);
    state.plane.w = -dot_v3v3(state.normal, CTX_data_scene(C)->cursor.location);
  }
  const float2 mouse(float(event->mval[0]), float(event->mval[1]));
  state.last_mouse = mouse;
  float3 point;
  float2 projected;
  if (!ED_view3d_win_to_3d_on_plane(state.region, state.plane, mouse, true, point) ||
      !arc_project(state.region, point, projected))
  {
    return;
  }
  if (state.drag < 0 && state.keys.active() != AxisMeldSnapKey::None) {
    /* Existing handles and the two-point arc flip take priority over a new point. */
    if (state.count() == state.limit()) {
      if (press) {
        stroke_press(state, mouse, point);
      }
      return;
    }
    for (int i = 0; i < state.count(); i++) {
      if (arc_near(state.region, mouse, state.points[i])) {
        if (press) {
          state.drag = i;
        }
        return;
      }
    }
  }
  const bool snapped = stroke_snap_point(C, state, mouse, point);
  if (snapped && state.drag < 0 && state.count() > 0 &&
      math::distance(point, state.points.last()) <= 1e-6f)
  {
    return;
  }
  if (press) {
    const int previous = state.count();
    stroke_press(state, mouse, point);
    if (state.maya && state.count() > previous) {
      state.drag = previous;
    }
    return;
  }
  stroke_move(state, point);
  state.snapped = snapped && state.hovering;
}


static wmOperatorStatus stroke_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  StrokeSession &state = *static_cast<StrokeSession *>(op->customdata);
  if ((event->type == EVT_MODAL_MAP && event->val == WM_TOOL_DISCARD) ||
      (event->type == EVT_ESCKEY && event->val == KM_PRESS) || !stroke_poll(C) ||
      CTX_wm_region(C) != state.region || CTX_data_view_layer(C) != state.layer ||
      CTX_data_scene(C)->id.session_uid != state.scene_uid ||
      CTX_data_collection(C)->id.session_uid != state.collection_uid)
  {
    stroke_cancel(C, op);
    return OPERATOR_CANCELLED;
  }
  const bool history = state.maya && CTX_wm_window(C) &&
                       screen_maya_view_interface(CTX_wm_window(C)) &&
                       STREQ(U.keyconfigstr, "AxisMeld_Maya_2026");
  if (state.maya && !history) {
    state.pending = {};
    state.adjustments.clear();
    state.redo.clear();
  }
  if (history && event->val == KM_PRESS && event->keymodifier == EVENT_NONE &&
      !(event->flag & WM_EVENT_IS_REPEAT) && ed::axismeld_point_redo_event(C, event))
  {
    if (state.drag < 0) {
      state.redo_step();
      ED_region_tag_redraw(state.region);
    }
    return OPERATOR_RUNNING_MODAL;
  }
  const bool changed = stroke_snap_event(state, event);
  if (event->type == WINDEACTIVATE) {
    state.keys.size = 0;
  }
  if (event->type == WINDEACTIVATE || event->type == MIDDLEMOUSE ||
      ISMOUSE_WHEEL(event->type) || ISNDOF(event->type) ||
      ELEM(event->type, MOUSEPAN, MOUSEZOOM, MOUSEROTATE, MOUSESMARTZOOM) ||
      ((event->modifier & KM_ALT) && (ISMOUSE_BUTTON(event->type) || ISMOUSE_MOTION(event->type))))
  {
    state.end_drag();
    state.hovering = false;
    ED_region_tag_redraw(state.region);
    return OPERATOR_PASS_THROUGH;
  }
  if (event->type == LEFTMOUSE && event->val == KM_RELEASE) {
    if (state.maya && state.drag >= 0 &&
        (event->mval[0] != state.last_mouse.x || event->mval[1] != state.last_mouse.y))
    {
      stroke_update(C, state, event, false);
      ED_region_tag_redraw(state.region);
    }
    state.end_drag();
  }
  if (ELEM(event->type, EVT_RETKEY, EVT_PADENTER) && event->val == KM_PRESS) {
    if (state.ep()) {
      const Vector<float3> controls = ep_controls(state.points);
      if (!controls.is_empty()) {
        return stroke_finish(
            C, op, ep_spline(controls, state.resolution_u), controls.first(), "EP Curve");
      }
      BKE_report(op->reports, RPT_WARNING, "Place at least two distinct edit points");
      return OPERATOR_RUNNING_MODAL;
    }
    CircularArc arc;
    if (arc_geometry(state, arc)) {
      return stroke_finish(C, op, arc_spline(state, arc), arc.center, "Circular Arc");
    }
    BKE_report(op->reports, RPT_WARNING, "Place the remaining arc points first");
  }
  else if (event->val == KM_PRESS && event->keymodifier == EVENT_NONE &&
           ((!event->modifier && ELEM(event->type, EVT_BACKSPACEKEY, EVT_DELKEY)) ||
            (event->modifier == KM_CTRL && event->type == EVT_ZKEY)))
  {
    /* Undo only committed clicks. A handle drag may be editing an earlier point or the
     * center of a two-point arc. Never delete another endpoint or invoke scene undo. */
    if ((event->flag & WM_EVENT_IS_REPEAT) || state.drag >= 0 || state.points.is_empty()) {
      return OPERATOR_RUNNING_MODAL;
    }
    if (history) {
      state.undo_step(event->type == EVT_ZKEY);
    }
    else {
      state.points.remove_last();
      state.hovering = state.flipped = false;
      state.center_offset = 0;
    }
    ED_region_tag_redraw(state.region);
  }
  else if ((event->type == LEFTMOUSE && event->val == KM_PRESS) || event->type == MOUSEMOVE ||
           (changed && !(event->modifier & KM_ALT)))
  {
    const bool press = event->type == LEFTMOUSE;
    if (state.maya && !state.keys.size && !changed) {
      /* The key can already be down when the tool receives its first mouse event. */
      state.keys.press(stroke_key(event->keymodifier, event->modifier));
    }
    if (history && press) {
      state.end_drag();
      const int previous_count = state.count();
      const bool previous_flip = state.flipped;
      stroke_update(C, state, event, true);
      state.after_press(previous_count, previous_flip);
    }
    else {
      stroke_update(C, state, event, press);
    }
    ED_region_tag_redraw(state.region);
  }
  return OPERATOR_RUNNING_MODAL;
}

}  // namespace

void CURVE_OT_axismeld_create_arc(wmOperatorType *ot)
{
  ot->name = "Create Circular Arc";
  ot->idname = "CURVE_OT_axismeld_create_arc";
  ot->description = "Place arc points, drag the handles, Backspace/Delete or Ctrl-Z to undo a "
                    "point, Enter to create a NURBS arc";
  ot->poll = stroke_poll;
  ot->invoke = [](bContext *C, wmOperator *op, const wmEvent *) {
    return stroke_invoke(C, op, RNA_boolean_get(op->ptr, "three_points") ? 3 : 2);
  };
  ot->modal = stroke_modal;
  ot->cancel = stroke_cancel;
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO;
  RNA_def_boolean(ot->srna, "three_points", true, "Three Points", "Place a point on the arc between the endpoints");
  RNA_def_property_flag(
      RNA_def_int(ot->srna, "resolution_u", 16, 1, 64, "Resolution U", "", 1, 64), PROP_SKIP_SAVE);
  RNA_def_property_flag(RNA_def_int(ot->srna,
                                    "minimum_spans",
                                    1,
                                    1,
                                    32,
                                    "Minimum Arc Spans",
                                    "Use more spans as needed to keep each within 90 degrees",
                                    1,
                                    32),
                        PROP_SKIP_SAVE);
}

void CURVE_OT_axismeld_create_ep(wmOperatorType *ot)
{
  ot->name = "EP Curve Tool";
  ot->idname = "CURVE_OT_axismeld_create_ep";
  ot->description = "Click or drag edit points, Backspace/Delete or Ctrl-Z to undo a point, "
                    "Enter to create an interpolating cubic NURBS curve";
  ot->poll = stroke_poll;
  ot->invoke = [](bContext *C, wmOperator *op, const wmEvent *) {
    return stroke_invoke(C, op, 0);
  };
  RNA_def_property_flag(
      RNA_def_int(ot->srna, "resolution_u", 12, 1, 64, "Resolution U", "", 1, 64), PROP_SKIP_SAVE);
  ot->modal = stroke_modal;
  ot->cancel = stroke_cancel;
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO;
}

}  // namespace blender
