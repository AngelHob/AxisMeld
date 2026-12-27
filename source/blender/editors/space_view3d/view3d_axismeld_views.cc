/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <algorithm>
#include <array>
#include <charconv>
#include <climits>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <memory>
#include <string>
#include <utility>
#include <vector>

#include "BLF_api.hh"
#include "BLI_string_utf8.hh"
#include "ED_space_api.hh"
#include "UI_interface.hh"
#include "UI_resources.hh"
#include "WM_event_types.hh"
#include "ANIM_keyframing.hh"
#include "BKE_collection.hh"
#include "BKE_geometry_set_instances.hh"
#include "BKE_global.hh"
#include "BKE_image.hh"
#include "BKE_lib_id.hh"
#include "BKE_lib_remap.hh"
#include "DNA_image_types.h"
#include "RE_pipeline.h"
#include "BKE_library.hh"
#include "BKE_main.hh"
#include "BKE_mesh.hh"
#include "BKE_modifier.hh"
#include "BKE_material.hh"
#include "DNA_space_types.h"
#include "RNA_enum_types.hh"
#include "BKE_object.hh"
#include "BKE_scene.hh"
#include "BLT_lang.hh"
#include "BLT_translation.hh"
#include "DEG_depsgraph.hh"
#include "DEG_depsgraph_query.hh"
#include "ED_transform_snap_object_context.hh"
#include "WM_tool_handoff.hh"
#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_layer.hh"
#include "BKE_report.hh"
#include "BKE_screen.hh"
#include "BLI_bounds.hh"
#include "BLI_threads.hh"
#include "DNA_layer_types.h"
#include "BLI_listbase.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_rotation_c.hh"
#include "BLI_math_vector.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_math_vector_types.hh"
#include "BLI_string.hh"
#include "DNA_collection_types.h"
#include "DNA_curve_types.h"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_userdef_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"
#include "DNA_workspace_types.h"
#include "UI_axismeld_dock.hh"
#include "ED_axismeld_isolate.hh"
#include "ED_axismeld_live.hh"
#include "ED_axismeld_snap_keys.hh"
#include "ED_axismeld_view_targets.hh"
#include "ED_screen.hh"
#include "ED_transform.hh"
#include "ED_view3d.hh"
#include "MEM_guardedalloc.h"
#include "RNA_access.hh"
#include "RNA_define.hh"
#include "WM_api.hh"
#include "WM_types.hh"

#include "bmesh.hh"

#include "view3d_axismeld.hh"
#include "view3d_axismeld_soft_profile.hh"
#include "view3d_intern.hh"
#include "view3d_navigate.hh"

namespace blender {

static bool navigation_supported(const View3D &v3d, const RegionView3D &rv);

namespace {
using axismeld::HotboxAction;

/* Numeric clipping state only. RegionView3D owns clipbb; never retain its pointer. */
struct ViewClipping {
  bool enabled = false;
  bool has_bounds = false;
  float planes[6][4] = {};
  float local_planes[6][4] = {};
  float bounds[8][3] = {};

  void capture(const RegionView3D &rv)
  {
    enabled = (rv.rflag & RV3D_CLIPPING) != 0;
    has_bounds = rv.clipbb != nullptr;
    memcpy(planes, rv.clip, sizeof(planes));
    memcpy(local_planes, rv.clip_local, sizeof(local_planes));
    if (has_bounds) {
      memcpy(bounds, rv.clipbb->vec, sizeof(bounds));
    }
  }

  void apply(RegionView3D &rv) const
  {
    if (enabled) {
      rv.rflag |= RV3D_CLIPPING;
    }
    else {
      rv.rflag &= ~RV3D_CLIPPING;
    }
    memcpy(rv.clip, planes, sizeof(planes));
    memcpy(rv.clip_local, local_planes, sizeof(local_planes));
    if (has_bounds) {
      if (!rv.clipbb) {
        rv.clipbb = MEM_new<BoundBox>("AxisMeld view clipping");
      }
      memcpy(rv.clipbb->vec, bounds, sizeof(bounds));
    }
    else {
      MEM_SAFE_DELETE(rv.clipbb);
    }
  }
};

/* Deliberately not RegionView3D: that struct owns render, smooth-view and local-view pointers. */
struct ViewPose {
  ViewClipping clipping;
  float quat[4], ofs[3], dist;
  float last_quat[4], ofs_lock[2];
  eRegionView3D_Persp persp, last_persp;
  eRegionView3D_View view, last_view;
  eRegionView3D_ViewAxisRoll roll, last_roll;
  eRegionView3D_ViewLock lock, runtime_lock;
  eRegionView3D_ViewLockQuad quad_lock;

  void capture(const RegionView3D &rv)
  {
    clipping.capture(rv);
    copy_qt_qt(quat, rv.viewquat);
    copy_v3_v3(ofs, rv.ofs);
    dist = rv.dist;
    copy_qt_qt(last_quat, rv.lviewquat);
    copy_v2_v2(ofs_lock, rv.ofs_lock);
    persp = rv.persp;
    last_persp = rv.lpersp;
    view = rv.view;
    last_view = rv.lview;
    roll = rv.view_axis_roll;
    last_roll = rv.lview_axis_roll;
    lock = rv.viewlock;
    runtime_lock = rv.runtime_viewlock;
    quad_lock = rv.viewlock_quad;
  }
  void apply(RegionView3D &rv) const
  {
    clipping.apply(rv);
    copy_qt_qt(rv.viewquat, quat);
    copy_v3_v3(rv.ofs, ofs);
    rv.dist = dist;
    copy_qt_qt(rv.lviewquat, last_quat);
    copy_v2_v2(rv.ofs_lock, ofs_lock);
    rv.persp = persp;
    rv.lpersp = last_persp;
    rv.view = view;
    rv.lview = last_view;
    rv.view_axis_roll = roll;
    rv.lview_axis_roll = last_roll;
    rv.viewlock = lock;
    rv.runtime_viewlock = runtime_lock;
    rv.viewlock_quad = quad_lock;
    rv.rflag |= RV3D_GPULIGHT_UPDATE;
  }
  void axis(const eRegionView3D_View direction)
  {
    view = direction;
    roll = RV3D_VIEW_AXIS_ROLL_0;
    persp = RV3D_ORTHO;
    lock |= RV3D_LOCK_ROTATION;
    ED_view3d_quat_from_axis_view(view, roll, quat);
  }
};

struct ViewSlot {
  ViewPose pose{};
  ViewPose perspective{};
  /* A quad-derived clip is suspended in single view. User border clipping there is independent. */
  ViewClipping single_clipping;
  bool has_perspective = false;
  void capture(const RegionView3D &rv, const bool preserve_quad_locks)
  {
    const auto lock = pose.lock;
    const auto runtime_lock = pose.runtime_lock;
    const auto quad_lock = pose.quad_lock;
    const bool had_quad_clip = ((lock | runtime_lock) & RV3D_BOXCLIP) != 0;
    const ViewClipping quad_clipping = pose.clipping;
    pose.capture(rv);
    if (preserve_quad_locks && had_quad_clip) {
      single_clipping = pose.clipping;
      pose.clipping = quad_clipping;
    }
    else if ((RV3D_LOCK_FLAGS(&rv) & RV3D_BOXCLIP) == 0) {
      single_clipping = pose.clipping;
    }
    if (preserve_quad_locks) {
      /* Quad linking/clipping is suspended while maximized. Rotation ownership
       * follows the current view: an explicit Perspective switch must stay free
       * when the pane returns to quad view. */
      pose.lock = (lock & ~RV3D_LOCK_ROTATION) | (rv.viewlock & RV3D_LOCK_ROTATION);
      pose.runtime_lock = (runtime_lock & ~RV3D_LOCK_ROTATION) |
                          (rv.runtime_viewlock & RV3D_LOCK_ROTATION);
      pose.quad_lock = quad_lock;
    }
    if (rv.persp == RV3D_PERSP) {
      perspective.capture(rv);
      has_perspective = true;
    }
  }
};

/* History is region-local. Never retain or apply a camera, clipping box, linked-view
 * state, lens shared with other panes, scene data or a pointer into an old layout. */
struct NavigationPose {
  float4 quat;
  float3 ofs;
  float dist;
  eRegionView3D_Persp persp;
  eRegionView3D_View view;
  eRegionView3D_ViewAxisRoll roll;
  bool fixed_axis;

  explicit NavigationPose(const RegionView3D &rv)
      : quat(rv.viewquat),
        ofs(rv.ofs),
        dist(rv.dist),
        persp(rv.persp),
        view(rv.view),
        roll(rv.view_axis_roll),
        fixed_axis((rv.viewlock & RV3D_LOCK_ROTATION) != 0)
  {
  }

  bool operator==(const NavigationPose &) const = default;

  void apply(RegionView3D &rv) const
  {
    copy_qt_qt(rv.lviewquat, rv.viewquat);
    rv.lview = rv.view;
    rv.lpersp = rv.persp;
    rv.lview_axis_roll = rv.view_axis_roll;
    copy_qt_qt(rv.viewquat, quat);
    copy_v3_v3(rv.ofs, ofs);
    rv.dist = dist;
    rv.persp = persp;
    rv.view = view;
    rv.view_axis_roll = roll;
    SET_FLAG_FROM_TEST(rv.viewlock, fixed_axis, RV3D_LOCK_ROTATION);
    rv.rflag |= RV3D_GPULIGHT_UPDATE;
  }
};

struct NavigationHistory {
  static constexpr size_t limit = 64;
  std::vector<NavigationPose> poses;
  size_t cursor = 0;
  uintptr_t region_id = 0;
  uintptr_t data_id = 0;

  bool matches(const ARegion &region) const
  {
    return region_id == uintptr_t(&region) && data_id == uintptr_t(region.regiondata);
  }

  void record(const ARegion &region, const NavigationPose &pose, const bool axis_action)
  {
    /* Only an explicit AxisMeld axis switch can include a rotation-lock transition.
     * Never allow history to undo a user's manual lock or unlock. */
    if (!matches(region) ||
        (!axis_action && !poses.empty() && pose.fixed_axis != poses[cursor].fixed_axis))
    {
      poses.clear();
      cursor = 0;
      region_id = uintptr_t(&region);
      data_id = uintptr_t(region.regiondata);
    }
    if (!poses.empty()) {
      if (poses[cursor] == pose) {
        return;
      }
      poses.erase(poses.begin() + cursor + 1, poses.end());
      if (poses.size() == limit) {
        poses.erase(poses.begin());
      }
    }
    poses.push_back(pose);
    cursor = poses.size() - 1;
  }

  bool can_step(const ARegion &region, const NavigationPose &pose, const bool forward) const
  {
    if (!matches(region) || poses.empty() || pose.fixed_axis != poses[cursor].fixed_axis) {
      return false;
    }
    /* A second event may arrive before redraw. The new pose is a branch, not a redo. */
    if (pose != poses[cursor]) {
      return !forward;
    }
    return forward ? cursor + 1 < poses.size() : cursor > 0;
  }
};

struct PaneArrangement {
  unsigned int workspace, screen;
  int window;
  MayaPaneSplit split;
  uintptr_t original, copy, extra;
  std::vector<uintptr_t> layout;
};

/* Forward history holds numeric views by split role, never a closed area or its runtime. */
struct PanePose {
  ViewPose pose{};
  float lens, clip_start, clip_end;

  void capture(ScrArea *pane)
  {
    const View3D *view = pane->spacedata.first_as<View3D>();
    const ARegion *region = BKE_area_find_region_type(pane, RGN_TYPE_WINDOW);
    pose.capture(*static_cast<const RegionView3D *>(region->regiondata));
    lens = view->lens;
    clip_start = view->clip_start;
    clip_end = view->clip_end;
  }

  void apply(ScrArea *pane) const
  {
    View3D *view = pane->spacedata.first_as<View3D>();
    ARegion *region = BKE_area_find_region_type(pane, RGN_TYPE_WINDOW);
    pose.apply(*static_cast<RegionView3D *>(region->regiondata));
    view->lens = lens;
    view->clip_start = clip_start;
    view->clip_end = clip_end;
  }
};

struct PaneForward {
  unsigned int workspace, screen;
  int window;
  MayaPaneSplit split;
  uintptr_t original;
  std::vector<uintptr_t> layout;
  PanePose copy, extra;
};

struct DetachedPanel {
  int owner, child;
  unsigned int workspace, screen, floating;
  uintptr_t source, target;
};

struct SurfaceCage {
  int window = 0;
  unsigned int screen = 0;
  unsigned int workspace = 0;
  unsigned int object = 0;
  unsigned int data = 0;
  uintptr_t layer = 0;
  uintptr_t area = 0;
  uintptr_t region_view = 0;
  uintptr_t edit = 0;
};

struct ComponentPivot {
  /* Nonzero while pinned, including a temporary gap with no selected elements. */
  uint64_t pinned_scope = 0;
  uint64_t stamp = 0;
  uint64_t quick = 0;
  uintptr_t active = 0;
  struct Center {
    float position[3] = {};
    bool set = false;
  } centers[3];
  float axes[3][3] = {};
  bool oriented = false;
  bool dirty = false;
};

using LiveIdentity = AxisMeldMoveTargets::Identity;
static constexpr int live_history_limit = 8;
static constexpr int quad_reference_limit = 32;

struct LiveReferenceEntry {
  LiveIdentity key;
  int64_t base_index = -1;
};

/* An explicit drawing list is never a candidate for transform or creation snapping. */
struct QuadReferences {
  std::vector<LiveReferenceEntry> entries;
  std::vector<LiveReferenceEntry> recent;
};

struct ViewSlots {
  std::array<ViewSlot, 4> slots;
  int selected = 3;
  bool initialized = false;
};

/* Local View uses a shallow RegionView3D backup. Its clipbb, render and animation
 * pointers are not ours to inspect or copy. Keep only numeric return values. */
struct LocalReturnPose {
  float quat[4], ofs[3], dist, camzoom;
  eRegionView3D_Persp persp;
  eRegionView3D_View view;
  eRegionView3D_ViewAxisRoll roll;
  eRegionView3D_ViewLock lock, runtime_lock;

  void capture(const RegionView3D &saved)
  {
    copy_qt_qt(quat, saved.viewquat);
    copy_v3_v3(ofs, saved.ofs);
    dist = saved.dist;
    camzoom = saved.camzoom;
    persp = saved.persp;
    view = saved.view;
    roll = saved.view_axis_roll;
    lock = saved.viewlock;
    runtime_lock = saved.runtime_viewlock;
  }

