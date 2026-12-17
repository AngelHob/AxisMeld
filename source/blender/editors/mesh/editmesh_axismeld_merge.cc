/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 *
 * Preserve the input order for verified component sets. A center merge itself is symmetric.
 * Neither edit indices nor the two interpolated identities can recover that order later.
 * See docs/development/2026-12-17-merge-order.md and 2026-12-17-triangle-merge.md.
 */

#include <cmath>
#include <cstring>
#include <map>
#include <set>
#include <sstream>

#include <fmt/format.h>

#include "BLI_hash_md5.hh"
#include "BLI_serialize.hh"
#include "BLI_string_utf8.hh"

#include "DNA_object_types.h"

#include "BKE_customdata.hh"
#include "BKE_idprop.hh"
#include "BKE_library.hh"

#include "ED_axismeld_sets.hh"

#include "bmesh.hh"
#include "mesh_intern.hh"

namespace blender::ed::mesh {
namespace {
using namespace io::serialize;

constexpr int max_bytes = 4 * 1024 * 1024;

static IDProperty *directory(Object &object)
{
  IDProperty *p = set_data::directory.get(object.id);
  return p && p->len > 8 && p->len <= max_bytes && set_data::directory.matches(p) &&
                 IDP_string_get(p)[6] == '[' ?
             p :
             nullptr;
}

/* Bound the object nesting and field counts before using the shared JSON reader.
 * Re-encoding must also reproduce the complete original byte string. */
static bool bounded(const std::string &s)
{
  int depth = 0, nodes = 0, fields[16] = {}, items[16] = {};
  bool quoted = false, escaped = false;
  for (const char c : s) {
    if (quoted) {
      if (escaped) {
        escaped = false;
      }
      else if (c == '\\') {
        escaped = true;
      }
      else if (c == '"') {
        quoted = false;
      }
    }
    else if (c == '"') {
      quoted = true;
    }
    else if (c == '{' || c == '[') {
      if (++depth >= 16 || ++nodes > 262144) {
        return false;
      }
      fields[depth] = 0;
      items[depth] = 1;
    }
    else if (c == '}' || c == ']') {
      if (--depth < 0) {
        return false;
      }
    }
    else if (c == ',') {
      if (++items[depth] > (depth == 1 ? 8192 : 256) || ++nodes > 262144) {
        return false;
      }
    }
    else if (c == ':' && ++fields[depth] > 48) {
      return false;
    }
  }
  return depth == 0 && !quoted;
}

static bool hex(const std::string &s, const size_t size)
{
  return s.size() == size && s.find_first_not_of("0123456789abcdef") == std::string::npos;
}

/* Match the directory header rules of component_sets._decode and component_evidence.validate.
 * Never normalize unfamiliar fields. Reading still verifies the full SHA-256 proof and members. */
static bool valid_label(const std::string &s)
{
  if (s.empty() || s.size() > 320 || s.front() == ' ' || s.back() == ' ' ||
      BLI_str_utf8_invalid_byte(s.data(), s.size()) != -1 || BLI_strlen_utf8(s.c_str()) > 80)
  {
    return false;
  }
  for (const unsigned char c : s) {
    if (c < 32 || c == 127) {
      return false;
    }
  }
  return true;
}

static bool valid_count(const DictionaryValue &item, const int64_t limit)
{
  const int64_t count = item.lookup_int("count").value_or(0);
  return count > 0 && count <= limit;
}

static bool valid_part(const DictionaryValue &part, const std::string &kind, const int64_t total)
{
  if (kind == "EDGE" || kind == "FACE") {
    return part.elements().size() == 2 && valid_count(part, INT32_MAX) &&
           hex(part.lookup_str("digest").value_or(""), 64);
  }
  if (kind != "POINT" || part.elements().size() != 3 || !valid_count(part, total)) {
    return false;
  }
  const auto codec = part.lookup_str("codec");
  const auto data = part.lookup_str("data");
  if (!data || !(codec == "ids" || codec == "bits" || codec == "zip")) {
    return false;
  }
  const int64_t count = *part.lookup_int("count");
  const int64_t bytes = (total + 7) / 8;
  const int64_t sparse = 3 * std::min(count, total - count);
  const int64_t bound = 4 * (((codec == "ids" ? sparse : bytes) + 2) / 3);
  if ((codec == "ids" && sparse > bytes) ||
      (codec == "zip" ? data->is_empty() || data->size() > bound : data->size() != bound))
  {
    return false;
  }
  for (const unsigned char c : *data) {
    if (c > 127) {
      return false;
    }
  }
  return true;
}

static bool valid_note(const ArrayValue *note, const char *tag)
{
  if (!note || note->elements().size() != 4) {
    return false;
  }
  const auto items = note->elements();
  const StringValue *version = items[0]->as_string_value();
  const IntValue *a = items[1]->as_int_value(), *b = items[2]->as_int_value();
  const StringValue *sum = items[3]->as_string_value();
  return version && version->value() == tag && a && b && a->value() != b->value() &&
         a->value() >= 0 && a->value() < (1 << 24) && b->value() >= 0 &&
         b->value() < (1 << 24) && sum && hex(sum->value(), 32);
}

static bool valid_record(const DictionaryValue &record)
{
  static const std::set<std::string> known = {"version",
                                              "domain",
                                              "total",
                                              "count",
                                              "digest",
                                              "topology",
                                              "owner",
                                              "parts",
                                              "shape",
                                              "islands",
                                              "witness",
                                              "local",
                                              "group",
                                              "origin",
                                              "copy",
                                              "storage",
                                              "binding",
                                              "mergeCenter",
                                              "mergeTriangle"};
  for (const auto &item : record.elements()) {
    if (!known.contains(item.first)) {
      return false;
    }
  }
  const auto domain = record.lookup_str("domain");
  const auto version = record.lookup_int("version");
  const int64_t total = record.lookup_int("total").value_or(0);
  if (total <= 0 || total > (1 << 24) || !domain ||
      !hex(record.lookup_str("digest").value_or(""), 64) ||
      (record.lookup("origin") && !hex(record.lookup_str("origin").value_or(""), 32)) ||
      (record.lookup("copy") && !hex(record.lookup_str("copy").value_or(""), 32)) ||
      (bool(record.lookup("storage")) != bool(record.lookup("binding"))) ||
      (record.lookup("storage") && !hex(record.lookup_str("storage").value_or(""), 32)) ||
      (record.lookup("binding") && !hex(record.lookup_str("binding").value_or(""), 64)) ||
      (record.lookup("group") && record.lookup_str("group") != "MIXED") ||
      (record.lookup("mergeCenter") && !valid_note(record.lookup_array("mergeCenter"), "AMMC1")) ||
      (record.lookup("mergeTriangle") &&
       (record.lookup("mergeCenter") ||
        !valid_note(record.lookup_array("mergeTriangle"), "AMMT1"))))
  {
    return false;
  }
  for (const char *field : {"topology", "islands", "local"}) {
    if (record.lookup(field) && !hex(record.lookup_str(field).value_or(""), 64)) {
      return false;
    }
  }
  if (record.lookup("witness")) {
    const int64_t count = record.lookup_int("witness").value_or(0);
    if (!record.lookup("topology") || count <= 0 || count > 65536) {
      return false;
    }
  }
  if (record.lookup("shape")) {
    const ArrayValue *shape = record.lookup_array("shape");
    if (!shape || shape->elements().size() != 3 || !shape->elements()[2]->as_boolean_value()) {
      return false;
    }
    for (const auto &entry : shape->elements().take_front(2)) {
      const IntValue *n = entry->as_int_value();
      if (!n || n->value() < 0 || n->value() > INT32_MAX) {
        return false;
      }
    }
  }
  if (version == 1) {
    return !record.lookup("owner") && !record.lookup("parts") &&
           (domain == "POINT" || domain == "EDGE" || domain == "FACE") &&
           valid_count(record, domain == "POINT" ? total : INT32_MAX);
  }
  const auto *parts = record.lookup_dict("parts");
  if (version != 2 || !record.lookup("topology") || record.lookup("count") ||
      !hex(record.lookup_str("owner").value_or(""), 32) || !parts || parts->elements().is_empty())
  {
    return false;
  }
  for (const auto &[kind, value] : parts->elements()) {
    const DictionaryValue *part = value->as_dictionary_value();
    if (!part || !valid_part(*part, kind, total)) {
      return false;
    }
  }
  return *domain == (parts->elements().size() == 1 ? parts->elements()[0].first : "MIXED");
}

static bool valid_directory(const ArrayValue &list, const bool faces_only)
{
  if (faces_only && list.elements().is_empty()) {
    return false;
  }
  std::set<std::string> tokens, labels;
  for (const auto &item : list.elements()) {
    const ArrayValue *row = item->as_array_value();
    if (!row || row->elements().size() != 5) {
      return false;
    }
    const auto fields = row->elements();
    const StringValue *key = fields[0]->as_string_value(), *name = fields[1]->as_string_value();
    const IntValue *slot = fields[2]->as_int_value(), *size = fields[3]->as_int_value();
    const DictionaryValue *record = fields[4]->as_dictionary_value();
    if (!key || !hex(key->value(), 32) || !tokens.insert(key->value()).second || !name ||
        !valid_label(name->value()) || !labels.insert(name->value()).second || !slot || !size ||
        slot->value() < 0 || slot->value() >= size->value() || !record || !valid_record(*record))
    {
      return false;
    }
    if (faces_only) {
      const auto storage = record->lookup_str("storage");
      if (record->lookup_str("domain") != "FACE" || record->lookup("group") ||
          (storage && !tokens.insert(std::string(*storage)).second))
      {
        return false;
      }
    }
  }
  return true;
}

struct Pair {
  int a = -1, b = -1;
  int triangles = 0;
  float mean[3] = {};
};

/* Same exact grid as component_tracking._encode. No index updates, attribute writes or
 * retained BMesh element addresses. Validate each shared generation once. */
static std::optional<Pair> input_pair(BMesh &bm, const std::string &owner)
{
  const std::string base = ".axm_" + owner;
  const int points = CustomData_get_offset_named(&bm.vdata, CD_PROP_FLOAT3, base + "_p");
  const int marker = CustomData_get_offset_named(&bm.pdata, CD_PROP_INT32, base + "_w");
  if (points < 0 || marker < 0) {
    return std::nullopt;
  }
  const unsigned int salt = std::stoul(owner.substr(0, 6), nullptr, 16);
  Array<bool> seen(std::max(bm.totvert, bm.totface), false);
  BMIter iter;
  BMVert *vert;
  BMVert *first = nullptr;
  Pair pair;
  BM_ITER_MESH (vert, &iter, &bm, BM_VERTS_OF_MESH) {
    const float *v = *BM_ELEM_CD_GET_FLOAT3_P(vert, points);
    if (!(v[0] >= -2048 && v[0] < 2048 && v[1] >= -2048 && v[1] < 2048 &&
          std::floor(v[0]) == v[0] && std::floor(v[1]) == v[1] &&
          v[2] == v[0] * v[0] + v[1] * v[1] + 1))
    {
      return std::nullopt;
    }
    const int code = (int(v[0]) + 2048) | ((int(v[1]) + 2048) << 12);
    const int id = ((uint32_t(code) * 0xb382c9u) & 0xffffffu) ^ salt;
    if (id >= bm.totvert || seen[id]) {
      return std::nullopt;
    }
    seen[id] = true;
    if (BM_elem_flag_test(vert, BM_ELEM_SELECT)) {
      if (pair.b != -1 || BM_elem_flag_test(vert, BM_ELEM_HIDDEN)) {
        return std::nullopt;
      }
      if (!first) {
        pair.a = code;
        first = vert;
      }
      else {
        BMEdge *edge = BM_edge_exists(first, vert);
        if (!edge || !BM_edge_is_manifold(edge) || !BM_edge_is_contiguous(edge)) {
          return std::nullopt;
        }
        const BMLoop *loop = edge->l;
        pair.triangles = int(loop->f->len == 3) + int(loop->radial_next->f->len == 3);
        if (pair.triangles && (!BM_vert_is_manifold(first) || !BM_vert_is_manifold(vert))) {
          return std::nullopt;
        }
        pair.b = code;
      }
      for (int j = 0; j < 3; j++) {
        pair.mean[j] += 0.5f * v[j];
      }
    }
  }
  if (pair.b < 0) {
    return std::nullopt;
  }
  seen.fill(false);
  BMFace *face;
  BM_ITER_MESH (face, &iter, &bm, BM_FACES_OF_MESH) {
    const int rank = BM_ELEM_CD_GET_INT(face, marker);
    if (rank <= 0 || rank > bm.totface || seen[rank - 1]) {
      return std::nullopt;
    }
    seen[rank - 1] = true;
  }
  return pair;
}

static bool contains_points(const DictionaryValue &record)
{
  const auto version = record.lookup_int("version");
  const auto domain = record.lookup_str("domain");
  if (!domain) {
    return false;
  }
  if (version == 1) {
    return *domain == "POINT" && !record.lookup("owner") && !record.lookup("parts");
  }
  const DictionaryValue *parts = record.lookup_dict("parts");
  return version == 2 && (*domain == "POINT" || *domain == "MIXED") && parts &&
         parts->lookup_dict("POINT") && record.lookup_str("owner").has_value();
}

static std::string encoded(const Value &root)
{
  std::ostringstream stream;
  JsonFormatter().serialize(stream, root);
  return stream.str();
}

static std::unique_ptr<Value> read_directory(const std::string &original, const bool faces_only)
{
  if (!bounded(original)) {
    return nullptr;
  }
  const char *prefix = faces_only ? set_data::face_bookmarks.prefix : set_data::directory.prefix;
  std::istringstream stream(original.substr(std::strlen(prefix)));
  std::unique_ptr<Value> root = JsonFormatter().deserialize(stream);
  const ArrayValue *list = root ? root->as_array_value() : nullptr;
  if (!list || !valid_directory(*list, faces_only) || original != prefix + encoded(*root)) {
    return nullptr;
  }
  return root;
}

struct Target {
  DictionaryValue *record;
  std::string owner;
  std::string checksum;
};

struct Pending {
  std::unique_ptr<Value> root;
  std::map<std::string, std::optional<Pair>> pairs;
  Vector<Target> targets;
  std::string original;
  int triangles = 0;

