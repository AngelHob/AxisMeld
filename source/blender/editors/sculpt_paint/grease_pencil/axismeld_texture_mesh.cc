/* SPDX-FileCopyrightText: 2026 AxisMeld Contributors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * Synchronous silhouette meshing for Modify > Convert. The Python front-end owns the
 * image chooser. No temporary objects, asynchronous jobs or edits on the source mesh.
 */

#ifdef WITH_POTRACE

#  include <algorithm>
#  include <cmath>
#  include <climits>
#  include <cstdint>

#  include "BKE_attribute.h"
#  include "BKE_attribute.hh"
#  include "BKE_context.hh"
#  include "BKE_curves.hh"
#  include "BKE_image.hh"
#  include "BKE_lib_id.hh"
#  include "BKE_material.hh"
#  include "BKE_mesh.hh"
#  include "BKE_node.hh"
#  include "BKE_node_runtime.hh"
#  include "BKE_object.hh"
#  include "BKE_report.hh"

#  include "BLI_delaunay_2d.hh"
#  include "BLI_map.hh"
#  include "BLI_math_matrix.hh"
#  include "BLI_math_vector.hh"
#  include "BLI_math_vector_c.hh"
#  include "BLI_vector.hh"

#  include "DEG_depsgraph.hh"
#  include "DEG_depsgraph_build.hh"
#  include "DEG_depsgraph_query.hh"
#  include "DNA_image_types.h"
#  include "DNA_material_types.h"
#  include "DNA_mesh_types.h"
#  include "DNA_node_types.h"
#  include "DNA_object_types.h"
#  include "DNA_view3d_types.h"
#  include "ED_object.hh"
#  include "ED_screen.hh"
#  include "IMB_colormanagement.hh"
#  include "IMB_imbuf_types.hh"
#  include "NOD_defaults.hh"
#  include "RNA_access.hh"
#  include "RNA_define.hh"
#  include "WM_api.hh"
#  include "WM_types.hh"

#  include "trace_util.hh"

namespace blender::ed::sculpt_paint::greasepencil {
namespace texture_mesh {

enum class Foreground { Alpha, Dark, Light, Automatic, Palette };

static Foreground default_mask(const ImBuf &image)
{
  /* Opaque PNG and JPEG logos normally need the dark strokes. Do not rely on the
   * file's channel count: many opaque images still have an alpha channel. */
  const int count = image.x * image.y;
  if (const float *pixels = image.float_data()) {
    for (const int i : IndexRange(count)) {
      if (pixels[i * 4 + 3] < 0.999f) {
        return Foreground::Alpha;
      }
    }
  }
  else {
    const uchar *byte_pixels = image.byte_data();
    for (const int i : IndexRange(count)) {
      if (byte_pixels[i * 4 + 3] != 255) {
        return Foreground::Alpha;
      }
    }
  }
  return Foreground::Dark;
}

static image_trace::Bitmap *make_mask(const ImBuf &image,
                                      const Foreground mode,
                                      const float threshold)
{
  const auto inside = [&](float r, float g, float b, float a) {
    if (a <= 0.0f) {
      return false;
    }
    if (mode == Foreground::Alpha) {
      return a >= threshold;
    }
    const float luma = 0.2126f * r + 0.7152f * g + 0.0722f * b;
    return mode == Foreground::Dark ? luma < threshold : luma >= threshold;
  };
  /* Read each backing buffer in its own representation. Float pixels are premultiplied. */
  if (image.float_data()) {
    return image_trace::image_to_bitmap(image, [&](const ColorGeometry4f &c) {
      return c.a > 0.0f && inside(c.r / c.a, c.g / c.a, c.b / c.a, c.a);
    });
  }
  return image_trace::image_to_bitmap(image, [&](const ColorGeometry4b &c) {
    return inside(c.r / 255.0f, c.g / 255.0f, c.b / 255.0f, c.a / 255.0f);
  });
}

static double area2(const double2 a, const double2 b, const double2 c)
{
  return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
}

struct Constraints {
  Vector<double2> points;
  Vector<int2> edges;
  Vector<int> corners;
  Vector<int> offsets = {0};
  /* Faces before this index are contours. Remaining faces are source triangles. */
  int rings = 0;
  Vector<int3> source_tris;

