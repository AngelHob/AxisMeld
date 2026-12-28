/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#include <cmath>
#include <cstddef>

#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_global.hh"
#include "BKE_idprop.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_library.hh"
#include "BKE_object_types.hh"
#include "BKE_paint.hh"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DEG_depsgraph.hh"
#include "ED_object.hh"
#include "ED_axismeld_isolate.hh"
#include "ED_mesh.hh"
#include "ED_mesh_axismeld_connect.hh"
#include "ED_outliner.hh"
#include "ED_undo.hh"
#include "ED_view3d.hh"
#include "BKE_report.hh"
#include "BKE_screen.hh"
#include "BKE_wm_runtime.hh"
#include "BLI_listbase.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_rotation_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_span.hh"
#include "BLI_time.hh"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_space_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"
#include "DNA_userdef_types.h"
#include "DNA_workspace_types.h"
#include "BLI_string.hh"
#include "BLI_serialize.hh"
#include <sstream>
#include "BLT_lang.hh"
#include "BLT_translation.hh"
#include "ED_screen.hh"
#include "ED_buttons.hh"
#include "ED_space_api.hh"
#include "RNA_access.hh"
#include "RNA_define.hh"
#include "UI_axismeld_dock.hh"
#include "UI_interface.hh"
#ifdef _WIN32
#  include "GHOST_IWindow.hh"
#endif
#include "GPU_framebuffer.hh"
#include "GPU_texture.hh"
#include "GPU_state.hh"
#include "UI_resources.hh"
#include "WM_api.hh"
#include "WM_tool_handoff.hh"
#include "WM_types.hh"
#include "WM_toolsystem.hh"
#include "view3d_axismeld.hh"
#include "view3d_axismeld_hotbox_internal.hh"
#include "view3d_axismeld_hotbox_drag.hh"
#include "view3d_axismeld_mesh_menus.hh"
#include "view3d_navigate.hh"
#include "wm_cursors.hh"
#include "wm_event_system.hh"
#include "wm_window.hh"
#include "AXM_context_modeling.hh"
#include "AXM_history_hold.hh"
#include <algorithm>
#include <bit>
#include <initializer_list>
#include <memory>
#include <unordered_set>
#include <unordered_map>

namespace blender {
namespace {
using namespace axismeld;
struct EditPreselection {
  unsigned int object_uid = 0, mesh_uid = 0;
  int domain = -1, index = -1;
  int topology[3] = {0, 0, 0};
  BMesh *mesh = nullptr;
  BMElem *element = nullptr;
};

struct RingMenuState {
  mesh_menu::State mesh;
  unsigned int workspace_uid = 0, object_uid = 0, mesh_uid = 0;
  int session = 0, mode = 0, cuts = 1;
  bool flipped = false, flow = false, auto_complete = true;
  float strength = 1.0f;
  bool offset = false, smoothing = false;
  float factor = 0.5f;
  bool edge_slide = false, clamp = true, correct_uv = true;
  bool quad_draw = false, auto_weld = true;
  int extend_mode = 0, relax_mode = 0;
  bool connect = false, preview = true;
  int drag_mode = 0;
  bool target_weld = false, merge_to_center = false, preserve_uvs = true;
  float pick_radius_scale = 1.0f;
  int weld_select_mode = 0;
  bool crease = false, crease_relative = false, crease_extend = false;
  bool crease_sets_available = false;
  int crease_domain = -1;
  uint64_t crease_selection = 0;
  bool operator==(const RingMenuState &) const = default;
};

struct ConnectCompletion {
  uint64_t selection = 0;
  int cuts = 1, method = 0;
  float slide = 0.5f, pinch = 0.0f;
  bool operator==(const ConnectCompletion &) const = default;
};

struct HotboxData : HotboxVisual {
  HotboxState state;
  bool shortcut_indexed = false;
  std::unordered_set<std::string> shortcut_candidates;
  RadialDwell dwell;
  float cascade_start[2] = {};
  double cascade_deadline = 0;
  std::string posted_owner, posted_directory;
  double posted_deadline = 0;
  wmWindow *window;
  bScreen *screen;
  ScrArea *area;
  ARegion *region;
  View3D *space;
  SpaceGraph *graph_space = nullptr;
  std::string key_origin, key_targets;
  rcti region_rect;
  wmTimer *timer = nullptr;
  void *draw_handle = nullptr;
  bContext *draw_context = nullptr;
  gpu::Texture *draw_surface = nullptr;
  gpu::Texture *draw_srgb_view = nullptr;
  gpu::FrameBuffer *draw_linear_fb = nullptr;
  gpu::FrameBuffer *draw_encoded_fb = nullptr;
  bool draw_failed = false;
  bool projected_space = false;
  int trigger;
  eContextObjectMode mode;
  unsigned int scene_uid;
  unsigned int background_camera_uid = 0, background_data_uid = 0;
  bool navigation_consumed = false;
  bool reported_menu_space = false;
  bool menu_entered_on_press = false;
  bool mouse_moved_since_press = false;
  /* An explicit click on a command in an already posted Space zone. */
  std::string zone_click_id;
  std::string painted_ring;
  /* An explicit list action has its own release path, separate from a marking stroke. */
  std::string list_row, list_owner;
  bool list_option_box = false;
  int menu_press_xy[2] = {};
  /* Layout can move the directory when a cascade fits inward. Keep the original hit box. */
  MenuRect pressed_directory{};
  MenuRect repeat_title{};
  bool tool_shown = false;
#ifdef _WIN32
  bool system_capture = false;
  std::shared_ptr<GHOST_IWindow::PrintFrame> print_frame;
#endif
  bool component_session = false;
  bool creation_session = false;
  bool modeling_session = false;
  bool object_modeling_session = false;
  uint64_t edit_selection_stamp = 0;
  uint64_t face_material_stamp = 0;
  ConnectCompletion connect_completion;
  bool projection_only = false;
  bool direct_context_session = false;
  KnifeMenuState knife_state{};
  RingMenuState ring_state{};
  bool conversion_session = false;
  bool history_session = false;
  HistoryHoldState history;
  EditPreselection edit_target;
  unsigned int extended_object_uid = 0;
  unsigned int extended_data_uid = 0;
  unsigned int object_target_uid = 0;
  unsigned int object_target_data_uid = 0;
  unsigned int object_active_uid = 0;
  std::vector<std::pair<unsigned int, unsigned int>> object_selection;
  wmEventModifierFlag required_modifiers = wmEventModifierFlag(0);
  wmEventModifierFlag invocation_modifiers = wmEventModifierFlag(0);
  unsigned int control_workspace_uid = 0;
  unsigned int personal_workspace_uid = 0;
  bool control_hover = false;
  bool cad_control = false;
  unsigned int component_target_uid = 0;
  unsigned int component_data_uid = 0;
  unsigned int component_active_uid = 0;
  bool component_selected_target = false;
  std::vector<std::pair<unsigned int, unsigned int>> component_selection;
  ViewLayer *component_view_layer = nullptr;
  HistorySelectionSignature mask_source;
  std::vector<std::string> return_path;
  bool center_return_armed = false;
};

template<typename T, std::size_t N> static constexpr Span<T> hotbox_choices(const T (&items)[N])
{
  return Span<T>(items, int64_t(N));
}

#include "view3d_axismeld_key_mark.inc"

static MenuBounds hotbox_window_bounds(const wmWindow &window,
                                      const ARegion &source,
                                      const float scale)
{
  rcti bounds;
  WM_window_rect_calc(&window, &bounds);
  return {(bounds.xmin - source.winrct.xmin) / scale,
          (bounds.ymin - source.winrct.ymin) / scale,
          (bounds.xmax - source.winrct.xmin) / scale,
          (bounds.ymax - source.winrct.ymin) / scale};
}

static void hotbox_bind_source(bContext *C, HotboxData &data)
{
  data.window = CTX_wm_window(C);
  data.screen = CTX_wm_screen(C);
  data.area = CTX_wm_area(C);
  data.region = CTX_wm_region(C);
  data.space = data.graph_space ? nullptr : CTX_wm_view3d(C);
  data.region_rect = data.region->winrct;
  // Do not retain the invocation's store, Python override or scene pointers.
  data.draw_context = CTX_create();
  CTX_data_main_set(data.draw_context, CTX_data_main(C));
  CTX_wm_manager_set(data.draw_context, CTX_wm_manager(C));
}

/* Validate each containing live list before inspecting the next captured pointer. */
static bool source_containers_live(const bContext *C, const HotboxData &data)
{
  wmWindowManager *wm = CTX_wm_manager(C);
  if (!wm || BLI_findindex(&wm->windows, data.window) < 0 ||
      WM_window_get_active_screen(data.window) != data.screen ||
      BLI_findindex(&data.screen->areabase, data.area) < 0 ||
      (data.graph_space ?
           (data.area->spacetype != SPACE_GRAPH ||
            data.area->spacedata.first_as<SpaceGraph>() != data.graph_space) :
           (data.area->spacetype != SPACE_VIEW3D ||
            data.area->spacedata.first_as<View3D>() != data.space)) ||
      BLI_findindex(&data.area->regionbase, data.region) < 0)
  {
    return false;
  }
  return true;
}

static bool source_live(const bContext *C, const HotboxData &data)
{
  if (!source_containers_live(C, data)) {
    return false;
  }
  const rcti &rect = data.region->winrct;
  return data.region->regiontype == RGN_TYPE_WINDOW && (data.graph_space || data.region->regiondata) &&
         data.scale == UI_SCALE_FAC && rect.xmin == data.region_rect.xmin &&
         rect.xmax == data.region_rect.xmax && rect.ymin == data.region_rect.ymin &&
         rect.ymax == data.region_rect.ymax &&
         hotbox_window_bounds(*data.window, *data.region, data.scale) == data.safe_bounds;
}

static void remove_draw_callback(bContext *C, HotboxData &data)
{
  if (data.draw_handle) {
    // Window close unlinks the window before cancelling its modal operators. In
    // that path the current window is still alive and owns this callback.
    wmWindowManager *wm = CTX_wm_manager(C);
    if (CTX_wm_window(C) == data.window ||
        (wm && BLI_findindex(&wm->windows, data.window) >= 0)) {
#ifdef _WIN32
      if (data.print_frame && data.print_frame->rgba && data.window->runtime->ghostwin) {
        static_cast<GHOST_IWindow *>(data.window->runtime->ghostwin)->setPrintFrame(nullptr);
      }
#endif
      WM_draw_cb_exit(data.window, data.draw_handle);
    }
    data.draw_handle = nullptr;
  }
}

static void free_draw_surface(HotboxData &data)
{
  GPU_FRAMEBUFFER_FREE_SAFE(data.draw_linear_fb);
  GPU_FRAMEBUFFER_FREE_SAFE(data.draw_encoded_fb);
  GPU_TEXTURE_FREE_SAFE(data.draw_srgb_view);
  GPU_TEXTURE_FREE_SAFE(data.draw_surface);
}

static bool ensure_draw_surface(HotboxData &data, const int2 size)
{
  if (data.draw_surface) {
    return GPU_texture_width(data.draw_surface) == size.x &&
           GPU_texture_height(data.draw_surface) == size.y;
  }
  data.draw_surface = GPU_texture_create_2d(
      "AxisMeld window overlay", size.x, size.y, 1, gpu::TextureFormat::UNORM_8_8_8_8,
      GPU_TEXTURE_USAGE_ATTACHMENT | GPU_TEXTURE_USAGE_FORMAT_VIEW, nullptr);
  if (!data.draw_surface) {
    return false;
  }
  // The view aliases the same bytes. Capture/restore use their encoded values,
  // while native drawing uses the sRGB attachment's linear-light alpha blending.
  data.draw_srgb_view = GPU_texture_create_view(
      "AxisMeld linear overlay", data.draw_surface, gpu::TextureFormat::SRGBA_8_8_8_8,
      0, 1, 0, 1, false, false);
  if (!data.draw_srgb_view) {
    free_draw_surface(data);
    return false;
  }
  GPU_framebuffer_ensure_config(&data.draw_linear_fb,
      {GPU_ATTACHMENT_NONE, GPU_ATTACHMENT_TEXTURE(data.draw_srgb_view)});
  GPU_framebuffer_ensure_config(&data.draw_encoded_fb,
      {GPU_ATTACHMENT_NONE, GPU_ATTACHMENT_TEXTURE(data.draw_surface)});
  if (!GPU_framebuffer_check_valid(data.draw_linear_fb, nullptr) ||
      !GPU_framebuffer_check_valid(data.draw_encoded_fb, nullptr)) {
    free_draw_surface(data);
    return false;
  }
  return true;
}

static void cleanup(bContext *C, wmOperator *op, const bool redraw)
{
  if (auto *data = static_cast<HotboxData *>(op->customdata)) {
    remove_draw_callback(C, *data);
    free_draw_surface(*data);
    if (data->timer) {
      WM_event_timer_remove(CTX_wm_manager(C), nullptr, data->timer);
    }
    // Geometry changes invalidate the session, but its surviving region still needs repainting.
    if (redraw && source_containers_live(C, *data)) {
      ED_region_tag_redraw(data->region);
    }
    if (data->draw_context) {
      CTX_free(data->draw_context);
    }
    delete data;
    op->customdata = nullptr;
  }
}

static void cleanup(bContext *C, wmOperator *op)
{
  cleanup(C, op, true);
}

static const MenuRect *pointer_menu_hit(const HotboxData &data, float x, float y);

static void hotbox_window_draw(const wmWindow *window, void *customdata)
{
  auto &data = *static_cast<HotboxData *>(customdata);
  if (window != data.window || !source_live(data.draw_context, data) ||
      WM_window_get_active_scene(window)->id.session_uid != data.scene_uid) {
    return;
  }
  // Native drawing blocks use region projection and visibility tests internally.
  // Give them a drawing-only surface, never replace a live pane or its command context.
  const int2 size = WM_window_native_pixel_size(window);
  gpu::FrameBuffer *window_fb = GPU_framebuffer_active_get();
  if (!ensure_draw_surface(data, size)) {
    GPU_framebuffer_bind(window_fb);
    data.draw_failed = true;
    return;
  }
  // Drawing directly into the window's UNORM back-buffer darkens native
  // anti-aliased icons. Match the VIEW_3D sRGB overlay without touching colors.
  GPU_framebuffer_bind(data.draw_encoded_fb);
  GPU_framebuffer_blit(window_fb, 0, data.draw_encoded_fb, 0, GPU_COLOR_BIT);
  GPU_framebuffer_bind(data.draw_linear_fb);
  bke::ARegionRuntime runtime{};
  runtime.visible = true;
  ARegion surface{};
  surface.regiontype = RGN_TYPE_TEMPORARY;
  surface.winx = size.x;
  surface.winy = size.y;
  surface.winrct = {0, size.x - 1, 0, size.y - 1};
  surface.runtime = &runtime;
  bContext *draw_context = CTX_copy(data.draw_context);
  CTX_wm_window_set(draw_context, data.window);
  CTX_wm_area_set(draw_context, data.area);
  CTX_wm_region_popup_set(draw_context, nullptr);
  CTX_wm_region_set(draw_context, &surface);
  const int offset[2] = {data.region_rect.xmin, data.region_rect.ymin};
  // Window callbacks run after Blender resets the active theme context. Native
  // icon colors must retain the source viewport's contrast, including empty radios.
  ui::theme::bThemeState previous_theme;
  ui::theme::theme_store(&previous_theme);
  ui::theme::theme_set(data.graph_space ? SPACE_GRAPH : SPACE_VIEW3D, RGN_TYPE_WINDOW);
  if (data.menu_layout.supported && !data.menu_layout.return_regions.empty()) {
    const auto &ring = data.menu_layout.return_regions.back();
    if (data.painted_ring != ring.id) {
      data.painted_ring = ring.id;
      // Motion can precede the first draw. Resolve that preview against the fitted
      // layer before painting, so a stationary release cannot switch targets.
      if (data.active_mouse && !data.dwell.parked() && !data.open_path.empty() &&
          data.open_path.back() == ring.id &&
          (data.pointer_position[0] != data.press_position[0] ||
           data.pointer_position[1] != data.press_position[1]))
      {
        const MenuRect *hit = pointer_menu_hit(
            data, data.pointer_position[0], data.pointer_position[1]);
        data.hover_id = hit ? hit->id : "";
        data.hover_depth = hit ? hit->depth : -1;
        if (data.marking) {
          data.pending_leaf = hit && hit->interactive ? hit->id : "";
        }
      }
    }
  }
  else {
    data.painted_ring.clear();
  }
  hotbox_draw(draw_context, data, offset);
  // Restore encoded pixels without another transfer-function conversion.
  GPU_framebuffer_bind(data.draw_encoded_fb);
  GPU_framebuffer_blit(data.draw_encoded_fb, 0, window_fb, 0, GPU_COLOR_BIT);
#ifdef _WIN32
  /* PrintWindow cannot see a GPU swap chain on all drivers. Only read a frame
   * for an explicit system capture, never for normal gestures or redraws. */
  if (data.system_capture && !data.print_frame && window->runtime->ghostwin) {
    const size_t pixels = size_t(size.x) * size_t(size.y);
    /* Bound readback to a single 8K frame. Larger displays keep compositor capture. */
    if (pixels <= size_t(8192) * 4320) {
      auto frame = std::make_shared<GHOST_IWindow::PrintFrame>();
      frame->width = size.x;
      frame->height = size.y;
      frame->rgba.reset(new (std::nothrow) unsigned char[pixels * 4]);
      if (frame->rgba) {
        GPU_framebuffer_read_color(
            data.draw_encoded_fb, 0, 0, size.x, size.y, 4, 0, GPU_DATA_UBYTE, frame->rgba.get());
        static_cast<GHOST_IWindow *>(window->runtime->ghostwin)->setPrintFrame(frame);
      }
      data.print_frame = std::move(frame);
    }
  }
#endif
  GPU_framebuffer_bind(window_fb);
  ui::theme::theme_restore(&previous_theme);
  CTX_free(draw_context);
}

static bool pencil_space_mode(const int mode)
{
  return ELEM(mode, CTX_MODE_PAINT_GREASE_PENCIL, CTX_MODE_EDIT_GREASE_PENCIL);
}

static bool pencil_hotbox_ready(bContext *C)
{
  wmWindow *window = CTX_wm_window(C);
  const Base *base = CTX_data_active_base(C);
  const Object *ob = CTX_data_active_object(C);
  return window && screen_maya_layout(window) && base && ob && base->object == ob &&
         ob->type == OB_GREASE_PENCIL && ob->data &&
         (ob->mode & (CTX_data_mode_enum(C) == CTX_MODE_EDIT_GREASE_PENCIL ?
                          OB_MODE_EDIT : OB_MODE_PAINT_GREASE_PENCIL)) &&
         BASE_VISIBLE(CTX_wm_view3d(C), base);
}

static bool sculpt_hotbox_ready(bContext *C)
{
  wmWindow *window = CTX_wm_window(C);
  const Base *base = CTX_data_active_base(C);
  const Object *ob = CTX_data_active_object(C);
  if (!window || !screen_maya_layout(window) || !base || !ob || ob != base->object ||
      ob->type != OB_MESH || !(ob->mode & OB_MODE_SCULPT) || !ob->data || !ob->runtime ||
      !ID_IS_EDITABLE(ob) || !ID_IS_EDITABLE(ob->data) || !BASE_VISIBLE(CTX_wm_view3d(C), base))
  {
    return false;
  }
  const SculptSession *session = ob->runtime->sculpt_session;
  return session && !session->cache && !session->filter_cache && !session->expand_cache;
}

/* Invoke narrows this shared operator to the exact root and trigger allowed in each mode. */
static bool modeling_menu_poll(bContext *C)
{
  return (G.factory_startup || !(U.flag & USER_AXISMELD_BLENDER_UI)) &&
         STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") && CTX_wm_area(C) &&
         CTX_wm_area(C)->spacetype == SPACE_VIEW3D && CTX_wm_region(C) &&
         CTX_wm_region(C)->regiontype == RGN_TYPE_WINDOW && CTX_wm_region_view3d(C) &&
         (ELEM(CTX_data_mode_enum(C), CTX_MODE_OBJECT, CTX_MODE_EDIT_MESH,
               CTX_MODE_EDIT_CURVE, CTX_MODE_EDIT_SURFACE, CTX_MODE_EDIT_LATTICE,
               CTX_MODE_EDIT_ARMATURE, CTX_MODE_POSE) ||
          (CTX_data_mode_enum(C) == CTX_MODE_SCULPT && sculpt_hotbox_ready(C)) ||
          (pencil_space_mode(CTX_data_mode_enum(C)) && pencil_hotbox_ready(C)));
}

/* Only the two ends of a selected-component gesture need the full signature.
 * Do not retain element pointers or request indices from the live edit meshes. */
static bool selected_modeling_context(bContext *C,
                                      const std::string_view root,
                                      uint64_t *r_stamp = nullptr)
{
  const int domain = modeling_root_domain(root);
  Scene *scene = CTX_data_scene(C);
  if (domain < 0 || CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH || !scene ||
      !ID_IS_EDITABLE(scene))
  {
    return false;
  }
  constexpr int select_modes[] = {SCE_SELECT_VERTEX, SCE_SELECT_EDGE, SCE_SELECT_FACE};
  if (scene->toolsettings->selectmode != select_modes[domain]) {
    return false;  // Mixed modes and selection flush never determine the root.
  }
  ViewLayer *view_layer = CTX_data_view_layer(C);
  BKE_view_layer_synced_ensure(*CTX_data_main(C), scene, view_layer);
  View3D *view = CTX_wm_view3d(C);
  const auto eligible = [&](const Base *base) {
    return base && base->object->type == OB_MESH && (base->object->mode & OB_MODE_EDIT) &&
           BASE_VISIBLE(view, base) && ID_IS_EDITABLE(base->object) &&
           base->object->data && ID_IS_EDITABLE(base->object->data);
  };
  const Base *active = CTX_data_active_base(C);
  if (!view || !CTX_wm_workspace(C) || !eligible(active)) {
    return false;
  }
  uint64_t hash = 14695981039346656037ULL;
  const auto add = [&](const uint64_t value) { hash = (hash ^ value) * 1099511628211ULL; };
  const auto identity = [&](const void *item) { add(reinterpret_cast<uintptr_t>(item)); };
  if (r_stamp) {
    add(CTX_wm_workspace(C)->id.session_uid);
    add(active->object->id.session_uid);
    add(view->local_view_uid);
    add(ed::mesh::isolate::active_session(view));
    add(domain);
  }
  constexpr BMIterType domains[] = {BM_VERTS_OF_MESH, BM_EDGES_OF_MESH, BM_FACES_OF_MESH};
  std::unordered_map<BMesh *, bool> seen;
  bool visible_selection = false;
  for (const Base &base : *BKE_view_layer_object_bases_get(view_layer)) {
    Object *ob = base.object;
    if (ob->type != OB_MESH || !(ob->mode & OB_MODE_EDIT) || !ob->data) {
      continue;
    }
    const bool visible = eligible(&base);
    if (!r_stamp && !visible) {
      continue;
    }
    BMEditMesh *em = BKE_editmesh_from_object(ob);
    if (!em || !em->bm) {
      continue;
    }
    BMesh *bm = em->bm;
    const int counts[] = {bm->totvertsel, bm->totedgesel, bm->totfacesel};
    if (!r_stamp) {
      if (counts[domain]) {
        return true;
      }
      continue;
    }
    add(ob->id.session_uid);
    add(ob->data->session_uid);
    add(visible);
    identity(bm);
    const auto [it, inserted] = seen.try_emplace(bm, false);
    if (!inserted) {
      visible_selection |= visible && it->second;
      continue;
    }
    add(bm->totvert);
    add(bm->totedge);
    add(bm->totface);
    add(bm->totloop);
    add(bm->selectmode);
    identity(bm->act_face);
    for (const BMEditSelection &step : bm->selected) {
      add(step.htype);
      identity(step.ele);
    }
    for (int i = 0; i < 3; i++) {
      add(counts[i]);
      if (!counts[i]) {
        continue;
      }
      int remaining = counts[i];
      BMIter iter;
      BMElem *element;
      BM_ITER_MESH (element, &iter, bm, domains[i]) {
        if (BM_elem_flag_test(element, BM_ELEM_SELECT)) {
          const bool hidden = BM_elem_flag_test(element, BM_ELEM_HIDDEN);
          identity(element);
          add(hidden);
          it->second |= i == domain && !hidden;
          if (--remaining == 0) {
            break;
          }
        }
      }
    }
    visible_selection |= visible && it->second;
  }
  if (r_stamp && visible_selection) {
    *r_stamp = hash ? hash : 1;
  }
  return visible_selection;
}

static bool edit_target_valid(bContext *C, const EditPreselection &target)
{
  Scene *scene = CTX_data_scene(C);
  if (!target.object_uid || !scene || CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH ||
      scene->toolsettings->selectmode != (1 << target.domain)) {
    return false;
  }
  ViewLayer *layer = CTX_data_view_layer(C);
  BKE_view_layer_synced_ensure(*CTX_data_main(C), scene, layer);
  bool found = false;
  for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
    if (base.object->type != OB_MESH || !(base.object->mode & OB_MODE_EDIT)) { continue; }
    BMEditMesh *em = BKE_editmesh_from_object(base.object);
    if (!em || !em->bm) { return false; }
    if (em->bm->totvertsel || em->bm->totedgesel || em->bm->totfacesel) { return false; }
    if (base.object->id.session_uid != target.object_uid) { continue; }
    if (static_cast<ID *>(base.object->data)->session_uid != target.mesh_uid ||
        !ID_IS_EDITABLE(base.object) || !ID_IS_EDITABLE(base.object->data) ||
        !BASE_VISIBLE(CTX_wm_view3d(C), &base) || em->bm != target.mesh ||
        em->bm->totvert != target.topology[0] || em->bm->totedge != target.topology[1] ||
        em->bm->totface != target.topology[2]) { return false; }
    BM_mesh_elem_table_ensure(em->bm, BM_VERT | BM_EDGE | BM_FACE);
    BMElem *element = target.domain == 0 ? reinterpret_cast<BMElem *>(BM_vert_at_index(em->bm, target.index)) :
                      target.domain == 1 ? reinterpret_cast<BMElem *>(BM_edge_at_index(em->bm, target.index)) :
                                           reinterpret_cast<BMElem *>(BM_face_at_index(em->bm, target.index));
    found = element == target.element && !BM_elem_flag_test(element, BM_ELEM_HIDDEN);
  }
  return found;
}

static bool capture_edit_target(bContext *C, const wmEvent *event, const int domain,
                                EditPreselection &target)
{
  if (domain < 0 || CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH ||
      CTX_data_scene(C)->toolsettings->selectmode != (1 << domain)) { return false; }
  ViewContext vc = em_setup_viewcontext(C);
  if (!vc.em || !vc.em->bm) { return false; }
  vc.mval[0] = event->xy[0] - vc.region->winrct.xmin;
  vc.mval[1] = event->xy[1] - vc.region->winrct.ymin;
  Vector<Base *> bases = BKE_view_layer_array_from_bases_in_edit_mode(*vc.bmain, vc.scene, vc.view_layer, vc.v3d);
  BMVert *vert = nullptr;
  BMEdge *edge = nullptr;
  BMFace *face = nullptr;
  int base_index = -1;
  if (!EDBM_unified_findnearest(&vc, bases, &base_index, &vert, &edge, &face) ||
      base_index < 0 || base_index >= bases.size()) { return false; }
  Object *object = bases[base_index]->object;
  BMEditMesh *em = BKE_editmesh_from_object(object);
  BMElem *element = domain == 0 ? reinterpret_cast<BMElem *>(vert) :
                    domain == 1 ? reinterpret_cast<BMElem *>(edge) : reinterpret_cast<BMElem *>(face);
  if (!element || !em || !em->bm) { return false; }
  BM_mesh_elem_index_ensure(em->bm, BM_VERT | BM_EDGE | BM_FACE);
  target.object_uid = object->id.session_uid;
  target.mesh_uid = static_cast<ID *>(object->data)->session_uid;
  target.domain = domain;
  target.index = BM_elem_index_get(element);
  target.topology[0] = em->bm->totvert;
  target.topology[1] = em->bm->totedge;
  target.topology[2] = em->bm->totface;
  target.mesh = em->bm;
  target.element = element;
  return edit_target_valid(C, target);
}

static wmOperatorStatus edit_target_call(bContext *C, const EditPreselection &target,
                                         const std::string &command)
{
  if (!edit_target_valid(C, target) || !WM_operatortype_find("MESH_OT_axismeld_edit_preselection", true)) {
    return OPERATOR_CANCELLED;
  }
  PointerRNA props = WM_operator_properties_create("MESH_OT_axismeld_edit_preselection");
  RNA_string_set(&props, "object_uid", std::to_string(target.object_uid).c_str());
  RNA_string_set(&props, "mesh_uid", std::to_string(target.mesh_uid).c_str());
  RNA_int_set(&props, "domain", target.domain);
  RNA_int_set(&props, "index", target.index);
  RNA_int_set_array(&props, "topology", target.topology);
  RNA_string_set(&props, "command", command.c_str());
  const auto result = WM_operator_name_call(C, "MESH_OT_axismeld_edit_preselection",
      wm::OpCallContext::ExecDefault, &props, nullptr);
  WM_operator_properties_free(&props);
  return result;
}

/* This is value-only state. Native cancel may replace the entire BMesh, so no captured
 * BMesh/element/area/region pointer is ever dereferenced by the terminal callback. */
struct EditCancelState {
  unsigned int scene_uid, object_uid, mesh_uid;
  ViewLayer *view_layer;
  int domain, index, active_face;
  std::vector<uint32_t> geometry;
};

static std::vector<uint32_t> edit_geometry_signature(BMesh *bm)
{
  BM_mesh_elem_index_ensure(bm, BM_VERT | BM_EDGE | BM_FACE);
  std::vector<uint32_t> result = {uint32_t(bm->totvert), uint32_t(bm->totedge), uint32_t(bm->totface)};
  BMIter iter;
  BMVert *vert;
  BMEdge *edge;
  BMFace *face;
  BM_ITER_MESH (vert, &iter, bm, BM_VERTS_OF_MESH) {
    for (const float value : vert->co) { result.push_back(std::bit_cast<uint32_t>(value)); }
    result.push_back(BM_elem_flag_test(vert, BM_ELEM_HIDDEN));
  }
  BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
    result.push_back(BM_elem_index_get(edge->v1));
    result.push_back(BM_elem_index_get(edge->v2));
    result.push_back(BM_elem_flag_test(edge, BM_ELEM_HIDDEN));
  }
  BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
    result.push_back(face->len);
    result.push_back(BM_elem_flag_test(face, BM_ELEM_HIDDEN));
    BMLoop *loop = BM_FACE_FIRST_LOOP(face);
    do { result.push_back(BM_elem_index_get(loop->v)); } while ((loop = loop->next) != BM_FACE_FIRST_LOOP(face));
  }
  return result;
}

static void edit_preselection_complete(bContext *C, void *userdata, const bool finished)
{
  if (finished || !C) { return; }
  const auto &state = *static_cast<const EditCancelState *>(userdata);
  Scene *scene = CTX_data_scene(C);
  if (!scene || scene->id.session_uid != state.scene_uid ||
      CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH ||
      CTX_data_view_layer(C) != state.view_layer ||
      scene->toolsettings->selectmode != (1 << state.domain)) { return; }
  BKE_view_layer_synced_ensure(*CTX_data_main(C), scene, state.view_layer);
  for (const Base &base : *BKE_view_layer_object_bases_get(state.view_layer)) {
    if (base.object->id.session_uid != state.object_uid || base.object->type != OB_MESH ||
        !(base.object->mode & OB_MODE_EDIT) || !base.object->data ||
        static_cast<ID *>(base.object->data)->session_uid != state.mesh_uid) { continue; }
    BMEditMesh *em = BKE_editmesh_from_object(base.object);
    if (!em || !em->bm || edit_geometry_signature(em->bm) != state.geometry) { return; }
    BMesh *bm = em->bm;
    BM_mesh_elem_table_ensure(bm, BM_VERT | BM_EDGE | BM_FACE);
    std::unordered_set<BMElem *> expected;
    const auto add = [&](auto *element) { expected.insert(reinterpret_cast<BMElem *>(element)); };
    if (state.domain == 0) { add(BM_vert_at_index(bm, state.index)); }
    else if (state.domain == 1) {
      BMEdge *edge = BM_edge_at_index(bm, state.index);
      add(edge); add(edge->v1); add(edge->v2);
    }
    else {
      BMFace *face = BM_face_at_index(bm, state.index);
      add(face);
      BMLoop *loop = BM_FACE_FIRST_LOOP(face);
      do { add(loop->v); add(loop->e); } while ((loop = loop->next) != BM_FACE_FIRST_LOOP(face));
    }
    // Only the exact committed target selection may be rolled back. A concurrent data
    // or selection change is not overwritten to make the cancellation appear successful.
    for (const BMIterType domain : {BM_VERTS_OF_MESH, BM_EDGES_OF_MESH, BM_FACES_OF_MESH}) {
      BMIter iter;
      BMElem *element;
      BM_ITER_MESH (element, &iter, bm, domain) {
        if (bool(BM_elem_flag_test(element, BM_ELEM_SELECT)) != expected.contains(element)) { return; }
      }
    }
    BM_mesh_elem_hflag_disable_all(bm, BM_VERT | BM_EDGE | BM_FACE, BM_ELEM_SELECT, false);
    BM_select_history_clear(bm);
    BM_mesh_active_face_set(bm, state.active_face < 0 ? nullptr : BM_face_at_index(bm, state.active_face));
    DEG_id_tag_update(static_cast<ID *>(base.object->data), ID_RECALC_SELECT);
    WM_event_add_notifier(C, NC_GEOM | ND_SELECT, base.object->data);
    return;
  }
}

