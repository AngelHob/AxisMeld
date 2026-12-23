/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "BLI_math_vector_types.hh"
#include "BLI_vector.hh"

namespace blender {
struct BMesh;
struct BMVert;

namespace axismeld {

struct StraightenOptions {
  enum Mode { Line, Line2D, Plane } mode;
  bool endpoints;
  bool uniform;
  int axis;
  int align;
  bool lock[3];
  float3 reference[3];
};

struct CircleOptions {
  float diameter;
  float angle;
  float rotation;
  bool regular;
  bool planar;
  int priority;
  bool mirror[3];
};

Vector<BMVert *> selected_points(BMesh *bm);
bool measure_arc(BMesh *bm, float &diameter, float &angle);
bool capture_endpoints(BMesh *bm, float3 &a, float3 &b);
bool edge_smooth(BMesh *bm, int power, int repeat, bool uniform);
bool straighten_vertices(BMesh *bm, const StraightenOptions &options);
bool circle_vertices(BMesh *bm, const CircleOptions &options);
bool select_loop_ring(BMesh *bm, bool ring, int repeat, int jump, bool reverse, int limit);

}  // namespace axismeld
}  // namespace blender
