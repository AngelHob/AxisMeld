/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup pybmesh
 */

#include <cstdint>
#include <cstring>

#include "BLI_array.hh"
#include "BLI_set.hh"
#include "BLI_string_ref.hh"
#include "BLI_threads.hh"
#include "BLI_vector.hh"

#include "BKE_customdata.hh"

#include "bmesh.hh"

#include "bmesh_py_axismeld.hh"
#include "bmesh_py_types.hh"
#include "bmesh_py_types_customdata.hh"

namespace blender {

static bool point_transfer_size(const int count)
{
  return count >= 100000 && count <= 1000000;
}

static bool tracking_key(PyObject *arg, StringRef &key)
{
  if (!PyUnicode_CheckExact(arg) || PyUnicode_GET_LENGTH(arg) != 39 || !PyUnicode_IS_ASCII(arg)) {
    return false;
  }
  /* Exact compact ASCII object, kept alive by the caller. */
  key = StringRef(reinterpret_cast<const char *>(PyUnicode_1BYTE_DATA(arg)), 39);
  if (!key.startswith(".axm_") || key[37] != '_' || !ELEM(key[38], 'p', 'e', 'f', 'w')) {
    return false;
  }
  for (int i = 5; i < 37; ++i) {
    if (!(('0' <= key[i] && key[i] <= '9') || ('a' <= key[i] && key[i] <= 'f'))) {
      return false;
    }
  }
  return true;
}

static bool tracking_location(BMesh &bm,
                              PyObject *arg,
                              StringRef &name,
                              CustomData *&data,
                              eCustomDataType &type,
                              char &htype)
{
  if (!tracking_key(arg, name)) {
    return false;
  }
  const char suffix = name[38];
  type = suffix == 'p' ? CD_PROP_FLOAT3 : CD_PROP_INT32;
  htype = suffix == 'p' ? BM_VERT : (suffix == 'e' ? BM_EDGE : BM_FACE);
  data = htype == BM_VERT ? &bm.vdata : (htype == BM_EDGE ? &bm.edata : &bm.pdata);
  return true;
}

/* Never mark an existing layer. A regular layers.new() with the exact same name
 * after removal is ordinary user data. The bit lives only on the edit layer. */
PyObject *bpy_bmlayercollection_axm_new_v1(BPy_BMLayerCollection *self, PyObject *arg)
{
  if (!BLI_thread_is_main()) {
    Py_RETURN_NONE;
  }
  BPY_BM_CHECK_OBJ(self);
  BMesh *bm = self->bm;
  const BPy_BMesh *wrapper = static_cast<const BPy_BMesh *>(bm->py_handle);
  if (!wrapper || !(wrapper->flag & BPY_BMFLAG_IS_WRAPPED)) {
    Py_RETURN_NONE;
  }
  StringRef name;
  CustomData *data;
  eCustomDataType type;
  char htype;
  if (!tracking_location(*bm, arg, name, data, type, htype) || htype != self->htype ||
      type != self->type)
  {
    Py_RETURN_NONE;
  }
  for (const CustomData *domain : {&bm->vdata, &bm->edata, &bm->pdata, &bm->ldata}) {
    if (CustomData_get_named_layer_index_notype(domain, name) != -1) {
      Py_RETURN_NONE;
    }
  }
  const int previous = CustomData_number_of_layers(data, type);
  BM_data_layer_add_named(bm, data, type, name);
  if (CustomData_number_of_layers(data, type) != previous + 1) {
    Py_RETURN_NONE;
  }
  const int index = CustomData_get_layer_index_n(data, type, previous);
  if (index < 0 || name != data->layers[index].name) {
    BM_data_layer_free_n(bm, data, type, previous);
    Py_RETURN_NONE;
  }
  PyObject *item = BPy_BMLayerItem_CreatePyObject(bm, htype, type, previous);
  if (!item) {
    BM_data_layer_free_n(bm, data, type, previous);
    return nullptr;
  }
  data->layers[index].flag |= CD_FLAG_BM_AXISMELD;
  return item;
}

static PyObject *layer_flag(BPy_BMesh *self, PyObject *arg, const eCustomDataLayer_Flag flag)
{
  if (!BLI_thread_is_main()) {
    Py_RETURN_FALSE;
  }
  BPY_BM_CHECK_OBJ(self);
  StringRef name;
  CustomData *data;
  eCustomDataType type;
  char htype;
  if (!(self->flag & BPY_BMFLAG_IS_WRAPPED) ||
      !tracking_location(*self->bm, arg, name, data, type, htype))
  {
    Py_RETURN_FALSE;
  }
  const int index = CustomData_get_named_layer_index(data, type, name);
  return PyBool_FromLong(index >= 0 && (data->layers[index].flag & flag));
}

PyObject *bpy_bmesh_axm_layer_owned_v1(BPy_BMesh *self, PyObject *arg)
{
  return layer_flag(self, arg, CD_FLAG_BM_AXISMELD);
}

PyObject *bpy_bmesh_axm_layer_user_v1(BPy_BMesh *self, PyObject *arg)
{
  return layer_flag(self, arg, CD_FLAG_BM_AXISMELD_USER);
}

/* Read-only AxisMeld transfer. Python still validates every identity, topology and
 * member. No element wrappers, index updates, geometry copies or retained pointers. */
static PyObject *read_data(BPy_BMesh *self, PyObject *arg, const int originals)
{
  if (!BLI_thread_is_main()) {
    Py_RETURN_NONE;
  }
  BPY_BM_CHECK_OBJ(self);
  BMesh *bm = self->bm;
  if (!(self->flag & BPY_BMFLAG_IS_WRAPPED) || bm->totedge < 0 || bm->totface < 0 ||
      bm->totloop < 0)
  {
    Py_RETURN_NONE;
  }
  const bool topology = arg == Py_None;
  if (originals != 0) {
    /* Only the identity stream can contain additional interpolated vertices. */
    if (topology || !point_transfer_size(originals) || bm->totvert <= originals ||
        bm->totvert > originals + 4096)
    {
      Py_RETURN_NONE;
    }
  }
  else if (!point_transfer_size(bm->totvert)) {
    Py_RETURN_NONE;
  }

  static_assert(sizeof(float) == 4);
  int offset = -1;
  if (!topology) {
    StringRef name;
    if (!tracking_key(arg, name) || name[38] != 'p') {
      Py_RETURN_NONE;
    }
    offset = CustomData_get_offset_named(&bm->vdata, CD_PROP_FLOAT3, name);
    if (offset < 0) {
      Py_RETURN_NONE;
    }
  }

  const uint64_t size = topology ?
                            1 + 8 * uint64_t(bm->totedge) +
                                4 * (uint64_t(bm->totface) + uint64_t(bm->totloop)) :
                            12 * uint64_t(bm->totvert);
  if (size > (64ull << 20)) {
    Py_RETURN_NONE;
  }
  PyObject *result = PyBytes_FromStringAndSize(nullptr, Py_ssize_t(size));
  if (!result) {
    return nullptr;
  }
  char *data = PyBytes_AS_STRING(result);
  const auto unavailable = [&]() -> PyObject * {
    Py_DECREF(result);
    Py_RETURN_NONE;
  };

  BMIter iter;
  BMVert *vert;
  int index = 0;
  BM_ITER_MESH (vert, &iter, bm, BM_VERTS_OF_MESH) {
    if (index >= bm->totvert || (topology && BM_elem_index_get(vert) != index)) {
      return unavailable();
    }
    if (!topology) {
      std::memcpy(data + 12 * index, BM_ELEM_CD_GET_VOID_P(vert, offset), 12);
    }
    ++index;
  }
  if (index != bm->totvert) {
    return unavailable();
  }
  if (!topology) {
    return result;
  }

  /* Match BM_VERTS_OF_EDGE and BM_VERTS_OF_FACE, including loop start and winding. */
  char *cursor = data + 1;
  const auto write_u32 = [&](uint32_t word) {
    for (int byte = 0; byte < 4; ++byte) {
      *cursor++ = char((word >> (byte * 8)) & 255);
    }
  };
  bool closed = bm->totface != 0;
  BMEdge *edge;
  index = 0;
  BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
    if (++index > bm->totedge) {
      return unavailable();
    }
    write_u32(BM_elem_index_get(edge->v1));
    write_u32(BM_elem_index_get(edge->v2));
    closed = closed && BM_edge_is_manifold(edge);
  }
  if (index != bm->totedge) {
    return unavailable();
  }

