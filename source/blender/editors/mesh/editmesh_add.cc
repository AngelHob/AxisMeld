/* SPDX-FileCopyrightText: 2004 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <algorithm>
#include <cmath>
#include <algorithm>
#include <climits>
#include <cstdarg>
#include <optional>
#include <memory>

#include "MEM_guardedalloc.h"

#include "BLI_listbase_iterator.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_rect.hh"
#include "BLI_set.hh"
#include "BLI_vector.hh"
#include "BLI_sys_types.hh"

#include "BLT_translation.hh"

#include "BKE_attribute.hh"
#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_lib_id.hh"
#include "BKE_mesh.h"
#include "BKE_paint.hh"
#include "BKE_report.hh"
#include "BKE_screen.hh"

#include "DNA_collection_types.h"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_theme_types.h"
#include "DNA_userdef_types.h"
#include "DNA_windowmanager_types.h"
#include "DNA_view3d_types.h"

#include "DEG_depsgraph.hh"

#include "ED_axismeld_point_history.hh"
#include "ED_axismeld_snap_keys.hh"
#include "ED_mesh.hh"
#include "ED_object.hh"
#include "ED_screen.hh"
#include "ED_space_api.hh"
#include "ED_sculpt.hh"
#include "ED_transform_snap_object_context.hh"
#include "ED_view3d.hh"

#include "GEO_join_geometries.hh"

#include "GPU_immediate.hh"
#include "GPU_immediate_util.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"

#include "WM_api.hh"
#include "WM_event_types.hh"
#include "WM_keymap.hh"
#include "WM_tool_handoff.hh"
#include "WM_types.hh"

#include "mesh_intern.hh" /* own include */

namespace blender {

#define MESH_ADD_VERTS_MAXI 10000000

/* ********* add primitive operators ************* */

struct MakePrimitiveData {
  float mat[4][4];

