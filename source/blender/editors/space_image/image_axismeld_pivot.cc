/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <cmath>
#include <memory>
#include <string>
#include <vector>

#include "BLI_math_vector_c.hh"

#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_space_types.h"
#include "DNA_view3d_types.h"

#include "BKE_context.hh"
#include "BKE_customdata.hh"
#include "BKE_editmesh.hh"
#include "BKE_global.hh"
#include "BKE_layer.hh"
#include "BKE_screen.hh"

#include "ED_axismeld_uv_pivot.hh"
#include "ED_screen.hh"
#include "ED_uvedit.hh"

#include "WM_api.hh"

#include "bmesh.hh"

namespace blender::ui {

struct UVSelectionPivot {
  /* In BMesh iteration order, including hidden corners as unset bits. Deliberately omit
   * coordinates: moving UVs must not invalidate the pivot used to transform them. */
  struct MeshSelection {
    unsigned int object, mesh;
    std::string layer;
    int vertices, edges, faces, corners;
    std::vector<bool> selected;

    bool operator==(const MeshSelection &) const = default;
  };
  struct Selection {
    unsigned int scene;
    int mode;
    bool synced, island;
    std::vector<MeshSelection> meshes;

    bool operator==(const Selection &) const = default;
  };

  Selection selection;
  float cursor[2];
  int slot;
  bool dirty = false;
};

}  // namespace blender::ui

namespace blender::ed::image::uv_pivot {

using ui::UVSelectionPivot;

static bool capture(const bContext *C, UVSelectionPivot::Selection &result)
{
  const Main *bmain = CTX_data_main(C);
  const Scene *scene = CTX_data_scene(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  if (!bmain || !scene || !layer || !scene->toolsettings) {
    return false;
  }
  const ToolSettings &ts = *scene->toolsettings;
  result.scene = scene->id.session_uid;
  result.synced = (ts.uv_flag & UV_FLAG_SELECT_SYNC) != 0;
  result.island = (ts.uv_flag & UV_FLAG_SELECT_ISLAND) != 0;
  result.mode = result.synced ? int(ts.selectmode) : int(ts.uv_selectmode);
  const Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode_unique_data_with_uvs(
      *bmain, scene, layer, nullptr);
  for (const Object *ob : objects) {
    const BMesh *bm = BKE_editmesh_bmesh_get(ob);
    if (!bm) {
      return false;
    }
    const BMUVOffsets offsets = BM_uv_map_offsets_get(bm);
    const char *name = CustomData_get_active_layer_name(&bm->ldata, CD_PROP_FLOAT2);
    if (!name || offsets.uv < 0) {
      return false;
    }
    result.meshes.push_back({ob->id.session_uid,
                             ob->data->session_uid,
                             name,
                             bm->totvert,
                             bm->totedge,
                             bm->totface,
                             bm->totloop,
                             {}});
    std::vector<bool> &bits = result.meshes.back().selected;
    bits.reserve(size_t(bm->totloop) * 2 + bm->totface);
    BMIter iter;
    BMFace *face;
    /* The legacy iterator lacks a const overload. Keep the read-only BMesh accessor so a
     * notification cannot detach an active UV transform's cancellation buffer. */
    BM_ITER_MESH (face, &iter, const_cast<BMesh *>(bm), BM_FACES_OF_MESH) {
      const bool visible = uvedit_face_visible_test(scene, face);
      bits.push_back(visible && uvedit_face_select_test(scene, bm, face));
      BMIter liter;
      BMLoop *loop;
      BM_ITER_ELEM (loop, &liter, face, BM_LOOPS_OF_FACE) {
        bits.push_back(visible && uvedit_uv_select_test(scene, bm, loop, offsets));
        bits.push_back(visible && uvedit_edge_select_test(scene, bm, loop, offsets));
      }
    }
  }
  return !objects.is_empty();
}

static bool owns_cursor(const SpaceImage &sima, const UVSelectionPivot &pivot)
{
  return sima.around == V3D_AROUND_CURSOR && equals_v2v2(sima.cursor, pivot.cursor);
}

static ARegion *window_region(const bContext *C, const SpaceImage &sima)
{
  if (!C || CTX_wm_space_image(C) != &sima || sima.mode != SI_MODE_UV) {
    return nullptr;
  }
  return BKE_area_find_region_type(CTX_wm_area(C), RGN_TYPE_WINDOW);
}

int source(const bContext *C, const SpaceImage &sima)
{
  const ARegion *region = window_region(C, sima);
  const UVSelectionPivot *pivot = region ? region->runtime->axismeld_uv_pivot.get() : nullptr;
  return pivot && owns_cursor(sima, *pivot) ? pivot->slot : inactive;
}

static void redraw(ScrArea *area, ARegion *region)
{
  if (region->runtime->gizmo_map) {
    WM_gizmomap_tag_refresh(region->runtime->gizmo_map);
  }
  ED_area_tag_redraw(area);
}

bool set(const bContext *C, SpaceImage &sima, const int slot, const float position[2])
{
  ARegion *region = window_region(C, sima);
  if (!region || slot < inactive || slot > last_anchor || !std::isfinite(position[0]) ||
      !std::isfinite(position[1]))
  {
    return false;
  }
  auto &state = region->runtime->axismeld_uv_pivot;
  if (slot == inactive) {
    state.reset();
    sima.around = V3D_AROUND_CENTER_BOUNDS;
  }
  else {
    auto pivot = std::make_shared<UVSelectionPivot>();
    if (!capture(C, pivot->selection)) {
      return false;
    }
    pivot->slot = slot;
    copy_v2_v2(pivot->cursor, position);
    state = std::move(pivot);
    copy_v2_v2(sima.cursor, position);
    sima.around = V3D_AROUND_CURSOR;
  }
  redraw(CTX_wm_area(C), region);
  return true;
}

void tag_selection(ScrArea *area)
{
  const ARegion *region = BKE_area_find_region_type(area, RGN_TYPE_WINDOW);
  if (region && region->runtime->axismeld_uv_pivot) {
    region->runtime->axismeld_uv_pivot->dirty = true;
    ED_area_tag_refresh(area);
  }
}

void refresh(const bContext *C, ScrArea *area)
{
  ARegion *region = BKE_area_find_region_type(area, RGN_TYPE_WINDOW);
  if (!region || !region->runtime->axismeld_uv_pivot) {
    return;
  }
  auto &state = region->runtime->axismeld_uv_pivot;
  SpaceImage &sima = *area->spacedata.first_as<SpaceImage>();
  /* A native cursor edit or a new native pivot choice takes precedence. */
  if (!owns_cursor(sima, *state)) {
    state.reset();
    return;
  }
  if (!state->dirty || (G.moving & G_TRANSFORM_EDIT)) {
    return;
  }

  state->dirty = false;
  UVSelectionPivot::Selection current;
  if (sima.mode != SI_MODE_UV || !capture(C, current) || current != state->selection) {
    state.reset();
    sima.around = V3D_AROUND_CENTER_BOUNDS;
    redraw(area, region);
  }
}

}  // namespace blender::ed::image::uv_pivot