  BMFace *face;
  index = 0;
  int loops = 0;
  BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
    if (++index > bm->totface || face->len < 3 || face->len > bm->totloop - loops) {
      return unavailable();
    }
    write_u32(face->len);
    const BMLoop *first = BM_FACE_FIRST_LOOP(face);
    const BMLoop *loop = first;
    for (int i = 0; i < face->len; ++i) {
      if (!loop || (i && loop == first)) {
        return unavailable();
      }
      write_u32(BM_elem_index_get(loop->v));
      loop = loop->next;
    }
    if (loop != first) {
      return unavailable();
    }
    loops += face->len;
  }
  if (index != bm->totface || loops != bm->totloop || cursor != data + size) {
    return unavailable();
  }
  data[0] = char(closed);
  return result;
}

PyObject *bpy_bmesh_axm_read_v1(BPy_BMesh *self, PyObject *arg)
{
  return read_data(self, arg, 0);
}

PyObject *bpy_bmesh_axm_descendants_v1(BPy_BMesh *self, PyObject *args)
{
  PyObject *name, *count;
  if (!PyArg_UnpackTuple(args, "_axm_descendants_v1", 2, 2, &name, &count)) {
    return nullptr;
  }
  if (!PyLong_CheckExact(count)) {
    Py_RETURN_NONE;
  }
  int overflow;
  const long originals = PyLong_AsLongAndOverflow(count, &overflow);
  if (overflow || originals < 100000 || originals > 1000000) {
    Py_RETURN_NONE;
  }
  return read_data(self, name, int(originals));
}

