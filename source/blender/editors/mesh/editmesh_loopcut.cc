/* SPDX-FileCopyrightText: 2007 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <algorithm>
#include <charconv>
#include <cmath>
#include <optional>
#include <string>

#include "DNA_mesh_types.h"
#include "DNA_modifier_types.h"
#include "DNA_object_types.h"
#include "DNA_screen_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"
#include "DNA_workspace_types.h"

#include "MEM_guardedalloc.h"

#include "BLI_listbase_iterator.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_string.hh"
#include "BLI_string_utf8.hh"

#include "BLT_translation.hh"

#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_layer.hh"
#include "BKE_modifier.hh"
#include "BKE_report.hh"
#include "BKE_screen.hh"
#include "BKE_unit.hh"
#include "BKE_wm_runtime.hh"

#include "UI_interface.hh"

#include "ED_axismeld_isolate.hh"
#include "ED_mesh.hh"
#include "ED_mesh_loopcut_isolate.hh"
#include "ED_numinput.hh"
#include "ED_screen.hh"
#include "ED_space_api.hh"
#include "ED_view3d.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"
#include "RNA_enum_types.hh"

#include "WM_api.hh"
#include "WM_tool_handoff.hh"
#include "WM_toolsystem.hh"
#include "WM_types.hh"

#include "DEG_depsgraph.hh"
#include "DEG_depsgraph_query.hh"

#include "editmesh_axismeld_complete.hh"
#include "editmesh_axismeld_loop_distance.hh"
#include "editmesh_axismeld_loop_offset.hh"
#include "editmesh_axismeld_loop_path.hh"
#include "mesh_intern.hh" /* own include */

namespace blender {

namespace scoped_ring = ed::mesh::isolate::loopcut;

#define SUBD_SMOOTH_MAX 4.0f
#define SUBD_CUTS_MAX 500

namespace ed::mesh::isolate::loopcut {

Placement placement_settings(const bContext *C, const wmEvent *event)
{
  if (!ED_view3d_axismeld_maya_panel(C) || !CTX_wm_region_view3d(C) ||
      CTX_data_mode_enum(C) != CTX_MODE_EDIT_MESH)
  {
    return {};
  }
  bToolRef *ref = WM_toolsystem_ref_from_context(C);
  const bool offset = ref && STREQ(ref->idname, "builtin.offset_edge_loop_cut");
  if (!ref || (!offset && !STREQ(ref->idname, "builtin.loop_cut")) || (offset && !event)) {
    return {};
  }
  wmOperatorType *macro = WM_operatortype_find(
      offset ? "MESH_OT_offset_edge_loops_slide" : "MESH_OT_loopcut_slide", true);
  if (!macro) {
    return {};
  }
  /* A keymap override must affect hover as well as the actual mouse press. */
  const wmKeyMap *map = WM_keymap_find_all(
      CTX_wm_manager(C),
      offset ? "3D View Tool: Edit Mesh, Offset Edge Loop Cut" : "3D View Tool: Edit Mesh, Loop Cut",
      SPACE_VIEW3D,
      RGN_TYPE_WINDOW);
  const wmEvent *state = event ? event : CTX_wm_window(C)->runtime->eventstate;
  if (!map || !state) {
    return {};
  }
  wmEvent press = *state;
  press.type = LEFTMOUSE;
  press.val = KM_PRESS;
  bool bound = false;
  for (const wmKeyMapItem &item : map->items) {
    if (!(item.flag & KMI_INACTIVE) && WM_event_match(&press, &item)) {
      bound = item.ptr && STREQ(item.idname, "MESH_OT_loopcut") &&
              RNA_boolean_get(item.ptr, "axismeld_place") &&
              RNA_boolean_get(item.ptr, "axismeld_offset") == offset;
      break;
    }
  }
  if (!bound) {
    return {};
  }

  Placement settings;
  settings.mode = 1;
  settings.offset = offset;
  const bool shift = (press.modifier & KM_SHIFT) != 0;
  settings.flow = shift ? 1.0f : 0.0f;
  PointerRNA props;
  if (WM_toolsystem_ref_properties_get_from_operator(ref, macro, &props)) {
    /* Looking up a preview must not create operator groups on the user's workspace. */
    auto child = [&](const char *name) {
      PropertyRNA *property = RNA_struct_find_property(&props, name);
      return property ? RNA_property_pointer_get_never_create(&props, property) : PointerRNA{};
    };
    PointerRNA cut = child(offset ? "MESH_OT_offset_edge_loops" : "MESH_OT_loopcut");
    PointerRNA slide = child("TRANSFORM_OT_edge_slide");
    if (cut) {
      settings.mode = RNA_enum_get(&cut, "axismeld_position");
      if (offset) {
        settings.offset_factor = RNA_float_get(&cut, "axismeld_offset_factor");
      }
      else {
        settings.cuts = RNA_int_get(&cut, "number_cuts");
      }
      if (settings.mode == 0) {
        return {};
      }
      settings.auto_complete = RNA_boolean_get(&cut, "axismeld_auto_complete");
      settings.set_smoothing = RNA_boolean_get(&cut, "axismeld_set_cut_smoothing");
      settings.smoothing_angle = RNA_float_get(&cut, "axismeld_smoothing_angle");
      if (settings.cuts > 1) {
        settings.mode = 3;
      }
      if (!offset && settings.mode == 2 && slide) {
        settings.flipped = RNA_boolean_get(&slide, "flipped");
      }
      if (settings.mode == 3) {
        settings.flow = 0.0f;
      }
      else if (shift || RNA_boolean_get(&cut, "axismeld_edge_flow")) {
        settings.flow = RNA_float_get(&cut, "axismeld_flow_strength");
      }
    }
  }
  return settings;
}

bool placement_supports_flow(const Object *ob,
                             const int session,
                             const Span<float3> vert_positions)
{
  if (session || !vert_positions.is_empty() || !ob || !ob->data || ob->data->us != 1 ||
      id_cast<const Mesh *>(ob->data)->key)
  {
    return false;
  }
  for (const ModifierData &md : ob->modifiers) {
    if ((md.mode & eModifierMode_Realtime) && (md.mode & eModifierMode_Editmode)) {
      return false;
    }
  }
  return true;
}

bool placement_factor(const ARegion *region,
                      const Object *ob,
                      BMEdge *seed,
                      const Span<float3> vert_positions,
                      const int mval[2],
                      float &factor)
{
  const RegionView3D *rv3d = region ? static_cast<const RegionView3D *>(region->regiondata) : nullptr;
  if (!rv3d || !ob || !seed) {
    return false;
  }
  float screen[2][2], depth[2];
  BMVert *ends[2] = {seed->v1, seed->v2};
  for (int i = 0; i < 2; ++i) {
    const float *co = ends[i]->co;
    if (!vert_positions.is_empty()) {
      const int index = BM_elem_index_get(ends[i]);
      if (index < 0 || index >= vert_positions.size()) {
        return false;
      }
      co = vert_positions[index];
    }
    float world[3];
    mul_v3_m4v3(world, ob->object_to_world().ptr(), co);
    if (ED_view3d_project_float_global(region, world, screen[i], V3D_PROJ_TEST_CLIP_NEAR) !=
        V3D_PROJ_RET_OK)
    {
      return false;
    }
    depth[i] = ED_view3d_calc_zfac(rv3d, world);
  }

  /* First find the nearest point in pixels. Undo the perspective divide before splitting
   * in local space, so the new vertex appears exactly where the pointer was pressed. */
  const double dx = double(screen[1][0]) - screen[0][0];
  const double dy = double(screen[1][1]) - screen[0][1];
  const double length_squared = dx * dx + dy * dy;
  if (!(length_squared > 1.0e-8) || !std::isfinite(length_squared)) {
    return false;
  }
  const double t = std::clamp(((double(mval[0]) - screen[0][0]) * dx +
                               (double(mval[1]) - screen[0][1]) * dy) /
                                  length_squared,
                              0.0,
                              1.0);
  const double denom = (1.0 - t) * depth[1] + t * depth[0];
  if (!(denom > 0.0) || !std::isfinite(denom)) {
    return false;
  }
  factor = std::clamp(float(t * depth[0] / denom), 0.0001f, 0.9999f);
  return std::isfinite(factor);
}

}  // namespace ed::mesh::isolate::loopcut

/* ringsel operator */

struct MeshCoordsCache {
  bool is_init;
  Array<float3> allocated_vert_positions;
  Span<float3> vert_positions;
};

/* struct for properties used while drawing */
struct RingSelOpData {
  ARegion *region;   /* region that ringsel was activated in */
  void *draw_handle; /* for drawing preview loop */

  EditMesh_PreSelEdgeRing *presel_edgering;

  ViewContext vc;

  Depsgraph *depsgraph;

  Vector<Base *> bases;

  Array<MeshCoordsCache> geom_cache;

  int session = 0;
  uint64_t validated_update = 0;

  scoped_ring::Placement placement;
  scoped_ring::Ring strip;
  BMesh *placement_mesh = nullptr;
  int3 placement_size = int3(0);
  int placement_seed = -1;
  uint64_t placement_update = 0;
  scoped_ring::CompleteMenu complete_menu;
  void *complete_handle = nullptr;
  Vector<BMEdge *> path;
  BMEdge *drag_edge = nullptr;
  int press_xy[2] = {};
  int press_mval[2] = {};
  bool dragging = false;
  bool reposition = false;
  std::optional<ed::mesh::isolate::Mask> scope;

