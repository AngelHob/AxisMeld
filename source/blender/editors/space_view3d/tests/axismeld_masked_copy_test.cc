/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <algorithm>
#include <vector>

#include "testing/testing.h"
#include "view3d_axismeld_copy_intern.hh"

namespace blender::ed::mesh::isolate::tests {
namespace {

/* Two adjacent triangles sharing edge 2. Match the exact BM traversal order. */
const CopyTopology triangles{4,
                             5,
                             2,
                             6,
                             {0,
                              0, 1, 1, 2, 2, 0, 2, 3, 3, 0,
                              3, 0, 0, 1, 1, 2, 2,
                              3, 0, 2, 2, 3, 3, 4}};

struct TriangleData : CopyData {
  int starts[3] = {0, 3, 6};
  int2 endpoints[5] = {{0, 1}, {1, 2}, {2, 0}, {2, 3}, {3, 0}};
  int vertices[6] = {0, 1, 2, 0, 2, 3};
  int indices[6] = {0, 1, 2, 2, 3, 4};
  mutable int reads = 0;

  TriangleData()
  {
    offsets = starts;
    edges = endpoints;
    corner_verts = vertices;
    corner_edges = indices;
  }

  bool hidden(const int domain, const int index) const
  {
    reads++;
    return CopyData::hidden(domain, index);
  }
};

TEST(axismeld_masked_copy, OrderedCornersEdgesAndOffsets)
{
  TriangleData data;
  ASSERT_TRUE(triangles.matches(data));
  std::rotate(data.vertices, data.vertices + 1, data.vertices + 3);
  std::rotate(data.indices, data.indices + 1, data.indices + 3);
  EXPECT_FALSE(triangles.matches(data));
  std::rotate(data.vertices, data.vertices + 2, data.vertices + 3);
  std::rotate(data.indices, data.indices + 2, data.indices + 3);
  ASSERT_TRUE(triangles.matches(data));
  std::swap(data.indices[0], data.indices[1]);
  EXPECT_FALSE(triangles.matches(data));
  std::swap(data.indices[0], data.indices[1]);
  std::swap(data.endpoints[2][0], data.endpoints[2][1]);
  EXPECT_FALSE(triangles.matches(data));
  std::swap(data.endpoints[2][0], data.endpoints[2][1]);
  for (const int bad : {-1, 4, 7}) {
    data.starts[1] = bad;
    EXPECT_FALSE(triangles.matches(data));
  }
  data.starts[1] = 3;
  ASSERT_TRUE(triangles.matches(data));
  CopyTopology truncated = triangles;
  truncated.words.pop_back();
  EXPECT_FALSE(truncated.matches(data));
  EXPECT_EQ(CopyTopology::word_count(1000000, 2000000, 1000000, 4000000), 13031250u);
}

TEST(axismeld_masked_copy, HiddenDomainsAndStorageChanges)
{
  for (int domain = 0; domain < 3; domain++) {
    TriangleData data;
    bool flags[5] = {false, true};
    bool clear[5] = {};
    Buffer &buffer = data.buffers[domain + 4];
    buffer.data = flags;
    CopyCache cache;
    EXPECT_FALSE(cache.check_data(data, triangles));
    /* Same address, but a single false value applies to the entire domain. */
    buffer.single = true;
    EXPECT_TRUE(cache.check_data(data, triangles));
    buffer.single = false;
    EXPECT_FALSE(cache.check_data(data, triangles));
    buffer.data = clear;
    EXPECT_TRUE(cache.check_data(data, triangles));
  }
}

struct SharingProbe final : ImplicitSharingInfo {
  bool released_data = false;
  bool released_info = false;

  void delete_data_only() override
  {
    released_data = true;
  }

