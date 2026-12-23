/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <cstddef>

#include "BLI_array.hh"
#include "BLI_math_vector_types.hh"

#include "DNA_customdata_types.h"

namespace blender {
struct BMesh;
struct BMLoopNorEditDataArray;
struct Mesh;

namespace ed::mesh {

/** An interactive normal edit can convert an entire layer before the first mouse event. */
class NormalEditSession {
 private:
  BMesh *owner_;
  int4 counts_;
  const BLI_mempool *loop_blocks_;
  BMLoopNorEditDataArray *edits_;

  CustomData *original_domain_ = nullptr;
  eCustomDataType original_type_ = {};
  eCustomDataLayer_Flag original_flags_ = {};
  Array<std::byte> original_values_;

  bool owns_layer(const BMesh *bm) const;
  void copy_values(int offset, bool restore);

 public:
  explicit NormalEditSession(BMesh &bm);
  ~NormalEditSession();
  NormalEditSession(const NormalEditSession &) = delete;
  NormalEditSession &operator=(const NormalEditSession &) = delete;

  /** An intervening edit can replace the mesh or invalidate the pointers into its loop blocks. */
  BMLoopNorEditDataArray *data(const BMesh *bm) const;
  void cancel(Mesh *mesh);
};

}  // namespace ed::mesh
}  // namespace blender