  void prepare(BMesh &bm, const IDProperty &prop)
  {
    original.assign(IDP_string_get(&prop), prop.len - 1);
    root = read_directory(original, false);
    if (!root) {
      return;
    }
    const ArrayValue *list = root->as_array_value();
    for (const auto &item : list->elements()) {
      const auto fields = item->as_array_value()->elements();
      const StringValue *key = fields[0]->as_string_value();
      DictionaryValue &record = static_cast<DictionaryValue &>(*fields[4]);
      const auto shape = record.lookup_array("shape");
      if (record.lookup("mergeCenter") || record.lookup("mergeTriangle") ||
          record.lookup_int("total") != bm.totvert || record.lookup_int("witness") != bm.totface ||
          !shape || shape->elements().size() != 3)
      {
        continue;
      }
      const auto dims = shape->elements();
      if (!dims[0]->as_int_value() || dims[0]->as_int_value()->value() != bm.totedge ||
          !dims[1]->as_int_value() || dims[1]->as_int_value()->value() != bm.totface ||
          !dims[2]->as_boolean_value())
      {
        continue;
      }
      const std::string token = record.lookup_str("storage").value_or(key->value());
      const std::string owner = record.lookup_str("owner").value_or(token);
      const std::string graph = record.lookup_str("topology").value_or("");
      const std::string digest = record.lookup_str("digest").value_or("");
      if (!hex(owner, 32) || !hex(graph, 64) || !hex(digest, 64)) {
        continue;
      }
      auto [it, inserted] = pairs.try_emplace(owner);
      if (inserted) {
        if (pairs.size() > 64) {
          targets.clear();
          return;
        }
        it->second = input_pair(bm, owner);
      }
      if (!it->second) {
        continue;
      }
      const Pair &pair = *it->second;
      /* A surviving face can only require a point-order note. Losing one or two triangles
       * can coalesce their incident edges, so retain the order for all supported domains. */
      if (pair.triangles ? !dims[2]->as_boolean_value()->value() : !contains_points(record)) {
        continue;
      }
      triangles = pair.triangles;
      /* Detect accidental order or record mismatches only. The actual topology proof
       * is still required by component_merge.resolve on every read. */
      const std::string payload = fmt::format("{}/{}/{}/{}/{}/{}/{}/{}",
                                              triangles ? "AMMT1" : "AMMC1",
                                              token,
                                              owner,
                                              bm.totvert,
                                              graph,
                                              digest,
                                              pair.a,
                                              pair.b);
      uint32_t sum[4];
      char text[33];
      BLI_hash_md5_buffer(payload.data(), payload.size(), sum);
      targets.append({&record, owner, BLI_hash_md5_to_hexdigest(sum, text)});
    }
  }