  void delete_self_with_data() override
  {
    released_info = true;
  }
};

TEST(axismeld_masked_copy, CachedMatchesAndRejectionsHoldOnlyWeakReferences)
{
  SharingProbe first, second;
  ImplicitSharingPtr<> owner_a(&first);
  ImplicitSharingPtr<> owner_b(&second);
  TriangleData data;
  data.buffers[0] = {&first, data.starts};
  data.buffers[1] = {&first, data.endpoints};
  data.buffers[2] = {&second, data.vertices};
  data.buffers[3] = {&first, data.indices};
  {
    CopyCache cache;
    ASSERT_TRUE(cache.check_data(data, triangles));
    EXPECT_EQ(data.reads, 11);
    for (int i = 0; i < 32; i++) {
      EXPECT_TRUE(cache.check_data(data, triangles));
    }
    EXPECT_EQ(data.reads, 11);
    ASSERT_EQ(first.strong_users(), 1);
    ASSERT_EQ(second.strong_users(), 1);

    /* Different owner at an identical address and version. */
    data.buffers[2].info = &first;
    std::swap(data.vertices[0], data.vertices[1]);
    EXPECT_FALSE(cache.check_data(data, triangles));
    const int rejected_reads = data.reads;
    for (int i = 0; i < 32; i++) {
      EXPECT_FALSE(cache.check_data(data, triangles));
    }
    EXPECT_EQ(data.reads, rejected_reads);
    std::swap(data.vertices[0], data.vertices[1]);
    data.buffers[2].info = &second;
    ASSERT_TRUE(cache.check_data(data, triangles));

    const int previous = data.reads;
    second.tag_ensured_mutable();
    data.buffers[2].version = second.version();
    EXPECT_TRUE(cache.check_data(data, triangles));
    EXPECT_EQ(data.reads, previous + 11);
    second.tag_ensured_mutable();
    data.buffers[2].version = second.version();
    std::swap(data.vertices[1], data.vertices[2]);
    EXPECT_FALSE(cache.check_data(data, triangles));

    owner_a = nullptr;
    owner_b = nullptr;
    EXPECT_TRUE(first.released_data && second.released_data);
    EXPECT_FALSE(first.released_info || second.released_info);
  }
  EXPECT_TRUE(first.released_info && second.released_info);
}

using History = std::vector<CopyTicket>;

static auto live(const unsigned int a = 0, const unsigned int b = 0)
{
  return [=](const CopyTicket &ticket) {
    const bool present = ticket.object_uid == a || ticket.object_uid == b;
    return copy_presence(present, present, ticket.mesh_uid == ticket.object_uid + 100);
  };
}

TEST(axismeld_masked_copy, PairedIdentityAndBranch)
{
  EXPECT_EQ(copy_presence(true, false, true), CopyPresence::Invalid);
  EXPECT_EQ(copy_presence(false, true, true), CopyPresence::Invalid);
  EXPECT_EQ(copy_presence(true, true, false), CopyPresence::Invalid);
  EXPECT_EQ(copy_presence(false, false, false), CopyPresence::Missing);
  EXPECT_EQ(copy_presence(true, true, true), CopyPresence::Live);

  const History one{{10, 110, 0}};
  const History paused = advance_copies(one, 2, false, live());
  ASSERT_EQ(paused.size(), 1u);
  EXPECT_EQ(paused[0].paused_at, 2u);
  const History back = advance_copies(paused, 2, true, live(10));
  ASSERT_EQ(back.size(), 1u);
  EXPECT_EQ(back[0].object_uid, 10u);
  EXPECT_EQ(back[0].mesh_uid, 110u);
  EXPECT_EQ(back[0].paused_at, 0u);

  /* Exited view, wrong branch, substituted object, or replaced mesh. */
  EXPECT_TRUE(advance_copies({}, 2, true, live(10)).empty());
  EXPECT_TRUE(advance_copies(paused, 3, true, live(10)).empty());
  EXPECT_TRUE(advance_copies(paused, 2, true, live(11)).empty());
  EXPECT_TRUE(advance_copies({{10, 111, 2}}, 2, true, live(10)).empty());
  EXPECT_TRUE(advance_copies(one, 1, false, live()).empty());
  EXPECT_TRUE(advance_copies(one, 0, false, live()).empty());
}

TEST(axismeld_masked_copy, ConsecutiveStepsAndAmbiguousChanges)
{
  const History two{{10, 110, 0}, {11, 111, 0}};
  const History second = advance_copies(two, 3, false, live(10));
  ASSERT_EQ(second.size(), 2u);
  EXPECT_EQ(second[0].paused_at, 0u);
  EXPECT_EQ(second[1].paused_at, 3u);
  const History both = advance_copies(second, 2, false, live());
  ASSERT_EQ(both.size(), 2u);
  EXPECT_EQ(both[0].paused_at, 2u);
  EXPECT_EQ(both[1].paused_at, 3u);
  const History first = advance_copies(both, 2, true, live(10));
  ASSERT_EQ(first.size(), 2u);
  EXPECT_EQ(first[0].paused_at, 0u);
  EXPECT_EQ(first[1].paused_at, 3u);
  const History all = advance_copies(first, 3, true, live(10, 11));
  ASSERT_EQ(all.size(), 2u);
  EXPECT_EQ(all[0].paused_at, 0u);
  EXPECT_EQ(all[1].paused_at, 0u);

  EXPECT_TRUE(advance_copies(two, 3, false, live()).empty());
  EXPECT_TRUE(advance_copies(both, 2, true, live(10, 11)).empty());
  EXPECT_TRUE(advance_copies(two, 3, true, live(10)).empty());
  EXPECT_TRUE(advance_copies(first, 4, true, live(10, 11)).empty());
}

TEST(axismeld_masked_copy, TicketLimit)
{
  History tickets;
  for (unsigned int id = 1; id <= 256; id++) {
    tickets.push_back({id, id + 100, 0});
  }
  const auto present = [](const CopyTicket &) { return CopyPresence::Live; };
  EXPECT_EQ(advance_copies(tickets, 42, false, present).size(), 256u);
  tickets.push_back({257, 357, 0});
  EXPECT_TRUE(advance_copies(tickets, 42, false, present).empty());
}

}  // namespace
}  // namespace blender::ed::mesh::isolate::tests