  void apply(RegionView3D &saved) const
  {
    copy_qt_qt(saved.viewquat, quat);
    copy_v3_v3(saved.ofs, ofs);
    saved.dist = dist;
    saved.camzoom = camzoom;
    saved.persp = persp;
    saved.view = view;
    saved.view_axis_roll = roll;
    saved.viewlock = lock;
    saved.runtime_viewlock = runtime_lock;
  }
};

struct IsolatedViews {
  ViewSlots views;
  std::array<LocalReturnPose, 4> original{};
  int original_count = 0;
};

struct ViewCache {
  /* A view setting, independent of scene or quad history. */
  bool preserve_uv = false;
  struct EdgeStyle {
    unsigned int scene_uid;
    uintptr_t layer;
    bool all;
    Set<unsigned int> exceptions;
  };
  std::vector<EdgeStyle> edge_styles;
  AxisMeldSelectionDepth selection_depth = AxisMeldSelectionDepth::Through;
  std::shared_ptr<AxisMeldSoftProfile> soft_profile;
  bool global_soft = false;
  unsigned int global_soft_scene = 0;
  bool drag_selection = false;
  float pick_angle = -1.0f;
  std::array<bool, 2> selected_lights{};
  std::array<AxisMeldViewTargetsPtr, 2> targets;
  ComponentPivot pivot;
  SurfaceCage cage;
  struct BoundsOwner {
    int window = 0;
    unsigned int screen = 0;
    unsigned int workspace = 0;
    uintptr_t area = 0;
    uintptr_t layer = 0;
  } bounds;
  std::shared_ptr<const Set<unsigned int>> object_colors;
  uint64_t object_color_generation = 0;
  Set<unsigned int> selection_handles;
  unsigned int asset_uid = 0;
  std::string asset_label;
  unsigned int live_object = 0;
  unsigned int live_mesh = 0;
  bool live_quad_only = false;
  int64_t live_base_index = -1;
  std::array<LiveIdentity, live_history_limit> live_history{};
  std::vector<LiveReferenceEntry> live_move_group;
  QuadReferences quad_references;
  std::shared_ptr<DetachedPanel> detached;
  eV3DShadingColorType last_color = V3D_SHADING_MATERIAL_COLOR;
  eV3DShadingColorType before_single = V3D_SHADING_MATERIAL_COLOR;
  eV3DShadingColorType before_texture = V3D_SHADING_MATERIAL_COLOR;
  std::shared_ptr<PaneArrangement> arrangement;
  std::shared_ptr<PaneForward> forward;
  /* Integer identities are compared only; no cached region or Scene is dereferenced. */
  unsigned int scene_uid = 0;
  std::vector<uintptr_t> topology;
  ViewSlots regular;
  std::unique_ptr<IsolatedViews> isolated;
  std::array<NavigationHistory, 4> history;
};

static std::vector<ARegion *> window_regions(ScrArea *area)
{
  std::vector<ARegion *> regions;
  for (ARegion &region : area->regionbase) {
    if (region.regiontype == RGN_TYPE_WINDOW && region.regiondata) {
      regions.push_back(&region);
    }
  }
  return regions;
}

static std::vector<uintptr_t> topology(const ScrArea *area)
{
  std::vector<uintptr_t> signature;
  for (const ARegion &region : area->regionbase) {
    signature.push_back(uintptr_t(&region));
    signature.push_back(uintptr_t(region.regiondata));
    signature.push_back(uintptr_t(region.alignment));
    signature.push_back(uintptr_t(region.regiontype));
  }
  return signature;
}

static void refresh_quad_clipping(bContext *C, ViewSlots &cache, const bool layout_changed)
{
  ScrArea *area = CTX_wm_area(C);
  const auto regions = window_regions(area);
  if (regions.size() != 4) {
    return;
  }
  if (layout_changed) {
    /* Fresh quad regions need default gizmo/tool handlers before editor keymaps.
     * The resize-only initializer installs editor handlers first, letting ordinary
     * selection/translation swallow axis clicks and drags in the new panes. Full
     * initialization also obtains the rectangles required by clipping below. */
    ED_area_init(C, CTX_wm_window(C), area);
  }
  /* Unlike quadview_update/boxview_sync, this does not overwrite other slots' poses.
   * Native clipping writes only BOXCLIP panes; independent border clipping is left intact. */
  view3d_boxview_clip(area);
  for (int i = 0; i < 4; i++) {
    cache.slots[i].pose.clipping.capture(*static_cast<RegionView3D *>(regions[i]->regiondata));
  }
}

static ViewCache &cache_ensure_for_scene(View3D *v3d, ScrArea *area, const unsigned int scene_uid)
{
  auto *cache = static_cast<ViewCache *>(v3d->runtime.axismeld_view_cache);
  const auto signature = topology(area);
  const bool preserve_uv = cache && cache->preserve_uv;
  const auto depth = cache ? cache->selection_depth : AxisMeldSelectionDepth::Through;
  /* Do not carry cross-mesh edits across a change of scene. */
  const bool global_soft = cache && cache->global_soft && cache->global_soft_scene == scene_uid;
  const bool drag_selection = cache && cache->drag_selection;
  /* A history rebuild must not invalidate the curve editor's RNA pointers. */
  const auto soft_profile = cache ? cache->soft_profile : nullptr;
  const float pick_angle = cache ? cache->pick_angle : -1.0f;
  const auto selected_lights = cache ? cache->selected_lights : std::array<bool, 2>{};
  std::array<AxisMeldViewTargetsPtr, 2> targets;
  const bool same_scene = cache && cache->scene_uid == scene_uid;
  const auto object_colors = same_scene ? cache->object_colors : nullptr;
  const uint64_t color_generation = same_scene ? cache->object_color_generation : 0;
  std::vector<LiveReferenceEntry> live_move_group;
  QuadReferences quad_references;
  if (same_scene && cache->topology != signature) {
    targets = std::move(cache->targets);
    live_move_group = std::move(cache->live_move_group);
    quad_references = std::move(cache->quad_references);
  }
  std::vector<ViewCache::EdgeStyle> edge_styles;
  if (cache && (cache->scene_uid != scene_uid || cache->topology != signature)) {
    /* These settings already carry their scene/layer scope. Keep them across quad transitions. */
    edge_styles = std::move(cache->edge_styles);
    delete cache;
    cache = nullptr;
  }
  if (!cache) {
    cache = new ViewCache();
    cache->preserve_uv = preserve_uv;
    cache->edge_styles = std::move(edge_styles);
    cache->selection_depth = depth;
    cache->global_soft = global_soft;
    cache->global_soft_scene = global_soft ? scene_uid : 0;
    cache->drag_selection = drag_selection;
    cache->soft_profile = soft_profile;
    cache->pick_angle = pick_angle;
    cache->selected_lights = selected_lights;
    cache->object_colors = object_colors;
    cache->object_color_generation = color_generation;
    cache->targets = std::move(targets);
    cache->live_move_group = std::move(live_move_group);
    cache->quad_references = std::move(quad_references);
    cache->scene_uid = scene_uid;
    cache->topology = signature;
    v3d->runtime.axismeld_view_cache = cache;
    v3d->runtime.axismeld_view_cache_free = axismeld_view_cache_free;
  }
  return *cache;
}

static ViewCache &cache_ensure(const bContext *C, View3D *v3d, ScrArea *area)
{
  return cache_ensure_for_scene(v3d, area, CTX_data_scene(C)->id.session_uid);
}

static bool supported(bContext *C, wmOperator *op, const HotboxAction action)
{
  View3D *v3d = CTX_wm_view3d(C);
  RegionView3D *rv = CTX_wm_region_view3d(C);
  /* A confirmed direction leaves a camera in this pane only. Keep layout taps, XR,
   * local view, locks in free views and non-Maya screens on their original path. */
  const bool camera_direction = rv->persp == RV3D_CAMOB && !v3d->localvd && !rv->localvd &&
                                action != HotboxAction::ToggleQuad &&
                                window_regions(CTX_wm_area(C)).size() == 1 &&
                                ED_view3d_axismeld_maya_panel(C);
  if ((!camera_direction && (rv->persp == RV3D_CAMOB || (v3d->flag2 & V3D_LOCK_CAMERA))) ||
      (v3d->flag & (V3D_XR_SESSION_MIRROR | V3D_XR_SESSION_SURFACE)) ||
      (v3d->runtime.flag & V3D_RUNTIME_XR_SESSION_ROOT))
  {
    BKE_report(op->reports, RPT_WARNING, "AxisMeld views do not support cameras, camera locks or XR");
    return false;
  }
  if (v3d->localvd || rv->localvd) {
    if (!v3d->localvd || !v3d->local_view_uid || !rv->localvd) {
      return false;
    }
    for (const ARegion *region : window_regions(CTX_wm_area(C))) {
      const auto &pane = *static_cast<const RegionView3D *>(region->regiondata);
      if (&pane != rv && action != HotboxAction::ToggleQuad) {
        continue;
      }
      if (!pane.localvd || pane.persp == RV3D_CAMOB || pane.localvd->persp == RV3D_CAMOB) {
        BKE_report(op->reports, RPT_WARNING, "Local View requires complete non-camera views");
        return false;
      }
    }
  }
  return true;
}

/* History shares its cache with layout and selection state. Never free the whole cache
 * when the switch changes. A poll must also reject stale entries before the next redraw. */
static void discard_stale_navigation(View3D &view, ViewCache *cache)
{
  if (view.runtime.axismeld_history_stale) {
    if (cache) {
      cache->history = {};
    }
    view.runtime.axismeld_history_stale = false;
  }
}

static bool toggle_quad(bContext *C, ViewCache &shared, ViewSlots &cache)
{
  ScrArea *area = CTX_wm_area(C);
  View3D *v3d = CTX_wm_view3d(C);
  ARegion *source = CTX_wm_region(C);
  auto regions = window_regions(area);
  if (regions.size() != 1 && regions.size() != 4) {
    return false;
  }
  IsolatedViews *local = v3d->localvd ? shared.isolated.get() : nullptr;
  if (local && !local->original_count) {
    local->original_count = int(regions.size());
    for (size_t i = 0; i < regions.size(); i++) {
      const auto &rv = *static_cast<const RegionView3D *>(regions[i]->regiondata);
      local->original[i].capture(*rv.localvd);
    }
  }
  for (ARegion *region : regions) {
    ED_view3d_smooth_view_force_finish(C, v3d, region);
  }
  /* Only a successful AxisMeld quad transition may transfer numeric history. Capture
   * unpainted navigation too, without branching a redo when the pose is unchanged. */
  const bool expanding = regions.size() == 1;
  discard_stale_navigation(*v3d, &shared);
  const bool recording = !v3d->runtime.axismeld_history_disabled;
  auto histories = shared.history;
  bool found_source = false;
  for (size_t i = 0; i < regions.size(); i++) {
    const ARegion &region = *regions[i];
    found_source |= &region == source;
    const auto &rv = *static_cast<const RegionView3D *>(region.regiondata);
    NavigationHistory &history = histories[i];
    if (!recording || !history.matches(region) || rv.sms || rv.smooth_timer ||
        (rv.rflag & RV3D_NAVIGATING) ||
        !navigation_supported(*v3d, rv))
    {
      history = {};
      continue;
    }
    history.record(region, NavigationPose(rv), false);
  }
  if (!found_source) {
    return false;
  }
  if (regions.size() == 4) {
    for (int i = 0; i < 4; i++) {
      cache.slots[i].capture(*static_cast<RegionView3D *>(regions[i]->regiondata), false);
      if (regions[i] == source) {
        cache.selected = i;
      }
    }
    cache.initialized = true;
  }
  else if (cache.initialized) {
    cache.slots[cache.selected].capture(*static_cast<RegionView3D *>(source->regiondata), true);
  }
  else {
    const RegionView3D &rv = *static_cast<RegionView3D *>(source->regiondata);
    /* Native list/rectangle order: bottom-left, top-left, bottom-right, top-right. */
    for (ViewSlot &slot : cache.slots) {
      slot.capture(rv, false);
      slot.pose.runtime_lock = {};
      slot.pose.lock = RV3D_LOCK_ROTATION;
    }
    cache.slots[0].pose.axis(RV3D_VIEW_FRONT);
    cache.slots[1].pose.axis(RV3D_VIEW_TOP);
    cache.slots[2].pose.axis(RV3D_VIEW_RIGHT);
    cache.slots[3].pose.persp = RV3D_PERSP;
    cache.slots[3].pose.view = RV3D_VIEW_USER;
    cache.slots[3].pose.lock = {};
    cache.selected = rv.persp != RV3D_ORTHO                         ? 3 :
                     ELEM(rv.view, RV3D_VIEW_FRONT, RV3D_VIEW_BACK) ? 0 :
                     ELEM(rv.view, RV3D_VIEW_TOP, RV3D_VIEW_BOTTOM) ? 1 :
                     ELEM(rv.view, RV3D_VIEW_LEFT, RV3D_VIEW_RIGHT) ? 2 :
                                                                      3;
    cache.slots[cache.selected].capture(rv, true);
    /* A native or loaded axis view can predate AxisMeld's fixed-view policy.
     * Establish it when entering our first quad, without locking user ortho. */
    if (rv.persp == RV3D_ORTHO && RV3D_VIEW_IS_AXIS(rv.view)) {
      cache.slots[cache.selected].pose.lock |= RV3D_LOCK_ROTATION;
    }
    cache.initialized = true;
  }
  PointerRNA props = WM_operator_properties_create("SCREEN_OT_region_quadview");
  RNA_boolean_set(&props, "preserve_active_view", true);
  const wmOperatorStatus result = WM_operator_name_call(
      C, "SCREEN_OT_region_quadview", wm::OpCallContext::ExecRegionWin, &props, nullptr);
  WM_operator_properties_free(&props);
  if (result != OPERATOR_FINISHED) {
    return false;
  }
  regions = window_regions(area);
  if (local) {
    /* Native expansion changes the first three return orientations. Native collapse
     * frees the other panes. Refill the new backups when back in the original layout. */
    for (size_t i = 0; i < regions.size(); i++) {
      auto &rv = *static_cast<RegionView3D *>(regions[i]->regiondata);
      if (int(regions.size()) == local->original_count) {
        local->original[i].apply(*rv.localvd);
      }
      else if (expanding && i < 3) {
        /* These three native orthographic returns were created from the single view. */
        rv.localvd->viewlock = rv.viewlock;
        rv.localvd->runtime_viewlock = rv.runtime_viewlock;
      }
    }
  }
  if (regions.size() == 1) {
    RegionView3D &rv = *static_cast<RegionView3D *>(regions[0]->regiondata);
    cache.slots[cache.selected].pose.apply(rv);
    cache.slots[cache.selected].single_clipping.apply(rv);
    rv.viewlock &= ~(RV3D_BOXVIEW | RV3D_BOXCLIP);
    rv.runtime_viewlock &= ~(RV3D_BOXVIEW | RV3D_BOXCLIP);
  }
  else if (regions.size() == 4) {
    for (int i = 0; i < 4; i++) {
      cache.slots[i].pose.apply(*static_cast<RegionView3D *>(regions[i]->regiondata));
    }
    shared.topology = topology(area);
    refresh_quad_clipping(C, cache, true);
  }
  shared.topology = topology(area);
  /* Single view always navigates slot zero. On collapse put its previous occupant
   * in the selected slot; expanding reverses this exchange, including slot zero's
   * own undo/redo cursor. Dormant histories do not retain region identities. */
  if (regions.size() == (expanding ? 4 : 1)) {
    if (cache.selected != 0) {
      std::swap(histories[0], histories[cache.selected]);
    }
    for (size_t i = 0; i < histories.size(); i++) {
      NavigationHistory &history = histories[i];
      history.region_id = history.data_id = 0;
      if (i >= regions.size() || history.poses.empty()) {
        continue;
      }
      const ARegion &region = *regions[i];
      const auto &rv = *static_cast<const RegionView3D *>(region.regiondata);
      if (rv.sms || rv.smooth_timer || (rv.rflag & RV3D_NAVIGATING) ||
          !navigation_supported(*v3d, rv) || history.poses[history.cursor] != NavigationPose(rv))
      {
        history = {};
        continue;
      }
      history.region_id = uintptr_t(&region);
      history.data_id = uintptr_t(region.regiondata);
    }
    shared.history = std::move(histories);
  }
  else {
    shared.history = {};
  }
  ED_area_tag_redraw(area);
  return true;
}
}  // namespace

void axismeld_view_cache_free(void *cache)
{
  delete static_cast<ViewCache *>(cache);
}

void axismeld_view_cache_undo(View3D &view, ScrArea &area, const unsigned int scene_uid)
{
  auto *cache = static_cast<ViewCache *>(view.runtime.axismeld_view_cache);
  if (!cache) {
    return;
  }
  /* Keep this view's explicit drawing and Move group identities. Base indices are hints checked
   * against both UIDs on every read. Legacy Live and all other caches expire as before. */
  QuadReferences saved;
  std::vector<LiveReferenceEntry> move_group;
  if (scene_uid != 0 && cache->scene_uid == scene_uid) {
    saved = std::move(cache->quad_references);
    move_group = std::move(cache->live_move_group);
  }
  axismeld_view_cache_free(cache);
  view.runtime.axismeld_view_cache = nullptr;
  if (!saved.entries.empty() || !saved.recent.empty() || !move_group.empty()) {
    auto &restored = cache_ensure_for_scene(&view, &area, scene_uid);
    restored.quad_references = std::move(saved);
    restored.live_move_group = std::move(move_group);
  }
}

void axismeld_view_local_exit(View3D &view, ScrArea &area, const bool restore)
{
  auto *cache = static_cast<ViewCache *>(view.runtime.axismeld_view_cache);
  if (!cache || !cache->isolated) {
    return;
  }
  cache->isolated.reset();
  if (!restore || cache->topology != topology(&area)) {
    return;
  }
  /* Native Local View restores orientation, but not the fixed-axis lock that our
   * view commands set. Do not touch quad linking, clipping or other lock bits. */
  for (ARegion *region : window_regions(&area)) {
    auto &rv = *static_cast<RegionView3D *>(region->regiondata);
    if (const RegionView3D *saved = rv.localvd) {
      rv.viewlock = (rv.viewlock & ~RV3D_LOCK_ROTATION) | (saved->viewlock & RV3D_LOCK_ROTATION);
      rv.runtime_viewlock = (rv.runtime_viewlock & ~RV3D_LOCK_ROTATION) |
                            (saved->runtime_viewlock & RV3D_LOCK_ROTATION);
    }
  }
}

/* ViewCache belongs to the UI thread. Draw tasks retain their own immutable snapshot. */
static uint64_t targets_generation = 1;
static int targets_revision = 0;

void ED_view3d_axismeld_targets_invalidate()
{
  /* Also invalidate inactive spaces whose area listener did not receive the notifier. */
  ++targets_generation;
}

static const AxisMeldViewTargetsPtr *target_slot(const View3D *view, const bool playblast)
{
  if (!view || !BLI_thread_is_main() || !view->runtime.axismeld_view_cache) {
    return nullptr;
  }
  const auto *cache = static_cast<const ViewCache *>(view->runtime.axismeld_view_cache);
  const auto &slot = cache->targets[playblast];
  return slot && slot->generation == targets_generation ? &slot : nullptr;
}

static bool target_matches(const AxisMeldViewTargets &targets,
                           const Scene *scene,
                           const ViewLayer *layer)
{
  return scene && layer && targets.scene_uid == scene->id.session_uid &&
         targets.layer == uintptr_t(layer) && targets.layer_name == layer->name;
}

AxisMeldViewTargetsPtr ED_view3d_axismeld_targets(const View3D *view,
                                                 const Scene *scene,
                                                 const ViewLayer *layer,
                                                 const bool playblast)
{
  const auto *slot = target_slot(view, playblast);
  return slot && target_matches(**slot, scene, layer) ? *slot : nullptr;
}

bool ED_view3d_axismeld_target_hidden(const bContext *C, const Object *object)
{
  const View3D *view = C ? CTX_wm_view3d(C) : nullptr;
  const auto *slot = target_slot(view, false);
  if (!slot || !object || (object->base_flag & (BASE_FROM_SET | BASE_FROM_DUPLI)) ||
      !(*slot)->hidden.contains(DEG_get_original(object)->id.session_uid))
  {
    return false;
  }
  const wmWindow *win = CTX_wm_window(C);
  return win && ELEM(view->shading.type, OB_SOLID, OB_WIRE) &&
         STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") && screen_maya_layout(win) &&
         CTX_data_mode_enum(C) == CTX_MODE_OBJECT &&
         target_matches(**slot, CTX_data_scene(C), CTX_data_view_layer(C));
}

static bool target_ids_read(const char *csv, Set<unsigned int> &ids)
{
  if (!csv) {
    return false;
  }
  const size_t length = std::strlen(csv);
  if (!length) {
    return true;
  }
  if (length > 1048576 || csv[length - 1] == ',') {
    return false;
  }
  const char *end = csv + length;
  while (csv < end) {
    unsigned int id = 0;
    const auto parsed = std::from_chars(csv, end, id);
    if (*csv == '0' || parsed.ec != std::errc{} || (parsed.ptr != end && *parsed.ptr != ',') ||
        !ids.add(id))
    {
      return false;
    }
    csv = parsed.ptr == end ? end : parsed.ptr + 1;
  }
  return true;
}

bool ED_view3d_axismeld_set_targets(bContext *C,
                                    View3D *view,
                                    const int mask,
                                    const char *ik,
                                    const char *bones,
                                    const char *textures,
                                    const bool playblast)
{
  if (!C || !view || !BLI_thread_is_main() || mask < 0 || mask > 7) {
    return false;
  }
  wmWindow *win = CTX_wm_window(C);
  ScrArea *area = CTX_wm_area(C);
  Scene *scene = CTX_data_scene(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  if (!win || !area || !scene || !layer || !CTX_data_main(C) || area->spacetype != SPACE_VIEW3D ||
      area->spacedata.first_as<View3D>() != view || !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") ||
      !screen_maya_layout(win) || WM_window_get_active_scene(win) != scene ||
      WM_window_get_active_view_layer(win) != layer)
  {
    return false;
  }

  const char *groups[] = {ik, bones, textures};
  std::array<Set<unsigned int>, 3> ids;
  for (int i = 0; i < 3; i++) {
    if (!target_ids_read(groups[i], ids[i]) || (!(mask & (1 << i)) && !ids[i].is_empty())) {
      return false;
    }
  }

  if (!mask) {
    if (auto *cache = static_cast<ViewCache *>(view->runtime.axismeld_view_cache)) {
      cache->targets[playblast].reset();
    }
  }
  else {
    auto next = std::make_shared<AxisMeldViewTargets>();
    next->scene_uid = scene->id.session_uid;
    next->layer = uintptr_t(layer);
    next->layer_name = layer->name;
    next->generation = targets_generation;
    next->mask = mask;
    /* Only capture scans the layer. The same object may have more than one role. */
    BKE_view_layer_synced_ensure(*CTX_data_main(C), scene, layer);
    for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
      const Object &ob = *base.object;
      const unsigned int uid = ob.id.session_uid;
      const bool is_ik = ids[0].remove(uid);
      const bool is_bone = ids[1].remove(uid);
      const bool is_texture = ids[2].remove(uid);
      if (!is_ik && !is_bone && !is_texture) {
        continue;
      }
      if (((is_bone || is_texture) && ob.type != OB_EMPTY) ||
          (is_texture && (ob.data || ob.empty_drawtype == OB_EMPTY_IMAGE ||
                          (ob.transflag & OB_DUPLI) || ob.instance_collection)))
      {
        return false;
      }
      next->hidden.add(uid);
    }
    if (!ids[0].is_empty() || !ids[1].is_empty() || !ids[2].is_empty()) {
      return false;
    }
    targets_revision = targets_revision == INT_MAX ? 1 : targets_revision + 1;
    next->revision = targets_revision;
    cache_ensure(C, view, area).targets[playblast] = std::move(next);
  }

  if (!playblast) {
    for (ARegion &region : area->regionbase) {
      if (region.regiontype == RGN_TYPE_WINDOW && region.runtime && region.runtime->gizmo_map) {
        WM_gizmomap_tag_refresh(region.runtime->gizmo_map);
      }
    }
  }
  ED_area_tag_redraw(area);
  return true;
}

bool ED_view3d_axismeld_preserve_uv(const View3D *view)
{
  const auto *cache = static_cast<const ViewCache *>(view->runtime.axismeld_view_cache);
  return cache && cache->preserve_uv;
}

static ViewCache *axismeld_option_cache(View3D *view, const bool create)
{
  auto *cache = static_cast<ViewCache *>(view->runtime.axismeld_view_cache);
  if (!cache && create) {
    /* Scene and topology will be filled in when a scene-specific feature starts. */
    cache = new ViewCache();
    view->runtime.axismeld_view_cache = cache;
    view->runtime.axismeld_view_cache_free = axismeld_view_cache_free;
  }
  return cache;
}

void ED_view3d_axismeld_edge_style_set(View3D *view,
                                       const Scene *scene,
                                       const ViewLayer *layer,
                                       const int *values,
                                       const int count)
{
  const bool enable = scene && layer && values && count > 0 && (values[0] || count > 1);
  ViewCache *cache = axismeld_option_cache(view, enable);
  if (!cache) {
    return;
  }
  auto &styles = cache->edge_styles;
  if (!scene || !layer) {
    styles.clear();
    return;
  }
  const uintptr_t key = reinterpret_cast<uintptr_t>(layer);
  std::erase_if(styles, [&](const ViewCache::EdgeStyle &entry) {
    return entry.scene_uid == scene->id.session_uid && entry.layer == key;
  });
  if (enable) {
    ViewCache::EdgeStyle entry{scene->id.session_uid, key, values[0] != 0, {}};
    for (int i = 1; i < count; i++) {
      entry.exceptions.add(uint(values[i]));
    }
    styles.push_back(std::move(entry));
  }
}

bool ED_view3d_axismeld_edge_style(const View3D *view,
                                   const Depsgraph *graph,
                                   const Object *object)
{
  const auto *cache = static_cast<const ViewCache *>(view->runtime.axismeld_view_cache);
  if (!cache || cache->edge_styles.empty() || !graph) {
    return false;
  }
  const Scene *scene = DEG_get_input_scene(graph);
  const uintptr_t key = reinterpret_cast<uintptr_t>(DEG_get_input_view_layer(graph));
  for (const auto &entry : cache->edge_styles) {
    if (entry.layer == key && scene && entry.scene_uid == scene->id.session_uid) {
      return !object || entry.all != entry.exceptions.contains(DEG_get_original(object)->id.session_uid);
    }
  }
  return false;
}

void ED_view3d_axismeld_preserve_uv_set(View3D *view, const bool enable)
{
  if (ViewCache *cache = axismeld_option_cache(view, enable)) {
    cache->preserve_uv = enable;
  }
}

static bool selected_lights_supported(const View3D *view, const bool rendered)
{
  const int flag = rendered ? V3D_SHADING_SCENE_LIGHTS_RENDER : V3D_SHADING_SCENE_LIGHTS;
  return view && (view->shading.flag & flag) && STREQ(U.keyconfigstr, "AxisMeld_Maya_2026");
}

bool ED_view3d_axismeld_selected_lights(const View3D *view, const bool rendered)
{
  if (!selected_lights_supported(view, rendered)) {
    return false;
  }
  const auto *cache = static_cast<const ViewCache *>(view->runtime.axismeld_view_cache);
  return cache && cache->selected_lights[rendered];
}

void ED_view3d_axismeld_selected_lights_set(View3D *view, const bool rendered, const bool enable)
{
  if (!view || (enable && !selected_lights_supported(view, rendered))) {
    return;
  }
  if (ViewCache *cache = axismeld_option_cache(view, enable)) {
    cache->selected_lights[rendered] = enable;
  }
}

AxisMeldSelectionDepth ED_view3d_axismeld_selection_depth(const View3D *view)
{
  const auto *cache = view ? static_cast<const ViewCache *>(view->runtime.axismeld_view_cache) :
                             nullptr;
  return cache ? cache->selection_depth : AxisMeldSelectionDepth::Through;
}

void ED_view3d_axismeld_selection_depth_set(View3D *view, const AxisMeldSelectionDepth depth)
{
  if (ViewCache *cache = axismeld_option_cache(view, depth != AxisMeldSelectionDepth::Through)) {
    cache->selection_depth = depth;
  }
}

static AxisMeldSoftProfile &ensure_soft_profile(View3D *view)
{
  ViewCache *cache = axismeld_option_cache(view, true);
  if (!cache->soft_profile) {
    cache->soft_profile = std::make_shared<AxisMeldSoftProfile>();
  }
  return *cache->soft_profile;
}

static const AxisMeldSoftProfile *soft_profile_get(const View3D *view)
{
  const auto *cache = view ? static_cast<const ViewCache *>(view->runtime.axismeld_view_cache) :
                             nullptr;
  return cache ? cache->soft_profile.get() : nullptr;
}

CurveMapping *ED_view3d_axismeld_soft_curve(View3D *view)
{
  return ensure_soft_profile(view).curve();
}

ColorBand *ED_view3d_axismeld_soft_ramp(View3D *view)
{
  return ensure_soft_profile(view).ramp();
}

bool ED_view3d_axismeld_soft_profile_enabled(const View3D *view, const bool color)
{
  const auto *profile = soft_profile_get(view);
  return profile && (color ? profile->custom_ramp : profile->custom_curve);
}

void ED_view3d_axismeld_soft_profile_enable(View3D *view, const bool color, const bool enable)
{
  if (enable || soft_profile_get(view)) {
    auto &profile = ensure_soft_profile(view);
    (color ? profile.custom_ramp : profile.custom_curve) = enable;
  }
}

void ED_view3d_axismeld_soft_profile_reset(View3D *view, const bool color)
{
  auto &profile = ensure_soft_profile(view);
  if (color) {
    profile.reset_ramp();
  }
  else {
    profile.reset_curve();
  }
}

float ED_view3d_axismeld_soft_weight(const View3D *view, const float normalized_distance)
{
  const auto *profile = soft_profile_get(view);
  return profile ? profile->weight(normalized_distance) : 0.0f;
}

bool ED_view3d_axismeld_soft_color(const View3D *view, const float weight, float rgba[4])
{
  const auto *profile = soft_profile_get(view);
  if (profile && profile->custom_ramp) {
    profile->color(weight, rgba);
    return true;
  }
  return false;
}

bool ED_view3d_axismeld_global_soft(const View3D *view)
{
  const auto *cache = view ? static_cast<const ViewCache *>(view->runtime.axismeld_view_cache) :
                             nullptr;
  return cache && cache->global_soft;
}

void ED_view3d_axismeld_global_soft_set(View3D *view, const bool enable)
{
  if (ViewCache *cache = axismeld_option_cache(view, enable)) {
    cache->global_soft = enable;
    cache->global_soft_scene = 0;
  }
}

void ED_view3d_axismeld_global_soft_bind(View3D *view, const Scene *scene)
{
  if (ViewCache *cache = axismeld_option_cache(view, false)) {
    cache->global_soft &= bool(scene);
    cache->global_soft_scene = cache->global_soft ? scene->id.session_uid : 0;
  }
}

bool ED_view3d_axismeld_global_soft_active(const View3D *view, const Scene *scene)
{
  const auto *cache = view ? static_cast<const ViewCache *>(view->runtime.axismeld_view_cache) :
                             nullptr;
  return cache && cache->global_soft && scene && cache->global_soft_scene == scene->id.session_uid;
}

bool ED_view3d_axismeld_drag_selection(const View3D *view)
{
  const auto *cache = view ? static_cast<const ViewCache *>(view->runtime.axismeld_view_cache) :
                             nullptr;
  return cache && cache->drag_selection;
}

void ED_view3d_axismeld_drag_selection_set(View3D *view, const bool enable)
{
  if (ViewCache *cache = axismeld_option_cache(view, enable)) {
    cache->drag_selection = enable;
  }
}

float ED_view3d_axismeld_pick_angle(const View3D *view)
{
  const auto *cache = view ? static_cast<const ViewCache *>(view->runtime.axismeld_view_cache) :
                             nullptr;
  return cache ? cache->pick_angle : -1.0f;
}

void ED_view3d_axismeld_pick_angle_set(View3D *view, const float angle)
{
  const bool custom = std::isfinite(angle) && angle >= 0.0f;
  if (ViewCache *cache = axismeld_option_cache(view, custom)) {
    cache->pick_angle = custom ? std::min(angle, float(M_PI)) : -1.0f;
  }
}

bool axismeld_boxview_clip_preserve(const ScrArea *area)
{
  if (!STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || area->spacetype != SPACE_VIEW3D) {
    return false;
  }
  const View3D *v3d = area->spacedata.first_as<View3D>();
  const auto *cache = static_cast<const ViewCache *>(v3d->runtime.axismeld_view_cache);
  if (!cache || cache->topology != topology(area)) {
    return false;
  }
  bool has_xy_bounds = false;
  bool has_z_bounds = false;
  for (const ARegion &region : area->regionbase) {
    if (region.regiontype != RGN_TYPE_WINDOW || !region.regiondata) {
      continue;
    }
    const auto *rv = static_cast<const RegionView3D *>(region.regiondata);
    if (RV3D_LOCK_FLAGS(rv) & RV3D_BOXCLIP) {
      has_xy_bounds |= ELEM(rv->view, RV3D_VIEW_TOP, RV3D_VIEW_BOTTOM);
      has_z_bounds |= ELEM(rv->view, RV3D_VIEW_FRONT, RV3D_VIEW_BACK);
    }
  }
  /* Axis actions may remove a boundary contributor while retaining quad locks.
   * Preserve the region-owned last valid volume, including during native navigation. */
  return !has_xy_bounds || !has_z_bounds;
}

/* Never keep references into a BMesh between events. Coordinates deliberately don't
 * participate: the same selection may have moved before the caller updates its pivot. */
static void component_pivot_mix(uint64_t &hash, const uint64_t value)
{
  hash = (hash ^ value) * 1099511628211ULL;
}

static uint64_t component_pivot_source(const bContext *C,
                                       const View3D *view,
                                       const bool full,
                                       uint64_t &r_quick,
                                       uintptr_t &r_active,
                                       uint64_t *r_scope = nullptr)
{
  const wmWindow *win = CTX_wm_window(C);
  const ScrArea *area = CTX_wm_area(C);
  if (!view || !win || !win->workspace_hook || !area || area->spacetype != SPACE_VIEW3D ||
      area->spacedata.first_as<View3D>() != view || !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") ||
      !screen_maya_layout(win) || !CTX_data_main(C) || !CTX_data_scene(C) ||
      !CTX_data_view_layer(C) || !CTX_wm_workspace(C) || !CTX_wm_screen(C))
  {
    return 0;
  }
  uint64_t hash = 14695981039346656037ULL;
  auto add = [&](const uint64_t value) { component_pivot_mix(hash, value); };
  auto identity = [&](const void *ptr) { add(reinterpret_cast<uintptr_t>(ptr)); };
  add(win->winid);
  add(CTX_wm_workspace(C)->id.session_uid);
  add(CTX_wm_screen(C)->id.session_uid);
  add(CTX_data_scene(C)->id.session_uid);
  identity(CTX_data_view_layer(C));
  identity(area);
  identity(view);
  identity(view->localvd);
  add(view->local_view_uid);
  const int session = ed::mesh::isolate::active_session(view);
  add(session);
  /* A pin belongs to this viewport and scene across selection and mode changes.
   * Only a world-space frame survives, never a reference to a previous element. */
  if (r_scope) {
    *r_scope = hash ? hash : 1;
  }
  const Base *base = CTX_data_active_base(C);
  if (CTX_data_mode_enum(C) == CTX_MODE_OBJECT) {
    if (!base || !BASE_SELECTED(view, base) || base->object->mode != OB_MODE_OBJECT) {
      return 0;
    }
    add(OB_MODE_OBJECT);
    add(base->object->id.session_uid);
    r_active = base->object->id.session_uid;
    r_quick = hash ? hash : 1;
    if (full) {
      for (const Base &item : *BKE_view_layer_object_bases_get(CTX_data_view_layer(C))) {
        if (BASE_SELECTED(view, &item)) {
          add(item.object->id.session_uid);
        }
      }
    }
    return hash ? hash : 1;
  }
  add(OB_MODE_EDIT);
  Object *ob = CTX_data_edit_object(C);
  if (!ob || !base || base->object != ob || ob->type != OB_MESH || !ob->data ||
      ob->mode != OB_MODE_EDIT || !BASE_VISIBLE(view, base))
  {
    return 0;
  }
  const BMesh *bm = BKE_editmesh_bmesh_get(ob);
  if (!bm) {
    return 0;
  }

  add(ob->id.session_uid);
  add(ob->data->session_uid);
  identity(BKE_editmesh_from_object(ob));
  identity(bm);
  add(bm->totvert);
  add(bm->totedge);
  add(bm->totface);
  add(bm->totloop);
  add(bm->selectmode);
  add(bm->totvertsel);
  add(bm->totedgesel);
  add(bm->totfacesel);
  r_quick = hash ? hash : 1;
  r_active = bm->selected.is_empty() ? 0 : reinterpret_cast<uintptr_t>(bm->selected.last()->ele);
  if (!full) {
    return r_quick;
  }

  const Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode(
      *CTX_data_main(C), CTX_data_scene(C), CTX_data_view_layer(C), nullptr);
  if (objects.size() != 1 || objects.first() != ob) {
    return 0;
  }
  const bool selected = (bm->selectmode & SCE_SELECT_VERTEX && bm->totvertsel) ||
                        (bm->selectmode & SCE_SELECT_EDGE && bm->totedgesel) ||
                        (bm->selectmode & SCE_SELECT_FACE && bm->totfacesel);
  if (!selected && (!r_scope || bm->totvertsel || bm->totedgesel || bm->totfacesel)) {
    return 0;
  }
  const auto *mask = session ? ed::mesh::isolate::visible_mask(view, ob, bm) : nullptr;
  if (session && !mask) {
    return 0;
  }
  /* Use iteration order for isolate bits even when element indices are dirty. */
  BMesh *mesh = const_cast<BMesh *>(bm);
  BMIter iter;
  int i, verts = 0, edges = 0, faces = 0;
  BMVert *v;
  BM_ITER_MESH_INDEX (v, &iter, mesh, BM_VERTS_OF_MESH, i) {
    if (BM_elem_flag_test(v, BM_ELEM_SELECT)) {
      if (BM_elem_flag_test(v, BM_ELEM_HIDDEN) || (mask && !mask->verts[i])) {
        return 0;
      }
      identity(v);
      verts++;
    }
  }
  BMEdge *e;
  BM_ITER_MESH_INDEX (e, &iter, mesh, BM_EDGES_OF_MESH, i) {
    if (BM_elem_flag_test(e, BM_ELEM_SELECT)) {
      if (BM_elem_flag_test(e, BM_ELEM_HIDDEN) || (mask && !mask->edges[i])) {
        return 0;
      }
      identity(e);
      identity(e->v1);
      identity(e->v2);
      edges++;
    }
  }
  BMFace *f;
  BM_ITER_MESH_INDEX (f, &iter, mesh, BM_FACES_OF_MESH, i) {
    if (BM_elem_flag_test(f, BM_ELEM_SELECT)) {
      if (BM_elem_flag_test(f, BM_ELEM_HIDDEN) || (mask && !mask->faces[i])) {
        return 0;
      }
      identity(f);
      faces++;
      const BMLoop *first = BM_FACE_FIRST_LOOP(f);
      const BMLoop *loop = first;
      do {
        identity(loop->v);
      } while ((loop = loop->next) != first);
    }
  }
  if (verts != bm->totvertsel || edges != bm->totedgesel || faces != bm->totfacesel) {
    return 0;
  }
  return selected ? (hash ? hash : 1) : 0;
}

static ComponentPivot *component_pivot_cache(View3D *view)
{
  auto *cache = view ? static_cast<ViewCache *>(view->runtime.axismeld_view_cache) : nullptr;
  return cache && (cache->pivot.stamp || cache->pivot.pinned_scope) ? &cache->pivot : nullptr;
}

void ED_view3d_axismeld_component_pivot_invalidate(View3D *view, const bool discard)
{
  if (ComponentPivot *pivot = component_pivot_cache(view)) {
    if (discard && !pivot->pinned_scope) {
      *pivot = {};
    }
    else {
      pivot->dirty = true;
    }
  }
}

uint64_t ED_view3d_axismeld_component_pivot_stamp(const bContext *C)
{
  View3D *view = CTX_wm_view3d(C);
  uint64_t quick = 0;
  uintptr_t active = 0;
  ComponentPivot *pivot = component_pivot_cache(view);
  uint64_t scope = 0;
  const bool pinned = pivot && pivot->pinned_scope;
  const uint64_t stamp = component_pivot_source(
      C, view, true, quick, active, pinned ? &scope : nullptr);
  if (pivot) {
    if (pinned ? pivot->pinned_scope != scope : pivot->stamp != stamp) {
      *pivot = {};
    }
    else {
      pivot->stamp = stamp;
      pivot->quick = quick;
      pivot->dirty = false;
      pivot->active = active;
    }
  }
  return stamp;
}

static ComponentPivot *component_pivot_current(const bContext *C)
{
  View3D *view = CTX_wm_view3d(C);
  ComponentPivot *pivot = component_pivot_cache(view);
  if (!pivot) {
    return nullptr;
  }
  uint64_t quick = 0;
  uintptr_t active = 0;
  if (!component_pivot_source(C, view, false, quick, active) ||
      (!pivot->pinned_scope && quick != pivot->quick))
  {
    if (pivot->pinned_scope) {
      ED_view3d_axismeld_component_pivot_stamp(C);
      return component_pivot_cache(view);
    }
    *pivot = {};
    return nullptr;
  }
  if (pivot->dirty || pivot->quick != quick || pivot->active != active) {
    ED_view3d_axismeld_component_pivot_stamp(C);
    return component_pivot_cache(view);
  }
  return pivot;
}

bool ED_view3d_axismeld_component_pivot_split(const bContext *C)
{
  const ComponentPivot *pivot = component_pivot_current(C);
  return pivot && pivot->stamp && (pivot->centers[1].set || pivot->centers[2].set);
}

bool ED_view3d_axismeld_component_pivot_get(const bContext *C,
                                           float r_position[3],
                                           const AxisMeldPivotTarget target)
{
  const ComponentPivot *pivot = component_pivot_current(C);
  if (!pivot || !pivot->stamp) {
    return false;
  }
  if (target == AxisMeldPivotTarget::Any && !r_position) {
    return true;
  }
  const int index = target == AxisMeldPivotTarget::Any ? 0 : int(target);
  const auto &center = pivot->centers[index].set ? pivot->centers[index] : pivot->centers[0];
  if (!center.set) {
    return false;
  }
  if (r_position) {
    copy_v3_v3(r_position, center.position);
  }
  return true;
}

bool ED_view3d_axismeld_component_pivot_axes_get(const bContext *C, float r_axes[3][3])
{
  if (!ED_view3d_axismeld_component_pivot_get(C, nullptr)) {
    return false;
  }
  const ComponentPivot *pivot = component_pivot_cache(CTX_wm_view3d(C));
  if (!pivot || !pivot->oriented) {
    return false;
  }
  if (r_axes) {
    copy_m3_m3(r_axes, pivot->axes);
  }
  return true;
}

static void component_pivot_refresh(ScrArea *area)
{
  for (ARegion &region : area->regionbase) {
    if (region.regiontype == RGN_TYPE_WINDOW && region.runtime && region.runtime->gizmo_map) {
      WM_gizmomap_tag_refresh(region.runtime->gizmo_map);
    }
  }
  ED_area_tag_redraw(area);
}

bool ED_view3d_axismeld_component_pivot_pinned(const bContext *C)
{
  const ComponentPivot *pivot = component_pivot_current(C);
  return pivot && pivot->pinned_scope;
}

bool ED_view3d_axismeld_component_pivot_pin(bContext *C, const bool pin)
{
  View3D *view = CTX_wm_view3d(C);
  ComponentPivot *pivot = component_pivot_cache(view);
  if (!pivot) {
    return false;
  }
  if (pivot->pinned_scope) {
    ED_view3d_axismeld_component_pivot_stamp(C);
    if (!pivot->pinned_scope) {
      return false;
    }
    if (pin) {
      return true;
    }
    pivot->pinned_scope = 0;
    if (!pivot->stamp) {
      *pivot = {};
    }
  }
  else {
    if (!pin) {
      return false;
    }
    uint64_t scope = 0;
    if (component_pivot_source(C, view, true, pivot->quick, pivot->active, &scope) !=
        pivot->stamp)
    {
      *pivot = {};
      return false;
    }
    pivot->pinned_scope = scope;
    pivot->dirty = false;
  }
  component_pivot_refresh(CTX_wm_area(C));
  return true;
}

bool ED_view3d_axismeld_component_pivot_translate(bContext *C, const float delta[3])
{
  ComponentPivot *pivot = component_pivot_current(C);
  if (!pivot || !pivot->stamp || pivot->pinned_scope || !is_finite_v3(delta)) {
    return false;
  }
  ComponentPivot next = *pivot;
  for (auto &center : next.centers) {
    if (center.set) {
      add_v3_v3(center.position, delta);
      if (!is_finite_v3(center.position)) {
        return false;
      }
    }
  }
  *pivot = next;
  component_pivot_refresh(CTX_wm_area(C));
  return true;
}

bool ED_view3d_axismeld_component_pivot_set(bContext *C,
                                           const float position[3],
                                           const uint64_t stamp,
                                           const float axes[3][3],
                                           const AxisMeldPivotTarget target)
{
  View3D *view = CTX_wm_view3d(C);
  ComponentPivot next;
  ComponentPivot *prior = component_pivot_cache(view);
  const bool pinned = prior && prior->pinned_scope;
  if (!stamp || !position || !is_finite_v3(position) || target == AxisMeldPivotTarget::Any) {
    return false;
  }
  const uint64_t current = component_pivot_source(
      C, view, true, next.quick, next.active, pinned ? &next.pinned_scope : nullptr);
  if (pinned && next.pinned_scope != prior->pinned_scope) {
    *prior = {};
    return false;
  }
  if (current != stamp)
  {
    return false;
  }
  if (axes) {
    if (!is_finite_v3(axes[0]) || !is_finite_v3(axes[1]) || !is_finite_v3(axes[2]) ||
        !is_orthonormal_m3(axes) || is_negative_m3(axes))
    {
      return false;
    }
    next.oriented = true;
    copy_m3_m3(next.axes, axes);
  }
  else if (prior && prior->oriented && (pinned || prior->stamp == stamp)) {
    next.oriented = true;
    copy_m3_m3(next.axes, prior->axes);
  }
  next.stamp = stamp;
  if (target != AxisMeldPivotTarget::Shared && prior && (pinned || prior->stamp == stamp)) {
    for (int i = 0; i < 3; i++) {
      next.centers[i] = prior->centers[i];
    }
  }
  auto &center = next.centers[int(target)];
  center.set = true;
  copy_v3_v3(center.position, position);
  auto *cache = static_cast<ViewCache *>(view->runtime.axismeld_view_cache);
  if (!cache || cache->scene_uid != CTX_data_scene(C)->id.session_uid) {
    cache = &cache_ensure(C, view, CTX_wm_area(C));
  }
  cache->pivot = next;
  component_pivot_refresh(CTX_wm_area(C));
  return true;
}

bool ED_view3d_axismeld_component_pivot_axes_clear(bContext *C)
{
  if (!ED_view3d_axismeld_component_pivot_axes_get(C, nullptr)) {
    return false;
  }
  component_pivot_cache(CTX_wm_view3d(C))->oriented = false;
  component_pivot_refresh(CTX_wm_area(C));
  return true;
}

bool ED_view3d_axismeld_component_pivot_clear(bContext *C)
{
  ComponentPivot *pivot = component_pivot_cache(CTX_wm_view3d(C));
  if (!pivot || !CTX_wm_area(C)) {
    return false;
  }
  *pivot = {};
  component_pivot_refresh(CTX_wm_area(C));
  return true;
}

void ED_view3d_axismeld_live_scene(View3D *view, const Scene *scene)
{
  auto *cache = static_cast<ViewCache *>(view->runtime.axismeld_view_cache);
  if (cache && cache->global_soft && !ED_view3d_axismeld_global_soft_active(view, scene)) {
    ED_view3d_axismeld_global_soft_set(view, false);
  }
  if (cache && scene && scene->id.session_uid != cache->scene_uid) {
    cache->object_colors.reset();
    cache->cage = {};
    ED_view3d_axismeld_bounds_reset(view);
    cache->asset_uid = 0;
    cache->asset_label.clear();
    cache->live_object = cache->live_mesh = 0;
    cache->live_quad_only = false;
    cache->live_base_index = -1;
    cache->pivot = {};
    cache->live_history = {};
    cache->live_move_group.clear();
    cache->quad_references = {};
  }
}

static bool mesh_bounds_supported(const View3D &view)
{
  return STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") && view.shading.type == OB_SOLID &&
         !view.localvd && !(view.flag2 & V3D_HIDE_OVERLAYS) &&
         (!(view.flag2 & V3D_SHOW_VIEWER) || view.viewer_path.path.is_empty()) &&
         !(view.flag & (V3D_XR_SESSION_MIRROR | V3D_XR_SESSION_SURFACE)) &&
         !(view.runtime.flag & V3D_RUNTIME_XR_SESSION_ROOT) && !XRAY_FLAG_ENABLED(&view);
}

static bool bounds_object_mode(const ViewLayer *layer)
{
  if (!layer || !BKE_view_layer_is_synced(*layer)) {
    return false;
  }
  const Object *active = BKE_view_layer_active_object_get(layer);
  return !active || active->mode == OB_MODE_OBJECT;
}

bool ED_view3d_axismeld_bounds_requested(const View3D *view)
{
  const auto *cache = view ? static_cast<const ViewCache *>(view->runtime.axismeld_view_cache) :
                             nullptr;
  return cache && cache->bounds.area != 0;
}

void ED_view3d_axismeld_bounds_reset(View3D *view)
{
  auto *cache = static_cast<ViewCache *>(view->runtime.axismeld_view_cache);
  if (cache && cache->bounds.area) {
    cache->bounds = {};
    view->runtime.flag &= ~V3D_RUNTIME_DEPTHBUF_OVERRIDDEN;
  }
}

void ED_view3d_axismeld_bounds_begin(Main *bmain, bScreen *screen, View3D *view)
{
  wmWindowManager *wm = bmain ? bmain->wm.first() : nullptr;
  if (!wm || !screen || screen->state != SCREENNORMAL || !mesh_bounds_supported(*view)) {
    return;
  }
  ScrArea *area = BKE_screen_find_area_from_space(screen, reinterpret_cast<SpaceLink *>(view));
  if (!area || area->spacetype != SPACE_VIEW3D || area->spacedata.first_as<View3D>() != view ||
      window_regions(area).size() != 1)
  {
    return;
  }
  for (wmWindow &win : wm->windows) {
    if (!win.workspace_hook || WM_window_get_active_screen(&win) != screen ||
        !screen_maya_layout(&win))
    {
      continue;
    }
    WorkSpace *workspace = WM_window_get_active_workspace(&win);
    Scene *scene = WM_window_get_active_scene(&win);
    ViewLayer *layer = WM_window_get_active_view_layer(&win);
    if (!workspace || !scene || !layer) {
      return;
    }
    BKE_view_layer_synced_ensure(*bmain, scene, layer);
    if (!bounds_object_mode(layer)) {
      return;
    }
    ViewCache &cache = cache_ensure_for_scene(view, area, scene->id.session_uid);
    cache.bounds = {win.winid, screen->id.session_uid, workspace->id.session_uid,
                    uintptr_t(area), uintptr_t(layer)};
    view->runtime.flag &= ~V3D_RUNTIME_DEPTHBUF_OVERRIDDEN;
    ED_area_tag_redraw(area);
    return;
  }
}

bool ED_view3d_axismeld_bounds_active(const View3D *view, const Depsgraph *graph)
{
  if (!ED_view3d_axismeld_bounds_requested(view) || !graph || !mesh_bounds_supported(*view)) {
    return false;
  }
  const auto &cache = *static_cast<const ViewCache *>(view->runtime.axismeld_view_cache);
  const auto &owner = cache.bounds;
  const Scene *scene = DEG_get_input_scene(graph);
  const ViewLayer *layer = DEG_get_input_view_layer(graph);
  const wmWindowManager *wm = DEG_get_bmain(graph)->wm.first();
  if (!wm || !scene || scene->id.session_uid != cache.scene_uid || uintptr_t(layer) != owner.layer ||
      !bounds_object_mode(layer))
  {
    return false;
  }
  for (const wmWindow &win : wm->windows) {
    if (win.winid != owner.window || !win.workspace_hook || !screen_maya_layout(&win) ||
        WM_window_get_active_scene(&win) != scene ||
        BKE_view_layer_find(scene, win.view_layer_name) != layer)
    {
      continue;
    }
    const bScreen *screen = WM_window_get_active_screen(&win);
    const WorkSpace *workspace = WM_window_get_active_workspace(&win);
    if (!screen || screen->state != SCREENNORMAL || screen->id.session_uid != owner.screen ||
        !workspace || workspace->id.session_uid != owner.workspace)
    {
      return false;
    }
    for (const ScrArea &area : screen->areabase) {
      if (uintptr_t(&area) == owner.area && area.spacetype == SPACE_VIEW3D &&
          area.spacedata.first_as<View3D>() == view)
      {
        return topology(&area) == cache.topology;
      }
    }
  }
  return false;
}

bool ED_view3d_axismeld_bounds_candidate(const Object &ob)
{
  if (ob.type != OB_MESH || !ob.data || ob.mode != OB_MODE_OBJECT || ob.dt < OB_SOLID ||
      (ob.dtx & OB_DRAW_IN_FRONT) || (ob.base_flag & (BASE_FROM_DUPLI | BASE_FROM_SET)) ||
      (ob.transflag & OB_DUPLI) || !ob.particlesystem.is_empty() ||
      BKE_modifiers_findby_type(&ob, eModifierType_Nodes) ||
      BKE_modifiers_findby_type(&ob, eModifierType_Fluid) ||
      BKE_object_visibility(&ob, DAG_EVAL_VIEWPORT) != OB_VISIBLE_SELF)
  {
    return false;
  }
  const Object *original = DEG_get_original(&ob);
  if (!original || original->type != OB_MESH || !original->data ||
      original->mode != OB_MODE_OBJECT)
  {
    return false;
  }
  const auto bounds = BKE_object_evaluated_geometry_bounds(&ob);
  if (!bounds) {
    return false;
  }
  const float3 center = math::midpoint(bounds->min, bounds->max);
  const float3 radius = (bounds->max - bounds->min) * 0.5f;
  return is_finite_v3(center) && is_finite_v3(radius) &&
         (radius.x > 0.0f || radius.y > 0.0f || radius.z > 0.0f);
}

static bool surface_cage_supported(const View3D &view, const Object *ob)
{
  if (!STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || view.localvd ||
      !ELEM(view.shading.type, OB_WIRE, OB_SOLID) ||
      (view.flag2 & V3D_HIDE_OVERLAYS) ||
      ((view.flag2 & V3D_SHOW_VIEWER) && !view.viewer_path.path.is_empty()) ||
      (view.flag & (V3D_XR_SESSION_MIRROR | V3D_XR_SESSION_SURFACE)) ||
      (view.runtime.flag & (V3D_RUNTIME_AXIS_HIDE_SURFACE_CVS | V3D_RUNTIME_XR_SESSION_ROOT)) ||
      (view.overlay.flag & V3D_OVERLAY_HIDE_SURFACE_HULLS) ||
      !ob || ob->type != OB_SURF || ob->mode != OB_MODE_EDIT || !ob->data ||
      ob->dt < OB_WIRE || ob->parent || ob->adt || (ob->transflag & OB_DUPLI) ||
      !ob->modifiers.is_empty() || !ob->constraints.is_empty() ||
      !ID_IS_EDITABLE(ob) || !ID_IS_EDITABLE(ob->data) ||
      ID_IS_OVERRIDE_LIBRARY(ob) || ID_IS_OVERRIDE_LIBRARY(ob->data))
  {
    return false;
  }
  const Curve *curve = id_cast<const Curve *>(ob->data);
  if (curve->id.us != 1 || curve->key || curve->adt || !curve->editnurb) {
    return false;
  }
  const Nurb *nu = curve->editnurb->nurbs.first();
  return nu && !nu->next && nu->type == CU_NURBS && nu->bp && nu->pntsu > 1 && nu->pntsv > 1;
}

void ED_view3d_axismeld_surface_cage_reset(View3D *view)
{
  auto *cache = static_cast<ViewCache *>(view->runtime.axismeld_view_cache);
  if (cache && cache->cage.object) {
    cache->cage = {};
    view->runtime.flag &= ~V3D_RUNTIME_DEPTHBUF_OVERRIDDEN;
  }
}

static bool surface_cage_owner(const View3D *view,
                               const ViewCache &cache,
                               Main *bmain,
                               const Scene *scene,
                               const ViewLayer *layer,
                               const Object *active)
{
  const SurfaceCage &cage = cache.cage;
  wmWindowManager *wm = bmain->wm.first();
  if (!wm || !scene || cache.scene_uid != scene->id.session_uid ||
      cage.layer != uintptr_t(layer) || !surface_cage_supported(*view, active) ||
      active->id.session_uid != cage.object ||
      id_cast<const Curve *>(active->data)->id.session_uid != cage.data ||
      uintptr_t(id_cast<const Curve *>(active->data)->editnurb) != cage.edit)
  {
    return false;
  }
  for (wmWindow &win : wm->windows) {
    if (win.winid != cage.window || !win.workspace_hook || !screen_maya_layout(&win) ||
        WM_window_get_active_scene(&win) != scene ||
        BKE_view_layer_find(scene, win.view_layer_name) != layer)
    {
      continue;
    }
    bScreen *screen = WM_window_get_active_screen(&win);
    WorkSpace *workspace = WM_window_get_active_workspace(&win);
    if (!screen || screen->id.session_uid != cage.screen || !workspace ||
        workspace->id.session_uid != cage.workspace)
    {
      return false;
    }
    for (ScrArea &area : screen->areabase) {
      if (uintptr_t(&area) == cage.area && area.spacetype == SPACE_VIEW3D &&
          area.spacedata.first_as<View3D>() == view)
      {
        return topology(&area) == cache.topology;
      }
    }
  }
  return false;
}

bool ED_view3d_axismeld_surface_cage(const View3D *view,
                                     const RegionView3D *rv3d,
                                     const Depsgraph *graph,
                                     const Object *active)
{
  auto *cache = view ? static_cast<ViewCache *>(view->runtime.axismeld_view_cache) : nullptr;
  if (!cache || !cache->cage.object || !graph ||
      (rv3d && cache->cage.region_view != uintptr_t(rv3d)))
  {
    return false;
  }
  if (!surface_cage_owner(view, *cache, DEG_get_bmain(graph), DEG_get_input_scene(graph),
                          DEG_get_input_view_layer(graph), active))
  {
    cache->cage = {};
    return false;
  }
  return true;
}

static bool surface_cage_poll(bContext *C)
{
  wmWindow *win = CTX_wm_window(C);
  View3D *view = CTX_wm_view3d(C);
  ScrArea *area = CTX_wm_area(C);
  if (!win || !view || !area || !CTX_wm_region_view3d(C) || !CTX_wm_workspace(C) ||
      !CTX_wm_screen(C) || !screen_maya_layout(win) ||
      CTX_data_mode_enum(C) != CTX_MODE_EDIT_SURFACE || window_regions(area).size() != 1)
  {
    return false;
  }
  const Object *ob = CTX_data_edit_object(C);
  if (!surface_cage_supported(*view, ob)) {
    return false;
  }
  ViewLayer *layer = CTX_data_view_layer(C);
  BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), layer);
  const Base *base = BKE_view_layer_active_base_get(layer);
  return base && base->object == ob && BASE_VISIBLE(view, base) && BASE_SELECTABLE(view, base);
}