  /* These values switch objects based on the object under the cursor. */
  uint base_index;
  Object *ob;
  BMEditMesh *em;
  BMEdge *eed;

  NumInput num;

  bool extend;
  bool do_cut;

  float cuts; /* cuts as float so smooth mouse pan works in small increments */
  float smoothness;
};

/* modal loop selection drawing callback */
static void ringsel_draw(const bContext *C, ARegion *region, void *arg)
{
  RingSelOpData *lcd = static_cast<RingSelOpData *>(arg);
  if (lcd->session != ed::mesh::isolate::active_session(CTX_wm_view3d(C)) ||
      (lcd->session && lcd->region != region))
  {
    return;
  }
  if (lcd->placement.mode && (lcd->region != region ||
                              lcd->depsgraph != CTX_data_expect_evaluated_depsgraph(C) ||
                              lcd->placement_update != DEG_get_update_count(lcd->depsgraph)))
  {
    return;
  }
  if (lcd->ob != nullptr) {
    EDBM_preselect_edgering_draw(lcd->presel_edgering, lcd->ob->object_to_world().ptr());
  }
}

static void placement_menu_draw(const bContext * /*C*/, ARegion *region, void *arg)
{
  auto &data = *static_cast<RingSelOpData *>(arg);
  if (data.region == region && data.complete_menu.active) {
    scoped_ring::complete_draw(data.complete_menu, region);
  }
}

static bool ringsel_scope_valid(RingSelOpData *lcd, const bool force)
{
  const ViewContext &vc = lcd->vc;
  if (lcd->session != ed::mesh::isolate::active_session(vc.v3d)) {
    return false;
  }
  if (!lcd->session) {
    return true;
  }
  if (!vc.obedit || lcd->bases.size() != 1 || vc.obedit != lcd->bases[0]->object ||
      (lcd->ob && lcd->ob != vc.obedit))
  {
    return false;
  }
  const uint64_t update = DEG_get_update_count(vc.depsgraph);
  if (!force && lcd->scope && lcd->validated_update == update) {
    return true;
  }
  const auto *mask = ed::mesh::isolate::drawing_mask(
      vc.v3d, DEG_get_evaluated(vc.depsgraph, vc.obedit), vc.depsgraph);
  if (!mask) {
    return false;
  }
  if (!lcd->scope) {
    lcd->scope.emplace(*mask);
  }
  lcd->validated_update = update;
  return true;
}

static void edgering_select(RingSelOpData *lcd, const scoped_ring::Ring &ring)
{
  if (!lcd->eed) {
    return;
  }

  if (!lcd->extend) {
    for (Base *base : lcd->bases) {
      Object *ob_iter = base->object;
      BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob_iter);
      EDBM_flag_disable_all(bm, BM_ELEM_SELECT);
      DEG_id_tag_update(ob_iter->data, ID_RECALC_SELECT);
      WM_main_add_notifier(NC_GEOM | ND_SELECT, ob_iter->data);
    }
  }

  BMesh *bm = BKE_editmesh_bmesh_get_for_write(lcd->ob);
  if (lcd->session || lcd->placement.mode) {
    for (BMEdge *edge : ring.edges) {
      BM_edge_select_set(bm, edge, true);
    }
    return;
  }
  BMEdge *eed_start = lcd->eed;
  BMWalker walker;
  BMEdge *eed;
  BMW_init(&walker,
           bm,
           BMW_EDGERING,
           BMW_MASK_NOP,
           BMW_MASK_NOP,
           BMW_MASK_NOP,
           BMW_FLAG_TEST_HIDDEN,
           BMW_NIL_LAY,
           BMW_DELIMIT_EDGE_RING_NGONS);

  for (eed = static_cast<BMEdge *>(BMW_begin(&walker, eed_start)); eed;
       eed = static_cast<BMEdge *>(BMW_step(&walker)))
  {
    BM_edge_select_set(bm, eed, true);
  }
  BMW_end(&walker);
}

static void ringsel_find_edge(RingSelOpData *lcd, const int previewlines)
{
  if (lcd->scope) {
    if (!lcd->eed || !previewlines || !ringsel_scope_valid(lcd, false)) {
      EDBM_preselect_edgering_clear(lcd->presel_edgering);
      return;
    }
    scoped_ring::preview(lcd->presel_edgering,
                         BKE_editmesh_bmesh_get_for_write(lcd->ob),
                         lcd->eed,
                         *lcd->scope,
                         previewlines);
    return;
  }
  if (lcd->eed) {
    MeshCoordsCache *gcache = &lcd->geom_cache[lcd->base_index];
    if (gcache->is_init == false) {
      Scene *scene_eval = DEG_get_evaluated(lcd->vc.depsgraph, lcd->vc.scene);
      Object *ob_eval = DEG_get_evaluated(lcd->vc.depsgraph, lcd->ob);
      gcache->vert_positions = BKE_editmesh_vert_coords_when_deformed(
          lcd->vc.depsgraph, scene_eval, ob_eval, gcache->allocated_vert_positions);
      gcache->is_init = true;
    }
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(lcd->ob);
    EDBM_preselect_edgering_update_from_edge(
        lcd->presel_edgering, bm, lcd->eed, previewlines, gcache->vert_positions);
  }
  else {
    EDBM_preselect_edgering_clear(lcd->presel_edgering);
  }
}

/* SUBDIV_SELECT_LOOPCUT clears the input selection and selects only edges in
 * geom_inner.out. Consume it before any select-mode flush can add old edges. */
/* The modal path contains only live elements. Redo stores indices, with -1 as an explicit
 * break. An empty string represents an entire ring, never an invalid partial path. */
static std::string placement_path_encode(const Span<BMEdge *> path)
{
  std::string result;
  for (BMEdge *edge : path) {
    result += std::to_string(edge ? BM_elem_index_get(edge) : -1);
    result += ',';
  }
  return result;
}

static bool placement_path_decode(BMesh *bm, const std::string &encoded, Vector<BMEdge *> &path)
{
  if (encoded.empty()) {
    return true;
  }
  BM_mesh_elem_table_ensure(bm, BM_EDGE);
  const char *start = encoded.data(), *end = start + encoded.size();
  while (start != end) {
    int index;
    const auto result = std::from_chars(start, end, index);
    if (result.ec != std::errc() || result.ptr == end || *result.ptr != ',' || index < -1 ||
        index >= bm->totedge || path.size() > 2LL * bm->totedge ||
        (index < 0 && (path.is_empty() || !path.last())))
    {
      return false;
    }
    path.append(index < 0 ? nullptr : BM_edge_at_index(bm, index));
    start = result.ptr + 1;
  }
  return !path.is_empty() && path.last();
}

static scoped_ring::Result placement_strip(RingSelOpData &data,
                                           BMesh *bm,
                                           BMEdge *seed,
                                           const Span<BMEdge *> path,
                                           scoped_ring::Ring &strip)
{
  const auto *mask = data.scope ? &*data.scope : nullptr;
  if (data.placement.offset) {
    Vector<BMEdge *> full;
    if (path.is_empty() &&
        scoped_ring::offset_path(bm, seed, mask, full) != scoped_ring::Result::Ready)
    {
      return scoped_ring::Result::Invalid;
    }
    return scoped_ring::offset_strip(bm, seed, path.is_empty() ? full.as_span() : path, mask, strip);
  }
  if (path.is_empty()) {
    return scoped_ring::gather(bm, seed, mask, strip);
  }
  if (path.first() != seed) {
    return scoped_ring::Result::Invalid;
  }
  return scoped_ring::partial(bm, path, mask, strip);
}

static void smooth_inserted_loops(BMesh *bm,
                                  const scoped_ring::Ring &ring,
                                  const int original_verts,
                                  const int cuts,
                                  const float angle)
{
  const int64_t expected = ring.pair_indices.size() * cuts;
  if (expected == 0 || bm->totedgesel != expected ||
      bm->totvert - original_verts != ring.edges.size() * cuts || !std::isfinite(angle))
  {
    return;
  }

  Vector<BMEdge *> inserted;
  inserted.reserve(expected);
  BMIter iter;
  BMEdge *edge;
  BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
    if (!BM_elem_flag_test(edge, BM_ELEM_SELECT)) {
      continue;
    }
    BMFace *a, *b;
    if (BM_elem_flag_test(edge, BM_ELEM_HIDDEN) || BM_elem_flag_test(edge->v1, BM_ELEM_HIDDEN) ||
        BM_elem_flag_test(edge->v2, BM_ELEM_HIDDEN) || !BM_edge_face_pair(edge, &a, &b) ||
        a == b || a->len < 3 || b->len < 3 || BM_elem_flag_test(a, BM_ELEM_HIDDEN) ||
        BM_elem_flag_test(b, BM_ELEM_HIDDEN))
    {
      return;
    }
    inserted.append(edge);
  }
  if (inserted.size() == expected) {
    scoped_ring::set_cut_smoothing(inserted.as_span(), angle);
  }
}

