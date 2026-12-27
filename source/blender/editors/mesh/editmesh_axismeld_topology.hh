/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#pragma once

#include <string>

#include "BLI_vector.hh"
#include "ED_mesh.hh"

namespace blender::ed::mesh::axismeld {

/* Stable target identity for the two native settings dialogs. */
std::string point_edit_target(const Object &ob, const BMesh &bm);

enum class PointEdit {
  FaceExtrusion,
  VertexExtrusion,
  FaceBoundaryBevel,
};

/**
 * A single staged operation. Only the successful commit replaces the edit mesh.
 * The trial mesh uses CD_ORIGINDEX for copy lineage, independently of shape-key
 * indices, deformation groups and the order of the final vertex array.
 */
class TopologyEdit {
 public:
  TopologyEdit(Object &object, BMesh &source, ReportList *reports, PointEdit operation);
  ~TopologyEdit();
  TopologyEdit(const TopologyEdit &) = delete;
  TopologyEdit &operator=(const TopologyEdit &) = delete;

  BMesh *begin();
  /** Record a fan cut immediately after BM_edge_split, before further subdivision. */
  bool record_split(BMVert *tip, BMVert *other, BMVert *cut, float factor);
  bool commit(BMEditMesh &em);

 private:
  struct Original {
    const BMVert *source;
    const BMVert *copy;
  };
  struct Split {
    const BMVert *cut;
    int tip;
    int other;
    float factor;
  };

  Object &object_;
  BMesh &source_;
  ReportList *reports_;
  PointEdit operation_;
  BMBackup staged_{};
  Vector<Original> originals_;
  /* Only new vertices along a fan edge need a second contributor. */
  Vector<Split> splits_;

  bool transfer();
};

}  // namespace blender::ed::mesh::axismeld