static bool surface_cage_clear_poll(bContext *C)
{
  View3D *view = CTX_wm_view3d(C);
  auto *cache = view ? static_cast<ViewCache *>(view->runtime.axismeld_view_cache) : nullptr;
  return cache && cache->cage.object && surface_cage_poll(C) &&
         cache->cage.region_view == uintptr_t(CTX_wm_region_view3d(C)) &&
         surface_cage_owner(view, *cache, CTX_data_main(C), CTX_data_scene(C),
                            CTX_data_view_layer(C), CTX_data_edit_object(C));
}

static wmOperatorStatus surface_cage_clear_exec(bContext *C, wmOperator * /*op*/)
{
  ED_view3d_axismeld_surface_cage_reset(CTX_wm_view3d(C));
  ED_area_tag_redraw(CTX_wm_area(C));
  return OPERATOR_FINISHED;
}

static wmOperatorStatus surface_cage_exec(bContext *C, wmOperator *op)
{
  if (surface_cage_clear_poll(C)) {
    return surface_cage_clear_exec(C, op);
  }
  const Object *ob = CTX_data_edit_object(C);
  for (const Base &base : *BKE_view_layer_object_bases_get(CTX_data_view_layer(C))) {
    if (base.object != ob && (base.object->mode & OB_MODE_EDIT)) {
      BKE_report(op->reports, RPT_WARNING, "Edit just one NURBS surface to show its cage alone");
      return OPERATOR_CANCELLED;
    }
  }
  View3D *view = CTX_wm_view3d(C);
  const Curve *curve = id_cast<const Curve *>(ob->data);
  ViewCache &cache = cache_ensure(C, view, CTX_wm_area(C));
  cache.cage = {CTX_wm_window(C)->winid,
                CTX_wm_screen(C)->id.session_uid,
                CTX_wm_workspace(C)->id.session_uid,
                ob->id.session_uid,
                curve->id.session_uid,
                uintptr_t(CTX_data_view_layer(C)),
                uintptr_t(CTX_wm_area(C)),
                uintptr_t(CTX_wm_region_view3d(C)),
                uintptr_t(curve->editnurb)};
  view->runtime.flag &= ~V3D_RUNTIME_DEPTHBUF_OVERRIDDEN;
  ED_area_tag_redraw(CTX_wm_area(C));
  return OPERATOR_FINISHED;
}