  void commit(Object &object, BMesh &bm)
  {
    IDProperty *prop = directory(object);
    if (!prop || original.size() + 1 != size_t(prop->len) ||
        std::memcmp(original.data(), IDP_string_get(prop), original.size()) != 0)
    {
      return;
    }
    BMIter iter;
    BMVert *v;
    BMVert *result = nullptr;
    BM_ITER_MESH (v, &iter, &bm, BM_VERTS_OF_MESH) {
      if (BM_elem_flag_test(v, BM_ELEM_SELECT)) {
        if (result) {
          return;
        }
        result = v;
      }
    }
    if (!result || (triangles && !BM_vert_is_manifold(result))) {
      return;
    }
    for (auto &[owner, pair] : pairs) {
      if (!pair) {
        continue;
      }
      const int offset = CustomData_get_offset_named(
          &bm.vdata, CD_PROP_FLOAT3, ".axm_" + owner + "_p");
      if (offset < 0) {
        pair.reset();
        continue;
      }
      const float *mean = *BM_ELEM_CD_GET_FLOAT3_P(result, offset);
      if (mean[0] != pair->mean[0] || mean[1] != pair->mean[1] || mean[2] != pair->mean[2]) {
        pair.reset();
      }
    }
    ID &mesh_id = *static_cast<ID *>(object.data);
    IDProperty *order = set_data::order.get(mesh_id);
    if (order && !set_data::order_matches(order)) {
      return;
    }
    std::set<std::string> written;
    for (const Target &target : targets) {
      const auto &pair = pairs.at(target.owner);
      if (pair) {
        auto note = target.record->append_array(triangles ? "mergeTriangle" : "mergeCenter");
        note->append_str(triangles ? "AMMT1" : "AMMC1");
        note->append_int(pair->a);
        note->append_int(pair->b);
        note->append_str(target.checksum);
        written.insert(target.owner);
      }
    }
    if (written.empty()) {
      return;
    }
    const std::string updated = "AMCS1:" + encoded(*root);
    if (updated.size() + 1 > max_bytes) {
      return;
    }
    std::string proof = fmt::format("AMMP1:{}:", triangles);
    for (const std::string &owner : written) {
      const Pair &pair = *pairs.at(owner);
      proof += fmt::format("{}/{}/{},", owner, pair.a, pair.b);
    }
    proof.pop_back();
    if (order) {
      IDP_AssignString(order, proof.c_str());
    }
    else {
      IDP_ReplaceInGroup(IDP_ID_system_properties_ensure(&mesh_id),
                         IDP_NewString(proof.c_str(), set_data::order.key));
    }
    IDP_AssignString(prop, updated.c_str());
  }
};
}  // namespace

bool set_data::face_bookmarks_valid(const IDProperty *prop)
{
  if (!prop || prop->len <= 8 || prop->len > max_bytes || !face_bookmarks.matches(prop)) {
    return false;
  }
  return read_directory(std::string(IDP_string_get(prop), prop->len - 1), true) != nullptr;
}

bool axismeld_merge_center(Object &object, BMesh &bm, const FunctionRef<bool()> merge)
{
  if (bm.totvertsel != 2 || bm.totvert > 8192 || bm.totedge > 16385 || bm.totface > 8192 ||
      !bm.totface || bm.totloop > 32770 || !ID_IS_EDITABLE(&object) ||
      ID_IS_OVERRIDE_LIBRARY(&object) || !object.data ||
      !ID_IS_EDITABLE(static_cast<ID *>(object.data)) ||
      ID_IS_OVERRIDE_LIBRARY(static_cast<ID *>(object.data)))
  {
    return merge();
  }
  const IDProperty *prop = directory(object);
  if (!prop) {
    return merge();
  }
  Pending pending;
  pending.prepare(bm, *prop);
  const int verts = bm.totvert, edges = bm.totedge, faces = bm.totface;
  const bool ok = merge();
  if (ok && !pending.targets.is_empty() && bm.totvert == verts - 1 &&
      bm.totedge == edges - 1 - pending.triangles && bm.totface == faces - pending.triangles)
  {
    pending.commit(object, bm);
  }
  return ok;
}
}  // namespace blender::ed::mesh
