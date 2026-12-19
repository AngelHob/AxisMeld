/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <cfloat>
#include <cmath>
#include <vector>

#include "BLI_index_mask.hh"
#include "BLI_listbase_iterator.hh"
#include "BLI_map.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_vector.hh"

#include "BKE_collection.hh"
#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_main.hh"
#include "BKE_mesh.h"
#include "BKE_mesh.hh"
#include "BKE_object.hh"
#include "BKE_report.hh"

#include "DNA_collection_types.h"
#include "DNA_layer_types.h"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_view3d_types.h"

#include "DEG_depsgraph.hh"
#include "DEG_depsgraph_build.hh"
#include "ED_axismeld_isolate.hh"
#include "ED_screen.hh"
#include "RNA_access.hh"
#include "RNA_define.hh"
#include "RNA_types.hh"
#include "WM_api.hh"
#include "WM_types.hh"

#include "axismeld_uniform.hh"
#include "mesh_intern.hh"

namespace blender {
namespace {

namespace bridge = ::axismeld::pmp_bridge;

static bool writable_local(Main *bmain, const ID *id)
{
  return !ID_IS_LINKED(id) && !ID_IS_OVERRIDE_LIBRARY(id) && BKE_id_is_editable(bmain, id);
}

/* A rigid placement and positive uniform scale are representable on an unparented copy. */
static bool placement(const Object &source, float matrix[4][4])
{
  if (!source.parent && source.constraints.is_empty() && !source.rigidbody_object) {
    BKE_object_to_mat4(&source, matrix);
  }
  else {
    copy_m4_m4(matrix, source.object_to_world().ptr());
  }
  const float length = len_v3(matrix[0]);
  if (!(length > 1e-10f) || !std::isfinite(length) || !is_finite_v3(matrix[3])) {
    return false;
  }
  for (int i = 0; i < 3; i++) {
    if (!(source.scale[i] > 0.0f && source.dscale[i] > 0.0f) ||
        !is_finite_v3(matrix[i]) || std::abs(len_v3(matrix[i]) - length) > 1e-5f * length ||
        std::abs(dot_v3v3(matrix[i], matrix[(i + 1) % 3])) > 1e-5f * length * length)
    {
      return false;
    }
  }
  return !is_negative_m4(matrix);
}

static bool wire_copy_context(bContext *C, Object **other, const bool selected_faces = false)
{
  Main *bmain = CTX_data_main(C);
  Scene *scene = CTX_data_scene(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  const View3D *view = CTX_wm_view3d(C);
  if (!bmain || !scene || !layer ||
      !(selected_faces ? ED_operator_editmesh_view3d(C) : ED_operator_objectmode(C)) ||
      !writable_local(bmain, &scene->id) ||
      (view && (view->localvd || (view->flag & V3D_LOCAL_COLLECTIONS) ||
                (view->object_type_exclude_select & (1 << OB_MESH)))) ||
      !BKE_view_layer_synced_ensure(*bmain, scene, layer))
  {
    return false;
  }
  Base *base = BKE_view_layer_active_base_get(layer);
  Object *ob = CTX_data_active_object(C);
  if (!base || !ob || base->object != ob || ob->type != OB_MESH || !ob->data ||
      !(base->flag & BASE_SELECTED) || !(base->flag & BASE_SELECTABLE) ||
      !BKE_base_is_visible(view, base) || !writable_local(bmain, &ob->id) ||
      !writable_local(bmain, ob->data) || !ob->modifiers.is_empty() ||
      (BKE_editmesh_from_object(ob) != nullptr) != selected_faces)
  {
    return false;
  }
  const Mesh *mesh = id_cast<const Mesh *>(ob->data);
  float matrix[4][4];
  if (mesh->key || (!selected_faces && mesh->faces_num <= 0) || !placement(*ob, matrix)) {
    return false;
  }
  LayerCollection *lc = BKE_layer_collection_get_active(layer);
  if (!lc || !lc->collection || lc != CTX_data_layer_collection(C) ||
      lc->collection != CTX_data_collection(C) ||
      /* Layer synchronization only assigns visibility flags to children of the master. */
      (lc->collection != scene->master_collection &&
       !(lc->runtime_flag & LAYER_COLLECTION_VISIBLE_VIEW_LAYER)) ||
      !writable_local(bmain, &lc->collection->id) ||
      !BKE_collection_is_content_editable(lc->collection))
  {
    return false;
  }
  if (selected_faces) {
    const BMEditMesh *em = BKE_editmesh_from_object(ob);
    return view && !ed::mesh::isolate::active_session(view) && CTX_data_edit_object(C) == ob &&
           em->selectmode == SCE_SELECT_FACE && BKE_editmesh_bmesh_get(ob)->totfacesel > 0;
  }
  Vector<PointerRNA> selected;
  if (!CTX_data_selected_objects(C, &selected)) {
    return false;
  }
  if (!other) {
    return selected.size() == 1 && selected[0].data == ob;
  }
  if (selected.size() != 2 || (selected[0].data != ob && selected[1].data != ob)) {
    return false;
  }
  Object *cutter = static_cast<Object *>(selected[selected[0].data == ob ? 1 : 0].data);
  if (!cutter || cutter == ob || cutter->type != OB_MESH || !cutter->data ||
      !writable_local(bmain, &cutter->id) || !writable_local(bmain, cutter->data) ||
      !cutter->modifiers.is_empty() || BKE_editmesh_from_object(cutter) || !placement(*cutter, matrix))
  {
    return false;
  }
  Base *second = BKE_view_layer_base_find(layer, cutter);
  const Mesh *operand = id_cast<const Mesh *>(cutter->data);
  if (!second || !(second->flag & BASE_SELECTED) || !(second->flag & BASE_SELECTABLE) ||
      !BKE_base_is_visible(view, second) || operand->key || operand->faces_num <= 0)
  {
    return false;
  }
  *other = cutter;
  return true;
}

static bool uniform_copy_poll(bContext *C)
{
  return wire_copy_context(C, nullptr);
}

static bool selectable_path(const LayerCollection &lc, const LayerCollection *target)
{
  if ((lc.flag & (LAYER_COLLECTION_EXCLUDE | LAYER_COLLECTION_HIDE)) ||
      (lc.collection->flag & (COLLECTION_HIDE_SELECT | COLLECTION_HIDE_VIEWPORT)))
  {
    return false;
  }
  if (&lc == target) {
    return true;
  }
  for (const LayerCollection &child : lc.layer_collections) {
    if (selectable_path(child, target)) {
      return true;
    }
  }
  return false;
}

static bridge::Status rebuild(const Mesh &mesh,
                              const float length,
                              const int iterations,
                              std::vector<bridge::Point> &points,
                              std::vector<bridge::Triangle> &faces)
{
  /* Avoid computing the tessellation or loose-geometry masks for oversized input. */
  const int64_t count = int64_t(mesh.corners_num) - 2LL * mesh.faces_num;
  if (mesh.verts_num > 50000 || mesh.edges_num > 240000 || mesh.faces_num > 80000 ||
      mesh.corners_num > 240000 || count > 80000)
  {
    return bridge::Status::LimitExceeded;
  }
  if (count < 1 || !mesh.loose_verts().is_empty() || !mesh.loose_edges().is_empty()) {
    return bridge::Status::InvalidInput;
  }
  std::vector<bridge::Point> input;
  std::vector<bridge::Triangle> tris;
  input.reserve(mesh.verts_num);
  tris.reserve(count);
  for (const float3 &p : mesh.vert_positions()) {
    if (!is_finite_v3(p)) {
      return bridge::Status::InvalidInput;
    }
    input.push_back({p.x, p.y, p.z});
  }
  const Span<int> verts = mesh.corner_verts();
  for (const int3 &tri : mesh.corner_tris()) {
    tris.push_back({verts[tri.x], verts[tri.y], verts[tri.z]});
  }
  return bridge::remesh(input, tris, length, iterations, points, faces);
}

static Mesh *new_surface(const std::vector<bridge::Point> &points,
                         const std::vector<bridge::Triangle> &faces)
{
  const int count = int(faces.size());
  Mesh *mesh = BKE_mesh_new_nomain(int(points.size()), 0, count, 3 * count);
  MutableSpan<float3> positions = mesh->vert_positions_for_write();
  MutableSpan<int> offsets = mesh->face_offsets_for_write();
  MutableSpan<int> corners = mesh->corner_verts_for_write();
  for (const int i : positions.index_range()) {
    positions[i] = float3(points[i][0], points[i][1], points[i][2]);
  }
  for (int i = 0; i < count; i++) {
    offsets[i] = i * 3;
    for (int j = 0; j < 3; j++) {
      corners[i * 3 + j] = faces[i][j];
    }
  }
  offsets[count] = count * 3;
  bke::mesh_calc_edges(*mesh, false, false);
  return mesh;
}

static bool wire_copy_destination(bContext *C, wmOperator *op)
{
  Main *bmain = CTX_data_main(C);
  Scene *scene = CTX_data_scene(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  Collection *collection = CTX_data_collection(C);
  const LayerCollection *root = layer->layer_collections.first();
  if (!root || !selectable_path(*root, CTX_data_layer_collection(C))) {
    return false;
  }
  for (Scene &other : bmain->scenes) {
    if (&other != scene && BKE_collection_from_session_uid(&other, collection->id.session_uid)) {
      BKE_report(op->reports, RPT_WARNING, "The active collection is shared by multiple scenes");
      return false;
    }
  }

  return true;
}

static wmOperatorStatus publish_wire_copy(bContext *C,
                                          Mesh *geometry,
                                          float matrix[4][4],
                                          const char *name,
                                          const bool solid_display = false)
{
  Main *bmain = CTX_data_main(C);
  Scene *scene = CTX_data_scene(C);
  Collection *collection = CTX_data_collection(C);
  /* Unlike object.add, neither allocation deselects existing bases or changes the active base. */
  Mesh *target = BKE_mesh_add(bmain, name);
  Object *copy = BKE_object_add_only_object(bmain, OB_MESH, name);
  copy->data = &target->id;
  BKE_mesh_nomain_to_mesh(geometry, target, copy);
  BKE_object_apply_mat4(copy, matrix, false, false);
  copy->dt = solid_display ? OB_SOLID : OB_WIRE;
  copy->visibility_flag |= OB_HIDE_RENDER;

  /* The exact collection was checked above. Never substitute a writable parent. */
  if (!BKE_collection_object_add_notest(bmain, collection, copy)) {
    BKE_id_free(bmain, copy);
    BKE_id_free(bmain, target);
    return OPERATOR_CANCELLED;
  }
  DEG_relations_tag_update(bmain);
  DEG_id_tag_update(&copy->id, ID_RECALC_TRANSFORM | ID_RECALC_GEOMETRY);
  DEG_id_tag_update(&scene->id, ID_RECALC_BASE_FLAGS);
  WM_event_add_notifier(C, NC_SCENE | ND_LAYER_CONTENT, scene);
  return OPERATOR_FINISHED;
}

static bool split_edges_poll(bContext *C)
{
#ifdef WITH_GMP
  Object *other;
  return wire_copy_context(C, &other);
#else
  UNUSED_VARS(C);
  return false;
#endif
}

static wmOperatorStatus split_edges_exec(bContext *C, wmOperator *op)
{
  Object *secondary;
  if (!wire_copy_context(C, &secondary) || !wire_copy_destination(C, op)) {
    return OPERATOR_CANCELLED;
  }
  /* Swap roles only. Keep the actual active base and selection intact. */
  const bool reverse = RNA_boolean_get(op->ptr, "reverse");
  const Object *active = CTX_data_active_object(C);
  const Object *surface = reverse ? secondary : active;
  const Object *cutter = reverse ? active : secondary;
  float matrix[4][4], other_matrix[4][4], inverse[4][4], relative[4][4];
  if (!placement(*surface, matrix) || !placement(*cutter, other_matrix) ||
      !invert_m4_m4(inverse, matrix))
  {
    return OPERATOR_CANCELLED;
  }
  mul_m4_m4m4(relative, inverse, other_matrix);
  const auto mode = AxisMeldSurfaceCut(RNA_enum_get(op->ptr, "operation"));
  const char *name;
  switch (mode) {
    case AxisMeldSurfaceCut::Split:
      name = "Split Edges";
      break;
    case AxisMeldSurfaceCut::Slice:
      name = "Slice";
      break;
    case AxisMeldSurfaceCut::HolePunch:
      name = "Hole Punch";
      break;
    case AxisMeldSurfaceCut::CutOut:
      name = "Cut Out";
      break;
    default:
      return OPERATOR_CANCELLED;
  }
  Mesh *result = axismeld_split_edges_geometry(
      *id_cast<const Mesh *>(surface->data), *id_cast<const Mesh *>(cutter->data), relative, mode);
  if (!result) {
    if (mode == AxisMeldSurfaceCut::HolePunch || mode == AxisMeldSurfaceCut::CutOut) {
      BKE_report(op->reports,
                 RPT_WARNING,
                 "Use two closed single shells with a clean crossing and a convex outward cutter");
    }
    else {
      BKE_report(op->reports,
                 RPT_WARNING,
                 "Use two small closed triangle or planar quad meshes with a clean crossing");
    }
    return OPERATOR_CANCELLED;
  }
  return publish_wire_copy(C, result, matrix, name, RNA_boolean_get(op->ptr, "solid_display"));
}

static bool uniform_faces_poll(bContext *C)
{
  return wire_copy_context(C, nullptr, true);
}

/* PMP locks every edge touching the outer boundary. Give a single face or a narrow
 * strip a movable interior without moving or splitting any original edge. */
static void seed_interiors(std::vector<bridge::Point> &points,
                           std::vector<bridge::Triangle> &tris)
{
  const int size = int(tris.size());
  tris.reserve(size * 7);
  points.reserve(points.size() + size * 3);
  for (int i = 0; i < size; i++) {
    const bridge::Triangle outer = tris[i];
    const int start = int(points.size());
    for (const int v : outer) {
      bridge::Point p;
      for (int j = 0; j < 3; j++) {
        const double sum = double(points[outer[0]][j]) + points[outer[1]][j] + points[outer[2]][j];
        p[j] = float(0.5 * points[v][j] + sum / 6.0);
      }
      points.push_back(p);
    }
    for (int j = 0; j < 3; j++) {
      const int next = (j + 1) % 3;
      tris.push_back({outer[j], outer[next], start + next});
      tris.push_back({outer[j], start + next, start + j});
    }
    tris[i] = {start, start + 1, start + 2};
  }
}

static bridge::Status rebuild_selected(const BMesh *bm,
                                       const float length,
                                       const int iterations,
                                       std::vector<bridge::Point> &points,
                                       std::vector<bridge::Triangle> &faces)
{
  if (bm->totfacesel > 80000) {
    return bridge::Status::LimitExceeded;
  }
  std::vector<bridge::Point> input;
  std::vector<bridge::Triangle> tris;
  Map<const BMVert *, int> index;
  std::vector<char> border;
  BMIter iter;
  BMFace *face;
  BM_ITER_MESH (face, &iter, const_cast<BMesh *>(bm), BM_FACES_OF_MESH) {
    if (!BM_elem_flag_test(face, BM_ELEM_SELECT)) {
      continue;
    }
    if (BM_elem_flag_test(face, BM_ELEM_HIDDEN) || face->len < 3 ||
        !is_finite_v3(face->no) || is_zero_v3(face->no))
    {
      return bridge::Status::InvalidInput;
    }
    if (face->len > 256 || tris.size() + face->len - 2 > 80000) {
      return bridge::Status::LimitExceeded;
    }
    BMLoop *loops[256];
    uint indices[254][3];
    BM_face_calc_tessellation(face, false, loops, indices);
    for (int i = 0; i < face->len; i++) {
      const BMLoop *l = loops[i];
      if (BM_elem_flag_test(l->e, BM_ELEM_HIDDEN) || BM_elem_flag_test(l->v, BM_ELEM_HIDDEN) ||
          !is_finite_v3(l->v->co) || (!BM_edge_is_boundary(l->e) && !BM_edge_is_contiguous(l->e)))
      {
        return bridge::Status::InvalidInput;
      }
      const int id = index.lookup_or_add(l->v, int(input.size()));
      if (id == int(input.size())) {
        if (id >= 50000) {
          return bridge::Status::LimitExceeded;
        }
        input.push_back({l->v->co[0], l->v->co[1], l->v->co[2]});
        border.push_back(0);
      }
    }
    for (int i = 0; i < face->len; i++) {
      const BMLoop *l = loops[i];
      if (BM_edge_is_boundary(l->e) || !BM_elem_flag_test(l->radial_next->f, BM_ELEM_SELECT)) {
        border[index.lookup(l->v)] = border[index.lookup(l->next->v)] = 1;
      }
    }
    for (int i = 0; i < face->len - 2; i++) {
      tris.push_back({index.lookup(loops[indices[i][0]]->v),
                      index.lookup(loops[indices[i][1]]->v),
                      index.lookup(loops[indices[i][2]]->v)});
    }
  }

  bool movable_edge = false;
  for (const bridge::Triangle &tri : tris) {
    if (border[tri[0]] + border[tri[1]] + border[tri[2]] <= 1) {
      movable_edge = true;
      break;
    }
  }
  if (!movable_edge) {
    if (input.size() + 3 * tris.size() > 50000 || 7 * tris.size() > 80000) {
      return bridge::Status::LimitExceeded;
    }
    seed_interiors(input, tris);
  }
  return bridge::remesh(input, tris, length, iterations, points, faces);
}

static wmOperatorStatus uniform_copy_impl(bContext *C, wmOperator *op, const bool selected)
{
  if (!wire_copy_context(C, nullptr, selected)) {
    return OPERATOR_CANCELLED;
  }
  if (selected && BKE_view_layer_array_from_objects_in_edit_mode(
                      *CTX_data_main(C), CTX_data_scene(C), CTX_data_view_layer(C), nullptr)
                          .size() != 1)
  {
    BKE_report(op->reports, RPT_WARNING, "Edit only one mesh");
    return OPERATOR_CANCELLED;
  }
  const Object *source = CTX_data_active_object(C);
  const float length = RNA_float_get(op->ptr, "target_length");
  const int iterations = RNA_int_get(op->ptr, "iterations");
  float matrix[4][4];
  if (!placement(*source, matrix) || !(length > 0) || !std::isfinite(length) ||
      !wire_copy_destination(C, op))
  {
    return OPERATOR_CANCELLED;
  }

  std::vector<bridge::Point> points;
  std::vector<bridge::Triangle> faces;
  const bridge::Status status = selected ?
                                    rebuild_selected(BKE_editmesh_bmesh_get(source),
                                                     length, iterations, points, faces) :
                                    rebuild(*id_cast<const Mesh *>(source->data),
                                            length, iterations, points, faces);
  switch (status) {
    case bridge::Status::LimitExceeded:
      BKE_report(op->reports, RPT_WARNING, "Surface remesh limit exceeded");
      return OPERATOR_CANCELLED;
    case bridge::Status::InvalidInput:
      BKE_report(op->reports, RPT_WARNING, "Use one connected manifold surface with interior vertices");
      return OPERATOR_CANCELLED;
    case bridge::Status::InvalidResult:
      BKE_report(op->reports, RPT_WARNING, "Remeshed surface or boundary failed validation");
      return OPERATOR_CANCELLED;
    case bridge::Status::Failed:
      BKE_report(op->reports, RPT_WARNING, "Surface remesh failed");
      return OPERATOR_CANCELLED;
    case bridge::Status::Success:
      break;
  }

  return publish_wire_copy(C, new_surface(points, faces), matrix,
                           selected ? "Face Remesh" : "Surface Remesh");
}

static wmOperatorStatus uniform_copy_exec(bContext *C, wmOperator *op)
{
  return uniform_copy_impl(C, op, false);
}

static wmOperatorStatus uniform_faces_exec(bContext *C, wmOperator *op)
{
  return uniform_copy_impl(C, op, true);
}

}  // namespace

void MESH_OT_axismeld_split_edges_copy(wmOperatorType *ot)
{
  ot->name = "Split Edges on a Wire Copy";
  ot->description = "Insert intersection edges on an independent wire copy of the active mesh";
  ot->idname = "MESH_OT_axismeld_split_edges_copy";
  static const EnumPropertyItem operations[] = {
      {int(AxisMeldSurfaceCut::Split), "SPLIT", 0, "Split Edges", "Keep the surface connected"},
      {int(AxisMeldSurfaceCut::Slice), "SLICE", 0, "Slice", "Separate along the cut"},
      {int(AxisMeldSurfaceCut::HolePunch), "HOLE_PUNCH", 0, "Hole Punch", "Keep outside faces"},
      {int(AxisMeldSurfaceCut::CutOut), "CUT_OUT", 0, "Cut Out", "Keep inside faces"},
      {0, nullptr, 0, nullptr, nullptr},
  };
  PropertyRNA *prop = RNA_def_enum(
      ot->srna, "operation", operations, int(AxisMeldSurfaceCut::Split), "Operation", "");
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna,
                         "reverse",
                         false,
                         "Swap Surface and Cutter",
                         "Cut the other selected surface using the active mesh");
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna,
                         "solid_display",
                         false,
                         "Solid Copy",
                         "Use solid display on the copy. Hide the original manually if it overlaps");
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);
  ot->poll = split_edges_poll;
  ot->exec = split_edges_exec;
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO;
}

void MESH_OT_axismeld_uniform_copy(wmOperatorType *ot)
{
  ot->name = "Remesh Surface as Wire Copy";
  ot->description = "Create an independent wire mesh at the original transform";
  ot->idname = "MESH_OT_axismeld_uniform_copy";
  ot->poll = uniform_copy_poll;
  ot->exec = uniform_copy_exec;
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO;
  RNA_def_float_distance(ot->srna,
                         "target_length",
                         0.1f,
                         0.0f,
                         FLT_MAX,
                         "Target Edge Length",
                         "Positive length in local mesh coordinates",
                         0.0001f,
                         10.0f);
  RNA_def_int(ot->srna, "iterations", 3, 1, 5, "Iterations", "", 1, 5);
}

void MESH_OT_axismeld_uniform_faces_copy(wmOperatorType *ot)
{
  MESH_OT_axismeld_uniform_copy(ot);
  ot->name = "Remesh Selected Faces as Wire Copy";
  ot->description = "Rebuild one selected patch on a separate wire mesh with fixed boundaries";
  ot->idname = "MESH_OT_axismeld_uniform_faces_copy";
  ot->poll = uniform_faces_poll;
  ot->exec = uniform_faces_exec;
}

}  // namespace blender