  void add_contours(const bke::CurvesGeometry &curves)
  {
    const OffsetIndices<int> ranges = curves.evaluated_points_by_curve();
    const Span<float3> positions = curves.evaluated_positions();
    for (const int i : ranges.index_range()) {
      const int start = points.size();
      for (const float3 p : positions.slice(ranges[i])) {
        const double2 uv(p.x, p.y);
        if (points.size() == start || points.last() != uv) {
          points.append(uv);
        }
      }
      if (points.size() > start + 1 && points[start] == points.last()) {
        points.remove_last();
      }
      if (points.size() - start < 3) {
        points.resize(start);
        continue;
      }
      double signed_area = 0;
      for (int j = start + 2; j < points.size(); j++) {
        signed_area += area2(points[start], points[j - 1], points[j]);
      }
      if (std::abs(signed_area) < 1.0e-15) {
        points.resize(start);
        continue;
      }
      /* Ask CDT for CCW coverage. Hole membership uses parity, independent of winding. */
      if (signed_area < 0) {
        std::reverse(points.begin() + start, points.end());
      }
      for (int j = start; j < points.size(); j++) {
        corners.append(j);
      }
      offsets.append(corners.size());
      rings++;
    }
  }

  void add_surface(const Mesh &mesh, const Span<float2> uvs)
  {
    /* Crossings at original edges must remain constraints, including internal diagonals.
     * A single UV lookup at contour vertices would bridge UV islands and cut corners. */
    for (const int3 &tri : mesh.corner_tris()) {
      const double2 a(uvs[tri.x]), b(uvs[tri.y]), c(uvs[tri.z]);
      const double det = area2(a, b, c);
      if (!std::isfinite(det) || std::abs(det) < 1.0e-14 ||
          std::max({a.x, b.x, c.x}) < 0 || std::min({a.x, b.x, c.x}) > 1 ||
          std::max({a.y, b.y, c.y}) < 0 || std::min({a.y, b.y, c.y}) > 1)
      {
        continue;
      }
      const int start = points.size();
      points.append(a);
      points.append(det > 0 ? b : c);
      points.append(det > 0 ? c : b);
      corners.append(start);
      corners.append(start + 1);
      corners.append(start + 2);
      offsets.append(corners.size());
      source_tris.append(det > 0 ? tri : int3(tri.x, tri.z, tri.y));
    }
  }

  meshintersect::CDT_result<double> triangulate() const
  {
    meshintersect::CDT_input<double> input;
    input.vert = points.as_span();
    input.edge = edges.as_span();
    input.face_offsets = OffsetIndices<int>(offsets.as_span());
    input.face_vert_indices = corners.as_span();
    input.needed_ids = CDT_ORIG_FACES;
    input.epsilon = 1.0e-8;
    return meshintersect::delaunay_2d_calc(input, CDT_FULL);
  }
};

/* Color regions use one arrangement for all colors. Tracing each color separately
 * would fit two different splines along what should have been a shared edge. */
struct ColorRegions {
  struct Swatch {
    double3 sum = double3(0);
    int count = 0;
    int slot = -1;
  };
  static constexpr int max_colors = 64;
  static constexpr int max_lines = 100000;
  int width = 0;
  int height = 0;
  Array<int8_t> pixels;
  Vector<Swatch> swatches;
  Vector<float3> used;
  bool materials = false;