/* Selection sets use traversal positions, including when vertex indices are dirty.
 * Do not allocate Python element layers, flush flags or update the edit mesh here. */
static PyObject *point_flags(BPy_BMesh *self, const bool selected_only)
{
  if (!BLI_thread_is_main()) {
    Py_RETURN_NONE;
  }
  BPY_BM_CHECK_OBJ(self);
  BMesh *bm = self->bm;
  if (!(self->flag & BPY_BMFLAG_IS_WRAPPED) || !point_transfer_size(bm->totvert)) {
    Py_RETURN_NONE;
  }
  PyObject *result = PyBytes_FromStringAndSize(nullptr, bm->totvert);
  if (!result) {
    return nullptr;
  }
  char *data = PyBytes_AS_STRING(result);
  BMIter iter;
  BMVert *vert;
  int count = 0;
  BM_ITER_MESH (vert, &iter, bm, BM_VERTS_OF_MESH) {
    if (count >= bm->totvert) {
      Py_DECREF(result);
      Py_RETURN_NONE;
    }
    const bool visible = !BM_elem_flag_test(vert, BM_ELEM_HIDDEN);
    data[count++] = char(visible && (!selected_only || BM_elem_flag_test(vert, BM_ELEM_SELECT)));
  }
  if (count != bm->totvert) {
    Py_DECREF(result);
    Py_RETURN_NONE;
  }
  return result;
}

PyObject *bpy_bmesh_axm_point_selection_v1(BPy_BMesh *self, PyObject * /*args*/)
{
  return point_flags(self, true);
}

PyObject *bpy_bmesh_axm_point_visibility_v1(BPy_BMesh *self, PyObject * /*args*/)
{
  return point_flags(self, false);
}

/* Only accept an already validated list of visible traversal positions. Mode, history
 * clearing, active face, selection flush and edit-mesh updates stay with the caller. */
