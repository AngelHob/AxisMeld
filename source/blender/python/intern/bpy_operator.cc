/* SPDX-FileCopyrightText: 2023 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup pythonintern
 *
 * This file defines `_bpy.ops`, an internal python module which gives Python
 * the ability to inspect and call operators (defined by C or Python).
 *
 * \note
 * This C module is private, it should only be used by `scripts/modules/bpy/ops.py` which
 * exposes operators as dynamically defined modules & callable objects to access all operators.
 */

#include <Python.h>

#include "../generic/python_compat.hh" /* IWYU pragma: keep. */

#include "bpy_operator.hh"
#include "bpy_operator_function.hh"
#include "bpy_operator_wrap.hh"

#include "WM_api.hh"
#include "WM_types.hh"

namespace blender {

/* -------------------------------------------------------------------- */
/** \name Python Module
 * \{ */

static PyObject *operator_names(const bool user_interface)
{
  const Span<wmOperatorType *> types = WM_operatortypes_registered_get();
  Py_ssize_t count = types.size();
  if (user_interface) {
    /* Match the normal operator search without hard-coding editor modes or polling
     * under TOPBAR. Internal handlers still belong in the unfiltered Python API. */
    for (const wmOperatorType *ot : types) {
      count -= bool(ot->flag & OPTYPE_INTERNAL);
    }
  }
  PyObject *list = PyList_New(count);
  if (!list) {
    return nullptr;
  }
  Py_ssize_t i = 0;
  for (const wmOperatorType *ot : types) {
    if (user_interface && (ot->flag & OPTYPE_INTERNAL)) {
      continue;
    }
    PyObject *name = PyUnicode_FromString(ot->idname);
    if (!name) {
      Py_DECREF(list);
      return nullptr;
    }
    PyList_SET_ITEM(list, i, name);
    i++;
  }
  return list;
}

static PyObject *pyop_dir(PyObject * /*self*/)
{
  return operator_names(false);
}

static PyObject *pyop_dir_ui(PyObject * /*self*/)
{
  return operator_names(true);
}

#ifdef __GNUC__
#  ifdef __clang__
#    pragma clang diagnostic push
#    pragma clang diagnostic ignored "-Wcast-function-type"
#  else
#    pragma GCC diagnostic push
#    pragma GCC diagnostic ignored "-Wcast-function-type"
#  endif
#endif

static PyMethodDef bpy_ops_methods[] = {
    {"dir", reinterpret_cast<PyCFunction>(pyop_dir), METH_NOARGS, nullptr},
    {"dir_ui", reinterpret_cast<PyCFunction>(pyop_dir_ui), METH_NOARGS, nullptr},
    {"get_rna_type", static_cast<PyCFunction>(pyop_getrna_type), METH_O, nullptr},
    {"create_function", static_cast<PyCFunction>(pyop_create_function), METH_VARARGS, nullptr},
    {"macro_define", static_cast<PyCFunction>(PYOP_wrap_macro_define), METH_VARARGS, nullptr},
    {nullptr, nullptr, 0, nullptr},
};

#ifdef __GNUC__
#  ifdef __clang__
#    pragma clang diagnostic pop
#  else
#    pragma GCC diagnostic pop
#  endif
#endif

static PyModuleDef bpy_ops_module = {
    /*m_base*/ PyModuleDef_HEAD_INIT,
    /*m_name*/ "_bpy.ops",
    /*m_doc*/ nullptr,
    /*m_size*/ -1, /* multiple "initialization" just copies the module dict. */
    /*m_methods*/ bpy_ops_methods,
    /*m_slots*/ nullptr,
    /*m_traverse*/ nullptr,
    /*m_clear*/ nullptr,
    /*m_free*/ nullptr,
};

PyObject *BPY_operator_module()
{
  PyObject *submodule;

  if (BPyOpFunction_InitTypes() < 0) {
    return nullptr;
  }

  submodule = PyModule_Create(&bpy_ops_module);

  return submodule;
}

/** \} */

}  // namespace blender