void VIEW3D_OT_axismeld_surface_cage(wmOperatorType *ot)
{
  ot->name = "Surface Cage Only";
  ot->description = "Toggle evaluated geometry in this edit view only, keeping the NURBS cage and control points";
  ot->idname = "VIEW3D_OT_axismeld_surface_cage";
  ot->poll = surface_cage_poll;
  ot->exec = surface_cage_exec;
}

void VIEW3D_OT_axismeld_surface_cage_clear(wmOperatorType *ot)
{
  ot->name = "Restore Surface Geometry";
  ot->idname = "VIEW3D_OT_axismeld_surface_cage_clear";
  ot->flag = OPTYPE_INTERNAL;
  ot->poll = surface_cage_clear_poll;
  ot->exec = surface_cage_clear_exec;
}

static bool live_surface(const View3D *view, const Base *base)
{
  if (!base || !BASE_VISIBLE(view, base)) {
    return false;
  }
  const Object *ob = base->object;
  if (ob->type != OB_MESH || !ob->data || ob->mode != OB_MODE_OBJECT || ob->parent ||
      ob->adt || ob->rigidbody_object || ob->rigidbody_constraint || (ob->transflag & OB_DUPLI) ||
      !ob->constraints.is_empty() || !ob->modifiers.is_empty())
  {
    return false;
  }
  const Mesh *mesh = id_cast<Mesh *>(ob->data);
  return mesh->faces_num > 0 && !mesh->adt && !mesh->key && mesh->id.us == 1;
}

namespace {

/* Keep no evaluated pointers between clicks. Recast both clicks before touching channels. */
struct TogetherHit {
  unsigned int object = 0, mesh = 0;
  int face = -1;
  float mouse[2], point[3], normal[3], matrix[4][4];
  float surface_point[3];
  char name[MAX_ID_NAME];
};

struct TogetherState {
  TogetherHit hits[2];
  int count = 0;
  bool move_only = false;
  bool prefer_move_only = false;
  bool face_center = false;
  int drag_index = -1;
  int drag_start[2] = {};
  bool drag_started = false;
  bool drag_valid = true;
  unsigned int scene;
  ARegion *region;
  ARegionType *type;
  void *draw;
  const ViewLayer *layer;
};

static bool together_poll(bContext *C)
{
  if (!axismeld_view_context_poll(C) || !screen_maya_layout(CTX_wm_window(C)) ||
      CTX_data_mode_enum(C) != CTX_MODE_OBJECT)
  {
    return false;
  }
  const Scene *scene = CTX_data_scene(C);
  const View3D *view = CTX_wm_view3d(C);
  return ID_IS_EDITABLE(scene) && !animrig::is_autokey_on(scene) && U.undosteps &&
         (U.uiflag & USER_GLOBALUNDO) &&
         !(scene->toolsettings->transform_flag & (SCE_XFORM_DATA_ORIGIN | SCE_XFORM_AXIS_ALIGN)) &&
         !view->localvd && !(view->object_type_exclude_viewport & (1 << OB_MESH)) &&
         !(view->object_type_exclude_select & (1 << OB_MESH)) && view->shading.type == OB_SOLID &&
         !(view->shading.flag & (V3D_SHADING_XRAY | V3D_SHADING_BACKFACE_CULLING)) &&
         !(CTX_wm_region_view3d(C)->rflag & (RV3D_CLIPPING | RV3D_NAVIGATING));
}

static bool together_static(bContext *C, Object *ob)
{
  const View3D *view = CTX_wm_view3d(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  Main *bmain = CTX_data_main(C);
  BKE_view_layer_synced_ensure(*bmain, CTX_data_scene(C), layer);
  const Base *base = BKE_view_layer_base_find(layer, ob);
  if (!live_surface(view, base) || !BASE_SELECTABLE(view, base) ||
      !ID_IS_EDITABLE(ob) || !ID_IS_EDITABLE(ob->data) ||
      ID_IS_OVERRIDE_LIBRARY(ob) || ID_IS_OVERRIDE_LIBRARY(ob->data) || ob->id.us != 1 ||
      ob->dt < OB_SOLID || (ob->dtx & OB_DRAW_IN_FRONT) ||
      (ob->protectflag & (OB_LOCK_LOC | OB_LOCK_ROT | OB_LOCK_ROTW)) ||
      ob->rotmode == ROT_MODE_AXISANGLE || !is_zero_v3(ob->dloc) || !is_zero_v3(ob->drot) ||
      ob->dquat[0] != 1 || !is_zero_v3(ob->dquat + 1) || !is_finite_v3(ob->scale) ||
      !is_finite_v3(ob->loc) || !is_finite_v3(ob->rot) || !is_finite_v4(ob->quat) ||
      (ob->rotmode == ROT_MODE_QUAT && std::abs(dot_qtqt(ob->quat, ob->quat) - 1) > 1e-6f))
  {
    return false;
  }
  for (int i = 0; i < 3; i++) {
    if (ob->scale[i] <= 0 || ob->dscale[i] != 1) {
      return false;
    }
  }
  for (const Object &other : bmain->objects) {
    if (other.parent == ob) {
      return false;
    }
  }
  for (Scene &scene : bmain->scenes) {
    if (&scene != CTX_data_scene(C) && BKE_scene_object_find(*bmain, &scene, ob)) {
      return false;
    }
  }
  return true;
}

static Object *together_pick(bContext *C,
                             const float mouse[2],
                             TogetherHit &hit,
                             const bool face_center,
                             const bool preview = false)
{
  using namespace ed::transform;
  Depsgraph *graph = CTX_data_ensure_evaluated_depsgraph(C);
  const View3D *view = CTX_wm_view3d(C);
  float start[3], end[3], dir[3];
  if (!ED_view3d_win_to_ray_clipped_ex(
          graph, CTX_wm_region(C), view, mouse, false, nullptr, dir, start, end))
  {
    return nullptr;
  }
  float depth = len_v3v3(start, end);
  const Object *eval = nullptr;
  SnapObjectParams params{};
  params.snap_target_select = SCE_SNAP_TARGET_ALL;
  SnapObjectContext *snap = snap_object_context_create();
  const bool found = snap_object_project_ray_ex(snap, graph, view, &params, start, dir, &depth,
                                                hit.point, hit.normal, &hit.face, &eval, hit.matrix);
  snap_object_context_destroy(snap);
  if (!found || !eval || eval->type != OB_MESH || hit.face < 0 ||
      !is_finite_v3(hit.point) || !is_finite_v3(hit.normal) || !normalize_v3(hit.normal) ||
      memcmp(hit.matrix, eval->object_to_world().ptr(), sizeof(hit.matrix)) != 0)
  {
    return nullptr;
  }
  Object *ob = const_cast<Object *>(DEG_get_original(eval));
  /* A drag can only refine a previously accepted object. Avoid a scan of every other
   * object and scene for each mouse move. Acceptance still recasts both original rays. */
  if (!ob || !ob->data || ob->type != OB_MESH || (!preview && !together_static(C, ob)) ||
      hit.face >= id_cast<Mesh *>(ob->data)->faces_num ||
      memcmp(hit.matrix, ob->object_to_world().ptr(), sizeof(hit.matrix)) != 0)
  {
    return nullptr;
  }
  copy_v3_v3(hit.surface_point, hit.point);
  if (face_center) {
    const Mesh &mesh = *id_cast<Mesh *>(ob->data);
    const auto verts = mesh.corner_verts().slice(mesh.faces()[hit.face]);
    const auto positions = mesh.vert_positions();
    if (verts.size() < 3 || !(bke::mesh::face_area_calc(positions, verts) > 0.0f)) {
      return nullptr;
    }
    const float3 center = bke::mesh::face_center_calc(positions, verts);
    const float3 normal = bke::mesh::face_normal_calc(positions, verts);
    mul_v3_m4v3(hit.point, hit.matrix, center);
    copy_v3_v3(hit.normal, normal);
    mul_transposed_mat3_m4_v3(ob->world_to_object().ptr(), hit.normal);
    if (!is_finite_v3(hit.point) || !is_finite_v3(hit.normal) || !normalize_v3(hit.normal)) {
      return nullptr;
    }
  }
  hit.object = ob->id.session_uid;
  hit.mesh = ob->data->session_uid;
  copy_v2_v2(hit.mouse, mouse);
  STRNCPY(hit.name, ob->id.name + 2);
  return ob;
}

static bool together_apply(bContext *C, const TogetherState &data)
{
  Object *source = nullptr;
  for (int i = 0; i < 2; i++) {
    const TogetherHit &prev = data.hits[i];
    TogetherHit hit;
    Object *ob = together_pick(C, prev.mouse, hit, data.face_center);
    if (!ob || hit.object != prev.object || hit.mesh != prev.mesh || hit.face != prev.face ||
        !equals_v3v3(hit.surface_point, prev.surface_point) ||
        !equals_v3v3(hit.point, prev.point) || !equals_v3v3(hit.normal, prev.normal) ||
        memcmp(hit.matrix, prev.matrix, sizeof(hit.matrix)) != 0)
    {
      return false;
    }
    if (i == 0) {
      source = ob;
    }
  }
  const TogetherHit &a = data.hits[0], &b = data.hits[1];
  float offset[3], loc[3], turn[4], euler[3];
  sub_v3_v3v3(offset, source->loc, a.point);
  float4 result;
  if (!data.move_only) {
    float opposite[3];
    negate_v3_v3(opposite, b.normal);
    rotation_between_vecs_to_quat(turn, a.normal, opposite);
    mul_qt_v3(turn, offset);
    const float4 old = BKE_object_rot_to_quat(*source);
    mul_qt_qtqt(result, turn, old);
    if (!is_finite_v4(result) || !normalize_qt(result)) {
      return false;
    }
    if (source->rotmode != ROT_MODE_QUAT) {
      quat_to_compatible_eulO(euler, source->rot, source->rotmode, result);
      if (!is_finite_v3(euler)) {
        return false;
      }
    }
  }
  add_v3_v3v3(loc, b.point, offset);
  if (!is_finite_v3(loc) || (equals_v3v3(loc, source->loc) &&
                             (data.move_only || is_zero_v3(turn + 1))))
  {
    return false;
  }
  if (!data.move_only && !is_zero_v3(turn + 1)) {
    if (source->rotmode == ROT_MODE_QUAT) {
      copy_qt_qt(source->quat, result);
    }
    else {
      copy_v3_v3(source->rot, euler);
    }
  }
  copy_v3_v3(source->loc, loc);
  DEG_id_tag_update(&source->id, ID_RECALC_TRANSFORM);
  WM_event_add_notifier(C, NC_OBJECT | ND_TRANSFORM, source);
  return true;
}

static bool together_chinese()
{
  return BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
}

static bool together_project(const ARegion *region, const TogetherHit &hit, float xy[2])
{
  return ED_view3d_project_float_global(
             region, hit.point, xy, V3D_PROJ_TEST_CLIP_NEAR) == V3D_PROJ_RET_OK;
}

static int together_marker(const TogetherState &data, const float mouse[2])
{
  int best = -1;
  float distance = 10.0f * UI_SCALE_FAC;
  for (int i = 0; i < data.count; i++) {
    float xy[2];
    if (!together_project(data.region, data.hits[i], xy)) {
      continue;
    }
    const float current = len_v2v2(mouse, xy);
    if (current <= distance) {
      best = i;
      distance = current;
    }
  }
  return best;
}

static void together_start_drag(TogetherState &data, const wmEvent &event, const int index)
{
  data.drag_index = index;
  copy_v2_v2_int(data.drag_start, event.xy);
  data.drag_started = false;
  data.drag_valid = true;
}

static void together_drag(bContext *C, TogetherState &data, const wmEvent &event)
{
  data.drag_started |= WM_event_drag_test(&event, data.drag_start);
  if (!data.drag_started) {
    return;
  }
  TogetherHit &original = data.hits[data.drag_index];
  TogetherHit candidate{};
  const float mouse[2] = {float(event.mval[0]), float(event.mval[1])};
  data.drag_valid = BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, event.xy) == data.region &&
                    together_pick(C, mouse, candidate, data.face_center, true) &&
                    candidate.object == original.object && candidate.mesh == original.mesh &&
                    memcmp(candidate.matrix, original.matrix, sizeof(candidate.matrix)) == 0;
  if (data.drag_valid) {
    original = candidate;
  }
  ED_region_tag_redraw(data.region);
}

static void together_draw(const bContext *C, ARegion *region, void *arg)
{
  const auto &data = *static_cast<TogetherState *>(arg);
  if (data.region != region || data.layer != CTX_data_view_layer(C) ||
      !CTX_data_scene(C) || CTX_data_scene(C)->id.session_uid != data.scene)
  {
    return;
  }
  const int font = BLF_default();
  for (int i = 0; i < data.count; i++) {
    const char *label = i ? "+ 2" : "+ 1";
    float xy[2];
    if ((data.drag_index == i && !data.drag_valid) || !together_project(region, data.hits[i], xy)) {
      continue;
    }
    const float x = xy[0] - 4 * UI_SCALE_FAC;
    const float y = xy[1] - 4 * UI_SCALE_FAC;
    BLF_color4f(font, 0, 0, 0, 1);
    BLF_draw_default(x + UI_SCALE_FAC, y - UI_SCALE_FAC, 0, label, 3);
    BLF_color4f(font, 1, 1, 1, 1);
    BLF_draw_default(x, y, 0, label, 3);
  }
}

static void together_status(bContext *C, TogetherState &data)
{
  const bool zh = together_chinese();
  char text[512];
  if (!data.count) {
    if (data.face_center) {
      STRNCPY(text, zh ? "单击源面，捕捉到面中心    Esc 取消" :
                          "Click source face to snap its center    Esc Cancel");
    }
    else {
      STRNCPY(text, zh ? "单击要移动的源面    Esc 取消" : "Click source face to move    Esc Cancel");
    }
  }
  else if (data.count == 1) {
    BLI_snprintf_utf8(text, sizeof(text),
                      zh ? "%s    单击目标面    %s    Esc 取消" :
                           "%s    Click target face    %s    Esc Cancel",
                      data.hits[0].name,
                      data.prefer_move_only ? (zh ? "仅移动" : "Move only") :
                                              (zh ? "Shift 单击仅移动" : "Shift-click to move only"));
  }
  else {
    const char *mode = data.move_only ? (zh ? "仅移动" : "Move only") :
                                       (zh ? "移动并旋转" : "Move and rotate");
    BLI_snprintf_utf8(text, sizeof(text),
                      zh ? "%s    拖动标记微调    回车确认    Esc 取消    %s → %s" :
                           "%s    Drag markers    Enter Confirm    Esc Cancel    %s → %s",
                      mode, data.hits[0].name, data.hits[1].name);
  }
  ED_workspace_status_text(C, text);
  ED_region_tag_redraw(data.region);
}

static void together_cancel(bContext *C, wmOperator *op)
{
  auto *data = static_cast<TogetherState *>(op->customdata);
  if (data) {
    ED_region_draw_cb_exit(data->type, data->draw);
    if (CTX_wm_region(C) == data->region) {
      ED_region_tag_redraw(data->region);
    }
    if (CTX_wm_workspace(C)) {
      ED_workspace_status_text(C, nullptr);
    }
    MEM_delete(data);
    op->customdata = nullptr;
  }
}

static wmToolHandoff together_handoff(wmOperator *op, const int /*action*/)
{
  const auto *data = static_cast<const TogetherState *>(op->customdata);
  return data && data->count == 2 && data->drag_valid ? wmToolHandoff::Confirm :
                                                        wmToolHandoff::Discard;
}

static wmOperatorStatus together_invoke(bContext *C, wmOperator *op, const wmEvent * /*event*/)
{
  auto *data = MEM_new<TogetherState>(__func__);
  data->face_center = RNA_boolean_get(op->ptr, "face_center");
  data->prefer_move_only = RNA_boolean_get(op->ptr, "move_only");
  data->region = CTX_wm_region(C);
  data->type = data->region->runtime->type;
  data->layer = CTX_data_view_layer(C);
  data->scene = CTX_data_scene(C)->id.session_uid;
  data->draw = ED_region_draw_cb_activate(data->type, together_draw, data, REGION_DRAW_POST_PIXEL);
  op->customdata = data;
  WM_modal_tool_handoff_set(WM_event_add_modal_handler(C, op), together_handoff);
  together_status(C, *data);
  return OPERATOR_RUNNING_MODAL;
}

static wmOperatorStatus together_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  auto &data = *static_cast<TogetherState *>(op->customdata);
  if (!together_poll(C) || data.region != CTX_wm_region(C) ||
      data.layer != CTX_data_view_layer(C) || CTX_data_scene(C)->id.session_uid != data.scene ||
      event->type == WINDEACTIVATE ||
      (event->type == EVT_MODAL_MAP && event->val == WM_TOOL_DISCARD) ||
      (ELEM(event->type, EVT_ESCKEY, RIGHTMOUSE) && event->val == KM_PRESS))
  {
    together_cancel(C, op);
    return OPERATOR_CANCELLED;
  }
  if (data.drag_index != -1 &&
      (event->type == MOUSEMOVE || (event->type == LEFTMOUSE && event->val == KM_RELEASE)))
  {
    together_drag(C, data, *event);
    if (event->type == LEFTMOUSE) {
      if (!data.drag_valid) {
        /* Invalidating the source also invalidates its target. Never apply an old drop. */
        data.count = data.drag_index;
      }
      data.drag_index = -1;
      data.drag_valid = true;
      together_status(C, data);
    }
    return OPERATOR_RUNNING_MODAL;
  }
  if (event->val != KM_PRESS || (event->flag & WM_EVENT_IS_REPEAT)) {
    return OPERATOR_RUNNING_MODAL;
  }
  if (ELEM(event->type, EVT_RETKEY, EVT_PADENTER)) {
    const bool success = data.count == 2 && data.drag_valid && together_apply(C, data);
    together_cancel(C, op);
    if (!success) {
      BKE_report(op->reports, RPT_WARNING, together_chinese() ?
                     "请重新选择两个有效且需要对齐的面" : "Pick two valid faces that need alignment");
    }
    return success ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
  }
  if (event->type == LEFTMOUSE && !(event->modifier & ~KM_SHIFT) &&
      BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, event->xy) == data.region)
  {
    const float mouse[2] = {float(event->mval[0]), float(event->mval[1])};
    /* A second press can arrive after Blender consumes the preceding release. */
    if (data.drag_index != -1) {
      if (!data.drag_valid) {
        data.count = data.drag_index;
      }
      data.drag_index = -1;
      data.drag_valid = true;
    }
    const int marker = together_marker(data, mouse);
    if (marker != -1) {
      together_start_drag(data, *event, marker);
      return OPERATOR_RUNNING_MODAL;
    }
    /* A missed replacement must never leave the previous target armed for Q. */
    if (data.count == 2) {
      data.count = 1;
    }
    TogetherHit hit{};
    if (!together_pick(C, mouse, hit, data.face_center) ||
        (data.count && hit.object == data.hits[0].object))
    {
      BKE_report(op->reports, RPT_WARNING, together_chinese() ?
                     "请单击另一个可见、独立、未锁定的静态网格面" :
                     "Click a different visible, independent, unlocked static mesh face");
    }
    else {
      data.move_only = data.prefer_move_only || (event->modifier & KM_SHIFT) != 0;
      together_start_drag(data, *event, data.count);
      data.hits[data.count++] = hit;
    }
    together_status(C, data);
  }
  return OPERATOR_RUNNING_MODAL;
}

}  // namespace