PyObject *bpy_bmesh_axm_select_points_v1(BPy_BMesh *self, PyObject *arg)
{
  if (!BLI_thread_is_main()) {
    Py_RETURN_NONE;
  }
  BPY_BM_CHECK_OBJ(self);
  BMesh *bm = self->bm;
  if (!(self->flag & BPY_BMFLAG_IS_WRAPPED) || !point_transfer_size(bm->totvert) ||
      bm->selectmode != BM_VERT || bm->selected.last() || !PyList_CheckExact(arg) ||
      PyList_GET_SIZE(arg) > bm->totvert)
  {
    Py_RETURN_NONE;
  }

  Array<uint8_t> wanted(bm->totvert, uint8_t(0));
  int active = -1;
  for (Py_ssize_t i = 0; i < PyList_GET_SIZE(arg); ++i) {
    PyObject *item = PyList_GET_ITEM(arg, i);
    if (!PyLong_CheckExact(item)) {
      Py_RETURN_NONE;
    }
    int overflow;
    const long index = PyLong_AsLongAndOverflow(item, &overflow);
    if (overflow || index < 0 || index >= bm->totvert || wanted[index]) {
      Py_RETURN_NONE;
    }
    wanted[index] = 1;
    active = int(index);
  }

  BMIter iter;
  BMVert *vert;
  int index = 0;
  BM_ITER_MESH (vert, &iter, bm, BM_VERTS_OF_MESH) {
    if (index >= bm->totvert || (wanted[index] && BM_elem_flag_test(vert, BM_ELEM_HIDDEN))) {
      Py_RETURN_NONE;
    }
    ++index;
  }
  if (index != bm->totvert) {
    Py_RETURN_NONE;
  }

  BMVert *last = nullptr;
  index = 0;
  BM_ITER_MESH (vert, &iter, bm, BM_VERTS_OF_MESH) {
    BM_vert_select_set(bm, vert, wanted[index] != 0);
    if (index == active) {
      last = vert;
    }
    ++index;
  }
  if (last) {
    BM_select_history_store(bm, last);
  }
  Py_RETURN_TRUE;
}

/* Allocate a fresh V1 identity layer only. Existing attributes, including other domains
 * and types with that same name, are never valid destinations. */
PyObject *bpy_bmesh_axm_new_points_v1(BPy_BMesh *self, PyObject *args)
{
  if (!BLI_thread_is_main()) {
    Py_RETURN_NONE;
  }
  BPY_BM_CHECK_OBJ(self);
  PyObject *key, *selection;
  if (!PyArg_UnpackTuple(args, "_axm_new_points_v1", 2, 2, &key, &selection)) {
    return nullptr;
  }
  BMesh *bm = self->bm;
  StringRef name;
  if (!(self->flag & BPY_BMFLAG_IS_WRAPPED) || !point_transfer_size(bm->totvert) ||
      !tracking_key(key, name) || name[38] != 'p' || !PyBytes_CheckExact(selection) ||
      PyBytes_GET_SIZE(selection) != bm->totvert)
  {
    Py_RETURN_NONE;
  }
  for (const CustomData *data : {&bm->vdata, &bm->edata, &bm->pdata, &bm->ldata}) {
    if (CustomData_get_named_layer_index_notype(data, name) != -1) {
      Py_RETURN_NONE;
    }
  }
  const char *flags = PyBytes_AS_STRING(selection);
  BMIter iter;
  BMVert *vert;
  int index = 0;
  uint32_t count = 0;
  BM_ITER_MESH (vert, &iter, bm, BM_VERTS_OF_MESH) {
    if (index >= bm->totvert || (flags[index] != 0 && flags[index] != 1)) {
      Py_RETURN_NONE;
    }
    count += uint32_t(flags[index++]);
  }
  if (index != bm->totvert || count == 0) {
    Py_RETURN_NONE;
  }

  uint32_t salt = 0;
  for (int i = 5; i < 11; ++i) {
    const char c = name[i];
    salt = (salt << 4) | uint32_t(c <= '9' ? c - '0' : c - 'a' + 10);
  }
  const int previous = CustomData_number_of_layers(&bm->vdata, CD_PROP_FLOAT3);
  BM_data_layer_add_named(bm, &bm->vdata, CD_PROP_FLOAT3, name);
  if (CustomData_number_of_layers(&bm->vdata, CD_PROP_FLOAT3) != previous + 1) {
    Py_RETURN_NONE;
  }
  const int added = CustomData_get_layer_index_n(&bm->vdata, CD_PROP_FLOAT3, previous);
  if (added < 0 || name != bm->vdata.layers[added].name) {
    BM_data_layer_free_n(bm, &bm->vdata, CD_PROP_FLOAT3, previous);
    Py_RETURN_NONE;
  }
  const int offset = bm->vdata.layers[added].offset;
  bm->vdata.layers[added].flag |= CD_FLAG_BM_AXISMELD;

  /* Match component_tracking._encode exactly. Both squares and their sum are
   * representable in float32. Python reads the new layer back before publishing. */
  uint32_t member = 0, other = count;
  index = 0;
  BM_ITER_MESH (vert, &iter, bm, BM_VERTS_OF_MESH) {
    const uint32_t identity = flags[index++] ? member++ : other++;
    const uint32_t code = ((identity ^ salt) * 0x9e3779u) & 0xffffffu;
    const int x = int(code & 4095u) - 2048;
    const int y = int(code >> 12) - 2048;
    float *dest = *BM_ELEM_CD_GET_FLOAT3_P(vert, offset);
    dest[0] = float(x);
    dest[1] = float(y);
    dest[2] = float(x * x + y * y + 1);
  }
  Py_RETURN_TRUE;
}

