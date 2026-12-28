/* SPDX-FileCopyrightText: 2008 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup spview3d
 */

#include <cmath>
#include <fmt/format.h>

#include "BLI_listbase.hh"
#include "BLI_math_color_c.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_half.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_rotation_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_rect.hh"
#include "BLI_string.hh"
#include "BLI_string_utf8.hh"
#include "BLI_string_utils.hh"
#include "BLI_threads.hh"
#include "BLI_time.hh"
#include "BLI_timecode.hh"

#include "BKE_armature.hh"
#include "BKE_camera.h"
#include "BKE_collection.hh"
#include "BKE_context.hh"
#include "BKE_customdata.hh"
#include "BKE_editmesh.hh"
#include "BKE_global.hh"
#include "BKE_grease_pencil.hh"
#include "BKE_idprop.hh"
#include "BKE_image.hh"
#include "BKE_image_gpu.hh"
#include "BKE_key.hh"
#include "BKE_layer.hh"
#include "BKE_library.hh"
#include "BKE_main.hh"
#include "BKE_object.hh"
#include "BKE_paint.hh"
#include "BKE_particle.h"
#include "BKE_pointcache.h"
#include "BKE_scene.hh"
#include "BKE_screen.hh"
#include "BKE_unit.hh"
#include "BKE_viewer_path.hh"

#include "BLF_api.hh"

#include "BLT_lang.hh"
#include "BLT_translation.hh"

#include "DNA_action_types.h"
#include "DNA_armature_types.h"
#include "DNA_camera_types.h"
#include "DNA_curves_types.h"
#include "DNA_key_types.h"
#include "DNA_layer_types.h"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_particle_types.h"
#include "DNA_scene_types.h"
#include "DNA_userdef_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"
#include "DNA_workspace_types.h"

#include "DRW_engine.hh"
#include "DRW_select_buffer.hh"

#include "ED_axismeld_isolate.hh"
#include "ED_axismeld_layout.hh"
#include "ED_gpencil_legacy.hh"
#include "ED_info.hh"
#include "ED_mesh.hh"
#include "ED_mesh_axismeld_connect.hh"
#include "ED_scene.hh"
#include "ED_armature.hh"
#include "ED_screen.hh"
#include "ED_transform.hh"
#include "ED_util.hh"
#include "ED_view3d.hh"
#include "ED_view3d_offscreen.hh"
#include "ED_viewer_path.hh"

#include "ANIM_armature.hh"
#include "ANIM_bone_collections.hh"

#include "DEG_depsgraph_debug.hh"
#include "DEG_depsgraph_query.hh"

#include "GPU_framebuffer.hh"
#include "GPU_immediate.hh"
#include "GPU_immediate_util.hh"
#include "GPU_matrix.hh"
#include "GPU_state.hh"
#include "GPU_viewport.hh"

#include "MEM_guardedalloc.h"

#include "UI_axismeld_dock.hh"
#include "UI_interface.hh"
#include "UI_resources.hh"

#include "RE_engine.h"

#include "RNA_access.hh"

#include "WM_api.hh"
#include "WM_toolsystem.hh"
#include "WM_types.hh"

#include "IMB_imbuf.hh"
#include "IMB_imbuf_types.hh"

#include "ANIM_keyframing.hh"
#include "ANIM_keyingsets.hh"

#include "view3d_axismeld.hh"
#include "view3d_intern.hh" /* own include */

#ifdef _WIN32
#  include "BLI_winstuff.hh"
#  undef near
#  undef far
#endif

namespace blender {

#define VIEW3D_OVERLAY_LINEHEIGHT (ui::style_get()->widget.points * UI_SCALE_FAC * 1.6f)

/* -------------------------------------------------------------------- */
/** \name General Functions
 * \{ */

void ED_view3d_update_viewmat(const Depsgraph *depsgraph,
                              const Scene *scene,
                              View3D *v3d,
                              ARegion *region,
                              const float viewmat[4][4],
                              const float winmat[4][4],
                              const rcti *rect,
                              bool offscreen)
{
  RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);

  /* setup window matrices */
  if (winmat) {
    copy_m4_m4(rv3d->winmat, winmat);
  }
  else {
    view3d_winmatrix_set(depsgraph, region, v3d, rect);
  }

  /* setup view matrix */
  if (viewmat) {
    copy_m4_m4(rv3d->viewmat, viewmat);
  }
  else {
    float rect_scale[2];
    if (rect) {
      rect_scale[0] = float(BLI_rcti_size_x(rect)) / float(region->winx);
      rect_scale[1] = float(BLI_rcti_size_y(rect)) / float(region->winy);
    }
    /* NOTE: calls BKE_object_where_is_calc for camera... */
    view3d_viewmatrix_set(depsgraph, scene, v3d, rv3d, rect ? rect_scale : nullptr);
  }
  /* update utility matrices */
  mul_m4_m4m4(rv3d->persmat, rv3d->winmat, rv3d->viewmat);
  invert_m4_m4(rv3d->persinv, rv3d->persmat);
  invert_m4_m4(rv3d->viewinv, rv3d->viewmat);

  /* calculate GLSL view dependent values */

  /* store window coordinates scaling/offset */
  if (!offscreen && rv3d->persp == RV3D_CAMOB && v3d->camera) {
    rctf cameraborder;
    cameraborder = BKE_camera_view_border(
        scene, depsgraph, v3d, rv3d, region->winx, region->winy, false, false, false);
    rv3d->viewcamtexcofac[0] = float(region->winx) / BLI_rctf_size_x(&cameraborder);
    rv3d->viewcamtexcofac[1] = float(region->winy) / BLI_rctf_size_y(&cameraborder);

    rv3d->viewcamtexcofac[2] = -rv3d->viewcamtexcofac[0] * cameraborder.xmin / float(region->winx);
    rv3d->viewcamtexcofac[3] = -rv3d->viewcamtexcofac[1] * cameraborder.ymin / float(region->winy);
  }
  else {
    rv3d->viewcamtexcofac[0] = rv3d->viewcamtexcofac[1] = 1.0f;
    rv3d->viewcamtexcofac[2] = rv3d->viewcamtexcofac[3] = 0.0f;
  }

  /* Calculate pixel-size factor once, this is used for lights and object-centers. */
  {
    /* NOTE:  '1.0f / len_v3(v1)'  replaced  'len_v3(rv3d->viewmat[0])'
     * because of float point precision problems at large values #23908. */
    float v1[3], v2[3];
    float len_px, len_sc;

    v1[0] = rv3d->persmat[0][0];
    v1[1] = rv3d->persmat[1][0];
    v1[2] = rv3d->persmat[2][0];

    v2[0] = rv3d->persmat[0][1];
    v2[1] = rv3d->persmat[1][1];
    v2[2] = rv3d->persmat[2][1];

    len_px = 2.0f / sqrtf(min_ff(len_squared_v3(v1), len_squared_v3(v2)));

    if (rect) {
      len_sc = float(max_ii(BLI_rcti_size_x(rect), BLI_rcti_size_y(rect)));
    }
    else {
      len_sc = float(std::max(region->winx, region->winy));
    }

    rv3d->pixsize = len_px / len_sc;
  }
}

static void view3d_main_region_setup_view(Depsgraph *depsgraph,
                                          Scene *scene,
                                          View3D *v3d,
                                          ARegion *region,
                                          const float viewmat[4][4],
                                          const float winmat[4][4],
                                          const rcti *rect)
{
  RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);

  ED_view3d_update_viewmat(depsgraph, scene, v3d, region, viewmat, winmat, rect, false);

  /* Set for GPU drawing. */
  GPU_matrix_projection_set(rv3d->winmat);
  GPU_matrix_set(rv3d->viewmat);
}

static void view3d_main_region_setup_offscreen(Depsgraph *depsgraph,
                                               const Scene *scene,
                                               View3D *v3d,
                                               ARegion *region,
                                               const float viewmat[4][4],
                                               const float winmat[4][4])
{
  RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);
  ED_view3d_update_viewmat(depsgraph, scene, v3d, region, viewmat, winmat, nullptr, true);

  /* Set for GPU drawing. */
  GPU_matrix_projection_set(rv3d->winmat);
  GPU_matrix_set(rv3d->viewmat);
}

static bool view3d_stereo3d_active(wmWindow *win,
                                   const Scene *scene,
                                   View3D *v3d,
                                   RegionView3D *rv3d)
{
  if ((scene->r.scemode & R_MULTIVIEW) == 0) {
    return false;
  }

  if ((v3d->camera == nullptr) || (v3d->camera->type != OB_CAMERA) || rv3d->persp != RV3D_CAMOB) {
    return false;
  }

  switch (v3d->stereo3d_camera) {
    case STEREO_MONO_ID:
      return false;
      break;
    case STEREO_3D_ID:
      /* win will be nullptr when calling this from the selection or draw loop. */
      if ((win == nullptr) || (WM_stereo3d_enabled(win, true) == false)) {
        return false;
      }
      if (((scene->r.views_format & SCE_VIEWS_FORMAT_MULTIVIEW) != 0) &&
          !BKE_scene_multiview_is_stereo3d(&scene->r))
      {
        return false;
      }
      break;
    /* We always need the stereo calculation for left and right cameras. */
    case STEREO_LEFT_ID:
    case STEREO_RIGHT_ID:
    default:
      break;
  }
  return true;
}

/**
 * Setup the view and win matrices for the multiview cameras.
 *
 * Unlike #view3d_stereo3d_setup_offscreen, when view3d_stereo3d_setup is called
 * we have no winmatrix (i.e., projection matrix) defined at that time.
 * Since the camera and the camera shift are needed for the `winmat` calculation
 * we do a small hack to replace it temporarily so we don't need to change the view3d
 * #main_region_setup_view() code to account for that.
 */
static void view3d_stereo3d_setup(
    Depsgraph *depsgraph, Scene *scene, View3D *v3d, ARegion *region, const rcti *rect)
{
  bool is_left;
  const char *names[2] = {STEREO_LEFT_NAME, STEREO_RIGHT_NAME};
  const char *viewname;

  /* show only left or right camera */
  if (v3d->stereo3d_camera != STEREO_3D_ID) {
    v3d->multiview_eye = v3d->stereo3d_camera;
  }

  is_left = v3d->multiview_eye == STEREO_LEFT_ID;
  viewname = names[is_left ? STEREO_LEFT_ID : STEREO_RIGHT_ID];

  /* update the viewport matrices with the new camera */
  if (scene->r.views_format == SCE_VIEWS_FORMAT_STEREO_3D) {
    Camera *data, *data_eval;
    float viewmat[4][4];
    float shiftx;

    data = id_cast<Camera *>(v3d->camera->data);
    data_eval = DEG_get_evaluated(depsgraph, data);

    shiftx = data_eval->shiftx;

    BLI_thread_lock(LOCK_VIEW3D);
    data_eval->shiftx = BKE_camera_multiview_shift_x(&scene->r, v3d->camera, viewname);

    BKE_camera_multiview_view_matrix(&scene->r, v3d->camera, is_left, viewmat);
    view3d_main_region_setup_view(depsgraph, scene, v3d, region, viewmat, nullptr, rect);

    data_eval->shiftx = shiftx;
    BLI_thread_unlock(LOCK_VIEW3D);
  }
  else { /* SCE_VIEWS_FORMAT_MULTIVIEW */
    float viewmat[4][4];
    Object *view_ob = v3d->camera;
    Object *camera = BKE_camera_multiview_render(
        *DEG_get_bmain(depsgraph), scene, v3d->camera, viewname);

    BLI_thread_lock(LOCK_VIEW3D);
    v3d->camera = camera;

    BKE_camera_multiview_view_matrix(&scene->r, camera, false, viewmat);
    view3d_main_region_setup_view(depsgraph, scene, v3d, region, viewmat, nullptr, rect);

    v3d->camera = view_ob;
    BLI_thread_unlock(LOCK_VIEW3D);
  }
}

#ifdef WITH_XR_OPENXR
static void view3d_xr_mirror_setup(const wmWindowManager *wm,
                                   Depsgraph *depsgraph,
                                   Scene *scene,
                                   View3D *v3d,
                                   ARegion *region,
                                   const rcti *rect)
{
  RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);
  float viewmat[4][4];
  const float lens_old = v3d->lens;

  if (!WM_xr_session_state_viewer_pose_matrix_info_get(&wm->xr, viewmat, &v3d->lens)) {
    /* Can't get info from XR session, use fallback values. */
    copy_m4_m4(viewmat, rv3d->viewmat);
    v3d->lens = lens_old;
  }
  view3d_main_region_setup_view(depsgraph, scene, v3d, region, viewmat, nullptr, rect);

  /* Set draw flags. */
  SET_FLAG_FROM_TEST(v3d->flag2,
                     (wm->xr.session_settings.draw_flags & V3D_OFSDRAW_XR_SHOW_CONTROLLERS) != 0,
                     V3D_XR_SHOW_CONTROLLERS);
  SET_FLAG_FROM_TEST(v3d->flag2,
                     (wm->xr.session_settings.draw_flags & V3D_OFSDRAW_XR_SHOW_CUSTOM_OVERLAYS) !=
                         0,
                     V3D_XR_SHOW_CUSTOM_OVERLAYS);
  /* Hide navigation gizmo since it gets distorted if the view matrix has a scale factor. */
  v3d->gizmo_flag |= V3D_GIZMO_HIDE_NAVIGATE;

  /* Reset overridden View3D data. */
  v3d->lens = lens_old;
}
#endif /* WITH_XR_OPENXR */

void ED_view3d_draw_setup_view(const wmWindowManager *wm,
                               wmWindow *win,
                               Depsgraph *depsgraph,
                               Scene *scene,
                               ARegion *region,
                               View3D *v3d,
                               const float viewmat[4][4],
                               const float winmat[4][4],
                               const rcti *rect)
{
  RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);

#ifdef WITH_XR_OPENXR
  /* Setup the view matrix. */
  if (ED_view3d_is_region_xr_mirror_active(wm, v3d, region)) {
    view3d_xr_mirror_setup(wm, depsgraph, scene, v3d, region, rect);
  }
  else
#endif
      if (view3d_stereo3d_active(win, scene, v3d, rv3d))
  {
    view3d_stereo3d_setup(depsgraph, scene, v3d, region, rect);
  }
  else {
    view3d_main_region_setup_view(depsgraph, scene, v3d, region, viewmat, winmat, rect);
  }

#ifndef WITH_XR_OPENXR
  UNUSED_VARS(wm);