static wmOperatorStatus dispatch_edit_target(bContext *C, const EditPreselection &target,
                                             const std::string &command)
{
  auto cancel = std::make_unique<EditCancelState>();
  cancel->scene_uid = CTX_data_scene(C)->id.session_uid;
  cancel->object_uid = target.object_uid;
  cancel->mesh_uid = target.mesh_uid;
  cancel->view_layer = CTX_data_view_layer(C);
  cancel->domain = target.domain;
  cancel->index = target.index;
  cancel->geometry = edit_geometry_signature(target.mesh);
  BMFace *active = BM_mesh_active_face_get(target.mesh, false, false);
  cancel->active_face = active ? BM_elem_index_get(active) : -1;
  wmWindow *window = CTX_wm_window(C);
  std::unordered_set<wmOperator *> existing;
  for (const wmEventHandler &handler : window->runtime->modalhandlers) {
    if (handler.type == WM_HANDLER_TYPE_OP) {
      existing.insert(reinterpret_cast<const wmEventHandler_Op &>(handler).op);
    }
  }
  const auto result = edit_target_call(C, target, command);
  if (CTX_wm_window(C) == window) {
    for (const wmEventHandler &handler : window->runtime->modalhandlers) {
      if (handler.type != WM_HANDLER_TYPE_OP) { continue; }
      wmOperator *child = reinterpret_cast<const wmEventHandler_Op &>(handler).op;
      if (child && !existing.contains(child)) {
        if (WM_operator_completion_callback_set(child, edit_preselection_complete, cancel.get(),
             [](void *data) { delete static_cast<EditCancelState *>(data); })) {
          cancel.release();
        }
        break;
      }
    }
  }
  return result;
}

static bool modeling_tree_allowed(const MenuNode &node, const std::string_view root)
{
  if (node.kind == MenuKind::Setting ||
      (node.kind == MenuKind::Command && !modeling_radial_allows_command(root, node.id, node.command)))
  {
    return false;
  }
  return std::all_of(node.children.begin(), node.children.end(), [&](const MenuNode &child) {
    return modeling_tree_allowed(child, root);
  });
}

static bool object_companion_tree_allowed(const MenuNode &node)
{
  if (node.kind == MenuKind::Setting ||
      (node.kind == MenuKind::Command && !object_menu_allows_command(node.id, node.command))) {
    return false;
  }
  if (node.kind == MenuKind::Menu &&
      (node.presentation != "list" ||
       (node.id != object_modeling_menu && node.id != "context.modeling_object_menu.mapping" &&
        node.id != "context.modeling_object_menu.booleans" &&
        node.id != "context.modeling_object_menu.polygon_display"))) {
    return false;
  }
  return std::all_of(node.children.begin(), node.children.end(), object_companion_tree_allowed);
}

static bool empty_rmb_tree_allowed(const MenuNode &root)
{
  if (root.kind != MenuKind::Menu || !root.enabled || root.presentation != "radial" ||
      root.children.size() != 2)
  {
    return false;
  }
  const MenuNode &south = root.children[0], &north = root.children[1];
  return south.direction == "S" && south.kind == MenuKind::Command &&
         empty_rmb_allows_command(south.id, south.command) && south.children.empty() &&
         north.direction == "N" && north.id == "context.empty.complete_tool" &&
         north.kind == MenuKind::Disabled && !north.enabled && north.command.empty() &&
         north.children.empty();
}

static bool bezier_tool_root(const std::string_view root)
{
  return root == bezier_anchor_root || root == bezier_handle_root;
}

static bool bezier_tree_allowed(const MenuNode &node)
{
  if (node.kind == MenuKind::Setting ||
      (node.kind == MenuKind::Command &&
       (!node.command.starts_with("bezier.") || !bezier_allows_command(node.id, node.command))))
  {
    return false;
  }
  return std::all_of(node.children.begin(), node.children.end(), bezier_tree_allowed);
}

/* A handle ring is standalone. Only the anchor session owns the companion list. */
static bool bezier_snapshot_allowed(const MenuSnapshot &snapshot, const std::string_view root = {})
{
  const MenuNode *anchor = hotbox_find_node(snapshot.menus, bezier_anchor_root);
  const MenuNode *handle = hotbox_find_node(snapshot.menus, bezier_handle_root);
  const MenuNode *list = hotbox_find_node(snapshot.menus, bezier_menu);
  if (root == bezier_anchor_root) {
    return anchor && !handle && list && list->enabled && list->kind == MenuKind::Menu &&
           list->presentation == "list" && bezier_tree_allowed(*anchor) &&
           bezier_tree_allowed(*list);
  }
  if (root == bezier_handle_root) {
    return handle && !anchor && !list && bezier_tree_allowed(*handle);
  }
  return !anchor && !handle && !list;
}

static bool control_tree_allowed(const MenuNode &node)
{
  if (node.kind == MenuKind::Setting ||
      (node.kind == MenuKind::Command &&
       (!node.command.starts_with("control.") || !control_rmb_allows_command(node.id, node.command))))
  {
    return false;
  }
  return std::all_of(node.children.begin(), node.children.end(), control_tree_allowed);
}

static bool component_companion_tree_allowed(const MenuNode &node)
{
  if (node.kind == MenuKind::Setting ||
      (node.kind == MenuKind::Command && !component_menu_allows_command(node.id, node.command))) {
    return false;
  }
  return std::all_of(node.children.begin(), node.children.end(), component_companion_tree_allowed);
}

static bool conversion_tree_allowed(const MenuNode &node)
{
  if (node.kind == MenuKind::Setting ||
      (node.kind == MenuKind::Command && !conversion_allows_command(node.id, node.command))) {
    return false;
  }
  return std::all_of(node.children.begin(), node.children.end(), conversion_tree_allowed);
}

static bool modeling_companion_tree_allowed(const MenuNode &node, const std::string_view root)
{
  if (node.kind == MenuKind::Setting ||
      (node.kind == MenuKind::Command && !modeling_menu_allows_command(root, node.id, node.command))) {
    return false;
  }
  return std::all_of(node.children.begin(), node.children.end(), [&](const MenuNode &child) {
    return modeling_companion_tree_allowed(child, root);
  });
}

static bool creation_tree_allowed(const MenuNode &node)
{
  if (node.kind == MenuKind::Setting ||
      (node.kind == MenuKind::Command && !creation_allows_command(node.id, node.command))) {
    return false;
  }
  if (node.kind == MenuKind::Menu && node.id != creation_root &&
      (node.presentation != "list" ||
       (node.id != creation_menu && node.id != "context.create_menu.polygon_display_all"))) {
    return false;
  }
  return std::all_of(node.children.begin(), node.children.end(), creation_tree_allowed);
}

static void enable_preselected_object_command(MenuNode &node)
{
  if (!node.enabled) {
    if (node.command.starts_with("tool.mesh_") && node.command.ends_with(".options")) {
      node.reason = "Activate the modeling tool and show its settings in the right sidebar";
    }
    else if (node.command == "tool.mesh_connect") {
      node.reason = "Select two vertices or a quad strip, then use Connect in Tool Settings";
    }
    else if (node.command == "tool.mesh_crease") {
      node.reason = "Activate without changing weights. Select vertices or edges and drag with MMB.";
    }
    else if (node.command == "tool.mesh_target_weld") {
      node.reason = "Drag a vertex or boundary edge to another in the same mesh, keeping the target";
    }
    else if (node.command == "tool.object_mesh_append") {
      node.reason = "Append to Polygon uses Blender Poly Build";
    }
    else if (node.command == "tool.object_mesh_poly_build") {
      node.reason = "Quad Draw requires one editable local mesh with single-user data and no shape keys";
    }
    else if (node.command == "tool.object_mesh_knife") {
      node.reason = "Blender Knife adaptation; Maya Multi-Cut behavior differs";
    }
    else if (node.command == "tool.object_mesh_loopcut") {
      node.reason = "Blender persistent Loop Cut tool";
    }
    else if (node.command == "tool.object_mesh_offset_loop") {
      node.reason = "Blender persistent Offset Edge Loop Cut tool";
    }
    else if (node.command == "object.modeling_edge_display") {
      node.reason = "Toggle guides on this mesh in the current view";
    }
    else if (node.command == "mesh.object_unsmooth" || node.command == "mesh.object_unsmooth.options") {
      node.reason = "Lower viewport subdivision or create an inverse subdivision copy";
    }
    else if (node.command == "mesh.cleanup_selection.options") {
      node.reason = "Select problem components without deleting geometry";
    }
    else if (node.command == "object.modeling_triangulate") {
      node.reason = "Triangulate all faces of one visible local mesh";
    }
    else if (node.command.starts_with("object.modeling_quadrangulate")) {
      node.reason = "Join compatible triangles without crossing seams, sharp edges or materials";
    }
    else if (node.command == "object.modeling_extrude") {
      node.reason = "Extrude a single open patch along its average normal or a local axis";
    }
    else if (node.command == "object.modeling_fill_holes") {
      node.reason = "Fill simple boundary holes on one editable mesh";
    }
    else if (node.command.starts_with("object.modeling_edge_angle") ||
             node.command == "object.modeling_harden_edges" ||
             node.command == "object.modeling_soften_edges")
    {
      node.reason = "Replace edge sharpness on the entire mesh";
    }
    else if (node.command == "mesh.retopologize_copy" || node.command == "mesh.retopologize_copy.options") {
      node.reason = "Run QuadriFlow on an independent geometry copy and keep the original object.";
    }
    else if (node.command.starts_with("object.modeling_smooth")) {
      node.reason = "Subdivision Surface modifier on the captured Mesh; original mesh data remains";
    }
    else if (node.command.starts_with("object.modeling_mirror")) {
      node.reason = "Mirror modifier on the captured Mesh; default X bisect and merge";
    }
    else if (node.command.starts_with("object.modeling_reduce")) {
      node.reason = "Decimate modifier on the captured Mesh; default ratio 50 percent";
    }
    else if (node.command.starts_with("object.modeling_remesh")) {
      node.reason = "Voxel Remesh modifier on the captured Mesh; original mesh data remains";
    }
    if (node.command.ends_with("_options")) { node.reason += "; confirmation applies parameters"; }
  }
  node.enabled = true;
}

static bool object_modeling_context(bContext *C, const HotboxData &data);

/* This branch only operates on the active target. Never commit a mesh preselection. */
static const Object *control_rmb_object(bContext *C,
                                        const Base *hover = nullptr,
                                        const bool cad = false)
{
  const Base *base = hover ? hover : CTX_data_active_base(C);
  if (hover && (CTX_data_mode_enum(C) != CTX_MODE_OBJECT ||
                !BASE_VISIBLE(CTX_wm_view3d(C), hover) ||
                (hover == CTX_data_active_base(C) && (hover->flag & BASE_SELECTED))))
  {
    return nullptr;
  }
  if (!base || !BASE_SELECTABLE(CTX_wm_view3d(C), base)) {
    return nullptr;
  }
  Object *ob = base->object;
  const bool cad_mesh = cad && !hover && ob->type == OB_MESH;
  if ((!cad_mesh && !ELEM(ob->type, OB_CURVES_LEGACY, OB_SURF, OB_LATTICE)) || !ob->data ||
      !ID_IS_EDITABLE(ob) || !ID_IS_EDITABLE(ob->data) || ID_IS_OVERRIDE_LIBRARY(ob) ||
      ID_IS_OVERRIDE_LIBRARY(ob->data) || ED_view3d_axismeld_camera_hidden(C, ob))
  {
    return nullptr;
  }
  const auto mode = CTX_data_mode_enum(C);
  if (mode == CTX_MODE_OBJECT) {
    return ob->mode == OB_MODE_OBJECT && (hover || (base->flag & BASE_SELECTED)) ? ob : nullptr;
  }
  if (CTX_data_edit_object(C) != ob || !(ob->mode & OB_MODE_EDIT)) {
    return nullptr;
  }
  return ((mode == CTX_MODE_EDIT_MESH && cad_mesh) ||
          (mode == CTX_MODE_EDIT_CURVE && ob->type == OB_CURVES_LEGACY) ||
          (mode == CTX_MODE_EDIT_SURFACE && ob->type == OB_SURF) ||
          (mode == CTX_MODE_EDIT_LATTICE && ob->type == OB_LATTICE)) ? ob : nullptr;
}

static Base *picked_base_by_uid(bContext *C, const unsigned int uid)
{
  ViewLayer *layer = CTX_data_view_layer(C);
  BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), layer);
  for (Base &base : *BKE_view_layer_object_bases_get(layer)) {
    if (base.object->id.session_uid == uid) {
      return &base;
    }
  }
  return nullptr;
}

static bool control_source_current(bContext *C, const HotboxData &data)
{
  if (!CTX_wm_workspace(C) || CTX_wm_workspace(C)->id.session_uid != data.control_workspace_uid) {
    return false;
  }
  if (data.control_hover) {
    /* Resolve the picked object only at submission, not on every motion or timer. */
    const Base *active = CTX_data_active_base(C);
    return (active ? active->object->id.session_uid : 0) == data.component_active_uid;
  }
  const Object *ob = control_rmb_object(C, nullptr, data.cad_control);
  return ob && ob->id.session_uid == data.component_target_uid &&
         static_cast<const ID *>(ob->data)->session_uid == data.component_data_uid;
}

static bool source_context(bContext *C, const HotboxData &data)
{
  if (!source_live(C, data)) {
    return false;
  }
  if (data.extended_object_uid) {
    Object *object = CTX_data_active_object(C);
    if (CTX_data_view_layer(C) != data.component_view_layer || !object ||
        object->type != (data.mode == CTX_MODE_POSE ? OB_ARMATURE :
                          pencil_space_mode(data.mode) ? OB_GREASE_PENCIL : OB_MESH) ||
        !object->data || object->id.session_uid != data.extended_object_uid ||
        static_cast<ID *>(object->data)->session_uid != data.extended_data_uid)
    {
      return false;
    }
  }
  return CTX_wm_window(C) == data.window && CTX_wm_area(C) == data.area &&
         CTX_wm_region(C) == data.region && CTX_data_mode_enum(C) == data.mode &&
         CTX_data_scene(C) && CTX_data_scene(C)->id.session_uid == data.scene_uid &&
         (data.key_origin.empty() ? modeling_menu_poll(C) : key_mark_poll(C)) &&
         ((data.key_origin.empty() && !personal_marking_root(data.tool_root)) ||
          (screen_maya_layout(data.window) && CTX_wm_workspace(C) &&
           CTX_wm_workspace(C)->id.session_uid == data.personal_workspace_uid &&
           CTX_data_view_layer(C) == data.component_view_layer)) &&
         (!data.component_session || CTX_data_view_layer(C) == data.component_view_layer) &&
         ((data.tool_root != control_rmb_root && !bezier_tool_root(data.tool_root)) ||
          control_source_current(C, data)) &&
         (!data.modeling_session ||
          (CTX_data_view_layer(C) == data.component_view_layer &&
            (data.object_modeling_session ? object_modeling_context(C, data) :
            (data.edit_target.object_uid ? edit_target_valid(C, data.edit_target) :
                                           selected_modeling_context(C, data.tool_root)))));
}

static wmOperatorStatus close_guard(bContext *C, wmOperator *op, bool trigger_down)
{
  const auto &data = *static_cast<HotboxData *>(op->customdata);
  trigger_down &= !data.state.trigger_released();
  const int trigger = data.trigger;
  const bool direct = data.component_session || data.creation_session || data.modeling_session || data.direct_context_session;
  const int mouse = direct ? 0 : data.active_mouse;
  const bool tool_session = !data.tool_root.empty() && !direct;
  cleanup(C, op);
  if (trigger_down || mouse) {
    axismeld_hotbox_guard_begin(C, trigger, mouse, trigger_down, mouse != 0, tool_session);
  }
  return OPERATOR_FINISHED;
}

static const char *outer_zone_at(const HotboxVisual &data, const float x, const float y)
{
  const MenuRect *anchor = data.zone_anchor();
  if (!anchor || x < data.safe_bounds.xmin || y < data.safe_bounds.ymin ||
      x >= data.safe_bounds.xmax || y >= data.safe_bounds.ymax)
  {
    return nullptr;
  }
  // Empty seams between row buttons still belong to that row. Use local row extents
  // to keep the area at either end of shorter rows available for gestures.
  float lo = data.safe_bounds.xmax, hi = data.safe_bounds.xmin;
  for (const MenuRect &r : data.menu_layout.rects) {
    if (r.depth == 0 && y >= r.y - 3.0f && y <= r.y + r.height + 3.0f) {
      lo = std::min(lo, r.x);
      hi = std::max(hi, r.x + r.width);
    }
  }
  if (x >= lo - 3.0f && x <= hi + 3.0f) {
    return nullptr;
  }
  const float dx = x - (anchor->x + 0.5f * anchor->width);
  const float dy = y - (anchor->y + 0.5f * anchor->height);
  if (std::abs(dx) > std::abs(dy)) {
    return dx > 0 ? "zone.east" : "zone.west";
  }
  return dy > 0 ? "zone.north" : "zone.south";
}

static const MenuNode *radial_root(const MenuSnapshot &snapshot, const std::string &id)
{
  const MenuNode *root = hotbox_find_node(snapshot.menus, id);
  return root && root->kind == MenuKind::Menu && root->enabled && root->presentation == "radial" ?
             root :
             nullptr;
}

/* Once per parsed snapshot. Use only roots the current context actually supplied.
 * The popup owns existing nodes, so IDs, option cells and dispatch guards remain unique. */
static void install_snapshot(HotboxData &data, MenuSnapshot &&snapshot)
{
  data.snapshot = std::move(snapshot);
  data.command_shortcuts.clear();
  data.shortcut_candidates.clear();
  data.shortcut_indexed = false;
  data.painted_ring.clear();
  data.outer_zones = data.tool_root.empty() && data.snapshot.style != "center" &&
                     radial_root(data.snapshot, "zone.north") != nullptr;
  data.center_popup.clear();
  data.popup_rows.clear();
  if (!data.tool_root.empty() || !data.snapshot.center_rmb_popups) {
    return;
  }

  auto &menus = data.snapshot.menus;
  constexpr const char *popup_id = "@center.menu_sets";
  if (hotbox_find_node(menus, popup_id)) {
    return;
  }
  std::vector<std::string> selected;
  for (const std::string &row : data.snapshot.rows) {
    if ((row == "modeling" || row == "rigging" || row == "animation" || row == "fx" ||
         row == "rendering") &&
        std::any_of(menus.begin(), menus.end(), [&](const MenuNode &root) {
          return root.id == row && root.kind == MenuKind::Menu && root.enabled &&
                 !root.children.empty();
        }))
    {
      selected.push_back(row);
    }
    else {
      data.popup_rows.push_back(row);
    }
  }
  if (selected.empty()) {
    return;
  }
  if (selected.size() == 1) {
    data.center_popup = selected.front();
    return;
  }

  MenuNode popup{};
  popup.id = popup_id;
  popup.label = "Menu Sets";
  popup.kind = MenuKind::Menu;
  popup.enabled = true;
  popup.presentation = "list";
  for (const std::string &id : selected) {
    const auto root = std::find_if(
        menus.begin(), menus.end(), [&](const MenuNode &node) { return node.id == id; });
    popup.children.push_back(std::move(*root));
    menus.erase(root);
  }
  data.center_popup = popup.id;
  menus.push_back(std::move(popup));
}

/* Resolve visible command hints in the source region, never in the transient drawing context.
 * Index only the effective configuration. A candidate still has to pass the real handler lookup. */
static void cache_shortcuts(bContext *C, HotboxData &data)
{
  if (!data.menu_layout.supported || data.graph_space || data.open_path.empty() ||
      CTX_wm_window(C) != data.window || CTX_wm_area(C) != data.area ||
      CTX_wm_region(C) != data.region || CTX_data_mode_enum(C) != data.mode ||
      !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026"))
  {
    return;
  }
  for (const MenuRect &rect : data.menu_layout.rects) {
    if (!rect.native_menu || rect.native_menu_standalone || rect.option_box || rect.tear_off ||
        rect.direction_label || rect.retained_only || !rect.interactive)
    {
      continue;
    }
    const MenuNode *node = hotbox_find_node(data.snapshot.menus, rect.id);
    if (!node || node->kind != MenuKind::Command || !node->enabled || node->command.empty() ||
        node->id.ends_with(".options"))
    {
      continue;
    }
    if (!data.shortcut_indexed) {
      wmWindowManager *wm = CTX_wm_manager(C);
      if (!wm || !wm->runtime || !wm->runtime->userconf) {
        return;
      }
      for (const wmKeyMap &map : wm->runtime->userconf->keymaps) {
        if ((map.flag & KEYMAP_MODAL) || (map.spaceid && map.spaceid != SPACE_VIEW3D)) {
          continue;
        }
        for (const wmKeyMapItem &item : map.items) {
          if ((item.flag & KMI_INACTIVE) || !item.ptr || !strstr(item.idname, "_OT_axismeld_")) {
            continue;
          }
          PropertyRNA *prop = RNA_struct_find_property(item.ptr, "command");
          if (prop && RNA_property_type(prop) == PROP_STRING) {
            data.shortcut_candidates.insert(RNA_string_get(item.ptr, "command"));
          }
        }
      }
      data.shortcut_indexed = true;
    }
    if (data.shortcut_candidates.erase(node->command) != 0) {
      if (auto shortcut = ui::axismeld_command_shortcut(C, node->command)) {
        data.command_shortcuts.emplace(node->command, std::move(*shortcut));
      }
    }
    if (data.shortcut_candidates.empty()) {
      return;
    }
  }
}

static bool refresh(bContext *C, HotboxData &data, const bool opening_tool = false,
                    const char *page = nullptr)
{
  MenuSnapshot next;
  std::string error;
  if (!data.key_origin.empty()) {
    if (!opening_tool || !post_key_mark(C, data, next) || !source_context(C, data)) {
      return false;
    }
    install_snapshot(data, std::move(next));
    hotbox_measure(data);
    hotbox_layout(data);
    cache_shortcuts(C, data);
    return data.menu_layout.supported;
  }
  const bool personal = personal_marking_root(data.tool_root);
  const bool direct_page = data.tool_root == "tools.select" || data.tool_root == "tools.move" ||
                           data.tool_root == "tools.rotate" || data.tool_root == "tools.scale" ||
                           data.tool_root == "tools.component_mask" ||
                           data.tool_root == "tools.polygon_mask" || data.tool_root == history_root;
  const std::string json = personal ?
                               axismeld_hotbox_refresh(C, false, false, 0, data.tool_root.c_str()) :
                               axismeld_hotbox_refresh(C, data.tool_root.empty(), false, 0,
                                                       nullptr, nullptr,
                                                       direct_page ? data.tool_root.c_str() : page);
  if (!parse_menu_snapshot(json, next, error) || (personal && !source_context(C, data))) {
    return false;
  }
  if (hotbox_find_node(next.menus, control_rmb_root) ||
      hotbox_find_node(next.menus, control_rmb_menu) || !bezier_snapshot_allowed(next))
  {
    return false;
  }
  if (opening_tool) {
    const MenuNode *root = radial_root(next, data.tool_root);
    if (!root || hotbox_find_node(next.menus, empty_rmb_root) ||
        (data.history_session && !history_tree_allowed(*root)))
    {
      return false;
    }
  }
  install_snapshot(data, std::move(next));
  hotbox_measure(data);
  hotbox_layout(data);
  cache_shortcuts(C, data);
  return data.menu_layout.supported;
}

/* A held tool key owns multiple mouse strokes, just as Space owns multiple view strokes. */
static void rearm_tool(bContext *C, HotboxData &data)
{
  remove_draw_callback(C, data);
  data.dwell.clear();
  data.cascade_deadline = 0;
  data.radial_centers.clear();
  data.painted_ring.clear();
  data.tool_shown = false;
  data.active_mouse = 0;
  data.open_path.clear();
  data.companion_path.clear();
  data.return_path.clear();
  data.scroll_offsets.clear();
  data.center_return_armed = false;
  data.hover_id.clear();
  data.hover_depth = -1;
  data.pending_leaf.clear();
  data.navigation_consumed = false;
  data.menu_entered_on_press = false;
  data.mouse_moved_since_press = false;
  if (source_live(C, data)) {
    ED_region_tag_redraw(data.region);
  }
}

static bool tool_command_rearms(const std::string_view command)
{
  // These adapters execute synchronously without changing the mode or viewport topology.
  // Keep the default close-before-dispatch policy for all other and future commands.
  constexpr std::string_view commands[] = {
#include "view3d_axismeld_tool_commands.inc"
      "orientation.move.world", "orientation.move.object", "orientation.move.normal",
      "orientation.move.parent", "orientation.move.gimbal",
      "orientation.move.view", "orientation.rotate.world", "orientation.rotate.object",
      "orientation.rotate.normal", "orientation.rotate.view", "orientation.rotate.gimbal",
      "orientation.scale.world", "orientation.scale.object", "orientation.scale.normal",
      "orientation.scale.parent", "orientation.scale.gimbal",
      "orientation.scale.view", "selection.marquee", "selection.lasso", "selection.paint",
      "pivot.median", "pivot.individual", "pivot.cursor", "pivot.bounds", "pivot.active",
      "selection.clear", "selection.select_all", "snap.enabled"};
  return std::find(std::begin(commands), std::end(commands), command) != std::end(commands);
}

static bool component_target_valid(bContext *C, const Base *base)
{
  return base && base->object->type == OB_MESH &&
         base->object->mode == OB_MODE_OBJECT && BASE_SELECTABLE(CTX_wm_view3d(C), base) &&
         !ED_view3d_axismeld_camera_hidden(C, base->object) &&
         ID_IS_EDITABLE(base->object) && base->object->data &&
         ID_IS_EDITABLE(base->object->data) && !ID_IS_OVERRIDE_LIBRARY(base->object) &&
         !ID_IS_OVERRIDE_LIBRARY(base->object->data);
}

static bool empty_object_selection(bContext *C)
{
  if (CTX_data_mode_enum(C) != CTX_MODE_OBJECT) {
    return false;
  }
  ViewLayer *view_layer = CTX_data_view_layer(C);
  BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), view_layer);
  for (const Base &base : *BKE_view_layer_object_bases_get(view_layer)) {
    if (base.flag & BASE_SELECTED) {
      return false;
    }
  }
  return true;
}

/* Full base selection, including hidden bases: never silently trim an editing set. */
static bool object_selection_signature(
    bContext *C,
    std::vector<std::pair<unsigned int, unsigned int>> &selection,
    unsigned int &active_uid,
    bool *r_projection_only = nullptr)
{
  if (CTX_data_mode_enum(C) != CTX_MODE_OBJECT || !ID_IS_EDITABLE(CTX_data_scene(C))) {
    return false;
  }
  ViewLayer *view_layer = CTX_data_view_layer(C);
  BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), view_layer);
  Base *active = CTX_data_active_base(C);
  active_uid = active ? active->object->id.session_uid : 0;
  int curves = 0;
  for (const Base &base : *BKE_view_layer_object_bases_get(view_layer)) {
    if (!(base.flag & BASE_SELECTED)) {
      continue;
    }
    const Object *ob = base.object;
    const bool curve = ob->type == OB_CURVES_LEGACY && ob->mode == OB_MODE_OBJECT &&
                       ob->data && BASE_SELECTABLE(CTX_wm_view3d(C), &base) &&
                       !ED_view3d_axismeld_camera_hidden(C, ob) &&
                       ID_IS_EDITABLE(ob) && ID_IS_EDITABLE(ob->data) &&
                       !ID_IS_OVERRIDE_LIBRARY(ob) && !ID_IS_OVERRIDE_LIBRARY(ob->data);
    if (curve) { curves++; }
    if ((!curve && !component_target_valid(C, &base)) ||
        !BASE_VISIBLE(CTX_wm_view3d(C), &base))
    {
      return false;
    }
    selection.emplace_back(base.object->id.session_uid,
                           static_cast<ID *>(base.object->data)->session_uid);
  }
  std::sort(selection.begin(), selection.end());
  if (r_projection_only) { *r_projection_only = curves != 0; }
  if (curves > 0 && (curves > 8 || selection.size() != size_t(curves + 1))) {
    return false;
  }
  return selection.empty() || (active && (active->flag & BASE_SELECTED));
}

static bool object_modeling_context(bContext *C, const HotboxData &data)
{
  std::vector<std::pair<unsigned int, unsigned int>> selection;
  unsigned int active_uid = 0;
  if (!object_selection_signature(C, selection, active_uid) ||
      selection != data.object_selection || active_uid != data.object_active_uid)
  {
    return false;
  }
  if (!data.object_target_uid) {
    return !selection.empty();
  }
  for (Base &base : *BKE_view_layer_object_bases_get(CTX_data_view_layer(C))) {
    if (base.object->id.session_uid == data.object_target_uid) {
      return component_target_valid(C, &base) && BASE_VISIBLE(CTX_wm_view3d(C), &base) &&
             static_cast<ID *>(base.object->data)->session_uid == data.object_target_data_uid;
    }
  }
  return false;
}

/* Capture the complete selection without filtering other object types or changing flags. */
static void component_selection_signature(
    bContext *C,
    std::vector<std::pair<unsigned int, unsigned int>> &selection,
    unsigned int &active_uid,
    bool *r_camera_hidden_mesh = nullptr)
{
  ViewLayer *layer = CTX_data_view_layer(C);
  BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), layer);
  const Base *active = CTX_data_active_base(C);
  active_uid = active ? active->object->id.session_uid : 0;
  for (const Base &base : *BKE_view_layer_object_bases_get(layer)) {
    if (base.flag & BASE_SELECTED) {
      if (r_camera_hidden_mesh && base.object->type == OB_MESH &&
          ED_view3d_axismeld_camera_hidden(C, base.object))
      {
        *r_camera_hidden_mesh = true;
      }
      selection.emplace_back(base.object->id.session_uid,
          base.object->data ? static_cast<ID *>(base.object->data)->session_uid : 0);
    }
  }
  std::sort(selection.begin(), selection.end());
}

/** Resolve again at release. Neither the display label nor the previous Base pointer is an ID. */
static Base *component_captured_base(bContext *C,
                                     const HotboxData &data,
                                     const bool enter_edit = false)
{
  if (!data.component_target_uid || !data.component_data_uid ||
      CTX_data_mode_enum(C) != CTX_MODE_OBJECT ||
      CTX_data_view_layer(C) != data.component_view_layer) {
    return nullptr;
  }
  std::vector<std::pair<unsigned int, unsigned int>> selection;
  unsigned int active_uid = 0;
  /* A hidden selected mesh would enter multi-object edit along with the picked mesh.
   * Do not silently deselect it or expose its geometry by switching modes. */
  bool hidden_mesh = false;
  component_selection_signature(C, selection, active_uid, enter_edit ? &hidden_mesh : nullptr);
  if (hidden_mesh || active_uid != data.component_active_uid || selection != data.component_selection) {
    return nullptr;
  }
  for (Base &base : *BKE_view_layer_object_bases_get(data.component_view_layer)) {
    if (base.object->id.session_uid == data.component_target_uid) {
      return component_target_valid(C, &base) && BASE_VISIBLE(CTX_wm_view3d(C), &base) &&
                     static_cast<ID *>(base.object->data)->session_uid == data.component_data_uid ?
                 &base : nullptr;
    }
  }
  return nullptr;
}

static wmOperatorStatus component_material_invoke(bContext *C,
                                                 const bool faces,
                                                 const std::string &command,
                                                 const std::string &uid,
                                                 const std::string &name)
{
  const char *operator_id = faces ? "MESH_OT_axismeld_face_assign_material" :
                                    "OBJECT_OT_axismeld_context_assign_material";
  if (!WM_operatortype_find(operator_id, true)) {
    return OPERATOR_CANCELLED;
  }
  PointerRNA props = WM_operator_properties_create(operator_id);
  for (const char *key : {"command", "quick_uid", "quick_name"}) {
    PropertyRNA *prop = RNA_struct_find_property(&props, key);
    if (!prop || RNA_property_type(prop) != PROP_STRING) {
      WM_operator_properties_free(&props);
      return OPERATOR_CANCELLED;
    }
  }
  RNA_string_set(&props, "command", command.c_str());
  RNA_string_set(&props, "quick_uid", uid.c_str());
  RNA_string_set(&props, "quick_name", name.c_str());
  const wmOperatorStatus result = WM_operator_name_call(
      C, operator_id, wm::OpCallContext::InvokeDefault, &props, nullptr);
  WM_operator_properties_free(&props);
  return (result & OPERATOR_RUNNING_MODAL) ? OPERATOR_FINISHED : result;
}