/* Drawing modeling menus must not allocate temporary Python element layers.
 * Mesh selection totals alone include flags left on hidden elements by scripts. */
PyObject *bpy_bmesh_axm_selection_v1(BPy_BMesh *self, PyObject * /*args*/)
{
  if (!BLI_thread_is_main()) {
    Py_RETURN_NONE;
  }
  BPY_BM_CHECK_OBJ(self);
  if (!(self->flag & BPY_BMFLAG_IS_WRAPPED)) {
    Py_RETURN_NONE;
  }
  BMesh *bm = self->bm;
  const auto visible_selected = [](const BMElem *element) {
    return BM_elem_flag_test(element, BM_ELEM_SELECT | BM_ELEM_HIDDEN) == BM_ELEM_SELECT;
  };
  const auto count = [&](const char iterator) {
    int total = 0;
    BMIter iter;
    BMElem *elem;
    BM_ITER_MESH (elem, &iter, bm, iterator) {
      total += int(visible_selected(elem));
    }
    return total;
  };
  const BMEditSelection *last = bm->selected.last();
  const bool active = last && last->ele->head.htype == BM_VERT && visible_selected(last->ele);
  return Py_BuildValue("(iiiO)",
                       count(BM_VERTS_OF_MESH),
                       count(BM_EDGES_OF_MESH),
                       count(BM_FACES_OF_MESH),
                       active ? Py_True : Py_False);
}

/* These tests mirror modeling_mesh_ops on a single edit cage. They deliberately
 * use local storage: menu polling must not change tags, indices or history. */
