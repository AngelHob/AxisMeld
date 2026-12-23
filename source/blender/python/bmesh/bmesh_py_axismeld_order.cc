/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <Python.h>

#include <cstdint>
#include <cstring>
#include <limits>
#include <utility>

#include "AXM_uv_warp.hh"
#include "AXM_vertex_order.hh"

#include "bmesh_py_axismeld_order.hh"

namespace blender {
namespace {

bool read_indices(PyObject *sequence, std::span<int> out)
{
  if ((!PyTuple_Check(sequence) && !PyList_Check(sequence)) ||
      PySequence_Fast_GET_SIZE(sequence) != Py_ssize_t(out.size()))
  {
    PyErr_SetString(PyExc_ValueError, "Expected a list or tuple of vertex indices");
    return false;
  }
  for (size_t i = 0; i < out.size(); ++i) {
    PyObject *item = PySequence_Fast_GET_ITEM(sequence, i);
    if (!PyLong_Check(item)) {
      PyErr_SetString(PyExc_TypeError, "Each vertex index must be an integer");
      return false;
    }
    const long value = PyLong_AsLong(item);
    if (value == -1 && PyErr_Occurred()) {
      return false;
    }
    if (!std::in_range<int>(value)) {
      PyErr_SetString(PyExc_OverflowError, "Invalid vertex number");
      return false;
    }
    out[i] = int(value);
  }
  return true;
}

bool read_topology(axismeld::VertexOrderInput &input, int count, PyObject *faces, PyObject *seed)
{
  using Input = axismeld::VertexOrderInput;
  if (count < 3 || count > Input::max_vertices ||
      (!PyTuple_Check(faces) && !PyList_Check(faces)) ||
      PySequence_Fast_GET_SIZE(faces) > Input::max_faces)
  {
    PyErr_SetString(PyExc_ValueError, "Invalid vertex or face count");
    return false;
  }
  input.vertices = count;
  if (!read_indices(seed, input.seed)) {
    return false;
  }
  const int num_faces = int(PySequence_Fast_GET_SIZE(faces));
  input.offsets.reserve(num_faces + 1);
  input.corners.reserve(num_faces * 3);
  for (int f = 0; f < num_faces; ++f) {
    PyObject *ring = PySequence_Fast_GET_ITEM(faces, f);
    if (!PyTuple_Check(ring) && !PyList_Check(ring)) {
      PyErr_SetString(PyExc_TypeError, "Expected a list or tuple for each face");
      return false;
    }
    const Py_ssize_t length = PySequence_Fast_GET_SIZE(ring);
    if (length < 3 || length > Input::max_corners - input.offsets.back()) {
      PyErr_SetString(PyExc_ValueError, "Invalid vertex or face count");
      return false;
    }
    const int offset = input.offsets.back();
    input.corners.resize(offset + length);
    if (!read_indices(ring, std::span(input.corners).subspan(offset))) {
      return false;
    }
    input.offsets.push_back(int(input.corners.size()));
  }
  return true;
}

PyObject *as_rank(const axismeld::VertexOrderResult &result)
{
  if (result.error) {
    PyErr_SetString(PyExc_ValueError, result.error);
    return nullptr;
  }
  PyObject *list = PyList_New(Py_ssize_t(result.rank.size()));
  if (list) {
    for (size_t i = 0; i < result.rank.size(); ++i) {
      PyObject *item = PyLong_FromLong(result.rank[i]);
      if (!item) {
        Py_DECREF(list);
        return nullptr;
      }
      PyList_SET_ITEM(list, i, item);
    }
  }
  return list;
}

PyObject *py_order(PyObject * /*self*/, PyObject *args)
{
  int count, identity = 0;
  PyObject *faces, *seed;
  axismeld::VertexOrderInput input;
  if (!PyArg_ParseTuple(args, "iOO|p:axismeld_reorder_vertices", &count, &faces, &seed, &identity) ||
      !read_topology(input, count, faces, seed))
  {
    return nullptr;
  }
  return as_rank(axismeld::reorder_vertices(input, identity != 0));
}

PyObject *py_transfer(PyObject * /*self*/, PyObject *args)
{
  int count;
  PyObject *ref_faces, *target_faces, *ref_seed, *target_seed;
  axismeld::VertexOrderInput reference, target;
  if (!PyArg_ParseTuple(args, "iOOOO:axismeld_transfer_vertex_order",
                        &count, &ref_faces, &target_faces, &ref_seed, &target_seed) ||
      !read_topology(reference, count, ref_faces, ref_seed) ||
      !read_topology(target, count, target_faces, target_seed))
  {
    return nullptr;
  }
  return as_rank(axismeld::transfer_vertex_order(reference, target));
}

/* Hold the three buffer leases for the entire operation, including all validation paths. */
class WarpBuffer {
  Py_buffer view_{};

