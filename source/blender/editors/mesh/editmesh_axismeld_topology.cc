/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <array>
#include <cmath>
#include <limits>
#include <optional>
#include <string>
#include <variant>

#include "BLI_array.hh"
#include "BLI_listbase.hh"
#include "BLI_map.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_string.hh"

#include "DNA_anim_types.h"
#include "DNA_key_types.h"
#include "DNA_mesh_types.h"
#include "DNA_meshdata_types.h"
#include "DNA_object_types.h"

#include "ANIM_action.hh"

#include "BKE_anim_data.hh"
#include "BKE_context.hh"
#include "BKE_customdata.hh"
#include "BKE_deform.hh"
#include "BKE_editmesh.hh"
#include "BKE_key.hh"
#include "BKE_layer.hh"
#include "BKE_library.hh"
#include "BKE_mesh_types.hh"
#include "BKE_nla.hh"
#include "BKE_report.hh"

#include "ED_screen.hh"
#include "RNA_access.hh"
#include "RNA_define.hh"
#include "RNA_path.hh"
#include "WM_types.hh"

#include "bmesh.hh"
#include "intern/bmesh_shape_key_index.hh"

#include "editmesh_axismeld_topology.hh"
#include "mesh_intern.hh"

namespace blender::ed::mesh::axismeld {

std::string point_edit_target(const Object &ob, const BMesh &bm)
{
  const Mesh &mesh = *id_cast<const Mesh *>(ob.data);
  std::string target = std::to_string(ob.id.session_uid) + "/" +
                       std::to_string(mesh.id.session_uid) + "/" + std::to_string(bm.totvert) +
                       "/" + std::to_string(bm.totedge) + "/" + std::to_string(bm.totface);
  if (const Key *key = mesh.key) {
    const auto *active = static_cast<const KeyBlock *>(BLI_findlink(&key->block, bm.shapenr - 1));
    target += "/key/" + std::to_string(key->id.session_uid) + "/" + std::to_string(bm.shapenr) +
              "/" + std::to_string(active ? active->uid : 0);
  }
  return target;
}

static bool same_layers(const CustomData &source, const CustomData &target)
{
  /* Python wrappers belong to individual elements and never survive a topology edit. */
  int j = 0;
  for (int i = 0; i < source.totlayer; i++) {
    const CustomDataLayer &src = source.layers[i];
    if (src.type == CD_BM_ELEM_PYPTR) {
      continue;
    }
    while (j < target.totlayer && target.layers[j].type == CD_BM_ELEM_PYPTR) {
      j++;
    }
    if (j == target.totlayer) {
      return false;
    }
    const CustomDataLayer &dst = target.layers[j++];
    if (src.type != dst.type || src.flag != dst.flag || src.uid != dst.uid ||
        src.active != dst.active || src.active_rnd != dst.active_rnd || !STREQ(src.name, dst.name))
    {
      return false;
    }
  }
  for (; j < target.totlayer; j++) {
    if (target.layers[j].type != CD_BM_ELEM_PYPTR) {
      return false;
    }
  }
  return true;
}

static bool same_layout(const BMesh &a, const BMesh &b)
{
  return a.shapenr == b.shapenr && same_layers(a.vdata, b.vdata) &&
         same_layers(a.edata, b.edata) && same_layers(a.ldata, b.ldata) &&
         same_layers(a.pdata, b.pdata);
}

/* Process RNA tokens, not arbitrary text in a key or group name. A key-block
 * index selects a shape, whereas data[i] or points[i] selects a point in it. */
static bool indexed_path(const ParsedRNAPathRef path)
{
  for (int64_t i = 1; i < path.size(); i++) {
    const auto *member = std::get_if<rna_path::Member>(&path[i - 1]);
    if (member && std::holds_alternative<rna_path::LookupIndex>(path[i])) {
      const StringRef name = member->identifier.ref();
      if (ELEM(name, "vertices", "edges", "polygons", "loops", "loop_triangles", "data", "points")) {
        return true;
      }
    }
  }
  return false;
}

/* A curve can write a harmless custom property while its input reads a vertex
 * by number. Include muted drivers, which can be re-enabled after the edit.
 * A path on an unrelated mesh does not constrain this mesh's topology. */
static bool reads_indexed_point(const ChannelDriver &driver, Span<const ID *> owners)
{
  for (const DriverVar &var : driver.variables) {
    if (var.type != DVAR_TYPE_SINGLE_PROP || var.num_targets != 1) {
      continue;
    }
    const DriverTarget &target = var.targets[0];
    if (!target.id || !owners.contains(target.id) || !target.rna_path || !target.rna_path[0]) {
      continue;
    }
    const auto path = ParsedRNAPath<>::from_string(target.rna_path);
    if (!path || indexed_path(*path)) {
      return true;
    }
  }
  return false;
}

static bool has_indexed_animation(const ID &owner, Span<const ID *> owners)
{
  const AnimData *adt = BKE_animdata_from_id(&owner);
  if (!adt) {
    return false;
  }
  const auto unsafe = [](const FCurve &curve) {
    const ParsedRNAPathRef path = curve.rna_path_parsed();
    return path.is_empty() || indexed_path(path);
  };
  for (const FCurve &curve : adt->drivers) {
    if (unsafe(curve) || (curve.driver && reads_indexed_point(*curve.driver, owners))) {
      return true;
    }
  }
  const auto uses_indices = [&](const bAction *action, const int slot) {
    if (action) {
      for (const FCurve *curve : animrig::fcurves_for_action_slot(action->wrap(), slot)) {
        if (unsafe(*curve)) {
          return true;
        }
      }
    }
    return false;
  };
  if (uses_indices(adt->action, adt->slot_handle) || uses_indices(adt->tmpact, adt->tmp_slot_handle)) {
    return true;
  }
  /* Include muted and nested strips. They can become active again after editing. */
  return !bke::nla::foreach_strip_adt(*adt, [&](NlaStrip *strip) {
    return !uses_indices(strip->act, strip->action_slot_handle);
  });
}

static bool key_offsets(const Key &key, const CustomData &data, Vector<int> &offsets)
{
  if (CustomData_get_offset(&data, CD_SHAPE_KEYINDEX) == -1 ||
      CustomData_number_of_layers(&data, CD_SHAPEKEY) != key.totkey)
  {
    return false;
  }
  Map<int, int> by_uid;
  for (int i = 0; i < data.totlayer; i++) {
    const CustomDataLayer &layer = data.layers[i];
    if (layer.type == CD_SHAPEKEY &&
        (layer.uid <= 0 || !by_uid.add(layer.uid, layer.offset)))
    {
      return false;
    }
  }
  for (const KeyBlock &block : key.block) {
    const int *offset = by_uid.lookup_ptr(block.uid);
    if (!offset) {
      return false;
    }
    offsets.append(*offset);
    by_uid.remove(block.uid);
  }
  return by_uid.is_empty();
}

static const float *shape(const BMVert *v, const int offset)
{
  return static_cast<const float *>(BM_ELEM_CD_GET_VOID_P(v, offset));
}

static const MDeformVert &deform(const BMVert *v, const int offset)
{
  return *static_cast<const MDeformVert *>(BM_ELEM_CD_GET_VOID_P(v, offset));
}

static bool valid_weights(const MDeformVert &dv, MutableSpan<int> seen, const int vertex)
{
  if (dv.totweight < 0 || dv.totweight > seen.size() || (dv.totweight && !dv.dw)) {
    return false;
  }
  for (const MDeformWeight &w : Span(dv.dw, dv.totweight)) {
    if (!seen.index_range().contains(w.def_nr) || seen[w.def_nr] == vertex ||
        !(w.weight >= 0.0f && w.weight <= 1.0f))
    {
      return false;
    }
    seen[w.def_nr] = vertex;
  }
  return true;
}

static const char *check_shapes(const Object &ob, const Mesh &mesh, const BMesh &bm,
                                Vector<int> &offsets)
{
  const Key *key = mesh.key;
  if (!key) {
    return CustomData_has_layer(&bm.vdata, CD_SHAPEKEY) ? "Shape layers have no matching keys" :
                                                         nullptr;
  }
  if (key->type != KEY_RELATIVE) {
    return "This topology edit requires relative shape keys";
  }
  if (!ID_IS_EDITABLE(key) || ID_IS_OVERRIDE_LIBRARY(key) || key->from != &mesh.id ||
      key->totkey < 1 || key->block.count() != key->totkey || key->refkey != key->block.first() ||
      key->elemsize != sizeof(float[3]) || bm.shapenr < 1 || bm.shapenr > key->totkey ||
      bm.shapenr != ob.shapenr || !key_offsets(*key, bm.vdata, offsets))
  {
    return "Shape key layers or the active shape do not match the edit mesh";
  }
  Vector<int> parent;
  for (const KeyBlock &block : key->block) {
    if (block.flag & KEYBLOCK_LOCKED_SHAPE) {
      return "Unlock all shape keys before changing topology";
    }
    if (block.relative < 0 || block.relative >= key->totkey || !block.data ||
        block.totelem != mesh.verts_num)
    {
      return "Invalid relative shape key data";
    }
    parent.append(block.relative);
  }
  /* Each dependency chain must reach Basis. Finish a whole chain in one visit. */
  if (parent[0] != 0) {
    return "The Basis shape must reference itself";
  }
  Array<int> visited(key->totkey, -1);
  for (int start = 1; start < key->totkey; start++) {
    int current = start;
    while (current != 0 && visited[current] == -1) {
      visited[current] = start;
      current = parent[current];
    }
    if (visited[current] == start) {
      return "Relative shape key dependencies contain a cycle";
    }
  }
  return nullptr;
}

static const char *indexed_animation_warning(const Object &ob, const Mesh &mesh)
{
  const std::array<const ID *, 3> owners = {&ob.id, &mesh.id, mesh.key ? &mesh.key->id : nullptr};
  for (const ID *owner : owners) {
    if (owner && has_indexed_animation(*owner, owners)) {
      return "Animation or a driver uses mesh indices that this edit would change";
    }
  }
  return nullptr;
}

static const char *preflight(Object &ob, const BMesh &bm)
{
  Mesh &mesh = *id_cast<Mesh *>(ob.data);
  if (mesh.id.us != 1 || !ID_IS_EDITABLE(&mesh) || ID_IS_OVERRIDE_LIBRARY(&mesh) ||
      !ID_IS_EDITABLE(&ob) || ID_IS_OVERRIDE_LIBRARY(&ob))
  {
    return "Use one local, editable, single-user mesh";
  }
  if (const char *warning = indexed_animation_warning(ob, mesh)) {
    return warning;
  }
  Vector<int> offsets;
  if (const char *message = check_shapes(ob, mesh, bm, offsets)) {
    return message;
  }
  const int weights = CustomData_get_offset(&bm.vdata, CD_MDEFORMVERT);
  const int index = CustomData_get_offset(&bm.vdata, CD_SHAPE_KEYINDEX);
  Array<int> seen(weights == -1 ? 0 : mesh.vertex_group_names.count(), -1);
  BMIter iter;
  BMVert *v;
  int i;
  BM_ITER_MESH_INDEX (v, &iter, const_cast<BMesh *>(&bm), BM_VERTS_OF_MESH, i) {
    if (!is_finite_v3(v->co)) {
      return "Mesh positions must be finite";
    }
    if (weights != -1 && !valid_weights(deform(v, weights), seen, i)) {
      return "A vertex group weight or group index is invalid";
    }
    if (mesh.key && BM_ELEM_CD_GET_INT(v, index) < 0) {
      return "Some vertices have no confirmed shape key source";
    }
    for (const int offset : offsets) {
      if (!is_finite_v3(shape(v, offset))) {
        return "Shape key coordinates must be finite";
      }
    }
  }
  return nullptr;
}

TopologyEdit::TopologyEdit(Object &object,
                           BMesh &source,
                           ReportList *reports,
                           const PointEdit operation)
    : object_(object), source_(source), reports_(reports), operation_(operation)
{
}

TopologyEdit::~TopologyEdit()
{
  EDBM_redo_state_free(&staged_);
}

BMesh *TopologyEdit::begin()
{
  if (const char *message = preflight(object_, source_)) {
    BKE_report(reports_, RPT_WARNING, message);
    return nullptr;
  }
  staged_ = EDBM_redo_state_store(&source_);
  BMesh *trial = staged_.bmcopy;
  if (!same_layout(source_, *trial) || source_.totvert != trial->totvert) {
    BKE_report(reports_, RPT_WARNING, "Cannot preserve the edit mesh attributes");
    return nullptr;
  }
  /* Unlike an integer user attribute, this layer is copied from the example
   * vertex but never interpolated by face projection or edge subdivision. */
  if (!CustomData_has_layer(&trial->vdata, CD_ORIGINDEX)) {
    BM_data_layer_add(trial, &trial->vdata, CD_ORIGINDEX);
  }
  const int offset = CustomData_get_offset(&trial->vdata, CD_ORIGINDEX);
  if (offset == -1) {
    BKE_report(reports_, RPT_WARNING, "Unable to track vertex sources");
    return nullptr;
  }
  /* BM_mesh_copy assigns matching indices on both sides, even if the source
   * was reordered in edit mode. Do not use output vertex indices after this. */
  BMIter iter;
  BMVert *v;
  originals_.reserve(source_.totvert);
  BM_ITER_MESH (v, &iter, &source_, BM_VERTS_OF_MESH) {
    originals_.append({v, nullptr});
  }
  BM_ITER_MESH (v, &iter, trial, BM_VERTS_OF_MESH) {
    const int id = BM_elem_index_get(v);
    if (!originals_.index_range().contains(id) || originals_[id].copy ||
        BM_elem_index_get(originals_[id].source) != id)
    {
      BKE_report(reports_, RPT_WARNING, "Unable to track vertex sources");
      return nullptr;
    }
    originals_[id].copy = v;
    BM_ELEM_CD_SET_INT(v, offset, id);
  }
  return trial;
}

bool TopologyEdit::record_split(BMVert *tip, BMVert *other, BMVert *cut, const float factor)
{
  const int offset = CustomData_get_offset(&staged_.bmcopy->vdata, CD_ORIGINDEX);
  if (operation_ != PointEdit::VertexExtrusion || offset == -1 || !(factor > 0 && factor < 1) ||
      originals_.size() + splits_.size() >= std::numeric_limits<int>::max())
  {
    return false;
  }
  const int a = BM_ELEM_CD_GET_INT(tip, offset);
  int b = BM_ELEM_CD_GET_INT(other, offset);
  if (!originals_.index_range().contains(a) || originals_[a].copy != tip || b < 0) {
    return false;
  }
  /* Subdividing the same spoke repeatedly gives a two-point mixture, not
   * an unbounded history. Reduce it while both endpoints are still alive. */
  float weight = factor;
  if (b >= originals_.size()) {
    const int64_t previous = b - originals_.size();
    if (!splits_.index_range().contains(previous) || splits_[previous].cut != other ||
        splits_[previous].tip != a)
    {
      return false;
    }
    weight *= splits_[previous].factor;
    b = splits_[previous].other;
  }
  else if (originals_[b].copy != other) {
    return false;
  }
  if (a == b || !(weight > 0.0f && weight < 1.0f)) {
    return false;
  }
  BM_ELEM_CD_SET_INT(cut, offset, int(originals_.size() + splits_.size()));
  splits_.append({cut, a, b, weight});
  return true;
}

/* Offsets before and after a native operation may differ. Look up layers by UID
 * after the last BMesh operator, including removal of temporary subdivide data. */
struct ShapeTransfer {
  Vector<int> input;
  Vector<int> output;
  std::optional<Array<bool>> dependent;
  int active = -1;