void VIEW3D_OT_axismeld_snap_together(wmOperatorType *ot)
{
  ot->name = "Snap Together Tool";
  ot->description = "Click source and target faces, Shift-click target to move only, Enter to apply";
  ot->idname = "VIEW3D_OT_axismeld_snap_together";
  ot->poll = together_poll;
  ot->invoke = together_invoke;
  ot->modal = together_modal;
  ot->cancel = together_cancel;
  ot->flag = OPTYPE_UNDO;
  PropertyRNA *prop = RNA_def_boolean(ot->srna, "move_only", false, "Move Only", "");
  RNA_def_property_flag(prop, PROP_SKIP_SAVE | PROP_HIDDEN);
  prop = RNA_def_boolean(ot->srna, "face_center", false, "Snap to Polygon Face Center", "");
  RNA_def_property_flag(prop, PROP_SKIP_SAVE | PROP_HIDDEN);
}

/* Current asset is a default for explicit member actions, never an active layer collection. */
static bool current_asset_context(const bContext *C, const View3D *view)
{
  const wmWindow *win = CTX_wm_window(C);
  return view && win && win->workspace_hook && CTX_data_main(C) && CTX_data_scene(C) &&
         WM_window_get_active_scene(win) == CTX_data_scene(C) &&
         WM_window_get_active_screen(win) == CTX_wm_screen(C) &&
         WM_window_get_active_workspace(win) == CTX_wm_workspace(C) &&
         ED_view3d_axismeld_maya_panel(C);
}

static Collection *current_asset_resolve(const bContext *C, const unsigned int uid)
{
  if (!uid) {
    return nullptr;
  }
  ID *id = BKE_libblock_find_session_uid(CTX_data_main(C), ID_GR, uid);
  if (!id || !id->asset_data || ID_IS_LINKED(id) || ID_IS_OVERRIDE_LIBRARY(id)) {
    return nullptr;
  }
  Collection *collection = id_cast<Collection *>(id);
  if (BKE_collection_is_in_scene(collection) &&
      !BKE_collection_has_collection(CTX_data_scene(C)->master_collection, collection))
  {
    return nullptr;
  }
  return collection;
}

static ViewCache *current_asset_cache(const bContext *C)
{
  View3D *view = CTX_wm_view3d(C);
  auto *cache = view ? static_cast<ViewCache *>(view->runtime.axismeld_view_cache) : nullptr;
  if (!cache || !cache->asset_uid || !current_asset_context(C, view)) {
    return nullptr;
  }
  ED_view3d_axismeld_live_scene(view, CTX_data_scene(C));
  return cache->asset_uid ? cache : nullptr;
}

Collection *ED_view3d_axismeld_current_asset(const bContext *C)
{
  ViewCache *cache = current_asset_cache(C);
  if (!cache) {
    return nullptr;
  }
  Collection *asset = current_asset_resolve(C, cache->asset_uid);
  if (!asset) {
    cache->asset_uid = 0;
    cache->asset_label.clear();
    return nullptr;
  }
  cache->asset_label = asset->id.name + 2;
  return asset;
}

bool ED_view3d_axismeld_set_current_asset(bContext *C, Collection *collection)
{
  View3D *view = CTX_wm_view3d(C);
  if (!current_asset_context(C, view)) {
    return false;
  }
  if (collection && current_asset_resolve(C, collection->id.session_uid) != collection) {
    return false;
  }
  auto *cache = static_cast<ViewCache *>(view->runtime.axismeld_view_cache);
  if (collection && (!cache || cache->scene_uid != CTX_data_scene(C)->id.session_uid)) {
    cache = &cache_ensure(C, view, CTX_wm_area(C));
  }
  if (cache) {
    cache->asset_uid = collection ? collection->id.session_uid : 0;
    cache->asset_label = collection ? collection->id.name + 2 : "";
    ED_area_tag_redraw(CTX_wm_area(C));
  }
  return true;
}

bool ED_view3d_axismeld_current_asset_dirty(View3D *view)
{
  auto *cache = static_cast<ViewCache *>(view->runtime.axismeld_view_cache);
  if (!cache || !cache->asset_uid) {
    return false;
  }
  cache->asset_label.clear();
  return true;
}

/* Keep only display text across redraws. Real commands must resolve the UID again. */
const char *ED_view3d_axismeld_current_asset_label(const bContext *C)
{
  ViewCache *cache = current_asset_cache(C);
  if (!cache || (cache->asset_label.empty() && !ED_view3d_axismeld_current_asset(C))) {
    return nullptr;
  }
  return cache->asset_label.c_str();
}

static ViewCache *live_cache(bContext *C)
{
  View3D *view = CTX_wm_view3d(C);
  auto *cache = static_cast<ViewCache *>(view->runtime.axismeld_view_cache);
  if (!cache || (!cache->live_object && cache->live_move_group.empty())) {
    return nullptr;
  }
  ED_view3d_axismeld_live_scene(view, CTX_data_scene(C));
  return (cache->live_object || !cache->live_move_group.empty()) ? cache : nullptr;
}

unsigned int ED_view3d_axismeld_pivot_target(bContext *C)
{
  if (!CTX_wm_window(C) || !axismeld_view_context_poll(C) ||
      CTX_data_mode_enum(C) != CTX_MODE_OBJECT || !screen_maya_layout(CTX_wm_window(C)))
  {
    return 0;
  }
  Scene *scene = CTX_data_scene(C);
  Object *ob = CTX_data_active_object(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  if (!scene || !ob || !layer || !ID_IS_EDITABLE(scene) || !scene->toolsettings ||
      animrig::is_autokey_on(scene) || !U.undosteps || !(U.uiflag & USER_GLOBALUNDO) ||
      (scene->toolsettings->transform_flag & SCE_XFORM_AXIS_ALIGN) ||
      !together_static(C, ob))
  {
    return 0;
  }
  bool selected = false;
  for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
    if ((base.flag & BASE_SELECTED) && BASE_VISIBLE(CTX_wm_view3d(C), &base)) {
      if (base.object != ob) {
        return 0;
      }
      selected = true;
    }
  }
  return selected ? ob->id.session_uid : 0;
}

Object *ED_view3d_axismeld_live_object(bContext *C)
{
  View3D *view = CTX_wm_view3d(C);
  if (!view || !view->runtime.axismeld_view_cache || view->localvd ||
      !axismeld_view_context_poll(C) || !screen_maya_layout(CTX_wm_window(C)))
  {
    return nullptr;
  }
  ViewCache *cache = live_cache(C);
  if (!cache || !cache->live_object || cache->live_quad_only) {
    return nullptr;
  }
  ViewLayer *layer = CTX_data_view_layer(C);
  BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), layer);
  for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
    if (base.object->id.session_uid != cache->live_object) {
      continue;
    }
    if (live_surface(view, &base) && base.object->data->session_uid == cache->live_mesh) {
      return (base.flag & BASE_SELECTED) ? nullptr : base.object;
    }
    break;
  }
  /* Unavailable is distinct from unregistered. Only explicit clear or scene change forgets it. */
  return nullptr;
}

ed::transform::AxisMeldSnapKey ed::transform::axismeld_view_snap_target(bContext *C)
{
  const View3D *view = C ? CTX_wm_view3d(C) : nullptr;
  if (!view || !view->runtime.axismeld_snap_target || !CTX_wm_window(C) ||
      !CTX_wm_region(C) || CTX_wm_region(C)->regiontype != RGN_TYPE_WINDOW ||
      !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") ||
      !screen_maya_view_interface(CTX_wm_window(C)))
  {
    return AxisMeldSnapKey::None;
  }
  switch (view->runtime.axismeld_snap_target) {
    case V3D_AXIS_SNAP_GRID:
      return AxisMeldSnapKey::Grid;
    case V3D_AXIS_SNAP_CURVE:
      return AxisMeldSnapKey::Curve;
    case V3D_AXIS_SNAP_VERTEX:
      return AxisMeldSnapKey::Vertex;
    default:
      return AxisMeldSnapKey::None;
  }
}

unsigned int ED_view3d_axismeld_live_target(bContext *C)
{
  const Object *target = ED_view3d_axismeld_live_object(C);
  return target ? target->id.session_uid : 0;
}

static bool live_clear_poll(bContext *C)
{
  return axismeld_view_context_poll(C) && screen_maya_layout(CTX_wm_window(C)) && live_cache(C);
}

/* Keep this independent from live_surface(): the latter also guards transform tools. */
static bool quad_reference_candidate(bContext *C, const Base *base)
{
  if (!base || !BASE_VISIBLE(CTX_wm_view3d(C), base)) {
    return false;
  }
  const Object *ob = base->object;
  return ob->type == OB_MESH && ob->data && ob->mode == OB_MODE_OBJECT &&
         !(ob->transflag & OB_DUPLI) && !(ob->visibility_flag & OB_HIDE_SURFACE_PICK) &&
         ob->dt != OB_BOUNDBOX && !ED_view3d_axismeld_camera_hidden(C, ob);
}

static bool quad_reference_surface(bContext *C, Object *ob, const bool validate)
{
  Object *edit = CTX_data_edit_object(C);
  if (edit && (edit == ob || edit->data == ob->data)) {
    return false;
  }
  const Depsgraph *graph = CTX_data_depsgraph_pointer(C);
  if (!graph || DEG_get_input_scene(graph) != CTX_data_scene(C) ||
      DEG_get_input_view_layer(graph) != CTX_data_view_layer(C))
  {
    return false;
  }
  const Object *eval = DEG_get_evaluated(graph, ob);
  if (!eval || !DEG_is_evaluated(eval) || DEG_get_original(eval) != ob ||
      eval->type != OB_MESH || !eval->data || eval->dt == OB_BOUNDBOX ||
      (eval->visibility_flag & OB_HIDE_SURFACE_PICK) ||
      !(BKE_object_visibility(eval, DAG_EVAL_VIEWPORT) & OB_VISIBLE_SELF) ||
      bke::object_has_geometry_set_instances(*eval) ||
      (ED_view3d_axismeld_bounds_active(CTX_wm_view3d(C), graph) &&
       ED_view3d_axismeld_bounds_candidate(*eval)))
  {
    return false;
  }
  const Mesh *mesh = BKE_object_get_evaluated_mesh(eval);
  if (!mesh || !mesh->faces_num) {
    return false;
  }
  if (validate && edit) {
    bool feedback = false;
    DEG_foreach_ancestor_ID(graph, &ob->id, [&](ID *id) {
      if (id == &edit->id || id == edit->data) {
        feedback = true;
      }
    });
    if (feedback) {
      return false;
    }
  }
  return true;
}

/* A second selected object changes the whole operation to a Move group. Never admit a
 * drawing-only mesh or copy the separate Quad Draw list into the transform filter. */
static bool live_selection(bContext *C, std::vector<LiveReferenceEntry> &group)
{
  View3D *view = CTX_wm_view3d(C);
  if (!view || view->localvd || CTX_data_mode_enum(C) != CTX_MODE_OBJECT) {
    return false;
  }
  ViewLayer *layer = CTX_data_view_layer(C);
  BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), layer);
  const Base *active = BKE_view_layer_active_base_get(layer);
  if (!active || !(active->flag & BASE_SELECTED) ||
      (!live_surface(view, active) && !quad_reference_candidate(C, active)))
  {
    return false;
  }

  const Span<Base *> bases = layer->object_bases_array();
  int64_t active_index = -1;
  for (const int64_t i : bases.index_range()) {
    const Base *base = bases[i];
    if (base == active) {
      active_index = i;
      continue;
    }
    if (!(base->flag & BASE_SELECTED) || !BASE_VISIBLE(view, base)) {
      continue;
    }
    if (int(group.size()) >= AxisMeldMoveTargets::capacity - 1 || !live_surface(view, base) ||
        !quad_reference_candidate(C, base))
    {
      return false;
    }
    const Object &ob = *base->object;
    group.push_back({{ob.id.session_uid, ob.data->session_uid}, i});
  }
  if (!group.empty()) {
    if (active_index < 0 || !live_surface(view, active) || !quad_reference_candidate(C, active)) {
      return false;
    }
    const Object &ob = *active->object;
    group.insert(group.begin(), LiveReferenceEntry{{ob.id.session_uid, ob.data->session_uid}, active_index});
  }
  return true;
}

static bool live_poll(bContext *C)
{
  if (!axismeld_view_context_poll(C) || !screen_maya_layout(CTX_wm_window(C))) {
    return false;
  }
  std::vector<LiveReferenceEntry> group;
  return live_cache(C) || live_selection(C, group);
}

Object *ED_view3d_axismeld_live_reference(bContext *C, const bool candidate)
{
  const View3D *view = CTX_wm_view3d(C);
  Scene *scene = CTX_data_scene(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  if (!view || view->localvd || !scene || !layer || !CTX_wm_window(C) ||
      !axismeld_view_context_poll(C) || !screen_maya_layout(CTX_wm_window(C)))
  {
    return nullptr;
  }

  /* Registration candidates may also be read-only Quad Draw references. */
  const auto *cache = static_cast<const ViewCache *>(view->runtime.axismeld_view_cache);
  if (!cache || !cache->live_object) {
    std::vector<LiveReferenceEntry> group;
    if (!candidate || (cache && !cache->live_move_group.empty()) ||
        !live_selection(C, group) || !group.empty())
    {
      return nullptr;
    }
    return BKE_view_layer_active_object_get(layer);
  }
  if (candidate || cache->live_quad_only || cache->scene_uid != scene->id.session_uid) {
    return nullptr;
  }

  BKE_view_layer_synced_ensure(*CTX_data_main(C), scene, layer);
  for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
    Object *ob = base.object;
    if (ob->id.session_uid == cache->live_object) {
      return live_surface(view, &base) && ob->data->session_uid == cache->live_mesh ? ob : nullptr;
    }
  }
  return nullptr;
}

static void live_set(bContext *C, ViewCache &cache, const Object &ob, const bool quad_only)
{
  const LiveIdentity key{ob.id.session_uid, ob.data->session_uid};
  cache.live_move_group.clear();
  cache.live_object = key[0];
  cache.live_mesh = key[1];
  cache.live_quad_only = quad_only;
  const Span<Base *> bases = CTX_data_view_layer(C)->object_bases_array();
  cache.live_base_index = -1;
  for (const int64_t i : bases.index_range()) {
    if (bases[i]->object == &ob) {
      cache.live_base_index = i;
      break;
    }
  }
  ED_area_tag_redraw(CTX_wm_area(C));
  if (quad_only) {
    return;
  }

  auto &history = cache.live_history;
  auto it = std::find(history.begin(), history.end(), key);
  if (it == history.end()) {
    --it;
  }
  std::move_backward(history.begin(), it, it + 1);
  history.front() = key;
}

static ViewCache *live_history_cache(bContext *C)
{
  View3D *view = CTX_wm_view3d(C);
  const Scene *scene = CTX_data_scene(C);
  if (!view || view->localvd || !scene || !CTX_data_view_layer(C) || !CTX_wm_window(C) ||
      !axismeld_view_context_poll(C) || !screen_maya_layout(CTX_wm_window(C)))
  {
    return nullptr;
  }
  auto *cache = static_cast<ViewCache *>(view->runtime.axismeld_view_cache);
  return cache && cache->scene_uid == scene->id.session_uid ? cache : nullptr;
}

static bool live_matches(const LiveIdentity &key, const Object &ob)
{
  return ob.id.session_uid == key[0] && ob.type == OB_MESH && ob.data &&
         ob.data->session_uid == key[1];
}

bool ED_view3d_axismeld_quad_reference_active(bContext *C)
{
  const ViewCache *cache = live_history_cache(C);
  return cache && cache->live_object;
}

bool ED_view3d_axismeld_quad_reference_only(bContext *C)
{
  const ViewCache *cache = live_history_cache(C);
  return cache && cache->live_object && cache->live_quad_only;
}

Object *ED_view3d_axismeld_quad_reference(bContext *C, const bool validate)
{
  ViewCache *cache = live_history_cache(C);
  if (!cache || !cache->live_object) {
    return nullptr;
  }
  ViewLayer *layer = CTX_data_view_layer(C);
  BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), layer);
  const Span<Base *> bases = layer->object_bases_array();
  const LiveIdentity key{cache->live_object, cache->live_mesh};
  const int64_t index = cache->live_base_index;
  const Base *base = index >= 0 && index < bases.size() ? bases[index] : nullptr;
  if (!base || !live_matches(key, *base->object)) {
    /* A layer change can reorder the bases. Never search the whole scene on mouse move. */
    if (!validate) {
      return nullptr;
    }
    base = nullptr;
    for (const int64_t i : bases.index_range()) {
      if (live_matches(key, *bases[i]->object)) {
        cache->live_base_index = i;
        base = bases[i];
        break;
      }
    }
  }
  if (!quad_reference_candidate(C, base) || !quad_reference_surface(C, base->object, validate)) {
    return nullptr;
  }
  return base->object;
}

/* The toolbar and sidebar may query this from non-window regions. Do not require
 * a RegionView3D, nor accept another SpaceView3D from the same window. */
static bool quad_list_context(bContext *C)
{
  const ScrArea *area = CTX_wm_area(C);
  const wmWindow *win = CTX_wm_window(C);
  return area && area->spacetype == SPACE_VIEW3D && CTX_wm_view3d(C) && win && CTX_data_scene(C) &&
         CTX_data_view_layer(C) && CTX_data_main(C) &&
         STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") && screen_maya_layout(win) &&
         ELEM(CTX_data_mode_enum(C), CTX_MODE_OBJECT, CTX_MODE_EDIT_MESH);
}

static QuadReferences *quad_list(bContext *C)
{
  if (!quad_list_context(C)) {
    return nullptr;
  }
  auto *cache = static_cast<ViewCache *>(CTX_wm_view3d(C)->runtime.axismeld_view_cache);
  return cache && cache->scene_uid == CTX_data_scene(C)->id.session_uid ? &cache->quad_references :
                                                                          nullptr;
}

static Span<Base *> quad_bases(bContext *C)
{
  ViewLayer *layer = CTX_data_view_layer(C);
  BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), layer);
  return layer->object_bases_array();
}

static const Base *quad_base(const Span<Base *> bases,
                             LiveReferenceEntry &entry,
                             const bool relocate)
{
  const int64_t index = entry.base_index;
  if (index >= 0 && index < bases.size() && live_matches(entry.key, *bases[index]->object)) {
    return bases[index];
  }
  /* The hover path must not scan the entire view layer after a reorder. */
  if (relocate) {
    for (const int64_t i : bases.index_range()) {
      if (live_matches(entry.key, *bases[i]->object)) {
        entry.base_index = i;
        return bases[i];
      }
    }
  }
  return nullptr;
}

static const char *quad_unavailable(bContext *C, const Base *base, const bool validate)
{
  if (!base) {
    return "MISSING";
  }
  if (CTX_wm_view3d(C)->localvd) {
    return "UNAVAILABLE";
  }
  const Object *edit = CTX_data_edit_object(C);
  if (base->object->mode != OB_MODE_OBJECT || (edit && edit->data == base->object->data)) {
    return "EDIT";
  }
  if (!quad_reference_candidate(C, base)) {
    return "HIDDEN";
  }
  return quad_reference_surface(C, base->object, validate) ? nullptr : "UNAVAILABLE";
}

int ED_view3d_axismeld_quad_reference_count(bContext *C)
{
  const QuadReferences *list = quad_list(C);
  return list ? int(list->entries.size()) : 0;
}

Object *ED_view3d_axismeld_quad_reference_at(bContext *C, const int slot, const bool validate)
{
  QuadReferences *list = quad_list(C);
  if (!list || slot < 0 || slot >= int(list->entries.size())) {
    return nullptr;
  }
  const Base *base = quad_base(quad_bases(C), list->entries[slot], validate);
  return quad_unavailable(C, base, validate) ? nullptr : base->object;
}

static void quad_append_label(std::string &rows, const char *name)
{
  /* Keep arbitrary UTF-8 labels intact, including spaces. Exclude all splitlines separators. */
  const size_t len = strlen(name);
  for (size_t i = 0; i < len;) {
    const size_t start = i;
    const unsigned int ch = BLI_str_utf8_as_unicode_step_safe(name, len, &i);
    if (ch < 32 || (ch >= 127 && ch < 160) || ELEM(ch, 0x2028, 0x2029)) {
      rows += ' ';
    }
    else {
      rows.append(name + start, i - start);
    }
  }
}

int ED_view3d_axismeld_live_move_count(bContext *C)
{
  const ViewCache *cache = live_history_cache(C);
  return cache ? int(cache->live_move_group.size()) : 0;
}

/* Reuse the checked index hint from the drawing list. Unlike a drawing reference, all members
 * must still be independent, static and outside the transform. Do not use a partial set. */
AxisMeldMoveStatus ED_view3d_axismeld_live_move_targets(bContext *C,
                                                       AxisMeldMoveTargets &r_targets)
{
  ViewCache *cache = live_history_cache(C);
  if (!cache || cache->live_move_group.empty()) {
    return AxisMeldMoveStatus::Inactive;
  }
  const Span<Base *> bases = quad_bases(C);
  bool valid = true;
  for (LiveReferenceEntry &entry : cache->live_move_group) {
    const Base *base = quad_base(bases, entry, true);
    if (base && (base->flag & BASE_SELECTED) && BASE_VISIBLE(CTX_wm_view3d(C), base)) {
      return AxisMeldMoveStatus::Selected;
    }
    if (!live_surface(CTX_wm_view3d(C), base) || quad_unavailable(C, base, false)) {
      valid = false;
    }
  }
  if (!valid) {
    return AxisMeldMoveStatus::Unavailable;
  }
  r_targets.count = int(cache->live_move_group.size());
  for (int i = 0; i < r_targets.count; i++) {
    r_targets.ids[i] = cache->live_move_group[i].key;
  }
  std::sort(r_targets.ids.begin(), r_targets.ids.begin() + r_targets.count);
  return AxisMeldMoveStatus::Ready;
}

std::string ED_view3d_axismeld_live_move_members(bContext *C, const bool candidate)
{
  if (!axismeld_view_context_poll(C) || !screen_maya_layout(CTX_wm_window(C))) {
    return {};
  }
  ViewCache *cache = live_cache(C);
  std::vector<LiveReferenceEntry> selection;
  if (candidate) {
    if (cache || !live_selection(C, selection) || selection.empty()) {
      return {};
    }
  }
  else if (!cache || cache->live_move_group.empty()) {
    return {};
  }
  auto &entries = candidate ? selection : cache->live_move_group;
  const Span<Base *> bases = quad_bases(C);
  std::string rows;
  for (LiveReferenceEntry &entry : entries) {
    const Base *base = quad_base(bases, entry, true);
    rows += std::to_string(entry.key[0]) + " " + std::to_string(entry.key[1]) + " ";
    if (live_surface(CTX_wm_view3d(C), base) && !quad_unavailable(C, base, false)) {
      quad_append_label(rows, base->object->id.name + 2);
    }
    rows += "\n";
  }
  return rows;
}

