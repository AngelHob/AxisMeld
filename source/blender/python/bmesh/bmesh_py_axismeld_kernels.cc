/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-FileCopyrightText: Brandon Gutowski
 *
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * Quad Draw boundary behavior adapted from quad_geometry.py; see its source attribution.
 */
#include <Python.h>

#include "AXM_corner_glyphs.hh"
#include "AXM_mesh_kernels.hh"

#include "../mathutils/mathutils.hh"
#include "bmesh.hh"
#include "bmesh_py_types.hh"

#include "bmesh_py_axismeld_kernels.hh"

namespace blender {
namespace {

static PyObject *error(const char *message)
{
  if (!PyErr_Occurred()) {
    PyErr_SetString(PyExc_ValueError, message);
  }
  return nullptr;
}

static BMesh *mesh_from(PyObject *obj)
{
  return BPy_BMesh_Check(obj) ? reinterpret_cast<BPy_BMesh *>(obj)->bm : nullptr;
}

static bool vectors_to_dict(PyObject *out, PyObject *key, const float3 &value)
{
  if (!key) {
    return false;
  }
  PyObject *point = Vector_CreatePyObject(value, 3, nullptr);
  const bool ok = point && PyDict_SetItem(out, key, point) == 0;
  Py_DECREF(key);
  Py_XDECREF(point);
  return ok;
}

static PyObject *points_to_py(BMesh *bm, const axismeld::Positions &positions)
{
  PyObject *out = PyDict_New();
  if (!out) {
    return nullptr;
  }
  for (auto item : positions.items()) {
    if (!vectors_to_dict(out, BPy_BMVert_CreatePyObject(bm, item.key), item.value)) {
      Py_DECREF(out);
      return nullptr;
    }
  }
  return out;
}

static PyObject *py_relax(PyObject *, PyObject *args)
{
  PyObject *weights, *positions;
  float strength;
  if (!PyArg_ParseTuple(
          args, "O!fO!", &PyDict_Type, &weights, &strength, &PyDict_Type, &positions))
  {
    return nullptr;
  }
  BMesh *bm = nullptr;
  if (!std::isfinite(strength)) {
    return error("Invalid relax strength");
  }
  Map<BMVert *, float> factors;
  axismeld::Positions coords;
  for (PyObject *dict : {positions, weights}) {
    Py_ssize_t pos = 0;
    PyObject *key, *value;
    while (PyDict_Next(dict, &pos, &key, &value)) {
      if (!BPy_BMVert_Check(key)) {
        return error("Expected BMVert keys");
      }
      auto *item = reinterpret_cast<BPy_BMVert *>(key);
      if (!item->bm || !item->v || (bm && item->bm != bm)) {
        return error("Expected live vertices of one mesh");
      }
      bm = item->bm;
      if (dict == weights) {
        const float w = float(PyFloat_AsDouble(value));
        if (PyErr_Occurred()) {
          return nullptr;
        }
        if (!std::isfinite(w)) {
          return error("Invalid relax weight");
        }
        factors.add(item->v, w);
      }
      else {
        float3 p;
        if (mathutils_array_parse(p, 3, 3, value, "position") < 0) {
          return nullptr;
        }
        if (!is_finite_v3(p)) {
          return error("Invalid relax position");
        }
        coords.add(item->v, p);
      }
    }
  }
  return points_to_py(bm, axismeld::quad_relax(factors, strength, coords));
}

static bool read_edges(BMesh *bm, PyObject *items, Vector<BMEdge *> &edges)
{
  Set<BMEdge *> seen;
  for (Py_ssize_t i = 0; i < PyTuple_GET_SIZE(items); i++) {
    PyObject *item = PyTuple_GET_ITEM(items, i);
    if (!BPy_BMEdge_Check(item)) {
      return false;
    }
    auto *edge = reinterpret_cast<BPy_BMEdge *>(item);
    if (!edge->bm || edge->bm != bm || !edge->e) {
      return false;
    }
    if (seen.add(edge->e)) {
      edges.append(edge->e);
    }
  }
  return true;
}

static PyObject *py_flow(PyObject *, PyObject *args)
{
  PyObject *obj, *items;
  float strength;
  if (!PyArg_ParseTuple(args, "OO!f", &obj, &PyTuple_Type, &items, &strength)) {
    return nullptr;
  }
  BMesh *bm = mesh_from(obj);
  Vector<BMEdge *> edges;
  if (!bm || !read_edges(bm, items, edges)) {
    return error("Expected live edges on the given mesh");
  }
  axismeld::Positions changes;
  if (const char *issue = axismeld::edge_flow(edges, strength, changes)) {
    return error(issue);
  }
  return points_to_py(bm, changes);
}

static PyObject *py_adjacent(PyObject *, PyObject *args)
{
  PyObject *obj, *items;
  int right;
  if (!PyArg_ParseTuple(args, "OO!p", &obj, &PyTuple_Type, &items, &right)) {
    return nullptr;
  }
  BMesh *bm = mesh_from(obj);
  Vector<BMEdge *> edges;
  if (!bm || !read_edges(bm, items, edges)) {
    return error("Expected live edges on the given mesh");
  }
  auto target = axismeld::adjacent_loop(bm, edges, right);
  if (target.is_empty()) {
    Py_RETURN_NONE;
  }
  PyObject *out = PyList_New(target.size());
  if (!out) {
    return nullptr;
  }
  for (const int i : target.index_range()) {
    PyObject *edge = BPy_BMEdge_CreatePyObject(bm, target[i]);
    if (!edge) {
      Py_DECREF(out);
      return nullptr;
    }
    PyList_SET_ITEM(out, i, edge);
  }
  return out;
}

static PyObject *py_flip(PyObject *, PyObject *args)
{
  PyObject *obj;
  int axis;
  if (!PyArg_ParseTuple(args, "Oi", &obj, &axis)) {
    return nullptr;
  }
  BMesh *bm = mesh_from(obj);
  if (!bm || axis < 0 || axis > 2) {
    return error("Expected a live mesh and axis 0, 1 or 2");
  }
  axismeld::Positions changes;
  if (const char *issue = axismeld::flip_mesh(bm, axis, changes)) {
    return error(issue);
  }
  return points_to_py(bm, changes);
}

static PyObject *py_mirror(PyObject *, PyObject *args)
{
  PyObject *items, *locked;
  int axis, reverse;
  if (!PyArg_ParseTuple(args, "O!Oip", &PyList_Type, &items, &locked, &axis, &reverse)) {
    return nullptr;
  }
  if (!PyAnySet_Check(locked) || axis < 0 || axis > 2 || PyList_GET_SIZE(items) > INT_MAX) {
    return error("Invalid mirror inputs");
  }
  Vector<axismeld::MirrorCorner> corners;
  corners.reserve(PyList_GET_SIZE(items));
  for (Py_ssize_t i = 0; i < PyList_GET_SIZE(items); i++) {
    PyObject *row = PyList_GET_ITEM(items, i);
    axismeld::MirrorCorner corner;
    if (!PyTuple_Check(row) || PyTuple_GET_SIZE(row) != 4 ||
        mathutils_array_parse(corner.point, 3, 3, PyTuple_GET_ITEM(row, 1), "point") < 0 ||
        mathutils_array_parse(corner.center, 3, 3, PyTuple_GET_ITEM(row, 2), "center") < 0)
    {
      return error("Invalid mirror corner");
    }
    const int selected = PyObject_IsTrue(PyTuple_GET_ITEM(row, 3));
    const int stored = PySet_Contains(locked, PyTuple_GET_ITEM(row, 0));
    if (selected < 0 || stored < 0) {
      return nullptr;
    }
    corner.source = selected && stored;
    corners.append(corner);
  }
  Map<int, int> pairs;
  if (const char *issue = axismeld::mirror_normals(corners, axis, reverse, pairs)) {
    return error(issue);
  }
  PyObject *out = PyList_New(pairs.size());
  if (!out) {
    return nullptr;
  }
  int index = 0;
  for (auto pair : pairs.items()) {
    PyObject *row = Py_BuildValue("(ii)", pair.key, pair.value);
    if (!row) {
      Py_DECREF(out);
      return nullptr;
    }
    PyList_SET_ITEM(out, index++, row);
  }
  return out;
}

static PyObject *py_box(PyObject *, PyObject *args)
{
  PyObject *visible;
  double a, b, x, y;
  if (!PyArg_ParseTuple(args, "O!dddd", &PyDict_Type, &visible, &a, &b, &x, &y)) {
    return nullptr;
  }
  if (!(std::isfinite(a) && std::isfinite(b) && std::isfinite(x) && std::isfinite(y))) {
    return error("Invalid box corners");
  }
  PyObject *out = PySet_New(nullptr);
  if (!out) {
    return nullptr;
  }
  const std::pair<double, double> xx = std::minmax(a, x), yy = std::minmax(b, y);
  Py_ssize_t pos = 0;
  PyObject *key, *pixel;
  while (PyDict_Next(visible, &pos, &key, &pixel)) {
    double px, py, z;
    if (!PyTuple_Check(pixel) || !PyArg_ParseTuple(pixel, "ddd", &px, &py, &z) ||
        !(std::isfinite(px) && std::isfinite(py) && std::isfinite(z)))
    {
      Py_DECREF(out);
      return error("Invalid projected corner");
    }
    if (axismeld::box_corner(xx, yy, px, py) && PySet_Add(out, key) < 0) {
      Py_DECREF(out);
      return nullptr;
    }
  }
  return out;
}

static PyObject *py_normals(PyObject *, PyObject *args)
{
  PyObject *obj;
  const char *mode;
  if (!PyArg_ParseTuple(args, "Os", &obj, &mode)) {
    return nullptr;
  }
  BMesh *bm = mesh_from(obj);
  if (BPy_BMLoop_Check(obj)) {
    bm = reinterpret_cast<BPy_BMLoop *>(obj)->bm;
  }
  StringRef action(mode);
  const bool edge = ELEM(action, "SMALL_FACE", "LARGE_FACE");
  if (!bm || (!edge && !ELEM(action, "SMOOTH", "BEVEL", "INFLATE", "FLAT"))) {
    return error("Invalid normal operation");
  }
  axismeld::Directions directions;
  if (!(edge ? axismeld::edge_directions(bm, action == "SMALL_FACE", directions) :
               axismeld::face_directions(bm, action, directions)))
  {
    return error("The selected geometry has no unique normal direction");
  }
  PyObject *out = PyDict_New();
  if (!out) {
    return nullptr;
  }
  for (auto item : directions.items()) {
    if (!vectors_to_dict(out, BPy_BMLoop_CreatePyObject(bm, item.key), item.value)) {
      Py_DECREF(out);
      return nullptr;
    }
  }
  return out;
}

}  // namespace


namespace {
template<int N>
static bool read_matrix(PyObject *rows, MatBase<float, N, N> &out, bool transpose = false)
{
  if (!PyTuple_Check(rows) || PyTuple_GET_SIZE(rows) != N) {
    return false;
  }
  for (int i = 0; i < N; i++) {
    if (mathutils_array_parse(out[i], N, N, PyTuple_GET_ITEM(rows, i), "matrix") < 0) {
      return false;
    }
    for (int j = 0; j < N; j++) {
      if (!std::isfinite(out[i][j])) {
        return false;
      }
    }
  }
  if (!transpose) {
    out = math::transpose(out);
  }
  return true;
}

static PyObject *py_transform(PyObject *, PyObject *args)
{
  PyObject *rows, *matrix, *offset;
  float angle, factor;
  int axis, pivot;
  if (!PyArg_ParseTuple(args,
                        "O!OOffii",
                        &PyTuple_Type,
                        &rows,
                        &matrix,
                        &offset,
                        &angle,
                        &factor,
                        &axis,
                        &pivot))
  {
    return nullptr;
  }
  float3x3 linear, inverse;
  float3 delta;
  if (!std::isfinite(angle) || !std::isfinite(factor) || axis < 0 || axis > 2 || pivot < -1 ||
      pivot > 1 || !read_matrix(matrix, linear) || !invert_m3_m3(inverse.ptr(), linear.ptr()) ||
      mathutils_array_parse(delta, 3, 3, offset, "offset") < 0 || !is_finite_v3(delta))
  {
    return error("Invalid component transformation");
  }
  Map<PyObject *, axismeld::ComponentDelta> results;
  BMesh *bm = nullptr;
  for (Py_ssize_t i = 0; i < PyTuple_GET_SIZE(rows); i++) {
    PyObject *row = PyTuple_GET_ITEM(rows, i);
    if (!PyTuple_Check(row) || PyTuple_GET_SIZE(row) != 5) {
      return error("Invalid component row");
    }
    PyObject *verts = PyTuple_GET_ITEM(row, 1), *coords = PyTuple_GET_ITEM(row, 2);
    if (!PyTuple_Check(verts) || !PyTuple_Check(coords) ||
        PyTuple_GET_SIZE(verts) != PyTuple_GET_SIZE(coords) || pivot >= PyTuple_GET_SIZE(coords))
    {
      return error("Invalid component coordinates");
    }
    float3 origin;
    float3x3 axes;
    PyObject *center = pivot < 0 ? PyTuple_GET_ITEM(row, 3) : PyTuple_GET_ITEM(coords, pivot);
    if (mathutils_array_parse(origin, 3, 3, center, "origin") < 0 ||
        !read_matrix(PyTuple_GET_ITEM(row, 4), axes, true))
    {
      return error("Invalid component frame");
    }
    const auto op = axismeld::transform_components(
        linear, inverse, axes, origin, delta, angle, factor, axis);
    for (Py_ssize_t j = 0; j < PyTuple_GET_SIZE(verts); j++) {
      PyObject *vert = PyTuple_GET_ITEM(verts, j);
      if (!BPy_BMVert_Check(vert)) {
        return error("Expected a vertex");
      }
      auto *wrapper = reinterpret_cast<BPy_BMVert *>(vert);
      if (!wrapper->bm || !wrapper->v || (bm && bm != wrapper->bm)) {
        return error("Expected live vertices of one mesh");
      }
      bm = wrapper->bm;
      float3 p;
      if (mathutils_array_parse(p, 3, 3, PyTuple_GET_ITEM(coords, j), "point") < 0) {
        return nullptr;
      }
      axismeld::accumulate_component(op, p, results.lookup_or_add_default(vert));
    }
  }
  PyObject *out = PyList_New(0);
  if (!out) {
    return nullptr;
  }
  for (auto item : results.items()) {
    const auto &value = item.value;
    const float3 point = value.co + value.accumulated / float(value.count);
    if (!is_finite_v3(point)) {
      Py_DECREF(out);
      return error("Invalid transformed coordinate");
    }
    if (point != value.co) {
      PyObject *row = Py_BuildValue("(O(fff)(fff))",
                                    item.key,
                                    value.co.x,
                                    value.co.y,
                                    value.co.z,
                                    point.x,
                                    point.y,
                                    point.z);
      if (!row || PyList_Append(out, row) < 0) {
        Py_XDECREF(row);
        Py_DECREF(out);
        return nullptr;
      }
      Py_DECREF(row);
    }
  }
  return out;
}

static PyObject *py_corner_glyphs(PyObject *, PyObject *args)
{
  PyObject *items;
  double radius, scale;
  int outline;
  if (!PyArg_ParseTuple(args, "O!ddp:axismeld_corner_glyphs", &PyTuple_Type, &items, &radius, &scale,
                        &outline))
  {
    return nullptr;
  }
  const Py_ssize_t count = PyTuple_GET_SIZE(items);
  if (count > axismeld::corner_glyph_limit) {
    return error("Too many corner markers");
  }
  std::vector<axismeld::CornerGlyph> markers;
  markers.reserve(count);
  for (Py_ssize_t i = 0; i < count; i++) {
    PyObject *row = PyTuple_GET_ITEM(items, i);
    axismeld::CornerGlyph marker;
    double depth;
    if (!PyTuple_Check(row) ||
        !PyArg_ParseTuple(row, "(ddd)(dd)", &marker.x, &marker.y, &depth, &marker.dx, &marker.dy) ||
        !std::isfinite(depth))
    {
      return error("Invalid projected corner");
    }
    markers.push_back(marker);
  }
  axismeld::CornerGlyphMesh mesh;
  if (!axismeld::corner_glyphs(markers, radius, scale, outline != 0, mesh)) {
    return error("Invalid corner glyph geometry");
  }
  const auto bytes = [](const auto &rows) -> PyObject * {
    static_assert(sizeof(rows.front()) == 12);
    return PyBytes_FromStringAndSize(reinterpret_cast<const char *>(rows.data()),
                                     Py_ssize_t(rows.size() * sizeof(rows.front())));
  };
  return Py_BuildValue("NN", bytes(mesh.vertices), bytes(mesh.triangles));
}


static PyObject *py_project(PyObject *, PyObject *args)
{
  PyObject *markers, *matrix;
  float w, h, scale;
  if (!PyArg_ParseTuple(args, "O!Offf", &PyDict_Type, &markers, &matrix, &w, &h, &scale)) {
    return nullptr;
  }
  float4x4 proj;
  if (!(w > 0 && h > 0 && scale > 0 && std::isfinite(w) && std::isfinite(h) &&
        std::isfinite(scale)) ||
      !read_matrix(matrix, proj))
  {
    return error("Invalid view matrix");
  }
  PyObject *out = PyList_New(0);
  if (!out) {
    return nullptr;
  }
  Py_ssize_t pos = 0;
  PyObject *key, *value;
  while (PyDict_Next(markers, &pos, &key, &value)) {
    float3 origin, guide;
    if (!PyTuple_Check(value) || PyTuple_GET_SIZE(value) != 3 ||
        mathutils_array_parse(guide, 3, 3, PyTuple_GET_ITEM(value, 0), "guide") < 0 ||
        mathutils_array_parse(origin, 3, 3, PyTuple_GET_ITEM(value, 2), "origin") < 0)
    {
      Py_DECREF(out);
      return error("Invalid marker coordinates");
    }
    axismeld::Marker marker;
    if (!axismeld::project_corner(proj, origin, guide, w, h, scale, marker)) {
      continue;
    }
    PyObject *row = Py_BuildValue("(OON(fff)(ff))",
                                  key,
                                  PyTuple_GET_ITEM(value, 1),
                                  Vector_CreatePyObject(marker.position, 3, nullptr),
                                  marker.pixel.x,
                                  marker.pixel.y,
                                  marker.pixel.z,
                                  marker.tail.x,
                                  marker.tail.y);
    if (!row || PyList_Append(out, row) < 0) {
      Py_XDECREF(row);
      Py_DECREF(out);
      return nullptr;
    }
    Py_DECREF(row);
  }
  return out;
}

static PyObject *py_pick(PyObject *, PyObject *args)
{
  PyObject *visible, *grid;
  double x, y, radius;
  if (!PyArg_ParseTuple(
          args, "O!O!ddd", &PyDict_Type, &visible, &PyDict_Type, &grid, &x, &y, &radius))
  {
    return nullptr;
  }
  if (!(radius > 0 && std::isfinite(radius) && std::abs(x / radius) < INT_MAX - 2 &&
        std::abs(y / radius) < INT_MAX - 2))
  {
    return error("Invalid pick position");
  }
  const int col = int(std::floor(x / radius)), row = int(std::floor(y / radius));
  PyObject *best = nullptr;
  axismeld::CornerPick pick{x, y, radius * radius};
  for (int i = col - 1; i <= col + 1; i++) {
    for (int j = row - 1; j <= row + 1; j++) {
      PyObject *cell = Py_BuildValue("(ii)", i, j);
      if (!cell) {
        return nullptr;
      }
      PyObject *keys = PyDict_GetItem(grid, cell);
      Py_DECREF(cell);
      if (!keys || !PyList_Check(keys)) {
        continue;
      }
      for (Py_ssize_t k = 0; k < PyList_GET_SIZE(keys); k++) {
        PyObject *key = PyList_GET_ITEM(keys, k);
        PyObject *pixel = PyDict_GetItem(visible, key);
        double px, py, z;
        if (!pixel || !PyTuple_Check(pixel) || !PyArg_ParseTuple(pixel, "ddd", &px, &py, &z) ||
            !(std::isfinite(px) && std::isfinite(py) && std::isfinite(z)))
        {
          return error("Invalid projected corner");
        }
        if (axismeld::pick_corner(
                pick, px, py, z, [&]() { return PyObject_RichCompareBool(key, best, Py_LT) > 0; }))
        {
          best = key;
        }
      }
    }
  }
  if (PyErr_Occurred()) {
    return nullptr;
  }
  return Py_NewRef(best ? best : Py_None);
}

static bool read_points(PyObject *items, Vector<float3> &points)
{
  if (!PyList_Check(items)) {
    return false;
  }
  points.reserve(PyList_GET_SIZE(items));
  for (Py_ssize_t i = 0; i < PyList_GET_SIZE(items); i++) {
    float3 p;
    if (mathutils_array_parse(p, 3, 3, PyList_GET_ITEM(items, i), "coordinates") < 0 ||
        !is_finite_v3(p))
    {
      return false;
    }
    points.append(p);
  }
  return true;
}

static bool read_triangles(PyObject *items, Vector<int3> &triangles, int64_t size)
{
  if (!PyList_Check(items) || PyList_GET_SIZE(items) > INT_MAX) {
    return false;
  }
  for (Py_ssize_t i = 0; i < PyList_GET_SIZE(items); i++) {
    int3 t;
    PyObject *tri = PyList_GET_ITEM(items, i);
    if (!PyTuple_Check(tri) || !PyArg_ParseTuple(tri, "iii", &t.x, &t.y, &t.z) ||
        math::reduce_min(t) < 0 || math::reduce_max(t) >= size)
    {
      return false;
    }
    triangles.append(t);
  }
  return true;
}

static PyObject *py_transfer(PyObject *, PyObject *args)
{
  PyObject *src, *src_tris, *normals, *dst, *dst_tris;
  int uv;
  if (!PyArg_ParseTuple(args, "OOOOOp", &src, &src_tris, &normals, &dst, &dst_tris, &uv)) {
    return nullptr;
  }
  axismeld::TransferSource source;
  Vector<float3> coords;
  Vector<int3> triangles;
  if (!read_points(src, source.coords) || !read_points(normals, source.normals) ||
      source.coords.size() != source.normals.size() || !read_points(dst, coords) ||
      !read_triangles(src_tris, source.triangles, source.coords.size()) ||
      source.triangles.is_empty() || !read_triangles(dst_tris, triangles, coords.size()))
  {
    return error("Invalid normal sampling geometry");
  }
  auto result = axismeld::sample_normals(source, coords, triangles, uv);
  PyObject *out = PyDict_New();
  if (!out) {
    return nullptr;
  }
  for (auto item : result.items()) {
    if (!vectors_to_dict(out, PyLong_FromLong(item.key), item.value)) {
      Py_DECREF(out);
      return nullptr;
    }
  }
  return out;
}
}  // namespace

int BPy_axismeld_add_kernels(PyObject *module)
{
  static PyMethodDef methods[] = {
      {"axismeld_transform_components",
       py_transform,
       METH_VARARGS,
       "Plan component transformations."},
      {"axismeld_mirror_corners",
       py_mirror,
       METH_VARARGS,
       "Find unique reflected face-corner pairs."},
      {"axismeld_box_corners", py_box, METH_VARARGS, "Box select visible corner markers."},
      {"axismeld_corner_glyphs",
       py_corner_glyphs,
       METH_VARARGS,
       "Return packed float32 positions and uint32 triangles for visible corner markers."},
      {"axismeld_project_corners", py_project, METH_VARARGS, "Project vertex-face markers."},
      {"axismeld_pick_corner", py_pick, METH_VARARGS, "Pick the nearest visible corner."},
      {"axismeld_sample_normals",
       py_transfer,
       METH_VARARGS,
       "Sample normals on the nearest triangles."},
      {"axismeld_quad_relax",
       py_relax,
       METH_VARARGS,
       "Plan weighted Quad Draw relaxation without changing the mesh."},
      {"axismeld_edge_flow", py_flow, METH_VARARGS, "Plan edge flow on one regular strip."},
      {"axismeld_pick_walk_loop",
       py_adjacent,
       METH_VARARGS,
       "Return adjacent loop edges or None."},
      {"axismeld_flip_mesh", py_flip, METH_VARARGS, "Plan a symmetric topology flip."},
      {"axismeld_face_directions", py_normals, METH_VARARGS, "Compute per-loop face normals."},
      {nullptr, nullptr, 0, nullptr}};
  return PyModule_AddFunctions(module, methods);
}
}  // namespace blender