 public:
  WarpBuffer() = default;
  WarpBuffer(const WarpBuffer &) = delete;
  WarpBuffer &operator=(const WarpBuffer &) = delete;
  ~WarpBuffer()
  {
    if (view_.obj) {
      PyBuffer_Release(&view_);
    }
  }

  bool acquire(PyObject *object, const bool triangles, const bool writable = false)
  {
    const int flags = PyBUF_C_CONTIGUOUS | PyBUF_FORMAT | (writable ? PyBUF_WRITABLE : 0);
    if (PyObject_GetBuffer(object, &view_, flags) < 0) {
      return false;
    }
    const auto *shape = view_.shape;
    if (!view_.format || std::strcmp(view_.format, "f") || view_.itemsize != sizeof(float) ||
        !shape || view_.ndim != (triangles ? 4 : 3) || view_.len < 0 ||
        (view_.len != 0 && !view_.buf) || uintptr_t(view_.buf) % alignof(float) != 0)
    {
      PyErr_SetString(PyExc_ValueError, "Use C-contiguous float32 image or UV data");
      return false;
    }
    if (triangles) {
      constexpr Py_ssize_t triangle_bytes = 2 * 3 * 2 * sizeof(float);
      if (shape[0] >= 0 && shape[1] == 2 && shape[2] == 3 && shape[3] == 2 &&
          view_.len % triangle_bytes == 0 && shape[0] == view_.len / triangle_bytes)
      {
        return true;
      }
      PyErr_SetString(PyExc_ValueError, "UV data must have shape (triangles, 2, 3, 2)");
      return false;
    }
    const int limit = writable ? 16384 : std::numeric_limits<int>::max() / 4;
    if (shape[0] <= 0 || shape[1] <= 0 || shape[0] > limit || shape[1] > limit || shape[2] != 4 ||
        uint64_t(shape[0]) * shape[1] * 4 * sizeof(float) != uint64_t(view_.len))
    {
      PyErr_SetString(PyExc_ValueError, "Expected a non-empty RGBA image with a valid size");
      return false;
    }
    return true;
  }

  axismeld::WarpImage size() const
  {
    return {int(view_.shape[1]), int(view_.shape[0])};
  }

  std::span<float> values() const
  {
    return {static_cast<float *>(view_.buf), size_t(view_.len) / sizeof(float)};
  }

  bool overlaps(const WarpBuffer &other) const
  {
    const uintptr_t a = uintptr_t(view_.buf), b = uintptr_t(other.view_.buf);
    return view_.len && other.view_.len &&
           (a <= b ? b - a < uintptr_t(view_.len) : a - b < uintptr_t(other.view_.len));
  }
};

PyObject *py_warp(PyObject * /*self*/, PyObject *args)
{
  PyObject *source, *destination, *uvs;
  int tile, repeat, linear, padding;
  if (!PyArg_ParseTuple(args, "OOOippi:axismeld_uv_warp",
                        &source, &destination, &uvs, &tile, &repeat, &linear, &padding))
  {
    return nullptr;
  }
  WarpBuffer input, output, triangles;
  if (!input.acquire(source, false) || !output.acquire(destination, false, true) ||
      !triangles.acquire(uvs, true))
  {
    return nullptr;
  }
  if (tile < 1001 || tile > 2000 || padding < 0 || padding > 128 ||
      output.overlaps(input) || output.overlaps(triangles))
  {
    PyErr_SetString(PyExc_ValueError, "Invalid UV tile, padding or overlapping output buffer");
    return nullptr;
  }
  return PyBool_FromLong(axismeld::uv_warp(input.values(),
                                          input.size(),
                                          output.values(),
                                          output.size(),
                                          triangles.values(),
                                          {tile, repeat != 0, linear != 0, padding}));
}

}  // namespace

int BPy_axismeld_add_order_warp(PyObject *module)
{
  static PyMethodDef methods[] = {
      {"axismeld_reorder_vertices", py_order, METH_VARARGS,
       "axismeld_reorder_vertices(count, faces, seed, allow_identity=False)\n"
       "Return the old-to-new index permutation for one oriented mesh shell."},
      {"axismeld_transfer_vertex_order", py_transfer, METH_VARARGS,
       "axismeld_transfer_vertex_order(count, ref_faces, target_faces, ref_seed, target_seed)\n"
       "Return the target-to-reference index permutation after matching all faces."},
      {"axismeld_uv_warp", py_warp, METH_VARARGS,
       "axismeld_uv_warp(source, destination, triangles, tile, repeat, bilinear, padding)\n"
       "Map RGBA float32 buffers using UV pairs of shape (n, 2, 3, 2). Return true if covered."},
      {nullptr, nullptr, 0, nullptr}};
  return PyModule_AddFunctions(module, methods);
}

}  // namespace blender
