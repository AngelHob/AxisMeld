/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <cmath>

#include "BKE_context.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"
#include "DNA_scene_types.h"
#include "DNA_view3d_types.h"
#include "ED_transform.hh"
#include "ED_view3d.hh"
#include "WM_types.hh"

#include "view3d_axismeld.hh"

namespace blender {

bool axismeld_component_pivot_axes(const bContext *C,
                                   const bool aim,
                                   const eSnapMode hit,
                                   const float origin[3],
                                   const float point[3],
                                   const float normal[3],
                                   const float obmat[4][4],
                                   const float ref[3][3],
                                   const float surface_normal[3],
                                   float r_axes[3][3])
{
  float direction[3];
  int index = 2;
  if (aim) {
    const int selected = ED_transform_axismeld_pivot_axis(C, true);
    index = (selected >= 0 && selected < 3) ? selected : 0;
    sub_v3_v3v3(direction, point, origin);
  }
  else if (hit & SCE_SNAP_TO_EDGE) {
    /* SnapData passes a local edge tangent through the same inverse transpose
     * as a normal. Undo that first, then transform it as a direction. */
    if (!obmat || !normal || !is_finite_v3(normal)) {
      return false;
    }
    const float det = determinant_m4_mat3_array(obmat);
    if (det == 0 || !std::isfinite(det)) {
      return false;
    }
    copy_v3_v3(direction, normal);
    mul_transposed_mat3_m4_v3(obmat, direction);
    mul_mat3_m4_v3(obmat, direction);
    index = 0;
    if (dot_v3v3(direction, ref[0]) < 0.0f) {
      negate_v3(direction);
    }
  }
  else if (normal && (hit & (SCE_SNAP_TO_VERTEX | SCE_SNAP_TO_FACE_MIDPOINT | SCE_SNAP_TO_FACE))) {
    copy_v3_v3(direction, surface_normal ? surface_normal : normal);
  }
  else {
    return false;
  }

  if (!is_finite_v3(direction) || !(normalize_v3(direction) > 1.0e-12f)) {
    return false;
  }
  if (!aim && hit == SCE_SNAP_TO_EDGE && surface_normal) {
    cross_v3_v3v3(r_axes[1], surface_normal, direction);
    if (normalize_v3(r_axes[1]) > 1.0e-6f) {
      copy_v3_v3(r_axes[0], direction);
      cross_v3_v3v3(r_axes[2], direction, r_axes[1]);
      return is_orthonormal_m3(r_axes) && !is_negative_m3(r_axes);
    }
  }
  /* Prefer the remaining axis least parallel to the new direction. A cyclic
   * permutation keeps the basis right-handed even when aiming the Y handle. */
  const int j = (index + 1) % 3;
  const int k = (index + 2) % 3;
  copy_v3_v3(r_axes[index], direction);
  if (std::abs(dot_v3v3(direction, ref[j])) <= std::abs(dot_v3v3(direction, ref[k]))) {
    cross_v3_v3v3(r_axes[k], direction, ref[j]);
    normalize_v3(r_axes[k]);
    cross_v3_v3v3(r_axes[j], r_axes[k], direction);
  }
  else {
    cross_v3_v3v3(r_axes[j], ref[k], direction);
    normalize_v3(r_axes[j]);
    cross_v3_v3v3(r_axes[k], direction, r_axes[j]);
  }
  return is_orthonormal_m3(r_axes) && !is_negative_m3(r_axes);
}

static bool reset_component_axes_poll(bContext *C)
{
  return ED_view3d_axismeld_component_pivot_axes_get(C, nullptr);
}

static wmOperatorStatus reset_component_axes_exec(bContext *C, wmOperator * /*op*/)
{
  return ED_view3d_axismeld_component_pivot_axes_clear(C) ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
}

static bool pin_component_pivot_poll(bContext *C)
{
  return ED_view3d_axismeld_component_pivot_get(C, nullptr) &&
         !ED_view3d_axismeld_component_pivot_pinned(C);
}

static bool unpin_component_pivot_poll(bContext *C)
{
  return ED_view3d_axismeld_component_pivot_pinned(C);
}

static wmOperatorStatus pin_component_pivot_exec(bContext *C, wmOperator * /*op*/)
{
  return ED_view3d_axismeld_component_pivot_pin(C, true) ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
}

static wmOperatorStatus unpin_component_pivot_exec(bContext *C, wmOperator * /*op*/)
{
  return ED_view3d_axismeld_component_pivot_pin(C, false) ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
}

void VIEW3D_OT_axismeld_pin_component_pivot(wmOperatorType *ot)
{
  ot->idname = "VIEW3D_OT_axismeld_pin_component_pivot";
  ot->name = "Pin Component Pivot";
  ot->description = "Keep the world pivot across object and component selections";
  ot->poll = pin_component_pivot_poll;
  ot->exec = pin_component_pivot_exec;
  ot->flag = OPTYPE_INTERNAL;
}

void VIEW3D_OT_axismeld_unpin_component_pivot(wmOperatorType *ot)
{
  ot->idname = "VIEW3D_OT_axismeld_unpin_component_pivot";
  ot->name = "Unpin Component Pivot";
  ot->description = "Let the pivot follow the current selection and reset on selection changes";
  ot->poll = unpin_component_pivot_poll;
  ot->exec = unpin_component_pivot_exec;
  ot->flag = OPTYPE_INTERNAL;
}

void VIEW3D_OT_axismeld_reset_component_axes(wmOperatorType *ot)
{
  ot->idname = "VIEW3D_OT_axismeld_reset_component_axes";
  ot->name = "Reset Component Pivot Orientation";
  ot->description = "Restore the tool axes and keep the current component pivot position";
  ot->poll = reset_component_axes_poll;
  ot->exec = reset_component_axes_exec;
  ot->flag = OPTYPE_INTERNAL;
}

}  // namespace blender