#endif
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Draw View Border
 * \{ */

static bool axismeld_valid_camera_border(const rctf &border)
{
  return BLI_rctf_size_x(&border) > 0.0f && BLI_rctf_size_y(&border) > 0.0f &&
         std::isfinite(BLI_rctf_size_x(&border)) && std::isfinite(BLI_rctf_size_y(&border)) &&
         std::isfinite(BLI_rctf_cent_x(&border)) && std::isfinite(BLI_rctf_cent_y(&border));
}

/* Draw upright labels between the frames, after popping the camera transform. */
static void axismeld_field_numbers(ARegion *region,
                                    const rctf &border,
                                    const float roll,
                                    const bool flip)
{
  const float dx = BLI_rctf_size_x(&border) / 24.0f;
  const float dy = BLI_rctf_size_y(&border) / 24.0f;
  const int font = BLF_set_default();
  const float height = BLF_height(font, "0123456789", 10);
  const float width = BLF_width(font, "12", 2);
  const float padding = 4.0f * UI_SCALE_FAC;
  const float span = std::hypot(width, height) + padding;
  if (std::max(dx, dy) < span || std::min(dx, dy) < span * 0.5f) {
    return;
  }

  /* Match drawviewborder's integer rotation center, even for odd region sizes. */
  const float2 pivot(region->winx / 2, region->winy / 2);
  const float2 center(BLI_rctf_cent_x(&border), BLI_rctf_cent_y(&border));
  const rcti &visible = *ED_region_visible_rect(region);
  ui::theme::font_theme_color_set(font, TH_TEXT_HI);
  for (int i = 1; i <= 12; i++) {
    const float step = float(i) - 0.5f;
    const float2 offset = dx >= dy ? float2(step * dx, 0.25f * step * dy) :
                                    float2(0.25f * step * dx, step * dy);
    const float2 screen = pivot +
                          BKE_camera_viewplane_offset_transform(roll, flip, center + offset - pivot);
    const std::string text = std::to_string(i);
    const float w = BLF_width(font, text.c_str(), text.size());
    const float x = screen.x - 0.5f * w;
    const float y = screen.y - 0.5f * height;
    if (x >= visible.xmin + padding && x + w <= visible.xmax - padding &&
        y >= visible.ymin + padding && y + height <= visible.ymax - padding)
    {
      BLF_draw_default(x, y, 0.0f, text.c_str(), text.size());
    }
  }
}

static void drawviewborder(Scene *scene,
                           Depsgraph *depsgraph,
                           ARegion *region,
                           View3D *v3d,
                           const int film_fit,
                           const int field_guides)
{
  float x1, x2, y1, y2;
  float x1i, x2i, y1i, y2i;

  Camera *ca = nullptr;
  RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);

  if (v3d->camera == nullptr) {
    return;
  }
  if (v3d->camera->type == OB_CAMERA) {
    ca = id_cast<Camera *>(v3d->camera->data);
  }

  const rctf viewborder = BKE_camera_view_border(
      scene, depsgraph, v3d, rv3d, region->winx, region->winy, false, false, true);
  /* the offsets */
  x1 = viewborder.xmin;
  y1 = viewborder.ymin;
  x2 = viewborder.xmax;
  y2 = viewborder.ymax;

  const float roll = rv3d->camroll;
  const bool is_flipped_x = (rv3d->rflag & RV3D_FLIP_X) != 0;
  const bool fields = field_guides && ca && ELEM(ca->type, CAM_PERSP, CAM_ORTHO) &&
                      !(scene->r.scemode & R_MULTIVIEW) && !(v3d->flag2 & V3D_HIDE_OVERLAYS) &&
                      (v3d->flag2 & V3D_SHOW_CAMERA_GUIDES) && std::isfinite(roll) &&
                      axismeld_valid_camera_border(viewborder);
  const bool chart = fields && (field_guides & V3D_AXIS_FIELD_CHART);
  GPU_line_width(1.0f);

  /* apply offsets so the real 3D camera shows through */

  /* NOTE: quite un-scientific but without this bit extra
   * 0.0001 on the lower left the 2D border sometimes
   * obscures the 3D camera border */
  /* NOTE: with VIEW3D_CAMERA_BORDER_HACK defined this error isn't noticeable
   * but keep it here in case we need to remove the workaround */
  x1i = int(x1 - 1.0001f);
  y1i = int(y1 - 1.0001f);
  x2i = int(x2 + (1.0f - 0.0001f));
  y2i = int(y2 + (1.0f - 0.0001f));

  uint shdr_pos = GPU_vertformat_attr_add(
      immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);

  /* First, solid lines. */
  {
    immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);

    /* Apply roll. */
    if (roll != 0.0f || is_flipped_x) {
      GPU_matrix_push();
      const int center_x = region->winx / 2;
      const int center_y = region->winy / 2;
      GPU_matrix_translate_2f(center_x, center_y);
      if (is_flipped_x) {
        GPU_matrix_scale_2f(-1.0f, 1.0f);
      }
      if (roll != 0.0f) {
        GPU_matrix_rotate_2d(RAD2DEG(roll));
      }
      GPU_matrix_translate_2f(-center_x, -center_y);
    }

    /* passepartout, specified in camera edit buttons */
    if (ca && (ca->flag & CAM_SHOWPASSEPARTOUT) && ca->passepartalpha > 0.000001f &&
        v3d->flag2 & V3D_SHOW_CAMERA_PASSEPARTOUT)
    {
      const float winx = (region->winx + 1);
      const float winy = (region->winy + 1);

      float alpha = 1.0f;

      if (ca->passepartalpha != 1.0f) {
        GPU_blend(GPU_BLEND_ALPHA);
        alpha = ca->passepartalpha;
      }

      immUniformThemeColorAlpha(TH_CAMERA_PASSEPARTOUT, alpha);

      if (roll == 0.0f) {
        if (x1i > 0.0f) {
          immRectf(shdr_pos, 0.0f, winy, x1i, 0.0f);
        }
        if (x2i < winx) {
          immRectf(shdr_pos, x2i, winy, winx, 0.0f);
        }
        if (y2i < winy) {
          immRectf(shdr_pos, x1i, winy, x2i, y2i);
        }
        if (y2i > 0.0f) {
          immRectf(shdr_pos, x1i, y1i, x2i, 0.0f);
        }
      }
      else {
        const float padding = math::max(winx, winy);

        immRectf(shdr_pos, -padding, winy + padding, x1i, -padding);
        immRectf(shdr_pos, x2i, winy + padding, winx + padding, -padding);
        immRectf(shdr_pos, x1i, winy + padding, x2i, y2i);
        immRectf(shdr_pos, x1i, y1i, x2i, -padding);
      }

      GPU_blend(GPU_BLEND_NONE);
      immUniformThemeColor3(TH_BACK);
      imm_draw_box_wire_2d(shdr_pos, x1i, y1i, x2i, y2i);
    }

    if (fields && (field_guides & V3D_AXIS_FILM_PIVOT)) {
      /* Match the integer pivot of the active roll/flip matrix, not the panned frame. */
      const float x = region->winx / 2;
      const float y = region->winy / 2;
      const float unit = UI_SCALE_FAC;
      const float radius = 12.0f * unit;
      immUniformColor3f(0.3f, 1.0f, 0.55f);
      imm_draw_circle_partial_wire_2d(shdr_pos, x, y, radius, 40, 65.0f, 295.0f);

      /* The arc ends at twelve o'clock. Offset the tip clear of the center guide. */
      const float top = y + radius;
      immBegin(GPU_PRIM_TRIS, 3);
      immVertex2f(shdr_pos, x - unit, top + 3.0f * unit);
      immVertex2f(shdr_pos, x - unit, top - 3.0f * unit);
      immVertex2f(shdr_pos, x + 4.0f * unit, top);
      immEnd();
    }

    if (fields && (field_guides & V3D_AXIS_FILM_ORIGIN)) {
      /* Only zero the image-plane shift. The viewport plane keeps its actual shift,
       * zoom and pan, so the optical axis need not pass through the frame center. */
      const rctf axial = BKE_camera_view_border(
          scene, depsgraph, v3d, rv3d, region->winx, region->winy, true, false, true);
      if (axismeld_valid_camera_border(axial)) {
        const float x = BLI_rctf_cent_x(&axial);
        const float y = BLI_rctf_cent_y(&axial);
        const float radius = 7.0f * UI_SCALE_FAC;
        immUniformColor3f(1.0f, 0.65f, 0.1f);
        imm_draw_circle_wire_2d(shdr_pos, x, y, radius * 0.65f, 24);
        immBegin(GPU_PRIM_LINES, 4);
        immVertex2f(shdr_pos, x - radius, y);
        immVertex2f(shdr_pos, x + radius, y);
        immVertex2f(shdr_pos, x, y - radius);
        immVertex2f(shdr_pos, x, y + radius);
        immEnd();
      }
    }

#ifdef VIEW3D_CAMERA_BORDER_HACK
    if (view3d_camera_border_hack_test == true) {
      immUniformColor3ubv(view3d_camera_border_hack_col);
      imm_draw_box_wire_2d(shdr_pos, x1i + 1, y1i + 1, x2i - 1, y2i - 1);
      view3d_camera_border_hack_test = false;
    }
#endif

    immUnbindProgram();
  }

  /* When overlays are disabled, only show camera outline & passepartout. */
  if (v3d->flag2 & V3D_HIDE_OVERLAYS || !(v3d->flag2 & V3D_SHOW_CAMERA_GUIDES)) {
    if (roll != 0.0f || is_flipped_x) {
      GPU_matrix_pop();
    }
    return;
  }

  /* And now, the dashed lines! */
  immBindBuiltinProgram(GPU_SHADER_3D_LINE_DASHED_UNIFORM_COLOR);

  {
    float viewport_size[4];
    GPU_viewport_size_get_f(viewport_size);
    immUniform2f("viewport_size", viewport_size[2], viewport_size[3]);

    immUniform1i("colors_len", 0); /* "simple" mode */
    immUniform1f("dash_width", 6.0f);
    immUniform1f("udash_factor", 0.5f);

    /* outer line not to confuse with object selection */
    if (v3d->flag2 & V3D_LOCK_CAMERA) {
      immUniformThemeColor(TH_REDALERT);
      imm_draw_box_wire_2d(shdr_pos, x1i - 1, y1i - 1, x2i + 1, y2i + 1);
    }

    immUniformThemeColor3(TH_VIEW_OVERLAY);
    imm_draw_box_wire_2d(shdr_pos, x1i, y1i, x2i, y2i);
  }

  /* Render Border. */
  if (scene->r.mode & R_BORDER) {
    float x3, y3, x4, y4;

    x3 = floorf(x1 + (scene->r.border.xmin * (x2 - x1))) - 1;
    y3 = floorf(y1 + (scene->r.border.ymin * (y2 - y1))) - 1;
    x4 = floorf(x1 + (scene->r.border.xmax * (x2 - x1))) + (U.pixelsize - 1);
    y4 = floorf(y1 + (scene->r.border.ymax * (y2 - y1))) + (U.pixelsize - 1);

    immUniformColor3f(1.0f, 0.25f, 0.25f);
    imm_draw_box_wire_2d(shdr_pos, x3, y3, x4, y4);
  }

  /* safety border */
  if (ca && (v3d->flag2 & V3D_SHOW_CAMERA_GUIDES)) {
    GPU_blend(GPU_BLEND_ALPHA);

    if (chart) {
      /* The native output border already draws field 12. Do not duplicate its outline. */
      const float x = BLI_rctf_cent_x(&viewborder);
      const float y = BLI_rctf_cent_y(&viewborder);
      immUniformThemeColorAlpha(TH_VIEW_OVERLAY, 0.55f);
      for (int i = 1; i < 12; i++) {
        const float dx = BLI_rctf_size_x(&viewborder) * (float(i) / 24.0f);
        const float dy = BLI_rctf_size_y(&viewborder) * (float(i) / 24.0f);
        imm_draw_box_wire_2d(shdr_pos, x - dx, y - dy, x + dx, y + dy);
      }
    }

    ED_draw_composition_guides(
        shdr_pos, ca->composition_guide_flags, &viewborder, ca->composition_guide_color);

    if (ca->flag & CAM_SHOW_SAFE_MARGINS) {
      rctf margins_rect{};
      margins_rect.xmin = x1;
      margins_rect.xmax = x2;
      margins_rect.ymin = y1;
      margins_rect.ymax = y2;

      /* draw */
      immUniformThemeColorAlpha(TH_VIEW_OVERLAY, 0.75f);

      ui::draw_safe_areas(
          shdr_pos, &margins_rect, scene->safe_areas.title, scene->safe_areas.action);

      if (ca->flag & CAM_SHOW_SAFE_CENTER) {
        rctf center_rect{};
        center_rect.xmin = x1;
        center_rect.xmax = x2;
        center_rect.ymin = y1;
        center_rect.ymax = y2;
        ui::draw_safe_areas(shdr_pos,
                            &center_rect,
                            scene->safe_areas.title_center,
                            scene->safe_areas.action_center);
      }
    }

    const bool preview = ca->type == CAM_PERSP && film_fit >= 1 && film_fit <= 4;
    if ((ca->flag & CAM_SHOWSENSOR) || preview) {
      /* determine sensor fit, and get sensor x/y, for auto fit we
       * assume and square sensor and only use sensor_x */
      float sizex = scene->r.xsch * scene->r.xasp;
      float sizey = scene->r.ysch * scene->r.yasp;
      int sensor_fit = BKE_camera_sensor_fit(ca->sensor_fit, sizex, sizey);
      float sensor_x = ca->sensor_x;
      float sensor_y = (ca->sensor_fit == CAMERA_SENSOR_FIT_AUTO) ? ca->sensor_x : ca->sensor_y;

      /* determine sensor plane */
      rctf rect;

      if (sensor_fit == CAMERA_SENSOR_FIT_HOR) {
        float sensor_scale = (x2i - x1i) / sensor_x;
        float sensor_height = sensor_scale * sensor_y;

        rect.xmin = x1i;
        rect.xmax = x2i;
        rect.ymin = (y1i + y2i) * 0.5f - sensor_height * 0.5f;
        rect.ymax = rect.ymin + sensor_height;
      }
      else {
        float sensor_scale = (y2i - y1i) / sensor_y;
        float sensor_width = sensor_scale * sensor_x;

        rect.xmin = (x1i + x2i) * 0.5f - sensor_width * 0.5f;
        rect.xmax = rect.xmin + sensor_width;
        rect.ymin = y1i;
        rect.ymax = y2i;
      }

      /* draw */
      immUniformThemeColorShadeAlpha(TH_VIEW_OVERLAY, 100, 255);

      /* TODO: Was using:
       * `draw_roundbox_4fv(false, rect.xmin, rect.ymin, rect.xmax, rect.ymax, 2.0f, color);`
       * We'll probably need a new imm_draw_line_roundbox_dashed or that - though in practice the
       * 2.0f round corner effect was nearly not visible anyway. */
      imm_draw_box_wire_2d(shdr_pos, rect.xmin, rect.ymin, rect.xmax, rect.ymax);

      /* Camera guides only. Keep the actual camera projection and output frame intact. */
      if (preview && sizex > 0 && sizey > 0) {
        const float aspect = sizex / sizey;
        const float width = BLI_rctf_size_x(&rect);
        const float height = BLI_rctf_size_y(&rect);
        /* Fill inscribes the reference frame. Overscan circumscribes the sensor. */
        const bool fit_width = film_fit == 2 || (film_fit == 1 && width <= height * aspect) ||
                               (film_fit == 4 && width > height * aspect);
        const float half_x = (fit_width ? width : height * aspect) * 0.5f;
        const float half_y = (fit_width ? width / aspect : height) * 0.5f;
        const float x = BLI_rctf_cent_x(&rect);
        const float y = BLI_rctf_cent_y(&rect);
        immUniformColor3f(0.1f, 0.85f, 1.0f);
        immUniform1f("dash_width", 11.0f);
        imm_draw_box_wire_2d(shdr_pos, x - half_x, y - half_y, x + half_x, y + half_y);
      }
    }

    GPU_blend(GPU_BLEND_NONE);
  }

  immUnbindProgram();
  /* end dashed lines */

  /* camera name - draw in highlighted text color */
  if (ca && ((v3d->overlay.flag & V3D_OVERLAY_HIDE_TEXT) == 0) && (ca->flag & CAM_SHOWNAME)) {
    ui::theme::font_theme_color_set(BLF_default(), TH_TEXT_HI);
    BLF_draw_default(x1i,
                     y1i - (0.7f * U.widget_unit),
                     0.0f,
                     v3d->camera->id.name + 2,
                     sizeof(v3d->camera->id.name) - 2);
  }

  if (roll != 0.0f || is_flipped_x) {
    GPU_matrix_pop();
  }
  if (chart && !(v3d->overlay.flag & V3D_OVERLAY_HIDE_TEXT) &&
      !(v3d->runtime.axismeld_display_options & V3D_AXIS_HIDE_HUD))
  {
    axismeld_field_numbers(region, viewborder, roll, is_flipped_x);
  }
}