static bool ringsel_finish(bContext *C, wmOperator *op)
{
  RingSelOpData *lcd = static_cast<RingSelOpData *>(op->customdata);
  const int cuts = RNA_int_get(op->ptr, "number_cuts");
  const float smoothness = RNA_float_get(op->ptr, "smoothness");
  const int smooth_falloff = RNA_enum_get(op->ptr, "falloff");
#ifdef BMW_EDGERING_NGON
  const bool use_only_quads = false;
#else
  const bool use_only_quads = false;
#endif

  if (lcd->eed) {
    BMEditMesh *em = lcd->em;
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(lcd->ob);
    BMVert *v_eed_orig[2] = {lcd->eed->v1, lcd->eed->v2};

    scoped_ring::Ring ring;
    if (lcd->placement.mode) {
      const auto &place = lcd->placement;
      Vector<BMEdge *> path;
      if (cuts > SUBD_CUTS_MAX || cuts < 1 ||
          !placement_path_decode(bm, RNA_string_get(op->ptr, "axismeld_path"), path) ||
          placement_strip(*lcd, bm, lcd->eed, path, ring) != scoped_ring::Result::Ready ||
          (!place.auto_complete && ring.pairs.is_empty()))
      {
        return false;
      }
      if (cuts == 1 && place.mode != 3) {
        const float factor = RNA_float_get(op->ptr, "axismeld_factor");
        const bool ok = place.offset ?
                            scoped_ring::offset_position(ring, factor, place.mode == 2) :
                            scoped_ring::position(lcd->eed,
                                                  factor,
                                                  place.mode == 2,
                                                  RNA_boolean_get(op->ptr, "axismeld_flip"),
                                                  ring) == scoped_ring::Result::Ready;
        if (!ok) {
          return false;
        }
        if (place.flow > 0.0f && RNA_boolean_get(op->ptr, "axismeld_edge_flow") &&
            scoped_ring::placement_supports_flow(lcd->ob, lcd->session, {}))
        {
          scoped_ring::fit_flow(ring, place.flow);
        }
      }
    }
    else if (lcd->scope) {
      const auto result = scoped_ring::gather(bm, lcd->eed, *lcd->scope, ring);
      if (result != scoped_ring::Result::Ready) {
        return false;
      }
    }
    edgering_select(lcd, ring);

    if (lcd->do_cut) {
      const bool is_macro = (op->opm != nullptr);
      /* a single edge (rare, but better support) */
      const bool is_edge_wire = BM_edge_is_wire(lcd->eed);
      const bool is_single = (lcd->scope || lcd->placement.mode) ? ring.edges.size() == 1 :
                                         is_edge_wire || !BM_edge_is_any_face_len_test(lcd->eed, 4);
      const int seltype = is_edge_wire ? SUBDIV_SELECT_INNER :
                          is_single    ? SUBDIV_SELECT_NONE :
                                         SUBDIV_SELECT_LOOPCUT;

      /* Enable grid-fill, so that intersecting loop-cut works as one would expect.
       * Note though that it will break edge-slide in this specific case.
       * See #31939. */
      const int original_verts = bm->totvert;
      BM_mesh_esubdivide(bm,
                         BM_ELEM_SELECT,
                         lcd->placement.mode ? 0.0f : smoothness,
                         smooth_falloff,
                         true,
                         0.0f,
                         0.0f,
                         cuts,
                         seltype,
                         lcd->placement.mode && !lcd->placement.auto_complete ?
                             SUBD_CORNER_STRAIGHT_CUT :
                             SUBD_CORNER_PATH,
                         0,
                         true,
                         use_only_quads,
                         0,
                         ring.boundary_only_faces,
                         ring.edges,
                         ring.factors);

      if (!ring.fitted.is_empty() && !scoped_ring::apply_flow(bm, ring)) {
        BKE_report(op->reports, RPT_INFO, "The loop was inserted without edge flow");
      }
      if (lcd->placement.mode && lcd->placement.set_smoothing && seltype == SUBDIV_SELECT_LOOPCUT) {
        smooth_inserted_loops(bm, ring, original_verts, cuts, lcd->placement.smoothing_angle);
      }

      /* When used in a macro the tessellation will be recalculated anyway,
       * this is needed here because modifiers depend on updated tessellation, see #45920 */
      EDBMUpdate_Params params{};
      params.calc_looptris = true;
      params.calc_normals = false;
      params.is_destructive = true;
      EDBM_update(id_cast<Mesh *>(lcd->ob->data), &params);

      if (is_single) {
        /* de-select endpoints */
        BM_vert_select_set(bm, v_eed_orig[0], false);
        BM_vert_select_set(bm, v_eed_orig[1], false);

        EDBM_selectmode_flush_ex(bm, SCE_SELECT_VERTEX);
      }
      /* We can't slide multiple edges in vertex select mode, force edge select mode. Do this for
       * all meshes in multi-object editmode so their selectmode is in sync for following
       * operators. */
      else if (is_macro && (cuts > 1) && (em->selectmode & SCE_SELECT_VERTEX)) {
        EDBM_selectmode_disable_multi(C, SCE_SELECT_VERTEX, SCE_SELECT_EDGE);
      }
      /* Force edge slide to edge select mode in face select mode. Do this for all meshes in
       * multi-object editmode so their selectmode is in sync for following operators. */
      else if (EDBM_selectmode_disable_multi(C, SCE_SELECT_FACE, SCE_SELECT_EDGE)) {
        /* pass, the change will flush selection */
      }
      else {
        /* else flush explicitly */
        EDBM_selectmode_flush(bm, em->selectmode);
      }
    }
    else {
      /* XXX Is this piece of code ever used now? Simple loop select is now
       *     in editmesh_select.cc (around line 1000)... */
      /* sets as active, useful for other tools */
      if (em->selectmode & SCE_SELECT_VERTEX) {
        /* low priority TODO: get vertex close to mouse. */
        BM_select_history_store(bm, lcd->eed->v1);
      }
      if (em->selectmode & SCE_SELECT_EDGE) {
        BM_select_history_store(bm, lcd->eed);
      }

      EDBM_selectmode_flush(bm, em->selectmode);

      DEG_id_tag_update(lcd->ob->data, ID_RECALC_SELECT);
      WM_event_add_notifier(C, NC_GEOM | ND_SELECT, lcd->ob->data);
    }

    EDBM_uvselect_clear(bm);
  }
  return true;
}

/* called when modal loop selection is done... */
static void ringsel_exit(bContext * /*C*/, wmOperator *op)
{
  RingSelOpData *lcd = static_cast<RingSelOpData *>(op->customdata);

  /* A script may run without a region, or with an uninitialized background region. */
  if (lcd->region && lcd->region->runtime->type && lcd->draw_handle) {
    /* deactivate the extra drawing stuff in 3D-View */
    ED_region_draw_cb_exit(lcd->region->runtime->type, lcd->draw_handle);
    if (lcd->complete_handle) {
      ED_region_draw_cb_exit(lcd->region->runtime->type, lcd->complete_handle);
    }
  }

  EDBM_preselect_edgering_destroy(lcd->presel_edgering);

  ED_region_tag_redraw(lcd->region);

  MEM_delete(lcd);
  op->customdata = nullptr;
}

/* called when modal loop selection gets set up... */
static int ringsel_init(bContext *C, wmOperator *op, bool do_cut)
{
  Scene *scene = CTX_data_scene(C);

  /* alloc new customdata */
  RingSelOpData *lcd = MEM_new<RingSelOpData>(__func__);
  op->customdata = lcd;
  lcd->vc = em_setup_viewcontext(C);

  lcd->depsgraph = CTX_data_ensure_evaluated_depsgraph(C);

  /* assign the drawing handle for drawing preview line... */
  lcd->region = CTX_wm_region(C);
  /* Non-interactive execution needs no draw handler when there is no region. */
  if (lcd->region && lcd->region->runtime->type) {
    lcd->draw_handle = ED_region_draw_cb_activate(
        lcd->region->runtime->type, ringsel_draw, lcd, REGION_DRAW_POST_VIEW);
  }
  lcd->presel_edgering = EDBM_preselect_edgering_create();
  /* Initialize once the cursor is over a mesh. */
  lcd->ob = nullptr;
  lcd->em = nullptr;
  lcd->extend = do_cut ? false : RNA_boolean_get(op->ptr, "extend");
  lcd->do_cut = do_cut;
  lcd->cuts = RNA_int_get(op->ptr, "number_cuts");
  lcd->smoothness = RNA_float_get(op->ptr, "smoothness");

  initNumInput(&lcd->num);
  lcd->num.idx_max = 1;
  lcd->num.val_flag[0] |= NUM_NO_NEGATIVE | NUM_NO_FRACTION;
  /* No specific flags for smoothness. */
  lcd->num.unit_sys = scene->unit.system;
  lcd->num.unit_type[0] = B_UNIT_NONE;
  lcd->num.unit_type[1] = B_UNIT_NONE;

  ED_region_tag_redraw(lcd->region);

  return 1;
}

static void ringcut_cancel(bContext *C, wmOperator *op)
{
  /* this is just a wrapper around exit() */
  ringsel_exit(C, op);
}

static void loopcut_update_edge(RingSelOpData *lcd,
                                uint base_index,
                                BMEdge *e,
                                const int previewlines)
{
  if (e != lcd->eed) {
    lcd->eed = e;
    lcd->ob = lcd->vc.obedit;
    lcd->base_index = base_index;
    lcd->em = lcd->vc.em;
    if (!lcd->placement.mode) {
      ringsel_find_edge(lcd, previewlines);
    }
  }
  else if (e == nullptr) {
    lcd->ob = nullptr;
    lcd->em = nullptr;
    lcd->base_index = UINT_MAX;
  }
}

