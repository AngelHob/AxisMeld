/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include "AXM_uv_warp.hh"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#include <vector>

namespace blender::axismeld {
namespace {

bool valid_image(const WarpImage image, const size_t size)
{
  return image.width > 0 && image.height > 0 && image.width <= std::numeric_limits<int>::max() / 4 &&
         image.height <= std::numeric_limits<int>::max() / 4 &&
         uint64_t(image.width) * image.height * 4 == size;
}

void sample_rgba(const float *source,
                 const WarpImage image,
                 const double u,
                 const double v,
                 const UVWarpOptions options,
                 float *out)
{
  const auto resolve = [&](const int i, const int n) {
    return options.repeat ? (i + n) % n : std::clamp(i, 0, n - 1);
  };
  const auto pixel = [&](const int x, const int y) {
    return source + 4 * (size_t(resolve(y, image.height)) * image.width + resolve(x, image.width));
  };
  const double x = u * image.width - .5, y = v * image.height - .5;
  if (!options.bilinear) {
    std::copy_n(pixel(int(std::floor(x + .5)), int(std::floor(y + .5))), 4, out);
    return;
  }
  /* The old UV operator interpolated in double precision, even on float images. */
  const int i = int(std::floor(x)), j = int(std::floor(y));
  const double fx = x - i, fy = y - j;
  const float *a = pixel(i, j), *b = pixel(i + 1, j);
  const float *c = pixel(i, j + 1), *d = pixel(i + 1, j + 1);
  for (int k = 0; k < 4; k++) {
    const double low = a[k] * (1 - fx) + b[k] * fx;
    const double high = c[k] * (1 - fx) + d[k] * fx;
    out[k] = float(low * (1 - fy) + high * fy);
  }
}

void extend(float *pixels, const WarpImage image, std::vector<bool> &covered, const int padding)
{
  const int width = image.width, size = int(covered.size());
  std::vector<int> frontier, next;
  for (int i = 0; i < size; i++) {
    if (covered[i] && ((i % width != 0 && !covered[i - 1]) ||
                       (i % width != width - 1 && !covered[i + 1]) ||
                       (i >= width && !covered[i - width]) ||
                       (i + width < size && !covered[i + width])))
    {
      frontier.push_back(i);
    }
  }
  for (int step = 0; step < padding && !frontier.empty(); ++step) {
    next.clear();
    /* Preserve the original direction priority, including on one-pixel rows. */
    const auto fill = [&](const int i, const int j) {
      if (!covered[j]) {
        std::copy_n(pixels + i * 4, 4, pixels + j * 4);
        covered[j] = true;
        next.push_back(j);
      }
    };
    for (const int i : frontier) {
      if (i % width != 0) {
        fill(i, i - 1);
      }
    }
    for (const int i : frontier) {
      if (i % width != width - 1) {
        fill(i, i + 1);
      }
    }
    for (const int i : frontier) {
      if (i + width < size) {
        fill(i, i + width);
      }
    }
    for (const int i : frontier) {
      if (i >= width) {
        fill(i, i - width);
      }
    }
    frontier.swap(next);
  }
}

}  // namespace

bool uv_warp(const std::span<const float> source,
             const WarpImage input,
             const std::span<float> destination,
             const WarpImage output,
             const std::span<const float> triangles,
             const UVWarpOptions options)
{
  if (!valid_image(input, source.size()) || !valid_image(output, destination.size()) ||
      output.width > 16384 || output.height > 16384 || triangles.size() % 12 != 0 ||
      options.tile < 1001 || options.tile > 2000 || options.padding < 0 || options.padding > 128)
  {
    return false;
  }
  const int w = output.width, h = output.height;
  const int tile_x = (options.tile - 1001) % 10, tile_y = (options.tile - 1001) / 10;
  std::vector<bool> covered(w * h, false);
  bool mapped = false;
  for (size_t t = 0; t < triangles.size(); t += 12) {
    const float *src = triangles.data() + t, *dst = src + 6;
    if (!std::all_of(src, src + 12, [](float v) { return std::isfinite(v); })) {
      continue;
    }
    const auto x = [&](const int i) { return (double(dst[i * 2]) - tile_x) * w; };
    const auto y = [&](const int i) { return (double(dst[i * 2 + 1]) - tile_y) * h; };
    const double ux = x(1) - x(0), uy = y(1) - y(0);
    const double vx = x(2) - x(0), vy = y(2) - y(0);
    const double det = ux * vy - vx * uy;
    if (std::abs(det) < 1.e-12) {
      continue;
    }
    /* Clamp before integer conversion. User UV coordinates need not fit into an int. */
    const int left = int(std::clamp(std::min({x(0), x(1), x(2)}), 0., double(w)));
    const int bottom = int(std::clamp(std::min({y(0), y(1), y(2)}), 0., double(h)));
    const int right = int(std::ceil(std::clamp(std::max({x(0), x(1), x(2)}), 0., double(w))));
    const int top = int(std::ceil(std::clamp(std::max({y(0), y(1), y(2)}), 0., double(h))));
    if (left >= right || bottom >= top) {
      continue;
    }
    for (int row = bottom; row < top; ++row) {
      const double dy = row + (.5 - y(0));
      for (int col = left; col < right; ++col) {
        const int index = row * w + col;
        if (covered[index]) {
          continue;
        }
        const double dx = col + (.5 - x(0));
        const double a = (dx * vy - dy * vx) / det, b = (dy * ux - dx * uy) / det;
        if (a < -1.e-9 || b < -1.e-9 || a + b > 1. + 1.e-9) {
          continue;
        }
        const auto interpolate = [&](const int i) {
          const double origin = src[i];
          return origin + a * (src[i + 2] - origin) + b * (src[i + 4] - origin);
        };
        double u = interpolate(0), v = interpolate(1);
        if (options.repeat) {
          u -= std::floor(u);
          v -= std::floor(v);
        }
        else if (u < 0. || u > 1. || v < 0. || v > 1.) {
          continue;
        }
        sample_rgba(source.data(), input, u, v, options, destination.data() + index * 4);
        covered[index] = mapped = true;
      }
    }
  }
  if (mapped && options.padding) {
    extend(destination.data(), output, covered, options.padding);
  }
  return mapped;
}

}  // namespace blender::axismeld
