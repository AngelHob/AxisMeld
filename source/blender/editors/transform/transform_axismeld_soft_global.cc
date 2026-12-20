/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edtransform
 *
 * Proportional tool drags may reach other static meshes without entering edit mode on them.
 * Never give a modal TransData a pointer into an unrelated mesh. The commit is all-or-none
 * and marks external IDs for the mesh undo type's existing pre-memfile path.
 */

#include <algorithm>
#include <cmath>
#include <memory>

#include "MEM_guardedalloc.h"

#include "BLI_math_matrix.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_map.hh"
#include "BLI_string.hh"
#include "BLI_utildefines.hh"
#include "BLI_vector.hh"

#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_view3d_types.h"

#include "BKE_attribute.hh"
#include "BKE_context.hh"
#include "BKE_global.hh"
#include "BKE_mesh.hh"
#include "BKE_object.hh"
#include "BKE_report.hh"

#include "BLT_translation.hh"
#include "DEG_depsgraph.hh"
#include "ED_transform.hh"
#include "ED_view3d.hh"
#include "WM_api.hh"
#include "WM_types.hh"

#include "transform.hh"
#include "transform_axismeld_soft_global.hh"
#include "transform_axismeld_soft_targets.hh"
#include "transform_convert.hh"

namespace blender::ed::transform {

namespace {

struct Point {
  int index;
  float distance;
  float3 position;
};

struct GlobalTarget {
  unsigned int object_uid;
  unsigned int mesh_uid;
  int verts_num;
  int edges_num;
  int faces_num;
  float4x4 matrix;
  Vector<Point> points;
  /* Allocate full transformation data only for vertices in the current radius. */
  Vector<TransData> data;
  Vector<float3> result;
  TransDataContainer tc{};

  void setup(const Object &ob, const Mesh &mesh, FunctionRef<float(const float3 &)> distance)
  {
    object_uid = ob.id.session_uid;
    mesh_uid = mesh.id.session_uid;
    verts_num = mesh.verts_num;
    edges_num = mesh.edges_num;
    faces_num = mesh.faces_num;
    matrix = ob.object_to_world();
    tc.use_local_mat = true;
    tc.axismeld_staged = true;
    copy_m4_m4(tc.mat, matrix.ptr());
    copy_m3_m4(tc.mat3, tc.mat);
    if (!invert_m4_m4(tc.imat, tc.mat) || !invert_m3_m3(tc.imat3, tc.mat3)) {
      return;
    }
    normalize_m3_m3(tc.mat3_unit, tc.mat3);
    const Span<float3> positions = mesh.vert_positions();
    const VArray<bool> hidden = *mesh.attributes().lookup_or_default<bool>(
        ".hide_vert", bke::AttrDomain::Point, false);
    for (const int i : positions.index_range()) {
      if (hidden[i] || !is_finite_v3(positions[i])) {
        continue;
      }
      const float3 world = math::transform_point(matrix, positions[i]);
      if (!is_finite_v3(world)) {
        continue;
      }
      const float d = distance(world);
      if (std::isfinite(d) && d >= 0.0f && d <= T_PROP_SIZE_MAX) {
        points.append({i, d, positions[i]});
      }
    }
    if (points.size() > 1) {
      std::sort(points.begin(), points.end(), [](const Point &a, const Point &b) {
        return a.distance == b.distance ? a.index < b.index : a.distance < b.distance;
      });
    }
  }

  void resize(TransInfo *t)
  {
    const auto stop = std::upper_bound(
        points.begin(), points.end(), t->prop_size, [](float radius, const Point &p) {
          return radius < p.distance;
        });
    const int count = int(stop - points.begin());
    data.resize(count);
    result.resize(count);
    tc.data = data.data();
    tc.data_len = count;
    for (int i = 0; i < count; i++) {
      const Point &p = points[i];
      TransData &td = data[i];
      td = {};
      td.loc = result[i];
      copy_v3_v3(td.iloc, p.position);
      copy_v3_v3(td.loc, td.iloc);
      copy_v3_v3(td.center, td.iloc);
      copy_m3_m3(td.mtx, tc.mat3);
      copy_m3_m3(td.smtx, tc.imat3);
      unit_m3(td.axismtx);
      td.dist = td.rdist = p.distance;
    }
    transdata_proportional_factors(t, &tc);
  }

  bool matches(const Object &ob) const
  {
    if (ob.id.session_uid != object_uid || id_cast<Mesh *>(ob.data)->id.session_uid != mesh_uid ||
        ob.object_to_world() != matrix)
    {
      return false;
    }
    const Mesh &mesh = *id_cast<Mesh *>(ob.data);
    if (mesh.verts_num != verts_num || mesh.edges_num != edges_num || mesh.faces_num != faces_num) {
      return false;
    }
    const Span<float3> positions = mesh.vert_positions();
    const VArray<bool> hidden = *mesh.attributes().lookup_or_default<bool>(
        ".hide_vert", bke::AttrDomain::Point, false);
    for (const int i : result.index_range()) {
      const Point &p = points[i];
      if (!is_finite_v3(result[i]) || hidden[p.index] || positions[p.index] != p.position) {
        return false;
      }
    }
    return true;
  }