std::string ED_view3d_axismeld_quad_references(bContext *C,
                                               const bool validate,
                                               const bool history)
{
  QuadReferences *list = quad_list(C);
  if (!list) {
    return {};
  }
  auto &items = history ? list->recent : list->entries;
  const Span<Base *> bases = quad_bases(C);
  std::string rows;
  int slot = history ? 1 : 0;
  for (LiveReferenceEntry &entry : items) {
    const Base *base = quad_base(bases, entry, true);
    const char *reason = quad_unavailable(C, base, validate);
    rows += std::to_string(slot++) + " " + std::to_string(int(entry.key[0])) + " " +
            std::to_string(int(entry.key[1])) + " " + (reason ? reason : "OK") + " ";
    if (base) {
      quad_append_label(rows, base->object->id.name + 2);
    }
    rows += '\n';
  }
  return rows;
}

/* Stage updates, including the recent order. Invalid batches leave both lists untouched. */
static int quad_stage(bContext *C,
                      QuadReferences &list,
                      const LiveReferenceEntry &entry,
                      const Base *base)
{
  const auto matches = [&](const LiveReferenceEntry &item) { return item.key == entry.key; };
  if (std::any_of(list.entries.begin(), list.entries.end(), matches)) {
    return 0;
  }
  if (int(list.entries.size()) >= quad_reference_limit || quad_unavailable(C, base, true)) {
    return -1;
  }
  list.entries.push_back(entry);
  auto &recent = list.recent;
  std::erase_if(recent, matches);
  recent.insert(recent.begin(), entry);
  if (int(recent.size()) > live_history_limit) {
    recent.pop_back();
  }
  return 1;
}

static void quad_commit(bContext *C, QuadReferences &&next)
{
  /* cache_ensure may rebuild the cache after a layout change. No prior pointer survives it. */
  auto &cache = cache_ensure(C, CTX_wm_view3d(C), CTX_wm_area(C));
  cache.quad_references = std::move(next);
  ED_area_tag_redraw(CTX_wm_area(C));
}

bool ED_view3d_axismeld_quad_reference_add(bContext *C, const int object_uid, const int mesh_uid)
{
  if (!object_uid || !mesh_uid || !quad_list_context(C)) {
    return false;
  }
  const QuadReferences *list = quad_list(C);
  QuadReferences next = list ? *list : QuadReferences{};
  LiveReferenceEntry entry{{uint32_t(object_uid), uint32_t(mesh_uid)}};
  const Base *base = quad_base(quad_bases(C), entry, true);
  if (quad_stage(C, next, entry, base) != 1) {
    return false;
  }
  quad_commit(C, std::move(next));
  return true;
}

int ED_view3d_axismeld_quad_references_add_selected(bContext *C)
{
  if (!quad_list_context(C) || CTX_wm_view3d(C)->localvd ||
      CTX_data_mode_enum(C) != CTX_MODE_OBJECT)
  {
    return -1;
  }
  const QuadReferences *list = quad_list(C);
  QuadReferences next = list ? *list : QuadReferences{};
  const Span<Base *> bases = quad_bases(C);
  int added = 0;
  for (const int64_t i : bases.index_range()) {
    const Base *base = bases[i];
    const Object *ob = base->object;
    if (!(base->flag & BASE_SELECTED) || ob->type != OB_MESH) {
      continue;
    }
    if (!ob->data) {
      return -1;
    }
    const LiveReferenceEntry entry{{ob->id.session_uid, ob->data->session_uid}, i};
    const int result = quad_stage(C, next, entry, base);
    if (result < 0) {
      return -1;
    }
    added += result;
  }
  if (added) {
    quad_commit(C, std::move(next));
  }
  return added;
}

bool ED_view3d_axismeld_quad_reference_remove(bContext *C,
                                              const int slot,
                                              const int object_uid,
                                              const int mesh_uid)
{
  QuadReferences *list = quad_list(C);
  if (!list || slot < 0 || slot >= int(list->entries.size()) ||
      list->entries[slot].key != LiveIdentity{uint32_t(object_uid), uint32_t(mesh_uid)})
  {
    return false;
  }
  list->entries.erase(list->entries.begin() + slot);
  ED_area_tag_redraw(CTX_wm_area(C));
  return true;
}

bool ED_view3d_axismeld_quad_references_clear(bContext *C)
{
  QuadReferences *list = quad_list(C);
  if (!list || list->entries.empty()) {
    return false;
  }
  list->entries.clear();
  ED_area_tag_redraw(CTX_wm_area(C));
  return true;
}

bool ED_view3d_axismeld_quad_restore(bContext *C,
                                     const int slot,
                                     const int object_uid,
                                     const int mesh_uid)
{
  const QuadReferences *list = quad_list(C);
  if (!list || slot < 1 || slot > int(list->recent.size()) ||
      list->recent[slot - 1].key != LiveIdentity{uint32_t(object_uid), uint32_t(mesh_uid)})
  {
    return false;
  }
  return ED_view3d_axismeld_quad_reference_add(C, object_uid, mesh_uid);
}

std::string ED_view3d_axismeld_live_history(bContext *C)
{
  const ViewCache *cache = live_history_cache(C);
  if (!cache || (!cache->live_object && !cache->live_history.front()[0])) {
    return {};
  }
  const View3D *view = CTX_wm_view3d(C);
  const bool can_restore = CTX_data_mode_enum(C) == CTX_MODE_OBJECT;
  const LiveIdentity current{cache->live_object, cache->live_mesh};
  const auto &history = cache->live_history;
  const Object *registered = nullptr;
  std::array<const Object *, live_history_limit> eligible{};
  ViewLayer *layer = CTX_data_view_layer(C);
  BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), layer);
  for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
    const Object &ob = *base.object;
    if (live_matches(current, ob)) {
      if (cache->live_quad_only ? quad_reference_candidate(C, &base) : live_surface(view, &base)) {
        registered = &ob;
      }
      continue;
    }
    if (!can_restore || ob.type != OB_MESH || !ob.data || (base.flag & BASE_SELECTED)) {
      continue;
    }
    const LiveIdentity key{ob.id.session_uid, ob.data->session_uid};
    const auto it = std::find(history.begin(), history.end(), key);
    if (it != history.end() && live_surface(view, &base)) {
      eligible[it - history.begin()] = &ob;
    }
  }

  /* Slot zero is the current registration. An empty name keeps stale targets clearable.
   * Numeric fields are private click tokens. The final field is display text only. */
  std::string result;
  auto append = [&](const int slot, const LiveIdentity &key, const Object *ob) {
    std::string name = ob ? ob->id.name + 2 : "";
    std::replace(name.begin(), name.end(), '\n', ' ');
    std::replace(name.begin(), name.end(), '\r', ' ');
    result += std::to_string(slot) + " " + std::to_string(int(key[0])) + " " +
              std::to_string(int(key[1])) + " " + name + "\n";
  };
  if (current[0]) {
    append(0, current, registered);
  }
  for (int i = 0; i < int(history.size()); i++) {
    if (eligible[i]) {
      append(i + 1, history[i], eligible[i]);
    }
  }
  return result;
}

bool ED_view3d_axismeld_live_restore(bContext *C,
                                    const int slot,
                                    const int object_uid,
                                    const int mesh_uid)
{
  ViewCache *cache = live_history_cache(C);
  if (!cache || CTX_data_mode_enum(C) != CTX_MODE_OBJECT || slot < 1 ||
      slot > int(cache->live_history.size()))
  {
    return false;
  }
  const LiveIdentity key = cache->live_history[slot - 1];
  if (!key[0] || key[0] != uint32_t(object_uid) || key[1] != uint32_t(mesh_uid) ||
      key == LiveIdentity{cache->live_object, cache->live_mesh})
  {
    return false;
  }
  ViewLayer *layer = CTX_data_view_layer(C);
  BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), layer);
  for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
    if (live_matches(key, *base.object) && !(base.flag & BASE_SELECTED) &&
        live_surface(CTX_wm_view3d(C), &base))
    {
      live_set(C, *cache, *base.object, false);
      return true;
    }
  }
  return false;
}

static wmOperatorStatus live_clear_exec(bContext *C, wmOperator *op)
{
  ViewCache *cache = live_cache(C);
  if (!cache) {
    return OPERATOR_CANCELLED;
  }
  const bool quad_only = cache->live_quad_only;
  cache->live_move_group.clear();
  cache->live_object = cache->live_mesh = 0;
  cache->live_quad_only = false;
  cache->live_base_index = -1;
  ED_area_tag_redraw(CTX_wm_area(C));
  if (quad_only) {
    BKE_report(op->reports, RPT_INFO, "Quad Draw reference cleared");
  }
  else {
    BKE_report(op->reports, RPT_INFO, "Move snap target cleared");
  }
  return OPERATOR_FINISHED;
}

static wmOperatorStatus live_exec(bContext *C, wmOperator *op)
{
  if (live_cache(C)) {
    return live_clear_exec(C, op);
  }
  std::vector<LiveReferenceEntry> group;
  if (!axismeld_view_context_poll(C) || !screen_maya_layout(CTX_wm_window(C)) ||
      !live_selection(C, group))
  {
    return OPERATOR_CANCELLED;
  }
  if (!group.empty()) {
    const Span<Base *> bases = quad_bases(C);
    for (const LiveReferenceEntry &entry : group) {
      if (!quad_reference_surface(C, bases[entry.base_index]->object, true)) {
        BKE_report(op->reports, RPT_WARNING, "A selected mesh has no visible snap surface");
        return OPERATOR_CANCELLED;
      }
    }
    auto &cache = cache_ensure(C, CTX_wm_view3d(C), CTX_wm_area(C));
    cache.live_move_group = std::move(group);
    ED_area_tag_redraw(CTX_wm_area(C));
    BKE_report(op->reports, RPT_INFO, "Move surfaces set. Select another object to move");
    return OPERATOR_FINISHED;
  }
  const Base *base = BKE_view_layer_active_base_get(CTX_data_view_layer(C));
  const bool quad_only = !live_surface(CTX_wm_view3d(C), base);
  if (quad_only && !quad_reference_surface(C, base->object, true)) {
    BKE_report(op->reports, RPT_WARNING, "No visible evaluated mesh for Quad Draw");
    return OPERATOR_CANCELLED;
  }
  auto &cache = cache_ensure(C, CTX_wm_view3d(C), CTX_wm_area(C));
  live_set(C, cache, *base->object, quad_only);
  if (quad_only) {
    BKE_report(op->reports, RPT_INFO, "Quad Draw reference only. Click again to clear");
    return OPERATOR_FINISHED;
  }
  BKE_report(op->reports, RPT_INFO, "Live surface for Quad Draw and move snapping. Click again to clear");
  return OPERATOR_FINISHED;
}

void VIEW3D_OT_axismeld_live(wmOperatorType *ot)
{
  ot->name = "Make Live";
  ot->description =
      "Select up to 32 static meshes for Move, or one mesh for Quad Draw. Click again to clear";
  ot->idname = "VIEW3D_OT_axismeld_live";
  ot->poll = live_poll;
  ot->exec = live_exec;
}

/* Expose the checked state via poll without a DNA property or a second menu item. */
void VIEW3D_OT_axismeld_live_clear(wmOperatorType *ot)
{
  ot->name = "Clear Live Surface";
  ot->idname = "VIEW3D_OT_axismeld_live_clear";
  ot->flag = OPTYPE_INTERNAL;
  ot->poll = live_clear_poll;
  ot->exec = live_clear_exec;
}

static bool view_operator_poll(bContext *C)
{
  return STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") && CTX_wm_area(C) &&
         CTX_wm_area(C)->spacetype == SPACE_VIEW3D && CTX_wm_region(C) &&
         CTX_wm_region(C)->regiontype == RGN_TYPE_WINDOW && CTX_wm_region_view3d(C) &&
         ELEM(CTX_data_mode_enum(C),
              CTX_MODE_OBJECT,
              CTX_MODE_EDIT_MESH,
              CTX_MODE_EDIT_ARMATURE,
              CTX_MODE_POSE);
}

const Set<unsigned int> *axismeld_selection_handles(const bContext *C)
{
  const View3D *view = CTX_wm_view3d(C);
  const auto *cache = view ? static_cast<const ViewCache *>(view->runtime.axismeld_view_cache) :
                             nullptr;
  if (!cache || cache->selection_handles.is_empty() ||
      cache->scene_uid != CTX_data_scene(C)->id.session_uid)
  {
    return nullptr;
  }
  return &cache->selection_handles;
}

static bool selection_handles_poll(bContext *C)
{
  return view_operator_poll(C) && CTX_data_mode_enum(C) == CTX_MODE_OBJECT &&
         CTX_wm_window(C) && screen_maya_layout(CTX_wm_window(C));
}

std::shared_ptr<const Set<unsigned int>> ED_view3d_axismeld_object_colors(const View3D *view,
                                                                        const Scene *scene)
{
  if (!view || !scene || !BLI_thread_is_main()) {
    return nullptr;
  }
  const auto *cache = static_cast<const ViewCache *>(view->runtime.axismeld_view_cache);
  if (!cache || cache->scene_uid != scene->id.session_uid ||
      cache->object_color_generation != targets_generation)
  {
    return nullptr;
  }
  return cache->object_colors;
}

void axismeld_object_colors_remap(View3D *view, const bke::id::IDRemapper &mappings)
{
  auto *cache = static_cast<ViewCache *>(view->runtime.axismeld_view_cache);
  if (!cache || !cache->object_colors) {
    return;
  }
  std::shared_ptr<Set<unsigned int>> next;
  mappings.iter([&](ID *old_id, ID *new_id) {
    if (old_id != new_id && GS(old_id->name) == ID_OB &&
        cache->object_colors->contains(old_id->session_uid))
    {
      if (!next) {
        next = std::make_shared<Set<unsigned int>>(*cache->object_colors);
      }
      next->remove(old_id->session_uid);
    }
  });
  if (next) {
    cache->object_colors = next->is_empty() ? nullptr : std::move(next);
  }
}

static bool object_color_preview_poll(bContext *C)
{
  const View3D *view = CTX_wm_view3d(C);
  return view && selection_handles_poll(C) && view->shading.type == OB_SOLID &&
         view->shading.color_type == V3D_SHADING_MATERIAL_COLOR && !view->localvd &&
         !ED_view3d_axismeld_bounds_requested(view) &&
         (!(view->flag2 & V3D_SHOW_VIEWER) || view->viewer_path.path.is_empty());
}

static bool restore_material_color_poll(bContext *C)
{
  return object_color_preview_poll(C) &&
         ED_view3d_axismeld_object_colors(CTX_wm_view3d(C), CTX_data_scene(C));
}

template<bool Restore>
static wmOperatorStatus object_color_preview_exec(bContext *C, wmOperator *op)
{
  View3D *view = CTX_wm_view3d(C);
  Scene *scene = CTX_data_scene(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  if (!BKE_view_layer_synced_ensure(*CTX_data_main(C), scene, layer)) {
    return OPERATOR_CANCELLED;
  }
  const auto previous = ED_view3d_axismeld_object_colors(view, scene);
  const bool clear_all = Restore && RNA_boolean_get(op->ptr, "clear_all");
  auto next = std::make_shared<Set<unsigned int>>();
  if (previous && !clear_all) {
    *next = *previous;
  }
  bool changed = clear_all && previous;
  for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
    if (!BASE_SELECTED(view, &base)) {
      continue;
    }
    if (clear_all) {
      return OPERATOR_CANCELLED;
    }
    const Object *ob = base.object;
    if (ob->type != OB_MESH) {
      continue;
    }
    if (ob->mode != OB_MODE_OBJECT || !ob->id.session_uid || !BASE_SELECTABLE(view, &base) ||
        ED_view3d_axismeld_camera_hidden(C, ob) || (!Restore && ob->dt < OB_SOLID))
    {
      BKE_report(op->reports, RPT_WARNING, "Select visible, selectable solid meshes");
      return OPERATOR_CANCELLED;
    }
    changed |= Restore ? next->remove(ob->id.session_uid) : next->add(ob->id.session_uid);
  }
  if (!changed) {
    return OPERATOR_CANCELLED;
  }
  auto *cache = static_cast<ViewCache *>(view->runtime.axismeld_view_cache);
  if (!cache || cache->scene_uid != scene->id.session_uid) {
    cache = &cache_ensure(C, view, CTX_wm_area(C));
  }
  cache->object_color_generation = targets_generation;
  cache->object_colors = next->is_empty() ? nullptr : std::move(next);
  ED_area_tag_redraw(CTX_wm_area(C));
  return OPERATOR_FINISHED;
}

void VIEW3D_OT_axismeld_object_color_preview(wmOperatorType *ot)
{
  ot->idname = "VIEW3D_OT_axismeld_object_color_preview";
  ot->name = "Preview Object Color on Selected Meshes";
  ot->description = "Use object RGB in place of material RGB in this Solid view only";
  ot->poll = object_color_preview_poll;
  ot->exec = object_color_preview_exec<false>;
  ot->flag = OPTYPE_INTERNAL;
}

void VIEW3D_OT_axismeld_restore_material_color(wmOperatorType *ot)
{
  ot->idname = "VIEW3D_OT_axismeld_restore_material_color";
  ot->name = "Restore Material Color";
  ot->description = "Restore material colors on selected meshes or explicitly clear all previews "
                    "in this view with nothing selected";
  ot->poll = restore_material_color_poll;
  ot->exec = object_color_preview_exec<true>;
  ot->flag = OPTYPE_INTERNAL;
  PropertyRNA *prop = RNA_def_boolean(
      ot->srna, "clear_all", false, "Restore All Material Colors in This View", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}

static wmOperatorStatus selection_handles_exec(bContext *C, wmOperator *op)
{
  View3D *view = CTX_wm_view3d(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  if (!BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), layer)) {
    return OPERATOR_CANCELLED;
  }
  Set<unsigned int> selected;
  for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
    if (BASE_SELECTED(view, &base)) {
      if (!BASE_SELECTABLE(view, &base) || base.object->mode != OB_MODE_OBJECT ||
          !base.object->id.session_uid)
      {
        BKE_report(op->reports, RPT_WARNING, "Select only visible selectable objects");
        return OPERATOR_CANCELLED;
      }
      selected.add(base.object->id.session_uid);
      if (selected.size() > AXISMELD_HANDLE_LIMIT) {
        BKE_report(op->reports, RPT_WARNING, "Selection handles are limited to 128 objects per view");
        return OPERATOR_CANCELLED;
      }
    }
  }

  /* Only allocate a new cache for an empty view. Do not reset other view state on layout changes. */
  auto *cache = static_cast<ViewCache *>(view->runtime.axismeld_view_cache);
  if (cache && cache->scene_uid != CTX_data_scene(C)->id.session_uid) {
    return OPERATOR_CANCELLED;
  }
  if (selected.is_empty()) {
    if (!cache || cache->selection_handles.is_empty()) {
      BKE_report(op->reports, RPT_INFO, "Select objects to display their selection handles");
      return OPERATOR_CANCELLED;
    }
    cache->selection_handles.clear();
  }
  else {
    if (!cache) {
      cache = &cache_ensure(C, view, CTX_wm_area(C));
    }
    auto &handles = cache->selection_handles;
    int added = 0;
    for (const unsigned int uid : selected) {
      added += int(!handles.contains(uid));
    }
    if (handles.size() + added > AXISMELD_HANDLE_LIMIT) {
      BKE_report(op->reports, RPT_WARNING, "Clear selection handles with no selection before adding more");
      return OPERATOR_CANCELLED;
    }
    for (const unsigned int uid : selected) {
      if (added) {
        handles.add(uid);
      }
      else {
        handles.remove(uid);
      }
    }
    if (added) {
      BKE_report(op->reports, RPT_INFO, "Use Select with overlays on to pick the crosses");
    }
  }
  ED_area_tag_redraw(CTX_wm_area(C));
  return OPERATOR_FINISHED;
}

void VIEW3D_OT_axismeld_selection_handles(wmOperatorType *ot)
{
  ot->name = "Toggle Selection Handles";
  ot->description = "Toggle pickable crosses for selected objects in this view, or clear all with no selection";
  ot->idname = "VIEW3D_OT_axismeld_selection_handles";
  ot->poll = selection_handles_poll;
  ot->exec = selection_handles_exec;
  ot->flag = OPTYPE_INTERNAL;
}

bool axismeld_view_context_poll(bContext *C)
{
  return view_operator_poll(C) &&
         ELEM(CTX_data_mode_enum(C), CTX_MODE_OBJECT, CTX_MODE_EDIT_MESH);
}

static bool navigation_supported(const View3D &v3d, const RegionView3D &rv)
{
  return ELEM(rv.persp, RV3D_PERSP, RV3D_ORTHO) && !v3d.localvd && !rv.localvd &&
         !v3d.ob_center && !v3d.ob_center_cursor && !(v3d.flag2 & V3D_LOCK_CAMERA) &&
         !(v3d.flag & (V3D_XR_SESSION_MIRROR | V3D_XR_SESSION_SURFACE)) &&
         !(v3d.runtime.flag & V3D_RUNTIME_XR_SESSION_ROOT) && !rv.runtime_viewlock &&
         (!rv.viewlock ||
          (rv.viewlock == RV3D_LOCK_ROTATION && RV3D_VIEW_IS_AXIS(rv.view) &&
           rv.persp == RV3D_ORTHO));
}

static NavigationHistory *navigation_history(const bContext *C,
                                             const ARegion &region,
                                             const bool create)
{
  View3D *v3d = CTX_wm_view3d(C);
  if (v3d->runtime.axismeld_history_disabled || v3d->runtime.axismeld_history_stale) {
    return nullptr;
  }
  ScrArea *area = CTX_wm_area(C);
  auto *cache = static_cast<ViewCache *>(v3d->runtime.axismeld_view_cache);
  if (!cache || cache->scene_uid != CTX_data_scene(C)->id.session_uid) {
    if (!create) {
      return nullptr;
    }
    cache = &cache_ensure(C, v3d, area);
  }
  /* Do not allocate a topology signature on redraw. A region must still occupy its
   * own slot. Native splits copy no runtime data, quad changes invalidate the slots. */
  size_t slot = 0;
  for (const ARegion &r : area->regionbase) {
    if (r.regiontype == RGN_TYPE_WINDOW) {
      if (&r == &region) {
        return slot < cache->history.size() ? &cache->history[slot] : nullptr;
      }
      slot++;
    }
  }
  return nullptr;
}

static void navigation_record(const bContext *C, const ARegion &region, const bool axis_action)
{
  View3D *v3d = CTX_wm_view3d(C);
  discard_stale_navigation(*v3d, static_cast<ViewCache *>(v3d->runtime.axismeld_view_cache));
  if (v3d->runtime.axismeld_history_disabled) {
    return;
  }
  const auto &rv = *static_cast<const RegionView3D *>(region.regiondata);
  if (rv.sms || rv.smooth_timer || (rv.rflag & RV3D_NAVIGATING)) {
    return;
  }
  const bool valid = navigation_supported(*v3d, rv);
  if (NavigationHistory *history = navigation_history(C, region, valid)) {
    if (valid) {
      history->record(region, NavigationPose(rv), axis_action);
    }
    else if (!history->poses.empty()) {
      *history = {};
    }
  }
}

