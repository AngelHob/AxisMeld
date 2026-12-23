/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** Keep only the local compensation of confirmed AxisMeld D translations.
 * Object transforms are native. The cache is bounded and never enters a blend file. */

#include <array>
#include <climits>
#include <cstdint>

#include "BLI_hash_md5.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_string.hh"

#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_view3d_types.h"

#include "BKE_context.hh"
#include "BKE_mesh.hh"
#include "BKE_object.hh"
#include "BKE_report.hh"

#include "BLT_translation.hh"

#include "ED_view3d.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"

#include "UI_interface.hh"
#include "WM_api.hh"
#include "WM_types.hh"

#include "transform_axismeld_pivot.hh"

namespace blender::ed::transform {
namespace {

struct PivotMesh {
  uint scene, object, data;
  int verts, edges, faces;
  bool operator==(const PivotMesh &) const = default;
};

using PositionStamp = std::array<uint32_t, 4>;
using PositionSample = std::array<float3, 3>;
struct PivotRecord {
  PivotMesh mesh;
  PositionStamp positions;
  PositionSample sample;
  float offset[3];
  int serial;
};

static std::array<PivotRecord, 64> records{};
static size_t cursor = 0;
static int serial = 0;

static PivotMesh identity(const Scene &scene, const Object &ob)
{
  const Mesh &mesh = *id_cast<Mesh *>(ob.data);
  return {scene.id.session_uid, ob.id.session_uid, mesh.id.session_uid,
          mesh.verts_num, mesh.edges_num, mesh.faces_num};
}

static PositionStamp position_stamp(const Object &ob)
{
  const Span<float3> points = id_cast<Mesh *>(ob.data)->vert_positions();
  PositionStamp stamp;
  BLI_hash_md5_buffer(reinterpret_cast<const char *>(points.data()),
                      size_t(points.size()) * sizeof(float3),
                      stamp.data());
  return stamp;
}

static PositionSample position_sample(const Object &ob)
{
  const Span<float3> points = id_cast<Mesh *>(ob.data)->vert_positions();
  if (points.is_empty()) {
    return {float3(0), float3(0), float3(0)};
  }
  return {points.first(), points[points.size() / 2], points.last()};
}

/* A D translation moves the entire mesh. A few local positions distinguish its undo states
 * in menu polls without hashing the full mesh every redraw. Invocation and confirmation
 * always require a full match, including any edits outside the sample. */
static const PivotRecord *lookup(const PivotMesh &mesh, const Object &ob, const bool check_positions)
{
  PositionStamp stamp{};
  PositionSample sample{};
  bool stamped = false;
  for (size_t i = 0; i < records.size(); i++) {
    const PivotRecord &item = records[(cursor + records.size() - i - 1) % records.size()];
    if (!item.serial || item.mesh != mesh) {
      continue;
    }
    if (!check_positions) {
      if (!stamped) {
        sample = position_sample(ob);
        stamped = true;
      }
      if (sample == item.sample) {
        /* A confirmed reset supersedes all older offsets at these coordinates. */
        return is_zero_v3(item.offset) ? nullptr : &item;
      }
      continue;
    }
    if (!stamped) {
      stamp = position_stamp(ob);
      stamped = true;
    }
    if (stamp == item.positions) {
      return is_zero_v3(item.offset) ? nullptr : &item;
    }
  }
  return nullptr;
}

static const PivotRecord *current(bContext *C, bool full)
{
  if (!serial || !CTX_wm_view3d(C)) {
    return nullptr;
  }
  const Object *ob = CTX_data_active_object(C);
  const Scene *scene = CTX_data_scene(C);
  if (!scene || !ob || ob->type != OB_MESH || !ob->data ||
      ob->mode != OB_MODE_OBJECT)
  {
    return nullptr;
  }
  const PivotRecord *item = lookup(identity(*scene, *ob), *ob, full);
  return item && ED_view3d_axismeld_pivot_target(C) == ob->id.session_uid ? item : nullptr;
}

static bool reset_poll(bContext *C)
{
  return current(C, false) != nullptr;
}

static wmOperatorStatus reset_invoke(bContext *C, wmOperator *op, const wmEvent * /*event*/)
{
  const PivotRecord *item = current(C, true);
  if (!item) {
    BKE_report(op->reports, RPT_INFO, "No matching D pivot offset for this mesh");
    return OPERATOR_CANCELLED;
  }
  RNA_int_set(op->ptr, "record", item->serial);
  return WM_operator_confirm_ex(
      C, op, IFACE_("Reset D Pivot Offset?"),
      IFACE_("Preserve world geometry. Local coordinates and local textures may change."),
      IFACE_("Reset Pivot"), ui::AlertIcon::None, true);
}

static wmOperatorStatus reset_exec(bContext *C, wmOperator *op)
{
  const PivotRecord *item = current(C, true);
  if (!item || item->serial != RNA_int_get(op->ptr, "record")) {
    BKE_report(op->reports, RPT_WARNING, "Pivot or mesh changed. Reopen the command.");
    return OPERATOR_CANCELLED;
  }
  const Object *ob = CTX_data_active_object(C);
  float linear[3][3], delta[3];
  BKE_object_to_mat3(ob, linear);
  negate_v3_v3(delta, item->offset);
  mul_m3_v3(linear, delta);
  if (!is_finite_v3(delta) || is_zero_v3(delta)) {
    return OPERATOR_CANCELLED;
  }
  float expected[3];
  add_v3_v3v3(expected, ob->loc, delta);
  if (!is_finite_v3(expected) || equals_v3v3(expected, ob->loc)) {
    return OPERATOR_CANCELLED;
  }

  PointerRNA props = WM_operator_properties_create("TRANSFORM_OT_translate");
  RNA_int_set(&props, "axismeld_pivot_owner", int(item->mesh.object));
  RNA_boolean_set(&props, "axismeld_reset_offset", true);
  RNA_boolean_set(&props, "use_proportional_edit", false);
  RNA_boolean_set(&props, "snap", false);
  RNA_boolean_set(&props, "snap_align", false);
  RNA_enum_set(&props, "orient_type", V3D_ORIENT_GLOBAL);
  RNA_float_set_array(&props, "value", delta);
  const wmOperatorStatus result = WM_operator_name_call(
      C, "TRANSFORM_OT_translate", wm::OpCallContext::ExecDefault, &props, nullptr);
  WM_operator_properties_free(&props);
  return result;
}

}  // namespace

void axismeld_pivot_begin(bContext *C, wmOperator *op, AxisMeldPivotStart &start)
{
  if (!STREQ(op->idname, "TRANSFORM_OT_translate") ||
      !RNA_struct_property_is_set(op->ptr, "axismeld_pivot_owner"))
  {
    return;
  }
  const int owner = RNA_int_get(op->ptr, "axismeld_pivot_owner");
  const Object *ob = CTX_data_active_object(C);
  if (owner <= 0 || !ob || ob->id.session_uid != uint(owner) || ob->type != OB_MESH ||
      !ob->data || !CTX_data_scene(C))
  {
    return;
  }
  const PivotMesh mesh = identity(*CTX_data_scene(C), *ob);
  start.scene = mesh.scene;
  start.object = mesh.object;
  start.mesh = mesh.data;
  start.reset = RNA_boolean_get(op->ptr, "axismeld_reset_offset");
  copy_v3_v3(start.origin, ob->loc);
  BKE_object_to_mat3(ob, start.linear);
  if (const PivotRecord *item = lookup(mesh, *ob, true)) {
    copy_v3_v3(start.local, item->offset);
  }
}

void axismeld_pivot_finish(bContext *C, const AxisMeldPivotStart &start)
{
  const Object *ob = CTX_data_active_object(C);
  if (!start.object || !ob || ob->id.session_uid != start.object || !ob->data ||
      ob->type != OB_MESH || ob->data->session_uid != start.mesh || !CTX_data_scene(C) ||
      CTX_data_scene(C)->id.session_uid != start.scene || equals_v3v3(start.origin, ob->loc))
  {
    return;
  }
  float linear[3][3], inverse[3][3], change[3];
  BKE_object_to_mat3(ob, linear);
  if (!equals_m3m3(linear, start.linear) || !invert_m3_m3(inverse, start.linear)) {
    return;
  }
  sub_v3_v3v3(change, ob->loc, start.origin);
  mul_m3_v3(inverse, change);
  add_v3_v3(change, start.local);
  if (!is_finite_v3(change)) {
    return;
  }
  PivotRecord &item = records[cursor];
  cursor = (cursor + 1) % records.size();
  item.mesh = identity(*CTX_data_scene(C), *ob);
  item.positions = position_stamp(*ob);
  item.sample = position_sample(*ob);
  if (start.reset) {
    zero_v3(item.offset);
  }
  else {
    copy_v3_v3(item.offset, change);
  }
  serial = serial == INT_MAX ? 1 : serial + 1;
  item.serial = serial;
}

void TRANSFORM_OT_axismeld_reset_pivot(wmOperatorType *ot)
{
  ot->idname = "TRANSFORM_OT_axismeld_reset_pivot";
  ot->name = "Reset D Pivot Offset";
  ot->description = "Clear recorded D translations of a single unchanged mesh in this session";
  ot->poll = reset_poll;
  ot->invoke = reset_invoke;
  ot->exec = reset_exec;
  ot->flag = OPTYPE_UNDO | OPTYPE_INTERNAL;
  PropertyRNA *prop = RNA_def_int(ot->srna, "record", 0, 0, INT_MAX, "Record", "", 0, INT_MAX);
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}

}  // namespace blender::ed::transform