static void loopcut_mouse_move(RingSelOpData *lcd, const int previewlines)
{
  struct {
    Object *ob;
    BMEdge *eed;
    float dist;
    int base_index;
  } best{};
  best.dist = ED_view3d_select_dist_px();

  uint base_index;
  BMEdge *eed_test = EDBM_edge_find_nearest_ex(
      &lcd->vc, &best.dist, nullptr, false, false, nullptr, lcd->bases, &base_index);

  if (eed_test) {
    best.ob = lcd->bases[base_index]->object;
    best.eed = eed_test;
    best.base_index = base_index;
  }

  if (best.eed) {
    ED_view3d_viewcontext_init_object(&lcd->vc, best.ob);
  }

  loopcut_update_edge(lcd, best.base_index, best.eed, previewlines);
}

/* Keep the preview on one edit cage for the entire press/drag/release sequence.
 * No selection or topology change is made before loopcut_finish. */
static bool placement_begin(RingSelOpData &data)
{
  if (!data.eed || !data.ob || data.base_index >= data.bases.size()) {
    return false;
  }
  Object *ob = data.ob;
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  if (!data.placement.auto_complete) {
    data.path.append(data.eed);
  }
  if (!bm || placement_strip(data, bm, data.eed, data.path, data.strip) !=
                 scoped_ring::Result::Ready)
  {
    return false;
  }
  BM_mesh_elem_index_ensure(bm, BM_EDGE | BM_VERT);
  data.dragging = true;
  data.reposition = !data.placement.offset;
  data.drag_edge = data.eed;
  data.placement_mesh = bm;
  data.placement_size = int3(bm->totvert, bm->totedge, bm->totface);
  data.placement_seed = BM_elem_index_get(data.eed);
  data.placement_update = DEG_get_update_count(data.depsgraph);
  auto &cache = data.geom_cache[data.base_index];
  Scene *scene = DEG_get_evaluated(data.depsgraph, data.vc.scene);
  Object *evaluated = DEG_get_evaluated(data.depsgraph, ob);
  cache.vert_positions = BKE_editmesh_vert_coords_when_deformed(
      data.depsgraph, scene, evaluated, cache.allocated_vert_positions);
  if (!cache.vert_positions.is_empty() && cache.vert_positions.size() != bm->totvert) {
    return false;
  }
  cache.is_init = true;
  if (!scoped_ring::placement_supports_flow(ob, data.session, cache.vert_positions)) {
    data.placement.flow = 0.0f;
  }
  return true;
}

static bool placement_valid(bContext *C, RingSelOpData &data)
{
  if (data.region != CTX_wm_region(C) || data.vc.v3d != CTX_wm_view3d(C) ||
      data.depsgraph != CTX_data_expect_evaluated_depsgraph(C) ||
      data.placement_update != DEG_get_update_count(data.depsgraph) ||
      !ringsel_scope_valid(&data, false))
  {
    return false;
  }
  const BMesh *bm = BKE_editmesh_bmesh_get(data.ob);
  return bm && bm == data.placement_mesh &&
         data.placement_size == int3(bm->totvert, bm->totedge, bm->totface) &&
         !(bm->elem_index_dirty & BM_EDGE) && BM_elem_index_get(data.eed) == data.placement_seed;
}

static bool placement_preview(bContext *C, RingSelOpData &data, wmOperator *op, const int mval[2])
{
  const auto &place = data.placement;
  const Span<float3> coords = data.geom_cache[data.base_index].vert_positions;
  float factor = RNA_float_get(op->ptr, "axismeld_factor");
  if (place.offset) {
    if (mval && data.reposition &&
        !scoped_ring::offset_factor(data.region,
                                    data.ob,
                                    data.drag_edge,
                                    data.strip,
                                    coords,
                                    data.press_mval,
                                    mval,
                                    factor))
    {
      return false;
    }
    if (!scoped_ring::offset_position(data.strip, factor, place.mode == 2)) {
      return false;
    }
  }
  else if (place.mode != 3) {
    if (mval) {
      BMEdge *edge = data.drag_edge;
      if (!edge || !scoped_ring::placement_factor(data.region, data.ob, edge, coords, mval, factor)) {
        return false;
      }
      if (edge != data.eed) {
        const int64_t index = data.strip.edges.as_span().first_index_try(edge);
        if (index < 0) {
          return false;
        }
        if (data.strip.reversed[index]) {
          factor = 1.0f - factor;
        }
        if (place.mode == 2) {
          const float seed_length = len_v3v3(data.eed->v1->co, data.eed->v2->co);
          if (!(seed_length > 0.0f)) {
            return false;
          }
          const bool end = (factor > 0.5f) != place.flipped;
          const float scaled = (end ? 1.0f - factor : factor) *
                               len_v3v3(edge->v1->co, edge->v2->co) / seed_length;
          factor = std::clamp(end ? 1.0f - scaled : scaled, 0.0001f, 0.9999f);
          RNA_boolean_set(op->ptr, "axismeld_flip", (factor > 0.5f) != end);
        }
      }
      else {
        RNA_boolean_set(op->ptr, "axismeld_flip", place.flipped);
      }
    }
    if (scoped_ring::position(data.eed,
                              factor,
                              place.mode == 2,
                              RNA_boolean_get(op->ptr, "axismeld_flip"),
                              data.strip) != scoped_ring::Result::Ready)
    {
      return false;
    }
  }
  const bool fitted = place.flow > 0.0f && scoped_ring::fit_flow(data.strip, place.flow);
  if (scoped_ring::preview_position(
          data.presel_edgering, data.placement_mesh, data.strip, place.cuts, coords) !=
      scoped_ring::Result::Ready)
  {
    return false;
  }
  RNA_float_set(op->ptr, "axismeld_factor", factor);
  RNA_boolean_set(op->ptr, "axismeld_edge_flow", fitted);
  char label[UI_MAX_DRAW_STR];
  if (!place.auto_complete && data.strip.pairs.is_empty()) {
    SNPRINTF_UTF8(label, "%s", IFACE_("Pick an end edge or double-click for the full ring"));
  }
  else if (place.offset) {
    const int64_t i = data.strip.edges.as_span().first_index_try(data.strip.seed);
    if (i >= 0) {
      factor = data.strip.reversed[i] ? 1.0f - data.strip.factors[i] : data.strip.factors[i];
    }
    SNPRINTF_UTF8(label,
                  fitted ? IFACE_("Offset with Edge Flow: %.2f%%") : IFACE_("Edge Offset: %.2f%%"),
                  factor * 100.0f);
  }
  else if (place.mode == 3) {
    SNPRINTF_UTF8(label, IFACE_("Evenly Spaced Loops: %d"), place.cuts);
  }
  else {
    if (place.mode == 2) {
      const int64_t index = data.strip.edges.as_span().first_index_try(data.eed);
      if (index >= 0) {
        factor = data.strip.factors[index];
      }
    }
    SNPRINTF_UTF8(label,
                  fitted ? IFACE_("Edge Flow: %.2f%%") : IFACE_("Insert Edge Loop: %.2f%%"),
                  factor * 100.0f);
  }
  ED_area_status_text(CTX_wm_area(C), label);
  ED_region_tag_redraw(data.region);
  return true;
}