static bool component_face_material_command(const std::string_view command)
{
  return command == "context.assign_new_material" || command == "context.assign_surface_material" ||
         command == "context.assign_existing_material" || command == "context.assign_favorite_material" ||
         command == "context.material_favorites" || command == "context.material_attributes";
}

static bool component_selected_context(bContext *C, const HotboxData &data)
{
  Base *target = data.component_selected_target ? component_captured_base(C, data) : nullptr;
  return target && target == CTX_data_active_base(C) && (target->flag & BASE_SELECTED);
}

static bool select_captured_object(bContext *C, const HotboxData &data, const bool hierarchy)
{
  Base *target = component_captured_base(C, data);
  if (!target) {
    return false;
  }
  View3D *view = CTX_wm_view3d(C);
  bool changed = target != CTX_data_active_base(C);
  std::unordered_map<const Object *, bool> included;
  included[target->object] = true;
  std::vector<const Object *> path;
  for (Base &base : *BKE_view_layer_object_bases_get(data.component_view_layer)) {
    if (!BASE_VISIBLE(view, &base) || !BASE_SELECTABLE(view, &base) ||
        ED_view3d_axismeld_camera_hidden(C, base.object))
    {
      continue;
    }
    bool wanted = &base == target;
    if (hierarchy && !wanted) {
      // Follow parents through excluded collections, but only select accessible bases.
      path.clear();
      for (const Object *parent = base.object; parent; parent = parent->parent) {
        const auto [it, inserted] = included.emplace(parent, false);
        if (!inserted) {
          wanted = it->second;
          break;
        }
        path.push_back(parent);
      }
      if (wanted) {
        for (const Object *item : path) {
          included[item] = true;
        }
      }
    }
    if (wanted != bool(base.flag & BASE_SELECTED)) {
      ed::object::base_select(&base, wanted ? ed::object::BA_SELECT : ed::object::BA_DESELECT);
      changed = true;
    }
  }
  if (changed) {
    ed::object::base_activate(C, target);
    DEG_id_tag_update(&CTX_data_scene(C)->id, ID_RECALC_SELECT);
    WM_event_add_notifier(C, NC_SCENE | ND_OB_SELECT, CTX_data_scene(C));
    ED_outliner_select_sync_from_object_tag(C);
    ED_undo_push(C, hierarchy ? "Select Hierarchy" : "Select Object");
  }
  return true;
}

static HistorySelectionSignature history_context(bContext *C)
{
  HistorySelectionSignature signature;
  component_selection_signature(C, signature.selected, signature.active_uid);
  const Base *active = CTX_data_active_base(C);
  signature.active_data_uid = active && active->object->data ?
                                  static_cast<ID *>(active->object->data)->session_uid : 0;
  return signature;
}

static wmOperatorStatus dispatch_object_modeling(bContext *C,
                                                const std::string &command,
                                                const unsigned int target_uid)
{
  const bool action = command.starts_with("object.modeling_");
  const bool retopology = command == "mesh.retopologize_copy" || command == "mesh.retopologize_copy.options";
  const bool settings = command.starts_with("tool.mesh_") && command.ends_with(".options");
  const bool inspect = command == "mesh.cleanup_selection.options";
  const bool unsmooth = command == "mesh.object_unsmooth" || command == "mesh.object_unsmooth.options";
  const char *operator_id = unsmooth ? "OBJECT_OT_axismeld_object_unsmooth" :
                            inspect ? "OBJECT_OT_axismeld_object_cleanup" :
                            settings ? "MESH_OT_axismeld_mesh_tool_settings" :
                            retopology ? "OBJECT_OT_axismeld_object_retopology" :
                            command == "object.modeling_edge_display" ?
                                "VIEW3D_OT_axismeld_object_edge_display" :
                            action ? "OBJECT_OT_axismeld_object_modeling_action" :
                                     "OBJECT_OT_axismeld_object_modeling_tool";
  if (!WM_operatortype_find(operator_id, true)) {
    return OPERATOR_CANCELLED;
  }
  PointerRNA props = WM_operator_properties_create(operator_id);
  const std::string target_text = target_uid ? std::to_string(target_uid) : "";
  if (retopology || inspect || unsmooth) {
    RNA_boolean_set(&props, "show_options", command.ends_with(".options"));
  }
  else {
    RNA_string_set(&props, "command", command.c_str());
  }
  RNA_string_set(&props, "target_uid", target_text.c_str());
  /* Direct outer UNDO operator keeps captured preselection inside the undo boundary. */
  const bool invoke = inspect || retopology || unsmooth ||
                      (action && (command.ends_with("_options") || command == "object.modeling_extrude"));
  const wmOperatorStatus result = WM_operator_name_call(
      C, operator_id, invoke ? wm::OpCallContext::InvokeDefault : wm::OpCallContext::ExecDefault,
      &props, nullptr);
  WM_operator_properties_free(&props);
  // The child dialog owns its own handler after the hotbox has been cleaned up.
  return (result & OPERATOR_RUNNING_MODAL) ? OPERATOR_FINISHED : result;
}

static bool component_command(const std::string &command)
{
  return command == "selection.vertex_mode" || command == "selection.edge_mode" ||
         command == "selection.face_mode" || command == "selection.multi_component" ||
         command == "mode.object";
}

static void enable_component_target_commands(std::vector<MenuNode> &nodes)
{
  for (MenuNode &node : nodes) {
    if (node.id == "context.components") {
      for (MenuNode &child : node.children) {
        if (child.kind == MenuKind::Command && component_command(child.command)) {
          child.enabled = true;
          child.reason.clear();
        }
      }
      return;
    }
    enable_component_target_commands(node.children);
  }
}

static bool commit_component_target(bContext *C, const HotboxData &data, const bool enter_edit)
{
  if (!data.component_target_uid) {
    return true;  // Edit Mesh keeps its existing native editing set.
  }
  ViewLayer *view_layer = CTX_data_view_layer(C);
  Base *target = component_captured_base(C, data, enter_edit);
  if (!target) {
    return false;
  }
  if (!(target->flag & BASE_SELECTED)) {
    for (Base &base : *BKE_view_layer_object_bases_get(view_layer)) {
      if ((base.flag & BASE_SELECTED) && !ED_view3d_axismeld_camera_hidden(C, base.object)) {
        ed::object::base_select(&base, ed::object::BA_DESELECT);
      }
    }
    ed::object::base_select(target, ed::object::BA_SELECT);
  }
  ed::object::base_activate(C, target);
  DEG_id_tag_update(&CTX_data_scene(C)->id, ID_RECALC_SELECT);
  WM_event_add_notifier(C, NC_SCENE | ND_OB_SELECT, CTX_data_scene(C));
  ED_outliner_select_sync_from_object_tag(C);
  return true;
}

static Object *panel_camera(bContext *C)
{
  const RegionView3D *rv3d = CTX_wm_region_view3d(C);
  Object *camera = CTX_wm_view3d(C)->camera;
  return rv3d && rv3d->persp == RV3D_CAMOB && !rv3d->smooth_timer &&
                 !(rv3d->rflag & RV3D_NAVIGATING) && camera && camera->type == OB_CAMERA &&
                 camera->data && GS(camera->data->name) == ID_CA ?
             camera :
             nullptr;
}

static bool show_camera_data(bContext *C, ID *data)
{
  /* Reuse only a visible exact match. Never retarget another editor or clear its search. */
  for (wmWindow &win : CTX_wm_manager(C)->windows) {
    bScreen *screen = WM_window_get_active_screen(&win);
    if (!screen || screen->temp || !win.runtime || !win.runtime->ghostwin ||
        win.scene != CTX_data_scene(C))
    {
      continue;
    }
    for (ScrArea &area : screen->areabase) {
      if (area.spacetype != SPACE_PROPERTIES) {
        continue;
      }
      SpaceProperties *props = area.spacedata.first_as<SpaceProperties>();
      const ARegion *region = BKE_area_find_region_type(&area, RGN_TYPE_WINDOW);
      if (props && region && region->runtime && region->runtime->visible && region->winx > 1 &&
          region->winy > 1 &&
          props->pinid == data && (props->flag & SB_PIN_CONTEXT) &&
          props->mainb == BCONTEXT_DATA && !ED_buttons_search_string_length(props))
      {
        wm_window_raise(&win);
        return true;
      }
    }
  }

  wmWindow *source = CTX_wm_window(C);
  ScrArea *source_area = CTX_wm_area(C);
  ARegion *source_region = CTX_wm_region(C);
  const rcti rect = {0, int(22 * UI_UNIT_X), 0, int(32 * UI_UNIT_Y)};
  wmWindow *win = WM_window_open(
      C, nullptr, &rect, SPACE_PROPERTIES, false, false, false, WIN_ALIGN_PARENT_CENTER, nullptr, nullptr);
  bool visible = false;
  if (win) {
    ScrArea *area = WM_window_get_active_screen(win)->areabase.first();
    if (area && area->spacetype == SPACE_PROPERTIES) {
      SpaceProperties *props = area->spacedata.first_as<SpaceProperties>();
      props->pinid = data;
      props->flag |= SB_PIN_CONTEXT;
      props->mainb = props->mainbuser = BCONTEXT_DATA;
      visible = true;
      ED_area_tag_redraw(area);
    }
  }
  CTX_wm_window_set(C, source);
  CTX_wm_area_set(C, source_area);
  CTX_wm_region_set(C, source_region);
  return visible;
}

/* A closing modal operator unconditionally releases the window cursor grab. Start Fly/Walk
 * from a one-shot UI handler on the later trigger release, after the hotbox has retired.
 * Also wait here before opening a copy so a new window cannot steal the trigger release. */
struct PanelArrangement {
  const char *command, *row, *op;
};
static constexpr PanelArrangement arrangements[] = {
    {"panel.tear_off", "maya.pane.panels.tear_off", "VIEW3D_OT_axismeld_detach_panel"},
    {"panel.two_panes_side_by_side", "maya.pane.panels.layouts.two_panes_side_by_side", "VIEW3D_OT_axismeld_side_by_side"},
    {"panel.two_panes_stacked", "maya.pane.panels.layouts.two_panes_stacked", "VIEW3D_OT_axismeld_stacked"},
    {"panel.three_panes_split_top", "maya.pane.panels.layouts.three_panes_split_top", "VIEW3D_OT_axismeld_split_top"},
    {"panel.three_panes_split_bottom", "maya.pane.panels.layouts.three_panes_split_bottom", "VIEW3D_OT_axismeld_split_bottom"},
    {"panel.three_panes_split_left", "maya.pane.panels.layouts.three_panes_split_left", "VIEW3D_OT_axismeld_split_left"},
    {"panel.three_panes_split_right", "maya.pane.panels.layouts.three_panes_split_right", "VIEW3D_OT_axismeld_split_right"},
    {"panel.next_arrangement", "maya.pane.panels.layouts.next_arrangement", "VIEW3D_OT_axismeld_next_arrangement"},
    {"panel.previous_arrangement", "maya.pane.panels.layouts.previous_arrangement", "VIEW3D_OT_axismeld_previous_arrangement"},
};
struct CameraBackgroundAction {
  const char *command, *row;
};
static constexpr CameraBackgroundAction background_actions[] = {
    {"view.import_image", "maya.pane.view.image_plane.import_image"},
    {"view.import_movie", "maya.pane.view.image_plane.import_movie"},
    {"view.image_plane_attributes", "maya.pane.view.image_plane.image_plane_attributes"},
};

struct NavigationRelease {
  int trigger;
  bool walk;
  bool copy_panel;
  unsigned int camera_uid, camera_data_uid;
  eContextObjectMode mode;
  unsigned int scene_uid, screen_uid, workspace_uid;
  ScrArea *area;
  ARegion *region;
  View3D *space;
  double deadline;
  const CameraDrag *drag;
  std::string tool;
  const PanelArrangement *arrangement;
  const CameraBackgroundAction *background = nullptr;
  bool waiting = false;
  bool entered = true;
  float angle_scale = 1.0f;
};

static void navigation_remove(bContext *C, void *userdata)
{
  std::unique_ptr<NavigationRelease> owner(static_cast<NavigationRelease *>(userdata));
  if (owner->waiting && C && CTX_wm_window(C) && CTX_wm_window(C)->modalcursor == WM_CURSOR_CROSS) {
    WM_cursor_modal_restore(CTX_wm_window(C));
  }
}

static int navigation_release(bContext *C, const wmEvent *event, void *userdata);

static bool camera_drag_allowed(bContext *C)
{
  if (!modeling_menu_poll(C) || CTX_data_mode_enum(C) != CTX_MODE_OBJECT) {
    return false;
  }
  for (const wmEventHandler &handler : CTX_wm_window(C)->runtime->modalhandlers) {
    if (handler.type == WM_HANDLER_TYPE_OP && reinterpret_cast<const wmEventHandler_Op &>(handler).op) {
      return false;
    }
  }
  int views = 0;
  for (const ARegion &region : CTX_wm_area(C)->regionbase) {
    views += region.regiontype == RGN_TYPE_WINDOW;
  }
  const View3D &view = *CTX_wm_view3d(C);
  const RegionView3D &rv = *CTX_wm_region_view3d(C);
  return views == 1 && rv.persp == RV3D_PERSP && !rv.sms && !rv.smooth_timer && !RV3D_LOCK_FLAGS(&rv) &&
         !(rv.rflag & (RV3D_NAVIGATING | RV3D_CLIPPING)) && !view.localvd && !rv.localvd &&
         !view.ob_center && !view.ob_center_cursor && !(view.flag2 & V3D_LOCK_CAMERA) &&
         !(view.flag & (V3D_XR_SESSION_MIRROR | V3D_XR_SESSION_SURFACE));
}

/* Angle tools share the normal camera-tool arming and input lifetime. A stroke
 * rotates the free viewport only. Do not edit camera data, selection or U. */
struct CameraAngleStroke {
  unsigned int screen_uid;
  unsigned int workspace_uid;
  unsigned int scene_uid;
  ScrArea *area;
  ARegion *region;
  View3D *space;
  RegionView3D *owner;
  eRegionView3D_View original_view;
  float quat[4];
  float ofs[3];
  float pivot[3];
  float dist;
  float sensitivity;
  float reverse;
  bool at_eye;
  int prev[2];
  double travel[2] = {};
  int constraint = -1;
};

static void camera_angle_finish(bContext *C, wmOperator *op, const bool cancel)
{
  std::unique_ptr<CameraAngleStroke> stroke(static_cast<CameraAngleStroke *>(op->customdata));
  op->customdata = nullptr;
  if (!stroke || !C || !CTX_data_main(C)) {
    return;
  }
  /* The originating screen can be inactive or its editor can have changed. Locate
   * the original space before following any stored area/region identity. */
  bScreen *screen = reinterpret_cast<bScreen *>(
      BKE_libblock_find_session_uid(CTX_data_main(C), ID_SCR, stroke->screen_uid));
  if (!screen || BLI_findindex(&screen->areabase, stroke->area) < 0 ||
      BLI_findindex(&stroke->area->spacedata, reinterpret_cast<SpaceLink *>(stroke->space)) < 0)
  {
    return;
  }
  const bool active = stroke->area->spacedata.first() == reinterpret_cast<SpaceLink *>(stroke->space);
  const bool found = active ? BLI_findindex(&stroke->area->regionbase, stroke->region) >= 0 :
                              BLI_findindex(&stroke->space->regionbase, stroke->region) >= 0;
  if (!found || stroke->region->regiondata != stroke->owner) {
    return;
  }
  RegionView3D &rv = *stroke->owner;
  rv.rflag &= ~RV3D_NAVIGATING;
  if (cancel && rv.persp == RV3D_PERSP && rv.dist == stroke->dist) {
    copy_qt_qt(rv.viewquat, stroke->quat);
    copy_v3_v3(rv.ofs, stroke->ofs);
    rv.view = stroke->original_view;
  }
  if (!cancel && active && stroke->region == CTX_wm_region(C)) {
    axismeld_view_history_draw(C, stroke->region);
  }
  rv.rflag |= RV3D_GPULIGHT_UPDATE;
  ED_region_tag_redraw(stroke->region);
}

static void camera_angle_cancel(bContext *C, wmOperator *op)
{
  camera_angle_finish(C, op, true);
}

static wmOperatorStatus camera_angle_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  if (!event || event->type != LEFTMOUSE || !ELEM(event->val, KM_PRESS, KM_DBL_CLICK) ||
      (event->modifier & ~KM_SHIFT) || !camera_drag_allowed(C))
  {
    return OPERATOR_CANCELLED;
  }
  RegionView3D &rv = *CTX_wm_region_view3d(C);
  const float scale = RNA_float_get(op->ptr, "angle_scale");
  if (!std::isfinite(scale) || !std::isfinite(rv.dist) || rv.dist <= 0.0f ||
      !is_finite_v4(rv.viewquat) || !is_finite_v3(rv.ofs))
  {
    return OPERATOR_CANCELLED;
  }
  auto stroke = std::make_unique<CameraAngleStroke>();
  stroke->screen_uid = CTX_wm_screen(C)->id.session_uid;
  stroke->workspace_uid = CTX_wm_workspace(C)->id.session_uid;
  stroke->scene_uid = CTX_data_scene(C)->id.session_uid;
  stroke->area = CTX_wm_area(C);
  stroke->region = CTX_wm_region(C);
  stroke->space = CTX_wm_view3d(C);
  stroke->owner = &rv;
  stroke->original_view = rv.view;
  stroke->dist = rv.dist;
  stroke->at_eye = RNA_boolean_get(op->ptr, "at_eye");
  stroke->sensitivity = U.view_rotate_sensitivity_turntable * scale / UI_SCALE_FAC;
  stroke->reverse = (rv.persmat[2][1] < 0) ? -1.0f : 1.0f;
  copy_v2_v2_int(stroke->prev, event->xy);
  copy_qt_qt(stroke->quat, rv.viewquat);
  copy_v3_v3(stroke->ofs, rv.ofs);
  if (stroke->at_eye) {
    float view_to_world[4][4];
    ED_view3d_to_m4(view_to_world, rv.ofs, rv.viewquat, rv.dist, 0.0f);
    negate_v3_v3(stroke->pivot, view_to_world[3]);
  }
  axismeld_view_history_draw(C, stroke->region);
  rv.rflag |= RV3D_NAVIGATING;
  op->customdata = stroke.release();
  WM_event_add_modal_handler(C, op);
  return OPERATOR_RUNNING_MODAL;
}

static bool camera_angle_update(CameraAngleStroke &stroke, const wmEvent &event)
{
  const double dx = double(event.xy[0]) - stroke.prev[0];
  const double dy = double(event.xy[1]) - stroke.prev[1];
  copy_v2_v2_int(stroke.prev, event.xy);
  if (!(event.modifier & KM_SHIFT)) {
    stroke.constraint = -1;
  }
  else if (stroke.constraint < 0 && (dx != 0 || dy != 0)) {
    stroke.constraint = std::abs(dx) >= std::abs(dy) ? 0 : 1;
  }
  if (stroke.constraint != 1) {
    stroke.travel[0] += dx;
  }
  if (stroke.constraint != 0) {
    stroke.travel[1] += dy;
  }

  RegionView3D &rv = *stroke.owner;
  if (stroke.travel[0] == 0 && stroke.travel[1] == 0) {
    rv.view = stroke.original_view;
    copy_qt_qt(rv.viewquat, stroke.quat);
    copy_v3_v3(rv.ofs, stroke.ofs);
  }
  else {
    /* The view quaternion maps world to view. Compose vertical in display space
     * and horizontal around world up, always from the original rotation. */
    float yaw[4], pitch[4], local[4];
    axis_angle_to_quat_single(yaw, 'Z', float(stroke.travel[0] * stroke.sensitivity * stroke.reverse));
    axis_angle_to_quat_single(pitch, 'X', float(-stroke.travel[1] * stroke.sensitivity));
    mul_qt_qtqt(local, pitch, stroke.quat);
    mul_qt_qtqt(rv.viewquat, local, yaw);
    normalize_qt(rv.viewquat);
    rv.view = RV3D_VIEW_USER;
    if (stroke.at_eye) {
      view3d_orbit_apply_dyn_ofs(rv.ofs, stroke.ofs, stroke.quat, rv.viewquat, stroke.pivot);
    }
  }
  if (!is_finite_v4(rv.viewquat) || !is_finite_v3(rv.ofs)) {
    return false;
  }
  ED_region_tag_redraw(stroke.region);
  return true;
}

static wmOperatorStatus camera_angle_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  auto &stroke = *static_cast<CameraAngleStroke *>(op->customdata);
  if (event->type == WINDEACTIVATE || ELEM(event->type, EVT_ESCKEY, RIGHTMOUSE) ||
      CTX_wm_area(C) != stroke.area || CTX_wm_region(C) != stroke.region ||
      CTX_wm_view3d(C) != stroke.space || CTX_wm_region_view3d(C) != stroke.owner ||
      !CTX_wm_screen(C) || CTX_wm_screen(C)->id.session_uid != stroke.screen_uid ||
      !CTX_wm_workspace(C) || CTX_wm_workspace(C)->id.session_uid != stroke.workspace_uid ||
      !CTX_data_scene(C) || CTX_data_scene(C)->id.session_uid != stroke.scene_uid ||
      CTX_data_mode_enum(C) != CTX_MODE_OBJECT || stroke.owner->persp != RV3D_PERSP ||
      stroke.owner->dist != stroke.dist || RV3D_LOCK_FLAGS(stroke.owner))
  {
    camera_angle_cancel(C, op);
    /* Let the waiting handler also release the crosshair. */
    return OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH;
  }
  const bool release = event->type == LEFTMOUSE && event->val == KM_RELEASE;
  if ((event->type == MOUSEMOVE || release) && !camera_angle_update(stroke, *event)) {
    camera_angle_cancel(C, op);
    return OPERATOR_CANCELLED;
  }
  if (release) {
    camera_angle_finish(C, op, false);
    return OPERATOR_FINISHED;
  }
  if (ELEM(event->type, EVT_LEFTSHIFTKEY, EVT_RIGHTSHIFTKEY)) {
    stroke.constraint = -1;
  }
  else if (ISKEYBOARD(event->type) && event->val == KM_PRESS) {
    camera_angle_finish(C, op, false);
    return OPERATOR_FINISHED | OPERATOR_PASS_THROUGH;
  }
  return OPERATOR_RUNNING_MODAL;
}

static void define_angle_scale(wmOperatorType *ot)
{
  PropertyRNA *prop = RNA_def_float(
      ot->srna, "angle_scale", 1.0f, 0.01f, 10.0f, "Angle Scale", "", 0.01f, 10.0f);
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}

/* Install below the next native modal operator. Its release ends just one stroke.
 * A new non-navigation input ends this local tool and still reaches the ordinary keymap. */
static void arm_camera_drag(wmWindow *win, NavigationRelease *pending)
{
  pending->waiting = true;
  WM_cursor_modal_set(win, WM_CURSOR_CROSS);
  WM_event_add_ui_handler(nullptr,
                          &win->runtime->modalhandlers,
                          navigation_release,
                          navigation_remove,
                          pending,
                          WM_HANDLER_ACCEPT_DBL_CLICK);
}

static wmOperatorStatus camera_drag_exec(bContext *C, wmOperator *op)
{
  wmWindow *win = CTX_wm_window(C);
  const bToolRef *active = WM_toolsystem_ref_from_context(C);
  const std::string key = RNA_string_get(op->ptr, "action");
  if (!active || win->modalcursor || !camera_drag_allowed(C)) {
    return OPERATOR_CANCELLED;
  }
  for (const CameraDrag &drag : camera_drags) {
    if (key == drag.command) {
      auto *pending = new NavigationRelease{0,
                                            false,
                                            false,
                                            0,
                                            0,
                                            CTX_MODE_OBJECT,
                                            CTX_data_scene(C)->id.session_uid,
                                            CTX_wm_screen(C)->id.session_uid,
                                            CTX_wm_workspace(C)->id.session_uid,
                                            CTX_wm_area(C),
                                            CTX_wm_region(C),
                                            CTX_wm_view3d(C),
                                            0,
                                            &drag,
                                            active->idname};
      pending->entered = false;
      pending->angle_scale = RNA_float_get(op->ptr, "angle_scale");
      arm_camera_drag(win, pending);
      return OPERATOR_FINISHED;
    }
  }
  return OPERATOR_CANCELLED;
}

static int navigation_release(bContext *C, const wmEvent *event, void *userdata)
{
  auto &pending = *static_cast<NavigationRelease *>(userdata);
  const bool trigger = event->type == pending.trigger;
  const bool released = !pending.waiting && trigger && event->val == KM_RELEASE;
  const bool angle = pending.drag && pending.drag->pivot != AnglePivot::Native;
  const bool start = pending.waiting && event->type == LEFTMOUSE &&
                     ELEM(event->val, KM_PRESS, KM_DBL_CLICK) &&
                     (angle ? !(event->modifier & ~KM_SHIFT) : !event->modifier) &&
                     !event->keymodifier && !event->customdata;
  const bool expired = !pending.waiting && BLI_time_now_seconds() > pending.deadline;
  const bool in_region = CTX_wm_area(C) == pending.area && CTX_wm_region(C) == pending.region;
  pending.entered |= in_region;
  const bool left_view = pending.waiting && event->type == MOUSEMOVE &&
                         (CTX_wm_area(C) != pending.area || (pending.entered && !in_region));
  if (!expired && !left_view && event->type != WINDEACTIVATE && !released && !start) {
    if (angle && pending.waiting && ELEM(event->type, EVT_LEFTSHIFTKEY, EVT_RIGHTSHIFTKEY)) {
      return WM_UI_HANDLER_CONTINUE;
    }
    if (trigger && event->val == KM_PRESS && (event->flag & WM_EVENT_IS_REPEAT)) {
      return WM_UI_HANDLER_BREAK;
    }
    if (!ELEM(event->val, KM_PRESS, KM_DBL_CLICK)) {
      return WM_UI_HANDLER_CONTINUE;
    }
  }

  wmWindow *win = CTX_wm_window(C);
  WM_event_remove_ui_handler(
      &win->runtime->modalhandlers, navigation_release, navigation_remove, userdata, false);
  std::unique_ptr<NavigationRelease> owner(static_cast<NavigationRelease *>(userdata));
  if (pending.waiting && win->modalcursor == WM_CURSOR_CROSS) {
    WM_cursor_modal_restore(win);
  }
  if (!released && !start) {
    return event->type == EVT_ESCKEY || (pending.waiting && event->type == RIGHTMOUSE) ?
               WM_UI_HANDLER_BREAK : WM_UI_HANDLER_CONTINUE;
  }

  /* The handler has no saved context. Compare identities against the live pointer region,
   * never dereference the previous area or region after the hotbox has closed. */
  if (expired || !win->active || !modeling_menu_poll(C) || CTX_data_mode_enum(C) != pending.mode ||
      CTX_wm_area(C) != pending.area || CTX_wm_region(C) != pending.region ||
      CTX_wm_view3d(C) != pending.space || CTX_wm_screen(C)->id.session_uid != pending.screen_uid ||
      CTX_wm_workspace(C)->id.session_uid != pending.workspace_uid ||
      CTX_data_scene(C)->id.session_uid != pending.scene_uid)
  {
    return WM_UI_HANDLER_BREAK;
  }
  MenuSnapshot current;
  std::string error;
  if (!start && !parse_menu_snapshot(axismeld_hotbox_refresh(C, false), current, error)) {
    return WM_UI_HANDLER_BREAK;
  }
  if (pending.drag) {
    const CameraDrag &drag = *pending.drag;
    /* Resolve a hotbox leaf once on release. Subsequent presses use only the fixed
     * native table and live context. Avoid rebuilding every menu for each stroke. */
    if (released) {
      const MenuNode *item = hotbox_find_node(current.menus, drag.row);
      if (!item || !item->enabled || item->command != drag.command) {
        return WM_UI_HANDLER_BREAK;
      }
    }
    const bToolRef *active = WM_toolsystem_ref_from_context(C);
    if (!camera_drag_allowed(C) || !active || pending.tool != active->idname || win->modalcursor)
    {
      return WM_UI_HANDLER_BREAK;
    }
    const float angle_scale = pending.angle_scale;
    arm_camera_drag(win, owner.release());
    if (start) {
      /* Only the real left press can start an operation that ends on a left release. */
      if (angle) {
        PointerRNA props = WM_operator_properties_create(drag.op);
        RNA_boolean_set(&props, "at_eye", drag.pivot == AnglePivot::Eye);
        RNA_float_set(&props, "angle_scale", angle_scale);
        WM_operator_name_call(C, drag.op, wm::OpCallContext::InvokeDefault, &props, event);
        WM_operator_properties_free(&props);
      }
      else {
        WM_operator_name_call(C, drag.op, wm::OpCallContext::InvokeDefault, nullptr, event);
      }
    }
    return WM_UI_HANDLER_BREAK;
  }
  if (pending.camera_uid) {
    const char *row = pending.background ? pending.background->row :
                                           "maya.pane.view.camera_attribute_editor";
    const MenuNode *item = hotbox_find_node(current.menus, row);
    Object *camera = panel_camera(C);
    if (item && item->enabled && camera &&
        item->command == (pending.background ? pending.background->command : "view.camera_attribute_editor") &&
        camera->id.session_uid == pending.camera_uid &&
        camera->data->session_uid == pending.camera_data_uid)
    {
      if (!pending.background) {
        show_camera_data(C, camera->data);
      }
      else {
        const bool attributes = item->command == "view.image_plane_attributes";
        const char *idname = attributes ? "OBJECT_OT_axismeld_image_plane_attributes" :
                                          "OBJECT_OT_axismeld_camera_background";
        if (!WM_operatortype_find(idname, true)) {
          return WM_UI_HANDLER_BREAK;
        }
        const std::string token = std::to_string(pending.camera_uid) + "/" +
                                  std::to_string(pending.camera_data_uid);
        PointerRNA props = WM_operator_properties_create(idname);
        RNA_string_set(&props, "camera_token", token.c_str());
        if (!attributes) {
          RNA_boolean_set(&props, "movie", item->command == "view.import_movie");
        }
        WM_operator_name_call(C, idname, wm::OpCallContext::InvokeDefault, &props, event);
        WM_operator_properties_free(&props);
      }
    }
    return WM_UI_HANDLER_BREAK;
  }
  if (pending.arrangement) {
    const auto &layout = *pending.arrangement;
    const MenuNode *row = hotbox_find_node(current.menus, layout.row);
    if (row && row->enabled && row->command == layout.command) {
      WM_operator_name_call(C, layout.op, wm::OpCallContext::ExecDefault, nullptr, nullptr);
    }
    return WM_UI_HANDLER_BREAK;
  }
  if (pending.copy_panel) {
    const MenuNode *copy = hotbox_find_node(current.menus, "maya.pane.panels.tear_off_copy");
    /* area_dupli treats any customdata as an action-zone override of the source area. */
    if (copy && copy->enabled && copy->command == "panel.tear_off_copy" && !event->customdata) {
      WM_operator_name_call(C, "SCREEN_OT_area_dupli", wm::OpCallContext::InvokeDefault, nullptr, event);
    }
    return WM_UI_HANDLER_BREAK;
  }
  const MenuNode *item = hotbox_find_node(current.menus,
                                         pending.walk ? "maya.pane.view.camera_tools.walk_tool" :
                                                        "maya.pane.view.camera_tools.fly_tool");
  const RegionView3D *rv3d = CTX_wm_region_view3d(C);
  if (item && item->enabled && item->command == (pending.walk ? "view.walk" : "view.fly") &&
      rv3d && rv3d->persp == RV3D_PERSP && !rv3d->smooth_timer && !(rv3d->rflag & RV3D_NAVIGATING))
  {
    WM_operator_name_call(C,
                          pending.walk ? "VIEW3D_OT_walk" : "VIEW3D_OT_fly",
                          wm::OpCallContext::InvokeDefault,
                          nullptr,
                          event);
  }
  return WM_UI_HANDLER_BREAK;
}

/* Generated directly from the live tool. These actions never enter the generic
 * command dispatcher and no external snapshot supplies their meaning. */