  eContextObjectMode original_mode;
};

static Object *make_prim_init(bContext *C,
                              wmOperator *op,
                              const char *idname,
                              const float loc[3],
                              const float rot[3],
                              const float scale[3],
                              ushort local_view_bits,
                              MakePrimitiveData *r_creation_data)
{
  Main *bmain = CTX_data_main(C);
  Scene *scene = CTX_data_scene(C);
  Object *obedit;

  const enum eContextObjectMode original_mode = CTX_data_mode_enum(C);
  r_creation_data->original_mode = original_mode;

  switch (original_mode) {
    case CTX_MODE_SCULPT:
      obedit = CTX_data_active_object(C);
      ed::sculpt_paint::undo::geometry_begin(*scene, *obedit, op);
      break;
    case CTX_MODE_EDIT_MESH:
      obedit = CTX_data_edit_object(C);
      if (obedit->type != OB_MESH) {
        obedit = ed::object::add_type(C, OB_MESH, idname, loc, rot, false, local_view_bits);
        ed::object::editmode_enter_ex(bmain, scene, obedit, 0);
      }
      break;
    default:
      /* Permit adding objects in a variety of modes, even those which are not typically associated
       * with mesh-editing actions (e.g. Vertex & Texture Paint). This has been the case since 2.7x
       * and as a result, the operators are often used in user created scripts. */
      obedit = ed::object::add_type(C, OB_MESH, idname, loc, rot, false, local_view_bits);
      ed::object::editmode_enter_ex(bmain, scene, obedit, 0);
      break;
  }

  ed::object::new_primitive_matrix(C, obedit, loc, rot, scale, r_creation_data->mat);

  return obedit;
}

static BMesh *make_prim_init_sculpt()
{
  const BMAllocTemplate allocsize{.totvert = 0, .totedge = 0, .totloop = 0, .totface = 0};

  BMeshCreateParams bm_create_params{};
  bm_create_params.use_toolflags = true;
  BMesh *bm = BM_mesh_create(&allocsize, &bm_create_params);

  return bm;
}

static void make_prim_finish_sculpt_cancelled(BMesh *bm)
{
  BM_mesh_free(bm);
}

static void init_facesets(const Mesh *object_mesh, Mesh *primitive_mesh)
{
  bke::AttributeAccessor object_attributes = object_mesh->attributes();
  bke::AttributeReader<int> object_face_sets = object_attributes.lookup<int>(".sculpt_face_set");
  if (!object_face_sets) {
    return;
  }

  bke::MutableAttributeAccessor primitive_attributes = primitive_mesh->attributes_for_write();
  bke::SpanAttributeWriter<int> primitive_face_sets =
      primitive_attributes.lookup_or_add_for_write_span<int>(".sculpt_face_set",
                                                             bke::AttrDomain::Face);

  primitive_face_sets.span.fill(ed::sculpt_paint::face_set::find_next_available_id(*object_mesh));
  primitive_face_sets.finish();
}

static void make_prim_finish_sculpt(bContext *C, Object *ob, BMesh *bm)
{
  Mesh *object_mesh = id_cast<Mesh *>(ob->data);

  BMeshToMeshParams bm_to_mesh_params{};
  bm_to_mesh_params.calc_object_remap = false;
  Mesh *primitive_mesh = BKE_mesh_from_bmesh_nomain(bm, &bm_to_mesh_params, object_mesh);
  BM_mesh_free(bm);

  init_facesets(object_mesh, primitive_mesh);

  bke::GeometrySet joined = geometry::join_geometries(
      {bke::GeometrySet::from_mesh(object_mesh, bke::GeometryOwnershipType::ReadOnly),
       bke::GeometrySet::from_mesh(primitive_mesh, bke::GeometryOwnershipType::ReadOnly)},
      {});

  Mesh *result = joined.get_component_for_write<bke::MeshComponent>().release();

  BKE_id_free(CTX_data_main(C), primitive_mesh);
  BKE_mesh_nomain_to_mesh(result, object_mesh, ob);

  BKE_sculptsession_free_pbvh(*ob);
  DEG_id_tag_update(&ob->id, ID_RECALC_GEOMETRY);
  WM_event_add_notifier(C, NC_GEOM | ND_DATA, object_mesh);
}

static void make_prim_finish(bContext *C,
                             Object *obedit,
                             const MakePrimitiveData *creation_data,
                             int enter_editmode)
{
  if (creation_data->original_mode == CTX_MODE_SCULPT) {
    ed::sculpt_paint::undo::geometry_end(*obedit);
  }
  else {
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(obedit);
    EDBM_selectmode_flush_ex(bm, SCE_SELECT_VERTEX);
    /* TODO(@ideasman42): maintain UV sync for newly created data. */
    EDBM_uvselect_clear(bm);

    /* Only recalculate edit-mode tessellation if we are staying in edit-mode. */
    EDBMUpdate_Params params{};
    params.calc_looptris = creation_data->original_mode == CTX_MODE_EDIT_MESH || enter_editmode;
    params.calc_normals = false;
    params.is_destructive = true;
    EDBM_update(id_cast<Mesh *>(obedit->data), &params);

    if (!(creation_data->original_mode == CTX_MODE_EDIT_MESH || enter_editmode)) {
      ed::object::editmode_exit_ex(
          CTX_data_main(C), CTX_data_scene(C), obedit, ed::object::EM_FREEDATA);
    }
  }

  WM_event_add_notifier(C, NC_OBJECT | ND_DRAW, obedit);
}

/**
 * Shared dispatch for the primitive-add operators. The variadic arguments are the BMesh operator
 * format string and its arguments.
 *
 * In sculpt mode the geometry is built on a temporary BMesh and joined into the active mesh,
 * otherwise it's created in the edit-mesh and selected. Returns false on failure, in which case
 * the calling operator should return #OPERATOR_CANCELLED.
 */
static bool make_prim_from_bmo_args(bContext *C,
                                    wmOperator *op,
                                    Object *obedit,
                                    const MakePrimitiveData *creation_data,
                                    const bool calc_uvs,
                                    const char *fmt,
                                    ...)
{
  va_list list;
  va_start(list, fmt);

  bool ok;
  if (creation_data->original_mode == CTX_MODE_SCULPT) {
    BMesh *bm = make_prim_init_sculpt();
    ok = BMO_op_vcallf(bm, BMO_FLAG_DEFAULTS, fmt, list);
    if (ok) {
      make_prim_finish_sculpt(C, obedit, bm);
    }
    else {
      make_prim_finish_sculpt_cancelled(bm);
    }
  }
  else {
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(obedit);
    if (calc_uvs) {
      ED_mesh_uv_ensure(id_cast<Mesh *>(obedit->data), nullptr);
    }
    ok = EDBM_op_vcall_and_selectf(bm, op, "verts.out", false, fmt, list);
  }

  va_end(list);
  return ok;
}

static wmOperatorStatus add_primitive_plane_exec(bContext *C, wmOperator *op)
{
  MakePrimitiveData creation_data;
  Object *obedit;
  float loc[3], rot[3];
  bool enter_editmode;
  ushort local_view_bits;
  const bool calc_uvs = RNA_boolean_get(op->ptr, "calc_uvs");

  WM_operator_view3d_unit_defaults(C, op);
  ed::object::add_generic_get_opts(
      C, op, 'Z', loc, rot, nullptr, &enter_editmode, &local_view_bits, nullptr);
  /* The regular plane is square. Only the interactive placement supplies a rectangle. */
  float scale[3];
  const bool placed = RNA_boolean_get(op->ptr, "axismeld_placement");
  if (placed) {
    RNA_float_get_array(op->ptr, "scale", scale);
  }
  obedit = make_prim_init(C,
                          op,
                          CTX_DATA_(BLT_I18NCONTEXT_ID_MESH, "Plane"),
                          loc,
                          rot,
                          placed ? scale : nullptr,
                          local_view_bits,
                          &creation_data);

  if (!make_prim_from_bmo_args(C,
                               op,
                               obedit,
                               &creation_data,
                               calc_uvs,
                               "create_grid x_segments=%i y_segments=%i size=%f matrix=%m4 "
                               "calc_uvs=%b",
                               0,
                               0,
                               RNA_float_get(op->ptr, "size") / 2.0f,
                               creation_data.mat,
                               calc_uvs))
  {
    return OPERATOR_CANCELLED;
  }

  make_prim_finish(C, obedit, &creation_data, enter_editmode);

  return OPERATOR_FINISHED;
}

/* The menu event is not the first corner. Start Blender's polyline preview on
 * the first deliberate click and do not create any data before confirmation. */
static bool axismeld_polygon_poll(bContext *C)
{
  if (!ED_operator_objectmode_with_view3d_poll_msg(C) || !ED_operator_scene_editable(C)) {
    return false;
  }
  const View3D *view = CTX_wm_view3d(C);
  const Collection *collection = CTX_data_collection(C);
  const ARegion *region = CTX_wm_region(C);
  return view && region && region->regiontype == RGN_TYPE_WINDOW && CTX_wm_region_view3d(C) &&
         !view->localvd && !(view->object_type_exclude_viewport & (1 << OB_MESH)) &&
         collection && BKE_id_is_editable(CTX_data_main(C), &collection->id);
}

static bool axismeld_polygon_simple(const Span<int2> path)
{
  const int size = int(path.size());
  for (int i = 0; i < size; i++) {
    const int2 &a = path[i];
    const int2 &b = path[(i + 1) % size];
    const int2 &c = path[(i + 2) % size];
    /* Reject repeated points and straight or backtracking corners. */
    if (int64_t(b.x - a.x) * (c.y - a.y) == int64_t(b.y - a.y) * (c.x - a.x)) {
      return false;
    }
    for (int j = i + 2; j < size; j++) {
      if ((j + 1) % size != i &&
          isect_seg_seg_v2(float2(a), float2(b), float2(path[j]), float2(path[(j + 1) % size])) > 0)
      {
        return false;
      }
    }
  }
  return true;
}

enum class PolygonPlacement { View, XY, XZ, YZ, Surface };

using ed::transform::AxisMeldSnapKey;

struct PolygonHit {
  float3 world;
  float2 screen;
  unsigned int surface_uid;
  bool operator==(const PolygonHit &) const = default;
};
using PolygonSnap = std::optional<PolygonHit>;

static bool polygon_surface_hit(ed::transform::SnapObjectContext *snap,
                                Depsgraph *depsgraph,
                                const ARegion *region,
                                const View3D *view,
                                const float2 &mouse,
                                float3 &world,
                                const Object *&target)
{
  using namespace ed::transform;
  SnapObjectParams params{};
  params.snap_target_select = SCE_SNAP_TARGET_ALL;
  params.edit_mode_type = SNAP_GEOM_FINAL;
  params.occlusion_test = SNAP_OCCLUSION_AS_SEEM;
  const Object *hit = nullptr;
  if (!snap || !depsgraph ||
      snap_object_project_view3d_ex(snap,
                                    depsgraph,
                                    region,
                                    view,
                                    SCE_SNAP_TO_FACE,
                                    &params,
                                    nullptr,
                                    mouse,
                                    nullptr,
                                    nullptr,
                                    world,
                                    nullptr,
                                    nullptr,
                                    &hit,
                                    nullptr,
                                    nullptr) != SCE_SNAP_TO_FACE ||
      !hit || hit->type != OB_MESH || (target && target != hit))
  {
    return false;
  }
  target = hit;
  return true;
}

static bool polygon_plane_hit(const ARegion *region,
                              const PolygonPlacement placement,
                              const float3 &origin,
                              const float2 &mouse,
                              float3 &world)
{
  const int axis = placement == PolygonPlacement::XY ? 2 :
                   placement == PolygonPlacement::XZ ? 1 : 0;
  float plane[4] = {0.0f, 0.0f, 0.0f, -origin[axis]};
  plane[axis] = 1.0f;
  return ED_view3d_win_to_3d_on_plane(region, plane, mouse, true, world);
}

static bool axismeld_polygon_positions(bContext *C,
                                       const Span<int2> path,
                                       const float3 &origin,
                                       const PolygonPlacement placement,
                                       Vector<float3> &positions,
                                       const Span<PolygonSnap> hits)
{
  using namespace ed::transform;
  const View3D *view = CTX_wm_view3d(C);
  const ARegion *region = CTX_wm_region(C);
  const bool surface = placement == PolygonPlacement::Surface;
  Depsgraph *depsgraph = surface ? CTX_data_ensure_evaluated_depsgraph(C) : nullptr;
  std::unique_ptr<SnapObjectContext, decltype(&snap_object_context_destroy)> snap(
      surface ? snap_object_context_create() : nullptr, snap_object_context_destroy);
  const Object *target = nullptr;
  for (const int i : path.index_range()) {
    const int2 &pixel = path[i];
    const PolygonSnap hit = hits.is_empty() ? std::nullopt : hits[i];
    const float2 mouse = hit ? hit->screen : float2(pixel);
    float3 world;
    if (placement == PolygonPlacement::View) {
      if (hit) {
        world = hit->world;
      }
      else {
        ED_view3d_win_to_3d_int(view, region, origin, pixel, world);
      }
    }
    else if (surface) {
      if (!polygon_surface_hit(snap.get(), depsgraph, region, view, mouse, world, target) ||
          (hit && (hit->surface_uid != target->id.session_uid ||
                   len_v3v3(hit->world, world) >
                       1.0e-4f * std::max(1.0f, len_v3v3(hit->world, origin)))))
      {
        return false;
      }
      if (hit) {
        world = hit->world;
      }
    }
    else if (hit) {
      world = hit->world;
    }
    else if (!polygon_plane_hit(region, placement, origin, mouse, world)) {
      return false;
    }
    const float3 local = world - origin;
    if (!is_finite_v3(local) || positions.contains(local)) {
      return false;
    }
    if (hit || placement != PolygonPlacement::View) {
      float2 projected;
      if (ED_view3d_project_float_global(
              region, origin + local, projected,
              eV3DProjTest(V3D_PROJ_TEST_CLIP_NEAR | V3D_PROJ_TEST_CLIP_FAR)) != V3D_PROJ_RET_OK ||
          len_squared_v2v2(projected, float2(pixel)) > 1.0f)
      {
        return false;
      }
    }
    positions.append(local);
  }
  if (!hits.is_empty() || placement != PolygonPlacement::View) {
    const int count = int(positions.size());
    for (int i = 0; i < count; i++) {
      float3 normal;
      cross_tri_v3(normal, positions[i], positions[(i + 1) % count], positions[(i + 2) % count]);
      if (!is_finite_v3(normal) || !(len_squared_v3(normal) > 0.0f)) {
        return false;
      }
    }
  }
  return true;
}

enum class PolygonUV { None, Normalize, Unitize };

static constexpr int polygon_max_corners = 2048;

/* Build the projection from the original corners. A straight subdivision must not influence
 * the choice of axes or cause the original outline's flat-corner check to fail. */
static bool axismeld_polygon_normalize(const Span<float3> corners, Vector<float2> &flat)
{
  const int n = int(corners.size());
  const float3 origin = corners[0];
  float3 normal(0.0f);
  for (int i = 1; i + 1 < n; i++) {
    normal += math::cross(corners[i] - origin, corners[i + 1] - origin);
  }
  if (!is_finite_v3(normal) || !(normalize_v3(normal) > 0.0f)) {
    return false;
  }
  float3 y = math::cross(normal, corners[1] - origin);
  if (!is_finite_v3(y) || !(normalize_v3(y) > 0.0f)) {
    return false;
  }
  const float3 x = math::cross(y, normal);
  float2 lo(0.0f), hi(0.0f);
  for (const float3 &corner : corners) {
    const float3 d = corner - origin;
    const float2 uv(math::dot(d, x), math::dot(d, y));
    if (!is_finite_v2(uv)) {
      return false;
    }
    lo = math::min(lo, uv);
    hi = math::max(hi, uv);
    flat.append(uv);
  }
  const float extent = std::max(hi.x - lo.x, hi.y - lo.y);
  if (!(extent > 0.0f) || !std::isfinite(extent)) {
    return false;
  }
  for (float2 &uv : flat) {
    uv = (uv - lo) / extent;
  }
  /* Projecting non-planar surface hits can fold an otherwise simple screen outline. */
  for (int i = 0; i < n; i++) {
    const float2 &a = flat[i], &b = flat[(i + 1) % n], &c = flat[(i + 2) % n];
    if ((b.x - a.x) * (c.y - a.y) == (b.y - a.y) * (c.x - a.x)) {
      return false;
    }
    for (int j = i + 2; j < n; j++) {
      if ((j + 1) % n != i && isect_seg_seg_v2(a, b, flat[j], flat[(j + 1) % n]) > 0) {
        return false;
      }
    }
  }
  return true;
}

static void axismeld_polygon_unitize(const int count, Vector<float2> &uv)
{
  if (count == 3) {
    uv.append(float2(0, 0));
    uv.append(float2(1, 0));
    uv.append(float2(0.5f, std::sqrt(3.0f) * 0.5f));
    return;
  }
  const float2 square[4] = {{0, 0}, {1, 0}, {1, 1}, {0, 1}};
  for (int i = 0; i < 4; i++) {
    const int segments = (i + 1) * count / 4 - i * count / 4;
    for (int j = 0; j < segments; j++) {
      uv.append(math::interpolate(square[i], square[(i + 1) % 4], float(j) / segments));
    }
  }
}

static wmOperatorStatus polygon_execute(bContext *C, wmOperator *op, const Span<PolygonSnap> hits)
{
  if (!axismeld_polygon_poll(C)) {
    return OPERATOR_CANCELLED;
  }
  const ARegion *region = CTX_wm_region(C);
  const PolygonPlacement placement = PolygonPlacement(RNA_enum_get(op->ptr, "placement"));
  const float3 origin(CTX_data_scene(C)->cursor.location);
  float2 projected;
  if (placement == PolygonPlacement::View &&
      ED_view3d_project_float_global(region, origin, projected,
                                     eV3DProjTest(V3D_PROJ_TEST_CLIP_NEAR | V3D_PROJ_TEST_CLIP_FAR)) !=
      V3D_PROJ_RET_OK)
  {
    BKE_report(op->reports, RPT_WARNING, "Move the 3D cursor inside the view depth range");
    return OPERATOR_CANCELLED;
  }
  const int size = RNA_collection_length(op->ptr, "path");
  if (size < 3 || size > 512) {
    return OPERATOR_CANCELLED;
  }
  const int divisions = RNA_int_get(op->ptr, "divisions");
  const int count = size * divisions;
  if (count > polygon_max_corners) {
    BKE_report(op->reports, RPT_WARNING, "Reduce divisions or draw fewer corners (2048 maximum)");
    return OPERATOR_CANCELLED;
  }
  Vector<int2> path;
  RNA_BEGIN (op->ptr, item, "path") {
    float2 co;
    RNA_float_get_array(&item, "loc", co);
    /* Navigation can put an already committed corner outside the region. */
    const bool anchored = !hits.is_empty() && path.size() < hits.size() && hits[path.size()];
    if ((anchored || (co.x >= 0 && co.y >= 0 && co.x < region->winx && co.y < region->winy)) &&
        co.x >= SHRT_MIN && co.y >= SHRT_MIN && co.x <= SHRT_MAX && co.y <= SHRT_MAX)
    {
      path.append(int2(co));
    }
  }
  RNA_END;
  if (path.size() != size || !axismeld_polygon_simple(path)) {
    BKE_report(op->reports, RPT_WARNING, "Draw a simple outline without overlapping or flat corners");
    return OPERATOR_CANCELLED;
  }

  Vector<float3> positions;
  if ((!hits.is_empty() && hits.size() != size) ||
      !axismeld_polygon_positions(C, path, origin, placement, positions, hits))
  {
    BKE_report(op->reports,
               RPT_WARNING,
               placement == PolygonPlacement::Surface ?
                   "Place every corner on the same visible mesh without degenerate corners" :
                   "Choose a visible drawing plane and distinct corners");
    return OPERATOR_CANCELLED;
  }
  const bool reverse = RNA_boolean_get(op->ptr, "reverse");
  const PolygonUV uv_mode = PolygonUV(RNA_enum_get(op->ptr, "uv_mode"));
  Vector<float2> flat, uv;
  if (uv_mode == PolygonUV::Normalize && !axismeld_polygon_normalize(positions, flat)) {
    BKE_report(op->reports, RPT_WARNING, "Cannot normalize this outline. Choose Unitize or None");
    return OPERATOR_CANCELLED;
  }
  if (uv_mode == PolygonUV::Unitize) {
    axismeld_polygon_unitize(count, uv);
  }

  /* Subdivide the projected chords, including the closing edge. Never re-snap interior points. */
  Vector<float3> vertices;
  vertices.reserve(count);
  Set<float3> unique;
  for (int i = 0; i < size; i++) {
    const int next = (i + 1) % size;
    for (int j = 0; j < divisions; j++) {
      const float t = float(j) / divisions;
      const float3 co = j == 0 ? positions[i] :
                                 math::interpolate(positions[i], positions[next], t);
      if (divisions > 1 && (!is_finite_v3(co) || !unique.add(co))) {
        BKE_report(op->reports, RPT_WARNING, "Overlapping division points. Reduce divisions");
        return OPERATOR_CANCELLED;
      }
      vertices.append(co);
      if (uv_mode == PolygonUV::Normalize) {
        uv.append(math::interpolate(flat[i], flat[next], t));
      }
    }
  }

  Mesh *mesh = BKE_mesh_new_nomain(count, count, 1, count);
  mesh->vert_positions_for_write().copy_from(vertices);
  MutableSpan<int2> edges = mesh->edges_for_write();
  MutableSpan<int> corner_verts = mesh->corner_verts_for_write();
  MutableSpan<int> corner_edges = mesh->corner_edges_for_write();
  mesh->face_offsets_for_write()[0] = 0;
  mesh->face_offsets_for_write()[1] = count;
  for (int i = 0; i < count; i++) {
    edges[i] = {i, (i + 1) % count};
    corner_verts[i] = reverse ? (count - i) % count : i;
    corner_edges[i] = reverse ? count - 1 - i : i;
  }
  if (!uv.is_empty()) {
    bke::MutableAttributeAccessor attributes = mesh->attributes_for_write();
    bke::SpanAttributeWriter<float2> map = attributes.lookup_or_add_for_write_only_span<float2>(
        "UVMap", bke::AttrDomain::Corner);
    if (!map) {
      BKE_id_free(nullptr, mesh);
      BKE_report(op->reports, RPT_ERROR, "Cannot create the polygon UV map");
      return OPERATOR_CANCELLED;
    }
    for (int i = 0; i < count; i++) {
      map.span[i] = uv[corner_verts[i]];
    }
    map.finish();
    mesh->uv_maps_active_set("UVMap");
    mesh->uv_maps_default_set("UVMap");
  }
  const float3 rotation(0.0f);
  Object *ob = ed::object::add_type(
      C, OB_MESH, CTX_DATA_(BLT_I18NCONTEXT_ID_MESH, "Polygon"), origin, rotation, false, 0);
  Mesh *target = id_cast<Mesh *>(ob->data);
  BKE_mesh_nomain_to_mesh(mesh, target, ob);
  DEG_id_tag_update(&ob->id, ID_RECALC_GEOMETRY);
  WM_event_add_notifier(C, NC_GEOM | ND_DATA, target);
  return OPERATOR_FINISHED;
}

static wmOperatorStatus axismeld_polygon_exec(bContext *C, wmOperator *op)
{
  return polygon_execute(C, op, {});
}

static wmOperatorStatus axismeld_polygon_invoke(bContext *C, wmOperator *op, const wmEvent * /*event*/)
{
  WM_cursor_modal_set(CTX_wm_window(C), WM_CURSOR_CROSS);
  WM_modal_tool_handoff_set(
      WM_event_add_modal_handler(C, op), [](wmOperator *step, int /*action*/) {
        const auto *gesture = static_cast<const wmGesture *>(step->customdata);
        return gesture && gesture->points >= 3 ? wmToolHandoff::Confirm : wmToolHandoff::Discard;
      });
  return OPERATOR_RUNNING_MODAL;
}

/* All history belongs to the live WM gesture. Identity pointers are compared only. */
struct PolygonHistorySource {
  const ARegion *region;
  const View3D *view;
  const ViewLayer *layer;
  unsigned int scene_uid, collection_uid;
  float4x4 projection;
  float3 cursor;
  int placement, divisions, close_after;
  const Depsgraph *graph;
  uint64_t revision;