void axismeld_view_history_draw(const bContext *C, const ARegion *region)
{
  if (STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") && region->regiondata) {
    navigation_record(C, *region, false);
  }
}

template<bool Forward> static bool view_step_poll(bContext *C)
{
  if (!axismeld_view_context_poll(C)) {
    return false;
  }
  const ARegion &region = *CTX_wm_region(C);
  const RegionView3D &rv = *CTX_wm_region_view3d(C);
  if (rv.sms || rv.smooth_timer || (rv.rflag & RV3D_NAVIGATING) ||
      !navigation_supported(*CTX_wm_view3d(C), rv))
  {
    return false;
  }
  const NavigationHistory *history = navigation_history(C, region, false);
  return history && history->can_step(region, NavigationPose(rv), Forward);
}

template<bool Forward> static wmOperatorStatus view_step_exec(bContext *C, wmOperator * /*op*/)
{
  if (!view_step_poll<Forward>(C)) {
    return OPERATOR_CANCELLED;
  }
  ARegion *region = CTX_wm_region(C);
  RegionView3D &rv = *CTX_wm_region_view3d(C);
  NavigationHistory &history = *navigation_history(C, *region, false);
  history.record(*region, NavigationPose(rv), false);
  history.cursor = Forward ? history.cursor + 1 : history.cursor - 1;
  history.poses[history.cursor].apply(rv);
  ED_region_tag_redraw(region);
  return OPERATOR_FINISHED;
}

static bool view_along_axis_poll(bContext *C)
{
  if (!axismeld_view_context_poll(C)) {
    return false;
  }
  const RegionView3D &rv = *CTX_wm_region_view3d(C);
  return !rv.viewlock && !rv.sms && !rv.smooth_timer &&
         !(rv.rflag & (RV3D_NAVIGATING | RV3D_CLIPPING)) &&
         navigation_supported(*CTX_wm_view3d(C), rv) && window_regions(CTX_wm_area(C)).size() == 1;
}

static bool view_home_poll(bContext *C)
{
  return view_along_axis_poll(C) && CTX_wm_region_view3d(C)->persp == RV3D_PERSP;
}

static wmOperatorStatus view_home_exec(bContext *C, wmOperator * /*op*/)
{
  if (!view_home_poll(C)) {
    return OPERATOR_CANCELLED;
  }
  ARegion &region = *CTX_wm_region(C);
  RegionView3D &rv = *CTX_wm_region_view3d(C);
  NavigationPose home(rv);
  /* Match the initial Z-up view in workspace_edit.cc and workspace_axismeld.cc.
   * A pane's last perspective and its lens are not a saved home camera. */
  home.quat = float4(0.800103f, -0.461940f, 0.191342f, 0.331414f);
  home.ofs = float3(0.0f);
  home.dist = 18.0f;
  home.view = RV3D_VIEW_USER;
  home.roll = RV3D_VIEW_AXIS_ROLL_0;
  if (home == NavigationPose(rv)) {
    return OPERATOR_FINISHED;
  }
  navigation_record(C, region, false);
  home.apply(rv);
  navigation_record(C, region, false);
  ED_region_tag_redraw(&region);
  return OPERATOR_FINISHED;
}

void VIEW3D_OT_axismeld_view_home(wmOperatorType *ot)
{
  ot->name = "Default View";
  ot->description = "Restore the initial AxisMeld perspective without changing the lens";
  ot->idname = "VIEW3D_OT_axismeld_view_home";
  ot->poll = view_home_poll;
  ot->exec = view_home_exec;
  ot->flag = OPTYPE_INTERNAL;
}

static wmOperatorStatus view_along_axis_exec(bContext *C, wmOperator *op)
{
  ARegion *region = CTX_wm_region(C);
  RegionView3D &rv = *CTX_wm_region_view3d(C);
  NavigationPose next(rv);
  next.view = RV3D_VIEW_USER;
  next.roll = RV3D_VIEW_AXIS_ROLL_0;
  const auto axis = eRegionView3D_View(RNA_enum_get(op->ptr, "axis"));
  if (!ED_view3d_quat_from_axis_view(axis, next.roll, next.quat)) {
    return OPERATOR_CANCELLED;
  }
  navigation_record(C, *region, false);
  next.apply(rv);
  navigation_record(C, *region, false);
  ED_region_tag_redraw(region);
  return OPERATOR_FINISHED;
}

void VIEW3D_OT_axismeld_view_along_axis(wmOperatorType *ot)
{
  /* Signed sight vector, not the position of the eye. Do not force orthographic projection. */
  static const EnumPropertyItem axes[] = {
      {RV3D_VIEW_LEFT, "POS_X", 0, "X", ""},
      {RV3D_VIEW_FRONT, "POS_Y", 0, "Y", ""},
      {RV3D_VIEW_BOTTOM, "POS_Z", 0, "Z", ""},
      {RV3D_VIEW_RIGHT, "NEG_X", 0, "-X", ""},
      {RV3D_VIEW_BACK, "NEG_Y", 0, "-Y", ""},
      {RV3D_VIEW_TOP, "NEG_Z", 0, "-Z", ""},
      {0, nullptr, 0, nullptr, nullptr},
  };
  ot->name = "View Along Axis";
  ot->idname = "VIEW3D_OT_axismeld_view_along_axis";
  ot->poll = view_along_axis_poll;
  ot->exec = view_along_axis_exec;
  ot->flag = OPTYPE_INTERNAL;
  RNA_def_enum(ot->srna, "axis", axes, RV3D_VIEW_LEFT, "Axis", "World viewing direction");
}

static bool look_at_selection_poll(bContext *C)
{
  if (!axismeld_view_context_poll(C)) {
    return false;
  }
  const RegionView3D &rv = *CTX_wm_region_view3d(C);
  return rv.persp == RV3D_PERSP && !rv.sms && !rv.smooth_timer &&
         !(rv.rflag & (RV3D_NAVIGATING | RV3D_CLIPPING)) &&
         navigation_supported(*CTX_wm_view3d(C), rv) && window_regions(CTX_wm_area(C)).size() == 1;
}

static wmOperatorStatus look_at_selection_exec(bContext *C, wmOperator * /*op*/)
{
  ARegion *region = CTX_wm_region(C);
  const View3D *v3d = CTX_wm_view3d(C);
  RegionView3D &rv = *CTX_wm_region_view3d(C);
  bool zoom;
  const auto bounds = view3d_calc_minmax_selected(
      CTX_data_ensure_evaluated_depsgraph(C), CTX_wm_area(C), region, false, false, &zoom);
  if (!bounds) {
    return OPERATOR_CANCELLED;
  }

  /* The view matrix may still be from the preceding draw. Use the live pose instead. */
  float world[4][4];
  ED_view3d_to_m4(world, rv.ofs, rv.viewquat, rv.dist, 0.0f);
  float3 direction = bounds->center();
  sub_v3_v3(direction, world[3]);
  const float dist = normalize_v3(direction);
  if (!(dist > v3d->clip_start && dist < v3d->clip_end)) {
    return OPERATOR_CANCELLED;
  }
  mul_qt_v3(rv.viewquat, direction);
  if (!is_finite_v3(direction)) {
    return OPERATOR_CANCELLED;
  }
  float delta[4];
  const float forward[3] = {0, 0, -1};
  rotation_between_vecs_to_quat(delta, direction, forward);
  NavigationPose next(rv);
  mul_qt_qtqt(next.quat, delta, rv.viewquat);
  normalize_qt(next.quat);
  next.view = RV3D_VIEW_USER;
  next.roll = RV3D_VIEW_AXIS_ROLL_0;
  /* Move the orbit pivot to target depth along the new sight line without moving the eye. */
  next.dist = dist;
  float offset[4][4];
  ED_view3d_to_m4(offset, float3(0.0f), next.quat, dist, 0.0f);
  sub_v3_v3v3(next.ofs, offset[3], world[3]);
  if (!is_finite_v3(next.ofs) || !is_finite_v4(next.quat)) {
    return OPERATOR_CANCELLED;
  }
  navigation_record(C, *region, false);
  next.apply(rv);
  navigation_record(C, *region, false);
  ED_region_tag_redraw(region);
  return OPERATOR_FINISHED;
}

void VIEW3D_OT_axismeld_look_at_selection(wmOperatorType *ot)
{
  ot->name = "Look at Selection";
  ot->idname = "VIEW3D_OT_axismeld_look_at_selection";
  ot->poll = look_at_selection_poll;
  ot->exec = look_at_selection_exec;
  ot->flag = OPTYPE_INTERNAL;
}

static bool align_to_face_poll(bContext *C)
{
  Object *ob = CTX_data_edit_object(C);
  if (!ob || ob->type != OB_MESH || ob != CTX_data_active_object(C) ||
      !axismeld_view_context_poll(C) || !ob->modifiers.is_empty() || id_cast<Mesh *>(ob->data)->key)
  {
    return false;
  }
  const View3D *v3d = CTX_wm_view3d(C);
  const RegionView3D &rv = *CTX_wm_region_view3d(C);
  if (!navigation_supported(*v3d, rv) || rv.viewlock || rv.sms || rv.smooth_timer ||
      (rv.rflag & (RV3D_NAVIGATING | RV3D_CLIPPING)) || window_regions(CTX_wm_area(C)).size() != 1)
  {
    return false;
  }
  const BMesh *bm = BKE_editmesh_bmesh_get(ob);
  if (!bm || bm->selectmode != SCE_SELECT_FACE || bm->totfacesel != 1 ||
      (!bm->selected.is_empty() && bm->selected.last()->htype != BM_FACE))
  {
    return false;
  }
  ViewLayer *layer = CTX_data_view_layer(C);
  BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), layer);
  const Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode(
      *CTX_data_main(C), CTX_data_scene(C), layer, nullptr);
  const Base *base = BKE_view_layer_base_find(layer, ob);
  return objects.size() == 1 && objects.first() == ob && base && BASE_VISIBLE(v3d, base);
}

static wmOperatorStatus align_to_face_exec(bContext *C, wmOperator * /*op*/)
{
  if (!align_to_face_poll(C)) {
    return OPERATOR_CANCELLED;
  }
  Object *ob = CTX_data_edit_object(C);
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  const BMFace *face = BM_mesh_active_face_get(bm, true, true);
  BMEditSelection active;
  if (!face || BM_elem_flag_test(face, BM_ELEM_HIDDEN) ||
      (BM_select_history_active_get(bm, &active) &&
       (active.htype != BM_FACE || reinterpret_cast<const BMFace *>(active.ele) != face)))
  {
    return OPERATOR_CANCELLED;
  }

  /* Validate the visible side independently of a stale edit normal, a singular transform
   * or the identity fallback in ED_getTransformOrientationMatrix. */
  float normal[3], linear[3][3], inverse[3][3];
  copy_m3_m4(linear, ob->object_to_world().ptr());
  if (!is_finite_v3(face->no) || !invert_m3_m3(inverse, linear) ||
      !(BM_face_calc_normal(face, normal) > 0.0f) ||
      !(dot_v3v3(normal, face->no) > 0.99999f))
  {
    return OPERATOR_CANCELLED;
  }
  transpose_m3(inverse);
  mul_m3_v3(inverse, normal);
  if (!(normalize_v3(normal) > 0.0f) || !is_finite_v3(normal)) {
    return OPERATOR_CANCELLED;
  }

  /* Same orientation as View Axis, TOP + Align Active. Keep the current projection and
   * distance and put the orbit pivot at the face, without invoking camera navigation. */
  const View3D *v3d = CTX_wm_view3d(C);
  RegionView3D &rv = *CTX_wm_region_view3d(C);
  float orientation[3][3];
  ed::transform::ED_getTransformOrientationMatrix(*CTX_data_main(C),
                                                 CTX_data_scene(C),
                                                 CTX_data_view_layer(C),
                                                 v3d,
                                                 ob,
                                                 ob,
                                                 V3D_AROUND_ACTIVE,
                                                 orientation);
  if (!(dot_v3v3(normal, orientation[2]) > 0.99999f) || !is_finite_v3(orientation[0]) ||
      !is_finite_v3(orientation[1]) || !(rv.dist > 0 && rv.dist < v3d->clip_end) ||
      (rv.persp == RV3D_PERSP && rv.dist <= v3d->clip_start))
  {
    return OPERATOR_CANCELLED;
  }
  NavigationPose next(rv);
  mat3_to_quat(next.quat, orientation);
  invert_qt_normalized(next.quat);
  BM_face_calc_center_median(face, next.ofs);
  mul_m4_v3(ob->object_to_world().ptr(), next.ofs);
  negate_v3(next.ofs);
  if (!is_finite_v3(next.ofs) || !is_finite_v4(next.quat)) {
    return OPERATOR_CANCELLED;
  }
  next.view = RV3D_VIEW_USER;
  next.roll = RV3D_VIEW_AXIS_ROLL_0;
  ARegion *region = CTX_wm_region(C);
  navigation_record(C, *region, false);
  next.apply(rv);
  navigation_record(C, *region, false);
  ED_region_tag_redraw(region);
  return OPERATOR_FINISHED;
}

void VIEW3D_OT_axismeld_align_to_face(wmOperatorType *ot)
{
  ot->name = "Align Camera To Polygon";
  ot->idname = "VIEW3D_OT_axismeld_align_to_face";
  ot->poll = align_to_face_poll;
  ot->exec = align_to_face_exec;
  ot->flag = OPTYPE_INTERNAL;
}

void VIEW3D_OT_axismeld_view_back(wmOperatorType *ot)
{
  ot->name = "Undo View Change";
  ot->idname = "VIEW3D_OT_axismeld_view_back";
  ot->poll = view_step_poll<false>;
  ot->exec = view_step_exec<false>;
  ot->flag = OPTYPE_INTERNAL;
}

/* Active editors, hidden editor histories and exact screen rectangles. UI-only identity,
 * never dereference captured addresses. Every original View3D runtime must also survive. */
static std::vector<uintptr_t> pane_layout(const bScreen *screen)
{
  std::vector<uintptr_t> result;
  for (const ScrArea &area : screen->areabase) {
    result.insert(result.end(), {uintptr_t(&area), uintptr_t(area.spacetype),
                                 uintptr_t(area.v1->vec.x), uintptr_t(area.v1->vec.y),
                                 uintptr_t(area.v3->vec.x), uintptr_t(area.v3->vec.y)});
    for (const SpaceLink &space : area.spacedata) {
      result.push_back(uintptr_t(&space));
    }
    result.push_back(0);
  }
  return result;
}

static bool free_pane(ScrArea *area)
{
  const View3D *view = area->spacedata.first_as<View3D>();
  const auto regions = window_regions(area);
  if (!view || regions.size() != 1 || regions.front() != BKE_area_find_region_type(area, RGN_TYPE_WINDOW) ||
      view->shading.type == OB_RENDER ||
      (view->flag & V3D_LOCAL_COLLECTIONS))
  {
    return false;
  }
  const auto &rv = *static_cast<const RegionView3D *>(regions[0]->regiondata);
  return !rv.sms && !rv.smooth_timer && !(rv.rflag & RV3D_NAVIGATING) &&
         navigation_supported(*view, rv);
}

static bool panel_source(bContext *C)
{
  return axismeld_view_context_poll(C) && CTX_data_mode_enum(C) == CTX_MODE_OBJECT &&
         screen_maya_panel_ready(C, nullptr) && free_pane(CTX_wm_area(C)) &&
         CTX_wm_view3d(C) == CTX_wm_area(C)->spacedata.first_as<View3D>() &&
         CTX_wm_region(C) == BKE_area_find_region_type(CTX_wm_area(C), RGN_TYPE_WINDOW);
}

static bool detach_poll(bContext *C)
{
  if (!panel_source(C)) {
    return false;
  }
  const auto *cache = static_cast<ViewCache *>(CTX_wm_view3d(C)->runtime.axismeld_view_cache);
  /* Closing the child manually releases its half of the shared identity. */
  return !cache || cache->detached.use_count() < 2;
}

static wmOperatorStatus detach_exec(bContext *C, wmOperator * /*op*/)
{
  if (!detach_poll(C)) {
    return OPERATOR_CANCELLED;
  }
  ScrArea *source = CTX_wm_area(C);
  PanePose pose;
  pose.capture(source);
  wmWindow *child = screen_maya_float_panel(C);
  if (!child) {
    return OPERATOR_CANCELLED;
  }
  bScreen *screen = WM_window_get_active_screen(child);
  ScrArea *target = screen->areabase.first();
  pose.apply(source);
  auto pair = std::make_shared<DetachedPanel>(DetachedPanel{
      CTX_wm_window(C)->winid, child->winid, CTX_wm_workspace(C)->id.session_uid,
      CTX_wm_screen(C)->id.session_uid, screen->id.session_uid, uintptr_t(source), uintptr_t(target)});
  for (ScrArea *area : {source, target}) {
    cache_ensure(C, area->spacedata.first_as<View3D>(), area).detached = pair;
  }
  return OPERATOR_FINISHED;
}

bool screen_maya_panel_pair(wmWindow *owner, ScrArea *area, wmWindow *child, ScrArea *floating)
{
  if (!owner || !child || child->parent != owner || !area || !floating ||
      area->spacedata.is_empty() || floating->spacedata.is_empty() ||
      area->spacetype != SPACE_VIEW3D || floating->spacetype != SPACE_VIEW3D ||
      !screen_maya_layout(owner) || (!child->workspace_hook || !WM_window_get_active_screen(child)) ||
      WM_window_get_active_workspace(owner) != WM_window_get_active_workspace(child) ||
      WM_window_get_active_scene(owner) != WM_window_get_active_scene(child))
  {
    return false;
  }
  const auto *left = static_cast<ViewCache *>(
      area->spacedata.first_as<View3D>()->runtime.axismeld_view_cache);
  const auto *right = static_cast<ViewCache *>(
      floating->spacedata.first_as<View3D>()->runtime.axismeld_view_cache);
  if (!left || !right || !left->detached || left->detached != right->detached) {
    return false;
  }
  const DetachedPanel &pair = *left->detached;
  return pair.owner == owner->winid && pair.child == child->winid &&
         pair.workspace == WM_window_get_active_workspace(owner)->id.session_uid &&
         pair.screen == WM_window_get_active_screen(owner)->id.session_uid &&
         pair.floating == WM_window_get_active_screen(child)->id.session_uid &&
         pair.source == uintptr_t(area) && pair.target == uintptr_t(floating) &&
         left->scene_uid == WM_window_get_active_scene(owner)->id.session_uid &&
         left->scene_uid == right->scene_uid && left->topology == topology(area) &&
         right->topology == topology(floating);
}

static wmWindow *return_target(bContext *C)
{
  if (!panel_source(C)) {
    return nullptr;
  }
  wmWindow *owner = CTX_wm_window(C);
  for (wmWindow &child : CTX_wm_manager(C)->windows) {
    if (child.parent != owner || !screen_maya_panel_ready(C, &child)) {
      continue;
    }
    ScrArea *floating = WM_window_get_active_screen(&child)->areabase.first();
    if (screen_maya_panel_pair(owner, CTX_wm_area(C), &child, floating) && free_pane(floating)) {
      return &child;
    }
  }
  return nullptr;
}

static bool panel_return_poll(bContext *C)
{
  wmWindow *child = CTX_wm_window(C);
  wmWindow *owner = child ? child->parent : nullptr;
  if (!owner) {
    return return_target(C) != nullptr;
  }
  if (!axismeld_view_context_poll(C) || CTX_data_mode_enum(C) != CTX_MODE_OBJECT ||
      !screen_maya_layout(owner) ||
      (!child->workspace_hook || !WM_window_get_active_screen(child)) || !WM_window_get_active_screen(child)->areabase.is_single())
  {
    return false;
  }
  for (ScrArea &area : WM_window_get_active_screen(owner)->areabase) {
    if (screen_maya_panel_pair(owner, &area, child, CTX_wm_area(C))) {
      return free_pane(&area) && free_pane(CTX_wm_area(C));
    }
  }
  return false;
}

void VIEW3D_OT_axismeld_detach_panel(wmOperatorType *ot)
{
  ot->name = "Tear Off Panel";
  ot->idname = "VIEW3D_OT_axismeld_detach_panel";
  ot->description = "Move this view to a window. Dock it back from either panel";
  ot->poll = detach_poll;
  ot->exec = detach_exec;
  ot->flag = OPTYPE_INTERNAL;
}

void VIEW3D_OT_axismeld_return_panel(wmOperatorType *ot)
{
  ot->name = "Dock Panel Back";
  ot->idname = "VIEW3D_OT_axismeld_return_panel";
  ot->description = "Replace this temporary view with the detached panel and close its window";
  ot->poll = panel_return_poll;
  ot->exec = [](bContext *C, wmOperator *) -> wmOperatorStatus {
    wmWindow *child = return_target(C);
    if (!child || !screen_maya_return_panel(C, child)) {
      return OPERATOR_CANCELLED;
    }
    auto *cache = static_cast<ViewCache *>(
        CTX_wm_area(C)->spacedata.first_as<View3D>()->runtime.axismeld_view_cache);
    if (cache) {
      cache->detached.reset();
    }
    return OPERATOR_FINISHED;
  };
  ot->flag = OPTYPE_INTERNAL;
}

enum class PaneAction {
  Side, Stack, Top, Bottom, Left, Right, Restore, Next, Shader, ShaderOutliner, Graph, GraphOutliner,
  ShaderRender, Relationships,
};

static bool north_pending(bContext *C)
{
  if (!axismeld_view_context_poll(C)) {
    return false;
  }
  const auto *cache = static_cast<const ViewCache *>(CTX_wm_view3d(C)->runtime.axismeld_view_cache);
  return cache && cache->arrangement && cache->arrangement->split.north_editor;
}

static bool north_has_pixels(const RenderResult *result)
{
  if (!result || result->rectx <= 0 || result->recty <= 0) {
    return false;
  }
  for (const RenderView &view : result->views) {
    if (view.ibuf) {
      return true;
    }
  }
  for (const RenderLayer &layer : result->layers) {
    for (const RenderPass &pass : layer.passes) {
      if (pass.ibuf) {
        return true;
      }
    }
  }
  return false;
}

/* Match the viewer's active slot without creating an image or initializing its views. */
static Image *north_result(bContext *C)
{
  if (G.is_rendering) {
    return nullptr;
  }
  Image *image = reinterpret_cast<Image *>(
      BKE_libblock_find_name(CTX_data_main(C), ID_IM, "Render Result"));
  if (!image || image->id.lib || image->source != IMA_SRC_VIEWER || image->type != IMA_TYPE_R_RESULT) {
    return nullptr;
  }
  if (image->rr) {
    return north_has_pixels(image->rr) ? image : nullptr;
  }
  if (image->render_slot != image->last_render_slot) {
    const RenderSlot *slot = BKE_image_get_renderslot(image, image->render_slot);
    return slot && north_has_pixels(slot->render) ? image : nullptr;
  }
  Render *render = RE_GetSceneRender(CTX_data_scene(C));
  if (!render) {
    return nullptr;
  }
  const bool ready = north_has_pixels(RE_AcquireResultRead(render));
  RE_ReleaseResult(render);
  return ready ? image : nullptr;
}

static int north_extra(const MayaPaneSplit split)
{
  return split.north_render_uid ? SPACE_IMAGE : SPACE_OUTLINER;
}

static bool north_source(bContext *C, const MayaPaneSplit split)
{
  if (CTX_wm_region_view3d(C)->persp != RV3D_PERSP) {
    return false;
  }
  /* Never repurpose a previous editor with private settings copied from the user. */
  for (const SpaceLink &sl : CTX_wm_area(C)->spacedata) {
    if (sl.spacetype == split.north_editor || (split.three && sl.spacetype == north_extra(split))) {
      return false;
    }
  }
  if (split.north_editor == SPACE_NODE) {
    Object *object = CTX_data_active_object(C);
    return object && object->actcol > 0 && BKE_object_material_get(object, object->actcol);
  }
  return ELEM(split.north_editor, SPACE_GRAPH, SPACE_OUTLINER);
}