static constexpr char loopcut_root[] = "tools.loopcut";
static constexpr char offset_root[] = "tools.offset_loop";
static constexpr char edge_slide_root[] = "tools.edge_slide";
static constexpr char quad_draw_root[] = "tools.quad_draw";
static constexpr char quad_draw_operator[] = "MESH_OT_axismeld_quad_draw";
static constexpr char connect_root[] = "tools.connect";
static constexpr char connect_operator[] = "MESH_OT_axismeld_connect_tool_commit";
static constexpr char crease_root[] = "tools.crease";
static constexpr char crease_operator[] = "MESH_OT_axismeld_crease_drag";
static constexpr char crease_sets_operator[] = "MESH_OT_axismeld_crease_quick_set";
static constexpr char weld_root[] = "tools.target_weld";
static constexpr char weld_operator[] = "MESH_OT_axismeld_target_weld";

static bool is_ring_menu(const std::string_view root)
{
  return root == loopcut_root || root == offset_root || root == edge_slide_root ||
         root == quad_draw_root || root == connect_root || root == weld_root ||
         root == crease_root || mesh_menu::supports(root);
}

static bool ring_can_browse(const std::string_view root, const wmEventHandler_Op &handler)
{
  /* Only Append can update a pending outline. Don't switch tools or change the
   * defaults underneath a native operation while it owns the pointer. */
  if (mesh_menu::supports(root)) {
    return root == "tools.append" && handler.op &&
           STREQ(handler.op->type->idname, "MESH_OT_axismeld_append_polygon");
  }
  return root != edge_slide_root && root != quad_draw_root && root != connect_root &&
         root != weld_root && root != crease_root;
}

static std::string_view ring_menu_root(const RingMenuState &state)
{
  if (!state.mesh.root.empty()) {
    return state.mesh.root;
  }
  if (state.crease) {
    return crease_root;
  }
  if (state.target_weld) {
    return weld_root;
  }
  if (state.connect) {
    return connect_root;
  }
  if (state.quad_draw) {
    return quad_draw_root;
  }
  return state.edge_slide ? edge_slide_root : (state.offset ? offset_root : loopcut_root);
}

enum class RingSetting {
  Slide = 0, Relative = 1, Equal = 2, Multiple = 3, Flip, Flow, More, Less, Auto,
  Smoothing, Half, Percent, Clamp, CorrectUV,
  AutoWeld, Extend, Relax,
  ConnectDrag, ConnectPreview,
  WeldCenter, WeldTarget, WeldUV, WeldReset,
  CreaseRelative, CreaseExtend, CreaseCreate, CreaseNamed, CreaseRecall,
};
struct RingChoice {
  const char *id, *direction, *en, *zh;
  RingSetting setting;
  int percent = 0;
  int mode = 0;
};

static constexpr RingChoice ring_choices[] = {
    {"tools.loopcut.relative", "N", "Relative", "按比例", RingSetting::Relative},
    {"tools.loopcut.equal", "E", "Equal Distance", "等距", RingSetting::Equal},
    {"tools.loopcut.multiple", "S", "Multiple", "多环", RingSetting::Multiple},
    {"tools.loopcut.slide", "W", "Native Slide", "原生滑移", RingSetting::Slide},
    {"tools.loopcut.flip", "NE", "Flip Side", "翻转参考侧", RingSetting::Flip},
    {"tools.loopcut.flow", "NW", "Edge Flow", "插入边流", RingSetting::Flow},
    {"tools.loopcut.auto", "SW", "Auto Complete", "自动完成", RingSetting::Auto},
    {"tools.loopcut.count.more", "E", "More Cuts", "增环", RingSetting::More},
    {"tools.loopcut.count.less", "W", "Fewer Cuts", "减环", RingSetting::Less},
};

static constexpr RingChoice offset_choices[] = {
    {"tools.offset_loop.relative", "N", "Relative", "按比例", RingSetting::Relative},
    {"tools.offset_loop.equal", "E", "Equal Distance", "等距", RingSetting::Equal},
    {"tools.offset_loop.slide", "W", "Native Slide", "原生滑移", RingSetting::Slide},
    {"tools.offset_loop.flow", "NW", "Edge Flow", "边流", RingSetting::Flow},
    {"tools.offset_loop.auto", "SW", "Auto Complete", "自动完成", RingSetting::Auto},
    {"tools.offset_loop.half", "S", "Half Offset", "偏移一半", RingSetting::Half, 50},
    {"tools.offset_loop.smooth", "NE", "New Edge Smoothing", "新边软硬", RingSetting::Smoothing},
    {"tools.offset_loop.amount.ten", "W", "10%", "10%", RingSetting::Percent, 10},
    {"tools.offset_loop.amount.quarter", "NW", "25%", "25%", RingSetting::Percent, 25},
    {"tools.offset_loop.amount.half", "N", "50%", "50%", RingSetting::Percent, 50},
    {"tools.offset_loop.amount.three_quarters", "NE", "75%", "75%", RingSetting::Percent, 75},
    {"tools.offset_loop.amount.ninety", "E", "90%", "90%", RingSetting::Percent, 90},
};

static constexpr RingChoice edge_slide_choices[] = {
    {"tools.edge_slide.relative", "N", "Relative", "按比例", RingSetting::Relative},
    {"tools.edge_slide.equal", "E", "Even Slide", "等距", RingSetting::Equal},
    {"tools.edge_slide.flip", "NE", "Flip Side", "翻转参考侧", RingSetting::Flip},
    {"tools.edge_slide.clamp", "W", "Clamp", "限制范围", RingSetting::Clamp},
    {"tools.edge_slide.correct_uv", "S", "Correct UVs", "校正 UV", RingSetting::CorrectUV},
};

static constexpr RingChoice quad_draw_choices[] = {
    {"tools.quad_draw.weld", "N", "Auto-weld", "自动焊接", RingSetting::AutoWeld},
    {"tools.quad_draw.edge", "NE", "Extend Edge", "扩展单边", RingSetting::Extend, 0, 0},
    {"tools.quad_draw.loop", "E", "Extend Loop", "扩展循环边", RingSetting::Extend, 0, 1},
    {"tools.quad_draw.border", "SE", "Extend Border", "扩展边界", RingSetting::Extend, 0, 2},
    {"tools.quad_draw.auto", "S", "Relax Auto-lock", "松弛自动锁定", RingSetting::Relax, 0, 0},
    {"tools.quad_draw.interior", "SW", "Relax Interior", "松弛内部点", RingSetting::Relax, 0, 1},
    {"tools.quad_draw.boundary", "W", "Relax Border", "松弛边界点", RingSetting::Relax, 0, 2},
    {"tools.quad_draw.all", "NW", "Relax All", "松弛全部点", RingSetting::Relax, 0, 3},
};

static constexpr RingChoice connect_choices[] = {
    {"tools.connect.slide", "N", "Slide", "滑移", RingSetting::ConnectDrag, 0, 0},
    {"tools.connect.segments", "E", "Segments", "分段", RingSetting::ConnectDrag, 0, 1},
    {"tools.connect.pinch", "S", "Pinch", "收拢", RingSetting::ConnectDrag, 0, 2},
    {"tools.connect.preview", "W", "Show Preview", "显示预览", RingSetting::ConnectPreview},
};

static constexpr RingChoice crease_choices[] = {
    {"tools.crease.relative", "W", "Relative Mode", "相对模式", RingSetting::CreaseRelative},
    {"tools.crease.extend", "E", "Extend to Creased Edges", "扩展到相连折痕边", RingSetting::CreaseExtend},
    {"tools.crease.sets.create", "N", "Create Set", "创建选择集", RingSetting::CreaseCreate},
    {"tools.crease.sets.named", "E", "Create Named Set…", "命名创建…", RingSetting::CreaseNamed},
    {"tools.crease.sets.recall", "S", "Select Set…", "选择成员…", RingSetting::CreaseRecall},
};

static constexpr RingChoice weld_choices[] = {
    {"tools.target_weld.center", "W", "Merge to Center", "向中心合并", RingSetting::WeldCenter},
    {"tools.target_weld.target", "E", "Merge to Target", "向目标合并", RingSetting::WeldTarget},
    {"tools.target_weld_menu.preserve_uvs", "", "Preserve UVs", "保留 UV", RingSetting::WeldUV},
    {"tools.target_weld_menu.reset", "", "Reset Settings", "重置设置", RingSetting::WeldReset},
};

static Span<RingChoice> ring_menu_choices(const RingMenuState &state)
{
  if (state.crease) {
    return hotbox_choices(crease_choices);
  }
  if (state.target_weld) {
    return hotbox_choices(weld_choices);
  }
  if (state.connect) {
    return hotbox_choices(connect_choices);
  }
  if (state.quad_draw) {
    return hotbox_choices(quad_draw_choices);
  }
  if (state.edge_slide) {
    return hotbox_choices(edge_slide_choices);
  }
  return state.offset ? hotbox_choices(offset_choices)
                      : hotbox_choices(ring_choices);
}

static const char *ring_macro_id(const bool offset)
{
  return offset ? "MESH_OT_offset_edge_loops_slide" : "MESH_OT_loopcut_slide";
}

static const char *ring_cut_id(const bool offset)
{
  return offset ? "MESH_OT_offset_edge_loops" : "MESH_OT_loopcut";
}

static bool ring_menu_state(bContext *C, const std::string_view root, RingMenuState &state)
{
  const Object *object = CTX_data_edit_object(C);
  const WorkSpace *workspace = CTX_wm_workspace(C);
  if (!workspace || !object || object->type != OB_MESH || !object->data ||
      CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH || !modeling_menu_poll(C) ||
      !ED_view3d_axismeld_maya_panel(C))
  {
    return false;
  }
  bToolRef *tool = WM_toolsystem_ref_from_context(C);
  state.workspace_uid = workspace->id.session_uid;
  state.object_uid = object->id.session_uid;
  state.mesh_uid = static_cast<const ID *>(object->data)->session_uid;
  state.session = ed::mesh::isolate::active_session(CTX_wm_view3d(C));
  if (mesh_menu::supports(root)) {
    return mesh_menu::read(C, root, state.mesh);
  }
  if (root == crease_root) {
    wmOperatorType *ot = WM_operatortype_find(crease_operator, true);
    if (!tool || !STREQ(tool->idname, "builtin.axismeld_crease") || !ot || G.moving ||
        WM_operator_find_modal_by_type(CTX_wm_window(C), ot) || !WM_operator_poll(C, ot))
    {
      return false;
    }
    const int mode = CTX_data_scene(C)->toolsettings->selectmode;
    state.crease_domain = mode == SCE_SELECT_VERTEX ? 0 : mode == SCE_SELECT_EDGE ? 1 : -1;
    if (state.crease_domain < 0) {
      return false;
    }
    PointerRNA props;
    if (!WM_toolsystem_ref_properties_get_from_operator(tool, ot, &props)) {
      props = WM_operator_properties_create_ptr(ot);
    }
    for (const char *name : {"relative_mode", "extend_selection"}) {
      PropertyRNA *prop = RNA_struct_find_property(&props, name);
      if (!prop || RNA_property_type(prop) != PROP_BOOLEAN || RNA_property_array_check(prop)) {
        return false;
      }
    }
    state.crease = true;
    state.crease_relative = RNA_boolean_get(&props, "relative_mode");
    state.crease_extend = RNA_boolean_get(&props, "extend_selection");
    wmOperatorType *sets = WM_operatortype_find(crease_sets_operator, true);
    state.crease_sets_available = sets && WM_operator_poll(C, sets);
    if (state.crease_sets_available &&
        !selected_modeling_context(C, modeling_roots[state.crease_domain], &state.crease_selection))
    {
      state.crease_selection = 0;
    }
    return true;
  }
  if (root == weld_root) {
    wmOperatorType *ot = WM_operatortype_find(weld_operator, true);
    if (!tool || !STREQ(tool->idname, "builtin.axismeld_target_weld") || !ot || G.moving ||
        WM_operator_find_modal_by_type(CTX_wm_window(C), ot) || !WM_operator_poll(C, ot))
    {
      return false;
    }
    PointerRNA props;
    if (!WM_toolsystem_ref_properties_get_from_operator(tool, ot, &props)) {
      props = WM_operator_properties_create_ptr(ot);
    }
    for (const char *key : {"merge_to_center", "preserve_uvs", "pick_radius_scale"}) {
      PropertyRNA *prop = RNA_struct_find_property(&props, key);
      const auto type = STREQ(key, "pick_radius_scale") ? PROP_FLOAT : PROP_BOOLEAN;
      if (!prop || RNA_property_type(prop) != type || RNA_property_array_check(prop)) {
        return false;
      }
    }
    state.target_weld = true;
    state.weld_select_mode = BKE_editmesh_from_object(CTX_data_edit_object(C))->selectmode;
    state.merge_to_center = RNA_boolean_get(&props, "merge_to_center");
    state.preserve_uvs = RNA_boolean_get(&props, "preserve_uvs");
    state.pick_radius_scale = RNA_float_get(&props, "pick_radius_scale");
    return std::isfinite(state.pick_radius_scale);
  }
  if (root == quad_draw_root || root == connect_root) {
    const bool connect = root == connect_root;
    const char *tool_id = connect ? "builtin.axismeld_connect" : "builtin.axismeld_quad_draw";
    wmOperatorType *ot = WM_operatortype_find(connect ? connect_operator : quad_draw_operator, true);
    if (!tool || !STREQ(tool->idname, tool_id) || !ot || G.moving ||
        WM_operator_find_modal_by_type(CTX_wm_window(C), ot) || !WM_operator_poll(C, ot))
    {
      return false;
    }
    PointerRNA props;
    if (!WM_toolsystem_ref_properties_get_from_operator(tool, ot, &props)) {
      props = WM_operator_properties_create_ptr(ot);
    }
    /* Python registers the tool. A missing or incompatible schema must not reinterpret a mode. */
    const auto read_mode = [&](const char *key,
                               const std::initializer_list<const char *> ids,
                               int &mode) {
      PropertyRNA *prop = RNA_struct_find_property(&props, key);
      if (!prop || RNA_property_type(prop) != PROP_ENUM || (RNA_property_flag(prop) & PROP_ENUM_FLAG)) {
        return false;
      }
      int index = 0;
      for (const char *id : ids) {
        int value;
        if (!RNA_property_enum_value(C, &props, prop, id, &value) || value != index) {
          return false;
        }
        index++;
      }
      mode = RNA_property_enum_get(&props, prop);
      return mode >= 0 && mode < index;
    };
    if (connect) {
      PropertyRNA *preview = RNA_struct_find_property(&props, "preview");
      if (!preview || RNA_property_type(preview) != PROP_BOOLEAN ||
          RNA_property_array_check(preview) ||
          !read_mode("drag_mode", {"SLIDE", "SEGMENTS", "PINCH"}, state.drag_mode))
      {
        return false;
      }
      state.connect = true;
      state.preview = RNA_property_boolean_get(&props, preview);
      return true;
    }
    PropertyRNA *weld = RNA_struct_find_property(&props, "auto_weld");
    if (!weld || RNA_property_type(weld) != PROP_BOOLEAN || RNA_property_array_check(weld) ||
        !read_mode("extend_mode", {"EDGE", "LOOP", "BORDER"}, state.extend_mode) ||
        !read_mode("relax_mode", {"AUTO", "INTERIOR", "BORDER", "ALL"}, state.relax_mode))
    {
      return false;
    }
    state.quad_draw = true;
    state.auto_weld = RNA_property_boolean_get(&props, weld);
    return true;
  }
  if (root == edge_slide_root) {
    wmOperatorType *ot = WM_operatortype_find("TRANSFORM_OT_edge_slide", true);
    if (!tool || !STREQ(tool->idname, "builtin.edge_slide") || !ot || G.moving ||
        WM_operator_find_modal_by_type(CTX_wm_window(C), ot))
    {
      return false;
    }
    PointerRNA props;
    if (!WM_toolsystem_ref_properties_get_from_operator(tool, ot, &props)) {
      props = WM_operator_properties_create_ptr(ot);
    }
    for (const char *field : {"use_even", "flipped", "use_clamp", "correct_uv"}) {
      PropertyRNA *prop = RNA_struct_find_property(&props, field);
      if (!prop || RNA_property_type(prop) != PROP_BOOLEAN) {
        return false;
      }
    }
    state.edge_slide = true;
    state.mode = RNA_boolean_get(&props, "use_even") ? 2 : 1;
    state.flipped = RNA_boolean_get(&props, "flipped");
    state.clamp = RNA_boolean_get(&props, "use_clamp");
    state.correct_uv = RNA_boolean_get(&props, "correct_uv");
    return true;
  }
  const bool offset = root == offset_root;
  wmOperatorType *macro = WM_operatortype_find(ring_macro_id(offset), true);
  wmOperatorType *cut_ot = WM_operatortype_find(ring_cut_id(offset), true);
  wmOperatorType *slide_ot = offset ? nullptr : WM_operatortype_find("TRANSFORM_OT_edge_slide", true);
  wmOperatorType *placement = WM_operatortype_find("MESH_OT_loopcut", true);
  const char *tool_id = offset ? "builtin.offset_edge_loop_cut" : "builtin.loop_cut";
  if (!tool || !STREQ(tool->idname, tool_id) || !macro || !cut_ot || (!offset && !slide_ot) ||
      !placement || WM_operator_find_modal_by_type(CTX_wm_window(C), placement) ||
      (offset && WM_operator_find_modal_by_type(CTX_wm_window(C), cut_ot)) ||
      WM_operator_find_modal_by_type(CTX_wm_window(C), macro))
  {
    return false;
  }

  /* RNA_pointer_get creates an absent macro sub-group. Do not use it until commit. */
  PointerRNA props;
  const bool stored = WM_toolsystem_ref_properties_get_from_operator(tool, macro, &props);
  const auto child = [&](wmOperatorType *ot, const char *id) {
    if (stored) {
      if (PropertyRNA *property = RNA_struct_find_property(&props, id)) {
        PointerRNA existing = RNA_property_pointer_get_never_create(&props, property);
        if (existing) {
          return existing;
        }
      }
    }
    return WM_operator_properties_create_ptr(ot);
  };
  PointerRNA cut = child(cut_ot, ring_cut_id(offset));
  state.offset = offset;
  if (offset) {
    if (!RNA_struct_find_property(&cut, "axismeld_offset_factor") ||
        !RNA_struct_find_property(&cut, "axismeld_position") ||
        !RNA_struct_find_property(&cut, "axismeld_set_cut_smoothing") ||
        !RNA_struct_find_property(&cut, "axismeld_edge_flow") ||
        !RNA_struct_find_property(&cut, "axismeld_flow_strength") ||
        !RNA_struct_find_property(&cut, "axismeld_auto_complete"))
    {
      return false;
    }
    state.smoothing = RNA_boolean_get(&cut, "axismeld_set_cut_smoothing");
    state.factor = RNA_float_get(&cut, "axismeld_offset_factor");
    if (!(state.factor >= 0.0001f && state.factor <= 0.9999f)) {
      return false;
    }
  }
  else {
    PointerRNA slide = child(slide_ot, "TRANSFORM_OT_edge_slide");
    state.cuts = RNA_int_get(&cut, "number_cuts");
    state.flipped = RNA_boolean_get(&slide, "flipped");
  }
  state.mode = RNA_enum_get(&cut, "axismeld_position");
  if (offset && state.mode == 3) {
    return false;
  }
  state.flow = RNA_boolean_get(&cut, "axismeld_edge_flow");
  state.auto_complete = RNA_boolean_get(&cut, "axismeld_auto_complete");
  state.strength = RNA_float_get(&cut, "axismeld_flow_strength");
  return state.mode >= 0 && state.mode <= 3 && state.cuts > 0 && state.strength >= 0.0f &&
         state.strength <= 1.0f;
}

static bool ring_choice_enabled(const RingMenuState &state, const RingSetting setting)
{
  switch (setting) {
    case RingSetting::CreaseRelative:
      return state.crease;
    case RingSetting::CreaseExtend:
      return state.crease && state.crease_domain == 1;
    case RingSetting::CreaseCreate:
    case RingSetting::CreaseNamed:
      return state.crease_sets_available && state.crease_selection != 0;
    case RingSetting::CreaseRecall:
      return state.crease_sets_available;
    case RingSetting::Smoothing:
    case RingSetting::Half:
    case RingSetting::Percent:
      return state.offset && state.mode != 0;
    case RingSetting::Auto:
      return state.mode != 0;
    case RingSetting::Flip:
      return state.mode == 2 && state.cuts == 1;
    case RingSetting::Flow:
      return ELEM(state.mode, 1, 2) && state.cuts == 1;
    case RingSetting::More:
      return state.cuts < 500; /* SUBD_CUTS_MAX, without clamping larger saved values. */
    case RingSetting::Less:
      return state.cuts > 1;
    default:
      return true;
  }
}

static void ring_menu_build(MenuSnapshot &snapshot, const RingMenuState &state)
{
  if (!state.mesh.root.empty()) {
    mesh_menu::build(snapshot, state.mesh);
    return;
  }
  const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
  MenuNode root{};
  root.id = ring_menu_root(state);
  root.kind = MenuKind::Menu;
  root.presentation = "radial";
  root.enabled = true;
  if (state.crease) {
    MenuNode sets{};
    sets.id = "tools.crease.sets";
    sets.direction = "N";
    sets.label = zh ? "折痕选择集" : "Crease Sets";
    sets.presentation = "radial";
    sets.enabled = state.crease_sets_available;
    sets.kind = sets.enabled ? MenuKind::Menu : MenuKind::Disabled;
    for (const RingChoice &choice : crease_choices) {
      MenuNode item{};
      item.id = item.command = choice.id;
      item.direction = choice.direction;
      item.label = zh ? choice.zh : choice.en;
      item.enabled = ring_choice_enabled(state, choice.setting);
      item.kind = item.enabled ? MenuKind::Command : MenuKind::Disabled;
      if (ELEM(choice.setting, RingSetting::CreaseRelative, RingSetting::CreaseExtend)) {
        item.indicator = "checkbox";
        item.checked = choice.setting == RingSetting::CreaseRelative ? state.crease_relative :
                                                                      item.enabled && state.crease_extend;
        if (!item.enabled) {
          item.reason = zh ? "仅适用于边选择" : "Available in edge selection mode";
        }
        root.children.push_back(std::move(item));
      }
      else if (sets.enabled) {
        if (!item.enabled) {
          item.reason = zh ? "请先选点或边" : "Select vertices or edges first";
        }
        sets.children.push_back(std::move(item));
      }
    }
    root.children.push_back(std::move(sets));
    snapshot.menus.push_back(std::move(root));
    return;
  }
  if (state.target_weld) {
    MenuNode list{};
    list.id = "tools.target_weld_menu";
    list.kind = MenuKind::Menu;
    list.presentation = "list";
    list.enabled = true;
    for (const RingChoice &choice : weld_choices) {
      MenuNode item{};
      item.id = item.command = choice.id;
      item.direction = choice.direction;
      item.label = zh ? choice.zh : choice.en;
      item.kind = MenuKind::Command;
      item.enabled = true;
      if (!item.direction.empty()) {
        item.indicator = "radio";
        item.checked = state.merge_to_center == (choice.setting == RingSetting::WeldCenter);
        root.children.push_back(std::move(item));
        continue;
      }
      if (choice.setting == RingSetting::WeldUV) {
        item.indicator = "checkbox";
        item.checked = state.preserve_uvs;
      }
      else {
        MenuNode divider{};
        divider.id = "tools.target_weld_menu.separator";
        divider.kind = MenuKind::Separator;
        list.children.push_back(std::move(divider));
      }
      list.children.push_back(std::move(item));
    }
    snapshot.menus.push_back(std::move(root));
    snapshot.menus.push_back(std::move(list));
    return;
  }
  MenuNode count{};
  count.id = state.offset ? "tools.offset_loop.amount" : "tools.loopcut.count";
  count.presentation = "radial";
  count.direction = "SE";
  count.label = state.offset ? (zh ? "单击偏移" : "Click Offset") :
                               (zh ? "环数 " : "Loops ") + std::to_string(state.cuts);
  count.enabled = !state.offset || state.mode != 0;
  count.kind = count.enabled ? MenuKind::Menu : MenuKind::Disabled;
  if (!count.enabled) {
    count.reason = zh ? "请使用按比例或等距" : "Use Relative or Equal Distance";
  }
  const int mode = state.mode != 0 && state.cuts > 1 ? 3 : state.mode;
  for (const RingChoice &choice : ring_menu_choices(state)) {
    const RingSetting setting = choice.setting;
    MenuNode item{};
    item.id = choice.id;
    item.direction = choice.direction;
    item.label = zh ? choice.zh : choice.en;
    item.enabled = ring_choice_enabled(state, setting);
    item.kind = item.enabled ? MenuKind::Command : MenuKind::Disabled;
    if (item.enabled) {
      item.command = item.id;
    }
    if (state.connect) {
      const bool preview = setting == RingSetting::ConnectPreview;
      item.indicator = preview ? "checkbox" : "radio";
      item.checked = preview ? state.preview : state.drag_mode == choice.mode;
    }
    else if (state.quad_draw) {
      const bool weld = setting == RingSetting::AutoWeld;
      item.indicator = weld ? "checkbox" : "radio";
      item.checked = weld ? state.auto_weld :
                            choice.mode == (setting == RingSetting::Extend ? state.extend_mode :
                                                                             state.relax_mode);
    }
    else if (setting <= RingSetting::Multiple) {
      item.indicator = "radio";
      item.checked = mode == int(setting);
      if (!state.offset && item.checked && ELEM(setting, RingSetting::Multiple, RingSetting::Slide)) {
        item.label += " " + std::to_string(state.cuts);
      }
    }
    else if (state.edge_slide) {
      item.indicator = "checkbox";
      if (setting == RingSetting::Flip) {
        item.checked = item.enabled && state.flipped;
        if (!item.enabled) {
          item.reason = zh ? "需要等距滑移" : "Requires Even Slide";
        }
      }
      else {
        item.checked = setting == RingSetting::Clamp ? state.clamp : state.correct_uv;
      }
    }
    else if (state.offset && !item.enabled) {
      item.reason = count.reason;
    }
    else if (setting == RingSetting::Percent) {
      item.indicator = "radio";
      item.checked = state.factor == float(choice.percent) / 100.0f;
    }
    else if (setting == RingSetting::Smoothing) {
      item.indicator = "checkbox";
      item.checked = state.smoothing;
    }
    else if (setting == RingSetting::Auto) {
      item.indicator = "checkbox";
      item.checked = item.enabled && state.auto_complete;
      if (!item.enabled) {
        item.reason = zh ? "原生滑移使用自身的确认方式" : "Native Slide uses its own confirmation";
      }
    }
    else if (ELEM(setting, RingSetting::Flip, RingSetting::Flow)) {
      const bool flip = setting == RingSetting::Flip;
      item.indicator = "checkbox";
      item.checked = item.enabled && (flip ? state.flipped : state.flow);
      if (!item.enabled) {
        item.reason = flip ? (zh ? "需要等距单环" : "Requires one equal-distance loop") :
                             (zh ? "需要按比例或等距单环" : "Requires one relative or equal-distance loop");
      }
      else if (!flip && state.flow) {
        item.label += " " + std::to_string(int(std::round(state.strength * 100))) + "%";
      }
    }
    else if (!item.enabled) {
      item.reason = setting == RingSetting::More ? (zh ? "最多增至 500 环" : "Increase up to 500 loops") :
                                                 (zh ? "至少保留一环" : "Minimum one loop");
    }
    if (ELEM(setting, RingSetting::More, RingSetting::Less, RingSetting::Percent)) {
      if (count.enabled) {
        count.children.push_back(std::move(item));
      }
    }
    else {
      root.children.push_back(std::move(item));
    }
  }
  if (!state.edge_slide && !state.quad_draw && !state.connect) {
    root.children.push_back(std::move(count));
  }
  snapshot.menus.push_back(std::move(root));
}

static bool ring_menu_apply(bContext *C, const RingMenuState &expected, const RingChoice &choice)
{
  const RingSetting setting = choice.setting;
  RingMenuState state;
  if (!ring_menu_state(C, ring_menu_root(expected), state) || state != expected ||
      !ring_choice_enabled(state, setting))
  {
    return false;
  }
  if (state.crease) {
    if (ELEM(setting, RingSetting::CreaseCreate, RingSetting::CreaseNamed, RingSetting::CreaseRecall)) {
      const char *action = setting == RingSetting::CreaseCreate ? "CREATE" :
                           setting == RingSetting::CreaseNamed ? "NAMED" : "RECALL";
      PointerRNA props = WM_operator_properties_create(crease_sets_operator);
      PropertyRNA *prop = RNA_struct_find_property(&props, "action");
      int value;
      if (!prop || RNA_property_type(prop) != PROP_ENUM ||
          !RNA_property_enum_value(C, &props, prop, action, &value))
      {
        WM_operator_properties_free(&props);
        return false;
      }
      RNA_enum_set(&props, "action", value);
      const wmOperatorStatus result = WM_operator_name_call(
          C, crease_sets_operator, wm::OpCallContext::InvokeDefault, &props, nullptr);
      WM_operator_properties_free(&props);
      return (result & (OPERATOR_FINISHED | OPERATOR_RUNNING_MODAL)) != 0;
    }
    if (!ELEM(setting, RingSetting::CreaseRelative, RingSetting::CreaseExtend)) {
      return false;
    }
    wmOperatorType *ot = WM_operatortype_find(crease_operator, false);
    PointerRNA props;
    WM_toolsystem_ref_properties_ensure_from_operator(WM_toolsystem_ref_from_context(C), ot, &props);
    if (setting == RingSetting::CreaseRelative) {
      RNA_boolean_set(&props, "relative_mode", !state.crease_relative);
    }
    else {
      RNA_boolean_set(&props, "extend_selection", !state.crease_extend);
    }
    ED_area_tag_redraw(CTX_wm_area(C));
    WM_event_add_notifier(C, NC_SPACE | ND_SPACE_VIEW3D, nullptr);
    return true;
  }
  if (state.target_weld) {
    if (!ELEM(setting, RingSetting::WeldCenter, RingSetting::WeldTarget,
              RingSetting::WeldUV, RingSetting::WeldReset))
    {
      return false;
    }
    const bool center = setting == RingSetting::WeldCenter;
    if (ELEM(setting, RingSetting::WeldCenter, RingSetting::WeldTarget) &&
        center == state.merge_to_center)
    {
      return true;
    }
    wmOperatorType *ot = WM_operatortype_find(weld_operator, false);
    PointerRNA props;
    WM_toolsystem_ref_properties_ensure_from_operator(WM_toolsystem_ref_from_context(C), ot, &props);
    if (setting == RingSetting::WeldReset) {
      RNA_boolean_set(&props, "merge_to_center", false);
      RNA_boolean_set(&props, "preserve_uvs", true);
      RNA_float_set(&props, "pick_radius_scale", 1.0f);
    }
    else if (setting == RingSetting::WeldUV) {
      RNA_boolean_set(&props, "preserve_uvs", !state.preserve_uvs);
    }
    else {
      RNA_boolean_set(&props, "merge_to_center", center);
    }
    ED_area_tag_redraw(CTX_wm_area(C));
    WM_event_add_notifier(C, NC_SPACE | ND_SPACE_VIEW3D, nullptr);
    return true;
  }
  if (state.connect) {
    if (!ELEM(setting, RingSetting::ConnectDrag, RingSetting::ConnectPreview)) {
      return false;
    }
    if (setting == RingSetting::ConnectDrag && choice.mode == state.drag_mode) {
      return true;
    }
    wmOperatorType *ot = WM_operatortype_find(connect_operator, false);
    PointerRNA props;
    WM_toolsystem_ref_properties_ensure_from_operator(WM_toolsystem_ref_from_context(C), ot, &props);
    if (setting == RingSetting::ConnectPreview) {
      RNA_boolean_set(&props, "preview", !state.preview);
    }
    else {
      RNA_enum_set(&props, "drag_mode", choice.mode);
    }
    ED_area_tag_redraw(CTX_wm_area(C));
    return true;
  }
  if (state.quad_draw) {
    if (!ELEM(setting, RingSetting::AutoWeld, RingSetting::Extend, RingSetting::Relax)) {
      return false;
    }
    if ((setting == RingSetting::Extend && choice.mode == state.extend_mode) ||
        (setting == RingSetting::Relax && choice.mode == state.relax_mode))
    {
      return true;
    }
    wmOperatorType *ot = WM_operatortype_find(quad_draw_operator, false);
    PointerRNA props;
    WM_toolsystem_ref_properties_ensure_from_operator(WM_toolsystem_ref_from_context(C), ot, &props);
    if (setting == RingSetting::AutoWeld) {
      RNA_boolean_set(&props, "auto_weld", !state.auto_weld);
    }
    else {
      RNA_enum_set(&props, setting == RingSetting::Extend ? "extend_mode" : "relax_mode", choice.mode);
    }
    ED_area_tag_redraw(CTX_wm_area(C));
    return true;
  }
  if (state.edge_slide) {
    const char *field;
    bool value;
    switch (setting) {
      case RingSetting::Relative:
      case RingSetting::Equal:
        field = "use_even";
        value = setting == RingSetting::Equal;
        if (state.mode == int(setting)) {
          return true;
        }
        break;
      case RingSetting::Flip:
        field = "flipped";
        value = !state.flipped;
        break;
      case RingSetting::Clamp:
        field = "use_clamp";
        value = !state.clamp;
        break;
      case RingSetting::CorrectUV:
        field = "correct_uv";
        value = !state.correct_uv;
        break;
      default:
        return false;
    }
    wmOperatorType *ot = WM_operatortype_find("TRANSFORM_OT_edge_slide", false);
    PointerRNA props;
    WM_toolsystem_ref_properties_ensure_from_operator(WM_toolsystem_ref_from_context(C), ot, &props);
    RNA_boolean_set(&props, field, value);
    ED_area_tag_redraw(CTX_wm_area(C));
    return true;
  }
  wmOperatorType *macro = WM_operatortype_find(ring_macro_id(state.offset), false);
  PointerRNA props;
  WM_toolsystem_ref_properties_ensure_from_operator(WM_toolsystem_ref_from_context(C), macro, &props);
  if (setting == RingSetting::Flip) {
    PointerRNA slide = RNA_pointer_get(&props, "TRANSFORM_OT_edge_slide");
    if (!slide) {
      return false;
    }
    RNA_boolean_set(&slide, "flipped", !state.flipped);
  }
  else {
    PointerRNA cut = RNA_pointer_get(&props, ring_cut_id(state.offset));
    if (!cut) {
      return false;
    }
    if (setting == RingSetting::Flow) {
      RNA_boolean_set(&cut, "axismeld_edge_flow", !state.flow);
    }
    else if (setting == RingSetting::Auto) {
      RNA_boolean_set(&cut, "axismeld_auto_complete", !state.auto_complete);
    }
    else if (setting == RingSetting::Smoothing) {
      RNA_boolean_set(&cut, "axismeld_set_cut_smoothing", !state.smoothing);
    }
    else if (ELEM(setting, RingSetting::Percent, RingSetting::Half)) {
      RNA_float_set(&cut, "axismeld_offset_factor", float(choice.percent) / 100.0f);
    }
    else if (ELEM(setting, RingSetting::More, RingSetting::Less)) {
      RNA_int_set(&cut, "number_cuts", state.cuts + (setting == RingSetting::More ? 1 : -1));
    }
    else {
      RNA_enum_set(&cut, "axismeld_position", int(setting));
      if (!state.offset && setting != RingSetting::Slide) {
        RNA_int_set(&cut, "number_cuts", setting == RingSetting::Multiple ? std::max(2, state.cuts) : 1);
      }
    }
  }
  ED_area_tag_redraw(CTX_wm_area(C));
  return true;
}