  bool operator==(const PolygonHistorySource &) const = default;
};

struct PolygonPointChange {
  int count;
  int index; /* -1 restores a removed endpoint. */
  int2 value;
  PolygonSnap hit;
};

struct PolygonPointHistory {
  std::optional<PolygonHistorySource> source;
  Vector<PolygonPointChange> moves, redo;

  void clear()
  {
    moves.clear();
    redo.clear();
    source.reset();
  }
};

/* The polyline may reallocate its points during navigation. Only keep the index. */
struct PolygonCornerDrag {
  PolygonPointHistory history;
  ViewOpsData *navigation = nullptr;
  std::optional<float4> plane;
  bool projected = true;
  bool right_pressed = false;
  int right_xy[2] = {};
  ed::transform::AxisMeldSnapKeys keys{};
  Vector<PolygonSnap> hits;
  PolygonSnap hover;
  PolygonSnap original_hit;
  ARegion *region = nullptr;
  ARegionType *region_type = nullptr;
  void *handle = nullptr;
  int active = -1;
  bool left_button = false;
  int index = -1;
  int press_xy[2];
  int2 original;
  bool moved = false;
};

static void polygon_navigation_end(bContext *C, PolygonCornerDrag &drag)
{
  if (drag.navigation) {
    ED_view3d_navigation_free(C, drag.navigation);
    drag.navigation = nullptr;
  }
}

static void axismeld_polygon_cancel(bContext *C, wmOperator *op)
{
  if (auto *gesture = static_cast<wmGesture *>(op->customdata)) {
    if (auto *drag = static_cast<PolygonCornerDrag *>(gesture->user_data.data)) {
      polygon_navigation_end(C, *drag);
    }
    WM_gesture_polyline_cancel(C, op);
  }
  WM_cursor_modal_restore(CTX_wm_window(C));
}

static void polygon_handle_draw(const bContext * /*C*/, ARegion *region, void *arg)
{
  const auto &gesture = *static_cast<const wmGesture *>(arg);
  const auto &drag = *static_cast<const PolygonCornerDrag *>(gesture.user_data.data);
  if (drag.region != region || (!drag.hover && drag.active < 0) || drag.active >= gesture.points ||
      !BLI_rcti_compare(&gesture.winrct, &region->winrct))
  {
    return;
  }
  const auto *xy = static_cast<const short (*)[2]>(gesture.customdata);
  const uint pos = GPU_vertformat_attr_add(
      immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  if (drag.hover) {
    const float2 p = drag.hover->screen;
    immUniformColor3ub(25, 25, 25);
    imm_draw_circle_fill_2d(pos, p.x, p.y, 6.0f * UI_SCALE_FAC, 16);
    immUniformColor3ub(80, 225, 255);
    imm_draw_circle_fill_2d(pos, p.x, p.y, 4.5f * UI_SCALE_FAC, 16);
  }
  for (int i = 0; drag.active >= 0 && i <= gesture.points; i++) {
    const bool active = i == gesture.points;
    if (!active && i == drag.active) {
      continue;
    }
    const auto &corner = xy[active ? drag.active : i];
    const float radius = (active ? 7.0f : 4.0f) * UI_SCALE_FAC;
    immUniformColor3ub(20, 20, 20);
    imm_draw_circle_fill_2d(pos, corner[0], corner[1], radius, 16);
    if (active) {
      immUniformColor3ub(255, 162, 32);
    }
    else {
      immUniformColor3ub(240, 240, 240);
    }
    imm_draw_circle_fill_2d(pos, corner[0], corner[1], radius - UI_SCALE_FAC, 16);
  }
  immUnbindProgram();
}

static PolygonCornerDrag *polygon_drag_ensure(wmGesture &gesture)
{
  if (!gesture.user_data.data) {
    gesture.user_data.data = MEM_new<PolygonCornerDrag>(__func__);
    static_cast<PolygonCornerDrag *>(gesture.user_data.data)->hits.resize(gesture.points);
    gesture.user_data.free_fn = [](void *data) {
      auto *drag = static_cast<PolygonCornerDrag *>(data);
      if (drag->handle) {
        ED_region_draw_cb_exit(drag->region_type, drag->handle);
      }
      MEM_delete(drag);
    };
  }
  return static_cast<PolygonCornerDrag *>(gesture.user_data.data);
}

static bool polygon_snap_key(PolygonCornerDrag &drag, const wmEvent &event)
{
  auto key = [](const int type, const int modifiers) {
    if (!(modifiers & (KM_ALT | KM_CTRL | KM_OSKEY))) {
      if (type == EVT_XKEY) {
        return AxisMeldSnapKey::Grid;
      }
      if (type == EVT_VKEY) {
        return AxisMeldSnapKey::Vertex;
      }
      if (type == EVT_CKEY && !(modifiers & KM_SHIFT)) {
        return AxisMeldSnapKey::Curve;
      }
    }
    return AxisMeldSnapKey::None;
  };
  if (event.type == WINDEACTIVATE) {
    drag.keys.size = 0;
    return false;
  }
  if (event.type != EVT_MODAL_MAP && event.val == KM_RELEASE) {
    return drag.keys.release(key(event.type, 0));
  }
  if (!drag.keys.size && (ISMOUSE_MOTION(event.type) || event.type == EVT_MODAL_MAP ||
                         event.type == MIDDLEMOUSE)) {
    drag.keys.press(key(event.keymodifier, event.modifier));
  }
  return event.val == KM_PRESS && !(event.flag & WM_EVENT_IS_REPEAT) &&
         drag.keys.press(key(event.type, event.modifier));
}

/* Capture the view plane before navigation. A free corner, like a snap hit, must
 * survive an orbit without ever being unprojected again from rounded pixels. */
static PolygonSnap polygon_corner(bContext *C,
                                  wmOperator *op,
                                  wmGesture &gesture,
                                  const int2 &pixel,
                                  const PolygonSnap &snap)
{
  auto &drag = *polygon_drag_ensure(gesture);
  const PolygonPlacement placement = PolygonPlacement(RNA_enum_get(op->ptr, "placement"));
  Scene *scene = CTX_data_scene(C);
  const float3 origin(scene->cursor.location);
  const ARegion *region = CTX_wm_region(C);
  const float2 mouse(pixel);
  const Object *target = nullptr;
  float3 world;
  if (placement == PolygonPlacement::View && !drag.plane) {
    float4 plane;
    plane_from_point_normal_v3(plane, origin, CTX_wm_region_view3d(C)->viewinv[2]);
    drag.plane = plane;
  }
  if (snap) {
    return snap;
  }
  if (placement == PolygonPlacement::Surface) {
    if (!polygon_surface_hit(ED_view3d_cursor_snap_context_ensure(scene),
                             CTX_data_ensure_evaluated_depsgraph(C),
                             region,
                             CTX_wm_view3d(C),
                             mouse,
                             world,
                             target))
    {
      return std::nullopt;
    }
  }
  else if (placement == PolygonPlacement::View ?
               !ED_view3d_win_to_3d_on_plane(region, *drag.plane, mouse, true, world) :
               !polygon_plane_hit(region, placement, origin, mouse, world))
  {
    return std::nullopt;
  }
  if (!is_finite_v3(world)) {
    return std::nullopt;
  }
  return PolygonHit{world, mouse, target ? target->id.session_uid : 0u};
}

static PolygonSnap polygon_snap(bContext *C, wmOperator *op, wmGesture &gesture, int2 &pixel)
{
  using namespace ed::transform;
  PolygonCornerDrag &drag = *polygon_drag_ensure(gesture);
  const AxisMeldSnapKey key = drag.keys.active();
  if (key == AxisMeldSnapKey::None || gesture.move) {
    return std::nullopt;
  }
  Scene *scene = CTX_data_scene(C);
  const View3D *view = CTX_wm_view3d(C);
  ARegion *region = CTX_wm_region(C);
  const PolygonPlacement placement = PolygonPlacement(RNA_enum_get(op->ptr, "placement"));
  const float3 origin(scene->cursor.location);
  const float2 mouse(pixel);
  float3 free_point;
  const Object *target = nullptr;
  Depsgraph *graph = nullptr;
  if (placement == PolygonPlacement::Surface) {
    graph = CTX_data_ensure_evaluated_depsgraph(C);
    if (!polygon_surface_hit(ED_view3d_cursor_snap_context_ensure(scene),
                             graph, region, view, mouse, free_point, target))
    {
      return std::nullopt;
    }
  }
  else if (placement == PolygonPlacement::View) {
    if (drag.plane) {
      if (!ED_view3d_win_to_3d_on_plane(region, *drag.plane, mouse, true, free_point)) {
        return std::nullopt;
      }
    }
    else {
      ED_view3d_win_to_3d_int(view, region, origin, pixel, free_point);
    }
  }
  else if (!polygon_plane_hit(region, placement, origin, mouse, free_point)) {
    return std::nullopt;
  }

  float3 world;
  float2 screen;
  if (!axismeld_snap_draw_point(C, key, mouse, free_point, world) ||
      ED_view3d_project_float_global(region, world, screen, V3D_PROJ_TEST_CLIP_DEFAULT) !=
          V3D_PROJ_RET_OK || !is_finite_v2(screen))
  {
    return std::nullopt;
  }
  /* Restrict the exact projected ray, never the rounded polyline vertex. */
  if (target) {
    if (!polygon_surface_hit(ED_view3d_cursor_snap_context_ensure(scene),
                             graph, region, view, screen, world, target))
    {
      return std::nullopt;
    }
  }
  else if (placement != PolygonPlacement::View &&
           !polygon_plane_hit(region, placement, origin, screen, world))
  {
    return std::nullopt;
  }
  const int2 rounded(math::round(screen));
  if (!is_finite_v3(world) || rounded.x < 0 || rounded.y < 0 || rounded.x >= region->winx ||
      rounded.y >= region->winy || rounded.x > SHRT_MAX || rounded.y > SHRT_MAX)
  {
    return std::nullopt;
  }
  pixel = rounded;
  if (!drag.handle && region->runtime->type) {
    drag.region = region;
    drag.region_type = region->runtime->type;
    drag.handle = ED_region_draw_cb_activate(
        drag.region_type, polygon_handle_draw, &gesture, REGION_DRAW_POST_PIXEL);
  }
  ED_region_tag_redraw(region);
  return PolygonHit{world, screen, target ? target->id.session_uid : 0u};
}

static bool polygon_reproject(const ARegion *region, PolygonSnap &hit, int2 &pixel)
{
  float2 screen;
  if (!hit ||
      ED_view3d_project_float_global(
          region,
          hit->world,
          screen,
          eV3DProjTest(V3D_PROJ_TEST_CLIP_NEAR | V3D_PROJ_TEST_CLIP_FAR)) != V3D_PROJ_RET_OK ||
      !is_finite_v2(screen) || fabsf(screen.x) > SHRT_MAX || fabsf(screen.y) > SHRT_MAX)
  {
    return false;
  }
  hit->screen = screen;
  pixel = int2(math::round(screen));
  return true;
}

static void polygon_update_projection(bContext *C, wmGesture &gesture, PolygonCornerDrag &drag)
{
  const ARegion *region = CTX_wm_region(C);
  auto *xy = static_cast<short (*)[2]>(gesture.customdata);
  drag.projected = true;
  for (const int i : drag.hits.index_range()) {
    int2 pixel;
    if (!polygon_reproject(region, drag.hits[i], pixel)) {
      drag.projected = false;
      continue;
    }
    xy[i][0] = short(pixel.x);
    xy[i][1] = short(pixel.y);
  }
  for (auto *stack : {&drag.history.moves, &drag.history.redo}) {
    for (PolygonPointChange &change : *stack) {
      if (!polygon_reproject(region, change.hit, change.value)) {
        stack->clear();
        break;
      }
    }
  }
  drag.hover.reset();
  CTX_wm_screen(C)->do_draw_gesture = true;
}

static PolygonPointHistory *polygon_history(bContext *C, wmOperator *op, wmGesture &gesture)
{
  if (!ED_view3d_axismeld_maya_panel(C) || !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026")) {
    if (auto *drag = static_cast<PolygonCornerDrag *>(gesture.user_data.data)) {
      drag->history.clear();
    }
    return nullptr;
  }

  PolygonPointHistory &history = polygon_drag_ensure(gesture)->history;
  const Scene *scene = CTX_data_scene(C);
  const int placement = RNA_enum_get(op->ptr, "placement");
  const Depsgraph *graph = placement == int(PolygonPlacement::Surface) ?
                               CTX_data_depsgraph_pointer(C) :
                               nullptr;
  const PolygonHistorySource source{CTX_wm_region(C),
                                    CTX_wm_view3d(C),
                                    CTX_data_view_layer(C),
                                    scene->id.session_uid,
                                    CTX_data_collection(C)->id.session_uid,
                                    float4x4(CTX_wm_region_view3d(C)->persmat),
                                    float3(scene->cursor.location),
                                    placement,
                                    RNA_int_get(op->ptr, "divisions"),
                                    RNA_int_get(op->ptr, "close_after"),
                                    graph,
                                    graph ? DEG_get_update_count(graph) : 0};
  if (history.source && (history.source->placement != source.placement ||
                         history.source->view != source.view ||
                         history.source->scene_uid != source.scene_uid ||
                         history.source->cursor != source.cursor))
  {
    auto *drag = polygon_drag_ensure(gesture);
    drag->plane.reset();
    drag->hits.fill(std::nullopt);
    drag->original_hit.reset();
  }
  else if (history.source && history.source->projection != source.projection) {
    polygon_update_projection(C, gesture, *polygon_drag_ensure(gesture));
    history.source->projection = source.projection;
  }
  if (!history.source || *history.source != source) {
    history.clear();
    history.source = source;
  }
  return &history;
}

/* This only replays points already accepted by the gesture. Never submit an artificial
 * click: the proximity of a restored corner to the first one must not close the outline. */
static void polygon_history_apply(bContext *C,
                                  wmGesture &gesture,
                                  PolygonPointHistory &history,
                                  const bool redo)
{
  Vector<PolygonPointChange> &stack = redo ? history.redo : history.moves;
  if (stack.is_empty()) {
    return;
  }
  const PolygonPointChange change = stack.last();
  const int index = change.index < 0 ? gesture.points : change.index;
  if (change.count != gesture.points || index >= gesture.points_alloc ||
      (change.index >= 0 && index >= gesture.points))
  {
    history.clear();
    return;
  }
  auto *xy = static_cast<short (*)[2]>(gesture.customdata);
  stack.remove_last();
  auto *drag = polygon_drag_ensure(gesture);
  if (change.index < 0) {
    gesture.points++;
    drag->hits.resize(gesture.points);
  }
  else {
    (redo ? history.moves : history.redo)
        .append(PolygonPointChange{
            gesture.points, index, int2(xy[index][0], xy[index][1]), drag->hits[index]});
  }
  xy[index][0] = short(change.value.x);
  xy[index][1] = short(change.value.y);
  drag->hits[index] = change.hit;
  if (drag->active >= 0) {
    drag->active = index;
  }
  const int end = drag->active >= 0 ? index : gesture.points - 1;
  gesture.mval = int2(xy[end][0], xy[end][1]);
  CTX_wm_screen(C)->do_draw_gesture = true;
  ED_region_tag_redraw(CTX_wm_region(C));
}

static void polygon_handle_toggle(bContext *C, wmGesture &gesture, const wmEvent &event)
{
  ARegion *region = CTX_wm_region(C);
  PolygonCornerDrag *drag = polygon_drag_ensure(gesture);
  if (drag->active >= 0) {
    ED_region_draw_cb_exit(drag->region_type, drag->handle);
    drag->handle = nullptr;
    drag->active = -1;
    if (BLI_rcti_isect_pt_v(&gesture.winrct, event.xy)) {
      gesture.mval = int2(event.xy[0] - gesture.winrct.xmin, event.xy[1] - gesture.winrct.ymin);
    }
  }
  else if (region->runtime->type && gesture.points > 0) {
    drag->region = region;
    drag->region_type = region->runtime->type;
    if (!drag->handle) {
      drag->handle = ED_region_draw_cb_activate(
          drag->region_type, polygon_handle_draw, &gesture, REGION_DRAW_POST_PIXEL);
    }
    if (drag->handle) {
      drag->active = gesture.points - 1;
      const auto *xy = static_cast<const short (*)[2]>(gesture.customdata);
      gesture.mval = int2(xy[drag->active][0], xy[drag->active][1]);
    }
  }
  ED_region_tag_redraw(region);
  CTX_wm_screen(C)->do_draw_gesture = true;
}

/* WM normalizes double clicks to PRESS before the modal callback. Only reinterpret
 * Blender's stock left double-click confirm, never a custom confirm shortcut. */
static bool polygon_stock_double_click(bContext *C, wmOperator *op, const wmEvent &event)
{
  if (event.type != EVT_MODAL_MAP || event.val != GESTURE_MODAL_CONFIRM ||
      event.prev_type != LEFTMOUSE || event.modifier || event.keymodifier != EVENT_NONE)
  {
    return false;
  }
  const wmKeyMap *map = WM_keymap_active(CTX_wm_manager(C), op->type->modalkeymap);
  if (!map) {
    return false;
  }
  bool stock = false;
  for (const wmKeyMapItem &item : map->items) {
    if (item.type == LEFTMOUSE && item.propvalue == GESTURE_MODAL_CONFIRM &&
        !(item.flag & KMI_INACTIVE))
    {
      if (item.val != KM_DBL_CLICK || item.id < 0 || (item.flag & KMI_USER_MODIFIED)) {
        return false;
      }
      stock = true;
    }
  }
  return stock;
}

static bool axismeld_polygon_adjust(bContext *C,
                                    wmOperator *op,
                                    wmGesture &gesture,
                                    const wmEvent &event,
                                    const bool undo_point)
{
  auto *drag = static_cast<PolygonCornerDrag *>(gesture.user_data.data);
  const bool middle = event.type == MIDDLEMOUSE;
  const bool inside = BLI_rcti_isect_pt_v(&gesture.winrct, event.xy);
  auto *xy = static_cast<short (*)[2]>(gesture.customdata);
  const bool editing = drag && drag->active >= 0;
  const bool toggle = ELEM(event.type, EVT_HOMEKEY, EVT_INSERTKEY) && event.val == KM_PRESS &&
                      !event.modifier && event.keymodifier == EVENT_NONE && !gesture.move &&
                      !(event.flag & WM_EVENT_IS_REPEAT);
  const bool deactivate = editing && event.type == WINDEACTIVATE;
  const bool select = editing && event.type == EVT_MODAL_MAP && event.val == GESTURE_MODAL_SELECT;
  const bool prefix = event.keymodifier != EVENT_NONE &&
                      !(drag && drag->keys.size &&
                        ELEM(event.keymodifier, EVT_XKEY, EVT_CKEY, EVT_VKEY));
  const bool left = editing && ((select && event.prev_type == LEFTMOUSE && event.prev_val == KM_PRESS) ||
                                polygon_stock_double_click(C, op, event));
  if (editing && (select || left) &&
      (!left || event.modifier || prefix || gesture.move || !inside))
  {
    return true;
  }
  if (!drag || drag->index < 0) {
    if (toggle || deactivate) {
      polygon_handle_toggle(C, gesture, event);
      return true;
    }
    if (editing && !gesture.move && ISMOUSE_MOTION(event.type)) {
      /* Do not preview another corner while picking an existing one. */
      return true;
    }
    if (!left && (!middle || event.val != KM_PRESS || event.modifier ||
                  prefix || gesture.move || !inside || gesture.points < 1))
    {
      return false;
    }
    drag = polygon_drag_ensure(gesture);
    const int2 mouse(event.xy[0] - gesture.winrct.xmin, event.xy[1] - gesture.winrct.ymin);
    drag->index = left ? -1 : gesture.points - 1;
    float best = 10.0f * UI_SCALE_FAC;
    best *= best;
    for (int i = gesture.points - 1; i >= 0; i--) {
      const float dx = float(mouse.x - xy[i][0]), dy = float(mouse.y - xy[i][1]);
      const float distance = dx * dx + dy * dy;
      if (distance < best) {
        drag->index = i;
        best = distance;
      }
    }
    if (drag->index < 0) {
      return true; /* An empty click in handle mode must not append or close. */
    }
    if (editing) {
      drag->active = drag->index;
      ED_region_tag_redraw(CTX_wm_region(C));
    }
    drag->left_button = left;
    drag->original_hit = drag->hits[drag->index];
    drag->original = int2(xy[drag->index][0], xy[drag->index][1]);
    drag->press_xy[0] = event.xy[0];
    drag->press_xy[1] = event.xy[1];
    drag->moved = false;
    return true;
  }

  const bool release = (drag->left_button ? event.type == LEFTMOUSE : middle) &&
                       event.val == KM_RELEASE;
  const bool interrupt = toggle || undo_point || ELEM(event.type, EVT_MODAL_MAP, WINDEACTIVATE) ||
                         (middle && event.val == KM_PRESS);
  if (!interrupt && !release && !ISMOUSE_MOTION(event.type)) {
    return false;
  }

  drag->moved |= !interrupt && WM_event_drag_test(&event, drag->press_xy);
  int2 point = drag->original;
  PolygonSnap hit = drag->original_hit;
  if (drag->moved && !interrupt && inside) {
    const int2 candidate = point + int2(event.xy[0] - drag->press_xy[0],
                                        event.xy[1] - drag->press_xy[1]);
    if (candidate.x >= 0 && candidate.y >= 0 && candidate.x <= SHRT_MAX &&
        candidate.y <= SHRT_MAX && candidate.x <= BLI_rcti_size_x(&gesture.winrct) &&
        candidate.y <= BLI_rcti_size_y(&gesture.winrct))
    {
      point = candidate;
      hit = polygon_snap(C, op, gesture, point);
      drag->hover = hit;
      if (release && gesture.draw_polyline_solid) {
        hit = polygon_corner(C, op, gesture, point, hit);
        if (!hit) {
          point = drag->original;
          hit = drag->original_hit;
        }
      }
    }
  }
  short *corner = xy[drag->index];
  corner[0] = short(point.x);
  corner[1] = short(point.y);
  if (release && point != drag->original) {
    Vector<int2> path;
    for (int i = 0; i < gesture.points; i++) {
      path.append(int2(xy[i][0], xy[i][1]));
    }
    if ((gesture.points == 2 && path[0] == path[1]) ||
        (gesture.points >= 3 && !axismeld_polygon_simple(path)))
    {
      corner[0] = short(drag->original.x);
      corner[1] = short(drag->original.y);
      BKE_report(op->reports,
                 RPT_WARNING,
                 "Draw a simple outline without overlapping or flat corners");
    }
  }
  if (release && point == int2(corner[0], corner[1]) &&
      (point != drag->original || hit != drag->original_hit))
  {
    if (PolygonPointHistory *history = polygon_history(C, op, gesture)) {
      history->redo.clear();
      history->moves.append(
          PolygonPointChange{gesture.points, drag->index, drag->original, drag->original_hit});
    }
    drag->hits[drag->index] = hit;
    if (drag->hover) {
      drag->hover.reset();
      ED_region_tag_redraw(CTX_wm_region(C));
    }
  }
  /* Keep the trailing preview on the last committed corner until ordinary motion resumes. */
  gesture.mval = int2(xy[gesture.points - 1][0], xy[gesture.points - 1][1]);
  if (!editing && !interrupt && gesture.points == 1) {
    /* A single moving corner needs a stationary endpoint for the preview. */
    gesture.mval = drag->original;
  }
  if (!editing && release && inside) {
    gesture.mval = int2(event.xy[0] - gesture.winrct.xmin, event.xy[1] - gesture.winrct.ymin);
  }
  CTX_wm_screen(C)->do_draw_gesture = true;
  if (release || interrupt) {
    drag->index = -1;
  }
  if (toggle || deactivate) {
    polygon_handle_toggle(C, gesture, event);
    return true;
  }
  if (editing) {
    ED_region_tag_redraw(CTX_wm_region(C));
  }
  return !interrupt || (editing && (select || left));
}

/* WM's generic submit frees the gesture before exec. Keep our world positions live
 * until validation succeeds so an invalid right-click can return to editing. */
static wmOperatorStatus polygon_submit(bContext *C,
                                       wmOperator *op,
                                       wmGesture &gesture,
                                       const wmEvent &event,
                                       const bool keep_invalid = false)
{
  auto *drag = static_cast<PolygonCornerDrag *>(gesture.user_data.data);
  if (drag && std::any_of(drag->hits.begin(), drag->hits.end(), [](const PolygonSnap &hit) {
        return hit.has_value();
      }))
  {
    const auto *xy = static_cast<const short (*)[2]>(gesture.customdata);
    RNA_collection_clear(op->ptr, "path");
    for (int i = 0; i < gesture.points; i++) {
      PointerRNA item;
      RNA_collection_add(op->ptr, "path", &item);
      RNA_float_set_array(&item, "loc", float2(xy[i][0], xy[i][1]));
    }
    const wmOperatorStatus result = polygon_execute(C, op, drag->hits);
    if (keep_invalid && (result & OPERATOR_CANCELLED)) {
      return OPERATOR_RUNNING_MODAL;
    }
    WM_gesture_polyline_cancel(C, op);
    return result;
  }
  wmEvent confirm = event;
  confirm.type = EVT_MODAL_MAP;
  confirm.val = GESTURE_MODAL_CONFIRM;
  const auto *xy = static_cast<const short (*)[2]>(gesture.customdata);
  gesture.mval = int2(xy[gesture.points - 1][0], xy[gesture.points - 1][1]);
  return WM_gesture_polyline_modal(C, op, &confirm);
}

static wmOperatorStatus axismeld_polygon_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  auto *gesture = static_cast<wmGesture *>(op->customdata);
  const ARegion *region = CTX_wm_region(C);
  int action = event->type == EVT_MODAL_MAP ? int(event->val) : int(GESTURE_MODAL_NOP);
  if (!axismeld_polygon_poll(C) ||
      (gesture && !BLI_rcti_compare(&gesture->winrct, &region->winrct)))
  {
    axismeld_polygon_cancel(C, op);
    return OPERATOR_CANCELLED;
  }
  const bool maya = ED_view3d_axismeld_maya_panel(C) && STREQ(U.keyconfigstr, "AxisMeld_Maya_2026");
  const bool inside = BLI_rcti_isect_pt_v(&region->winrct, event->xy);
  const int2 mouse(event->xy[0] - region->winrct.xmin, event->xy[1] - region->winrct.ymin);
  /* Gesture Polyline maps Alt-LMB to Select and both RMB events to Cancel.
   * Resolve navigation with the original button before processing those actions. */
  const int button = event->type == EVT_MODAL_MAP ? event->prev_type : event->type;
  const int value = event->type == EVT_MODAL_MAP ? event->prev_val : event->val;
  const bool right = maya && button == RIGHTMOUSE;
  if (action == GESTURE_MODAL_CANCEL && !right) {
    axismeld_polygon_cancel(C, op);
    return OPERATOR_CANCELLED;
  }
  if (maya && !gesture) {
    /* A dormant polyline can hold temporary keys and a marker before the first click. */
    gesture = WM_gesture_new(CTX_wm_window(C), region, event, WM_GESTURE_POLYLINE);
    op->customdata = gesture;
    gesture->points = 0;
  }
  auto *state = gesture ? static_cast<PolygonCornerDrag *>(gesture->user_data.data) : nullptr;
  if (state && state->hover && (ISMOUSE_MOTION(event->type) || event->type == WINDEACTIVATE ||
                                event->val == KM_PRESS || event->type == EVT_MODAL_MAP ||
                                event->val == KM_RELEASE))
  {
    state->hover.reset();
    ED_region_tag_redraw(CTX_wm_region(C));
  }
  if (maya) {
    state = polygon_drag_ensure(*gesture);
    gesture->draw_polyline_solid = true;
    polygon_history(C, op, *gesture);
    const bool alt_button = (event->modifier & KM_ALT) &&
                            ELEM(button, LEFTMOUSE, MIDDLEMOUSE, RIGHTMOUSE);
    if (event->type == WINDEACTIVATE) {
      state->right_pressed = false;
      polygon_navigation_end(C, *state);
    }
    const bool step = ISMOUSE_WHEEL(button) || ISMOUSE_GESTURE(button);
    if (state->navigation || (alt_button && value == KM_PRESS) || step) {
      state->right_pressed = false;
      const bool start = !state->navigation;
      if (start) {
        if (!inside || gesture->move || state->index >= 0) {
          return OPERATOR_RUNNING_MODAL;
        }
        state->navigation = ED_view3d_navigation_init(C, nullptr, true);
      }
      else if (event->type != EVT_MODAL_MAP && value == KM_RELEASE) {
        /* A temporary snap key may have been released during the orbit. */
        polygon_snap_key(*state, *event);
      }
      const bool handled = ED_view3d_navigation_do(C, state->navigation, event, nullptr);
      if (!handled || !(CTX_wm_region_view3d(C)->rflag & RV3D_NAVIGATING) || (start && step)) {
        polygon_navigation_end(C, *state);
      }
      polygon_history(C, op, *gesture);
      gesture->mval = mouse;
      return OPERATOR_RUNNING_MODAL;
    }
    if (state->right_pressed &&
        (event->modifier || (ISMOUSE_MOTION(event->type) &&
                             WM_event_drag_test(event, state->right_xy))))
    {
      state->right_pressed = false;
    }
    if (right) {
      const bool plain = inside && !event->modifier && event->keymodifier == EVENT_NONE &&
                         !gesture->move && state->index < 0 && state->projected;
      const bool confirm = plain && value == KM_RELEASE && state->right_pressed &&
                           !WM_event_drag_test(event, state->right_xy) && gesture->points >= 3;
      state->right_pressed = plain && value == KM_PRESS;
      if (state->right_pressed) {
        state->right_xy[0] = event->xy[0];
        state->right_xy[1] = event->xy[1];
      }
      if (!confirm) {
        return OPERATOR_RUNNING_MODAL;
      }
      action = GESTURE_MODAL_CONFIRM;
    }
    if (!state->projected) {
      /* Keep clipped points in world space until the user navigates back to them. */
      return OPERATOR_RUNNING_MODAL;
    }
    state->keys.fallback = ed::transform::axismeld_view_snap_target(C);
    const bool changed = polygon_snap_key(*state, *event);
    if ((changed || (!gesture->points && ISMOUSE_MOTION(event->type))) &&
        state->index < 0 && state->active < 0 && !gesture->move && inside)
    {
      gesture->mval = mouse;
      state->hover = polygon_snap(C, op, *gesture, gesture->mval);
      CTX_wm_screen(C)->do_draw_gesture = true;
    }
    if (changed && state->index >= 0 && state->moved) {
      wmEvent motion = *event;
      motion.type = MOUSEMOVE;
      axismeld_polygon_adjust(C, op, *gesture, motion, false);
    }
    if (changed) {
      return OPERATOR_RUNNING_MODAL;
    }
  }
  else if (state) {
    polygon_navigation_end(C, *state);
    gesture->draw_polyline_solid = false;
    state->keys = {};
    state->hits.fill(std::nullopt);
    state->original_hit.reset();
    state->history.clear();
  }

  /* Only raw presses reach this branch. Respect remapped Gesture Polyline actions.
   * Space-move needs its last point as a stable translation anchor until release. */
  const bool undo_point = event->val == KM_PRESS && event->keymodifier == EVENT_NONE &&
                          ((!event->modifier && ELEM(event->type, EVT_BACKSPACEKEY, EVT_DELKEY)) ||
                           (event->modifier == KM_CTRL && event->type == EVT_ZKEY));
  if (gesture && event->type != EVT_MODAL_MAP && event->val == KM_PRESS &&
      event->keymodifier == EVENT_NONE && !(event->flag & WM_EVENT_IS_REPEAT) &&
      ED_view3d_axismeld_maya_panel(C) && ed::axismeld_point_redo_event(C, event))
  {
    auto *drag = static_cast<PolygonCornerDrag *>(gesture->user_data.data);
    if (drag && drag->index < 0 && !gesture->move && !drag->history.redo.is_empty()) {
      if (PolygonPointHistory *history = polygon_history(C, op, *gesture)) {
        polygon_history_apply(C, *gesture, *history, true);
      }
    }
    return OPERATOR_RUNNING_MODAL;
  }
  if (gesture && gesture->points == 0) {
    /* A dormant gesture owns the redo stack but never enters WM's points[-1] paths. */
    if (action != GESTURE_MODAL_SELECT || !BLI_rcti_isect_pt_v(&region->winrct, event->xy)) {
      return OPERATOR_RUNNING_MODAL;
    }
    if (maya) {
      gesture->mval = mouse;
      state->history.clear();
      state->hits.clear();
      state->plane.reset();
      const PolygonSnap snap = polygon_snap(C, op, *gesture, gesture->mval);
      const PolygonSnap hit = polygon_corner(C, op, *gesture, gesture->mval, snap);
      if (!hit) {
        return OPERATOR_RUNNING_MODAL;
      }
      state->hits.append(hit);
      auto *xy = static_cast<short (*)[2]>(gesture->customdata);
      xy[0][0] = short(gesture->mval.x);
      xy[0][1] = short(gesture->mval.y);
      gesture->points = 1;
      CTX_wm_screen(C)->do_draw_gesture = true;
      return OPERATOR_RUNNING_MODAL;
    }
    WM_gesture_polyline_cancel(C, op);
    gesture = nullptr;
  }
  if (gesture && axismeld_polygon_adjust(C, op, *gesture, *event, undo_point)) {
    return OPERATOR_RUNNING_MODAL;
  }
  if (undo_point) {
    if (!gesture || gesture->move || (event->flag & WM_EVENT_IS_REPEAT)) {
      return OPERATOR_RUNNING_MODAL;
    }
    if (PolygonPointHistory *history = polygon_history(C, op, *gesture)) {
      if (!history->moves.is_empty() && history->moves.last().count == gesture->points) {
        if (event->type == EVT_ZKEY) {
          polygon_history_apply(C, *gesture, *history, false);
          return OPERATOR_RUNNING_MODAL;
        }
        /* Delete explicitly skips the last adjustment. Older moves may now refer
         * to a different prefix of the contour. */
        history->moves.clear();
      }
      const auto *xy = static_cast<const short (*)[2]>(gesture->customdata);
      const int last = gesture->points - 1;
      history->redo.append(
          PolygonPointChange{last, -1, int2(xy[last][0], xy[last][1]), state->hits[last]});
      state->hits.remove_last();
      if (last == 0) {
        const auto *drag = static_cast<const PolygonCornerDrag *>(gesture->user_data.data);
        if (drag->active >= 0) {
          polygon_handle_toggle(C, *gesture, *event);
        }
        gesture->points = 0;
        CTX_wm_screen(C)->do_draw_gesture = true;
        ED_region_tag_redraw(CTX_wm_region(C));
        return OPERATOR_RUNNING_MODAL;
      }
    }
    if (gesture->points <= 1) {
      /* Free the contour, not the operator. A new first click starts a fresh gesture. */
      WM_gesture_polyline_cancel(C, op);
    }
    else {
      gesture->points--;
      auto *drag = static_cast<PolygonCornerDrag *>(gesture->user_data.data);
      if (drag) {
        drag->hits.resize(gesture->points);
      }
      if (drag && drag->active >= 0) {
        const int last = gesture->points - 1;
        if (drag->active > last) {
          drag->active = last;
        }
        const auto *xy = static_cast<const short (*)[2]>(gesture->customdata);
        gesture->mval = int2(xy[last][0], xy[last][1]);
        ED_region_tag_redraw(CTX_wm_region(C));
      }
      CTX_wm_screen(C)->do_draw_gesture = true;
    }
    return OPERATOR_RUNNING_MODAL;
  }
  const int limit = RNA_int_get(op->ptr, "close_after");
  bool third_click = false;
  PolygonSnap candidate;
  if (action == GESTURE_MODAL_SELECT) {
    if (!BLI_rcti_isect_pt_v(&region->winrct, event->xy)) {
      return OPERATOR_RUNNING_MODAL;
    }
    if (!gesture) {
      op->customdata = WM_gesture_new(CTX_wm_window(C), region, event, WM_GESTURE_POLYLINE);
      CTX_wm_screen(C)->do_draw_gesture = true;
      return OPERATOR_RUNNING_MODAL;
    }
    const int capacity = std::min(512, polygon_max_corners / RNA_int_get(op->ptr, "divisions"));
    if (gesture->points >= capacity || gesture->points == gesture->points_alloc) {
      BKE_report(op->reports, RPT_WARNING, "Press Enter to finish the polygon");
      return OPERATOR_RUNNING_MODAL;
    }
    gesture->mval = mouse;
    if (maya) {
      const PolygonSnap snap = polygon_snap(C, op, *gesture, gesture->mval);
      candidate = polygon_corner(C, op, *gesture, gesture->mval, snap);
      if (!candidate) {
        return OPERATOR_RUNNING_MODAL;
      }
    }
    /* The generic close-on-click path expects a valid outline (at least three clicks). */
    if (gesture->points == 2) {
      auto *xy = static_cast<short (*)[2]>(gesture->customdata);
      if (gesture->mval != int2(xy[1][0], xy[1][1]) && gesture->mval != int2(xy[0][0], xy[0][1])) {
        xy[2][0] = short(gesture->mval.x);
        xy[2][1] = short(gesture->mval.y);
        gesture->points++;
        third_click = true;
        if (auto *drag = static_cast<PolygonCornerDrag *>(gesture->user_data.data)) {
          drag->history.redo.clear();
          drag->hits.append(candidate);
        }
        CTX_wm_screen(C)->do_draw_gesture = true;
      }
      if (!third_click || limit != 3) {
        return OPERATOR_RUNNING_MODAL;
      }
    }
  }
  if (!gesture) {
    return OPERATOR_RUNNING_MODAL;
  }
  if (action == GESTURE_MODAL_CONFIRM) {
    if (gesture->points < 3) {
      return OPERATOR_RUNNING_MODAL;
    }
    /* Enter confirms only committed corners, never the current hover position. */
    const auto *xy = static_cast<const short (*)[2]>(gesture->customdata);
    gesture->mval = int2(xy[gesture->points - 1][0], xy[gesture->points - 1][1]);
  }
  const int previous_count = gesture->points;
  const bool moving = gesture->move && ISMOUSE_MOTION(event->type);
  int2 first{};
  if (moving) {
    const auto *xy = static_cast<const short (*)[2]>(gesture->customdata);
    first = int2(xy[0][0], xy[0][1]);
  }
  bool close = false;
  if (maya && action == GESTURE_MODAL_SELECT && gesture->points >= 3 && !third_click) {
    const auto *xy = static_cast<const short (*)[2]>(gesture->customdata);
    const int last = gesture->points - 1;
    close = gesture->mval != int2(xy[last][0], xy[last][1]) &&
            len_v2v2(float2(gesture->mval), float2(xy[0][0], xy[0][1])) <
                wm::gesture::POLYLINE_CLICK_RADIUS * UI_SCALE_FAC;
  }
  wmOperatorStatus result = OPERATOR_RUNNING_MODAL;
  if (close || (maya && action == GESTURE_MODAL_CONFIRM)) {
    result = polygon_submit(C, op, *gesture, *event, right);
  }
  else if (!third_click) {
    result = WM_gesture_polyline_modal(C, op, event);
  }
  /* Closing on a click near the start may already have freed the gesture. */
  if ((result & OPERATOR_RUNNING_MODAL) && gesture->user_data.data) {
    auto &history = static_cast<PolygonCornerDrag *>(gesture->user_data.data)->history;
    if (previous_count != gesture->points) {
      history.redo.clear();
      state->hits.append(candidate);
    }
    if (maya && !moving && ISMOUSE_MOTION(event->type) && inside) {
      state->hover = polygon_snap(C, op, *gesture, gesture->mval);
    }
    if (moving) {
      const auto *xy = static_cast<const short (*)[2]>(gesture->customdata);
      if (first != int2(xy[0][0], xy[0][1])) {
        history.clear();
        for (const int i : state->hits.index_range()) {
          const int2 pixel(xy[i][0], xy[i][1]);
          state->hits[i] = maya ? polygon_corner(C, op, *gesture, pixel, std::nullopt) :
                                  std::nullopt;
        }
      }
    }
  }
  if ((result & OPERATOR_RUNNING_MODAL) && action == GESTURE_MODAL_SELECT && limit >= 3 &&
      gesture->points == limit)
  {
    result = polygon_submit(C, op, *gesture, *event);
  }
  if (!(result & OPERATOR_RUNNING_MODAL)) {
    WM_cursor_modal_restore(CTX_wm_window(C));
  }
  return result;
}

void MESH_OT_axismeld_create_polygon(wmOperatorType *ot)
{
  ot->name = "Create Polygon";
  ot->idname = "MESH_OT_axismeld_create_polygon";
  ot->description = "Click corners, Home or Insert to toggle left-drag corner editing, middle-drag "
                    "a nearby corner or drag elsewhere to adjust the last corner, Backspace/Delete "
                    "or Ctrl-Z to undo a corner, Enter to create, Esc to cancel";
  ot->poll = axismeld_polygon_poll;
  ot->invoke = axismeld_polygon_invoke;
  ot->modal = axismeld_polygon_modal;
  ot->exec = axismeld_polygon_exec;
  ot->cancel = axismeld_polygon_cancel;
  ot->flag = OPTYPE_UNDO | OPTYPE_BLOCKING | OPTYPE_INTERNAL;
  WM_operator_properties_gesture_polyline(ot);
  static const EnumPropertyItem placements[] = {
      {int(PolygonPlacement::View), "VIEW", 0, "View", "View plane through the 3D cursor"},
      {int(PolygonPlacement::XY), "XY", 0, "XY", "World XY plane through the 3D cursor"},
      {int(PolygonPlacement::XZ), "XZ", 0, "XZ", "World XZ plane through the 3D cursor"},
      {int(PolygonPlacement::YZ), "YZ", 0, "YZ", "World YZ plane through the 3D cursor"},
      {int(PolygonPlacement::Surface), "SURFACE", 0, "Mesh Surface", "Project corners on confirmation"},
      {0, nullptr, 0, nullptr, nullptr},
  };
  PropertyRNA *prop = RNA_def_enum(ot->srna, "placement", placements, 0, "Placement", "");
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna, "reverse", false, "Reverse Normal", "Reverse the face winding");
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);
  prop = RNA_def_int(
      ot->srna, "divisions", 1, 1, 64, "Divisions", "Equal segments per edge, up to 2048 corners", 1, 64);
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);
  static const EnumPropertyItem uv_modes[] = {
      {int(PolygonUV::None), "NONE", 0, "None", "Do not create a UV map"},
      {int(PolygonUV::Normalize), "NORMALIZE", 0, "Normalize", "Fit the projection with uniform scale"},
      {int(PolygonUV::Unitize), "UNITIZE", 0, "Unitize", "Map to a triangle or the unit square boundary"},
      {0, nullptr, 0, nullptr, nullptr},
  };
  prop = RNA_def_enum(ot->srna, "uv_mode", uv_modes, int(PolygonUV::None), "Texture Space", "");
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);
  prop = RNA_def_int(ot->srna, "close_after", 0, 0, 512, "Close After", "Zero disables automatic closure", 3, 512);
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);
}