namespace {
template<typename T> bool menu_selected(const T *elem)
{
  return BM_elem_flag_test(elem, BM_ELEM_SELECT | BM_ELEM_HIDDEN) == BM_ELEM_SELECT;
}

bool menu_edge_groups(BMesh *bm)
{
  Set<BMVert *> reached;
  Vector<BMVert *> pending;
  BMIter all;
  BMEdge *edge;
  BM_ITER_MESH (edge, &all, bm, BM_EDGES_OF_MESH) {
    if (!menu_selected(edge)) {
      continue;
    }
    if (!reached.is_empty()) {
      if (!reached.contains(edge->v1)) {
        return true; /* A second group is sufficient. */
      }
      continue;
    }
    reached.add(edge->v1);
    pending.append(edge->v1);
    while (!pending.is_empty()) {
      BMVert *vert = pending.pop_last();
      BMIter disk;
      BMEdge *linked;
      BM_ITER_ELEM (linked, &disk, vert, BM_EDGES_OF_VERT) {
        if (menu_selected(linked)) {
          BMVert *next = BM_edge_other_vert(linked, vert);
          if (reached.add(next)) {
            pending.append(next);
          }
        }
      }
    }
  }
  return false;
}

bool menu_connect_path(BMesh *bm)
{
  BMVert *first = nullptr, *last = nullptr, *vert;
  BMIter all;
  BM_ITER_MESH (vert, &all, bm, BM_VERTS_OF_MESH) {
    if (!menu_selected(vert)) {
      continue;
    }
    if (!first) {
      first = vert;
    }
    else if (!last) {
      last = vert;
    }
    else {
      /* Three or more vertices require a uniform visible history of vertices
       * or edges. Do not convert the selection to a different domain. */
      int count = 0;
      char type = 0;
      for (const BMEditSelection &step : bm->selected) {
        if (menu_selected(step.ele)) {
          if (step.htype == BM_FACE || (type && type != step.htype)) {
            return false;
          }
          type = step.htype;
          count++;
        }
      }
      return count >= 2;
    }
  }
  if (!last || BM_edge_exists(first, last)) {
    return false;
  }
  Set<BMVert *> reached;
  Vector<BMVert *> pending;
  reached.add(first);
  pending.append(first);
  while (!pending.is_empty()) {
    BMVert *current = pending.pop_last();
    BMIter disk;
    BMEdge *edge;
    BM_ITER_ELEM (edge, &disk, current, BM_EDGES_OF_VERT) {
      if (!edge->l || BM_elem_flag_test(edge, BM_ELEM_HIDDEN)) {
        continue;
      }
      BMVert *next = BM_edge_other_vert(edge, current);
      if (!BM_elem_flag_test(next, BM_ELEM_HIDDEN) && reached.add(next)) {
        if (next == last) {
          return true;
        }
        pending.append(next);
      }
    }
  }
  return false;
}
}  // namespace

/* A preview needs only the selection counts. Wrapping a single element for
 * Python can add and release a custom-data layer on the entire domain. */
PyObject *bpy_bmesh_axm_menu_preview_v1(BPy_BMesh *self, PyObject *args)
{
  int domain, index;
  if (!PyArg_ParseTuple(args, "ii:_axm_menu_preview_v1", &domain, &index)) {
    return nullptr;
  }
  if (!BLI_thread_is_main() || !(self->flag & BPY_BMFLAG_IS_WRAPPED) || index < 0) {
    Py_RETURN_NONE;
  }
  BPY_BM_CHECK_OBJ(self);
  BMesh *bm = self->bm;
  if (domain == 0 && index < bm->totvert) {
    BMVert *vert = BM_vert_at_index_find_or_table(bm, index);
    if (vert && !BM_elem_flag_test(vert, BM_ELEM_HIDDEN)) {
      return Py_BuildValue("(iii)", 1, 0, 0);
    }
  }
  else if (domain == 1 && index < bm->totedge) {
    BMEdge *edge = BM_edge_at_index_find_or_table(bm, index);
    if (edge && !BM_elem_flag_test(edge, BM_ELEM_HIDDEN)) {
      return Py_BuildValue("(iii)", 2, 1, 0);
    }
  }
  else if (domain == 2 && index < bm->totface) {
    BMFace *face = BM_face_at_index_find_or_table(bm, index);
    if (face && !BM_elem_flag_test(face, BM_ELEM_HIDDEN)) {
      return Py_BuildValue("(iii)", face->len, face->len, 1);
    }
  }
  Py_RETURN_NONE;
}