/* called by both init() and exec() */
static wmOperatorStatus loopcut_init(bContext *C, wmOperator *op, const wmEvent *event)
{
  /* Check whether both `rv3d` and `event` is present, this way we allow the loopcut operator to
   * run non-interactively no matter whether the graphical UI is present or not (e.g. from scripts
   * with UI running, or entirely in the background with `blender -b`). */
  RegionView3D *rv3d = CTX_wm_region_view3d(C);
  const bool is_interactive = (rv3d != nullptr) && (event != nullptr);

  /* Use for redo - intentionally wrap int to uint. */
  struct {
    uint base_index;
    uint e_index;
  } exec_data{};
  exec_data.base_index = uint(RNA_int_get(op->ptr, "object_index"));
  exec_data.e_index = uint(RNA_int_get(op->ptr, "edge_index"));

  const Main *bmain = CTX_data_main(C);
  const Scene *scene = CTX_data_scene(C);
  ViewLayer *view_layer = CTX_data_view_layer(C);

  Vector<Base *> bases = BKE_view_layer_array_from_bases_in_edit_mode(
      *bmain, scene, view_layer, CTX_wm_view3d(C));

  if (is_interactive) {
    for (Base *base : bases) {
      Object *ob_iter = base->object;
      if (BKE_modifiers_is_deformed_by_lattice(ob_iter) ||
          BKE_modifiers_is_deformed_by_armature(ob_iter))
      {
        BKE_report(
            op->reports, RPT_WARNING, "Loop cut does not work well on deformed edit mesh display");
        break;
      }
    }
  }

  if (is_interactive) {
    view3d_operator_needs_gpu(C);
  }

  /* for re-execution, check edge index is in range before we setup ringsel */
  bool ok = true;
  if (is_interactive == false) {
    if (exec_data.base_index >= bases.size()) {
      ok = false;
    }
    else {
      Object *ob_iter = bases[exec_data.base_index]->object;
      BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob_iter);
      if (exec_data.e_index >= bm->totedge) {
        ok = false;
      }
    }
  }

  if (!ok || !ringsel_init(C, op, true)) {
    return OPERATOR_CANCELLED;
  }

  RingSelOpData *lcd = static_cast<RingSelOpData *>(op->customdata);
  if (RNA_boolean_get(op->ptr, "axismeld_place")) {
    lcd->placement.mode = RNA_enum_get(op->ptr, "axismeld_position");
    lcd->placement.offset = RNA_boolean_get(op->ptr, "axismeld_offset");
    lcd->placement.cuts = RNA_int_get(op->ptr, "number_cuts");
    lcd->placement.flipped = RNA_boolean_get(op->ptr, "axismeld_flip");
    lcd->placement.auto_complete = RNA_boolean_get(op->ptr, "axismeld_auto_complete");
    lcd->placement.set_smoothing = RNA_boolean_get(op->ptr, "axismeld_set_cut_smoothing") &&
                                   ED_view3d_axismeld_maya_panel(C);
    lcd->placement.smoothing_angle = RNA_float_get(op->ptr, "axismeld_smoothing_angle");
    if (RNA_boolean_get(op->ptr, "axismeld_edge_flow")) {
      lcd->placement.flow = RNA_float_get(op->ptr, "axismeld_flow_strength");
    }
    if (lcd->placement.offset && (lcd->placement.cuts != 1 || lcd->placement.mode == 3)) {
      ringsel_exit(C, op);
      return OPERATOR_CANCELLED;
    }
    if (!lcd->placement.mode || lcd->placement.cuts > SUBD_CUTS_MAX) {
      BKE_report(op->reports, RPT_WARNING, "Reduce the loop count or use Loop Cut and Slide");
      ringsel_exit(C, op);
      return OPERATOR_CANCELLED;
    }
  }
  lcd->bases = std::move(bases);
  lcd->session = ed::mesh::isolate::active_session(CTX_wm_view3d(C));
  /* Undo may have replaced the BMesh and invalidated the component session. Never
   * replay an isolated cut as an unrestricted cut using only its saved edge index. */
  const int previous = RNA_int_get(op->ptr, "isolate_session");
  if ((!is_interactive && previous && previous != lcd->session) || !ringsel_scope_valid(lcd, true))
  {
    BKE_report(op->reports, RPT_WARNING, "Loop cut isolation changed, choose the ring again");
    ringsel_exit(C, op);
    return OPERATOR_CANCELLED;
  }
  RNA_int_set(op->ptr, "isolate_session", lcd->session);

  lcd->geom_cache.reinitialize(lcd->bases.size());

  if (is_interactive) {
    copy_v2_v2_int(lcd->vc.mval, event->mval);
    loopcut_mouse_move(lcd, 1);
    if (lcd->placement.mode) {
      if (!placement_begin(*lcd) || !placement_preview(C, *lcd, op, event->mval)) {
        if (lcd->eed) {
          if (lcd->placement.offset) {
            BKE_report(op->reports, RPT_INFO, "Select an edge between two visible rows of quads");
          }
          else {
            BKE_report(op->reports, RPT_INFO, "Choose a simple edge ring or use Loop Cut and Slide");
          }
        }
        ringsel_exit(C, op);
        return OPERATOR_CANCELLED;
      }
      copy_v2_v2_int(lcd->press_xy, event->xy);
      copy_v2_v2_int(lcd->press_mval, event->mval);
      if (!lcd->placement.auto_complete) {
        lcd->complete_handle = ED_region_draw_cb_activate(
            lcd->region->runtime->type, placement_menu_draw, lcd, REGION_DRAW_POST_PIXEL);
      }
      if (wmGizmoMap *map = lcd->region->runtime->gizmo_map) {
        if (wmGizmoGroup *group = WM_gizmomap_group_find(map, "VIEW3D_GGT_mesh_preselect_edgering")) {
          if (group->gizmos.first_) {
            ED_view3d_gizmo_mesh_preselect_clear(group->gizmos.first());
          }
        }
      }
    }
    op->flag |= OP_IS_MODAL_CURSOR_REGION;
    WM_modal_tool_handoff_set(
        WM_event_add_modal_handler(C, op), [](wmOperator *step, int) {
          const auto &data = *static_cast<const RingSelOpData *>(step->customdata);
          if (data.placement.mode) {
            if (data.complete_menu.active) {
              return wmToolHandoff::Consume;
            }
            return !data.placement.auto_complete && data.strip.pairs.is_empty() ?
                       wmToolHandoff::Discard :
                       wmToolHandoff::Confirm;
          }
          /* Selecting a ring has not inserted any edges. Do not start the slide macro. */
          return ED_numinput_is_editing_expression(data.num) ? wmToolHandoff::Keep :
                                                               wmToolHandoff::Discard;
        });
  }
  else {

    Object *ob_iter = lcd->bases[exec_data.base_index]->object;
    ED_view3d_viewcontext_init_object(&lcd->vc, ob_iter);

    BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob_iter);

    BMEdge *e;
    BM_mesh_elem_table_ensure(bm, BM_EDGE);
    e = BM_edge_at_index(bm, exec_data.e_index);
    loopcut_update_edge(lcd, exec_data.base_index, e, 0);
  }

#ifdef USE_LOOPSLIDE_HACK
  /* for use in macro so we can restore, HACK */
  {
    ToolSettings *settings = scene->toolsettings;
    const bool mesh_select_mode[3] = {
        (settings->selectmode & SCE_SELECT_VERTEX) != 0,
        (settings->selectmode & SCE_SELECT_EDGE) != 0,
        (settings->selectmode & SCE_SELECT_FACE) != 0,
    };

    RNA_boolean_set_array(op->ptr, "mesh_select_mode_init", mesh_select_mode);
  }
#endif

  if (is_interactive && lcd->placement.mode) {
    WorkspaceStatus status(C);
    if (lcd->placement.auto_complete) {
      status.item(IFACE_("Release to Insert"), ICON_MOUSE_LMB);
      status.item(IFACE_("Cancel"), ICON_MOUSE_RMB);
    }
    else {
      status.item(IFACE_("Pick Path"), ICON_MOUSE_LMB);
      status.item(IFACE_("Complete Tool"), ICON_EVENT_RETURN);
      status.item(IFACE_("Finish or Cancel"), ICON_MOUSE_RMB);
      status.item(IFACE_("Cancel"), ICON_EVENT_ESC);
    }
    return OPERATOR_RUNNING_MODAL;
  }
  if (is_interactive) {
    char buf[UI_MAX_DRAW_STR];
    char str_rep[NUM_STR_REP_LEN * 2];
    if (hasNumInput(&lcd->num)) {
      outputNumInput(&lcd->num, str_rep, scene->unit);
    }
    else {
      BLI_snprintf_utf8(str_rep, NUM_STR_REP_LEN, "%d", int(lcd->cuts));
      BLI_snprintf_utf8(str_rep + NUM_STR_REP_LEN, NUM_STR_REP_LEN, "%.2f", lcd->smoothness);
    }
    SNPRINTF_UTF8(buf, IFACE_("Cuts: %s, Smoothness: %s"), str_rep, str_rep + NUM_STR_REP_LEN);
    ED_area_status_text(CTX_wm_area(C), buf);

    WorkspaceStatus status(C);
    status.item(IFACE_("Confirm"), ICON_MOUSE_LMB);
    status.item(IFACE_("Cancel"), ICON_MOUSE_RMB);
    status.item(IFACE_("Select Ring"), ICON_MOUSE_MOVE);
    status.item("", ICON_MOUSE_MMB);
    status.item(IFACE_("Number of Cuts"), ICON_EVENT_PAGEUP, ICON_EVENT_PAGEDOWN);
    status.item(IFACE_("Smoothness"), ICON_EVENT_ALT, ICON_MOUSE_MMB);
    return OPERATOR_RUNNING_MODAL;
  }

  const bool finished = ringsel_finish(C, op);
  ringsel_exit(C, op);
  return finished ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
}

static wmOperatorStatus ringcut_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  if (RNA_boolean_get(op->ptr, "axismeld_place")) {
    const auto settings = scoped_ring::placement_settings(C, event);
    if (settings.mode == 0 || settings.offset != RNA_boolean_get(op->ptr, "axismeld_offset") ||
        event->type != LEFTMOUSE || event->val != KM_PRESS || op->opm)
    {
      return OPERATOR_PASS_THROUGH;
    }
    /* Copy only once. A later settings change must not redirect a drag or a redo. */
    RNA_enum_set(op->ptr, "axismeld_position", settings.mode);
    RNA_string_set(op->ptr, "axismeld_path", "");
    if (settings.offset) {
      RNA_float_set(op->ptr, "axismeld_factor", settings.offset_factor);
    }
    RNA_boolean_set(op->ptr, "axismeld_flip", settings.flipped);
    RNA_boolean_set(op->ptr, "axismeld_edge_flow", settings.flow > 0.0f);
    RNA_float_set(op->ptr, "axismeld_flow_strength", settings.flow);
    RNA_boolean_set(op->ptr, "axismeld_auto_complete", settings.auto_complete);
    RNA_boolean_set(op->ptr, "axismeld_set_cut_smoothing", settings.set_smoothing);
    RNA_float_set(op->ptr, "axismeld_smoothing_angle", settings.smoothing_angle);
    RNA_int_set(op->ptr, "number_cuts", settings.cuts);
    RNA_float_set(op->ptr, "smoothness", 0.0f);
    return loopcut_init(C, op, event);
  }

  /* When accessed as a tool, get the active edge from the pre-selection gizmo. */
  {
    ARegion *region = CTX_wm_region(C);
    wmGizmoMap *gzmap = region ? region->runtime->gizmo_map : nullptr;
    wmGizmoGroup *gzgroup = gzmap ? WM_gizmomap_group_find(gzmap,
                                                           "VIEW3D_GGT_mesh_preselect_edgering") :
                                    nullptr;
    if ((gzgroup != nullptr) && gzgroup->gizmos.first_) {
      wmGizmo *gz = gzgroup->gizmos.first();
      const int object_index = RNA_int_get(gz->ptr, "object_index");
      const int edge_index = RNA_int_get(gz->ptr, "edge_index");
      if (RNA_int_get(gz->ptr, "isolate_session") !=
          ed::mesh::isolate::active_session(CTX_wm_view3d(C)))
      {
        return OPERATOR_CANCELLED;
      }

      if (object_index != -1 && edge_index != -1) {
        RNA_int_set(op->ptr, "object_index", object_index);
        RNA_int_set(op->ptr, "edge_index", edge_index);
        return loopcut_init(C, op, nullptr);
      }
      return OPERATOR_CANCELLED;
    }
  }

  return loopcut_init(C, op, event);
}

