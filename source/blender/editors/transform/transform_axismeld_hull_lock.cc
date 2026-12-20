/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <algorithm>
#include <cfloat>
#include <cmath>

#include "MEM_guardedalloc.h"

#include "BLI_array.hh"
#include "BLI_map.hh"
#include "BLI_math_vector.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_string.hh"

#include "DNA_curve_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_userdef_types.h"

#include "BKE_context.hh"
#include "BKE_curve.hh"
#include "BKE_idprop.hh"
#include "BKE_lib_id.hh"
#include "BKE_library.hh"
#include "BKE_report.hh"

#include "ED_curve.hh"
#include "UI_axismeld_dock.hh"

#include "transform.hh"
#include "transform_axismeld_hull_lock.hh"

namespace blender::ed::transform {
namespace {

static double3 point_position(const float *co)
{
  return double3(co[0], co[1], co[2]);
}

static bool movable(const eTfmMode mode)
{
  return ELEM(mode, TFM_TRANSLATION, TFM_ROTATION, TFM_RESIZE, TFM_TRACKBALL);
}

/* Work in object coordinates. A hull consists of the straight segments between CVs.
 * Evaluating the NURBS or its tessellation would measure a different quantity. */
static double hull_length(const Span<double3> points)
{
  double length = 0.0;
  for (int i = 1; i < points.size(); i++) {
    length += math::distance(points[i - 1], points[i]);
  }
  return length;
}

struct HullLock {
  const BPoint *source;
  Array<double3> original;
  Array<double> cumulative;
  Array<bool> pinned;
  Array<double3> proposed;
  Array<double3> shortest;
  Array<double3> output;
  Map<const float *, int> indices;
  bool warned = false;

  explicit HullLock(const Nurb &nu)
      : source(nu.bp),
        original(nu.pntsu),
        cumulative(nu.pntsu),
        pinned(nu.pntsu),
        proposed(nu.pntsu),
        shortest(nu.pntsu),
        output(nu.pntsu)
  {
    for (const int i : original.index_range()) {
      const BPoint &bp = nu.bp[i];
      indices.add_new(bp.vec, i);
      original[i] = point_position(bp.vec);
      pinned[i] = (bp.f1 & SELECT) != 0;
      cumulative[i] = i == 0 ? 0.0 :
                               cumulative[i - 1] + math::distance(original[i - 1], original[i]);
    }
  }

  void restore(Nurb &nu) const
  {
    for (const int i : original.index_range()) {
      copy_v3_v3(nu.bp[i].vec, float3(original[i]));
    }
  }

  void read_proposal(const TransDataContainer &tc)
  {
    /* A previous update may have moved unselected points which have no TransData.
     * Rebuild those from the gesture start. Proportional Editing may reorder data. */
    proposed.as_mutable_span().copy_from(original);
    for (const TransData &td : Span(tc.data, tc.data_len)) {
      if (!td.loc || (td.flag & TD_SKIP)) {
        continue;
      }
      const int index = indices.lookup_default(td.loc, -1);
      if (index < 0 || (!pinned[index] && (index == 0 || td.factor == 0.0f))) {
        continue;
      }
      proposed[index] = point_position(td.loc);
    }
  }

  double minimum_hull()
  {
    /* The first point stays where requested (the original if unselected). The
     * shortest path between consecutive selected CVs is the straight chord.
     * Preserve original spacing along each chord, including repeated points. */
    int first = 0;
    shortest[0] = proposed[0];
    double minimum = 0.0;
    for (int i = 1; i < original.size(); i++) {
      if (!pinned[i]) {
        continue;
      }
      const double length = cumulative[i] - cumulative[first];
      const double3 offset = proposed[i] - proposed[first];
      minimum += math::length(offset);
      for (int j = first + 1; j < i; j++) {
        const double factor = length > 0.0 ? (cumulative[j] - cumulative[first]) / length :
                                             double(j - first) / double(i - first);
        shortest[j] = proposed[first] + offset * factor;
      }
      shortest[i] = proposed[i];
      first = i;
    }
    for (int i = first + 1; i < original.size(); i++) {
      shortest[i] = proposed[first];
    }
    return minimum;
  }

  double interpolate(const double factor)
  {
    for (const int i : output.index_range()) {
      output[i] = shortest[i] + (proposed[i] - shortest[i]) * factor;
    }
    return hull_length(output);
  }