void MESH_OT_primitive_plane_add(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Add Plane";
  ot->description = "Construct a filled planar mesh with 4 vertices";
  ot->idname = "MESH_OT_primitive_plane_add";

  /* API callbacks. */
  PropertyRNA *prop = RNA_def_boolean(
      ot->srna, "axismeld_placement", false, "Use Placement Dimensions", "");
  RNA_def_property_flag(prop, PropertyFlag(PROP_HIDDEN | PROP_SKIP_SAVE));

  ot->exec = add_primitive_plane_exec;
  ot->poll = ED_operator_scene_editable;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  ed::object::add_unit_props_size(ot);
  ed::object::add_mesh_props(ot);
  ed::object::add_generic_props(ot, true);
}

static wmOperatorStatus add_primitive_cube_exec(bContext *C, wmOperator *op)
{
  MakePrimitiveData creation_data;
  Object *obedit;
  float loc[3], rot[3], scale[3];
  bool enter_editmode;
  ushort local_view_bits;
  const bool calc_uvs = RNA_boolean_get(op->ptr, "calc_uvs");

  WM_operator_view3d_unit_defaults(C, op);
  ed::object::add_generic_get_opts(
      C, op, 'Z', loc, rot, scale, &enter_editmode, &local_view_bits, nullptr);
  obedit = make_prim_init(C,
                          op,
                          CTX_DATA_(BLT_I18NCONTEXT_ID_MESH, "Cube"),
                          loc,
                          rot,
                          scale,
                          local_view_bits,
                          &creation_data);

  if (!make_prim_from_bmo_args(C,
                               op,
                               obedit,
                               &creation_data,
                               calc_uvs,
                               "create_cube matrix=%m4 size=%f calc_uvs=%b",
                               creation_data.mat,
                               RNA_float_get(op->ptr, "size"),
                               calc_uvs))
  {
    return OPERATOR_CANCELLED;
  }

  /* BMESH_TODO make plane side this: M_SQRT2 - plane (diameter of 1.41 makes it unit size) */
  make_prim_finish(C, obedit, &creation_data, enter_editmode);

  return OPERATOR_FINISHED;
}