static constexpr char knife_root[] = "tools.knife";
struct KnifeChoice {
  const char *id;
  const char *direction;
  const char *en;
  const char *zh;
  KnifeMenuSetting setting;
  int step = 0;
};
static constexpr KnifeChoice knife_choices[] = {
    {"tools.knife.half", "N", "50%", "50%", KnifeMenuSetting::Step, 2},
    {"tools.knife.quarter", "NE", "25%", "25%", KnifeMenuSetting::Step, 4},
    {"tools.knife.fifth", "E", "20%", "20%", KnifeMenuSetting::Step, 5},
    {"tools.knife.tenth", "SE", "10%", "10%", KnifeMenuSetting::Step, 10},
    {"tools.knife.twentieth", "S", "5%", "5%", KnifeMenuSetting::Step, 20},
    {"tools.knife.custom", "SW", "Custom", "自定义", KnifeMenuSetting::Step, 1},
    {"tools.knife.first", "W", "Snap First Point", "首点吸附", KnifeMenuSetting::First},
    {"tools.knife.through", "NW", "Cut Through", "穿透切割", KnifeMenuSetting::Through},
};

static constexpr KnifeChoice knife_slice_choices[] = {
    {"tools.knife.cut_only", "N", "Cut Only", "仅切割", KnifeMenuSetting::Result, 0},
    {"tools.knife.extract_faces", "E", "Extract Faces", "提取面", KnifeMenuSetting::Result, 1},
    {"tools.knife.delete_faces", "S", "Delete Faces", "删除面", KnifeMenuSetting::Result, 2},
    {"tools.knife.flip_side", "W", "Flip Side", "翻转一侧", KnifeMenuSetting::Flip},
    {"tools.knife.through", "NW", "Cut Through", "穿透", KnifeMenuSetting::Through},
};

static Span<KnifeChoice> knife_menu_choices(const KnifeMenuState &state)
{
  return state.slicing ? hotbox_choices(knife_slice_choices)
                       : hotbox_choices(knife_choices);
}

static bool knife_choice_enabled(const KnifeMenuState &state, const KnifeChoice &choice)
{
  return !state.slicing || state.side_available || choice.setting == KnifeMenuSetting::Through ||
         (choice.setting == KnifeMenuSetting::Result && choice.step == 0);
}

static void knife_menu_build(MenuSnapshot &snapshot, const KnifeMenuState &state)
{
  const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
  MenuNode root{};
  root.id = knife_root;
  root.kind = MenuKind::Menu;
  root.presentation = "radial";
  root.enabled = true;
  for (const KnifeChoice &choice : knife_menu_choices(state)) {
    const bool step = choice.setting == KnifeMenuSetting::Step;
    const bool result = choice.setting == KnifeMenuSetting::Result;
    MenuNode item{};
    item.id = choice.id;
    item.label = zh ? choice.zh : choice.en;
    if (step && choice.step == 1) {
      item.label += " 1/" + std::to_string(state.divisions);
    }
    item.direction = choice.direction;
    item.enabled = knife_choice_enabled(state, choice);
    item.kind = item.enabled ? MenuKind::Command : MenuKind::Disabled;
    item.indicator = (step || result) ? "radio" : "checkbox";
    item.checked = step ? state.step == choice.step :
                   result ? state.slice_result == choice.step :
                   choice.setting == KnifeMenuSetting::Flip ? state.flip_side :
                   choice.setting == KnifeMenuSetting::First ? state.snap_first :
                                                               state.through;
    if (item.enabled) {
      item.command = item.id;
    }
    else {
      item.reason = zh ? "需要单个无隐藏几何的网格，并开启穿透切片" :
                         "Requires one mesh with no hidden geometry and Cut Through enabled";
    }
    root.children.push_back(std::move(item));
  }
  snapshot.menus.push_back(std::move(root));
}

/* Private row, never accepted from a catalog or sent to the command dispatcher. */
static constexpr char connect_complete_id[] = "context.component_menu.complete_connect";
static constexpr char connect_complete_op[] = "MESH_OT_axismeld_complete_connect";

static bool connect_background(bContext *C, const wmEvent &event)
{
  ARegion *region = CTX_wm_region(C);
  if (ED_area_find_region_xy_visual(CTX_wm_area(C), RGN_TYPE_ANY, event.xy) != region ||
      !WM_draw_region_get_viewport(region))
  {
    return false;
  }
  const int mval[2] = {event.xy[0] - region->winrct.xmin, event.xy[1] - region->winrct.ymin};
  if (ED_view3d_give_nearest_selectable_base_under_cursor(C, mval)) {
    return false;
  }

  /* Picking alone can miss unselectable geometry. Read the surface at the press, not
   * at the eventual menu release, and never run the cycling edit selection operator. */
  View3D *view = CTX_wm_view3d(C);
  Depsgraph *graph = CTX_data_ensure_evaluated_depsgraph(C);
  if (!ED_view3d_has_depth_buffer_updated(graph, view)) {
    ED_view3d_depth_override(graph, region, view, nullptr, V3D_DEPTH_ALL, false, nullptr);
  }
  float hit[3];
  return !ED_view3d_autodist_simple(region, mval, hit, 1, nullptr);
}

static bool connect_completion_state(bContext *C,
                                     ConnectCompletion &state,
                                     const wmEvent *press = nullptr)
{
  if (CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH || G.moving || !modeling_menu_poll(C) ||
      !ED_view3d_axismeld_maya_panel(C))
  {
    return false;
  }
  bToolRef *tool = WM_toolsystem_ref_from_context(C);
  if (!tool || !STREQ(tool->idname, "builtin.axismeld_connect")) {
    return false;
  }
  const int mode = CTX_data_scene(C)->toolsettings->selectmode;
  const int domain = mode == SCE_SELECT_VERTEX ? 0 : mode == SCE_SELECT_EDGE ? 1 :
                                                    mode == SCE_SELECT_FACE ? 2 : -1;
  if (domain < 0 || !selected_modeling_context(C, modeling_roots[domain]) ||
      (press && !connect_background(C, *press)))
  {
    return false;
  }
  wmOperatorType *complete = WM_operatortype_find(connect_complete_op, true);
  wmOperatorType *commit = WM_operatortype_find(connect_operator, true);
  if (!complete || !commit || !WM_operator_poll(C, complete)) {
    return false;
  }
  PointerRNA props;
  if (WM_toolsystem_ref_properties_get_from_operator(tool, commit, &props)) {
    if (domain == 0) {
      state.method = RNA_enum_get(&props, "method");
    }
    else {
      state.cuts = RNA_int_get(&props, "cuts");
      state.slide = RNA_float_get(&props, "slide");
      state.pinch = RNA_float_get(&props, "pinch");
    }
  }
  if (domain != 0) {
    Vector<float3> lines;
    if (!ED_mesh_axismeld_connect_preview(C, state.cuts, state.slide, state.pinch, lines)) {
      return false;
    }
  }
  return selected_modeling_context(C, modeling_roots[domain], &state.selection);
}

static MenuNode *connect_companion(MenuSnapshot &snapshot)
{
  /* The lookup API exposes a const view. Only modify this invocation's owned tree. */
  const MenuNode *list = hotbox_find_node(snapshot.menus, "context.component_menu");
  return list && list->enabled && list->kind == MenuKind::Menu && list->presentation == "list" ?
             const_cast<MenuNode *>(list) :
             nullptr;
}

/* Menu history is shared with the corresponding bar in this view. Never resolve a
 * previous action by command alone, nor by a row in an adjacent group. */
static const MenuNode *history_title(bContext *C, const HotboxData &data, const std::string &id)
{
  if (!ISKEYBOARD(data.trigger) || !data.tool_root.empty() || data.extended_object_uid ||
      !screen_maya_view_interface(data.window) || data.component_view_layer != CTX_data_view_layer(C) ||
      !(id.starts_with("common.") || id.starts_with("modeling.") ||
        ELEM(id, "pane.view", "pane.shading", "pane.lighting", "pane.show")))
  {
    return nullptr;
  }
  const MenuNode *node = hotbox_find_node(data.snapshot.menus, id);
  return node && node->enabled && node->kind == MenuKind::Menu && node->presentation == "list" ?
             node :
             nullptr;
}

static const MenuNode *history_child(const MenuNode &menu, const std::string &row)
{
  for (const MenuNode &item : menu.children) {
    if (!item.enabled) {
      continue;
    }
    if (item.id == row) {
      return &item;
    }
    if (item.kind == MenuKind::Menu && item.presentation == "list") {
      if (const MenuNode *found = history_child(item, row)) {
        return found;
      }
    }
  }
  return nullptr;
}

static wmOperatorStatus submit(bContext *C,
                               wmOperator *op,
                               const MenuNode &leaf,
                               const wmEvent *release,
                               std::string title = {})
{
  auto &data = *static_cast<HotboxData *>(op->customdata);
  if (!data.key_origin.empty()) {
    if (!leaf.enabled || leaf.kind != MenuKind::Command || leaf.direction.empty() ||
        !source_context(C, data) || hotbox_find_node(data.snapshot.menus, leaf.id) != &leaf)
    {
      return close_guard(C, op, true);
    }
    const std::string command = leaf.command, origin = data.key_targets;
    close_guard(C, op, true);
    key_mark_call(C, command, origin);
    return OPERATOR_FINISHED;
  }
  if (personal_marking_root(data.tool_root)) {
    /* A linked page is expanded under the exact parent direction, not submitted by
     * the name of its source menu. Only the currently posted ring owns the leaf. */
    const MenuNode *owner = data.open_path.empty() ? nullptr :
                            hotbox_find_node(data.snapshot.menus, data.open_path.back());
    if (!owner || !source_context(C, data) || data.open_path.front() != data.tool_root ||
        !personal_marking_branch(owner->id) || owner->kind != MenuKind::Menu ||
        !owner->enabled || owner->presentation != "radial" ||
        !leaf.enabled || leaf.kind != MenuKind::Command || !leaf.command.starts_with("zone.") ||
        !personal_marking_leaf(leaf.id, owner->id, leaf.direction) ||
        (leaf.direction.empty() && data.painted_ring != owner->id) ||
        std::none_of(owner->children.begin(), owner->children.end(), [&](const MenuNode &item) {
          return &item == &leaf;
        }))
    {
      return close_guard(C, op, true);
    }
  }
  if (is_ring_menu(data.tool_root)) {
    if (data.tool_root == ring_menu_root(data.ring_state) &&
        data.direct_context_session && leaf.enabled && leaf.kind == MenuKind::Command &&
        leaf.command == leaf.id && source_context(C, data) &&
        CTX_data_view_layer(C) == data.component_view_layer &&
        hotbox_find_node(data.snapshot.menus, leaf.id) == &leaf)
    {
      if (!data.ring_state.mesh.root.empty()) {
        const RingMenuState expected = data.ring_state;
        const std::string id = leaf.id, direction = leaf.direction;
        cleanup(C, op);
        RingMenuState current;
        return ring_menu_state(C, expected.mesh.root, current) && current == expected &&
                       mesh_menu::apply(C, current.mesh, id, direction) ?
                   OPERATOR_FINISHED :
                   OPERATOR_CANCELLED;
      }
      for (const RingChoice &choice : ring_menu_choices(data.ring_state)) {
        if (leaf.id == choice.id && leaf.direction == choice.direction &&
            ring_choice_enabled(data.ring_state, choice.setting))
        {
          const RingMenuState expected = data.ring_state;
          cleanup(C, op);
          return ring_menu_apply(C, expected, choice) ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
        }
      }
    }
    cleanup(C, op);
    return OPERATOR_CANCELLED;
  }
  if (data.tool_root == knife_root) {
    if (data.direct_context_session && leaf.enabled && leaf.kind == MenuKind::Command &&
        leaf.command == leaf.id && source_context(C, data) &&
        hotbox_find_node(data.snapshot.menus, leaf.id) == &leaf)
    {
      for (const KnifeChoice &choice : knife_menu_choices(data.knife_state)) {
        if (leaf.id == choice.id && leaf.direction == choice.direction &&
            knife_choice_enabled(data.knife_state, choice))
        {
          const KnifeMenuState expected = data.knife_state;
          cleanup(C, op);
          return EDBM_knife_menu_apply(C, expected, choice.setting, choice.step) ?
                     OPERATOR_FINISHED :
                     OPERATOR_CANCELLED;
        }
      }
    }
    cleanup(C, op);
    return OPERATOR_CANCELLED;
  }
  if (data.edit_selection_stamp) {
    uint64_t current = 0;
    if (!selected_modeling_context(C, data.tool_root, &current) ||
        current != data.edit_selection_stamp)
    {
      cleanup(C, op);
      return OPERATOR_CANCELLED;
    }
  }
  // Strings must outlive cleanup and Python rebuilding its catalog/context.
  const std::string command = leaf.command, value = leaf.value;
  std::string title_row;
  if (!title.empty()) {
    const MenuNode *root = history_title(C, data, title);
    std::string ignored_row, ignored_command;
    if (root && history_child(*root, leaf.id) == &leaf &&
        axismeld_hotbox_history(C, title.c_str(), true, ignored_row, ignored_command))
    {
      title_row = leaf.id;
    }
    else {
      title.clear();
    }
  }
  const bool setting = leaf.kind == MenuKind::Setting;
  const bool uv_mask = command == "context.components.uv.uv" || command == "context.components.uv.shell";
  const bool uv_convert = command == "context.convert.uv.uv" ||
                          command == "context.convert.uv.perimeter" ||
                          command == "context.convert_menu.uv_shell";
  if (uv_mask || uv_convert) {
    constexpr const char *op_id = "UV_OT_axismeld_uv_marking_selection";
    const bool edit = data.mode == CTX_MODE_EDIT_MESH;
    bool valid = source_context(C, data) && leaf.id == command && leaf.enabled &&
                 leaf.kind == MenuKind::Command && WM_operatortype_find(op_id, true) &&
                 hotbox_find_node(data.snapshot.menus, leaf.id) == &leaf &&
                 (uv_mask ? data.component_session && data.tool_root == "context.components" :
                            data.conversion_session && edit && conversion_allows_command(leaf.id, command));
    if (valid && edit) {
      valid = data.component_view_layer == CTX_data_view_layer(C) && data.mask_source == history_context(C);
    }
    else if (valid) {
      Base *target = data.mode == CTX_MODE_OBJECT ? component_captured_base(C, data, true) : nullptr;
      valid = target && target->object->type == OB_MESH &&
              !id_cast<Mesh *>(target->object->data)->active_uv_map_name().is_empty() &&
              commit_component_target(C, data, true);
    }
    cleanup(C, op);
    if (!valid) {
      return OPERATOR_CANCELLED;
    }
    PointerRNA props = WM_operator_properties_create(op_id);
    RNA_string_set(&props, "row", command.c_str());
    const auto result = WM_operator_name_call(C, op_id, wm::OpCallContext::ExecDefault, &props, nullptr);
    WM_operator_properties_free(&props);
    return result;
  }
  const bool bezier = bezier_tool_root(data.tool_root);
  const std::string_view material_uid = component_material_uid(leaf.id, command);
  if (!material_uid.empty() &&
      (!data.component_session || data.tool_root != "context.components" ||
       !ELEM(data.mode, CTX_MODE_OBJECT, CTX_MODE_EDIT_MESH) ||
       leaf.kind != MenuKind::Command || !leaf.enabled ||
       hotbox_find_node(data.snapshot.menus, leaf.id) != &leaf))
  {
    cleanup(C, op);
    return OPERATOR_CANCELLED;
  }
  if (bezier || data.tool_root == control_rmb_root || command.starts_with("bezier.") ||
      command.starts_with("control."))
  {
    const bool allowed = bezier ?
                             (data.mode == CTX_MODE_EDIT_CURVE && data.invocation_modifiers == KM_SHIFT &&
                              command.starts_with("bezier.") && bezier_allows_command(leaf.id, command)) :
                             (data.tool_root == control_rmb_root && !data.invocation_modifiers &&
                              data.cad_control == command.starts_with("control.cad_") &&
                              control_rmb_allows_command(leaf.id, command));
    bool valid = allowed && data.component_session && data.trigger == RIGHTMOUSE &&
                 leaf.kind == MenuKind::Command && leaf.enabled && source_context(C, data);
    if (valid && data.mode == CTX_MODE_OBJECT) {
      std::vector<std::pair<unsigned int, unsigned int>> selection;
      unsigned int active_uid = 0;
      component_selection_signature(C, selection, active_uid);
      valid = active_uid == data.component_active_uid && selection == data.component_selection;
    }
    const unsigned int control_uid = data.control_hover ? data.component_target_uid : 0;
    if (valid && data.control_hover) {
      const Base *picked = picked_base_by_uid(C, control_uid);
      const Object *ob = picked ? control_rmb_object(C, picked) : nullptr;
      valid = ob && static_cast<const ID *>(ob->data)->session_uid == data.component_data_uid &&
              (command == "control.object" || command == "control.native" ||
               command == (ob->type == OB_LATTICE ? "control.lattice" : "control.cv"));
    }
    const std::string source_row = leaf.id;
    cleanup(C, op);
    if (!valid) {
      return OPERATOR_CANCELLED;
    }
    const auto result = axismeld_hotbox_dispatch(
        C, command.c_str(), nullptr, source_row.c_str(), control_uid);
    return (result & OPERATOR_RUNNING_MODAL) ? OPERATOR_FINISHED : result;
  }
  /* Generate belongs to the regular spacebar menu. Use the normal close-before-dispatch
   * and release guard below, never the tool companion re-arm path. */
  if (command.starts_with("generate.") &&
      (!data.tool_root.empty() || data.direct_context_session || leaf.kind != MenuKind::Command ||
       !leaf.enabled || !source_context(C, data)))
  {
    return close_guard(C, op, !data.direct_context_session);
  }
  if (command.starts_with("mapping.face.")) {
    /* Never turn a pointer target into a selection for projection or its options.
     * With no pointer target, source_context rechecks the explicit face selection. */
    if (!data.modeling_session || data.object_modeling_session || data.projection_only ||
        data.edit_target.object_uid || data.tool_root != "context.modeling_face" ||
        leaf.kind != MenuKind::Command || !leaf.enabled ||
        !face_mapping_allows_command(leaf.id, command) || !source_context(C, data))
    {
      cleanup(C, op);
      return OPERATOR_CANCELLED;
    }
    cleanup(C, op);
    const auto result = axismeld_hotbox_dispatch(C, command.c_str());
    return (result & OPERATOR_RUNNING_MODAL) ? OPERATOR_FINISHED : result;
  }
  const bool copy_panel = command == "panel.tear_off_copy";
  const bool attributes = command == "view.camera_attribute_editor";
  const CameraBackgroundAction *background = nullptr;
  for (const CameraBackgroundAction &candidate : background_actions) {
    if (command == candidate.command && leaf.id == candidate.row) {
      background = &candidate;
      break;
    }
  }
  const CameraDrag *drag = nullptr;
  for (const CameraDrag &candidate : camera_drags) {
    if (command == candidate.command && leaf.id == candidate.row) {
      drag = &candidate;
      break;
    }
  }
  const PanelArrangement *arrangement = nullptr;
  for (const auto &candidate : arrangements) {
    if (command == candidate.command && leaf.id == candidate.row) {
      arrangement = &candidate;
      break;
    }
  }
  if (!setting && (command == "view.fly" || command == "view.walk" || copy_panel || attributes ||
                   background || drag || arrangement)) {
    if (!data.tool_root.empty() || data.active_mouse || !ISKEYBOARD(data.trigger) ||
        (!copy_panel && data.mode != CTX_MODE_OBJECT) || !source_context(C, data))
    {
      return close_guard(C, op, true);
    }
    Object *camera = (attributes || background) ? panel_camera(C) : nullptr;
    if ((attributes || background) &&
        (!camera || !camera->id.session_uid || !camera->data->session_uid))
    {
      return close_guard(C, op, true);
    }
    if (background && (camera->id.session_uid != data.background_camera_uid ||
                       camera->data->session_uid != data.background_data_uid))
    {
      return close_guard(C, op, true);
    }
    const bToolRef *active = drag ? WM_toolsystem_ref_from_context(C) : nullptr;
    if (drag && !active) {
      return close_guard(C, op, true);
    }
    wmWindow *window = data.window;
    auto *pending = new NavigationRelease{data.trigger,
                                          command == "view.walk",
                                          copy_panel,
                                          camera ? camera->id.session_uid : 0u,
                                          camera ? camera->data->session_uid : 0u,
                                          data.mode,
                                          data.scene_uid,
                                          data.screen->id.session_uid,
                                          CTX_wm_workspace(C)->id.session_uid,
                                          data.area,
                                          data.region,
                                          data.space,
                                          BLI_time_now_seconds() + 5.0,
                                          drag,
                                          active ? active->idname : "",
                                          arrangement};
    pending->background = background;
    const bool last_release = data.state.trigger_released();
    if (last_release) {
      pending->trigger = release->type;
    }
    cleanup(C, op);
    WM_event_add_ui_handler(nullptr,
                            &window->runtime->modalhandlers,
                            navigation_release,
                            navigation_remove,
                            pending,
                            WM_HANDLER_ACCEPT_DBL_CLICK);
    if (last_release) {
      // The keyboard has already gone up. Reuse the same source validation,
      // handler cleanup and handoff with the actual final release.
      navigation_release(C, release, pending);
    }
    return OPERATOR_FINISHED;
  }
  if (command == "view.tool_settings") {
    const bToolRef *active = WM_toolsystem_ref_from_context(C);
    if (!active || tool_settings_owner(leaf.id) != active->idname || !source_context(C, data)) {
      return close_guard(C, op, !data.direct_context_session);
    }
  }
  if (data.direct_context_session) {
    if (setting || (data.conversion_session && !conversion_allows_command(leaf.id, command)) ||
        !source_context(C, data)) {
      cleanup(C, op);
      return OPERATOR_CANCELLED;
    }
    cleanup(C, op);
    const auto result = axismeld_hotbox_dispatch(C, command.c_str());
    return (result & OPERATOR_RUNNING_MODAL) ? OPERATOR_FINISHED : result;
  }
  if (data.modeling_session) {
    const bool companion = data.object_modeling_session ? object_menu_allows_command(leaf.id, command) :
        modeling_menu_allows_command(data.tool_root, leaf.id, command);
    if ((data.projection_only && (!companion || !object_menu_projection(command))) ||
        setting || (!companion && !modeling_radial_allows_command(data.tool_root, leaf.id, command)) ||
        !source_context(C, data))
    {
      cleanup(C, op);
      return OPERATOR_CANCELLED;
    }
    // Only the owned trigger release submits. Close before a native modal or persistent
    // tool starts, leaving its next stroke and its own undo transaction unguarded.
    if (data.object_modeling_session) {
      const unsigned int target_uid = data.object_target_uid;
      if (companion && !object_menu_target_aware(command)) {
        if (target_uid) {
          cleanup(C, op);
          return OPERATOR_CANCELLED;
        }
        const std::string source_row = leaf.id;
        cleanup(C, op);
        const auto result = axismeld_hotbox_dispatch(C, command.c_str(), nullptr, source_row.c_str());
        return (result & OPERATOR_RUNNING_MODAL) ? OPERATOR_FINISHED : result;
      }
      cleanup(C, op);
      return dispatch_object_modeling(C, command, target_uid);
    }
    if (data.edit_target.object_uid) {
      const EditPreselection target = data.edit_target;
      cleanup(C, op);
      /* A hover locates the menu, not a new selection for viewport-only commands.
       * Component indices intentionally keep the target: they draw selected elements only. */
      if (command == "display.vertex_normals" || command == "display.face_normals" ||
          command == "display.vertex_dots" || command == "display.face_centers" ||
          command == "display.backface_culling" || command == "display.border_edges" ||
          command == "display.soft_hard_edges" || command == "display.face_triangles" ||
          command == "display.reset_polygon_display" || command == "mapping.edge.texture_border")
      {
        if (!edit_target_valid(C, target)) {
          return OPERATOR_CANCELLED;
        }
        axismeld_hotbox_dispatch(C, command.c_str());
        return OPERATOR_FINISHED;
      }
      return dispatch_edit_target(C, target, command);
    }
    cleanup(C, op);
    axismeld_hotbox_dispatch(C, command.c_str());
    return OPERATOR_FINISHED;
  }
  if (data.creation_session) {
    if (setting || !creation_allows_command(leaf.id, command) || !empty_object_selection(C)) {
      cleanup(C, op);
      return OPERATOR_CANCELLED;
    }
    // Remember which display scope was used before cleanup releases the menu tree.
    const std::string source_row = leaf.id;
    cleanup(C, op);
    const auto result = axismeld_hotbox_dispatch(C, command.c_str(), nullptr, source_row.c_str());
    return (result & OPERATOR_RUNNING_MODAL) ? OPERATOR_FINISHED : result;
  }
  if (data.component_session) {
    if (data.tool_root == empty_rmb_root) {
      if (setting || !empty_rmb_allows_command(leaf.id, command) || !source_context(C, data) ||
          !empty_object_selection(C))
      {
        cleanup(C, op);
        return OPERATOR_CANCELLED;
      }
      cleanup(C, op);
      /* An empty scene can make Select All pass through. The ring still owns this release. */
      axismeld_hotbox_dispatch(C, command.c_str());
      return OPERATOR_FINISHED;
    }
    if (leaf.id == connect_complete_id) {
      ConnectCompletion current;
      const bool valid = data.connect_completion.selection && data.trigger == RIGHTMOUSE &&
                         data.tool_root == "context.components" && source_context(C, data) &&
                         leaf.kind == MenuKind::Command && leaf.enabled && command == leaf.id &&
                         hotbox_find_node(data.snapshot.menus, leaf.id) == &leaf &&
                         connect_completion_state(C, current) && current == data.connect_completion;
      cleanup(C, op);
      if (!valid) {
        return OPERATOR_CANCELLED;
      }
      return WM_operator_name_call(
          C, connect_complete_op, wm::OpCallContext::ExecDefault, nullptr, nullptr);
    }
    if (component_menu_allows_command(leaf.id, command)) {
      if (component_captured_selection(command)) {
        const bool selected = !setting && source_context(C, data) &&
                              select_captured_object(C, data, command == "selection.hierarchy");
        cleanup(C, op);
        return selected ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
      }
      if (data.mode == CTX_MODE_EDIT_MESH && component_face_material_command(command)) {
        uint64_t current = 0;
        if (setting || !source_context(C, data) || !data.face_material_stamp ||
            !selected_modeling_context(C, "context.modeling_face", &current) ||
            current != data.face_material_stamp)
        {
          cleanup(C, op);
          return OPERATOR_CANCELLED;
        }
      }
      else if (setting || !source_context(C, data) ||
               (!component_menu_selection_wide(command) && !component_selected_context(C, data))) {
        cleanup(C, op);
        return OPERATOR_CANCELLED;
      }
      if (!material_uid.empty()) {
        const bool faces = data.mode == CTX_MODE_EDIT_MESH;
        const std::string uid(material_uid);
        const std::string name = leaf.label;
        cleanup(C, op);
        return component_material_invoke(C, faces, command, uid, name);
      }
      // Companion selection operations never preselect the captured pointer target.
      cleanup(C, op);
      const auto result = axismeld_hotbox_dispatch(C, command.c_str());
      return (result & OPERATOR_RUNNING_MODAL) ? OPERATOR_FINISHED : result;
    }
    if (leaf.id == "context.components.vertex_face" && command == "selection.vertex_face_pick") {
      /* Only the selected, captured mesh may enter edit mode. Hovering a different
       * mesh must never change the selection or start editing the old active mesh. */
      const bool edit = data.mode == CTX_MODE_EDIT_MESH;
      const Base *target = data.mode == CTX_MODE_OBJECT ? component_captured_base(C, data, true) :
                                                         nullptr;
      const bool valid = !setting && source_context(C, data) &&
                         (edit || (target && target == CTX_data_active_base(C) &&
                                   (target->flag & BASE_SELECTED)));
      cleanup(C, op);
      if (!valid) {
        return OPERATOR_CANCELLED;
      }
      const auto result = axismeld_hotbox_dispatch(C, command.c_str());
      return (result & OPERATOR_RUNNING_MODAL) ? OPERATOR_FINISHED : result;
    }
    if (!component_command(command) || !commit_component_target(C, data, command != "mode.object")) {
      cleanup(C, op);
      return OPERATOR_CANCELLED;
    }
    cleanup(C, op);
    axismeld_hotbox_dispatch(C, command.c_str());
    return OPERATOR_FINISHED;
  }
  /* Close the hotbox before invoking the dialog, unlike synchronous tool switches. */
  const bool angle_options = command == "selection.constraint_angle.options";
  if (angle_options &&
      (data.tool_root.empty() || companion_root(data.tool_root) != companion_owner(leaf.id) ||
       !source_context(C, data)))
  {
    return close_guard(C, op, true);
  }
  if (!data.state.trigger_released() && !data.tool_root.empty() && !setting && !angle_options &&
      tool_command_rearms(command))
  {
    rearm_tool(C, data);
    const wmOperatorStatus result = axismeld_hotbox_dispatch(C, command.c_str());
    // An armed, hidden tool has no open path to lay out. The next mouse press
    // refreshes both its capabilities and geometry at the new gesture origin.
    if ((result != OPERATOR_FINISHED && result != OPERATOR_CANCELLED) ||
        !source_context(C, data))
    {
      return close_guard(C, op, true);
    }
    return OPERATOR_RUNNING_MODAL;
  }
  if (!setting && hotbox_command_closes(command)) {
    const int trigger = data.trigger, mouse = data.component_session ? 0 : data.active_mouse;
    const bool tool_session = !data.tool_root.empty();
    const bool guard_trigger = !data.state.trigger_released();
    cleanup(C, op);
    int file_release_token = 0;
    axismeld_hotbox_dispatch(
        C, command.c_str(), &file_release_token, nullptr, 0, title.c_str(), title_row.c_str());
    // No source-area/region access after dispatch: mode/quad commands can destroy them.
    axismeld_hotbox_guard_begin(C, trigger, mouse, guard_trigger, mouse != 0, tool_session,
                               file_release_token);
    return OPERATOR_FINISHED;
  }
  const wmOperatorStatus result = setting ?
                                      axismeld_hotbox_setting(C, command.c_str(), value.c_str()) :
                                      axismeld_hotbox_dispatch(C,
                                                               command.c_str(),
                                                               nullptr,
                                                               nullptr,
                                                               0,
                                                               title.c_str(),
                                                               title_row.c_str());
  if (data.state.trigger_released()) {
    return close_guard(C, op, false);
  }
  if (result == OPERATOR_FINISHED) {
    data.projected_space = false;
    data.open_path.clear();
  }
  if (!source_context(C, data) || (result == OPERATOR_FINISHED && !refresh(C, data))) {
    return close_guard(C, op, true);
  }
  return OPERATOR_RUNNING_MODAL;
}