  bool solve()
  {
    const double target = cumulative.last();
    const double length = hull_length(proposed);
    if (!std::isfinite(length)) {
      return false;
    }
    const double tolerance = target * 1.0e-8;
    if (std::abs(length - target) <= tolerance) {
      output.as_mutable_span().copy_from(proposed);
      return true;
    }
    const double minimum = minimum_hull();
    if (minimum <= target + tolerance && length - minimum > tolerance) {
      /* Each segment contributes the norm of an affine function. Their sum
       * is convex and minimal at zero, hence monotone along this ray.
       * Prefer the requested CV positions whenever they can coexist. */
      double lower = 0.0;
      double upper = 1.0;
      if (length < target) {
        upper = std::min(16.0, (target - minimum) / (length - minimum));
      }
      if (length > target || interpolate(upper) >= target - tolerance) {
        for (int iteration = 0; iteration < 32; iteration++) {
          const double middle = (lower + upper) * 0.5;
          const double current = interpolate(middle);
          if (std::abs(current - target) <= tolerance) {
            return true;
          }
          if (current < target) {
            lower = middle;
          }
          else {
            upper = middle;
          }
        }
        if (std::abs(hull_length(output) - target) <= target * 1.0e-6) {
          return true;
        }
      }
    }
    /* Infeasible anchors, an all-selected scale, or no free shape to expand.
     * Keep the transformed first CV and direction. A zero scale has no direction. */
    const bool collapsed = length <= tolerance;
    const Span<double3> shape = collapsed ? original.as_span() : proposed.as_span();
    const double factor = collapsed ? 1.0 : target / length;
    for (const int i : output.index_range()) {
      output[i] = proposed[0] + (shape[i] - shape[0]) * factor;
    }
    return true;
  }

  bool commit(Nurb &nu)
  {
    /* Quantize the entire result before publishing any coordinates. */
    for (double3 &p : output) {
      if (!(std::abs(p.x) <= FLT_MAX && std::abs(p.y) <= FLT_MAX && std::abs(p.z) <= FLT_MAX)) {
        return false;
      }
      p = double3(float3(p));
    }
    if (std::abs(hull_length(output) - cumulative.last()) > 1.0e-5 * cumulative.last()) {
      return false;
    }
    for (const int i : output.index_range()) {
      copy_v3_v3(nu.bp[i].vec, float3(output[i]));
    }
    return true;
  }
};

static void release_hull_lock(TransInfo *, TransDataContainer *, TransCustomData *custom)
{
  MEM_delete(static_cast<HullLock *>(custom->data));
  custom->data = nullptr;
}

static bool local_data(const ID &id)
{
  return !id.lib && !id.override_library && ID_IS_EDITABLE(&id);
}

}  // namespace

void axismeld_curve_length_begin(bContext *C,
                                 TransInfo &t,
                                 TransDataContainer &tc,
                                 const Curve &cu)
{
  if (!C || !movable(t.mode) || t.data_container_len != 1 || tc.custom.type.data ||
      tc.custom.type.free_cb ||
      !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || tc.obedit->type != OB_CURVES_LEGACY)
  {
    return;
  }
  const IDProperty *prop = IDP_GetPropertyFromGroup_null(cu.id.properties, AXISMELD_LOCK_HULL_LENGTH);
  if ((!prop || prop->type != IDP_BOOLEAN || !IDP_bool_get(prop)) && !axismeld_hull_length_held(C)) {
    return;
  }
  const Object *ob = tc.obedit;
  if (!CTX_wm_window(C) || !screen_maya_layout(CTX_wm_window(C)) || !CTX_wm_region_view3d(C) ||
      CTX_data_edit_object(C) != ob || CTX_data_active_object(C) != ob || !CTX_data_scene(C) ||
      !local_data(CTX_data_scene(C)->id) || !local_data(ob->id) || !local_data(cu.id) ||
      cu.id.us != 1 || cu.key || cu.adt || ob->adt || !ob->modifiers.is_empty())
  {
    return;
  }
  const ListBaseT<Nurb> *nurbs = BKE_curve_editNurbs_get_for_read(&cu);
  const Nurb *nu = nurbs && nurbs->is_single() ? nurbs->first() : nullptr;
  if (!nu || nu->type != CU_NURBS || !nu->bp || nu->pntsv != 1 || nu->pntsu < 2 ||
      nu->pntsu > 4096 || nu->orderu < 2 || nu->orderu > nu->pntsu || nu->hide ||
      (nu->flagu & CU_NURB_CYCLIC))
  {
    return;
  }
  for (const BPoint &bp : Span(nu->bp, nu->pntsu)) {
    if (bp.hide || !std::isfinite(bp.vec[3])) {
      return;
    }
  }
  auto *lock = MEM_new<HullLock>(__func__, *nu);
  if (!std::isfinite(lock->cumulative.last()) || lock->cumulative.last() <= 1.0e-8) {
    MEM_delete(lock);
    return;
  }
  tc.custom.type.data = lock;
  tc.custom.type.free_cb = release_hull_lock;
}

void axismeld_curve_length_update(TransInfo &t, TransDataContainer &tc, Nurb *nu)
{
  if (tc.custom.type.free_cb != release_hull_lock) {
    return;
  }
  HullLock *lock = static_cast<HullLock *>(tc.custom.type.data);
  if (!lock || !nu || nu->bp != lock->source || nu->pntsu != lock->original.size()) {
    return;
  }
  if (t.state == TRANS_CANCEL) {
    lock->restore(*nu);
    return;
  }
  if (!movable(t.mode)) {
    return;
  }
  lock->read_proposal(tc);
  if (!lock->solve() || !lock->commit(*nu)) {
    lock->restore(*nu);
    if (!lock->warned) {
      BKE_report(t.reports, RPT_WARNING, "Control polygon length cannot be preserved at this precision");
      lock->warned = true;
    }
  }
}

}  // namespace blender::ed::transform