  bool read_pixels(const ImBuf &image, const int levels, const float threshold)
  {
    width = image.x;
    height = image.y;
    const float *pixels_float = image.float_data();
    const uchar *pixels_byte = image.byte_data();
    pixels.reinitialize(width * height);
    Map<int3, int> groups;
    Array<float> row(width * 3);
    for (const int y : IndexRange(height)) {
      /* Use the image's color space for the output. Group byte images by their stored
       * RGB so that exact palette entries remain distinguishable at 256 levels. */
      if (!pixels_float) {
        for (const int x : IndexRange(width)) {
          const uchar *rgb = pixels_byte + 4 * (y * width + x);
          for (int c = 0; c < 3; c++) {
            row[x * 3 + c] = rgb[c] / 255.0f;
          }
        }
        IMB_colormanagement_colorspace_to_scene_linear(
            row.data(), width, 1, 3, &image.byte_colorspace(), false);
      }
      for (const int x : IndexRange(width)) {
        const int index = y * width + x;
        const float alpha = pixels_float ? pixels_float[index * 4 + 3] :
                                           pixels_byte[index * 4 + 3] / 255.0f;
        if (!(alpha > 0.0f && alpha >= threshold)) {
          pixels[index] = -1;
          continue;
        }
        int3 key;
        float3 rgb;
        for (int c = 0; c < 3; c++) {
          rgb[c] = pixels_float ? pixels_float[index * 4 + c] / alpha : row[x * 3 + c];
          if (!std::isfinite(rgb[c])) {
            return false;
          }
          const float sample = pixels_float ? rgb[c] : pixels_byte[index * 4 + c] / 255.0f;
          key[c] = int(std::clamp(sample, 0.0f, 1.0f) * (levels - 1) + 0.5f);
        }
        const int id = groups.lookup_or_add_cb(key, [&]() -> int {
          swatches.append(Swatch{});
          return swatches.size() - 1;
        });
        if (id >= max_colors) {
          return false;
        }
        pixels[index] = int8_t(id);
        swatches[id].count++;
        swatches[id].sum += double3(rgb);
      }
    }
    return true;
  }

  int at(const int x, const int y) const
  {
    return (x >= 0 && x < width && y >= 0 && y < height) ? pixels[y * width + x] : -1;
  }

  bool add_boundaries(Constraints &input) const
  {
    /* Count junctions as well as runs. A checkerboard can have few long
     * boundaries but quadratic intersections in the triangulation. */
    int junctions = 0;
    for (int y = 1; y < height; ++y) {
      for (int x = 1; x < width; ++x) {
        const int a = at(x - 1, y - 1), b = at(x, y - 1);
        const int c = at(x - 1, y), d = at(x, y);
        if ((a != b || c != d) && (a != c || b != d) && ++junctions > max_lines) {
          return false;
        }
      }
    }
    Map<int2, int> indices;
    auto vertex = [&](const int2 p) -> int {
      return indices.lookup_or_add_cb(p, [&]() -> int {
        input.points.append(double2(double(p.x) / width, double(p.y) / height));
        return input.points.size() - 1;
      });
    };
    for (const bool vertical : {false, true}) {
      const int lines = vertical ? width : height;
      const int length = vertical ? height : width;
      for (int line = 0; line <= lines; ++line) {
        int start = -1;
        for (int step = 0; step <= length; ++step) {
          const int x = vertical ? line : step;
          const int y = vertical ? step : line;
          const bool boundary = step < length &&
                                at(x, y) != at(x - int(vertical), y - int(!vertical));
          if (boundary && start < 0) {
            start = step;
          }
          else if (!boundary && start >= 0) {
            if (input.edges.size() >= max_lines) {
              return false;
            }
            const int first = vertex(vertical ? int2(x, start) : int2(start, y));
            const int last = vertex(int2(x, y));
            input.edges.append(int2(first, last));
            start = -1;
          }
        }
      }
    }
    return true;
  }

  int sample(const Span<int> face, const Span<double2> coords) const
  {
    const double2 p = (coords[face[0]] + coords[face[1]] + coords[face[2]]) / 3.0;
    if (!(p.x >= 0.0 && p.x < 1.0 && p.y >= 0.0 && p.y < 1.0)) {
      return -1;
    }
    return at(int(p.x * width), int(p.y * height));
  }

  int use(const int group)
  {
    Swatch &swatch = swatches[group];
    if (swatch.slot < 0) {
      swatch.slot = used.size();
      used.append(float3(swatch.sum / double(swatch.count)));
    }
    return swatch.slot;
  }