/* Only for navigation within one snapshot. Never retain an old layout across refresh(). */
static bool try_menu_path(bContext *C,
                          HotboxData &data,
                          std::vector<std::string> path,
                          std::vector<std::string> companion,
                          const bool marking)
{
  auto previous = std::move(data.menu_layout);
  data.open_path.swap(path);
  data.companion_path.swap(companion);
  const bool previous_marking = data.marking;
  data.marking = marking;
  hotbox_layout(data);  /* Includes the same-window overflow attempt. */
  if (data.menu_layout.supported) {
    cache_shortcuts(C, data);
    if (path != data.open_path) {
      data.painted_ring.clear();
    }
    return true;
  }

  data.menu_layout = std::move(previous);
  data.open_path.swap(path);
  data.companion_path.swap(companion);
  data.marking = previous_marking;
  data.pending_leaf.clear();
  data.dwell.park(data.pointer_position[0], data.pointer_position[1]);
  if (!data.reported_menu_space && !CTX_wm_reports(C)->reporttimer) {
    data.reported_menu_space = true;
    const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
    BKE_report(CTX_wm_reports(C),
               RPT_WARNING,
               zh ? "窗口不足以展开完整菜单，请放大窗口后重试" :
                    "Not enough space for the full menu. Enlarge the window and try again");
    WM_report_banner_show(CTX_wm_manager(C), CTX_wm_window(C));
  }
  return false;
}

static bool open_menu(bContext *C, HotboxData &data, const MenuRect &rect)
{
  if (rect.companion) {
    if (data.companion_path.empty()) {
      return try_menu_path(C, data, data.open_path, {rect.owner, rect.id}, data.marking);
    }
    const auto owner = std::find(data.companion_path.begin(), data.companion_path.end(), rect.owner);
    if (owner == data.companion_path.end()) { return false; }
    const size_t index = size_t(owner - data.companion_path.begin()) + 1;
    if (index < data.companion_path.size() && data.companion_path[index] == rect.id) { return true; }
    std::vector<std::string> next(data.companion_path.begin(), owner + 1);
    next.push_back(rect.id);
    return try_menu_path(C, data, data.open_path, std::move(next), data.marking);
  }
  const size_t prefix = !data.open_path.empty() && data.open_path.front() == "center" ? 1 : 0;
  if (rect.depth == 0) {
    if (rect.id == "views") {
      return true;
    }
    if (!prefix && !data.open_path.empty() && data.open_path.front() == rect.id) {
      return true;  // Returning to a parent retains the deeper path.
    }
    const auto companion = companion_root(rect.id);
    if (!companion.empty() &&
        (data.companion_path.empty() || data.companion_path.front() != companion))
    {
      return try_menu_path(C, data, {rect.id}, {std::string(companion)}, data.marking);
    }
    return try_menu_path(C, data, {rect.id}, data.companion_path, data.marking);
  }
  const size_t index = prefix + rect.depth;
  if (index > data.open_path.size()) {
    return false;
  }
  if (index < data.open_path.size() && data.open_path[index] == rect.id) {
    return true;
  }
  std::vector<std::string> next(data.open_path.begin(), data.open_path.begin() + index);
  next.push_back(rect.id);
  const bool main_list = data.tool_root.empty() && !prefix && !data.marking &&
                         ISKEYBOARD(data.trigger) && rect.native_menu &&
                         !rect.native_menu_standalone && !rect.direction_label &&
                         !rect.owner.empty();
  const bool opened = try_menu_path(C, data, std::move(next), data.companion_path, data.marking);
  if (opened && main_list) {
    /* A long cascade can switch from region to window bounds. Its parent is
     * protected at the NEW position only. Do not accept a newly exposed row
     * at the previous position until the gesture actually continues. */
    const float x = data.pointer_position[0], y = data.pointer_position[1];
    const MenuRect *hit = hit_menu_rect(data.menu_layout, x, y);
    if (hit && hit->native_menu && !hit->companion && hit->interactive) {
      const MenuNode *leaf = hotbox_find_node(data.snapshot.menus, hit->id);
      if (leaf && leaf->enabled && ELEM(leaf->kind, MenuKind::Command, MenuKind::Setting)) {
        data.dwell.park(x, y);
        data.hover_id.clear();
        data.hover_depth = -1;
        data.pending_leaf.clear();
      }
    }
  }
  return opened;
}

/* Like native popup menus, allow a diagonal stroke to cross sibling rows on its
 * way to a child. Space lists may open against the entire parent column group. */
static bool towards_list_child(HotboxData &data,
                                    const MenuRect &row,
                                    const std::string &child,
                                    const float previous[2])
{
  const double now = BLI_time_now_seconds();
  if (!data.cascade_deadline) {
    copy_v2_v2(data.cascade_start, previous);
  }
  else if (now >= data.cascade_deadline) {
    return false;
  }
  const float *start = data.cascade_start;
  const MenuRect *parent = hit_menu_rect(data.menu_layout, start[0], start[1]);
  if (!parent || parent->companion != row.companion || parent->id != child ||
      parent->owner != row.owner || parent->depth != row.depth || row.id == child ||
      (row.companion && parent->column != row.column))
  {
    return false;
  }
  const float *point = data.pointer_position;
  float left = parent->x, right = parent->x + parent->width;
  float bottom = parent->y, top = parent->y + parent->height;
  if (!row.companion) {
    /* Match cascade_columns, including parents with different column widths. */
    for (const MenuRect &column : data.menu_layout.native_columns) {
      if (!column.companion && column.owner == parent->owner && column.depth == parent->depth) {
        left = std::min(left, column.x);
        right = std::max(right, column.x + column.width);
        bottom = std::min(bottom, column.y);
        top = std::max(top, column.y + column.height);
      }
    }
  }
  const auto towards = [&](const int axis, const float direction, const float edge,
                           const float low, const float high) {
    if ((point[axis] - previous[axis]) * direction < 0 ||
        (point[axis] - start[axis]) * direction <= 0 || (edge - point[axis]) * direction <= 0)
    {
      return false;
    }
    float a[2], b[2];
    a[axis] = b[axis] = edge;
    a[1 - axis] = low;
    b[1 - axis] = high;
    return isect_point_tri_v2(point, start, a, b) != 0;
  };
  for (const MenuRect &column : data.menu_layout.native_columns) {
    if (column.companion != row.companion || column.owner != child) {
      continue;
    }
    const float x = column.x, x_end = x + column.width;
    const float y = column.y, y_end = y + column.height;
    /* An overlap fallback can still touch the original row instead of its group.
     * Never infer a bridge to a detached corner from a single aligned coordinate. */
    const bool beside = y < top && y_end > bottom;
    const bool stacked = !row.companion && x < right && x_end > left;
    const bool same = parent->column == row.column;
    if ((((same && std::abs(x - (parent->x + parent->width)) < 0.5f) ||
          (beside && std::abs(x - right) < 0.5f)) && towards(0, 1, x, y, y_end)) ||
        (((same && std::abs(x_end - parent->x) < 0.5f) ||
          (beside && std::abs(x_end - left) < 0.5f)) && towards(0, -1, x_end, y, y_end)) ||
        (stacked && std::abs(y - top) < 0.5f && towards(1, 1, y, x, x_end)) ||
        (stacked && std::abs(y_end - bottom) < 0.5f && towards(1, -1, y_end, x, x_end)))
    {
      if (!data.cascade_deadline) {
        data.cascade_deadline = now + 0.140;
      }
      return true;
    }
  }
  return false;
}

static bool standard_list_row(const HotboxData &data, const MenuRect &row)
{
  return data.tool_root.empty() && ISKEYBOARD(data.trigger) && !data.marking &&
         !data.open_path.empty() && data.open_path.front() != "center" && row.depth > 0 &&
         row.native_menu && !row.native_menu_standalone && !row.direction_label &&
         !row.tear_off && !row.companion && !row.owner.empty();
}

/* A released directory leaves the Space list posted. Hover can open another
 * directory there, but only a real press/release can run a command. */
static bool posted_list_navigation(bContext *C, HotboxData &data, const wmEvent *event)
{
  const bool motion = ISMOUSE_MOTION(event->type);
  const bool tick = event->type == TIMER && event->customdata == data.timer;
  if (data.active_mouse || data.open_path.empty() || !data.tool_root.empty() ||
      data.marking || event->modifier || (event->keymodifier && event->keymodifier != data.trigger))
  {
    data.posted_deadline = 0;
    return false;
  }
  if (!motion && !tick) {
    if (ISKEYBOARD(event->type) || ISMOUSE(event->type)) {
      data.posted_deadline = 0;
    }
    return false;
  }
  if (tick && !data.posted_deadline) {
    return false;
  }
  const double now = BLI_time_now_seconds();
  if (tick && now < data.posted_deadline) {
    return true;
  }
  const float x = motion ? (event->xy[0] - data.region->winrct.xmin) / data.scale :
                           data.pointer_position[0];
  const float y = motion ? (event->xy[1] - data.region->winrct.ymin) / data.scale :
                           data.pointer_position[1];
  const MenuRect *row = hit_menu_rect(data.menu_layout, x, y);
  const MenuNode *node = row && row->interactive && !row->option_box && standard_list_row(data, *row) ?
                             hotbox_find_node(data.snapshot.menus, row->id) :
                             nullptr;
  if (!node || !node->enabled || node->kind != MenuKind::Menu ||
      size_t(row->depth) > data.open_path.size() ||
      data.open_path[row->depth - 1] != row->owner ||
      (size_t(row->depth) < data.open_path.size() && data.open_path[row->depth] == row->id))
  {
    data.posted_deadline = 0;
    return false;
  }
  const bool same = data.posted_deadline && row->id == data.posted_directory &&
                    row->owner == data.posted_owner;
  if (motion) {
    if (!same) {
      data.posted_owner = row->owner;
      data.posted_directory = row->id;
      data.posted_deadline = now + 0.140;
    }
    return false;
  }
  data.posted_deadline = 0;
  if (same && data.hover_id == row->id) {
    const MenuRect rect = *row;
    open_menu(C, data, rect);
    ED_region_tag_redraw(data.region);
  }
  return true;
}

/* Both held lists share the aim corridor. Only the companion collapses on leaf hover. */
static bool cascade_navigation(bContext *C, HotboxData &data, const wmEvent *event)
{
  const bool motion = ISMOUSE_MOTION(event->type);
  const bool expired = event->type == TIMER && event->customdata == data.timer &&
                       data.cascade_deadline && BLI_time_now_seconds() >= data.cascade_deadline;
  if (!data.active_mouse || (event->type == data.active_mouse && event->val == KM_RELEASE)) {
    data.cascade_deadline = 0;
    return false;
  }
  if (!motion && !expired) {
    return data.cascade_deadline && event->type == TIMER && event->customdata == data.timer;
  }
  if (!data.tool_root.empty() && event->modifier != data.required_modifiers) {
    data.cascade_deadline = 0;
    return false;
  }
  float previous[2];
  copy_v2_v2(previous, data.pointer_position);
  if (motion) {
    data.pointer_position[0] = (event->xy[0] - data.region->winrct.xmin) / data.scale;
    data.pointer_position[1] = (event->xy[1] - data.region->winrct.ymin) / data.scale;
  }
  const auto *hit = hit_menu_rect(data.menu_layout, data.pointer_position[0], data.pointer_position[1]);
  /* The multi-column hull owns the gaps. It can carry an aimed motion across
   * a gutter but is never an actionable row, including on timer expiry. */
  const bool gutter = motion && hit && hit->id.empty() && !hit->interactive && !hit->native_menu &&
                      !hit->companion && hit->depth > 0 && data.tool_root.empty() &&
                      ISKEYBOARD(data.trigger) && !data.marking && !data.open_path.empty() &&
                      data.open_path.front() != "center";
  if (!hit || (!hit->companion && !gutter && !standard_list_row(data, *hit)) || hit->owner.empty() ||
      (expired && hit->id != data.hover_id))
  {
    data.cascade_deadline = 0;
    return false;
  }
  auto &path = hit->companion ? data.companion_path : data.open_path;
  const auto owner = std::find(path.begin(), path.end(), hit->owner);
  if (owner == path.end() || owner + 1 == path.end()) {
    data.cascade_deadline = 0;
    return false;
  }
  if (motion && (!hit->companion || data.tool_shown) &&
      towards_list_child(data, *hit, *(owner + 1), previous))
  {
    /* Keep normal hover and release handling. Only switching the cascade waits. */
    return false;
  }
  data.cascade_deadline = 0;
  const MenuNode *node = hotbox_find_node(data.snapshot.menus, hit->id);
  if (hit->companion && node && node->kind != MenuKind::Menu) {
    data.companion_path.erase(owner + 1, data.companion_path.end());
    hotbox_layout(data);
  }
  else if (expired && hit->interactive && node && node->enabled && node->kind == MenuKind::Menu) {
    /* Reuse the last real motion, never the timer's own coordinates. */
    const MenuRect rect = *hit;
    open_menu(C, data, rect);
  }
  if (expired) {
    ED_region_tag_redraw(data.region);
  }
  return expired;
}

static bool mask_tool_root(const std::string_view root)
{
  return root == "tools.component_mask" || root == "tools.polygon_mask";
}

static wmOperatorStatus start_hotbox(bContext *C,
                                     wmOperator *op,
                                     const wmEvent *event,
                                     const bool key_mark)
{
  std::string tool_root = key_mark ? key_mark_root : RNA_string_get(op->ptr, "tool_menu");
  if ((!key_mark && tool_root == key_mark_root) ||
      (key_mark && (!key_mark_poll(C) || RNA_string_get(op->ptr, "origin").empty())))
  {
    return OPERATOR_PASS_THROUGH;
  }
  const bool component = tool_root == "context.components";
  const bool creation = tool_root == "context.create";
  const bool object_modeling = tool_root == object_modeling_root;
  const bool modeling = object_modeling || modeling_root_domain(tool_root) >= 0;
  const bool conversion = tool_root == "context.convert";
  const bool history = tool_root == history_root;
  const bool mask = mask_tool_root(tool_root);
  const bool knife = tool_root == knife_root;
  const bool ring = is_ring_menu(tool_root);
  const bool personal = personal_marking_root(tool_root);
  const bool tool = key_mark || personal || mask || knife || ring ||
                    tool_root == "tools.select" || tool_root == "tools.move" ||
                    tool_root == "tools.rotate" || tool_root == "tools.scale";
  const bool direct_context = !key_mark && RNA_boolean_get(op->ptr, "direct_context");
  const bool from_key = key_mark || RNA_boolean_get(op->ptr, "use_trigger_event");
  if (personal &&
      (!from_key || direct_context || RNA_struct_property_is_set(op->ptr, "menu_json") ||
       !axismeld_view_context_poll(C) || !CTX_wm_workspace(C) ||
       !screen_maya_layout(CTX_wm_window(C))))
  {
    return OPERATOR_PASS_THROUGH;
  }
  const bool bezier = bezier_tool_root(tool_root);
  if (tool_root == bezier_menu ||
      (bezier && (direct_context || from_key || CTX_data_mode_enum(C) != CTX_MODE_EDIT_CURVE ||
                  event->type != RIGHTMOUSE || event->modifier != KM_SHIFT || event->keymodifier)))
  {
    return OPERATOR_PASS_THROUGH;
  }
  const bool control_press = component && !direct_context && !from_key &&
                             event->type == RIGHTMOUSE && !event->modifier && !event->keymodifier;
  const bool control_edit = control_press &&
                            ELEM(CTX_data_mode_enum(C), CTX_MODE_EDIT_CURVE,
                                 CTX_MODE_EDIT_SURFACE, CTX_MODE_EDIT_LATTICE);
  if (tool_root == control_rmb_root || tool_root == control_rmb_menu) {
    return OPERATOR_PASS_THROUGH;
  }
  if (mask && (!from_key || direct_context ||
               (!ELEM(CTX_data_mode_enum(C), CTX_MODE_OBJECT, CTX_MODE_EDIT_MESH) &&
                !(tool_root == "tools.component_mask" &&
                  ELEM(CTX_data_mode_enum(C), CTX_MODE_EDIT_CURVE, CTX_MODE_EDIT_SURFACE)))))
  {
    return OPERATOR_PASS_THROUGH;
  }
  /* Keep the internal RNA identifier for scripts using the extended-mode entry. */
  const bool extended_space = !key_mark && RNA_boolean_get(op->ptr, "pose_playback");
  const bool paint_space = CTX_data_mode_enum(C) == CTX_MODE_SCULPT ||
                           pencil_space_mode(CTX_data_mode_enum(C));
  unsigned int extended_object_uid = 0, extended_data_uid = 0;
  if (extended_space) {
    const bScreen *playing = ED_screen_animation_playing(CTX_wm_manager(C));
    if (playing && playing->scrubbing) {
      return OPERATOR_PASS_THROUGH;
    }
    Object *object = CTX_data_active_object(C);
    if (!object || !object->data ||
        (paint_space ? !modeling_menu_poll(C) :
                       (CTX_data_mode_enum(C) != CTX_MODE_POSE || object->type != OB_ARMATURE)) ||
        !from_key || direct_context || !tool_root.empty() ||
        event->type != EVT_SPACEKEY || event->modifier || event->keymodifier ||
        event->val != KM_PRESS || (event->flag & WM_EVENT_IS_REPEAT) ||
        RNA_struct_property_is_set(op->ptr, "menu_json"))
    {
      return OPERATOR_PASS_THROUGH;
    }
    extended_object_uid = object->id.session_uid;
    extended_data_uid = static_cast<ID *>(object->data)->session_uid;
  }
  else if (paint_space) {
    return OPERATOR_PASS_THROUGH;
  }
  else if (ELEM(CTX_data_mode_enum(C), CTX_MODE_EDIT_ARMATURE, CTX_MODE_POSE)) {
    /* Outside the extended hotbox session only held tool keys belong here. */
    if (!tool || !from_key || direct_context) {
      return OPERATOR_PASS_THROUGH;
    }
  }
  else if (!tool_root.empty() &&
           ELEM(CTX_data_mode_enum(C), CTX_MODE_EDIT_CURVE, CTX_MODE_EDIT_SURFACE, CTX_MODE_EDIT_LATTICE))
  {
    /* The ordinary RMB may resolve to a control-point session after parsing. */
    if ((!control_edit && !bezier && (!tool || from_key == direct_context)) || !modeling_menu_poll(C))
    {
      return OPERATOR_PASS_THROUGH;
    }
  }
  else if (!key_mark && !tool_root.empty() && !axismeld_view_context_poll(C)) {
    return OPERATOR_PASS_THROUGH;
  }
  if (from_key && !extended_space) {
    /* A nested Python invoke reads the latest window state, which can already hold the
     * release or a later key. The dispatcher keeps the current press at the queue head. */
    const wmEvent *trigger = CTX_wm_window(C)->runtime->event_queue.first();
    if (direct_context || (!tool_root.empty() && !tool && !history) || !trigger ||
        !ISKEYBOARD(trigger->type) || trigger->val != KM_PRESS ||
        (trigger->flag & WM_EVENT_IS_REPEAT))
    {
      return OPERATOR_CANCELLED;
    }
    if ((personal || key_mark) && (trigger->type == EVT_ESCKEY || ISKEYMODIFIER(trigger->type) ||
                     trigger->keymodifier))
    {
      return OPERATOR_PASS_THROUGH;
    }
    event = trigger;
  }
  const bool direct = component || bezier || creation || modeling || direct_context;
  if ((conversion && !direct_context) || (direct_context && !conversion && !tool)) {
    return OPERATOR_CANCELLED;
  }
  if ((!ISKEYBOARD(event->type) &&
       !(direct && ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE, RIGHTMOUSE))) ||
      event->val != KM_PRESS || (event->flag & WM_EVENT_IS_REPEAT) ||
      (component && event->modifier) ||
      ((creation || modeling || direct_context) && (event->modifier & ~(KM_SHIFT | KM_CTRL)))) {
    return OPERATOR_PASS_THROUGH;
  }
  wmWindow *window = CTX_wm_window(C);
  for (const wmEventHandler &handler : window->runtime->modalhandlers) {
    if (handler.flag & WM_HANDLER_DO_FREE) {
      continue;
    }
    if (!paint_space && handler.type == WM_HANDLER_TYPE_OP &&
        ring_can_browse(tool_root, reinterpret_cast<const wmEventHandler_Op &>(handler)) &&
        (tool_root.empty() || (modeling && !object_modeling) || (direct_context && !conversion)) &&
        WM_modal_tool_browse(C, reinterpret_cast<const wmEventHandler_Op *>(&handler), event))
    {
      continue;
    }
    if (!tool_root.empty() && handler.type == WM_HANDLER_TYPE_OP &&
        axismeld_hotbox_guard_allows_tool_session(
            reinterpret_cast<const wmEventHandler_Op &>(handler).op, event->type))
    {
      // The priority guard retains its old key; it does not own this trigger or the mouse.
      continue;
    }
    if ((from_key || direct) && handler.type == WM_HANDLER_TYPE_UI) {
      /* A mode switch or completed edit can animate the sidebar, tool panels or HUD.
       * Their animation timers do not own input. Keep checking all other handlers,
       * including button edits, drags and popups. */
      const auto &ui_handler = reinterpret_cast<const wmEventHandler_UI &>(handler);
      const auto &owner = ui_handler.context;
      ScrArea *area = CTX_wm_area(C);
      const ARegion *source = CTX_wm_region(C);
      if (area && source && source->regiontype == RGN_TYPE_WINDOW && owner.area == area &&
          !owner.region_popup && owner.region && ui::panel_handler_is_animating(ui_handler) &&
          ELEM(owner.region,
               BKE_area_find_region_type(area, RGN_TYPE_UI),
               BKE_area_find_region_type(area, RGN_TYPE_TOOLS),
               BKE_area_find_region_type(area, RGN_TYPE_HUD)))
      {
        continue;
      }
    }
    if (ELEM(handler.type, WM_HANDLER_TYPE_OP, WM_HANDLER_TYPE_UI)) {
      return OPERATOR_PASS_THROUGH;
    }
  }
  /* Keyboard tools already refresh on every stroke. Avoid building and measuring a
   * duplicate catalog on key-down, including for a tap that never opens a menu. */
  const bool explicit_menu = !key_mark && RNA_struct_property_is_set(op->ptr, "menu_json");
  RingMenuState ring_state;
  if (ring && (!direct_context || explicit_menu || from_key ||
               !ring_menu_state(C, tool_root, ring_state)))
  {
    return OPERATOR_PASS_THROUGH;
  }
  KnifeMenuState knife_state;
  if (knife && (!direct_context || explicit_menu || from_key ||
                !EDBM_knife_menu_state(C, knife_state)))
  {
    return OPERATOR_PASS_THROUGH;
  }
  /* A keyboard tap needs neither the workflow catalog nor its draw surface. Keep
   * explicit snapshots eager so invalid script inputs never capture the keyboard. */
  const bool deferred = from_key && (tool || tool_root.empty()) && !explicit_menu;
  const bool pick_first = control_press && !explicit_menu && CTX_data_mode_enum(C) == CTX_MODE_OBJECT;
  const auto pick = [&]() -> Base * {
    const int mval[2] = {event->xy[0] - CTX_wm_region(C)->winrct.xmin,
                         event->xy[1] - CTX_wm_region(C)->winrct.ymin};
    return ED_view3d_give_nearest_selectable_base_under_cursor(C, mval);
  };
  unsigned int picked_uid = 0, hover_uid = 0, hover_data_uid = 0, hover_active_uid = 0;
  std::vector<std::pair<unsigned int, unsigned int>> hover_selection;
  std::string json;
  EditPreselection edit_target;
  uint64_t edit_selection_stamp = 0;
  bool projection_only = false;
  unsigned int object_target_uid = 0, object_target_data_uid = 0, object_active_uid = 0;
  std::vector<std::pair<unsigned int, unsigned int>> object_selection;
  const bool model_press = modeling && !explicit_menu && !from_key &&
                           ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE, RIGHTMOUSE);

  /* Choose the target before asking Python for any menu rows. In particular, a miss
   * must pass through to the separately remappable Create binding without resolving
   * Object actions. Never retain a Base or a Python BMesh wrapper across refresh. */
  const auto capture_model = [&]() -> wmOperatorStatus {
    if ((object_modeling || !selected_modeling_context(C, tool_root, &edit_selection_stamp)) &&
        !WM_modal_tool_dispatch(C, nullptr, nullptr))
    {
      return OPERATOR_CANCELLED;
    }
    if (object_modeling) {
      if (!object_selection_signature(C, object_selection, object_active_uid, &projection_only)) {
        return OPERATOR_PASS_THROUGH;
      }
      if (object_selection.empty()) {
        if (!ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE, RIGHTMOUSE)) {
          return OPERATOR_PASS_THROUGH;
        }
        Base *target = pick();
        if (!component_target_valid(C, target) || !BASE_VISIBLE(CTX_wm_view3d(C), target)) {
          return OPERATOR_PASS_THROUGH;
        }
        object_target_uid = target->object->id.session_uid;
        object_target_data_uid = static_cast<ID *>(target->object->data)->session_uid;
      }
    }
    else if (!edit_selection_stamp &&
             !selected_modeling_context(C, tool_root, &edit_selection_stamp))
    {
      if (!ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE, RIGHTMOUSE) ||
          !capture_edit_target(C, event, modeling_root_domain(tool_root), edit_target) ||
          edit_target_call(C, edit_target, "") != OPERATOR_FINISHED)
      {
        return OPERATOR_PASS_THROUGH;
      }
      PointerRNA ptr = RNA_id_pointer_create(&CTX_wm_manager(C)->id);
      json = RNA_string_get(&ptr, "axismeld_hotbox_snapshot");
    }
    return OPERATOR_FINISHED;
  };
  if (model_press) {
    const auto status = capture_model();
    if (status != OPERATOR_FINISHED) {
      return status;
    }
    if (!edit_target.object_uid) {
      json = axismeld_hotbox_refresh(C, false, false, 0, nullptr, tool_root.c_str());
    }
    if (json.empty() || CTX_wm_window(C) != window || !axismeld_view_context_poll(C)) {
      return OPERATOR_PASS_THROUGH;
    }
  }
  else if (pick_first) {
    /* A selected polygon under the pointer may become active on commit without
     * losing its peers. Mixed/CAD selections keep the selected active object.
     * The property hints only prevent retargeting, never authorize CAD actions. */
    const Base *active = CTX_data_active_base(C);
    bool multiple = false;
    bool polygons_only = true;
    if (active && (active->flag & BASE_SELECTED)) {
      ViewLayer *view_layer = CTX_data_view_layer(C);
      BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), view_layer);
      for (const Base &base : *BKE_view_layer_object_bases_get(view_layer)) {
        if (!(base.flag & BASE_SELECTED)) {
          continue;
        }
        multiple |= &base != active;
        const Object *object = base.object;
        if (object->type != OB_MESH ||
            IDP_GetPropertyFromGroup_null(object->id.properties, "nproto_brep") ||
            IDP_GetPropertyFromGroup_null(object->id.properties, "nproto_cage_of"))
        {
          polygons_only = false;
        }
        if (multiple && !polygons_only) {
          break;
        }
      }
    }
    const Base *picked = multiple && !polygons_only ? active : pick();
    if (multiple && (!picked || !(picked->flag & BASE_SELECTED))) {
      picked = active;
    }
    if (picked) {
      picked_uid = picked->object->id.session_uid;
      if (const Object *hover = control_rmb_object(C, picked)) {
        hover_uid = picked_uid;
        hover_data_uid = static_cast<const ID *>(hover->data)->session_uid;
        component_selection_signature(C, hover_selection, hover_active_uid);
      }
    }
    /* Never carry a Base across Python or turn a disappeared hit into a background click. */
    ViewLayer *layer = CTX_data_view_layer(C);
    const auto *workspace = CTX_wm_workspace(C);
    const auto *scene = CTX_data_scene(C);
    const auto *area = CTX_wm_area(C);
    const auto *region = CTX_wm_region(C);
    json = axismeld_hotbox_refresh(C, false, true, hover_uid);
    if (json.empty() || CTX_data_mode_enum(C) != CTX_MODE_OBJECT || CTX_wm_window(C) != window ||
        CTX_wm_area(C) != area || CTX_wm_region(C) != region || CTX_data_view_layer(C) != layer ||
        CTX_wm_workspace(C) != workspace || CTX_data_scene(C) != scene)
    {
      return OPERATOR_PASS_THROUGH;
    }
  }
  else if (!deferred && !knife && !ring) {
    json = RNA_string_get(op->ptr, "menu_json");
  }
  MenuSnapshot snapshot{};
  std::string error;
  if (ring) {
    ring_menu_build(snapshot, ring_state);
  }
  else if (knife) {
    knife_menu_build(snapshot, knife_state);
  }
  else if (!deferred && !parse_menu_snapshot(json, snapshot, error)) {
    if (pick_first) {
      return OPERATOR_PASS_THROUGH;
    }
    BKE_report(op->reports, RPT_WARNING, error.c_str());
    return OPERATOR_CANCELLED;
  }
  /* This internal menu is only reachable after a native background pick. */
  if (!component && hotbox_find_node(snapshot.menus, empty_rmb_root)) {
    return OPERATOR_CANCELLED;
  }
  const MenuNode *control_ring = hotbox_find_node(snapshot.menus, control_rmb_root);
  const MenuNode *control_list = hotbox_find_node(snapshot.menus, control_rmb_menu);
  if ((!component && (control_ring || control_list)) ||
      !bezier_snapshot_allowed(snapshot, tool_root))
  {
    return OPERATOR_CANCELLED;
  }
  if (!tool_root.empty() && !deferred && !component) {
    const MenuNode *root = radial_root(snapshot, tool_root);
    if ((!tool && !direct && !history) || !root) {
      return OPERATOR_CANCELLED;
    }
    if (creation && (!creation_tree_allowed(*root) ||
        (hotbox_find_node(snapshot.menus, creation_menu) &&
         !creation_tree_allowed(*hotbox_find_node(snapshot.menus, creation_menu))))) {
      return OPERATOR_CANCELLED;
    }
    if (modeling && !modeling_tree_allowed(*root, tool_root)) {
      return OPERATOR_CANCELLED;
    }
    if (conversion && !conversion_tree_allowed(*root)) { return OPERATOR_CANCELLED; }
    if (history && !history_tree_allowed(*root)) { return OPERATOR_CANCELLED; }
  }
  if (component) {
    if (const auto *menu = hotbox_find_node(snapshot.menus, "context.component_menu")) {
      if (!component_companion_tree_allowed(*menu)) { return OPERATOR_CANCELLED; }
    }
  }
  if (conversion) {
    if (const auto *menu = hotbox_find_node(snapshot.menus, "context.convert_menu")) {
      if (!conversion_tree_allowed(*menu)) { return OPERATOR_CANCELLED; }
    }
  }
  if (modeling && !object_modeling) {
    if (const auto *menu = hotbox_find_node(snapshot.menus, companion_root(tool_root))) {
      if (!modeling_companion_tree_allowed(*menu, tool_root)) { return OPERATOR_CANCELLED; }
    }
  }
  /* Keep validating externally supplied snapshots before any modal hand-off. */
  if (modeling && !model_press) {
    const auto status = capture_model();
    if (status != OPERATOR_FINISHED) {
      return status;
    }
    if (edit_target.object_uid) {
      if (!parse_menu_snapshot(json, snapshot, error) || !bezier_snapshot_allowed(snapshot)) {
        return OPERATOR_CANCELLED;
      }
      const MenuNode *root = radial_root(snapshot, tool_root);
      const MenuNode *list = hotbox_find_node(snapshot.menus, companion_root(tool_root));
      if (!root || !modeling_tree_allowed(*root, tool_root) ||
          (list && !modeling_companion_tree_allowed(*list, tool_root)))
      {
        return OPERATOR_CANCELLED;
      }
    }
  }
  unsigned int target_uid = 0;
  if (object_modeling) {
    if (const auto *companion = hotbox_find_node(snapshot.menus, object_modeling_menu)) {
      if (!object_companion_tree_allowed(*companion)) { return OPERATOR_CANCELLED; }
    }
    /* Enable only the allowlisted actions which carry a captured mesh identity. */
    const auto enable = [&](auto &&self, std::vector<MenuNode> &nodes) -> void {
      for (MenuNode &node : nodes) {
        if (node.id == object_modeling_root) {
          if (object_target_uid) {
            const auto visit = [&](auto &&descend, std::vector<MenuNode> &children) -> void {
              for (MenuNode &child : children) {
                if (child.kind == MenuKind::Command &&
                    modeling_root_allows_command(object_modeling_root, child.command))
                {
                  enable_preselected_object_command(child);
                }
                descend(descend, child.children);
              }
            };
            visit(visit, node.children);
          }
          return;
        }
        self(self, node.children);
      }
    };
    enable(enable, snapshot.menus);
    const auto enable_companion = [&](auto &&self, std::vector<MenuNode> &nodes) -> void {
      for (auto &node : nodes) {
        if (object_target_uid && node.kind == MenuKind::Command &&
            object_menu_allows_command(node.id, node.command)) {
          if (object_menu_target_aware(node.command)) {
            enable_preselected_object_command(node);
          }
          else {
            node.enabled = false;
            node.reason = "Requires an existing Mesh selection; pointer preselection is not supported for this action";
          }
        }
        self(self, node.children);
      }
    };
    enable_companion(enable_companion, snapshot.menus);
  }
  if (creation) {
    if (!empty_object_selection(C)) {
      return OPERATOR_PASS_THROUGH;
    }
    if (ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE, RIGHTMOUSE)) {
      const int mval[2] = {event->xy[0] - CTX_wm_region(C)->winrct.xmin,
                           event->xy[1] - CTX_wm_region(C)->winrct.ymin};
      if (ED_view3d_give_nearest_selectable_base_under_cursor(C, mval)) {
        return OPERATOR_PASS_THROUGH;
      }
    }
  }
  const Object *control = nullptr;
  /* The captured control domain belongs to the active selection only. A hit on
   * another single-selection target retains the original native hover behavior. */
  const Object *active_object = CTX_data_active_object(C);
  const bool cad_control = control_press && control_ring && active_object &&
                           (!picked_uid || picked_uid == active_object->id.session_uid) &&
                           hotbox_find_node(control_ring->children,
                                            "context.control_points.cad_object");
  if (control_edit || bezier || cad_control) {
    control = control_rmb_object(C, nullptr, cad_control);
    if (!control || !CTX_wm_workspace(C)) {
      return OPERATOR_PASS_THROUGH;
    }
  }
  if (component && !cad_control && CTX_data_mode_enum(C) == CTX_MODE_OBJECT) {
    Base *target = nullptr;
    if (pick_first) {
      target = picked_uid ? picked_base_by_uid(C, picked_uid) : nullptr;
      if (picked_uid && !target) {
        return OPERATOR_PASS_THROUGH;
      }
    }
    else if (ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE, RIGHTMOUSE)) {
      target = pick();
    }
    if (hover_uid) {
      control = control_rmb_object(C, target);
      if (!control || static_cast<const ID *>(control->data)->session_uid != hover_data_uid) {
        return OPERATOR_PASS_THROUGH;
      }
    }
    else if (control_press && (!target || target == CTX_data_active_base(C))) {
      control = control_rmb_object(C);
    }
    if (control) {
      /* Never pass the control object to the mesh companion preparation. */
      target = nullptr;
    }
    else if (target && !component_target_valid(C, target)) {
      return OPERATOR_PASS_THROUGH;
    }
    else if (!target && event->type == RIGHTMOUSE && empty_object_selection(C)) {
      const MenuNode *background = hotbox_find_node(snapshot.menus, empty_rmb_root);
      if (!background || !empty_rmb_tree_allowed(*background)) {
        return OPERATOR_PASS_THROUGH;
      }
      tool_root = empty_rmb_root;
    }
    else if (!target) {
      target = CTX_data_active_base(C);
      if (!component_target_valid(C, target) || !(target->flag & BASE_SELECTED)) {
        return OPERATOR_PASS_THROUGH;
      }
    }
    if (target) {
      target_uid = target->object->id.session_uid;
      enable_component_target_commands(snapshot.menus);
    }
  }
  if (bezier) {
    target_uid = control->id.session_uid;
  }
  else if (control) {
    if (!CTX_wm_workspace(C) || !control_ring || !control_list || !control_ring->enabled ||
        control_ring->kind != MenuKind::Menu || control_ring->presentation != "radial" ||
        control_list->kind != MenuKind::Menu || control_list->presentation != "list" ||
        !control_list->enabled || !control_tree_allowed(*control_ring) ||
        !control_tree_allowed(*control_list))
    {
      return OPERATOR_PASS_THROUGH;
    }
    tool_root = control_rmb_root;
    target_uid = control->id.session_uid;
  }
  else if (component && !radial_root(snapshot, "context.components")) {
    return OPERATOR_CANCELLED;
  }
  auto *data = new HotboxData();
  data->extended_object_uid = extended_object_uid;
  data->extended_data_uid = extended_data_uid;
  data->cad_control = cad_control;
  data->component_target_uid = target_uid;
  data->component_view_layer = CTX_data_view_layer(C);
  if (key_mark) {
    data->key_origin = RNA_string_get(op->ptr, "origin");
    if (CTX_wm_area(C)->spacetype == SPACE_GRAPH) {
      data->graph_space = CTX_wm_space_graph(C);
    }
  }
  if (personal || key_mark) {
    data->personal_workspace_uid = CTX_wm_workspace(C)->id.session_uid;
  }
  if (mask || conversion || (component && CTX_data_mode_enum(C) == CTX_MODE_EDIT_MESH)) {
    data->mask_source = history_context(C);
  }
  if (control) {
    data->control_workspace_uid = CTX_wm_workspace(C)->id.session_uid;
    data->component_data_uid = static_cast<const ID *>(control->data)->session_uid;
    if (hover_uid) {
      data->control_hover = true;
      data->component_selection = std::move(hover_selection);
      data->component_active_uid = hover_active_uid;
    }
    else if (CTX_data_mode_enum(C) == CTX_MODE_OBJECT) {
      component_selection_signature(C, data->component_selection, data->component_active_uid);
    }
  }
  else if (component && tool_root != empty_rmb_root) {
    Base *target = nullptr;
    BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), data->component_view_layer);
    for (Base &base : *BKE_view_layer_object_bases_get(data->component_view_layer)) {
      if (base.object->id.session_uid == target_uid) { target = &base; break; }
    }
    if (!target && CTX_data_mode_enum(C) == CTX_MODE_EDIT_MESH) { target = CTX_data_active_base(C); }
    if (CTX_data_mode_enum(C) == CTX_MODE_OBJECT) {
      component_selection_signature(C, data->component_selection, data->component_active_uid);
      data->component_selected_target = target && target == CTX_data_active_base(C) &&
                                        (target->flag & BASE_SELECTED);
      data->component_data_uid = target && target->object->data ?
          static_cast<ID *>(target->object->data)->session_uid : 0;
    }
    const auto prepare = [&](auto &&self, std::vector<MenuNode> &nodes) -> void {
      for (MenuNode &node : nodes) {
        if ((node.id == "context.components.uv.uv" || node.id == "context.components.uv.shell") &&
            CTX_data_mode_enum(C) == CTX_MODE_OBJECT &&
            (!target || target->object->type != OB_MESH ||
             id_cast<Mesh *>(target->object->data)->active_uv_map_name().is_empty()))
        {
          node.enabled = false;
          node.reason = "Requires an editable mesh with an active UV map";
        }
        if (node.id == "context.component_menu.object" && target) {
          // ID names are already bounded UTF-8. Replace ASCII controls without
          // truncating or modifying any byte of a multibyte character.
          node.label = std::string(target->object->id.name + 2);
          for (char &byte : node.label) {
            if (static_cast<unsigned char>(byte) < 32 || byte == 127) { byte = ' '; }
          }
          node.label += "...";
        }
        if (node.kind == MenuKind::Command && component_menu_allows_command(node.id, node.command) &&
            !component_menu_selection_wide(node.command) &&
            !component_captured_selection(node.command) && !data->component_selected_target) {
          if (node.enabled && CTX_data_mode_enum(C) == CTX_MODE_EDIT_MESH &&
              component_face_material_command(node.command) &&
              (data->face_material_stamp ||
               selected_modeling_context(C, "context.modeling_face", &data->face_material_stamp)))
          {
            continue;
          }
          node.enabled = false;
          node.reason = "Requires the captured target to be the selected active Object; selection is not changed on open";
        }
        self(self, node.children);
      }
    };
    prepare(prepare, snapshot.menus);
    if (control_press && CTX_data_mode_enum(C) == CTX_MODE_EDIT_MESH &&
        !hotbox_find_node(snapshot.menus, connect_complete_id))
    {
      MenuNode *list = connect_companion(snapshot);
      if (list && connect_completion_state(C, data->connect_completion, event)) {
        const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
        MenuNode row{};
        row.kind = MenuKind::Command;
        row.enabled = true;
        row.id = row.command = connect_complete_id;
        row.label = zh ? "完成工具" : "Complete Tool";
        list->children.push_back(std::move(row));
      }
    }
  }
  data->tool_root = tool_root;
  data->component_session = component || bezier;
  data->creation_session = creation;
  data->modeling_session = modeling;
  data->object_modeling_session = object_modeling;
  data->projection_only = projection_only;
  data->direct_context_session = direct_context;
  data->knife_state = knife_state;
  data->ring_state = ring_state;
  data->conversion_session = conversion;
  data->history_session = history;
  data->edit_target = edit_target;
  data->edit_selection_stamp = edit_selection_stamp;
  if (const auto companion = companion_root(tool_root); !companion.empty()) {
    data->companion_path = {std::string(companion)};
  }
  data->object_target_uid = object_target_uid;
  data->object_target_data_uid = object_target_data_uid;
  data->object_active_uid = object_active_uid;
  data->object_selection = std::move(object_selection);
  // Keyboard tool bindings may be remapped with modifiers, which must survive each rearmed stroke.
  // Primary Space keeps its independent modifier handling; component invokes are unmodified.
  data->required_modifiers = !tool_root.empty() ? event->modifier : wmEventModifierFlag(0);
  data->invocation_modifiers = data->required_modifiers;
  data->projected_space = deferred && tool_root.empty();
  data->tap_eligible = (tool_root.empty() && !extended_space && RNA_boolean_get(op->ptr, "tap_quad")) ||
                       (key_mark && !data->graph_space && RNA_boolean_get(op->ptr, "tap") &&
                        event->type == EVT_SKEY && event->modifier == KM_SHIFT);
  install_snapshot(*data, std::move(snapshot));
  hotbox_bind_source(C, *data);
  data->trigger = event->type;
  data->mode = CTX_data_mode_enum(C);
  data->scene_uid = CTX_data_scene(C)->id.session_uid;
  if (tool_root.empty() && data->mode == CTX_MODE_OBJECT) {
    if (Object *camera = panel_camera(C)) {
      data->background_camera_uid = camera->id.session_uid;
      data->background_data_uid = camera->data->session_uid;
    }
  }
  data->scale = UI_SCALE_FAC;
  data->safe_bounds = hotbox_window_bounds(*window, *data->region, data->scale);
  data->center[0] = (event->xy[0] - data->region->winrct.xmin) / data->scale;
  data->center[1] = (event->xy[1] - data->region->winrct.ymin) / data->scale;
  if (!deferred) {
    hotbox_measure(*data);
  }
  if (tool_root.empty() && !deferred) {
    hotbox_layout(*data);
  }
  if (tool_root.empty() && !deferred && !data->menu_layout.supported) {
    BKE_report(op->reports,
               RPT_WARNING,
               "Viewport cannot fit hotbox targets (minimum 340 x 200 logical pixels)");
  }
  data->state.begin(BLI_time_now_seconds(), key_mark ? 0.4f : RNA_float_get(op->ptr, "tap_seconds"));
  op->customdata = data;
  if (data->projected_space &&
      (!refresh(C, *data, false, "@titles") || !source_context(C, *data))) {
    cleanup(C, op);
    return OPERATOR_CANCELLED;
  }
  if (tool_root.empty() && data->menu_layout.supported) {
    data->draw_handle = WM_draw_cb_activate(data->window, hotbox_window_draw, data);
  }
  if (direct) {
    data->tool_shown = true;
    data->active_mouse = event->type;
    data->origin[0] = data->press_position[0] = data->pointer_position[0] = data->center[0];
    data->origin[1] = data->press_position[1] = data->pointer_position[1] = data->center[1];
    data->open_path = {tool_root};
    data->dwell.park(data->origin[0], data->origin[1]);
    hotbox_layout(*data);
    if (!data->menu_layout.supported && data->connect_completion.selection) {
      /* Never sacrifice the original component ring or its list on a short viewport. */
      MenuNode *list = connect_companion(data->snapshot);
      if (list && !list->children.empty() && list->children.back().id == connect_complete_id) {
        list->children.pop_back();
        data->connect_completion = {};
        hotbox_measure(*data);
        hotbox_layout(*data);
      }
    }
    if (!data->menu_layout.supported) {
      cleanup(C, op);
      return OPERATOR_PASS_THROUGH;
    }
    cache_shortcuts(C, *data);
    data->draw_handle = WM_draw_cb_activate(data->window, hotbox_window_draw, data);
  }
  data->timer = WM_event_timer_add(CTX_wm_manager(C), window, TIMER, .02);
  WM_event_add_modal_handler(C, op);
  ED_region_tag_redraw(data->region);
  return OPERATOR_RUNNING_MODAL;
}

