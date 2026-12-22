/* SPDX-FileCopyrightText: 2001-2002 NaN Holding BV. All rights reserved.
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edtransform
 */

#include <algorithm>
#include <bit>
#include <vector>
#include <cmath>
#include <cstdlib>
#include <cstring>

#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_global.hh"
#include "BKE_layer.hh"
#include "BKE_main.hh"
#include "BKE_material.hh"

#include "DEG_depsgraph_query.hh"

#include "DNA_material_types.h"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_space_types.h"
#include "DNA_userdef_types.h"
#include "DNA_view3d_types.h"

#include "DNA_windowmanager_types.h"

#include "GPU_immediate.hh"
#include "GPU_matrix.hh"
#include "GPU_state.hh"

#include "BLI_listbase.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_rotation_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_rect.hh"
#include "BLI_set.hh"
#include "BLI_string.hh"
#include "BLI_string_utf8.hh"
#include "BLI_utildefines.hh"

#include "BLT_translation.hh"

#include "ED_axismeld_isolate.hh"
#include "ED_transform.hh"
#include "ED_view3d.hh"
#include "UI_axismeld_dock.hh"
#include "UI_resources.hh"
#include "WM_api.hh"

#include "bmesh.hh"

#include "transform.hh"
#include "transform_axismeld_soft_global.hh"
#include "transform_convert.hh"
#include "transform_gizmo.hh"
#include "transform_orientations.hh"
#include "transform_snap.hh"

/* Own include. */
#include "transform_constraints.hh"

