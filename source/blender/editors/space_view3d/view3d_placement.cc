/* SPDX-FileCopyrightText: 2023 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup spview3d
 *
 * Operator to interactively place data.
 *
 * Currently only adds meshes, but could add other kinds of data
 * including library assets & non-mesh types.
 */

#include <cmath>

#include "MEM_guardedalloc.h"

#include "BLI_listbase_iterator.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_rotation_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_string.hh"

#include "BKE_context.hh"
#include "BKE_global.hh"
#include "BKE_lib_id.hh"
#include "BKE_modifier.hh"
#include "BKE_paint.hh"
#include "BKE_screen.hh"
#include "DNA_collection_types.h"
#include "DNA_object_types.h"
#include "DNA_userdef_types.h"
#include "DNA_windowmanager_types.h"

#include "BLT_translation.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"

#include "WM_api.hh"
#include "WM_keymap.hh"
#include "WM_tool_handoff.hh"
#include "WM_toolsystem.hh"

#include "ED_axismeld_snap_keys.hh"
#include "ED_gizmo_utils.hh"
#include "ED_screen.hh"
#include "ED_space_api.hh"
#include "ED_transform_snap_object_context.hh"
#include "ED_view3d.hh"

#include "UI_axismeld_dock.hh"
#include "UI_resources.hh"

#include "GPU_immediate.hh"
#include "GPU_state.hh"

#include "view3d_axismeld_hotbox_internal.hh"
#include "view3d_intern.hh"

namespace blender {

static const char *view3d_gzgt_placement_id = "VIEW3D_GGT_placement";

/**
 * Dot products below this will be considered view aligned.
 * In this case we can't usefully project the mouse cursor onto the plane,
 * so use a fall-back plane instead.
 */
static const float eps_view_align = 1e-2f;

/* -------------------------------------------------------------------- */
/** \name Local Types
 * \{ */

enum ePlace_PrimType {
  PLACE_PRIMITIVE_TYPE_CUBE = 1,
  PLACE_PRIMITIVE_TYPE_CYLINDER = 2,
  PLACE_PRIMITIVE_TYPE_CONE = 3,
  PLACE_PRIMITIVE_TYPE_SPHERE_UV = 4,
  PLACE_PRIMITIVE_TYPE_SPHERE_ICO = 5,
  PLACE_PRIMITIVE_TYPE_SPHERE_QUAD = 6,
};

enum ePlace_Origin {
  PLACE_ORIGIN_BASE = 1,
  PLACE_ORIGIN_CENTER = 2,
};

enum ePlace_Aspect {
  PLACE_ASPECT_FREE = 1,
  PLACE_ASPECT_FIXED = 2,
};

enum StepIndex {
  STEP_BASE = 0,
  STEP_DEPTH = 1,
};

using ed::transform::AxisMeldSnapKey;
using ed::transform::AxisMeldSnapKeys;

enum NurbsPlacement { NURBS_DISABLED, NURBS_ONCE, NURBS_REPEAT };
enum PlacementShape {
  AX_SHAPE_NONE,
  AX_SHAPE_STANDARD,
  AX_SHAPE_PLANE,
  AX_SHAPE_SQUARE,
  AX_SHAPE_CIRCLE,
  AX_SHAPE_TORUS,
  AX_SHAPE_DISC,
  AX_SHAPE_PYRAMID,
  AX_SHAPE_SOCCER_BALL,
  AX_SHAPE_PLATONIC,
  AX_SHAPE_PRISM,
  AX_SHAPE_PIPE,
  AX_SHAPE_HELIX,
};

struct InteractivePlaceData {
  /* Window manager variables (set these even when waiting for input). */
  Scene *scene;
  ScrArea *area;
  View3D *v3d;
  ARegion *region;

  /** Draw object preview region draw callback. */
  void *draw_handle_view;
  axismeld::CompletionRing *completion_ring;

  float co_src[3];

  /** Primary & secondary steps. */
  struct {
    /**
     * When centered, drag out the shape from the center.
     * Toggling the setting flips the value from its initial state.
     */
    bool is_centered, is_centered_init;
    /**
     * When fixed, constrain the X/Y aspect for the initial #STEP_BASE drag.
     * For #STEP_DEPTH match the maximum X/Y dimension.
     * Toggling the setting flips the value from its initial state.
     */
    bool is_fixed_aspect, is_fixed_aspect_init;
    float plane[4];
    float co_dst[3];

    /**
     * We can't project the mouse cursor onto `plane`,
     * in this case #view3d_win_to_3d_on_plane_maybe_fallback is used.
     *
     * - For #STEP_BASE we're drawing from the side, where the X/Y axis can't be projected.
     * - For #STEP_DEPTH we're drawing from the top (2D), where the depth can't be projected.
     */
    bool is_degenerate_view_align;
    /**
     * When view aligned, use a diagonal offset (cavalier projection)
     * to give user feedback about the depth being set.
     *
     * Currently this is only used for orthogonal views since perspective views
     * nearly always show some depth, even when view aligned.
     *
     * - Drag to the bottom-left to move away from the view.
     * - Drag to the top-right to move towards the view.
     */
    float degenerate_diagonal[3];
    /**
     * Corrected for display, so what's shown on-screen doesn't loop to be reversed
     * in relation to cursor-motion.
     */
    float degenerate_diagonal_display[3];

    /**
     * Index into `matrix_orient` which is degenerate.
     */
    int degenerate_axis;

  } step[2];

  /** When we can't project onto the real plane, use this in its place. */
  float view_plane[4];

  float matrix_orient[3][3];
  int orient_axis;

  V3DSnapCursorState *snap_state;
  bool use_snap, is_snap_found, is_snap_invert;
  bool live_base;
  float snap_co[3];

  /** Can index into #InteractivePlaceData.step. */
  StepIndex step_index;

  enum ePlace_PrimType primitive_type;

  /** Activated from the tool-system. */
  bool use_tool;

  /** Event used to start the operator. */
  short launch_event;

  /** When activated without a tool. */
  bool wait_for_input;
  bool maya_handoff;
  NurbsPlacement nurbs;
  PlacementShape shape;
  bool repeat;
  bool second_drag;
  float second_origin[3];
  float section_radius;
  /* Wall and coil adjustment keep the completed base and height untouched. */
  bool detail_step;
  bool detail_drag;
  float detail_delta;
  int press_xy[2];
  bool dragged;
  bool click_default;
  AxisMeldSnapKeys snap_keys;
  bool default_modifiers;
  bool center_ctrl;
  bool adjust_rate;
  bool uniform_base;
  bool uniform_center;
  int last_xy[2];
  float adjusted_delta[2];
  unsigned int collection_uid;

  /* WORKAROUND: We need to remove #SCE_SNAP_TO_GRID temporarily. */
  eSnapMode *snap_to_ptr;
  eSnapMode snap_to_restore;
};

/** \} */

/* -------------------------------------------------------------------- */
/** \name Internal Utilities
 * \{ */

/**
 * Convenience wrapper to avoid duplicating arguments.
 */
static bool view3d_win_to_3d_on_plane_maybe_fallback(const ARegion *region,
                                                     const float plane[4],
                                                     const float mval[2],
                                                     const float *plane_fallback,
                                                     float r_out[3])
{
  RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);
  bool do_clip = rv3d->is_persp;
  if (plane_fallback != nullptr) {
    return ED_view3d_win_to_3d_on_plane_with_fallback(
        region, plane, mval, do_clip, plane_fallback, r_out);
  }
  return ED_view3d_win_to_3d_on_plane(region, plane, mval, do_clip, r_out);
}

/**
 * Return the index of \a dirs with the largest dot product compared to \a dir_test.
 */
static int dot_v3_array_find_max_index(const float dirs[][3],
                                       const int dirs_len,
                                       const float dir_test[3],
                                       bool is_signed)
{
  int index_found = -1;
  float dot_best = -1.0f;
  for (int i = 0; i < dirs_len; i++) {
    float dot_test = dot_v3v3(dirs[i], dir_test);
    if (is_signed == false) {
      dot_test = fabsf(dot_test);
    }
    if ((index_found == -1) || (dot_test > dot_best)) {
      dot_best = dot_test;
      index_found = i;
    }
  }
  return index_found;
}

static UNUSED_FUNCTION_WITH_RETURN_TYPE(wmGizmoGroup *,
                                        idp_gizmogroup_from_region)(ARegion *region)
{
  wmGizmoMap *gzmap = region->runtime->gizmo_map;
  return gzmap ? WM_gizmomap_group_find(gzmap, view3d_gzgt_placement_id) : nullptr;
}

/**
 * Calculate 3D view incremental (grid) snapping.
 *
 * \note This could be moved to a public function.
 */