static void drawrenderborder(ARegion *region, View3D *v3d)
{
  /* use the same program for everything */
  uint shdr_pos = GPU_vertformat_attr_add(
      immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);

  GPU_line_width(1.0f);

  immBindBuiltinProgram(GPU_SHADER_3D_LINE_DASHED_UNIFORM_COLOR);

  float viewport_size[4];
  GPU_viewport_size_get_f(viewport_size);
  immUniform2f("viewport_size", viewport_size[2], viewport_size[3]);

  immUniform1i("colors_len", 0); /* "simple" mode */
  immUniform4f("color", 1.0f, 0.25f, 0.25f, 1.0f);
  immUniform1f("dash_width", 6.0f);
  immUniform1f("udash_factor", 0.5f);

  imm_draw_box_wire_2d(shdr_pos,
                       v3d->render_border.xmin * region->winx,
                       v3d->render_border.ymin * region->winy,
                       v3d->render_border.xmax * region->winx,
                       v3d->render_border.ymax * region->winy);

  immUnbindProgram();
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Other Elements
 * \{ */

float ED_scene_grid_scale(const Scene *scene, const char **r_grid_unit)
{
  /* apply units */
  if (scene->unit.system) {
    const void *usys;
    int len;

    BKE_unit_system_get(scene->unit.system, B_UNIT_LENGTH, &usys, &len);

    if (usys) {
      int i = BKE_unit_base_get(usys);
      if (r_grid_unit) {
        *r_grid_unit = IFACE_(BKE_unit_display_name_get(usys, i));
      }
      return float(BKE_unit_scalar_get(usys, i)) / scene->unit.scale_length;
    }
  }

  return 1.0f;
}

float ED_view3d_grid_scale(const Scene *scene, const View3D *v3d, const char **r_grid_unit)
{
  return v3d->grid * ED_scene_grid_scale(scene, r_grid_unit);
}

#define STEPS_LEN 8
static void view3d_grid_steps_ex(const Scene *scene,
                                 const View3D *v3d,
                                 const RegionView3D *rv3d,
                                 float r_grid_steps[STEPS_LEN],
                                 void const **r_usys_pt,
                                 int *r_len)
{
  const void *usys;
  int len;
  BKE_unit_system_get(scene->unit.system, B_UNIT_LENGTH, &usys, &len);
  float grid_scale = v3d->grid;
  BLI_assert(STEPS_LEN >= len);

  if (usys) {
    if (rv3d->view == RV3D_VIEW_USER) {
      /* Skip steps */
      len = BKE_unit_base_get(usys) + 1;
    }

    grid_scale /= scene->unit.scale_length;

    int i;
    for (i = 0; i < len; i++) {
      r_grid_steps[i] = float(BKE_unit_scalar_get(usys, len - 1 - i)) * grid_scale;
    }
    for (; i < STEPS_LEN; i++) {
      /* Fill last slots */
      r_grid_steps[i] = r_grid_steps[len - 1];
    }
  }
  else {
    len = STEPS_LEN;
    if (rv3d->view != RV3D_VIEW_USER) {
      /* Allow 3 more subdivisions. */
      grid_scale /= powf(v3d->gridsubdiv, 3);
    }
    int subdiv = 1;
    for (int i = 0;; i++) {
      r_grid_steps[i] = grid_scale * subdiv;

      if (i == STEPS_LEN - 1) {
        break;
      }
      subdiv *= v3d->gridsubdiv;
    }
  }
  if (r_usys_pt) {
    *r_usys_pt = usys;
  }
  if (r_len) {
    *r_len = len;
  }
}

void ED_view3d_grid_steps(const Scene *scene,
                          const View3D *v3d,
                          const RegionView3D *rv3d,
                          float r_grid_steps[STEPS_LEN])
{
  view3d_grid_steps_ex(scene, v3d, rv3d, r_grid_steps, nullptr, nullptr);
}

float ED_view3d_grid_view_scale(const Scene *scene,
                                const View3D *v3d,
                                const ARegion *region,
                                const char **r_grid_unit)
{
  float grid_scale;
  const RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);
  if (!rv3d->is_persp && RV3D_VIEW_IS_AXIS(rv3d->view)) {
    /* Decrease the distance between grid snap points depending on zoom. */
    float dist = 12.0f / (region->sizex * rv3d->winmat[0][0]);
    float grid_steps[STEPS_LEN];
    const void *usys;
    int grid_steps_len;
    view3d_grid_steps_ex(scene, v3d, rv3d, grid_steps, &usys, &grid_steps_len);
    int i = 0;
    while (true) {
      grid_scale = grid_steps[i];
      if (grid_scale > dist || i == (grid_steps_len - 1)) {
        break;
      }
      i++;
    }

    if (r_grid_unit && usys) {
      *r_grid_unit = IFACE_(BKE_unit_display_name_get(usys, grid_steps_len - i - 1));
    }
  }
  else {
    grid_scale = ED_view3d_grid_scale(scene, v3d, r_grid_unit);
  }

  return grid_scale;
}

#undef STEPS_LEN

static void draw_view_axis(RegionView3D *rv3d, const rcti *rect)
{
  const float k = U.rvisize * UI_SCALE_FAC; /* axis size */
  /* axis alpha offset (rvibright has range 0-10) */
  const int bright = -20 * (10 - U.rvibright);

  /* Axis center in screen coordinates.
   *
   * - Unit size offset so small text doesn't draw outside the screen
   * - Extra X offset because of the panel expander.
   */
  const float startx = rect->xmax - (k + UI_UNIT_X * 1.5);
  const float starty = rect->ymax - (k + UI_UNIT_Y);

  float axis_pos[3][2];
  float axis_col[3][4];

  int axis_order[3] = {0, 1, 2};
  axis_sort_v3(rv3d->viewinv[2], axis_order);

  for (int axis_i = 0; axis_i < 3; axis_i++) {
    int i = axis_order[axis_i];

    /* get position of each axis tip on screen */
    float vec[3] = {0.0f};
    vec[i] = 1.0f;
    mul_qt_v3(rv3d->viewquat, vec);
    axis_pos[i][0] = startx + vec[0] * k;
    axis_pos[i][1] = starty + vec[1] * k;

    /* get color of each axis */
    ui::theme::get_color_shade_3fv(TH_AXIS_X + i, bright, axis_col[i]); /* rgb */
    axis_col[i][3] = hypotf(vec[0], vec[1]);                            /* alpha */
  }

  /* draw axis lines */
  GPU_line_width(2.0f);
  GPU_line_smooth(true);
  GPU_blend(GPU_BLEND_ALPHA);

  GPUVertFormat *format = immVertexFormat();
  uint pos = GPU_vertformat_attr_add(format, "pos", gpu::VertAttrType::SFLOAT_32_32);
  uint col = GPU_vertformat_attr_add(format, "color", gpu::VertAttrType::SFLOAT_32_32_32_32);

  immBindBuiltinProgram(GPU_SHADER_3D_FLAT_COLOR);
  immBegin(GPU_PRIM_LINES, 6);

  for (int axis_i = 0; axis_i < 3; axis_i++) {
    int i = axis_order[axis_i];

    immAttr4fv(col, axis_col[i]);
    immVertex2f(pos, startx, starty);
    immAttr4fv(col, axis_col[i]);
    immVertex2fv(pos, axis_pos[i]);
  }

  immEnd();
  immUnbindProgram();
  GPU_line_smooth(false);

  /* draw axis names */
  for (int axis_i = 0; axis_i < 3; axis_i++) {
    int i = axis_order[axis_i];

    const char axis_text[2] = {char('x' + i), '\0'};
    BLF_color4fv(BLF_default(), axis_col[i]);
    BLF_draw_default(axis_pos[i][0] + 2, axis_pos[i][1] + 2, 0.0f, axis_text, 1);
  }
}

#ifdef WITH_INPUT_NDOF
/**
 * Draw center and axis of rotation for ongoing 3D mouse navigation.
 */
static void draw_ndof_guide_orbit_axis(const RegionView3D *rv3d)
{
  float o[3];   /* center of rotation */
  float end[3]; /* endpoints for drawing */

  float color[4] = {0.0f, 0.42f, 1.0f, 1.0f}; /* bright blue so it matches device LEDs */

  negate_v3_v3(o, rv3d->ofs);

  GPU_blend(GPU_BLEND_ALPHA);
  GPU_depth_mask(false); /* Don't overwrite the Z-buffer. */

  GPUVertFormat *format = immVertexFormat();
  uint pos = GPU_vertformat_attr_add(format, "pos", gpu::VertAttrType::SFLOAT_32_32_32);
  uint col = GPU_vertformat_attr_add(format, "color", gpu::VertAttrType::SFLOAT_32_32_32_32);

  immBindBuiltinProgram(GPU_SHADER_3D_SMOOTH_COLOR);

  if (rv3d->ndof_rot_angle != 0.0f) {
    /* -- draw rotation axis -- */
    float scaled_axis[3];
    const float scale = rv3d->dist;
    mul_v3_v3fl(scaled_axis, rv3d->ndof_rot_axis, scale);

    immBegin(GPU_PRIM_LINE_STRIP, 3);
    color[3] = 0; /* more transparent toward the ends */
    immAttr4fv(col, color);
    add_v3_v3v3(end, o, scaled_axis);
    immVertex3fv(pos, end);

#  if 0
    color[3] = 0.2f + fabsf(rv3d->rot_angle); /* modulate opacity with angle */
    /* ^^ neat idea, but angle is frame-rate dependent, so it's usually close to 0.2 */
#  endif

    color[3] = 0.5f; /* more opaque toward the center */
    immAttr4fv(col, color);
    immVertex3fv(pos, o);

    color[3] = 0;
    immAttr4fv(col, color);
    sub_v3_v3v3(end, o, scaled_axis);
    immVertex3fv(pos, end);
    immEnd();

    /* -- draw ring around rotation center -- */
    {
#  define ROT_AXIS_DETAIL 13

      const float s = 0.05f * scale;
      const float step = 2.0f * float(M_PI / ROT_AXIS_DETAIL);

      float q[4]; /* rotate ring so it's perpendicular to axis */
      const int upright = fabsf(rv3d->ndof_rot_axis[2]) >= 0.95f;
      if (!upright) {
        const float up[3] = {0.0f, 0.0f, 1.0f};
        float vis_angle, vis_axis[3];

        cross_v3_v3v3(vis_axis, up, rv3d->ndof_rot_axis);
        vis_angle = acosf(dot_v3v3(up, rv3d->ndof_rot_axis));
        axis_angle_to_quat(q, vis_axis, vis_angle);
      }

      immBegin(GPU_PRIM_LINE_LOOP, ROT_AXIS_DETAIL);
      color[3] = 0.25f; /* somewhat faint */
      immAttr4fv(col, color);
      float angle = 0.0f;
      for (int i = 0; i < ROT_AXIS_DETAIL; i++, angle += step) {
        float p[3] = {s * cosf(angle), s * sinf(angle), 0.0f};

        if (!upright) {
          mul_qt_v3(q, p);
        }

        add_v3_v3(p, o);
        immVertex3fv(pos, p);
      }
      immEnd();

#  undef ROT_AXIS_DETAIL
    }

    color[3] = 1.0f; /* solid dot */
  }
  else {
    color[3] = 0.5f; /* see-through dot */
  }

  immUnbindProgram();

  /* -- draw rotation center -- */
  immBindBuiltinProgram(GPU_SHADER_3D_POINT_UNIFORM_SIZE_UNIFORM_COLOR_AA);
  immUniform1f("size", 7.0f);
  immUniform4fv("color", float4(color));
  immBegin(GPU_PRIM_POINTS, 1);
  immAttr4fv(col, color);
  immVertex3fv(pos, o);
  immEnd();
  immUnbindProgram();

  GPU_blend(GPU_BLEND_NONE);
  GPU_depth_mask(true);
}

static void draw_ndof_guide_orbit_center(const RegionView3D *rv3d)
{
  uchar color[4] = {0, 108, 255, 255}; /* bright blue so it matches device LEDs */
  GPU_blend(GPU_BLEND_ALPHA);
  GPU_depth_mask(false); /* Don't overwrite the Z-buffer. */

  GPUVertFormat *format = immVertexFormat();
  uint pos = GPU_vertformat_attr_add(format, "pos", gpu::VertAttrType::SFLOAT_32_32_32);
  uint col = GPU_vertformat_attr_add(format, "color", gpu::VertAttrType::UNORM_8_8_8_8);

  immBindBuiltinProgram(GPU_SHADER_3D_POINT_UNIFORM_SIZE_UNIFORM_COLOR_AA);
  immUniform1f("size", 7.0f);
  immUniform4fv("color", float4(color));
  immBegin(GPU_PRIM_POINTS, 1);
  immAttr4ubv(col, color);
  float center[3];
  negate_v3_v3(center, rv3d->ndof_ofs);
  immVertex3fv(pos, center);
  immEnd();
  immUnbindProgram();

  GPU_blend(GPU_BLEND_NONE);
  GPU_depth_mask(true);
}

#endif /* WITH_INPUT_NDOF */

/**
 * Render and camera border
 */
static void view3d_draw_border(const bContext *C, ARegion *region)
{
  Scene *scene = CTX_data_scene(C);
  Depsgraph *depsgraph = CTX_data_expect_evaluated_depsgraph(C);
  RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);
  View3D *v3d = CTX_wm_view3d(C);

  if (rv3d->persp == RV3D_CAMOB) {
    int film_fit = (v3d->runtime.axismeld_view_options & V3D_AXIS_FILM_FIT_MASK) >>
                   V3D_AXIS_FILM_FIT_SHIFT;
    int field_guides = v3d->runtime.axismeld_field_guides;
    if ((film_fit || field_guides) &&
        (!STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || !CTX_wm_window(C) ||
         !screen_maya_layout(CTX_wm_window(C))))
    {
      film_fit = 0;
      field_guides = 0;
    }
    drawviewborder(scene, depsgraph, region, v3d, film_fit, field_guides);
  }
  else if (v3d->flag2 & V3D_RENDER_BORDER) {
    drawrenderborder(region, v3d);
  }
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Draw Text & Info
 * \{ */

/**
 * Draw Info
 */
static void view3d_draw_grease_pencil(const bContext * /*C*/)
{
  /* TODO: viewport. */
}

/**
 * Viewport Name
 */
static const char *view3d_get_name(View3D *v3d, RegionView3D *rv3d)
{
  const char *name = nullptr;
  const bool is_locked = RV3D_LOCK_FLAGS(rv3d) & RV3D_LOCK_ROTATION;

  switch (rv3d->view) {
    case RV3D_VIEW_FRONT:
      if (is_locked) {
        name = IFACE_("Front");
      }
      else if (rv3d->persp == RV3D_ORTHO) {
        name = IFACE_("Front Orthographic");
      }
      else {
        name = IFACE_("Front Perspective");
      }
      break;
    case RV3D_VIEW_BACK:
      if (is_locked) {
        name = IFACE_("Back");
      }
      else if (rv3d->persp == RV3D_ORTHO) {
        name = IFACE_("Back Orthographic");
      }
      else {
        name = IFACE_("Back Perspective");
      }
      break;
    case RV3D_VIEW_TOP:
      if (is_locked) {
        name = IFACE_("Top");
      }
      else if (rv3d->persp == RV3D_ORTHO) {
        name = IFACE_("Top Orthographic");
      }
      else {
        name = IFACE_("Top Perspective");
      }
      break;
    case RV3D_VIEW_BOTTOM:
      if (is_locked) {
        name = IFACE_("Bottom");
      }
      else if (rv3d->persp == RV3D_ORTHO) {
        name = IFACE_("Bottom Orthographic");
      }
      else {
        name = IFACE_("Bottom Perspective");
      }
      break;
    case RV3D_VIEW_RIGHT:
      if (is_locked) {
        name = IFACE_("Right");
      }
      else if (rv3d->persp == RV3D_ORTHO) {
        name = IFACE_("Right Orthographic");
      }
      else {
        name = IFACE_("Right Perspective");
      }
      break;
    case RV3D_VIEW_LEFT:
      if (is_locked) {
        name = IFACE_("Left");
      }
      else if (rv3d->persp == RV3D_ORTHO) {
        name = IFACE_("Left Orthographic");
      }
      else {
        name = IFACE_("Left Perspective");
      }
      break;

    default:
      if (rv3d->persp == RV3D_CAMOB) {
        if ((v3d->camera) && (v3d->camera->type == OB_CAMERA)) {
          const Camera *cam = id_cast<const Camera *>(v3d->camera->data);
          if (cam->type == CAM_PERSP) {
            name = IFACE_("Camera Perspective");
          }
          else if (cam->type == CAM_ORTHO) {
            name = IFACE_("Camera Orthographic");
          }
          else if (cam->type == CAM_PANO) {
            name = IFACE_("Camera Panoramic");
          }
          else {
            BLI_assert(cam->type == CAM_CUSTOM);
            name = IFACE_("Camera Custom");
          }
        }
        else {
          name = IFACE_("Object as Camera");
        }
      }
      else {
        name = (rv3d->persp == RV3D_ORTHO) ? IFACE_("User Orthographic") :
                                             IFACE_("User Perspective");
      }
  }

  return name;
}

static void append_local_scope(const bContext *C, View3D *v3d, fmt::memory_buffer &name)
{
  namespace isolate = ed::mesh::isolate;
  const isolate::Counts *counts = isolate::counts(v3d);
  if (CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH || (!counts && !isolate::window_enabled(C))) {
    name.append(StringRef(IFACE_(" (Local)")));
    return;
  }
  const bool chinese = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
  if (!counts) {
    name.append(StringRef(chinese ? "（独立显示物体）" : IFACE_(" (Isolate Objects)")));
    return;
  }
  name.append(StringRef(chinese ? "（独立显示 " : IFACE_(" (Isolate Faces ")));
  fmt::format_to(std::back_inserter(name), "{}/{}", counts->visible_faces, counts->total_faces);
  if (chinese) {
    name.append(StringRef(" 面"));
  }
  if (counts->outside_verts || counts->outside_edges || counts->outside_faces) {
    name.append(StringRef(chinese ? " · 范围外选中" : IFACE_(" · Selected outside")));
    const auto append_count = [&](const int count, const char *unit) {
      if (count) {
        fmt::format_to(std::back_inserter(name), " {}{}", count, unit);
      }
    };
    append_count(counts->outside_verts, chinese ? " 点" : "V");
    append_count(counts->outside_edges, chinese ? " 边" : "E");
    append_count(counts->outside_faces, chinese ? " 面" : "F");
  }
  name.append(StringRef(chinese ? "）" : ")"));
}

static void draw_viewport_name(
    const bContext *C, ARegion *region, View3D *v3d, int xoffset, int *yoffset)
{
  RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);
  /* Append text directly, the inline buffer avoids allocating in practice. */
  fmt::memory_buffer name;
  name.append(StringRef(view3d_get_name(v3d, rv3d)));

  if (RV3D_VIEW_IS_AXIS(rv3d->view) && (rv3d->view_axis_roll != RV3D_VIEW_AXIS_ROLL_0)) {
    const char *axis_roll;
    switch (rv3d->view_axis_roll) {
      case RV3D_VIEW_AXIS_ROLL_90:
        axis_roll = " 90\xC2\xB0";
        break;
      case RV3D_VIEW_AXIS_ROLL_180:
        axis_roll = " 180\xC2\xB0";
        break;
      default:
        axis_roll = " -90\xC2\xB0";
        break;
    }
    name.append(StringRef(axis_roll));
  }

  if (v3d->localvd) {
    append_local_scope(C, v3d, name);
  }

  /* Indicate that clipping region is enabled. */
  if (RV3D_CLIPPING_ENABLED(v3d, rv3d)) {
    name.append(StringRef(IFACE_(" (Clipped)")));
  }

  /* Indicate that the view is flipped. */
  if (rv3d->persp == RV3D_CAMOB) {
    const eRegionView3D_ViewFlipRoll flip_roll = ED_view3d_effective_flip_axis(rv3d);

    switch (flip_roll) {
      case eRegionView3D_ViewFlipRoll::FlipOther:
        name.append(StringRef(IFACE_(" (Flipped) (Rolled)")));
        break;
      case eRegionView3D_ViewFlipRoll::FlipX:
        name.append(StringRef(IFACE_(" (Flipped X)")));
        break;
      case eRegionView3D_ViewFlipRoll::FlipY:
        name.append(StringRef(IFACE_(" (Flipped Y)")));
        break;
      case eRegionView3D_ViewFlipRoll::Roll0:
        break;
      case eRegionView3D_ViewFlipRoll::Roll90:
        name.append(StringRef(IFACE_(" (90\xC2\xB0)")));
        break;
      case eRegionView3D_ViewFlipRoll::Roll180:
        name.append(StringRef(IFACE_(" (180\xC2\xB0)")));
        break;
      case eRegionView3D_ViewFlipRoll::Roll270:
        name.append(StringRef(IFACE_(" (-90\xC2\xB0)")));
        break;
      case eRegionView3D_ViewFlipRoll::RollOther:
        name.append(StringRef(IFACE_(" (Rolled)")));
        break;
    }
  }

  *yoffset -= VIEW3D_OVERLAY_LINEHEIGHT;
  BLF_draw_default(xoffset, *yoffset, 0.0f, name.data(), name.size());
}

static bool is_grease_pencil_with_layer_keyframe(const Object &ob)
{
  if (ob.type != OB_GREASE_PENCIL) {
    return false;
  }

  using namespace blender::bke::greasepencil;
  const GreasePencil &grease_pencil = *id_cast<GreasePencil *>(ob.data);
  for (const Layer *layer : grease_pencil.layers()) {
    if (!layer->frames().is_empty()) {
      return true;
    }
  }
  return false;
}

/**
 * Draw info beside axes in top-left corner:
 * collection, object name, bone name (if available).
 */
static void draw_selected_name(const Main &bmain,
                               const View3D *v3d,
                               Scene *scene,
                               ViewLayer *view_layer,
                               Object *ob,
                               int xoffset,
                               int *yoffset)
{
  const int cfra = scene->r.cfra;
  const char *msg_pin = " (Soloed)";
  const char *msg_sep = " : ";
  /* Breadcrumbs separator (right angle chevron). */
  const char *msg_sep_ob = "  \u203A  ";

  const int font_id = BLF_default();

  const char *info_array[16];
  int i = 0;

  /* Info can contain:
   * - 1 collection name `(MAX_ID_NAME - 2 + 3)`.
   * - 1 object name `(MAX_ID_NAME - 2)`.
   * - 1 object data name `(MAX_ID_NAME - 2)`.
   * - 2 non-ID data names (bones, shape-keys...) `(MAX_NAME * 2)`.
   * - 2 BREAD_CRUMB_SEPARATOR(s) `(10)`.
   * - 1 SHAPE_KEY_PINNED marker and a trailing '\0' `(9+1)` - translated, so give some room!
   */

  if ((ob == nullptr) || (ob->mode == OB_MODE_OBJECT)) {
    BKE_view_layer_synced_ensure(bmain, scene, view_layer);
    LayerCollection *layer_collection = BKE_view_layer_active_collection_get(view_layer);
    info_array[i++] = BKE_collection_ui_name_get(layer_collection->collection);
    if (ob != nullptr) {
      info_array[i++] = " | ";
    }
  }

  /* check if there is an object */
  if (ob) {
    info_array[i++] = ob->id.name + 2;

    /* Show object data name when not in object mode. */
    if (ob->mode != OB_MODE_OBJECT) {
      if (const ID *data_id = static_cast<const ID *>(ob->data)) {
        info_array[i++] = msg_sep_ob;
        info_array[i++] = data_id->name + 2;
      }
    }

    /* name(s) to display depends on type of object */
    if (ob->type == OB_ARMATURE) {
      bArmature *arm = id_cast<bArmature *>(ob->data);

      /* show name of active bone too (if possible) */
      if (arm->edbo) {
        if (arm->act_edbone) {
          info_array[i++] = msg_sep_ob;
          info_array[i++] = arm->act_edbone->name;
        }
      }
      else if (ob->mode & OB_MODE_POSE) {
        if (arm->act_bone) {

          if (ANIM_bonecoll_is_visible_actbone(arm)) {
            info_array[i++] = msg_sep_ob;
            info_array[i++] = arm->act_bone->name;
          }
        }
      }
    }
    else if (ELEM(ob->type, OB_MESH, OB_LATTICE, OB_CURVES_LEGACY)) {
      /* Try to display active bone and active shape-key too (if they exist). */

      if (ob->type == OB_MESH && ob->mode & OB_MODE_WEIGHT_PAINT) {
        Object *armobj = BKE_object_pose_armature_get(ob);
        if (armobj && armobj->mode & OB_MODE_POSE) {
          bArmature *arm = id_cast<bArmature *>(armobj->data);
          if (arm->act_bone) {
            if (ANIM_bonecoll_is_visible_actbone(arm)) {
              info_array[i++] = msg_sep_ob;
              info_array[i++] = arm->act_bone->name;
            }
          }
        }
      }

      Key *key = BKE_key_from_object(ob);
      if (key) {
        KeyBlock *kb = static_cast<KeyBlock *>(BLI_findlink(&key->block, ob->shapenr - 1));
        if (kb) {
          info_array[i++] = msg_sep;
          info_array[i++] = kb->name;
          if (ob->shapeflag & OB_SHAPE_LOCK) {
            info_array[i++] = IFACE_(msg_pin);
          }
        }
      }
    }

    /* color depends on whether there is a keyframe */
    if (is_grease_pencil_with_layer_keyframe(*ob)) {
      ui::theme::font_theme_color_set(font_id, TH_TIME_GP_KEYFRAME);
    }

    if (animrig::id_frame_has_keyframe(id_cast<ID *>(ob),
                                       /* BKE_scene_ctime_get(scene) */ float(cfra)))
    {
      ui::theme::font_theme_color_set(font_id, TH_KEYTYPE_KEYFRAME_SELECT);
    }
  }

  if (v3d->flag2 & V3D_SHOW_VIEWER) {
    if (!v3d->viewer_path.path.is_empty()) {
      info_array[i++] = IFACE_(" (Viewer)");
    }
  }

  BLI_assert(i < int(ARRAY_SIZE(info_array)));

  char info[MAX_ID_NAME * 4];
  /* It's expected there will be enough room for the whole string in the buffer.
   * If not, increase it. */
  BLI_assert(BLI_string_len_array(info_array, i) < sizeof(info));

  BLI_string_join_array(info, sizeof(info), info_array, i);

  *yoffset -= VIEW3D_OVERLAY_LINEHEIGHT;
  BLF_draw_default(xoffset, *yoffset, 0.0f, info, sizeof(info));
}

static float4 get_low_fps_color()
{
  float col_alert[4];
  ui::theme::get_color_4fv(TH_REDALERT, col_alert);

  /* Tint the text color with red alert, using the red alert alpha as blend factor. */
  ui::theme::get_color_blend_3f(TH_TEXT_HI, TH_REDALERT, col_alert[3], col_alert);
  col_alert[3] = 1.0f;

  return col_alert;
}

static void get_fps_string(const Scene *scene, char *printable, const size_t printable_size)
{
  SceneFPS_State state;
  if (!ED_scene_fps_average_calc(scene, &state)) {
    return;
  }

  bool show_fractional = state.fps_target_is_fractional;

  const int font_id = BLF_default();

  /* Is this more than half a frame behind? */
  if (state.fps_average + 0.5f < state.fps_target) {
    /* Always show fractional when under performing. */
    show_fractional = true;
    float4 alert_rgb = get_low_fps_color();
    BLF_color4fv(font_id, alert_rgb);
  }

  if (show_fractional) {
    BLI_snprintf_utf8(printable, printable_size, ("%.2f fps"), state.fps_average);
  }
  else {
    BLI_snprintf_utf8(printable, printable_size, ("%i fps"), int(state.fps_average + 0.5f));
  }
}

/**
 * Draw animation related info:
 * frame-number, marker name (if any), active keying set (if any), and frames per second.
 */
static void draw_frame_info(Scene *scene, int xoffset, int *yoffset)
{
  const int cfra = scene->r.cfra;
  const char *msg_sep = " | ";

  /* Info can contain:
   * - 1 frame number `(7)`.
   * - 1 fps `(32 + 3)`.
   * - 1 marker name `(MAX_NAME + 3)`.
   * - 1 active keying set name `(MAX_NAME + 3)`.
   */

  std::string info = std::to_string(cfra);

  /* 8 4-bytes chars (complex writing systems like Devanagari in UTF8 encoding) */
  char printable[32];
  printable[0] = '\0';
  get_fps_string(scene, printable, sizeof(printable));

  if (U.uiflag & USER_SHOW_FPS && printable[0] != '\0') {
    info += msg_sep;
    info += printable;
  }
  else {
    /* Draw marker name on current frame, if any. */
    const char *markern = BKE_scene_find_marker_name(scene, cfra);

    if (markern) {
      info += msg_sep;
      info += markern;
    }

    /* Draw scene active keying set name, if set. */
    KeyingSet *active_ks = animrig::scene_get_active_keyingset(scene);

    if (active_ks) {
      info += msg_sep;
      info += active_ks->name;
    }
  }

  *yoffset -= VIEW3D_OVERLAY_LINEHEIGHT;
  BLF_draw_default(xoffset, *yoffset, 0.0f, info.c_str(), info.size());
}

static void draw_grid_unit_name(
    Scene *scene, ARegion *region, View3D *v3d, int xoffset, int *yoffset)
{
  RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);
  if (!rv3d->is_persp && RV3D_VIEW_IS_AXIS(rv3d->view)) {
    const char *grid_unit = nullptr;
    ED_view3d_grid_view_scale(scene, v3d, region, &grid_unit);

    if (grid_unit) {
      char numstr[32] = "";
      if (v3d->grid != 1.0f) {
        SNPRINTF_UTF8(
            numstr, "%s " BLI_STR_UTF8_MULTIPLICATION_SIGN " %.4g", grid_unit, v3d->grid);
      }

      *yoffset -= VIEW3D_OVERLAY_LINEHEIGHT;
      BLF_draw_default(xoffset, *yoffset, 0.0f, numstr[0] ? numstr : grid_unit, sizeof(numstr));
    }
  }
}