namespace blender::ed::transform {

static void drawObjectConstraint(TransInfo *t);

/* -------------------------------------------------------------------- */
/** \name Internal Utilities
 * \{ */

static void projection_matrix_calc(const TransInfo *t, float r_pmtx[3][3])
{
  unit_m3(r_pmtx);

  if (!(t->con.mode & CON_AXIS0)) {
    zero_v3(r_pmtx[0]);
  }

  if (!(t->con.mode & CON_AXIS1)) {
    zero_v3(r_pmtx[1]);
  }

  if (!(t->con.mode & CON_AXIS2)) {
    zero_v3(r_pmtx[2]);
  }

  float mat[3][3];
  mul_m3_m3m3(mat, r_pmtx, t->spacemtx_inv);
  mul_m3_m3m3(r_pmtx, t->spacemtx, mat);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Constraints
 * \{ */

#define CONSTRAIN_EPSILON 0.0001f

static void constraint_plane_normal_calc(const TransInfo *t, float r_plane_no[3])
{
  const float *constraint_vector[2];
  int n = 0;
  for (int i = 0; i < 3; i++) {
    if (t->con.mode & (CON_AXIS0 << i)) {
      constraint_vector[n++] = t->spacemtx[i];
      if (n == 2) {
        break;
      }
    }
  }
  BLI_assert(n == 2);

  cross_v3_v3v3(r_plane_no, constraint_vector[0], constraint_vector[1]);
  normalize_v3(r_plane_no);
}

void constraintNumInput(TransInfo *t, float vec[3])
{
  int mode = t->con.mode;
  if (mode & CON_APPLY) {
    float nval = (t->flag & T_NULL_ONE) ? 1.0f : 0.0f;

    const int dims = getConstraintSpaceDimension(t);
    if (dims == 2) {
      int axis = mode & (CON_AXIS0 | CON_AXIS1 | CON_AXIS2);
      if (axis == (CON_AXIS0 | CON_AXIS1)) {
        // vec[0] = vec[0]; /* Same. */
        // vec[1] = vec[1]; /* Same. */
        vec[2] = nval;
      }
      else if (axis == (CON_AXIS1 | CON_AXIS2)) {
        vec[2] = vec[1];
        vec[1] = vec[0];
        vec[0] = nval;
      }
      else if (axis == (CON_AXIS0 | CON_AXIS2)) {
        // vec[0] = vec[0]; /* Same. */
        vec[2] = vec[1];
        vec[1] = nval;
      }
    }
    else if (dims == 1) {
      if (mode & CON_AXIS0) {
        // vec[0] = vec[0]; /* Same. */
        vec[1] = nval;
        vec[2] = nval;
      }
      else if (mode & CON_AXIS1) {
        vec[1] = vec[0];
        vec[0] = nval;
        vec[2] = nval;
      }
      else if (mode & CON_AXIS2) {
        vec[2] = vec[0];
        vec[0] = nval;
        vec[1] = nval;
      }
    }
  }
}

static void viewAxisCorrectCenter(const TransInfo *t, float t_con_center[3])
{
  if (t->spacetype == SPACE_VIEW3D) {
    // View3D *v3d = t->area->spacedata.first;
    const float min_dist = 1.0f; /* `v3d->clip_start`. */
    float dir[3];
    float l;

    sub_v3_v3v3(dir, t_con_center, t->viewinv[3]);
    if (dot_v3v3(dir, t->viewinv[2]) < 0.0f) {
      negate_v3(dir);
    }
    project_v3_v3v3(dir, dir, t->viewinv[2]);

    l = len_v3(dir);

    if (l < min_dist) {
      float diff[3];
      normalize_v3_v3_length(diff, t->viewinv[2], min_dist - l);
      sub_v3_v3(t_con_center, diff);
    }
  }
}

/**
 * Axis calculation taking the view into account, correcting view-aligned axis.
 */
static void axisProjection(const TransInfo *t,
                           const float axis[3],
                           const float in[3],
                           float out[3])
{
  float vec[3], factor, angle;
  float t_con_center[3];

  if (is_zero_v3(in)) {
    return;
  }

  copy_v3_v3(t_con_center, t->center_global);

  /* Checks for center being too close to the view center. */
  viewAxisCorrectCenter(t, t_con_center);

  angle = fabsf(angle_v3v3(axis, t->viewinv[2]));
  if (angle > float(M_PI_2)) {
    angle = float(M_PI) - angle;
  }

  /* For when view is parallel to constraint... will cause NaNs otherwise
   * So we take vertical motion in 3D space and apply it to the
   * constraint axis. Nice for camera grab + MMB. */
  if (angle < DEG2RADF(5.0f)) {
    project_v3_v3v3(vec, in, t->viewinv[1]);
    factor = dot_v3v3(t->viewinv[1], vec) * 2.0f;
    /* Since camera distance is quite relative, use quadratic relationship.
     * holding shift can compensate. */
    if (factor < 0.0f) {
      factor *= -factor;
    }
    else {
      factor *= factor;
    }

    /* -factor makes move down going backwards. */
    normalize_v3_v3_length(out, axis, -factor);
  }
  else {
    float v[3];
    float norm[3], norm_center[3];
    float plane[3];

    view_vector_calc(t, t_con_center, norm_center);
    cross_v3_v3v3(plane, norm_center, axis);

    project_v3_v3v3(vec, in, plane);
    sub_v3_v3v3(vec, in, vec);

    add_v3_v3v3(v, vec, t_con_center);
    view_vector_calc(t, v, norm);

    /* Give arbitrary large value if projection is impossible. */
    factor = dot_v3v3(axis, norm);
    if (1.0f - fabsf(factor) < 0.0002f) {
      copy_v3_v3(out, axis);
      if (factor > 0) {
        mul_v3_fl(out, 1000000000.0f);
      }
      else {
        mul_v3_fl(out, -1000000000.0f);
      }
    }
    else {
      /* Use ray-ray intersection instead of line-line because this gave
       * precision issues adding small values to large numbers. */
      float mul;
      if (isect_ray_ray_v3(t_con_center, axis, v, norm, &mul, nullptr)) {
        mul_v3_v3fl(out, axis, mul);
      }
      else {
        /* In practice this should never fail. */
        BLI_assert(0);
      }

      /* Possible some values become nan when viewpoint and object are both zero. */
      if (!isfinite(out[0])) {
        out[0] = 0.0f;
      }
      if (!isfinite(out[1])) {
        out[1] = 0.0f;
      }
      if (!isfinite(out[2])) {
        out[2] = 0.0f;
      }
    }
  }
}

/**
 * Snap to the intersection between the edge direction and the constraint plane.
 */
static void constraint_snap_plane_to_edge(const TransInfo *t,
                                          const float plane_no[3],
                                          float r_out[3])
{
  float lambda;
  const float *edge_snap_point = t->tsnap.snap_target;
  const float *edge_dir = t->tsnap.snapNormal;
  bool is_aligned = fabsf(dot_v3v3(edge_dir, plane_no)) < CONSTRAIN_EPSILON;
  if (!is_aligned && isect_ray_plane_v3_factor(
                         edge_snap_point, edge_dir, t->tsnap.snap_source, plane_no, &lambda))
  {
    madd_v3_v3v3fl(r_out, edge_snap_point, edge_dir, lambda);
    sub_v3_v3(r_out, t->tsnap.snap_source);
  }
}

static void UNUSED_FUNCTION(constraint_snap_plane_to_face(const TransInfo *t,
                                                          const float plane[4],
                                                          float r_out[3]))
{
  float face_plane[4], isect_orig[3], isect_dir[3];
  const float *face_snap_point = t->tsnap.snap_target;
  const float *face_normal = t->tsnap.snapNormal;
  plane_from_point_normal_v3(face_plane, face_snap_point, face_normal);
  bool is_aligned = fabsf(dot_v3v3(plane, face_plane)) > (1.0f - CONSTRAIN_EPSILON);
  if (!is_aligned && isect_plane_plane_v3(plane, face_plane, isect_orig, isect_dir)) {
    closest_to_ray_v3(r_out, face_snap_point, isect_orig, isect_dir);
    sub_v3_v3(r_out, t->tsnap.snap_source);
  }
}

void transform_constraint_snap_axis_to_edge(const TransInfo *t,
                                            const float axis[3],
                                            float r_out[3])
{
  float lambda;
  const float *edge_snap_point = t->tsnap.snap_target;
  const float *edge_dir = t->tsnap.snapNormal;
  bool is_aligned = fabsf(dot_v3v3(axis, edge_dir)) > (1.0f - CONSTRAIN_EPSILON);
  if (!is_aligned &&
      isect_ray_ray_v3(t->tsnap.snap_source, axis, edge_snap_point, edge_dir, &lambda, nullptr))
  {
    mul_v3_v3fl(r_out, axis, lambda);
  }
}

void transform_constraint_snap_axis_to_face(const TransInfo *t,
                                            const float axis[3],
                                            float r_out[3])
{
  float lambda;
  const float *face_snap_point = t->tsnap.snap_target;
  const float *face_normal = t->tsnap.snapNormal;
  bool is_aligned = fabsf(dot_v3v3(axis, face_normal)) < CONSTRAIN_EPSILON;
  if (!is_aligned &&
      isect_ray_plane_v3_factor(t->tsnap.snap_source, axis, face_snap_point, face_normal, &lambda))
  {
    mul_v3_v3fl(r_out, axis, lambda);
  }
}

/**
 * Return true if the 2x axis are both aligned when projected into the view.
 * In this case, we can't usefully project the cursor onto the plane.
 */
static bool isPlaneProjectionViewAligned(const TransInfo *t, const float plane_no[3])
{
  const float eps = 0.001f;
  float view_to_plane[3];
  view_vector_calc(t, t->center_global, view_to_plane);

  float factor = dot_v3v3(plane_no, view_to_plane);
  return fabsf(factor) < eps;
}

static void planeProjection(const TransInfo *t,
                            const float plane_no[3],
                            const float in[3],
                            float out[3])
{

  float pos[3], view_vec[3], factor;

  add_v3_v3v3(pos, in, t->center_global);
  view_vector_calc(t, pos, view_vec);

  if (isect_ray_plane_v3_factor(pos, view_vec, t->center_global, plane_no, &factor)) {
    madd_v3_v3v3fl(out, in, view_vec, factor);
  }
}

static short transform_orientation_or_default(const TransInfo *t)
{
  short orientation = t->orient[t->orient_curr].type;
  if (orientation == V3D_ORIENT_CUSTOM_MATRIX && !t->axismeld_component_axes) {
    /* Only a replay matrix stands in for another orientation. The temporary
     * component frame is genuinely custom even when free rotation uses View. */
    orientation = t->orient[O_DEFAULT].type;
  }
  return orientation;
}

static const float (*transform_object_axismtx_get(const TransInfo *t,
                                                  const TransDataContainer *tc,
                                                  const TransData *td))[3]
{
  if (transform_orientation_or_default(t) == V3D_ORIENT_GIMBAL) {
    BLI_assert(t->orient_type_mask & (1 << V3D_ORIENT_GIMBAL));
    if (t->options & (CTX_POSE_BONE | CTX_OBJECT)) {
      TransDataExtension *td_ext = &tc->data_ext[td - tc->data];
      return td_ext->axismtx_gimbal;
    }
  }
  return td->axismtx;
}

void transform_constraint_get_nearest(const TransInfo *t, const float3 &vec, float r_vec[3])
{
  bool is_snap_to_point = false, is_snap_to_edge = false, is_snap_to_face = false;

  if (transform_snap_is_active(t)) {
    if (validSnap(t)) {
      is_snap_to_edge = (t->tsnap.target_type & SCE_SNAP_TO_EDGE) != 0;
      is_snap_to_face = (t->tsnap.target_type & SCE_SNAP_TO_FACE) != 0;
      is_snap_to_point = !is_snap_to_edge && !is_snap_to_face;
    }
  }

  /* Fallback for when axes are aligned. */
  mul_v3_m3v3(r_vec, t->con.pmtx, vec);

  if (is_snap_to_point) {
    /* Pass. With snap points, a projection is alright, no adjustments needed. */
  }
  else {
    const int dims = getConstraintSpaceDimension(t);
    if (dims == 2) {
      if (!is_zero_v3(r_vec)) {
        float plane_no[3];
        constraint_plane_normal_calc(t, plane_no);

        if (is_snap_to_edge) {
          constraint_snap_plane_to_edge(t, plane_no, r_vec);
        }
        else if (is_snap_to_face) {
          /* Disabled, as it has not proven to be really useful. (See #82386). */
          // constraint_snap_plane_to_face(t, plane, out);
        }
        else if (!isPlaneProjectionViewAligned(t, plane_no)) {
          /* View alignment correction. */
          planeProjection(t, plane_no, vec, r_vec);
        }
      }
    }
    else if (dims == 1) {
      float c[3];

      if (t->con.mode & CON_AXIS0) {
        copy_v3_v3(c, t->spacemtx[0]);
      }
      else if (t->con.mode & CON_AXIS1) {
        copy_v3_v3(c, t->spacemtx[1]);
      }
      else {
        BLI_assert(t->con.mode & CON_AXIS2);
        copy_v3_v3(c, t->spacemtx[2]);
      }

      if (is_snap_to_edge) {
        transform_constraint_snap_axis_to_edge(t, c, r_vec);
      }
      else if (is_snap_to_face) {
        transform_constraint_snap_axis_to_face(t, c, r_vec);
      }
      else {
        /* View alignment correction. */
        axisProjection(t, c, vec, r_vec);
      }
    }
  }
}

/**
 * Generic callback for constant spatial constraints applied to linear motion
 *
 * The `in` vector in projected into the constrained space and then further
 * projected along the view vector.
 * (in perspective mode, the view vector is relative to the position on screen)
 */
static void applyAxisConstraintVec(const TransInfo *t,
                                   const TransDataContainer * /*tc*/,
                                   const TransData *td,
                                   const float in[3],
                                   float out[3])
{
  if (td || !(t->con.mode & CON_APPLY)) {
    copy_v3_v3(out, in);
    return;
  }

  transform_constraint_get_nearest(t, in, out);
}

/**
 * Generic callback for object based spatial constraints applied to linear motion
 *
 * At first, the following is applied without orientation
 * The IN vector in projected into the constrained space and then further
 * projected along the view vector.
 * (in perspective mode, the view vector is relative to the position on screen).
 *
 * Further down, that vector is mapped to each data's space.
 */
static void applyObjectConstraintVec(const TransInfo *t,
                                     const TransDataContainer *tc,
                                     const TransData *td,
                                     const float in[3],
                                     float out[3])
{
  if (!td) {
    applyAxisConstraintVec(t, tc, td, in, out);
  }
  else {
    /* Specific TransData's space. */
    copy_v3_v3(out, in);
    if (t->con.mode & CON_APPLY) {
      mul_m3_v3(t->spacemtx_inv, out);
      const float (*axismtx)[3] = transform_object_axismtx_get(t, tc, td);
      mul_m3_v3(axismtx, out);
      if (t->flag & T_EDIT) {
        mul_m3_v3(tc->mat3_unit, out);
      }
    }
  }
}

/**
 * Generic callback for constant spatial constraints applied to resize motion.
 */
static void applyAxisConstraintSize(const TransInfo *t,
                                    const TransDataContainer * /*tc*/,
                                    const TransData *td,
                                    float r_smat[3][3])
{
  if (!td && t->con.mode & CON_APPLY) {
    float tmat[3][3];

    if (!(t->con.mode & CON_AXIS0)) {
      r_smat[0][0] = 1.0f;
    }
    if (!(t->con.mode & CON_AXIS1)) {
      r_smat[1][1] = 1.0f;
    }
    if (!(t->con.mode & CON_AXIS2)) {
      r_smat[2][2] = 1.0f;
    }

    mul_m3_m3m3(tmat, r_smat, t->spacemtx_inv);
    mul_m3_m3m3(r_smat, t->spacemtx, tmat);
  }
}

/**
 * Callback for object based spatial constraints applied to resize motion.
 */
static void applyObjectConstraintSize(const TransInfo *t,
                                      const TransDataContainer *tc,
                                      const TransData *td,
                                      float r_smat[3][3])
{
  if (td && t->con.mode & CON_APPLY) {
    float tmat[3][3];
    float imat[3][3];

    const float (*axismtx)[3] = transform_object_axismtx_get(t, tc, td);
    invert_m3_m3(imat, axismtx);

    if (!(t->con.mode & CON_AXIS0)) {
      r_smat[0][0] = 1.0f;
    }
    if (!(t->con.mode & CON_AXIS1)) {
      r_smat[1][1] = 1.0f;
    }
    if (!(t->con.mode & CON_AXIS2)) {
      r_smat[2][2] = 1.0f;
    }

    mul_m3_m3m3(tmat, r_smat, imat);
    if (t->flag & T_EDIT) {
      mul_m3_m3m3(r_smat, tc->mat3_unit, r_smat);
    }
    mul_m3_m3m3(r_smat, axismtx, tmat);
  }
}

static void constraints_rotation_impl(const TransInfo *t,
                                      const float axismtx[3][3],
                                      float r_axis[3])
{
  BLI_assert(t->con.mode & CON_APPLY);
  int mode = t->con.mode & (CON_AXIS0 | CON_AXIS1 | CON_AXIS2);

  switch (mode) {
    case CON_AXIS0:
    case (CON_AXIS1 | CON_AXIS2):
      copy_v3_v3(r_axis, axismtx[0]);
      break;
    case CON_AXIS1:
    case (CON_AXIS0 | CON_AXIS2):
      copy_v3_v3(r_axis, axismtx[1]);
      break;
    case CON_AXIS2:
    case (CON_AXIS0 | CON_AXIS1):
      copy_v3_v3(r_axis, axismtx[2]);
      break;
  }
}

/**
 * Generic callback for constant spatial constraints applied to rotations
 *
 * The rotation axis is copied into `vec`.
 *
 * In the case of single axis constraints, the rotation axis is directly the one constrained to.
 * For planar constraints (2 axis), the rotation axis is the normal of the plane.
 */
static void applyAxisConstraintRot(const TransInfo *t,
                                   const TransDataContainer * /*tc*/,
                                   const TransData *td,
                                   float r_axis[3])
{
  if (!td && t->con.mode & CON_APPLY) {
    constraints_rotation_impl(t, t->spacemtx, r_axis);
  }
}

/**
 * Callback for object based spatial constraints applied to rotations
 *
 * The rotation axis is copied into `vec`.
 *
 * In the case of single axis constraints, the rotation axis is directly the one constrained to.
 * For planar constraints (2 axis), the rotation axis is the normal of the plane.
 */
static void applyObjectConstraintRot(const TransInfo *t,
                                     const TransDataContainer *tc,
                                     const TransData *td,
                                     float r_axis[3])
{
  if (t->con.mode & CON_APPLY) {
    float tmp_axismtx[3][3];
    const float (*axismtx)[3];

    /* On setup call, use first object. */
    if (td == nullptr) {
      BLI_assert(tc == nullptr);
      tc = TRANS_DATA_CONTAINER_FIRST_OK(t);
      td = tc->data;
    }

    if (t->flag & T_EDIT) {
      mul_m3_m3m3(tmp_axismtx, tc->mat3_unit, td->axismtx);
      axismtx = tmp_axismtx;
    }
    else {
      axismtx = transform_object_axismtx_get(t, tc, td);
    }

    constraints_rotation_impl(t, axismtx, r_axis);
  }
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Internal Setup Calls
 * \{ */

void setConstraint(TransInfo *t, int mode, const char text[])
{
  BLI_strncpy_utf8(t->con.text + 1, text, sizeof(t->con.text) - 1);
  t->con.mode = eTConstraint(mode);
  projection_matrix_calc(t, t->con.pmtx);

  startConstraint(t);

  t->con.drawExtra = nullptr;
  t->con.applyVec = applyAxisConstraintVec;
  t->con.applySize = applyAxisConstraintSize;
  t->con.applyRot = applyAxisConstraintRot;
  t->redraw = TREDRAW_HARD;
}

void setAxisMatrixConstraint(TransInfo *t, int mode, const char text[])
{
  BLI_strncpy_utf8(t->con.text + 1, text, sizeof(t->con.text) - 1);
  t->con.mode = eTConstraint(mode);
  projection_matrix_calc(t, t->con.pmtx);

  startConstraint(t);

  t->con.drawExtra = drawObjectConstraint;
  t->con.applyVec = applyObjectConstraintVec;
  t->con.applySize = applyObjectConstraintSize;
  t->con.applyRot = applyObjectConstraintRot;
  t->redraw = TREDRAW_HARD;
}

void setLocalConstraint(TransInfo *t, int mode, const char text[])
{
  if ((t->flag & T_EDIT) || t->data_len_all == 1) {
    /* Although in edit-mode each object has its local space, use the
     * orientation of the active object. */
    setConstraint(t, mode, text);
  }
  else {
    setAxisMatrixConstraint(t, mode, text);
  }
}

void setUserConstraint(TransInfo *t, int mode, const char text_[])
{
  char text[256];
  const short orientation = transform_orientation_or_default(t);
  const char *spacename = transform_orientations_spacename_get(t, orientation);
  SNPRINTF_UTF8(text, text_, spacename);

  switch (orientation) {
    case V3D_ORIENT_LOCAL:
    case V3D_ORIENT_GIMBAL:
      setLocalConstraint(t, mode, text);
      break;
    case V3D_ORIENT_NORMAL:
      if (checkUseAxisMatrix(t)) {
        setAxisMatrixConstraint(t, mode, text);
        break;
      }
      ATTR_FALLTHROUGH;
    case V3D_ORIENT_GLOBAL:
    case V3D_ORIENT_VIEW:
    case V3D_ORIENT_CURSOR:
    case V3D_ORIENT_CUSTOM_MATRIX:
    case V3D_ORIENT_CUSTOM:
    default: {
      setConstraint(t, mode, text);
      break;
    }
  }
  t->con.mode |= CON_USER;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Drawing Constraints
 * \{ */

static void drawLine(
    TransInfo *t, const float center[3], const float dir[3], char axis, short options)
{
  if (!ELEM(t->spacetype, SPACE_VIEW3D, SPACE_SEQ)) {
    return;
  }

  float v1[3], v2[3], v3[3];
  uchar col[3], col2[3];

  if (t->spacetype == SPACE_VIEW3D) {
    View3D *v3d = static_cast<View3D *>(t->view);

    copy_v3_v3(v3, dir);
    mul_v3_fl(v3, v3d->clip_end);

    sub_v3_v3v3(v2, center, v3);
    add_v3_v3v3(v1, center, v3);
  }
  else if (t->spacetype == SPACE_SEQ) {
    View2D *v2d = static_cast<View2D *>(t->view);

    copy_v3_v3(v3, dir);
    float max_dist = max_ff(BLI_rctf_size_x(&v2d->cur), BLI_rctf_size_y(&v2d->cur));
    mul_v3_fl(v3, max_dist);

    sub_v3_v3v3(v2, center, v3);
    add_v3_v3v3(v1, center, v3);
  }

  GPU_matrix_push();

  if (options & DRAWLIGHT) {
    col[0] = col[1] = col[2] = 220;
  }
  else {
    ui::theme::get_color_3ubv(TH_GRID, col);
  }
  ui::theme::make_axis_color(col, axis, col2);

  uint pos = GPU_vertformat_attr_add(immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32_32);

  float viewport[4];
  GPU_viewport_size_get_f(viewport);
  GPU_blend(GPU_BLEND_ALPHA);

  immBindBuiltinProgram(GPU_SHADER_3D_POLYLINE_UNIFORM_COLOR);
  immUniform2fv("viewportSize", &viewport[2]);
  immUniform1f("lineWidth", U.pixelsize * 2.0f);

  immUniformColor3ubv(col2);

  immBegin(GPU_PRIM_LINES, 2);
  immVertex3fv(pos, v1);
  immVertex3fv(pos, v2);
  immEnd();

  immUnbindProgram();

  GPU_matrix_pop();
}

void drawConstraint(TransInfo *t)
{
  TransCon *tc = &(t->con);

  if (!ELEM(t->spacetype, SPACE_VIEW3D, SPACE_IMAGE, SPACE_NODE, SPACE_SEQ)) {
    return;
  }
  if (!(tc->mode & CON_APPLY)) {
    return;
  }
  if (t->flag & T_NO_CONSTRAINT) {
    return;
  }

  if (tc->drawExtra) {
    tc->drawExtra(t);
  }
  else {
    if (tc->mode & CON_SELECT) {
      float vec[3];

      convertViewVec(t, vec, (t->mval[0] - t->mouse.imval[0]), (t->mval[1] - t->mouse.imval[1]));
      add_v3_v3(vec, t->center_global);

      drawLine(t, t->center_global, t->spacemtx[0], 'X', 0);
      drawLine(t, t->center_global, t->spacemtx[1], 'Y', 0);
      drawLine(t, t->center_global, t->spacemtx[2], 'Z', 0);

      GPUDepthTest depth_test_enabled = GPU_depth_test_get();
      if (depth_test_enabled) {
        GPU_depth_test(GPU_DEPTH_NONE);
      }

      const uint shdr_pos = GPU_vertformat_attr_add(
          immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32_32);

      immBindBuiltinProgram(GPU_SHADER_3D_LINE_DASHED_UNIFORM_COLOR);

      float viewport_size[4];
      GPU_viewport_size_get_f(viewport_size);
      immUniform2f("viewport_size", viewport_size[2], viewport_size[3]);

      immUniform1i("colors_len", 0); /* "simple" mode. */
      immUniformColor4f(1.0f, 1.0f, 1.0f, 1.0f);
      immUniform1f("dash_width", 2.0f);
      immUniform1f("udash_factor", 0.5f);

      immBegin(GPU_PRIM_LINES, 2);
      immVertex3fv(shdr_pos, t->center_global);
      immVertex3fv(shdr_pos, vec);
      immEnd();

      immUnbindProgram();

      if (depth_test_enabled) {
        GPU_depth_test(GPU_DEPTH_LESS_EQUAL);
      }
    }

    if (tc->mode & CON_AXIS0) {
      drawLine(t, t->center_global, t->spacemtx[0], 'X', DRAWLIGHT);
    }
    if (tc->mode & CON_AXIS1) {
      drawLine(t, t->center_global, t->spacemtx[1], 'Y', DRAWLIGHT);
    }
    if (tc->mode & CON_AXIS2) {
      drawLine(t, t->center_global, t->spacemtx[2], 'Z', DRAWLIGHT);
    }
  }
}

/* Workbench uses object alpha even with random colors. Do not infer coverage from
 * texture or attribute colors or try to project through a local isolate mask. */
static bool soft_colors_opaque(Object *eval, const View3D &view)
{
  switch (view.shading.color_type) {
    case V3D_SHADING_MATERIAL_COLOR: {
      const int slots = BKE_object_material_count_eval(eval);
      for (int i = 1; i <= slots; i++) {
        const Material *material = BKE_object_material_get_eval(eval, short(i));
        if (material && !(material->a >= 1.0f)) {
          return false;
        }
      }
      return true;
    }
    case V3D_SHADING_SINGLE_COLOR:
      return true;
    case V3D_SHADING_OBJECT_COLOR:
    case V3D_SHADING_RANDOM_COLOR:
      return eval->color[3] >= 1.0f;
    default:
      return false;
  }
}

static constexpr int soft_colors_vertex_limit = 200000;

static bool soft_colors_supported(const Main &bmain,
                                  const Scene *scene,
                                  ViewLayer *layer,
                                  const Depsgraph *depsgraph,
                                  const wmWindow *win,
                                  const View3D *view,
                                  const ARegion *region,
                                  Object *required_object,
                                  const TransInfo *transform = nullptr)
{
  if (!win || !view || !scene || !layer || !depsgraph || !region ||
      region->regiontype != RGN_TYPE_WINDOW || !region->regiondata ||
      !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || !screen_maya_layout(win) ||
      view->localvd || view->local_view_uid || view->shading.type != OB_SOLID ||
      (view->flag2 & V3D_HIDE_OVERLAYS) || XRAY_FLAG_ENABLED(view) ||
      !required_object || ed::mesh::isolate::active_session(view))
  {
    return false;
  }
  const auto *rv = static_cast<const RegionView3D *>(region->regiondata);
  if (rv->localvd || RV3D_CLIPPING_ENABLED(view, rv)) {
    return false;
  }

  /* Transform conversion deduplicates mesh data. Never show just one instance of
   * a shared edit mesh, or a partial overlay when the combined budget is exceeded. */
  Set<const Mesh *> meshes;
  Set<Object *> objects;
  int remaining = soft_colors_vertex_limit;
  for (const Base *base : BKE_view_layer_array_from_bases_in_edit_mode(bmain, scene, layer, view)) {
    Object *object = base->object;
    if (!object || object->type != OB_MESH || !object->data || !(object->mode & OB_MODE_EDIT) ||
        object->dt < OB_SOLID || (object->dtx & OB_DRAW_IN_FRONT) || !object->modifiers.is_empty())
    {
      return false;
    }
    const auto *mesh = id_cast<const Mesh *>(object->data);
    const BMesh *bm = BKE_editmesh_bmesh_get(object);
    if (!bm || bm->totvert <= 0 || bm->totvert > remaining || !meshes.add(mesh))
    {
      return false;
    }
    Object *eval = DEG_get_evaluated(depsgraph, object);
    if (!eval || !DEG_is_evaluated(eval) || !eval->data || eval->type != OB_MESH ||
        eval->dt < OB_SOLID || (eval->dtx & OB_DRAW_IN_FRONT) || !soft_colors_opaque(eval, *view))
    {
      return false;
    }
    remaining -= bm->totvert;
    objects.add(object);
  }
  if (!objects.contains(required_object)) {
    return false;
  }

  /* Connected falloff may drop empty containers. Volume falloff can include an
   * entire mesh with no selected vertices. Match by identity, not selection or order. */
  if (transform) {
    for (int i = 0; i < transform->data_container_len; i++) {
      const TransDataContainer &tc = transform->data_container[i];
      if (!tc.use_local_mat || !tc.data || tc.data_len <= 0 || !tc.obedit || !objects.remove(tc.obedit) ||
          tc.data_len > BKE_editmesh_bmesh_get(tc.obedit)->totvert)
      {
        return false;
      }
    }
  }
  return true;
}

bool axismeld_soft_colors_supported(const bContext *C, const View3D *view)
{
  return C && view && CTX_wm_view3d(C) == view && CTX_data_mode_enum(C) == CTX_MODE_EDIT_MESH &&
         CTX_data_main(C) &&
         soft_colors_supported(*CTX_data_main(C),
                               CTX_data_scene(C),
                               CTX_data_view_layer(C),
                               CTX_data_depsgraph_pointer(C),
                               CTX_wm_window(C),
                               view,
                               CTX_wm_region(C),
                               CTX_data_edit_object(C));
}

static float3 soft_feedback_color(const View3D *view, const float weight)
{
  float mapped[4];
  if (ED_view3d_axismeld_soft_color(view, weight, mapped)) {
    return float3(mapped[0], mapped[1], mapped[2]);
  }
  const float red = std::min(2.0f * weight, 1.0f);
  return float3(red, 1.0f - std::abs(2.0f * weight - 1.0f), 1.0f - red);
}

/* Only numeric distances and vertex indices survive a redraw. Recheck exact geometry,
 * selection and all pairing inputs before reuse. Radius, curve and ramp stay live. */
struct InfluenceDistance {
  int source = -1;
  float distance = FLT_MAX;
};

struct InfluenceCache {
  std::vector<uint32_t> key;
  std::vector<InfluenceDistance> values;
};

static void influence_key(std::vector<uint32_t> &key, const TransInfo &t)
{
  key.push_back(t.flag);
  key.push_back(t.axismeld_world_mirror_axis);
  key.push_back(t.data_container_len);
  if (t.flag & T_PROP_PROJECTED) {
    const auto *rv = static_cast<const RegionView3D *>(t.region->regiondata);
    for (int i = 0; i < 3; i++) {
      key.push_back(std::bit_cast<uint32_t>(rv->viewinv[2][i]));
    }
  }
  for (const TransDataContainer &tc : Span(t.data_container, t.data_container_len)) {
    const auto *mesh = id_cast<const Mesh *>(tc.obedit->data);
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(tc.obedit);
    key.push_back(mesh->symmetry);
    key.push_back(mesh->editflag & ME_EDIT_MIRROR_TOPO);
    key.push_back(bm->totvert);
    for (const auto &row : tc.mat) {
      for (const float x : row) {
        key.push_back(std::bit_cast<uint32_t>(x));
      }
    }
    for (int i = 0; i < bm->totvert; i++) {
      const BMVert *v = BM_vert_at_index(bm, i);
      key.push_back(v->head.hflag & (BM_ELEM_SELECT | BM_ELEM_HIDDEN));
      for (const float x : v->co) {
        key.push_back(std::bit_cast<uint32_t>(x));
      }
    }
    if ((t.flag & T_PROP_CONNECTED) || (mesh->editflag & ME_EDIT_MIRROR_TOPO)) {
      BMIter iter;
      BMEdge *edge;
      key.push_back(bm->totedge);
      BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
        key.push_back(BM_elem_index_get(edge->v1));
        key.push_back(BM_elem_index_get(edge->v2));
        key.push_back(edge->head.hflag & BM_ELEM_HIDDEN);
      }
      BMFace *face;
      key.push_back(bm->totface);
      BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
        key.push_back(face->head.hflag & BM_ELEM_HIDDEN);
        key.push_back(face->len);
        const BMLoop *loop = BM_FACE_FIRST_LOOP(face);
        do {
          key.push_back(BM_elem_index_get(loop->v));
        } while ((loop = loop->next) != BM_FACE_FIRST_LOOP(face));
      }
    }
  }
}

static bool influence_distances(const bContext *C, TransInfo &t, InfluenceCache &cache, int count)
{
  std::vector<uint32_t> key;
  key.reserve(4 * count + 32);
  influence_key(key, t);
  if (key == cache.key) {
    return true;
  }

  const bool soft = t.flag & T_PROP_EDIT;
  const bool connected = t.flag & T_PROP_CONNECTED;
  std::vector<InfluenceDistance> values(count);
  /* Keep transform destinations unset. Neither the solver nor its restore path may
   * write a single vertex while drawing. */
  Array<TransData> storage(soft && !connected ? count : 0, TransData{});
  int base = 0;
  int selected = 0;
  for (TransDataContainer &tc : MutableSpan(t.data_container, t.data_container_len)) {
    Mesh *mesh = id_cast<Mesh *>(tc.obedit->data);
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(mesh);
    TransMirrorData mirror{};
    if (t.axismeld_world_mirror_axis) {
      if (!axismeld_world_preview(C, t, tc, bm, mirror)) {
        return false;
      }
    }
    else if (tc.use_mirror_axis_any) {
      const bool axes[] = {bool(tc.use_mirror_axis_x),
                           bool(tc.use_mirror_axis_y),
                           bool(tc.use_mirror_axis_z)};
      transform_convert_mesh_mirrordata_calc(BKE_editmesh_from_object(tc.obedit),
                                             bm,
                                             !soft,
                                             mesh->editflag & ME_EDIT_MIRROR_TOPO,
                                             axes,
                                             &mirror);
    }
    Array<float> distances(connected ? bm->totvert : 0);
    if (connected) {
      /* The native surface solver borrows two edge tags as scratch. */
      Array<char> flags(bm->totedge);
      BMIter iter;
      BMEdge *edge;
      int i;
      BM_ITER_MESH_INDEX (edge, &iter, bm, BM_EDGES_OF_MESH, i) {
        flags[i] = edge->head.hflag;
      }
      float mtx[3][3];
      copy_m3_m4(mtx, tc.mat);
      transform_convert_mesh_connectivity_distance(bm, mtx, distances.data(), nullptr);
      BM_ITER_MESH_INDEX (edge, &iter, bm, BM_EDGES_OF_MESH, i) {
        edge->head.hflag = flags[i];
      }
    }
    if (!storage.is_empty()) {
      tc.data = storage.data() + base;
    }
    for (int i = 0; i < bm->totvert; i++) {
      BMVert *v = BM_vert_at_index(bm, i);
      InfluenceDistance &item = values[base + i];
      if (BM_elem_flag_test(v, BM_ELEM_HIDDEN)) {
        continue;
      }
      if (mirror.vert_map && mirror.vert_map[i].index >= 0) {
        item.source = base + mirror.vert_map[i].index;
        continue;
      }
      const bool is_selected = BM_elem_flag_test(v, BM_ELEM_SELECT);
      selected += is_selected;
      if (connected) {
        item.distance = distances[i];
      }
      else if (soft) {
        TransData &td = tc.data[tc.data_len++];
        td.extra = &item;
        td.flag = is_selected ? TD_SELECTED : 0;
        copy_v3_v3(td.center, v->co);
        copy_v3_v3(td.iloc, v->co);
      }
    }
    transform_convert_mesh_mirrordata_free(&mirror);
    base += bm->totvert;
  }
  if (!selected) {
    return false;
  }
  if (!storage.is_empty()) {
    axismeld_preview_distances(&t);
    for (TransDataContainer &tc : MutableSpan(t.data_container, t.data_container_len)) {
      for (const TransData &td : Span(tc.data, tc.data_len)) {
        static_cast<InfluenceDistance *>(td.extra)->distance = td.rdist;
      }
      tc.data = nullptr;
      tc.data_len = 0;
    }
  }
  cache.key.swap(key);
  cache.values.swap(values);
  return true;
}

struct InfluencePoint {
  float3 position;
  float3 color;
};

static constexpr float3 mirror_color(0.0f, 1.0f, 0.85f);

static void draw_influence_points(const TransDataContainer &tc, Span<InfluencePoint> points)
{
  if (points.is_empty()) {
    return;
  }
  GPU_matrix_push();
  GPU_matrix_mul(tc.mat);
  GPUVertFormat *format = immVertexFormat();
  const uint pos = GPU_vertformat_attr_add(format, "pos", gpu::VertAttrType::SFLOAT_32_32_32);
  const uint col = GPU_vertformat_attr_add(format, "color", gpu::VertAttrType::SFLOAT_32_32_32_32);
  const uint size = GPU_vertformat_attr_add(format, "size", gpu::VertAttrType::SFLOAT_32);
  immBindBuiltinProgram(GPU_SHADER_3D_POINT_VARYING_SIZE_VARYING_COLOR);
  GPU_program_point_size(true);
  constexpr int batch_limit = 8192;
  while (!points.is_empty()) {
    const Span<InfluencePoint> batch = points.take_front(std::min<int64_t>(points.size(), batch_limit));
    immBegin(GPU_PRIM_POINTS, uint(batch.size()));
    for (const InfluencePoint &point : batch) {
      immAttr4f(col, point.color.x, point.color.y, point.color.z, 1.0f);
      immAttr1f(size, 7.0f * U.pixelsize);
      immVertex3fv(pos, point.position);
    }
    immEnd();
    points = points.drop_front(batch.size());
  }
  GPU_program_point_size(false);
  immUnbindProgram();
  GPU_matrix_pop();
}

static void draw_soft_colors_container(const View3D *view, const TransDataContainer &tc, bool colors)
{
  Set<const float *> sources;
  Vector<InfluencePoint> points;
  for (const TransData &td : Span(tc.data, tc.data_len)) {
    const auto *vertex = static_cast<const BMVert *>(td.extra);
    if (!(td.factor > 0.0f && td.factor <= 1.0f) || (td.flag & (TD_SKIP | TD_NO_LOC)) || !vertex ||
        td.loc != vertex->co || BM_elem_flag_test(vertex, BM_ELEM_HIDDEN))
    {
      continue;
    }
    if (tc.data_mirror_len) {
      sources.add(td.loc);
    }
    if (colors && !(tc.use_mirror_axis_any && (td.flag & TD_SELECTED))) {
      points.append({float3(td.loc), soft_feedback_color(view, td.factor)});
    }
  }
  for (const TransDataMirror &td : Span(tc.data_mirror, tc.data_mirror_len)) {
    const auto *v = static_cast<const BMVert *>(td.extra);
    if (v && td.loc == v->co && !BM_elem_flag_test(v, BM_ELEM_SELECT | BM_ELEM_HIDDEN) &&
        sources.contains(td.loc_src))
    {
      points.append({float3(td.loc), mirror_color});
    }
  }
  draw_influence_points(tc, points);
}

void axismeld_draw_influence(const bContext *C)
{
  View3D *view = CTX_wm_view3d(C);
  if (!view || G.moving || !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") ||
      CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH)
  {
    return;
  }
  Scene *scene = CTX_data_scene(C);
  ToolSettings *ts = scene->toolsettings;
  const bool soft = ts->proportional_edit & PROP_EDIT_USE;
  const bool colors = soft && !(view->runtime.flag & V3D_RUNTIME_AXIS_HIDE_SOFT_COLORS);
  const int world = view->runtime.axismeld_world_mirror_axis();
  if (!colors && !world) {
    const Object *edit = CTX_data_edit_object(C);
    if (!edit || !id_cast<const Mesh *>(edit->data)->symmetry) {
      return;
    }
  }
  if (!axismeld_soft_colors_supported(C, view)) {
    return;
  }
  TransInfo t{};
  t.bmain = CTX_data_main(C);
  t.scene = scene;
  t.region = CTX_wm_region(C);
  t.spacetype = SPACE_VIEW3D;
  t.view = view;
  t.data_type = &TransConvertType_Mesh;
  t.flag = T_EDIT;
  t.axismeld_world_mirror_axis = world;
  t.axismeld_soft_curve = ED_view3d_axismeld_soft_profile_enabled(view, false);
  if (soft) {
    t.flag |= T_PROP_EDIT;
    if (ts->proportional_edit & PROP_EDIT_CONNECTED) {
      t.flag |= T_PROP_CONNECTED;
    }
    else if (ts->proportional_edit & PROP_EDIT_PROJECTED) {
      t.flag |= T_PROP_PROJECTED;
    }
    t.prop_size = ts->proportional_size <= 0.00001f ? 1.0f : ts->proportional_size;
    t.prop_mode = ts->prop_mode;
  }
  const Vector<Base *> bases = BKE_view_layer_array_from_bases_in_edit_mode(
      *t.bmain, scene, CTX_data_view_layer(C), view);
  if (world && (bases.size() != 1 || (ts->automerge & AUTO_MERGE))) {
    return;
  }
  Array<TransDataContainer> containers(bases.size(), TransDataContainer{});
  t.data_container = containers.data();
  t.data_container_len = int(bases.size());
  int count = 0;
  int selected = 0;
  for (const int i : bases.index_range()) {
    TransDataContainer &tc = containers[i];
    tc.obedit = bases[i]->object;
    tc.use_local_mat = true;
    copy_m4_m4(tc.mat, tc.obedit->object_to_world().ptr());
    const auto *mesh = id_cast<const Mesh *>(tc.obedit->data);
    if (world && (mesh->id.us != 1 || mesh->id.lib || tc.obedit->id.lib ||
                  ID_IS_OVERRIDE_LIBRARY(mesh) || ID_IS_OVERRIDE_LIBRARY(tc.obedit)))
    {
      return;
    }
    tc.use_mirror_axis_x = world ? world == 1 : bool(mesh->symmetry & ME_SYMMETRY_X);
    tc.use_mirror_axis_y = world ? world == 2 : bool(mesh->symmetry & ME_SYMMETRY_Y);
    tc.use_mirror_axis_z = world ? world == 3 : bool(mesh->symmetry & ME_SYMMETRY_Z);
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(tc.obedit);
    BM_mesh_elem_table_ensure(bm, BM_VERT);
    BM_mesh_elem_index_ensure(bm, BM_VERT);
    count += bm->totvert;
    selected += bm->totvertsel;
  }
  static thread_local InfluenceCache cache;
  if (!selected || !influence_distances(C, t, cache, count)) {
    return;
  }

  const GPUDepthTest depth = GPU_depth_test_get();
  const bool write_depth = GPU_depth_mask_get();
  const GPUBlend blend = GPU_blend_get();
  GPU_depth_mask(false);
  GPU_depth_test(GPU_DEPTH_LESS_EQUAL);
  GPU_blend(GPU_BLEND_NONE);
  int base = 0;
  TransData sample{};
  TransDataContainer solver{};
  solver.data = &sample;
  solver.data_len = 1;
  for (const TransDataContainer &tc : containers) {
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(tc.obedit);
    Vector<InfluencePoint> points;
    for (int i = 0; i < bm->totvert; i++) {
      const BMVert *v = BM_vert_at_index(bm, i);
      if (BM_elem_flag_test(v, BM_ELEM_HIDDEN) ||
          (tc.use_mirror_axis_any && BM_elem_flag_test(v, BM_ELEM_SELECT)))
      {
        continue;
      }
      const int source = cache.values[base + i].source;
      if (source == -1 && !colors) {
        continue;
      }
      const int index = source == -1 ? base + i : source;
      const BMVert *driver = BM_vert_at_index(bm, index - base);
      float weight = 1.0f;
      if (!BM_elem_flag_test(driver, BM_ELEM_SELECT)) {
        /* Random falloff has no defined value until the transform seeds its RNG. */
        if (!soft || (t.prop_mode == PROP_RANDOM && !t.axismeld_soft_curve) ||
            cache.values[index].distance > t.prop_size)
        {
          continue;
        }
        sample.dist = sample.rdist = cache.values[index].distance;
        transdata_proportional_factors(&t, &solver);
        weight = sample.factor;
      }
      if (weight > 0.0f) {
        points.append({float3(v->co), source == -1 ? soft_feedback_color(view, weight) : mirror_color});
      }
    }
    draw_influence_points(tc, points);
    base += bm->totvert;
  }
  GPU_blend(blend);
  GPU_depth_test(depth);
  GPU_depth_mask(write_depth);
}

/* drawTransformView has already limited this POST_VIEW callback to its source region.
 * Mesh conversion points loc directly at the edit vertex. Never estimate falloff here. */
static void draw_soft_colors(const TransInfo *t)
{
  const auto *view = static_cast<const View3D *>(t->view);
  const bool colors = view && (t->flag & T_PROP_EDIT) &&
                      !(view->runtime.flag & V3D_RUNTIME_AXIS_HIDE_SOFT_COLORS);
  if (!view ||
      !(t->flag & T_MODAL) || !(t->flag & T_EDIT) ||
      !ELEM(t->state, TRANS_STARTING, TRANS_RUNNING) ||
      !ELEM(t->mode, TFM_TRANSLATION, TFM_ROTATION, TFM_RESIZE) ||
      t->data_type != &TransConvertType_Mesh || t->data_container_len <= 0 ||
      !t->data_container || !t->bmain || !t->area)
  {
    return;
  }
  if (!colors && std::ranges::none_of(Span(t->data_container, t->data_container_len),
                                      [](const auto &tc) { return tc.data_mirror_len > 0; }))
  {
    return;
  }
  wmWindowManager *wm = t->bmain->wm.first();
  const wmWindow *win = wm ? WM_window_find_by_area(wm, t->area) : nullptr;
  if (!win || !win->active ||
      !soft_colors_supported(*t->bmain,
                             t->scene,
                             t->view_layer,
                             t->depsgraph,
                             win,
                             view,
                             t->region,
                             t->data_container[0].obedit,
                             t))
  {
    return;
  }

  /* Workbench overlay_fb shares scene depth. Never write depth or bias points forward. */
  const GPUDepthTest depth = GPU_depth_test_get();
  const bool write_depth = GPU_depth_mask_get();
  const GPUBlend blend = GPU_blend_get();
  GPU_depth_mask(false);
  GPU_depth_test(GPU_DEPTH_LESS_EQUAL);
  GPU_blend(GPU_BLEND_NONE);
  for (int i = 0; i < t->data_container_len; i++) {
    draw_soft_colors_container(view, t->data_container[i], colors);
  }
  GPU_blend(blend);
  GPU_depth_test(depth);
  GPU_depth_mask(write_depth);
}

/* External meshes still draw at their original positions. Mark the staged destinations
 * independently of the edit-mesh feedback. No BMVert or object pointers are needed. */
static void draw_global_soft_preview(const TransInfo *t, const RegionView3D &rv)
{
  const auto *view = static_cast<const View3D *>(t->view);
  if (!t->axismeld_global_soft || !view || !t->bmain || !t->area ||
      !(t->flag & T_MODAL) || !(t->flag & T_EDIT) || t->data_type != &TransConvertType_Mesh ||
      !ELEM(t->state, TRANS_STARTING, TRANS_RUNNING) ||
      !ELEM(t->mode, TFM_TRANSLATION, TFM_ROTATION, TFM_RESIZE) ||
      (view->flag2 & V3D_HIDE_OVERLAYS) || RV3D_CLIPPING_ENABLED(view, &rv) ||
      !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026"))
  {
    return;
  }
  wmWindowManager *wm = t->bmain->wm.first();
  const wmWindow *win = wm ? WM_window_find_by_area(wm, t->area) : nullptr;
  if (!win || !win->active || !screen_maya_layout(win)) {
    return;
  }

  /* Count containers without visiting individual vertices, then stride across the
   * combined range so a large first mesh cannot consume the entire drawing budget. */
  const int64_t total = axismeld_global_preview_count(t);
  if (total == 0) {
    return;
  }
  constexpr int64_t max_marks = 65536;
  const int64_t stride = 1 + (total - 1) / max_marks;
  const bool use_colors = !(view->runtime.flag & V3D_RUNTIME_AXIS_HIDE_SOFT_COLORS);
  const GPUDepthTest depth = GPU_depth_test_get();
  const bool write_depth = GPU_depth_mask_get();
  const GPUBlend blend = GPU_blend_get();
  GPU_depth_mask(false);
  GPU_depth_test(GPU_DEPTH_LESS_EQUAL);
  GPU_blend(GPU_BLEND_ALPHA);

  GPUVertFormat *format = immVertexFormat();
  const uint pos = GPU_vertformat_attr_add(format, "pos", gpu::VertAttrType::SFLOAT_32_32_32);
  const uint col = GPU_vertformat_attr_add(format, "color", gpu::VertAttrType::SFLOAT_32_32_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_POLYLINE_FLAT_COLOR);
  float viewport[4];
  GPU_viewport_size_get_f(viewport);
  immUniform2fv("viewportSize", &viewport[2]);
  immUniform1f("lineWidth", 1.5f * U.pixelsize);

  constexpr int batch_limit = 2048;
  int used = 0;
  axismeld_global_foreach_preview(t, [&](const TransDataContainer &tc) {
    for (int i = 0; i < tc.data_len; i++) {
      const TransData &td = tc.data[i];
      if (!td.loc || !(td.factor > 0.0f && td.factor <= 1.0f) ||
          (td.flag & (TD_SKIP | TD_NO_LOC)))
      {
        continue;
      }
      float world[3];
      mul_v3_m4v3(world, tc.mat, td.loc);
      const float radius = 3.0f * ED_view3d_pixel_size(&rv, world);
      if (!is_finite_v3(world) || !std::isfinite(radius) || radius <= 0.0f) {
        continue;
      }
      if (used == 0) {
        immBeginAtMost(GPU_PRIM_LINES, 4 * batch_limit);
      }
      const float3 color = use_colors ? soft_feedback_color(view, td.factor) :
                                        float3(0.05f, 0.95f, 1.0f);
      for (int axis = 0; axis < 2; axis++) {
        for (const float delta : {-radius, radius}) {
          float point[3];
          madd_v3_v3v3fl(point, world, rv.viewinv[axis], delta);
          immAttr4f(col, color.x, color.y, color.z, 1.0f);
          immVertex3fv(pos, point);
        }
      }
      if (++used == batch_limit) {
        immEnd();
        used = 0;
      }
    }
  }, stride);
  if (used != 0) {
    immEnd();
  }
  immUnbindProgram();
  GPU_blend(blend);
  GPU_depth_test(depth);
  GPU_depth_mask(write_depth);
}

void drawPropCircle(TransInfo *t)
{
  if (t->spacetype == SPACE_VIEW3D) {
    draw_soft_colors(t);
  }
  if (t->flag & T_PROP_EDIT) {
    const RegionView3D *rv3d = nullptr;
    float tmat[4][4], imat[4][4];

    if (t->spacetype == SPACE_VIEW3D) {
      if (t->region && (t->region->regiontype == RGN_TYPE_WINDOW)) {
        rv3d = static_cast<const RegionView3D *>(t->region->regiondata);
      }
    }

    if (rv3d != nullptr) {
      draw_global_soft_preview(t, *rv3d);
      /* Keep real weights and radius controls. Only suppress the decorative move ring. */
      if (t->mode == TFM_TRANSLATION && t->data_type == &TransConvertType_Mesh &&
          (t->flag & T_EDIT) && t->bmain && t->area && STREQ(U.keyconfigstr, "AxisMeld_Maya_2026"))
      {
        wmWindowManager *wm = t->bmain->wm.first();
        const wmWindow *win = wm ? WM_window_find_by_area(wm, t->area) : nullptr;
        if (win && screen_maya_layout(win)) {
          return;
        }
      }
      copy_m4_m4(tmat, rv3d->viewmat);
      invert_m4_m4(imat, tmat);
    }
    else {
      unit_m4(tmat);
      unit_m4(imat);
    }

    GPU_matrix_push();

    if (t->spacetype == SPACE_VIEW3D) {
      /* Pass. */
    }
    else if (t->spacetype == SPACE_IMAGE) {
      GPU_matrix_scale_2f(1.0f / t->aspect[0], 1.0f / t->aspect[1]);
    }

    GPUDepthTest depth_test_enabled = GPU_depth_test_get();
    if (depth_test_enabled) {
      GPU_depth_test(GPU_DEPTH_NONE);
    }

    uint pos = GPU_vertformat_attr_add(
        immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32_32);

    immBindBuiltinProgram(GPU_SHADER_3D_POLYLINE_UNIFORM_COLOR);

    float viewport[4];
    GPU_viewport_size_get_f(viewport);
    GPU_blend(GPU_BLEND_ALPHA);

    immUniform2fv("viewportSize", &viewport[2]);
    immUniform1f("lineWidth", 3.0f * U.pixelsize);

    immUniformThemeColorShadeAlpha(TH_GRID, -20, 255);
    imm_drawcircball(t->center_global, t->prop_size, imat, pos);

    immUniform1f("lineWidth", 1.0f * U.pixelsize);
    immUniformThemeColorShadeAlpha(TH_GRID, 20, 255);
    imm_drawcircball(t->center_global, t->prop_size, imat, pos);

    immUnbindProgram();

    if (depth_test_enabled) {
      GPU_depth_test(GPU_DEPTH_LESS_EQUAL);
    }

    GPU_matrix_pop();
  }
}

void drawPropRange(TransInfo *t)
{
  if ((t->flag & T_PROP_EDIT) == 0) {
    return;
  }

  uint pos = GPU_vertformat_attr_add(immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32_32);

  immBindBuiltinProgram(GPU_SHADER_3D_POLYLINE_UNIFORM_COLOR);

  float viewport[4];
  GPU_viewport_size_get_f(viewport);
  GPU_blend(GPU_BLEND_ALPHA);

  immUniform2fv("viewportSize", &viewport[2]);

  View2D *v2d = &t->region->v2d;
  const float x1 = t->center_global[0] - t->prop_size;
  const float y1 = v2d->cur.ymin;
  const float x2 = t->center_global[0] + t->prop_size;
  const float y2 = v2d->cur.ymax;

  immUniform1f("lineWidth", 3.0f * U.pixelsize);
  immUniformThemeColorShadeAlpha(TH_GRID, -20, 255);
  imm_draw_box_wire_3d(pos, x1, y1, x2, y2);

  immUniform1f("lineWidth", 1.0f * U.pixelsize);
  immUniformThemeColorShadeAlpha(TH_GRID, 20, 255);
  imm_draw_box_wire_3d(pos, x1, y1, x2, y2);

  immUnbindProgram();
  GPU_blend(GPU_BLEND_NONE);
}

static void drawObjectConstraint(TransInfo *t)
{
  /* Draw the first one lighter because that's the one who controls the others.
   * Meaning the transformation is projected on that one and just copied on the others
   * constraint space.
   * In a nutshell, the object with light axis is controlled by the user and the others follow.
   * Without drawing the first light, users have little clue what they are doing.
   */
  short options = DRAWLIGHT;
  float tmp_axismtx[3][3];

  FOREACH_TRANS_DATA_CONTAINER (t, tc) {
    TransData *td = tc->data;
    for (int i = 0; i < tc->data_len; i++, td++) {
      float co[3];
      const float (*axismtx)[3];

      if (t->flag & T_PROP_EDIT) {
        /* We're sorted, so skip the rest. */
        if (td->factor == 0.0f) {
          break;
        }
      }

      if (t->options & CTX_GPENCIL_STROKES) {
        /* Only draw a constraint line for one point, otherwise we can't see anything. */
        if ((options & DRAWLIGHT) == 0) {
          break;
        }
      }

      if (t->options & CTX_SEQUENCER_IMAGE) {
        /* Because we construct an "L" shape to deform the sequence, we should skip
         * all points except the first vertex. Otherwise we will draw the same axis constraint line
         * 3 times for each strip.
         */
        if (i % 3 != 0) {
          continue;
        }
      }

      if (t->flag & T_EDIT) {
        mul_v3_m4v3(co, tc->mat, td->center);

        mul_m3_m3m3(tmp_axismtx, tc->mat3_unit, td->axismtx);
        axismtx = tmp_axismtx;
      }
      else {
        if (t->options & CTX_POSE_BONE) {
          mul_v3_m4v3(co, tc->mat, td->center);
        }
        else {
          copy_v3_v3(co, td->center);
        }
        axismtx = transform_object_axismtx_get(t, tc, td);
      }

      if (t->con.mode & CON_AXIS0) {
        drawLine(t, co, axismtx[0], 'X', options);
      }
      if (t->con.mode & CON_AXIS1) {
        drawLine(t, co, axismtx[1], 'Y', options);
      }
      if (t->con.mode & CON_AXIS2) {
        drawLine(t, co, axismtx[2], 'Z', options);
      }
      options &= ~DRAWLIGHT;
    }
  }
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Start / Stop Constraints
 * \{ */

void startConstraint(TransInfo *t)
{
  t->con.mode |= CON_APPLY;
  *t->con.text = ' ';

  /* When `dims` is zero, no constraints are set (or not set *yet*).
   * In this case `t->num.idx_max` is unlikely to be used.
   * Set to `t->idx_max` as it's the default when transform starts
   * to prevent numeric errors, see: #144916. */
  const short dims = getConstraintSpaceDimension(t);
  t->num.idx_max = (dims > 0) ? std::min<short>(dims - 1, t->idx_max) : t->idx_max;
}

void stopConstraint(TransInfo *t)
{
  if (t->orient_curr != O_DEFAULT) {
    transform_orientations_current_set(t, O_DEFAULT);
  }

  t->con.mode &= ~(CON_APPLY | CON_SELECT);
  *t->con.text = '\0';
  t->num.idx_max = t->idx_max;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Middle Mouse Button Select
 * \{ */

void initSelectConstraint(TransInfo *t)
{
  if (t->orient_curr == O_DEFAULT) {
    transform_orientations_current_set(t, O_SCENE);
  }

  setUserConstraint(t, CON_APPLY | CON_SELECT, "%s");
}

void selectConstraint(TransInfo *t)
{
  if (t->con.mode & CON_SELECT) {
    setNearestAxis(t);
    startConstraint(t);
  }
}

void postSelectConstraint(TransInfo *t)
{
  t->con.mode &= ~CON_SELECT;
  if (!(t->con.mode & (CON_AXIS0 | CON_AXIS1 | CON_AXIS2))) {
    t->con.mode &= ~CON_APPLY;
  }
}

static void setNearestAxis2d(TransInfo *t)
{
  /* Clear any prior constraint flags. */
  t->con.mode &= ~(CON_AXIS0 | CON_AXIS1 | CON_AXIS2);

  /* No correction needed... just use whichever one is lower. */
  float2 dvec = t->mval - t->mouse.imval;
  if (abs(dvec.x) < abs(dvec.y)) {
    t->con.mode |= CON_AXIS1;
    STRNCPY_UTF8(t->con.text, IFACE_(" along Y axis"));
  }
  else {
    t->con.mode |= CON_AXIS0;
    STRNCPY_UTF8(t->con.text, IFACE_(" along X axis"));
  }
}

static void setNearestAxis3d(TransInfo *t)
{
  /* Clear any prior constraint flags. */
  t->con.mode &= ~(CON_AXIS0 | CON_AXIS1 | CON_AXIS2);

  float zfac;
  float mvec[3], proj[3];
  float len[3];
  int i;

  /* Calculate mouse movement. */
  mvec[0] = t->mval[0] - t->mouse.imval[0];
  mvec[1] = t->mval[1] - t->mouse.imval[1];
  mvec[2] = 0.0f;

  /* We need to correct axis length for the current zoom-level of view,
   * this to prevent projected values to be clipped behind the camera
   * and to overflow the short integers.
   * The formula used is a bit stupid, just a simplification of the subtraction
   * of two 2D points 30 pixels apart (that's the last factor in the formula) after
   * projecting them with #ED_view3d_win_to_delta and then get the length of that vector. */
  zfac = mul_project_m4_v3_zfac(t->persmat, t->center_global);
  zfac = len_v3(t->persinv[0]) * 2.0f / t->region->winx * zfac * 30.0f;

  for (i = 0; i < 3; i++) {
    float axis[3], axis_2d[2];

    copy_v3_v3(axis, t->spacemtx[i]);

    mul_v3_fl(axis, zfac);
    /* Now we can project to get window coordinate. */
    add_v3_v3(axis, t->center_global);
    projectFloatView(t, axis, axis_2d);

    sub_v2_v2v2(axis, axis_2d, t->center2d);
    axis[2] = 0.0f;

    if (normalize_v3(axis) > 1e-3f) {
      project_v3_v3v3(proj, mvec, axis);
      sub_v3_v3v3(axis, mvec, proj);
      len[i] = normalize_v3(axis);
    }
    else {
      len[i] = 1e10f;
    }
  }

  if (len[0] <= len[1] && len[0] <= len[2]) {
    if (t->modifiers & MOD_CONSTRAINT_SELECT_PLANE) {
      t->con.mode |= (CON_AXIS1 | CON_AXIS2);
      SNPRINTF_UTF8(t->con.text, IFACE_(" locking %s X axis"), t->spacename);
    }
    else {
      t->con.mode |= CON_AXIS0;
      SNPRINTF_UTF8(t->con.text, IFACE_(" along %s X axis"), t->spacename);
    }
  }
  else if (len[1] <= len[0] && len[1] <= len[2]) {
    if (t->modifiers & MOD_CONSTRAINT_SELECT_PLANE) {
      t->con.mode |= (CON_AXIS0 | CON_AXIS2);
      SNPRINTF_UTF8(t->con.text, IFACE_(" locking %s Y axis"), t->spacename);
    }
    else {
      t->con.mode |= CON_AXIS1;
      SNPRINTF_UTF8(t->con.text, IFACE_(" along %s Y axis"), t->spacename);
    }
  }
  else if (len[2] <= len[1] && len[2] <= len[0]) {
    if (t->modifiers & MOD_CONSTRAINT_SELECT_PLANE) {
      t->con.mode |= (CON_AXIS0 | CON_AXIS1);
      SNPRINTF_UTF8(t->con.text, IFACE_(" locking %s Z axis"), t->spacename);
    }
    else {
      t->con.mode |= CON_AXIS2;
      SNPRINTF_UTF8(t->con.text, IFACE_(" along %s Z axis"), t->spacename);
    }
  }
}

void setNearestAxis(TransInfo *t)
{
  eTConstraint mode_prev = t->con.mode;

  /* Constraint setting - depends on spacetype. */
  if (t->spacetype == SPACE_VIEW3D) {
    /* 3d-view. */
    setNearestAxis3d(t);
  }
  else {
    /* Assume that this means a 2D-Editor. */
    setNearestAxis2d(t);
  }

  if (mode_prev != t->con.mode) {
    projection_matrix_calc(t, t->con.pmtx);
    transform_gizmo_3d_model_from_constraint_and_mode_set(t);
  }
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Helper Functions
 * \{ */

int constraintModeToIndex(const TransInfo *t)
{
  if ((t->con.mode & CON_APPLY) == 0) {
    return -1;
  }
  switch (int(t->con.mode & (CON_AXIS0 | CON_AXIS1 | CON_AXIS2))) {
    case (CON_AXIS0):
    case (CON_AXIS1 | CON_AXIS2):
      return 0;
    case (CON_AXIS1):
    case (CON_AXIS0 | CON_AXIS2):
      return 1;
    case (CON_AXIS2):
    case (CON_AXIS0 | CON_AXIS1):
      return 2;
    default:
      return -1;
  }
}

bool isLockConstraint(const TransInfo *t)
{
  int mode = t->con.mode;

  if ((mode & (CON_AXIS0 | CON_AXIS1)) == (CON_AXIS0 | CON_AXIS1)) {
    return true;
  }

  if ((mode & (CON_AXIS1 | CON_AXIS2)) == (CON_AXIS1 | CON_AXIS2)) {
    return true;
  }

  if ((mode & (CON_AXIS0 | CON_AXIS2)) == (CON_AXIS0 | CON_AXIS2)) {
    return true;
  }

  return false;
}

int getConstraintSpaceDimension(const TransInfo *t)
{
  int n = 0;

  if (t->con.mode & CON_AXIS0) {
    n++;
  }

  if (t->con.mode & CON_AXIS1) {
    n++;
  }

  if (t->con.mode & CON_AXIS2) {
    n++;
  }

  return n;
  /* Someone willing to do it cryptically could do the following instead:
   *
   * `return t->con & (CON_AXIS0|CON_AXIS1|CON_AXIS2);`
   *
   * Based on the assumptions that the axis flags are one after the other and start at 1
   */
}

/** \} */

}  // namespace blender::ed::transform
