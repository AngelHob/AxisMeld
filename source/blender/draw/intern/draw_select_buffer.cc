/* SPDX-FileCopyrightText: 2019 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup draw_engine
 *
 * Utilities to read id buffer created in select_engine.
 */

#include <algorithm>
#include <cfloat>

#include <cmath>

#include "BLI_array.hh"
#include "BLI_math_matrix.hh"
#include "MEM_guardedalloc.h"

#include "BLI_array_utils_c.hh"
#include "BLI_bitmap.hh"
#include "BLI_bitmap_draw_2d.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_rect.hh"

#include "BLI_vector.hh"

#include "DNA_layer_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_view3d_types.h"

#include "GPU_framebuffer.hh"
#include "GPU_select.hh"

#include "DEG_depsgraph.hh"
#include "DEG_depsgraph_query.hh"

#include "ED_axismeld_isolate.hh"
#include "ED_view3d.hh"

#include "DRW_engine.hh"
#include "DRW_render.hh"
#include "DRW_select_buffer.hh"

#include "../engines/select/select_engine.hh"

namespace blender {

bool SELECTID_Context::is_dirty(Depsgraph *depsgraph, RegionView3D *rv3d)
{
  uint64_t last_update = this->depsgraph_last_update;
  this->depsgraph_last_update = DEG_get_update_count(depsgraph);

  /* Check if the viewport has changed.
   * This can happen when triggering the selection operator *while* playing back animation and
   * looking through an animated camera. */
  if (!math::is_equal(this->persmat, float4x4(rv3d->persmat), FLT_EPSILON)) {
    return true;
  }
  /* Check if any of the drawn objects have been transformed.
   * This can happen when triggering the selection operator *while* playing back animation on an
   * edited mesh. */
  for (Object *obj_eval : this->objects) {
    if (obj_eval->runtime->last_update_transform > last_update) {
      return true;
    }
  }
  return false;
}

/* -------------------------------------------------------------------- */
/** \name Buffer of select ID's
 * \{ */

uint *DRW_select_buffer_read(Depsgraph *depsgraph,
                             ARegion *region,
                             View3D *v3d,
                             const rcti *rect,
                             uint *r_buf_len,
                             const bool axismeld_visible_only)
{
  uint *buf = nullptr;
  uint buf_len = 0;

  /* Clamp rect. */
  rcti r{};
  r.xmin = 0;
  r.xmax = region->winx;
  r.ymin = 0;
  r.ymax = region->winy;

  /* Make sure that the rect is within the bounds of the viewport.
   * Some GPUs have problems reading pixels off limits. */
  rcti rect_clamp = *rect;
  if (BLI_rcti_isect(&r, &rect_clamp, &rect_clamp) && !BLI_rcti_is_empty(&rect_clamp)) {
    SELECTID_Context *select_ctx = DRW_select_engine_context_get();
    RegionView3D *rv3d = static_cast<RegionView3D *>(region->regiondata);

    DRW_gpu_context_enable();

    const int session = ed::mesh::isolate::selection_cache_key(v3d, depsgraph);
    const bool external_depth = axismeld_visible_only &&
                                (v3d->shading.type >= OB_SOLID || RETOPOLOGY_ENABLED(v3d));
    /* is_dirty updates the graph stamp and only checks transforms of selectable objects.
     * The occluders have no element IDs, so invalidate their depth on graph updates too. */
    const bool depth_dirty = external_depth &&
                             select_ctx->depsgraph_last_update != DEG_get_update_count(depsgraph);
    if (select_ctx->is_dirty(depsgraph, rv3d) || depth_dirty ||
        select_ctx->axismeld_component_session != session ||
        select_ctx->axismeld_visible_only != axismeld_visible_only ||
        select_ctx->axismeld_external_depth != external_depth)
    {
      select_ctx->axismeld_visible_only = axismeld_visible_only;
      select_ctx->axismeld_external_depth = external_depth;
      select_ctx->axismeld_component_session = session;
      /* Update drawing. */
      DRW_draw_select_id(depsgraph, region, v3d);
    }

    if (select_ctx->max_index_drawn_len > 1) {
      BLI_assert(region->winx == GPU_texture_width(DRW_engine_select_texture_get()) &&
                 region->winy == GPU_texture_height(DRW_engine_select_texture_get()));

      /* Read the UI32 pixels. */
      buf_len = BLI_rcti_size_x(rect) * BLI_rcti_size_y(rect);
      buf = MEM_new_array_uninitialized<uint>(buf_len, __func__);

      gpu::FrameBuffer *select_id_fb = DRW_engine_select_framebuffer_get();
      GPU_framebuffer_bind(select_id_fb);
      GPU_framebuffer_read_color(select_id_fb,
                                 rect_clamp.xmin,
                                 rect_clamp.ymin,
                                 BLI_rcti_size_x(&rect_clamp),
                                 BLI_rcti_size_y(&rect_clamp),
                                 1,
                                 0,
                                 GPU_DATA_UINT,
                                 buf);

      if (!BLI_rcti_compare(rect, &rect_clamp)) {
        /* The rect has been clamped so we need to realign the buffer and fill in the blanks */
        GPU_select_buffer_stride_realign(rect, &rect_clamp, buf);
      }
    }

    GPU_framebuffer_restore();
    DRW_gpu_context_disable();
  }

  if (r_buf_len) {
    *r_buf_len = buf_len;
  }

  return buf;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Select Bitmap from ID's
 *
 * Given a buffer of select ID's, fill in a booleans (true/false) per index.
 * #BLI_bitmap is used for memory efficiency.
 *
 * \{ */

uint *DRW_select_buffer_bitmap_from_rect(Depsgraph *depsgraph,
                                         ARegion *region,
                                         View3D *v3d,
                                         const rcti *rect,
                                         uint *r_bitmap_len,
                                         const bool axismeld_visible_only)
{
  SELECTID_Context *select_ctx = DRW_select_engine_context_get();

  rcti rect_px = *rect;
  rect_px.xmax += 1;
  rect_px.ymax += 1;

  uint buf_len;
  uint *buf = DRW_select_buffer_read(
      depsgraph, region, v3d, &rect_px, &buf_len, axismeld_visible_only);
  if (buf == nullptr) {
    return nullptr;
  }

  BLI_assert(select_ctx->max_index_drawn_len > 0);
  const uint bitmap_len = select_ctx->max_index_drawn_len - 1;

  BLI_bitmap *bitmap_buf = BLI_BITMAP_NEW(bitmap_len, __func__);
  const uint *buf_iter = buf;
  while (buf_len--) {
    const uint index = *buf_iter - 1;
    if (index < bitmap_len) {
      BLI_BITMAP_ENABLE(bitmap_buf, index);
    }
    buf_iter++;
  }
  MEM_delete(buf);

  if (r_bitmap_len) {
    *r_bitmap_len = bitmap_len;
  }

  return bitmap_buf;
}

uint *DRW_select_buffer_bitmap_from_circle(Depsgraph *depsgraph,
                                           ARegion *region,
                                           View3D *v3d,
                                           const int center[2],
                                           const int radius,
                                           uint *r_bitmap_len,
                                           const bool axismeld_visible_only)
{
  SELECTID_Context *select_ctx = DRW_select_engine_context_get();

  rcti rect{};
  rect.xmin = center[0] - radius;
  rect.xmax = center[0] + radius + 1;
  rect.ymin = center[1] - radius;
  rect.ymax = center[1] + radius + 1;

  const uint *buf = DRW_select_buffer_read(
      depsgraph, region, v3d, &rect, nullptr, axismeld_visible_only);

  if (buf == nullptr) {
    return nullptr;
  }

  BLI_assert(select_ctx->max_index_drawn_len > 0);
  const uint bitmap_len = select_ctx->max_index_drawn_len - 1;

  BLI_bitmap *bitmap_buf = BLI_BITMAP_NEW(bitmap_len, __func__);
  const uint *buf_iter = buf;
  const int radius_sq = radius * radius;
  for (int yc = -radius; yc <= radius; yc++) {
    for (int xc = -radius; xc <= radius; xc++, buf_iter++) {
      if (xc * xc + yc * yc < radius_sq) {
        /* Intentionally wrap to max value if this is zero. */
        const uint index = *buf_iter - 1;
        if (index < bitmap_len) {
          BLI_BITMAP_ENABLE(bitmap_buf, index);
        }
      }
    }
  }
  MEM_delete(buf);

  if (r_bitmap_len) {
    *r_bitmap_len = bitmap_len;
  }

  return bitmap_buf;
}

/* Half-open pixel runs. A turn normally extends the latest run. Sort only the separate
 * visits to a row, so repeated passes over an ID do not scan the same pixels again. */
using StrokeRuns = Vector<int2, 1>;

static void stroke_merge_runs(StrokeRuns &runs)
{
  if (runs.size() < 2) {
    return;
  }
  std::sort(runs.begin(), runs.end(), [](const int2 &a, const int2 &b) { return a.x < b.x; });
  int used = 0;
  for (const int2 span : runs) {
    if (used && runs[used - 1].y >= span.x) {
      runs[used - 1].y = std::max(runs[used - 1].y, span.y);
    }
    else {
      runs[used++] = span;
    }
  }
  runs.resize(used);
}

static void stroke_segment(const int2 a,
                           const int2 b,
                           const double radius,
                           const int width,
                           MutableSpan<StrokeRuns> rows,
                           rcti &bounds)
{
  /* Clip the scan range, not the segment. Clipping the endpoints would create false caps. */
  if (std::max(a.x, b.x) + radius < 0 || std::min(a.x, b.x) - radius >= width) {
    return;
  }
  const double height = double(rows.size());
  const int first = int(std::clamp(std::min(a.y, b.y) - radius, 0.0, height));
  const int end = int(std::clamp(std::max(a.y, b.y) + radius + 1.0, 0.0, height));
  const double dx = double(b.x) - a.x, dy = double(b.y) - a.y;
  const double length = std::hypot(dx, dy);
  const double nx = length > 0 ? radius * dy / length : 0.0;
  const double ny = length > 0 ? -radius * dx / length : 0.0;
  for (int y = first; y < end; y++) {
    double lo = width, hi = -1;
    /* Each horizontal slice of the capsule is a single interval. Its extrema lie
     * on the end circles or one of the two tangent segments. */
    for (const int2 p : {a, b}) {
      const double d = std::abs(double(y) - p.y);
      if (d <= radius) {
        const double x = std::sqrt((radius - d) * (radius + d));
        lo = std::min(lo, p.x - x);
        hi = std::max(hi, p.x + x);
      }
    }
    if (dy != 0.0) {
      for (const double side : {-1.0, 1.0}) {
        const double t = (double(y) - a.y - side * ny) / dy;
        if (t >= 0.0 && t <= 1.0) {
          const double x = a.x + t * dx + side * nx;
          lo = std::min(lo, x);
          hi = std::max(hi, x);
        }
      }
    }
    /* Include integer samples on the tangent, allowing for projection round-off. */
    const int left = int(std::max(0.0, std::ceil(lo - 1.0e-6)));
    const int right = int(std::min(double(width), std::floor(hi + 1.0e-6) + 1.0));
    if (left >= right) {
      continue;
    }
    StrokeRuns &runs = rows[y];
    if (!runs.is_empty() && runs.last().x <= right && runs.last().y >= left) {
      runs.last().x = std::min(runs.last().x, left);
      runs.last().y = std::max(runs.last().y, right);
    }
    else {
      runs.append(int2(left, right));
      if (runs.size() >= width) {
        stroke_merge_runs(runs);
      }
    }
    bounds.xmin = std::min(bounds.xmin, left);
    bounds.xmax = std::max(bounds.xmax, right);
    bounds.ymin = std::min(bounds.ymin, y);
    bounds.ymax = std::max(bounds.ymax, y + 1);
  }
}

uint *DRW_select_buffer_bitmap_from_stroke(Depsgraph *depsgraph,
                                           ARegion *region,
                                           View3D *v3d,
                                           const Span<int2> points,
                                           const int radius,
                                           uint *r_bitmap_len,
                                           const bool axismeld_visible_only)
{
  if (r_bitmap_len) {
    *r_bitmap_len = 0;
  }
  if (points.is_empty() || region->winx <= 0 || region->winy <= 0) {
    return nullptr;
  }

  Array<StrokeRuns> rows(region->winy);
  rcti bounds = {region->winx, 0, region->winy, 0};
  int2 prev = points.first();
  const double brush = std::max(1, radius);
  bool has_segment = false;
  for (const int2 point : points) {
    if (point != prev) {
      stroke_segment(prev, point, brush, region->winx, rows, bounds);
      prev = point;
      has_segment = true;
    }
  }
  if (!has_segment) {
    stroke_segment(prev, prev, brush, region->winx, rows, bounds);
  }
  if (bounds.xmin >= bounds.xmax || bounds.ymin >= bounds.ymax) {
    return nullptr;
  }

  const uint *buf = DRW_select_buffer_read(
      depsgraph, region, v3d, &bounds, nullptr, axismeld_visible_only);
  if (!buf) {
    return nullptr;
  }
  const uint bitmap_len = DRW_select_engine_context_get()->max_index_drawn_len - 1;
  BLI_bitmap *bitmap = BLI_BITMAP_NEW(bitmap_len, __func__);
  const int stride = BLI_rcti_size_x(&bounds);
  for (int y = bounds.ymin; y < bounds.ymax; y++) {
    StrokeRuns &runs = rows[y];
    stroke_merge_runs(runs);
    const uint *row = buf + (y - bounds.ymin) * stride;
    for (const int2 span : runs) {
      for (int x = span.x; x < span.y; x++) {
        const uint index = row[x - bounds.xmin] - 1;
        if (index < bitmap_len) {
          BLI_BITMAP_ENABLE(bitmap, index);
        }
      }
    }
  }
  MEM_delete(buf);
  if (r_bitmap_len) {
    *r_bitmap_len = bitmap_len;
  }
  return bitmap;
}

struct PolyMaskData {
  BLI_bitmap *px;
  int width;
};

static void drw_select_mask_px_cb(int x, int x_end, int y, void *user_data)
{
  PolyMaskData *data = static_cast<PolyMaskData *>(user_data);
  BLI_bitmap *px = data->px;
  int i = (y * data->width) + x;
  do {
    BLI_BITMAP_ENABLE(px, i);
    i++;
  } while (++x != x_end);
}

uint *DRW_select_buffer_bitmap_from_poly(Depsgraph *depsgraph,
                                         ARegion *region,
                                         View3D *v3d,
                                         const Span<int2> poly,
                                         const rcti *rect,
                                         uint *r_bitmap_len,
                                         const bool axismeld_visible_only)
{
  SELECTID_Context *select_ctx = DRW_select_engine_context_get();

  rcti rect_px = *rect;
  rect_px.xmax += 1;
  rect_px.ymax += 1;

  uint buf_len;
  uint *buf = DRW_select_buffer_read(
      depsgraph, region, v3d, &rect_px, &buf_len, axismeld_visible_only);
  if (buf == nullptr) {
    return nullptr;
  }

  BLI_bitmap *buf_mask = BLI_BITMAP_NEW(buf_len, __func__);

  PolyMaskData poly_mask_data;
  poly_mask_data.px = buf_mask;
  poly_mask_data.width = (rect->xmax - rect->xmin) + 1;

  BLI_bitmap_draw_2d_poly_v2i_n(rect_px.xmin,
                                rect_px.ymin,
                                rect_px.xmax,
                                rect_px.ymax,
                                poly,
                                drw_select_mask_px_cb,
                                &poly_mask_data);

  BLI_assert(select_ctx->max_index_drawn_len > 0);
  const uint bitmap_len = select_ctx->max_index_drawn_len - 1;

  BLI_bitmap *bitmap_buf = BLI_BITMAP_NEW(bitmap_len, __func__);
  const uint *buf_iter = buf;
  int i = 0;
  while (buf_len--) {
    const uint index = *buf_iter - 1;
    if (index < bitmap_len && BLI_BITMAP_TEST(buf_mask, i)) {
      BLI_BITMAP_ENABLE(bitmap_buf, index);
    }
    buf_iter++;
    i++;
  }
  MEM_delete(buf);
  MEM_delete(buf_mask);

  if (r_bitmap_len) {
    *r_bitmap_len = bitmap_len;
  }

  return bitmap_buf;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Find Single Select ID's
 *
 * Given a buffer of select ID's, find the a single select id.
 *
 * \{ */

uint DRW_select_buffer_sample_point(Depsgraph *depsgraph,
                                    ARegion *region,
                                    View3D *v3d,
                                    const int center[2])
{
  uint ret = 0;

  rcti rect{};
  rect.xmin = center[0];
  rect.xmax = center[0] + 1;
  rect.ymin = center[1];
  rect.ymax = center[1] + 1;

  uint buf_len;
  uint *buf = DRW_select_buffer_read(depsgraph, region, v3d, &rect, &buf_len);
  if (buf) {
    BLI_assert(0 != buf_len);
    ret = buf[0];
    MEM_delete(buf);
  }

  return ret;
}

struct SelectReadData {
  const void *val_ptr;
  uint id_min;
  uint id_max;
  uint r_index;
};

static bool select_buffer_test_fn(const void *__restrict value, void *__restrict userdata)
{
  SelectReadData *data = static_cast<SelectReadData *>(userdata);
  uint hit_id = *static_cast<uint *>(const_cast<void *>(value));
  if (hit_id && hit_id >= data->id_min && hit_id < data->id_max) {
    /* Start at 1 to confirm. */
    data->val_ptr = value;
    data->r_index = (hit_id - data->id_min) + 1;
    return true;
  }
  return false;
}

uint DRW_select_buffer_find_nearest_to_point(Depsgraph *depsgraph,
                                             ARegion *region,
                                             View3D *v3d,
                                             const int center[2],
                                             const uint id_min,
                                             const uint id_max,
                                             uint *dist)
{
  /* Create region around center (typically the mouse cursor).
   * This must be square and have an odd width. */

  rcti rect;
  BLI_rcti_init_pt_radius(&rect, center, *dist);
  rect.xmax += 1;
  rect.ymax += 1;

  int width = BLI_rcti_size_x(&rect);
  int height = width;

  /* Read from selection framebuffer. */

  uint buf_len;
  const uint *buf = DRW_select_buffer_read(depsgraph, region, v3d, &rect, &buf_len);

  if (buf == nullptr) {
    return 0;
  }

  const int shape[2] = {height, width};
  const int center_yx[2] = {(height - 1) / 2, (width - 1) / 2};
  SelectReadData data = {nullptr, id_min, id_max, 0};
  BLI_array_iter_spiral_square(buf, shape, center_yx, select_buffer_test_fn, &data);

  if (data.val_ptr) {
    size_t offset = (size_t(data.val_ptr) - size_t(buf)) / sizeof(*buf);
    int hit_x = offset % width;
    int hit_y = offset / width;
    *dist = uint(abs(hit_y - center_yx[0]) + abs(hit_x - center_yx[1]));
  }

  MEM_delete(buf);
  return data.r_index;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Object Utils
 * \{ */

bool DRW_select_buffer_elem_get(const uint sel_id,
                                uint &r_elem,
                                uint &r_base_index,
                                char &r_elem_type)
{
  SELECTID_Context *select_ctx = DRW_select_engine_context_get();

  for (const auto &item : select_ctx->elem_ranges.items()) {
    const ElemIndexRanges &ranges = item.value;
    Object *ob = item.key;
    if (!ranges.total.contains(sel_id)) {
      continue;
    }
    if (ranges.face.contains(sel_id)) {
      r_elem = sel_id - ranges.face.start();
      r_elem_type = SCE_SELECT_FACE;
      r_base_index = select_ctx->objects.first_index_of_try(ob);
      return r_base_index != -1;
    }
    if (ranges.edge.contains(sel_id)) {
      r_elem = sel_id - ranges.edge.start();
      r_elem_type = SCE_SELECT_EDGE;
      r_base_index = select_ctx->objects.first_index_of_try(ob);
      return r_base_index != -1;
    }
    if (ranges.vert.contains(sel_id)) {
      r_elem = sel_id - ranges.vert.start();
      r_elem_type = SCE_SELECT_VERTEX;
      r_base_index = select_ctx->objects.first_index_of_try(ob);
      return r_base_index != -1;
    }
  }
  return false;
}

uint DRW_select_buffer_context_offset_for_object_elem(Depsgraph *depsgraph,
                                                      Object *object,
                                                      char elem_type)
{
  SELECTID_Context *select_ctx = DRW_select_engine_context_get();

  Object *ob_eval = DEG_get_evaluated(depsgraph, object);

  const ElemIndexRanges base_ofs = select_ctx->elem_ranges.lookup_default(ob_eval,
                                                                          ElemIndexRanges{});

  if (elem_type == SCE_SELECT_VERTEX) {
    return base_ofs.vert.start();
  }
  if (elem_type == SCE_SELECT_EDGE) {
    return base_ofs.edge.start();
  }
  if (elem_type == SCE_SELECT_FACE) {
    return base_ofs.face.start();
  }
  BLI_assert(0);
  return 0;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Context
 * \{ */

void DRW_select_buffer_context_create(Depsgraph *depsgraph,
                                      const Span<Base *> bases,
                                      short select_mode)
{
  SELECTID_Context *select_ctx = DRW_select_engine_context_get();

  select_ctx->objects.reinitialize(bases.size());

  for (const int i : bases.index_range()) {
    Object *obj = bases[i]->object;
    select_ctx->objects[i] = DEG_get_evaluated(depsgraph, obj);
  }

  select_ctx->select_mode = select_mode;
  select_ctx->persmat = float4x4::zero();
}

/** \} */

}  // namespace blender