  void assign(Mesh &mesh, const Span<int> slots) const
  {
    bke::MutableAttributeAccessor attributes = mesh.attributes_for_write();
    bke::SpanAttributeWriter<ColorGeometry4f> colors =
        attributes.lookup_or_add_for_write_only_span<ColorGeometry4f>("Color", bke::AttrDomain::Corner);
    for (const int i : slots.index_range()) {
      const float3 rgb = used[slots[i]];
      colors.span.slice(i * 3, 3).fill(ColorGeometry4f(rgb.x, rgb.y, rgb.z, 1.0f));
    }
    colors.finish();
    BKE_id_attributes_active_color_set(&mesh.id, StringRef("Color"));
    BKE_id_attributes_default_color_set(&mesh.id, StringRef("Color"));
    if (materials) {
      bke::SpanAttributeWriter<int> indices = attributes.lookup_or_add_for_write_only_span<int>(
          "material_index", bke::AttrDomain::Face);
      indices.span.copy_from(slots);
      indices.finish();
    }
  }

  void add_materials(bContext *C, Main *bmain, Object *object) const
  {
    if (!materials) {
      return;
    }
    for (const int slot : used.index_range()) {
      Material *mat = BKE_material_add(bmain, "TextureColor");
      const float3 color = used[slot];
      mat->r = color.x;
      mat->g = color.y;
      mat->b = color.z;
      nodes::node_tree_shader_default(C, bmain, &mat->id);
      mat->nodetree->ensure_topology_cache();
      for (bNode *node : mat->nodetree->nodes_by_type("ShaderNodeBsdfPrincipled"_ustr)) {
        bNodeSocket *socket = bke::node_find_socket(*node, SOCK_IN, "Base Color"_ustr);
        if (socket && socket->default_value) {
          bNodeSocketValueRGBA *value = static_cast<bNodeSocketValueRGBA *>(socket->default_value);
          copy_v3_v3(value->value, color);
        }
      }
      id_us_min(&mat->id);
      BKE_object_material_assign_single_obdata(bmain, object, mat, short(slot + 1));
    }
    DEG_relations_tag_update(bmain);
  }
};

struct Result {
  Vector<float3> positions;
  Vector<float2> uvs;
  Vector<int3> triangles;
  Map<int3, int> vertices;

  int insert(const int3 key, const float3 position, const double2 uv)
  {
    return vertices.lookup_or_add_cb(key, [&]() -> int {
      uvs.append(float2(uv));
      positions.append(position);
      return positions.size() - 1;
    });
  }

  void flat_triangle(const Span<int> face, const Span<double2> coords, const float2 size)
  {
    int3 ids;
    for (const int i : IndexRange(3)) {
      const double2 uv = coords[face[i]];
      const float2 point = (float2(uv) - 0.5f) * size;
      ids[i] = insert(int3(face[i], -1, -1), float3(point.x, point.y, 0), uv);
    }
    triangles.append(ids);
  }

  void surface_triangle(const Span<int> face,
                        const Span<double2> coords,
                        const Mesh &mesh,
                        const Span<float2> texture,
                        const int3 &tri,
                        const int tri_index,
                        const float4x4 &world,
                        const float3x3 &normal_matrix,
                        const float offset)
  {
    const Span<float3> points = mesh.vert_positions();
    const Span<int> corners = mesh.corner_verts();
    const Span<float3> normals = mesh.vert_normals();
    const double2 a(texture[tri.x]), b(texture[tri.y]), c(texture[tri.z]);
    const double det = area2(a, b, c);
    int3 ids;
    float3 direction(0.0f);
    for (const int i : IndexRange(3)) {
      const double2 uv = coords[face[i]];
      const double3 weights(area2(uv, b, c) / det, area2(a, uv, c) / det, area2(a, b, uv) / det);
      float3 point(0.0f), normal(0.0f);
      /* Share vertices only if they also share the same source vertex or edge.
       * Coincident UV shells must stay disconnected in 3D. */
      int support[3];
      int count = 0;
      for (const int j : IndexRange(3)) {
        const int vert = corners[tri[j]];
        const float w = float(weights[j]);
        point += points[vert] * w;
        normal += normals[vert] * w;
        if (w > 1.0e-6f) {
          support[count++] = vert;
        }
      }
      int3 key(face[i], -1, tri_index);
      if (count == 1) {
        key = int3(face[i], support[0], support[0]);
      }
      else if (count == 2) {
        key = int3(face[i], std::min(support[0], support[1]), std::max(support[0], support[1]));
      }
      const float3 n = math::normalize(normal_matrix * normal);
      direction += n;
      ids[i] = insert(key, math::transform_point(world, point) + offset * n, uv);
    }
    const float3 normal = math::cross(positions[ids.y] - positions[ids.x],
                                      positions[ids.z] - positions[ids.x]);
    if (math::length_squared(normal) == 0.0f) {
      return;
    }
    if (math::dot(normal, direction) < 0) {
      std::swap(ids.y, ids.z);
    }
    triangles.append(ids);
  }