  bool init(const Key &key, const BMesh &src, const BMesh &dst)
  {
    active = src.shapenr - 1;
    dependent = BKE_keyblock_get_dependent_keys(&key, active);
    return src.shapenr == dst.shapenr && key_offsets(key, src.vdata, input) &&
           key_offsets(key, dst.vdata, output);
  }

  void effective(float r_co[3], const BMVert *src, const int channel) const
  {
    copy_v3_v3(r_co, shape(src, input[channel]));
    /* Apply only the active-key changes that predate this operation, exactly
     * once, just as a flush would do before topology changed. */
    if (dependent && (*dependent)[channel]) {
      float pending[3];
      sub_v3_v3v3(pending, src->co, shape(src, input[active]));
      add_v3_v3(r_co, pending);
    }
  }

  bool apply(BMVert *v, const BMVert *a, const BMVert *b, const float factor) const
  {
    float move[3];
    sub_v3_v3v3(move, v->co, a->co);
    for (const int channel : input.index_range()) {
      float *dst = static_cast<float *>(BM_ELEM_CD_GET_VOID_P(v, output[channel]));
      if (channel == active) {
        copy_v3_v3(dst, v->co);
        continue;
      }
      effective(dst, a, channel);
      if (b) {
        float other[3];
        effective(other, b, channel);
        sub_v3_v3(dst, a->co);
        sub_v3_v3(other, b->co);
        interp_v3_v3v3(dst, dst, other, factor);
        add_v3_v3(dst, v->co);
      }
      else if (!is_zero_v3(move)) {
        add_v3_v3(dst, move);
      }
      if (!is_finite_v3(dst)) {
        return false;
      }
    }
    return true;
  }
};

/* The native edge split already blends weights. Check its result against the
 * reduced source pair without renormalizing or dropping locked and zero groups.
 * The scratch array is shared by all cuts; touch only the groups in this fan. */
static bool verify_split_weights(const MDeformVert &result,
                                 const MDeformVert &a,
                                 const MDeformVert &b,
                                 const float factor,
                                 MutableSpan<float> expected)
{
  for (const MDeformWeight &w : Span(a.dw, a.totweight)) {
    expected[w.def_nr] = (1.0f - factor) * w.weight;
  }
  for (const MDeformWeight &w : Span(b.dw, b.totweight)) {
    expected[w.def_nr] += factor * w.weight;
  }
  constexpr float tolerance = 32 * std::numeric_limits<float>::epsilon();
  for (const MDeformWeight &w : Span(result.dw, result.totweight)) {
    if (std::abs(w.weight - expected[w.def_nr]) > tolerance) {
      return false;
    }
    expected[w.def_nr] = 0.0f;
  }
  for (const MDeformVert *src : {&a, &b}) {
    for (const MDeformWeight &w : Span(src->dw, src->totweight)) {
      if (std::abs(expected[w.def_nr]) > tolerance) {
        return false;
      }
      expected[w.def_nr] = 0.0f;
    }
  }
  return true;
}

bool TopologyEdit::transfer()
{
  BMesh &trial = *staged_.bmcopy;
  const Mesh &mesh = *id_cast<Mesh *>(object_.data);
  ShapeTransfer shapes;
  if (mesh.key && !shapes.init(*mesh.key, source_, trial)) {
    return false;
  }
  const int old_id = CustomData_get_offset(&source_.vdata, CD_ORIGINDEX);
  const int id = CustomData_get_offset(&trial.vdata, CD_ORIGINDEX);
  const int old_weights = CustomData_get_offset(&source_.vdata, CD_MDEFORMVERT);
  const int weights = CustomData_get_offset(&trial.vdata, CD_MDEFORMVERT);
  const int old_index = CustomData_get_offset(&source_.vdata, CD_SHAPE_KEYINDEX);
  const int index = CustomData_get_offset(&trial.vdata, CD_SHAPE_KEYINDEX);
  if (id == -1 || (weights == -1) != (old_weights == -1) || (index == -1) != (old_index == -1)) {
    return false;
  }
  const int groups = weights == -1 ? 0 : mesh.vertex_group_names.count();
  Array<int> seen(groups, -1);
  Array<float> expected(splits_.is_empty() ? 0 : groups, 0.0f);
  Array<bool> covered(originals_.size(), false);
  int n_splits = 0;
  BMIter iter;
  BMVert *v;
  int i;
  BM_ITER_MESH_INDEX (v, &iter, &trial, BM_VERTS_OF_MESH, i) {
    const int origin = BM_ELEM_CD_GET_INT(v, id);
    if (origin < 0 || !is_finite_v3(v->co)) {
      return false;
    }
    int first = origin;
    const BMVert *b = nullptr;
    float factor = 0.0f;
    if (origin >= originals_.size()) {
      const int64_t slot = origin - originals_.size();
      if (!splits_.index_range().contains(slot) || splits_[slot].cut != v) {
        return false;
      }
      const Split &split = splits_[slot];
      first = split.tip;
      b = originals_[split.other].source;
      factor = split.factor;
      n_splits++;
    }
    const Original &record = originals_[first];
    const BMVert *a = record.source;
    const bool existing = v == record.copy;
    if (operation_ == PointEdit::VertexExtrusion && !existing && !b) {
      return false;
    }
    covered[first] = true;
    if (index != -1) {
      const int key_id = BM_ELEM_CD_GET_INT(v, index);
      if (existing ? key_id != BM_ELEM_CD_GET_INT(a, old_index) : key_id != ORIGINDEX_NONE) {
        return false;
      }
      if (mesh.key && !existing) {
        BM_ELEM_CD_SET_INT(v, index, BM_SHAPE_KEYINDEX_NEW_COMPLETE);
      }
    }
    if (mesh.key && !shapes.apply(v, a, b, factor)) {
      return false;
    }
    if (weights != -1) {
      MDeformVert *dst = static_cast<MDeformVert *>(BM_ELEM_CD_GET_VOID_P(v, weights));
      if (b) {
        if (!valid_weights(*dst, seen, i) ||
            !verify_split_weights(
                *dst, deform(a, old_weights), deform(b, old_weights), factor, expected))
        {
          return false;
        }
      }
      else {
        /* Bevel projects face data onto its new loops. Restore the actual
         * example vertex's weights instead of picking a projected neighbor. */
        BKE_defvert_copy(dst, &deform(a, old_weights));
      }
    }
    if (old_id != -1) {
      BM_ELEM_CD_SET_INT(v, id, BM_ELEM_CD_GET_INT(a, old_id));
    }
  }
  if (n_splits != splits_.size() || covered.as_span().contains(false)) {
    return false;
  }
  if (old_id == -1) {
    BM_data_layer_free(&trial, &trial.vdata, CD_ORIGINDEX);
  }
  return same_layout(source_, trial);
}

bool TopologyEdit::commit(BMEditMesh &em)
{
  if (!staged_.bmcopy || em.bm != &source_ || !transfer()) {
    BKE_report(reports_, RPT_WARNING, "Vertex sources or custom data changed. Mesh left untouched");
    return false;
  }
  /* BM_mesh_data_free invalidates old element handles, but the edit BMesh
   * object itself survives. Preserve its Python owner as BM_mesh_clear does. */
  void *py_handle = source_.py_handle;
  EDBM_redo_state_restore_and_free(&staged_, &em, &source_, false);
  source_.py_handle = py_handle;
  EDBMUpdate_Params params{};
  params.calc_looptris = true;
  params.calc_normals = true;
  params.is_destructive = true;
  EDBM_update(id_cast<Mesh *>(object_.data), &params);
  return true;
}

}  // namespace blender::ed::mesh::axismeld