void MESH_OT_primitive_cube_add(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Add Cube";
  ot->description = "Construct a cube mesh that consists of six square faces";
  ot->idname = "MESH_OT_primitive_cube_add";

  /* API callbacks. */
  ot->exec = add_primitive_cube_exec;
  ot->poll = ED_operator_scene_editable;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  ed::object::add_unit_props_size(ot);
  ed::object::add_mesh_props(ot);
  ed::object::add_generic_props(ot, true);
}

static const EnumPropertyItem fill_type_items[] = {
    {0, "NOTHING", 0, "Nothing", "Don't fill at all"},
    {1, "NGON", 0, "N-Gon", "Use n-gons"},
    {2, "TRIFAN", 0, "Triangle Fan", "Use triangle fans"},
    {0, nullptr, 0, nullptr, nullptr},
};

static wmOperatorStatus add_primitive_circle_exec(bContext *C, wmOperator *op)
{
  MakePrimitiveData creation_data;
  Object *obedit;
  float loc[3], rot[3];
  bool enter_editmode;
  ushort local_view_bits;
  int cap_end, cap_tri;
  const bool calc_uvs = RNA_boolean_get(op->ptr, "calc_uvs");

  cap_end = RNA_enum_get(op->ptr, "fill_type");
  cap_tri = (cap_end == 2);

  WM_operator_view3d_unit_defaults(C, op);
  ed::object::add_generic_get_opts(
      C, op, 'Z', loc, rot, nullptr, &enter_editmode, &local_view_bits, nullptr);
  obedit = make_prim_init(C,
                          op,
                          CTX_DATA_(BLT_I18NCONTEXT_ID_MESH, "Circle"),
                          loc,
                          rot,
                          nullptr,
                          local_view_bits,
                          &creation_data);

  if (!make_prim_from_bmo_args(
          C,
          op,
          obedit,
          &creation_data,
          calc_uvs,
          "create_circle segments=%i radius=%f cap_ends=%b cap_tris=%b matrix=%m4 calc_uvs=%b",
          RNA_int_get(op->ptr, "vertices"),
          RNA_float_get(op->ptr, "radius"),
          cap_end,
          cap_tri,
          creation_data.mat,
          calc_uvs))
  {
    return OPERATOR_CANCELLED;
  }

  make_prim_finish(C, obedit, &creation_data, enter_editmode);

  return OPERATOR_FINISHED;
}