static wmOperatorStatus invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  return start_hotbox(C, op, event, false);
}

static wmOperatorStatus invoke_key_mark(bContext *C, wmOperator *op, const wmEvent *event)
{
  return start_hotbox(C, op, event, true);
}

/* Layout fitting may move paint to keep complete labels within a window.
 * Input always belongs to the last posted layer, including on fast release. */
static bool ring_drawn(const HotboxData &data)
{
  return !data.menu_layout.return_regions.empty() &&
         data.painted_ring == data.menu_layout.return_regions.back().id;
}

static std::array<float, 2> stroke_center(const HotboxData &data)
{
  if (!data.menu_layout.return_regions.empty()) {
    const auto &ring = data.menu_layout.return_regions.back();
    if (ring_drawn(data)) {
      return {ring.x + ring.width / 2, ring.y + ring.height / 2};
    }
    if (const auto point = data.radial_centers.find(ring.id); point != data.radial_centers.end()) {
      return point->second;
    }
  }
  const float *origin = !data.tool_root.empty() || data.marking || data.in_outer_zone() ?
                            data.origin : data.press_position;
  return {origin[0], origin[1]};
}

static const MenuRect *radial_hover(const HotboxData &data, const float x, const float y)
{
  if (data.open_path.empty() || data.menu_layout.return_regions.empty()) {
    return nullptr;
  }
  const auto origin = stroke_center(data);
  return hit_marking_menu_rect(
      data.menu_layout, data.open_path.back(), x, y, ring_drawn(data) ? nullptr : &origin);
}

static bool at_root_cancel(const HotboxData &data, const float x, const float y)
{
  // Once drawn, the active layer owns both its buttons and its cancellation
  // region. The initial stationary release is guarded separately by dwell.park.
  if (ring_drawn(data) || data.menu_layout.return_regions.size() > 1) {
    return false;
  }
  const float *origin = !data.tool_root.empty() || data.marking || data.in_outer_zone() ?
                            data.origin : data.press_position;
  const float dx = x - origin[0], dy = y - origin[1];
  return dx * dx + dy * dy <= 12 * 12;
}

/* A center return consumes this event. A sibling return keeps it for normal
 * hover/release, including the last sample of a fast stroke. */
static bool retract_menu(HotboxData &data, const float x, const float y, const bool motion)
{
  if (data.return_path != data.open_path) {
    data.return_path = data.open_path;
    data.center_return_armed = false;
  }
  std::string target = menu_return_target(data.menu_layout, x, y);
  const MenuNode *current_owner = data.open_path.empty() ? nullptr :
                                  hotbox_find_node(data.snapshot.menus, data.open_path.back());
  if (current_owner && current_owner->presentation == "radial" && target != current_owner->id) {
    // Hidden ancestor centers can lie in the current ring's extended direction regions.
    // Only returning to this ring's own center retracts it; the real origin cancels below.
    target.clear();
  }
  if (data.menu_layout.return_regions.size() > 1 && !data.open_path.empty()) {
    const MenuRect &current = data.menu_layout.return_regions.back();
    if (current.id == data.open_path.back() && data.open_path.size() > 1) {
      const auto origin = stroke_center(data);
      const MenuRect *visible = hit_menu_rect(data.menu_layout, x, y);
      const bool inside = (!visible || visible->depth < current.depth) &&
                          std::abs(x - origin[0]) <= current.width / 2 &&
                          std::abs(y - origin[1]) <= current.height / 2;
      target = inside ? current.id : "";
      if (motion && !inside) {
        data.center_return_armed = true;
      }
      // The opening stroke arrives at the child's center. Only a subsequent
      // outward-and-back stroke may retract it. Visible child targets still win.
      if (target == current.id) {
        target = data.center_return_armed ? data.open_path[data.open_path.size() - 2] : "";
      }
    }
  }
  if (at_root_cancel(data, x, y)) {
    if (!data.tool_root.empty()) {
      target = data.tool_root;
    }
    else if (data.marking) {
      target = "views";
    }
    else if (data.in_outer_zone()) {
      target = data.open_path[1];
    }
  }
  if (target.empty() && current_owner && current_owner->presentation == "list") {
    const auto origin = stroke_center(data);
    if (retract_marking_list(
            data.menu_layout, data.open_path, x, y, ring_drawn(data) ? nullptr : &origin))
    {
      data.dwell.clear();
      data.return_path.clear();
      data.center_return_armed = false;
      data.pending_leaf.clear();
      return false;
    }
  }
  if (!retract_to_center(data.open_path, target, data.dwell, motion, x, y)) {
    return false;
  }
  data.return_path.clear();
  data.painted_ring.clear();
  data.center_return_armed = false;
  data.hover_id.clear();
  data.hover_depth = -1;
  data.pending_leaf.clear();
  hotbox_layout(data);
  return true;
}

static const MenuNode *active_radial_menu(const HotboxData &data)
{
  const MenuNode *owner = data.open_path.empty() ? nullptr :
                         hotbox_find_node(data.snapshot.menus, data.open_path.back());
  return owner && owner->presentation == "radial" ? owner : nullptr;
}

/* Blind marking must not trigger a list that hasn't appeared yet. A visible
 * list uses real hit rectangles, including disabled rows and the gaps between them. */
static const MenuRect *pointer_menu_hit(const HotboxData &data, const float x, const float y)
{
  if (data.active_mouse && !data.open_path.empty() &&
      personal_marking_branch(data.open_path.back()) &&
      data.painted_ring != data.open_path.back())
  {
    const MenuNode *owner = active_radial_menu(data);
    if (owner && !owner->children.empty() && owner->children.back().direction.empty()) {
      const auto origin = stroke_center(data);
      return hit_personal_direction(data.menu_layout, owner->id, x, y, &origin);
    }
  }
  const MenuRect *hit = hit_menu_rect(data.menu_layout, x, y);
  if (!data.active_mouse || (hit && !hit->direction_label)) {
    return hit; /* Real list rows, Options, Style and their occlusion regions. */
  }
  return radial_hover(data, x, y);
}

static bool zone_command_button(const HotboxData &data, const MenuRect &rect)
{
  if (rect.direction_label) {
    return true;
  }
  return rect.companion && !data.open_path.empty() && rect.owner == data.open_path.back() &&
         data.painted_ring == rect.owner && personal_marking_leaf(rect.id, rect.owner, "");
}

/* A posted zone can be clicked again while Space remains down. Use this press
 * just like a dwell, never a previous stroke's cached center for the same ID.
 * Callers pass a copy of the rectangle because open_menu rebuilds the layout. */
static bool post_radial_child(bContext *C, HotboxData &data, const MenuRect &rect)
{
  const float x = data.pointer_position[0], y = data.pointer_position[1];
  data.radial_centers[rect.id] = {x, y};
  const bool opened = open_menu(C, data, rect);
  if (!opened) {
    data.radial_centers.erase(rect.id);
  }
  data.dwell.park(x, y);
  data.hover_id.clear();
  data.hover_depth = -1;
  data.pending_leaf.clear();
  return opened;
}

static void track_menu_motion(bContext *C, HotboxData &data, const MenuRect &rect, const MenuNode *node)
{
  const bool directory = node && node->enabled && node->kind == MenuKind::Menu;
  if (directory && rect.direction_label && node->presentation == "radial") {
    data.dwell.track(rect.id,
                     rect.depth,
                     data.pointer_position[0],
                     data.pointer_position[1],
                     BLI_time_now_seconds());
    return;
  }
  data.dwell.clear();
  if (directory && !data.cascade_deadline) {
    if (node->presentation == "radial") {
      post_radial_child(C, data, rect);
      return;
    }
    const bool posting_list = rect.direction_label && node->presentation == "list" &&
                              active_radial_menu(data);
    if (open_menu(C, data, rect) && posting_list) {
      /* An outward stroke can open a list under its own tail. Require further
       * motion only when a newly posted row actually covers the pointer. */
      const float x = data.pointer_position[0], y = data.pointer_position[1];
      const MenuRect *row = hit_menu_rect(data.menu_layout, x, y);
      if (row && row->interactive && row->owner == rect.id) {
        data.dwell.park(x, y);
        data.hover_id.clear();
        data.hover_depth = -1;
        data.pending_leaf.clear();
      }
    }
  }
}

static void check_radial_dwell(bContext *C, HotboxData &data)
{
  /* Recheck the last processed motion against the current ring. A timer is not a new
   * stroke: don't arm center return, enter another layer or select a leaf here. */
  const MenuRect *hit = radial_hover(data, data.pointer_position[0], data.pointer_position[1]);
  if (!hit || !hit->interactive) {
    data.dwell.clear();
    return;
  }
  if (data.dwell.consume(hit->id, hit->depth, BLI_time_now_seconds())) {
    const MenuRect rect = *hit;
    post_radial_child(C, data, rect);
    ED_region_tag_redraw(data.region);
  }
}

static bool block_child_hit(HotboxData &data, const wmEvent &event, const float x, const float y)
{
  const bool release = event.type == data.active_mouse && event.val == KM_RELEASE;
  /* Only pointer events may leave the new child's dead zone. Timer coordinates can
   * differ from the last processed motion, in particular with simulated events. */
  const bool blocked = (ISMOUSE_MOTION(event.type) || release) ?
                           data.dwell.blocks_hit(x, y) :
                           data.dwell.blocks_hit(data.pointer_position[0], data.pointer_position[1]);
  if (release) {
    data.dwell.clear();
  }
  return blocked;
}

static wmOperatorStatus tool_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  /* WM_event_timer_remove invalidates queued events when a panel finishes animating.
   * The remaining event is not a new key press that should end a held tool session. */
  if (event->type == EVENT_NONE && event->custom == EVT_DATA_TIMER &&
      event->val == KM_NOTHING && !event->customdata)
  {
    return OPERATOR_RUNNING_MODAL | OPERATOR_PASS_THROUGH;
  }
  auto &data = *static_cast<HotboxData *>(op->customdata);
  const float x = (event->xy[0] - data.region->winrct.xmin) / data.scale;
  const float y = (event->xy[1] - data.region->winrct.ymin) / data.scale;
  const bool direct = data.component_session || data.creation_session || data.modeling_session || data.direct_context_session;
  const int owned = direct ? data.trigger : LEFTMOUSE;
  if (event->modifier != data.required_modifiers ||
      (bezier_tool_root(data.tool_root) && event->keymodifier) ||
      (!ISTIMER(event->type) && !ISMOUSE_MOTION(event->type) && event->type != owned))
  {
    // A modified release still relinquishes its owner; never wait for a second release.
    if (event->type == owned && event->val == KM_RELEASE) {
      data.active_mouse = 0;
    }
    const bool consumed = (personal_marking_root(data.tool_root) || !data.key_origin.empty()) &&
                          data.tool_shown &&
                          event->type == owned && event->val == KM_RELEASE;
    close_guard(C, op, !(event->type == data.trigger && event->val == KM_RELEASE));
    return consumed ? OPERATOR_FINISHED : OPERATOR_FINISHED | OPERATOR_PASS_THROUGH;
  }
  if (!data.tool_shown) {
    if (event->type != LEFTMOUSE || event->val != KM_PRESS) {
      if (data.history_session && event->type == LEFTMOUSE) {
        return OPERATOR_RUNNING_MODAL;
      }
      return OPERATOR_RUNNING_MODAL | OPERATOR_PASS_THROUGH;
    }
    /* Modal dispatch restores the original region even over a different editor or sidebar.
     * Check the visible target only when posting, never while dragging a posted menu. */
    if (!direct &&
        ED_area_find_region_xy_visual(data.area, RGN_TYPE_ANY, event->xy) != data.region)
    {
      return close_guard(C, op, true) | OPERATOR_PASS_THROUGH;
    }
    data.tool_shown = true;
    data.tap_eligible = false;
    if (data.history_session) { data.history.post(history_context(C)); }
    data.active_mouse = LEFTMOUSE;
    data.center[0] = data.origin[0] = data.press_position[0] = x;
    data.center[1] = data.origin[1] = data.press_position[1] = y;
    data.pointer_position[0] = x;
    data.pointer_position[1] = y;
    data.open_path = {data.tool_root};
    data.dwell.park(x, y);
    if (!refresh(C, data, true)) {
      return close_guard(C, op, true);
    }
    data.draw_handle = WM_draw_cb_activate(data.window, hotbox_window_draw, &data);
    ED_region_tag_redraw(data.region);
    return OPERATOR_RUNNING_MODAL;
  }
  if (ISMOUSE_MOTION(event->type) || event->type == owned) {
    data.pointer_position[0] = x;
    data.pointer_position[1] = y;
    const bool blocked = block_child_hit(data, *event, x, y);
    const bool at_origin = at_root_cancel(data, x, y);
    const bool returned = !blocked && retract_menu(data, x, y, ISMOUSE_MOTION(event->type));
    const MenuRect *hover = blocked || at_origin || returned ?
                                nullptr : pointer_menu_hit(data, x, y);
    const MenuRect rect = hover ? *hover : MenuRect{};
    data.hover_id = hover ? rect.id : "";
    data.hover_depth = hover ? rect.depth : -1;
    const MenuNode *node = hotbox_find_node(data.snapshot.menus, data.hover_id);
    if (!blocked && !returned && ISMOUSE_MOTION(event->type)) {
      track_menu_motion(C, data, rect, node);
    }
    if (event->type == owned && event->val == KM_RELEASE) {
      data.active_mouse = 0;
      /* Mask rows act on the original selection, never on a substituted object or data ID. */
      if (mask_tool_root(data.tool_root) &&
          (data.component_view_layer != CTX_data_view_layer(C) ||
           data.mask_source != history_context(C)))
      {
        return close_guard(C, op, true);
      }
      if (data.history_session) {
        if (node && node->enabled && node->kind == MenuKind::Command) {
          data.history.select(node->command, history_context(C));
        }
        if (data.state.trigger_released()) {
          const std::string command = data.history.release_command(history_context(C));
          close_guard(C, op, false);
          if (!command.empty()) {
            const auto result = axismeld_hotbox_dispatch(C, command.c_str());
            return (result & OPERATOR_RUNNING_MODAL) ? OPERATOR_FINISHED : result;
          }
          return OPERATOR_FINISHED;
        }
        rearm_tool(C, data);
        return OPERATOR_RUNNING_MODAL;
      }
      if (node && node->enabled && ELEM(node->kind, MenuKind::Command, MenuKind::Setting)) {
        return submit(C, op, *node, event);
      }
      if (!direct && !data.state.trigger_released()) {
        rearm_tool(C, data);
        return OPERATOR_RUNNING_MODAL;
      }
      return close_guard(C, op, false);
    }
    ED_region_tag_redraw(data.region);
  }
  return OPERATOR_RUNNING_MODAL;
}

/* A direct list click owns both releases. Never enter command dispatch, even if
 * the palette or shelf is no longer available. */
static wmOperatorStatus list_click(bContext *C, wmOperator *op, const wmEvent *event)
{
  auto &data = *static_cast<HotboxData *>(op->customdata);
  if (event->type == data.trigger && event->val == KM_RELEASE) {
    return close_guard(C, op, false);
  }
  const bool release = event->type == LEFTMOUSE && event->val == KM_RELEASE;
  if (release) {
    data.active_mouse = 0;
  }
  if (!release && !ISMOUSE_MOTION(event->type)) {
    if (event->type != data.trigger &&
        (event->val == KM_PRESS ||
         (event->val == KM_RELEASE &&
          ELEM(event->type, EVT_LEFTCTRLKEY, EVT_RIGHTCTRLKEY, EVT_LEFTSHIFTKEY, EVT_RIGHTSHIFTKEY))))
    {
      return close_guard(C, op, true);
    }
    return OPERATOR_RUNNING_MODAL;
  }
  const float x = (event->xy[0] - data.region->winrct.xmin) / data.scale;
  const float y = (event->xy[1] - data.region->winrct.ymin) / data.scale;
  const MenuRect *rect = hit_menu_rect(data.menu_layout, x, y);
  const bool tear = data.list_row.starts_with("@tear:");
  const bool chord = tear ? event->modifier == 0 : event->modifier == (KM_CTRL | KM_SHIFT);
  if (!chord || WM_event_drag_test(event, data.menu_press_xy) ||
      !rect || !rect->interactive || rect->option_box != data.list_option_box ||
      rect->id != data.list_row ||
      rect->owner != data.list_owner || rect->tear_off != tear)
  {
    return close_guard(C, op, true);
  }
  if (!release) {
    return OPERATOR_RUNNING_MODAL;
  }
  if (tear) {
    const MenuNode *owner = hotbox_find_node(data.snapshot.menus, data.list_owner);
    wmOperatorType *ot = WM_operatortype_find("SCREEN_OT_axismeld_tear_hotbox", true);
    if (!owner || !owner->enabled || !owner->tear_off || owner->kind != MenuKind::Menu ||
        !ot || !screen_maya_layout(data.window) ||
        CTX_data_view_layer(C) != data.component_view_layer ||
        std::find(data.open_path.begin(), data.open_path.end(), data.list_owner) ==
            data.open_path.end())
    {
      return close_guard(C, op, true);
    }
    PointerRNA props = WM_operator_properties_create_ptr(ot);
    RNA_string_set(&props, "identifier", data.list_owner.c_str());
    /* Creating or raising a native window may synchronously deactivate this window.
     * Drop the visual and its modal input ownership before the call. */
    const wmOperatorStatus result = close_guard(C, op, true);
    WM_operator_name_call_ptr(C, ot, wm::OpCallContext::ExecDefault, &props, nullptr);
    WM_operator_properties_free(&props);
    return result;
  }
  const MenuNode *node = hotbox_find_node(data.snapshot.menus, data.list_row);
  wmOperatorType *ot = WM_operatortype_find("WM_OT_axismeld_hotbox_shelf", true);
  if (!node || !node->enabled || node->kind != MenuKind::Command ||
      CTX_data_view_layer(C) != data.component_view_layer ||
      std::find(data.open_path.begin(), data.open_path.end(), data.list_owner) ==
          data.open_path.end() ||
      !ot || !ui::axismeld_shelf_visible(data.window))
  {
    BKE_report(CTX_wm_reports(C), RPT_WARNING, "Use a static command with the main shelf visible");
    return close_guard(C, op, true);
  }
  PointerRNA props = WM_operator_properties_create_ptr(ot);
  RNA_boolean_set(&props, "option_box", data.list_option_box);
  RNA_string_set(&props, "row", data.list_row.c_str());
  RNA_string_set(&props, "owner", data.list_owner.c_str());
  RNA_string_set(&props, "command", node->command.c_str());
  const wmOperatorStatus result = close_guard(C, op, true);
  WM_operator_name_call_ptr(C, ot, wm::OpCallContext::ExecDefault, &props, nullptr);
  WM_operator_properties_free(&props);
  return result;
}

static wmOperatorStatus modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  auto &data = *static_cast<HotboxData *>(op->customdata);
  if (event->type == WINDEACTIVATE) {
    // Releases may occur outside this window. Do not create a guard after the focus-loss
    // event it would need in order to clear its own ownership.
#ifdef _WIN32
    // Let the compositor use the last presented frame. No live draw callback,
    // timer, target or release handler survives focus loss. PrintScreen itself
    // is ignored by WM, including when Windows maps it to the snipping tool.
    cleanup(C, op, !data.draw_handle);
#else
    cleanup(C, op);
#endif
    return OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH;
  }
  /* Esc cancels on press. Its release can belong to a previous gesture, even when this
   * session was opened with a different trigger. Keep focus and source checks active. */
  const bool previous_escape = event->type == EVT_ESCKEY && event->val == KM_RELEASE &&
                               data.trigger != EVT_ESCKEY &&
                               event->modifier == data.required_modifiers;
  const auto modifier = ELEM(event->type, EVT_LEFTSHIFTKEY, EVT_RIGHTSHIFTKEY) ? KM_SHIFT :
                        ELEM(event->type, EVT_LEFTCTRLKEY, EVT_RIGHTCTRLKEY) ? KM_CTRL :
                        ELEM(event->type, EVT_LEFTALTKEY, EVT_RIGHTALTKEY) ? KM_ALT :
                                                                         wmEventModifierFlag(0);
  const bool chord_release = event->val == KM_RELEASE && event->type != data.trigger &&
                             (modifier & data.required_modifiers) &&
                             (data.active_mouse || mask_tool_root(data.tool_root) ||
                              !data.key_origin.empty());
  if (data.draw_failed || (event->type == EVT_ESCKEY && !previous_escape) ||
      !source_context(C, data) ||
      ((data.creation_session || data.tool_root == empty_rmb_root) && !empty_object_selection(C))) {
    if (event->type == data.active_mouse && event->val == KM_RELEASE) {
      data.active_mouse = 0;
    }
    const bool trigger_up = event->type == data.trigger && event->val == KM_RELEASE;
    const wmOperatorStatus result = close_guard(C, op, !trigger_up);
    return chord_release ? result | OPERATOR_PASS_THROUGH : result;
  }