static bool idp_snap_calc_incremental(
    Scene *scene, View3D *v3d, ARegion *region, const float co_relative[3], float co[3])
{
  const float grid_size = ED_view3d_grid_view_scale(scene, v3d, region, nullptr);
  if (grid_size == 0.0f) [[unlikely]] {
    return false;
  }

  if (scene->toolsettings->snap_mode & SCE_SNAP_TO_GRID) {
    co_relative = nullptr;
  }

  if (co_relative != nullptr) {
    sub_v3_v3(co, co_relative);
  }
  mul_v3_fl(co, 1.0f / grid_size);
  co[0] = roundf(co[0]);
  co[1] = roundf(co[1]);
  co[2] = roundf(co[2]);
  mul_v3_fl(co, grid_size);
  if (co_relative != nullptr) {
    add_v3_v3(co, co_relative);
  }

  return true;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Primitive Drawing (Cube, Cone, Cylinder...)
 * \{ */

static void draw_line_loop(const float coords[][3], int coords_len, const float color[4])
{
  GPUVertFormat *format = immVertexFormat();
  uint pos = GPU_vertformat_attr_add(format, "pos", gpu::VertAttrType::SFLOAT_32_32_32);

  gpu::VertBuf *vert = GPU_vertbuf_create_with_format(*format);
  GPU_vertbuf_data_alloc(*vert, coords_len);

  for (int i = 0; i < coords_len; i++) {
    GPU_vertbuf_attr_set(vert, pos, i, coords[i]);
  }

  GPU_blend(GPU_BLEND_ALPHA);
  gpu::Batch *batch = GPU_batch_create_ex(GPU_PRIM_LINE_LOOP, vert, nullptr, GPU_BATCH_OWNS_VBO);
  GPU_batch_program_set_builtin(batch, GPU_SHADER_3D_POLYLINE_UNIFORM_COLOR);

  GPU_batch_uniform_4fv(batch, "color", color);

  float viewport[4];
  GPU_viewport_size_get_f(viewport);
  GPU_batch_uniform_2fv(batch, "viewportSize", &viewport[2]);
  GPU_batch_uniform_1f(batch, "lineWidth", U.pixelsize);

  GPU_batch_draw(batch);

  GPU_batch_discard(batch);
  GPU_blend(GPU_BLEND_NONE);
}

static void draw_line_pairs(const float coords_a[][3],
                            float coords_b[][3],
                            int coords_len,
                            const float color[4])
{
  GPUVertFormat *format = immVertexFormat();
  uint pos = GPU_vertformat_attr_add(format, "pos", gpu::VertAttrType::SFLOAT_32_32_32);

  gpu::VertBuf *vert = GPU_vertbuf_create_with_format(*format);
  GPU_vertbuf_data_alloc(*vert, coords_len * 2);

  for (int i = 0; i < coords_len; i++) {
    GPU_vertbuf_attr_set(vert, pos, i * 2, coords_a[i]);
    GPU_vertbuf_attr_set(vert, pos, (i * 2) + 1, coords_b[i]);
  }

  GPU_blend(GPU_BLEND_ALPHA);
  gpu::Batch *batch = GPU_batch_create_ex(GPU_PRIM_LINES, vert, nullptr, GPU_BATCH_OWNS_VBO);
  GPU_batch_program_set_builtin(batch, GPU_SHADER_3D_POLYLINE_UNIFORM_COLOR);

  GPU_batch_uniform_4fv(batch, "color", color);

  float viewport[4];
  GPU_viewport_size_get_f(viewport);
  GPU_batch_uniform_2fv(batch, "viewportSize", &viewport[2]);
  GPU_batch_uniform_1f(batch, "lineWidth", U.pixelsize);

  GPU_batch_draw(batch);

  GPU_batch_discard(batch);
  GPU_blend(GPU_BLEND_NONE);
}

static void draw_line_bounds(const BoundBox *bounds, const float color[4])
{
  GPUVertFormat *format = immVertexFormat();
  uint pos = GPU_vertformat_attr_add(format, "pos", gpu::VertAttrType::SFLOAT_32_32_32);

  const int edges[12][2] = {
      /* First side. */
      {0, 1},
      {1, 2},
      {2, 3},
      {3, 0}, /* Second side. */
      {4, 5},
      {5, 6},
      {6, 7},
      {7, 4}, /* Edges between. */
      {0, 4},
      {1, 5},
      {2, 6},
      {3, 7},
  };

  gpu::VertBuf *vert = GPU_vertbuf_create_with_format(*format);
  GPU_vertbuf_data_alloc(*vert, ARRAY_SIZE(edges) * 2);

  for (int i = 0, j = 0; i < ARRAY_SIZE(edges); i++) {
    GPU_vertbuf_attr_set(vert, pos, j++, bounds->vec[edges[i][0]]);
    GPU_vertbuf_attr_set(vert, pos, j++, bounds->vec[edges[i][1]]);
  }

  GPU_blend(GPU_BLEND_ALPHA);
  gpu::Batch *batch = GPU_batch_create_ex(GPU_PRIM_LINES, vert, nullptr, GPU_BATCH_OWNS_VBO);
  GPU_batch_program_set_builtin(batch, GPU_SHADER_3D_POLYLINE_UNIFORM_COLOR);

  GPU_batch_uniform_4fv(batch, "color", color);

  float viewport[4];
  GPU_viewport_size_get_f(viewport);
  GPU_batch_uniform_2fv(batch, "viewportSize", &viewport[2]);
  GPU_batch_uniform_1f(batch, "lineWidth", U.pixelsize);

  GPU_batch_draw(batch);

  GPU_batch_discard(batch);
  GPU_blend(GPU_BLEND_NONE);
}

static bool placement_flat(const InteractivePlaceData *ipd)
{
  return ELEM(ipd->shape, AX_SHAPE_PLANE, AX_SHAPE_SQUARE, AX_SHAPE_CIRCLE);
}

static bool placement_has_detail(const InteractivePlaceData *ipd)
{
  return ELEM(ipd->shape, AX_SHAPE_PIPE, AX_SHAPE_HELIX);
}

static bool placement_radial_depth(const InteractivePlaceData *ipd)
{
  return ipd->shape == AX_SHAPE_PRISM || placement_has_detail(ipd);
}

static bool placement_radial(const InteractivePlaceData *ipd)
{
  return placement_radial_depth(ipd) ||
         ELEM(ipd->shape,
              AX_SHAPE_TORUS,
              AX_SHAPE_DISC,
              AX_SHAPE_PYRAMID,
              AX_SHAPE_SOCCER_BALL,
              AX_SHAPE_PLATONIC) ||
         (ipd->shape == AX_SHAPE_STANDARD && ipd->primitive_type == PLACE_PRIMITIVE_TYPE_SPHERE_UV);
}

static bool placement_one_drag(const InteractivePlaceData *ipd)
{
  return placement_flat(ipd) ||
         (placement_radial(ipd) && !placement_radial_depth(ipd) &&
          (ipd->shape != AX_SHAPE_TORUS || ipd->nurbs != NURBS_DISABLED));
}

/* Reuse the same mesh builders as the corresponding cursor actions. */
static const char *placement_mesh_kind(const PlacementShape shape)
{
  switch (shape) {
    case AX_SHAPE_SOCCER_BALL:
      return "SOCCER_BALL";
    case AX_SHAPE_PLATONIC:
      return "PLATONIC";
    case AX_SHAPE_PIPE:
      return "PIPE";
    case AX_SHAPE_HELIX:
      return "HELIX";
    default:
      return nullptr;
  }
}

static float placement_wall(const InteractivePlaceData *ipd, const float radius)
{
  return max_ff(0.0001f, radius * clamp_f(0.5f + ipd->detail_delta / 200.0f, 0.01f, 0.99f));
}

static int placement_coils(const InteractivePlaceData *ipd)
{
  /* Even the thinnest available wire needs clearance at each turn. */
  const auto &depth = ipd->step[STEP_DEPTH];
  const float height = depth.is_fixed_aspect ?
                           2.0f * len_v3v3(ipd->co_src, ipd->step[STEP_BASE].co_dst) :
                           len_v3v3(ipd->step[STEP_BASE].co_dst, depth.co_dst) *
                               (depth.is_centered ? 2.0f : 1.0f);
  int limit = 16;
  if (!ipd->click_default && height < 0.005f) {
    limit = clamp_i(int(floorf(height * 4000.0f)) - 1, 1, 16);
  }
  return clamp_i(3 + int(roundf(ipd->detail_delta / 24.0f)), 1, limit);
}

static float placement_wire(const float radius, const float height, const int coils)
{
  return max_ff(0.0001f, min_ff(radius * 0.2f, 0.4f * height / (coils + 1)));
}

static void placement_center_bounds(const InteractivePlaceData *ipd,
                                    const float xy,
                                    const float z,
                                    BoundBox *bounds)
{
  const int axis = ipd->orient_axis;
  const float *x = ipd->matrix_orient[(axis + 1) % 3];
  const float *y = ipd->matrix_orient[(axis + 2) % 3];
  for (int i = 0; i < 8; i++) {
    float *point = bounds->vec[i];
    copy_v3_v3(point, ipd->co_src);
    madd_v3_v3fl(point, x, (i & 2) ? xy : -xy);
    madd_v3_v3fl(point, y, ELEM(i % 4, 1, 2) ? xy : -xy);
    madd_v3_v3fl(point, ipd->matrix_orient[axis], i >= 4 ? z : -z);
  }
}

/* Use the distance to the snapped cursor. A radius is independent of the drag direction. */
static bool placement_radial_bounds(const InteractivePlaceData *ipd, BoundBox *bounds)
{
  const float radius = len_v3v3(ipd->co_src, ipd->step[STEP_BASE].co_dst);
  if (!(radius > FLT_EPSILON) || !std::isfinite(radius)) {
    return false;
  }
  if (placement_radial_depth(ipd)) {
    placement_center_bounds(ipd, radius, 0.0f, bounds);
    if (ipd->step_index == STEP_DEPTH) {
      const float *axis = ipd->matrix_orient[ipd->orient_axis];
      float delta[3];
      sub_v3_v3v3(delta, ipd->step[STEP_DEPTH].co_dst, ipd->step[STEP_BASE].co_dst);
      float depth = dot_v3v3(delta, axis);
      const bool centered = ipd->step[STEP_DEPTH].is_centered;
      if (ipd->step[STEP_DEPTH].is_fixed_aspect && fabsf(depth) > FLT_EPSILON) {
        depth = copysignf(centered ? radius : 2.0f * radius, depth);
      }
      for (int i = 0; i < 4; i++) {
        if (centered) {
          madd_v3_v3fl(bounds->vec[i], axis, -depth);
        }
        madd_v3_v3fl(bounds->vec[i + 4], axis, depth);
      }
    }
    return true;
  }
  float xy = radius, z = ipd->shape == AX_SHAPE_DISC ? 0.0f : radius;
  if (ipd->shape == AX_SHAPE_TORUS) {
    z = ipd->section_radius > FLT_EPSILON ? ipd->section_radius : radius * 0.25f;
    if (ipd->nurbs == NURBS_DISABLED) {
      xy += z;
    }
  }
  placement_center_bounds(ipd, xy, z, bounds);
  return true;
}

static bool calc_bbox(InteractivePlaceData *ipd, BoundBox *bounds)
{
  *bounds = BoundBox{};
  if (ipd->click_default) {
    const bool torus = ipd->shape == AX_SHAPE_TORUS;
    const float depth = ipd->shape == AX_SHAPE_DISC ? 0.0f : (torus ? 0.25f : 1.0f);
    placement_center_bounds(ipd, torus ? 1.25f : 1.0f, depth, bounds);
    return true;
  }
  if (placement_radial(ipd)) {
    return placement_radial_bounds(ipd, bounds);
  }

  if (compare_v3v3(ipd->co_src, ipd->step[0].co_dst, FLT_EPSILON)) {
    return false;
  }

  float matrix_orient_inv[3][3];
  invert_m3_m3(matrix_orient_inv, ipd->matrix_orient);

  const int x_axis = (ipd->orient_axis + 1) % 3;
  const int y_axis = (ipd->orient_axis + 2) % 3;

  float quad_base[4][3];
  float quad_secondary[4][3];

  copy_v3_v3(quad_base[0], ipd->co_src);
  copy_v3_v3(quad_base[2], ipd->step[0].co_dst);

  /* Only set when we have a fixed aspect. */
  float fixed_aspect_dimension;

  /* *** Primary *** */

  {
    float delta_local[3];
    float delta_a[3];
    float delta_b[3];

    sub_v3_v3v3(delta_local, ipd->step[0].co_dst, ipd->co_src);
    mul_m3_v3(matrix_orient_inv, delta_local);

    copy_v3_v3(delta_a, delta_local);
    copy_v3_v3(delta_b, delta_local);
    delta_a[ipd->orient_axis] = 0.0f;
    delta_b[ipd->orient_axis] = 0.0f;

    delta_a[x_axis] = 0.0f;
    delta_b[y_axis] = 0.0f;

    /* Assign here in case secondary. */
    fixed_aspect_dimension = max_ff(fabsf(delta_a[y_axis]), fabsf(delta_b[x_axis]));

    if (ipd->step[0].is_fixed_aspect) {
      delta_a[y_axis] = copysignf(fixed_aspect_dimension, delta_a[y_axis]);
      delta_b[x_axis] = copysignf(fixed_aspect_dimension, delta_b[x_axis]);
    }

    mul_m3_v3(ipd->matrix_orient, delta_a);
    mul_m3_v3(ipd->matrix_orient, delta_b);

    if (ipd->step[0].is_fixed_aspect) {
      /* Recalculate the destination point. */
      copy_v3_v3(quad_base[2], ipd->co_src);
      add_v3_v3(quad_base[2], delta_a);
      add_v3_v3(quad_base[2], delta_b);
    }

    add_v3_v3v3(quad_base[1], ipd->co_src, delta_a);
    add_v3_v3v3(quad_base[3], ipd->co_src, delta_b);
  }

  if (ipd->step[0].is_centered) {
    /* Use a copy in case aspect was applied to the quad. */
    float base_co_dst[3];
    copy_v3_v3(base_co_dst, quad_base[2]);
    for (int i = 0; i < ARRAY_SIZE(quad_base); i++) {
      sub_v3_v3(quad_base[i], base_co_dst);
      mul_v3_fl(quad_base[i], 2.0f);
      add_v3_v3(quad_base[i], base_co_dst);
    }
    fixed_aspect_dimension *= 2.0f;
  }

  /* *** Secondary *** */

  float delta_local[3];
  if (ipd->step_index == STEP_DEPTH) {
    sub_v3_v3v3(delta_local, ipd->step[1].co_dst, ipd->step[0].co_dst);
  }
  else {
    zero_v3(delta_local);
  }

  if (ipd->step[1].is_fixed_aspect) {
    if (!is_zero_v3(delta_local)) {
      normalize_v3_length(delta_local, fixed_aspect_dimension);
    }
  }

  if (ipd->step[1].is_centered) {
    float temp_delta[3];
    if (ipd->step[1].is_fixed_aspect) {
      mul_v3_v3fl(temp_delta, delta_local, 0.5f);
    }
    else {
      copy_v3_v3(temp_delta, delta_local);
      mul_v3_fl(delta_local, 2.0f);
    }

    for (int i = 0; i < ARRAY_SIZE(quad_base); i++) {
      sub_v3_v3(quad_base[i], temp_delta);
    }
  }

  if ((ipd->step_index == STEP_DEPTH) &&
      (compare_v3v3(ipd->step[0].co_dst, ipd->step[1].co_dst, FLT_EPSILON) == false))
  {

    for (int i = 0; i < ARRAY_SIZE(quad_base); i++) {
      add_v3_v3v3(quad_secondary[i], quad_base[i], delta_local);
    }
  }
  else {
    copy_v3_v3(quad_secondary[0], quad_base[0]);
    copy_v3_v3(quad_secondary[1], quad_base[1]);
    copy_v3_v3(quad_secondary[2], quad_base[2]);
    copy_v3_v3(quad_secondary[3], quad_base[3]);
  }

  for (int i = 0; i < 4; i++) {
    copy_v3_v3(bounds->vec[i], quad_base[i]);
    copy_v3_v3(bounds->vec[i + 4], quad_secondary[i]);
  }

  return true;
}

static void draw_circle_in_quad(const float v1[3],
                                const float v2[3],
                                const float v3[3],
                                const float v4[3],
                                const int resolution,
                                const float color[4])
{
  /* This isn't so efficient. */
  const float quad[4][2] = {
      {-1, -1},
      {+1, -1},
      {+1, +1},
      {-1, +1},
  };

  float (*coords)[3] = MEM_new_array_uninitialized<float[3]>(resolution + 1, __func__);
  for (int i = 0; i <= resolution; i++) {
    float theta = ((2.0f * M_PI) * (float(i) / float(resolution))) + 0.01f;
    float x = cosf(theta);
    float y = sinf(theta);
    const float pt[2] = {x, y};
    float w[4];
    barycentric_weights_v2_quad(UNPACK4(quad), pt, w);

    float *co = coords[i];
    zero_v3(co);
    madd_v3_v3fl(co, v1, w[0]);
    madd_v3_v3fl(co, v2, w[1]);
    madd_v3_v3fl(co, v3, w[2]);
    madd_v3_v3fl(co, v4, w[3]);
  }
  draw_line_loop(coords, resolution + 1, color);
  MEM_delete(coords);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Drawing Callbacks
 * \{ */

static void draw_placement_torus(const BoundBox &bounds,
                                 const InteractivePlaceData *ipd,
                                 const float color[4])
{
  const float radius = len_v3v3(ipd->co_src, ipd->step[STEP_BASE].co_dst);
  if (radius <= FLT_EPSILON) {
    return;
  }
  const float section = ipd->section_radius > FLT_EPSILON ? ipd->section_radius : radius * 0.25f;
  const float outer = ipd->nurbs == NURBS_DISABLED ? radius + section : radius;
  const float inset = section / outer;
  float center[3], outer_ring[4][3], inner_ring[4][3], top[4][3], bottom[4][3];
  mid_v3_v3v3(center, bounds.vec[0], bounds.vec[6]);
  for (int i = 0; i < 4; i++) {
    mid_v3_v3v3(outer_ring[i], bounds.vec[i], bounds.vec[i + 4]);
    interp_v3_v3v3(inner_ring[i], outer_ring[i], center, 2.0f * inset);
    float offset[3];
    sub_v3_v3v3(offset, center, outer_ring[i]);
    madd_v3_v3v3fl(bottom[i], bounds.vec[i], offset, inset);
    madd_v3_v3v3fl(top[i], bounds.vec[i + 4], offset, inset);
  }
  draw_circle_in_quad(UNPACK4(outer_ring), 48, color);
  draw_circle_in_quad(UNPACK4(inner_ring), 48, color);
  draw_circle_in_quad(UNPACK4(top), 48, color);
  draw_circle_in_quad(UNPACK4(bottom), 48, color);
}

static bool draw_placement_mesh_extra(const BoundBox &bounds,
                                      const InteractivePlaceData *ipd,
                                      const float color[4])
{
  if (!ELEM(ipd->shape,
            AX_SHAPE_DISC,
            AX_SHAPE_PRISM,
            AX_SHAPE_PYRAMID,
            AX_SHAPE_SOCCER_BALL,
            AX_SHAPE_PLATONIC,
            AX_SHAPE_PIPE,
            AX_SHAPE_HELIX))
  {
    return false;
  }

  float base[3], x[3], y[3], z[3];
  mid_v3_v3v3(base, bounds.vec[0], bounds.vec[2]);
  sub_v3_v3v3(x, bounds.vec[3], bounds.vec[0]);
  sub_v3_v3v3(y, bounds.vec[1], bounds.vec[0]);
  sub_v3_v3v3(z, bounds.vec[4], bounds.vec[0]);
  const float radius = 0.5f * len_v3(x);
  const float height = len_v3(z);
  if (radius <= FLT_EPSILON) {
    return true;
  }

  /* Preserve the projected bounds, but match the axes used when committing the primitive. */
  const int axis = ipd->orient_axis;
  const bool reversed = dot_v3v3(z, ipd->matrix_orient[axis]) < 0.0f;
  const bool flip_x = dot_v3v3(x, ipd->matrix_orient[(axis + 1) % 3]) < 0.0f;
  const bool flip_y = dot_v3v3(y, ipd->matrix_orient[(axis + 2) % 3]) < 0.0f;
  mul_v3_fl(x, flip_x ? -0.5f : 0.5f);
  mul_v3_fl(y, (flip_y != reversed) ? -0.5f : 0.5f);
  const auto point = [&](float dst[3], float u, float v, float t) {
    copy_v3_v3(dst, base);
    madd_v3_v3fl(dst, x, u);
    madd_v3_v3fl(dst, y, v);
    madd_v3_v3fl(dst, z, t);
  };

  if (ELEM(ipd->shape, AX_SHAPE_SOCCER_BALL, AX_SHAPE_PLATONIC)) {
    /* A one-level Blender ico sphere has poles on Z and two staggered pentagons.
     * An edge separates two triangles: their normalized centers give the dual,
     * and the normalized one-third points give the truncated solid. */
    struct IcoLines {
      float from[90][3], to[90][3];
      int count = 0;

      explicit IcoLines(const bool truncated)
      {
        float vertices[12][3] = {};
        vertices[0][2] = -1.0f;
        vertices[11][2] = 1.0f;
        for (int i = 0; i < 10; i++) {
          const float angle = float(M_PI) * i / 5.0f;
          const float unit = 1.0f / sqrtf(5.0f);
          vertices[i + 1][0] = 2.0f * unit * cosf(angle);
          vertices[i + 1][1] = 2.0f * unit * sinf(angle);
          vertices[i + 1][2] = (i % 2 == 0) ? unit : -unit;
        }
        const auto adjacent = [&](int a, int b) {
          return a != b && dot_v3v3(vertices[a], vertices[b]) > 0.0f;
        };
        const auto edge = [&](const float start[3], const float end[3]) {
          BLI_assert(count < 90);
          normalize_v3_v3(from[count], start);
          normalize_v3_v3(to[count], end);
          count++;
        };
        for (int a = 0; a < 12; a++) {
          for (int b = a + 1; b < 12; b++) {
            if (!adjacent(a, b)) {
              continue;
            }
            float ab[3], ba[3];
            if (truncated) {
              madd_v3_v3v3fl(ab, vertices[b], vertices[a], 2.0f);
              madd_v3_v3v3fl(ba, vertices[a], vertices[b], 2.0f);
              edge(ab, ba);
            }
            float centers[2][3];
            int faces = 0;
            for (int c = 0; c < 12; c++) {
              if (!adjacent(a, c) || !adjacent(b, c)) {
                continue;
              }
              if (!truncated) {
                BLI_assert(faces < 2);
                add_v3_v3v3(centers[faces], vertices[a], vertices[b]);
                add_v3_v3(centers[faces], vertices[c]);
                faces++;
                continue;
              }
              /* Visit each pentagon side only at the lower-index adjacent edge. */
              float cut[3];
              if (b < c) {
                madd_v3_v3v3fl(cut, vertices[c], vertices[a], 2.0f);
                edge(ab, cut);
              }
              if (a < c) {
                madd_v3_v3v3fl(cut, vertices[c], vertices[b], 2.0f);
                edge(ba, cut);
              }
            }
            if (!truncated && faces == 2) {
              edge(centers[0], centers[1]);
            }
          }
        }
      }
    };
    static const IcoLines soccer(true), dodeca(false);
    const IcoLines &shape = ipd->shape == AX_SHAPE_SOCCER_BALL ? soccer : dodeca;
    float from[90][3], to[90][3];
    for (int i = 0; i < shape.count; i++) {
      const float *a = shape.from[i], *b = shape.to[i];
      point(from[i], a[0], a[1], (1.0f + a[2]) * 0.5f);
      point(to[i], b[0], b[1], (1.0f + b[2]) * 0.5f);
    }
    draw_line_pairs(from, to, shape.count, color);
    return true;
  }

  if (ipd->shape == AX_SHAPE_HELIX && height > FLT_EPSILON) {
    constexpr int resolution = 24;
    constexpr int max_coils = 16;
    const int coils = placement_coils(ipd);
    const float wire = placement_wire(radius, height, coils);
    if (coils > 0 && coils <= max_coils && 2.0f * wire < min_ff(radius, height)) {
      const float dr = wire / radius;
      const float dz = wire / height;
      const int steps = coils * resolution;
      float lines[2 * (max_coils * resolution + 1)][3];
      /* Two closed ribbons join the radial and axial extremes at the end caps. */
      for (int vertical = 0; vertical < 2; vertical++) {
        const float outer = vertical ? 1.0f - dr : 1.0f;
        const float inner = vertical ? outer : 1.0f - 2.0f * dr;
        const float offset = vertical ? dz : 0.0f;
        for (int i = 0; i <= steps; i++) {
          const float angle = float(2.0 * M_PI) * float(i % resolution) / resolution;
          const float u = cosf(angle), v = sinf(angle);
          const float t = dz + (1.0f - 2.0f * dz) * float(i) / float(steps);
          point(lines[i], u * outer, v * outer, t + offset);
          point(lines[2 * steps + 1 - i], u * inner, v * inner, t - offset);
        }
        draw_line_loop(lines, 2 * (steps + 1), color);
      }
      return true;
    }
  }

  const bool pyramid = ipd->shape == AX_SHAPE_PYRAMID;
  const bool pipe = ipd->shape == AX_SHAPE_PIPE;
  const bool flat = ELEM(ipd->shape, AX_SHAPE_DISC, AX_SHAPE_HELIX) || height <= FLT_EPSILON;
  const int sides = pyramid ? 4 : (ipd->shape == AX_SHAPE_PRISM ? 3 : (pipe ? 20 : 32));
  const auto draw_shell = [&](float factor) {
    float bottom[32][3], top[32][3];
    for (int i = 0; i < sides; i++) {
      /* The cone primitive starts at local +Y. */
      const float angle = float(2.0 * M_PI) * float(i) / float(sides);
      const float u = factor * sinf(angle), v = factor * cosf(angle);
      point(bottom[i], u, v, ipd->shape == AX_SHAPE_DISC ? 0.5f : 0.0f);
      if (!flat) {
        point(top[i], pyramid ? 0.0f : u, pyramid ? 0.0f : v, 1.0f);
      }
    }
    draw_line_loop(bottom, sides, color);
    if (flat) {
      return;
    }
    if (!pyramid) {
      draw_line_loop(top, sides, color);
    }
    if (pipe) {
      for (int i = 1; i < 4; i++) {
        copy_v3_v3(bottom[i], bottom[i * sides / 4]);
        copy_v3_v3(top[i], top[i * sides / 4]);
      }
    }
    draw_line_pairs(bottom, top, pipe ? 4 : sides, color);
  };

  draw_shell(1.0f);
  if (pipe) {
    const float wall = placement_wall(ipd, radius);
    if (wall > 0.0f && wall < radius) {
      draw_shell(1.0f - wall / radius);
    }
  }
  return true;
}

static void draw_primitive_view_impl(const bContext *C,
                                     InteractivePlaceData *ipd,
                                     const float color[4],
                                     int flatten_axis)
{
  UNUSED_VARS(C);

  BoundBox bounds;
  calc_bbox(ipd, &bounds);

  /* Use cavalier projection, since it maps the scale usefully to the cursor. */
  if (flatten_axis == STEP_BASE) {
    /* Calculate the plane that would be defined by the side of the cube vertices
     * if the plane had any volume. */

    float no[3];

    cross_v3_v3v3(
        no, ipd->matrix_orient[ipd->orient_axis], ipd->matrix_orient[(ipd->orient_axis + 1) % 3]);

    RegionView3D *rv3d = static_cast<RegionView3D *>(ipd->region->regiondata);
    copy_v3_v3(no, rv3d->viewinv[2]);
    normalize_v3(no);

    float base_plane[4];

    plane_from_point_normal_v3(base_plane, bounds.vec[0], no);

    /* Offset all vertices even though we only need to offset the half of them.
     * This is harmless as `dist` will be zero for the `base_plane` aligned side of the cube. */
    for (int i = 0; i < ARRAY_SIZE(bounds.vec); i++) {
      const float dist = dist_signed_to_plane_v3(bounds.vec[i], base_plane);
      madd_v3_v3fl(bounds.vec[i], base_plane, -dist);
      madd_v3_v3fl(bounds.vec[i], ipd->step[STEP_BASE].degenerate_diagonal_display, dist);
    }
  }

  if (flatten_axis == STEP_DEPTH) {
    const float *base_plane = ipd->step[0].plane;
    for (int i = 0; i < 4; i++) {
      const float dist = dist_signed_to_plane_v3(bounds.vec[i + 4], base_plane);
      madd_v3_v3fl(bounds.vec[i + 4], base_plane, -dist);
      madd_v3_v3fl(bounds.vec[i + 4], ipd->step[STEP_DEPTH].degenerate_diagonal_display, dist);
    }
  }

  if (ipd->shape == AX_SHAPE_TORUS) {
    draw_placement_torus(bounds, ipd, color);
    return;
  }
  if (draw_placement_mesh_extra(bounds, ipd, color)) {
    return;
  }
  if (!placement_radial(ipd)) {
    draw_line_bounds(&bounds, color);
  }

  if (ipd->primitive_type == PLACE_PRIMITIVE_TYPE_CUBE) {
    if (ipd->shape == AX_SHAPE_CIRCLE) {
      draw_circle_in_quad(UNPACK4(bounds.vec), 32, color);
    }
  }
  else if (ipd->primitive_type == PLACE_PRIMITIVE_TYPE_CYLINDER) {
    draw_circle_in_quad(UNPACK4(bounds.vec), 32, color);
    draw_circle_in_quad(UNPACK4(&bounds.vec[4]), 32, color);
  }
  else if (ipd->primitive_type == PLACE_PRIMITIVE_TYPE_CONE) {
    draw_circle_in_quad(UNPACK4(bounds.vec), 32, color);

    float center[3];
    mid_v3_v3v3v3v3(center, UNPACK4(&bounds.vec[4]));

    float coords_a[4][3];
    float coords_b[4][3];

    for (int i = 0; i < 4; i++) {
      copy_v3_v3(coords_a[i], center);
      mid_v3_v3v3(coords_b[i], bounds.vec[i], bounds.vec[(i + 1) % 4]);
    }

    draw_line_pairs(coords_a, coords_b, 4, color);
  }
  else if (ELEM(ipd->primitive_type,
                PLACE_PRIMITIVE_TYPE_SPHERE_UV,
                PLACE_PRIMITIVE_TYPE_SPHERE_ICO,
                PLACE_PRIMITIVE_TYPE_SPHERE_QUAD))
  {
    /* See bound-box diagram for reference. */

    /* Primary Side. */
    float v01[3], v12[3], v23[3], v30[3];
    mid_v3_v3v3(v01, bounds.vec[0], bounds.vec[1]);
    mid_v3_v3v3(v12, bounds.vec[1], bounds.vec[2]);
    mid_v3_v3v3(v23, bounds.vec[2], bounds.vec[3]);
    mid_v3_v3v3(v30, bounds.vec[3], bounds.vec[0]);
    /* Secondary Side. */
    float v45[3], v56[3], v67[3], v74[3];
    mid_v3_v3v3(v45, bounds.vec[4], bounds.vec[5]);
    mid_v3_v3v3(v56, bounds.vec[5], bounds.vec[6]);
    mid_v3_v3v3(v67, bounds.vec[6], bounds.vec[7]);
    mid_v3_v3v3(v74, bounds.vec[7], bounds.vec[4]);
    /* Edges between. */
    float v04[3], v15[3], v26[3], v37[3];
    mid_v3_v3v3(v04, bounds.vec[0], bounds.vec[4]);
    mid_v3_v3v3(v15, bounds.vec[1], bounds.vec[5]);
    mid_v3_v3v3(v26, bounds.vec[2], bounds.vec[6]);
    mid_v3_v3v3(v37, bounds.vec[3], bounds.vec[7]);

    draw_circle_in_quad(v01, v45, v67, v23, 32, color);
    draw_circle_in_quad(v30, v12, v56, v74, 32, color);
    draw_circle_in_quad(v04, v15, v26, v37, 32, color);
  }
}

static void draw_primitive_view(const bContext *C, ARegion * /*region*/, void *arg)
{
  InteractivePlaceData *ipd = static_cast<InteractivePlaceData *>(arg);
  float color[4];
  ui::theme::get_color_3fv(TH_GIZMO_PRIMARY, color);

  const bool use_depth = !XRAY_ENABLED(ipd->v3d);
  const GPUDepthTest depth_test_enabled = GPU_depth_test_get();

  if (use_depth) {
    GPU_depth_test(GPU_DEPTH_NONE);
    color[3] = 0.15f;
    draw_primitive_view_impl(C, ipd, color, -1);
  }

  /* Mark the actual Live anchor even before the base has any area. */
  if (ipd->live_base && ipd->step_index == STEP_BASE) {
    const auto *rv3d = static_cast<const RegionView3D *>(ipd->region->regiondata);
    const float radius = 7.0f * U.pixelsize * ED_view3d_pixel_size(rv3d, ipd->co_src);
    float from[3][3], to[3][3], marker[4];
    ui::theme::get_color_3fv(TH_VERTEX_SELECT, marker);
    marker[3] = 1.0f;
    for (int i = 0; i < 3; i++) {
      const bool normal = i == ipd->orient_axis;
      const float *axis = ipd->matrix_orient[i];
      madd_v3_v3v3fl(from[i], ipd->co_src, axis, normal ? 0.0f : -radius);
      madd_v3_v3v3fl(to[i], ipd->co_src, axis, normal ? 2.5f * radius : radius);
    }
    draw_line_pairs(from, to, 3, marker);
  }

  /* Show a flattened projection if the current step is aligned to the view. */
  if (!placement_radial(ipd) && ipd->step[ipd->step_index].is_degenerate_view_align) {
    const RegionView3D *rv3d = static_cast<const RegionView3D *>(ipd->region->regiondata);
    if (!rv3d->is_persp) {
      draw_primitive_view_impl(C, ipd, color, ipd->step_index);
    }
  }

  if (use_depth) {
    GPU_depth_test(GPU_DEPTH_LESS_EQUAL);
  }
  color[3] = 1.0f;
  draw_primitive_view_impl(C, ipd, color, -1);

  if (use_depth) {
    if (depth_test_enabled == false) {
      GPU_depth_test(GPU_DEPTH_NONE);
    }
  }
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Calculate The Initial Placement Plane
 *
 * Use by both the operator and placement cursor.
 * \{ */

static bool view3d_interactive_add_calc_snap(bContext * /*C*/,
                                             const wmEvent * /*event*/,
                                             float r_co_src[3],
                                             float r_matrix_orient[3][3],
                                             bool *r_is_enabled,
                                             bool *r_is_snap_invert)
{
  V3DSnapCursorData *snap_data = ED_view3d_cursor_snap_data_get();
  copy_v3_v3(r_co_src, snap_data->loc);
  if (r_matrix_orient) {
    copy_m3_m3(r_matrix_orient, snap_data->plane_omat);
  }
  if (r_is_enabled) {
    *r_is_enabled = snap_data->is_enabled;
  }
  if (r_is_snap_invert) {
    *r_is_snap_invert = snap_data->is_snap_invert;
  }
  return snap_data->type_target != SCE_SNAP_TO_NONE;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Add Object Modal Operator
 * \{ */

static AxisMeldSnapKey placement_snap_key(const wmEventType type)
{
  switch (type) {
    case EVT_XKEY:
      return AxisMeldSnapKey::Grid;
    case EVT_VKEY:
      return AxisMeldSnapKey::Vertex;
    case EVT_CKEY:
      return AxisMeldSnapKey::Curve;
    default:
      return AxisMeldSnapKey::None;
  }
}

static bool placement_adjusting(const InteractivePlaceData *ipd)
{
  return ipd->adjust_rate && ipd->step_index == STEP_DEPTH;
}

static void placement_drag_begin(InteractivePlaceData *ipd, const wmEvent *event)
{
  copy_v2_v2_int(ipd->press_xy, event->xy);
  copy_v2_v2_int(ipd->last_xy, event->xy);
  zero_v2(ipd->adjusted_delta);
  ipd->dragged = false;
}

/* Scale only new travel. Changing speed at rest must not change the result. */
static void placement_drag_advance(InteractivePlaceData *ipd, const wmEvent *event)
{
  const bool fine = ipd->adjust_rate && (event->modifier & KM_CTRL);
  const bool fast = ipd->adjust_rate && (event->modifier & KM_SHIFT);
  const float rate = fine == fast ? 1.0f : (fine ? 0.1f : 5.0f);
  for (int i = 0; i < 2; i++) {
    ipd->adjusted_delta[i] += rate * float(event->xy[i] - ipd->last_xy[i]);
  }
  copy_v2_v2_int(ipd->last_xy, event->xy);
}

static void placement_target_update(InteractivePlaceData *ipd)
{
  if (ipd->shape == AX_SHAPE_NONE || !ipd->snap_state) {
    return;
  }
  auto &flags = ipd->snap_state->flag;
  flags |= V3D_SNAPCURSOR_AXISMELD_PLACEMENT;
  if (ipd->center_ctrl || placement_adjusting(ipd)) {
    flags |= V3D_SNAPCURSOR_AXISMELD_CENTER_CTRL;
  }
  flags &= ~V3D_SNAPCURSOR_AXISMELD_TARGETS;
  switch (ipd->snap_keys.active()) {
    case AxisMeldSnapKey::Grid:
      flags |= V3D_SNAPCURSOR_AXISMELD_GRID;
      break;
    case AxisMeldSnapKey::Vertex:
      flags |= V3D_SNAPCURSOR_AXISMELD_VERTEX;
      break;
    case AxisMeldSnapKey::Curve:
      flags |= V3D_SNAPCURSOR_AXISMELD_CURVE;
      break;
    default:
      break;
  }
}

static void placement_snap_begin(bContext *C, InteractivePlaceData *ipd)
{
  if (ipd->maya_handoff && ipd->shape != AX_SHAPE_NONE) {
    /* Sample once per primitive. Keep the physical key stack independent so even an
     * X/C/V held before the first press can temporarily override the status line. */
    ipd->snap_keys.fallback = ed::transform::axismeld_view_snap_target(C);
  }
}

static bool placement_target_event(InteractivePlaceData *ipd, const wmEvent *event)
{
  if (ipd->shape == AX_SHAPE_NONE) {
    return false;
  }
  const AxisMeldSnapKey key = placement_snap_key(event->type);
  if (key == AxisMeldSnapKey::None) {
    return false;
  }
  if (event->val == KM_RELEASE) {
    return ipd->snap_keys.release(key);
  }
  if (event->val == KM_PRESS && !ipd->completion_ring &&
      !(event->modifier & (KM_CTRL | KM_ALT | KM_OSKEY)) &&
      !(key == AxisMeldSnapKey::Curve && (event->modifier & KM_SHIFT)))
  {
    return ipd->snap_keys.press(key);
  }
  return false;
}

/* Resolve once per first press. Keep native cursor data and later snap targets independent. */
static bool placement_live_base(bContext *C,
                                InteractivePlaceData *ipd,
                                const wmEvent *event,
                                const int axis)
{
  using namespace ed::transform;
  if (!ipd->maya_handoff || !ipd->wait_for_input || ipd->shape == AX_SHAPE_NONE ||
      ipd->snap_keys.active() != AxisMeldSnapKey::None ||
      placement_snap_key(event->keymodifier) != AxisMeldSnapKey::None ||
      CTX_wm_region(C) != ipd->region || CTX_wm_view3d(C) != ipd->v3d ||
      CTX_data_mode_enum(C) != CTX_MODE_OBJECT)
  {
    return false;
  }
  const auto *rv3d = static_cast<const RegionView3D *>(ipd->region->regiondata);
  if (!rv3d || rv3d->persp != RV3D_PERSP || !rv3d->is_persp) {
    return false;
  }
  const Object *live = ED_view3d_axismeld_live_reference(C, false);
  if (!live || live != ED_view3d_axismeld_live_object(C)) {
    return false;
  }

  SnapObjectParams params{};
  params.snap_target_select = SCE_SNAP_TARGET_ALL;
  params.axismeld_live_target = live->id.session_uid;
  float mouse[2], point[3], normal[3], matrix[4][4];
  WM_event_drag_start_mval_fl(event, ipd->region, mouse);
  Depsgraph *graph = CTX_data_ensure_evaluated_depsgraph(C);
  SnapObjectContext *snap = snap_object_context_create();
  const eSnapMode hit = snap_object_project_view3d_ex(snap,
                                                       graph,
                                                       ipd->region,
                                                       ipd->v3d,
                                                       SCE_SNAP_TO_FACE,
                                                       &params,
                                                       nullptr,
                                                       mouse,
                                                       nullptr,
                                                       nullptr,
                                                       point,
                                                       normal,
                                                       nullptr,
                                                       nullptr,
                                                       matrix,
                                                       nullptr);
  snap_object_context_destroy(snap);
  if (hit != SCE_SNAP_TO_FACE || !is_finite_v3(point) || !is_finite_v3(normal) ||
      !(normalize_v3(normal) > 0.0f))
  {
    return false;
  }

  float eye[3];
  sub_v3_v3v3(eye, rv3d->viewinv[3], point);
  normalize_v3(eye);
  const float facing = dot_v3v3(normal, eye);
  if (!(fabsf(facing) >= eps_view_align) ||
      !(fabsf(dot_v3v3(normal, rv3d->viewinv[2])) >= eps_view_align))
  {
    return false;
  }
  if (facing < 0.0f) {
    negate_v3(normal);
  }

  /* Prefer the Live object's corresponding in-plane axis, even with non-uniform scale. */
  float basis[3][3];
  const int x = (axis + 1) % 3, y = (axis + 2) % 3;
  copy_v3_v3(basis[axis], normal);
  for (int i = 0; i < 3; i++) {
    float tangent[3];
    normalize_v3_v3(tangent, matrix[(x + i) % 3]);
    cross_v3_v3v3(basis[y], normal, tangent);
    if (normalize_v3(basis[y]) > eps_view_align && is_finite_v3(basis[y])) {
      cross_v3_v3v3(basis[x], basis[y], normal);
      copy_m3_m3(ipd->matrix_orient, basis);
      copy_v3_v3(ipd->co_src, point);
      return true;
    }
  }
  return false;
}

static void view3d_interactive_add_begin(bContext *C, wmOperator *op, const wmEvent *event)
{
  V3DSnapCursorState *snap_state = ED_view3d_cursor_snap_state_active_get();
  ToolSettings *tool_settings = CTX_data_tool_settings(C);

  const int plane_axis = tool_settings->plane_axis;

  const enum ePlace_Origin plane_origin[2] = {
      ePlace_Origin(RNA_enum_get(op->ptr, "plane_origin_base")),
      ePlace_Origin(RNA_enum_get(op->ptr, "plane_origin_depth")),
  };
  const enum ePlace_Aspect plane_aspect[2] = {
      ePlace_Aspect(RNA_enum_get(op->ptr, "plane_aspect_base")),
      ePlace_Aspect(RNA_enum_get(op->ptr, "plane_aspect_depth")),
  };

  InteractivePlaceData *ipd = static_cast<InteractivePlaceData *>(op->customdata);

  ipd->launch_event = WM_userdef_event_type_from_keymap_type(event->type);

  V3DSnapCursorState *snap_state_new = ED_view3d_cursor_snap_state_create();
  if (snap_state_new) {
    ipd->snap_state = snap_state = snap_state_new;
    if (ipd->shape != AX_SHAPE_NONE && !ipd->snap_keys.size &&
        !(event->modifier & (KM_CTRL | KM_ALT | KM_OSKEY)) &&
        !(event->keymodifier == EVT_CKEY && (event->modifier & KM_SHIFT)))
    {
      ipd->snap_keys.press(placement_snap_key(event->keymodifier));
    }
    placement_target_update(ipd);

    /* For drag events, update the location since it will be set from the drag-start.
     * This is needed as cursor-drawing doesn't deal with drag events and will use
     * the current cursor location instead of the drag-start. */
    if (event->val == KM_PRESS_DRAG || (ipd->maya_handoff && ipd->wait_for_input)) {
      /* Set this flag so snapping always updated. */
      int mval[2];
      WM_event_drag_start_mval(event, ipd->region, mval);

      /* Be sure to also compute the #V3DSnapCursorData.plane_omat. */
      snap_state->draw_plane = true;

      ED_view3d_cursor_snap_data_update(snap_state_new, C, ipd->region, mval);
    }
  }

  snap_state->draw_point = true;
  snap_state->draw_plane = true;
  ipd->is_snap_found =
      view3d_interactive_add_calc_snap(
          C, event, ipd->co_src, ipd->matrix_orient, &ipd->use_snap, &ipd->is_snap_invert) != 0;

  ipd->live_base = placement_live_base(C, ipd, event, plane_axis);
  snap_state->draw_plane = false;
  ED_view3d_cursor_snap_state_prevpoint_set(snap_state, ipd->co_src);

  ipd->orient_axis = plane_axis;
  for (int i = 0; i < 2; i++) {
    ipd->step[i].is_centered_init = (plane_origin[i] == PLACE_ORIGIN_CENTER);
    ipd->step[i].is_centered = ipd->step[i].is_centered_init;

    ipd->step[i].is_fixed_aspect_init = (plane_aspect[i] == PLACE_ASPECT_FIXED);
    ipd->step[i].is_fixed_aspect = ipd->step[i].is_fixed_aspect_init;
  }

  ipd->step_index = STEP_BASE;
  if (ipd->default_modifiers) {
    auto &base = ipd->step[STEP_BASE];
    if (event->modifier & (ipd->center_ctrl ? KM_CTRL : KM_ALT)) {
      base.is_centered = !base.is_centered;
    }
    if (event->modifier & KM_SHIFT) {
      base.is_fixed_aspect = ipd->adjust_rate || !base.is_fixed_aspect;
    }
  }

  ipd->snap_to_ptr = &tool_settings->snap_mode_tools;
  if (*ipd->snap_to_ptr == SCE_SNAP_TO_NONE) {
    ipd->snap_to_ptr = &tool_settings->snap_mode;
  }
  ipd->snap_to_restore = *ipd->snap_to_ptr;

  plane_from_point_normal_v3(ipd->step[0].plane, ipd->co_src, ipd->matrix_orient[plane_axis]);

  copy_v3_v3(ipd->step[0].co_dst, ipd->co_src);

  {
    RegionView3D *rv3d = static_cast<RegionView3D *>(ipd->region->regiondata);
    const float view_axis_dot = fabsf(dot_v3v3(rv3d->viewinv[2], ipd->matrix_orient[plane_axis]));
    ipd->step[STEP_BASE].is_degenerate_view_align = view_axis_dot < eps_view_align;
    ipd->step[STEP_DEPTH].is_degenerate_view_align = fabsf(view_axis_dot - 1.0f) < eps_view_align;

    float view_axis[3];
    normalize_v3_v3(view_axis, rv3d->viewinv[2]);
    plane_from_point_normal_v3(ipd->view_plane, ipd->co_src, view_axis);
  }

  if (ipd->step[STEP_BASE].is_degenerate_view_align ||
      ipd->step[STEP_DEPTH].is_degenerate_view_align)
  {
    RegionView3D *rv3d = static_cast<RegionView3D *>(ipd->region->regiondata);
    float axis_view[3];
    add_v3_v3v3(axis_view, rv3d->viewinv[0], rv3d->viewinv[1]);
    normalize_v3(axis_view);

    /* Setup fallback axes. */
    for (int i = 0; i < 2; i++) {
      if (ipd->step[i].is_degenerate_view_align) {
        const int degenerate_axis =
            (i == STEP_BASE) ?
                /* For #STEP_BASE find the orient axis that align to the view. */
                dot_v3_array_find_max_index(ipd->matrix_orient, 3, rv3d->viewinv[2], false) :
                /* For #STEP_DEPTH the orient axis is always view aligned when degenerate. */
                ipd->orient_axis;

        float axis_fallback[4][3];
        const int x_axis = (degenerate_axis + 1) % 3;
        const int y_axis = (degenerate_axis + 2) % 3;

        /* Assign 4x diagonal axes, find which one is closest to the viewport diagonal
         * bottom left to top right, for a predictable direction from a user perspective. */
        add_v3_v3v3(axis_fallback[0], ipd->matrix_orient[x_axis], ipd->matrix_orient[y_axis]);
        sub_v3_v3v3(axis_fallback[1], ipd->matrix_orient[x_axis], ipd->matrix_orient[y_axis]);
        negate_v3_v3(axis_fallback[2], axis_fallback[0]);
        negate_v3_v3(axis_fallback[3], axis_fallback[1]);

        const int axis_best = dot_v3_array_find_max_index(axis_fallback, 4, axis_view, true);
        normalize_v3_v3(ipd->step[i].degenerate_diagonal, axis_fallback[axis_best]);
        ipd->step[i].degenerate_axis = degenerate_axis;

        /* `degenerate_view_plane_fallback` is used to map cursor motion from a view aligned
         * plane back onto the view aligned plane.
         *
         * The dot product check below ensures cursor motion
         * isn't inverted from a user perspective. */
        const bool degenerate_axis_is_flip = dot_v3v3(ipd->matrix_orient[degenerate_axis],
                                                      ((i == STEP_BASE) ?
                                                           ipd->step[i].degenerate_diagonal :
                                                           rv3d->viewinv[2])) < 0.0f;

        copy_v3_v3(ipd->step[i].degenerate_diagonal_display, ipd->step[i].degenerate_diagonal);
        if (degenerate_axis_is_flip) {
          negate_v3(ipd->step[i].degenerate_diagonal_display);
        }
      }
    }
  }

  ipd->draw_handle_view = ED_region_draw_cb_activate(
      ipd->region->runtime->type, draw_primitive_view, ipd, REGION_DRAW_POST_VIEW);

  ED_region_tag_redraw(ipd->region);

  /* Setup the primitive type. */
  {
    PropertyRNA *prop = RNA_struct_find_property(op->ptr, "primitive_type");
    if (RNA_property_is_set(op->ptr, prop)) {
      ipd->primitive_type = ePlace_PrimType(RNA_property_enum_get(op->ptr, prop));
      ipd->use_tool = false;
    }
    else {
      ipd->use_tool = true;

      /* Get from the tool, a bit of a non-standard way of operating. */
      const bToolRef *tref = ipd->area->runtime.tool;
      if (tref && STREQ(tref->idname, "builtin.primitive_cube_add")) {
        ipd->primitive_type = PLACE_PRIMITIVE_TYPE_CUBE;
      }
      else if (tref && STREQ(tref->idname, "builtin.primitive_cylinder_add")) {
        ipd->primitive_type = PLACE_PRIMITIVE_TYPE_CYLINDER;
      }
      else if (tref && STREQ(tref->idname, "builtin.primitive_cone_add")) {
        ipd->primitive_type = PLACE_PRIMITIVE_TYPE_CONE;
      }
      else if (tref && STREQ(tref->idname, "builtin.primitive_uv_sphere_add")) {
        ipd->primitive_type = PLACE_PRIMITIVE_TYPE_SPHERE_UV;
      }
      else if (tref && STREQ(tref->idname, "builtin.primitive_ico_sphere_add")) {
        ipd->primitive_type = PLACE_PRIMITIVE_TYPE_SPHERE_ICO;
      }
      else if (tref && STREQ(tref->idname, "builtin.primitive_quad_sphere_add")) {
        ipd->primitive_type = PLACE_PRIMITIVE_TYPE_SPHERE_QUAD;
      }
      else {
        /* If the user runs this as an operator they should set the 'primitive_type',
         * however running from operator search will end up at this point. */
        ipd->primitive_type = PLACE_PRIMITIVE_TYPE_CUBE;
        ipd->use_tool = false;
      }
    }
  }
}

enum {
  PLACE_MODAL_SNAP_ON,
  PLACE_MODAL_SNAP_OFF,
  PLACE_MODAL_FIXED_ASPECT_ON,
  PLACE_MODAL_FIXED_ASPECT_OFF,
  PLACE_MODAL_PIVOT_CENTER_ON,
  PLACE_MODAL_PIVOT_CENTER_OFF,
};

static void placement_modifier_setup(bContext *C, wmOperator *op, InteractivePlaceData *ipd)
{
  if (ipd->shape == AX_SHAPE_NONE || !op->type->modalkeymap) {
    return;
  }
  wmWindowManager *wm = CTX_wm_manager(C);
  const wmKeyMap *map = WM_keymap_active(wm, op->type->modalkeymap);
  if (!map || (map->flag & KEYMAP_USER_MODIFIED)) {
    return;
  }
  const wmKeyMapItem *snap = WM_modalkeymap_find_propvalue(map, PLACE_MODAL_SNAP_ON);
  const wmKeyMapItem *center = WM_modalkeymap_find_propvalue(map, PLACE_MODAL_PIVOT_CENTER_ON);
  const wmKeyMapItem *aspect = WM_modalkeymap_find_propvalue(map, PLACE_MODAL_FIXED_ASPECT_ON);
  if (!snap || !center || !aspect ||
      !ELEM(snap->type, EVT_LEFTCTRLKEY, EVT_RIGHTCTRLKEY) ||
      !ELEM(center->type, EVT_LEFTALTKEY, EVT_RIGHTALTKEY) ||
      !ELEM(aspect->type, EVT_LEFTSHIFTKEY, EVT_RIGHTSHIFTKEY))
  {
    return;
  }
  ipd->default_modifiers = true;
  if (ipd->nurbs == NURBS_DISABLED) {
    const wmKeyMap *cursor_map = WM_keymap_find_all(
        wm, "Generic Gizmo Tweak Modal Map", SPACE_EMPTY, RGN_TYPE_WINDOW);
    ipd->adjust_rate = cursor_map && !(cursor_map->flag & KEYMAP_USER_MODIFIED);
    ipd->center_ctrl = ipd->adjust_rate && ipd->primitive_type == PLACE_PRIMITIVE_TYPE_CUBE &&
                       ipd->shape != AX_SHAPE_DISC;
  }
}

/* A swap is its own inverse. Use the same mapping for the event and the status hint. */
static int placement_action(const InteractivePlaceData *ipd, const int action)
{
  if (ipd->center_ctrl || placement_adjusting(ipd)) {
    switch (action) {
      case PLACE_MODAL_SNAP_ON:
        return PLACE_MODAL_PIVOT_CENTER_ON;
      case PLACE_MODAL_SNAP_OFF:
        return PLACE_MODAL_PIVOT_CENTER_OFF;
      case PLACE_MODAL_PIVOT_CENTER_ON:
        return PLACE_MODAL_SNAP_ON;
      case PLACE_MODAL_PIVOT_CENTER_OFF:
        return PLACE_MODAL_SNAP_OFF;
    }
  }
  return action;
}

static void view3d_interactive_add_status(wmOperator *op, bContext *C)
{
  InteractivePlaceData *ipd = static_cast<InteractivePlaceData *>(op->customdata);
  WorkspaceStatus status(C);
  const auto rate_hint = [&]() {
    status.item(IFACE_("Fine Adjustment"), ICON_EVENT_CTRL);
    status.item(IFACE_("Fast Adjustment"), ICON_EVENT_SHIFT);
  };
  if (ipd->detail_step) {
    char value[128];
    if (ipd->shape == AX_SHAPE_PIPE) {
      const float radius = len_v3v3(ipd->co_src, ipd->step[STEP_BASE].co_dst);
      BLI_snprintf(value,
                   sizeof(value),
                   "%s  %.5g",
                   IFACE_("Drag Wall Thickness"),
                   placement_wall(ipd, radius));
    }
    else {
      BLI_snprintf(value, sizeof(value), "%s  %d", IFACE_("Drag Coil Count"), placement_coils(ipd));
    }
    status.item(value, ICON_MOUSE_LMB_DRAG);
    status.item(IFACE_("Use Default"), ICON_MOUSE_LMB);
    status.item(IFACE_("Finish Primitive"), ICON_EVENT_RETURN);
    if (placement_adjusting(ipd)) {
      rate_hint();
    }
    status.item(IFACE_("Cancel"), ICON_EVENT_ESC);
    return;
  }
  const char *action;
  if (ipd->step_index == STEP_DEPTH) {
    action = ipd->shape == AX_SHAPE_TORUS ? IFACE_("Drag Section Radius") :
             ipd->shape == AX_SHAPE_NONE ? IFACE_("Define Depth") :
                                           IFACE_("Drag Height");
  }
  else if (placement_radial(ipd)) {
    action = ipd->shape == AX_SHAPE_TORUS && ipd->nurbs == NURBS_DISABLED ?
                 IFACE_("Drag Major Radius") :
                 IFACE_("Drag Radius");
  }
  else {
    action = IFACE_("Define Base");
  }
  status.item(action, ipd->shape == AX_SHAPE_NONE ? ICON_MOUSE_MOVE : ICON_MOUSE_LMB_DRAG);
  if (ipd->shape != AX_SHAPE_NONE && ipd->nurbs == NURBS_DISABLED) {
    status.item(ipd->step_index == STEP_BASE ? IFACE_("Create at Default Size") :
                                               IFACE_("Use Default"),
                ICON_MOUSE_LMB);
    if (!ipd->wait_for_input) {
      status.item(IFACE_("Finish Primitive"), ICON_EVENT_RETURN);
    }
  }
  status.item(IFACE_("Cancel"), ICON_EVENT_ESC);
  if (placement_adjusting(ipd)) {
    rate_hint();
  }
  else if (!placement_radial(ipd) ||
           (placement_radial_depth(ipd) && ipd->step_index == STEP_DEPTH))
  {
    status.opmodal(IFACE_("Fixed Aspect"),
                   op->type,
                   PLACE_MODAL_FIXED_ASPECT_ON,
                   ipd->step[ipd->step_index].is_fixed_aspect);
    if (!placement_radial(ipd)) {
      status.opmodal(IFACE_("Center Pivot"),
                     op->type,
                     placement_action(ipd, PLACE_MODAL_PIVOT_CENTER_ON),
                     ipd->step[ipd->step_index].is_centered);
    }
  }
  switch (ipd->snap_keys.active()) {
    case AxisMeldSnapKey::Grid:
      status.item(IFACE_("Snap to Grid"), ICON_EVENT_X);
      break;
    case AxisMeldSnapKey::Vertex:
      status.item(IFACE_("Snap to Vertices"), ICON_EVENT_V);
      break;
    case AxisMeldSnapKey::Curve:
      status.item(IFACE_("Snap to Curves"), ICON_EVENT_C);
      break;
    default:
      status.opmodal(IFACE_("Snap"), op->type, placement_action(ipd, PLACE_MODAL_SNAP_ON), ipd->use_snap);
      break;
  }
}

static bool placement_supports_handoff(bContext *C, wmOperator *op, InteractivePlaceData *ipd)
{
  if (!CTX_wm_window(C) || !screen_maya_layout(CTX_wm_window(C)) ||
      !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || CTX_data_mode_enum(C) != CTX_MODE_OBJECT ||
      !ipd->area || !ipd->v3d || !ipd->region || ipd->region->regiontype != RGN_TYPE_WINDOW ||
      !ipd->region->regiondata || op->opm)
  {
    return false;
  }
  if (RNA_struct_property_is_set(op->ptr, "primitive_type")) {
    return ELEM(RNA_enum_get(op->ptr, "primitive_type"),
                PLACE_PRIMITIVE_TYPE_CUBE,
                PLACE_PRIMITIVE_TYPE_CYLINDER,
                PLACE_PRIMITIVE_TYPE_CONE,
                PLACE_PRIMITIVE_TYPE_SPHERE_UV);
  }
  const bToolRef *tool = ipd->area->runtime.tool;
  return tool && STR_ELEM(tool->idname,
                          "builtin.primitive_cube_add",
                          "builtin.primitive_cylinder_add",
                          "builtin.primitive_cone_add",
                          "builtin.primitive_uv_sphere_add");
}

/* Use the preview's actual centered/constrained bounds, not raw mouse travel. */
static bool placement_has_dimensions(InteractivePlaceData *ipd, const bool depth)
{
  BoundBox bounds;
  const bool require_depth = depth && !ipd->click_default && !placement_one_drag(ipd);
  if (!ipd->click_default && ipd->shape == AX_SHAPE_TORUS && ipd->nurbs == NURBS_DISABLED &&
      len_v3v3(ipd->co_src, ipd->step[STEP_BASE].co_dst) > 10000.0f)
  {
    return false;
  }
  if (ipd->wait_for_input || (require_depth && ipd->step_index != STEP_DEPTH) ||
      !calc_bbox(ipd, &bounds))
  {
    return false;
  }
  for (const auto &point : bounds.vec) {
    if (!is_finite_v3(point)) {
      return false;
    }
  }
  for (const int corner : {3, 1, 4}) {
    if (!require_depth && corner == 4) {
      break;
    }
    const float length = len_v3v3(bounds.vec[0], bounds.vec[corner]);
    if (!std::isfinite(length) || length <= FLT_EPSILON) {
      return false;
    }
    if (placement_mesh_kind(ipd->shape)) {
      const float size = corner == 4 ? length : length * 0.5f;
      if (size < 0.001f || size > 10000.0f) {
        return false;
      }
    }
  }
  return true;
}

static bool placement_polygon(const InteractivePlaceData *ipd)
{
  return ipd->shape != AX_SHAPE_NONE && ipd->nurbs == NURBS_DISABLED;
}

/* The same value is previewed between strokes and accepted by click, Return or a tool change. */
static void placement_default_depth(InteractivePlaceData *ipd)
{
  if (ipd->shape == AX_SHAPE_TORUS) {
    ipd->section_radius = 0.0f;
    return;
  }
  float height = 2.0f;
  if (ipd->uniform_base) {
    BoundBox bounds;
    if (calc_bbox(ipd, &bounds)) {
      height = len_v3v3(bounds.vec[0], bounds.vec[3]);
    }
  }
  auto &depth = ipd->step[STEP_DEPTH];
  madd_v3_v3v3fl(depth.co_dst,
                 ipd->step[STEP_BASE].co_dst,
                 ipd->matrix_orient[ipd->orient_axis],
                 depth.is_centered ? height * 0.5f : height);
}

static void placement_begin_depth(InteractivePlaceData *ipd)
{
  auto &base = ipd->step[STEP_BASE];
  auto &depth = ipd->step[STEP_DEPTH];
  copy_v3_v3(depth.co_dst, base.co_dst);
  ipd->step_index = STEP_DEPTH;
  if (ipd->uniform_base) {
    depth.is_centered = ipd->uniform_center;
  }
  else if (base.is_centered != base.is_centered_init) {
    depth.is_centered = !depth.is_centered;
  }
  if (!placement_adjusting(ipd) && base.is_fixed_aspect != base.is_fixed_aspect_init) {
    depth.is_fixed_aspect = !depth.is_fixed_aspect;
  }
  if (placement_polygon(ipd)) {
    placement_default_depth(ipd);
  }
}

static void placement_skip_remaining(InteractivePlaceData *ipd)
{
  if (!placement_polygon(ipd) || placement_one_drag(ipd) || ipd->detail_step) {
    return;
  }
  if (ipd->step_index == STEP_BASE) {
    placement_begin_depth(ipd);
  }
  else if (ipd->second_drag && !ipd->dragged) {
    placement_default_depth(ipd);
  }
}

static bool placement_can_finish(InteractivePlaceData *ipd)
{
  if (!placement_polygon(ipd)) {
    return placement_has_dimensions(ipd, true);
  }
  if (ipd->wait_for_input || (ipd->step_index == STEP_BASE && !ipd->dragged)) {
    return false;
  }
  /* Probing a menu must not start a depth stroke, update snap state or finish anything. */
  InteractivePlaceData preview = *ipd;
  placement_skip_remaining(&preview);
  return placement_has_dimensions(&preview, true);
}

static wmToolHandoff placement_handoff(wmOperator *op, const int action)
{
  if (action >= 0) {
    /* Keep the placement map's snap, aspect and pivot actions. */
    return wmToolHandoff::Keep;
  }
  auto *ipd = static_cast<InteractivePlaceData *>(op->customdata);
  if (ipd && ipd->completion_ring) {
    return wmToolHandoff::Consume;
  }
  return ipd && placement_can_finish(ipd) ? wmToolHandoff::Confirm : wmToolHandoff::Discard;
}

static void placement_shelf_redraw(bContext *C, const InteractivePlaceData *ipd)
{
  wmWindow *window = CTX_wm_window(C);
  if (window && ipd->shape != AX_SHAPE_NONE) {
    for (ScrArea &area : window->global_areas.areabase) {
      if (area.spacetype == SPACE_TOPBAR) {
        ED_area_tag_redraw(&area);
      }
    }
  }
}

static wmOperatorStatus view3d_interactive_add_invoke(bContext *C,
                                                      wmOperator *op,
                                                      const wmEvent *event)
{
  const bool wait_for_input = RNA_boolean_get(op->ptr, "wait_for_input");

  InteractivePlaceData *ipd = MEM_new_zeroed<InteractivePlaceData>(__func__);
  op->customdata = ipd;

  ipd->scene = CTX_data_scene(C);
  ipd->area = CTX_wm_area(C);
  ipd->region = CTX_wm_region(C);
  ipd->v3d = CTX_wm_view3d(C);
  ipd->maya_handoff = placement_supports_handoff(C, op, ipd);
  ipd->nurbs = NurbsPlacement(RNA_enum_get(op->ptr, "axismeld_nurbs"));
  ipd->shape = PlacementShape(RNA_enum_get(op->ptr, "axismeld_shape"));
  const bool repeat_mesh = RNA_boolean_get(op->ptr, "axismeld_repeat");
  if (ipd->nurbs != NURBS_DISABLED || ipd->shape != AX_SHAPE_NONE || repeat_mesh) {
    const Collection *collection = CTX_data_collection(C);
    const int primitive = RNA_enum_get(op->ptr, "primitive_type");
    if (!ipd->maya_handoff || !wait_for_input || !collection ||
        !RNA_struct_property_is_set(op->ptr, "primitive_type") ||
        (repeat_mesh && (ipd->nurbs != NURBS_DISABLED || ipd->shape == AX_SHAPE_NONE)) ||
        ((placement_flat(ipd) || ipd->shape == AX_SHAPE_DISC) &&
         primitive != PLACE_PRIMITIVE_TYPE_CUBE) ||
        (ipd->shape == AX_SHAPE_PYRAMID && primitive != PLACE_PRIMITIVE_TYPE_CONE) ||
        (placement_radial_depth(ipd) && primitive != PLACE_PRIMITIVE_TYPE_CYLINDER) ||
        (ELEM(ipd->shape, AX_SHAPE_SOCCER_BALL, AX_SHAPE_PLATONIC) &&
         primitive != PLACE_PRIMITIVE_TYPE_SPHERE_UV) ||
        (ipd->nurbs != NURBS_DISABLED &&
         (placement_radial_depth(ipd) ||
          ELEM(ipd->shape, AX_SHAPE_DISC, AX_SHAPE_PYRAMID, AX_SHAPE_SOCCER_BALL, AX_SHAPE_PLATONIC))) ||
        (ipd->shape == AX_SHAPE_TORUS && primitive != PLACE_PRIMITIVE_TYPE_CYLINDER) ||
        (ELEM(ipd->shape, AX_SHAPE_SQUARE, AX_SHAPE_CIRCLE) && ipd->nurbs == NURBS_DISABLED))
    {
      MEM_delete(ipd);
      op->customdata = nullptr;
      return OPERATOR_CANCELLED;
    }
    ipd->repeat = repeat_mesh || ipd->nurbs == NURBS_REPEAT;
    ipd->primitive_type = ePlace_PrimType(primitive);
    placement_modifier_setup(C, op, ipd);
    ipd->collection_uid = collection->id.session_uid;
  }

  if (wait_for_input) {
    ipd->wait_for_input = true;
    placement_snap_begin(C, ipd);
/* TODO: support snapping when not using with tool. */
#if 0
    WM_gizmo_group_type_ensure(view3d_gzgt_placement_id);
#endif
  }
  else {
    view3d_interactive_add_begin(C, op, event);
  }

  wmEventHandler_Op *handler = WM_event_add_modal_handler(C, op);
  if (ipd->maya_handoff) {
    WM_modal_tool_handoff_set(handler, placement_handoff);
    placement_shelf_redraw(C, ipd);
  }

  view3d_interactive_add_status(op, C);

  return OPERATOR_RUNNING_MODAL;
}

static void view3d_interactive_add_exit(bContext *C, wmOperator *op)
{
  InteractivePlaceData *ipd = static_cast<InteractivePlaceData *>(op->customdata);
  placement_shelf_redraw(C, ipd);
  axismeld::completion_end(ipd->completion_ring);
  if (ipd->snap_state) {
    ED_view3d_cursor_snap_state_free(ipd->snap_state);
  }

  if (ipd->region != nullptr) {
    if (ipd->draw_handle_view != nullptr) {
      ED_region_draw_cb_exit(ipd->region->runtime->type, ipd->draw_handle_view);
    }
    ED_region_tag_redraw(ipd->region);
  }

  ED_workspace_status_text(C, "");

  MEM_delete(ipd);
}

static bool placement_mesh_properties(bContext *C,
                                      const InteractivePlaceData *ipd,
                                      PointerRNA *props,
                                      const char *kind,
                                      const float location[3],
                                      const float rotation[3],
                                      const float scale[3])
{
  PropertyRNA *kind_prop = RNA_struct_find_property(props, "kind");
  int value;
  if (!kind_prop || !RNA_property_enum_value(C, props, kind_prop, kind, &value) ||
      !RNA_struct_find_property(props, "use_placement") ||
      !RNA_struct_find_property(props, "placement_location") ||
      !RNA_struct_find_property(props, "placement_rotation"))
  {
    return false;
  }
  RNA_property_enum_set(props, kind_prop, value);
  RNA_boolean_set(props, "use_placement", true);
  RNA_boolean_set(props, "show_options", false);
  RNA_float_set_array(props, "placement_location", location);
  RNA_float_set_array(props, "placement_rotation", rotation);
  const float radius = scale[0];
  RNA_float_set(props, "radius", radius);
  if (ipd->shape == AX_SHAPE_PLATONIC) {
    RNA_enum_set_identifier(C, props, "solid", "DODECA");
    RNA_enum_set_identifier(C, props, "size_by", "RADIUS");
  }
  else if (placement_has_detail(ipd)) {
    const float height = 2.0f * scale[2];
    RNA_float_set(props, "height", height);
    if (ipd->shape == AX_SHAPE_PIPE) {
      RNA_float_set(props, "wall", placement_wall(ipd, radius));
      RNA_int_set(props, "segments", 20);
    }
    else {
      const int coils = placement_coils(ipd);
      RNA_int_set(props, "coils", coils);
      RNA_float_set(props, "wire", placement_wire(radius, height, coils));
      RNA_int_set(props, "segments", 8);
      RNA_int_set(props, "steps", 50);
      RNA_boolean_set(props, "reverse", false);
    }
  }
  return true;
}

/* Each completed shape uses a native undo step. Keep only the placement handler for repeats. */
static wmOperatorStatus placement_add_axismeld(bContext *C,
                                               wmOperator *op,
                                               const float location[3],
                                               const float rotation[3],
                                               const float scale[3],
                                               const bool tool_switch)
{
  auto *ipd = static_cast<InteractivePlaceData *>(op->customdata);
  const auto current = [&]() {
    const Collection *collection = CTX_data_collection(C);
    return collection && collection->id.session_uid == ipd->collection_uid &&
           CTX_data_scene(C) == ipd->scene && CTX_wm_area(C) == ipd->area &&
           CTX_wm_region(C) == ipd->region && CTX_wm_view3d(C) == ipd->v3d &&
           placement_supports_handoff(C, op, ipd);
  };
  const PlacementShape shape = ipd->shape;
  const NurbsPlacement nurbs = ipd->nurbs;
  const bool mesh = nurbs == NURBS_DISABLED;
  const bool repeat = ipd->repeat;
  const char *kind;
  const char *mesh_op;
  switch (ipd->primitive_type) {
    case PLACE_PRIMITIVE_TYPE_CUBE:
      mesh_op = placement_flat(ipd) ? "MESH_OT_primitive_plane_add" : "MESH_OT_primitive_cube_add";
      if (shape == AX_SHAPE_CIRCLE) {
        kind = "CIRCLE";
      }
      else if (shape == AX_SHAPE_SQUARE) {
        kind = "SQUARE";
      }
      else {
        kind = shape == AX_SHAPE_PLANE ? "PLANE" : "CUBE";
      }
      break;
    case PLACE_PRIMITIVE_TYPE_CYLINDER:
      mesh_op = shape == AX_SHAPE_TORUS ? "MESH_OT_primitive_torus_add" :
                                         "MESH_OT_primitive_cylinder_add";
      kind = shape == AX_SHAPE_TORUS ? "TORUS" : "CYLINDER";
      break;
    case PLACE_PRIMITIVE_TYPE_CONE:
      mesh_op = "MESH_OT_primitive_cone_add";
      kind = "CONE";
      break;
    case PLACE_PRIMITIVE_TYPE_SPHERE_UV:
      mesh_op = "MESH_OT_primitive_uv_sphere_add";
      kind = "SPHERE";
      break;
    default:
      view3d_interactive_add_exit(C, op);
      return OPERATOR_CANCELLED;
  }
  const char *mesh_kind = placement_mesh_kind(shape);
  if (mesh_kind) {
    mesh_op = "MESH_OT_axismeld_m3_polygon_extra";
  }
  else if (shape == AX_SHAPE_DISC) {
    mesh_op = "MESH_OT_primitive_circle_add";
  }
  else if (shape == AX_SHAPE_PRISM) {
    mesh_op = "MESH_OT_primitive_cone_add";
  }
  wmOperatorType *ot = WM_operatortype_find(
      mesh ? mesh_op : "CURVE_OT_axismeld_nurbs_primitive", true);
  if (!ot || !current() || !WM_operator_poll(C, ot)) {
    view3d_interactive_add_exit(C, op);
    return OPERATOR_CANCELLED;
  }

  PointerRNA props = WM_operator_properties_create_ptr(ot);
  if (mesh_kind) {
    if (!placement_mesh_properties(C, ipd, &props, mesh_kind, location, rotation, scale)) {
      WM_operator_properties_free(&props);
      view3d_interactive_add_exit(C, op);
      return OPERATOR_CANCELLED;
    }
  }
  else if (mesh) {
    RNA_enum_set_identifier(C, &props, "align", "WORLD");
    RNA_float_set_array(&props, "location", location);
    RNA_float_set_array(&props, "rotation", rotation);
    if (shape == AX_SHAPE_DISC) {
      RNA_boolean_set(&props, "enter_editmode", false);
      RNA_enum_set_identifier(C, &props, "fill_type", "NGON");
      RNA_int_set(&props, "vertices", 32);
      RNA_float_set(&props, "radius", scale[0]);
    }
    else if (ELEM(shape, AX_SHAPE_PYRAMID, AX_SHAPE_PRISM)) {
      const bool pyramid = shape == AX_SHAPE_PYRAMID;
      RNA_boolean_set(&props, "enter_editmode", false);
      RNA_enum_set_identifier(C, &props, "end_fill_type", "NGON");
      RNA_int_set(&props, "vertices", pyramid ? 4 : 3);
      RNA_float_set(&props, "radius1", scale[0]);
      RNA_float_set(&props, "radius2", pyramid ? 0.0f : scale[0]);
      RNA_float_set(&props, "depth", 2.0f * scale[2]);
    }
    else if (shape == AX_SHAPE_TORUS) {
      const float major = scale[0] - scale[2];
      const float section = scale[2];
      if (major <= section || major > 10000.0f || section <= FLT_EPSILON ||
          !RNA_struct_find_property(&props, "major_radius") ||
          !RNA_struct_find_property(&props, "minor_radius"))
      {
        WM_operator_properties_free(&props);
        view3d_interactive_add_exit(C, op);
        return OPERATOR_CANCELLED;
      }
      RNA_enum_set_identifier(C, &props, "mode", "MAJOR_MINOR");
      RNA_float_set(&props, "major_radius", major);
      RNA_float_set(&props, "minor_radius", section);
    }
    else {
      RNA_float_set_array(&props, "scale", scale);
      RNA_boolean_set(&props, "enter_editmode", false);
      if (ipd->primitive_type == PLACE_PRIMITIVE_TYPE_CUBE) {
        RNA_float_set(&props, "size", 2.0f);
        if (shape == AX_SHAPE_PLANE) {
          RNA_boolean_set(&props, "axismeld_placement", true);
        }
      }
      else {
        if (ipd->primitive_type == PLACE_PRIMITIVE_TYPE_CONE) {
          RNA_float_set(&props, "radius1", 1.0f);
          RNA_float_set(&props, "radius2", 0.0f);
        }
        else {
          RNA_float_set(&props, "radius", 1.0f);
        }
        if (ipd->primitive_type != PLACE_PRIMITIVE_TYPE_SPHERE_UV) {
          RNA_float_set(&props, "depth", 2.0f);
        }
      }
    }
  }
  else {
    PropertyRNA *kind_prop = RNA_struct_find_property(&props, "kind");
    int value;
    /* Never substitute a cursor primitive if the scripts do not support this placement. */
    if (!kind_prop || !RNA_property_enum_value(C, &props, kind_prop, kind, &value) ||
        !RNA_struct_find_property(&props, "placement_scale") ||
        !RNA_struct_find_property(&props, "placement_location") ||
        !RNA_struct_find_property(&props, "placement_rotation"))
    {
      WM_operator_properties_free(&props);
      view3d_interactive_add_exit(C, op);
      return OPERATOR_CANCELLED;
    }
    RNA_property_enum_set(&props, kind_prop, value);
    RNA_float_set_array(&props, "placement_location", location);
    RNA_float_set_array(&props, "placement_rotation", rotation);
    RNA_float_set_array(&props, "placement_scale", scale);
  }
  const wmOperatorStatus result = WM_operator_name_call_ptr(
      C, ot, wm::OpCallContext::ExecDefault, &props, nullptr);
  WM_operator_properties_free(&props);
  const bool again = (result & OPERATOR_FINISHED) && !tool_switch && repeat && current();
  const unsigned int collection_uid = ipd->collection_uid;
  const AxisMeldSnapKeys held = ipd->snap_keys;
  view3d_interactive_add_exit(C, op);
  if (!again) {
    return (result & OPERATOR_FINISHED) ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
  }
  auto *next = MEM_new_zeroed<InteractivePlaceData>(__func__);
  op->customdata = next;
  next->scene = CTX_data_scene(C);
  next->area = CTX_wm_area(C);
  next->region = CTX_wm_region(C);
  next->v3d = CTX_wm_view3d(C);
  next->maya_handoff = true;
  next->nurbs = nurbs;
  next->primitive_type = ePlace_PrimType(RNA_enum_get(op->ptr, "primitive_type"));
  next->shape = shape;
  next->repeat = repeat;
  next->snap_keys = held;
  placement_modifier_setup(C, op, next);
  next->collection_uid = collection_uid;
  next->wait_for_input = true;
  placement_snap_begin(C, next);
  view3d_interactive_add_status(op, C);
  return OPERATOR_RUNNING_MODAL;
}

static void view3d_interactive_add_cancel(bContext *C, wmOperator *op)
{
  auto *ipd = static_cast<InteractivePlaceData *>(op->customdata);
  if (ipd->maya_handoff && ipd->shape == AX_SHAPE_NONE && ipd->snap_to_ptr &&
      ipd->scene == CTX_data_scene(C))
  {
    ToolSettings *ts = CTX_data_tool_settings(C);
    if (ts && ELEM(ipd->snap_to_ptr, &ts->snap_mode, &ts->snap_mode_tools)) {
      *ipd->snap_to_ptr = ipd->snap_to_restore;
    }
  }
  view3d_interactive_add_exit(C, op);
}

void viewplace_modal_keymap(wmKeyConfig *keyconf)
{
  static const EnumPropertyItem modal_items[] = {
      {PLACE_MODAL_SNAP_ON, "SNAP_ON", 0, "Snap On", ""},
      {PLACE_MODAL_SNAP_OFF, "SNAP_OFF", 0, "Snap Off", ""},
      {PLACE_MODAL_FIXED_ASPECT_ON, "FIXED_ASPECT_ON", 0, "Fixed Aspect On", ""},
      {PLACE_MODAL_FIXED_ASPECT_OFF, "FIXED_ASPECT_OFF", 0, "Fixed Aspect Off", ""},
      {PLACE_MODAL_PIVOT_CENTER_ON, "PIVOT_CENTER_ON", 0, "Center Pivot On", ""},
      {PLACE_MODAL_PIVOT_CENTER_OFF, "PIVOT_CENTER_OFF", 0, "Center Pivot Off", ""},
      {0, nullptr, 0, nullptr, nullptr},
  };

  const char *keymap_name = "View3D Placement Modal";
  wmKeyMap *keymap = WM_modalkeymap_find(keyconf, keymap_name);

  /* This function is called for each space-type, only needs to add map once. */
  if (keymap && keymap->modal_items) {
    return;
  }

  keymap = WM_modalkeymap_ensure(keyconf, keymap_name, modal_items);

  WM_modalkeymap_assign(keymap, "VIEW3D_OT_interactive_add");
}

/* Measure the second drag from its own press, even when the pointer was moved between drags. */
static bool placement_drag_point(InteractivePlaceData *ipd,
                                 const StepIndex index,
                                 const float mval[2],
                                 float r_point[3])
{
  const auto &step = ipd->step[index];
  if (ipd->is_snap_found) {
    closest_to_plane_normalized_v3(r_point, step.plane, ipd->snap_co);
    return true;
  }
  if (!view3d_win_to_3d_on_plane_maybe_fallback(ipd->region,
                                               step.plane,
                                               mval,
                                               step.is_degenerate_view_align ? ipd->view_plane : nullptr,
                                               r_point))
  {
    return false;
  }
  if (index == STEP_DEPTH && ipd->shape != AX_SHAPE_NONE) {
    return true;
  }
  if (ipd->snap_keys.active() == AxisMeldSnapKey::Grid) {
    idp_snap_calc_incremental(ipd->scene, ipd->v3d, ipd->region, nullptr, r_point);
  }
  else if (ipd->snap_keys.active() == AxisMeldSnapKey::None && ipd->use_snap &&
           (ipd->snap_to_restore & (SCE_SNAP_TO_GRID | SCE_SNAP_TO_INCREMENT)))
  {
    idp_snap_calc_incremental(ipd->scene, ipd->v3d, ipd->region, ipd->co_src, r_point);
  }
  return true;
}

static void placement_cursor_update(bContext *C,
                                    InteractivePlaceData *ipd,
                                    const wmEvent *event,
                                    const bool second_press)
{
  ARegion *region = ipd->region;
  const bool gesture = ipd->shape != AX_SHAPE_NONE;
  float mval_fl[2];
  WM_event_drag_start_mval_fl(event, region, mval_fl);
  if (placement_adjusting(ipd)) {
    placement_drag_advance(ipd, event);
    for (int i = 0; i < 2; i++) {
      mval_fl[i] += ipd->adjusted_delta[i] - float(event->xy[i] - ipd->press_xy[i]);
    }
  }

  /* Calculate the snap location on mouse-move or when toggling snap. */
  if (ipd->maya_handoff && ipd->snap_state &&
      (gesture || (event->type == EVT_MODAL_MAP &&
                   ELEM(event->val, PLACE_MODAL_SNAP_ON, PLACE_MODAL_SNAP_OFF))))
  {
    /* A key change can be followed by a click or a tool switch without any mouse motion.
     * The cursor cache includes the held target as well as pointer coordinates. */
    int mval[2];
    WM_event_drag_start_mval(event, region, mval);
    ED_view3d_cursor_snap_data_update(ipd->snap_state, C, region, mval);
    if (gesture) {
      const V3DSnapCursorData *snap = ED_view3d_cursor_snap_data_get();
      ipd->use_snap = snap->is_enabled;
      ipd->is_snap_invert = snap->is_snap_invert;
    }
  }
  ipd->is_snap_found = false;
  if (ipd->use_snap) {
    ipd->is_snap_found = view3d_interactive_add_calc_snap(
        C, event, ipd->snap_co, nullptr, nullptr, nullptr);
  }

  if (ipd->step_index == STEP_BASE) {
    placement_drag_point(ipd, STEP_BASE, mval_fl, ipd->step[STEP_BASE].co_dst);
  }
  else if (!gesture || second_press || ipd->second_drag) {
    const bool torus = ipd->shape == AX_SHAPE_TORUS;
    float point[3];
    if (placement_drag_point(ipd, torus ? STEP_BASE : STEP_DEPTH, mval_fl, point)) {
      if (second_press) {
        copy_v3_v3(ipd->second_origin, point);
        ipd->second_drag = true;
      }
      else if (torus) {
        const float major = len_v3v3(ipd->co_src, ipd->step[STEP_BASE].co_dst);
        const float radius = len_v3v3(point, ipd->second_origin);
        ipd->section_radius = min_ff(radius, major * 0.999f);
      }
      else {
        if (gesture && !ipd->is_snap_found) {
          sub_v3_v3(point, ipd->second_origin);
          add_v3_v3(point, ipd->step[STEP_BASE].co_dst);
        }
        /* Keep the original height projection, including absolute snapped targets. */
        float close[3], delta[3];
        closest_to_plane_normalized_v3(close, ipd->step[STEP_BASE].plane, point);
        sub_v3_v3v3(delta, close, ipd->step[STEP_BASE].co_dst);
        float *dst = ipd->step[STEP_DEPTH].co_dst;
        sub_v3_v3v3(dst, point, delta);
        if (gesture && !ipd->is_snap_found && ipd->use_snap &&
            (ipd->snap_keys.active() == AxisMeldSnapKey::Grid ||
             (ipd->snap_keys.active() == AxisMeldSnapKey::None &&
              (ipd->snap_to_restore & (SCE_SNAP_TO_GRID | SCE_SNAP_TO_INCREMENT)))))
        {
          const float step = ED_view3d_grid_view_scale(ipd->scene, ipd->v3d, region, nullptr);
          if (step > FLT_EPSILON) {
            const float *base = ipd->step[STEP_BASE].co_dst;
            const float *axis = ipd->matrix_orient[ipd->orient_axis];
            sub_v3_v3v3(delta, dst, base);
            const float height = roundf(dot_v3v3(delta, axis) / step) * step;
            madd_v3_v3v3fl(dst, base, axis, height);
          }
        }
      }
    }
  }
}

static wmOperatorStatus view3d_interactive_add_modal(bContext *C,
                                                     wmOperator *op,
                                                     const wmEvent *event)
{
  UNUSED_VARS(C, op);

  InteractivePlaceData *ipd = static_cast<InteractivePlaceData *>(op->customdata);

  ARegion *region = ipd->region;
  bool do_redraw = false;
  bool do_cursor_update = false;
  bool handoff_confirm = ipd->maya_handoff && event->type == EVT_MODAL_MAP &&
                         event->val == WM_TOOL_CONFIRM;
  if (ipd->maya_handoff &&
      ((event->type == EVT_MODAL_MAP && event->val == WM_TOOL_DISCARD) ||
       (ipd->shape != AX_SHAPE_NONE && event->type == WINDEACTIVATE) ||
       ipd->scene != CTX_data_scene(C) || ipd->area != CTX_wm_area(C) ||
       ipd->region != CTX_wm_region(C) || ipd->v3d != CTX_wm_view3d(C) ||
       CTX_data_mode_enum(C) != CTX_MODE_OBJECT))
  {
    view3d_interactive_add_cancel(C, op);
    return OPERATOR_CANCELLED;
  }

  const bool target_changed = placement_target_event(ipd, event);
  if (target_changed) {
    placement_target_update(ipd);
    view3d_interactive_add_status(op, C);
    if (!ipd->completion_ring) {
      do_cursor_update = true;
    }
  }

  /* The placement owns its unfinished edit and receives the real release. Navigation
   * of this tiny ring must not move the preview or send Return to the next tool. */
  if (ipd->completion_ring) {
    const auto choice = axismeld::completion_event(C, *ipd->completion_ring, event);
    if (choice == axismeld::CompletionPick::Stay) {
      return OPERATOR_RUNNING_MODAL;
    }
    axismeld::completion_end(ipd->completion_ring);
    ED_region_tag_redraw(region);
    if (choice == axismeld::CompletionPick::Cancel) {
      view3d_interactive_add_cancel(C, op);
      return OPERATOR_CANCELLED;
    }
    if (choice == axismeld::CompletionPick::Resume) {
      return OPERATOR_RUNNING_MODAL;
    }
    handoff_confirm = true;
  }
  else if (ipd->maya_handoff && event->type == RIGHTMOUSE && event->val == KM_PRESS &&
           placement_can_finish(ipd))
  {
    ipd->completion_ring = axismeld::completion_begin(C, event);
    if (ipd->completion_ring) {
      return OPERATOR_RUNNING_MODAL;
    }
  }

  const bool enter = placement_polygon(ipd) && ELEM(event->type, EVT_RETKEY, EVT_PADENTER) &&
                     event->val == KM_PRESS && !(event->flag & WM_EVENT_IS_REPEAT) &&
                     !(event->modifier & (KM_OSKEY | KM_ALT));
  if (enter) {
    if (ipd->wait_for_input) {
      view3d_interactive_add_cancel(C, op);
      return OPERATOR_CANCELLED;
    }
    if (!placement_can_finish(ipd)) {
      return OPERATOR_RUNNING_MODAL;
    }
    handoff_confirm = true;
  }
  if (handoff_confirm) {
    placement_skip_remaining(ipd);
  }
  else if (ipd->adjust_rate && ipd->step_index == STEP_BASE &&
           (ISMOUSE_MOTION(event->type) || event->type == LEFTMOUSE || event->type == EVT_MODAL_MAP))
  {
    ipd->uniform_base = (event->modifier & KM_SHIFT) != 0;
    ipd->uniform_center = ipd->uniform_base && (event->modifier & KM_CTRL);
  }

  /* The last gesture is a scalar adjustment. Freeze the two 3D construction planes,
   * including any height constraint held when the preceding stroke was released. */
  bool detail_done = false;
  if (ipd->detail_step && !handoff_confirm && !ELEM(event->type, EVT_ESCKEY, RIGHTMOUSE)) {
    if (event->type == LEFTMOUSE && event->val == KM_PRESS && !ipd->detail_drag &&
        BKE_area_find_region_xy(ipd->area, RGN_TYPE_ANY, event->xy) == region)
    {
      placement_drag_begin(ipd, event);
      ipd->detail_drag = true;
    }
    if (ipd->detail_drag && ELEM(event->type, MOUSEMOVE, INBETWEEN_MOUSEMOVE, LEFTMOUSE)) {
      ipd->dragged |= WM_event_drag_test(event, ipd->press_xy);
      placement_drag_advance(ipd, event);
      const float delta = ipd->adjusted_delta[0] / max_ff(1.0f, U.pixelsize);
      ipd->detail_delta = ipd->dragged ? delta : 0.0f;
      detail_done = event->type == LEFTMOUSE && event->val == KM_RELEASE;
      if (!detail_done) {
        ED_region_tag_redraw(region);
        view3d_interactive_add_status(op, C);
      }
    }
    if (!detail_done) {
      return OPERATOR_RUNNING_MODAL;
    }
  }

  /* Handle modal key-map. */
  if (handoff_confirm || detail_done) {
    /* The existing depth confirmation below owns dimensions, native creation and undo. */
  }
  else if (event->type == EVT_MODAL_MAP && placement_adjusting(ipd) &&
           ELEM(event->val,
                PLACE_MODAL_SNAP_ON,
                PLACE_MODAL_SNAP_OFF,
                PLACE_MODAL_FIXED_ASPECT_ON,
                PLACE_MODAL_FIXED_ASPECT_OFF))
  {
    /* In the default modal map these are physical Ctrl/Shift. Movement reads
     * the modifiers directly, including modifiers held before the press. */
    do_redraw = true;
  }
  else if (event->type == EVT_MODAL_MAP) {
    bool is_fallthrough = false;
    switch (placement_action(ipd, event->val)) {
      case PLACE_MODAL_FIXED_ASPECT_ON: {
        is_fallthrough = true;
        ATTR_FALLTHROUGH;
      }
      case PLACE_MODAL_FIXED_ASPECT_OFF: {
        auto &step = ipd->step[ipd->step_index];
        step.is_fixed_aspect = ipd->adjust_rate ? is_fallthrough || step.is_fixed_aspect_init :
                                                 is_fallthrough ^ step.is_fixed_aspect_init;
        do_redraw = true;
        break;
      }
      case PLACE_MODAL_PIVOT_CENTER_ON: {
        is_fallthrough = true;
        ATTR_FALLTHROUGH;
      }
      case PLACE_MODAL_PIVOT_CENTER_OFF: {
        ipd->step[ipd->step_index].is_centered = is_fallthrough ^
                                                 ipd->step[ipd->step_index].is_centered_init;
        do_redraw = true;
        break;
      }
      case PLACE_MODAL_SNAP_ON: {
        is_fallthrough = true;
        ATTR_FALLTHROUGH;
      }
      case PLACE_MODAL_SNAP_OFF: {
        const ToolSettings *ts = ipd->scene->toolsettings;
        ipd->is_snap_invert = is_fallthrough;
        ipd->use_snap = (ipd->is_snap_invert == !(ts->snap_flag & SCE_SNAP));
        do_cursor_update = true;
        break;
      }
    }
  }
  else {
    switch (event->type) {
      case EVT_ESCKEY:
      case RIGHTMOUSE: {
        /* A menu release can arrive while waiting for the first press. No snap state
         * belongs to this operator until view3d_interactive_add_begin has run. */
        if (ipd->maya_handoff && event->type == RIGHTMOUSE && event->val == KM_RELEASE) {
          return OPERATOR_RUNNING_MODAL;
        }
        if (ipd->shape == AX_SHAPE_NONE && ipd->snap_to_ptr) {
          *ipd->snap_to_ptr = ipd->snap_to_restore;
        }
        view3d_interactive_add_exit(C, op);
        return OPERATOR_CANCELLED;
      }
      case MOUSEMOVE: {
        do_cursor_update = true;
        break;
      }
      default: {
        break;
      }
    }
  }

  if (ipd->wait_for_input) {
    if (ELEM(event->type, LEFTMOUSE)) {
      if (event->val == KM_PRESS) {
        if (ipd->maya_handoff && BKE_area_find_region_xy(ipd->area, RGN_TYPE_ANY, event->xy) != region) {
          return OPERATOR_RUNNING_MODAL;
        }
        copy_v2_v2_int(ipd->press_xy, event->xy);
        view3d_interactive_add_begin(C, op, event);
        ipd->wait_for_input = false;
        view3d_interactive_add_status(op, C);
        return OPERATOR_RUNNING_MODAL;
      }
    }
    return OPERATOR_RUNNING_MODAL;
  }

  const bool gesture = ipd->shape != AX_SHAPE_NONE;
  const bool second_press = gesture && !ipd->detail_step && ipd->step_index == STEP_DEPTH &&
                            !ipd->second_drag && event->type == LEFTMOUSE && event->val == KM_PRESS;
  if (second_press) {
    if (BKE_area_find_region_xy(ipd->area, RGN_TYPE_ANY, event->xy) != region) {
      return OPERATOR_RUNNING_MODAL;
    }
    placement_drag_begin(ipd, event);
    do_cursor_update = true;
  }
  if (gesture && ipd->nurbs == NURBS_DISABLED && !handoff_confirm && !ipd->detail_step &&
      (ipd->step_index == STEP_BASE || ipd->second_drag))
  {
    /* Crossing the threshold once rules out a click, even when returning to the start. */
    if (ELEM(event->type, MOUSEMOVE, INBETWEEN_MOUSEMOVE, LEFTMOUSE)) {
      ipd->dragged |= WM_event_drag_test(event, ipd->press_xy);
    }
    if (event->type == LEFTMOUSE && event->val == KM_RELEASE && ipd->dragged) {
      /* The release may be the only event carrying the final sample. */
      placement_cursor_update(C, ipd, event, false);
      do_cursor_update = false;
    }
    if (event->type == LEFTMOUSE && event->val == KM_RELEASE && !ipd->dragged) {
      if (BKE_area_find_region_xy(ipd->area, RGN_TYPE_ANY, event->xy) != region) {
        view3d_interactive_add_cancel(C, op);
        return OPERATOR_CANCELLED;
      }
      if (ipd->step_index == STEP_BASE) {
        ipd->click_default = true;
      }
      else {
        placement_default_depth(ipd);
      }
    }
  }
  if (ipd->step_index == STEP_BASE && !placement_one_drag(ipd) && !ipd->click_default) {
    if (ELEM(event->type, ipd->launch_event, LEFTMOUSE)) {
      if (event->val == KM_RELEASE) {
        if (ipd->maya_handoff && !placement_has_dimensions(ipd, false)) {
          view3d_interactive_add_cancel(C, op);
          return OPERATOR_CANCELLED;
        }
        ED_view3d_cursor_snap_state_prevpoint_set(ipd->snap_state, ipd->co_src);
        if (!gesture && (ipd->snap_to_restore & SCE_SNAP_TO_GRID)) {
          /* Don't snap to grid in #STEP_DEPTH. */
          *ipd->snap_to_ptr = ipd->snap_to_restore & ~SCE_SNAP_TO_GRID;
        }

        /* Set secondary plane. */

        /* Create normal. */
        {
          RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);
          float no[3], no_temp[3];

          if (ipd->step[STEP_DEPTH].is_degenerate_view_align) {
            cross_v3_v3v3(no_temp, ipd->step[0].plane, ipd->step[STEP_DEPTH].degenerate_diagonal);
            cross_v3_v3v3(no, no_temp, ipd->step[0].plane);
          }
          else {
            cross_v3_v3v3(no_temp, ipd->step[0].plane, rv3d->viewinv[2]);
            cross_v3_v3v3(no, no_temp, ipd->step[0].plane);
          }
          normalize_v3(no);

          plane_from_point_normal_v3(ipd->step[1].plane, ipd->step[0].co_dst, no);
        }

        placement_begin_depth(ipd);
        placement_target_update(ipd);
        if (gesture && ipd->shape != AX_SHAPE_TORUS && ipd->snap_state) {
          ipd->snap_state->flag |= V3D_SNAPCURSOR_AXISMELD_HEIGHT;
        }
        if (gesture) {
          do_redraw = true;
          do_cursor_update = false;
        }
      }
    }
  }
  else if (ipd->step_index == STEP_DEPTH || placement_one_drag(ipd) || ipd->click_default) {
    if (handoff_confirm || ELEM(event->type, ipd->launch_event, LEFTMOUSE)) {
      const bool confirm = gesture ? event->val == KM_RELEASE &&
                                         (ipd->step_index == STEP_BASE || ipd->second_drag ||
                                          detail_done) :
                                     event->val == KM_PRESS;
      if (handoff_confirm || confirm) {
        if (ipd->maya_handoff && !placement_has_dimensions(ipd, true)) {
          view3d_interactive_add_cancel(C, op);
          return OPERATOR_CANCELLED;
        }
        if (placement_has_detail(ipd) && !ipd->detail_step && !ipd->click_default &&
            !handoff_confirm)
        {
          ipd->detail_step = true;
          ipd->second_drag = false;
          if (ipd->snap_state) {
            ipd->snap_state->draw_point = false;
            ipd->snap_state->flag &= ~V3D_SNAPCURSOR_AXISMELD_HEIGHT;
          }
          ED_region_tag_redraw(region);
          view3d_interactive_add_status(op, C);
          return OPERATOR_RUNNING_MODAL;
        }
        if (!gesture) {
          *ipd->snap_to_ptr = ipd->snap_to_restore;
        }

        /* Confirm. */
        BoundBox bounds;
        calc_bbox(ipd, &bounds);

        float location[3];
        float rotation[3];
        float scale[3];

        float matrix_orient_axis[3][3];
        copy_m3_m3(matrix_orient_axis, ipd->matrix_orient);
        if (ipd->orient_axis != 2) {
          swap_v3_v3(matrix_orient_axis[2], matrix_orient_axis[ipd->orient_axis]);
          swap_v3_v3(matrix_orient_axis[0], matrix_orient_axis[1]);
        }
        /* Needed for shapes where the sign matters (cone for eg). */
        {
          float delta[3];
          sub_v3_v3v3(delta, bounds.vec[0], bounds.vec[4]);
          if (dot_v3v3(ipd->matrix_orient[ipd->orient_axis], delta) > 0.0f) {
            negate_v3(matrix_orient_axis[2]);

            /* Only flip Y so we don't flip a single axis which causes problems. */
            negate_v3(matrix_orient_axis[1]);
          }
        }

        mat3_to_eul(rotation, matrix_orient_axis);

        mid_v3_v3v3(location, bounds.vec[0], bounds.vec[6]);
        const int cube_verts[3] = {3, 1, 4};
        for (int i = 0; i < 3; i++) {
          scale[i] = len_v3v3(bounds.vec[0], bounds.vec[cube_verts[i]]);
          /* Primitives have size 2 by default, compensate for this here. */
          scale[i] /= 2.0f;
        }

        if (placement_flat(ipd)) {
          scale[2] = 1.0f;
        }
        else if (ipd->shape == AX_SHAPE_TORUS && ipd->nurbs != NURBS_DISABLED) {
          /* The native rational patch already includes the cross-section thickness. */
          scale[2] = scale[0];
        }
        if (ipd->nurbs != NURBS_DISABLED || ipd->shape != AX_SHAPE_NONE) {
          return placement_add_axismeld(C, op, location, rotation, scale, handoff_confirm && !enter);
        }
        wmOperatorType *ot = nullptr;
        if (ipd->primitive_type == PLACE_PRIMITIVE_TYPE_CUBE) {
          ot = WM_operatortype_find("MESH_OT_primitive_cube_add", false);
        }
        else if (ipd->primitive_type == PLACE_PRIMITIVE_TYPE_CYLINDER) {
          ot = WM_operatortype_find("MESH_OT_primitive_cylinder_add", false);
        }
        else if (ipd->primitive_type == PLACE_PRIMITIVE_TYPE_CONE) {
          ot = WM_operatortype_find("MESH_OT_primitive_cone_add", false);
        }
        else if (ipd->primitive_type == PLACE_PRIMITIVE_TYPE_SPHERE_UV) {
          ot = WM_operatortype_find("MESH_OT_primitive_uv_sphere_add", false);
        }
        else if (ipd->primitive_type == PLACE_PRIMITIVE_TYPE_SPHERE_ICO) {
          ot = WM_operatortype_find("MESH_OT_primitive_ico_sphere_add", false);
        }
        else if (ipd->primitive_type == PLACE_PRIMITIVE_TYPE_SPHERE_QUAD) {
          ot = WM_operatortype_find("MESH_OT_primitive_quad_sphere_add", false);
        }
        if (ot != nullptr) {
          PointerRNA op_props = WM_operator_properties_create_ptr(ot);

          if (ipd->use_tool) {
            bToolRef *tref = ipd->area->runtime.tool;
            PointerRNA temp_props;
            WM_toolsystem_ref_properties_init_for_keymap(tref, &temp_props, &op_props, ot);
            std::swap(temp_props, op_props);
            WM_operator_properties_free(&temp_props);
          }

          RNA_float_set_array(&op_props, "rotation", rotation);
          RNA_float_set_array(&op_props, "location", location);
          RNA_float_set_array(&op_props, "scale", scale);

          /* Always use the defaults here since desired bounds have been set interactively, it does
           * not make sense to use a different values from a previous command. */
          if (ipd->primitive_type == PLACE_PRIMITIVE_TYPE_CUBE) {
            RNA_float_set(&op_props, "size", 2.0f);
          }
          if (ELEM(ipd->primitive_type,
                   PLACE_PRIMITIVE_TYPE_CYLINDER,
                   PLACE_PRIMITIVE_TYPE_SPHERE_UV,
                   PLACE_PRIMITIVE_TYPE_SPHERE_ICO,
                   PLACE_PRIMITIVE_TYPE_SPHERE_QUAD))
          {
            RNA_float_set(&op_props, "radius", 1.0f);
          }
          if (ELEM(ipd->primitive_type, PLACE_PRIMITIVE_TYPE_CYLINDER, PLACE_PRIMITIVE_TYPE_CONE))
          {
            RNA_float_set(&op_props, "depth", 2.0f);
          }
          if (ipd->primitive_type == PLACE_PRIMITIVE_TYPE_CONE) {
            RNA_float_set(&op_props, "radius1", 1.0f);
            RNA_float_set(&op_props, "radius2", 0.0f);
          }

          const wmOperatorStatus result = WM_operator_name_call_ptr(
              C, ot, wm::OpCallContext::ExecDefault, &op_props, nullptr);
          WM_operator_properties_free(&op_props);
          if (ipd->maya_handoff && !(result & OPERATOR_FINISHED)) {
            view3d_interactive_add_exit(C, op);
            return OPERATOR_CANCELLED;
          }
        }
        else {
          BLI_assert(0);
        }

        view3d_interactive_add_exit(C, op);
        return OPERATOR_FINISHED;
      }
    }
  }
  else {
    BLI_assert(0);
  }

  if (do_cursor_update && (!gesture || ipd->step_index == STEP_BASE || second_press ||
                           ipd->second_drag))
  {
    placement_cursor_update(C, ipd, event, second_press);
    do_redraw = true;
  }

  if (do_redraw) {
    ED_region_tag_redraw(region);
    view3d_interactive_add_status(op, C);
  }

  return OPERATOR_RUNNING_MODAL;
}

static bool view3d_interactive_add_poll(bContext *C)
{
  const enum eContextObjectMode mode = CTX_data_mode_enum(C);

  if (mode == CTX_MODE_SCULPT) {
    Object *ob = CTX_data_active_object(C);
    return !BKE_sculpt_multires_active(CTX_data_scene(C), ob) &&
           !BKE_object_sculpt_use_dyntopo(ob);
  }

  return ELEM(mode, CTX_MODE_OBJECT, CTX_MODE_EDIT_MESH);
}

void VIEW3D_OT_interactive_add(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Add Primitive Object";
  ot->description = "Interactively add an object";
  ot->idname = "VIEW3D_OT_interactive_add";

  /* API callbacks. */
  ot->invoke = view3d_interactive_add_invoke;
  ot->modal = view3d_interactive_add_modal;
  ot->cancel = view3d_interactive_add_cancel;
  ot->poll = view3d_interactive_add_poll;

  /* NOTE: let the operator we call handle undo and registering itself. */
  /* flags */
  ot->flag = 0;

  /* properties */
  PropertyRNA *prop;

  /* Normally not accessed directly, leave unset and check the active tool. */
  static const EnumPropertyItem primitive_type[] = {
      {PLACE_PRIMITIVE_TYPE_CUBE, "CUBE", 0, "Cube", ""},
      {PLACE_PRIMITIVE_TYPE_CYLINDER, "CYLINDER", 0, "Cylinder", ""},
      {PLACE_PRIMITIVE_TYPE_CONE, "CONE", 0, "Cone", ""},
      {PLACE_PRIMITIVE_TYPE_SPHERE_UV, "SPHERE_UV", 0, "UV Sphere", ""},
      {PLACE_PRIMITIVE_TYPE_SPHERE_ICO, "SPHERE_ICO", 0, "ICO Sphere", ""},
      {PLACE_PRIMITIVE_TYPE_SPHERE_QUAD, "SPHERE_QUAD", 0, "Quad Sphere", ""},
      {0, nullptr, 0, nullptr, nullptr},
  };

  static const EnumPropertyItem placement_shapes[] = {
      {AX_SHAPE_NONE, "NONE", 0, "Default", ""},
      {AX_SHAPE_STANDARD, "STANDARD", 0, "Solid", ""},
      {AX_SHAPE_PLANE, "PLANE", 0, "Plane", ""},
      {AX_SHAPE_SQUARE, "SQUARE", 0, "NURBS Square", ""},
      {AX_SHAPE_CIRCLE, "CIRCLE", 0, "NURBS Circle", ""},
      {AX_SHAPE_TORUS, "TORUS", 0, "Torus", ""},
      {AX_SHAPE_DISC, "DISC", 0, "Disc", ""},
      {AX_SHAPE_PYRAMID, "PYRAMID", 0, "Pyramid", ""},
      {AX_SHAPE_SOCCER_BALL, "SOCCER_BALL", 0, "Soccer Ball", ""},
      {AX_SHAPE_PLATONIC, "PLATONIC", 0, "Platonic Solid", ""},
      {AX_SHAPE_PRISM, "PRISM", 0, "Prism", ""},
      {AX_SHAPE_PIPE, "PIPE", 0, "Pipe", ""},
      {AX_SHAPE_HELIX, "HELIX", 0, "Helix", ""},
      {0, nullptr, 0, nullptr, nullptr},
  };
  prop = RNA_def_enum(ot->srna, "axismeld_shape", placement_shapes, AX_SHAPE_NONE, "Shape", "");
  RNA_def_property_flag(prop, PropertyFlag(PROP_HIDDEN | PROP_SKIP_SAVE));
  prop = RNA_def_boolean(ot->srna, "axismeld_repeat", false, "Repeat Mesh Placement", "");
  RNA_def_property_flag(prop, PropertyFlag(PROP_HIDDEN | PROP_SKIP_SAVE));

  static const EnumPropertyItem nurbs_output[] = {
      {NURBS_DISABLED, "NONE", 0, "Mesh", ""},
      {NURBS_ONCE, "ONCE", 0, "Place NURBS", ""},
      {NURBS_REPEAT, "REPEAT", 0, "Repeat NURBS Placement", ""},
      {0, nullptr, 0, nullptr, nullptr},
  };
  prop = RNA_def_enum(ot->srna, "axismeld_nurbs", nurbs_output, NURBS_DISABLED, "NURBS", "");
  RNA_def_property_flag(prop, PropertyFlag(PROP_HIDDEN | PROP_SKIP_SAVE));

  prop = RNA_def_property(ot->srna, "primitive_type", PROP_ENUM, PROP_NONE);
  RNA_def_property_ui_text(prop, "Primitive", "");
  RNA_def_property_enum_items(prop, primitive_type);
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);

  { /* Plane Origin. */
    static const EnumPropertyItem items[] = {
        {PLACE_ORIGIN_BASE, "EDGE", 0, "Edge", "Start placing the edge position"},
        {PLACE_ORIGIN_CENTER, "CENTER", 0, "Center", "Start placing the center position"},
        {0, nullptr, 0, nullptr, nullptr},
    };
    const char *identifiers[2] = {"plane_origin_base", "plane_origin_depth"};
    for (int i = 0; i < 2; i++) {
      prop = RNA_def_property(ot->srna, identifiers[i], PROP_ENUM, PROP_NONE);
      RNA_def_property_ui_text(prop, "Origin", "The initial position for placement");
      RNA_def_property_enum_default(prop, PLACE_ORIGIN_BASE);
      RNA_def_property_enum_items(prop, items);
      RNA_def_property_flag(prop, PROP_SKIP_SAVE);
    }
  }

  { /* Plane Aspect. */
    static const EnumPropertyItem items[] = {
        {PLACE_ASPECT_FREE, "FREE", 0, "Free", "Use an unconstrained aspect"},
        {PLACE_ASPECT_FIXED, "FIXED", 0, "Fixed", "Use a fixed 1:1 aspect"},
        {0, nullptr, 0, nullptr, nullptr},
    };
    const char *identifiers[2] = {"plane_aspect_base", "plane_aspect_depth"};
    for (int i = 0; i < 2; i++) {
      prop = RNA_def_property(ot->srna, identifiers[i], PROP_ENUM, PROP_NONE);
      RNA_def_property_ui_text(prop, "Aspect", "The initial aspect setting");
      RNA_def_property_enum_default(prop, PLACE_ASPECT_FREE);
      RNA_def_property_enum_items(prop, items);
      RNA_def_property_flag(prop, PROP_SKIP_SAVE);
    }
  }

  /* When not accessed via a tool. */
  prop = RNA_def_boolean(ot->srna, "wait_for_input", true, "Wait for Input", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Placement Gizmo Group
 *
 * This is currently only used for snapping before the tool is initialized,
 * we could show a placement plane here.
 * \{ */

static void preview_plane_free_fn(void *customdata)
{
  V3DSnapCursorState *snap_state = static_cast<V3DSnapCursorState *>(customdata);
  ED_view3d_cursor_snap_state_free(snap_state);
}

static bool snap_cursor_poll(ARegion *region, void *data)
{
  if (WM_gizmomap_group_find_ptr(region->runtime->gizmo_map,
                                 static_cast<wmGizmoGroupType *>(data)) == nullptr)
  {
    /* Wrong viewport. */
    return false;
  }
  return true;
}

static void WIDGETGROUP_placement_setup(const bContext * /*C*/, wmGizmoGroup *gzgroup)
{
  V3DSnapCursorState *snap_state = ED_view3d_cursor_snap_state_create();
  if (snap_state) {
    snap_state->poll = snap_cursor_poll;
    snap_state->poll_data = gzgroup->type;
    snap_state->draw_plane = true;

    gzgroup->customdata = snap_state;
    gzgroup->customdata_free = preview_plane_free_fn;
  }
}

static bool WIDGETGROUP_placement_poll(const bContext *C, wmGizmoGroupType *gzgt)
{
  if (ED_gizmo_poll_or_unlink_delayed_from_tool(C, gzgt)) {
    const Scene *scene = CTX_data_scene(C);
    if (BKE_id_is_editable(CTX_data_main(C), &scene->id)) {
      return true;
    }
  }
  return false;
}

void VIEW3D_GGT_placement(wmGizmoGroupType *gzgt)
{
  gzgt->name = "Placement Widget";
  gzgt->idname = view3d_gzgt_placement_id;

  gzgt->flag |= WM_GIZMOGROUPTYPE_3D | WM_GIZMOGROUPTYPE_SCALE | WM_GIZMOGROUPTYPE_DRAW_MODAL_ALL;

  gzgt->gzmap_params.spaceid = SPACE_VIEW3D;
  gzgt->gzmap_params.regionid = RGN_TYPE_WINDOW;

  gzgt->poll = WIDGETGROUP_placement_poll;
  gzgt->setup = WIDGETGROUP_placement_setup;
}

/** \} */

}  // namespace blender