PyObject *bpy_bmesh_axm_menu_query_v1(BPy_BMesh *self, PyObject *arg)
{
  if (!BLI_thread_is_main() || !PyUnicode_CheckExact(arg) || !PyUnicode_IS_ASCII(arg)) {
    Py_RETURN_NONE;
  }
  BPY_BM_CHECK_OBJ(self);
  if (!(self->flag & BPY_BMFLAG_IS_WRAPPED)) {
    Py_RETURN_NONE;
  }
  const StringRef query(reinterpret_cast<const char *>(PyUnicode_1BYTE_DATA(arg)),
                        PyUnicode_GET_LENGTH(arg));
  BMesh *bm = self->bm;
  if (query == "ANY_SELECTED") {
    /* Unlike explicit modeling commands, a pointer preview must also reject
     * hidden selections. Inspect the flags just as the Python fallback does. */
    for (const char domain : {BM_VERTS_OF_MESH, BM_EDGES_OF_MESH, BM_FACES_OF_MESH}) {
      BMIter iter;
      BMElem *elem;
      BM_ITER_MESH (elem, &iter, bm, domain) {
        if (BM_elem_flag_test(elem, BM_ELEM_SELECT)) {
          Py_RETURN_TRUE;
        }
      }
    }
    Py_RETURN_FALSE;
  }
  if (query == "EDGE_ROTATE") {
    BMEdge *edge;
    BMIter iter;
    BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
      if (menu_selected(edge) && BM_edge_is_manifold(edge)) {
        Py_RETURN_TRUE;
      }
    }
    Py_RETURN_FALSE;
  }
  if (query == "BRIDGE") {
    return PyBool_FromLong(menu_edge_groups(bm));
  }
  if (query == "CONNECT_PATH") {
    return PyBool_FromLong(menu_connect_path(bm));
  }
  Py_RETURN_NONE;
}

/* Transfer only reserved edge, face and witness labels, in BMesh iteration order.
 * The consumer validates membership and provenance before using these signed values. */
PyObject *bpy_bmesh_axm_labels_v1(BPy_BMesh *self, PyObject *arg)
{
  if (!BLI_thread_is_main()) {
    Py_RETURN_NONE;
  }
  BPY_BM_CHECK_OBJ(self);
  if (!(self->flag & BPY_BMFLAG_IS_WRAPPED) || !PyUnicode_CheckExact(arg) ||
      PyUnicode_GET_LENGTH(arg) != 39 || !PyUnicode_IS_ASCII(arg))
  {
    Py_RETURN_NONE;
  }
  Py_ssize_t length;
  const char *name = PyUnicode_AsUTF8AndSize(arg, &length);
  if (!name) {
    return nullptr;
  }
  const StringRef key(name, length);
  if (length != 39 || !key.startswith(".axm_") || name[37] != '_' ||
      !ELEM(name[38], 'e', 'f', 'w'))
  {
    Py_RETURN_NONE;
  }
  for (int i = 5; i < 37; ++i) {
    if (!(('0' <= name[i] && name[i] <= '9') || ('a' <= name[i] && name[i] <= 'f'))) {
      Py_RETURN_NONE;
    }
  }

  BMesh *bm = self->bm;
  const bool edges = name[38] == 'e';
  const int count = edges ? bm->totedge : bm->totface;
  if (bm->totvert < 0 || bm->totvert > 1000000 || count < 0 || uint64_t(count) * 4 > (64ull << 20))
  {
    Py_RETURN_NONE;
  }
  const int offset = CustomData_get_offset_named(
      edges ? &bm->edata : &bm->pdata, CD_PROP_INT32, key);
  if (offset < 0) {
    Py_RETURN_NONE;
  }

  static_assert(sizeof(int) == 4);
  PyObject *result = PyBytes_FromStringAndSize(nullptr, Py_ssize_t(count) * 4);
  if (!result) {
    return nullptr;
  }
  char *cursor = PyBytes_AS_STRING(result);
  BMIter iter;
  BMElem *elem;
  int index;
  BM_ITER_MESH_INDEX (elem, &iter, bm, edges ? BM_EDGES_OF_MESH : BM_FACES_OF_MESH, index) {
    if (index >= count) {
      Py_DECREF(result);
      Py_RETURN_NONE;
    }
    const uint32_t word = uint32_t(BM_ELEM_CD_GET_INT(elem, offset));
    for (int byte = 0; byte < 4; ++byte) {
      *cursor++ = char((word >> (byte * 8)) & 255);
    }
  }
  if (index != count) {
    Py_DECREF(result);
    Py_RETURN_NONE;
  }
  return result;
}

}  // namespace blender