void MESH_OT_primitive_circle_add(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Add Circle";
  ot->description = "Construct a circle mesh";
  ot->idname = "MESH_OT_primitive_circle_add";

  /* API callbacks. */
  ot->exec = add_primitive_circle_exec;
  ot->poll = ED_operator_scene_editable;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  /* props */
  RNA_def_int(ot->srna, "vertices", 32, 3, MESH_ADD_VERTS_MAXI, "Vertices", "", 3, 500);
  ed::object::add_unit_props_radius(ot);
  RNA_def_enum(ot->srna, "fill_type", fill_type_items, 0, "Fill Type", "");

  ed::object::add_mesh_props(ot);
  ed::object::add_generic_props(ot, true);
}

static wmOperatorStatus add_primitive_cylinder_exec(bContext *C, wmOperator *op)
{
  MakePrimitiveData creation_data;
  Object *obedit;
  float loc[3], rot[3], scale[3];
  bool enter_editmode;
  ushort local_view_bits;
  const int end_fill_type = RNA_enum_get(op->ptr, "end_fill_type");
  const bool cap_end = (end_fill_type != 0);
  const bool cap_tri = (end_fill_type == 2);
  const bool calc_uvs = RNA_boolean_get(op->ptr, "calc_uvs");

  WM_operator_view3d_unit_defaults(C, op);
  ed::object::add_generic_get_opts(
      C, op, 'Z', loc, rot, scale, &enter_editmode, &local_view_bits, nullptr);
  obedit = make_prim_init(C,
                          op,
                          CTX_DATA_(BLT_I18NCONTEXT_ID_MESH, "Cylinder"),
                          loc,
                          rot,
                          scale,
                          local_view_bits,
                          &creation_data);

  if (!make_prim_from_bmo_args(C,
                               op,
                               obedit,
                               &creation_data,
                               calc_uvs,
                               "create_cone segments=%i radius1=%f radius2=%f cap_ends=%b "
                               "cap_tris=%b depth=%f matrix=%m4 calc_uvs=%b",
                               RNA_int_get(op->ptr, "vertices"),
                               RNA_float_get(op->ptr, "radius"),
                               RNA_float_get(op->ptr, "radius"),
                               cap_end,
                               cap_tri,
                               RNA_float_get(op->ptr, "depth"),
                               creation_data.mat,
                               calc_uvs))
  {
    return OPERATOR_CANCELLED;
  }

  make_prim_finish(C, obedit, &creation_data, enter_editmode);

  return OPERATOR_FINISHED;
}