static wmOperatorStatus loopcut_exec(bContext *C, wmOperator *op)
{
  return loopcut_init(C, op, nullptr);
}

static wmOperatorStatus loopcut_finish(RingSelOpData *lcd, bContext *C, wmOperator *op)
{
  /* finish */
  ED_region_tag_redraw(lcd->region);
  ED_workspace_status_text(C, nullptr);
  ED_area_status_text(CTX_wm_area(C), nullptr);

  if (lcd->eed && ringsel_scope_valid(lcd, true)) {
    /* set for redo */
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(lcd->ob);
    BM_mesh_elem_index_ensure(bm, BM_EDGE);
    RNA_int_set(op->ptr, "object_index", lcd->base_index);
    RNA_int_set(op->ptr, "edge_index", BM_elem_index_get(lcd->eed));

    /* execute */
    const bool finished = ringsel_finish(C, op);
    ringsel_exit(C, op);
    return finished ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
  }
  ringcut_cancel(C, op);
  return OPERATOR_CANCELLED;
}

/* A closed full ring must be opened at the removed edge. For an open strip preserve
 * the original end points and leave an explicit break at the missing member. */
static bool placement_order(const scoped_ring::Ring &strip,
                            BMEdge *omit,
                            Vector<BMEdge *> &path)
{
  const int n = int(strip.edges.size());
  if (!n) {
    return false;
  }
  Vector<int2> adjacency(n, int2(-1));
  for (const int2 pair : strip.pair_indices) {
    auto add = [&](const int i, const int j) {
      int2 &adj = adjacency[i];
      if (adj.y >= 0) {
        return false;
      }
      (adj.x < 0 ? adj.x : adj.y) = j;
      return true;
    };
    if (!add(pair.x, pair.y) || !add(pair.y, pair.x)) {
      return false;
    }
  }
  int start = -1;
  for (int i = 0; i < n; i++) {
    if (adjacency[i].y < 0) {
      start = i;
      break;
    }
    if (strip.edges[i] == omit) {
      start = i;
    }
  }
  if (start < 0) {
    return false;
  }
  int last = -1;
  int i = start;
  for (int count = 0; count < n; ++count) {
    if (i < 0 || (count && i == start)) {
      return false;
    }
    path.append(strip.edges[i]);
    const int next = adjacency[i].x == last ? adjacency[i].y : adjacency[i].x;
    last = i;
    i = next;
  }
  return true;
}

static void placement_remove(Vector<BMEdge *> &path, BMEdge *edge)
{
  Vector<BMEdge *> filtered;
  filtered.reserve(path.size());
  for (BMEdge *candidate : path) {
    if (candidate && candidate != edge) {
      filtered.append(candidate);
    }
    else if (!filtered.is_empty() && filtered.last()) {
      filtered.append(nullptr);
    }
  }
  if (!filtered.is_empty() && !filtered.last()) {
    filtered.remove_last();
  }
  path = std::move(filtered);
}

/* Only commit segments the user can see. An isolated green point is a candidate, not an
 * instruction to split a wire or an unrelated face left after Ctrl-click. */
static Vector<BMEdge *> placement_connected_path(const Span<BMEdge *> input)
{
  Vector<BMEdge *> connected;
  for (int64_t i = 0; i < input.size(); ++i) {
    if (input[i] && ((i && input[i - 1]) || (i + 1 < input.size() && input[i + 1]))) {
      if (i && !input[i - 1] && !connected.is_empty()) {
        connected.append(nullptr);
      }
      connected.append(input[i]);
    }
  }
  return connected;
}

static bool placement_change_path(RingSelOpData &data,
                                  wmOperator *op,
                                  Vector<BMEdge *> path,
                                  BMEdge *seed)
{
  if (!path.is_empty()) {
    seed = path.first();
  }
  scoped_ring::Ring candidate;
  if (!seed || placement_strip(data, data.placement_mesh, seed, path, candidate) !=
                   scoped_ring::Result::Ready)
  {
    return false;
  }
  /* Re-anchor the existing placement when Ctrl-click removes the first edge. */
  if (!data.placement.offset && seed != data.eed && !data.strip.factors.is_empty()) {
    const int64_t index = data.strip.edges.as_span().first_index_try(seed);
    if (index >= 0) {
      RNA_float_set(op->ptr, "axismeld_factor", data.strip.factors[index]);
    }
  }
  data.strip = std::move(candidate);
  data.path = std::move(path);
  data.eed = seed;
  data.placement_seed = BM_elem_index_get(seed);
  return true;
}

enum class PickResult { Selected, Miss, Keep };

static PickResult placement_pick(bContext *C,
                                  RingSelOpData &data,
                                  wmOperator *op,
                                  const wmEvent &event)
{
  view3d_operator_needs_gpu(C);
  ViewContext vc = em_setup_viewcontext(C);
  copy_v2_v2_int(vc.mval, event.mval);
  uint base = UINT_MAX;
  float dist = ED_view3d_select_dist_px();
  BMEdge *hit = EDBM_edge_find_nearest_ex(
      &vc, &dist, nullptr, false, false, nullptr, data.bases, &base);
  data.dragging = false;
  if (!hit) {
    return (event.modifier & KM_CTRL) ? PickResult::Keep : PickResult::Miss;
  }
  if (base != data.base_index) {
    return PickResult::Keep;
  }
  const bool remove = (event.modifier & KM_CTRL) != 0;
  const bool full = !remove && event.val == KM_DBL_CLICK;
  bool selected = data.strip.edges.contains(hit);
  if (data.placement.offset) {
    /* Offset picks its centerline. The actual subdivided edges in strip are perpendicular. */
    selected = false;
    for (const BMLoop *loop : data.strip.pairs) {
      if (loop->next->e == hit) {
        selected = true;
        break;
      }
    }
  }
  if (remove) {
    if (!selected) {
      return PickResult::Keep;
    }
    Vector<BMEdge *> path(data.path);
    if (path.is_empty()) {
      if (data.placement.offset) {
        if (scoped_ring::offset_path(data.placement_mesh,
                                     data.eed,
                                     data.scope ? &*data.scope : nullptr,
                                     path) != scoped_ring::Result::Ready)
        {
          return PickResult::Keep;
        }
      }
      else if (!placement_order(data.strip, hit, path)) {
        return PickResult::Keep;
      }
    }
    placement_remove(path, hit);
    if (path.is_empty()) {
      return PickResult::Miss;
    }
    return placement_change_path(data, op, std::move(path), nullptr) ? PickResult::Selected :
                                                                      PickResult::Keep;
  }

  if (full) {
    if (!placement_change_path(data, op, {}, hit)) {
      return PickResult::Keep;
    }
  }
  else if (!selected) {
    Vector<BMEdge *> next(data.path);
    const auto *mask = data.scope ? &*data.scope : nullptr;
    const bool extended = !next.is_empty() &&
                          (data.placement.offset ?
                               scoped_ring::extend_offset(data.placement_mesh, hit, mask, next) :
                               scoped_ring::extend_path(data.placement_mesh, hit, mask, next));
    if (!extended || !placement_change_path(data, op, std::move(next), nullptr)) {
      ED_area_status_text(CTX_wm_area(C),
                          data.placement.offset ? IFACE_("Pick another edge on the same loop") :
                                                  IFACE_("Pick an opposite edge or a neighboring corner"));
      return PickResult::Keep;
    }
  }
  data.dragging = true;
  data.drag_edge = hit;
  data.reposition = full && !data.placement.offset;
  copy_v2_v2_int(data.press_xy, event.xy);
  copy_v2_v2_int(data.press_mval, event.mval);
  return PickResult::Selected;
}