static void draw_performance_stats(Depsgraph *depsgraph,
                                   Scene *scene,
                                   View3D *v3d,
                                   const float text_color[4],
                                   const int xoffset,
                                   int *yoffset,
                                   const int line_height)
{
  const float fps_target = float(scene->frames_per_second());
  const float target_time = 1.0f / fps_target;

  std::optional<double> last_eval_time = DEG_get_last_evaluation_time(depsgraph);
  const float sync_time = v3d->runtime.last_sync_time;
  const float submission_time = v3d->runtime.last_submission_time;
  const float total_time = (last_eval_time ? *last_eval_time : 0.0f) + sync_time + submission_time;

  /* Translated labels for each stat row. */
  enum { EVAL_TIME, SYNC_TIME, TOTAL, MAX_LABELS_COUNT };
  std::string labels[MAX_LABELS_COUNT];
  labels[EVAL_TIME] = IFACE_("Evaluation");
  labels[SYNC_TIME] = IFACE_("Synchronization");
  labels[TOTAL] = IFACE_("Total");

  const int font_id = BLF_default();
  float longest_label = 0;
  for (int i = 0; i < MAX_LABELS_COUNT; ++i) {
    longest_label = std::max(longest_label,
                             BLF_width(font_id, labels[i].c_str(), labels[i].size()));
  }

  const int xoffset2 = xoffset + int(longest_label) + (0.5f * U.widget_unit);

  const auto draw_time_stat = [&](const StringRef label, const std::optional<float> time_value) {
    *yoffset -= line_height;
    BLF_draw_default(xoffset, *yoffset, 0.0f, label.data(), label.size());
    if (time_value) {
      /* Draw time in red when its over the target time per frame. */
      if (*time_value > target_time) {
        float4 alert_rgb = get_low_fps_color();
        BLF_color4fv(font_id, alert_rgb);
      }
      std::string value_string = fmt::format("{:.2f} ms", *time_value * 1000.0f);
      BLF_draw_default(xoffset2, *yoffset, 0.0f, value_string.c_str(), value_string.size());
      /* Reset the color. */
      BLF_color4fv(font_id, text_color);
    }
  };

  *yoffset -= line_height;
  draw_time_stat(labels[EVAL_TIME], last_eval_time);
  draw_time_stat(labels[SYNC_TIME], sync_time);
  draw_time_stat(labels[TOTAL], total_time);
}

/* Read the same integer-frame flags as the Timeline. Do not populate missing cache
 * indexes, enumerate instances or ask the depsgraph to evaluate while drawing. */
static std::string axismeld_point_cache_label(const bContext *C, Scene &scene)
{
  const int frame = scene.r.cfra;
  int marked = 0, known = 0, outdated = 0, unknown = 0;
  if (Object *active = CTX_data_active_object(C)) {
    BKE_ptcache_foreach_object_cache(
        *active, scene, false, [&](PTCacheID &pid, ModifierData * /*md*/) {
          const PointCache *cache = pid.cache;
          if (!cache || (cache->flag & PTCACHE_BAKING)) {
            unknown++;
            return true;
          }
          if (frame < cache->startframe || frame > cache->endframe) {
            return true;
          }
          if (cache->flag & PTCACHE_OUTDATED) {
            outdated++;
            return true;
          }
          const int64_t length = int64_t(cache->endframe) - cache->startframe + 1;
          if (!cache->cached_frames || cache->cached_frames_len != length) {
            unknown++;
            return true;
          }
          known++;
          marked += cache->cached_frames[frame - cache->startframe] != 0;
          return true;
        });
  }
  std::string text = fmt::format("{} · {}  ", IFACE_("Point Cache"), frame);
  text += known ? fmt::format("{} {}/{}", IFACE_("Marked"), marked, known) : "—";
  if (outdated) {
    text += fmt::format("  {} {}", IFACE_("Outdated"), outdated);
  }
  if (unknown) {
    text += fmt::format("  {} {}", IFACE_("Unknown"), unknown);
  }
  return text;
}

/* Match BKE_scene_camera_switch_find, but keep the marker and both cut boundaries.
 * This is display-only: never switch cameras or sort the scene's markers here. */
static void axismeld_append_camera_cut(const Scene &scene,
                                       const int start,
                                       const int end,
                                       const int width,
                                       std::string &text)
{
  const RenderData &r = scene.r;
  if ((r.mode & R_NO_CAMERA_SWITCH) || r.cfra < start || r.cfra > end ||
      !(r.framelen > 0.0f) || !std::isfinite(r.framelen) || !std::isfinite(r.subframe))
  {
    return;
  }

  const int time = int(BKE_scene_ctime_get(&scene));
  const TimeMarker *current = nullptr, *next = nullptr;
  for (const TimeMarker &marker : scene.markers) {
    if (!marker.camera || marker.camera->type != OB_CAMERA ||
        (marker.camera->visibility_flag & OB_HIDE_RENDER))
    {
      continue;
    }
    /* Strict comparisons retain the first binding in list order for a given frame. */
    if (marker.frame <= time) {
      if (!current || marker.frame > current->frame) {
        current = &marker;
      }
    }
    else if (!next || marker.frame < next->frame) {
      next = &marker;
    }
  }
  /* Like the timeline list, only label explicitly marked segments. */
  if (!current || current->camera != scene.camera) {
    return;
  }

  /* The switch uses truncated scene time. Search only the displayed playback interval,
   * including subframe offset and time remapping, without walking markers again. */
  const auto first_frame = [&](const int cut) {
    int low = start, high = end + 1;
    while (low < high) {
      const int mid = low + (high - low) / 2;
      if (int(BKE_scene_frame_to_ctime(&scene, mid)) < cut) {
        low = mid + 1;
      }
      else {
        high = mid;
      }
    }
    return low;
  };
  const int from = first_frame(current->frame);
  const int to = next ? first_frame(next->frame) - 1 : end;
  const int font = BLF_default();
  const std::string range = fmt::format("  [{} – {}]", from, to);
  const size_t original = text.size();
  text += range;
  if (BLF_width(font, text.c_str(), text.size()) > width) {
    text.resize(original);
    return;
  }
  if (!current->name[0]) {
    return;
  }
  const size_t prefix = text.size();
  text += " ";
  text += current->name;
  if (BLF_width(font, text.c_str(), text.size()) > width) {
    const float available = width - BLF_width(font, "…", sizeof("…") - 1);
    const size_t len = BLF_width_to_strlen(font, text.c_str(), text.size(), available, nullptr);
    if (len > prefix + 1) {
      text.resize(len);
      text += "…";
    }
    else {
      text.resize(prefix);
    }
  }
}

/* Optional feedback while picking. Read the edit cage, never the evaluated mesh, and do
 * not enumerate scene objects or scan the unselected topology on redraw. */
static void draw_axismeld_pick_order(const bContext *C,
                                     const ARegion *region,
                                     const View3D *v3d,
                                     const rcti &rect)
{
  if (G.background || (G.f & G_FLAG_RENDER_VIEWPORT) || G.moving ||
      region != CTX_wm_region(C) || CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH ||
      !ED_view3d_axismeld_maya_panel(C) || ED_view3d_axismeld_controls_hidden(C, v3d, OB_MESH))
  {
    return;
  }
  const Base *base = BKE_view_layer_active_base_get(CTX_data_view_layer(C));
  if (!base || base->object != CTX_data_edit_object(C) || !BASE_VISIBLE(v3d, base) ||
      ED_view3d_axismeld_camera_hidden(C, base->object))
  {
    return;
  }
  Object *ob = base->object;
  const BMEditMesh *em = BKE_editmesh_from_object(ob);
  constexpr int max_labels = 128;
  if (!em || !em->bm || em->bm->pick_order.count > max_labels ||
      !EDBM_pick_order_revision(C, ob))
  {
    return;
  }

  int rank = 0;
  for (BMEditSelection &item : em->bm->selected) {
    rank++;
    float co[3], screen[2];
    BM_editselection_center(&item, co);
    mul_m4_v3(ob->object_to_world().ptr(), co);
    if (!is_finite_v3(co) ||
        ED_view3d_project_float_global(
            region, co, screen, V3D_PROJ_TEST_CLIP_DEFAULT | V3D_PROJ_TEST_CLIP_FAR) !=
            V3D_PROJ_RET_OK)
    {
      continue;
    }
    const float x = screen[0] + 6 * UI_SCALE_FAC;
    const float y = screen[1] + 6 * UI_SCALE_FAC;
    if (x >= rect.xmin && x < rect.xmax && y >= rect.ymin && y < rect.ymax) {
      char label[16];
      const int len = BLI_snprintf(label, sizeof(label), "%d", rank);
      BLF_draw_default(x, y, 0.0f, label, len);
    }
  }
}

static void draw_axismeld_readouts(const bContext *C,
                                   const ARegion *region,
                                   View3D *v3d,
                                   const RegionView3D *rv3d,
                                   const int flags,
                                   const int x,
                                   int y,
                                   const rcti &rect)
{
  const Scene *scene = CTX_data_scene(C);
  const int width = rect.xmax - x - int(4 * U.widget_unit);
  if (width <= 0) {
    return;
  }
  const auto line = [&](const std::string &text) {
    y -= VIEW3D_OVERLAY_LINEHEIGHT;
    if (y < rect.ymin + 2 * U.widget_unit) {
      return;
    }
    const size_t len = BLF_width_to_strlen(
        BLF_default(), text.c_str(), text.size(), float(width), nullptr);
    BLF_draw_default(x, y, 0.0f, text.c_str(), len);
  };
  const RenderData &r = scene->r;
  const double fps = r.frs_sec_base > 0.0f ? r.frs_sec / double(r.frs_sec_base) : 0.0;
  if (flags & HUD_PLAYBACK) {
    const bool preview = r.flag & SCER_PRV_RANGE;
    const int start = preview ? r.psfra : r.sfra;
    const int end = preview ? r.pefra : r.efra;
    std::string text = fmt::format("{} {} – {}  {:.5g} fps", IFACE_("Playback Range"), start, end, fps);
    if (region->alignment != RGN_ALIGN_QSPLIT && rv3d->persp == RV3D_CAMOB && v3d->scenelock &&
        scene->camera && scene->camera->type == OB_CAMERA && scene->camera == v3d->camera &&
        ED_view3d_axismeld_maya_panel(C))
    {
      axismeld_append_camera_cut(*scene, start, end, width, text);
    }
    line(text);
  }
  if (flags & HUD_LENS) {
    float lens = rv3d->persp == RV3D_PERSP ? v3d->lens : 0.0f;
    const char *projection = rv3d->persp == RV3D_ORTHO ? IFACE_("Orthographic") : "—";
    if (rv3d->persp == RV3D_CAMOB && v3d->camera && v3d->camera->type == OB_CAMERA) {
      const Camera *camera = DEG_get_evaluated(CTX_data_depsgraph_pointer(C),
                                               id_cast<Camera *>(v3d->camera->data));
      if (camera) {
        if (camera->type == CAM_PERSP) {
          lens = camera->lens;
        }
        else if (camera->type == CAM_ORTHO) {
          projection = IFACE_("Orthographic");
        }
      }
    }
    line(lens > 0.0f ? fmt::format("{} {:.2f} mm", IFACE_("Focal Length"), lens) :
                       fmt::format("{} {}", IFACE_("Focal Length"), projection));
  }
  if ((flags & HUD_TIMECODE) && fps > 0.0) {
    char timecode[64];
    BLI_timecode_string_from_time(
        timecode, sizeof(timecode), 0, float(FRA2TIME(r.cfra)), fps, USER_TIMECODE_SMPTE_FULL);
    line(fmt::format("{} {}", IFACE_("Scene Timecode"), timecode));
  }
  if (flags & (HUD_SELECTION | HUD_SYMMETRY)) {
    const Object *active = CTX_data_active_object(C);
    if (flags & HUD_SELECTION) {
      const ToolSettings *tools = scene->toolsettings;
      const bool edit = active && (active->mode & OB_MODE_EDIT);
      const bool supported = edit || !active || active->mode == OB_MODE_OBJECT;
      const bool enabled = edit ? (tools->proportional_edit & PROP_EDIT_USE) != 0 :
                                  tools->proportional_objects != 0;
      const std::string value = !supported ? "—" :
                                enabled ? fmt::format("{} {:.4g}", IFACE_("Radius"), tools->proportional_size) :
                                          IFACE_("Off");
      line(fmt::format("{} {}", IFACE_("Proportional Editing"), value));
    }
    if (flags & HUD_SYMMETRY) {
      std::string axes;
      const uint8_t world_axis = v3d->runtime.axismeld_world_mirror_axis();
      if (world_axis && active && active->type == OB_MESH && (active->mode & OB_MODE_EDIT) &&
          CTX_wm_window(C) && screen_maya_layout(CTX_wm_window(C)))
      {
        axes = fmt::format("{} {} · {}", IFACE_("World"), "XYZ"[world_axis - 1], IFACE_("Transform"));
      }
      else if (active && active->type == OB_MESH) {
        const Mesh *mesh = id_cast<const Mesh *>(active->data);
        if (mesh->symmetry & ME_SYMMETRY_X) {
          axes += "X";
        }
        if (mesh->symmetry & ME_SYMMETRY_Y) {
          axes += "Y";
        }
        if (mesh->symmetry & ME_SYMMETRY_Z) {
          axes += "Z";
        }
        if (axes.empty()) {
          axes = IFACE_("Off");
        }
      }
      line(fmt::format("{} {}", IFACE_("Symmetry"), axes.empty() ? "—" : axes));
    }
  }
  if (flags & HUD_RENDERER) {
    const char *name = "Workbench";
    if (ELEM(v3d->shading.type, OB_MATERIAL, OB_RENDER)) {
      const RenderEngineType *engine = ED_view3d_engine_type(scene, v3d->shading.type);
      name = engine ? engine->name : "—";
    }
    line(fmt::format("{} {}", IFACE_("Viewport Renderer"), name));
  }
  if ((flags & HUD_MATERIAL_LOADING) && ELEM(v3d->shading.type, OB_MATERIAL, OB_RENDER)) {
    DRWViewportMaterialStats stats;
    if (DRW_viewport_material_stats(stats)) {
      std::string text = fmt::format("{} {}", IFACE_("Texture Requests"), stats.texture_requests);
      /* The engine info above already shows non-zero compilations, or optimization
       * progress when there are no compilations left. Only complete that readout. */
      if (!stats.shader_compiles) {
        text += fmt::format("  {} 0", IFACE_("Pending Compiles"));
      }
      if (stats.shader_compiles || !stats.shader_optimizations) {
        text += fmt::format("  {} {}", IFACE_("Pending Optimizations"), stats.shader_optimizations);
      }
      line(text);
    }
  }
  if (flags & HUD_PARTICLE_COUNT) {
    Object *active = CTX_data_active_object(C);
    ParticleSystem *current = psys_get_current(active);
    const ParticleSystem *system = current ?
                                       psys_eval_get(CTX_data_depsgraph_pointer(C), active, current) :
                                       nullptr;
    if (system) {
      /* These are allocated counts, not a scan for live or visible particles. */
      line(fmt::format("{} {}   {} {}",
                       IFACE_("Parent Particles"),
                       system->totpart,
                       IFACE_("Child Particles"),
                       system->totchild));
    }
    else {
      line(fmt::format("{} —", IFACE_("Particle Count")));
    }
  }
#ifdef _WIN32
  if (flags & HUD_CAPS_LOCK) {
    /* Read only the toggle bit, on the existing viewport redraw path. */
    const bool enabled = (::GetKeyState(VK_CAPITAL) & 1) != 0;
    line(fmt::format("{} {}", IFACE_("Caps Lock"), enabled ? IFACE_("On") : IFACE_("Off")));
  }
#endif
  if (flags & HUD_CURRENT_ASSET) {
    /* Match selection.assets: an asset on a material, collection or object data is distinct. */
    const Object *active = CTX_data_active_object(C);
    const char *name = active && active->id.asset_data ? active->id.name + 2 : "—";
    line(fmt::format("{} {}", IFACE_("Object Asset"), name));
    if (const char *label = ED_view3d_axismeld_current_asset_label(C)) {
      line(fmt::format("{} {}", IFACE_("Current Collection Asset"), label));
    }
  }
  if (flags & HUD_IN_VIEW_MESSAGES) {
    if (const char *tip = ED_axismeld_hud_tip(v3d, CTX_wm_window(C), CTX_wm_reports(C))) {
      const std::string text(tip);
      if (BLF_width(BLF_default(), text.c_str(), text.size()) <= float(width)) {
        line(text);
      }
    }
  }
  if ((flags & HUD_CACHE) && y - VIEW3D_OVERLAY_LINEHEIGHT >= rect.ymin + 2 * U.widget_unit) {
    line(axismeld_point_cache_label(C, *CTX_data_scene(C)));
  }
  if ((flags & HUD_ARMATURE_DETAILS) &&
      y - VIEW3D_OVERLAY_LINEHEIGHT >= rect.ymin + 2 * U.widget_unit)
  {
    const Object *active = CTX_data_active_object(C);
    if (active && active->type == OB_ARMATURE && active->data) {
      const bArmature *arm = id_cast<const bArmature *>(active->data);
      const int total = arm->edbo ? arm->edbo->count() :
                                    BKE_armature_bonelist_count(&arm->bonebase);
      std::string text = fmt::format("{} {}", IFACE_("Bones"), total);
      if (!arm->edbo && (active->mode & OB_MODE_POSE) && active->pose &&
          !(active->pose->flag & POSE_RECALC))
      {
        int visible = 0, selected = 0;
        BKE_pose_ensure_bone_indices(*active);
        for (const bPoseChannel &pchan : active->pose->chanbase) {
          const Bone *bone = pchan.bone_get(*arm);
          if (bone && animrig::bone_is_visible(arm, {&pchan, bone})) {
            visible++;
            selected += (pchan.flag & POSE_SELECTED) != 0;
          }
        }
        text += fmt::format("   {} {}/{}", IFACE_("Selected / Visible"), selected, visible);
      }
      line(text);
    }
    else {
      line(fmt::format("{} —", IFACE_("Bones")));
    }
  }
  if ((flags & HUD_HAIR_CURVES) && y - VIEW3D_OVERLAY_LINEHEIGHT >= rect.ymin + 2 * U.widget_unit) {
    const Object *active = CTX_data_active_object(C);
    if (active && active->type == OB_CURVES && active->data) {
      const Curves *curves = id_cast<const Curves *>(active->data);
      line(fmt::format("{} {}   {} {}",
                       IFACE_("Source Curves"),
                       curves->geometry.curve_num,
                       IFACE_("Control Points"),
                       curves->geometry.point_num));
    }
    else {
      line(fmt::format("{} —", IFACE_("Source Curves")));
    }
  }
}

