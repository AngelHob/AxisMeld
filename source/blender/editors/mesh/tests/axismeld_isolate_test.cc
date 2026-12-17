/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <utility>

#include "testing/testing.h"

#include "BKE_gtest_base.hh"

#include "DNA_scene_types.h"

#include "ED_axismeld_isolate.hh"

#include "bmesh.hh"

namespace blender::ed::mesh::isolate::tests {

class IsolateTest : public bke::BlenderGTestBase {
 protected:
  BMesh *bm = nullptr;
  BMVert *v[36] = {};
  BMFace *f[25] = {};
  Mask mask;

  void SetUp() override
  {
    BMeshCreateParams params{};
    bm = BM_mesh_create(&bm_mesh_allocsize_default, &params);
    for (int i = 0; i < 36; i++) {
      const float co[3] = {float(i % 6), float(i / 6), 0.0f};
      v[i] = BM_vert_create(bm, co, nullptr, BM_CREATE_NOP);
    }
    for (int i = 0; i < 25; i++) {
      const int a = i + i / 5;
      BMVert *ring[] = {v[a], v[a + 1], v[a + 7], v[a + 6]};
      f[i] = BM_face_create_verts(bm, ring, 4, nullptr, BM_CREATE_NOP, true);
      ASSERT_NE(f[i], nullptr);
    }
  }

  void TearDown() override
  {
    BM_mesh_free(bm);
  }

  void ensure()
  {
    BM_mesh_elem_index_ensure(bm, BM_ALL_NOLOOP);
    BM_mesh_elem_table_ensure(bm, BM_ALL_NOLOOP);
  }

  /* Construct the expected boundary from the grid coordinates, independent of face loops. */
  void expect_grid(const Span<int> expected)
  {
    ASSERT_EQ(mask.faces.size(), bm->totface);
    ASSERT_EQ(mask.edges.size(), bm->totedge);
    ASSERT_EQ(mask.verts.size(), bm->totvert);
    BitVector<> points(bm->totvert);
    BitVector<> edges(bm->totedge);
    for (const int face : expected) {
      const int a = face + face / 5;
      const int ring[] = {a, a + 1, a + 7, a + 6, a};
      for (int j = 0; j < 4; j++) {
        points[ring[j]].set();
        BMEdge *edge = BM_edge_exists(v[ring[j]], v[ring[j + 1]]);
        ASSERT_NE(edge, nullptr);
        edges[BM_elem_index_get(edge)].set();
      }
    }
    for (int i = 0; i < bm->totface; i++) {
      EXPECT_EQ(bool(mask.faces[i]), expected.contains(i)) << i;
    }
    for (int i = 0; i < bm->totedge; i++) {
      EXPECT_EQ(bool(mask.edges[i]), bool(edges[i])) << i;
    }
    for (int i = 0; i < bm->totvert; i++) {
      EXPECT_EQ(bool(mask.verts[i]), bool(points[i])) << i;
    }
  }