#ifdef _WIN32
  if (data.draw_handle) {
    // Windows can reserve S entirely, then synthesize modifier releases before
    // WINDEACTIVATE. Recognize either order of Win and Shift. A prefix must not
    // move the hover, enter another ring on a timer, or replay the held gesture.
    const bool shift = ELEM(event->type, EVT_LEFTSHIFTKEY, EVT_RIGHTSHIFTKEY);
    const bool system = event->type == EVT_OSKEY || (event->modifier & KM_OSKEY);
    if (event->val == KM_PRESS && system &&
        (shift || event->type == EVT_OSKEY || event->type == EVT_SKEY))
    {
      if (!data.system_capture) {
        data.system_capture = true;
        ED_region_tag_redraw(data.region);
      }
      data.tap_eligible = false;
    }
    if (data.system_capture) {
      if (event->val == KM_RELEASE && (event->type == data.trigger || event->type == data.active_mouse)) {
        if (event->type == data.active_mouse) {
          data.active_mouse = 0;
        }
        return close_guard(C, op, event->type != data.trigger);
      }
      if (ISMOUSE_MOTION(event->type) || (event->type == TIMER && event->customdata == data.timer)) {
        return OPERATOR_RUNNING_MODAL;
      }
      return OPERATOR_RUNNING_MODAL | OPERATOR_PASS_THROUGH;
    }
    if (shift && event->val == KM_PRESS && !data.required_modifiers &&
        event->modifier == KM_SHIFT && !data.tool_root.empty())
    {
      return OPERATOR_RUNNING_MODAL | OPERATOR_PASS_THROUGH;
    }
  }
#endif
  if (chord_release) {
    /* The initiating chord selects the root. Only the trigger owns its lifetime.
     * WM already removed the released modifier. Never adopt unrelated changes. */
    if ((event->modifier | modifier) != data.required_modifiers) {
      return close_guard(C, op, true) | OPERATOR_PASS_THROUGH;
    }
    data.required_modifiers = event->modifier;
    return OPERATOR_PASS_THROUGH;
  }
  if (data.history_session) {
    // A deferred choice is tied to the posted objects/data, not whatever happens
    // to be selected when the trigger is released. Never restore selection here.
    data.history.validate_context(history_context(C));
  }
  if (previous_escape) {
    return OPERATOR_RUNNING_MODAL;
  }
  // Once a stroke starts, only the owning mouse release can submit it.
  // A direct menu bound to a key stores that key in active_mouse too. Its release
  // must reach tool_modal. Only wait for an independent mouse stroke.
  if (ISKEYBOARD(data.trigger) && event->type == data.trigger && event->val == KM_RELEASE &&
      data.active_mouse && data.active_mouse != data.trigger && data.list_row.empty() &&
      !data.navigation_consumed)
  {
    data.state.begin_marking();
    data.state.release_trigger(BLI_time_now_seconds());
    data.tap_eligible = false;
    return OPERATOR_RUNNING_MODAL;
  }
  if (!data.repeat_title.id.empty() &&
      (event->modifier || (event->keymodifier && event->keymodifier != data.trigger) ||
       (ISKEYBOARD(event->type) && event->type != data.trigger) ||
       ELEM(event->type, LEFTMOUSE, RIGHTMOUSE, WHEELUPMOUSE, WHEELDOWNMOUSE, WHEELINMOUSE,
            WHEELOUTMOUSE, MOUSEPAN, MOUSEZOOM) ||
       (ISMOUSE_MOTION(event->type) && WM_event_drag_test(event, data.menu_press_xy))))
  {
    data.repeat_title = {};
  }
  if (posted_list_navigation(C, data, event)) {
    return OPERATOR_RUNNING_MODAL;
  }
  if (!data.list_row.empty()) {
    return list_click(C, op, event);
  }
  data.state.advance(BLI_time_now_seconds());
  if (event->type == TIMER && event->customdata == data.timer && data.active_mouse &&
      data.dwell.pending() && (data.tool_root.empty() || event->modifier == data.required_modifiers))
  {
    check_radial_dwell(C, data);
    return OPERATOR_RUNNING_MODAL;
  }
  if (ELEM(event->type, WHEELUPMOUSE, WHEELDOWNMOUSE, WHEELINMOUSE, WHEELOUTMOUSE,
           MOUSEPAN, MOUSEZOOM)) {
    // Fully visible menus have no scrolling. Retain ownership so wheels/trackpads
    // cannot zoom the source view or close a QWER session through another pane.
    data.tap_eligible = false;
    return OPERATOR_RUNNING_MODAL;
  }
  /* A failed press must not navigate or activate the restored layout. Still honor
   * the original trigger release and all of the source/cancellation checks above. */
  if (data.navigation_consumed && event->type != data.trigger) {
    if (event->type == data.active_mouse && event->val == KM_RELEASE) {
      data.active_mouse = 0;
      data.navigation_consumed = false;
      data.dwell.clear();
      ED_region_tag_redraw(data.region);
    }
    return OPERATOR_RUNNING_MODAL;
  }
  if (cascade_navigation(C, data, event)) { return OPERATOR_RUNNING_MODAL; }
  if (event->type == data.trigger && !data.component_session && !data.creation_session &&
      !data.modeling_session && !data.direct_context_session) {
    if (event->val == KM_RELEASE) {
      if (data.history_session) {
        const std::string command = event->modifier == data.required_modifiers ?
                                        data.history.release_command(history_context(C)) : "";
        close_guard(C, op, false);
        if (!command.empty()) {
          const auto result = axismeld_hotbox_dispatch(C, command.c_str());
          return (result & OPERATOR_RUNNING_MODAL) ? OPERATOR_FINISHED : result;
        }
        return OPERATOR_FINISHED;
      }
      if (!data.key_origin.empty()) {
        const bool tap_key = data.tap_eligible && !data.tool_shown &&
                             event->modifier == data.required_modifiers &&
                             ED_area_find_region_xy_visual(data.area, RGN_TYPE_ANY, event->xy) == data.region;
        const std::string origin = data.key_origin;
        close_guard(C, op, false);
        if (tap_key) {
          key_mark_call(C, "TAP", origin);
        }
        return OPERATOR_FINISHED;
      }
      const bool tap = data.tap_eligible && data.state.release_trigger(BLI_time_now_seconds()) ==
                                                HotboxAction::ToggleQuad;
      if (tap) {
        cleanup(C, op);
        axismeld_hotbox_dispatch(C, "view.toggle_quad");
        return OPERATOR_FINISHED;
      }
      return close_guard(C, op, false);
    }
    return OPERATOR_RUNNING_MODAL;
  }
  if (!data.tool_root.empty()) {
    return tool_modal(C, op, event);
  }
  const float x = (event->xy[0] - data.region->winrct.xmin) / data.scale;
  const float y = (event->xy[1] - data.region->winrct.ymin) / data.scale;
  const bool blocked = data.active_mouse && block_child_hit(data, *event, x, y);
  const bool returned = data.active_mouse && !blocked &&
                        (ISMOUSE_MOTION(event->type) ||
                         (event->type == data.active_mouse && event->val == KM_RELEASE)) &&
                        retract_menu(data, x, y, ISMOUSE_MOTION(event->type));
  const bool radial_origin = data.active_mouse && active_radial_menu(data) &&
                             at_root_cancel(data, x, y);
  const MenuRect *hover = blocked || returned || radial_origin ?
                              nullptr : pointer_menu_hit(data, x, y);
  /* Releasing on a directory can leave the zone posted. A subsequent click starts
   * on the button, so its own press dead zone would otherwise swallow the release.
   * Never infer such a click from a direction extension or a newly opened ring. */
  if (data.active_mouse && !data.zone_click_id.empty() &&
      (ISMOUSE_MOTION(event->type) ||
       (event->type == data.active_mouse && event->val == KM_RELEASE)))
  {
    const MenuRect *button = !blocked && !returned && radial_origin && data.in_outer_zone() ?
                                 hit_menu_rect(data.menu_layout, x, y) :
                                 nullptr;
    if (button && button->interactive && zone_command_button(data, *button) &&
        button->id == data.zone_click_id)
    {
      hover = button;
    }
    else {
      data.zone_click_id.clear();
    }
  }
  // Materialize the title before taking any pointers into its snapshot.
  if (data.projected_space && hover && hover->depth == 0 && hover->interactive &&
      hover->id != "views" && event->val == KM_PRESS &&
      ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE, RIGHTMOUSE) && !data.active_mouse)
  {
    const std::string title = hover->id;
    const bool full = title == "center.controls";
    if (!refresh(C, data, false, full ? nullptr : title.c_str()) || !source_context(C, data)) {
      return close_guard(C, op, true);
    }
    data.projected_space = !full;
    hover = pointer_menu_hit(data, x, y);
    if (!hover || hover->id != title) {
      return close_guard(C, op, true);
    }
  }
  // Copy before open_menu/scroll can rebuild the owning rect vector.
  const MenuRect rect = hover ? *hover : MenuRect{};
  data.hover_id = hover ? rect.id : "";
  data.hover_depth = hover ? rect.depth : -1;
  const std::string item = hover && hover->interactive ? hover->id : "";
  const MenuNode *node = hotbox_find_node(data.snapshot.menus, item);
  const bool mouse = ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE, RIGHTMOUSE);
  if (ISMOUSE_MOTION(event->type) || mouse) {
    data.pointer_position[0] = x;
    data.pointer_position[1] = y;
  }
  if (mouse && event->val == KM_PRESS && !data.active_mouse) {
    data.tap_eligible = false;
    data.active_mouse = event->type;
    data.navigation_consumed = false;
    data.menu_entered_on_press = false;
    data.mouse_moved_since_press = false;
    data.menu_press_xy[0] = event->xy[0];
    data.menu_press_xy[1] = event->xy[1];
    data.pressed_directory = rect.native_menu && !rect.companion && !rect.direction_label &&
                                     !rect.owner.empty() && node && node->kind == MenuKind::Menu ?
                                 rect :
                                 MenuRect{};
    data.press_position[0] = x;
    data.press_position[1] = y;
    data.pending_leaf.clear();
    data.zone_click_id.clear();
    data.repeat_title = {};
    if (event->type == MIDDLEMOUSE && !event->modifier &&
        (!event->keymodifier || event->keymodifier == data.trigger) && data.open_path.empty() &&
        rect.depth == 0 && rect.interactive && !rect.direction_label && node &&
        history_title(C, data, item) == node)
    {
      data.repeat_title = rect;
    }
    if (rect.tear_off) {
      data.dwell.clear();
      if (event->type == LEFTMOUSE && !event->modifier && ISKEYBOARD(data.trigger) &&
          data.tool_root.empty() && !data.open_path.empty() && screen_maya_layout(data.window) &&
          rect.native_menu && rect.interactive && !rect.companion && !rect.owner.empty())
      {
        data.list_row = rect.id;
        data.list_owner = rect.owner;
      }
      else {
        data.navigation_consumed = true;
      }
      return OPERATOR_RUNNING_MODAL;
    }
    if (event->type == LEFTMOUSE && event->modifier == (KM_CTRL | KM_SHIFT) &&
        ISKEYBOARD(data.trigger) && screen_maya_layout(data.window) && !data.open_path.empty() &&
        (data.open_path.front().starts_with("common.") ||
         data.open_path.front().starts_with("modeling.") ||
         data.open_path.front().starts_with("pane.") ||
         data.open_path.front().starts_with("flow.")) &&
        rect.native_menu && !rect.native_menu_standalone && !rect.direction_label &&
        !rect.companion && !rect.owner.empty() && node && node->enabled &&
        node->kind == MenuKind::Command)
    {
      /* A gear has its own row ID. Consume the chord even if the shelf rejects
       * the option, so adding an unsupported cell cannot invoke its dialog. */
      data.list_row = item;
      data.list_owner = rect.owner;
      data.list_option_box = rect.option_box;
      data.dwell.clear();
      return OPERATOR_RUNNING_MODAL;
    }
    if (data.in_outer_zone() && active_radial_menu(data) && zone_command_button(data, rect) && node &&
        node->enabled && node->kind == MenuKind::Command)
    {
      data.zone_click_id = item;
    }
    // Real menu rectangles (including disabled/separators) occlude the center-only fallback.
    const bool blank_center = data.menu_layout.supported && data.open_path.empty() &&
                              data.snapshot.style == "center" && !hover &&
                              x >= data.safe_bounds.xmin && x < data.safe_bounds.xmax &&
                              y >= data.safe_bounds.ymin && y < data.safe_bounds.ymax;
    const char *zone = !hover && !blocked && !returned ? outer_zone_at(data, x, y) : nullptr;
    if (zone || (item == "views" && rect.depth == 0) || blank_center) {
      const int button = event->type == LEFTMOUSE ? 0 : event->type == MIDDLEMOUSE ? 1 : 2;
      std::string mapping;
      if (zone) {
        const auto it = data.snapshot.zone_buttons.find(zone);
        mapping = it != data.snapshot.zone_buttons.end() ? it->second[button] : zone;
      }
      else {
        mapping = button == 2 && !data.center_popup.empty() ? data.center_popup :
                                                               data.snapshot.center_buttons[button];
      }
      if (!mapping.empty()) {
        const bool views = mapping == "views";
        const bool radial = views || radial_root(data.snapshot, mapping);
        if (radial && !views && !hotbox_zone_root(mapping)) {
          data.radial_centers[mapping] = {x, y};
        }
        if (radial) {
          /* A radial stroke always starts at the real press. Only Views has camera shortcuts. */
          data.origin[0] = x;
          data.origin[1] = y;
        }
        if (try_menu_path(C, data, {"center", mapping}, data.companion_path, views)) {
          data.menu_entered_on_press = !radial;
          if (radial) {
            data.dwell.park(x, y);
          }
        }
        else {
          data.navigation_consumed = true;
        }
      }
      else {
        data.open_path.clear();
        hotbox_layout(data);
      }
    }
    else if (node && node->kind == MenuKind::Menu) {
      data.menu_entered_on_press = node->presentation == "radial" ?
                                       post_radial_child(C, data, rect) :
                                       open_menu(C, data, rect);
      data.navigation_consumed = !data.menu_entered_on_press;
    }
  }
  if (data.active_mouse && data.menu_entered_on_press && !data.mouse_moved_since_press &&
      (x != data.press_position[0] || y != data.press_position[1]))
  {
    /* Opening a list makes its title draw-only. Keep a slightly unsteady click
     * on that same title latched, but never mask a real row, even one pixel away. */
    const bool title = data.open_path.size() == 1 && data.menu_layout.return_regions.empty();
    const bool release = event->type == data.active_mouse && event->val == KM_RELEASE;
    /* A quick drag can end on a child without an intervening motion event. Never
     * infer that drag from a newly placed row covering the original directory. */
    const MenuRect &pressed = data.pressed_directory;
    const bool child_drag = release && !title && !pressed.id.empty() && !blocked && !returned &&
                            rect.native_menu && !rect.companion && rect.owner == pressed.id &&
                            node && node->enabled &&
                            ELEM(node->kind, MenuKind::Command, MenuKind::Setting) &&
                            (x < pressed.x || x >= pressed.x + pressed.width || y < pressed.y ||
                             y >= pressed.y + pressed.height) &&
                            WM_event_drag_test(event, data.menu_press_xy);
    if (ISMOUSE_MOTION(event->type) || (title && release) || child_drag)
    {
      const auto &rects = data.menu_layout.rects;
      const bool click = title && !hover && !WM_event_drag_test(event, data.menu_press_xy) &&
                         std::any_of(rects.begin(), rects.end(), [&](const MenuRect &r) {
                           return r.depth == 0 && r.id == data.open_path.front() && x >= r.x &&
                                  x < r.x + r.width && y >= r.y && y < r.y + r.height;
                         });
      /* Small jitter inside a newly posted child's guard is still a click. */
      const bool parked = blocked && ((data.in_outer_zone() && active_radial_menu(data)) ||
                                      !data.pressed_directory.id.empty());
      data.mouse_moved_since_press = !click && !parked;
    }
  }
  if (event->type == data.active_mouse && event->val == KM_RELEASE && data.menu_entered_on_press &&
      !data.mouse_moved_since_press)
  {
    // A click enters its directory. Inward layout may put another target under this same
    // coordinate, but only a subsequent press or actual held motion can select that target.
    data.active_mouse = 0;
    data.menu_entered_on_press = false;
    data.pending_leaf.clear();
    const MenuRect pressed = data.repeat_title;
    data.repeat_title = {};
    if (event->type == MIDDLEMOUSE && !pressed.id.empty() && !data.navigation_consumed &&
        data.open_path.size() == 1 && data.open_path.front() == pressed.id &&
        x >= pressed.x && x < pressed.x + pressed.width && y >= pressed.y &&
        y < pressed.y + pressed.height && !WM_event_drag_test(event, data.menu_press_xy))
    {
      const MenuNode *root = history_title(C, data, pressed.id);
      std::string row, command;
      if (root && axismeld_hotbox_history(C, pressed.id.c_str(), false, row, command)) {
        const MenuNode *action = history_child(*root, row);
        if (action && action->kind == MenuKind::Command && !row.ends_with(".options") &&
            !command.empty() && command == action->command)
        {
          data.open_path.clear();
          hotbox_layout(data);
          return submit(C, op, *action, event, pressed.id);
        }
      }
    }
    if (data.state.trigger_released()) {
      return close_guard(C, op, false);
    }
    ED_region_tag_redraw(data.region);
    return OPERATOR_RUNNING_MODAL;
  }
  // The rest of an unsuccessful press is consumed before navigation on subsequent events.
  if (data.navigation_consumed) {
    ED_region_tag_redraw(data.region);
    return OPERATOR_RUNNING_MODAL;
  }
  if (!blocked && !returned && ISMOUSE_MOTION(event->type) && data.active_mouse &&
      !data.open_path.empty())
  {
    track_menu_motion(C, data, rect, node);
  }
  if (data.active_mouse && (ISMOUSE_MOTION(event->type) ||
                            (event->type == data.active_mouse && event->val == KM_RELEASE)))
  {
    if (data.marking) {
      // The current layer has already resolved button priority and cancellation.
      data.pending_leaf = node && (rect.direction_label || node->kind == MenuKind::Setting) ?
                              item : "";
    }
    else {
      data.pending_leaf = node && ELEM(node->kind, MenuKind::Command, MenuKind::Setting) ? item :
                                                                                           "";
    }
    if (event->type == data.active_mouse && event->val == KM_RELEASE) {
      data.active_mouse = 0;
      data.repeat_title = {};
      const std::string title = data.open_path.empty() ? std::string{} : data.open_path.front();
      if (data.marking || ((!node || node->kind != MenuKind::Menu) && !rect.tear_off &&
                           !item.starts_with("@scroll:") && !item.starts_with("@back:")))
      {
        data.open_path.clear();
      }
      data.marking = false;
      hotbox_layout(data);
      const MenuNode *leaf = hotbox_find_node(data.snapshot.menus, data.pending_leaf);
      data.pending_leaf.clear();
      if (leaf && leaf->enabled && ELEM(leaf->kind, MenuKind::Command, MenuKind::Setting)) {
        if (submit(C, op, *leaf, event, title) == OPERATOR_FINISHED) {
          return OPERATOR_FINISHED;
        }
      }
      if (data.state.trigger_released()) {
        return close_guard(C, op, false);
      }
    }
  }
  ED_region_tag_redraw(data.region);
  return OPERATOR_RUNNING_MODAL;
}
}  // namespace

namespace axismeld {

struct CompletionRing {
  HotboxData visual{};
  PivotMenu *pivot = nullptr;
  int press[2];
  bool moved = false;
};

CompletionRing *completion_begin(bContext *C, const wmEvent *event, PivotMenu *pivot)
{
  ARegion *region = CTX_wm_region(C);
  ScrArea *area = CTX_wm_area(C);
  if (!region || !area || event->type != RIGHTMOUSE || event->val != KM_PRESS ||
      event->modifier || (!pivot && event->keymodifier) || (event->flag & WM_EVENT_IS_REPEAT) ||
      !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || !screen_maya_layout(CTX_wm_window(C)) ||
      BKE_area_find_region_xy(area, RGN_TYPE_ANY, event->xy) != region ||
      (!pivot &&
       (!WM_modal_tool_command_matches(C, event, "WM_OT_axismeld_command", "context.component_hotbox") ||
        !empty_object_selection(C))))
  {
    return nullptr;
  }
  const int mval[2] = {event->xy[0] - region->winrct.xmin, event->xy[1] - region->winrct.ymin};
  if (!pivot && ED_view3d_give_nearest_selectable_base_under_cursor(C, mval)) {
    return nullptr;
  }

  auto *ring = MEM_new<CompletionRing>(__func__);
  copy_v2_v2_int(ring->press, event->xy);
  HotboxData &data = ring->visual;
  hotbox_bind_source(C, data);
  data.scene_uid = CTX_data_scene(C)->id.session_uid;
  ring->pivot = pivot;
  data.tool_root = pivot ? "context.pivot" : empty_rmb_root;
  data.open_path = {data.tool_root};
  data.active_mouse = RIGHTMOUSE;
  data.scale = UI_SCALE_FAC;
  data.safe_bounds = hotbox_window_bounds(*data.window, *region, data.scale);
  for (int i = 0; i < 2; i++) {
    data.origin[i] = data.press_position[i] = data.pointer_position[i] = data.center[i] =
        mval[i] / data.scale;
  }
  MenuNode root{};
  root.id = data.tool_root;
  root.kind = MenuKind::Menu;
  root.enabled = true;
  root.presentation = "radial";
  const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
  if (pivot) {
    MenuNode list{};
    list.id = "context.pivot_menu";
    list.presentation = "list";
    list.kind = MenuKind::Menu;
    list.enabled = true;
    data.companion_path = {list.id};
    auto add = [&](const char *direction, const char *id, const char *label, int check = -1) {
      MenuNode item{};
      item.direction = direction;
      item.kind = MenuKind::Command;
      item.enabled = true;
      item.id = item.command = id;
      item.label = label;
      if (check >= 0) {
        item.indicator = "checkbox";
        item.checked = check != 0;
      }
      (*direction ? root : list).children.push_back(std::move(item));
    };
    add("N", "pivot.pin", zh ? "固定组件轴心" : "Pin Component Pivot",
        ED_view3d_axismeld_component_pivot_pinned(C));
    add("NW", "pivot.orient", zh ? "吸附轴心方向" : "Snap Pivot Orientation",
        pivot->snap_orientation);
    add("NE", "pivot.position", zh ? "吸附轴心位置" : "Snap Pivot Position",
        pivot->snap_position);
    add("W", "pivot.handle", zh ? "显示旋转手柄" : "Show Orientation Handle",
        pivot->rotate_handle);
    add("E", "pivot.exit", zh ? "退出轴心编辑" : "Exit Pivot Mode");
    add("SW", "pivot.reset_axes", zh ? "重置轴心方向" : "Reset Pivot Orientation");
    add("SE", "pivot.reset_position", zh ? "重置轴心位置" : "Reset Pivot Position");
    add("S", "pivot.reset", zh ? "重置轴心" : "Reset Pivot");
    add("", "context.pivot_menu.to_cursor", zh ? "3D 游标对齐当前轴心" : "3D Cursor to Pivot");
    add("", "context.pivot_menu.from_cursor", zh ? "当前轴心对齐 3D 游标" : "Pivot to 3D Cursor");
    data.snapshot.menus.push_back(std::move(list));
  }
  else {
    MenuNode south{};
    south.id = "context.empty.select_all";
    south.kind = MenuKind::Disabled;
    south.label = zh ? "全选" : "Select All";
    south.direction = "S";
    MenuNode north{};
    north.id = "context.empty.complete_tool";
    north.kind = MenuKind::Command;
    north.label = zh ? "完成工具" : "Complete Tool";
    north.direction = "N";
    north.enabled = true;
    /* This tag is used only for the renderer. No generic dispatcher accepts it. */
    north.command = "placement.complete";
    root.children = {std::move(south), std::move(north)};
  }
  data.snapshot.menus.push_back(std::move(root));
  hotbox_measure(data);
  hotbox_layout(data);
  if (!data.menu_layout.supported) {
    CTX_free(data.draw_context);
    MEM_delete(ring);
    return nullptr;
  }
  data.draw_handle = WM_draw_cb_activate(data.window, hotbox_window_draw, &data);
  ED_region_tag_redraw(region);
  return ring;
}

CompletionPick completion_event(bContext *C, CompletionRing &ring, const wmEvent *event)
{
  HotboxData &data = ring.visual;
  if (event->type == WINDEACTIVATE || (event->type == EVT_ESCKEY && event->val == KM_PRESS)) {
    return CompletionPick::Cancel;
  }
  if (data.region != CTX_wm_region(C) || data.draw_failed || !source_live(C, data) ||
      data.scene_uid != CTX_data_scene(C)->id.session_uid)
  {
    return CompletionPick::Resume;
  }
  const bool release = event->type == RIGHTMOUSE && event->val == KM_RELEASE;
  if (!release && !ISMOUSE_MOTION(event->type)) {
    return CompletionPick::Stay;
  }
  ring.moved |= WM_event_drag_test(event, ring.press);
  const float x = (event->xy[0] - data.region->winrct.xmin) / data.scale;
  const float y = (event->xy[1] - data.region->winrct.ymin) / data.scale;
  data.pointer_position[0] = x;
  data.pointer_position[1] = y;
  const float dx = x - data.origin[0], dy = y - data.origin[1];
  data.marking = ring.moved && (ring_drawn(data) || dx * dx + dy * dy > 144.0f);
  const std::array<float, 2> origin{data.origin[0], data.origin[1]};
  const MenuRect *hit = data.marking ?
                            hit_marking_menu_rect(data.menu_layout, data.tool_root, x, y,
                                                  ring_drawn(data) ? nullptr : &origin) :
                            nullptr;
  if (ring.pivot) {
    if (const MenuRect *row = hit_menu_rect(data.menu_layout, x, y); row && row->companion) {
      hit = row;
    }
    data.pending_leaf = hit && hit->interactive && ring.moved ? hit->id : "";
    ED_region_tag_redraw(data.region);
    if (!release) {
      return CompletionPick::Stay;
    }
    if (event->modifier || data.pending_leaf.empty() || x < data.safe_bounds.xmin ||
        y < data.safe_bounds.ymin || x >= data.safe_bounds.xmax || y >= data.safe_bounds.ymax)
    {
      return CompletionPick::Resume;
    }
    ring.pivot->action = data.pending_leaf;
    return CompletionPick::Confirm;
  }
  const bool complete = hit && hit->interactive && hit->id == "context.empty.complete_tool";
  data.pending_leaf = complete ? hit->id : "";
  ED_region_tag_redraw(data.region);
  if (!release) {
    return CompletionPick::Stay;
  }
  if (!ring.moved) {
    return CompletionPick::Cancel; /* Keep the original plain RMB cancel. */
  }
  return complete && !event->modifier && !event->keymodifier && empty_object_selection(C) ?
             CompletionPick::Confirm : CompletionPick::Resume;
}

void completion_end(CompletionRing *&ring)
{
  if (ring) {
    HotboxData &data = ring->visual;
    // Owned by the pivot/placement modal and closed before its window is freed.
    WM_draw_cb_exit(data.window, data.draw_handle);
    free_draw_surface(data);
    CTX_free(data.draw_context);
    MEM_delete(ring);
    ring = nullptr;
  }
}

}  // namespace axismeld

static bool camera_attributes_poll(bContext *C)
{
  return modeling_menu_poll(C) && CTX_data_mode_enum(C) == CTX_MODE_OBJECT && panel_camera(C);
}

static wmOperatorStatus camera_attributes_exec(bContext *C, wmOperator *op)
{
  Object *camera = panel_camera(C);
  if (!camera || !camera->id.session_uid || !camera->data->session_uid) {
    return OPERATOR_CANCELLED;
  }
  const std::string token = std::to_string(camera->id.session_uid) + "/" +
                            std::to_string(camera->data->session_uid);
  if (RNA_string_get(op->ptr, "camera_token") != token) {
    return OPERATOR_CANCELLED;
  }
  return show_camera_data(C, camera->data) ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
}

void VIEW3D_OT_axismeld_camera_angle(wmOperatorType *ot)
{
  ot->name = "Camera Angle Drag";
  ot->idname = "VIEW3D_OT_axismeld_camera_angle";
  ot->poll = camera_drag_allowed;
  ot->invoke = camera_angle_invoke;
  ot->modal = camera_angle_modal;
  ot->cancel = camera_angle_cancel;
  ot->flag = OPTYPE_INTERNAL;
  define_angle_scale(ot);
  PropertyRNA *prop = RNA_def_boolean(ot->srna, "at_eye", false, "Rotate at Eye", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}

void VIEW3D_OT_axismeld_camera_tool(wmOperatorType *ot)
{
  ot->name = "Camera Tools";
  ot->idname = "VIEW3D_OT_axismeld_camera_tool";
  ot->description = "Drag with the left mouse button. Q switches to selection. Esc exits";
  ot->poll = camera_drag_allowed;
  ot->exec = camera_drag_exec;
  define_angle_scale(ot);
  ot->flag = OPTYPE_INTERNAL;
  PropertyRNA *prop = RNA_def_string(ot->srna, "action", nullptr, 32, "Camera Tool", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}

void VIEW3D_OT_axismeld_camera_attributes(wmOperatorType *ot)
{
  ot->name = "Camera Attribute Editor...";
  ot->idname = "VIEW3D_OT_axismeld_camera_attributes";
  ot->description = "Show the data of this viewport camera without changing selection.";
  ot->poll = camera_attributes_poll;
  ot->exec = camera_attributes_exec;
  ot->flag = OPTYPE_INTERNAL;
  PropertyRNA *prop = RNA_def_string(ot->srna, "camera_token", nullptr, 32, "Camera", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}

void ANIM_OT_axismeld_key_mark(wmOperatorType *ot)
{
  ot->name = "Keyframe and Tangent Marking Menu";
  ot->idname = "ANIM_OT_axismeld_key_mark";
  ot->description = "Show keys or tangent controls on left mouse press";
  ot->poll = key_mark_poll;
  ot->invoke = invoke_key_mark;
  ot->modal = modal;
  ot->cancel = cleanup;
  ot->flag = OPTYPE_INTERNAL;
  PropertyRNA *prop = RNA_def_string(ot->srna, "origin", nullptr, 48, "Source", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna, "tap", false, "Retain Insert Keyframe", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}

void VIEW3D_OT_axismeld_hotbox(wmOperatorType *ot)
{
  ot->name = "AxisMeld Hotbox";
  ot->idname = "VIEW3D_OT_axismeld_hotbox";
  ot->description = "Hold for Maya-style menus. Tap to switch views in modeling modes";
  ot->poll = modeling_menu_poll;
  ot->invoke = invoke;
  ot->modal = modal;
  ot->cancel = cleanup;
  RNA_def_float(ot->srna,
                "tap_seconds",
                .4f,
                .1f,
                1,
                "Tap Threshold",
                "Maximum tap duration for switching views",
                .1f,
                1);
  PropertyRNA *prop = RNA_def_boolean(ot->srna,
                                      "tap_quad",
                                      true,
                                      "Toggle Single / Quad View on Tap",
                                      "Use a short hotbox tap to switch views");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_string(
      ot->srna, "menu_json", nullptr, 0, "Menu Snapshot", "Validated declarative menu snapshot");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_string(ot->srna,
                        "tool_menu",
                        nullptr,
                        0,
                        "Tool Menu",
                        "Registered tool root, armed until left mouse press");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna,
                         "use_trigger_event",
                         false,
                         "Use Trigger Event",
                         "Use the key press currently being handled for keyboard menus");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna,
                         "pose_playback",
                         false,
                         "Extended Mode Hotbox",
                         "Hold for menus in Pose, Sculpt or Grease Pencil modes");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna, "direct_context", false, "Direct Context",
                        "Open the current tool or conversion menu on its initiating mouse press");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}
}  // namespace blender