static bool north_page(const ScrArea &area, const int expected, const unsigned int result_uid = 0)
{
  if (area.spacetype != expected || area.butspacetype || area.spacedata.is_empty()) {
    return false;
  }
  if (expected == SPACE_IMAGE) {
    const SpaceImage *page = area.spacedata.first_as<SpaceImage>();
    return page->mode == SI_MODE_VIEW && !page->pin && page->image &&
           page->image->id.session_uid == result_uid && page->image->source == IMA_SRC_VIEWER &&
           page->image->type == IMA_TYPE_R_RESULT;
  }
  if (expected == SPACE_NODE) {
    const SpaceNode *node = area.spacedata.first_as<SpaceNode>();
    return STREQ(node->tree_idname, "ShaderNodeTree") && node->shaderfrom == SNODE_SHADER_OBJECT &&
           !(node->flag & SNODE_PIN) && node->treepath.first() == node->treepath.last();
  }
  if (expected == SPACE_GRAPH) {
    return area.spacedata.first_as<SpaceGraph>()->mode == SIPO_MODE_ANIMATION;
  }
  return expected == SPACE_OUTLINER &&
         area.spacedata.first_as<SpaceOutliner>()->outlinevis == SO_VIEW_LAYER;
}

/* Header capability only. Do not use a filter preset as proof of ownership: normal
 * Outliners and other North layouts may display the same collections. */
static bool north_membership_poll(bContext *C)
{
  const ScrArea *page = CTX_wm_area(C);
  const wmWindow *win = CTX_wm_window(C);
  const bScreen *screen = CTX_wm_screen(C);
  if (!page || !north_page(*page, SPACE_OUTLINER) || !win || !screen || !screen_maya_layout(win)) {
    return false;
  }
  const ScrArea *source = nullptr;
  for (const ScrArea &area : screen->areabase) {
    if (area.spacetype == SPACE_VIEW3D) {
      if (source || area.butspacetype || area.spacedata.is_empty()) {
        return false;
      }
      source = &area;
    }
  }
  if (!source) {
    return false;
  }
  const View3D *view = source->spacedata.first_as<View3D>();
  const auto *cache = static_cast<const ViewCache *>(view->runtime.axismeld_view_cache);
  if (!cache || !cache->arrangement || cache->scene_uid != CTX_data_scene(C)->id.session_uid) {
    return false;
  }
  const PaneArrangement &saved = *cache->arrangement;
  return saved.split.north_editor == SPACE_OUTLINER && !saved.split.three &&
         saved.copy == uintptr_t(page) && saved.original == uintptr_t(source) &&
         saved.window == win->winid && saved.workspace == CTX_wm_workspace(C)->id.session_uid &&
         saved.screen == screen->id.session_uid && cache->topology == topology(source) &&
         saved.layout == pane_layout(screen);
}

static void north_editor_set(bContext *C,
                             ScrArea *area,
                             const int editor,
                             const unsigned int result_uid = 0)
{
  ScrArea *owner = CTX_wm_area(C);
  ARegion *region = CTX_wm_region(C);
  CTX_wm_area_set(C, area);
  CTX_wm_region_set(C, nullptr);
  area->butspacetype_subtype = editor == SPACE_NODE ?
                                  rna_node_tree_idname_to_enum("ShaderNodeTree") :
                                  0;
  ED_area_newspace(C, area, editor, false);
  if (editor == SPACE_IMAGE && area->spacetype == SPACE_IMAGE && !area->spacedata.is_empty()) {
    SpaceImage *page = area->spacedata.first_as<SpaceImage>();
    Image *image = north_result(C);
    if (image && image->id.session_uid == result_uid) {
      /* A newly split page only. Do not run render.view_show or take over another area. */
      page->mode = SI_MODE_VIEW;
      page->image = image;
      ED_area_tag_redraw(area);
    }
  }
  CTX_wm_area_set(C, owner);
  CTX_wm_region_set(C, region);
}

static bool pane_change(bContext *C, const PaneAction action, const bool execute)
{
  if (!axismeld_view_context_poll(C) || CTX_data_mode_enum(C) != CTX_MODE_OBJECT) {
    return false;
  }
  ScrArea *area = CTX_wm_area(C);
  bScreen *screen = CTX_wm_screen(C);
  if (!free_pane(area)) {
    return false;
  }
  View3D *view = CTX_wm_view3d(C);
  const int window = CTX_wm_window(C)->winid;
  const unsigned int workspace = CTX_wm_workspace(C)->id.session_uid;
  ScrArea *copy = nullptr;
  ScrArea *extra = nullptr;
  if (action == PaneAction::Restore) {
    auto *first = static_cast<ViewCache *>(view->runtime.axismeld_view_cache);
    if (!first || !first->arrangement || first->scene_uid != CTX_data_scene(C)->id.session_uid ||
        first->topology != topology(area))
    {
      return false;
    }
    const PaneArrangement &saved = *first->arrangement;
    if (saved.original != uintptr_t(area) || saved.window != window || saved.workspace != workspace ||
        saved.screen != screen->id.session_uid || saved.layout != pane_layout(screen))
    {
      return false;
    }
    if (saved.split.north_editor) {
      /* The full layout, including every SpaceLink identity and order, already matched.
       * Recover the two authorized editor roles from live areas, never from cached pointers. */
      for (ScrArea &a : screen->areabase) {
        if (uintptr_t(&a) == saved.copy) {
          copy = &a;
        }
        if (uintptr_t(&a) == saved.extra) {
          extra = &a;
        }
      }
      if (!copy || !north_page(*copy, saved.split.north_editor) ||
          (extra && !north_page(*extra, north_extra(saved.split), saved.split.north_render_uid)))
      {
        return false;
      }
    }
    else {
      for (ScrArea &a : screen->areabase) {
        if (&a == area || a.spacetype != SPACE_VIEW3D) {
          continue;
        }
        if (!free_pane(&a)) {
          return false;
        }
        const View3D *peer = a.spacedata.first_as<View3D>();
        const auto *cache = static_cast<const ViewCache *>(peer->runtime.axismeld_view_cache);
        if (!cache || cache->arrangement != first->arrangement || cache->scene_uid != first->scene_uid ||
            cache->topology != topology(&a))
        {
          return false;
        }
        if (uintptr_t(&a) == saved.copy) {
          copy = &a;
        }
        else if (uintptr_t(&a) == saved.extra) {
          extra = &a;
        }
        else {
          return false;
        }
      }
    }
    if (!copy || saved.split.three != (extra != nullptr)) {
      return false;
    }
    if (!execute) {
      return screen_maya_restore_panes(C, copy, extra, saved.split, false);
    }
    auto next = std::make_shared<PaneForward>();
    next->workspace = workspace;
    next->screen = screen->id.session_uid;
    next->window = window;
    next->original = uintptr_t(area);
    next->split = saved.split;
    if (!saved.split.north_editor) {
      next->copy.capture(copy);
    }
    if (!saved.split.north_editor && extra) {
      next->extra.capture(extra);
    }
    if (!screen_maya_restore_panes(C, copy, extra, saved.split, true)) {
      return false;
    }
    next->layout = pane_layout(screen);
    first->arrangement.reset();
    first->forward = next;
    return true;
  }
  for (ScrArea &a : screen->areabase) {
    if (a.spacetype == SPACE_VIEW3D && &a != area) {
      return false;
    }
  }
  MayaPaneSplit split{ELEM(action, PaneAction::Side, PaneAction::Left, PaneAction::Right),
                      !ELEM(action, PaneAction::Side, PaneAction::Stack),
                      ELEM(action, PaneAction::Right, PaneAction::Top)};
  if (north_pending(C)) {
    return false;
  }
  if (action == PaneAction::Relationships) {
    split = {true, false, false, SPACE_OUTLINER};
  }
  if (ELEM(action, PaneAction::Shader, PaneAction::ShaderOutliner)) {
    split = {true, action == PaneAction::ShaderOutliner, false, SPACE_NODE};
  }
  if (ELEM(action, PaneAction::Graph, PaneAction::GraphOutliner)) {
    split = {false, action == PaneAction::GraphOutliner, false, SPACE_GRAPH};
  }
  std::shared_ptr<const PaneForward> next;
  if (action == PaneAction::Next) {
    const auto *cache = static_cast<const ViewCache *>(view->runtime.axismeld_view_cache);
    if (!cache || !cache->forward || cache->arrangement ||
        cache->scene_uid != CTX_data_scene(C)->id.session_uid || cache->topology != topology(area))
    {
      return false;
    }
    next = cache->forward;
    if (next->original != uintptr_t(area) || next->window != window ||
        next->workspace != workspace || next->screen != screen->id.session_uid ||
        next->layout != pane_layout(screen))
    {
      return false;
    }
    split = next->split;
  }
  if (action == PaneAction::ShaderRender || split.north_render_uid) {
    const Image *image = north_result(C);
    if (!image || (split.north_render_uid && split.north_render_uid != image->id.session_uid)) {
      return false;
    }
    split = {true, true, false, SPACE_NODE, image->id.session_uid};
  }
  if (split.north_editor && !north_source(C, split)) {
    return false;
  }
  if (!execute) {
    return screen_maya_can_split(C, split);
  }
  copy = screen_maya_split(C, split, extra);
  if (!copy) {
    return false;
  }
  if (split.north_editor) {
    north_editor_set(C, copy, split.north_editor);
    if (split.north_editor == SPACE_OUTLINER && north_page(*copy, SPACE_OUTLINER)) {
      /* Keep nested collections and direct members, not object parenting or object contents.
       * Choosing a collection must not clear the objects selected in the perspective pane. */
      SpaceOutliner *page = copy->spacedata.first_as<SpaceOutliner>();
      page->filter |= SO_FILTER_NO_CHILDREN | SO_FILTER_NO_OB_CONTENT;
      page->flag &= ~SO_SYNC_SELECT;
      ED_area_tag_redraw(copy);
    }
    if (extra) {
      north_editor_set(C, extra, north_extra(split), split.north_render_uid);
    }
    if (!north_page(*copy, split.north_editor) ||
        (extra && !north_page(*extra, north_extra(split), split.north_render_uid)))
    {
      north_editor_set(C, copy, SPACE_VIEW3D);
      if (extra) {
        north_editor_set(C, extra, SPACE_VIEW3D);
      }
      split.north_editor = 0;
      split.north_render_uid = 0;
      screen_maya_restore_panes(C, copy, extra, split, true);
      return false;
    }
  }
  else if (next) {
    next->copy.apply(copy);
    if (extra) {
      next->extra.apply(extra);
    }
  }
  auto saved = std::make_shared<PaneArrangement>(PaneArrangement{
      workspace, screen->id.session_uid, window, split, uintptr_t(area), uintptr_t(copy),
      uintptr_t(extra), pane_layout(screen)});
  for (ScrArea *pane : {area, copy, extra}) {
    if (pane && pane->spacetype == SPACE_VIEW3D) {
      ViewCache &cache = cache_ensure(C, pane->spacedata.first_as<View3D>(), pane);
      cache.forward.reset();
      cache.arrangement = saved;
    }
  }
  return true;
}

template<PaneAction Action> static void pane_operator(wmOperatorType *ot)
{
  ot->poll = [](bContext *C) { return pane_change(C, Action, false); };
  ot->exec = [](bContext *C, wmOperator *) -> wmOperatorStatus {
    return pane_change(C, Action, true) ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
  };
  ot->flag = OPTYPE_INTERNAL;
}

static bool solid_color_poll(bContext *C)
{
  return view_operator_poll(C) && CTX_wm_view3d(C)->shading.type == OB_SOLID;
}

static wmOperatorStatus solid_color_exec(bContext *C, wmOperator *op)
{
  if (!solid_color_poll(C)) {
    return OPERATOR_CANCELLED;
  }
  View3D *view = CTX_wm_view3d(C);
  eV3DShadingColorType &current = view->shading.color_type;
  const bool texture = RNA_boolean_get(op->ptr, "texture");
  if (texture && current == V3D_SHADING_SINGLE_COLOR) {
    return OPERATOR_CANCELLED;
  }
  ViewCache &cache = cache_ensure(C, view, CTX_wm_area(C));
  if (cache.last_color != current) {
    /* A native color choice, or the first use in a fresh pane, supersedes an old override. */
    cache.before_single = cache.before_texture = V3D_SHADING_MATERIAL_COLOR;
  }
  const auto target = texture ? V3D_SHADING_TEXTURE_COLOR : V3D_SHADING_SINGLE_COLOR;
  auto &previous = texture ? cache.before_texture : cache.before_single;
  if (current == target) {
    current = previous;
    previous = V3D_SHADING_MATERIAL_COLOR;
  }
  else {
    previous = current;
    current = target;
  }
  cache.last_color = current;
  WM_event_add_notifier(C, NC_SPACE | ND_SPACE_VIEW3D | NS_VIEW3D_SHADING, view);
  ED_area_tag_redraw(CTX_wm_area(C));
  return OPERATOR_FINISHED;
}

void VIEW3D_OT_axismeld_solid_color(wmOperatorType *ot)
{
  ot->name = "Toggle Solid Color Source";
  ot->idname = "VIEW3D_OT_axismeld_solid_color";
  ot->poll = solid_color_poll;
  ot->exec = solid_color_exec;
  ot->flag = OPTYPE_INTERNAL;
  PropertyRNA *prop = RNA_def_boolean(ot->srna, "texture", false, "Hardware Texturing", "");
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);
}

void VIEW3D_OT_axismeld_north_relationships(wmOperatorType *ot)
{
  ot->name = "Collection Membership and Perspective";
  ot->idname = "VIEW3D_OT_axismeld_north_relationships";
  pane_operator<PaneAction::Relationships>(ot);
}

void VIEW3D_OT_axismeld_north_membership(wmOperatorType *ot)
{
  ot->name = "Current North Collection Membership Panel";
  ot->idname = "VIEW3D_OT_axismeld_north_membership";
  ot->poll = north_membership_poll;
  ot->exec = [](bContext *, wmOperator *) -> wmOperatorStatus { return OPERATOR_CANCELLED; };
  ot->flag = OPTYPE_INTERNAL;
}

void VIEW3D_OT_axismeld_north_pending(wmOperatorType *ot)
{
  ot->name = "Current North Layout";
  ot->idname = "VIEW3D_OT_axismeld_north_pending";
  ot->poll = north_pending;
  ot->exec = [](bContext *, wmOperator *) -> wmOperatorStatus { return OPERATOR_CANCELLED; };
  ot->flag = OPTYPE_INTERNAL;
}

void VIEW3D_OT_axismeld_north_shader(wmOperatorType *ot)
{
  ot->name = "Material Shader and Perspective";
  ot->idname = "VIEW3D_OT_axismeld_north_shader";
  pane_operator<PaneAction::Shader>(ot);
}

void VIEW3D_OT_axismeld_north_shader_render(wmOperatorType *ot)
{
  ot->name = "Material Shader, Render Result and Perspective";
  ot->idname = "VIEW3D_OT_axismeld_north_shader_render";
  pane_operator<PaneAction::ShaderRender>(ot);
}

void VIEW3D_OT_axismeld_north_shader_outliner(wmOperatorType *ot)
{
  ot->name = "Material Shader, Outliner and Perspective";
  ot->idname = "VIEW3D_OT_axismeld_north_shader_outliner";
  pane_operator<PaneAction::ShaderOutliner>(ot);
}

void VIEW3D_OT_axismeld_north_graph(wmOperatorType *ot)
{
  ot->name = "Perspective and Graph Editor";
  ot->idname = "VIEW3D_OT_axismeld_north_graph";
  pane_operator<PaneAction::Graph>(ot);
}

void VIEW3D_OT_axismeld_north_graph_outliner(wmOperatorType *ot)
{
  ot->name = "Perspective, Graph Editor and Outliner";
  ot->idname = "VIEW3D_OT_axismeld_north_graph_outliner";
  pane_operator<PaneAction::GraphOutliner>(ot);
}

void VIEW3D_OT_axismeld_side_by_side(wmOperatorType *ot)
{
  ot->name = "Two Panes Side by Side";
  ot->idname = "VIEW3D_OT_axismeld_side_by_side";
  pane_operator<PaneAction::Side>(ot);
}

void VIEW3D_OT_axismeld_stacked(wmOperatorType *ot)
{
  ot->name = "Two Panes Stacked";
  ot->idname = "VIEW3D_OT_axismeld_stacked";
  pane_operator<PaneAction::Stack>(ot);
}

void VIEW3D_OT_axismeld_split_top(wmOperatorType *ot)
{
  ot->name = "Three Panes Split Top";
  ot->idname = "VIEW3D_OT_axismeld_split_top";
  pane_operator<PaneAction::Top>(ot);
}

void VIEW3D_OT_axismeld_split_bottom(wmOperatorType *ot)
{
  ot->name = "Three Panes Split Bottom";
  ot->idname = "VIEW3D_OT_axismeld_split_bottom";
  pane_operator<PaneAction::Bottom>(ot);
}

void VIEW3D_OT_axismeld_split_left(wmOperatorType *ot)
{
  ot->name = "Three Panes Split Left";
  ot->idname = "VIEW3D_OT_axismeld_split_left";
  pane_operator<PaneAction::Left>(ot);
}

void VIEW3D_OT_axismeld_split_right(wmOperatorType *ot)
{
  ot->name = "Three Panes Split Right";
  ot->idname = "VIEW3D_OT_axismeld_split_right";
  pane_operator<PaneAction::Right>(ot);
}

void VIEW3D_OT_axismeld_next_arrangement(wmOperatorType *ot)
{
  ot->name = "Next Arrangement";
  ot->idname = "VIEW3D_OT_axismeld_next_arrangement";
  pane_operator<PaneAction::Next>(ot);
}

void VIEW3D_OT_axismeld_previous_arrangement(wmOperatorType *ot)
{
  ot->name = "Previous Arrangement";
  ot->idname = "VIEW3D_OT_axismeld_previous_arrangement";
  pane_operator<PaneAction::Restore>(ot);
}

void VIEW3D_OT_axismeld_view_forward(wmOperatorType *ot)
{
  ot->name = "Redo View Change";
  ot->idname = "VIEW3D_OT_axismeld_view_forward";
  ot->poll = view_step_poll<true>;
  ot->exec = view_step_exec<true>;
  ot->flag = OPTYPE_INTERNAL;
}

bool axismeld_view_action(bContext *C, wmOperator *op, const HotboxAction action)
{
  if (action == HotboxAction::ToolSettings) {
    return view_operator_poll(C) && axismeld_tool_sidebar_toggle(C);
  }
  if (!axismeld_view_context_poll(C) || !supported(C, op, action)) {
    return false;
  }
  View3D *v3d = CTX_wm_view3d(C);
  ScrArea *area = CTX_wm_area(C);
  ARegion *region = CTX_wm_region(C);
  ViewCache &shared = cache_ensure(C, v3d, area);
  if (v3d->localvd && !shared.isolated) {
    shared.isolated = std::make_unique<IsolatedViews>();
  }
  ViewSlots &cache = v3d->localvd ? shared.isolated->views : shared.regular;
  if (action == HotboxAction::ToggleQuad) {
    return toggle_quad(C, shared, cache);
  }
  RegionView3D &rv = *CTX_wm_region_view3d(C);
  const bool leave_camera = rv.persp == RV3D_CAMOB;
  if (leave_camera) {
    v3d->flag2 &= ~V3D_LOCK_CAMERA;
  }
  ED_view3d_smooth_view_force_finish(C, v3d, region);
  if (leave_camera) {
    /* No camera pose or camera lock in free-view history. */
    rv.persp = RV3D_PERSP;
    rv.view = RV3D_VIEW_USER;
  }
  int index = cache.selected;
  const auto regions = window_regions(area);
  if (regions.size() == 4) {
    for (int i = 0; i < 4; i++) {
      if (regions[i] == region) {
        index = i;
      }
    }
  }
  ViewSlot &slot = cache.slots[index];
  slot.capture(rv, cache.initialized && regions.size() == 1);
  ViewPose next;
  next.capture(rv);
  copy_qt_qt(next.last_quat, rv.viewquat);
  next.last_view = rv.view;
  next.last_persp = rv.persp;
  next.last_roll = rv.view_axis_roll;
  if (action == HotboxAction::Perspective) {
    if (slot.has_perspective) {
      copy_qt_qt(next.quat, slot.perspective.quat);
      copy_v3_v3(next.ofs, slot.perspective.ofs);
      next.dist = slot.perspective.dist;
      next.roll = slot.perspective.roll;
    }
    next.persp = RV3D_PERSP;
    next.view = RV3D_VIEW_USER;
    next.lock &= ~RV3D_LOCK_ROTATION;
    next.runtime_lock &= ~RV3D_LOCK_ROTATION;
  }
  else if (ELEM(action, HotboxAction::Side, HotboxAction::Front, HotboxAction::Top)) {
    next.axis(action == HotboxAction::Side  ? RV3D_VIEW_RIGHT :
              action == HotboxAction::Front ? RV3D_VIEW_FRONT :
                                              RV3D_VIEW_TOP);
  }
  else if (ELEM(action, HotboxAction::Left, HotboxAction::Back, HotboxAction::Bottom)) {
    next.axis(action == HotboxAction::Left ? RV3D_VIEW_LEFT :
              action == HotboxAction::Back ? RV3D_VIEW_BACK :
                                             RV3D_VIEW_BOTTOM);
  }
  else {
    return false;
  }
  navigation_record(C, *region, false);
  next.apply(rv);
  navigation_record(C, *region, true);
  slot.capture(rv, cache.initialized && regions.size() == 1);
  refresh_quad_clipping(C, cache, false);
  if (leave_camera) {
    ED_area_tag_redraw(area);
  }
  else {
    ED_region_tag_redraw(region);
  }
  return true;
}

static wmOperatorStatus axismeld_view_exec(bContext *C, wmOperator *op)
{
  const HotboxAction action = HotboxAction(RNA_enum_get(op->ptr, "action"));
  if (action != HotboxAction::ToolSettings && !axismeld_view_context_poll(C)) {
    return OPERATOR_PASS_THROUGH;
  }
  return axismeld_view_action(C, op, action) ?
             OPERATOR_FINISHED :
             OPERATOR_CANCELLED;
}

void VIEW3D_OT_axismeld_view(wmOperatorType *ot)
{
  static const EnumPropertyItem actions[] = {
      {int(HotboxAction::ToolSettings), "TOOL_SETTINGS", 0, "Tool Settings", ""},
      {int(HotboxAction::ToggleQuad),
       "TOGGLE_QUAD",
       0,
       "Toggle Quad",
       "Maximize or restore this pane"},
      {int(HotboxAction::Perspective),
       "PERSPECTIVE",
       0,
       "Perspective",
       "Restore perspective view"},
      {int(HotboxAction::Side), "SIDE", 0, "Side", "View from the right"},
      {int(HotboxAction::Front), "FRONT", 0, "Front", "View from the front"},
      {int(HotboxAction::Top), "TOP", 0, "Top", "View from above"},
      {int(HotboxAction::Left), "LEFT", 0, "Left", "View from the left"},
      {int(HotboxAction::Back), "BACK", 0, "Back", "View from behind"},
      {int(HotboxAction::Bottom), "BOTTOM", 0, "Bottom", "View from below"},
      {0, nullptr, 0, nullptr, nullptr},
  };
  ot->name = "AxisMeld View";
  ot->idname = "VIEW3D_OT_axismeld_view";
  ot->description = "Change the initiating AxisMeld view without changing scene geometry";
  ot->poll = view_operator_poll;
  ot->exec = axismeld_view_exec;
  RNA_def_enum(
      ot->srna, "action", actions, int(HotboxAction::ToggleQuad), "Action", "View action");
}
}  // namespace blender