void MESH_OT_primitive_cylinder_add(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Add Cylinder";
  ot->description = "Construct a cylinder mesh";
  ot->idname = "MESH_OT_primitive_cylinder_add";

  /* API callbacks. */
  ot->exec = add_primitive_cylinder_exec;
  ot->poll = ED_operator_scene_editable;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  /* props */
  RNA_def_int(ot->srna, "vertices", 32, 3, MESH_ADD_VERTS_MAXI, "Vertices", "", 3, 500);
  ed::object::add_unit_props_radius(ot);
  RNA_def_float_distance(
      ot->srna, "depth", 2.0f, 0.0, OBJECT_ADD_SIZE_MAXF, "Depth", "", 0.001, 100.00);
  RNA_def_enum(ot->srna, "end_fill_type", fill_type_items, 1, "Cap Fill Type", "");

  ed::object::add_mesh_props(ot);
  ed::object::add_generic_props(ot, true);
}

static wmOperatorStatus add_primitive_cone_exec(bContext *C, wmOperator *op)
{
  MakePrimitiveData creation_data;
  Object *obedit;
  float loc[3], rot[3], scale[3];
  bool enter_editmode;
  ushort local_view_bits;
  const int end_fill_type = RNA_enum_get(op->ptr, "end_fill_type");
  const bool cap_end = (end_fill_type != 0);
  const bool cap_tri = (end_fill_type == 2);
  const bool calc_uvs = RNA_boolean_get(op->ptr, "calc_uvs");

  WM_operator_view3d_unit_defaults(C, op);
  ed::object::add_generic_get_opts(
      C, op, 'Z', loc, rot, scale, &enter_editmode, &local_view_bits, nullptr);
  obedit = make_prim_init(C,
                          op,
                          CTX_DATA_(BLT_I18NCONTEXT_ID_MESH, "Cone"),
                          loc,
                          rot,
                          scale,
                          local_view_bits,
                          &creation_data);

  if (!make_prim_from_bmo_args(C,
                               op,
                               obedit,
                               &creation_data,
                               calc_uvs,
                               "create_cone segments=%i radius1=%f radius2=%f cap_ends=%b "
                               "cap_tris=%b depth=%f matrix=%m4 calc_uvs=%b",
                               RNA_int_get(op->ptr, "vertices"),
                               RNA_float_get(op->ptr, "radius1"),
                               RNA_float_get(op->ptr, "radius2"),
                               cap_end,
                               cap_tri,
                               RNA_float_get(op->ptr, "depth"),
                               creation_data.mat,
                               calc_uvs))
  {
    return OPERATOR_CANCELLED;
  }

  make_prim_finish(C, obedit, &creation_data, enter_editmode);

  return OPERATOR_FINISHED;
}

void MESH_OT_primitive_cone_add(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Add Cone";
  ot->description = "Construct a conic mesh";
  ot->idname = "MESH_OT_primitive_cone_add";

  /* API callbacks. */
  ot->exec = add_primitive_cone_exec;
  ot->poll = ED_operator_scene_editable;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  /* props */
  RNA_def_int(ot->srna, "vertices", 32, 3, MESH_ADD_VERTS_MAXI, "Vertices", "", 3, 500);
  RNA_def_float_distance(
      ot->srna, "radius1", 1.0f, 0.0, OBJECT_ADD_SIZE_MAXF, "Radius 1", "", 0.001, 100.00);
  RNA_def_float_distance(
      ot->srna, "radius2", 0.0f, 0.0, OBJECT_ADD_SIZE_MAXF, "Radius 2", "", 0.0, 100.00);
  RNA_def_float_distance(
      ot->srna, "depth", 2.0f, 0.0, OBJECT_ADD_SIZE_MAXF, "Depth", "", 0.001, 100.00);
  RNA_def_enum(ot->srna, "end_fill_type", fill_type_items, 1, "Base Fill Type", "");

  ed::object::add_mesh_props(ot);
  ed::object::add_generic_props(ot, true);
}

