/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup pybmesh
 */

#pragma once

#include <Python.h>

namespace blender {

struct BPy_BMesh;
struct BPy_BMLayerCollection;

/* Private edit-mesh transfers. Python owns the set directory and proof validation. */
PyObject *bpy_bmesh_axm_read_v1(BPy_BMesh *self, PyObject *arg);
PyObject *bpy_bmesh_axm_descendants_v1(BPy_BMesh *self, PyObject *args);
PyObject *bpy_bmesh_axm_labels_v1(BPy_BMesh *self, PyObject *arg);
PyObject *bpy_bmesh_axm_selection_v1(BPy_BMesh *self, PyObject *args);
PyObject *bpy_bmesh_axm_menu_query_v1(BPy_BMesh *self, PyObject *arg);
PyObject *bpy_bmesh_axm_menu_preview_v1(BPy_BMesh *self, PyObject *args);
PyObject *bpy_bmesh_axm_point_selection_v1(BPy_BMesh *self, PyObject *args);
PyObject *bpy_bmesh_axm_point_visibility_v1(BPy_BMesh *self, PyObject *args);
PyObject *bpy_bmesh_axm_select_points_v1(BPy_BMesh *self, PyObject *arg);
PyObject *bpy_bmesh_axm_new_points_v1(BPy_BMesh *self, PyObject *args);

PyObject *bpy_bmesh_axm_layer_owned_v1(BPy_BMesh *self, PyObject *arg);
PyObject *bpy_bmesh_axm_layer_user_v1(BPy_BMesh *self, PyObject *arg);
PyObject *bpy_bmlayercollection_axm_new_v1(BPy_BMLayerCollection *self, PyObject *arg);

}  // namespace blender