static wmOperatorStatus placement_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  auto &data = *static_cast<RingSelOpData *>(op->customdata);
  auto cancel = [&]() {
    ED_workspace_status_text(C, nullptr);
    ED_area_status_text(CTX_wm_area(C), nullptr);
    ringcut_cancel(C, op);
    return OPERATOR_CANCELLED;
  };
  if (event->type == WINDEACTIVATE ||
      (event->type == EVT_MODAL_MAP && event->val == WM_TOOL_DISCARD) || !placement_valid(C, data))
  {
    return cancel();
  }

  const bool manual = !data.placement.auto_complete;
  const bool press = ELEM(event->val, KM_PRESS, KM_DBL_CLICK);
  const bool release = event->type == LEFTMOUSE && event->val == KM_RELEASE;
  const bool move = ELEM(event->type, MOUSEMOVE, INBETWEEN_MOUSEMOVE);
  bool accept = (event->type == EVT_MODAL_MAP && event->val == WM_TOOL_CONFIRM) ||
                (ELEM(event->type, EVT_RETKEY, EVT_PADENTER) && press);
  if (manual && !data.complete_menu.active && !data.dragging &&
      (ELEM(event->type, WHEELUPMOUSE, WHEELDOWNMOUSE, NDOF_MOTION) ||
       ((event->modifier & KM_ALT) && ELEM(event->type, LEFTMOUSE, MIDDLEMOUSE, RIGHTMOUSE))))
  {
    return OPERATOR_PASS_THROUGH;
  }
  if (manual && (data.complete_menu.active || event->type == RIGHTMOUSE)) {
    const auto action = scoped_ring::complete_event(data.complete_menu, data.region, *event);
    if (action == scoped_ring::CompleteAction::Wait) {
      return OPERATOR_RUNNING_MODAL;
    }
    if (action == scoped_ring::CompleteAction::Cancel) {
      return cancel();
    }
    accept = true;
  }
  else if (press && ELEM(event->type, RIGHTMOUSE, EVT_ESCKEY)) {
    return cancel();
  }
  if (manual && press && event->type == EVT_BACKSPACEKEY) {
    if (data.path.is_empty()) {
      if (!placement_change_path(data, op, {data.eed}, data.eed)) {
        return cancel();
      }
    }
    else {
      Vector<BMEdge *> next(data.path);
      placement_remove(next, next.last());
      if (next.is_empty()) {
        return cancel();
      }
      if (!placement_change_path(data, op, std::move(next), nullptr)) {
        return OPERATOR_RUNNING_MODAL;
      }
    }
    data.dragging = false;
    if (!placement_preview(C, data, op, nullptr)) {
      return cancel();
    }
  }
  if (manual && event->type == LEFTMOUSE && press) {
    const auto result = placement_pick(C, data, op, *event);
    if (result == PickResult::Miss) {
      return cancel();
    }
    if (result == PickResult::Selected &&
        !placement_preview(C, data, op, data.dragging && data.reposition ? event->mval : nullptr))
    {
      return cancel();
    }
    return OPERATOR_RUNNING_MODAL;
  }
  if (data.dragging && (release || move)) {
    if (!data.reposition && WM_event_drag_test(event, data.press_xy)) {
      data.reposition = true;
    }
    if (data.reposition && !placement_preview(C, data, op, event->mval)) {
      return cancel();
    }
    if (release) {
      data.dragging = false;
      accept = !manual;
    }
  }
  if (!accept) {
    return OPERATOR_RUNNING_MODAL;
  }
  if (manual && data.strip.pairs.is_empty()) {
    ED_area_status_text(CTX_wm_area(C), IFACE_("Pick an end edge or double-click for the full ring"));
    return OPERATOR_RUNNING_MODAL;
  }
  if (manual && !data.path.is_empty()) {
    const Vector<BMEdge *> path = data.placement.offset ? data.path :
                                                         placement_connected_path(data.path);
    if (path.is_empty()) {
      return cancel();
    }
    if (!data.placement.offset && path.first() != data.eed && !data.strip.factors.is_empty()) {
      const int64_t index = data.strip.edges.as_span().first_index_try(path.first());
      if (index < 0) {
        return cancel();
      }
      RNA_float_set(op->ptr, "axismeld_factor", data.strip.factors[index]);
    }
    data.eed = path.first();
    RNA_string_set(op->ptr, "axismeld_path", placement_path_encode(path).c_str());
  }
  return loopcut_finish(&data, C, op);
}

static wmOperatorStatus loopcut_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  if (static_cast<const RingSelOpData *>(op->customdata)->placement.mode) {
    return placement_modal(C, op, event);
  }
  if (event->type == NDOF_MOTION) {
    return OPERATOR_PASS_THROUGH;
  }

  RingSelOpData *lcd = static_cast<RingSelOpData *>(op->customdata);
  float cuts = lcd->cuts;
  float smoothness = lcd->smoothness;
  bool show_cuts = false;
  const bool has_numinput = hasNumInput(&lcd->num);

  lcd->vc = em_setup_viewcontext(C);
  lcd->region = lcd->vc.region;

  view3d_operator_needs_gpu(C);

  if ((event->type == EVT_MODAL_MAP && event->val == WM_TOOL_DISCARD) ||
      !ringsel_scope_valid(lcd, false))
  {
    ED_region_tag_redraw(lcd->region);
    ED_workspace_status_text(C, nullptr);
    ED_area_status_text(CTX_wm_area(C), nullptr);
    ringcut_cancel(C, op);
    return OPERATOR_CANCELLED;
  }

  /* using the keyboard to input the number of cuts */
  /* Modal numinput active, try to handle numeric inputs first... */
  if (event->val == KM_PRESS && has_numinput && handleNumInput(C, &lcd->num, event)) {
    float values[2] = {cuts, smoothness};
    applyNumInput(&lcd->num, values);
    cuts = values[0];
    smoothness = values[1];
  }
  else {
    bool handled = false;
    switch (event->type) {
      case EVT_RETKEY:
      case EVT_PADENTER:
      case LEFTMOUSE: /* confirm */ /* XXX hardcoded */
        if (event->val == KM_PRESS) {
          return loopcut_finish(lcd, C, op);
        }

        ED_region_tag_redraw(lcd->region);
        handled = true;
        break;
      case RIGHTMOUSE: /* abort */ /* XXX hardcoded */
        ED_region_tag_redraw(lcd->region);
        ringsel_exit(C, op);
        ED_workspace_status_text(C, nullptr);
        ED_area_status_text(CTX_wm_area(C), nullptr);

        return OPERATOR_CANCELLED;
      case EVT_ESCKEY:
        if (event->val == KM_RELEASE) {
          /* cancel */
          ED_region_tag_redraw(lcd->region);
          ED_workspace_status_text(C, nullptr);
          ED_area_status_text(CTX_wm_area(C), nullptr);

          ringcut_cancel(C, op);
          return OPERATOR_CANCELLED;
        }

        ED_region_tag_redraw(lcd->region);
        handled = true;
        break;
      case MOUSEPAN:
        if ((event->modifier & KM_ALT) == 0) {
          cuts += 0.02f * (event->xy[1] - event->prev_xy[1]);
          if (cuts < 1 && lcd->cuts >= 1) {
            cuts = 1;
          }
        }
        else {
          smoothness += 0.002f * (event->xy[1] - event->prev_xy[1]);
        }
        handled = true;
        break;
      case EVT_PADPLUSKEY:
      case EVT_PAGEUPKEY:
      case WHEELUPMOUSE: /* change number of cuts */
        if (event->val == KM_RELEASE) {
          break;
        }
        if ((event->modifier & KM_ALT) == 0) {
          cuts += 1;
        }
        else {
          smoothness += 0.05f;
        }
        handled = true;
        break;
      case EVT_PADMINUS:
      case EVT_PAGEDOWNKEY:
      case WHEELDOWNMOUSE: /* change number of cuts */
        if (event->val == KM_RELEASE) {
          break;
        }
        if ((event->modifier & KM_ALT) == 0) {
          cuts = max_ff(cuts - 1, 1);
        }
        else {
          smoothness -= 0.05f;
        }
        handled = true;
        break;
      case MOUSEMOVE: {
/* mouse moved somewhere to select another loop */

/* This is normally disabled for all modal operators.
 * This is an exception since mouse movement doesn't relate to numeric input.
 *
 * If numeric input changes we'll need to add this back see: D2973 */
#if 0
        if (!has_numinput)
#endif
        {
          lcd->vc.mval[0] = event->mval[0];
          lcd->vc.mval[1] = event->mval[1];
          loopcut_mouse_move(lcd, int(lcd->cuts));

          ED_region_tag_redraw(lcd->region);
          handled = true;
        }
        break;
      }
      default: {
        break;
      }
    }

    /* Modal numinput inactive, try to handle numeric inputs last... */
    if (!handled && event->val == KM_PRESS && handleNumInput(C, &lcd->num, event)) {
      float values[2] = {cuts, smoothness};
      applyNumInput(&lcd->num, values);
      cuts = values[0];
      smoothness = values[1];
    }
  }

  if (cuts != lcd->cuts) {
    /* allow zero so you can backspace and type in a value
     * otherwise 1 as minimum would make more sense */
    lcd->cuts = clamp_f(cuts, 0, SUBD_CUTS_MAX);
    RNA_int_set(op->ptr, "number_cuts", int(lcd->cuts));
    ringsel_find_edge(lcd, int(lcd->cuts));
    show_cuts = true;
    ED_region_tag_redraw(lcd->region);
  }

  if (smoothness != lcd->smoothness) {
    lcd->smoothness = clamp_f(smoothness, -SUBD_SMOOTH_MAX, SUBD_SMOOTH_MAX);
    RNA_float_set(op->ptr, "smoothness", lcd->smoothness);
    show_cuts = true;
    ED_region_tag_redraw(lcd->region);
  }

  if (show_cuts) {
    Scene *sce = CTX_data_scene(C);
    char buf[UI_MAX_DRAW_STR];
    char str_rep[NUM_STR_REP_LEN * 2];
    if (hasNumInput(&lcd->num)) {
      outputNumInput(&lcd->num, str_rep, sce->unit);
    }
    else {
      BLI_snprintf_utf8(str_rep, NUM_STR_REP_LEN, "%d", int(lcd->cuts));
      BLI_snprintf_utf8(str_rep + NUM_STR_REP_LEN, NUM_STR_REP_LEN, "%.2f", smoothness);
    }
    SNPRINTF_UTF8(buf, IFACE_("Cuts: %s, Smoothness: %s"), str_rep, str_rep + NUM_STR_REP_LEN);
    ED_area_status_text(CTX_wm_area(C), buf);
  }

  /* keep going until the user confirms */
  return OPERATOR_RUNNING_MODAL;
}