static bool axismeld_transform_gizmo_visible(const ScrArea &area, const View3D &view)
{
  if (view.gizmo_flag & V3D_GIZMO_HIDE) {
    return false;
  }
  const bToolRef *tool = area.runtime.tool;
  if (tool && tool->runtime && tool->runtime->gizmo_group[0]) {
    return !(view.gizmo_flag & V3D_GIZMO_HIDE_TOOL) &&
           STRPREFIX(tool->runtime->gizmo_group, "VIEW3D_GGT_xform");
  }
  return !(view.gizmo_flag & V3D_GIZMO_HIDE_CONTEXT) &&
         (view.gizmo_show_object & (V3D_GIZMO_SHOW_OBJECT_TRANSLATE |
                                    V3D_GIZMO_SHOW_OBJECT_ROTATE | V3D_GIZMO_SHOW_OBJECT_SCALE));
}

bool ED_view3d_axismeld_maya_panel(const bContext *C)
{
  const WorkSpace *workspace = CTX_wm_workspace(C);
  const bScreen *screen = CTX_wm_screen(C);
  const wmWindow *window = CTX_wm_window(C);
  if (!window || !workspace || !screen || screen->temp ||
      (window->parent && WM_window_get_active_workspace(window->parent) != workspace) ||
      (G.factory_startup ? !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") :
                           (U.flag & USER_AXISMELD_BLENDER_UI)))
  {
    return false;
  }
  const IDProperty *tag = IDP_GetPropertyFromGroup_null(workspace->id.properties,
                                                       "axismeld_maya_layout");
  return tag && tag->type == IDP_INT && IDP_int_get(tag) == 1;
}