  Mesh *make_mesh() const
  {
    Mesh *mesh = BKE_mesh_new_nomain(positions.size(), 0, triangles.size(), triangles.size() * 3);
    mesh->vert_positions_for_write().copy_from(positions);
    MutableSpan<int> offsets = mesh->face_offsets_for_write();
    MutableSpan<int> corners = mesh->corner_verts_for_write();
    bke::MutableAttributeAccessor attributes = mesh->attributes_for_write();
    bke::SpanAttributeWriter<float2> uv = attributes.lookup_or_add_for_write_only_span<float2>(
        "UVMap", bke::AttrDomain::Corner);
    for (const int i : triangles.index_range()) {
      offsets[i] = 3 * i;
      for (const int j : IndexRange(3)) {
        corners[3 * i + j] = triangles[i][j];
        uv.span[3 * i + j] = uvs[triangles[i][j]];
      }
    }
    offsets.last() = corners.size();
    uv.finish();
    bke::mesh_calc_edges(*mesh, false, false);
    return mesh;
  }
};

static wmOperatorStatus execute(bContext *C, wmOperator *op)
{
  Main *bmain = CTX_data_main(C);
  const int image_uid = RNA_int_get(op->ptr, "image_uid");
  const int target_uid = RNA_int_get(op->ptr, "target_uid");
  Image *image = id_cast<Image *>(BKE_libblock_find_session_uid(bmain, ID_IM, image_uid));
  if (!image || !ELEM(image->source, IMA_SRC_FILE, IMA_SRC_GENERATED) ||
      image->type != IMA_TYPE_IMAGE)
  {
    BKE_report(op->reports, RPT_ERROR, "Choose a single still image");
    return OPERATOR_CANCELLED;
  }
  const Object *target = nullptr;
  const Mesh *surface = nullptr;
  VArraySpan<float2> uvs;
  if (target_uid != 0) {
    Object *active = CTX_data_active_object(C);
    if (!active || active->type != OB_MESH || int(active->id.session_uid) != target_uid) {
      BKE_report(op->reports, RPT_ERROR, "The target mesh has changed");
      return OPERATOR_CANCELLED;
    }
    target = DEG_get_evaluated(CTX_data_ensure_evaluated_depsgraph(C), active);
    surface = BKE_object_get_evaluated_mesh(target);
    if (surface && !surface->active_uv_map_name().is_empty()) {
      uvs = *surface->attributes().lookup<float2>(surface->active_uv_map_name(),
                                                 bke::AttrDomain::Corner);
    }
    if (uvs.is_empty()) {
      BKE_report(op->reports, RPT_ERROR, "Fit to Selection requires an active UV map");
      return OPERATOR_CANCELLED;
    }
  }

  void *lock = nullptr;
  ImBuf *ibuf = BKE_image_acquire_ibuf(image, nullptr, &lock);
  if (!ibuf || ibuf->x <= 0 || ibuf->y <= 0 || ibuf->channels != 4 ||
      (!ibuf->float_data() && !ibuf->byte_data()))
  {
    BKE_image_release_ibuf(image, ibuf, lock);
    BKE_report(op->reports, RPT_ERROR, "Cannot read the image as RGBA");
    return OPERATOR_CANCELLED;
  }
  const float2 pixels(ibuf->x, ibuf->y);
  if (int64_t(ibuf->x) * ibuf->y > 4096 * 4096) {
    BKE_image_release_ibuf(image, ibuf, lock);
    BKE_report(op->reports, RPT_ERROR, "Use a mask of at most 16 megapixels");
    return OPERATOR_CANCELLED;
  }
  Foreground mode = Foreground(RNA_enum_get(op->ptr, "foreground"));
  Constraints input;
  ColorRegions regions;
  const bool use_colors = mode == Foreground::Palette;
  if (surface && surface->corner_tris().size() > 150000) {
    BKE_image_release_ibuf(image, ibuf, lock);
    BKE_report(op->reports, RPT_ERROR, "Reduce mask detail or simplify the target mesh");
    return OPERATOR_CANCELLED;
  }
  if (use_colors) {
    regions.materials = RNA_boolean_get(op->ptr, "materials");
    const bool ok = regions.read_pixels(
        *ibuf, RNA_int_get(op->ptr, "levels"), RNA_float_get(op->ptr, "threshold"));
    BKE_image_release_ibuf(image, ibuf, lock);
    if (!ok) {
      BKE_report(op->reports, RPT_ERROR, "Use at most 64 colors or reduce the color levels");
      return OPERATOR_CANCELLED;
    }
    if (regions.swatches.is_empty()) {
      BKE_report(op->reports, RPT_ERROR, "No foreground found at this threshold");
      return OPERATOR_CANCELLED;
    }
    if (!regions.add_boundaries(input)) {
      BKE_report(op->reports, RPT_ERROR, "Use fewer color boundaries or a smaller image");
      return OPERATOR_CANCELLED;
    }
  }
  else {
    if (mode == Foreground::Automatic) {
      mode = default_mask(*ibuf);
    }
    image_trace::Bitmap *mask = make_mask(*ibuf, mode, RNA_float_get(op->ptr, "threshold"));
    BKE_image_release_ibuf(image, ibuf, lock);
    image_trace::TraceParams params;
    params.size_threshold = RNA_int_get(op->ptr, "filter_size");
    image_trace::Trace *trace = image_trace::trace_bitmap(params, *mask);
    image_trace::free_bitmap(mask);
    if (!trace) {
      BKE_report(op->reports, RPT_ERROR, "Could not trace the image mask");
      return OPERATOR_CANCELLED;
    }
    bke::CurvesGeometry curves = image_trace::trace_to_curves(
        *trace, [&](const int2 &pixel) { return float3(pixel.x / pixels.x, pixel.y / pixels.y, 0); });
    image_trace::free_trace(trace);
    if (curves.points_num() == 0) {
      BKE_report(op->reports, RPT_ERROR, "No foreground found at this threshold");
      return OPERATOR_CANCELLED;
    }
    const int samples = RNA_int_get(op->ptr, "samples");
    if (int64_t(curves.points_num()) * samples > 300000) {
      BKE_report(op->reports, RPT_ERROR, "Reduce mask detail or simplify the target mesh");
      return OPERATOR_CANCELLED;
    }
    curves.resolution_for_write().fill(samples);
    input.add_contours(curves);
    if (!input.rings) {
      BKE_report(op->reports, RPT_ERROR, "No foreground found at this threshold");
      return OPERATOR_CANCELLED;
    }
  }
  if (surface) {
    input.add_surface(*surface, uvs);
  }

  int64_t stride = 1;
  while (stride < input.edges.size()) {
    stride *= 10;
  }
  for (const int i : IndexRange(input.rings)) {
    const int n = input.offsets[i + 1] - input.offsets[i];
    while (stride < n) {
      stride *= 10;
    }
  }
  /* Keep face/edge ID encoding representable even in CDT builds with decimal stride. */
  if (stride * (input.offsets.size() + 1) >= UINT32_MAX) {
    BKE_report(op->reports, RPT_ERROR, "Reduce mask detail or simplify the target mesh");
    return OPERATOR_CANCELLED;
  }
  const meshintersect::CDT_result<double> cdt = input.triangulate();
  const float2 size = pixels * (RNA_float_get(op->ptr, "size") / std::max(pixels.x, pixels.y));
  const float offset = RNA_float_get(op->ptr, "offset");
  const float4x4 world = target ? target->object_to_world() : float4x4::identity();
  const float3x3 normal_matrix = target ? math::transpose(float3x3(target->world_to_object())) :
                                         float3x3::identity();
  Result result;
  Vector<int> slots;
  for (const int i : cdt.face.index_range()) {
    if (cdt.face[i].size() != 3) {
      continue;
    }
    const Span<uint32_t> ids = cdt.face_orig.is_empty() ? Span<uint32_t>() :
                                                        cdt.face_orig[i].as_span();
    const int group = use_colors ? regions.sample(cdt.face[i], cdt.vert) : -1;
    bool in_mask = group >= 0;
    for (const uint32_t id : ids) {
      if (id < uint32_t(input.rings)) {
        in_mask = !in_mask;
      }
    }
    if (!in_mask) {
      continue;
    }
    if (!surface) {
      result.flat_triangle(cdt.face[i], cdt.vert, size);
      if (use_colors) {
        slots.append(regions.use(group));
      }
      continue;
    }
    for (const uint32_t id : ids) {
      if (id < uint32_t(input.rings)) {
        continue;
      }
      const int source_index = int(id) - input.rings;
      result.surface_triangle(cdt.face[i],
                              cdt.vert,
                              *surface,
                              uvs,
                              input.source_tris[source_index],
                              source_index,
                              world,
                              normal_matrix,
                              offset);
      if (use_colors && slots.size() < result.triangles.size()) {
        slots.append(regions.use(group));
      }
    }
  }
  if (result.triangles.is_empty()) {
    BKE_report(op->reports, RPT_ERROR, "The image mask does not cover a usable surface");
    return OPERATOR_CANCELLED;
  }

  Mesh *mesh = result.make_mesh();
  if (use_colors) {
    regions.assign(*mesh, slots);
  }
  const View3D *view = CTX_wm_view3d(C);
  const ushort local_bits = (view && view->localvd) ? view->local_view_uid : 0;
  const float3 zero(0.0f);
  Object *object = ed::object::add_type(
      C, OB_MESH, "TextureMesh", zero, zero, false, local_bits);
  BKE_mesh_nomain_to_mesh(mesh, id_cast<Mesh *>(object->data), object);
  if (use_colors) {
    regions.add_materials(C, bmain, object);
  }
  DEG_id_tag_update(object->data, ID_RECALC_GEOMETRY);
  WM_event_add_notifier(C, NC_OBJECT | ND_DRAW, object);
  return OPERATOR_FINISHED;
}

}  // namespace texture_mesh

void MESH_OT_axismeld_texture_mask_mesh(wmOperatorType *ot)
{
  using namespace texture_mesh;
  static const EnumPropertyItem foreground[] = {
      {int(Foreground::Automatic), "AUTO", 0, "Automatic", ""},
      {int(Foreground::Alpha), "ALPHA", 0, "Alpha", ""},
      {int(Foreground::Dark), "DARK", 0, "Dark", ""},
      {int(Foreground::Light), "LIGHT", 0, "Light", ""},
      {int(Foreground::Palette), "PALETTE", 0, "Flat Colors", ""},
      {0, nullptr, 0, nullptr, nullptr},
  };
  ot->name = "Texture to Geometry";
  ot->idname = "MESH_OT_axismeld_texture_mask_mesh";
  ot->description = "Create a mesh from the foreground of a still image";
  ot->poll = ED_operator_objectmode_with_view3d_poll_msg;
  ot->exec = texture_mesh::execute;
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO;

  RNA_def_int(ot->srna, "image_uid", 0, 0, INT_MAX, "Image", "", 0, INT_MAX);
  RNA_def_int(ot->srna, "target_uid", 0, 0, INT_MAX, "Target", "", 0, INT_MAX);
  RNA_def_enum(ot->srna, "foreground", foreground, int(Foreground::Automatic), "Foreground", "");
  RNA_def_float_factor(ot->srna, "threshold", 0.5f, 0.0f, 1.0f, "Threshold", "", 0.0f, 1.0f);
  RNA_def_int(ot->srna, "filter_size", 2, 0, 4096, "Filter Small Regions", "", 0, 128);
  RNA_def_int(ot->srna, "levels", 8, 2, 256, "Color Levels", "", 2, 32);
  RNA_def_boolean(ot->srna, "materials", true, "Assign Materials", "");
  RNA_def_int(ot->srna, "samples", 4, 1, 24, "Curve Resolution", "", 1, 12);
  RNA_def_float(ot->srna, "size", 2.0f, 1.0e-6f, 1.0e6f, "Size", "", 0.01f, 100.0f);
  RNA_def_float(ot->srna, "offset", 0.001f, -1.0e6f, 1.0e6f, "Offset", "", -1.0f, 1.0f);
}

}  // namespace blender::ed::sculpt_paint::greasepencil

#endif