/* Extra properties only for the AxisMeld tool settings. Standalone calls to the original
 * offset operator and its slide macro keep their existing behavior. */
void edbm_axismeld_offset_properties(wmOperatorType *ot)
{
  static const EnumPropertyItem position_items[] = {
      {1, "RELATIVE", 0, "Relative Distance", "Follow the same proportion along the edge ring"},
      {2, "EQUAL", 0, "Equal Distance", "Measure from the reference side in local mesh units"},
      {0, "SLIDE", 0, "Native Slide", "Offset the existing selection with native edge slide"},
      {0, nullptr, 0, nullptr, nullptr},
  };
  const auto setting = [](PropertyRNA *prop) {
    RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  };
  setting(RNA_def_enum(ot->srna, "axismeld_position", position_items, 1, "Maintain Position", ""));
  setting(RNA_def_float_factor(ot->srna,
                               "axismeld_offset_factor",
                               0.5f,
                               0.0001f,
                               0.9999f,
                               "Edge Offset",
                               "Offset on a click without dragging",
                               0.0001f,
                               0.9999f));
  setting(RNA_def_boolean(ot->srna, "axismeld_auto_complete", true, "Auto Complete", ""));
  setting(RNA_def_boolean(ot->srna, "axismeld_edge_flow", false, "Insert with Edge Flow", ""));
  setting(RNA_def_float_factor(ot->srna,
                               "axismeld_flow_strength",
                               1.0f,
                               0.0f,
                               1.0f,
                               "Adjust Edge Flow",
                               "Match the curvature of the surrounding quads",
                               0.0f,
                               1.0f));
  setting(RNA_def_boolean(
      ot->srna, "axismeld_set_cut_smoothing", false, "Set New Edge Smoothing", ""));
  PropertyRNA *angle = RNA_def_float(ot->srna,
                                     "axismeld_smoothing_angle",
                                     DEG2RADF(180.0f),
                                     0.0f,
                                     DEG2RADF(180.0f),
                                     "Smoothing Angle",
                                     "",
                                     0.0f,
                                     DEG2RADF(180.0f));
  RNA_def_property_subtype(angle, PROP_ANGLE);
  setting(angle);
}

static bool loopcut_property_poll(const bContext * /*C*/, wmOperator *op, const PropertyRNA *prop)
{
  const char *name = RNA_property_identifier(prop);
  const bool placed = RNA_boolean_get(op->ptr, "axismeld_place");
  if (placed && RNA_boolean_get(op->ptr, "axismeld_offset") &&
      STR_ELEM(name, "axismeld_flip", "number_cuts"))
  {
    return false;
  }
  if (STR_ELEM(name, "smoothness", "falloff")) {
    return !placed;
  }
  if (STR_ELEM(name, "axismeld_set_cut_smoothing", "axismeld_smoothing_angle")) {
    return placed && RNA_enum_get(op->ptr, "axismeld_position") != 0 &&
           (STREQ(name, "axismeld_set_cut_smoothing") ||
            RNA_boolean_get(op->ptr, "axismeld_set_cut_smoothing"));
  }
  if (STR_ELEM(name, "axismeld_factor", "axismeld_flip", "axismeld_flow_strength")) {
    const int mode = RNA_enum_get(op->ptr, "axismeld_position");
    if (!placed || mode == 3 || RNA_int_get(op->ptr, "number_cuts") != 1) {
      return false;
    }
    if (STREQ(name, "axismeld_flip")) {
      return mode == 2;
    }
    return !STREQ(name, "axismeld_flow_strength") ||
           RNA_boolean_get(op->ptr, "axismeld_edge_flow");
  }
  return true;
}

void MESH_OT_loopcut(wmOperatorType *ot)
{
  PropertyRNA *prop;

  /* description */
  ot->name = "Loop Cut";
  ot->idname = "MESH_OT_loopcut";
  ot->description = "Add a new loop between existing loops";

  /* callbacks */
  ot->invoke = ringcut_invoke;
  ot->exec = loopcut_exec;
  ot->modal = loopcut_modal;
  ot->cancel = ringcut_cancel;
  /* Note the #RegionView3D is needed for interactive use, the operator must check this. */
  ot->poll = ED_operator_editmesh;
  ot->poll_property = loopcut_property_poll;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* properties */
  prop = RNA_def_int(ot->srna, "number_cuts", 1, 1, 1000000, "Number of Cuts", "", 1, 100);
  /* avoid re-using last var because it can cause
   * _very_ high poly meshes and annoy users (or worse crash) */
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);

  prop = RNA_def_float(ot->srna,
                       "smoothness",
                       0.0f,
                       -1e3f,
                       1e3f,
                       "Smoothness",
                       "Smoothness factor",
                       -SUBD_SMOOTH_MAX,
                       SUBD_SMOOTH_MAX);
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);

  WM_operatortype_props_advanced_begin(ot);

  prop = RNA_def_property(ot->srna, "falloff", PROP_ENUM, PROP_NONE);
  RNA_def_property_enum_items(prop, rna_enum_proportional_falloff_curve_only_items);
  RNA_def_property_enum_default(prop, PROP_INVSQUARE);
  RNA_def_property_ui_text(prop, "Falloff", "Falloff type of the feather");
  RNA_def_property_translation_context(prop,
                                       BLT_I18NCONTEXT_ID_CURVE_LEGACY); /* Abusing id_curve :/ */

  static const EnumPropertyItem position_items[] = {
      {1, "RELATIVE", 0, "Relative Distance", "Follow the same proportion along the edge ring"},
      {2, "EQUAL", 0, "Equal Distance", "Measure from the reference side in local mesh units"},
      {3, "MULTIPLE", 0, "Multiple Edge Loops", "Space the loops evenly between the original edges"},
      {0, "SLIDE", 0, "Loop Cut and Slide", "Use the native loop cut followed by edge slide"},
      {0, nullptr, 0, nullptr, nullptr},
  };
  prop = RNA_def_boolean(ot->srna, "axismeld_place", false, "Place on Press", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_enum(ot->srna, "axismeld_position", position_items, 1, "Maintain Position", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna, "axismeld_offset", false, "Offset Edge Loop", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna, "axismeld_auto_complete", true, "Auto Complete", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_string(ot->srna, "axismeld_path", nullptr, 0, "Picked Edges", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna, "axismeld_flip", false, "Flip Reference Side", "");
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);
  prop = RNA_def_float_factor(ot->srna,
                              "axismeld_factor",
                              0.5f,
                              0.0001f,
                              0.9999f,
                              "Edge Position",
                              "Position from the first endpoint of the picked edge",
                              0.0001f,
                              0.9999f);
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna, "axismeld_edge_flow", false, "Insert with Edge Flow", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_float_factor(ot->srna,
                              "axismeld_flow_strength",
                              1.0f,
                              0.0f,
                              1.0f,
                              "Adjust Edge Flow",
                              "Match the curvature of the surrounding quads",
                              0.0f,
                              1.0f);
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);

  prop = RNA_def_boolean(ot->srna,
                         "axismeld_set_cut_smoothing",
                         false,
                         "Set New Edge Smoothing",
                         "Set sharpness only on newly inserted loop edges");
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);
  prop = RNA_def_float(ot->srna,
                       "axismeld_smoothing_angle",
                       DEG2RADF(180.0f),
                       0.0f,
                       DEG2RADF(180.0f),
                       "Smoothing Angle",
                       "Smooth new edges up to this face angle, with 0 degrees always sharp "
                       "and 180 degrees always smooth. Face shading stays unchanged",
                       0.0f,
                       DEG2RADF(180.0f));
  RNA_def_property_subtype(prop, PROP_ANGLE);
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);

  /* For redo only. */
  prop = RNA_def_int(ot->srna, "isolate_session", 0, 0, INT_MAX, "", "", 0, INT_MAX);
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_int(ot->srna, "object_index", -1, -1, INT_MAX, "Object Index", "", 0, INT_MAX);
  RNA_def_property_translation_context(prop, BLT_I18NCONTEXT_ID_MESH);
  RNA_def_property_flag(prop, PROP_HIDDEN);
  prop = RNA_def_int(ot->srna, "edge_index", -1, -1, INT_MAX, "Edge Index", "", 0, INT_MAX);
  RNA_def_property_flag(prop, PROP_HIDDEN);

#ifdef USE_LOOPSLIDE_HACK
  prop = RNA_def_boolean_array(ot->srna, "mesh_select_mode_init", 3, nullptr, "", "");
  RNA_def_property_flag(prop, PROP_HIDDEN);
#endif
}

}  // namespace blender