  bool changed() const
  {
    for (const int i : result.index_range()) {
      if (result[i] != points[i].position) {
        return true;
      }
    }
    return false;
  }
};

}  // namespace

struct AxisMeldGlobalFalloff {
  unsigned int scene_uid;
  Vector<std::unique_ptr<GlobalTarget>> targets;
  float size = -1.0f;
  short falloff = -1;
  int applied_mode = -1;
};

bool axismeld_global_soft_supported(const bContext *C, const View3D *view)
{
  return C && view && view == CTX_wm_view3d(C) && !G.background &&
         STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") && ED_view3d_axismeld_maya_panel(C) &&
         CTX_data_mode_enum(C) == CTX_MODE_EDIT_MESH && axismeld_global_undo_ready(C);
}

static bool global_mode(const TransInfo *t)
{
  return ELEM(t->mode, TFM_TRANSLATION, TFM_ROTATION, TFM_RESIZE) &&
         (t->flag & T_PROP_EDIT) && !(t->flag & (T_PROP_CONNECTED | T_PROP_PROJECTED)) &&
         (t->flag & T_EDIT) && (t->flag & T_POINTS) && t->data_type == &TransConvertType_Mesh &&
         t->around != V3D_AROUND_LOCAL_ORIGINS;
}

void axismeld_global_begin(TransInfo *t, FunctionRef<float(const float3 &)> distance)
{
  if (!t->axismeld_global_soft_requested || t->axismeld_global_soft || !t->context ||
      !t->scene || !global_mode(t))
  {
    return;
  }
  const auto *view = static_cast<const View3D *>(t->view);
  if (!axismeld_global_soft_supported(t->context, view)) {
    /* Never leave only the edit mesh changed when the required undo path disappeared. */
    t->state = TRANS_CANCEL;
    BKE_report(t->reports, RPT_WARNING, IFACE_("Global falloff requires Global Undo"));
    return;
  }
  auto *state = MEM_new<AxisMeldGlobalFalloff>(__func__);
  state->scene_uid = t->scene->id.session_uid;
  t->axismeld_global_soft = state;
  for (const Object *ob : axismeld_soft_targets(t->context, view)) {
    auto target = std::make_unique<GlobalTarget>();
    target->setup(*ob, *id_cast<Mesh *>(ob->data), distance);
    if (!target->points.is_empty()) {
      state->targets.append(std::move(target));
    }
  }
}

void axismeld_global_apply(TransInfo *t, FunctionRef<void(TransDataContainer *)> apply)
{
  AxisMeldGlobalFalloff *state = t->axismeld_global_soft;
  if (!state) {
    return;
  }
  state->applied_mode = -1;
  if (!global_mode(t) || t->state == TRANS_CANCEL || !(t->prop_size > 0.0f)) {
    return;
  }
  const bool update = state->size != t->prop_size || state->falloff != t->prop_mode;
  for (const std::unique_ptr<GlobalTarget> &target : state->targets) {
    if (update) {
      target->resize(t);
    }
    TransDataContainer &tc = target->tc;
    if (!tc.data_len) {
      continue;
    }
    mul_v3_m4v3(tc.center_local, tc.imat, t->center_global);
    apply(&tc);
  }
  state->size = t->prop_size;
  state->falloff = t->prop_mode;
  state->applied_mode = int(t->mode);
}

void axismeld_global_foreach_preview(const TransInfo *t,
                                     FunctionRef<void(const TransDataContainer &)> visit)
{
  const AxisMeldGlobalFalloff *state = t->axismeld_global_soft;
  if (state && state->applied_mode == int(t->mode) && global_mode(t)) {
    for (const std::unique_ptr<GlobalTarget> &target : state->targets) {
      if (target->tc.data_len > 0) {
        visit(target->tc);
      }
    }
  }
}

static bool expired(TransInfo *t)
{
  BKE_report(t->reports,
             RPT_WARNING,
             BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh") ?
                 "全局衰减的目标或撤销环境已改变，本次变换已取消" :
                 "Global falloff targets or undo context changed. Transform cancelled");
  return false;
}

bool axismeld_global_commit(bContext *C, TransInfo *t)
{
  AxisMeldGlobalFalloff *state = t->axismeld_global_soft;
  if (!state || !global_mode(t) || state->applied_mode == -1) {
    return true;
  }
  const View3D *view = CTX_wm_view3d(C);
  if (view != t->view || !axismeld_global_soft_supported(C, view) ||
      !ED_view3d_axismeld_global_soft_active(view, t->scene) || t->scene != CTX_data_scene(C) ||
      state->scene_uid != t->scene->id.session_uid || CTX_data_view_layer(C) != t->view_layer ||
      state->applied_mode != int(t->mode) || state->size != t->prop_size ||
      state->falloff != t->prop_mode)
  {
    return expired(t);
  }

  Map<unsigned int, Object *> candidates;
  for (Object *ob : axismeld_soft_targets(C, view)) {
    candidates.add(ob->id.session_uid, ob);
  }
  Vector<std::pair<GlobalTarget *, Mesh *>> changed;
  for (const std::unique_ptr<GlobalTarget> &target : state->targets) {
    if (!target->changed()) {
      continue;
    }
    Object *ob = candidates.lookup_default(target->object_uid, nullptr);
    if (!ob || !target->matches(*ob)) {
      return expired(t);
    }
    changed.append({target.get(), id_cast<Mesh *>(ob->data)});
  }

  /* Everything that can invalidate the gesture has been checked. No calls into user code
   * or operators between the first and last writes. Each changed Mesh must be tagged,
   * otherwise ED_undo_push_op would have no reason to request PreMemFileChanges. */
  for (const auto &[target, mesh] : changed) {
    MutableSpan<float3> positions = mesh->vert_positions_for_write();
    for (const int i : target->result.index_range()) {
      positions[target->points[i].index] = target->result[i];
    }
    mesh->tag_positions_changed();
    DEG_id_tag_update(&mesh->id, ID_RECALC_GEOMETRY);
    WM_event_add_notifier(C, NC_GEOM | ND_DATA, mesh);
  }
  t->axismeld_global_soft_written = !changed.is_empty();
  return true;
}

void axismeld_global_free(TransInfo *t)
{
  MEM_SAFE_DELETE(t->axismeld_global_soft);
}

}  // namespace blender::ed::transform