static wmOperatorStatus add_primitive_grid_exec(bContext *C, wmOperator *op)
{
  MakePrimitiveData creation_data;
  Object *obedit;
  float loc[3], rot[3];
  bool enter_editmode;
  ushort local_view_bits;
  const bool calc_uvs = RNA_boolean_get(op->ptr, "calc_uvs");

  WM_operator_view3d_unit_defaults(C, op);
  ed::object::add_generic_get_opts(
      C, op, 'Z', loc, rot, nullptr, &enter_editmode, &local_view_bits, nullptr);
  obedit = make_prim_init(C,
                          op,
                          CTX_DATA_(BLT_I18NCONTEXT_ID_MESH, "Grid"),
                          loc,
                          rot,
                          nullptr,
                          local_view_bits,
                          &creation_data);

  if (!make_prim_from_bmo_args(C,
                               op,
                               obedit,
                               &creation_data,
                               calc_uvs,
                               "create_grid x_segments=%i y_segments=%i size=%f matrix=%m4 "
                               "calc_uvs=%b",
                               RNA_int_get(op->ptr, "x_subdivisions"),
                               RNA_int_get(op->ptr, "y_subdivisions"),
                               RNA_float_get(op->ptr, "size") / 2.0f,
                               creation_data.mat,
                               calc_uvs))
  {
    return OPERATOR_CANCELLED;
  }

  make_prim_finish(C, obedit, &creation_data, enter_editmode);

  return OPERATOR_FINISHED;
}

void MESH_OT_primitive_grid_add(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Add Grid";
  ot->description = "Construct a subdivided plane mesh";
  ot->idname = "MESH_OT_primitive_grid_add";

  /* API callbacks. */
  ot->exec = add_primitive_grid_exec;
  ot->poll = ED_operator_scene_editable;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  /* props */
  /* Note that if you use MESH_ADD_VERTS_MAXI for both x and y at the same time
   * you will still reach impossible values (10^12 vertices or so...). */
  RNA_def_int(
      ot->srna, "x_subdivisions", 10, 1, MESH_ADD_VERTS_MAXI, "X Subdivisions", "", 1, 1000);
  RNA_def_int(
      ot->srna, "y_subdivisions", 10, 1, MESH_ADD_VERTS_MAXI, "Y Subdivisions", "", 1, 1000);

  ed::object::add_unit_props_size(ot);
  ed::object::add_mesh_props(ot);
  ed::object::add_generic_props(ot, true);
}

static wmOperatorStatus add_primitive_monkey_exec(bContext *C, wmOperator *op)
{
  MakePrimitiveData creation_data;
  Object *obedit;
  float loc[3], rot[3];
  float dia;
  bool enter_editmode;
  ushort local_view_bits;
  const bool calc_uvs = RNA_boolean_get(op->ptr, "calc_uvs");

  WM_operator_view3d_unit_defaults(C, op);
  ed::object::add_generic_get_opts(
      C, op, 'Y', loc, rot, nullptr, &enter_editmode, &local_view_bits, nullptr);

  obedit = make_prim_init(C,
                          op,
                          CTX_DATA_(BLT_I18NCONTEXT_ID_MESH, "Suzanne"),
                          loc,
                          rot,
                          nullptr,
                          local_view_bits,
                          &creation_data);
  dia = RNA_float_get(op->ptr, "size") / 2.0f;
  mul_mat3_m4_fl(creation_data.mat, dia);

  if (!make_prim_from_bmo_args(C,
                               op,
                               obedit,
                               &creation_data,
                               calc_uvs,
                               "create_monkey matrix=%m4 calc_uvs=%b",
                               creation_data.mat,
                               calc_uvs))
  {
    return OPERATOR_CANCELLED;
  }

  make_prim_finish(C, obedit, &creation_data, enter_editmode);

  return OPERATOR_FINISHED;
}

void MESH_OT_primitive_monkey_add(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Add Monkey";
  ot->description = "Construct a Suzanne mesh";
  ot->idname = "MESH_OT_primitive_monkey_add";

  /* API callbacks. */
  ot->exec = add_primitive_monkey_exec;
  ot->poll = ED_operator_scene_editable;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  /* props */
  ed::object::add_unit_props_size(ot);
  ed::object::add_mesh_props(ot);
  ed::object::add_generic_props(ot, true);
}

static const EnumPropertyItem quadsphere_method_items[] = {
    {QUADSPHERE_METHOD_EQUI_ANGULAR_EVEN_AREA,
     "EVEN_AREA",
     0,
     "Even Area",
     "Distribute the area evenly between faces"},
    {QUADSPHERE_METHOD_EQUI_ANGULAR,
     "EVEN_ANGLE",
     0,
     "Even Angle",
     "Distribute vertices at an even angle, spacing each axis as an exact circle"},
    {0, nullptr, 0, nullptr, nullptr},
};

static wmOperatorStatus add_primitive_quadsphere_exec(bContext *C, wmOperator *op)
{
  MakePrimitiveData creation_data;
  Object *obedit;
  float loc[3], rot[3], scale[3];
  bool enter_editmode;
  ushort local_view_bits;
  const bool calc_uvs = RNA_boolean_get(op->ptr, "calc_uvs");

  WM_operator_view3d_unit_defaults(C, op);
  ed::object::add_generic_get_opts(
      C, op, 'Z', loc, rot, scale, &enter_editmode, &local_view_bits, nullptr);
  obedit = make_prim_init(C,
                          op,
                          CTX_DATA_(BLT_I18NCONTEXT_ID_MESH, "Quadsphere"),
                          loc,
                          rot,
                          scale,
                          local_view_bits,
                          &creation_data);

  if (!make_prim_from_bmo_args(C,
                               op,
                               obedit,
                               &creation_data,
                               calc_uvs,
                               "create_quadsphere segments=%i method=%i "
                               "radius=%f matrix=%m4 calc_uvs=%b",
                               RNA_int_get(op->ptr, "segments"),
                               RNA_enum_get(op->ptr, "method"),
                               RNA_float_get(op->ptr, "radius"),
                               creation_data.mat,
                               calc_uvs))
  {
    return OPERATOR_CANCELLED;
  }

  make_prim_finish(C, obedit, &creation_data, enter_editmode);

  return OPERATOR_FINISHED;
}

void MESH_OT_primitive_quad_sphere_add(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Add Quad Sphere";
  ot->description =
      "Construct a spherical mesh from a subdivided cube, consisting entirely of four-sided faces";
  ot->idname = "MESH_OT_primitive_quad_sphere_add";
  /* API callbacks. */
  ot->exec = add_primitive_quadsphere_exec;
  ot->poll = ED_operator_scene_editable;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  /* props */
  RNA_def_int(ot->srna, "segments", 4, 1, 500, "Segments", "", 1, 200);
  RNA_def_enum(ot->srna,
               "method",
               quadsphere_method_items,
               QUADSPHERE_METHOD_EQUI_ANGULAR_EVEN_AREA,
               "Method",
               "Mapping from the cube onto the sphere");
  ed::object::add_unit_props_radius(ot);
  ed::object::add_mesh_props(ot);
  ed::object::add_generic_props(ot, true);
}

static wmOperatorStatus add_primitive_uvsphere_exec(bContext *C, wmOperator *op)
{
  MakePrimitiveData creation_data;
  Object *obedit;
  float loc[3], rot[3], scale[3];
  bool enter_editmode;
  ushort local_view_bits;
  const bool calc_uvs = RNA_boolean_get(op->ptr, "calc_uvs");

  WM_operator_view3d_unit_defaults(C, op);
  ed::object::add_generic_get_opts(
      C, op, 'Z', loc, rot, scale, &enter_editmode, &local_view_bits, nullptr);
  obedit = make_prim_init(C,
                          op,
                          CTX_DATA_(BLT_I18NCONTEXT_ID_MESH, "Sphere"),
                          loc,
                          rot,
                          scale,
                          local_view_bits,
                          &creation_data);

  if (!make_prim_from_bmo_args(
          C,
          op,
          obedit,
          &creation_data,
          calc_uvs,
          "create_uvsphere u_segments=%i v_segments=%i radius=%f matrix=%m4 calc_uvs=%b",
          RNA_int_get(op->ptr, "segments"),
          RNA_int_get(op->ptr, "ring_count"),
          RNA_float_get(op->ptr, "radius"),
          creation_data.mat,
          calc_uvs))
  {
    return OPERATOR_CANCELLED;
  }

  make_prim_finish(C, obedit, &creation_data, enter_editmode);

  return OPERATOR_FINISHED;
}

void MESH_OT_primitive_uv_sphere_add(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Add UV Sphere";
  ot->description =
      "Construct a spherical mesh with quad faces, except for triangle faces at the top and "
      "bottom";
  ot->idname = "MESH_OT_primitive_uv_sphere_add";

  /* API callbacks. */
  ot->exec = add_primitive_uvsphere_exec;
  ot->poll = ED_operator_scene_editable;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  /* props */
  RNA_def_int(ot->srna, "segments", 32, 3, MESH_ADD_VERTS_MAXI / 100, "Segments", "", 3, 500);
  RNA_def_int(ot->srna, "ring_count", 16, 3, MESH_ADD_VERTS_MAXI / 100, "Rings", "", 3, 500);

  ed::object::add_unit_props_radius(ot);
  ed::object::add_mesh_props(ot);
  ed::object::add_generic_props(ot, true);
}

static wmOperatorStatus add_primitive_icosphere_exec(bContext *C, wmOperator *op)
{
  MakePrimitiveData creation_data;
  Object *obedit;
  float loc[3], rot[3], scale[3];
  bool enter_editmode;
  ushort local_view_bits;
  const bool calc_uvs = RNA_boolean_get(op->ptr, "calc_uvs");

  WM_operator_view3d_unit_defaults(C, op);
  ed::object::add_generic_get_opts(
      C, op, 'Z', loc, rot, scale, &enter_editmode, &local_view_bits, nullptr);
  obedit = make_prim_init(C,
                          op,
                          CTX_DATA_(BLT_I18NCONTEXT_ID_MESH, "Icosphere"),
                          loc,
                          rot,
                          scale,
                          local_view_bits,
                          &creation_data);

  if (!make_prim_from_bmo_args(C,
                               op,
                               obedit,
                               &creation_data,
                               calc_uvs,
                               "create_icosphere subdivisions=%i radius=%f matrix=%m4 calc_uvs=%b",
                               RNA_int_get(op->ptr, "subdivisions"),
                               RNA_float_get(op->ptr, "radius"),
                               creation_data.mat,
                               calc_uvs))
  {
    return OPERATOR_CANCELLED;
  }

  make_prim_finish(C, obedit, &creation_data, enter_editmode);

  return OPERATOR_FINISHED;
}

void MESH_OT_primitive_ico_sphere_add(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Add Ico Sphere";
  ot->description = "Construct a spherical mesh that consists of equally sized triangles";
  ot->idname = "MESH_OT_primitive_ico_sphere_add";

  /* API callbacks. */
  ot->exec = add_primitive_icosphere_exec;
  ot->poll = ED_operator_scene_editable;

  /* flags */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;

  /* props */
  RNA_def_int(ot->srna, "subdivisions", 2, 1, 10, "Subdivisions", "", 1, 8);

  ed::object::add_unit_props_radius(ot);
  ed::object::add_mesh_props(ot);
  ed::object::add_generic_props(ot, true);
}

}  // namespace blender