  void expect_cleared()
  {
    EXPECT_EQ(mask.faces.size(), 0);
    EXPECT_EQ(mask.edges.size(), 0);
    EXPECT_EQ(mask.verts.size(), 0);
  }
};

TEST_F(IsolateTest, PointAndRing)
{
  ensure();
  BM_vert_select_set(bm, v[14], true);
  ASSERT_EQ(from_selection(*bm, SCE_SELECT_VERTEX, mask), Status::Success);
  expect_grid({6, 7, 11, 12});
  for (const int i : {8, 9, 15}) {
    BM_vert_select_set(bm, v[i], true);
  }
  ASSERT_EQ(from_selection(*bm, SCE_SELECT_VERTEX, mask), Status::Success);
  expect_grid({1, 2, 3, 6, 7, 8, 11, 12, 13});
}

TEST_F(IsolateTest, EdgeEndpointsAndRing)
{
  ensure();
  BM_edge_select_set(bm, BM_edge_exists(v[8], v[9]), true);
  BM_vert_select_set(bm, v[35], true);
  ASSERT_EQ(from_selection(*bm, SCE_SELECT_EDGE, mask), Status::Success);
  expect_grid({1, 2, 3, 6, 7, 8});
  BM_edge_select_set(bm, BM_edge_exists(v[8], v[14]), true);
  BM_edge_select_set(bm, BM_edge_exists(v[9], v[15]), true);
  BM_edge_select_set(bm, BM_edge_exists(v[14], v[15]), true);
  ASSERT_EQ(from_selection(*bm, SCE_SELECT_EDGE, mask), Status::Success);
  expect_grid({1, 2, 3, 6, 7, 8, 11, 12, 13});
}

TEST_F(IsolateTest, FaceSelectionAndExplicitClosure)
{
  ensure();
  BM_face_select_set(bm, f[7], true);
  ASSERT_EQ(from_selection(*bm, SCE_SELECT_FACE, mask), Status::Success);
  expect_grid({7});
  ASSERT_EQ(from_faces(*bm, {8, 6, 8}, mask), Status::Success);
  expect_grid({6, 8});
  EXPECT_EQ(bm->totfacesel, 1);
  EXPECT_TRUE(BM_elem_flag_test(f[7], BM_ELEM_SELECT));
  EXPECT_EQ(from_faces(*bm, {6, -1}, mask), Status::UnsafeMapping);
  expect_cleared();
  EXPECT_EQ(from_faces(*bm, {25}, mask), Status::UnsafeMapping);
  EXPECT_EQ(from_faces(*bm, {}, mask), Status::Empty);
  expect_cleared();
}

TEST_F(IsolateTest, RejectMixedOrWrongDomain)
{
  BM_face_select_set(bm, f[7], true);
  ASSERT_EQ(from_selection(*bm, SCE_SELECT_FACE, mask), Status::Success);
  EXPECT_EQ(from_selection(*bm, SCE_SELECT_VERTEX | SCE_SELECT_FACE, mask), Status::MixedMode);
  expect_cleared();
  EXPECT_EQ(from_selection(*bm, 0, mask), Status::UnsafeMapping);
  EXPECT_EQ(from_selection(*bm, BM_FACE, mask), Status::UnsafeMapping);
  expect_cleared();
}

TEST_F(IsolateTest, HiddenAndLoose)
{
  BMVert *loose = BM_vert_create(bm, nullptr, nullptr, BM_CREATE_NOP);
  BM_vert_select_set(bm, loose, true);
  EXPECT_EQ(from_selection(*bm, SCE_SELECT_VERTEX, mask), Status::Empty);
  ensure();
  BM_vert_select_set(bm, v[14], true);
  BM_elem_flag_enable(f[6], BM_ELEM_HIDDEN);
  ASSERT_EQ(from_selection(*bm, SCE_SELECT_VERTEX, mask), Status::Success);
  expect_grid({7, 11, 12});
  EXPECT_EQ(from_faces(*bm, {6}, mask), Status::Empty);
  expect_cleared();
  BM_elem_flag_enable(v[14], BM_ELEM_HIDDEN);
  EXPECT_EQ(from_selection(*bm, SCE_SELECT_VERTEX, mask), Status::Empty);
  EXPECT_EQ(from_faces(*bm, {7}, mask), Status::Empty);
  EXPECT_TRUE(BM_elem_flag_test(f[6], BM_ELEM_HIDDEN));
  EXPECT_TRUE(BM_elem_flag_test(v[14], BM_ELEM_HIDDEN));
  EXPECT_TRUE(BM_elem_flag_test(v[14], BM_ELEM_SELECT));
}

TEST_F(IsolateTest, DirtyIndicesWithoutMutation)
{
  BMEdge *edge = BM_edge_exists(v[8], v[9]);
  BM_edge_select_set(bm, edge, true);
  BM_select_history_store(bm, edge);
  bm->act_face = f[1];
  const auto *history = bm->selected.first();
  ASSERT_NE(history, nullptr);
  const char indices = bm->elem_index_dirty;
  const char tables = bm->elem_table_dirty;
  BM_elem_index_set(v[8], 123);
  BM_elem_index_set(edge, 456);
  BM_elem_index_set(f[1], 789);
  ASSERT_EQ(from_selection(*bm, SCE_SELECT_EDGE, mask), Status::Success);
  EXPECT_EQ(bm->elem_index_dirty, indices);
  EXPECT_EQ(bm->elem_table_dirty, tables);
  EXPECT_EQ(bm->vtable, nullptr);
  EXPECT_EQ(bm->etable, nullptr);
  EXPECT_EQ(bm->ftable, nullptr);
  EXPECT_EQ(BM_elem_index_get(v[8]), 123);
  EXPECT_EQ(BM_elem_index_get(edge), 456);
  EXPECT_EQ(BM_elem_index_get(f[1]), 789);
  EXPECT_EQ(bm->selected.first(), history);
  EXPECT_EQ(bm->act_face, f[1]);
  EXPECT_EQ(bm->totvertsel, 2);
  EXPECT_EQ(bm->totedgesel, 1);
  EXPECT_EQ(bm->totfacesel, 0);
  ensure();
  expect_grid({1, 2, 3, 6, 7, 8});
  ASSERT_EQ(from_selection(*bm, SCE_SELECT_EDGE, mask), Status::Success);
  expect_grid({1, 2, 3, 6, 7, 8});
}

TEST_F(IsolateTest, StaleTablesAfterAppend)
{
  ensure();
  BMVert **old_table = bm->vtable;
  BMVert *a = BM_vert_create(bm, nullptr, nullptr, BM_CREATE_NOP);
  BMVert *b = BM_vert_create(bm, nullptr, nullptr, BM_CREATE_NOP);
  BMVert *ring[] = {v[35], a, b};
  BMFace *added = BM_face_create_verts(bm, ring, 3, nullptr, BM_CREATE_NOP, true);
  ASSERT_NE(added, nullptr);
  BM_face_select_set(bm, added, true);
  ASSERT_EQ(from_selection(*bm, SCE_SELECT_FACE, mask), Status::Success);
  EXPECT_EQ(bm->vtable, old_table);
  EXPECT_EQ(bm->elem_table_dirty & BM_ALL_NOLOOP, BM_ALL_NOLOOP);
  ensure();
  EXPECT_TRUE(mask.faces[BM_elem_index_get(added)]);
  EXPECT_TRUE(mask.verts[BM_elem_index_get(a)]);
  EXPECT_TRUE(mask.verts[BM_elem_index_get(b)]);
  EXPECT_TRUE(mask.edges[BM_elem_index_get(BM_edge_exists(a, b))]);
  EXPECT_FALSE(mask.faces[24]);
}

TEST_F(IsolateTest, InconsistentCleanCache)
{
  ensure();
  ASSERT_EQ(from_faces(*bm, {7}, mask), Status::Success);
  BM_elem_index_set(v[0], 1);
  EXPECT_EQ(from_faces(*bm, {7}, mask), Status::UnsafeMapping);
  EXPECT_EQ(BM_elem_index_get(v[0]), 1);
  BM_elem_index_set(v[0], 0);
  expect_cleared();
  std::swap(bm->ftable[6], bm->ftable[7]);
  EXPECT_EQ(from_faces(*bm, {7}, mask), Status::UnsafeMapping);
  std::swap(bm->ftable[6], bm->ftable[7]);
  expect_cleared();
}

}  // namespace blender::ed::mesh::isolate::tests
