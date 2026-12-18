/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <vector>

#include "BLI_implicit_sharing_ptr.hh"
#include "BLI_math_vector_types.hh"

namespace blender {
struct BMesh;
struct Depsgraph;
struct Main;
struct Mesh;
struct ViewLayer;
struct Object;
struct View3D;
}  // namespace blender

namespace blender::ed::mesh::isolate {
struct CopySet;
struct Mask;

/* The private Session owns the table; the public API never exposes it. */
std::shared_ptr<CopySet> *copy_slot(const View3D *view,
                                    const Mask *required,
                                    const Depsgraph *depsgraph = nullptr);

struct CopyTopology {
  int verts, edges, faces, corners;
  std::vector<uint32_t> words;

  static uint64_t word_count(const int v, const int e, const int f, const int c)
  {
    return (uint64_t(v) + 31) / 32 + 2ULL * e + f + 2ULL * c;
  }

  /* Compare a Mesh in exactly the order emitted from BM, including first corner and winding.
   * Precondition: caller checked sizes of all attributes against the four domain counts. */
  template<typename Data> bool matches(const Data &data) const
  {
    if (words.size() != word_count(verts, edges, faces, corners) || data.offsets[0] != 0 ||
        data.offsets[faces] != corners)
    {
      return false;
    }
    size_t i = 0;
    uint32_t hidden = 0;
    for (int v = 0; v < verts; v++) {
      hidden |= uint32_t(data.hidden(0, v)) << (v & 31);
      if ((v & 31) == 31 || v + 1 == verts) {
        if (words[i++] != hidden) {
          return false;
        }
        hidden = 0;
      }
    }
    for (int e = 0; e < edges; e++) {
      const uint32_t flag = uint32_t(data.hidden(1, e)) << 31;
      if (data.edges[e][0] < 0 || words[i++] != (uint32_t(data.edges[e][0]) | flag) ||
          words[i++] != uint32_t(data.edges[e][1]))
      {
        return false;
      }
    }
    for (int f = 0; f < faces; f++) {
      const int start = data.offsets[f], end = data.offsets[f + 1];
      const uint32_t flag = uint32_t(data.hidden(2, f)) << 31;
      if (end < start || end > corners || words[i++] != (uint32_t(end - start) | flag)) {
        return false;
      }
      for (int j = start; j < end; j++) {
        if (words[i++] != uint32_t(data.corner_verts[j]) ||
            words[i++] != uint32_t(data.corner_edges[j]))
        {
          return false;
        }
      }
    }
    return i == words.size();
  }
};

struct Buffer {
  const ImplicitSharingInfo *info = nullptr;
  const void *data = nullptr;
  int64_t version = 0;
  bool single = false;
};

struct CopyData {
  std::array<Buffer, 7> buffers;
  const int *offsets;
  const int2 *edges;
  const int *corner_verts;
  const int *corner_edges;

  bool hidden(const int domain, const int index) const
  {
    const Buffer &b = buffers[domain + 4];
    return b.data && static_cast<const bool *>(b.data)[b.single ? 0 : index];
  }

  bool read(const Mesh &mesh, const CopyTopology &topology);
};

/* Reading Mesh.edges and Mesh.polygons via RNA can itself request writable arrays. A new
 * version requires comparison, not automatic rejection. Do not keep foreign arrays alive. */
struct CopyCache {
  struct Token {
    WeakImplicitSharingPtr info;
    uintptr_t address = 0;
    int64_t version = 0;
    bool single = false;
  };
  std::array<Token, 7> tokens;
  bool verified = false;

  bool check(const Mesh &mesh, const CopyTopology &topology)
  {
    CopyData data;
    return data.read(mesh, topology) && check_data(data, topology);
  }

  template<typename Data> bool check_data(const Data &data, const CopyTopology &topology)
  {
    for (size_t i = 0; i < tokens.size(); i++) {
      const Buffer &b = data.buffers[i];
      const Token &t = tokens[i];
      if (b.info != t.info.get() || uintptr_t(b.data) != t.address || b.version != t.version ||
          b.single != t.single)
      {
        /* Remember a rejected evaluated buffer too. Never rescan a stable mismatch per frame. */
        verified = topology.matches(data);
        for (size_t j = 0; j < tokens.size(); j++) {
          const Buffer &current = data.buffers[j];
          if (current.info) {
            current.info->add_weak_user();
          }
          tokens[j] = {WeakImplicitSharingPtr(current.info),
                       uintptr_t(current.data),
                       current.version,
                       current.single};
        }
        break;
      }
    }
    return verified;
  }
};

/* Value-only across Main replacement. Zero means live. One never authorizes a copy. */
struct CopyTicket {
  unsigned int object_uid, mesh_uid;
  uint64_t paused_at;
};

enum class CopyPresence { Missing, Live, Invalid };

inline CopyPresence copy_presence(const bool object_present,
                                  const bool mesh_present,
                                  const bool matching)
{
  if (!object_present && !mesh_present) {
    return CopyPresence::Missing;
  }
  return object_present && mesh_present && matching ? CopyPresence::Live : CopyPresence::Invalid;
}

/* No discovery. A redo may only consume its own ticket after both IDs were absent.
 * A single direct duplicate cannot explain multiple disappearances. */
template<typename Probe>
static std::vector<CopyTicket> advance_copies(const std::vector<CopyTicket> &before,
                                              const uint64_t step,
                                              const bool redo,
                                              Probe probe)
{
  std::vector<CopyTicket> after;
  if (step < 2 || before.size() > 256) {
    return after;
  }
  bool changed = false;
  for (CopyTicket ticket : before) {
    const CopyPresence now = probe(ticket);
    if (now == CopyPresence::Invalid) {
      return {};
    }
    if (ticket.paused_at == 0 && now == CopyPresence::Missing) {
      if (redo || changed) {
        return {};
      }
      changed = true;
      ticket.paused_at = step;
    }
    else if (ticket.paused_at != 0 && now == CopyPresence::Live) {
      if (!redo || changed || ticket.paused_at != step) {
        return {};
      }
      changed = true;
      ticket.paused_at = 0;
    }
    else if (ticket.paused_at == step) {
      return {};
    }
    after.push_back(ticket);
  }
  return after;
}

std::vector<CopyTicket> capture_copies(const View3D *view,
                                       Main &bmain,
                                       ViewLayer &layer,
                                       const std::vector<CopyTicket> &paused);
void restore_copies(const View3D *view,
                    const Mask &mask,
                    Main &bmain,
                    ViewLayer &layer,
                    Object &source,
                    const std::vector<CopyTicket> &before,
                    uint64_t step,
                    bool redo,
                    std::vector<CopyTicket> &paused,
                    std::shared_ptr<const CopyTopology> &shared);

bool attach_copy(const View3D *view,
                 const Mask *mask,
                 Object &source,
                 Object &copy,
                 BMesh &bm,
                 std::shared_ptr<const CopyTopology> &shared);
}  // namespace blender::ed::mesh::isolate