namespace blender {

static wmOperatorStatus check_point_data_exec(bContext *C, wmOperator *op)
{
  if (RNA_boolean_get(op->ptr, "selected_indices_only")) {
    /* Check every participating object, even when two objects share their mesh.
     * A non-active object can own curves targeting data.vertices[i]. */
    for (const Object *object : BKE_view_layer_array_from_objects_in_edit_mode(
             *CTX_data_main(C), CTX_data_scene(C), CTX_data_view_layer(C), CTX_wm_view3d(C)))
    {
      if (object->type != OB_MESH || BKE_editmesh_bmesh_get(object)->totvertsel < 2) {
        continue;
      }
      const Mesh &mesh = *id_cast<const Mesh *>(object->data);
      if (const char *warning = ed::mesh::axismeld::indexed_animation_warning(*object, mesh)) {
        BKE_report(op->reports, RPT_WARNING, warning);
        return OPERATOR_CANCELLED;
      }
    }
    return OPERATOR_FINISHED;
  }
  Object *ob = CTX_data_edit_object(C);
  const BMesh *bm = BKE_editmesh_bmesh_get(ob);
  if (const char *warning = ed::mesh::axismeld::preflight(*ob, *bm)) {
    BKE_report(op->reports, RPT_WARNING, warning);
    return OPERATOR_CANCELLED;
  }
  BKE_report(op->reports,
             RPT_INFO,
             "Point data is compatible with face extrusion, vertex extrusion and face boundary "
             "bevel. Geometry is checked on execution");
  return OPERATOR_FINISHED;
}

void MESH_OT_axismeld_check_point_data(wmOperatorType *ot)
{
  ot->name = "Check Point Data";
  ot->description = "Check shape keys, vertex weights and animation before supported topology edits";
  ot->idname = "MESH_OT_axismeld_check_point_data";
  ot->poll = ED_operator_editmesh;
  ot->exec = check_point_data_exec;

  PropertyRNA *prop = RNA_def_boolean(ot->srna,
                                     "selected_indices_only",
                                     false,
                                     "Selected Mesh Indices",
                                     "Check index-based animation before connecting or merging");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}

}  // namespace blender