static void draw_axismeld_transform_center(const bContext *C,
                                           const View3D &view,
                                           const ARegion *region,
                                           const rcti &visible)
{
  /* Object mode only: the native edit/pose gizmo paths may update edit caches or scan vertices. */
  const ScrArea *area = CTX_wm_area(C);
  if (!area || region != CTX_wm_region(C) || CTX_data_mode_enum(C) != CTX_MODE_OBJECT ||
      G.moving || !ED_view3d_axismeld_maya_panel(C) ||
      axismeld_transform_gizmo_visible(*area, view))
  {
    return;
  }
  const short pivot = CTX_data_scene(C)->toolsettings->transform_pivot_point;
  const Base *active = BKE_view_layer_active_base_get(CTX_data_view_layer(C));
  if (pivot == V3D_AROUND_LOCAL_ORIGINS || !active || !BASE_SELECTED_EDITABLE(&view, active)) {
    return;
  }

  float co[3], xy[2];
  if (!ed::transform::calc_pivot_pos(C, pivot, co) || !is_finite_v3(co) ||
      ED_view3d_project_float_global(
          region, co, xy, V3D_PROJ_TEST_CLIP_DEFAULT | V3D_PROJ_TEST_CLIP_FAR) != V3D_PROJ_RET_OK)
  {
    return;
  }
  const float radius = 10.0f * UI_SCALE_FAC;
  if (!(xy[0] - radius >= visible.xmin && xy[0] + radius <= visible.xmax &&
        xy[1] - radius >= visible.ymin && xy[1] + radius <= visible.ymax))
  {
    return;
  }
  /* Hollow center leaves the native origin dot clear. Filled strips avoid changing line state. */
  const uint pos = GPU_vertformat_attr_add(
      immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  auto diamond = [&](float outer, float inner) {
    constexpr float corners[5][2] = {{0, 1}, {1, 0}, {0, -1}, {-1, 0}, {0, 1}};
    immBegin(GPU_PRIM_TRI_STRIP, 10);
    for (const auto &d : corners) {
      immVertex2f(pos, xy[0] + outer * d[0], xy[1] + outer * d[1]);
      immVertex2f(pos, xy[0] + inner * d[0], xy[1] + inner * d[1]);
    }
    immEnd();
  };
  immUniformColor3f(0.04f, 0.04f, 0.04f);
  diamond(radius, 6.0f * UI_SCALE_FAC);
  immUniformThemeColor(TH_SELECT);
  diamond(9.0f * UI_SCALE_FAC, 7.0f * UI_SCALE_FAC);
  immUnbindProgram();
}

AxisMeldPlayblastHandles ED_view3d_axismeld_playblast_handles(const bContext *C,
                                                             const Set<unsigned int> *excluded)
{
  AxisMeldPlayblastHandles snapshot;
  if (const Set<unsigned int> *handles = axismeld_selection_handles(C)) {
    snapshot.scene_uid = CTX_data_scene(C)->id.session_uid;
    snapshot.layer = reinterpret_cast<uintptr_t>(CTX_data_view_layer(C));
    for (const unsigned int uid : *handles) {
      if (!excluded || !excluded->contains(uid)) {
        snapshot.ids.add(uid);
      }
    }
  }
  return snapshot;
}

static Base *selection_handles_project(const bContext *C,
                                       const int *mouse,
                                       const View3D *view,
                                       ARegion *region,
                                       ViewLayer *layer,
                                       const rcti &rect,
                                       const Set<unsigned int> &handles);

/* Draw and click share the same clipping and overlap rules. Only the cross itself
 * participates in selection, never its leader, the origin or a bounding square. */
static Base *selection_handles_draw_or_pick(const bContext *C, const int *mouse)
{
  const View3D *view = CTX_wm_view3d(C);
  if (!view || (view->runtime.axismeld_view_options & V3D_AXIS_HIDE_HANDLES) ||
      (mouse && (view->runtime.axismeld_view_options & V3D_AXIS_IGNORE_HANDLES)))
  {
    return nullptr;
  }
  const Set<unsigned int> *handles = axismeld_selection_handles(C);
  if (!handles) {
    return nullptr;
  }
  ARegion *region = CTX_wm_region(C);
  const RegionView3D *rv = CTX_wm_region_view3d(C);
  const wmWindow *win = CTX_wm_window(C);
  const bToolRef *tool = WM_toolsystem_ref_from_context(C);
  if (!win || !region || !rv || !tool || !CTX_wm_screen(C) || !screen_maya_layout(win) ||
      !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || CTX_data_mode_enum(C) != CTX_MODE_OBJECT ||
      !STR_ELEM(tool->idname, "builtin.select", "builtin.select_box", "builtin.select_lasso") ||
      (view->flag2 & V3D_HIDE_OVERLAYS) || (rv->rflag & RV3D_NAVIGATING) ||
      rv->smooth_timer || G.moving || CTX_wm_screen(C)->temp)
  {
    return nullptr;
  }

  return selection_handles_project(
      C, mouse, view, region, CTX_data_view_layer(C), *ED_region_visible_rect(region), *handles);
}

static Base *selection_handles_project(const bContext *C,
                                       const int *mouse,
                                       const View3D *view,
                                       ARegion *region,
                                       ViewLayer *layer,
                                       const rcti &rect,
                                       const Set<unsigned int> &handles)
{
  const float unit = UI_SCALE_FAC;
  const float radius = 8.0f * unit;
  const float half_width = 2.5f * unit;
  float occupied[AXISMELD_HANDLE_LIMIT][2];
  int count = 0;
  uint pos = 0;
  if (!mouse) {
    pos = GPU_vertformat_attr_add(immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
    immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  }

  for (Base &base : *BKE_view_layer_object_bases_get(layer)) {
    const Object *source = C ? base.object : DEG_get_original(base.object);
    if (!handles.contains(source->id.session_uid) || base.object->mode != OB_MODE_OBJECT ||
        !BASE_SELECTABLE(view, &base) || (C && ED_view3d_axismeld_camera_hidden(C, base.object)) ||
        (((view->runtime.flag & V3D_RUNTIME_AXIS_IGNORE_IMAGE_EMPTIES) ||
          (view->runtime.axismeld_view_options & V3D_AXIS_HIDE_IMAGE_EMPTIES)) &&
         axismeld_image_empty(*base.object)))
    {
      continue;
    }
    float origin[2];
    if (ED_view3d_project_float_global(region,
                                      base.object->object_to_world().location(),
                                      origin,
                                      V3D_PROJ_TEST_CLIP_DEFAULT | V3D_PROJ_TEST_CLIP_FAR) !=
        V3D_PROJ_RET_OK)
    {
      continue;
    }
    constexpr int directions[4][2] = {{1, 1}, {-1, 1}, {1, -1}, {-1, -1}};
    for (const auto &dir : directions) {
      const float x = origin[0] + 17.0f * unit * dir[0];
      const float y = origin[1] + 17.0f * unit * dir[1];
      if (!(x - radius >= rect.xmin && x + radius <= rect.xmax && y - radius >= rect.ymin &&
            y + radius <= rect.ymax))
      {
        continue;
      }
      bool blocked = false;
      for (int i = 0; i < count; i++) {
        if (std::abs(x - occupied[i][0]) <= 2 * radius &&
            std::abs(y - occupied[i][1]) <= 2 * radius)
        {
          blocked = true;
          break;
        }
      }
      if (blocked) {
        continue;
      }
      occupied[count][0] = x;
      occupied[count][1] = y;
      count++;
      if (mouse) {
        const float dx = std::abs(mouse[0] - x);
        const float dy = std::abs(mouse[1] - y);
        if ((dx <= radius && dy <= half_width) || (dy <= radius && dx <= half_width)) {
          return axismeld_skip_empty(*view, *base.object) ? nullptr : &base;
        }
        break;
      }

      auto cross = [&](const float r, const float w) {
        immRectf(pos, x - r, y - w, x + r, y + w);
        immRectf(pos, x - w, y - r, x + w, y + r);
      };
      immUniformColor3f(0.04f, 0.04f, 0.04f);
      cross(radius, half_width);
      immUniformThemeColor((base.flag & BASE_SELECTED) ? TH_SELECT : TH_TEXT_HI);
      cross(7.0f * unit, 1.5f * unit);
      for (int step = 6; step <= 12; step += 3) {
        const float u = origin[0] + step * unit * dir[0];
        const float v = origin[1] + step * unit * dir[1];
        immRectf(pos, u - unit, v - unit, u + unit, v + unit);
      }
      break;
    }
    if (count == AXISMELD_HANDLE_LIMIT) {
      break;
    }
  }
  if (!mouse) {
    immUnbindProgram();
  }
  return nullptr;
}

Base *axismeld_pick_selection_handle(const bContext *C, const int mval[2])
{
  return selection_handles_draw_or_pick(C, mval);
}

static void draw_camera_selection_note(const int count, const rcti &rect, const int x, int &y)
{
  const int width = rect.xmax - x - int(4 * U.widget_unit);
  if (width <= 0 || y - VIEW3D_OVERLAY_LINEHEIGHT < rect.ymin + 2 * U.widget_unit) {
    return;
  }
  const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
  const int font = BLF_default();
  std::string message = zh ?
                            fmt::format("相机隐藏了 {} 个选中物体，仍可能参与操作", count) :
                            fmt::format("Camera hides {} selected · Operations may still affect them",
                                        count);
  if (BLF_width(font, message.c_str(), message.size()) > float(width)) {
    message = zh ? fmt::format("相机隐藏 · 仍选中 {}", count) :
                   fmt::format("Camera hides {} selected", count);
  }
  if (BLF_width(font, message.c_str(), message.size()) <= float(width)) {
    y -= VIEW3D_OVERLAY_LINEHEIGHT;
    BLF_draw_default(x, y, 0.0f, message.c_str(), message.size());
  }
}

static void draw_axismeld_connect_preview(const bContext *C,
                                          ARegion *region,
                                          View3D *v3d,
                                          RegionView3D *rv3d)
{
  if (G.background || (G.f & G_FLAG_RENDER_VIEWPORT) || G.moving ||
      (v3d->flag2 & V3D_HIDE_OVERLAYS) || (rv3d->rflag & RV3D_NAVIGATING) ||
      (v3d->flag & (V3D_XR_SESSION_SURFACE | V3D_XR_SESSION_MIRROR)) ||
      (v3d->object_type_exclude_viewport & (1 << OB_MESH)) ||
      region != CTX_wm_region(C) || region->regiontype != RGN_TYPE_WINDOW ||
      CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH || !WM_draw_region_get_bound_viewport(region) ||
      !ELEM(CTX_data_scene(C)->toolsettings->selectmode, SCE_SELECT_EDGE, SCE_SELECT_FACE) ||
      !ED_view3d_axismeld_maya_panel(C))
  {
    return;
  }
  bToolRef *tool = WM_toolsystem_ref_from_context(C);
  if (!tool || !STREQ(tool->idname, "builtin.axismeld_connect")) {
    return;
  }
  const Base *base = BKE_view_layer_active_base_get(CTX_data_view_layer(C));
  wmOperatorType *ot = WM_operatortype_find("MESH_OT_axismeld_connect_tool_commit", true);
  if (!ot || !base || base->object != CTX_data_edit_object(C) || !BASE_VISIBLE(v3d, base) ||
      ED_view3d_axismeld_camera_hidden(C, base->object))
  {
    return;
  }

  /* A drawing pass must not create or initialize workspace operator properties. */
  int cuts = 1;
  float slide = 0.5f, pinch = 0.0f;
  PointerRNA props;
  if (WM_toolsystem_ref_properties_get_from_operator(tool, ot, &props)) {
    if (!RNA_boolean_get(&props, "preview")) {
      return;
    }
    cuts = RNA_int_get(&props, "cuts");
    slide = RNA_float_get(&props, "slide");
    pinch = RNA_float_get(&props, "pinch");
  }
  Vector<float3> lines;
  if (!ED_mesh_axismeld_connect_preview(C, cuts, slide, pinch, lines) || lines.is_empty() ||
      lines.size() % 2 != 0)
  {
    return;
  }
  const Object *object = DEG_get_evaluated(CTX_data_depsgraph_pointer(C), base->object);
  if (!object) {
    return;
  }

  /* The dashed shader measures distances in projected pixels. Trim the near plane before
   * projection, and match Overlay's world-space user planes, including quad-view box clip. */
  float planes[7][4];
  planes_from_projmat(rv3d->persmat, nullptr, nullptr, nullptr, nullptr, planes[0], nullptr);
  int count = 1;
  if (RV3D_CLIPPING_ENABLED(v3d, rv3d)) {
    const int user_planes = (RV3D_LOCK_FLAGS(rv3d) & RV3D_BOXCLIP) ? 4 : 6;
    for (int i = 0; i < user_planes; i++) {
      copy_v4_v4(planes[count++], rv3d->clip[i]);
    }
  }
  uint len = 0;
  for (int64_t i = 0; i < lines.size(); i += 2) {
    float3 a, b;
    mul_v3_m4v3(a, object->object_to_world().ptr(), lines[i]);
    mul_v3_m4v3(b, object->object_to_world().ptr(), lines[i + 1]);
    /* clip_segment_v3_plane_n skips parallel planes, even for fully outside segments. */
    bool outside = false;
    for (int j = 0; j < count; j++) {
      if (plane_point_side_v3(planes[j], a) < 0 && plane_point_side_v3(planes[j], b) < 0) {
        outside = true;
        break;
      }
    }
    if (!outside && clip_segment_v3_plane_n(a, b, planes, count, lines[len], lines[len + 1]) &&
        is_finite_v3(lines[len]) && is_finite_v3(lines[len + 1]))
    {
      len += 2;
    }
  }
  if (!len) {
    return;
  }

  const GPUDepthTest depth = GPU_depth_test_get();
  const bool write = GPU_depth_mask_get();
  const float width = GPU_line_width_get();
  const bool through = XRAY_ENABLED(v3d) || (object->dtx & OB_DRAW_IN_FRONT);
  GPU_depth_mask(false);
  GPU_depth_test(through ? GPU_DEPTH_NONE : GPU_DEPTH_LESS_EQUAL);
  GPU_line_width(1.0f);
  GPU_matrix_push();
  GPU_matrix_push_projection();
  GPU_matrix_set(rv3d->viewmat);
  GPU_matrix_projection_set(rv3d->winmat);
  ED_view3d_polygon_offset(rv3d, 1.0f);

  float viewport[4];
  GPU_viewport_size_get_f(viewport);
  const uint pos = GPU_vertformat_attr_add(
      immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_LINE_DASHED_UNIFORM_COLOR);
  immUniform2fv("viewport_size", &viewport[2]);
  immUniform1i("colors_len", 0);
  immUniform1f("dash_width", max_ff(5.0f, 8.0f * UI_SCALE_FAC));
  immUniform1f("udash_factor", 0.62f);
  immUniformColor3f(0.12f, 1.0f, 0.28f);
  immBegin(GPU_PRIM_LINES, len);
  for (uint i = 0; i < len; i++) {
    immVertex3fv(pos, lines[i]);
  }
  immEnd();
  immUnbindProgram();

  ED_view3d_polygon_offset(rv3d, 0.0f);
  GPU_matrix_pop_projection();
  GPU_matrix_pop();
  GPU_line_width(width);
  GPU_depth_test(depth);
  GPU_depth_mask(write);
}

void view3d_draw_region_info(const bContext *C, ARegion *region, const int camera_hidden_selected)
{
  RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);
  View3D *v3d = CTX_wm_view3d(C);
  Scene *scene = CTX_data_scene(C);
  Main *bmain = CTX_data_main(C);
  ViewLayer *view_layer = CTX_data_view_layer(C);
  Depsgraph *depsgraph = CTX_data_depsgraph_pointer(C);

  draw_axismeld_connect_preview(C, region, v3d, rv3d);

#ifdef WITH_INPUT_NDOF
  if (U.ndof_flag & NDOF_SHOW_GUIDE_ORBIT_AXIS) {
    if ((RV3D_LOCK_FLAGS(rv3d) & RV3D_LOCK_ROTATION) == 0) {
      /* It only makes sense to show when orbiting. */
      if (rv3d->ndof_rot_angle != 0.0f) {
        /* TODO: draw something else (but not this) during fly mode. */
        draw_ndof_guide_orbit_axis(rv3d);
      }
    }
  }

  if (U.ndof_flag & NDOF_SHOW_GUIDE_ORBIT_CENTER) {
    /* Draw this only when orbiting and auto orbit-center is enabled */
    if (NDOF_IS_ORBIT_AROUND_CENTER_MODE(&U) && (U.ndof_flag & NDOF_ORBIT_CENTER_AUTO)) {
      if (rv3d->ndof_flag & RV3D_NDOF_OFS_IS_VALID) {
        /* When the center is locked, the auto-center is not used. */
        if (!(v3d->ob_center_cursor || v3d->ob_center)) {
          /* It only makes sense to show when orbiting. */
          if (rv3d->ndof_rot_angle != 0.0f) {
            draw_ndof_guide_orbit_center(rv3d);
          }
        }
      }
    }
  }
#endif

  /* correct projection matrix */
  ED_region_pixelspace(region);

  /* local coordinate visible rect inside region, to accommodate overlapping ui */
  const rcti *rect = ED_region_visible_rect(region);

  view3d_draw_border(C, region);
  view3d_draw_grease_pencil(C);

  if ((v3d->runtime.flag & V3D_RUNTIME_AXIS_TRANSFORM_CENTER) &&
      !(v3d->flag2 & V3D_HIDE_OVERLAYS) && !(rv3d->rflag & RV3D_NAVIGATING))
  {
    draw_axismeld_transform_center(C, *v3d, region, *rect);
  }
  if (v3d->runtime.axismeld_view_cache) {
    selection_handles_draw_or_pick(C, nullptr);
  }

  BLF_batch_draw_begin();

  if (v3d->gizmo_flag & (V3D_GIZMO_HIDE | V3D_GIZMO_HIDE_NAVIGATE)) {
    /* pass */
  }
  else {
    switch (eUserpref_MiniAxisType(U.mini_axis_type)) {
      case USER_MINI_AXIS_TYPE_GIZMO:
        /* The gizmo handles its own drawing. */
        break;
      case USER_MINI_AXIS_TYPE_MINIMAL:
        if (region->alignment != RGN_ALIGN_QSPLIT ||
            region->runtime->quadview_index == bke::ARegionQuadviewIndex::TopRight)
        {
          draw_view_axis(rv3d, rect);
        }
      case USER_MINI_AXIS_TYPE_NONE:
        break;
    }
  }

  if ((v3d->flag2 & V3D_HIDE_OVERLAYS) == 0) {
    int xoffset = rect->xmin + (0.5f * U.widget_unit);
    int yoffset = rect->ymax - (0.1f * U.widget_unit);

    const uiFontStyle *fstyle = UI_FSTYLE_WIDGET;
    ui::fontstyle_set(fstyle);
    BLF_default_size(fstyle->points);
    BLF_set_default();

    const int font_id = BLF_default();
    float text_color[4], shadow_color[4];
    ED_view3d_text_colors_get(scene, v3d, text_color, shadow_color);
    BLF_color4fv(font_id, text_color);
    BLF_enable(font_id, BLF_SHADOW);
    BLF_shadow_offset(font_id, 0, 0);
    BLF_shadow(font_id, FontShadowType::Outline, shadow_color);

    /* If in Quad-view only draw on the top-left region. */
    bool region_ok = (region->alignment != RGN_ALIGN_QSPLIT ||
                      region->runtime->quadview_index == bke::ARegionQuadviewIndex::TopLeft);

    /* Presentation only. Keep the overlay bits, engine messages and other draw handlers intact. */
    const bool show_hud = !(v3d->runtime.axismeld_display_options & V3D_AXIS_HIDE_HUD) ||
                          !ED_view3d_axismeld_maya_panel(C);
    const bool show_text = (v3d->overlay.flag & V3D_OVERLAY_HIDE_TEXT) == 0;
    if (show_hud && show_text) {
      if (ED_axismeld_hud_readouts_get(v3d) & HUD_PICK_ORDER) {
        draw_axismeld_pick_order(C, region, v3d, *rect);
      }
      if (U.uiflag & USER_SHOW_VIEWPORTNAME) {
        draw_viewport_name(C, region, v3d, xoffset, &yoffset);
      }
      /* In quad view this belongs to the actual camera pane, not the shared top-left HUD. */
      if (camera_hidden_selected > 0 && rv3d->persp == RV3D_CAMOB) {
        draw_camera_selection_note(camera_hidden_selected, *rect, xoffset, yoffset);
      }

      if (v3d->gridflag & (V3D_SHOW_FLOOR | V3D_SHOW_X | V3D_SHOW_Y | V3D_SHOW_Z) && region_ok) {
        /* Draw current unit scale below the viewport name. */
        draw_grid_unit_name(scene, region, v3d, xoffset, &yoffset);
      }

      if (U.uiflag & USER_DRAWVIEWINFO && region_ok) {
        BKE_view_layer_synced_ensure(*bmain, scene, view_layer);
        Object *ob = BKE_view_layer_active_object_get(view_layer);
        draw_selected_name(*bmain, v3d, scene, view_layer, ob, xoffset, &yoffset);
        BLF_color4fv(font_id, text_color);

        /* Draw current frame, marker, and active keying set, if any. */
        draw_frame_info(scene, xoffset, &yoffset);
        BLF_color4fv(font_id, text_color);
      }
    }
    if (show_text && region_ok) {
      DRW_draw_region_engine_info(xoffset, &yoffset, VIEW3D_OVERLAY_LINEHEIGHT);
    }

    if (show_hud && (v3d->overlay.flag & V3D_OVERLAY_PERFORMANCE) && region_ok) {
      draw_performance_stats(
          depsgraph, scene, v3d, text_color, xoffset, &yoffset, VIEW3D_OVERLAY_LINEHEIGHT);
    }

    if (show_hud && (v3d->overlay.flag & V3D_OVERLAY_STATS) && region_ok) {
      View3D *v3d_local = v3d->localvd ? v3d : nullptr;
      ED_info_draw_stats(
          bmain, scene, view_layer, v3d_local, xoffset, &yoffset, VIEW3D_OVERLAY_LINEHEIGHT);
    }

    /* Quad view keeps the user projection in the upper right. The upper left
     * is normally orthographic and only needs the shared readouts. */
    const bool quad_user = region->alignment == RGN_ALIGN_QSPLIT &&
                           region->runtime->quadview_index == bke::ARegionQuadviewIndex::TopRight;
    if (show_hud && show_text && (region_ok || quad_user)) {
      int flags = ED_axismeld_hud_readouts_get(v3d) & ~HUD_PICK_ORDER;
      constexpr int maya_only = HUD_IN_VIEW_MESSAGES | HUD_CACHE | HUD_MATERIAL_LOADING |
                                HUD_ARMATURE_DETAILS | HUD_HAIR_CURVES;
      if ((flags & maya_only) && !ED_view3d_axismeld_maya_panel(C)) {
        flags &= ~maya_only;
      }
      if (region->alignment == RGN_ALIGN_QSPLIT) {
        flags = quad_user ? (flags & HUD_LENS) : (flags & ~HUD_LENS);
      }
      if (flags && (G.factory_startup ? STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") :
                                       !(U.flag & USER_AXISMELD_BLENDER_UI)))
      {
        BLF_color4fv(font_id, text_color);
        draw_axismeld_readouts(C, region, v3d, rv3d, flags, xoffset, yoffset, *rect);
      }
    }

    /* Set the size back to the default hard-coded size. Otherwise anyone drawing after this,
     * without setting explicit size, will draw with widget size. That is probably ideal,
     * but size should be set at the calling site not just carried over from here. */
    BLF_default_size(UI_DEFAULT_TEXT_POINTS);
    BLF_disable(font_id, BLF_SHADOW);
  }

  BLF_batch_draw_end();
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Draw Viewport Contents
 * \{ */

static void view3d_draw_view(const bContext *C, ARegion *region)
{
  ED_view3d_draw_setup_view(CTX_wm_manager(C),
                            CTX_wm_window(C),
                            CTX_data_expect_evaluated_depsgraph(C),
                            CTX_data_scene(C),
                            region,
                            CTX_wm_view3d(C),
                            nullptr,
                            nullptr,
                            nullptr);

  /* Only 100% compliant on new spec goes below */
  DRW_draw_view(C);
}

RenderEngineType *ED_view3d_engine_type(const Scene *scene, int drawtype)
{
  /*
   * Temporary viewport draw modes until we have a proper system.
   * all modes are done in the draw manager, except external render
   * engines like Cycles.
   */
  RenderEngineType *type = RE_engines_find(scene->r.engine);
  if (drawtype == OB_MATERIAL && (type->flag & RE_USE_EEVEE_VIEWPORT)) {
    return RE_engines_find(RE_engine_id_BLENDER_EEVEE);
  }
  return type;
}

static void view3d_update_viewer_path(const bContext *C)
{
  View3D *v3d = CTX_wm_view3d(C);
  WorkSpace *workspace = CTX_wm_workspace(C);
  /* Always use viewer path from workspace, pinning is not supported currently. */
  if (!BKE_viewer_path_equal(&v3d->viewer_path, &workspace->viewer_path)) {
    BKE_viewer_path_clear(&v3d->viewer_path);
    BKE_viewer_path_copy(&v3d->viewer_path, &workspace->viewer_path);
  }
}

void view3d_main_region_draw(const bContext *C, ARegion *region)
{
  using namespace blender::draw;
  Main *bmain = CTX_data_main(C);
  View3D *v3d = CTX_wm_view3d(C);

  view3d_update_viewer_path(C);
  view3d_draw_view(C, region);
  axismeld_view_history_draw(C, region);

  DRW_cache_free_old_subdiv();
  DRW_cache_free_old_batches(bmain);
  BKE_image_free_old_buffers(bmain);

  /* No depth test for drawing action zones afterwards. */
  GPU_depth_test(GPU_DEPTH_NONE);

  v3d->runtime.flag &= ~V3D_RUNTIME_DEPTHBUF_OVERRIDDEN;
  /* TODO: Clear cache? */
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Off-screen Drawing
 * \{ */

static void view3d_stereo3d_setup_offscreen(Depsgraph *depsgraph,
                                            const Scene *scene,
                                            View3D *v3d,
                                            ARegion *region,
                                            const float winmat[4][4],
                                            const char *viewname)
{
  /* update the viewport matrices with the new camera */
  if (scene->r.views_format == SCE_VIEWS_FORMAT_STEREO_3D) {
    float viewmat[4][4];
    const bool is_left = STREQ(viewname, STEREO_LEFT_NAME);

    BKE_camera_multiview_view_matrix(&scene->r, v3d->camera, is_left, viewmat);
    view3d_main_region_setup_offscreen(depsgraph, scene, v3d, region, viewmat, winmat);
  }
  else { /* SCE_VIEWS_FORMAT_MULTIVIEW */
    float viewmat[4][4];
    Object *camera = BKE_camera_multiview_render(
        *DEG_get_bmain(depsgraph), scene, v3d->camera, viewname);

    BKE_camera_multiview_view_matrix(&scene->r, camera, false, viewmat);
    view3d_main_region_setup_offscreen(depsgraph, scene, v3d, region, viewmat, winmat);
  }
}

static void playblast_draw_lines(const RegionView3D &rv3d, const AxisMeldPlayblastHandles &handles)
{
  const float width = GPU_line_width_get();
  GPU_line_width(1.0f);
  GPU_matrix_push();
  GPU_matrix_push_projection();
  GPU_matrix_set(rv3d.viewmat);
  GPU_matrix_projection_set(rv3d.winmat);

  GPUVertFormat *format = immVertexFormat();
  const uint pos = GPU_vertformat_attr_add(format, "pos", gpu::VertAttrType::SFLOAT_32_32_32);
  const uint col = GPU_vertformat_attr_add(format, "color", gpu::VertAttrType::SFLOAT_32_32_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_FLAT_COLOR);
  immBegin(GPU_PRIM_LINES, uint(handles.lines.size() * 2));
  for (const AxisMeldPlayblastLine &line : handles.lines) {
    const float rgba[4] = {line.rgb.x, line.rgb.y, line.rgb.z, 1.0f};
    immAttr4fv(col, rgba);
    immVertex3fv(pos, line.start);
    immAttr4fv(col, rgba);
    immVertex3fv(pos, line.end);
  }
  immEnd();
  immUnbindProgram();

  GPU_matrix_pop_projection();
  GPU_matrix_pop();
  GPU_line_width(width);
}

static void playblast_draw_handles(Depsgraph *depsgraph,
                                   const View3D *view,
                                   ARegion *region,
                                   const AxisMeldPlayblastHandles &handles)
{
  const Scene *scene = DEG_get_input_scene(depsgraph);
  if (!scene || handles.scene_uid != scene->id.session_uid ||
      handles.layer != reinterpret_cast<uintptr_t>(DEG_get_input_view_layer(depsgraph)) ||
      (view->flag2 & V3D_HIDE_OVERLAYS) || !ELEM(view->shading.type, OB_SOLID, OB_WIRE))
  {
    return;
  }
  ViewLayer *layer = DEG_get_evaluated_view_layer(depsgraph);
  if (!layer || (handles.ids.is_empty() && handles.lines.is_empty())) {
    return;
  }

  /* The caller owns the matrix stack. The offscreen output has no overlapping UI regions. */
  const rcti rect = {0, region->winx, 0, region->winy};
  const GPUBlend blend = GPU_blend_get();
  const GPUDepthTest depth = GPU_depth_test_get();
  const bool depth_write = GPU_depth_mask_get();
  GPU_depth_test(GPU_DEPTH_NONE);
  GPU_depth_mask(false);
  GPU_blend(GPU_BLEND_NONE);
  if (!handles.lines.is_empty()) {
    playblast_draw_lines(*static_cast<const RegionView3D *>(region->regiondata), handles);
  }
  if (!handles.ids.is_empty()) {
    ED_region_pixelspace(region);
    selection_handles_project(nullptr, nullptr, view, region, layer, rect, handles.ids);
  }
  GPU_blend(blend);
  GPU_depth_mask(depth_write);
  GPU_depth_test(depth);
}

void ED_view3d_draw_offscreen(Depsgraph *depsgraph,
                              const Scene *scene,
                              eDrawType drawtype,
                              View3D *v3d,
                              ARegion *region,
                              bContext *context,
                              int winx,
                              int winy,
                              const float viewmat[4][4],
                              const float winmat[4][4],
                              bool is_image_render,
                              bool draw_background,
                              const char *viewname,
                              const bool do_color_management,
                              const bool restore_rv3d_mats,
                              GPUOffScreen *ofs,
                              GPUViewport *viewport,
                              const AxisMeldPlayblastHandles *handles)
{
  using namespace blender::draw;
  RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);
  RenderEngineType *engine_type = ED_view3d_engine_type(scene, drawtype);

  /* Store `orig` variables. */
  struct {
    ui::theme::bThemeState theme_state;

    /* #View3D */
    eDrawType v3d_shading_type;

    /* #Region */
    int region_winx, region_winy;
    rcti region_winrct;

    /* #RegionView3D */
    /**
     * Needed so the value won't be left overwritten,
     * Without this the #wmPaintCursor can't use the pixel size & view matrices for drawing.
     */
    RV3DMatrixStore *rv3d_mats;
    eRegionView3D_Persp rv3d_persp;
  } orig{};
  orig.v3d_shading_type = eDrawType(v3d->shading.type);
  orig.region_winx = region->winx;
  orig.region_winy = region->winy;
  orig.region_winrct = region->winrct;
  orig.rv3d_persp = rv3d->persp;
  orig.rv3d_mats = ED_view3d_mats_rv3d_backup(static_cast<RegionView3D *>(region->regiondata));

  ui::theme::theme_store(&orig.theme_state);
  ui::theme::theme_set(SPACE_VIEW3D, RGN_TYPE_WINDOW);

  /* Set temporary new size. */
  region->winx = winx;
  region->winy = winy;
  region->winrct.xmin = 0;
  region->winrct.ymin = 0;
  region->winrct.xmax = winx;
  region->winrct.ymax = winy;

  /* There are too many functions inside the draw manager that check the shading type,
   * so use a temporary override instead. */
  v3d->shading.type = drawtype;

  /* Set flags. */
  G.f |= G_FLAG_RENDER_VIEWPORT;

  {
    /* Free images which can have changed on frame-change.
     * WARNING(@ideasman42): can be slow so only free animated images. */
    BKE_image_free_anim_gpu_texture_caches(G.main);
  }

  GPU_matrix_push_projection();
  GPU_matrix_identity_set();
  GPU_matrix_push();
  GPU_matrix_identity_set();

  if ((viewname != nullptr && viewname[0] != '\0') && (viewmat == nullptr) &&
      rv3d->persp == RV3D_CAMOB && v3d->camera)
  {
    view3d_stereo3d_setup_offscreen(depsgraph, scene, v3d, region, winmat, viewname);
  }
  else {
    view3d_main_region_setup_offscreen(depsgraph, scene, v3d, region, viewmat, winmat);
  }

  if (viewport) {
    GPU_viewport_tag_update(viewport);
  }

  /* main drawing call */
  DRW_draw_render_loop_offscreen(depsgraph,
                                 engine_type,
                                 region,
                                 v3d,
                                 context,
                                 is_image_render,
                                 draw_background,
                                 do_color_management,
                                 ofs,
                                 viewport);
  if (handles && is_image_render) {
    playblast_draw_handles(depsgraph, v3d, region, *handles);
  }
  DRW_cache_free_old_subdiv();
  GPU_matrix_pop_projection();
  GPU_matrix_pop();

  /* Restore all `orig` members. */
  region->winx = orig.region_winx;
  region->winy = orig.region_winy;
  region->winrct = orig.region_winrct;

  /* Optionally do _not_ restore rv3d matrices (e.g. they are used/stored in the ImBuff for
   * reprojection, see texture_paint_image_from_view_exec()). */
  if (restore_rv3d_mats) {
    ED_view3d_mats_rv3d_restore(static_cast<RegionView3D *>(region->regiondata), orig.rv3d_mats);
  }
  MEM_delete(orig.rv3d_mats);
  rv3d->persp = orig.rv3d_persp;

  ui::theme::theme_restore(&orig.theme_state);

  v3d->shading.type = orig.v3d_shading_type;

  G.f &= ~G_FLAG_RENDER_VIEWPORT;
}

static void view3d_draw_offscreen_set_overlay_defaults(View3D &v3d)
{
  /* When rendering gpencil objects this opacity is used to mix vertex colors in. */
  v3d.overlay.gpencil_vertex_paint_opacity = 1.0f;
  /* Initialize wire-frame properties to the default so it renders properly. */
  v3d.overlay.wireframe_opacity = 1.0f;
  v3d.overlay.wireframe_threshold = 0.5f;
}

void ED_view3d_draw_offscreen_simple(Depsgraph *depsgraph,
                                     Scene *scene,
                                     View3DShading *shading_override,
                                     bContext *context,
                                     eDrawType drawtype,
                                     int object_type_exclude_viewport_override,
                                     int object_type_exclude_select_override,
                                     int winx,
                                     int winy,
                                     uint draw_flags,
                                     const float viewmat[4][4],
                                     const float winmat[4][4],
                                     float clip_start,
                                     float clip_end,
                                     float xr_vignette_aperture,
                                     bool is_xr_surface,
                                     bool is_image_render,
                                     bool draw_background,
                                     const char *viewname,
                                     const bool do_color_management,
                                     Object *camera_override,
                                     GPUOffScreen *ofs,
                                     GPUViewport *viewport)
{
  View3D v3d = dna::shallow_zero_initialize();
  ARegion region = {nullptr};
  bke::ARegionRuntime region_runtime{};
  region.runtime = &region_runtime;
  RegionView3D rv3d;

  v3d.regionbase.first_ = v3d.regionbase.last_ = &region;
  region.regiondata = &rv3d;
  region.regiontype = RGN_TYPE_WINDOW;

  View3DShading *source_shading_settings = &scene->display.shading;
  if (draw_flags & V3D_OFSDRAW_OVERRIDE_SCENE_SETTINGS && shading_override != nullptr) {
    source_shading_settings = shading_override;
  }
  memcpy(&v3d.shading, source_shading_settings, sizeof(View3DShading));
  view3d_draw_offscreen_set_overlay_defaults(v3d);
  v3d.shading.type = drawtype;

  if (shading_override) {
    /* Pass. */
  }
  else if (drawtype == OB_MATERIAL) {
    v3d.shading.flag = V3D_SHADING_SCENE_WORLD | V3D_SHADING_SCENE_LIGHTS;
  }

  if ((draw_flags & ~V3D_OFSDRAW_OVERRIDE_SCENE_SETTINGS) == V3D_OFSDRAW_NONE) {
    v3d.flag2 = V3D_HIDE_OVERLAYS;
  }
  else {
    if (draw_flags & V3D_OFSDRAW_SHOW_ANNOTATION) {
      v3d.flag2 |= V3D_SHOW_ANNOTATION;
    }
    if (draw_flags & V3D_OFSDRAW_SHOW_GRIDFLOOR) {
      v3d.gridflag |= V3D_SHOW_FLOOR | V3D_SHOW_X | V3D_SHOW_Y;
      v3d.grid = 1.0f;
      v3d.gridlines = 16;
      v3d.gridsubdiv = 10;
    }
    if (draw_flags & V3D_OFSDRAW_SHOW_SELECTION) {
      v3d.flag |= V3D_SELECT_OUTLINE;
    }
    if (draw_flags & V3D_OFSDRAW_XR_SHOW_CONTROLLERS) {
      v3d.flag2 |= V3D_XR_SHOW_CONTROLLERS;
    }
    if (draw_flags & V3D_OFSDRAW_XR_SHOW_CUSTOM_OVERLAYS) {
      v3d.flag2 |= V3D_XR_SHOW_CUSTOM_OVERLAYS;
    }
    if (draw_flags & V3D_OFSDRAW_XR_SHOW_PASSTHROUGH) {
      v3d.flag2 |= V3D_XR_SHOW_PASSTHROUGH;
    }
    /* Disable other overlays (set all available _HIDE_ flags). */
    v3d.overlay.flag |= V3D_OVERLAY_HIDE_CURSOR | V3D_OVERLAY_HIDE_TEXT |
                        V3D_OVERLAY_HIDE_MOTION_PATHS | V3D_OVERLAY_HIDE_OBJECT_ORIGINS;
    if ((draw_flags & V3D_OFSDRAW_SHOW_OBJECT_EXTRAS) == 0) {
      v3d.overlay.flag |= V3D_OVERLAY_HIDE_OBJECT_XTRAS;
    }
    if ((object_type_exclude_viewport_override & (1 << OB_ARMATURE)) != 0) {
      v3d.overlay.flag |= V3D_OVERLAY_HIDE_BONES;
    }
    v3d.flag |= V3D_HIDE_HELPLINES;
  }

  if (is_xr_surface) {
    v3d.flag |= V3D_XR_SESSION_SURFACE;
  }

  v3d.object_type_exclude_viewport = object_type_exclude_viewport_override;
  v3d.object_type_exclude_select = object_type_exclude_select_override;

  if (camera_override != nullptr) {
    /* Override the active View3D camera and force camera perspective. */
    rv3d.persp = RV3D_CAMOB;
    v3d.camera = camera_override;
  }
  else {
    rv3d.persp = RV3D_PERSP;
  }
  v3d.clip_start = clip_start;
  v3d.clip_end = clip_end;
  /* Actually not used since we pass in the projection matrix. */
  v3d.lens = 0;
  v3d.xr_vignette_aperture = xr_vignette_aperture;

  ED_view3d_draw_offscreen(depsgraph,
                           scene,
                           drawtype,
                           &v3d,
                           &region,
                           context,
                           winx,
                           winy,
                           viewmat,
                           winmat,
                           is_image_render,
                           draw_background,
                           viewname,
                           do_color_management,
                           true,
                           ofs,
                           viewport);
}

ImBuf *ED_view3d_draw_offscreen_imbuf(Depsgraph *depsgraph,
                                      Scene *scene,
                                      eDrawType drawtype,
                                      View3D *v3d,
                                      ARegion *region,
                                      int sizex,
                                      int sizey,
                                      ImBufFlags imbuf_flag,
                                      int alpha_mode,
                                      const char *viewname,
                                      const bool restore_rv3d_mats,
                                      GPUOffScreen *ofs,
                                      GPUViewport *viewport,
                                      const bool use_camera_view_bounds,
                                      /* output vars */
                                      char err_out[256],
                                      const AxisMeldPlayblastHandles *handles)
{
  RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);
  const bool draw_sky = (alpha_mode == R_ADDSKY);

  /* view state */
  bool is_ortho = false;
  float winmat[4][4];

  /* Guess format based on output buffer. */
  gpu::TextureFormat desired_format = flag_is_set(imbuf_flag, ImBufFlags::FloatData) ?
                                          gpu::TextureFormat::SFLOAT_16_16_16_16 :
                                          gpu::TextureFormat::UNORM_8_8_8_8;

  if (ofs && ((GPU_offscreen_width(ofs) != sizex) || (GPU_offscreen_height(ofs) != sizey))) {
    /* If offscreen has already been created, recreate with the same format. */
    desired_format = GPU_offscreen_format(ofs);
    /* sizes differ, can't reuse */
    ofs = nullptr;
  }

  gpu::FrameBuffer *old_fb = GPU_framebuffer_active_get();

  if (old_fb) {
    GPU_framebuffer_restore();
  }

  const bool own_ofs = (ofs == nullptr);
  DRW_gpu_context_enable();

  if (own_ofs) {
    /* bind */
    ofs = GPU_offscreen_create(sizex,
                               sizey,
                               true,
                               desired_format,
                               GPU_TEXTURE_USAGE_SHADER_READ | GPU_TEXTURE_USAGE_HOST_READ,
                               false,
                               err_out);
    if (ofs == nullptr) {
      DRW_gpu_context_disable();
      return nullptr;
    }
  }

  GPU_offscreen_bind(ofs, true);

  /* read in pixels & stamp */
  ImBuf *ibuf = IMB_allocImBuf(sizex, sizey, imbuf_flag);

  /* render 3d view */
  if (use_camera_view_bounds && rv3d->persp == RV3D_CAMOB && v3d->camera) {
    CameraParams params;
    Object *camera = BKE_camera_multiview_render(
        *DEG_get_bmain(depsgraph), scene, v3d->camera, viewname);
    const Object *camera_eval = DEG_get_evaluated(depsgraph, camera);

    BKE_camera_params_init(&params);
    /* fallback for non camera objects */
    params.clip_start = v3d->clip_start;
    params.clip_end = v3d->clip_end;
    BKE_camera_params_from_object(&params, camera_eval);
    BKE_camera_multiview_params(&scene->r, &params, camera_eval, viewname);
    BKE_camera_params_compute_viewplane(&params, sizex, sizey, scene->r.xasp, scene->r.yasp);
    BKE_camera_params_compute_matrix(&params);

    is_ortho = params.is_ortho;
    copy_m4_m4(winmat, params.winmat);
  }
  else {
    rctf viewplane;
    float clip_start, clipend;

    is_ortho = ED_view3d_viewplane_get(
        depsgraph, v3d, rv3d, sizex, sizey, &viewplane, &clip_start, &clipend, nullptr);
    if (is_ortho) {
      orthographic_m4(winmat,
                      viewplane.xmin,
                      viewplane.xmax,
                      viewplane.ymin,
                      viewplane.ymax,
                      -clipend,
                      clipend);
    }
    else {
      perspective_m4(winmat,
                     viewplane.xmin,
                     viewplane.xmax,
                     viewplane.ymin,
                     viewplane.ymax,
                     clip_start,
                     clipend);
    }
  }

  /* XXX(jbakker): `do_color_management` should be controlled by the caller. Currently when doing a
   * viewport render animation and saving to an 8bit file format, color management would be applied
   * twice. Once here, and once when saving the saving to disk. In this case the Save As Render
   * option cannot be controlled either. But when doing an off-screen render you want to do the
   * color management here.
   *
   * This option was added here to increase the performance for quick view-port preview renders.
   * When using workbench the color differences haven't been reported as a bug. But users also use
   * the viewport rendering to render Eevee scenes. In the later situation the saved colors are
   * totally wrong. */
  const bool do_color_management = (ibuf->float_data() == nullptr);
  ED_view3d_draw_offscreen(depsgraph,
                           scene,
                           drawtype,
                           v3d,
                           region,
                           nullptr,
                           sizex,
                           sizey,
                           nullptr,
                           winmat,
                           true,
                           draw_sky,
                           viewname,
                           do_color_management,
                           restore_rv3d_mats,
                           ofs,
                           viewport,
                           handles);

  if (ibuf->float_data()) {
    GPU_offscreen_read_color(ofs, GPU_DATA_FLOAT, ibuf->float_data_for_write());
  }
  else if (ibuf->byte_data()) {
    GPU_offscreen_read_color(ofs, GPU_DATA_UBYTE, ibuf->byte_data_for_write());
  }

  /* unbind */
  GPU_offscreen_unbind(ofs, true);

  if (own_ofs) {
    GPU_offscreen_free(ofs);
  }

  DRW_gpu_context_disable();

  if (old_fb) {
    GPU_framebuffer_bind(old_fb);
  }

  if (ibuf->float_data() && ibuf->byte_data()) {
    IMB_byte_from_float(ibuf);
  }

  return ibuf;
}

ImBuf *ED_view3d_draw_offscreen_imbuf_simple(Depsgraph *depsgraph,
                                             Scene *scene,
                                             View3DShading *shading_override,
                                             eDrawType drawtype,
                                             Object *camera,
                                             int width,
                                             int height,
                                             ImBufFlags imbuf_flag,
                                             eV3DOffscreenDrawFlag draw_flags,
                                             int alpha_mode,
                                             const char *viewname,
                                             GPUOffScreen *ofs,
                                             GPUViewport *viewport,
                                             char err_out[256])
{
  View3D v3d = dna::shallow_zero_initialize();
  view3d_draw_offscreen_set_overlay_defaults(v3d);

  ARegion region = {nullptr};
  bke::ARegionRuntime region_runtime{};
  region.runtime = &region_runtime;
  RegionView3D rv3d;

  /* connect data */
  v3d.regionbase.first_ = v3d.regionbase.last_ = &region;
  region.regiondata = &rv3d;
  region.regiontype = RGN_TYPE_WINDOW;

  v3d.camera = camera;
  View3DShading *source_shading_settings = &scene->display.shading;
  if (draw_flags & V3D_OFSDRAW_OVERRIDE_SCENE_SETTINGS && shading_override != nullptr) {
    source_shading_settings = shading_override;
  }
  memcpy(&v3d.shading, source_shading_settings, sizeof(View3DShading));

  if (drawtype == OB_RENDER) {
    /* Don't use external engines for preview. Fall back to solid instead of Eevee as rendering
     * with Eevee is potentially slow due to compiling shaders and loading textures, and the
     * depsgraph may not have been updated to have all the right geometry attributes. */
    if (!(BKE_scene_uses_blender_eevee(scene) || BKE_scene_uses_blender_workbench(scene))) {
      drawtype = OB_SOLID;
    }
  }

  if (drawtype == OB_MATERIAL) {
    v3d.shading.flag = V3D_SHADING_SCENE_WORLD | V3D_SHADING_SCENE_LIGHTS;
    v3d.shading.render_pass = SCE_PASS_COMBINED;
  }
  else if (drawtype == OB_RENDER) {
    v3d.shading.flag = V3D_SHADING_SCENE_WORLD_RENDER | V3D_SHADING_SCENE_LIGHTS_RENDER;
    v3d.shading.render_pass = SCE_PASS_COMBINED;
  }
  else if (drawtype == OB_TEXTURE) {
    drawtype = OB_SOLID;
    v3d.shading.light = V3D_LIGHTING_STUDIO;
    v3d.shading.color_type = V3D_SHADING_TEXTURE_COLOR;
  }
  v3d.shading.type = drawtype;

  v3d.flag2 = V3D_HIDE_OVERLAYS;

  if (draw_flags & V3D_OFSDRAW_SHOW_ANNOTATION) {
    v3d.flag2 |= V3D_SHOW_ANNOTATION;
  }
  if (draw_flags & V3D_OFSDRAW_SHOW_GRIDFLOOR) {
    v3d.gridflag |= V3D_SHOW_FLOOR | V3D_SHOW_X | V3D_SHOW_Y;
  }

  if ((draw_flags & V3D_OFSDRAW_NO_WORLD_BACKGROUND_OVERRIDE) == 0) {
    v3d.shading.background_type = V3D_SHADING_BACKGROUND_WORLD;
  }

  rv3d.persp = RV3D_CAMOB;

  copy_m4_m4(rv3d.viewinv, v3d.camera->object_to_world().ptr());
  normalize_m4(rv3d.viewinv);
  invert_m4_m4(rv3d.viewmat, rv3d.viewinv);

  {
    CameraParams params;
    const Object *view_camera_eval = DEG_get_evaluated(
        depsgraph,
        BKE_camera_multiview_render(*DEG_get_bmain(depsgraph), scene, v3d.camera, viewname));

    BKE_camera_params_init(&params);
    BKE_camera_params_from_object(&params, view_camera_eval);
    BKE_camera_multiview_params(&scene->r, &params, view_camera_eval, viewname);
    BKE_camera_params_compute_viewplane(&params, width, height, scene->r.xasp, scene->r.yasp);
    BKE_camera_params_compute_matrix(&params);

    copy_m4_m4(rv3d.winmat, params.winmat);
    v3d.clip_start = params.clip_start;
    v3d.clip_end = params.clip_end;
    v3d.lens = params.lens;
  }

  mul_m4_m4m4(rv3d.persmat, rv3d.winmat, rv3d.viewmat);
  invert_m4_m4(rv3d.persinv, rv3d.viewinv);

  return ED_view3d_draw_offscreen_imbuf(depsgraph,
                                        scene,
                                        eDrawType(v3d.shading.type),
                                        &v3d,
                                        &region,
                                        width,
                                        height,
                                        imbuf_flag,
                                        alpha_mode,
                                        viewname,
                                        true,
                                        ofs,
                                        viewport,
                                        true,
                                        err_out);
}

bool ED_view3d_draw_offscreen_check_nested()
{
  return DRW_draw_in_progress();
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Viewport Clipping
 * \{ */

static bool view3d_clipping_test(const float co[3], const float clip[6][4])
{
  if (plane_point_side_v3(clip[0], co) > 0.0f && plane_point_side_v3(clip[1], co) > 0.0f &&
      plane_point_side_v3(clip[2], co) > 0.0f && plane_point_side_v3(clip[3], co) > 0.0f)
  {
    return false;
  }
  return true;
}

bool ED_view3d_clipping_test(const RegionView3D *rv3d, const float co[3], const bool is_local)
{
  return view3d_clipping_test(co, is_local ? rv3d->clip_local : rv3d->clip);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Back-Draw for Selection
 * \{ */

/**
 * \note Only use in object mode.
 */
static void validate_object_select_id(const Main &bmain,
                                      Depsgraph *depsgraph,
                                      const Scene *scene,
                                      ViewLayer *view_layer,
                                      ARegion *region,
                                      View3D *v3d,
                                      Object *obact)
{
  /* TODO: Use a flag in the selection engine itself. */
  if (v3d->runtime.flag & V3D_RUNTIME_DEPTHBUF_OVERRIDDEN) {
    return;
  }
  Object *obact_eval = DEG_get_evaluated(depsgraph, obact);

  BLI_assert(region->regiontype == RGN_TYPE_WINDOW);
  UNUSED_VARS_NDEBUG(region);

  if (obact_eval && (obact_eval->mode & (OB_MODE_VERTEX_PAINT | OB_MODE_WEIGHT_PAINT) ||
                     BKE_paint_select_face_test(obact_eval)))
  {
    /* do nothing */
  }
  /* texture paint mode sampling */
  else if (obact_eval && (obact_eval->mode & OB_MODE_TEXTURE_PAINT) &&
           (v3d->shading.type > OB_WIRE))
  {
    /* do nothing */
  }
  else if ((obact_eval && (obact_eval->mode & OB_MODE_PARTICLE_EDIT)) && !XRAY_ENABLED(v3d)) {
    /* do nothing */
  }
  else {
    v3d->runtime.flag |= V3D_RUNTIME_DEPTHBUF_OVERRIDDEN;
    return;
  }

  if (obact_eval && ((obact_eval->base_flag & BASE_ENABLED_AND_MAYBE_VISIBLE_IN_VIEWPORT) != 0)) {
    BKE_view_layer_synced_ensure(bmain, scene, view_layer);
    Base *base = BKE_view_layer_base_find(view_layer, obact);
    DRW_select_buffer_context_create(depsgraph, {base}, -1);
  }

  v3d->runtime.flag |= V3D_RUNTIME_DEPTHBUF_OVERRIDDEN;
}

/* Avoid calling this function multiple times in sequence to prevent frequent CPU-GPU
 * synchronization (which can be very slow). */
static void view3d_gpu_read_Z_pixels(GPUViewport *viewport, rcti *rect, void *data)
{
  gpu::Texture *depth_tx = GPU_viewport_depth_texture(viewport);

  gpu::FrameBuffer *depth_read_fb = nullptr;
  GPU_framebuffer_ensure_config(&depth_read_fb,
                                {
                                    GPU_ATTACHMENT_TEXTURE(depth_tx),
                                    GPU_ATTACHMENT_NONE,
                                });

  GPU_framebuffer_bind(depth_read_fb);
  GPU_framebuffer_read_depth(depth_read_fb,
                             rect->xmin,
                             rect->ymin,
                             BLI_rcti_size_x(rect),
                             BLI_rcti_size_y(rect),
                             GPU_DATA_FLOAT,
                             data);

  GPU_framebuffer_restore();
  GPU_framebuffer_free(depth_read_fb);
}

void ED_view3d_select_id_validate(const ViewContext *vc)
{
  validate_object_select_id(
      *vc->bmain, vc->depsgraph, vc->scene, vc->view_layer, vc->region, vc->v3d, vc->obact);
}

int ED_view3d_backbuf_sample_size_clamp(ARegion *region, const float dist)
{
  return int(min_ff(ceilf(dist), float(max_ii(region->winx, region->winy))));
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Z-Depth Utilities
 * \{ */

void view3d_depths_rect_create(ARegion *region, rcti *rect, ViewDepths *r_d)
{
  /* clamp rect by region */
  rcti r{};
  r.xmin = 0;
  r.xmax = region->winx - 1;
  r.ymin = 0;
  r.ymax = region->winy - 1;

  /* Constrain rect to depth bounds */
  BLI_rcti_isect(&r, rect, rect);

  /* assign values to compare with the ViewDepths */
  int x = rect->xmin;
  int y = rect->ymin;

  int w = BLI_rcti_size_x(rect);
  int h = BLI_rcti_size_y(rect);

  if (w <= 0 || h <= 0) {
    r_d->depths = nullptr;
    return;
  }

  r_d->x = x;
  r_d->y = y;
  r_d->w = w;
  r_d->h = h;

  r_d->depths = MEM_new_array_uninitialized<float>(w * h, "View depths Subset");

  {
    GPUViewport *viewport = WM_draw_region_get_viewport(region);
    view3d_gpu_read_Z_pixels(viewport, rect, r_d->depths);
    /* Range is assumed to be this as they are never changed. */
    r_d->depth_range[0] = 0.0;
    r_d->depth_range[1] = 1.0;
  }
}

/* NOTE: with NOUVEAU drivers the #glReadPixels() is very slow. #24339. */
static ViewDepths *view3d_depths_create(ARegion *region)
{
  ViewDepths *d = MEM_new_zeroed<ViewDepths>("ViewDepths");

  GPUViewport *viewport = WM_draw_region_get_viewport(region);
  gpu::Texture *depth_tx = GPU_viewport_depth_texture(viewport);
  d->w = GPU_texture_width(depth_tx);
  d->h = GPU_texture_height(depth_tx);
  d->depths = static_cast<float *>(GPU_texture_read(depth_tx, GPU_DATA_FLOAT, 0));
  /* Assumed to be this as they are never changed. */
  d->depth_range[0] = 0.0;
  d->depth_range[1] = 1.0;

  return d;
}

float view3d_depth_near_ex(ViewDepths *d, int r_xy[2])
{
  /* Convert to float for comparisons. */
  const float near = float(d->depth_range[0]);
  const float far_real = float(d->depth_range[1]);
  float far = far_real;

  const float *depths = d->depths;
  const int depth_num = int(d->w) * int(d->h); /* Cast to avoid short overflow. */

  /* Far is both the starting 'far' value
   * and the closest value found. */
  if (r_xy != nullptr) {
    int index_found = -1;
    for (int i = 0; i < depth_num; i++) {
      const float depth = *depths++;
      if ((depth < far) && (depth > near)) {
        far = depth;
        index_found = i;
      }
    }
    if (index_found != -1) {
      r_xy[0] = d->x + (index_found % int(d->w));
      r_xy[1] = d->y + (index_found / int(d->w));
    }
  }
  else {
    for (int i = 0; i < depth_num; i++) {
      const float depth = depths[i];
      if ((depth < far) && (depth > near)) {
        far = depth;
      }
    }
  }

  return far == far_real ? FLT_MAX : far;
}

float view3d_depth_near(ViewDepths *d)
{
  return view3d_depth_near_ex(d, nullptr);
}

void ED_view3d_depth_override(Depsgraph *depsgraph,
                              ARegion *region,
                              View3D *v3d,
                              Object * /* obact */,
                              eV3DDepthOverrideMode mode,
                              bool use_overlay,
                              ViewDepths **r_depths)
{
  if (v3d->runtime.flag & V3D_RUNTIME_DEPTHBUF_OVERRIDDEN) {
    /* Force redraw if `r_depths` is required. */
    if (!r_depths || *r_depths != nullptr) {
      return;
    }
  }
  ui::theme::bThemeState theme_state;
  Scene *scene = DEG_get_evaluated_scene(depsgraph);
  RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);

  eView3D_Flag flag = v3d->flag;
  eView3D_Flag2 flag2 = v3d->flag2;
  /* Setting these temporarily is not nice */
  v3d->flag &= ~V3D_SELECT_OUTLINE;

  if (v3d->flag2 & V3D_HIDE_OVERLAYS) {
    use_overlay = false;
  }

  if (!use_overlay) {
    v3d->flag2 |= V3D_HIDE_OVERLAYS;
  }

  /* Tools may request depth outside of regular drawing code. */
  ui::theme::theme_store(&theme_state);
  ui::theme::theme_set(SPACE_VIEW3D, RGN_TYPE_WINDOW);

  ED_view3d_draw_setup_view(
      G_MAIN->wm.first(), nullptr, depsgraph, scene, region, v3d, nullptr, nullptr, nullptr);

  /* get surface depth without bias */
  rv3d->rflag |= RV3D_ZOFFSET_DISABLED;

  /* Needed in cases the 3D Viewport isn't already setup. */
  WM_draw_region_viewport_ensure(scene, region, SPACE_VIEW3D);
  WM_draw_region_viewport_bind(region);

  GPUViewport *viewport = WM_draw_region_get_viewport(region);
  /* When Blender is starting, a click event can trigger a depth test while the viewport is not
   * yet available. */
  if (viewport != nullptr) {
    switch (mode) {
      case V3D_DEPTH_ALL:
        DRW_draw_depth_loop(depsgraph, region, v3d, viewport, true, false, false);
        break;
      case V3D_DEPTH_NO_GPENCIL:
        DRW_draw_depth_loop(depsgraph, region, v3d, viewport, false, false, false);
        break;
      case V3D_DEPTH_GPENCIL_ONLY:
        DRW_draw_depth_loop(depsgraph, region, v3d, viewport, true, false, false);
        break;
      case V3D_DEPTH_OBJECT_ONLY:
        DRW_draw_depth_loop(depsgraph, region, v3d, viewport, false, false, true);
        break;
      case V3D_DEPTH_SELECTED_ONLY:
        DRW_draw_depth_loop(depsgraph, region, v3d, viewport, false, true, false);
        break;
    }

    if (r_depths) {
      if (*r_depths) {
        ED_view3d_depths_free(*r_depths);
      }
      *r_depths = view3d_depths_create(region);
    }
  }

  WM_draw_region_viewport_unbind(region);

  rv3d->rflag &= ~RV3D_ZOFFSET_DISABLED;

  /* Restore. */
  v3d->flag = flag;
  v3d->flag2 = flag2;
  v3d->runtime.flag |= V3D_RUNTIME_DEPTHBUF_OVERRIDDEN;

  ui::theme::theme_restore(&theme_state);
}

void ED_view3d_depths_free(ViewDepths *depths)
{
  if (depths->depths) {
    MEM_delete(depths->depths);
  }
  MEM_delete(depths);
}

bool ED_view3d_has_depth_buffer_updated(const Depsgraph *depsgraph, const View3D *v3d)
{
#ifdef REUSE_DEPTH_BUFFER
  /* Check if the depth buffer was drawn by any engine and thus can be reused.
   *
   * The idea is good, but it is too error prone.
   * Even when updated by an engine, the depth buffer can still be cleared by drawing callbacks and
   * by the GPU_select API used by gizmos.
   * Check #GPU_clear_depth to track when the depth buffer is cleared. */
  const char *engine_name = DEG_get_evaluated_scene(depsgraph)->r.engine;
  RenderEngineType *engine_type = RE_engines_find(engine_name);

  bool is_viewport_wire_no_xray = v3d->shading.type < OB_SOLID && !XRAY_ENABLED(v3d);
  bool is_viewport_preview_solid = v3d->shading.type == OB_SOLID;
  bool is_viewport_preview_material = v3d->shading.type == OB_MATERIAL;
  bool is_viewport_render_eevee = v3d->shading.type == OB_RENDER &&
                                  (STREQ(engine_name, RE_engine_id_BLENDER_EEVEE));
  bool is_viewport_render_workbench = v3d->shading.type == OB_RENDER &&
                                      STREQ(engine_name, RE_engine_id_BLENDER_WORKBENCH);
  bool is_viewport_render_external_with_overlay = v3d->shading.type == OB_RENDER &&
                                                  !(engine_type->flag & RE_INTERNAL) &&
                                                  !(v3d->flag2 & V3D_HIDE_OVERLAYS);

  return is_viewport_preview_solid || is_viewport_preview_material || is_viewport_wire_no_xray ||
         is_viewport_render_eevee || is_viewport_render_workbench ||
         is_viewport_render_external_with_overlay;
#else
  UNUSED_VARS(depsgraph, v3d);
  return false;
#endif
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Custom-data Utilities
 * \{ */

void ED_view3d_datamask(const Main &bmain,
                        const Scene *scene,
                        ViewLayer *view_layer,
                        const View3D *v3d,
                        CustomData_MeshMasks *r_cddata_masks)
{
  /* NOTE(@ideasman42): as this function runs continuously while idle
   * (from #wm_event_do_depsgraph) take care to avoid expensive lookups.
   * While they won't hurt performance noticeably, they will increase CPU usage while idle. */
  if (ELEM(v3d->shading.type, OB_TEXTURE, OB_MATERIAL, OB_RENDER)) {
    r_cddata_masks->lmask |= CD_MASK_PROP_FLOAT2 | CD_MASK_PROP_BYTE_COLOR;
    r_cddata_masks->vmask |= CD_MASK_ORCO | CD_MASK_PROP_COLOR;
  }
  else if (v3d->shading.type == OB_SOLID) {
    if (v3d->shading.color_type == V3D_SHADING_TEXTURE_COLOR) {
      r_cddata_masks->lmask |= CD_MASK_PROP_FLOAT2;
    }
    if (v3d->shading.color_type == V3D_SHADING_VERTEX_COLOR) {
      r_cddata_masks->lmask |= CD_MASK_PROP_BYTE_COLOR;
      r_cddata_masks->vmask |= CD_MASK_ORCO | CD_MASK_PROP_COLOR;
    }
  }

  BKE_view_layer_synced_ensure(bmain, scene, view_layer);
  Object *obact = BKE_view_layer_active_object_get(view_layer);
  if (obact) {
    switch (obact->type) {
      case OB_MESH: {
        switch (obact->mode) {
          case OB_MODE_EDIT: {
            if (v3d->overlay.edit_flag & V3D_OVERLAY_EDIT_WEIGHT) {
              r_cddata_masks->vmask |= CD_MASK_MDEFORMVERT;
            }
            break;
          }
          default:
            break;
        }
        break;
      }
      default:
        break;
    }
  }
}

void ED_view3d_screen_datamask(const Main &bmain,
                               const Scene *scene,
                               ViewLayer *view_layer,
                               const bScreen *screen,
                               CustomData_MeshMasks *r_cddata_masks)
{
  CustomData_MeshMasks_update(r_cddata_masks, &CD_MASK_BAREMESH);

  /* Check if we need UV or color data due to the view mode. */
  for (const ScrArea &area : screen->areabase) {
    if (area.spacetype == SPACE_VIEW3D) {
      ED_view3d_datamask(
          bmain, scene, view_layer, area.spacedata.first_as<View3D>(), r_cddata_masks);
    }
  }
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Region View Matrix Backup/Restore
 * \{ */

/**
 * Store values from #RegionView3D, set when drawing.
 * This is needed when we draw with to a viewport using a different matrix
 * (offscreen drawing for example).
 *
 * Values set by #ED_view3d_update_viewmat should be handled here.
 */
struct RV3DMatrixStore {
  float winmat[4][4];
  float viewmat[4][4];
  float viewinv[4][4];
  float persmat[4][4];
  float persinv[4][4];
  float viewcamtexcofac[4];
  float pixsize;
};

RV3DMatrixStore *ED_view3d_mats_rv3d_backup(RegionView3D *rv3d)
{
  RV3DMatrixStore *rv3dmat = MEM_new_uninitialized<RV3DMatrixStore>(__func__);
  copy_m4_m4(rv3dmat->winmat, rv3d->winmat);
  copy_m4_m4(rv3dmat->viewmat, rv3d->viewmat);
  copy_m4_m4(rv3dmat->persmat, rv3d->persmat);
  copy_m4_m4(rv3dmat->persinv, rv3d->persinv);
  copy_m4_m4(rv3dmat->viewinv, rv3d->viewinv);
  copy_v4_v4(rv3dmat->viewcamtexcofac, rv3d->viewcamtexcofac);
  rv3dmat->pixsize = rv3d->pixsize;
  return rv3dmat;
}

void ED_view3d_mats_rv3d_restore(RegionView3D *rv3d, RV3DMatrixStore *rv3dmat_pt)
{
  RV3DMatrixStore *rv3dmat = rv3dmat_pt;
  copy_m4_m4(rv3d->winmat, rv3dmat->winmat);
  copy_m4_m4(rv3d->viewmat, rv3dmat->viewmat);
  copy_m4_m4(rv3d->persmat, rv3dmat->persmat);
  copy_m4_m4(rv3d->persinv, rv3dmat->persinv);
  copy_m4_m4(rv3d->viewinv, rv3dmat->viewinv);
  copy_v4_v4(rv3d->viewcamtexcofac, rv3dmat->viewcamtexcofac);
  rv3d->pixsize = rv3dmat->pixsize;
}

void ED_view3D_mats_rv3d_free(RV3DMatrixStore *rv3d_mat)
{
  MEM_delete(rv3d_mat);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name FPS Drawing
 * \{ */

void ED_scene_draw_fps(const Scene *scene, int xoffset, int *yoffset)
{
  *yoffset -= VIEW3D_OVERLAY_LINEHEIGHT;

  SceneFPS_State state;
  if (!ED_scene_fps_average_calc(scene, &state)) {
    return;
  }

  /* 8 4-bytes chars (complex writing systems like Devanagari in UTF8 encoding) */
  char printable[32];
  printable[0] = '\0';
  get_fps_string(scene, printable, sizeof(printable));

  BLF_draw_default(xoffset, *yoffset, 0.0f, printable, sizeof(printable));
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Calculate Render Border
 * \{ */

static bool view3d_main_region_do_render_draw(const Scene *scene)
{
  RenderEngineType *type = RE_engines_find(scene->r.engine);
  return (type && type->view_update && type->view_draw);
}

bool ED_view3d_calc_render_border(
    const Scene *scene, Depsgraph *depsgraph, View3D *v3d, ARegion *region, rcti *r_rect)
{
  const RegionView3D *rv3d = static_cast<const RegionView3D *>(region->regiondata);

  /* Test if there is a 3d view rendering. */
  if (v3d->shading.type != OB_RENDER || !view3d_main_region_do_render_draw(scene)) {
    return false;
  }

  rctf border;
  if (!BKE_camera_view_render_border(
          scene, depsgraph, v3d, rv3d, region->winx, region->winy, &border, nullptr))
  {
    return false;
  }

  BLI_rcti_rctf_copy_floor(r_rect, &border);

  BLI_rcti_translate(r_rect, region->winrct.xmin, region->winrct.ymin);
  BLI_rcti_isect(&region->winrct, r_rect, r_rect);

  return true;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Viewport color picker
 * \{ */

bool ViewportColorSampleSession::init(ARegion *region)
{
  GPUViewport *viewport = WM_draw_region_get_viewport(region);
  if (viewport == nullptr) {
    return false;
  }

  gpu::Texture *color_tex = GPU_viewport_color_texture(viewport, 0);
  if (color_tex == nullptr) {
    return false;
  }

  tex_w = GPU_texture_width(color_tex);
  tex_h = GPU_texture_height(color_tex);
  BLI_rcti_init(&valid_rect, 0, min_ii(region->winx, tex_w) - 1, 0, min_ii(region->winy, tex_h));

  /* Copying pixels from textures only works when HOST_READ usage is enabled on them.
   * However, doing so can have performance impact, which we don't want for the viewport.
   * So, instead allocate a separate texture with HOST_READ here, copy to it, and then
   * copy that back to the host.
   * Since color picking is a fairly rare operation, the inefficiency here doesn't really
   * matter, and it means the viewport doesn't need HOST_READ. */
  tex = GPU_texture_create_2d("copy_tex",
                              tex_w,
                              tex_h,
                              1,
                              gpu::TextureFormat::SFLOAT_16_16_16_16,
                              GPU_TEXTURE_USAGE_HOST_READ,
                              nullptr);
  if (tex == nullptr) {
    return false;
  }

  GPU_texture_copy(tex, color_tex);
  GPU_memory_barrier(GPU_BARRIER_TEXTURE_UPDATE);
  data = static_cast<ushort4 *>(GPU_texture_read(tex, GPU_DATA_HALF_FLOAT, 0));

  return true;
}

bool ViewportColorSampleSession::sample(const int mval[2], float r_col[3])
{
  if (tex == nullptr || data == nullptr) {
    return false;
  }

  if (!BLI_rcti_isect_pt_v(&valid_rect, mval)) {
    return false;
  }

  ushort4 pixel = data[mval[1] * tex_w + mval[0]];

  if (math::half_to_float(pixel.w) < 0.5f) {
    /* Background etc. are not rendered to the viewport texture, so fall back to basic color
     * picking for those. */
    return false;
  }

  r_col[0] = math::half_to_float(pixel.x);
  r_col[1] = math::half_to_float(pixel.y);
  r_col[2] = math::half_to_float(pixel.z);

  return true;
}

ViewportColorSampleSession::~ViewportColorSampleSession()
{
  if (data != nullptr) {
    MEM_delete(data);
  }
  if (tex != nullptr) {
    GPU_texture_free(tex);
  }
}

/** \} */

}  // namespace blender
