/* SPDX-FileCopyrightText: 2007 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 *
 * Interactive editmesh knife tool.
 */

#include <algorithm>
#include <cmath>
#include <memory>
#include <optional>
#include <string>

#include <fmt/format.h>

#include "MEM_guardedalloc.h"

#include "BLF_api.hh"

#include "BLI_array.hh"
#include "BLI_listbase.hh"
#include "BLI_map.hh"
#include "BLI_math_color_c.hh"
#include "BLI_math_geom.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_rotation_c.hh"
#include "BLI_math_vector.hh"
#include "BLI_math_vector_types.hh"

#include "BLI_memarena.hh"
#include "BLI_rect.hh"
#include "BLI_set.hh"
#include "BLI_stack_c.hh"
#include "BLI_string_utf8.hh"
#include "BLI_time.hh"
#include "BLI_vector.hh"

#include "BLT_translation.hh"

#include "BKE_bvhutils.hh"
#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_global.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_library.hh"
#include "BKE_main.hh"
#include "BKE_mesh_types.hh"
#include "BKE_report.hh"
#include "BKE_scene.hh"
#include "BKE_screen.hh"
#include "BKE_unit.hh"
#include "BKE_wm_runtime.hh"

#include "GPU_immediate.hh"
#include "GPU_immediate_util.hh"
#include "GPU_matrix.hh"
#include "GPU_state.hh"

#include "ED_axismeld_isolate.hh"
#include "ED_axismeld_point_history.hh"
#include "ED_axismeld_snap_keys.hh"
#include "ED_gizmo_utils.hh"
#include "ED_mesh.hh"
#include "ED_mesh_loopcut_isolate.hh"
#include "ED_numinput.hh"
#include "ED_screen.hh"
#include "ED_space_api.hh"
#include "ED_transform.hh"
#include "ED_transform_snap_object_context.hh"
#include "ED_view3d.hh"

#include "WM_api.hh"
#include "WM_tool_handoff.hh"
#include "WM_toolsystem.hh"
#include "WM_types.hh"

#include "DNA_layer_types.h"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_screen_types.h"
#include "DNA_userdef_types.h"
#include "DNA_windowmanager_types.h"
#include "DNA_workspace_types.h"

#include "UI_interface.hh"
#include "UI_resources.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"

#include "DEG_depsgraph.hh"
#include "DEG_depsgraph_query.hh"

#include "DNA_modifier_types.h"

#include "editmesh_axismeld_slice.hh"
#include "mesh_intern.hh" /* Own include. */

namespace blender {

/* Detect isolated holes and fill them. */
#define USE_NET_ISLAND_CONNECT

#define KMAXDIST (10 * UI_SCALE_FAC) /* Max mouse distance from edge before not detecting it. */

static float knife_edge_snap_radius(const bool axismeld)
{
  return axismeld ? 14.0f * UI_SCALE_FAC : KMAXDIST;
}

/* WARNING: Knife float precision is fragile:
 * Be careful before making changes here see: (#43229, #42864, #42459, #41164).
 */
#define KNIFE_FLT_EPS 0.00001f
#define KNIFE_FLT_EPS_SQUARED (KNIFE_FLT_EPS * KNIFE_FLT_EPS)
#define KNIFE_FLT_EPSBIG 0.0005f

#define KNIFE_FLT_EPS_PX_VERT 0.5f
#define KNIFE_FLT_EPS_PX_EDGE 0.05f
#define KNIFE_FLT_EPS_PX_FACE 0.05f

#define KNIFE_DEFAULT_ANGLE_SNAPPING_INCREMENT 30.0f
#define KNIFE_MIN_ANGLE_SNAPPING_INCREMENT 0.0f
#define KNIFE_MAX_ANGLE_SNAPPING_INCREMENT 180.0f

struct KnifeColors {
  bool domain_points = false;
  uchar marker[3][3]; /* Original vertex, edge split, face interior. */
  uchar line[3];
  uchar edge[3];
  uchar edge_extra[3];
  uchar curpoint[3];
  uchar curpoint_a[4];
  uchar point[3];
  uchar point_a[4];
  uchar xaxis[3];
  uchar yaxis[3];
  uchar zaxis[3];
  uchar axis_extra[3];
};

/* Knife-tool Operator. */
struct KnifeVert {
  BMVert *v; /* Non-null if this is an original vert. */
  ListBaseT<LinkData> edges;
  ListBaseT<LinkData> faces;

  /* Index of the associated object.
   * -1 represents the absence of an object. */
  int ob_index;

  float co[3];   /* Vertex position in the original mesh. Equivalent to #BMVert::co[3]. */
  float3 cageco; /* Vertex position in the Cage mesh and in World Space. */
  bool is_cut;   /* Along a cut created by user input (will draw too). */
  bool is_invalid;
  bool is_splitting; /* Created when an edge was split. */
};

struct KnifeEdge {
  KnifeVert *v1, *v2;
  BMFace *basef; /* Face to restrict face fill to. */
  ListBaseT<LinkData> faces;

  BMEdge *e;   /* Non-null if this is an original edge. */
  bool is_cut; /* Along a cut created by user input (will draw too). */
  bool is_invalid;
  int splits; /* Number of times this edge has been split. */
};

struct KnifeLineHit {
  float hit[3], cagehit[3];
  float schit[2]; /* Screen coordinates for cagehit. */
  float l;        /* Lambda along cut line. */
  float m;        /* Depth front-to-back. */

  /* Exactly one of kfe, v, or f should be non-null,
   * saying whether cut line crosses and edge,
   * is snapped to a vert, or is in the middle of some face. */
  KnifeEdge *kfe;
  KnifeVert *v;
  BMFace *f;

  /* Index of the associated object.
   * -1 represents the absence of an object. */
  int ob_index;
};

struct KnifePosData {
  float3 cage;

  /* At most one of vert, edge, or bmface should be non-null,
   * saying whether the point is snapped to a vertex, edge, or in a face.
   * If none are set, this point is in space and is_space should be true. */
  KnifeVert *vert;
  KnifeEdge *edge;
  BMFace *bmface;

  /* Index of the associated object.
   * -1 represents the absence of an object. */
  int ob_index;

  float2 mval; /* Mouse screen position (may be non-integral if snapped to something). */

  bool is_space() const
  {
    return this->ob_index == -1;
  }
};

struct KnifeMeasureData {
  float cage[3];
  float mval[2];
  bool is_stored;
};

struct KnifeUndoFrame {
  int cuts;         /* Line hits cause multiple edges/cuts to be created at once. */
  int splits;       /* Number of edges split. */
  KnifePosData pos; /* Store previous KnifePosData. */
  KnifeMeasureData mdata;
};

struct KnifeBVH {
  BVHTree *tree; /* Knife Custom BVH Tree. */

  /* Used by #knife_bvh_raycast_cb to store the intersecting triangles. */
  Span<std::array<BMLoop *, 3>> looptris;
  int ob_index;

  /* Use #bm_ray_cast_cb_elem_not_in_face_check. */
  bool (*filter_cb)(BMFace *f, void *userdata);
  void *filter_data;
};

/** Additional per-object data. */
struct KnifeObjectInfo {
  Array<float3> positions_cage;

  /**
   * Optionally allocate triangle indices, these are needed for non-interactive knife
   * projection as multiple cuts are made without the BVH being updated.
   * Using these indices the it's possible to access `cagecos` even if the face has been cut
   * and the loops in `em->looptris` no longer refer to the original triangles, see: #97153.
   */
  Array<int3> tri_indices;

  /** Only assigned for convenient access. */
  BMEditMesh *em;
  BMesh *bm;
};

enum KnifeMode { MODE_IDLE, MODE_DRAGGING, MODE_CONNECT, MODE_PANNING };

/* Only numeric data may survive in the hover cache. A component session has one
 * immutable face domain on one edit mesh. Zero keeps the native multi-object path. */
struct KnifeIsolation {
  int session = 0;
  uint64_t update_count = 0;
  std::shared_ptr<const BitVector<>> faces;

  bool contains(const BMFace *face) const
  {
    if (!faces) {
      return true;
    }
    const int index = BM_elem_index_get(face);
    return index >= 0 && index < faces->size() && (*faces)[index];
  }

  bool capture(const ViewContext &vc, const Span<Object *> objects)
  {
    session = ed::mesh::isolate::active_session(vc.v3d);
    if (!session) {
      return true;
    }
    if (!vc.obedit || objects.size() != 1 || objects[0] != vc.obedit) {
      return false;
    }
    const auto *mask = ed::mesh::isolate::drawing_mask(
        vc.v3d, DEG_get_evaluated(vc.depsgraph, vc.obedit), vc.depsgraph);
    if (!mask) {
      return false;
    }
    const BMEditMesh *em = BKE_editmesh_from_object(vc.obedit);
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(vc.obedit);
    if (!em || !bm || em->looptris.size() != bm->totloop - 2 * bm->totface) {
      return false;
    }
    BM_mesh_elem_index_ensure(bm, BM_FACE);
    faces = std::make_shared<BitVector<>>(mask->faces);
    update_count = DEG_get_update_count(vc.depsgraph);
    return true;
  }
};

/* Everything that points into the temporary cut graph moves together. Geometry,
 * the BVH, draw callbacks, selection and the operator's undo ownership stay put. */
struct KnifeStroke {
  MemArena *arena;

  Map<BMVert *, KnifeVert *> *origvertmap;
  Map<BMEdge *, KnifeEdge *> *origedgemap;
  Map<BMFace *, ListBaseT<LinkData> *> *kedgefacemap;
  Map<BMFace *, int> *facetrimap;

  BLI_mempool *kverts;
  BLI_mempool *kedges;

  BLI_Stack *undostack;
  BLI_Stack *splitstack; /* Store edge splits by #knife_split_edge. */

  /* Used for drag-cutting. */
  Vector<KnifeLineHit> linehits;

  /* Data for mouse-position-derived data. */
  KnifePosData curr; /* Current point under the cursor. */
  KnifePosData prev; /* Last added cut (a line draws from the cursor to this). */
  KnifePosData init; /* The first point in the cut-list, used for closing the loop. */

  /* Number of knife edges `kedges`. */
  int totkedge;
  /* Number of knife vertices, `kverts`. */
  int totkvert;

  BLI_mempool *refs;

  KnifeEdge *step_edge = nullptr;
  KnifeEdge *snap_ref_edge;
  int snap_ref_edges_count;
  int snap_edge; /* Used by #KNF_MODAL_CYCLE_ANGLE_SNAP_EDGE to choose an edge for snapping. */
  KnifeMeasureData mdata; /* Data for distance and angle drawing calculations. */

  KnifeUndoFrame *undo; /* Current undo frame. */
  bool is_drag_undo;
};

/* No KnifeVert or KnifeEdge address survives a replacement graph. */
struct KnifeAnchor {
  float3 cage;
  int ob_index;
  BMVert *vert;
  BMEdge *edge;
  BMFace *face;
  int cuts;
  int splits;
  bool midpoint;
};

/* A negative index appends one point. A move also replaces the incoming frame of
 * the next point, even if that neighbor's own position did not change. */
struct KnifePointEdit {
  int count;
  int index;
  KnifeAnchor point;
  KnifeAnchor next;
};

struct KnifePointDrag {
  Vector<KnifeAnchor> anchors;
  bool history_active = false;
  Vector<KnifePointEdit> moves;
  Vector<KnifePointEdit> redo;

  void forget_history()
  {
    moves.clear();
    redo.clear();
  }

  std::optional<KnifeStroke> original;
  Vector<float3> extra_hits;
  float matrix[4][4];
  int width, height;
  int hover = -1;
  int index = -1;
  int button = 0;
  int press_xy[2];
  bool enabled = false;
  bool invalid = false;
};

/* Slice handles are in the invoking region. Never reproject them through a different view
 * or reuse their hit list after a view change. */
struct KnifeSlice {
  ed::transform::AxisMeldSnapKeys snap_keys{};
  float2 mouse{};
  bool snapped = false;
  float2 ends[2]{};
  float2 original[2]{};
  float2 press{};
  int press_xy[2]{};
  int button = 0;
  int handle = -1;
  bool pending = false;
  bool waiting_for_second = false;
  bool active = false;
  bool quick = false;
  bool visible_only = false;
  bool valid = false;
  /* One preview only. Never store a destructive side choice on the tool. */
  int result = 0;
  bool flip = false;
  bool output_ready = false;
  bool output_done = false;
  float3 world_point{};
  float3 world_normal{};
  float3 offset{};
};

/* struct for properties used while drawing */
struct KnifeTool_OpData : KnifeStroke {
  KnifePointDrag reposition;
  KnifeSlice slice;

  ARegion *region;   /* Region that knifetool was activated in. */
  void *draw_handle; /* For drawing preview loop. */
  ViewContext vc;    /* NOTE: _don't_ use 'mval', instead use the one we define below. */

  Scene *scene;

  /* Used for swapping current object when in multi-object edit mode. */
  Vector<Object *> objects;

  /** Array `objects_len` length of additional per-object data. */
  Array<KnifeObjectInfo> objects_info;

  /* Reused for edge-net filling. */
  struct {
    /* Cleared each use. */
    Set<BMEdge *> *edge_visit;
#ifdef USE_NET_ISLAND_CONNECT
    MemArena *arena;
#endif
  } edgenet;

  KnifeBVH bvh;
  KnifeIsolation isolation;

  bool no_cuts; /* A cut has not been made yet. */
  /* A committed whole-object copy must survive discarding the stroke. */
  bool copied_while_cutting = false;
  bool workspace_changed = false;

  float vthresh;
  float ethresh;
  bool axismeld_edge_snap;
  KnifeColors colors;

  /* Run by the UI or not. */
  bool is_interactive;

  /* Operator options. */
  bool cut_through;   /* Preference, can be modified at runtime (that feature may go). */
  bool only_select;   /* Set on initialization. */
  bool select_result; /* Set on initialization. */

  bool is_ortho;
  float ortho_extent;
  float ortho_extent_center[3];

  float clipsta, clipend;

  enum KnifeMode mode;
  bool is_drag_hold;

  int prevmode;
  bool snap_midpoints;
  /** Zero keeps the native midpoint path outside the Maya tool. */
  bool axismeld_maya_modifiers = false;
  bool point_snap_enabled = false;
  ed::transform::AxisMeldSnapKeys point_snap_keys{};
  bool axismeld_perpendicular = false;
  float3 guide_axes[2]{};
  Vector<float2> step_marks;
  int axismeld_snap_divisions = 0;
  /* Non-zero only for percentage steps; divisions is then the exclusive upper bound. */
  float axismeld_snap_percent = 0.0f;
  bool axismeld_snap_first = false;
  /* Backspace can leave the original tool modal waiting for a fresh start. */
  bool axismeld_can_restart = false;
  bool axismeld_restarting = false;
  float2 restart_mouse{};
  float axismeld_smoothing_angle = -1.0f;
  int axismeld_cut_segments = 1;
  float axismeld_loop_flow = 0.0f;
  struct LoopTarget {
    KnifeVert *point;
    float3 co;
  };
  Vector<LoopTarget> loop_targets;
  bool ignore_edge_snapping;
  bool ignore_vert_snapping;

  /* Only an isolated stroke-local press can replay a modal action on key-up. */
  int point_tap = EVENT_NONE;
  int point_press[2] = {};
  double point_time = 0.0;

  NumInput num;
  float angle_snapping_increment; /* Degrees */

  /* Use to check if we're currently dragging an angle snapped line. */
  short angle_snapping_mode;
  bool is_angle_snapping;
  bool angle_snapping;
  float angle;
  /* Relative angle snapping reference edge. */

  short constrain_axis;
  short constrain_axis_mode;
  bool axis_constrained;
  char axis_string[2];

  short dist_angle_mode;
  bool show_dist_angle;

  bool depth_test;

  bool has_non_midpoint_steps() const
  {
    /* A percentage above 50 still has one interior point, but it is not the midpoint. */
    return axismeld_snap_divisions > 2 || axismeld_snap_percent > 50.0f;
  }
};

enum {
  KNF_MODAL_CANCEL = 1,
  KNF_MODAL_CONFIRM,
  KNF_MODAL_UNDO,
  KNF_MODAL_MIDPOINT_ON,
  KNF_MODAL_MIDPOINT_OFF,
  KNF_MODAL_NEW_CUT,
  KNF_MODAL_IGNORE_SNAP_ON,
  KNF_MODAL_IGNORE_SNAP_OFF,
  KNF_MODAL_ADD_CUT,
  KNF_MODAL_ANGLE_SNAP_TOGGLE,
  KNF_MODAL_CYCLE_ANGLE_SNAP_EDGE,
  KNF_MODAL_CUT_THROUGH_TOGGLE,
  KNF_MODAL_SHOW_DISTANCE_ANGLE_TOGGLE,
  KNF_MODAL_DEPTH_TEST_TOGGLE,
  KNF_MODAL_PANNING,
  KNF_MODAL_X_AXIS,
  KNF_MODAL_Y_AXIS,
  KNF_MODAL_Z_AXIS,
  KNF_MODAL_ADD_CUT_CLOSED,
  KNF_MODAL_DUPLICATE_OBJECT, /* Private action resolved from the live edit command. */
  KNF_MODAL_REDO,
};

enum {
  KNF_CONSTRAIN_ANGLE_MODE_NONE = 0,
  KNF_CONSTRAIN_ANGLE_MODE_SCREEN = 1,
  KNF_CONSTRAIN_ANGLE_MODE_RELATIVE = 2
};

enum {
  KNF_CONSTRAIN_AXIS_NONE = 0,
  KNF_CONSTRAIN_AXIS_X = 1,
  KNF_CONSTRAIN_AXIS_Y = 2,
  KNF_CONSTRAIN_AXIS_Z = 3
};

enum {
  KNF_CONSTRAIN_AXIS_MODE_NONE = 0,
  KNF_CONSTRAIN_AXIS_MODE_GLOBAL = 1,
  KNF_CONSTRAIN_AXIS_MODE_LOCAL = 2
};

enum {
  KNF_MEASUREMENT_NONE = 0,
  KNF_MEASUREMENT_BOTH = 1,
  KNF_MEASUREMENT_DISTANCE = 2,
  KNF_MEASUREMENT_ANGLE = 3
};

/* -------------------------------------------------------------------- */
/** \name Drawing
 * \{ */

static void knife_draw_line(const KnifeTool_OpData *kcd, const uchar color[3])
{
  if (compare_v3v3(kcd->prev.cage, kcd->curr.cage, KNIFE_FLT_EPSBIG)) {
    return;
  }
  const float3 dir = math::normalize(kcd->curr.cage - kcd->prev.cage) * kcd->vc.v3d->clip_end;
  const float3 v1 = kcd->prev.cage + dir;
  const float3 v2 = kcd->prev.cage - dir;

  uint pos = GPU_vertformat_attr_add(immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  immUniformColor3ubv(color);
  GPU_line_width(2.0);
  immBegin(GPU_PRIM_LINES, 2);
  immVertex3fv(pos, v1);
  immVertex3fv(pos, v2);
  immEnd();
  immUnbindProgram();
}

static void knifetool_draw_angle_snapping(const KnifeTool_OpData *kcd)
{
  if (kcd->axismeld_perpendicular && !kcd->angle_snapping) {
    const float size = ED_view3d_pixel_size_no_ui_scale(kcd->vc.rv3d, kcd->prev.cage) *
                       UI_SCALE_FAC * 52.0f;
    const uint pos = GPU_vertformat_attr_add(
        immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32_32);
    const float width = GPU_line_width_get();
    immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
    immUniformColor3ub(155, 155, 155);
    GPU_line_width(1.0f);
    immBegin(GPU_PRIM_LINES, 4);
    for (const float3 &axis : kcd->guide_axes) {
      const float3 a = kcd->prev.cage - axis * size;
      const float3 b = kcd->prev.cage + axis * size;
      immVertex3fv(pos, a);
      immVertex3fv(pos, b);
    }
    immEnd();
    GPU_line_width(1.75f * UI_SCALE_FAC);
    immUniformColor3ub(105, 224, 140);
    immBegin(GPU_PRIM_LINES, 2);
    immVertex3fv(pos, kcd->prev.cage);
    immVertex3fv(pos, kcd->curr.cage);
    immEnd();
    GPU_line_width(width);
    immUnbindProgram();
    return;
  }
  uchar color[3];
  ui::theme::get_color_3ubv(TH_TRANSFORM, color);
  knife_draw_line(kcd, color);
}

static void knifetool_draw_orientation_locking(const KnifeTool_OpData *kcd)
{
  const uchar *color;
  switch (kcd->constrain_axis) {
    case KNF_CONSTRAIN_AXIS_X: {
      color = kcd->colors.xaxis;
      break;
    }
    case KNF_CONSTRAIN_AXIS_Y: {
      color = kcd->colors.yaxis;
      break;
    }
    case KNF_CONSTRAIN_AXIS_Z: {
      color = kcd->colors.zaxis;
      break;
    }
    default: {
      color = kcd->colors.axis_extra;
      break;
    }
  }
  knife_draw_line(kcd, color);
}

static void knifetool_draw_visible_distances(const KnifeTool_OpData *kcd)
{
  GPU_matrix_push_projection();
  GPU_matrix_push();
  GPU_matrix_identity_set();
  wmOrtho2_region_pixelspace(kcd->region);

  uint pos = GPU_vertformat_attr_add(immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);

  char numstr[256];
  float numstr_size[2];
  float posit[2];
  const float bg_margin = 4.0f * UI_SCALE_FAC;
  const float font_size = 14.0f;
  const int distance_precision = 4;

  /* Calculate distance and convert to string. */
  const float cut_len = len_v3v3(kcd->prev.cage, kcd->curr.cage);

  const UnitSettings &unit = kcd->scene->unit;
  if (unit.system == USER_UNIT_NONE) {
    SNPRINTF_UTF8(numstr, "%.*f", distance_precision, cut_len);
  }
  else {
    BKE_unit_value_as_string_scaled(
        numstr, sizeof(numstr), cut_len, distance_precision, B_UNIT_LENGTH, unit, false, true);
  }

  BLF_enable(blf_mono_font, BLF_ROTATION);
  BLF_size(blf_mono_font, font_size * UI_SCALE_FAC);
  BLF_rotation(blf_mono_font, 0.0f);
  BLF_width_and_height(blf_mono_font, numstr, sizeof(numstr), &numstr_size[0], &numstr_size[1]);

  /* Center text. */
  mid_v2_v2v2(posit, kcd->prev.mval, kcd->curr.mval);
  posit[0] -= numstr_size[0] / 2.0f;
  posit[1] -= numstr_size[1] / 2.0f;

  /* Draw text background. */
  float color_back[4] = {0.0f, 0.0f, 0.0f, 0.5f}; /* TODO: Replace with theme color. */
  immUniformColor4fv(color_back);

  GPU_blend(GPU_BLEND_ALPHA);
  immRectf(pos,
           posit[0] - bg_margin,
           posit[1] - bg_margin,
           posit[0] + bg_margin + numstr_size[0],
           posit[1] + bg_margin + numstr_size[1]);
  GPU_blend(GPU_BLEND_NONE);
  immUnbindProgram();

  /* Draw text. */
  uchar color_text[3];
  ui::theme::get_color_3ubv(TH_TEXT, color_text);

  BLF_color3ubv(blf_mono_font, color_text);
  BLF_position(blf_mono_font, posit[0], posit[1], 0.0f);
  BLF_draw(blf_mono_font, numstr, sizeof(numstr));
  BLF_disable(blf_mono_font, BLF_ROTATION);

  GPU_matrix_pop();
  GPU_matrix_pop_projection();
}

static void knifetool_draw_angle(const KnifeTool_OpData *kcd,
                                 const float start[3],
                                 const float mid[3],
                                 const float end[3],
                                 const float start_ss[2],
                                 const float mid_ss[2],
                                 const float end_ss[2],
                                 const float angle)
{
  const RegionView3D *rv3d = static_cast<const RegionView3D *>(kcd->region->regiondata);
  const int arc_steps = 24;
  const float arc_size = 64.0f * UI_SCALE_FAC;
  const float bg_margin = 4.0f * UI_SCALE_FAC;
  const float cap_size = 4.0f * UI_SCALE_FAC;
  const float font_size = 14.0f;
  const int angle_precision = 3;

  /* Angle arc in 3d space. */
  GPU_blend(GPU_BLEND_ALPHA);

  const uint pos_3d = GPU_vertformat_attr_add(
      immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);

  {
    float dir_tmp[3];
    float ar_coord[3];

    float dir_a[3];
    float dir_b[3];
    float quat[4];
    float axis[3];
    float arc_angle;

    Object *ob = kcd->objects[kcd->bvh.ob_index];
    const float inverse_average_scale = 1 / (ob->object_to_world().ptr()[0][0] +
                                             ob->object_to_world().ptr()[1][1] +
                                             ob->object_to_world().ptr()[2][2]);

    const float px_scale =
        3.0f * inverse_average_scale *
        (ED_view3d_pixel_size_no_ui_scale(rv3d, mid) *
         std::min({arc_size, len_v2v2(start_ss, mid_ss) / 2.0f, len_v2v2(end_ss, mid_ss) / 2.0f}));

    sub_v3_v3v3(dir_a, start, mid);
    sub_v3_v3v3(dir_b, end, mid);
    normalize_v3(dir_a);
    normalize_v3(dir_b);

    cross_v3_v3v3(axis, dir_a, dir_b);
    arc_angle = angle_normalized_v3v3(dir_a, dir_b);

    axis_angle_to_quat(quat, axis, arc_angle / arc_steps);

    copy_v3_v3(dir_tmp, dir_a);

    immUniformThemeColor3(TH_WIRE);
    GPU_line_width(1.0);

    immBegin(GPU_PRIM_LINE_STRIP, arc_steps + 1);
    for (int j = 0; j <= arc_steps; j++) {
      madd_v3_v3v3fl(ar_coord, mid, dir_tmp, px_scale);
      mul_qt_v3(quat, dir_tmp);

      immVertex3fv(pos_3d, ar_coord);
    }
    immEnd();
  }

  immUnbindProgram();

  /* Angle text and background in 2d space. */
  GPU_matrix_push_projection();
  GPU_matrix_push();
  GPU_matrix_identity_set();
  wmOrtho2_region_pixelspace(kcd->region);

  uint pos_2d = GPU_vertformat_attr_add(immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);

  /* Angle as string. */
  char numstr[256];
  float numstr_size[2];
  float posit[2];

  const UnitSettings &unit = kcd->scene->unit;
  if (unit.system == USER_UNIT_NONE) {
    SNPRINTF_UTF8(numstr, "%.*f" BLI_STR_UTF8_DEGREE_SIGN, angle_precision, RAD2DEGF(angle));
  }
  else {
    BKE_unit_value_as_string(numstr,
                             sizeof(numstr),
                             double(angle),
                             angle_precision,
                             B_UNIT_ROTATION,
                             unit,
                             false,
                             true);
  }

  BLF_enable(blf_mono_font, BLF_ROTATION);
  BLF_size(blf_mono_font, font_size * UI_SCALE_FAC);
  BLF_rotation(blf_mono_font, 0.0f);
  BLF_width_and_height(blf_mono_font, numstr, sizeof(numstr), &numstr_size[0], &numstr_size[1]);

  posit[0] = mid_ss[0] + (cap_size * 2.0f);
  posit[1] = mid_ss[1] - (numstr_size[1] / 2.0f);

  /* Draw text background. */
  float color_back[4] = {0.0f, 0.0f, 0.0f, 0.5f}; /* TODO: Replace with theme color. */
  immUniformColor4fv(color_back);

  GPU_blend(GPU_BLEND_ALPHA);
  immRectf(pos_2d,
           posit[0] - bg_margin,
           posit[1] - bg_margin,
           posit[0] + bg_margin + numstr_size[0],
           posit[1] + bg_margin + numstr_size[1]);
  GPU_blend(GPU_BLEND_NONE);
  immUnbindProgram();

  /* Draw text. */
  uchar color_text[3];
  ui::theme::get_color_3ubv(TH_TEXT, color_text);

  BLF_color3ubv(blf_mono_font, color_text);
  BLF_position(blf_mono_font, posit[0], posit[1], 0.0f);
  BLF_rotation(blf_mono_font, 0.0f);
  BLF_draw(blf_mono_font, numstr, sizeof(numstr));
  BLF_disable(blf_mono_font, BLF_ROTATION);

  GPU_matrix_pop();
  GPU_matrix_pop_projection();

  GPU_blend(GPU_BLEND_NONE);
}

static void knifetool_draw_visible_angles(const KnifeTool_OpData *kcd)
{
  KnifeVert *kfv;
  KnifeVert *tempkfv;
  KnifeEdge *kfe;
  KnifeEdge *tempkfe;

  if (kcd->curr.vert) {
    kfv = kcd->curr.vert;

    float min_angle = FLT_MAX;
    float angle = 0.0f;
    float *end;

    kfe = static_cast<KnifeEdge *>(kfv->edges.first()->data);
    for (LinkData &ref : kfv->edges) {
      tempkfe = static_cast<KnifeEdge *>(ref.data);
      if (tempkfe->v1 != kfv) {
        tempkfv = tempkfe->v1;
      }
      else {
        tempkfv = tempkfe->v2;
      }
      angle = angle_v3v3v3(kcd->prev.cage, kcd->curr.cage, tempkfv->cageco);
      if (angle < min_angle) {
        min_angle = angle;
        kfe = tempkfe;
        end = tempkfv->cageco;
      }
    }

    if (min_angle > KNIFE_FLT_EPSBIG) {
      /* Last vertex in screen space. */
      float end_ss[2];
      ED_view3d_project_float_global(kcd->region, end, end_ss, V3D_PROJ_TEST_NOP);

      knifetool_draw_angle(kcd,
                           kcd->prev.cage,
                           kcd->curr.cage,
                           end,
                           kcd->prev.mval,
                           kcd->curr.mval,
                           end_ss,
                           min_angle);
    }
  }
  else if (kcd->curr.edge) {
    kfe = kcd->curr.edge;

    /* Check for most recent cut (if cage is part of previous cut). */
    if (!compare_v3v3(kfe->v1->cageco, kcd->prev.cage, KNIFE_FLT_EPSBIG) &&
        !compare_v3v3(kfe->v2->cageco, kcd->prev.cage, KNIFE_FLT_EPSBIG))
    {
      /* Determine acute angle. */
      float angle1 = angle_v3v3v3(kcd->prev.cage, kcd->curr.cage, kfe->v1->cageco);
      float angle2 = angle_v3v3v3(kcd->prev.cage, kcd->curr.cage, kfe->v2->cageco);

      float angle;
      float *end;
      if (angle1 < angle2) {
        angle = angle1;
        end = kfe->v1->cageco;
      }
      else {
        angle = angle2;
        end = kfe->v2->cageco;
      }

      /* Last vertex in screen space. */
      float end_ss[2];
      ED_view3d_project_float_global(kcd->region, end, end_ss, V3D_PROJ_TEST_NOP);

      knifetool_draw_angle(
          kcd, kcd->prev.cage, kcd->curr.cage, end, kcd->prev.mval, kcd->curr.mval, end_ss, angle);
    }
  }

  if (kcd->prev.vert) {
    kfv = kcd->prev.vert;
    float min_angle = FLT_MAX;
    float angle = 0.0f;
    float *end;

    /* If using relative angle snapping, always draw angle to reference edge. */
    if (kcd->is_angle_snapping && kcd->angle_snapping_mode == KNF_CONSTRAIN_ANGLE_MODE_RELATIVE) {
      kfe = kcd->snap_ref_edge;
      if (kfe->v1 != kfv) {
        tempkfv = kfe->v1;
      }
      else {
        tempkfv = kfe->v2;
      }
      min_angle = angle_v3v3v3(kcd->curr.cage, kcd->prev.cage, tempkfv->cageco);
      end = tempkfv->cageco;
    }
    else {
      /* Choose minimum angle edge. */
      kfe = static_cast<KnifeEdge *>(kfv->edges.first()->data);
      for (LinkData &ref : kfv->edges) {
        tempkfe = static_cast<KnifeEdge *>(ref.data);
        if (tempkfe->v1 != kfv) {
          tempkfv = tempkfe->v1;
        }
        else {
          tempkfv = tempkfe->v2;
        }
        angle = angle_v3v3v3(kcd->curr.cage, kcd->prev.cage, tempkfv->cageco);
        if (angle < min_angle) {
          min_angle = angle;
          kfe = tempkfe;
          end = tempkfv->cageco;
        }
      }
    }

    if (min_angle > KNIFE_FLT_EPSBIG) {
      /* Last vertex in screen space. */
      float end_ss[2];
      ED_view3d_project_float_global(kcd->region, end, end_ss, V3D_PROJ_TEST_NOP);

      knifetool_draw_angle(kcd,
                           kcd->curr.cage,
                           kcd->prev.cage,
                           end,
                           kcd->curr.mval,
                           kcd->prev.mval,
                           end_ss,
                           min_angle);
    }
  }
  else if (kcd->prev.edge) {
    /* Determine acute angle. */
    kfe = kcd->prev.edge;
    float angle1 = angle_v3v3v3(kcd->curr.cage, kcd->prev.cage, kfe->v1->cageco);
    float angle2 = angle_v3v3v3(kcd->curr.cage, kcd->prev.cage, kfe->v2->cageco);

    float angle;
    float *end;
    /* kcd->prev.edge can have one vertex part of cut and one part of mesh? */
    /* This never seems to happen for kcd->curr.edge. */
    if ((!kcd->prev.vert || kcd->prev.vert->v == kfe->v1->v) || kfe->v1->is_cut) {
      angle = angle2;
      end = kfe->v2->cageco;
    }
    else if ((!kcd->prev.vert || kcd->prev.vert->v == kfe->v2->v) || kfe->v2->is_cut) {
      angle = angle1;
      end = kfe->v1->cageco;
    }
    else {
      if (angle1 < angle2) {
        angle = angle1;
        end = kfe->v1->cageco;
      }
      else {
        angle = angle2;
        end = kfe->v2->cageco;
      }
    }

    /* Last vertex in screen space. */
    float end_ss[2];
    ED_view3d_project_float_global(kcd->region, end, end_ss, V3D_PROJ_TEST_NOP);

    knifetool_draw_angle(
        kcd, kcd->curr.cage, kcd->prev.cage, end, kcd->curr.mval, kcd->prev.mval, end_ss, angle);
  }
  else if (kcd->mdata.is_stored && !kcd->prev.is_space()) {
    float angle = angle_v3v3v3(kcd->curr.cage, kcd->prev.cage, kcd->mdata.cage);
    knifetool_draw_angle(kcd,
                         kcd->curr.cage,
                         kcd->prev.cage,
                         kcd->mdata.cage,
                         kcd->curr.mval,
                         kcd->prev.mval,
                         kcd->mdata.mval,
                         angle);
  }
}

static void knifetool_draw_dist_angle(const KnifeTool_OpData *kcd)
{
  switch (kcd->dist_angle_mode) {
    case KNF_MEASUREMENT_BOTH: {
      knifetool_draw_visible_distances(kcd);
      knifetool_draw_visible_angles(kcd);
      break;
    }
    case KNF_MEASUREMENT_DISTANCE: {
      knifetool_draw_visible_distances(kcd);
      break;
    }
    case KNF_MEASUREMENT_ANGLE: {
      knifetool_draw_visible_angles(kcd);
      break;
    }
  }
}

/* Draw in pixel space. The paint cursor uses window coordinates, the running knife uses
 * region coordinates. Measure the actual cage segment, never its perspective projection. */
static void knife_draw_edge_percent(const KnifeTool_OpData &data, const float2 &offset)
{
  const KnifePosData &hit = data.curr;
  const KnifeEdge *edge = hit.edge;
  if (!data.axismeld_edge_snap || data.ignore_edge_snapping || data.is_drag_hold || hit.vert ||
      !edge || edge->is_invalid || edge->v1->is_invalid || edge->v2->is_invalid)
  {
    return;
  }
  const float3 delta = edge->v2->cageco - edge->v1->cageco;
  const float length_sq = math::length_squared(delta);
  if (!(length_sq > 0.0f) || !std::isfinite(length_sq)) {
    return;
  }
  const float3 rel = hit.cage - edge->v1->cageco;
  const float t = math::dot(rel, delta) / length_sq;
  if (!(t > 0.0f && t < 1.0f) || math::length_squared(rel - delta * t) > 1e-6f * length_sq) {
    return;
  }

  float2 start, point;
  if (ED_view3d_project_float_global(
          data.region, edge->v1->cageco, start, V3D_PROJ_TEST_CLIP_NEAR) != V3D_PROJ_RET_OK ||
      ED_view3d_project_float_global(
          data.region, hit.cage, point, V3D_PROJ_TEST_CLIP_NEAR) != V3D_PROJ_RET_OK)
  {
    return;
  }
  const float scale = UI_SCALE_FAC;
  if (!data.step_marks.is_empty()) {
    const uint pos = GPU_vertformat_attr_add(
        immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
    immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
    for (const float2 &dot : data.step_marks) {
      const float2 p = dot + offset;
      immUniformColor3ub(205, 205, 205);
      imm_draw_circle_fill_2d(pos, p.x, p.y, 2.6f * scale, 8);
      immUniformColor3ub(18, 18, 18);
      imm_draw_circle_fill_2d(pos, p.x, p.y, 1.9f * scale, 8);
    }
    immUnbindProgram();
  }
  const float extent = math::length(start - point);
  const float width = data.region->winx, height = data.region->winy;
  if (!(extent > 8 * scale && point.x >= 0 && point.x < width && point.y >= 0 && point.y < height)) {
    return;
  }

  char label[16];
  SNPRINTF_UTF8(label, "%.1f%%", double(t) * 100.0);
  BLF_size(blf_mono_font, 12.0f * scale);
  float w, h;
  BLF_width_and_height(blf_mono_font, label, sizeof(label), &w, &h);
  const float pad = 4 * scale, gap = 16 * scale;
  /* Keep the label away from the short tick toward the zero end. */
  const float2 dir = (start - point) / extent;
  const bool right = (dir.x <= 0 && point.x + gap + w + pad < width) ||
                     point.x - gap - w < pad;
  const float x = right ? point.x + gap : point.x - gap - w;
  const float y = point.y + gap + h + pad < height ? point.y + gap : point.y - gap - h;
  if (x < pad || y < pad || x + w + pad > width || y + h + pad > height) {
    return;
  }
  const float2 origin = offset + float2(x, y);
  const float2 a = offset + point + dir * (6 * scale);
  const float2 b = offset + point + dir * std::min(extent, 15 * scale);
  const GPUBlend old_blend = GPU_blend_get();
  const float old_width = GPU_line_width_get();
  GPU_blend(GPU_BLEND_ALPHA);
  const uint pos = GPU_vertformat_attr_add(immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  immUniformColor4ub(16, 16, 16, 215);
  immRectf(pos, origin.x - pad, origin.y - pad, origin.x + w + pad, origin.y + h + pad);
  GPU_line_width(3.0f * scale);
  immUniformColor3ub(255, 220, 112);
  immBegin(GPU_PRIM_LINES, 2);
  immVertex2fv(pos, a);
  immVertex2fv(pos, b);
  immEnd();
  immUnbindProgram();
  GPU_line_width(old_width);
  BLF_color3ub(blf_mono_font, 255, 220, 112);
  BLF_position(blf_mono_font, origin.x, origin.y, 0.0f);
  BLF_draw(blf_mono_font, label, sizeof(label));
  GPU_blend(old_blend);
}

/* A snap can retain a face and an edge underneath a more precise vertex hit.
 * A previous stroke endpoint may already have become a temporary KnifeVert. */
static int knife_marker_index(const KnifeVert *vert, const KnifeEdge *edge)
{
  if (vert) {
    return vert->v ? 0 : (vert->is_splitting ? 1 : 2);
  }
  return edge ? 1 : 2;
}

static void knife_marker_groups(const KnifeColors &colors,
                                const Vector<float3, 32> (&groups)[3],
                                const uint pos,
                                const bool preview)
{
  for (int i = 0; i < 3; i++) {
    if (groups[i].is_empty()) {
      continue;
    }
    immUniformColor3ubvAlpha(colors.marker[i], preview ? 102 : 255);
    immUniform1f("size", (preview ? (i == 0 ? 11.0f : 7.0f) : 5.0f) * UI_SCALE_FAC);
    immBegin(GPU_PRIM_POINTS, uint(groups[i].size()));
    for (const float3 &co : groups[i]) {
      immVertex3fv(pos, co);
    }
    immEnd();
  }
}

/* Interpolate in cage space, before the perspective divide. Preview points are
 * display-only; they must never become snap targets or extra undo frames. */
static void knife_division_markers(Vector<float3> &markers,
                                   const float3 &a,
                                   const float3 &b,
                                   const int segments)
{
  if (segments < 2 || markers.size() + segments > 32769 || equals_v3v3(a, b)) {
    return;
  }
  for (int i = 1; i < segments; i++) {
    markers.append(math::interpolate(a, b, float(i) / float(segments)));
  }
}

static void knife_draw_division_markers(const Span<float3> markers)
{
  if (markers.is_empty()) {
    return;
  }
  const uint pos = GPU_vertformat_attr_add(
      immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_POINT_UNIFORM_SIZE_UNIFORM_COLOR_AA);
  immUniformColor3ub(14, 14, 14);
  immUniform1f("size", 5.0f * UI_SCALE_FAC);
  immBegin(GPU_PRIM_POINTS, uint(markers.size()));
  for (const float3 &point : markers) {
    immVertex3fv(pos, point);
  }
  immEnd();
  immUnbindProgram();
}

/* Called with the knife's uniform 3D line shader. Make the operation side
 * legible in both camera types, at a constant on-screen size. */
static void knife_draw_slice_side(const KnifeTool_OpData &data, const uint pos)
{
  const KnifeSlice &slice = data.slice;
  if (!slice.active || !slice.result || !slice.valid) {
    return;
  }
  const float2 delta = slice.ends[1] - slice.ends[0];
  const float length = math::length(delta);
  if (!(length > 0.0f)) {
    return;
  }
  const float2 axis = delta / length;
  const float2 normal = float2(axis.y, -axis.x) * (slice.flip ? -1.0f : 1.0f);
  const float2 center = (slice.ends[0] + slice.ends[1]) * 0.5f;
  const float2 tip = center + normal * (42.0f * UI_SCALE_FAC);
  const auto point = [&](const float2 &mouse) {
    float3 world;
    ED_view3d_win_to_3d(data.vc.v3d, data.region, data.prev.cage, mouse, world);
    immVertex3fv(pos, world);
  };
  const GPUDepthTest depth = GPU_depth_test_get();
  GPU_depth_test(GPU_DEPTH_NONE);
  if (slice.result == 2) {
    immUniformColor3ub(255, 75, 68);
  }
  else {
    immUniformColor3ub(77, 228, 255);
  }
  immBegin(GPU_PRIM_LINES, 18);
  for (int i = 0; i < 7; i++) {
    point(center + normal * ((i * 6.0f + 1.0f) * UI_SCALE_FAC));
    point(center + normal * ((i * 6.0f + 4.0f) * UI_SCALE_FAC));
  }
  for (const float sign : {-1.0f, 1.0f}) {
    point(tip);
    point(tip + (axis * (6.0f * sign) - normal * 8.0f) * UI_SCALE_FAC);
  }
  immEnd();
  GPU_depth_test(depth);
}

static bool knife_restart_loop(const bContext *C,
                               const KnifeTool_OpData &data,
                               const wmEvent &event,
                               int button);

/* Modal loop selection drawing callback. */
static void knifetool_draw(const bContext *C, ARegion *region, void *arg)
{
  const KnifeTool_OpData *kcd = static_cast<const KnifeTool_OpData *>(arg);
  if (kcd->axismeld_restarting && region->runtime->gizmo_map &&
      WM_gizmomap_group_find(region->runtime->gizmo_map, "MESH_GGT_knife_preview"))
  {
    const wmWindow *window = CTX_wm_window(C);
    const wmEvent *event = window ? window->runtime->eventstate : nullptr;
    if (event && knife_restart_loop(C, *kcd, *event, LEFTMOUSE)) {
      return; /* The idle tool's paint cursor owns the loop and its seed marker. */
    }
  }
  GPU_depth_test(GPU_DEPTH_NONE);

  GPU_matrix_push_projection();
  GPU_polygon_offset(1.0f, 1.0f);

  GPUVertFormat *format = immVertexFormat();
  uint pos = GPU_vertformat_attr_add(format, "pos", gpu::VertAttrType::SFLOAT_32_32_32);

  /* Draw points. */
  GPU_program_point_size(true);
  immBindBuiltinProgram(GPU_SHADER_3D_POINT_UNIFORM_SIZE_UNIFORM_COLOR_AA);

  /* Needed for AA points. */
  GPU_blend(GPU_BLEND_ALPHA);

  if (kcd->prev.vert) {
    immUniformColor3ubv(kcd->colors.domain_points ?
                            kcd->colors.marker[knife_marker_index(kcd->prev.vert, nullptr)] :
                            kcd->colors.point);
    immUniform1f("size", 11 * UI_SCALE_FAC);

    immBegin(GPU_PRIM_POINTS, 1);
    immVertex3fv(pos, kcd->prev.cage);
    immEnd();
  }

  if ((kcd->prev.bmface || kcd->prev.edge) &&
      !(kcd->colors.domain_points && kcd->prev.vert))
  {
    immUniformColor3ubv(kcd->colors.domain_points ?
                            kcd->colors.marker[knife_marker_index(nullptr, kcd->prev.edge)] :
                            kcd->colors.curpoint);
    immUniform1f("size", 9 * UI_SCALE_FAC);

    immBegin(GPU_PRIM_POINTS, 1);
    immVertex3fv(pos, kcd->prev.cage);
    immEnd();
  }

  if (kcd->curr.vert) {
    immUniformColor3ubv(kcd->colors.domain_points ?
                            kcd->colors.marker[knife_marker_index(kcd->curr.vert, nullptr)] :
                            kcd->colors.point);
    immUniform1f("size", 11 * UI_SCALE_FAC);

    immBegin(GPU_PRIM_POINTS, 1);
    immVertex3fv(pos, kcd->curr.cage);
    immEnd();
  }
  else if (kcd->curr.edge) {
    /* Lines (handled below.) */
  }

  if ((kcd->curr.bmface || kcd->curr.edge) &&
      !(kcd->colors.domain_points && kcd->curr.vert))
  {
    immUniformColor3ubv(kcd->colors.domain_points ?
                            kcd->colors.marker[knife_marker_index(nullptr, kcd->curr.edge)] :
                            kcd->colors.curpoint);
    immUniform1f("size", 9 * UI_SCALE_FAC);

    immBegin(GPU_PRIM_POINTS, 1);
    immVertex3fv(pos, kcd->curr.cage);
    immEnd();
  }

  if (kcd->slice.active) {
    immUniformColor3ub(255, 153, 45);
    if (kcd->slice.snapped && kcd->slice.button && kcd->slice.handle >= 0) {
      immUniformColor3ubv(kcd->colors.point);
      immUniform1f("size", 15 * UI_SCALE_FAC);
      immBegin(GPU_PRIM_POINTS, 1);
      immVertex3fv(pos, kcd->slice.handle == 0 ? kcd->prev.cage : kcd->curr.cage);
      immEnd();
      immUniformColor3ub(255, 153, 45);
    }
    immUniform1f("size", 9 * UI_SCALE_FAC);
    immBegin(GPU_PRIM_POINTS, 2);
    immVertex3fv(pos, kcd->prev.cage);
    immVertex3fv(pos, kcd->curr.cage);
    immEnd();
  }
  const KnifePointDrag &drag = kcd->reposition;
  if (drag.original && !drag.invalid && !drag.extra_hits.is_empty()) {
    const uchar orange[3] = {255, 153, 45};
    immUniformColor3ubv(orange);
    immUniform1f("size", 7.0f * UI_SCALE_FAC);
    immBegin(GPU_PRIM_POINTS, drag.extra_hits.size());
    for (const float3 &hit : drag.extra_hits) {
      immVertex3fv(pos, hit);
    }
    immEnd();
  }
  if (drag.hover >= 0 && drag.hover < drag.anchors.size()) {
    const uchar red[3] = {255, 70, 56};
    immUniformColor3ubv(red);
    immUniform1f("size", 12.0f * UI_SCALE_FAC);
    immBegin(GPU_PRIM_POINTS, 1);
    immVertex3fv(pos, drag.original ? kcd->curr.cage : drag.anchors[drag.hover].cage);
    immEnd();
  }

  if (kcd->depth_test) {
    GPU_depth_test(GPU_DEPTH_LESS_EQUAL);
  }

  if (kcd->totkvert > 0 && kcd->colors.domain_points) {
    Vector<float3, 32> points[3];
    BLI_mempool_iter iter;
    BLI_mempool_iternew(kcd->kverts, &iter);
    while (const auto *vert = static_cast<KnifeVert *>(BLI_mempool_iterstep(&iter))) {
      if (vert->is_cut && !vert->is_invalid) {
        points[knife_marker_index(vert, nullptr)].append(vert->cageco);
      }
    }
    knife_marker_groups(kcd->colors, points, pos, false);
  }
  else if (kcd->totkvert > 0) {
    BLI_mempool_iter iter;
    KnifeVert *kfv;

    immUniformColor3ubv(kcd->colors.point);
    immUniform1f("size", 5.0 * UI_SCALE_FAC);

    gpu::Batch *batch = immBeginBatchAtMost(GPU_PRIM_POINTS, BLI_mempool_len(kcd->kverts));

    BLI_mempool_iternew(kcd->kverts, &iter);
    for (kfv = static_cast<KnifeVert *>(BLI_mempool_iterstep(&iter)); kfv;
         kfv = static_cast<KnifeVert *>(BLI_mempool_iterstep(&iter)))
    {
      if (!kfv->is_cut || kfv->is_invalid) {
        continue;
      }

      immVertex3fv(pos, kfv->cageco);
    }

    immEnd();

    GPU_batch_draw(batch);
    GPU_batch_discard(batch);
  }

  GPU_blend(GPU_BLEND_NONE);

  immUnbindProgram();

  /* Draw lines. */
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);

  if (kcd->mode == MODE_DRAGGING) {
    if (kcd->slice.active) {
      immUniformColor3ub(255, 153, 45);
    }
    else {
      immUniformColor3ubv(kcd->colors.line);
    }
    GPU_line_width(2.0);

    immBegin(GPU_PRIM_LINES, 2);
    immVertex3fv(pos, kcd->prev.cage);
    immVertex3fv(pos, kcd->curr.cage);
    immEnd();
    knife_draw_slice_side(*kcd, pos);
  }

  if (drag.original && drag.index + 1 < drag.anchors.size()) {
    /* The rebuilt prefix is already drawn by the native cut cache. */
    immUniformColor3ubv(kcd->colors.line);
    GPU_line_width(2.0f);
    immBegin(GPU_PRIM_LINE_STRIP, drag.anchors.size() - drag.index);
    immVertex3fv(pos, kcd->curr.cage);
    for (int i = drag.index + 1; i < drag.anchors.size(); i++) {
      immVertex3fv(pos, drag.anchors[i].cage);
    }
    immEnd();
  }

  if (kcd->curr.vert) {
    /* Points (handled above). */
  }
  else if (kcd->curr.edge) {
    immUniformColor3ubv(kcd->colors.edge);
    GPU_line_width(2.0);

    immBegin(GPU_PRIM_LINES, 2);
    immVertex3fv(pos, kcd->curr.edge->v1->cageco);
    immVertex3fv(pos, kcd->curr.edge->v2->cageco);
    immEnd();
  }

  const int segments = kcd->slice.active ? 1 : kcd->axismeld_cut_segments;
  Vector<float3> division_markers;
  if (kcd->totkedge > 0) {
    BLI_mempool_iter iter;
    KnifeEdge *kfe;

    immUniformColor3ubv(kcd->colors.line);
    GPU_line_width(1.0);

    gpu::Batch *batch = immBeginBatchAtMost(GPU_PRIM_LINES, BLI_mempool_len(kcd->kedges) * 2);

    BLI_mempool_iternew(kcd->kedges, &iter);
    for (kfe = static_cast<KnifeEdge *>(BLI_mempool_iterstep(&iter)); kfe;
         kfe = static_cast<KnifeEdge *>(BLI_mempool_iterstep(&iter)))
    {
      if (!kfe->is_cut || kfe->is_invalid) {
        continue;
      }

      if (segments > 1 && kfe->basef && !kfe->e) {
        knife_division_markers(division_markers, kfe->v1->cageco, kfe->v2->cageco, segments);
      }
      immVertex3fv(pos, kfe->v1->cageco);
      immVertex3fv(pos, kfe->v2->cageco);
    }

    immEnd();

    GPU_batch_draw(batch);
    GPU_batch_discard(batch);
  }

  /* Draw relative angle snapping reference edge. */
  if (kcd->is_angle_snapping && kcd->angle_snapping_mode == KNF_CONSTRAIN_ANGLE_MODE_RELATIVE) {
    immUniformColor3ubv(kcd->colors.edge_extra);
    GPU_line_width(2.0);

    immBegin(GPU_PRIM_LINES, 2);
    immVertex3fv(pos, kcd->snap_ref_edge->v1->cageco);
    immVertex3fv(pos, kcd->snap_ref_edge->v2->cageco);
    immEnd();
  }

  const int64_t total_hits = kcd->linehits.size();
  if (segments > 1 && total_hits == 2 && kcd->mode == MODE_DRAGGING &&
      !drag.original && !kcd->prev.is_space() && !kcd->curr.is_space() &&
      kcd->prev.ob_index == kcd->curr.ob_index)
  {
    const KnifeLineHit &a = kcd->linehits[0], &b = kcd->linehits[1];
    if (!(a.v && b.v && a.v->v && b.v->v &&
          (a.v->v == b.v->v || BM_edge_exists(a.v->v, b.v->v))) &&
        (!a.kfe || a.kfe != b.kfe))
    {
      knife_division_markers(division_markers, float3(a.cagehit), float3(b.cagehit), segments);
    }
  }
  if (total_hits > 0 && kcd->colors.domain_points && !kcd->slice.active) {
    Vector<float3, 32> hits[3];
    for (const KnifeLineHit &hit : kcd->linehits) {
      if (hit.v || hit.kfe || hit.f) {
        hits[knife_marker_index(hit.v, hit.kfe)].append(float3(hit.cagehit));
      }
    }
    immUnbindProgram();
    const uint hit_pos = GPU_vertformat_attr_add(
        immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32_32);
    immBindBuiltinProgram(GPU_SHADER_3D_POINT_UNIFORM_SIZE_UNIFORM_COLOR_AA);
    GPU_blend(GPU_BLEND_ALPHA);
    knife_marker_groups(kcd->colors, hits, hit_pos, true);
    GPU_blend(GPU_BLEND_NONE);
  }
  else if (total_hits > 0) {
    GPU_blend(GPU_BLEND_ALPHA);

    gpu::VertBuf *vert = GPU_vertbuf_create_with_format(*format);
    GPU_vertbuf_data_alloc(*vert, total_hits);

    int other_verts_count = 0;
    int snapped_verts_count = 0;
    for (const KnifeLineHit &hit : kcd->linehits) {
      if (hit.v) {
        GPU_vertbuf_attr_set(vert, pos, snapped_verts_count++, hit.cagehit);
      }
      else {
        GPU_vertbuf_attr_set(vert, pos, total_hits - 1 - other_verts_count++, hit.cagehit);
      }
    }

    gpu::Batch *batch = GPU_batch_create_ex(GPU_PRIM_POINTS, vert, nullptr, GPU_BATCH_OWNS_VBO);
    GPU_batch_program_set_builtin(batch, GPU_SHADER_3D_POINT_UNIFORM_SIZE_UNIFORM_COLOR_AA);

    /* Draw any snapped verts first. */
    float fcol[4];
    rgba_uchar_to_float(fcol, kcd->colors.point_a);
    GPU_batch_uniform_4fv(batch, "color", fcol);
    GPU_batch_uniform_1f(batch, "size", 11 * UI_SCALE_FAC);

    if (snapped_verts_count > 0) {
      GPU_batch_draw_range(batch, 0, snapped_verts_count);
    }

    /* Now draw the rest. */
    rgba_uchar_to_float(fcol, kcd->colors.curpoint_a);
    GPU_batch_uniform_4fv(batch, "color", fcol);
    GPU_batch_uniform_1f(batch, "size", 7 * UI_SCALE_FAC);

    if (other_verts_count > 0) {
      GPU_batch_draw_range(batch, snapped_verts_count, other_verts_count);
    }

    GPU_batch_discard(batch);

    GPU_blend(GPU_BLEND_NONE);
  }

  immUnbindProgram();
  knife_draw_division_markers(division_markers.as_span());

  GPU_depth_test(GPU_DEPTH_NONE);

  if (kcd->mode == MODE_DRAGGING) {
    if (kcd->is_angle_snapping) {
      knifetool_draw_angle_snapping(kcd);
    }
    else if (kcd->axis_constrained) {
      knifetool_draw_orientation_locking(kcd);
    }

    if (kcd->show_dist_angle) {
      knifetool_draw_dist_angle(kcd);
    }
  }

  GPU_matrix_pop_projection();

  const wmWindow *win = kcd->axismeld_edge_snap && C ? CTX_wm_window(C) : nullptr;
  if (win && win->active && region == kcd->region && CTX_wm_area(C) && kcd->curr.edge &&
      kcd->mode != MODE_PANNING && !(kcd->vc.rv3d->rflag & RV3D_NAVIGATING) &&
      win->runtime->eventstate &&
      BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, win->runtime->eventstate->xy) == region)
  {
    GPU_matrix_push_projection();
    GPU_matrix_push();
    GPU_matrix_identity_set();
    wmOrtho2_region_pixelspace(region);
    knife_draw_edge_percent(*kcd, float2(0.0f));
    GPU_matrix_pop();
    GPU_matrix_pop_projection();
  }

  /* Reset default. */
  GPU_depth_test(GPU_DEPTH_LESS_EQUAL);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Header
 * \{ */

/* The preset no longer needs a duplicate modal REDO. An older active keymap can
 * still translate the press before we see it. Query the live binding either way. */
static bool knife_point_redo_event(bContext *C, const wmEvent &event)
{
  if (event.type != EVT_MODAL_MAP) {
    return ed::axismeld_point_redo_event(C, &event);
  }
  wmEvent key = event;
  key.type = event.prev_type;
  key.val = event.prev_val;
  return ed::axismeld_point_redo_event(C, &key);
}

static void knife_point_redo_hint(bContext *C, wmOperator *op, WorkspaceStatus &status)
{
  if (!op->type->modalkeymap || !ED_view3d_axismeld_maya_panel(C)) {
    return;
  }
  const wmKeyMap *map = WM_keymap_active(CTX_wm_manager(C), op->type->modalkeymap);
  if (!map || (map->flag & KEYMAP_USER_MODIFIED)) {
    return;
  }
  const auto available = [&](wmEventType type, wmEventModifierFlag modifiers) {
    wmEvent key{};
    key.type = type;
    key.val = KM_PRESS;
    key.modifier = modifiers;
    for (const wmKeyMapItem &item : map->items) {
      if (WM_event_match(&key, &item) &&
          (!map->poll_modal_item || map->poll_modal_item(op, item.propvalue)))
      {
        if (item.propvalue != KNF_MODAL_REDO) {
          return false;
        }
        break;
      }
    }
    return ed::axismeld_point_redo_event(C, &key);
  };
  if (available(EVT_ZKEY, KM_SHIFT)) {
    status.item(IFACE_("Redo"), ICON_EVENT_SHIFT, ICON_EVENT_Z);
  }
  else if (available(EVT_YKEY, KM_CTRL)) {
    status.item(IFACE_("Redo"), ICON_EVENT_CTRL, ICON_EVENT_Y);
  }
  else if (available(EVT_ZKEY, wmEventModifierFlag(KM_CTRL | KM_SHIFT))) {
    status.item({}, ICON_EVENT_CTRL);
    status.item(IFACE_("Redo"), ICON_EVENT_SHIFT, ICON_EVENT_Z);
  }
}

static void knife_update_header(bContext *C, wmOperator *op, KnifeTool_OpData *kcd)
{
  auto get_modal_key_str = [&](int id) {
    return WM_modalkeymap_operator_items_to_string(op->type, id, true).value_or("");
  };

  WorkspaceStatus status(C);
  if (kcd->slice.active) {
    if (kcd->slice.quick) {
      status.item(IFACE_("Release to Slice"), ICON_MOUSE_MMB_DRAG);
    }
    else {
      if (kcd->slice.result) {
        status.item(kcd->slice.result == 2 ? IFACE_("Delete Marked Side") :
                                            IFACE_("Extract Marked Side"),
                    kcd->slice.result == 2 ? ICON_TRASH : ICON_UNLINKED);
      }
      status.item(IFACE_("Move Slice Point"), ICON_MOUSE_LMB_DRAG);
      status.item(IFACE_("Move Slice Plane"), ICON_MOUSE_MMB_DRAG);
      status.opmodal(IFACE_("Confirm"), op->type, KNF_MODAL_CONFIRM);
      status.opmodal(IFACE_("Confirm"), op->type, KNF_MODAL_NEW_CUT);
    }
    using ed::transform::AxisMeldSnapKey;
    const AxisMeldSnapKey key = kcd->slice.snap_keys.active();
    status.item_bool(IFACE_("Snap to Grid"), key == AxisMeldSnapKey::Grid, ICON_EVENT_X);
    status.item_bool(IFACE_("Snap to Vertices"), key == AxisMeldSnapKey::Vertex, ICON_EVENT_V);
    status.opmodal(IFACE_("Cancel"), op->type, KNF_MODAL_CANCEL);
    return;
  }
  if (kcd->slice.waiting_for_second) {
    status.item(IFACE_("Click Opposite Empty Space to Slice"), ICON_MOUSE_LMB);
  }
  status.opmodal(IFACE_("Cut"), op->type, KNF_MODAL_ADD_CUT);
  if (kcd->point_snap_enabled) {
    using ed::transform::AxisMeldSnapKey;
    const AxisMeldSnapKey key = kcd->point_snap_keys.active();
    if (key == AxisMeldSnapKey::Grid) {
      status.item(IFACE_("Snap to Grid"), ICON_EVENT_X);
    }
    else if (key == AxisMeldSnapKey::Vertex) {
      status.item(IFACE_("Snap to Vertices"), ICON_EVENT_V);
    }
  }
  if (kcd->reposition.enabled) {
    status.item(IFACE_("Adjust Last Cut Point"), ICON_MOUSE_MMB_DRAG);
    status.item(IFACE_("Remove Last Cut Point"), ICON_EVENT_BACKSPACE);
  }
  status.opmodal(IFACE_("Close"), op->type, KNF_MODAL_ADD_CUT_CLOSED);
  status.opmodal(IFACE_("Stop"), op->type, KNF_MODAL_NEW_CUT);
  status.opmodal(IFACE_("Confirm"), op->type, KNF_MODAL_CONFIRM);
  status.opmodal(IFACE_("Cancel"), op->type, KNF_MODAL_CANCEL);
  status.opmodal(IFACE_("Undo"), op->type, KNF_MODAL_UNDO);
  if (kcd->axismeld_can_restart && !kcd->reposition.redo.is_empty()) {
    knife_point_redo_hint(C, op, status);
  }
  status.opmodal(IFACE_("Pan View"), op->type, KNF_MODAL_PANNING);
  const char *step = kcd->has_non_midpoint_steps() ? IFACE_("Edge Step Snap") :
                                                    IFACE_("Midpoint Snap");
  if (kcd->axismeld_maya_modifiers) {
    status.item_bool(step, kcd->snap_midpoints, ICON_EVENT_SHIFT);
    status.item_bool(IFACE_("Ignore Snap"), kcd->ignore_vert_snapping, ICON_EVENT_CTRL);
    status.item_bool(IFACE_("Right Angles"),
                     kcd->axismeld_perpendicular && kcd->is_angle_snapping &&
                         !kcd->angle_snapping,
                     ICON_EVENT_CTRL,
                     ICON_EVENT_SHIFT);
  }
  else {
    status.opmodal(step, op->type, KNF_MODAL_MIDPOINT_ON, kcd->snap_midpoints);
    status.opmodal(
        IFACE_("Ignore Snap"), op->type, KNF_MODAL_IGNORE_SNAP_ON, kcd->ignore_edge_snapping);
  }
  status.opmodal(IFACE_("Cut Through"), op->type, KNF_MODAL_CUT_THROUGH_TOGGLE, kcd->cut_through);
  status.opmodal({}, op->type, KNF_MODAL_X_AXIS, kcd->constrain_axis == 1);
  status.opmodal({}, op->type, KNF_MODAL_Y_AXIS, kcd->constrain_axis == 2);
  status.opmodal({}, op->type, KNF_MODAL_Z_AXIS, kcd->constrain_axis == 3);
  status.item(IFACE_("Axis"), ICON_NONE);
  status.opmodal(
      IFACE_("Measure"), op->type, KNF_MODAL_SHOW_DISTANCE_ANGLE_TOGGLE, kcd->show_dist_angle);
  status.opmodal(IFACE_("X-Ray"), op->type, KNF_MODAL_DEPTH_TEST_TOGGLE, !kcd->depth_test);

  const std::string angle = fmt::format(
      "{}: {:.2f}({:.2f}) ({}{}{}{})",
      IFACE_("Angle Constraint"),
      (kcd->angle >= 0.0f) ? RAD2DEGF(kcd->angle) : 360.0f + RAD2DEGF(kcd->angle),
      (kcd->angle_snapping_increment > KNIFE_MIN_ANGLE_SNAPPING_INCREMENT &&
       kcd->angle_snapping_increment <= KNIFE_MAX_ANGLE_SNAPPING_INCREMENT) ?
          kcd->angle_snapping_increment :
          KNIFE_DEFAULT_ANGLE_SNAPPING_INCREMENT,
      kcd->angle_snapping ?
          ((kcd->angle_snapping_mode == KNF_CONSTRAIN_ANGLE_MODE_SCREEN) ? IFACE_("Screen") :
                                                                           IFACE_("Relative")) :
          IFACE_("Off"), /* TODO: Can this be simplified? */
      (kcd->angle_snapping_mode == KNF_CONSTRAIN_ANGLE_MODE_RELATIVE) ? " - " : "",
      (kcd->angle_snapping_mode == KNF_CONSTRAIN_ANGLE_MODE_RELATIVE) ?
          get_modal_key_str(KNF_MODAL_CYCLE_ANGLE_SNAP_EDGE) :
          "",
      (kcd->angle_snapping_mode == KNF_CONSTRAIN_ANGLE_MODE_RELATIVE) ? IFACE_(": Cycle Edge") :
                                                                        "");

  status.opmodal(angle, op->type, KNF_MODAL_ANGLE_SNAP_TOGGLE);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Knife Object Info Accessors (#KnifeObjectInfo)
 * \{ */

static const int *knife_bm_tri_index_get(const KnifeTool_OpData *kcd,
                                         int ob_index,
                                         int tri_index,
                                         int tri_index_buf[3])
{
  const KnifeObjectInfo *obinfo = &kcd->objects_info[ob_index];
  if (!obinfo->tri_indices.is_empty()) {
    return obinfo->tri_indices[tri_index];
  }
  const std::array<BMLoop *, 3> &ltri = obinfo->em->looptris[tri_index];
  for (int i = 0; i < 3; i++) {
    tri_index_buf[i] = BM_elem_index_get(ltri[i]->v);
  }
  return tri_index_buf;
}

static void knife_bm_tri_cagecos_get(const KnifeTool_OpData *kcd,
                                     int ob_index,
                                     int tri_index,
                                     float cos[3][3])
{
  const KnifeObjectInfo *obinfo = &kcd->objects_info[ob_index];
  int tri_ind_buf[3];
  const int *tri_ind = knife_bm_tri_index_get(kcd, ob_index, tri_index, tri_ind_buf);
  for (int i = 0; i < 3; i++) {
    copy_v3_v3(cos[i], obinfo->positions_cage[tri_ind[i]]);
  }
}

static void knife_bm_tri_cagecos_get_worldspace(const KnifeTool_OpData *kcd,
                                                int ob_index,
                                                int tri_index,
                                                float cos[3][3])
{
  knife_bm_tri_cagecos_get(kcd, ob_index, tri_index, cos);
  const Object *ob = kcd->objects[ob_index];
  for (int i = 0; i < 3; i++) {
    mul_m4_v3(ob->object_to_world().ptr(), cos[i]);
  }
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Knife BVH Utils
 * \{ */

static bool knife_bm_face_is_select(BMFace *f)
{
  return (BM_elem_flag_test(f, BM_ELEM_SELECT) != 0);
}

static bool knife_bm_face_is_not_hidden(BMFace *f)
{
  return (BM_elem_flag_test(f, BM_ELEM_HIDDEN) == 0);
}

static void knife_bvh_init(KnifeTool_OpData *kcd)
{
  Object *ob;
  BMEditMesh *em;

  /* Test Function. */
  bool (*test_fn)(BMFace *);
  if (kcd->only_select && kcd->cut_through) {
    test_fn = knife_bm_face_is_select;
  }
  else {
    test_fn = knife_bm_face_is_not_hidden;
  }

  /* Construct BVH Tree. */
  const float epsilon = FLT_EPSILON * 2.0f;
  int tottri = 0;
  int ob_tottri = 0;
  Span<std::array<BMLoop *, 3>> looptris;
  BMFace *f_test = nullptr, *f_test_prev = nullptr;
  bool test_fn_ret = false;

  /* Calculate tottri. */
  for (Object *ob : kcd->objects) {
    ob_tottri = 0;
    em = BKE_editmesh_from_object(ob);

    for (int i = 0; i < em->looptris.size(); i++) {
      f_test = em->looptris[i][0]->f;
      if (f_test != f_test_prev) {
        test_fn_ret = test_fn(f_test) && kcd->isolation.contains(f_test);
        f_test_prev = f_test;
      }

      if (test_fn_ret) {
        ob_tottri++;
      }
    }

    tottri += ob_tottri;
  }

  kcd->bvh.tree = BLI_bvhtree_new(tottri, epsilon, 8, 8);

  f_test_prev = nullptr;
  test_fn_ret = false;

  /* Add triangles for each object.
   * TODO:
   * test_fn can leave large gaps between bvh tree indices.
   * Compacting bvh tree indices may be possible.
   * Don't forget to update #knife_bvh_intersect_plane! */
  tottri = 0;
  for (const int ob_index : kcd->objects.index_range()) {
    ob = kcd->objects[ob_index];
    em = BKE_editmesh_from_object(ob);
    looptris = em->looptris;

    for (int i = 0; i < em->looptris.size(); i++) {

      f_test = looptris[i][0]->f;
      if (f_test != f_test_prev) {
        test_fn_ret = test_fn(f_test) && kcd->isolation.contains(f_test);
        f_test_prev = f_test;
      }

      if (!test_fn_ret) {
        continue;
      }

      float tri_cos[3][3];
      knife_bm_tri_cagecos_get_worldspace(kcd, ob_index, i, tri_cos);
      BLI_bvhtree_insert(kcd->bvh.tree, i + tottri, &tri_cos[0][0], 3);
    }

    tottri += em->looptris.size();
  }

  BLI_bvhtree_balance(kcd->bvh.tree);
}

/* Wrapper for #BLI_bvhtree_free. */
static void knife_bvh_free(KnifeTool_OpData *kcd)
{
  if (kcd->bvh.tree) {
    BLI_bvhtree_free(kcd->bvh.tree);
    kcd->bvh.tree = nullptr;
  }
}

static void knife_bvh_raycast_cb(void *userdata,
                                 int index,
                                 const BVHTreeRay *ray,
                                 BVHTreeRayHit *hit)
{
  if (index == -1) {
    return;
  }

  KnifeTool_OpData *kcd = static_cast<KnifeTool_OpData *>(userdata);
  BMLoop *const *ltri = nullptr;
  Object *ob;
  BMEditMesh *em;

  float dist;
  bool isect;
  int tottri;

  tottri = 0;
  int ob_index = 0;
  for (; ob_index < kcd->objects.size(); ob_index++) {
    index -= tottri;
    ob = kcd->objects[ob_index];
    em = BKE_editmesh_from_object(ob);
    tottri = em->looptris.size();
    if (index < tottri) {
      ltri = em->looptris[index].data();
      break;
    }
  }
  BLI_assert(ltri != nullptr);

  if (kcd->bvh.filter_cb) {
    if (!kcd->bvh.filter_cb(ltri[0]->f, kcd->bvh.filter_data)) {
      return;
    }
  }

  float tri_cos[3][3];
  knife_bm_tri_cagecos_get_worldspace(kcd, ob_index, index, tri_cos);
  isect = (ray->radius > 0.0f ?
               isect_ray_tri_epsilon_v3(
                   ray->origin, ray->direction, UNPACK3(tri_cos), &dist, nullptr, ray->radius) :
#ifdef USE_KDOPBVH_WATERTIGHT
               isect_ray_tri_watertight_v3(
                   ray->origin, ray->isect_precalc, UNPACK3(tri_cos), &dist, nullptr));
#else
isect_ray_tri_v3(ray->origin, ray->direction, UNPACK3(tri_cos), &dist, nullptr);
#endif

  if (isect && dist < hit->dist) {
    madd_v3_v3v3fl(hit->co, ray->origin, ray->direction, dist);

    /* Discard clipped points. */
    if (RV3D_CLIPPING_ENABLED(kcd->vc.v3d, kcd->vc.rv3d) &&
        ED_view3d_clipping_test(kcd->vc.rv3d, hit->co, false))
    {
      return;
    }

    hit->dist = dist;
    hit->index = index;

    copy_v3_v3(hit->no, ltri[0]->f->no);

    kcd->bvh.looptris = em->looptris;
    kcd->bvh.ob_index = ob_index;
  }
}

/* `co` is expected to be in world space. */
static BMFace *knife_bvh_raycast(KnifeTool_OpData *kcd,
                                 const float co[3],
                                 const float dir[3],
                                 const float radius,
                                 float *r_dist,
                                 float r_cagehit[3],
                                 int *r_ob_index)
{
  BMFace *face;
  BVHTreeRayHit hit;
  const float dist = r_dist ? *r_dist : FLT_MAX;
  hit.dist = dist;
  hit.index = -1;

  BLI_bvhtree_ray_cast(kcd->bvh.tree, co, dir, radius, &hit, knife_bvh_raycast_cb, kcd);

  /* Handle Hit */
  if (hit.index != -1 && hit.dist != dist) {
    face = kcd->bvh.looptris[hit.index][0]->f;

    if (r_cagehit) {
      copy_v3_v3(r_cagehit, hit.co);
    }

    if (r_dist) {
      *r_dist = hit.dist;
    }

    if (r_ob_index) {
      *r_ob_index = kcd->bvh.ob_index;
    }

    return face;
  }
  return nullptr;
}

/* `co` is expected to be in world space. */
static BMFace *knife_bvh_raycast_filter(KnifeTool_OpData *kcd,
                                        const float co[3],
                                        const float dir[3],
                                        const float radius,
                                        float *r_dist,
                                        float r_cagehit[3],
                                        int *r_ob_index,
                                        bool (*filter_cb)(BMFace *f, void *userdata),
                                        void *filter_userdata)
{
  kcd->bvh.filter_cb = filter_cb;
  kcd->bvh.filter_data = filter_userdata;

  BMFace *face = knife_bvh_raycast(kcd, co, dir, radius, r_dist, r_cagehit, r_ob_index);

  kcd->bvh.filter_cb = nullptr;
  kcd->bvh.filter_data = nullptr;

  return face;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Geometry Utils
 * \{ */

static void knife_project_v2(const KnifeTool_OpData *kcd, const float co[3], float sco[2])
{
  ED_view3d_project_float_global(kcd->region, co, sco, V3D_PROJ_TEST_NOP);
}

/* Ray is returned in world space. */
static void knife_input_ray_segment(const KnifeTool_OpData *kcd,
                                    const float mval[2],
                                    float r_origin[3],
                                    float r_end[3])
{
  /* Unproject to find view ray. */
  ED_view3d_win_to_segment_clipped(
      kcd->vc.depsgraph, kcd->region, kcd->vc.v3d, mval, r_origin, r_end, false);
}

/* No longer used, but may be useful in the future. */
static void UNUSED_FUNCTION(knifetool_recast_cageco)(KnifeTool_OpData *kcd,
                                                     float mval[3],
                                                     float r_cage[3])
{
  float origin[3];
  float origin_ofs[3];
  float ray[3], ray_normal[3];

  knife_input_ray_segment(kcd, mval, origin, origin_ofs);

  sub_v3_v3v3(ray, origin_ofs, origin);
  normalize_v3_v3(ray_normal, ray);

  knife_bvh_raycast(kcd, origin, ray_normal, 0.0f, nullptr, r_cage, nullptr);
}

static bool knife_verts_edge_in_face(KnifeVert *v1, KnifeVert *v2, BMFace *f)
{
  bool v1_inside, v2_inside;
  bool v1_inface, v2_inface;
  BMLoop *l1, *l2;

  if (!f || !v1 || !v2) {
    return false;
  }

  l1 = v1->v ? BM_face_vert_share_loop(f, v1->v) : nullptr;
  l2 = v2->v ? BM_face_vert_share_loop(f, v2->v) : nullptr;

  if ((l1 && l2) && BM_loop_is_adjacent(l1, l2)) {
    /* Boundary-case, always false to avoid edge-in-face checks below. */
    return false;
  }

  /* Find out if v1 and v2, if set, are part of the face. */
  v1_inface = (l1 != nullptr);
  v2_inface = (l2 != nullptr);

  /* BM_face_point_inside_test uses best-axis projection so this isn't most accurate test... */
  v1_inside = v1_inface ? false : BM_face_point_inside_test(f, v1->co);
  v2_inside = v2_inface ? false : BM_face_point_inside_test(f, v2->co);
  if ((v1_inface && v2_inside) || (v2_inface && v1_inside) || (v1_inside && v2_inside)) {
    return true;
  }

  if (v1_inface && v2_inface) {
    float mid[3];
    /* Can have case where v1 and v2 are on shared chain between two faces.
     * BM_face_splits_check_legal does visibility and self-intersection tests,
     * but it is expensive and maybe a bit buggy, so use a simple
     * "is the midpoint in the face" test. */
    mid_v3_v3v3(mid, v1->co, v2->co);
    return BM_face_point_inside_test(f, mid);
  }
  return false;
}

static void knife_recalc_ortho(KnifeTool_OpData *kcd)
{
  kcd->is_ortho = ED_view3d_clip_range_get(
      kcd->vc.depsgraph, kcd->vc.v3d, kcd->vc.rv3d, true, &kcd->clipsta, &kcd->clipend);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Knife Element Utils
 *
 * Currently only used in #knife_find_line_hits.
 * \{ */

static BMElem *bm_elem_from_knife_vert(KnifeVert *kfv, KnifeEdge **r_kfe)
{
  BMElem *ele_test;
  KnifeEdge *kfe = nullptr;

  /* vert? */
  ele_test = reinterpret_cast<BMElem *>(kfv->v);

  if (r_kfe || ele_test == nullptr) {
    if (kfv->v == nullptr) {
      for (LinkData &ref : kfv->edges) {
        kfe = static_cast<KnifeEdge *>(ref.data);
        if (kfe->e) {
          if (r_kfe) {
            *r_kfe = kfe;
          }
          break;
        }
      }
    }
  }

  /* edge? */
  if (ele_test == nullptr) {
    if (kfe) {
      ele_test = reinterpret_cast<BMElem *>(kfe->e);
    }
  }

  /* face? */
  if (ele_test == nullptr) {
    if (kfe->faces.is_single()) {
      ele_test = static_cast<BMElem *>(kfe->faces.first()->data);
    }
  }

  return ele_test;
}

static BMElem *bm_elem_from_knife_edge(const KnifeEdge *kfe)
{
  BMElem *ele_test;

  ele_test = reinterpret_cast<BMElem *>(kfe->e);

  if (ele_test == nullptr) {
    ele_test = reinterpret_cast<BMElem *>(kfe->basef);
  }

  return ele_test;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Knife Element List Utils
 * \{ */

static ListBaseT<LinkData> *knife_empty_list(KnifeTool_OpData *kcd)
{
  ListBaseT<LinkData> *list;

  list = static_cast<ListBaseT<LinkData> *>(
      BLI_memarena_alloc(kcd->arena, sizeof(ListBaseT<LinkData>)));
  list->clear_no_delete();
  return list;
}

static void knife_append_list(KnifeTool_OpData *kcd, ListBaseT<LinkData> *lst, void *elem)
{
  LinkData *ref;

  ref = static_cast<LinkData *>(BLI_mempool_calloc(kcd->refs));
  ref->data = elem;
  BLI_addtail(lst, ref);
}

static LinkData *find_ref(ListBaseT<LinkData> *lb, void *ref)
{
  for (LinkData &ref1 : *lb) {
    if (ref1.data == ref) {
      return &ref1;
    }
  }

  return nullptr;
}

static void knife_append_list_no_dup(KnifeTool_OpData *kcd, ListBaseT<LinkData> *lst, void *elem)
{
  if (!find_ref(lst, elem)) {
    knife_append_list(kcd, lst, elem);
  }
}

static void knife_add_to_vert_edges(KnifeTool_OpData *kcd, KnifeEdge *kfe)
{
  knife_append_list(kcd, &kfe->v1->edges, kfe);
  knife_append_list(kcd, &kfe->v2->edges, kfe);
}

/* Add faces of an edge to a KnifeVert's faces list. No checks for duplicates. */
static void knife_add_edge_faces_to_vert(KnifeTool_OpData *kcd, KnifeVert *kfv, BMEdge *e)
{
  BMIter bmiter;
  BMFace *f;

  BM_ITER_ELEM (f, &bmiter, e, BM_FACES_OF_EDGE) {
    if (kcd->isolation.contains(f)) {
      knife_append_list(kcd, &kfv->faces, f);
    }
  }
}

/* Find a face in common in the two faces lists.
 * If more than one, return the first; if none, return nullptr. */
static BMFace *knife_find_common_face(ListBaseT<LinkData> *faces1, ListBaseT<LinkData> *faces2)
{
  for (LinkData &ref1 : *faces1) {
    for (LinkData &ref2 : *faces2) {
      if (ref1.data == ref2.data) {
        return static_cast<BMFace *>(ref1.data);
      }
    }
  }
  return nullptr;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Knife Element Creation
 * \{ */

static KnifeVert *new_knife_vert(KnifeTool_OpData *kcd, const float co[3], const float cageco[3])
{
  KnifeVert *kfv = static_cast<KnifeVert *>(BLI_mempool_calloc(kcd->kverts));

  kcd->totkvert++;

  copy_v3_v3(kfv->co, co);
  copy_v3_v3(kfv->cageco, cageco);

  return kfv;
}

static KnifeEdge *new_knife_edge(KnifeTool_OpData *kcd)
{
  KnifeEdge *kfe = static_cast<KnifeEdge *>(BLI_mempool_calloc(kcd->kedges));
  kcd->totkedge++;
  return kfe;
}

/* Get a KnifeVert wrapper for an existing BMVert. */
static KnifeVert *get_bm_knife_vert(KnifeTool_OpData *kcd, BMVert *v, int ob_index)
{
  KnifeVert *kfv = kcd->origvertmap->lookup_default(v, nullptr);
  const float *cageco;

  if (!kfv) {
    BMIter bmiter;
    BMFace *f;

    if (BM_elem_index_get(v) >= 0) {
      cageco = kcd->objects_info[ob_index].positions_cage[BM_elem_index_get(v)];
    }
    else {
      cageco = v->co;
    }

    float cageco_ws[3];
    Object *ob = kcd->objects[ob_index];
    mul_v3_m4v3(cageco_ws, ob->object_to_world().ptr(), cageco);

    kfv = new_knife_vert(kcd, v->co, cageco_ws);
    kfv->v = v;
    kfv->ob_index = ob_index;

    kcd->origvertmap->add(v, kfv);
    BM_ITER_ELEM (f, &bmiter, v, BM_FACES_OF_VERT) {
      if (kcd->isolation.contains(f)) {
        knife_append_list(kcd, &kfv->faces, f);
      }
    }
  }

  return kfv;
}

/* Get a KnifeEdge wrapper for an existing BMEdge. */
static KnifeEdge *get_bm_knife_edge(KnifeTool_OpData *kcd, BMEdge *e, int ob_index)
{
  KnifeEdge *kfe = kcd->origedgemap->lookup_default(e, nullptr);
  if (!kfe) {
    BMIter bmiter;
    BMFace *f;

    kfe = new_knife_edge(kcd);
    kfe->e = e;
    kfe->v1 = get_bm_knife_vert(kcd, e->v1, ob_index);
    kfe->v2 = get_bm_knife_vert(kcd, e->v2, ob_index);

    knife_add_to_vert_edges(kcd, kfe);

    kcd->origedgemap->add(e, kfe);

    BM_ITER_ELEM (f, &bmiter, e, BM_FACES_OF_EDGE) {
      if (kcd->isolation.contains(f)) {
        knife_append_list(kcd, &kfe->faces, f);
      }
    }
  }

  return kfe;
}

static ListBaseT<LinkData> *knife_get_face_kedges(KnifeTool_OpData *kcd, int ob_index, BMFace *f)
{
  ListBaseT<LinkData> *list = kcd->kedgefacemap->lookup_default(f, nullptr);

  if (!list) {
    BMIter bmiter;
    BMEdge *e;

    list = knife_empty_list(kcd);

    BM_ITER_ELEM (e, &bmiter, f, BM_EDGES_OF_FACE) {
      knife_append_list(kcd, list, get_bm_knife_edge(kcd, e, ob_index));
    }

    kcd->kedgefacemap->add(f, list);
  }

  return list;
}

static void knife_edge_append_face(KnifeTool_OpData *kcd, KnifeEdge *kfe, BMFace *f)
{
  knife_append_list(kcd, knife_get_face_kedges(kcd, kfe->v1->ob_index, f), kfe);
  knife_append_list(kcd, &kfe->faces, f);
}

static KnifeVert *knife_split_edge(KnifeTool_OpData *kcd,
                                   KnifeEdge *kfe,
                                   const float co[3],
                                   const float cageco[3],
                                   KnifeEdge **r_kfe)
{
  KnifeEdge *newkfe = new_knife_edge(kcd);
  LinkData *ref;
  BMFace *f;

  newkfe->v1 = kfe->v1;
  newkfe->v2 = new_knife_vert(kcd, co, cageco);
  newkfe->v2->ob_index = kfe->v1->ob_index;
  newkfe->v2->is_cut = true;
  if (kfe->e) {
    knife_add_edge_faces_to_vert(kcd, newkfe->v2, kfe->e);
  }
  else {
    /* kfe cuts across an existing face.
     * If v1 and v2 are in multiple faces together (e.g., if they
     * are in doubled polys) then this arbitrarily chooses one of them. */
    f = knife_find_common_face(&kfe->v1->faces, &kfe->v2->faces);
    if (f) {
      knife_append_list(kcd, &newkfe->v2->faces, f);
    }
  }
  newkfe->basef = kfe->basef;

  ref = find_ref(&kfe->v1->edges, kfe);
  BLI_remlink(&kfe->v1->edges, ref);

  kfe->v1 = newkfe->v2;
  kfe->v1->is_splitting = true;
  BLI_addtail(&kfe->v1->edges, ref);

  for (LinkData &ref : kfe->faces) {
    knife_edge_append_face(kcd, newkfe, static_cast<BMFace *>(ref.data));
  }

  knife_add_to_vert_edges(kcd, newkfe);

  newkfe->is_cut = kfe->is_cut;
  newkfe->e = kfe->e;

  newkfe->splits++;
  kfe->splits++;

  kcd->undo->splits++;

  BLI_stack_push(kcd->splitstack, static_cast<void *>(&kfe));
  BLI_stack_push(kcd->splitstack, static_cast<void *>(&newkfe));

  *r_kfe = newkfe;

  return newkfe->v2;
}

/* Rejoin two edges split by #knife_split_edge. */
static void knife_join_edge(KnifeEdge *newkfe, KnifeEdge *kfe)
{
  newkfe->is_invalid = true;
  newkfe->v2->is_invalid = true;

  kfe->v1 = newkfe->v1;

  kfe->splits--;
  kfe->v1->is_splitting = false;
  kfe->v2->is_splitting = false;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Cut/Hit Utils
 * \{ */

static void knife_snap_curr(KnifeTool_OpData *kcd,
                            const float2 &mval,
                            const float3 &ray_orig,
                            const float3 &ray_dir,
                            const float3 *curr_cage_constrain,
                            const float3 *fallback);

static void knife_snap_draw_point(KnifeTool_OpData &data, const float2 &mouse);

/* User has just clicked for first time or first time after a restart (E key).
 * Copy the current position data into prev. */
static void knife_start_cut(KnifeTool_OpData *kcd, const float2 &mval)
{
  float3 ray_orig;
  float3 ray_dir;
  ED_view3d_win_to_ray_clipped(
      kcd->vc.depsgraph, kcd->region, kcd->vc.v3d, mval, ray_orig, ray_dir, false);

  /* Make sure we have a reasonable `prev.cage` for #knife_snap_curr() to work with in case it
   * finds no hits. */
  if (kcd->prev.vert == nullptr && kcd->prev.edge == nullptr) {
    float ofs_local[3];
    negate_v3_v3(ofs_local, kcd->vc.rv3d->ofs);
    ED_view3d_win_to_3d(kcd->vc.v3d, kcd->region, ofs_local, mval, kcd->prev.cage);
  }

  const bool saved_midpoints = kcd->snap_midpoints;
  kcd->snap_midpoints |= kcd->axismeld_snap_first;
  knife_snap_curr(kcd, mval, ray_orig, ray_dir, nullptr, nullptr);
  knife_snap_draw_point(*kcd, mval);
  kcd->snap_midpoints = saved_midpoints;
  kcd->axismeld_snap_first = false;
  kcd->axismeld_restarting = false;
  kcd->prev = kcd->curr;
  kcd->mdata.is_stored = false;
}

static void linehit_to_knifepos(KnifePosData *kpos, KnifeLineHit *lh)
{
  kpos->bmface = lh->f;
  kpos->vert = lh->v;
  kpos->edge = lh->kfe;
  copy_v3_v3(kpos->cage, lh->cagehit);
  copy_v2_v2(kpos->mval, lh->schit);
}

/* Primary key: lambda along cut
 * Secondary key: lambda along depth
 * Tertiary key: pointer comparisons of verts if both snapped to verts
 */
static int linehit_compare(const KnifeLineHit &lh1, const KnifeLineHit &lh2)
{
  if (lh1.l < lh2.l) {
    return true;
  }
  if (lh1.l > lh2.l) {
    return false;
  }
  if (lh1.m < lh2.m) {
    return true;
  }
  if (lh1.m > lh2.m) {
    return false;
  }
  if (lh1.v < lh2.v) {
    return true;
  }
  if (lh1.v > lh2.v) {
    return false;
  }
  return false;
}

/*
 * Sort linehits by distance along cut line, and secondarily from
 * front to back (from eye), and tertiarily by snap vertex,
 * and remove any duplicates.
 */
static void prepare_linehits_for_cut(KnifeTool_OpData *kcd)
{
  bool is_double = false;

  if (kcd->linehits.is_empty()) {
    return;
  }

  std::ranges::sort(kcd->linehits, linehit_compare);

  /* Remove any edge hits that are preceded or followed
   * by a vertex hit that is very near. Mark such edge hits using
   * l == -1 and then do another pass to actually remove.
   * Also remove all but one of a series of vertex hits for the same vertex. */
  const int64_t total_hits = kcd->linehits.size();
  for (int i = 0; i < total_hits; i++) {
    KnifeLineHit *lhi = &kcd->linehits[i];
    if (lhi->v == nullptr) {
      continue;
    }

    for (int j = i - 1; j >= 0; j--) {
      KnifeLineHit *lhj = &kcd->linehits[j];
      if (!lhj->kfe || fabsf(lhi->l - lhj->l) > KNIFE_FLT_EPSBIG ||
          fabsf(lhi->m - lhj->m) > KNIFE_FLT_EPSBIG)
      {
        break;
      }

      if (lhi->kfe == lhj->kfe) {
        lhj->l = -1.0f;
        is_double = true;
      }
    }
    for (int j = i + 1; j < total_hits; j++) {
      KnifeLineHit *lhj = &kcd->linehits[j];
      if (fabsf(lhi->l - lhj->l) > KNIFE_FLT_EPSBIG || fabsf(lhi->m - lhj->m) > KNIFE_FLT_EPSBIG) {
        break;
      }
      if ((lhj->kfe && (lhi->kfe == lhj->kfe)) || (lhi->v == lhj->v)) {
        lhj->l = -1.0f;
        is_double = true;
      }
    }
  }

  if (is_double) {
    /* Delete-in-place loop: copying from pos j to pos i+1. */
    int i = 0;
    int j = 1;
    while (j < total_hits) {
      KnifeLineHit *lhi = &kcd->linehits[i];
      KnifeLineHit *lhj = &kcd->linehits[j];
      if (lhj->l == -1.0f) {
        j++; /* Skip copying this one. */
      }
      else {
        /* Copy unless a no-op. */
        if (lhi->l == -1.0f) {
          /* Could happen if linehits[0] is being deleted. */
          memcpy(&kcd->linehits[i], &kcd->linehits[j], sizeof(KnifeLineHit));
        }
        else {
          if (i + 1 != j) {
            memcpy(&kcd->linehits[i + 1], &kcd->linehits[j], sizeof(KnifeLineHit));
          }
          i++;
        }
        j++;
      }
    }
    kcd->linehits.resize(i + 1);
  }
}

/* Add hit to list of hits in facehits[f], where facehits is a map, if not already there. */
static void add_hit_to_facehits(KnifeTool_OpData *kcd,
                                Map<BMFace *, ListBaseT<LinkData> *> &facehits,
                                BMFace *f,
                                KnifeLineHit *hit)
{
  /* Two hits on shared boundary elements must not bridge an excluded face.
   * BM_edge_split still updates every radial loop of each necessary split. */
  if (!kcd->isolation.contains(f) ||
      (kcd->slice.active && (BM_elem_flag_test(f, BM_ELEM_HIDDEN) ||
                              (kcd->only_select && !BM_elem_flag_test(f, BM_ELEM_SELECT)))))
  {
    return;
  }
  ListBaseT<LinkData> *list = facehits.lookup_or_add_cb(f,
                                                        [&]() { return knife_empty_list(kcd); });
  knife_append_list_no_dup(kcd, list, hit);
}

/**
 * Special purpose function, if the linehit is connected to a real edge/vert.
 * Return true if \a co is outside the face.
 */
static bool knife_add_single_cut__is_linehit_outside_face(BMFace *f,
                                                          const KnifeLineHit *lh,
                                                          const float co[3])
{

  if (lh->v && lh->v->v) {
    BMLoop *l; /* side-of-loop */
    if ((l = BM_face_vert_share_loop(f, lh->v->v)) &&
        (BM_loop_point_side_of_loop_test(l, co) < 0.0f))
    {
      return true;
    }
  }
  else if (lh->kfe && lh->kfe->e) {
    BMLoop *l; /* side-of-edge */
    if ((l = BM_face_edge_share_loop(f, lh->kfe->e)) &&
        (BM_loop_point_side_of_edge_test(l, co) < 0.0f))
    {
      return true;
    }
  }

  return false;
}

static void knife_add_single_cut(KnifeTool_OpData *kcd,
                                 KnifeLineHit *lh1,
                                 KnifeLineHit *lh2,
                                 BMFace *f)
{
  KnifeEdge *kfe, *kfe2;
  BMEdge *e_base;

  if ((lh1->v && lh1->v == lh2->v) || (lh1->kfe && lh1->kfe == lh2->kfe)) {
    return;
  }

  /* If the cut is on an edge. */
  if ((lh1->v && lh2->v) && (lh1->v->v && lh2->v && lh2->v->v) &&
      (e_base = BM_edge_exists(lh1->v->v, lh2->v->v)))
  {
    return;
  }
  if (knife_add_single_cut__is_linehit_outside_face(f, lh1, lh2->hit) ||
      knife_add_single_cut__is_linehit_outside_face(f, lh2, lh1->hit))
  {
    return;
  }

  /* Check if edge actually lies within face (might not, if this face is concave). */
  if ((lh1->v && !lh1->kfe) && (lh2->v && !lh2->kfe)) {
    if (!knife_verts_edge_in_face(lh1->v, lh2->v, f)) {
      return;
    }
  }

  kfe = new_knife_edge(kcd);
  kfe->is_cut = true;
  kfe->basef = f;

  if (lh1->v) {
    kfe->v1 = lh1->v;
  }
  else if (lh1->kfe) {
    kfe->v1 = knife_split_edge(kcd, lh1->kfe, lh1->hit, lh1->cagehit, &kfe2);
    lh1->v = kfe->v1; /* Record the #KnifeVert for this hit. */
  }
  else {
    BLI_assert(lh1->f);
    kfe->v1 = new_knife_vert(kcd, lh1->hit, lh1->cagehit);
    kfe->v1->ob_index = lh1->ob_index;
    kfe->v1->is_cut = true;
    knife_append_list(kcd, &kfe->v1->faces, lh1->f);
    lh1->v = kfe->v1; /* Record the #KnifeVert for this hit. */
  }

  if (lh2->v) {
    kfe->v2 = lh2->v;
  }
  else if (lh2->kfe) {
    kfe->v2 = knife_split_edge(kcd, lh2->kfe, lh2->hit, lh2->cagehit, &kfe2);
    lh2->v = kfe->v2; /* Future uses of lh2 won't split again. */
  }
  else {
    BLI_assert(lh2->f);
    kfe->v2 = new_knife_vert(kcd, lh2->hit, lh2->cagehit);
    kfe->v2->ob_index = lh2->ob_index;
    kfe->v2->is_cut = true;
    knife_append_list(kcd, &kfe->v2->faces, lh2->f);
    lh2->v = kfe->v2; /* Record the KnifeVert for this hit. */
  }

  knife_add_to_vert_edges(kcd, kfe);

  if (kfe->basef && !find_ref(&kfe->faces, kfe->basef)) {
    knife_edge_append_face(kcd, kfe, kfe->basef);
  }

  /* Update current undo frame cut count. */
  kcd->undo->cuts++;
}

/* Given a list of KnifeLineHits for one face, sorted by l
 * and then by m, make the required KnifeVerts and
 * KnifeEdges.
 */
static void knife_cut_face(KnifeTool_OpData *kcd, BMFace *f, ListBaseT<LinkData> *hits)
{
  LinkData *r;

  if (BLI_listbase_count_at_most(hits, 2) != 2) {
    return;
  }

  for (r = hits->first(); r->next; r = r->next) {
    knife_add_single_cut(
        kcd, static_cast<KnifeLineHit *>(r->data), static_cast<KnifeLineHit *>(r->next->data), f);
  }
}

/* Edgenet initially copies the original face normal onto its children. Use the final
 * local geometry without modifying normal caches or changing face shading. */
void ed::mesh::isolate::loopcut::set_cut_smoothing(const Span<BMEdge *> edges, const float angle)
{
  Map<BMFace *, float3> normals;
  auto face_normal = [&](BMFace *face) -> float3 {
    return normals.lookup_or_add_cb(face, [&]() {
      float3 normal;
      if (!(BM_face_calc_normal(face, normal) > 0.0f) || !is_finite_v3(normal)) {
        return float3(0.0f);
      }
      return normal;
    });
  };
  for (BMEdge *edge : edges) {
    BMFace *a, *b;
    if (!BM_edge_face_pair(edge, &a, &b) || a == b) {
      continue;
    }
    bool smooth = angle > 0.0f;
    if (smooth && angle < DEG2RADF(180.0f)) {
      const float3 na = face_normal(a);
      const float3 nb = face_normal(b);
      if (is_zero_v3(na) || is_zero_v3(nb)) {
        continue;
      }
      smooth = angle_normalized_v3v3(na, nb) <= angle;
    }
    BM_elem_flag_set(edge, BM_ELEM_SMOOTH, smooth);
  }
}

static void knife_make_face_cuts(KnifeTool_OpData *kcd,
                                 BMesh *bm,
                                 BMFace *f,
                                 ListBaseT<LinkData> *kfedges,
                                 Vector<BMEdge *> *r_cut_edges)
{
  KnifeEdge *kfe;
  int edge_array_len = kfedges->count();
  int i;

  blender::Array<BMEdge *, BM_DEFAULT_TOPOLOGY_STACK_SIZE> edge_array_buf(edge_array_len);
  BMEdge **edge_array = edge_array_buf.data();

  /* Point to knife edges we've created edges in, edge_array aligned. */
  blender::Array<KnifeEdge *, BM_DEFAULT_TOPOLOGY_STACK_SIZE> kfe_array_buf(edge_array_len);
  KnifeEdge **kfe_array = kfe_array_buf.data();

  BLI_assert(kcd->edgenet.edge_visit->is_empty());

  i = 0;
  for (LinkData &ref : *kfedges) {
    bool is_new_edge = false;
    kfe = static_cast<KnifeEdge *>(ref.data);

    if (kfe->is_invalid) {
      continue;
    }

    if (kfe->e == nullptr) {
      if (kfe->v1->v && kfe->v2->v) {
        kfe->e = BM_edge_exists(kfe->v1->v, kfe->v2->v);
      }
    }

    if (kfe->e) {
      if (BM_edge_in_face(kfe->e, f)) {
        /* Shouldn't happen, but in this case just ignore. */
        continue;
      }
    }
    else {
      if (kfe->v1->v == nullptr) {
        kfe->v1->v = BM_vert_create(bm, kfe->v1->co, nullptr, eBMCreateFlag(0));
      }
      if (kfe->v2->v == nullptr) {
        kfe->v2->v = BM_vert_create(bm, kfe->v2->co, nullptr, eBMCreateFlag(0));
      }
      BLI_assert(kfe->e == nullptr);
      kfe->e = BM_edge_create(bm, kfe->v1->v, kfe->v2->v, nullptr, eBMCreateFlag(0));
      if (kfe->e) {
        if (kcd->select_result || BM_elem_flag_test(f, BM_ELEM_SELECT)) {
          BM_edge_select_set(bm, kfe->e, true);
        }
        is_new_edge = true;
      }
    }

    BLI_assert(kfe->e);

    if (kcd->edgenet.edge_visit->add(kfe->e)) {
      kfe_array[i] = is_new_edge ? kfe : nullptr;
      edge_array[i] = kfe->e;
      i += 1;
    }
  }

  if (i) {
    const int edge_array_len_orig = i;
    edge_array_len = i;

#ifdef USE_NET_ISLAND_CONNECT
    uint edge_array_holes_len;
    BMEdge **edge_array_holes;
    if (BM_face_split_edgenet_connect_islands(bm,
                                              f,
                                              edge_array,
                                              edge_array_len,
                                              true,
                                              kcd->edgenet.arena,
                                              &edge_array_holes,
                                              &edge_array_holes_len))
    {
      if (BM_elem_flag_test(f, BM_ELEM_SELECT)) {
        for (i = edge_array_len; i < edge_array_holes_len; i++) {
          BM_edge_select_set(bm, edge_array_holes[i], true);
        }
      }

      edge_array_len = edge_array_holes_len;
      edge_array = edge_array_holes; /* Owned by the arena. */
    }
#endif

    {
      BM_face_split_edgenet(bm, f, edge_array, edge_array_len, nullptr);
    }

    /* Remove dangling edges, not essential - but nice for users. */
    for (i = 0; i < edge_array_len_orig; i++) {
      if (kfe_array[i] == nullptr) {
        continue;
      }
      if (BM_edge_is_wire(kfe_array[i]->e)) {
        BM_edge_kill(bm, kfe_array[i]->e);
        kfe_array[i]->e = nullptr;
      }
      else if (r_cut_edges && kfe_array[i]->is_cut) {
        /* kfe_array only contains edges created here, never split input edges. */
        r_cut_edges->append(kfe_array[i]->e);
      }
    }

#ifdef USE_NET_ISLAND_CONNECT
    BLI_memarena_clear(kcd->edgenet.arena);
#endif
  }

  kcd->edgenet.edge_visit->clear();
}

static int sort_verts_by_dist_cb(void *co_p, const void *cur_a_p, const void *cur_b_p)
{
  const KnifeVert *cur_a = static_cast<const KnifeVert *>(
      (static_cast<const LinkData *>(cur_a_p))->data);
  const KnifeVert *cur_b = static_cast<const KnifeVert *>(
      (static_cast<const LinkData *>(cur_b_p))->data);
  const float *co = static_cast<const float *>(co_p);
  const float a_sq = len_squared_v3v3(co, cur_a->co);
  const float b_sq = len_squared_v3v3(co, cur_b->co);

  if (a_sq < b_sq) {
    return -1;
  }
  if (a_sq > b_sq) {
    return 1;
  }
  return 0;
}

/* Use the network of KnifeEdges and KnifeVerts accumulated to make real BMVerts and BMEdedges. */
static void knife_make_cuts(KnifeTool_OpData *kcd, int ob_index)
{
  Object *ob = kcd->objects[ob_index];
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  KnifeEdge *kfe;
  KnifeVert *kfv;
  BMEdge *enew;
  ListBaseT<LinkData> *list;
  float pct;
  BLI_mempool_iter iter;
  Map<BMFace *, ListBaseT<LinkData> *> fhash;
  Map<BMEdge *, ListBaseT<LinkData> *> ehash;

  /* Put list of cutting edges for a face into fhash, keyed by face. */
  BLI_mempool_iternew(kcd->kedges, &iter);
  for (kfe = static_cast<KnifeEdge *>(BLI_mempool_iterstep(&iter)); kfe;
       kfe = static_cast<KnifeEdge *>(BLI_mempool_iterstep(&iter)))
  {
    if (kfe->is_invalid || kfe->v1->ob_index != ob_index) {
      continue;
    }

    /* Select edges that lie directly on the cut. */
    if (kcd->select_result) {
      if (kfe->e && kfe->is_cut) {
        BM_edge_select_set(bm, kfe->e, true);
      }
    }

    BMFace *f = kfe->basef;
    if (!f || kfe->e) {
      continue;
    }
    list = fhash.lookup_default(f, nullptr);
    if (!list) {
      list = knife_empty_list(kcd);
      fhash.add(f, list);
    }
    knife_append_list(kcd, list, kfe);
  }

  /* Put list of splitting vertices for an edge into ehash, keyed by edge. */
  BLI_mempool_iternew(kcd->kverts, &iter);
  for (kfv = static_cast<KnifeVert *>(BLI_mempool_iterstep(&iter)); kfv;
       kfv = static_cast<KnifeVert *>(BLI_mempool_iterstep(&iter)))
  {
    if (kfv->v || kfv->is_invalid || kfv->ob_index != ob_index) {
      continue; /* Already have a BMVert. */
    }
    for (LinkData &ref : kfv->edges) {
      kfe = static_cast<KnifeEdge *>(ref.data);
      BMEdge *e = kfe->e;
      if (!e) {
        continue;
      }
      list = ehash.lookup_default(e, nullptr);
      if (!list) {
        list = knife_empty_list(kcd);
        ehash.add(e, list);
      }
      /* There can be more than one kfe in kfv's list with same e. */
      if (!find_ref(list, kfv)) {
        knife_append_list(kcd, list, kfv);
      }
    }
  }

  /* Split bmesh edges where needed. */
  for (auto [e, list] : ehash.items()) {
    BLI_listbase_sort_r(list, sort_verts_by_dist_cb, e->v1->co);

    for (LinkData &ref : *list) {
      kfv = static_cast<KnifeVert *>(ref.data);
      pct = line_point_factor_v3(kfv->co, e->v1->co, e->v2->co);
      kfv->v = BM_edge_split(bm, e, e->v1, &enew, pct);
    }
  }

  if (kcd->only_select) {
    EDBM_flag_disable_all(bm, BM_ELEM_SELECT);
  }

  /* Do cuts for each face. */
  const bool set_smoothing = kcd->axismeld_smoothing_angle >= 0.0f && !kcd->slice.active;
  const int segments = kcd->slice.active ? 1 : kcd->axismeld_cut_segments;
  Vector<BMEdge *> cut_edges;
  const bool collect = set_smoothing || segments > 1 || kcd->slice.output_ready;
  for (auto [f, list] : fhash.items()) {
    knife_make_face_cuts(kcd, bm, f, list, collect ? &cut_edges : nullptr);
  }
  if (!kcd->loop_targets.is_empty()) {
    const bool complete = std::all_of(
        kcd->loop_targets.begin(), kcd->loop_targets.end(), [](const auto &target) {
          return target.point->v && !target.point->is_invalid;
        });
    if (complete) {
      for (const auto &target : kcd->loop_targets) {
        copy_v3_v3(target.point->v->co, target.co);
      }
    }
  }
  if (set_smoothing && !cut_edges.is_empty()) {
    ed::mesh::isolate::loopcut::set_cut_smoothing(cut_edges.as_span(),
                                                 kcd->axismeld_smoothing_angle);
  }
  if (kcd->slice.output_ready && !cut_edges.is_empty()) {
    KnifeSlice &slice = kcd->slice;
    slice.output_done = axismeld_slice_side(bm,
                                           ob,
                                           cut_edges.as_span(),
                                           slice.world_point,
                                           slice.world_normal,
                                           slice.result == 1,
                                           slice.offset);
    return;
  }
  if (segments > 1) {
    /* Interpolate point and loop data using Blender's edge splitter. The original
     * edges hit by the knife and temporary island connectors are not in cut_edges. */
    Array<BMVert *, 32> inserted(segments - 1);
    for (BMEdge *edge : cut_edges) {
      const bool selected = BM_elem_flag_test(edge, BM_ELEM_SELECT);
      BM_edge_split_n(bm, edge, segments - 1, inserted.data());
      if (selected) {
        for (BMVert *vert : inserted) {
          BM_vert_select_set(bm, vert, true);
        }
      }
    }
  }
}

/* User has just left-clicked after the first time.
 * Add all knife cuts implied by line from prev to curr.
 * If that line crossed edges then kcd->linehits will be non-null.
 * Make all of the KnifeVerts and KnifeEdges implied by this cut.
 */
static void knife_add_cut(KnifeTool_OpData *kcd)
{

  /* Allocate new undo frame on stack, unless cut is being dragged. */
  if (!kcd->is_drag_undo) {
    kcd->undo = static_cast<KnifeUndoFrame *>(BLI_stack_push_r(kcd->undostack));
    kcd->undo->pos = kcd->prev;
    kcd->undo->cuts = 0;
    kcd->undo->splits = 0;
    kcd->undo->mdata = kcd->mdata;
    kcd->is_drag_undo = true;
  }

  /* Save values for angle drawing calculations. */
  copy_v3_v3(kcd->mdata.cage, kcd->prev.cage);
  copy_v2_v2(kcd->mdata.mval, kcd->prev.mval);
  kcd->mdata.is_stored = true;

  prepare_linehits_for_cut(kcd);
  if (kcd->linehits.is_empty()) {
    if (kcd->is_drag_hold == false) {
      kcd->prev = kcd->curr;
    }
    return;
  }

  /* Consider most recent linehit in angle drawing calculations. */
  if (kcd->linehits.size() >= 2) {
    copy_v3_v3(kcd->mdata.cage, kcd->linehits[kcd->linehits.size() - 2].cagehit);
  }

  /* Make facehits: map face -> list of linehits touching it. */
  Map<BMFace *, ListBaseT<LinkData> *> facehits;
  for (KnifeLineHit &hit : kcd->linehits) {
    KnifeLineHit *lh = &hit;
    if (lh->f) {
      add_hit_to_facehits(kcd, facehits, lh->f, lh);
    }
    if (lh->v) {
      for (LinkData &r : lh->v->faces) {
        add_hit_to_facehits(kcd, facehits, static_cast<BMFace *>(r.data), lh);
      }
    }
    if (lh->kfe) {
      for (LinkData &r : lh->kfe->faces) {
        add_hit_to_facehits(kcd, facehits, static_cast<BMFace *>(r.data), lh);
      }
    }
  }

  /* NOTE: as following loop progresses, the 'v' fields of
   * the linehits will be filled in (as edges are split or
   * in-face verts are made), so it may be true that both
   * the v and the kfe or f fields will be non-null. */
  for (const auto &item : facehits.items()) {
    BMFace *f = item.key;
    ListBaseT<LinkData> *list = item.value;
    knife_cut_face(kcd, f, list);
  }

  /* Set up for next cut. */
  kcd->prev = kcd->curr;

  if (kcd->prev.bmface) {
    /* Was "in face" but now we have a KnifeVert it is snapped to. */
    KnifeLineHit *lh = &kcd->linehits.last();
    kcd->prev.vert = lh->v;
    kcd->prev.bmface = nullptr;
  }

  if (kcd->is_drag_hold) {
    KnifeLineHit *lh = &kcd->linehits.last();
    linehit_to_knifepos(&kcd->prev, lh);
  }

  kcd->linehits.clear_and_shrink();
}

static void knife_finish_cut(KnifeTool_OpData *kcd)
{
  kcd->linehits.clear_and_shrink();
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Screen Line Hits (#knife_find_line_hits)
 * \{ */

/* Record the index in kcd->em->looptris of first looptri triple for a given face,
 * given an index for some triple in that array.
 * This assumes that all of the triangles for a given face are contiguous
 * in that array (as they are by the current tessellation routines).
 * Actually store index + 1 in the hash, because 0 looks like "no entry"
 * to hash lookup routine; will reverse this in the get routine.
 * Doing this lazily rather than all at once for all faces.
 */
static void set_lowest_face_tri(KnifeTool_OpData *kcd, BMEditMesh *em, BMFace *f, int index)
{
  int i;

  if (kcd->facetrimap->contains(f)) {
    return;
  }

  BLI_assert(index >= 0 && index < em->looptris.size());
  BLI_assert(em->looptris[index][0]->f == f);
  for (i = index - 1; i >= 0; i--) {
    if (em->looptris[i][0]->f != f) {
      i++;
      break;
    }
  }
  if (i == -1) {
    i++;
  }

  kcd->facetrimap->add(f, i + 1);
}

/* This should only be called for faces that have had a lowest face tri set by previous function.
 */
static int get_lowest_face_tri(KnifeTool_OpData *kcd, BMFace *f)
{
  int ans;

  ans = kcd->facetrimap->lookup(f);
  BLI_assert(ans != 0);
  return ans - 1;
}

/**
 * Find intersection of v1-v2 with face f.
 * Only take intersections that are at least \a face_tol_sq (in screen space) away
 * from other intersection elements.
 * If v1-v2 is coplanar with f, call that "no intersection" though
 * it really means "infinite number of intersections".
 * In such a case we should have gotten hits on edges or verts of the face.
 */
static bool knife_ray_intersect_face(KnifeTool_OpData *kcd,
                                     const float s[2],
                                     const float v1[3],
                                     const float v2[3],
                                     int ob_index,
                                     BMFace *f,
                                     const float face_tol_sq,
                                     float hit_co[3],
                                     float hit_cageco[3])
{
  Object *ob = kcd->objects[ob_index];
  BMEditMesh *em = BKE_editmesh_from_object(ob);

  int tottri, tri_i;
  float raydir[3];
  float tri_norm[3], tri_plane[4];
  float se1[2], se2[2];
  float d, lambda;
  ListBaseT<LinkData> *list;
  KnifeEdge *kfe;

  sub_v3_v3v3(raydir, v2, v1);
  normalize_v3(raydir);
  tri_i = get_lowest_face_tri(kcd, f);
  tottri = em->looptris.size();
  BLI_assert(tri_i >= 0 && tri_i < tottri);

  for (; tri_i < tottri; tri_i++) {
    float tri_cos[3][3];
    float ray_tri_uv[2];

    const std::array<BMLoop *, 3> &ltri = em->looptris[tri_i];
    if (ltri[0]->f != f) {
      break;
    }

    knife_bm_tri_cagecos_get_worldspace(kcd, ob_index, tri_i, tri_cos);

    /* Using epsilon test in case ray is directly through an internal
     * tessellation edge and might not hit either tessellation tri with
     * an exact test;
     * We will exclude hits near real edges by a later test. */
    if (isect_ray_tri_epsilon_v3(v1, raydir, UNPACK3(tri_cos), &lambda, ray_tri_uv, KNIFE_FLT_EPS))
    {
      /* Check if line coplanar with tri. */
      normal_tri_v3(tri_norm, UNPACK3(tri_cos));
      plane_from_point_normal_v3(tri_plane, tri_cos[0], tri_norm);
      if ((dist_squared_to_plane_v3(v1, tri_plane) < KNIFE_FLT_EPS) &&
          (dist_squared_to_plane_v3(v2, tri_plane) < KNIFE_FLT_EPS))
      {
        return false;
      }
      interp_v3_v3v3v3_uv(hit_cageco, UNPACK3(tri_cos), ray_tri_uv);
      /* Now check that far enough away from verts and edges. */
      list = knife_get_face_kedges(kcd, ob_index, f);
      for (LinkData &ref : *list) {
        kfe = static_cast<KnifeEdge *>(ref.data);
        if (kfe->is_invalid) {
          continue;
        }
        knife_project_v2(kcd, kfe->v1->cageco, se1);
        knife_project_v2(kcd, kfe->v2->cageco, se2);
        d = dist_squared_to_line_segment_v2(s, se1, se2);
        if (d < face_tol_sq) {
          return false;
        }
      }
      interp_v3_v3v3v3_uv(hit_co, ltri[0]->v->co, ltri[1]->v->co, ltri[2]->v->co, ray_tri_uv);
      return true;
    }
  }
  return false;
}

/**
 * Calculate the center and maximum excursion of mesh.
 * (Considers all meshes in multi-object edit mode)
 */
static void calc_ortho_extent(KnifeTool_OpData *kcd)
{
  Object *ob;
  BMIter iter;
  BMVert *v;
  float min[3], max[3];
  float ws[3];
  INIT_MINMAX(min, max);

  if (kcd->isolation.session) {
    /* Distant excluded vertices must not enlarge the orthographic ray segment. */
    BLI_bvhtree_get_bounding_box(kcd->bvh.tree, min, max);
    kcd->ortho_extent = len_v3v3(min, max) / 2;
    mid_v3_v3v3(kcd->ortho_extent_center, min, max);
    return;
  }

  for (int ob_index = 0; ob_index < kcd->objects.size(); ob_index++) {
    ob = kcd->objects[ob_index];
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);

    const Span<float3> positions_cage = kcd->objects_info[ob_index].positions_cage;
    if (!positions_cage.is_empty()) {
      for (int i = 0; i < bm->totvert; i++) {
        copy_v3_v3(ws, positions_cage[i]);
        mul_m4_v3(ob->object_to_world().ptr(), ws);
        minmax_v3v3_v3(min, max, ws);
      }
    }
    else {
      BM_ITER_MESH (v, &iter, bm, BM_VERTS_OF_MESH) {
        copy_v3_v3(ws, v->co);
        mul_m4_v3(ob->object_to_world().ptr(), ws);
        minmax_v3v3_v3(min, max, ws);
      }
    }
  }

  kcd->ortho_extent = len_v3v3(min, max) / 2;
  mid_v3_v3v3(kcd->ortho_extent_center, min, max);
}

/* Do edges e1 and e2 go between exactly the same coordinates? */
static bool coinciding_edges(BMEdge *e1, BMEdge *e2)
{
  const float *co11, *co12, *co21, *co22;

  co11 = e1->v1->co;
  co12 = e1->v2->co;
  co21 = e2->v1->co;
  co22 = e2->v2->co;
  if ((equals_v3v3(co11, co21) && equals_v3v3(co12, co22)) ||
      (equals_v3v3(co11, co22) && equals_v3v3(co12, co21)))
  {
    return true;
  }
  return false;
}

/* Callback used in point_is_visible to exclude hits on the faces that are the same
 * as or contain the hitting element (which is in user_data).
 * Also (see #44492) want to exclude hits on faces that butt up to the hitting element
 * (e.g., when you double an edge by an edge split).
 */
static bool bm_ray_cast_cb_elem_not_in_face_check(BMFace *f, void *user_data)
{
  bool ans;
  BMEdge *e, *e2;
  BMIter iter;

  switch ((static_cast<BMElem *>(user_data))->head.htype) {
    case BM_FACE:
      ans = static_cast<BMFace *>(user_data) != f;
      break;
    case BM_EDGE:
      e = static_cast<BMEdge *>(user_data);
      ans = !BM_edge_in_face(e, f);
      if (ans) {
        /* Is it a boundary edge, coincident with a split edge? */
        if (BM_edge_is_boundary(e)) {
          BM_ITER_ELEM (e2, &iter, f, BM_EDGES_OF_FACE) {
            if (coinciding_edges(e, e2)) {
              ans = false;
              break;
            }
          }
        }
      }
      break;
    case BM_VERT:
      ans = !BM_vert_in_face(static_cast<BMVert *>(user_data), f);
      break;
    default:
      ans = true;
      break;
  }
  return ans;
}

/**
 * Check if \a p is visible (not clipped, not occluded by another face).
 * s in screen projection of p.
 *
 * \param ele_test: Optional vert/edge/face to use when \a p is on the surface of the geometry,
 * intersecting faces matching this face (or connected when an vert/edge) will be ignored.
 */
static bool point_is_visible(KnifeTool_OpData *kcd,
                             const float p[3],
                             const float s[2],
                             BMElem *ele_test)
{
  BMFace *f_hit;

  /* Reject points that lie behind the viewpoint (perspective views only). */
  if (!kcd->is_ortho && mul_project_m4_v3_zfac(kcd->vc.rv3d->persmat, p) <= 0.0f) {
    return false;
  }

  /* If box clipping on, make sure p is not clipped. */
  if (RV3D_CLIPPING_ENABLED(kcd->vc.v3d, kcd->vc.rv3d) &&
      ED_view3d_clipping_test(kcd->vc.rv3d, p, false))
  {
    return false;
  }

  /* If not cutting through, make sure no face is in front of p. */
  if (!kcd->cut_through) {
    float dist;
    float view[3], p_ofs[3];

    /* TODO: I think there's a simpler way to get the required raycast ray. */
    ED_view3d_unproject_v3(kcd->vc.region, s[0], s[1], 0.0f, view);

    /* Make p_ofs a little towards view, so ray doesn't hit p's face. */
    sub_v3_v3(view, p);
    dist = normalize_v3(view);
    copy_v3_v3(p_ofs, p);

    /* Avoid projecting behind the viewpoint. */
    if (kcd->is_ortho && (kcd->vc.rv3d->persp != RV3D_CAMOB)) {
      dist = kcd->vc.v3d->clip_end * 2.0f;
    }

    if (RV3D_CLIPPING_ENABLED(kcd->vc.v3d, kcd->vc.rv3d)) {
      float view_clip[2][3];
      /* NOTE: view_clip[0] should never get clipped. */
      copy_v3_v3(view_clip[0], p_ofs);
      madd_v3_v3v3fl(view_clip[1], p_ofs, view, dist);

      if (clip_segment_v3_plane_n(
              view_clip[0], view_clip[1], kcd->vc.rv3d->clip_local, 6, view_clip[0], view_clip[1]))
      {
        dist = len_v3v3(p_ofs, view_clip[1]);
      }
    }

    /* See if there's a face hit between p1 and the view. */
    if (ele_test) {
      f_hit = knife_bvh_raycast_filter(kcd,
                                       p_ofs,
                                       view,
                                       KNIFE_FLT_EPS,
                                       &dist,
                                       nullptr,
                                       nullptr,
                                       bm_ray_cast_cb_elem_not_in_face_check,
                                       ele_test);
    }
    else {
      f_hit = knife_bvh_raycast(kcd, p_ofs, view, KNIFE_FLT_EPS, &dist, nullptr, nullptr);
    }

    if (f_hit) {
      return false;
    }
  }

  return true;
}

/* Clip the line (v1, v2) to planes perpendicular to it and distances d from
 * the closest point on the line to the origin. */
static void clip_to_ortho_planes(float v1[3], float v2[3], const float center[3], const float d)
{
  float closest[3], dir[3];

  sub_v3_v3v3(dir, v1, v2);
  normalize_v3(dir);

  /* could be v1 or v2 */
  sub_v3_v3(v1, center);
  project_plane_normalized_v3_v3v3(closest, v1, dir);
  add_v3_v3(closest, center);

  madd_v3_v3v3fl(v1, closest, dir, d);
  madd_v3_v3v3fl(v2, closest, dir, -d);
}

static void knife_linehit_set(KnifeTool_OpData *kcd,
                              float s1[2],
                              float s2[2],
                              float sco[2],
                              float cage[3],
                              int ob_index,
                              KnifeVert *v,
                              KnifeEdge *kfe,
                              KnifeLineHit *r_hit)
{
  memset(r_hit, 0, sizeof(*r_hit));
  copy_v3_v3(r_hit->cagehit, cage);
  copy_v2_v2(r_hit->schit, sco);
  r_hit->ob_index = ob_index;

  /* Find position along screen line, used for sorting. */
  r_hit->l = len_v2v2(sco, s1) / len_v2v2(s2, s1);

  r_hit->m = dot_m4_v3_row_z(kcd->vc.rv3d->persmatob, cage);

  r_hit->v = v;

  /* If this isn't from an existing BMVert, it may have been added to a BMEdge originally.
   * Knowing if the hit comes from an edge is important for edge-in-face checks later on.
   * See: #knife_add_single_cut -> #knife_verts_edge_in_face, #42611. */
  r_hit->kfe = kfe;

  if (v) {
    copy_v3_v3(r_hit->hit, v->co);
  }
  else if (kfe) {
    transform_point_by_seg_v3(
        r_hit->hit, cage, kfe->v1->co, kfe->v2->co, kfe->v1->cageco, kfe->v2->cageco);
  }
}

static bool knife_linehit_face_test(KnifeTool_OpData *kcd,
                                    float s1[2],
                                    float s2[2],
                                    float sco[2],
                                    float ray_start[3],
                                    float ray_end[3],
                                    int ob_index,
                                    BMFace *f,
                                    float face_tol_sq,
                                    KnifeLineHit *r_hit)
{
  float3 p, cage;
  if (!knife_ray_intersect_face(kcd, sco, ray_start, ray_end, ob_index, f, face_tol_sq, p, cage)) {
    return false;
  }
  if (!point_is_visible(kcd, cage, sco, reinterpret_cast<BMElem *>(f))) {
    return false;
  }
  knife_linehit_set(kcd, s1, s2, sco, cage, ob_index, nullptr, nullptr, r_hit);
  copy_v3_v3(r_hit->hit, p);
  r_hit->f = f;
  return true;
}

static float knife_step_fraction(const KnifeTool_OpData &data, const int index)
{
  if (data.axismeld_snap_percent > 0.0f) {
    return std::min(float(double(index) * data.axismeld_snap_percent / 100.0),
                    std::nextafter(1.0f, 0.0f));
  }
  return float(index) / data.axismeld_snap_divisions;
}

/* Use the cage parameter, not screen distance. Test visibility at the actual cut as well
 * as at the initial candidate, which can be far away on a long edge. */
static bool knife_axismeld_edge_step(KnifeTool_OpData *kcd,
                                     KnifeEdge *edge,
                                     float3 &cage,
                                     float2 &screen)
{
  const float3 start = edge->v1->cageco;
  const float3 delta = edge->v2->cageco - start;
  const float length_sq = math::length_squared(delta);
  if (!(length_sq > 0.0f) || !std::isfinite(length_sq)) {
    return false;
  }
  const float t = math::dot(cage - start, delta) / length_sq;
  if (!std::isfinite(t)) {
    return false;
  }
  const double scaled = kcd->axismeld_snap_percent > 0.0f ?
                            double(t) * 100.0 / kcd->axismeld_snap_percent :
                            double(t * kcd->axismeld_snap_divisions);
  const int step = int(
      std::clamp(std::round(scaled), 1.0, double(kcd->axismeld_snap_divisions - 1)));
  cage = start + delta * knife_step_fraction(*kcd, step);
  const auto clip = eV3DProjTest(V3D_PROJ_TEST_CLIP_WIN | V3D_PROJ_TEST_CLIP_NEAR |
                                 V3D_PROJ_TEST_CLIP_FAR);
  return ED_view3d_project_float_global(kcd->region, cage, screen, clip) == V3D_PROJ_RET_OK &&
         point_is_visible(kcd, cage, screen, bm_elem_from_knife_edge(edge));
}

/* Finds visible (or all, if cutting through) edges that intersects the current screen drag line.
 */
static void knife_find_line_hits(KnifeTool_OpData *kcd)
{
  float3 v1, v2;
  float2 s1, s2;
  int *results, *result;
  ListBaseT<LinkData> *list;
  KnifeLineHit hit;
  float s[2], se1[2], se2[2];
  float d1, d2;
  float vert_tol, vert_tol_sq;
  float line_tol, line_tol_sq;
  float face_tol, face_tol_sq;
  uint tot;
  int i;

  kcd->linehits.clear_and_shrink();

  copy_v3_v3(v1, kcd->prev.cage);
  copy_v3_v3(v2, kcd->curr.cage);

  /* Project screen line's 3d coordinates back into 2d. */
  knife_project_v2(kcd, v1, s1);
  knife_project_v2(kcd, v2, s2);

  if (kcd->is_interactive) {
    if (len_squared_v2v2(s1, s2) < 1.0f) {
      return;
    }
  }
  else {
    if (len_squared_v2v2(s1, s2) < KNIFE_FLT_EPS_SQUARED) {
      return;
    }
  }

  float4 plane;
  {
    if (kcd->is_ortho) {
      cross_v3_v3v3(plane, v2 - v1, kcd->vc.rv3d->viewinv[2]);
    }
    else {
      float3 orig = kcd->vc.rv3d->viewinv[3];
      float3 o_v1 = v1 - orig;
      float3 o_v2 = v2 - orig;
      cross_v3_v3v3(plane, o_v1, o_v2);
    }
    plane_from_point_normal_v3(plane, v1, plane);
  }

  /* First use BVH tree to find faces, knife edges, and knife verts that might
   * intersect the cut plane with rays v1-v3 and v2-v4.
   * This de-duplicates the candidates before doing more expensive intersection tests. */

  results = BLI_bvhtree_intersect_plane(kcd->bvh.tree, plane, &tot);
  if (!results) {
    return;
  }

  Set<BMFace *> faces;
  Map<BMFace *, uint> fobs;
  Set<KnifeEdge *> kfes;
  Set<KnifeVert *> kfvs;

  Object *ob;
  BMEditMesh *em;

  for (i = 0, result = results; i < tot; i++, result++) {
    uint ob_index = 0;
    BMLoop *const *ltri = nullptr;
    for (ob_index = 0; ob_index < kcd->objects.size(); ob_index++) {
      ob = kcd->objects[ob_index];
      em = BKE_editmesh_from_object(ob);
      if (*result >= 0 && *result < em->looptris.size()) {
        ltri = em->looptris[*result].data();
        break;
      }
      *result -= em->looptris.size();
    }
    BLI_assert(ltri != nullptr);
    BMFace *f = ltri[0]->f;
    set_lowest_face_tri(kcd, em, f, *result);

    /* Occlude but never cut unselected faces (when only_select is used). */
    if (kcd->only_select && !BM_elem_flag_test(f, BM_ELEM_SELECT)) {
      continue;
    }
    /* For faces, store index of lowest hit looptri in hash. */
    if (faces.contains(f)) {
      continue;
    }
    /* Don't care what the value is except that it is non-null, for iterator. */
    faces.add(f);
    fobs.add(f, ob_index);

    list = knife_get_face_kedges(kcd, ob_index, f);
    for (LinkData &ref : *list) {
      KnifeEdge *kfe = static_cast<KnifeEdge *>(ref.data);
      if (kfe->is_invalid) {
        continue;
      }
      if (kfes.contains(kfe)) {
        continue;
      }
      kfes.add(kfe);
      kfvs.add(kfe->v1);
      kfvs.add(kfe->v2);
    }
  }

  if (kcd->slice.active) {
    /* Only the plane, not the two on-screen handles, bounds the cut. Extend both ways
     * using the candidate faces from the BVH, including geometry outside the viewport.
     * The perspective plane intersection below still determines the 3D positions. */
    const float2 axis = math::normalize(s2 - s1);
    float low = 0.0f, high = math::length(s2 - s1);
    for (const KnifeVert *vert : kfvs) {
      float2 screen;
      if (ED_view3d_project_float_global(
              kcd->region, vert->cageco, screen, V3D_PROJ_TEST_CLIP_NEAR) != V3D_PROJ_RET_OK)
      {
        /* A segment straddling the eye plane cannot be ranked in screen space. */
        MEM_delete(results);
        return;
      }
      const float along = math::dot(screen - s1, axis);
      low = std::min(low, along);
      high = std::max(high, along);
    }
    s2 = s1 + axis * (high + 2.0f);
    s1 += axis * (low - 2.0f);
  }

  /* Now go through the candidates and find intersections. */
  /* These tolerances, in screen space, are for intermediate hits,
   * as ends are already snapped to screen. */

  if (kcd->is_interactive) {
    vert_tol = KNIFE_FLT_EPS_PX_VERT;
    line_tol = KNIFE_FLT_EPS_PX_EDGE;
    face_tol = KNIFE_FLT_EPS_PX_FACE;
  }
  else {
    /* Use 1/100th of a pixel, see #43896 (too big), #47910 (too small).
     *
     * Update, leave this as is until we investigate not using pixel coords
     * for geometry calculations: #48023. */
    vert_tol = line_tol = face_tol = 0.5f;
  }

  vert_tol_sq = vert_tol * vert_tol;
  line_tol_sq = line_tol * line_tol;
  face_tol_sq = face_tol * face_tol;

  /* Assume these tolerances swamp floating point rounding errors in calculations below. */

  /* First look for vertex hits. */
  Vector<KnifeLineHit> linehits;
  for (KnifeVert *v : kfvs) {
    KnifeEdge *kfe_hit = nullptr;

    bool kfv_is_in_cut = false;
    if (ELEM(v, kcd->prev.vert, kcd->curr.vert)) {
      /* This KnifeVert was captured by the snap system.
       * Since the tolerance distance can be different, add this vertex directly.
       * Otherwise, the cut may fail or a close cut on a connected edge can be performed. */
      bm_elem_from_knife_vert(v, &kfe_hit);
      copy_v2_v2(s, (v == kcd->prev.vert) ? kcd->prev.mval : kcd->curr.mval);
      kfv_is_in_cut = true;
    }
    else {
      knife_project_v2(kcd, v->cageco, s);
      float d = dist_squared_to_line_segment_v2(s, s1, s2);
      if ((d <= vert_tol_sq) &&
          point_is_visible(kcd, v->cageco, s, bm_elem_from_knife_vert(v, &kfe_hit)))
      {
        kfv_is_in_cut = true;
      }
    }

    if (kfv_is_in_cut) {
      knife_linehit_set(kcd, s1, s2, s, v->cageco, v->ob_index, v, kfe_hit, &hit);
      linehits.append(hit);
    }
    else {
      /* This vertex isn't used so remove from `kfvs`.
       * This is useful to detect KnifeEdges that can be skipped.
       * And it optimizes iteration a little bit. */
      kfvs.remove(v);
    }
  }

  /* Now edge hits; don't add if a vertex at end of edge should have hit. */
  for (KnifeEdge *kfe : kfes) {
    /* If we intersect any of the vertices, don't attempt to intersect the edge. */
    if (kfvs.contains(kfe->v1) || kfvs.contains(kfe->v2)) {
      continue;
    }

    knife_project_v2(kcd, kfe->v1->cageco, se1);
    knife_project_v2(kcd, kfe->v2->cageco, se2);
    float3 p_cage;
    float2 p_cage_ss;
    bool kfe_is_in_cut = false;
    if (kfe == kcd->prev.edge) {
      /* This KnifeEdge was captured by the snap system. */
      p_cage = kcd->prev.cage;
      p_cage_ss = kcd->prev.mval;
      kfe_is_in_cut = true;
    }
    else if (kfe == kcd->curr.edge) {
      /* This KnifeEdge was captured by the snap system. */
      p_cage = kcd->curr.cage;
      p_cage_ss = kcd->curr.mval;
      kfe_is_in_cut = true;
    }
    else {
      int isect_kind = isect_seg_seg_v2_point_ex(s1, s2, se1, se2, 0.0f, p_cage_ss);
      if (isect_kind == -1) {
        /* isect_seg_seg_v2_point doesn't do tolerance test around ends of s1-s2. */
        closest_to_line_segment_v2(p_cage_ss, s1, se1, se2);
        if (len_squared_v2v2(p_cage_ss, s1) <= line_tol_sq) {
          isect_kind = 1;
        }
        else {
          closest_to_line_segment_v2(p_cage_ss, s2, se1, se2);
          if (len_squared_v2v2(p_cage_ss, s2) <= line_tol_sq) {
            isect_kind = 1;
          }
        }
      }
      if (isect_kind == 1) {
        d1 = len_v2v2(p_cage_ss, se1);
        d2 = len_v2v2(se2, se1);
        if (!(d1 <= line_tol || d2 <= line_tol || fabsf(d1 - d2) <= line_tol)) {
          /* Can't just interpolate between ends of `kfe` because
           * that doesn't work with perspective transformation. */
          float lambda;
          float3 kfe_dir = kfe->v2->cageco - kfe->v1->cageco;
          if (isect_ray_plane_v3(kfe->v1->cageco, kfe_dir, plane, &lambda, false)) {
            p_cage = kfe->v1->cageco + kfe_dir * lambda;
            if (point_is_visible(kcd, p_cage, p_cage_ss, bm_elem_from_knife_edge(kfe))) {
              /* In the Maya layout only the target is stepped. Keep crossings collinear. */
              if (!kcd->axismeld_maya_modifiers && kcd->snap_midpoints &&
                  kcd->axismeld_snap_divisions)
              {
                /* Freehand ignores edge snapping alone. Ignore Snap disables both. */
                if (!kcd->ignore_vert_snapping &&
                    !knife_axismeld_edge_step(kcd, kfe, p_cage, p_cage_ss))
                {
                  continue;
                }
              }
              else if (!kcd->axismeld_maya_modifiers && kcd->snap_midpoints) {
                /* Choose intermediate point snap too. */
                mid_v3_v3v3(p_cage, kfe->v1->cageco, kfe->v2->cageco);
                mid_v2_v2v2(p_cage_ss, se1, se2);
              }
              kfe_is_in_cut = true;
            }
          }
        }
      }
    }
    if (kfe_is_in_cut) {
      knife_linehit_set(kcd, s1, s2, p_cage_ss, p_cage, kfe->v1->ob_index, nullptr, kfe, &hit);
      linehits.append(hit);
    }
  }

  /* Now face hits; don't add if a vertex or edge in face should have hit, except
   * in the case where cut through is enabled since skipping face hits at vertex or edge
   * cuts would result in incomplete cuts. See #158104. */
  const bool use_hit_prev = (kcd->prev.vert == nullptr && kcd->prev.edge == nullptr) ||
                            kcd->cut_through;
  const bool use_hit_curr = ((kcd->curr.vert == nullptr && kcd->curr.edge == nullptr) ||
                             kcd->cut_through) &&
                            !kcd->is_drag_hold;
  if (!kcd->slice.active && (use_hit_prev || use_hit_curr)) {
    float3 v3, v4;

    /* Unproject screen line. */
    ED_view3d_win_to_segment_clipped(
        kcd->vc.depsgraph, kcd->region, kcd->vc.v3d, s1, v1, v3, true);
    ED_view3d_win_to_segment_clipped(
        kcd->vc.depsgraph, kcd->region, kcd->vc.v3d, s2, v2, v4, true);

    /* Numeric error, 'v1' -> 'v2', 'v2' -> 'v4'
     * can end up being ~2000 units apart with an orthogonal perspective.
     *
     * (from ED_view3d_win_to_segment_clipped() above)
     * This gives precision error; rather than solving properly
     * (which may involve using doubles everywhere!),
     * limit the distance between these points. */
    if (kcd->is_ortho && (kcd->vc.rv3d->persp != RV3D_CAMOB)) {
      if (kcd->ortho_extent == 0.0f) {
        calc_ortho_extent(kcd);
      }
      clip_to_ortho_planes(v1, v3, kcd->ortho_extent_center, kcd->ortho_extent + 10.0f);
      clip_to_ortho_planes(v2, v4, kcd->ortho_extent_center, kcd->ortho_extent + 10.0f);
    }

    for (BMFace *f : faces) {
      int ob_index = fobs.lookup(f);
      if (use_hit_prev &&
          knife_linehit_face_test(kcd, s1, s2, s1, v1, v3, ob_index, f, face_tol_sq, &hit))
      {
        linehits.append(hit);
      }

      if (use_hit_curr &&
          knife_linehit_face_test(kcd, s1, s2, s2, v2, v4, ob_index, f, face_tol_sq, &hit))
      {
        linehits.append(hit);
      }
    }
  }

  kcd->linehits = std::move(linehits);

  MEM_delete(results);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name KnifePosData Utils
 * \{ */

static void knife_pos_data_clear(KnifePosData *kpd)
{
  zero_v3(kpd->cage);
  kpd->vert = nullptr;
  kpd->edge = nullptr;
  kpd->bmface = nullptr;
  kpd->ob_index = -1;
  zero_v2(kpd->mval);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Snapping (#knife_snap_update_from_mval)
 * \{ */

static bool knife_find_closest_face(KnifeTool_OpData *kcd,
                                    const float2 &mval,
                                    const float3 &ray_orig,
                                    const float3 &ray_dir,
                                    KnifePosData *r_kpd)
{
  float3 cage;
  int ob_index;
  BMFace *f;
  float dist = KMAXDIST;

  f = knife_bvh_raycast(kcd, ray_orig, ray_dir, 0.0f, nullptr, cage, &ob_index);

  if (f && kcd->only_select && BM_elem_flag_test(f, BM_ELEM_SELECT) == 0) {
    f = nullptr;
    ob_index = -1;
  }

  if (f == nullptr) {
    /* Keep isolated misses in the same BVH, including Maya's silhouette probes.
     * The native back-buffer fallback would revalidate the full mesh per miss. */
    if (kcd->is_interactive && !kcd->isolation.session &&
        (!kcd->axismeld_edge_snap || kcd->is_angle_snapping || kcd->axis_constrained ||
         kcd->ignore_edge_snapping))
    {
      /* Try to use back-buffer selection method if ray casting failed.
       *
       * Apply the mouse coordinates to a copy of the view-context
       * since we don't want to rely on this being set elsewhere. */
      ViewContext vc = kcd->vc;
      vc.mval[0] = int(mval[0]);
      vc.mval[1] = int(mval[1]);

      if (BKE_object_is_visible_in_viewport(vc.v3d, vc.obact)) {
        f = EDBM_face_find_nearest(&vc, &dist);
      }

      if (f) {
        /* Cheat for now; just put in the origin instead
         * of a true coordinate on the face.
         * This just puts a point 1.0f in front of the view. */
        cage = ray_orig + ray_dir;

        ob_index = 0;
        BLI_assert(ob_index == kcd->objects.first_index_of_try(vc.obact));
      }
    }
  }

  if (f) {
    r_kpd->cage = cage;
    r_kpd->bmface = f;
    r_kpd->ob_index = ob_index;
    r_kpd->mval = mval;

    return true;
  }
  return false;
}

/**
 * Find the 2d screen space density of vertices within a radius.
 * Used to scale snapping distance for picking edges/verts.
 *
 * Arguments `f` and `cageco` should be the result of a call to #knife_find_closest_face.
 */
static int knife_sample_screen_density_from_closest_face(
    KnifeTool_OpData *kcd, const float radius, int ob_index, BMFace *f, const float cageco[3])
{
  const float radius_sq = radius * radius;
  ListBaseT<LinkData> *list;
  float sco[2];
  float dis_sq;
  int c = 0;

  knife_project_v2(kcd, cageco, sco);

  list = knife_get_face_kedges(kcd, ob_index, f);
  for (LinkData &ref : *list) {
    KnifeEdge *kfe = static_cast<KnifeEdge *>(ref.data);
    int i;

    if (kfe->is_invalid) {
      continue;
    }

    for (i = 0; i < 2; i++) {
      KnifeVert *kfv = i ? kfe->v2 : kfe->v1;
      float kfv_sco[2];

      if (kfv->is_invalid) {
        continue;
      }

      knife_project_v2(kcd, kfv->cageco, kfv_sco);

      dis_sq = len_squared_v2v2(kfv_sco, sco);
      if (dis_sq < radius_sq) {
        if (RV3D_CLIPPING_ENABLED(kcd->vc.v3d, kcd->vc.rv3d)) {
          if (ED_view3d_clipping_test(kcd->vc.rv3d, kfv->cageco, false) == 0) {
            c++;
          }
        }
        else {
          c++;
        }
      }
    }
  }

  return c;
}

/* Scale after sampling to preserve the existing density estimate. */
static float knife_snap_radius_scale(const KnifeTool_OpData *kcd)
{
  const bool maya = kcd->axismeld_edge_snap && !(U.flag & USER_AXISMELD_BLENDER_UI);
  return maya ? 1.5f : 1.0f;
}

/**
 * \return the snapping distance for edges/verts, scaled by the density of the
 * surrounding mesh (in screen space).
 *
 * \note Face values in `kcd->curr` must be up to date.
 */
static float knife_snap_size(KnifeTool_OpData *kcd, float maxsize)
{
  BLI_assert(kcd->is_interactive == true);
  int density = 0;

  if (!kcd->curr.is_space()) {
    density = float(knife_sample_screen_density_from_closest_face(
        kcd, maxsize * 2.0f, kcd->curr.ob_index, kcd->curr.bmface, kcd->curr.cage));
  }

  return density ? min_ff(maxsize / (float(density) * 0.5f), maxsize) : maxsize;
}

/**
 * Find a point on an edge that is closest to the axis of a constrained mode.
 *
 * \return true if the point is between the edge limits.
 */
static bool knife_closest_constrain_to_edge(const float3 &cut_origin,
                                            const float3 &cut_dir,
                                            const float3 &kfv1_cageco,
                                            const float3 &kfv2_cageco,
                                            float r_close[3])
{
  /* If snapping, check we're in bounds. */
  float lambda;
  if (!isect_ray_line_v3(cut_origin, cut_dir, kfv1_cageco, kfv2_cageco, &lambda)) {
    return false;
  }

  /* Be strict when constrained within edge. */
  if ((lambda < 0.0f - KNIFE_FLT_EPSBIG) || (lambda > 1.0f + KNIFE_FLT_EPSBIG)) {
    return false;
  }

  interp_v3_v3v3(r_close, kfv1_cageco, kfv2_cageco, lambda);
  return true;
}

/* `r_kpd->cage` is closest point on edge to the knife point. */
static bool knife_find_closest_edge_of_face(KnifeTool_OpData *kcd,
                                            int ob_index,
                                            BMFace *f,
                                            const float2 &curr_cage_ss,
                                            const float3 *curr_cage_constrain,
                                            const float3 &ray_orig,
                                            const float3 &ray_dir,
                                            KnifePosData *r_kpd,
                                            float *r_distance_sq = nullptr)
{
  float maxdist;

  if (kcd->is_interactive) {
    maxdist = knife_snap_size(kcd, kcd->ethresh);
    if (kcd->axismeld_edge_snap) {
      maxdist = max_ff(maxdist, 6.0f * UI_SCALE_FAC);
    }
    maxdist *= knife_snap_radius_scale(kcd);

    if (kcd->ignore_vert_snapping) {
      maxdist *= 0.5f;
    }
  }
  else {
    maxdist = KNIFE_FLT_EPS;
  }

  const float maxdist_sq = maxdist * maxdist;
  float cur_dist_sq = maxdist_sq;
  bool has_hit = false;

  const float3 &cut_origin = kcd->prev.cage;
  const float3 cut_dir = math::normalize(
      (curr_cage_constrain ? *curr_cage_constrain : kcd->curr.cage) - kcd->prev.cage);

  /* Look through all edges associated with this face. */
  ListBaseT<LinkData> *list = knife_get_face_kedges(kcd, ob_index, f);
  for (LinkData &ref : *list) {
    KnifeEdge *kfe = static_cast<KnifeEdge *>(ref.data);
    float3 test_cagep;

    if (kfe->is_invalid) {
      continue;
    }

    /* Get the closest point on the edge. */
    if ((kcd->is_angle_snapping || kcd->axis_constrained) && (kfe != kcd->prev.edge) &&
        (kcd->mode == MODE_DRAGGING))
    {
      /* Check if it is within the edges' bounds. */
      if (!knife_closest_constrain_to_edge(
              cut_origin, cut_dir, kfe->v1->cageco, kfe->v2->cageco, test_cagep))
      {
        continue;
      }
    }
    else {
      closest_ray_to_segment_v3(ray_orig, ray_dir, kfe->v1->cageco, kfe->v2->cageco, test_cagep);
    }

    /* Check if we're close enough. */
    float2 closest_ss;
    knife_project_v2(kcd, test_cagep, closest_ss);
    float dis_sq = len_squared_v2v2(closest_ss, curr_cage_ss);
    if (dis_sq >= cur_dist_sq) {
      continue;
    }

    if (RV3D_CLIPPING_ENABLED(kcd->vc.v3d, kcd->vc.rv3d)) {
      /* Check we're in the view */
      if (ED_view3d_clipping_test(kcd->vc.rv3d, test_cagep, false)) {
        continue;
      }
    }

    if (kcd->axismeld_edge_snap &&
        !point_is_visible(kcd, test_cagep, closest_ss, bm_elem_from_knife_edge(kfe)))
    {
      continue;
    }
    if (kcd->snap_midpoints && kcd->axismeld_snap_divisions && !kcd->ignore_edge_snapping &&
        !knife_axismeld_edge_step(kcd, kfe, test_cagep, closest_ss))
    {
      continue;
    }
    cur_dist_sq = dis_sq;
    if (r_distance_sq) {
      *r_distance_sq = dis_sq;
    }

    r_kpd->edge = kfe;
    if (kcd->snap_midpoints && !kcd->axismeld_snap_divisions) {
      mid_v3_v3v3(r_kpd->cage, kfe->v1->cageco, kfe->v2->cageco);
      knife_project_v2(kcd, r_kpd->cage, r_kpd->mval);
    }
    else {
      copy_v3_v3(r_kpd->cage, test_cagep);
      r_kpd->mval = closest_ss;
    }

    has_hit = true;
  }

  return has_hit;
}

/* Find a vertex near the mouse cursor, if it exists. */
static bool knife_find_closest_vert_of_edge(KnifeTool_OpData *kcd,
                                            const KnifeEdge *kfe,
                                            const float2 &cage_ss,
                                            KnifePosData *r_kpd)
{
  float maxdist;

  if (kcd->is_interactive) {
    maxdist = knife_snap_size(kcd, kcd->vthresh) * knife_snap_radius_scale(kcd);
    if (kcd->ignore_vert_snapping) {
      maxdist *= 0.5f;
    }
  }
  else {
    maxdist = KNIFE_FLT_EPS;
  }

  const float maxdist_sq = maxdist * maxdist;
  KnifeVert *curv = nullptr;
  float cur_kfv_sco[2];
  float dis_sq, curdis_sq = FLT_MAX;

  for (int i = 0; i < 2; i++) {
    KnifeVert *kfv = i ? kfe->v2 : kfe->v1;
    float kfv_sco[2];

    knife_project_v2(kcd, kfv->cageco, kfv_sco);

    /* Be strict when in a constrained mode, the vertex needs to be very close to the cut line,
     * or we ignore. */
    if ((kcd->is_angle_snapping || kcd->axis_constrained) && (kcd->mode == MODE_DRAGGING)) {
      if (dist_squared_to_line_segment_v2(kfv_sco, kcd->prev.mval, kcd->curr.mval) >
          KNIFE_FLT_EPSBIG)
      {
        continue;
      }
    }

    dis_sq = len_squared_v2v2(kfv_sco, cage_ss);
    if (dis_sq < curdis_sq && dis_sq < maxdist_sq) {
      if (kcd->snap_midpoints && kcd->axismeld_snap_divisions) {
        BMElem *element = kfv->v ? reinterpret_cast<BMElem *>(kfv->v) :
                                  bm_elem_from_knife_edge(kfe);
        if (!point_is_visible(kcd, kfv->cageco, kfv_sco, element)) {
          continue;
        }
      }
      if (!RV3D_CLIPPING_ENABLED(kcd->vc.v3d, kcd->vc.rv3d) ||
          !ED_view3d_clipping_test(kcd->vc.rv3d, kfv->cageco, false))
      {
        curv = kfv;
        curdis_sq = dis_sq;
        copy_v2_v2(cur_kfv_sco, kfv_sco);
      }
    }
  }

  if (curv) {
    r_kpd->cage = curv->cageco;
    r_kpd->vert = curv;

    /* Update mouse coordinates to the snapped-to vertex's screen coordinates
     * this is important for angle snap, which uses the previous mouse position. */
    r_kpd->mval = cur_kfv_sco;

    return true;
  }

  return false;
}

/**
 * Snaps a 2d vector to an angle, relative to \a v_ref.
 */
static float knife_snap_v3_angle(
    float3 &r, const float3 &dvec, const float3 &vecx, const float3 &axis, float angle_snap)
{
  const float angle = angle_signed_on_axis_v3v3_v3(dvec, vecx, axis);
  const float angle_delta = (roundf(angle / angle_snap) * angle_snap) - angle;
  rotate_normalized_v3_v3v3fl(r, dvec, axis, angle_delta);
  return angle + angle_delta;
}

static bool knife_snap_angle_impl(const KnifeTool_OpData *kcd,
                                  const float3 &vec_x,
                                  const float3 &axis,
                                  const float3 &ray_orig,
                                  const float3 &ray_dir,
                                  float3 &r_cage,
                                  float &r_angle)
{
  float3 curr_cage_projected;
  if (!isect_line_plane_v3(
          curr_cage_projected, ray_orig, ray_orig + ray_dir, kcd->prev.cage, axis))
  {
    return false;
  }
  const float3 dvec = curr_cage_projected - kcd->prev.cage;
  float snap_step;
  /* Currently user can input any float between 0 and 180. */
  if (kcd->angle_snapping_increment > KNIFE_MIN_ANGLE_SNAPPING_INCREMENT &&
      kcd->angle_snapping_increment <= KNIFE_MAX_ANGLE_SNAPPING_INCREMENT)
  {
    snap_step = DEG2RADF(kcd->angle_snapping_increment);
  }
  else {
    snap_step = DEG2RADF(KNIFE_DEFAULT_ANGLE_SNAPPING_INCREMENT);
  }

  if (is_zero_v2(dvec)) {
    return false;
  }

  float3 dvec_snap;
  r_angle = knife_snap_v3_angle(dvec_snap, dvec, vec_x, axis, snap_step);
  r_cage = kcd->prev.cage + dvec_snap;
  return true;
}

/* Temporary right angles are relative to the last segment on the hovered face, not
 * to the screen axes. An initial edge supplies the reference until a segment exists. */
static bool knife_snap_perpendicular(KnifeTool_OpData &data,
                                     const float3 &origin,
                                     const float3 &direction)
{
  int object = -1;
  BMFace *face = knife_bvh_raycast(&data, origin, direction, 0.0f, nullptr, nullptr, &object);
  if (!face || object < 0 || (data.only_select && !BM_elem_flag_test(face, BM_ELEM_SELECT))) {
    return false;
  }
  const KnifePosData &prev = data.prev;
  if (!(prev.bmface == face || (prev.vert && find_ref(&prev.vert->faces, face)) ||
        (prev.edge && find_ref(&prev.edge->faces, face))))
  {
    return false;
  }
  float3 ref;
  if (data.mdata.is_stored) {
    ref = prev.cage - float3(data.mdata.cage);
  }
  else if (prev.edge) {
    ref = prev.edge->v2->cageco - prev.edge->v1->cageco;
  }
  else if (prev.vert && prev.vert->v) {
    BMLoop *loop = BM_face_vert_share_loop(face, prev.vert->v);
    if (!loop) {
      return false;
    }
    ref = get_bm_knife_vert(&data, loop->next->v, object)->cageco - prev.cage;
  }
  else {
    return false;
  }

  /* Use the displayed cage in world space, including non-uniform object scale. */
  float3 normal(0.0f);
  BMIter iter;
  BMLoop *loop;
  BM_ITER_ELEM (loop, &iter, face, BM_LOOPS_OF_FACE) {
    const float3 a = get_bm_knife_vert(&data, loop->v, object)->cageco - prev.cage;
    const float3 b = get_bm_knife_vert(&data, loop->next->v, object)->cageco - prev.cage;
    add_newell_cross_v3_v3v3(normal, a, b);
  }
  if (!(normalize_v3(normal) > 0.0f)) {
    return false;
  }
  ref -= normal * math::dot(ref, normal);
  float3 target;
  if (!(normalize_v3(ref) > KNIFE_FLT_EPS) ||
      !isect_line_plane_v3(target, origin, origin + direction, prev.cage, normal))
  {
    return false;
  }
  const float3 delta = target - prev.cage;
  if (!(math::length_squared(delta) > KNIFE_FLT_EPS_SQUARED)) {
    return false;
  }
  float3 offset;
  data.angle = knife_snap_v3_angle(offset, delta, ref, normal, DEG2RADF(90.0f));
  data.curr.cage = prev.cage + offset;
  if (!is_finite_v3(data.curr.cage)) {
    return false;
  }
  data.guide_axes[0] = ref;
  data.guide_axes[1] = math::cross(normal, ref);
  return true;
}

/* Update both kcd->curr.mval and kcd->mval to snap to required angle. */
static bool knife_snap_angle_screen(const KnifeTool_OpData *kcd,
                                    const float3 &ray_orig,
                                    const float3 &ray_dir,
                                    float3 &r_cage,
                                    float &r_angle)
{
  const float3 vec_x = kcd->vc.rv3d->viewinv[0];
  const float3 vec_z = kcd->vc.rv3d->viewinv[2];
  return knife_snap_angle_impl(kcd, vec_x, vec_z, ray_orig, ray_dir, r_cage, r_angle);
}

/* Snap to required angle along the plane of the face nearest to kcd->prev. */
static bool knife_snap_angle_relative(KnifeTool_OpData *kcd,
                                      const float3 &ray_orig,
                                      const float3 &ray_dir,
                                      float3 &r_cage,
                                      float &r_angle)
{
  BMFace *fcurr = knife_bvh_raycast(kcd, ray_orig, ray_dir, 0.0f, nullptr, nullptr, nullptr);

  if (!fcurr) {
    return false;
  }

  /* Calculate a reference vector using previous cut segment, edge or vertex.
   * If none exists then exit. */
  float3 refv;
  if (kcd->prev.vert) {
    int count = 0;
    for (LinkData &ref : kcd->prev.vert->edges) {
      KnifeEdge *kfe = (static_cast<KnifeEdge *>(ref.data));
      if (kfe->is_invalid) {
        continue;
      }
      if (kfe->e) {
        if (!BM_edge_in_face(kfe->e, fcurr)) {
          continue;
        }
      }
      if (count == kcd->snap_edge) {
        KnifeVert *kfv = compare_v3v3(kfe->v1->cageco, kcd->prev.cage, KNIFE_FLT_EPSBIG) ?
                             kfe->v2 :
                             kfe->v1;
        refv = kfv->cageco - kcd->prev.cage;
        kcd->snap_ref_edge = kfe;
        break;
      }
      count++;
    }
  }
  else if (kcd->prev.edge) {
    KnifeVert *kfv = compare_v3v3(kcd->prev.edge->v1->cageco, kcd->prev.cage, KNIFE_FLT_EPSBIG) ?
                         kcd->prev.edge->v2 :
                         kcd->prev.edge->v1;
    refv = kfv->cageco - kcd->prev.cage;
    kcd->snap_ref_edge = kcd->prev.edge;
  }
  else {
    return false;
  }

  /* Choose best face for plane. */
  BMFace *fprev = nullptr;
  int fprev_ob_index = kcd->prev.ob_index;
  if (kcd->prev.vert && kcd->prev.vert->v) {
    for (LinkData &ref : kcd->prev.vert->faces) {
      BMFace *f = (static_cast<BMFace *>(ref.data));
      if (f == fcurr) {
        fprev = f;
      }
    }
  }
  else if (kcd->prev.edge) {
    for (LinkData &ref : kcd->prev.edge->faces) {
      BMFace *f = (static_cast<BMFace *>(ref.data));
      if (f == fcurr) {
        fprev = f;
      }
    }
  }
  else {
    /* Cut segment was started in a face. */
    float3 prev_ray_orig, prev_ray_dir;
    ED_view3d_win_to_ray_clipped(kcd->vc.depsgraph,
                                 kcd->region,
                                 kcd->vc.v3d,
                                 kcd->prev.mval,
                                 prev_ray_orig,
                                 prev_ray_dir,
                                 false);

    /* kcd->prev.face is usually not set. */
    fprev = knife_bvh_raycast(
        kcd, prev_ray_orig, prev_ray_dir, 0.0f, nullptr, nullptr, &fprev_ob_index);
  }

  if (!fprev || fprev != fcurr) {
    return false;
  }

  /* Use normal global direction. */
  Object *ob = kcd->objects[fprev_ob_index];
  float3 no_global = fprev->no;
  mul_transposed_mat3_m4_v3(ob->world_to_object().ptr(), no_global);
  normalize_v3(no_global);

  return knife_snap_angle_impl(kcd, refv, no_global, ray_orig, ray_dir, r_cage, r_angle);
}

static int knife_calculate_snap_ref_edges(KnifeTool_OpData *kcd,
                                          const float3 &ray_orig,
                                          const float3 &ray_dir)
{
  BMFace *fcurr = knife_bvh_raycast(kcd, ray_orig, ray_dir, 0.0f, nullptr, nullptr, nullptr);

  int count = 0;

  if (!fcurr) {
    return count;
  }

  if (kcd->prev.vert) {
    for (LinkData &ref : kcd->prev.vert->edges) {
      KnifeEdge *kfe = (static_cast<KnifeEdge *>(ref.data));
      if (kfe->is_invalid) {
        continue;
      }
      if (kfe->e) {
        if (!BM_edge_in_face(kfe->e, fcurr)) {
          continue;
        }
      }
      count++;
    }
  }
  else if (kcd->prev.edge) {
    return 1;
  }
  return count;
}

/* Reset the snapping angle num input. */
static void knife_reset_snap_angle_input(KnifeTool_OpData *kcd)
{
  kcd->num.val[0] = 0;
  while (kcd->num.str_cur > 0) {
    kcd->num.str[kcd->num.str_cur - 1] = '\0';
    kcd->num.str_cur--;
  }
}
/**
 * Constrains the current cut to an axis.
 * If scene orientation is set to anything other than global it takes priority.
 * Otherwise kcd->constrain_axis_mode is used.
 */
static void knife_constrain_axis(const KnifeTool_OpData *kcd,
                                 const float3 &ray_orig,
                                 const float3 &ray_dir,
                                 float3 &r_cage)
{
  float3 constrain_dir;
  {
    /* Constrain axes. */
    Scene *scene = kcd->scene;
    ViewLayer *view_layer = kcd->vc.view_layer;
    Object *obedit = (kcd->prev.ob_index != -1) ? kcd->objects[kcd->prev.ob_index] :
                                                  kcd->vc.obedit;
    RegionView3D *rv3d = static_cast<RegionView3D *>(kcd->region->regiondata);
    const short scene_orientation = BKE_scene_orientation_get_index(scene, SCE_ORIENT_DEFAULT);
    /* Scene orientation takes priority. */
    const short orientation_type = scene_orientation ? scene_orientation :
                                                       kcd->constrain_axis_mode - 1;
    const int pivot_point = scene->toolsettings->transform_pivot_point;
    float mat[3][3];
    ed::transform::calc_orientation_from_type_ex(*kcd->vc.bmain,
                                                 scene,
                                                 view_layer,
                                                 kcd->vc.v3d,
                                                 rv3d,
                                                 obedit,
                                                 obedit,
                                                 orientation_type,
                                                 pivot_point,
                                                 mat);

    constrain_dir = mat[kcd->constrain_axis - 1];
  }

  float lambda;
  if (!isect_ray_ray_v3(kcd->prev.cage, constrain_dir, ray_orig, ray_dir, &lambda, nullptr)) {
    return;
  }

  float3 cage_dir = constrain_dir * lambda;
  if (math::is_zero(cage_dir)) {
    return;
  }

  r_cage = kcd->prev.cage + cage_dir;
}

/* At a silhouette the cursor ray can miss the mesh or hit a face behind it.
 * Probe only a small screen-space neighborhood in the existing cut BVH. The probes
 * identify visible faces, never the actual cut position: measure every candidate
 * against the original ray, using the same snapping rules as a direct hit. */
static void knife_snap_nearby_boundary(KnifeTool_OpData *kcd,
                                       const float2 &mval,
                                       const float3 &ray_orig,
                                       const float3 &ray_dir)
{
  const KnifePosData original = kcd->curr;
  KnifePosData best = original;
  const float probe_distance = kcd->ethresh * knife_snap_radius_scale(kcd);
  float distance_sq = square_f(probe_distance);
  BMFace *seen[16];
  int count = 0;
  for (const float radius : {0.5f, 1.1f}) {
    for (int i = 0; i < 8; i++) {
      const float angle = i * float(M_PI_4);
      const float2 probe = mval + float2(cosf(angle), sinf(angle)) * (radius * probe_distance);
      float3 origin, direction, hit;
      ED_view3d_win_to_ray_clipped(
          kcd->vc.depsgraph, kcd->region, kcd->vc.v3d, probe, origin, direction, false);
      int index;
      BMFace *face = knife_bvh_raycast(kcd, origin, direction, 0.0f, nullptr, hit, &index);
      if (!face || face == original.bmface || Span<BMFace *>(seen, count).contains(face) ||
          (kcd->only_select && !BM_elem_flag_test(face, BM_ELEM_SELECT)))
      {
        continue;
      }
      seen[count++] = face;
      /* Density scaling uses the current face and its world-space hit. */
      kcd->curr = original;
      kcd->curr.ob_index = index;
      kcd->curr.bmface = face;
      kcd->curr.cage = hit;
      kcd->curr.mval = mval;
      KnifePosData candidate = kcd->curr;
      /* Choose the nearest edge before applying the optional midpoint constraint. */
      float d;
      if (knife_find_closest_edge_of_face(
              kcd, index, face, mval, nullptr, ray_orig, ray_dir, &candidate, &d) &&
          d < distance_sq)
      {
        distance_sq = d;
        best = candidate;
      }
    }
  }
  kcd->curr = best;
  if (best.edge && !kcd->ignore_vert_snapping &&
      !(kcd->axismeld_maya_modifiers && kcd->snap_midpoints))
  {
    const bool fine_step = kcd->snap_midpoints && kcd->has_non_midpoint_steps();
    knife_find_closest_vert_of_edge(kcd, best.edge, fine_step ? mval : best.mval, &kcd->curr);
  }
}

/**
 * \param curr_cage_constrain: This the value of `kcd->curr.cage` with constraints applied.
 * This is needed since snapping re-calculates coordinates in 3D space.
 * Use this when constraints should be taken into account.
 */
static void knife_snap_curr(KnifeTool_OpData *kcd,
                            const float2 &mval,
                            const float3 &ray_orig,
                            const float3 &ray_dir,
                            const float3 *curr_cage_constrain,
                            const float3 *fallback)
{
  knife_pos_data_clear(&kcd->curr);

  if (knife_find_closest_face(kcd, mval, ray_orig, ray_dir, &kcd->curr)) {
    if (!kcd->ignore_edge_snapping || !kcd->ignore_vert_snapping) {
      KnifePosData kpos_tmp = kcd->curr;
      if (knife_find_closest_edge_of_face(kcd,
                                          kcd->curr.ob_index,
                                          kcd->curr.bmface,
                                          kcd->curr.mval,
                                          curr_cage_constrain,
                                          ray_orig,
                                          ray_dir,
                                          &kpos_tmp))
      {
        if (!kcd->ignore_edge_snapping) {
          kcd->curr = kpos_tmp;
        }
        if (!kcd->ignore_vert_snapping && !(kcd->axismeld_maya_modifiers && kcd->snap_midpoints)) {
          const bool fine_step = kcd->snap_midpoints && kcd->has_non_midpoint_steps();
          knife_find_closest_vert_of_edge(
              kcd, kpos_tmp.edge, fine_step ? mval : kpos_tmp.mval, &kcd->curr);
        }
      }
    }
  }

  if (kcd->axismeld_edge_snap && !kcd->ignore_edge_snapping && !curr_cage_constrain &&
      !kcd->curr.edge && !kcd->curr.vert)
  {
    knife_snap_nearby_boundary(kcd, mval, ray_orig, ray_dir);
  }

  if (kcd->curr.vert || kcd->curr.edge || kcd->curr.bmface) {
    return;
  }

  kcd->curr.mval = mval;
  if (fallback) {
    /* If no geometry was found, use the fallback point. */
    kcd->curr.cage = *fallback;
    return;
  }

  /* If no hits are found this would normally default to (0, 0, 0) so instead
   * get a point at the mouse ray closest to the previous point.
   * Note that drawing lines in `free-space` isn't properly supported
   * but there's no guarantee (0, 0, 0) has any geometry either - campbell */

  if (!isect_line_plane_v3(
          kcd->curr.cage, ray_orig, ray_orig + ray_dir, kcd->prev.cage, kcd->vc.rv3d->viewinv[2]))
  {
    /* Should never fail! */
    kcd->curr.cage = kcd->prev.cage;
    BLI_assert(0);
  }
}

/* Grid projection is shared with the slice handles, not their independent snap keys. */
static bool knife_grid_screen(const KnifeTool_OpData &data,
                              const float2 &mouse,
                              float2 &r_screen)
{
  const float spacing = ED_view3d_grid_view_scale(data.scene, data.vc.v3d, data.region, nullptr);
  const RegionView3D &view = *data.vc.rv3d;
  const int normal = !data.is_ortho ? 2 :
                     ELEM(view.view, RV3D_VIEW_LEFT, RV3D_VIEW_RIGHT) ? 0 :
                     ELEM(view.view, RV3D_VIEW_FRONT, RV3D_VIEW_BACK) ? 1 :
                                                                       2;
  float plane[4] = {};
  plane[normal] = 1.0f;
  float3 world;
  if (!(spacing > 0) || !std::isfinite(spacing) ||
      !ED_view3d_win_to_3d_on_plane(data.region, plane, mouse, true, world))
  {
    return false;
  }
  for (int i = 0; i < 3; i++) {
    world[i] = std::round(world[i] / spacing) * spacing;
  }
  const auto clip = eV3DProjTest(V3D_PROJ_TEST_CLIP_NEAR | V3D_PROJ_TEST_CLIP_FAR |
                                 V3D_PROJ_TEST_CLIP_WIN);
  return is_finite_v3(world) &&
         ED_view3d_project_float_global(data.region, world, r_screen, clip) == V3D_PROJ_RET_OK;
}

static bool knife_point_vertex(KnifeTool_OpData &data,
                               const float2 &mouse,
                               KnifePosData &candidate)
{
  /* Use the raw pointer, not its projection onto the edge. Do not promote an
   * unrelated vertex simply because it projects over an already acquired edge. */
  float best_sq = square_f(18.0f * UI_SCALE_FAC);
  bool found = false;
  auto consider = [&](KnifeEdge *edge) {
    if (edge->is_invalid || (edge->e && BM_elem_flag_test(edge->e, BM_ELEM_HIDDEN))) {
      return;
    }
    for (KnifeVert *vert : {edge->v1, edge->v2}) {
      float2 screen;
      if (!vert->v || vert->is_invalid || vert->ob_index != candidate.ob_index ||
          BM_elem_flag_test(vert->v, BM_ELEM_HIDDEN) ||
          ED_view3d_project_float_global(data.region,
                                         vert->cageco,
                                         screen,
                                         V3D_PROJ_TEST_CLIP_DEFAULT | V3D_PROJ_TEST_CLIP_FAR) !=
              V3D_PROJ_RET_OK)
      {
        continue;
      }
      const float distance_sq = math::length_squared(screen - mouse);
      if (distance_sq < best_sq &&
          point_is_visible(&data, vert->cageco, screen, reinterpret_cast<BMElem *>(vert->v)))
      {
        best_sq = distance_sq;
        candidate.edge = edge;
        candidate.vert = vert;
        candidate.cage = vert->cageco;
        candidate.mval = screen;
        found = true;
      }
    }
  };
  if (candidate.edge) {
    consider(candidate.edge);
  }
  else {
    for (LinkData &ref : *knife_get_face_kedges(&data, candidate.ob_index, candidate.bmface)) {
      consider(static_cast<KnifeEdge *>(ref.data));
    }
  }
  return found;
}

static bool knife_point_grid(KnifeTool_OpData &data,
                             const float2 &mouse,
                             KnifePosData &candidate)
{
  const float limit_sq = square_f(24.0f * UI_SCALE_FAC);
  float2 grid;
  if (!knife_grid_screen(data, mouse, grid) || math::length_squared(grid - mouse) > limit_sq) {
    return false;
  }

  float3 origin, direction;
  ED_view3d_win_to_ray_clipped(
      data.vc.depsgraph, data.region, data.vc.v3d, grid, origin, direction, false);
  candidate.vert = nullptr;
  if (!candidate.edge) {
    int index;
    BMFace *face = knife_bvh_raycast(&data, origin, direction, 0.0f, nullptr, candidate.cage, &index);
    if (!face || face != candidate.bmface || index != candidate.ob_index ||
        !data.isolation.contains(face) || BM_elem_flag_test(face, BM_ELEM_HIDDEN))
    {
      return false;
    }
    if (!is_finite_v3(candidate.cage)) {
      return false;
    }
    candidate.mval = grid;
    /* Keep the exact grid ray on the face. Only promote an actual boundary hit,
     * never a nearby edge within the normal interactive pick radius. */
    KnifePosData boundary = candidate;
    float distance_sq;
    if (!knife_find_closest_edge_of_face(
            &data, index, face, grid, nullptr, origin, direction, &boundary, &distance_sq) ||
        distance_sq > square_f(KNIFE_FLT_EPS_PX_EDGE))
    {
      return point_is_visible(&data, candidate.cage, grid, reinterpret_cast<BMElem *>(face));
    }
    candidate = boundary;
  }

  KnifeEdge *edge = candidate.edge;
  if (edge->is_invalid || (edge->e && BM_elem_flag_test(edge->e, BM_ELEM_HIDDEN))) {
    return false;
  }
  if (data.curr.edge) {
    /* Preserve the acquired silhouette even when the grid ray misses the surface. */
    closest_ray_to_segment_v3(
        origin, direction, edge->v1->cageco, edge->v2->cageco, candidate.cage);
  }
  const auto clip = V3D_PROJ_TEST_CLIP_DEFAULT | V3D_PROJ_TEST_CLIP_FAR;
  if (!is_finite_v3(candidate.cage) ||
      ED_view3d_project_float_global(data.region, candidate.cage, candidate.mval, clip) !=
          V3D_PROJ_RET_OK ||
      math::length_squared(candidate.mval - mouse) > limit_sq ||
      !point_is_visible(&data, candidate.cage, candidate.mval, bm_elem_from_knife_edge(edge)))
  {
    return false;
  }

  /* Reuse an endpoint instead of making a coincident split, including temporary
   * vertices created by an earlier segment in the same knife operation. */
  const float2 edge_screen = candidate.mval;
  for (KnifeVert *vert : {edge->v1, edge->v2}) {
    float2 screen;
    if (ED_view3d_project_float_global(data.region, vert->cageco, screen, clip) ==
            V3D_PROJ_RET_OK &&
        math::length_squared(screen - edge_screen) <= square_f(KNIFE_FLT_EPS_PX_VERT))
    {
      if (candidate.vert || vert->is_invalid || math::length_squared(screen - mouse) > limit_sq ||
          (vert->v && BM_elem_flag_test(vert->v, BM_ELEM_HIDDEN)) ||
          !point_is_visible(&data,
                            vert->cageco,
                            screen,
                            vert->v ? reinterpret_cast<BMElem *>(vert->v) :
                                      bm_elem_from_knife_edge(edge)))
      {
        return false;
      }
      candidate.vert = vert;
      candidate.mval = screen;
      candidate.cage = vert->cageco;
    }
  }
  return true;
}

static void knife_snap_draw_point(KnifeTool_OpData &data, const float2 &mouse)
{
  using ed::transform::AxisMeldSnapKey;
  const AxisMeldSnapKey key = data.point_snap_keys.active();
  if (!ELEM(key, AxisMeldSnapKey::Grid, AxisMeldSnapKey::Vertex) || !data.axismeld_edge_snap ||
      !data.is_interactive || data.slice.active || data.snap_midpoints || data.ignore_edge_snapping ||
      data.ignore_vert_snapping || data.axis_constrained || data.angle_snapping ||
      data.curr.is_space() || !data.curr.bmface)
  {
    return;
  }

  /* Through cutting affects line intersections, not the added point magnet. */
  KnifePosData candidate = data.curr;
  const bool through = data.cut_through;
  data.cut_through = false;
  const bool found = key == AxisMeldSnapKey::Grid ? knife_point_grid(data, mouse, candidate) :
                                                   knife_point_vertex(data, mouse, candidate);
  data.cut_through = through;
  if (found) {
    data.curr = candidate;
  }
}

/**
 * \return true when `kcd->curr.co` & `kcd->curr.cage` are set.
 *
 * In this case `is_space` is nearly always false.
 * There are some situations when vertex or edge can be snapped to, when `is_space` is true.
 * In this case the selection-buffer is used to select the face,
 * then the closest `vert` or `edge` is set, and those will enable `is_co_set`.
 */
static void knife_snap_update_from_mval(KnifeTool_OpData *kcd, const float2 &mval)
{
  /* Mouse and ray with snapping applied. */
  float3 ray_orig;
  float3 ray_dir;
  float2 mval_constrain = mval;
  ED_view3d_win_to_ray_clipped(
      kcd->vc.depsgraph, kcd->region, kcd->vc.v3d, mval, ray_orig, ray_dir, false);

  knife_pos_data_clear(&kcd->curr);

  /* view matrix may have changed, reproject */
  knife_project_v2(kcd, kcd->prev.cage, kcd->prev.mval);

  bool is_constrained = false;
  kcd->is_angle_snapping = false;
  if (kcd->mode == MODE_DRAGGING) {
    if (kcd->angle_snapping) {
      if (kcd->angle_snapping_mode == KNF_CONSTRAIN_ANGLE_MODE_SCREEN) {
        kcd->is_angle_snapping = knife_snap_angle_screen(
            kcd, ray_orig, ray_dir, kcd->curr.cage, kcd->angle);
      }
      else if (kcd->angle_snapping_mode == KNF_CONSTRAIN_ANGLE_MODE_RELATIVE) {
        kcd->is_angle_snapping = knife_snap_angle_relative(
            kcd, ray_orig, ray_dir, kcd->curr.cage, kcd->angle);
        if (kcd->is_angle_snapping) {
          kcd->snap_ref_edges_count = knife_calculate_snap_ref_edges(kcd, ray_orig, ray_dir);
        }
      }
    }

    else if (kcd->axismeld_perpendicular && !kcd->axis_constrained && !kcd->is_drag_hold) {
      kcd->is_angle_snapping = knife_snap_perpendicular(*kcd, ray_orig, ray_dir);
    }

    if (kcd->is_angle_snapping) {
      is_constrained = true;
    }
    else if (kcd->axis_constrained) {
      knife_constrain_axis(kcd, ray_orig, ray_dir, kcd->curr.cage);
      is_constrained = true;
    }
  }

  float3 fallback;
  float3 curr_cage_constrain;
  if (is_constrained) {
    /* Update ray and `mval_constrain`. */
    if (kcd->is_ortho) {
      float3 l1 = kcd->curr.cage - ray_dir;
      if (!isect_line_plane_v3(ray_orig, l1, kcd->curr.cage, ray_orig, ray_dir)) {
        /* Should never fail! */
        ray_orig = l1;
        BLI_assert_unreachable();
      }
    }
    else {
      ray_dir = math::normalize(kcd->curr.cage - ray_orig);
    }
    knife_project_v2(kcd, kcd->curr.cage, mval_constrain);
    curr_cage_constrain = kcd->curr.cage;
    fallback = kcd->curr.cage;
  }

  knife_snap_curr(kcd,
                  mval_constrain,
                  ray_orig,
                  ray_dir,
                  is_constrained ? &curr_cage_constrain : nullptr,
                  is_constrained ? &fallback : nullptr);
  if (!is_constrained) {
    knife_snap_draw_point(*kcd, mval);
  }
}

/**
 * TODO: Undo currently assumes that the most recent cut segment added is
 * the last valid KnifeEdge in the kcd->kedges mempool. This could break in
 * the future so it may be better to store the KnifeEdges for each KnifeUndoFrame
 * on a stack. This stack could then be used instead of iterating over the mempool.
 */
static void knifetool_undo(KnifeTool_OpData *kcd)
{
  KnifeEdge *kfe, *newkfe;
  KnifeEdge *lastkfe = nullptr;
  KnifeVert *v1, *v2;
  KnifeUndoFrame *undo;
  BLI_mempool_iter iterkfe;

  undo = static_cast<KnifeUndoFrame *>(BLI_stack_peek(kcd->undostack));

  /* Undo edge splitting. */
  for (int i = 0; i < undo->splits; i++) {
    BLI_stack_pop(kcd->splitstack, &newkfe);
    BLI_stack_pop(kcd->splitstack, &kfe);
    knife_join_edge(newkfe, kfe);
  }

  for (int i = 0; i < undo->cuts; i++) {

    BLI_mempool_iternew(kcd->kedges, &iterkfe);
    for (kfe = static_cast<KnifeEdge *>(BLI_mempool_iterstep(&iterkfe)); kfe;
         kfe = static_cast<KnifeEdge *>(BLI_mempool_iterstep(&iterkfe)))
    {
      if (!kfe->is_cut || kfe->is_invalid || kfe->splits) {
        continue;
      }
      lastkfe = kfe;
    }

    if (lastkfe) {
      lastkfe->is_invalid = true;

      /* TODO: Are they always guaranteed to be in this order? */
      v1 = lastkfe->v1;
      v2 = lastkfe->v2;

      /* Only remove first vertex if it is the start segment of the cut. */
      if (!v1->is_invalid && !v1->is_splitting) {
        v1->is_invalid = true;
        /* If the first vertex is touching any other cut edges don't remove it. */
        for (LinkData &ref : v1->edges) {
          kfe = static_cast<KnifeEdge *>(ref.data);
          if (kfe->is_cut && !kfe->is_invalid) {
            v1->is_invalid = false;
            break;
          }
        }
      }

      /* Only remove second vertex if it is the end segment of the cut. */
      if (!v2->is_invalid && !v2->is_splitting) {
        v2->is_invalid = true;
        /* If the second vertex is touching any other cut edges don't remove it. */
        for (LinkData &ref : v2->edges) {
          kfe = static_cast<KnifeEdge *>(ref.data);
          if (kfe->is_cut && !kfe->is_invalid) {
            v2->is_invalid = false;
            break;
          }
        }
      }
    }
  }

  if (ELEM(kcd->mode, MODE_DRAGGING, MODE_IDLE)) {
    /* Restore kcd->prev. */
    kcd->prev = undo->pos;
  }

  /* Restore data for distance and angle measurements. */
  kcd->mdata = undo->mdata;

  BLI_stack_discard(kcd->undostack);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name #KnifeObjectInfo (#kcd->objects_info) Init and Free
 * \{ */

static void knifetool_init_obinfo(KnifeTool_OpData *kcd,
                                  Object *ob,
                                  int ob_index,
                                  bool use_tri_indices)
{
  Scene *scene_eval = DEG_get_evaluated(kcd->vc.depsgraph, kcd->scene);
  Object *obedit_eval = DEG_get_evaluated(kcd->vc.depsgraph, ob);
  const Mesh &mesh_orig = *id_cast<const Mesh *>(ob->data);
  const Mesh &mesh_eval = *id_cast<const Mesh *>(obedit_eval->data);

  KnifeObjectInfo *obinfo = &kcd->objects_info[ob_index];

  if (BKE_editmesh_eval_orig_map_available(mesh_eval, &mesh_orig)) {
    BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
    BMEditMesh &em_eval = *mesh_eval.runtime->edit_mesh;
    obinfo->em = &em_eval;
    obinfo->bm = bm;
    obinfo->positions_cage = BKE_editmesh_vert_coords_alloc(
        kcd->vc.depsgraph, bm, scene_eval, obedit_eval);
  }
  else {
    obinfo->em = mesh_orig.runtime->edit_mesh.get();
    obinfo->bm = BKE_editmesh_bmesh_get_for_write(ob);
    obinfo->positions_cage = BM_mesh_vert_coords_alloc(obinfo->bm);
  }

  BM_mesh_elem_index_ensure(obinfo->bm, BM_VERT);

  if (use_tri_indices) {
    const Span<std::array<BMLoop *, 3>> looptris = obinfo->em->looptris;
    obinfo->tri_indices.reinitialize(obinfo->em->looptris.size());
    for (int i = 0; i < looptris.size(); i++) {
      const std::array<BMLoop *, 3> &ltri = looptris[i];
      obinfo->tri_indices[i][0] = BM_elem_index_get(ltri[0]->v);
      obinfo->tri_indices[i][1] = BM_elem_index_get(ltri[1]->v);
      obinfo->tri_indices[i][2] = BM_elem_index_get(ltri[2]->v);
    }
  }
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name #KnifeTool_OpData (#op->customdata) Init and Free
 * \{ */

static constexpr struct {
  const char *id;
  const char *name;
  float rgb[3];
} knife_marker_defaults[] = {
    {"axismeld_vertex_color", "Vertex Point", {0.30f, 1.0f, 0.35f}},
    {"axismeld_edge_color", "Edge Point", {1.0f, 0.82f, 0.12f}},
    {"axismeld_face_color", "Face Point", {1.0f, 0.32f, 0.75f}},
    {"axismeld_line_color", "Cut Line", {0.18f, 0.88f, 1.0f}},
};

static void knife_marker_colors(KnifeColors &colors, PointerRNA *props)
{
  colors.domain_points = true;
  for (int i = 0; i < 4; i++) {
    const auto &item = knife_marker_defaults[i];
    float rgb[3];
    if (props) {
      RNA_float_get_array(props, item.id, rgb);
    }
    rgb_float_to_uchar(i == 3 ? colors.line : colors.marker[i], props ? rgb : item.rgb);
  }
}

static void knife_init_colors(KnifeColors *colors)
{
  /* Possible BMESH_TODO: add explicit themes or calculate these by
   * figuring out contrasting colors with grid / edges / verts
   * a la theme::make_axis_color. */
  ui::theme::get_color_type_3ubv(TH_GIZMO_PRIMARY, SPACE_VIEW3D, colors->line);
  ui::theme::get_color_type_3ubv(TH_GIZMO_A, SPACE_VIEW3D, colors->edge);
  ui::theme::get_color_type_3ubv(TH_GIZMO_B, SPACE_VIEW3D, colors->edge_extra);
  ui::theme::get_color_type_3ubv(TH_GIZMO_SECONDARY, SPACE_VIEW3D, colors->curpoint);
  ui::theme::get_color_type_3ubv(TH_GIZMO_SECONDARY, SPACE_VIEW3D, colors->curpoint_a);
  colors->curpoint_a[3] = 102;
  ui::theme::get_color_type_3ubv(TH_VERTEX, SPACE_VIEW3D, colors->point);
  ui::theme::get_color_type_3ubv(TH_VERTEX, SPACE_VIEW3D, colors->point_a);
  colors->point_a[3] = 102;

  ui::theme::get_color_type_3ubv(TH_AXIS_X, SPACE_VIEW3D, colors->xaxis);
  ui::theme::get_color_type_3ubv(TH_AXIS_Y, SPACE_VIEW3D, colors->yaxis);
  ui::theme::get_color_type_3ubv(TH_AXIS_Z, SPACE_VIEW3D, colors->zaxis);
  ui::theme::get_color_type_3ubv(TH_TRANSFORM, SPACE_VIEW3D, colors->axis_extra);
}

static void knife_stroke_init(KnifeStroke *kcd)
{
  kcd->arena = BLI_memarena_new(MEM_SIZE_OPTIMAL(1 << 15), "knife");
  kcd->refs = BLI_mempool_create(sizeof(LinkData), 0, 2048, 0);
  kcd->kverts = BLI_mempool_create(sizeof(KnifeVert), 0, 512, BLI_MEMPOOL_ALLOW_ITER);
  kcd->kedges = BLI_mempool_create(sizeof(KnifeEdge), 0, 512, BLI_MEMPOOL_ALLOW_ITER);

  kcd->undostack = BLI_stack_new(sizeof(KnifeUndoFrame), "knife undostack");
  kcd->splitstack = BLI_stack_new(sizeof(KnifeEdge *), "knife splitstack");

  kcd->origedgemap = MEM_new<Map<BMEdge *, KnifeEdge *>>("knife origedgemap");
  kcd->origvertmap = MEM_new<Map<BMVert *, KnifeVert *>>("knife origvertmap");
  kcd->kedgefacemap = MEM_new<Map<BMFace *, ListBaseT<LinkData> *>>("knife kedgefacemap");
  kcd->facetrimap = MEM_new<Map<BMFace *, int>>("knife facetrimap");

  knife_pos_data_clear(&kcd->curr);
  knife_pos_data_clear(&kcd->prev);
}

static void knife_stroke_free(KnifeStroke *kcd)
{
  BLI_mempool_destroy(kcd->refs);
  BLI_mempool_destroy(kcd->kverts);
  BLI_mempool_destroy(kcd->kedges);

  BLI_stack_free(kcd->undostack);
  BLI_stack_free(kcd->splitstack);

  MEM_delete(kcd->origedgemap);
  MEM_delete(kcd->origvertmap);
  MEM_delete(kcd->kedgefacemap);
  MEM_delete(kcd->facetrimap);

  BLI_memarena_free(kcd->arena);
}

/* called when modal loop selection gets set up... */
static void knifetool_init(ViewContext *vc,
                           KnifeTool_OpData *kcd,
                           Vector<Object *> objects,
                           const bool only_select,
                           const bool cut_through,
                           const bool xray,
                           const int visible_measurements,
                           const int angle_snapping,
                           const float angle_snapping_increment,
                           const bool is_interactive)
{
  /* Needed so multiple non-interactive cuts (also called knife-project)
   * doesn't access indices of loops that were created by cutting, see: #97153. */
  bool use_tri_indices = !is_interactive;

  kcd->vc = *vc;

  Scene *scene = vc->scene;

  /* Assign the drawing handle for drawing preview line... */
  kcd->scene = scene;
  kcd->region = vc->region;

  kcd->objects = std::move(objects);

  Object *ob;
  BMEditMesh *em;
  kcd->objects_info.reinitialize(kcd->objects.size());
  for (int ob_index = 0; ob_index < kcd->objects.size(); ob_index++) {
    ob = kcd->objects[ob_index];
    em = BKE_editmesh_from_object(ob);
    knifetool_init_obinfo(kcd, ob, ob_index, use_tri_indices);

    /* Can't usefully select resulting edges in face mode. */
    kcd->select_result = (em->selectmode != SCE_SELECT_FACE);
  }
  knife_bvh_init(kcd);

  /* Cut all the way through the mesh if use_occlude_geometry button not pushed. */
  kcd->is_interactive = is_interactive;
  kcd->cut_through = cut_through;
  kcd->only_select = only_select;
  kcd->depth_test = xray;
  kcd->dist_angle_mode = visible_measurements;
  kcd->show_dist_angle = (kcd->dist_angle_mode != KNF_MEASUREMENT_NONE);
  kcd->angle_snapping_mode = angle_snapping;
  kcd->angle_snapping = (kcd->angle_snapping_mode != KNF_CONSTRAIN_ANGLE_MODE_NONE);
  kcd->angle_snapping_increment = angle_snapping_increment;

  knife_stroke_init(kcd);
#ifdef USE_NET_ISLAND_CONNECT
  kcd->edgenet.arena = BLI_memarena_new(MEM_SIZE_OPTIMAL(1 << 15), __func__);
#endif
  kcd->edgenet.edge_visit = MEM_new<Set<BMEdge *>>(__func__);

  kcd->vthresh = KMAXDIST - 1;
  kcd->axismeld_edge_snap = is_interactive && STREQ(U.keyconfigstr, "AxisMeld_Maya_2026");
  kcd->ethresh = knife_edge_snap_radius(kcd->axismeld_edge_snap);

  knife_recalc_ortho(kcd);

  ED_region_tag_redraw(kcd->region);

  if (is_interactive) {
    kcd->draw_handle = ED_region_draw_cb_activate(
        kcd->region->runtime->type, knifetool_draw, kcd, REGION_DRAW_POST_VIEW);

    knife_init_colors(&kcd->colors);
  }

  kcd->no_cuts = true;

  kcd->axis_string[0] = ' ';
  kcd->axis_string[1] = '\0';

  /* Initialize number input handling for angle snapping. */
  initNumInput(&kcd->num);
  kcd->num.idx_max = 0;
  kcd->num.val_flag[0] |= NUM_NO_NEGATIVE;
  kcd->num.unit_sys = scene->unit.system;
  kcd->num.unit_type[0] = B_UNIT_NONE;
}

/* called when modal loop selection is done... */
static void knifetool_exit_ex(KnifeTool_OpData *kcd)
{
  if (!kcd) {
    return;
  }

  if (kcd->is_interactive) {
    WM_cursor_modal_restore(kcd->vc.win);

    /* Deactivate the extra drawing stuff in 3D-View. */
    ED_region_draw_cb_exit(kcd->region->runtime->type, kcd->draw_handle);
  }

  /* Free the custom data. */
  knife_stroke_free(kcd);
  if (kcd->reposition.original) {
    knife_stroke_free(&*kcd->reposition.original);
  }
#ifdef USE_NET_ISLAND_CONNECT
  BLI_memarena_free(kcd->edgenet.arena);
#endif
  MEM_delete(kcd->edgenet.edge_visit);

  /* Tag for redraw. */
  ED_region_tag_redraw(kcd->region);

  /* Knife BVH cleanup. */
  knife_bvh_free(kcd);

  /* Destroy kcd itself. */
  MEM_delete(kcd);
}

static void knifetool_exit(wmOperator *op)
{
  KnifeTool_OpData *kcd = static_cast<KnifeTool_OpData *>(op->customdata);
  knifetool_exit_ex(kcd);
  op->customdata = nullptr;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Mouse-Moving Event Updates
 * \{ */

/* Cache only projected dots for the current hit. Do the visibility queries while
 * computing a new cursor position, never in the running tool's draw callback. */
static void knife_step_marks(KnifeTool_OpData &data, const bool show)
{
  data.step_marks.clear();
  const KnifeEdge *edge = data.curr.edge;
  const int steps = data.axismeld_snap_divisions;
  if (!show || !edge || data.curr.vert || steps < 3 || data.is_drag_hold ||
      data.ignore_edge_snapping || edge->is_invalid)
  {
    return;
  }
  const float scale = UI_SCALE_FAC;
  const auto clip = eV3DProjTest(V3D_PROJ_TEST_CLIP_NEAR | V3D_PROJ_TEST_CLIP_FAR |
                                 V3D_PROJ_TEST_CLIP_WIN);
  const float gap = 6.0f * scale;
  const int stride = (steps + 31) / 32;
  for (int i = stride; i < steps; i += stride) {
    const float3 cage = math::interpolate(
        edge->v1->cageco, edge->v2->cageco, knife_step_fraction(data, i));
    float2 point;
    if (ED_view3d_project_float_global(data.region, cage, point, clip) != V3D_PROJ_RET_OK ||
        math::length_squared(point - data.curr.mval) < gap * gap ||
        (!data.step_marks.is_empty() && math::length_squared(point - data.step_marks.last()) <
                                           gap * gap))
    {
      continue;
    }
    if (point_is_visible(&data, cage, point, bm_elem_from_knife_edge(edge))) {
      data.step_marks.append(point);
    }
  }
}

/** Update active knife edge/vert pointers. */
static int knife_update_active(KnifeTool_OpData *kcd, const float2 &mval)
{
  const bool saved_midpoints = kcd->snap_midpoints;
  if (kcd->axismeld_restarting && kcd->mode == MODE_IDLE) {
    /* Keep the raw pointer for menu changes. curr.mval is already snapped. */
    kcd->restart_mouse = mval;
    kcd->snap_midpoints |= kcd->axismeld_snap_first;
  }
  knife_snap_update_from_mval(kcd, mval);
  if (kcd->axismeld_snap_divisions) {
    knife_step_marks(*kcd, kcd->snap_midpoints);
  }
  kcd->snap_midpoints = saved_midpoints;

  if (kcd->mode == MODE_DRAGGING) {
    knife_find_line_hits(kcd);
  }
  return 1;
}

static void knifetool_update_mval(KnifeTool_OpData *kcd, const float2 &mval)
{
  knife_recalc_ortho(kcd);

  if (knife_update_active(kcd, mval)) {
    ED_region_tag_redraw(kcd->region);
  }
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Finalization
 * \{ */

static void knifetool_finish_single_pre(KnifeTool_OpData *kcd, int ob_index)
{
  knife_make_cuts(kcd, ob_index);
}

/**
 * A post version is needed to delay recalculating tessellation after making cuts.
 * Without this, knife-project can't use the BVH tree to select geometry after a cut, see: #98349.
 */
static void knifetool_finish_single_post(KnifeTool_OpData *kcd, Object *ob)
{
  BMEditMesh *em = BKE_editmesh_from_object(ob);
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  if (kcd->copied_while_cutting) {
    /* Maya leaves the original components selected during the stroke, then clears them
     * on commit. Cancelling a stroke never comes through this path. */
    EDBM_flag_disable_all(bm, BM_ELEM_SELECT);
    BM_select_history_clear(bm);
    BM_mesh_active_face_set(bm, nullptr);
  }
  else {
    EDBM_selectmode_flush(bm, em->selectmode);
    EDBM_uvselect_clear(bm);
  }

  EDBMUpdate_Params params{};
  params.calc_looptris = true;
  params.calc_normals = true;
  params.is_destructive = true;
  EDBM_update(id_cast<Mesh *>(ob->data), &params);
}

/* Called on tool confirmation. */
static void knifetool_finish_ex(KnifeTool_OpData *kcd)
{
  /* Separate pre/post passes are needed because `em->looptris` recalculation from the 'post' pass
   * causes triangle indices in #KnifeTool_OpData.bvh to get out of sync.
   * So perform all the cuts before doing any mesh recalculation, see: #101721. */
  for (int ob_index : kcd->objects.index_range()) {
    knifetool_finish_single_pre(kcd, ob_index);
  }
  for (Object *ob : kcd->objects) {
    knifetool_finish_single_post(kcd, ob);
  }
}

static void knifetool_finish(wmOperator *op)
{
  KnifeTool_OpData *kcd = static_cast<KnifeTool_OpData *>(op->customdata);
  knifetool_finish_ex(kcd);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Operator (#MESH_OT_knife_tool)
 * \{ */

static void knifetool_cancel(bContext * /*C*/, wmOperator *op)
{
  /* this is just a wrapper around exit() */
  knifetool_exit(op);
}

wmKeyMap *knifetool_modal_keymap(wmKeyConfig *keyconf)
{
  static const EnumPropertyItem modal_items[] = {
      {KNF_MODAL_CANCEL, "CANCEL", 0, "Cancel", ""},
      {KNF_MODAL_CONFIRM, "CONFIRM", 0, "Confirm", ""},
      {KNF_MODAL_UNDO, "UNDO", 0, "Undo", ""},
      {KNF_MODAL_MIDPOINT_ON, "SNAP_MIDPOINTS_ON", 0, "Snap to Midpoints On", ""},
      {KNF_MODAL_MIDPOINT_OFF, "SNAP_MIDPOINTS_OFF", 0, "Snap to Midpoints Off", ""},
      {KNF_MODAL_IGNORE_SNAP_ON, "IGNORE_SNAP_ON", 0, "Ignore Snapping On", ""},
      {KNF_MODAL_IGNORE_SNAP_OFF, "IGNORE_SNAP_OFF", 0, "Ignore Snapping Off", ""},
      {KNF_MODAL_ANGLE_SNAP_TOGGLE, "ANGLE_SNAP_TOGGLE", 0, "Toggle Angle Snapping", ""},
      {KNF_MODAL_CYCLE_ANGLE_SNAP_EDGE,
       "CYCLE_ANGLE_SNAP_EDGE",
       0,
       "Cycle Angle Snapping Relative Edge",
       ""},
      {KNF_MODAL_CUT_THROUGH_TOGGLE, "CUT_THROUGH_TOGGLE", 0, "Toggle Cut Through", ""},
      {KNF_MODAL_SHOW_DISTANCE_ANGLE_TOGGLE,
       "SHOW_DISTANCE_ANGLE_TOGGLE",
       0,
       "Toggle Distance and Angle Measurements",
       ""},
      {KNF_MODAL_DEPTH_TEST_TOGGLE, "DEPTH_TEST_TOGGLE", 0, "Toggle Depth Testing", ""},
      {KNF_MODAL_NEW_CUT, "NEW_CUT", 0, "End Current Cut", ""},
      {KNF_MODAL_ADD_CUT, "ADD_CUT", 0, "Add Cut", ""},
      {KNF_MODAL_ADD_CUT_CLOSED, "ADD_CUT_CLOSED", 0, "Add Cut Closed", ""},
      {KNF_MODAL_PANNING, "PANNING", 0, "Panning", ""},
      {KNF_MODAL_X_AXIS, "X_AXIS", 0, "X Axis Locking", ""},
      {KNF_MODAL_Y_AXIS, "Y_AXIS", 0, "Y Axis Locking", ""},
      {KNF_MODAL_Z_AXIS, "Z_AXIS", 0, "Z Axis Locking", ""},
      {KNF_MODAL_REDO, "REDO", 0, "Redo", ""},
      {0, nullptr, 0, nullptr, nullptr},
  };

  wmKeyMap *keymap = WM_modalkeymap_find(keyconf, "Knife Tool Modal Map");

  /* This function is called for each space-type, only needs to add map once. */
  if (keymap && keymap->modal_items) {
    return nullptr;
  }

  keymap = WM_modalkeymap_ensure(keyconf, "Knife Tool Modal Map", modal_items);

  WM_modalkeymap_assign(keymap, "MESH_OT_knife_tool");

  return keymap;
}

/* Turn off angle snapping. */
static void knifetool_disable_angle_snapping(KnifeTool_OpData *kcd)
{
  kcd->angle_snapping_mode = KNF_CONSTRAIN_ANGLE_MODE_NONE;
  kcd->angle_snapping = false;
  kcd->is_angle_snapping = false;
}

/* Turn off orientation locking. */
static void knifetool_disable_orientation_locking(KnifeTool_OpData *kcd)
{
  kcd->constrain_axis = KNF_CONSTRAIN_AXIS_MODE_NONE;
  kcd->constrain_axis_mode = KNF_CONSTRAIN_AXIS_MODE_NONE;
  kcd->axis_constrained = false;
}

static bool knife_has_cut_segment(KnifeTool_OpData *kcd)
{
  /* Hovering and snapping also populate the cache. Only a live cut segment is an edit. */
  BLI_mempool_iter iter;
  BLI_mempool_iternew(kcd->kedges, &iter);
  while (const auto *edge = static_cast<KnifeEdge *>(BLI_mempool_iterstep(&iter))) {
    if (edge->is_cut && !edge->is_invalid) {
      return true;
    }
  }
  return false;
}

static bool knife_isolation_current(bContext *C, KnifeTool_OpData &data, const bool committing)
{
  KnifeIsolation &scope = data.isolation;
  View3D *view = CTX_wm_view3d(C);
  if (scope.session != ed::mesh::isolate::active_session(view)) {
    return false;
  }
  if (!scope.session) {
    return true;
  }
  Object *object = CTX_data_edit_object(C);
  if (view != data.vc.v3d || !object || object != data.vc.obedit || object->type != OB_MESH ||
      CTX_data_scene(C) != data.vc.scene || CTX_data_view_layer(C) != data.vc.view_layer ||
      BKE_editmesh_bmesh_get(object) != data.objects_info[0].bm)
  {
    return false;
  }
  const Depsgraph *depsgraph = data.vc.depsgraph;
  const uint64_t version = DEG_get_update_count(depsgraph);
  if (committing || version != scope.update_count) {
    if (!ed::mesh::isolate::drawing_mask(view, DEG_get_evaluated(depsgraph, object), depsgraph)) {
      return false;
    }
    scope.update_count = version;
  }
  BMesh *bm = data.objects_info[0].bm;
  if (bm->totface != scope.faces->size() ||
      bm->totvert != data.objects_info[0].positions_cage.size())
  {
    return false;
  }
  if (bm->elem_index_dirty & (BM_FACE | BM_VERT)) {
    BM_mesh_elem_index_ensure(bm, BM_FACE | BM_VERT);
  }
  return true;
}

/* A workspace may display the same edit mesh in a different 3D region. Knife
 * stores its points in 3D and reprojects them during ordinary view navigation.
 * The draw callback is registered on the shared 3D window region type. */
static bool knife_workspace_change(
    wmOperator *op, wmWindow *win, View3D *view, ARegion *region, const bool apply)
{
  auto *data = static_cast<KnifeTool_OpData *>(op->customdata);
  if (!data || !data->is_interactive || data->reposition.button || data->slice.active ||
      data->slice.pending || data->step_edge || !view ||
      data->isolation.session || view->localvd ||
      !data->vc.v3d || data->vc.v3d->localvd || data->vc.win != win ||
      data->scene != WM_window_get_active_scene(win) ||
      data->vc.view_layer != WM_window_get_active_view_layer(win))
  {
    return false;
  }
  ViewContext &vc = data->vc;
  const Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode_unique_data(
      *vc.bmain, vc.scene, vc.view_layer, view);
  if (objects.size() != data->objects.size() ||
      vc.obedit != BKE_view_layer_edit_object_get(vc.view_layer))
  {
    return false;
  }
  for (const int i : objects.index_range()) {
    const KnifeObjectInfo &info = data->objects_info[i];
    if (objects[i] != data->objects[i] || BKE_editmesh_from_object(objects[i]) != info.em ||
        BKE_editmesh_bmesh_get(objects[i]) != info.bm)
    {
      return false;
    }
  }
  if (!apply) {
    return true;
  }
  vc.v3d = view;
  vc.region = data->region = region;
  vc.rv3d = static_cast<RegionView3D *>(region->regiondata);
  data->reposition.forget_history();
  data->reposition.history_active = false;
  data->workspace_changed = true;
  return true;
}

/* A workspace owns its active tool. Refresh it even when the cursor remains
 * on the top bar, where mouse motion never reaches the modal operator. */
static void knife_workspace_refresh(bContext *C, wmOperator *op)
{
  auto *data = static_cast<KnifeTool_OpData *>(op->customdata);
  if (!data || !data->workspace_changed || CTX_wm_region(C) != data->region ||
      CTX_wm_view3d(C) != data->vc.v3d)
  {
    return;
  }
  const bToolRef *tool = WM_toolsystem_ref_from_context(C);
  if ((!tool || !STREQ(tool->idname, "builtin.knife")) &&
      !WM_toolsystem_ref_set_by_id(C, "builtin.knife"))
  {
    return;
  }
  data->workspace_changed = false;
  knife_update_header(C, op, data);
}

static wmOperatorStatus knife_discard_stroke(bContext *C, wmOperator *op)
{
  const auto *kcd = static_cast<const KnifeTool_OpData *>(op->customdata);
  const bool copied = kcd->copied_while_cutting;
  knifetool_exit(op);
  ED_workspace_status_text(C, nullptr);
  return copied ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
}

static wmOperatorStatus knife_cancel_changed_isolation(bContext *C, wmOperator *op)
{
  BKE_report(op->reports, RPT_WARNING, "Isolated geometry changed, restart the cut");
  return knife_discard_stroke(C, op);
}

/* Also used by the first-point preview. A custom press or release must keep its
 * normal timing, even if it happens to map to the same action as the default. */
static bool knife_point_snap_binding(const wmKeyMap *map, const int type)
{
  if (!map || (map->flag & KEYMAP_USER_MODIFIED) || !ELEM(type, EVT_XKEY, EVT_VKEY)) {
    return false;
  }
  const int action = type == EVT_XKEY ? KNF_MODAL_X_AXIS : KNF_MODAL_DEPTH_TEST_TOGGLE;
  bool found = false;
  for (const wmKeyMapItem &item : map->items) {
    if (item.type != type) {
      continue;
    }
    if (found || item.id < 0 || (item.flag & (KMI_USER_MODIFIED | KMI_INACTIVE)) ||
        item.propvalue != action || item.val != KM_PRESS || item.keymodifier || item.shift ||
        item.ctrl || item.alt || item.oskey || item.hyper)
    {
      return false;
    }
    found = true;
  }
  return found;
}

static ed::transform::AxisMeldSnapKey knife_point_key(const int type)
{
  using ed::transform::AxisMeldSnapKey;
  return type == EVT_XKEY ? AxisMeldSnapKey::Grid :
         type == EVT_VKEY ? AxisMeldSnapKey::Vertex :
                            AxisMeldSnapKey::None;
}

/* A plain Ctrl binding misses transitions while Shift temporarily suppresses snapping.
 * Let the actual modal map match first. Only complete the unchanged default pair here. */
static int knife_axismeld_step_transition(bContext *C,
                                          wmOperator *op,
                                          const KnifeTool_OpData &kcd,
                                          const wmEvent &event)
{
  if (!kcd.axismeld_snap_divisions || !ELEM(event.type, EVT_LEFTCTRLKEY, EVT_RIGHTCTRLKEY) ||
      !(event.modifier & (KM_SHIFT | KM_ALT)))
  {
    return -1;
  }
  const bool press = event.val == KM_PRESS;
  if (press) {
    if (!kcd.ignore_vert_snapping || kcd.snap_midpoints || (event.modifier & KM_ALT)) {
      return -1;
    }
  }
  else if (event.val != KM_RELEASE || !kcd.snap_midpoints) {
    return -1;
  }

  const wmKeyMap *map = WM_keymap_active(CTX_wm_manager(C), op->type->modalkeymap);
  if (!map) {
    return -1;
  }
  wmEvent plain = event;
  plain.modifier &= ~(KM_SHIFT | KM_ALT);
  bool on = false, off = false;
  for (const wmKeyMapItem &item : map->items) {
    if (item.type != event.type || !ELEM(item.val, KM_PRESS, KM_RELEASE)) {
      continue;
    }
    plain.val = item.val;
    if (!WM_event_match(&plain, &item)) {
      continue;
    }
    if (item.id < 0 || (item.flag & (KMI_USER_MODIFIED | KMI_INACTIVE)) ||
        (map->poll_modal_item && !map->poll_modal_item(op, item.propvalue)))
    {
      return -1;
    }
    if (item.val == KM_PRESS && item.propvalue == KNF_MODAL_MIDPOINT_ON) {
      on = true;
    }
    else if (item.val == KM_RELEASE && item.propvalue == KNF_MODAL_MIDPOINT_OFF) {
      off = true;
    }
    else {
      return -1;
    }
  }
  if (!on || !off) {
    return -1;
  }
  return press ? KNF_MODAL_MIDPOINT_ON : KNF_MODAL_MIDPOINT_OFF;
}

static std::optional<KnifeAnchor> knife_anchor(const KnifeTool_OpData &data)
{
  const KnifePosData &p = data.curr;
  if (p.is_space() || !is_finite_v3(p.cage) || (p.vert && (!p.vert->v || p.vert->is_invalid)) ||
      (p.edge && (!p.edge->e || p.edge->is_invalid || p.edge->is_cut)) ||
      (!p.vert && !p.edge && !p.bmface))
  {
    return std::nullopt;
  }
  return KnifeAnchor{p.cage,
                     p.ob_index,
                     p.vert ? p.vert->v : nullptr,
                     p.edge ? p.edge->e : nullptr,
                     p.bmface,
                     0,
                     0,
                     data.snap_midpoints};
}

static bool knife_points_same_view(const KnifeTool_OpData &data)
{
  const KnifePointDrag &drag = data.reposition;
  return data.region->winx == drag.width && data.region->winy == drag.height &&
         equals_m4m4(drag.matrix, data.vc.rv3d->persmat);
}

static bool knife_points_editable(const KnifeTool_OpData &data)
{
  const KnifePointDrag &drag = data.reposition;
  return drag.enabled && !drag.anchors.is_empty() && data.mode == MODE_DRAGGING &&
         !data.is_drag_hold && !data.is_drag_undo && !data.cut_through &&
         !data.angle_snapping && !data.axis_constrained &&
         BLI_stack_count(data.undostack) + 1 == size_t(drag.anchors.size()) &&
         (drag.anchors.size() == 1 || knife_points_same_view(data));
}

/* A freehand stroke can group several segments in one undo frame. Only remember
 * ordinary clicks, one native frame per segment, with stable original elements. */
static void knife_point_record(KnifeTool_OpData &data, const bool first)
{
  KnifePointDrag &drag = data.reposition;
  if (!drag.enabled) {
    return;
  }
  drag.redo.clear();
  if (first) {
    drag.history_active = data.axismeld_can_restart;
    drag.moves.clear();
    drag.anchors.clear();
    drag.hover = -1;
    copy_m4_m4(drag.matrix, data.vc.rv3d->persmat);
    drag.width = data.region->winx;
    drag.height = data.region->winy;
  }
  std::optional<KnifeAnchor> anchor = knife_anchor(data);
  if (!anchor || data.cut_through || data.axis_constrained || data.angle_snapping ||
      BLI_stack_count(data.undostack) != size_t(drag.anchors.size()) ||
      (!first && (drag.anchors.is_empty() || !data.undo || !data.undo->cuts ||
                  anchor->ob_index != drag.anchors.first().ob_index ||
                  !knife_points_same_view(data))))
  {
    drag.forget_history();
    drag.anchors.clear();
    return;
  }
  if (!first) {
    anchor->cuts = data.undo->cuts;
    anchor->splits = data.undo->splits;
  }
  drag.anchors.append(*anchor);
}

/* The first point is reserved for MMB. LMB there must still allow closure. */
static int knife_point_near(const KnifeTool_OpData &data, const float2 &mval)
{
  if (!knife_points_editable(data)) {
    return -1;
  }
  const auto clip = eV3DProjTest(V3D_PROJ_TEST_CLIP_WIN | V3D_PROJ_TEST_CLIP_NEAR |
                                 V3D_PROJ_TEST_CLIP_FAR);
  int best = -1;
  float limit = 6.0f * UI_SCALE_FAC;
  for (const int i : data.reposition.anchors.index_range()) {
    float2 xy;
    const KnifeAnchor &point = data.reposition.anchors[i];
    if (ED_view3d_project_float_global(data.region, point.cage, xy, clip) == V3D_PROJ_RET_OK) {
      const float distance = len_v2v2(mval, xy);
      if (distance <= limit) {
        best = i;
        limit = distance;
      }
    }
  }
  return best;
}

static bool knife_point_resolve(KnifeTool_OpData &data,
                                const KnifeAnchor &point,
                                KnifePosData &pos)
{
  knife_pos_data_clear(&pos);
  pos.cage = point.cage;
  pos.ob_index = point.ob_index;
  knife_project_v2(&data, pos.cage, pos.mval);
  if (point.vert) {
    pos.vert = get_bm_knife_vert(&data, point.vert, point.ob_index);
    return !pos.vert->is_invalid;
  }
  if (point.edge) {
    pos.edge = get_bm_knife_edge(&data, point.edge, point.ob_index);
    /* Do not guess which part of a previously split edge owned this point. */
    return !pos.edge->is_invalid && !pos.edge->splits;
  }
  pos.bmface = point.face;
  return pos.bmface && data.isolation.contains(pos.bmface);
}

static bool knife_point_segment_valid(const KnifeTool_OpData &data)
{
  if (data.linehits.size() < 2 || data.prev.ob_index != data.curr.ob_index ||
      len_squared_v2v2(data.prev.mval, data.curr.mval) < 1.0f)
  {
    return false;
  }
  bool start = false, end = false;
  for (const KnifeLineHit &hit : data.linehits) {
    if (hit.ob_index != data.curr.ob_index) {
      return false;
    }
    if (len_squared_v2v2(hit.schit, data.prev.mval) < 1.0f) {
      start = true;
      continue;
    }
    if ((hit.kfe && hit.kfe->is_cut) || (hit.v && hit.v->is_cut)) {
      return false;
    }
    if (len_squared_v2v2(hit.schit, data.curr.mval) < 1.0f) {
      end = true;
    }
  }
  return start && end;
}

/* Rebuild each retained click with its exact position, not a second attempt at picking
 * from an old screen pixel. Only the neighboring segments may change topology. */
static bool knife_point_append(KnifeTool_OpData &data, KnifeAnchor &point, const bool unchanged)
{
  if (!knife_point_resolve(data, point, data.curr)) {
    return false;
  }
  if (data.mode == MODE_IDLE) {
    data.prev = data.init = data.curr;
    data.mode = MODE_DRAGGING;
    return true;
  }
  const bool snap = data.snap_midpoints;
  data.snap_midpoints = point.midpoint;
  knife_find_line_hits(&data);
  data.snap_midpoints = snap;
  if (!knife_point_segment_valid(data)) {
    return false;
  }
  knife_add_cut(&data);
  data.is_drag_undo = false;
  if (!data.undo || data.undo->cuts == 0 ||
      (unchanged && (data.undo->cuts != point.cuts || data.undo->splits != point.splits)))
  {
    return false;
  }
  point.cuts = data.undo->cuts;
  point.splits = data.undo->splits;
  return true;
}

static bool knife_point_begin(KnifeTool_OpData &data)
{
  KnifePointDrag &drag = data.reposition;
  KnifeStroke &saved = drag.original.emplace();
  std::swap(saved, static_cast<KnifeStroke &>(data));
  knife_stroke_init(&data);
  data.mode = MODE_IDLE;
  data.prev.cage = drag.anchors[drag.index].cage;
  for (int i = 0; i < drag.index; i++) {
    KnifeAnchor retained = drag.anchors[i];
    if (!knife_point_append(data, retained, true)) {
      return false;
    }
  }
  return true;
}

static void knife_point_reset(KnifeTool_OpData &data, const bool accept)
{
  KnifePointDrag &drag = data.reposition;
  if (drag.original) {
    if (!accept) {
      std::swap(static_cast<KnifeStroke &>(data), *drag.original);
    }
    knife_stroke_free(&*drag.original);
    drag.original.reset();
    data.mode = MODE_DRAGGING;
  }
  drag.extra_hits.clear();
  drag.hover = drag.index = -1;
  drag.button = 0;
  drag.invalid = false;
}

static KnifePointEdit knife_point_move(const KnifePointDrag &drag, const int index)
{
  const int count = int(drag.anchors.size());
  return {count,
          index,
          drag.anchors[index],
          index + 1 < count ? drag.anchors[index + 1] : KnifeAnchor{}};
}

static bool knife_point_accept(KnifeTool_OpData &data)
{
  KnifePointDrag &drag = data.reposition;
  std::optional<KnifeAnchor> replacement = knife_anchor(data);
  if (!replacement || replacement->ob_index != drag.anchors[drag.index].ob_index ||
      (drag.anchors.size() > 1 && !knife_points_same_view(data)) ||
      !knife_point_append(data, *replacement, false))
  {
    return false;
  }
  KnifeAnchor neighbor{};
  for (int i = drag.index + 1; i < drag.anchors.size(); i++) {
    KnifeAnchor point = drag.anchors[i];
    if (!knife_point_append(data, point, i > drag.index + 1)) {
      return false;
    }
    if (i == drag.index + 1) {
      neighbor = point;
    }
  }
  if (drag.history_active) {
    drag.redo.clear();
    if (knife_points_same_view(data)) {
      drag.moves.append(knife_point_move(drag, drag.index));
    }
    else {
      drag.moves.clear();
    }
  }
  drag.anchors[drag.index] = *replacement;
  if (drag.index + 1 < drag.anchors.size()) {
    drag.anchors[drag.index + 1] = neighbor;
  }
  if (drag.anchors.size() == 1) {
    copy_m4_m4(drag.matrix, data.vc.rv3d->persmat);
    drag.width = data.region->winx;
    drag.height = data.region->winy;
  }
  return true;
}

static bool knife_history_ready(bContext *C, const wmOperator &op, KnifeTool_OpData &data)
{
  const KnifePointDrag &drag = data.reposition;
  const ScrArea *area = CTX_wm_area(C);
  if (!drag.history_active || !drag.enabled || drag.original || drag.button ||
      data.step_edge || data.is_drag_hold || data.is_drag_undo || data.workspace_changed ||
      data.slice.active || data.slice.pending || data.slice.waiting_for_second ||
      data.cut_through || data.angle_snapping || data.axis_constrained ||
      hasNumInput(&data.num) || ED_numinput_is_editing_expression(data.num) ||
      !area || !area->runtime.tool || !STREQ(area->runtime.tool->idname, "builtin.knife") ||
      !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || !ED_view3d_axismeld_maya_panel(C) ||
      CTX_wm_region(C) != data.region || CTX_wm_view3d(C) != data.vc.v3d ||
      CTX_data_scene(C) != data.vc.scene || CTX_data_view_layer(C) != data.vc.view_layer ||
      CTX_data_edit_object(C) != data.vc.obedit || !op.type->modalkeymap)
  {
    return false;
  }
  const wmKeyMap *map = WM_keymap_active(CTX_wm_manager(C), op.type->modalkeymap);
  if (!map || (map->flag & KEYMAP_USER_MODIFIED)) {
    return false;
  }
  const bool empty = drag.anchors.is_empty();
  if (empty ? !(data.axismeld_restarting && data.mode == MODE_IDLE && data.no_cuts &&
                BLI_stack_is_empty(data.undostack) && !drag.redo.is_empty()) :
              !knife_points_editable(data))
  {
    return false;
  }
  const int index = empty ? drag.redo.last().point.ob_index : drag.anchors.first().ob_index;
  return index >= 0 && index < data.objects.size() && knife_points_same_view(data) &&
         BKE_editmesh_bmesh_get(data.objects[index]) == data.objects_info[index].bm &&
         knife_isolation_current(C, data, true);
}

/* Replay only original mesh anchors. A failed candidate, including a mismatch in the
 * number of automatic intersections, must never replace even a prefix of the stroke. */
static bool knife_history_rebuild(KnifeTool_OpData &data, const KnifePointEdit &edit)
{
  KnifePointDrag &drag = data.reposition;
  const int count = int(drag.anchors.size());
  const bool append = edit.index < 0;
  if (edit.count != count || edit.index >= count ||
      (count && edit.point.ob_index != drag.anchors.first().ob_index))
  {
    return false;
  }
  const KnifeMode mode = data.mode;
  KnifeStroke saved{};
  std::swap(saved, static_cast<KnifeStroke &>(data));
  knife_stroke_init(&data);
  data.mode = MODE_IDLE;
  const int size = count + int(append);
  for (int i = 0; i < size; i++) {
    KnifeAnchor point = (i == count || i == edit.index) ? edit.point :
                        (!append && i == edit.index + 1) ? edit.next :
                                                          drag.anchors[i];
    if (!knife_point_append(data, point, true)) {
      std::swap(saved, static_cast<KnifeStroke &>(data));
      knife_stroke_free(&saved);
      data.mode = mode;
      return false;
    }
  }
  knife_stroke_free(&saved);
  if (append) {
    drag.anchors.append(edit.point);
  }
  else {
    drag.anchors[edit.index] = edit.point;
    if (edit.index + 1 < count) {
      drag.anchors[edit.index + 1] = edit.next;
    }
  }
  drag.hover = -1;
  data.no_cuts = false;
  data.axismeld_restarting = false;
  data.axismeld_snap_first = false;
  return true;
}

static void knife_history_replay(bContext *C,
                                 wmOperator *op,
                                 KnifeTool_OpData &data,
                                 const bool redo,
                                 const float2 &mouse)
{
  KnifePointDrag &drag = data.reposition;
  Vector<KnifePointEdit> &from = redo ? drag.redo : drag.moves;
  const KnifePointEdit &edit = from.last();
  const bool move = edit.index >= 0;
  if (edit.count != drag.anchors.size() || edit.index >= drag.anchors.size()) {
    return;
  }
  KnifePointEdit inverse{};
  if (move) {
    inverse = knife_point_move(drag, edit.index);
  }
  knife_recalc_ortho(&data);
  if (!knife_history_rebuild(data, edit)) {
    BKE_report(op->reports, RPT_WARNING, "Could not restore this cut point");
    return;
  }
  from.remove_last();
  if (move) {
    (redo ? drag.moves : drag.redo).append(inverse);
  }
  knife_update_active(&data, mouse);
  knife_update_header(C, op, &data);
  ED_region_tag_redraw(data.region);
}

static bool knife_point_update(KnifeTool_OpData &data, const float2 &mval)
{
  KnifePointDrag &drag = data.reposition;
  drag.extra_hits.clear();
  knife_recalc_ortho(&data);
  knife_update_active(&data, mval);
  const std::optional<KnifeAnchor> point = knife_anchor(data);
  if (!point || point->ob_index != drag.anchors[drag.index].ob_index ||
      (drag.index > 0 && !knife_point_segment_valid(data)))
  {
    return false;
  }

  /* Reject dragging a point across another span of the same visible stroke. */
  float2 from;
  knife_project_v2(&data, drag.anchors[drag.index].cage, from);
  for (int i = 1; i < drag.anchors.size(); i++) {
    if (i == drag.index || i - 1 == drag.index) {
      continue;
    }
    float2 a, b, hit;
    knife_project_v2(&data, drag.anchors[i - 1].cage, a);
    knife_project_v2(&data, drag.anchors[i].cage, b);
    if (isect_seg_seg_v2_point_ex(from, data.curr.mval, a, b, 0.0f, hit) == 1) {
      return false;
    }
  }

  if (drag.index + 1 == drag.anchors.size()) {
    return true;
  }
  /* The native feedback already draws the incoming span. Compute the other side
   * with the same view ray and occlusion rules without committing a segment. */
  KnifePosData next;
  if (!knife_point_resolve(data, drag.anchors[drag.index + 1], next)) {
    return false;
  }
  const KnifePosData saved_prev = data.prev;
  Vector<KnifeLineHit> incoming = std::move(data.linehits);
  const bool snap = data.snap_midpoints;
  data.prev = data.curr;
  data.curr = next;
  data.snap_midpoints = drag.anchors[drag.index + 1].midpoint;
  knife_find_line_hits(&data);
  const bool valid = knife_point_segment_valid(data);
  if (valid) {
    for (const KnifeLineHit &hit : data.linehits) {
      drag.extra_hits.append(float3(hit.cagehit));
    }
  }
  data.snap_midpoints = snap;
  data.curr = data.prev;
  data.prev = saved_prev;
  data.linehits = std::move(incoming);
  return valid;
}

static bool knife_point_event(KnifeTool_OpData &data,
                              const wmEvent &event,
                              const int action,
                              const float2 &mval)
{
  KnifePointDrag &drag = data.reposition;
  if (!drag.enabled) {
    return false;
  }
  const bool left = action == KNF_MODAL_ADD_CUT && event.prev_type == LEFTMOUSE;
  const bool middle = event.type == MIDDLEMOUSE && action == -1;
  const bool motion = ISMOUSE_MOTION(event.type);
  const bool inside = BLI_rcti_isect_pt_v(&data.region->winrct, event.xy);
  if (!drag.button) {
    if (motion) {
      drag.hover = inside && !data.is_drag_hold ? knife_point_near(data, mval) : -1;
      return false;
    }
    if (event.modifier || event.keymodifier != EVENT_NONE || !inside ||
        (data.point_snap_enabled && data.point_snap_keys.size) ||
        !((middle && event.val == KM_PRESS) || (left && event.prev_val == KM_PRESS)) ||
        !knife_points_editable(data))
    {
      return false;
    }
    const int near_point = knife_point_near(data, mval);
    if (left && near_point <= 0) {
      return false;
    }
    drag.index = middle && near_point != 0 ? int(drag.anchors.size()) - 1 : near_point;
    drag.hover = drag.index;
    drag.button = middle ? MIDDLEMOUSE : LEFTMOUSE;
    copy_v2_v2_int(drag.press_xy, event.xy);
    return true;
  }

  const bool release = drag.button == MIDDLEMOUSE ? middle && event.val == KM_RELEASE :
                                                   left && event.prev_val == KM_RELEASE;
  if (motion || release) {
    if (!drag.original && WM_event_drag_test(&event, drag.press_xy) && !knife_point_begin(data)) {
      knife_point_reset(data, false);
      return true;
    }
    if (drag.original) {
      drag.invalid = !inside || !knife_point_update(data, mval);
    }
    if (release) {
      const bool apply = drag.original && !drag.invalid && knife_point_accept(data);
      const bool click = !drag.original && left && drag.index + 1 < drag.anchors.size();
      knife_point_reset(data, apply);
      knife_update_active(&data, mval);
      if (click) {
        /* A deliberate click on an earlier point can still connect to it. */
        knife_add_cut(&data);
        data.is_drag_undo = false;
        drag.forget_history();
        drag.anchors.clear();
        knife_update_active(&data, mval);
      }
    }
    return true;
  }
  if (drag.original && ELEM(action,
                            KNF_MODAL_MIDPOINT_ON,
                            KNF_MODAL_MIDPOINT_OFF,
                            KNF_MODAL_IGNORE_SNAP_ON,
                            KNF_MODAL_IGNORE_SNAP_OFF))
  {
    if (ELEM(action, KNF_MODAL_MIDPOINT_ON, KNF_MODAL_MIDPOINT_OFF)) {
      data.snap_midpoints = action == KNF_MODAL_MIDPOINT_ON;
    }
    else {
      data.ignore_edge_snapping = data.ignore_vert_snapping = action == KNF_MODAL_IGNORE_SNAP_ON;
    }
    drag.invalid = !inside || !knife_point_update(data, mval);
    return true;
  }
  if (ELEM(action,
           KNF_MODAL_MIDPOINT_ON,
           KNF_MODAL_MIDPOINT_OFF,
           KNF_MODAL_IGNORE_SNAP_ON,
           KNF_MODAL_IGNORE_SNAP_OFF,
           KNF_MODAL_DUPLICATE_OBJECT))
  {
    return false;
  }
  if (action == KNF_MODAL_CONFIRM || action == KNF_MODAL_NEW_CUT) {
    /* A real tool handoff and Return use the last evaluated position. */
    const bool apply = drag.original && !drag.invalid && knife_point_accept(data);
    knife_point_reset(data, apply);
    return false;
  }
  if (action != -1 || event.type == WINDEACTIVATE) {
    knife_point_reset(data, false);
    return action == KNF_MODAL_UNDO || (action == KNF_MODAL_CANCEL && event.prev_type == EVT_ESCKEY);
  }
  return true;
}

static bool knife_slice_snap(KnifeTool_OpData &data, const float2 &mouse, float2 &r_screen)
{
  using ed::transform::AxisMeldSnapKey;
  const AxisMeldSnapKey key = data.slice.snap_keys.active();
  const auto clip = eV3DProjTest(V3D_PROJ_TEST_CLIP_NEAR | V3D_PROJ_TEST_CLIP_FAR |
                                 V3D_PROJ_TEST_CLIP_WIN);
  if (key == AxisMeldSnapKey::Grid) {
    return knife_grid_screen(data, mouse, r_screen);
  }
  if (key != AxisMeldSnapKey::Vertex) {
    return false;
  }

  /* Use the same boundary probes as ordinary Knife. A through-slice must not allow a
   * control point to pick through an occluder. Never retain a temporary hit as an end. */
  const KnifePosData saved = data.curr;
  const bool through = data.cut_through;
  data.cut_through = false;
  float3 origin, direction;
  ED_view3d_win_to_ray_clipped(
      data.vc.depsgraph, data.region, data.vc.v3d, mouse, origin, direction, false);
  knife_snap_curr(&data, mouse, origin, direction, nullptr, nullptr);
  KnifeVert *vert = data.curr.vert;
  const bool hit = vert && vert->v && !BM_elem_flag_test(vert->v, BM_ELEM_HIDDEN) &&
                   ED_view3d_project_float_global(data.region, vert->cageco, r_screen, clip) ==
                       V3D_PROJ_RET_OK &&
                   point_is_visible(
                       &data, vert->cageco, r_screen, reinterpret_cast<BMElem *>(vert->v));
  data.cut_through = through;
  data.curr = saved;
  return hit;
}

static bool knife_slice_snap_event(KnifeSlice &slice, const wmEvent &event)
{
  using ed::transform::AxisMeldSnapKey;
  const int type = event.type == EVT_MODAL_MAP ? event.prev_type : event.type;
  const int value = event.type == EVT_MODAL_MAP ? event.prev_val : event.val;
  const AxisMeldSnapKey key = type == EVT_XKEY ? AxisMeldSnapKey::Grid :
                              type == EVT_VKEY ? AxisMeldSnapKey::Vertex :
                                                 AxisMeldSnapKey::None;
  if (value == KM_RELEASE) {
    return slice.snap_keys.release(key);
  }
  return value == KM_PRESS && !event.modifier && !(event.flag & WM_EVENT_IS_REPEAT) &&
         slice.snap_keys.press(key);
}

static void knife_slice_update(KnifeTool_OpData &data)
{
  KnifeSlice &slice = data.slice;
  data.linehits.clear();
  slice.valid = false;
  slice.snapped = false;
  if (slice.button && slice.handle >= 0) {
    const float2 free_end = slice.original[slice.handle] + (slice.mouse - slice.press);
    float2 candidate;
    slice.snapped = knife_slice_snap(data, free_end, candidate);
    slice.ends[slice.handle] = slice.snapped ? candidate : free_end;
  }
  /* A common depth plane gives both handles stable, finite world positions. */
  const RegionView3D &view = *data.vc.rv3d;
  const float3 ref = float3(view.viewinv[3]) -
                     float3(view.viewinv[2]) * std::max(1.0f, data.vc.v3d->clip_start * 2.0f);
  auto project = [&](KnifePosData &point, const float2 &screen) {
    knife_pos_data_clear(&point);
    point.mval = screen;
    ED_view3d_win_to_3d(data.vc.v3d, data.region, ref, screen, point.cage);
  };
  project(data.prev, slice.ends[0]);
  project(data.curr, slice.ends[1]);
  if (math::length_squared(slice.ends[1] - slice.ends[0]) < 4.0f * UI_SCALE_FAC * UI_SCALE_FAC ||
      !is_finite_v3(data.prev.cage) || !is_finite_v3(data.curr.cage) ||
      !data.bvh.tree || BLI_bvhtree_get_len(data.bvh.tree) == 0)
  {
    return;
  }
  knife_find_line_hits(&data);
  slice.valid = data.linehits.size() >= 2;
}

/* An optional one-sided result is meaningful only for a through-plane in an
 * unambiguous edit cage. This walk runs on menu access and confirmation, never
 * on ordinary knife motion or draw. */
static bool knife_slice_output_allowed(const KnifeTool_OpData &data)
{
  const KnifeSlice &slice = data.slice;
  if (!slice.active || slice.quick || !slice.valid || !data.cut_through || slice.visible_only ||
      data.objects.size() != 1 || data.isolation.session || !data.vc.v3d || !data.vc.rv3d ||
      RV3D_CLIPPING_ENABLED(data.vc.v3d, data.vc.rv3d) || !knife_points_same_view(data))
  {
    return false;
  }
  Object *ob = data.objects[0];
  if (!ob || ob != data.vc.obedit || !ob->data || ob->type != OB_MESH ||
      ob->data->us != 1 || id_cast<Mesh *>(ob->data)->key || !ID_IS_EDITABLE(ob) ||
      !ID_IS_EDITABLE(ob->data) || ID_IS_OVERRIDE_LIBRARY(ob) || ID_IS_OVERRIDE_LIBRARY(ob->data))
  {
    return false;
  }
  for (const ModifierData &md : ob->modifiers) {
    if ((md.mode & eModifierMode_Realtime) && (md.mode & eModifierMode_Editmode)) {
      return false;
    }
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  if (!bm || (data.only_select && bm->totfacesel != bm->totface)) {
    return false;
  }
  float inverse[4][4];
  if (!invert_m4_m4(inverse, ob->object_to_world().ptr())) {
    return false;
  }
  BMIter iter;
  BMFace *face;
  BM_ITER_MESH (face, &iter, bm, BM_FACES_OF_MESH) {
    if (BM_elem_flag_test(face, BM_ELEM_HIDDEN)) {
      return false;
    }
  }
  return true;
}

/* Save the same plane as knife_find_line_hits before knife_add_cut advances
 * the previous endpoint. The normal points right along the drawn stroke. */
static void knife_slice_prepare_output(KnifeTool_OpData &data)
{
  KnifeSlice &slice = data.slice;
  slice.output_ready = false;
  if (!slice.result || !knife_slice_output_allowed(data)) {
    return;
  }
  slice.world_point = data.prev.cage;
  if (data.is_ortho) {
    cross_v3_v3v3(slice.world_normal, data.curr.cage - data.prev.cage, data.vc.rv3d->viewinv[2]);
  }
  else {
    const float3 eye = data.vc.rv3d->viewinv[3];
    cross_v3_v3v3(slice.world_normal, data.prev.cage - eye, data.curr.cage - eye);
  }
  if (slice.flip) {
    slice.world_normal = -slice.world_normal;
  }
  slice.output_ready = normalize_v3(slice.world_normal) > 0.0f &&
                       is_finite_v3(slice.world_normal) && is_finite_v3(slice.world_point) &&
                       is_finite_v3(slice.offset);
}

/* Use the actual hit, not a screen-space bound. A point just outside the mesh
 * can still snap to its silhouette and belongs to an ordinary knife stroke. */
static void knife_slice_arm_start(KnifeTool_OpData &data,
                                  const float2 &mouse,
                                  const wmEvent &event)
{
  if (data.reposition.enabled && !data.angle_snapping && !data.axis_constrained &&
      !data.prev.vert && !data.prev.edge && !data.prev.bmface && data.prev.is_space())
  {
    data.slice.pending = true;
    data.slice.press = mouse;
    copy_v2_v2_int(data.slice.press_xy, event.xy);
  }
}

static void knife_slice_begin(KnifeTool_OpData &data,
                              const float2 &start,
                              const float2 &end,
                              const bool quick)
{
  KnifeSlice &slice = data.slice;
  slice.pending = slice.waiting_for_second = false;
  if (data.point_snap_enabled) {
    slice.snap_keys = data.point_snap_keys;
    data.point_snap_keys = {};
    data.point_snap_enabled = false;
    data.point_tap = EVENT_NONE;
  }
  slice.active = true;
  slice.quick = quick;
  slice.button = quick ? MIDDLEMOUSE : LEFTMOUSE;
  slice.handle = 1;
  slice.ends[0] = slice.original[0] = start;
  slice.ends[1] = slice.original[1] = end;
  slice.mouse = slice.press = end;

  data.reposition.forget_history();
  data.reposition.anchors.clear();
  data.reposition.hover = -1;
  data.is_drag_hold = data.is_drag_undo = false;
  data.snap_midpoints = false;
  data.ignore_vert_snapping = data.ignore_edge_snapping = false;
  data.cut_through = !slice.visible_only;
  data.angle_snapping = false;
  data.is_angle_snapping = false;
  data.axis_constrained = false;
  data.show_dist_angle = false;
  data.mode = MODE_DRAGGING;
  knife_recalc_ortho(&data);
  float2 snapped_start;
  if (knife_slice_snap(data, slice.ends[0], snapped_start)) {
    slice.ends[0] = slice.original[0] = snapped_start;
  }
  knife_slice_update(data);
}

/* While slicing use the native Knife confirm, duplicate and cancel actions. No graph
 * mutations until an actual commit. Return -1 for a consumed pointer or modifier event. */
static int knife_slice_action(KnifeTool_OpData &data,
                              const wmEvent &event,
                              const float2 &mval,
                              const int action)
{
  KnifeSlice &slice = data.slice;
  if (!knife_points_same_view(data) || event.type == WINDEACTIVATE ||
      ELEM(action, KNF_MODAL_CANCEL, KNF_MODAL_UNDO))
  {
    return KNF_MODAL_CANCEL;
  }
  if (action == KNF_MODAL_DUPLICATE_OBJECT) {
    return action;
  }
  if (knife_slice_snap_event(slice, event)) {
    if (slice.button && slice.handle >= 0) {
      knife_slice_update(data);
    }
    return -1;
  }
  if (action == KNF_MODAL_CONFIRM || action == KNF_MODAL_NEW_CUT) {
    return slice.valid ? KNF_MODAL_CONFIRM : KNF_MODAL_CANCEL;
  }
  const bool left = action == KNF_MODAL_ADD_CUT && event.prev_type == LEFTMOUSE;
  const bool middle = event.type == MIDDLEMOUSE;
  const bool inside = BLI_rcti_isect_pt_v(&data.region->winrct, event.xy);
  if (!slice.button) {
    if (!event.modifier && ELEM(event.keymodifier, EVENT_NONE, EVT_XKEY, EVT_VKEY) && inside &&
        ((left && event.prev_val == KM_PRESS) || (middle && event.val == KM_PRESS)))
    {
      const float a = math::length_squared(mval - slice.ends[0]);
      const float b = math::length_squared(mval - slice.ends[1]);
      if (left && std::min(a, b) > 64.0f * UI_SCALE_FAC * UI_SCALE_FAC) {
        return -1;
      }
      slice.mouse = slice.press = mval;
      slice.original[0] = slice.ends[0];
      slice.original[1] = slice.ends[1];
      slice.button = left ? LEFTMOUSE : MIDDLEMOUSE;
      slice.handle = left ? (a < b ? 0 : 1) : -1;
      if (left) {
        knife_slice_update(data);
      }
    }
    return -1;
  }

  const bool release = slice.button == LEFTMOUSE ? (left && event.prev_val == KM_RELEASE) :
                                                  (middle && event.val == KM_RELEASE);
  if (!ISMOUSE_MOTION(event.type) && !release) {
    return -1;
  }
  if (inside) {
    slice.mouse = mval;
    if (slice.handle == -1) {
      for (int i = 0; i < 2; i++) {
        slice.ends[i] = slice.original[i] + (mval - slice.press);
      }
    }
    knife_slice_update(data);
  }
  if (!release) {
    return -1;
  }
  slice.button = 0;
  if (slice.quick) {
    return inside && slice.valid ? KNF_MODAL_CONFIRM : KNF_MODAL_CANCEL;
  }
  if (!inside) {
    slice.ends[0] = slice.original[0];
    slice.ends[1] = slice.original[1];
    knife_slice_update(data);
  }
  return -1;
}

/* In Maya's modifier layout the two physical keys are a single state. Derive it
 * from the live event so either release order and a return from a menu agree. */
static void knife_maya_modifiers(KnifeTool_OpData &data, const wmEvent &event)
{
  const int type = event.type == EVT_MODAL_MAP ? event.prev_type : event.type;
  const int value = event.type == EVT_MODAL_MAP ? event.prev_val : event.val;
  const bool shift = ELEM(type, EVT_LEFTSHIFTKEY, EVT_RIGHTSHIFTKEY) ? value == KM_PRESS :
                                                                     (event.modifier & KM_SHIFT);
  const bool ctrl = ELEM(type, EVT_LEFTCTRLKEY, EVT_RIGHTCTRLKEY) ? value == KM_PRESS :
                                                                  (event.modifier & KM_CTRL);
  data.snap_midpoints = shift && !ctrl;
  data.ignore_vert_snapping = ctrl && !shift;
  data.ignore_edge_snapping = data.ignore_vert_snapping || data.is_drag_hold;
  data.axismeld_perpendicular = ctrl && shift && !data.reposition.button;
}

static bool knife_step_drag_update(KnifeTool_OpData &data, const float2 &mouse)
{
  KnifeEdge *edge = data.step_edge;
  float3 origin, direction, cage;
  float2 screen;
  ED_view3d_win_to_ray_clipped(
      data.vc.depsgraph, data.region, data.vc.v3d, mouse, origin, direction, false);
  closest_ray_to_segment_v3(origin, direction, edge->v1->cageco, edge->v2->cageco, cage);
  if (!knife_axismeld_edge_step(&data, edge, cage, screen)) {
    return false;
  }
  knife_pos_data_clear(&data.curr);
  data.curr.edge = edge;
  data.curr.ob_index = edge->v1->ob_index;
  data.curr.cage = cage;
  data.curr.mval = screen;
  knife_step_marks(data, true);
  knife_find_line_hits(&data);
  return true;
}

static bool knife_maya_input(bContext *C,
                             wmOperator *op,
                             KnifeTool_OpData &data,
                             const wmEvent &event,
                             const float2 &mouse,
                             const int action)
{
  if (!data.axismeld_maya_modifiers || data.slice.active) {
    return false;
  }
  const bool left = action == KNF_MODAL_ADD_CUT && event.prev_type == LEFTMOUSE;
  const bool motion = ISMOUSE_MOTION(event.type);
  const bool modifier = ELEM(event.type == EVT_MODAL_MAP ? event.prev_type : event.type,
                             EVT_LEFTCTRLKEY,
                             EVT_RIGHTCTRLKEY,
                             EVT_LEFTSHIFTKEY,
                             EVT_RIGHTSHIFTKEY);
  if (data.step_edge) {
    const bool release = left && event.prev_val == KM_RELEASE;
    const bool cancelled = event.type == WINDEACTIVATE ||
                           ELEM(action, KNF_MODAL_CANCEL, KNF_MODAL_UNDO);
    if (!motion && !release && !cancelled) {
      return action != KNF_MODAL_DUPLICATE_OBJECT;
    }
    const bool hit = !cancelled && BLI_rcti_isect_pt_v(&data.region->winrct, event.xy) &&
                     knife_step_drag_update(data, mouse);
    if (release || cancelled) {
      data.step_edge = nullptr;
      if (hit && data.linehits.size() >= 2) {
        knife_add_cut(&data);
        data.is_drag_undo = false;
        knife_point_record(data, false);
      }
      knife_maya_modifiers(data, event);
      knife_update_active(&data, mouse);
      knife_update_header(C, op, &data);
    }
    ED_region_tag_redraw(data.region);
    return true;
  }
  if (modifier || motion || left) {
    knife_maya_modifiers(data, event);
  }
  if (modifier) {
    if (data.reposition.original) {
      data.reposition.invalid = !knife_point_update(data, mouse);
    }
    else {
      knifetool_update_mval(&data, mouse);
    }
    knife_update_header(C, op, &data);
    ED_region_tag_redraw(data.region);
    return true;
  }
  if (left && event.prev_val == KM_PRESS && event.modifier == KM_SHIFT &&
      (!event.keymodifier ||
       (data.point_snap_enabled && data.point_snap_keys.held(knife_point_key(event.keymodifier)))) &&
      data.mode == MODE_DRAGGING && !data.reposition.button && !data.is_drag_hold &&
      !data.angle_snapping && !data.axis_constrained)
  {
    knife_update_active(&data, mouse);
    if (data.curr.edge && !data.curr.vert && data.curr.edge != data.prev.edge) {
      /* Keep the edge fixed while dragging across its divisions. Only release
       * creates the native undo frame and splits the knife graph. */
      data.step_edge = data.curr.edge;
      ED_region_tag_redraw(data.region);
      return true;
    }
  }
  return false;
}

/* Track interruptions before the numeric input, navigation and tool handoff paths
 * can return early. Only one completely independent key can ever be a tap. */
static void knife_point_snap_interrupt(KnifeTool_OpData &data, const wmEvent &event)
{
  if (event.type == WINDEACTIVATE) {
    data.point_snap_keys.size = 0;
    data.point_tap = EVENT_NONE;
    return;
  }
  if (data.point_tap == EVENT_NONE || ISTIMER(event.type)) {
    return;
  }
  const int type = event.type == EVT_MODAL_MAP ? event.prev_type : event.type;
  const bool own = type == data.point_tap;
  if (event.modifier || (ISMOUSE_MOTION(type) && WM_event_drag_test(&event, data.point_press)) ||
      (!own && (event.type == EVT_MODAL_MAP || ISKEYBOARD_OR_BUTTON(type) ||
                ISMOUSE_WHEEL(type) || ISMOUSE_GESTURE(type) || ISNDOF(type))))
  {
    data.point_tap = EVENT_NONE;
  }
}

static bool knife_point_snap_event(bContext *C,
                                   wmOperator *op,
                                   KnifeTool_OpData &data,
                                   const wmEvent &event,
                                   const float2 &mouse,
                                   int &action)
{
  using ed::transform::AxisMeldSnapKey;
  const int type = event.type == EVT_MODAL_MAP ? event.prev_type : event.type;
  const int value = event.type == EVT_MODAL_MAP ? event.prev_val : event.val;
  const AxisMeldSnapKey key = knife_point_key(type);
  if (key == AxisMeldSnapKey::None || !ELEM(value, KM_PRESS, KM_RELEASE)) {
    return false;
  }
  auto &keys = data.point_snap_keys;
  const int original = type == EVT_XKEY ? KNF_MODAL_X_AXIS : KNF_MODAL_DEPTH_TEST_TOGGLE;
  const wmKeyMap *map = WM_keymap_active(CTX_wm_manager(C), op->type->modalkeymap);
  const bool mapped = knife_point_snap_binding(map, type);
  const bool ordinary = !data.step_edge && !data.reposition.button &&
                        !hasNumInput(&data.num) && !ED_numinput_is_editing_expression(data.num);
  const bool inside = CTX_wm_area(C) &&
                      BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, event.xy) == data.region;
  if (value == KM_PRESS) {
    if (!ordinary || !inside || !mapped || action != original || event.modifier ||
        (event.keymodifier && !keys.held(knife_point_key(event.keymodifier))))
    {
      return false;
    }
    if ((event.flag & WM_EVENT_IS_REPEAT) || keys.held(key)) {
      return keys.held(key);
    }
    if (!keys.size && !data.is_drag_hold) {
      data.point_tap = type;
      data.point_time = BLI_time_now_seconds();
      copy_v2_v2_int(data.point_press, event.xy);
    }
    keys.press(key);
  }
  else {
    if (!keys.release(key)) {
      return false;
    }
    const bool tap = data.point_tap == type && !event.modifier && !keys.size &&
                     !data.is_drag_hold && ordinary && inside &&
                     !WM_event_drag_test(&event, data.point_press) &&
                     (BLI_time_now_seconds() - data.point_time) * 1000 <= U.dbl_click_time;
    data.point_tap = EVENT_NONE;
    if (action != -1 || !mapped) {
      /* A live replacement binding owns its own release. */
      return false;
    }
    if (tap) {
      action = original;
    }
  }
  /* Unlike a synthetic MOUSEMOVE, this cannot add a freehand cut. */
  if (inside && ordinary && (value == KM_PRESS || action != KNF_MODAL_X_AXIS)) {
    knifetool_update_mval(&data, mouse);
  }
  knife_update_header(C, op, &data);
  ED_region_tag_redraw(data.region);
  return value == KM_PRESS || action == -1;
}

static wmOperatorStatus knifetool_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  KnifeTool_OpData *kcd = static_cast<KnifeTool_OpData *>(op->customdata);
  if (!knife_isolation_current(C, *kcd, false)) {
    return knife_cancel_changed_isolation(C, op);
  }
  if (kcd->workspace_changed) {
    knife_workspace_refresh(C, op);
  }
  bool do_refresh = false;

  Object *ob = (kcd->curr.ob_index != -1) ? kcd->objects[kcd->curr.ob_index] : kcd->vc.obedit;
  if (!ob || ob->type != OB_MESH) {
    knifetool_exit(op);
    ED_workspace_status_text(C, nullptr);
    return OPERATOR_FINISHED;
  }

  kcd->region = kcd->vc.region;

  ED_view3d_init_mats_rv3d(ob, kcd->vc.rv3d); /* Needed to initialize clipping. */

  if (kcd->mode == MODE_PANNING) {
    kcd->mode = KnifeMode(kcd->prevmode);
  }

  bool handled = false;
  float snapping_increment_temp;
  const float2 mval = {float(event->mval[0]), float(event->mval[1])};

  if (kcd->point_snap_enabled && !kcd->slice.active && kcd->point_snap_keys.size) {
    knife_point_snap_interrupt(*kcd, *event);
  }

  /* Keep ordinary point snapping and its finite hit list up to the second press.
   * A loose first point alone never makes a plane or commits an edit. */
  bool second_press = false;
  if (kcd->slice.waiting_for_second) {
    const bool same = knife_points_same_view(*kcd) && kcd->mode == MODE_DRAGGING &&
                      !kcd->is_drag_hold && !kcd->angle_snapping && !kcd->axis_constrained &&
                      !event->modifier && !event->keymodifier && BLI_stack_is_empty(kcd->undostack);
    second_press = same && event->type == EVT_MODAL_MAP && event->val == KNF_MODAL_ADD_CUT &&
                   event->prev_type == LEFTMOUSE && event->prev_val == KM_PRESS &&
                   CTX_wm_area(C) &&
                   BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, event->xy) == kcd->region;
    if (!same || event->type == EVT_MODAL_MAP || event->type == WINDEACTIVATE ||
        ISMOUSE_WHEEL(event->type) || (ISKEYBOARD_OR_BUTTON(event->type) && event->val == KM_PRESS))
    {
      kcd->slice.waiting_for_second = false;
      knife_update_header(C, op, kcd);
    }
  }
  if (kcd->slice.pending) {
    if (ISMOUSE_MOTION(event->type) && !event->modifier && knife_points_same_view(*kcd)) {
      if (!WM_event_drag_test(event, kcd->slice.press_xy)) {
        return OPERATOR_RUNNING_MODAL;
      }
      knife_slice_begin(*kcd, kcd->slice.press, mval, false);
      ED_region_tag_redraw(kcd->region);
      knife_update_header(C, op, kcd);
      return OPERATOR_RUNNING_MODAL;
    }
    if (event->type == EVT_MODAL_MAP && event->val == KNF_MODAL_ADD_CUT &&
        event->prev_type == LEFTMOUSE && event->prev_val == KM_RELEASE && !event->modifier &&
        !event->keymodifier && knife_points_same_view(*kcd) &&
        !WM_event_drag_test(event, kcd->slice.press_xy) &&
        BLI_rcti_isect_pt_v(&kcd->region->winrct, event->xy) &&
        RNA_boolean_get(op->ptr, "axismeld_slice_clicks"))
    {
      kcd->slice.waiting_for_second = true;
      knife_update_header(C, op, kcd);
    }
    if (!ISTIMER(event->type)) {
      kcd->slice.pending = false;
    }
  }

  if (kcd->angle_snapping) {
    if (kcd->num.str_cur >= 3 ||
        kcd->angle_snapping_increment > KNIFE_MAX_ANGLE_SNAPPING_INCREMENT / 10)
    {
      knife_reset_snap_angle_input(kcd);
    }
    knife_update_header(C, op, kcd); /* Update the angle multiple. */
    /* Modal numinput active, try to handle numeric inputs first... */
    if (event->val == KM_PRESS && hasNumInput(&kcd->num) && handleNumInput(C, &kcd->num, event)) {
      handled = true;
      applyNumInput(&kcd->num, &snapping_increment_temp);
      /* Restrict number key input to 0 - 180 degree range. */
      if (snapping_increment_temp > KNIFE_MIN_ANGLE_SNAPPING_INCREMENT &&
          snapping_increment_temp <= KNIFE_MAX_ANGLE_SNAPPING_INCREMENT)
      {
        kcd->angle_snapping_increment = snapping_increment_temp;
      }
      knife_update_active(kcd, mval);
      knife_update_header(C, op, kcd);
      ED_region_tag_redraw(kcd->region);
      return OPERATOR_RUNNING_MODAL;
    }
  }

  /* Handle modal keymap. */
  int action = event->type == EVT_MODAL_MAP ? int(event->val) :
                                              knife_axismeld_step_transition(C, op, *kcd, *event);
  /* Never shadow an actual Knife action (including Z axis, undo and handoff).
   * A mapped REDO alone is not evidence that the shortcut still belongs to redo. */
  if ((action == KNF_MODAL_REDO ||
       (action == -1 && ELEM(event->type, EVT_ZKEY, EVT_YKEY))) &&
      kcd->axismeld_can_restart && !kcd->reposition.redo.is_empty() &&
      !hasNumInput(&kcd->num) && !ED_numinput_is_editing_expression(kcd->num) &&
      knife_point_redo_event(C, *event) && knife_history_ready(C, *op, *kcd))
  {
    knife_history_replay(C, op, *kcd, true, mval);
    return OPERATOR_RUNNING_MODAL;
  }
  if (action == KNF_MODAL_REDO) {
    /* A stale modal alias must not fall through to a scene edit or end a drag. */
    return OPERATOR_RUNNING_MODAL;
  }
  if (action == KNF_MODAL_UNDO && kcd->axismeld_can_restart &&
      (event->flag & WM_EVENT_IS_REPEAT))
  {
    return OPERATOR_RUNNING_MODAL;
  }
  if (kcd->slice.active) {
    const auto snap_key = kcd->slice.snap_keys.active();
    const int button = kcd->slice.button;
    action = knife_slice_action(*kcd, *event, mval, action);
    if (action == -1) {
      if (snap_key != kcd->slice.snap_keys.active()) {
        knife_update_header(C, op, kcd);
      }
      if (snap_key != kcd->slice.snap_keys.active() || button != kcd->slice.button ||
          (button && ISMOUSE_MOTION(event->type)))
      {
        ED_region_tag_redraw(kcd->region);
      }
      return OPERATOR_RUNNING_MODAL;
    }
    if (action == KNF_MODAL_CONFIRM) {
      if (!knife_isolation_current(C, *kcd, true)) {
        return knife_cancel_changed_isolation(C, op);
      }
      knife_slice_prepare_output(*kcd);
      knife_add_cut(kcd);
    }
  }

  if (kcd->point_snap_enabled && !kcd->slice.active &&
      knife_point_snap_event(C, op, *kcd, *event, mval, action))
  {
    return OPERATOR_RUNNING_MODAL;
  }

  if (kcd->axismeld_restarting && (event->modifier & KM_CTRL)) {
    const int button = event->type == EVT_MODAL_MAP ? event->prev_type : event->type;
    const int value = event->type == EVT_MODAL_MAP ? event->prev_val : event->val;
    if (value == KM_PRESS && ELEM(button, LEFTMOUSE, MIDDLEMOUSE) &&
        knife_restart_loop(C, *kcd, *event, button) && CTX_wm_area(C) &&
        BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, event->xy) == kcd->region &&
        !knife_has_cut_segment(kcd))
    {
      /* The WM restores the original mouse event before evaluating the tool keymap.
       * Do not reuse temporary vertices invalidated by Knife undo for the next loop. */
      ED_region_tag_redraw(kcd->region);
      return knife_discard_stroke(C, op) | OPERATOR_PASS_THROUGH;
    }
  }

  if (knife_maya_input(C, op, *kcd, *event, mval, action)) {
    return OPERATOR_RUNNING_MODAL;
  }

  /* Numeric input and any explicit modal binding take priority. Use the original
   * Knife undo frame: all automatic intersections of a click belong together. */
  const bool back_point = action == -1 && kcd->reposition.enabled &&
                          ELEM(event->type, EVT_BACKSPACEKEY, EVT_DELKEY) &&
                          event->val == KM_PRESS && !event->modifier &&
                          event->keymodifier == EVENT_NONE && !hasNumInput(&kcd->num) &&
                          !ED_numinput_is_editing_expression(kcd->num);
  if (back_point) {
    if ((event->flag & WM_EVENT_IS_REPEAT) || kcd->is_drag_hold ||
        (kcd->mode != MODE_DRAGGING && !kcd->reposition.button))
    {
      return OPERATOR_RUNNING_MODAL;
    }
    action = KNF_MODAL_UNDO;
  }
  if (knife_point_event(*kcd, *event, action, mval)) {
    ED_region_tag_redraw(kcd->region);
    return OPERATOR_RUNNING_MODAL;
  }
  if (action != -1) {
    /* A snapped start point populates the vertex cache without cutting the mesh.
     * Manual confirmation and a tool switch must leave the same undo history. */
    if (STREQ(U.keyconfigstr, "AxisMeld_Maya_2026")) {
      /* RMB ends the current operation, leaving the persistent knife tool active.
       * Keep other bindings of NEW_CUT available for separate segments. */
      if (action == KNF_MODAL_NEW_CUT && event->prev_type == RIGHTMOUSE &&
          !event->modifier && knife_has_cut_segment(kcd))
      {
        action = KNF_MODAL_CONFIRM;
      }
      if (action == KNF_MODAL_CONFIRM && !knife_has_cut_segment(kcd)) {
        action = KNF_MODAL_CANCEL;
      }
    }
    switch (action) {
      case KNF_MODAL_DUPLICATE_OBJECT: {
        if (!knife_isolation_current(C, *kcd, true)) {
          return knife_cancel_changed_isolation(C, op);
        }
        /* The preview lives in Knife's own pools. Duplicate only the committed edit mesh.
         * WM's nested operator depth keeps all copies in this stroke's single undo step. */
        static constexpr char duplicate[] = "OBJECT_OT_axismeld_duplicate_from_edit";
        const wmOperatorStatus result = WM_operator_name_call(
            C, duplicate, wm::OpCallContext::ExecDefault, nullptr, nullptr);
        if (result & OPERATOR_FINISHED) {
          kcd->copied_while_cutting = true;
          WM_modal_tool_retained_undo_set(C, op, duplicate);
          ED_region_tag_redraw(kcd->region);
        }
        return OPERATOR_RUNNING_MODAL;
      }
      case KNF_MODAL_CANCEL:
        ED_region_tag_redraw(kcd->region);
        return knife_discard_stroke(C, op);
      case KNF_MODAL_CONFIRM: {
        if (!knife_isolation_current(C, *kcd, true)) {
          return knife_cancel_changed_isolation(C, op);
        }
        const bool changed = (kcd->totkvert != 0) || kcd->copied_while_cutting;
        /* finish */
        ED_region_tag_redraw(kcd->region);

        if (kcd->copied_while_cutting) {
          WM_modal_tool_retained_undo_set(C, op, nullptr);
        }
        if (kcd->slice.active && !kcd->copied_while_cutting) {
          /* An untouched edit object must not lose its selection or have UV sync cleared. */
          Set<int> touched;
          BLI_mempool_iter iter;
          BLI_mempool_iternew(kcd->kedges, &iter);
          while (const auto *edge = static_cast<KnifeEdge *>(BLI_mempool_iterstep(&iter))) {
            if (edge->is_cut && !edge->is_invalid && edge->basef) {
              touched.add(edge->v1->ob_index);
            }
          }
          for (const int i : touched) {
            knifetool_finish_single_pre(kcd, i);
          }
          for (const int i : touched) {
            knifetool_finish_single_post(kcd, kcd->objects[i]);
          }
        }
        else {
          knifetool_finish(op);
        }
        if (kcd->slice.active && kcd->slice.result && !kcd->slice.output_done) {
          BKE_report(op->reports, RPT_WARNING, "Could not separate the marked side. Kept the ordinary cut");
        }
        knifetool_exit(op);
        ED_workspace_status_text(C, nullptr);

        /* Cancel to prevent undo push for empty cuts. */
        if (!changed) {
          return OPERATOR_CANCELLED;
        }
        return OPERATOR_FINISHED;
      }
      case KNF_MODAL_UNDO: {
        KnifePointDrag &drag = kcd->reposition;
        const bool tracked = !drag.anchors.is_empty() && knife_history_ready(C, *op, *kcd);
        if (!tracked) {
          drag.forget_history();
        }
        else {
          const int count = int(drag.anchors.size());
          if (!drag.moves.is_empty() && drag.moves.last().count == count) {
            if (!back_point) {
              knife_history_replay(C, op, *kcd, false, mval);
              return OPERATOR_RUNNING_MODAL;
            }
            /* Explicit point removal skips adjustments. Older move deltas may now
             * refer to a different prefix, but the removed endpoint is still exact. */
            drag.moves.clear();
          }
          drag.redo.append(KnifePointEdit{count - 1, -1, drag.anchors.last(), {}});
        }
        if (BLI_stack_is_empty(kcd->undostack)) {
          ED_region_tag_redraw(kcd->region);
          if (back_point || tracked) {
            kcd->mode = MODE_IDLE;
            kcd->no_cuts = true;
            kcd->undo = nullptr;
            kcd->is_drag_undo = false;
            kcd->reposition.anchors.clear();
            kcd->reposition.hover = -1;
            kcd->mdata.is_stored = false;
            kcd->snap_ref_edge = nullptr;
            kcd->snap_edge = kcd->snap_ref_edges_count = 0;
            knife_finish_cut(kcd);
            knife_pos_data_clear(&kcd->init);
            knife_pos_data_clear(&kcd->prev);
            if (kcd->axismeld_can_restart) {
              kcd->axismeld_restarting = true;
              kcd->axismeld_snap_first = RNA_boolean_get(op->ptr, "axismeld_snap_first");
            }
            knife_update_active(kcd, mval);
            knife_update_header(C, op, kcd);
            return OPERATOR_RUNNING_MODAL;
          }
          return knife_discard_stroke(C, op);
        }
        if (!kcd->reposition.anchors.is_empty()) {
          kcd->reposition.anchors.remove_last();
          kcd->reposition.hover = -1;
        }
        knifetool_undo(kcd);
        if (kcd->reposition.enabled) {
          kcd->is_drag_undo = false;
          kcd->undo = nullptr;
        }
        knife_update_active(kcd, mval);
        ED_region_tag_redraw(kcd->region);
        handled = true;
        break;
      }
      case KNF_MODAL_MIDPOINT_ON:
        kcd->snap_midpoints = true;

        knife_recalc_ortho(kcd);
        knife_update_active(kcd, mval);
        do_refresh = true;
        handled = true;
        break;
      case KNF_MODAL_MIDPOINT_OFF:
        kcd->snap_midpoints = false;

        knife_recalc_ortho(kcd);
        knife_update_active(kcd, mval);
        do_refresh = true;
        handled = true;
        break;
      case KNF_MODAL_IGNORE_SNAP_ON:
        kcd->ignore_vert_snapping = kcd->ignore_edge_snapping = true;
        if (kcd->axismeld_snap_divisions) {
          knifetool_update_mval(kcd, mval);
        }
        do_refresh = true;
        handled = true;
        break;
      case KNF_MODAL_IGNORE_SNAP_OFF:
        kcd->ignore_vert_snapping = kcd->ignore_edge_snapping = false;
        if (kcd->axismeld_snap_divisions) {
          kcd->ignore_edge_snapping = kcd->is_drag_hold;
          knifetool_update_mval(kcd, mval);
        }
        do_refresh = true;
        handled = true;
        break;
      case KNF_MODAL_ANGLE_SNAP_TOGGLE:
        if (kcd->angle_snapping_mode != KNF_CONSTRAIN_ANGLE_MODE_RELATIVE) {
          kcd->angle_snapping_mode++;
          kcd->snap_ref_edges_count = 0;
          kcd->snap_edge = 0;
        }
        else {
          kcd->angle_snapping_mode = KNF_CONSTRAIN_ANGLE_MODE_NONE;
        }
        kcd->angle_snapping = (kcd->angle_snapping_mode != KNF_CONSTRAIN_ANGLE_MODE_NONE);
        kcd->angle_snapping_increment = RAD2DEGF(
            RNA_float_get(op->ptr, "angle_snapping_increment"));
        knifetool_disable_orientation_locking(kcd);
        knife_reset_snap_angle_input(kcd);
        knife_update_active(kcd, mval);
        do_refresh = true;
        handled = true;
        break;
      case KNF_MODAL_CYCLE_ANGLE_SNAP_EDGE:
        if (kcd->angle_snapping && kcd->angle_snapping_mode == KNF_CONSTRAIN_ANGLE_MODE_RELATIVE) {
          if (kcd->snap_ref_edges_count) {
            kcd->snap_edge++;
            kcd->snap_edge %= kcd->snap_ref_edges_count;
            if (kcd->axismeld_snap_divisions && kcd->mode == MODE_DRAGGING) {
              /* A click without further mouse movement consumes these same line hits. */
              knife_update_active(kcd, mval);
            }
            else {
              knife_snap_update_from_mval(kcd, kcd->curr.mval);
            }
            do_refresh = true;
            handled = true;
          }
        }
        break;
      case KNF_MODAL_CUT_THROUGH_TOGGLE:
        kcd->cut_through = !kcd->cut_through;
        knife_update_active(kcd, mval);
        do_refresh = true;
        handled = true;
        break;
      case KNF_MODAL_SHOW_DISTANCE_ANGLE_TOGGLE:
        if (kcd->dist_angle_mode != KNF_MEASUREMENT_ANGLE) {
          kcd->dist_angle_mode++;
        }
        else {
          kcd->dist_angle_mode = KNF_MEASUREMENT_NONE;
        }
        kcd->show_dist_angle = (kcd->dist_angle_mode != KNF_MEASUREMENT_NONE);
        do_refresh = true;
        handled = true;
        break;
      case KNF_MODAL_DEPTH_TEST_TOGGLE:
        kcd->depth_test = !kcd->depth_test;
        do_refresh = true;
        handled = true;
        break;
      case KNF_MODAL_NEW_CUT:
        kcd->reposition.forget_history();
        kcd->reposition.anchors.clear();
        kcd->reposition.hover = -1;
        /* If no cuts have been made, exit.
         * Preserves right click cancel workflow which most tools use,
         * but stops accidentally deleting entire cuts with right click.
         */
        if (kcd->no_cuts) {
          ED_region_tag_redraw(kcd->region);
          return knife_discard_stroke(C, op);
        }
        ED_region_tag_redraw(kcd->region);
        knife_finish_cut(kcd);
        kcd->mode = MODE_IDLE;
        handled = true;
        break;
      case KNF_MODAL_ADD_CUT:
        kcd->no_cuts = false;
        knife_recalc_ortho(kcd);

        /* Get the value of the event which triggered this one. */
        if (event->prev_val != KM_RELEASE) {
          if (kcd->mode == MODE_DRAGGING) {
            if (kcd->reposition.enabled && !kcd->is_drag_hold) {
              knife_update_active(kcd, mval);
              /* Mesh hits have priority. Do not extend a line across the entire mesh
               * when the two clicks were on the same side of it. */
              if (second_press && kcd->prev.is_space() && kcd->curr.is_space() &&
                  !kcd->curr.vert && !kcd->curr.edge && !kcd->curr.bmface &&
                  kcd->linehits.size() >= 2 && !knife_has_cut_segment(kcd))
              {
                knife_slice_begin(*kcd, kcd->slice.press, mval, false);
                ED_region_tag_redraw(kcd->region);
                knife_update_header(C, op, kcd);
                return OPERATOR_RUNNING_MODAL;
              }
            }
            knife_add_cut(kcd);
            knife_point_record(*kcd, false);
          }
          else if (kcd->mode != MODE_PANNING) {
            const bool restart = kcd->axismeld_restarting && kcd->mode == MODE_IDLE &&
                                 event->prev_type == LEFTMOUSE && event->prev_val == KM_PRESS &&
                                 !event->modifier && !event->keymodifier &&
                                 BLI_stack_is_empty(kcd->undostack) && CTX_wm_area(C) &&
                                 BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, event->xy) ==
                                     kcd->region;
            knife_start_cut(kcd, mval);
            kcd->mode = MODE_DRAGGING;
            kcd->init = kcd->curr;
            knife_point_record(*kcd, true);
            if (restart) {
              knife_slice_arm_start(*kcd, mval, *event);
            }
          }

          /* Freehand drawing is incompatible with cut-through. */
          if (kcd->cut_through == false) {
            kcd->is_drag_hold = true;
            /* No edge snapping while dragging (edges are too sticky when cuts are immediate). */
            kcd->ignore_edge_snapping = true;
          }
        }
        else {
          kcd->is_drag_hold = false;
          kcd->ignore_edge_snapping = kcd->axismeld_snap_divisions && kcd->ignore_vert_snapping;
          kcd->is_drag_undo = false;

          /* Needed because the last face 'hit' is ignored when dragging. */
          knifetool_update_mval(kcd, kcd->curr.mval);
        }

        ED_region_tag_redraw(kcd->region);
        handled = true;
        break;
      case KNF_MODAL_ADD_CUT_CLOSED:
        kcd->reposition.forget_history();
        kcd->reposition.anchors.clear();
        kcd->reposition.hover = -1;
        if (kcd->mode == MODE_DRAGGING) {

          /* Shouldn't be possible with default key-layout, just in case. */
          if (kcd->is_drag_hold) {
            kcd->is_drag_hold = false;
            kcd->is_drag_undo = false;
            knifetool_update_mval(kcd, kcd->curr.mval);
          }

          kcd->prev = kcd->curr;
          kcd->curr = kcd->init;

          knife_project_v2(kcd, kcd->curr.cage, kcd->curr.mval);
          knifetool_update_mval(kcd, kcd->curr.mval);

          knife_add_cut(kcd);

          /* KNF_MODAL_NEW_CUT */
          knife_finish_cut(kcd);
          kcd->mode = MODE_IDLE;
        }
        handled = true;
        break;
      case KNF_MODAL_PANNING:
        if (event->val != KM_RELEASE) {
          if (kcd->mode != MODE_PANNING) {
            kcd->prevmode = kcd->mode;
            kcd->mode = MODE_PANNING;
          }
        }
        else {
          kcd->mode = KnifeMode(kcd->prevmode);
        }

        ED_region_tag_redraw(kcd->region);
        return OPERATOR_PASS_THROUGH;
    }
  }
  else { /* non-modal-mapped events */
    switch (event->type) {
      case MOUSEPAN:
      case MOUSEZOOM:
      case MOUSEROTATE:
      case WHEELUPMOUSE:
      case WHEELDOWNMOUSE:
      case NDOF_MOTION:
        return OPERATOR_PASS_THROUGH;
      case MOUSEMOVE: /* Mouse moved somewhere to select another loop. */
        if (kcd->mode != MODE_PANNING) {
          knifetool_update_mval(kcd, mval);
          do_refresh = true;

          if (kcd->is_drag_hold) {
            if (kcd->linehits.size() >= 2) {
              kcd->reposition.forget_history();
              kcd->reposition.anchors.clear();
              kcd->reposition.hover = -1;
              knife_add_cut(kcd);
            }
          }
        }

        break;
      default: {
        break;
      }
    }
  }

  if (kcd->angle_snapping) {
    if (kcd->num.str_cur >= 3 ||
        kcd->angle_snapping_increment > KNIFE_MAX_ANGLE_SNAPPING_INCREMENT / 10)
    {
      knife_reset_snap_angle_input(kcd);
    }
    if (event->type != EVT_MODAL_MAP) {
      /* Modal number-input inactive, try to handle numeric inputs last. */
      if (!handled && event->val == KM_PRESS && handleNumInput(C, &kcd->num, event)) {
        applyNumInput(&kcd->num, &snapping_increment_temp);
        /* Restrict number key input to 0 - 180 degree range. */
        if (snapping_increment_temp > KNIFE_MIN_ANGLE_SNAPPING_INCREMENT &&
            snapping_increment_temp <= KNIFE_MAX_ANGLE_SNAPPING_INCREMENT)
        {
          kcd->angle_snapping_increment = snapping_increment_temp;
        }
        knife_update_active(kcd, mval);
        knife_update_header(C, op, kcd);
        ED_region_tag_redraw(kcd->region);
        return OPERATOR_RUNNING_MODAL;
      }
    }
  }

  /* Includes a clean X tap resolved on release, without synthesizing WM events. */
  if (ELEM(action, KNF_MODAL_X_AXIS, KNF_MODAL_Y_AXIS, KNF_MODAL_Z_AXIS)) {
    if (action == KNF_MODAL_X_AXIS && kcd->constrain_axis != KNF_CONSTRAIN_AXIS_X) {
      kcd->constrain_axis = KNF_CONSTRAIN_AXIS_X;
      kcd->constrain_axis_mode = KNF_CONSTRAIN_AXIS_MODE_GLOBAL;
      kcd->axis_string[0] = 'X';
    }
    else if (action == KNF_MODAL_Y_AXIS && kcd->constrain_axis != KNF_CONSTRAIN_AXIS_Y) {
      kcd->constrain_axis = KNF_CONSTRAIN_AXIS_Y;
      kcd->constrain_axis_mode = KNF_CONSTRAIN_AXIS_MODE_GLOBAL;
      kcd->axis_string[0] = 'Y';
    }
    else if (action == KNF_MODAL_Z_AXIS && kcd->constrain_axis != KNF_CONSTRAIN_AXIS_Z) {
      kcd->constrain_axis = KNF_CONSTRAIN_AXIS_Z;
      kcd->constrain_axis_mode = KNF_CONSTRAIN_AXIS_MODE_GLOBAL;
      kcd->axis_string[0] = 'Z';
    }
    else {
      /* Cycle through modes with repeated key presses. */
      if (kcd->constrain_axis_mode != KNF_CONSTRAIN_AXIS_MODE_LOCAL) {
        kcd->constrain_axis_mode++;
        kcd->axis_string[0] += 32; /* Lower case. */
      }
      else {
        kcd->constrain_axis = KNF_CONSTRAIN_AXIS_NONE;
        kcd->constrain_axis_mode = KNF_CONSTRAIN_AXIS_MODE_NONE;
      }
    }
    kcd->axis_constrained = (kcd->constrain_axis != KNF_CONSTRAIN_AXIS_NONE);
    knifetool_disable_angle_snapping(kcd);

    /* Needed so changes to constraints are re-evaluated without any cursor motion. */
    knifetool_update_mval(kcd, mval);

    do_refresh = true;
  }

  if (kcd->mode == MODE_DRAGGING) {
    op->flag &= ~OP_IS_MODAL_CURSOR_REGION;
  }
  else {
    op->flag |= OP_IS_MODAL_CURSOR_REGION;
  }

  if (do_refresh) {
    ED_region_tag_redraw(kcd->region);
    knife_update_header(C, op, kcd);
  }

  /* Keep going until the user confirms. */
  return OPERATOR_RUNNING_MODAL;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name First point preview for the AxisMeld tool
 *
 * Like the sequencer blade, this is a paint cursor owned by a tool group. It has
 * no input handlers. The first click still invokes the original Knife operator.
 * \{ */

struct KnifePreviewObject {
  uint object_uid;
  uint mesh_uid;
  int verts;
  int faces;
  int64_t triangles;
  float4x4 object_to_world;

  bool operator==(const KnifePreviewObject &) const = default;
};

/* Only the numeric acceleration structure and copied positions survive a draw.
 * Never keep BMesh elements (including the BVH callback's looptris) across undo. */
struct KnifePreviewGeometry {
  Vector<KnifePreviewObject> objects;
  KnifeIsolation isolation;
  Array<Array<float3>> positions;
  BVHTree *tree = nullptr;
  uint64_t update_count;

  ~KnifePreviewGeometry()
  {
    if (tree) {
      BLI_bvhtree_free(tree);
    }
  }
};

/* Only a freshly re-picked edge may be used for an edit. Keep no BMesh pointers. */
struct KnifeHighlight {
  int window;
  uint workspace, scene, object, mesh;
  uint64_t version;
  int2 xy, vertices;
  float3 point;
  float2 line[2];

  bool operator==(const KnifeHighlight &) const = default;
};

struct KnifePreview {
  ARegion *region;
  wmPaintCursor *cursor;
  std::optional<KnifeHighlight> highlight;
  std::optional<KnifePreviewGeometry> geometry;
};

static bool knife_preview_geometry_prepare(KnifePreview &preview, KnifeTool_OpData &data)
{
  const ViewContext &vc = data.vc;
  data.objects = BKE_view_layer_array_from_objects_in_edit_mode_unique_data(
      *vc.bmain, vc.scene, vc.view_layer, vc.v3d);
  Vector<KnifePreviewObject> keys;
  bool has_faces = false;
  for (Object *ob : data.objects) {
    const BMEditMesh *em = BKE_editmesh_from_object(ob);
    const BMesh *bm = BKE_editmesh_bmesh_get(ob);
    if (!em || !bm) {
      return false;
    }
    keys.append({ob->id.session_uid,
                 id_cast<Mesh *>(ob->data)->id.session_uid,
                 bm->totvert,
                 bm->totface,
                 em->looptris.size(),
                 ob->object_to_world()});
    has_faces |= !em->looptris.is_empty();
  }
  if (!has_faces) {
    preview.geometry.reset();
    return false;
  }

  const uint64_t version = DEG_get_update_count(vc.depsgraph);
  data.objects_info.reinitialize(data.objects.size());
  const int session = ed::mesh::isolate::active_session(vc.v3d);
  if (!preview.geometry || preview.geometry->update_count != version ||
      preview.geometry->isolation.session != session ||
      preview.geometry->objects != keys)
  {
    if (!data.isolation.capture(vc, data.objects)) {
      preview.geometry.reset();
      return false;
    }
    KnifePreviewGeometry &cache = preview.geometry.emplace();
    cache.isolation = data.isolation;
    cache.update_count = version;
    cache.objects = std::move(keys);
    cache.positions.reinitialize(data.objects.size());
    for (const int i : data.objects.index_range()) {
      knifetool_init_obinfo(&data, data.objects[i], i, false);
    }
    knife_bvh_init(&data);
    cache.tree = data.bvh.tree;
  }
  else {
    data.bvh.tree = preview.geometry->tree;
    data.isolation = preview.geometry->isolation;
    for (const int i : data.objects.index_range()) {
      KnifeObjectInfo &info = data.objects_info[i];
      info.em = BKE_editmesh_from_object(data.objects[i]);
      info.bm = BKE_editmesh_bmesh_get_for_write(data.objects[i]);
      BM_mesh_elem_index_ensure(info.bm, data.isolation.session ? BM_VERT | BM_FACE : BM_VERT);
      info.positions_cage = std::move(preview.geometry->positions[i]);
    }
  }
  return true;
}

static void knife_preview_marker(const KnifeTool_OpData &data,
                                 const float2 &offset,
                                 const KnifeHighlight *highlight = nullptr)
{
  const KnifePosData &hit = data.curr;
  if (!hit.vert && !hit.edge && !(data.colors.domain_points && hit.bmface)) {
    return;
  }

  const float2 point = hit.mval + offset;
  const float scale = UI_SCALE_FAC;
  const uint pos = GPU_vertformat_attr_add(immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  if (highlight) {
    const float width = GPU_line_width_get();
    for (const bool outline : {true, false}) {
      GPU_line_width((outline ? 4.0f : 2.0f) * scale);
      if (outline) {
        immUniformColor3ub(20, 20, 20);
      }
      else {
        immUniformColor3ubv(data.colors.marker[1]);
      }
      immBegin(GPU_PRIM_LINES, 2);
      for (const float2 &end : highlight->line) {
        immVertex2fv(pos, end + offset);
      }
      immEnd();
    }
    GPU_line_width(width);
  }
  else if (hit.edge && !hit.vert) {
    /* A short highlight near the visible point avoids painting a long line over other faces. */
    const float width = GPU_line_width_get();
    GPU_line_width(2.0f * scale);
    immUniformColor3ubv(data.colors.edge);
    for (const KnifeVert *end : {hit.edge->v1, hit.edge->v2}) {
      float2 p;
      if (ED_view3d_project_float_global(
              data.region, end->cageco, p, V3D_PROJ_TEST_CLIP_NEAR) == V3D_PROJ_RET_OK)
      {
        const float2 delta = p - hit.mval;
        const float2 to = point + math::normalize(delta) * std::min(math::length(delta), 32 * scale);
        immBegin(GPU_PRIM_LINES, 2);
        immVertex2fv(pos, point);
        immVertex2fv(pos, to);
        immEnd();
      }
    }
    GPU_line_width(width);
  }
  immUniformColor3ub(20, 20, 20);
  imm_draw_circle_fill_2d(pos, point.x, point.y, 5.5f * scale, 16);
  immUniformColor3ubv(data.colors.domain_points ?
                          data.colors.marker[knife_marker_index(hit.vert, hit.edge)] :
                          data.colors.curpoint);
  if (hit.vert) {
    imm_draw_circle_wire_2d(pos, point.x, point.y, 5.0f * scale, 16);
  }
  imm_draw_circle_fill_2d(pos, point.x, point.y, 3.5f * scale, 16);
  immUnbindProgram();
}

static bool knife_preview_poll(bContext *C)
{
  const wmWindow *win = CTX_wm_window(C);
  const ScrArea *area = CTX_wm_area(C);
  const RegionView3D *rv3d = CTX_wm_region_view3d(C);
  return win && win->active && area && area->runtime.tool &&
         STREQ(area->runtime.tool->idname, "builtin.knife") &&
         STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") && rv3d && !G.moving &&
         !(rv3d->rflag & RV3D_NAVIGATING) && ED_operator_editmesh_view3d(C);
}

/* Preset values are denominators >= 2. Zero means native behavior. */
static constexpr int KNIFE_AXISMELD_CUSTOM_STEP = 1;
static constexpr int KNIFE_AXISMELD_PERCENT_STEP = -1;

static float knife_snap_percent_get(PointerRNA *ptr, PropertyRNA * /*prop*/)
{
  const int step = RNA_enum_get(ptr, "axismeld_snap_step");
  if (step == KNIFE_AXISMELD_PERCENT_STEP) {
    const float value = RNA_float_get(ptr, "axismeld_snap_percent_value");
    return std::isfinite(value) ? std::clamp(value, 1.0f, 99.0f) : 25.0f;
  }
  const int divisions = step == KNIFE_AXISMELD_CUSTOM_STEP ?
                            RNA_int_get(ptr, "axismeld_snap_divisions") :
                            step;
  return divisions > 0 ? 100.0f / divisions : 25.0f;
}

static void knife_snap_percent_set(PointerRNA *ptr, PropertyRNA * /*prop*/, float value)
{
  value = std::isfinite(value) ? std::clamp(value, 1.0f, 99.0f) : 25.0f;
  for (const int divisions : {2, 4, 5, 10, 20}) {
    if (value == 100.0f / divisions) {
      RNA_enum_set(ptr, "axismeld_snap_step", divisions);
      return;
    }
  }
  RNA_float_set(ptr, "axismeld_snap_percent_value", value);
  RNA_enum_set(ptr, "axismeld_snap_step", KNIFE_AXISMELD_PERCENT_STEP);
}

static void knife_axismeld_step_set(KnifeTool_OpData &data, PointerRNA *props)
{
  const int step = RNA_enum_get(props, "axismeld_snap_step");
  data.axismeld_snap_percent = 0.0f;
  if (step == KNIFE_AXISMELD_PERCENT_STEP) {
    data.axismeld_snap_percent = RNA_float_get(props, "axismeld_snap_percent");
    data.axismeld_snap_divisions = int(std::ceil(100.0 / data.axismeld_snap_percent));
  }
  else {
    data.axismeld_snap_divisions = step == KNIFE_AXISMELD_CUSTOM_STEP ?
                                        RNA_int_get(props, "axismeld_snap_divisions") :
                                        step;
  }
}

/* A first point may inherit a key pressed before Knife was modal. Only take
 * ownership of the preset LMB route, never a user's X/V gesture. */
static bool knife_point_snap_inherit(bContext *C, const wmEvent &event)
{
  wmWindowManager *wm = CTX_wm_manager(C);
  wmEvent key = event;
  key.type = event.keymodifier;
  key.keymodifier = EVENT_NONE;
  key.val = KM_PRESS;
  wmEvent click = event;
  click.type = LEFTMOUSE;
  click.val = KM_PRESS;
  for (const char *name : {"Mesh", "Object Non-modal", "3D View", "3D View Generic",
                           "AxisMeld Hotbox", "Frames", "Screen", "Window"})
  {
    wmKeyMap *map = WM_keymap_find_all_spaceid_or_empty(wm, name, SPACE_VIEW3D, RGN_TYPE_WINDOW);
    if (!map || !WM_keymap_poll(C, map)) {
      continue;
    }
    for (const wmKeyMapItem &item : map->items) {
      if ((item.flag & KMI_INACTIVE) ||
          (item.id > 0 && !(item.flag & KMI_USER_MODIFIED)))
      {
        continue;
      }
      if (WM_event_match(&key, &item) ||
          (item.keymodifier == event.keymodifier && WM_event_match(&click, &item)))
      {
        return false;
      }
    }
  }
  return true;
}

static void knife_point_snap_init(bContext *C,
                                  KnifeTool_OpData &data,
                                  const wmKeyMap *map,
                                  const wmEvent &event)
{
  using ed::transform::AxisMeldSnapKey;
  if (!data.axismeld_edge_snap || (U.flag & USER_AXISMELD_BLENDER_UI) ||
      !map || (map->flag & KEYMAP_USER_MODIFIED) || !ED_view3d_axismeld_maya_panel(C))
  {
    return;
  }
  const wmKeyMap *tool = WM_keymap_find_all(
      CTX_wm_manager(C), "3D View Tool: Edit Mesh, Knife", SPACE_VIEW3D, RGN_TYPE_WINDOW);
  if (!tool || (tool->flag & KEYMAP_USER_MODIFIED)) {
    return;
  }
  data.point_snap_enabled = true;
  const AxisMeldSnapKey target = ed::transform::axismeld_view_snap_target(C);
  if (ELEM(target, AxisMeldSnapKey::Grid, AxisMeldSnapKey::Vertex)) {
    data.point_snap_keys.fallback = target;
  }
  if (!event.modifier && knife_point_snap_binding(map, event.keymodifier) &&
      knife_point_snap_inherit(C, event))
  {
    data.point_snap_keys.press(knife_point_key(event.keymodifier));
  }
}

static void knife_axismeld_step_init(KnifeTool_OpData &data,
                                      PointerRNA *props,
                                      const bool first_click)
{
  if (data.axismeld_edge_snap && !(U.flag & USER_AXISMELD_BLENDER_UI)) {
    knife_axismeld_step_set(data, props);
    data.axismeld_snap_first = first_click && RNA_boolean_get(props, "axismeld_snap_first");
  }
}

bool EDBM_knife_menu_state(bContext *C, KnifeMenuState &state)
{
  const Object *object = CTX_data_edit_object(C);
  WorkSpace *workspace = CTX_wm_workspace(C);
  if (!workspace || !object || object->type != OB_MESH || !object->data ||
      (U.flag & USER_AXISMELD_BLENDER_UI) || !knife_preview_poll(C))
  {
    return false;
  }
  wmOperatorType *ot = WM_operatortype_find("MESH_OT_knife_tool", true);
  bToolRef *tool = WM_toolsystem_ref_from_context(C);
  if (!ot || !tool || !STREQ(tool->idname, "builtin.knife")) {
    return false;
  }
  state = {};
  state.workspace_uid = workspace->id.session_uid;
  state.object_uid = object->id.session_uid;
  state.mesh_uid = id_cast<Mesh *>(object->data)->id.session_uid;
  state.isolate_session = ed::mesh::isolate::active_session(CTX_wm_view3d(C));
  PointerRNA props;
  if (WM_toolsystem_ref_properties_get_from_operator(tool, ot, &props)) {
    state.step = RNA_enum_get(&props, "axismeld_snap_step");
    state.divisions = RNA_int_get(&props, "axismeld_snap_divisions");
    state.percent = RNA_float_get(&props, "axismeld_snap_percent");
    state.snap_first = RNA_boolean_get(&props, "axismeld_snap_first");
    state.through = !RNA_boolean_get(&props, "use_occlude_geometry");
  }
  if (wmOperator *op = WM_operator_find_modal_by_type(CTX_wm_window(C), ot)) {
    auto *data = static_cast<KnifeTool_OpData *>(op->customdata);
    if (!data || data->region != CTX_wm_region(C) || data->vc.v3d != CTX_wm_view3d(C) ||
        data->vc.obedit != object || !data->axismeld_snap_divisions ||
        data->is_drag_hold || data->step_edge || data->reposition.button || data->slice.pending ||
        data->slice.button || data->mode == MODE_PANNING || hasNumInput(&data->num) ||
        !knife_isolation_current(C, *data, false) ||
        (data->slice.active && !knife_points_same_view(*data)))
    {
      return false;
    }
    state.running = true;
    state.slicing = data->slice.active;
    if (state.slicing) {
      state.slice_result = data->slice.result;
      state.flip_side = data->slice.flip;
      state.side_available = knife_slice_output_allowed(*data);
    }
    state.through = data->cut_through;
    state.step = RNA_enum_get(op->ptr, "axismeld_snap_step");
    state.divisions = RNA_int_get(op->ptr, "axismeld_snap_divisions");
    state.percent = RNA_float_get(op->ptr, "axismeld_snap_percent");
  }
  return true;
}

bool EDBM_knife_menu_apply(bContext *C,
                           const KnifeMenuState &expected,
                           const KnifeMenuSetting setting,
                           const int step)
{
  KnifeMenuState current;
  if (!EDBM_knife_menu_state(C, current) || !(current == expected) ||
      (current.slicing && !ELEM(setting, KnifeMenuSetting::Through, KnifeMenuSetting::Result,
                                 KnifeMenuSetting::Flip)) ||
      (setting == KnifeMenuSetting::Result &&
       (!current.slicing || !ELEM(step, 0, 1, 2) || (step && !current.side_available))) ||
      (setting == KnifeMenuSetting::Flip && (!current.slicing || !current.side_available)) ||
      (setting == KnifeMenuSetting::Step && !ELEM(step, 1, 2, 4, 5, 10, 20)))
  {
    return false;
  }
  wmOperatorType *ot = WM_operatortype_find("MESH_OT_knife_tool", false);
  wmOperator *op = WM_operator_find_modal_by_type(CTX_wm_window(C), ot);
  auto *data = op ? static_cast<KnifeTool_OpData *>(op->customdata) : nullptr;
  if (ELEM(setting, KnifeMenuSetting::Result, KnifeMenuSetting::Flip)) {
    if (!data || !data->slice.active || data->slice.quick) {
      return false;
    }
    if (setting == KnifeMenuSetting::Result) {
      data->slice.result = step;
      if (!step) {
        data->slice.flip = false;
      }
    }
    else {
      data->slice.flip = !data->slice.flip;
    }
    knife_update_header(C, op, data);
    ED_area_tag_redraw(CTX_wm_area(C));
    return true;
  }
  /* Opening and cancelling the menu must not create workspace settings. */
  PointerRNA props;
  WM_toolsystem_ref_properties_ensure_from_operator(WM_toolsystem_ref_from_context(C), ot, &props);
  switch (setting) {
    case KnifeMenuSetting::Result:
    case KnifeMenuSetting::Flip:
      BLI_assert_unreachable();
      return false;
    case KnifeMenuSetting::Step:
      RNA_enum_set(&props, "axismeld_snap_step", step);
      if (data) {
        RNA_enum_set(op->ptr, "axismeld_snap_step", step);
        knife_axismeld_step_set(*data, op->ptr);
      }
      break;
    case KnifeMenuSetting::First:
      RNA_boolean_set(&props, "axismeld_snap_first", !current.snap_first);
      if (data && data->axismeld_can_restart) {
        RNA_boolean_set(op->ptr, "axismeld_snap_first", !current.snap_first);
        if (data->axismeld_restarting) {
          data->axismeld_snap_first = !current.snap_first;
        }
      }
      break;
    case KnifeMenuSetting::Through: {
      const char *property = current.slicing ? "axismeld_slice_visible_only" :
                                               "use_occlude_geometry";
      RNA_boolean_set(&props, property, current.through);
      if (data) {
        RNA_boolean_set(op->ptr, property, current.through);
        data->cut_through = !current.through;
        if (current.slicing) {
          data->slice.visible_only = current.through;
          if (data->slice.visible_only) {
            data->slice.result = 0;
            data->slice.flip = false;
          }
        }
      }
      break;
    }
  }
  if (data) {
    if (current.slicing) {
      knife_slice_update(*data);
    }
    else if (data->axismeld_restarting && data->mode == MODE_IDLE) {
      const float2 mouse = data->restart_mouse;
      knife_update_active(data, mouse);
    }
    else if (setting != KnifeMenuSetting::First) {
      const float2 mouse = data->curr.mval;
      knife_update_active(data, mouse);
    }
    knife_update_header(C, op, data);
  }
  ED_area_tag_redraw(CTX_wm_area(C));
  return true;
}

/* One-click ring insertion belongs to the idle Knife tool. Reuse its mesh/cage hits and
 * face splitting so the gesture does not change selection mode or invoke Edge Slide. */
enum KnifeLoopMode {
  KNIFE_LOOP_OFF,
  KNIFE_LOOP_POINTER,
  KNIFE_LOOP_CENTER,
  KNIFE_LOOP_STEP,
};

struct KnifeLoopPath {
  struct Point {
    KnifeLineHit hit;
    float factor;
  };
  struct Segment {
    BMFace *face;
    int from, to;
  };
  Vector<Point> points;
  Vector<Segment> segments;
  Vector<float3> fitted;
  Vector<float3> fitted_cage;
};

static void knife_loop_fit(const KnifeTool_OpData &data,
                           const Map<BMFace *, BMEdge *> &crossed,
                           KnifeLoopPath &path)
{
  if (!(data.axismeld_loop_flow > 0.0f) || data.isolation.session || path.segments.is_empty()) {
    return;
  }
  Object *object = data.objects[path.points.first().hit.ob_index];
  if (!object || !object->data || object->data->us != 1 || id_cast<Mesh *>(object->data)->key) {
    return;
  }
  for (const ModifierData &md : object->modifiers) {
    if ((md.mode & eModifierMode_Realtime) && (md.mode & eModifierMode_Editmode)) {
      return;
    }
  }
  Vector<float3> targets;
  targets.reserve(path.points.size());
  for (const KnifeLoopPath::Point &point : path.points) {
    BMIter iter;
    BMFace *face;
    BM_ITER_ELEM (face, &iter, point.hit.kfe->e, BM_FACES_OF_EDGE) {
      if (!crossed.contains(face)) {
        return;
      }
    }
    float3 target;
    if (!ed::mesh::isolate::loopcut::flow_point(
            point.hit.kfe->e, point.factor, float3(point.hit.hit), data.axismeld_loop_flow, target))
    {
      return;
    }
    targets.append(target);
  }
  for (const KnifeLoopPath::Segment &segment : path.segments) {
    BMLoop *loop = BM_face_edge_share_loop(segment.face, path.points[segment.from].hit.kfe->e);
    if (!ed::mesh::isolate::loopcut::flow_quad(loop, targets[segment.from], targets[segment.to])) {
      return;
    }
  }

  /* Accept the entire strip together, including both ends of an open loop. */
  Vector<float3> cage;
  cage.reserve(targets.size());
  for (const float3 &target : targets) {
    float3 world;
    mul_v3_m4v3(world, object->object_to_world().ptr(), target);
    if (!is_finite_v3(world)) {
      return;
    }
    cage.append(world);
  }
  path.fitted = std::move(targets);
  path.fitted_cage = std::move(cage);
}

static int knife_loop_hover_mode(const bContext *C, const wmEvent &event, const int button = LEFTMOUSE)
{
  if ((U.flag & USER_AXISMELD_BLENDER_UI) ||
      !ELEM(event.modifier, KM_CTRL, KM_CTRL | KM_SHIFT))
  {
    return KNIFE_LOOP_OFF;
  }
  const wmKeyMap *map = WM_keymap_find_all(
      CTX_wm_manager(C), "3D View Tool: Edit Mesh, Knife", SPACE_VIEW3D, RGN_TYPE_WINDOW);
  if (!map) {
    return KNIFE_LOOP_OFF;
  }
  /* Do not advertise an action removed or replaced by the user's tool keymap. */
  wmEvent click = event;
  click.type = wmEventType(button);
  click.val = KM_PRESS;
  for (const wmKeyMapItem &item : map->items) {
    if (!(item.flag & KMI_INACTIVE) && WM_event_match(&click, &item)) {
      return item.ptr && STREQ(item.idname, "MESH_OT_knife_tool") ?
                 RNA_enum_get(item.ptr, "axismeld_insert_loop") :
                 KNIFE_LOOP_OFF;
    }
  }
  return KNIFE_LOOP_OFF;
}

static bool knife_restart_loop(const bContext *C,
                               const KnifeTool_OpData &data,
                               const wmEvent &event,
                               const int button)
{
  const ScrArea *area = CTX_wm_area(C);
  return data.axismeld_restarting && data.mode == MODE_IDLE && data.no_cuts &&
         !data.copied_while_cutting && !data.slice.active && !data.angle_snapping &&
         !data.axis_constrained && !data.reposition.button && !event.keymodifier &&
         data.region == CTX_wm_region(C) && area && area->runtime.tool &&
         STREQ(area->runtime.tool->idname, "builtin.knife") &&
         STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") && BLI_stack_is_empty(data.undostack) &&
         knife_loop_hover_mode(C, event, button) != KNIFE_LOOP_OFF;
}

static bool knife_loop_path(KnifeTool_OpData &data,
                            const float2 &mval,
                            const int mode,
                            KnifeLoopPath &path)
{
  data.ignore_vert_snapping = true;
  data.axismeld_snap_first = mode != KNIFE_LOOP_POINTER;
  if (mode == KNIFE_LOOP_CENTER) {
    data.axismeld_snap_divisions = 2;
    data.axismeld_snap_percent = 0.0f;
  }
  knife_start_cut(&data, mval);
  KnifeEdge *seed = data.curr.edge;
  if (!seed || !seed->e || seed->v1->ob_index < 0) {
    return false;
  }
  /* A hit just outside the silhouette may have an edge but no face owner. */
  data.curr.ob_index = seed->v1->ob_index;

  const float3 delta = seed->v2->cageco - seed->v1->cageco;
  const float len_sq = math::length_squared(delta);
  if (!(len_sq > 0.0f) || !std::isfinite(len_sq)) {
    return false;
  }
  const float factor = math::dot(data.curr.cage - seed->v1->cageco, delta) / len_sq;
  /* Never turn a near-vertex hit into a sliver or wrap it onto the next edge. */
  if (!(factor > 1e-5f && factor < 1.0f - 1e-5f)) {
    return false;
  }

  const int ob_index = data.curr.ob_index;
  Map<BMEdge *, int> indices;
  Map<BMFace *, BMEdge *> crossed;
  auto add_point = [&](BMEdge *edge, const float t) -> int {
    if (const int *found = indices.lookup_ptr(edge)) {
      /* A twisted strip can return to the seed at a different fraction. */
      return std::abs(path.points[*found].factor - t) < 1e-6f ? *found : -1;
    }
    if (BM_elem_flag_test(edge, BM_ELEM_HIDDEN) ||
        !(BM_edge_is_manifold(edge) || BM_edge_is_boundary(edge)))
    {
      return -1;
    }
    KnifeLineHit hit{};
    hit.ob_index = ob_index;
    hit.kfe = get_bm_knife_edge(&data, edge, ob_index);
    const KnifeVert *a = hit.kfe->v1, *b = hit.kfe->v2;
    interp_v3_v3v3(hit.hit, a->co, b->co, t);
    interp_v3_v3v3(hit.cagehit, a->cageco, b->cageco, t);
    if (!is_finite_v3(hit.hit) || !is_finite_v3(hit.cagehit) ||
        equals_v3v3(hit.hit, a->co) || equals_v3v3(hit.hit, b->co))
    {
      return -1;
    }
    const int index = int(path.points.size());
    indices.add_new(edge, index);
    path.points.append({hit, t});
    return index;
  };

  if (add_point(seed->e, factor) < 0) {
    return false;
  }
  /* Walk both sides of an open strip. Index instead of holding references across append. */
  for (int from = 0; from < path.points.size(); from++) {
    BMEdge *edge = path.points[from].hit.kfe->e;
    BMIter iter;
    BMLoop *loop;
    BM_ITER_ELEM (loop, &iter, edge, BM_LOOPS_OF_EDGE) {
      BMFace *face = loop->f;
      if (face->len != 4 || BM_elem_flag_test(face, BM_ELEM_HIDDEN) ||
          !data.isolation.contains(face) ||
          (data.only_select && !BM_elem_flag_test(face, BM_ELEM_SELECT)))
      {
        continue;
      }
      BMLoop *opposite = loop->next->next;
      if (BMEdge *previous = crossed.lookup_default(face, nullptr)) {
        if (previous != opposite->e) {
          return false; /* Another branch would cross the same face. */
        }
        continue;
      }
      crossed.add_new(face, edge);
      /* Loop winding reverses across a quad, independently of BMEdge vertex order. */
      const bool flip = (edge->v1 == loop->v) == (opposite->e->v1 == opposite->v);
      const float t = path.points[from].factor;
      const int to = add_point(opposite->e, flip ? 1.0f - t : t);
      if (to < 0 || to == from) {
        return false;
      }
      const KnifeLineHit &a = path.points[from].hit, &b = path.points[to].hit;
      if (equals_v3v3(a.hit, b.hit) ||
          knife_add_single_cut__is_linehit_outside_face(face, &a, b.hit) ||
          knife_add_single_cut__is_linehit_outside_face(face, &b, a.hit))
      {
        return false;
      }
      path.segments.append({face, from, to});
    }
  }
  knife_loop_fit(data, crossed, path);
  return !path.segments.is_empty();
}

static void knife_loop_draw(const KnifeTool_OpData &data,
                            const KnifeLoopPath &path,
                            const float2 &offset)
{
  Vector<float2> lines;
  Vector<float3> markers;
  /* The paint cursor is already scissored to the active region. */
  const auto clip = eV3DProjTest(V3D_PROJ_TEST_CLIP_NEAR | V3D_PROJ_TEST_CLIP_FAR);
  for (const KnifeLoopPath::Segment &segment : path.segments) {
    const float3 a = path.fitted_cage.is_empty() ?
                         float3(path.points[segment.from].hit.cagehit) :
                         path.fitted_cage[segment.from];
    const float3 b = path.fitted_cage.is_empty() ?
                         float3(path.points[segment.to].hit.cagehit) :
                         path.fitted_cage[segment.to];
    float2 start, end;
    if (ED_view3d_project_float_global(data.region, a, start, clip) == V3D_PROJ_RET_OK &&
        ED_view3d_project_float_global(data.region, b, end, clip) == V3D_PROJ_RET_OK)
    {
      lines.append(start + offset);
      lines.append(end + offset);
      knife_division_markers(markers, a, b, data.axismeld_cut_segments);
    }
  }
  if (lines.is_empty()) {
    return;
  }
  const uint pos = GPU_vertformat_attr_add(immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  immUniformColor3ubv(data.colors.line);
  const float width = GPU_line_width_get();
  GPU_line_width(1.5f * UI_SCALE_FAC);
  immBegin(GPU_PRIM_LINES, uint(lines.size()));
  for (const float2 &point : lines) {
    immVertex2fv(pos, point);
  }
  immEnd();
  GPU_line_width(width);
  immUnbindProgram();
  if (!markers.is_empty()) {
    Vector<float2> screen;
    for (const float3 &co : markers) {
      float2 point;
      if (ED_view3d_project_float_global(data.region, co, point, clip) == V3D_PROJ_RET_OK) {
        screen.append(point + offset);
      }
    }
    if (!screen.is_empty()) {
      const uint point_pos = GPU_vertformat_attr_add(
          immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
      immBindBuiltinProgram(GPU_SHADER_2D_POINT_UNIFORM_SIZE_UNIFORM_COLOR_AA);
      immUniformColor3ub(14, 14, 14);
      immUniform1f("size", 5.0f * UI_SCALE_FAC);
      immBegin(GPU_PRIM_POINTS, uint(screen.size()));
      for (const float2 &point : screen) {
        immVertex2fv(point_pos, point);
      }
      immEnd();
      immUnbindProgram();
    }
  }
}

static bool knife_loop_insert(KnifeTool_OpData &data, const float2 &mval, const int mode)
{
  KnifeLoopPath path;
  if (!knife_loop_path(data, mval, mode, path)) {
    return false;
  }
  data.undo = static_cast<KnifeUndoFrame *>(BLI_stack_push_r(data.undostack));
  *data.undo = {};
  for (const KnifeLoopPath::Segment &segment : path.segments) {
    const int cuts = data.undo->cuts;
    knife_add_single_cut(&data,
                         &path.points[segment.from].hit,
                         &path.points[segment.to].hit,
                         segment.face);
    if (data.undo->cuts != cuts + 1) {
      return false; /* Only the temporary knife graph exists so far. */
    }
  }
  for (const int i : path.fitted.index_range()) {
    KnifeVert *point = path.points[i].hit.v;
    if (!point || point->v || point->is_invalid || !point->is_splitting) {
      data.loop_targets.clear();
      break;
    }
    data.loop_targets.append({point, path.fitted[i]});
  }
  const int index = data.curr.ob_index;
  knifetool_finish_single_pre(&data, index);
  knifetool_finish_single_post(&data, data.objects[index]);
  return true;
}

/* Knife's BVH covers the visible edit cages. Keep other foreground geometry
 * out of the destructive shortcut even when the cutting tool allows X-ray. */
static bool knife_highlight_visible(KnifeTool_OpData &data)
{
  const KnifePosData &hit = data.curr;
  const bool through = data.cut_through;
  data.cut_through = false;
  const bool visible = point_is_visible(
      &data, hit.cage, hit.mval, bm_elem_from_knife_edge(hit.edge));
  data.cut_through = through;
  if (!visible) {
    return false;
  }

  const ViewContext &vc = data.vc;
  float3 origin, direction;
  if (!ED_view3d_win_to_ray_clipped(
          vc.depsgraph, vc.region, vc.v3d, hit.mval, origin, direction, true))
  {
    return false;
  }
  float depth = math::dot(hit.cage - origin, direction) - KNIFE_FLT_EPS;
  if (!(depth > 0.0f)) {
    return false;
  }
  using namespace ed::transform;
  SnapObjectParams params{};
  params.snap_target_select = SCE_SNAP_TARGET_NOT_ACTIVE | SCE_SNAP_TARGET_NOT_EDITED;
  SnapObjectContext *snap = snap_object_context_create();
  float3 location;
  const bool blocked = snap_object_project_ray(
      snap, vc.depsgraph, vc.v3d, &params, origin, direction, &depth, location, nullptr);
  snap_object_context_destroy(snap);
  return !blocked;
}

static bool knife_preview_highlight(bContext *C,
                                    KnifeTool_OpData &data,
                                    const int2 &xy,
                                    KnifeHighlight &result)
{
  const KnifePosData &hit = data.curr;
  const ViewContext &vc = data.vc;
  const WorkSpace *workspace = CTX_wm_workspace(C);
  if (!workspace || !data.colors.domain_points || (U.flag & USER_AXISMELD_BLENDER_UI) ||
      data.isolation.session || hit.vert || !hit.bmface || hit.is_space() || !hit.edge ||
      hit.edge->is_invalid || !hit.edge->e || hit.edge->v1->ob_index != hit.ob_index ||
      hit.edge->v2->ob_index != hit.ob_index || !BLI_rcti_isect_pt_v(&vc.region->winrct, xy))
  {
    return false;
  }

  BMEdge *edge = hit.edge->e;
  BMFace *a, *b;
  if (BM_elem_flag_test(edge, BM_ELEM_HIDDEN) || !BM_edge_is_contiguous(edge) ||
      !BM_edge_face_pair(edge, &a, &b) || a == b || !ELEM(hit.bmface, a, b) ||
      BM_elem_flag_test(a, BM_ELEM_HIDDEN) || BM_elem_flag_test(b, BM_ELEM_HIDDEN) ||
      (data.only_select && (!BM_elem_flag_test(a, BM_ELEM_SELECT) ||
                            !BM_elem_flag_test(b, BM_ELEM_SELECT))))
  {
    return false;
  }

  Object *object = data.objects[hit.ob_index];
  const Base *base = BKE_view_layer_base_find(vc.view_layer, object);
  if (!base || !BKE_base_is_visible(vc.v3d, base) || !(base->flag & BASE_SELECTABLE) ||
      !object->data || ID_REAL_USERS(object->data) != 1 ||
      ID_IS_LINKED(object) || ID_IS_OVERRIDE_LIBRARY(object) ||
      ID_IS_LINKED(object->data) || ID_IS_OVERRIDE_LIBRARY(object->data) ||
      !BKE_id_is_editable(vc.bmain, &object->id) || !BKE_id_is_editable(vc.bmain, object->data) ||
      ED_view3d_axismeld_camera_hidden(C, object))
  {
    return false;
  }

  const auto clip = V3D_PROJ_TEST_CLIP_NEAR | V3D_PROJ_TEST_CLIP_FAR | V3D_PROJ_TEST_CLIP_BB;
  float2 screen;
  if (ED_view3d_project_float_global(vc.region, hit.cage, screen, clip | V3D_PROJ_TEST_CLIP_WIN) !=
      V3D_PROJ_RET_OK)
  {
    return false;
  }
  result.window = CTX_wm_window(C)->winid;
  result.workspace = workspace->id.session_uid;
  result.scene = vc.scene->id.session_uid;
  result.object = object->id.session_uid;
  result.mesh = object->data->session_uid;
  result.version = DEG_get_update_count(vc.depsgraph);
  result.xy = xy;
  result.point = hit.cage;
  const KnifeVert *ends[] = {hit.edge->v1, hit.edge->v2};
  for (int i = 0; i < 2; i++) {
    const KnifeVert *end = ends[i];
    if (!end->v || BM_elem_flag_test(end->v, BM_ELEM_HIDDEN) ||
        ED_view3d_project_float_global(vc.region, end->cageco, result.line[i], clip) !=
            V3D_PROJ_RET_OK ||
        math::length_squared(result.line[i] - screen) <= square_f(KNIFE_FLT_EPS_PX_VERT))
    {
      return false;
    }
    result.vertices[i] = BM_elem_index_get(end->v);
  }
  const rctf bounds = {0.0f, float(vc.region->winx - 1), 0.0f, float(vc.region->winy - 1)};
  return BLI_rctf_clamp_segment(&bounds, result.line[0], result.line[1]) &&
         knife_highlight_visible(data);
}

/* All transient wrappers belong to this query, including when invoked outside a draw. */
template<typename Visit>
static void knife_preview_query(bContext *C,
                                KnifePreview &preview,
                                const int2 &xy,
                                wmOperatorType *ot,
                                const wmEvent &event,
                                const int loop,
                                Visit visit)
{
  KnifeTool_OpData data{};
  data.vc = em_setup_viewcontext(C);
  data.scene = data.vc.scene;
  data.region = preview.region;
  if (!knife_preview_geometry_prepare(preview, data)) {
    return;
  }

  PointerRNA props;
  bToolRef *tool = WM_toolsystem_ref_from_context(C);
  data.is_interactive = data.axismeld_edge_snap = true;
  const bool has_props = tool && WM_toolsystem_ref_properties_get_from_operator(tool, ot, &props);
  if (has_props) {
    data.only_select = RNA_boolean_get(&props, "only_selected");
    data.cut_through = !RNA_boolean_get(&props, "use_occlude_geometry");
    knife_axismeld_step_init(data, &props, true);
  }
  else if (!(U.flag & USER_AXISMELD_BLENDER_UI)) {
    data.axismeld_snap_divisions = 4;
  }
  data.ethresh = knife_edge_snap_radius(true);
  data.vthresh = KMAXDIST - 1;
  knife_recalc_ortho(&data);
  knife_init_colors(&data.colors);
  if (ED_view3d_axismeld_maya_panel(C)) {
    knife_marker_colors(data.colors, has_props ? &props : nullptr);
    if (has_props) {
      data.axismeld_cut_segments = RNA_int_get(&props, "axismeld_cut_segments");
      data.axismeld_loop_flow = RNA_float_get(&props, "axismeld_loop_flow");
    }
  }
  knife_pos_data_clear(&data.prev);

  /* Use the same query as the first click. Only wrappers for the candidate faces
   * are needed, without allocating an operator, draw callbacks or undo stacks. */
  Map<BMVert *, KnifeVert *> verts;
  Map<BMEdge *, KnifeEdge *> edges;
  Map<BMFace *, ListBaseT<LinkData> *> faces;
  data.origvertmap = &verts;
  data.origedgemap = &edges;
  data.kedgefacemap = &faces;
  data.arena = BLI_memarena_new(2048, __func__);
  data.refs = BLI_mempool_create(sizeof(LinkData), 0, 128, 0);
  data.kverts = BLI_mempool_create(sizeof(KnifeVert), 0, 32, 0);
  data.kedges = BLI_mempool_create(sizeof(KnifeEdge), 0, 32, 0);

  const float2 offset(data.region->winrct.xmin, data.region->winrct.ymin);
  const float2 mouse = float2(xy) - offset;
  if (loop) {
    KnifeLoopPath path;
    if (knife_loop_path(data, mouse, loop, path)) {
      knife_step_marks(data, loop == KNIFE_LOOP_STEP);
      knife_loop_draw(data, path, offset);
      knife_preview_marker(data, offset);
      knife_draw_edge_percent(data, offset);
    }
  }
  else {
    if (ot->modalkeymap &&
        (!has_props || RNA_boolean_get(&props, "axismeld_maya_modifiers")))
    {
      const wmKeyMap *map = WM_keymap_active(CTX_wm_manager(C), ot->modalkeymap);
      data.axismeld_maya_modifiers = data.axismeld_snap_divisions && map &&
                                      !(map->flag & KEYMAP_USER_MODIFIED);
      knife_point_snap_init(C, data, map, event);
    }
    const bool snap_first = data.axismeld_snap_first;
    knife_start_cut(&data, mouse);
    /* Keep the step marker at the actual cut, without making a previously protected
     * endpoint into a Delete target. Check the former vertex hit on a copy only. */
    bool endpoint = false;
    if (snap_first && data.axismeld_maya_modifiers && data.curr.edge && !data.curr.vert) {
      KnifePosData probe = data.curr;
      const bool saved_midpoints = data.snap_midpoints;
      data.snap_midpoints = true;
      const float2 &sample = data.has_non_midpoint_steps() ? mouse : probe.mval;
      endpoint = knife_find_closest_vert_of_edge(&data, probe.edge, sample, &probe);
      data.snap_midpoints = saved_midpoints;
    }
    visit(data, offset, snap_first, endpoint);
  }

  BLI_mempool_destroy(data.refs);
  BLI_mempool_destroy(data.kverts);
  BLI_mempool_destroy(data.kedges);
  BLI_memarena_free(data.arena);
  for (const int i : data.objects.index_range()) {
    preview.geometry->positions[i] = std::move(data.objects_info[i].positions_cage);
  }
}

static void knife_preview_draw(bContext *C,
                               const int2 &xy,
                               const float2 & /*tilt*/,
                               void *customdata)
{
  KnifePreview &preview = *static_cast<KnifePreview *>(customdata);
  if (preview.region != CTX_wm_region(C)) {
    return;
  }
  preview.highlight.reset();
  wmWindow *win = CTX_wm_window(C);
  const wmEvent *event = win->runtime->eventstate;
  wmOperatorType *ot = WM_operatortype_find("MESH_OT_knife_tool", false);
  if (!event || !ot) {
    return;
  }
  const wmOperator *modal = WM_operator_find_modal_by_type(win, ot);
  if (modal) {
    const auto *stroke = static_cast<const KnifeTool_OpData *>(modal->customdata);
    if (!stroke || !knife_restart_loop(C, *stroke, *event, LEFTMOUSE)) {
      return;
    }
  }
  const int loop = event->modifier ? knife_loop_hover_mode(C, *event) : KNIFE_LOOP_OFF;
  if (event->modifier && !loop) {
    return;
  }

  knife_preview_query(C, preview, xy, ot, *event, loop, [&](KnifeTool_OpData &data,
                                                          const float2 &offset,
                                                          const bool snap_first,
                                                          const bool endpoint) {
    KnifeHighlight highlight;
    const bool full = !endpoint && !modal && !event->keymodifier &&
                      knife_preview_highlight(C, data, xy, highlight);
    knife_step_marks(data, snap_first);
    knife_preview_marker(data, offset, full ? &highlight : nullptr);
    if (full) {
      preview.highlight = highlight;
    }
    knife_draw_edge_percent(data, offset);
  });
}

/* The operator checks the key event's own modifiers. A stale highlight must consume
 * Delete, even after a refresh invalidated the geometry before the next redraw. */
static BMEdge *knife_highlighted_edge(bContext *C,
                                      const int2 &xy,
                                      Object *&r_object,
                                      bool &r_stale)
{
  r_object = nullptr;
  r_stale = false;
  ARegion *region = CTX_wm_region(C);
  wmGizmoMap *map = region ? region->runtime->gizmo_map : nullptr;
  wmGizmoGroup *group = map ? WM_gizmomap_group_find(map, "MESH_GGT_knife_preview") : nullptr;
  auto *preview = group ? static_cast<KnifePreview *>(group->customdata) : nullptr;
  if (!preview || preview->region != region || !preview->highlight) {
    return nullptr;
  }

  r_stale = true;
  wmWindow *win = CTX_wm_window(C);
  wmOperatorType *ot = WM_operatortype_find("MESH_OT_knife_tool", true);
  if (!preview->geometry || preview->highlight->xy != xy || !ot || !knife_preview_poll(C) ||
      !win->runtime->eventstate || win->runtime->eventstate->modifier ||
      WM_operator_find_modal_by_type(win, ot))
  {
    return nullptr;
  }

  /* The window's current keymodifier can already be the shortcut key itself. */
  wmEvent event = *win->runtime->eventstate;
  event.keymodifier = EVENT_NONE;
  BMEdge *edge = nullptr;
  knife_preview_query(C, *preview, xy, ot, event, KNIFE_LOOP_OFF,
                      [&](KnifeTool_OpData &data, const float2 &, bool, const bool endpoint) {
    KnifeHighlight current;
    if (!endpoint && knife_preview_highlight(C, data, xy, current) && current == *preview->highlight) {
      edge = data.curr.edge->e;
      r_object = data.objects[data.curr.ob_index];
      r_stale = false;
    }
  });
  return edge;
}

static void knife_preview_refresh(const bContext * /*C*/, wmGizmoGroup *group)
{
  if (group->customdata) {
    static_cast<KnifePreview *>(group->customdata)->geometry.reset();
  }
}

static void MESH_GGT_knife_preview(wmGizmoGroupType *type)
{
  type->name = "Knife First Point";
  type->idname = "MESH_GGT_knife_preview";
  type->gzmap_params.spaceid = SPACE_VIEW3D;
  type->gzmap_params.regionid = RGN_TYPE_WINDOW;
  type->poll = ED_gizmo_poll_or_unlink_delayed_from_tool;
  type->refresh = knife_preview_refresh;
  type->setup = [](const bContext *C, wmGizmoGroup *group) {
    auto *preview = MEM_new<KnifePreview>(__func__);
    preview->region = CTX_wm_region(C);
    preview->cursor = WM_paint_cursor_activate(
        SPACE_VIEW3D, RGN_TYPE_WINDOW, knife_preview_poll, knife_preview_draw, preview);
    group->customdata = preview;
    group->customdata_free = [](void *customdata) {
      auto *state = static_cast<KnifePreview *>(customdata);
      if (G_MAIN->wm.first()) {
        WM_paint_cursor_end(state->cursor);
      }
      MEM_delete(state);
    };
  };
}

/* Called only with a fresh preview hit. The caller owns the undo step and must
 * discard all cached element pointers after an attempted topology change. */
static bool knife_dissolve_highlighted(bContext *C, Object *object, BMEdge *edge)
{
  const View3D *view = CTX_wm_view3d(C);
  if (!view || !object || !edge || object->type != OB_MESH || !object->data ||
      !(object->mode & OB_MODE_EDIT) || ID_REAL_USERS(object->data) != 1 || ID_IS_LINKED(object) ||
      ID_IS_LINKED(object->data) || ID_IS_OVERRIDE_LIBRARY(object) ||
      ID_IS_OVERRIDE_LIBRARY(object->data) || !ID_IS_EDITABLE(object) ||
      !ID_IS_EDITABLE(object->data) || ed::mesh::isolate::active_session(view))
  {
    return false;
  }

  ViewLayer *layer = CTX_data_view_layer(C);
  BKE_view_layer_synced_ensure(*CTX_data_main(C), CTX_data_scene(C), layer);
  const Base *base = BKE_view_layer_base_find(layer, object);
  if (!base || !(base->flag & BASE_SELECTABLE) || !BKE_base_is_visible(view, base)) {
    return false;
  }

  BMEditMesh *em = BKE_editmesh_from_object(object);
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(object);
  if (!em || !bm || BMO_error_get(bm, nullptr, nullptr, nullptr)) {
    return false;
  }

  /* Preview can span multiple edit objects. Check membership without dereferencing
   * the supplied edge or assuming its element index is up to date. */
  BMIter iter;
  BMEdge *item;
  bool owned = false;
  BM_ITER_MESH (item, &iter, bm, BM_EDGES_OF_MESH) {
    if (item == edge) {
      owned = true;
      break;
    }
  }
  if (!owned || BM_elem_flag_test(edge, BM_ELEM_HIDDEN) || !BM_edge_is_contiguous(edge) ||
      edge->l->f == edge->l->radial_next->f ||
      !(len_squared_v3v3(edge->v1->co, edge->v2->co) > 0.0f))
  {
    return false;
  }

  /* The two directed loops traverse the shared edge in opposite directions.
   * Skipping each shared half-edge gives the exact ordered boundary of the join. */
  Vector<BMVert *> boundary;
  Set<BMVert *> seen;
  for (BMLoop *side : {edge->l, edge->l->radial_next}) {
    if (BM_elem_flag_test(side->f, BM_ELEM_HIDDEN) || side->f->len < 3 ||
        !(BM_face_calc_area(side->f) > 0.0f))
    {
      return false;
    }
    for (BMLoop *loop = side->next; loop != side; loop = loop->next) {
      if (BM_elem_flag_test(loop->v, BM_ELEM_HIDDEN) ||
          BM_elem_flag_test(loop->e, BM_ELEM_HIDDEN) || !is_finite_v3(loop->v->co) ||
          !seen.add(loop->v))
      {
        return false;
      }
      boundary.append(loop->v);
    }
  }
  if (BM_face_exists(boundary.data(), int(boundary.size()))) {
    return false;
  }

  const int verts = bm->totvert, edges = bm->totedge, faces = bm->totface;
  BMBackup backup = EDBM_redo_state_store(bm);
  BM_custom_loop_normals_to_vector_layer(bm);
  BMHeader *target = &edge->head;
  const bool dissolved = BMO_op_callf(bm,
                                       BMO_FLAG_DEFAULTS,
                                       "dissolve_edges edges=%eb use_verts=%b use_face_split=%b",
                                       &target,
                                       1,
                                       false,
                                       false);
  /* The operator can finish without joining anything. Never reuse the old edge
   * or face pointers here, even when the overall element counts look right. */
  BMFace *joined = nullptr;
  if (dissolved && !BMO_error_get(bm, nullptr, nullptr, nullptr) && bm->totvert == verts &&
      bm->totedge == edges - 1 && bm->totface == faces - 1)
  {
    joined = BM_face_exists(boundary.data(), int(boundary.size()));
  }
  const float area = joined ? BM_face_calc_area(joined) : 0.0f;
  const bool ok = area > 0.0f && std::isfinite(area);
  if (ok) {
    BM_custom_loop_normals_from_vector_layer(bm, false);
    EDBM_redo_state_free(&backup);
  }
  else {
    BMO_error_clear(bm);
    EDBM_redo_state_restore_and_free(&backup, em, bm, false);
  }
  EDBMUpdate_Params params{};
  params.calc_looptris = true;
  params.calc_normals = true;
  params.is_destructive = true;
  EDBM_update(id_cast<Mesh *>(object->data), &params);
  return ok;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Knife Operator
 * \{ */

/* Only the idle Maya tool can start this gesture. Leave modified bindings and
 * competing edit/view drags to their owners, including add-on keymap items. */
static bool knife_shift_slice_gesture(bContext *C, const wmEvent &event)
{
  if (event.type != LEFTMOUSE || event.val != KM_PRESS_DRAG || event.modifier != KM_SHIFT ||
      event.keymodifier || !ED_view3d_axismeld_maya_panel(C))
  {
    return false;
  }
  ScrArea *area = CTX_wm_area(C);
  int start[2];
  WM_event_drag_start_xy(&event, start);
  if (!area || BKE_area_find_region_xy(area, RGN_TYPE_ANY, start) != CTX_wm_region(C) ||
      BKE_area_find_region_xy(area, RGN_TYPE_ANY, event.xy) != CTX_wm_region(C))
  {
    return false;
  }

  wmWindowManager *wm = CTX_wm_manager(C);
  const wmKeyMap *tool = WM_keymap_find_all(
      wm, "3D View Tool: Edit Mesh, Knife", SPACE_VIEW3D, RGN_TYPE_WINDOW);
  if (!tool) {
    return false;
  }
  bool found = false;
  for (const wmKeyMapItem &item : tool->items) {
    if ((item.flag & KMI_INACTIVE) || !WM_event_match(&event, &item)) {
      continue;
    }
    if (found || item.id <= 0 || (item.flag & KMI_USER_MODIFIED) || !item.ptr ||
        !STREQ(item.idname, "MESH_OT_knife_tool") ||
        !RNA_boolean_get(item.ptr, "axismeld_shift_slice"))
    {
      return false;
    }
    found = true;
  }
  if (!found) {
    return false;
  }
  for (const char *name : {"Mesh", "Object Non-modal", "3D View", "3D View Generic",
                           "AxisMeld Hotbox", "Frames", "Screen", "Window"})
  {
    wmKeyMap *map = WM_keymap_find_all_spaceid_or_empty(wm, name, SPACE_VIEW3D, RGN_TYPE_WINDOW);
    if (!map || !WM_keymap_poll(C, map)) {
      continue;
    }
    for (const wmKeyMapItem &item : map->items) {
      if (!(item.flag & KMI_INACTIVE) && WM_event_match(&event, &item)) {
        return false;
      }
    }
  }
  return true;
}

/* Test the actual press, before any cursor snapping, on the knife's edit cage. */
static bool knife_shift_slice_face(KnifeTool_OpData &data, const wmEvent &event)
{
  if (!data.bvh.tree || BLI_bvhtree_get_len(data.bvh.tree) == 0) {
    return false;
  }
  float2 start;
  WM_event_drag_start_mval_fl(&event, data.region, start);
  float3 ray, direction, origin, end;
  if (!ED_view3d_win_to_ray_clipped_ex(
          data.vc.depsgraph, data.region, data.vc.v3d, start, true, ray, direction, origin, end))
  {
    return false;
  }
  float distance = math::length(end - origin);
  BMFace *face = knife_bvh_raycast(&data, origin, direction, 0.0f, &distance, nullptr, nullptr);
  return face && !BM_elem_flag_test(face, BM_ELEM_HIDDEN) &&
         (!data.only_select || BM_elem_flag_test(face, BM_ELEM_SELECT));
}

/* Preserve both fallback actions: the native menu and the preset's Delete Selected.
 * Key overrides and add-on accelerators always run on their original route. */
static bool knife_dissolve_binding(bContext *C, const wmEvent &event)
{
  wmWindowManager *wm = CTX_wm_manager(C);
  const wmKeyMap *tool = WM_keymap_find_all(
      wm, "3D View Tool: Edit Mesh, Knife", SPACE_VIEW3D, RGN_TYPE_WINDOW);
  if (!tool || (tool->flag & KEYMAP_USER_MODIFIED)) {
    return false;
  }
  bool found = false;
  for (const wmKeyMapItem &item : tool->items) {
    if ((item.flag & KMI_INACTIVE) || !WM_event_match(&event, &item)) {
      continue;
    }
    if (found || item.id <= 0 || (item.flag & KMI_USER_MODIFIED) ||
        !STREQ(item.idname, "MESH_OT_axismeld_knife_dissolve"))
    {
      return false;
    }
    found = true;
  }
  if (!found) {
    return false;
  }
  bool fallback = false;
  for (const char *name : {"Mesh", "Object Non-modal", "3D View", "3D View Generic",
                           "AxisMeld Hotbox", "Frames", "Screen", "Window"})
  {
    wmKeyMap *map = WM_keymap_find_all_spaceid_or_empty(wm, name, SPACE_VIEW3D, RGN_TYPE_WINDOW);
    if (!map || !WM_keymap_poll(C, map)) {
      continue;
    }
    for (const wmKeyMapItem &item : map->items) {
      if ((item.flag & KMI_INACTIVE) || !WM_event_match(&event, &item)) {
        continue;
      }
      if (fallback || !STREQ(name, "Mesh") || item.id <= 0 ||
          (item.flag & KMI_USER_MODIFIED) || !item.ptr)
      {
        return false;
      }
      const bool menu = STREQ(item.idname, "WM_OT_call_menu") &&
                        RNA_string_get(item.ptr, "name") == "VIEW3D_MT_edit_mesh_delete";
      const bool direct = event.type == EVT_DELKEY && STREQ(item.idname, "WM_OT_axismeld_command") &&
                          RNA_string_get(item.ptr, "command") == "edit.delete";
      if (!menu && !direct) {
        return false;
      }
      fallback = true;
    }
  }
  return fallback;
}

static bool knife_dissolve_poll(bContext *C)
{
  if ((U.flag & USER_AXISMELD_BLENDER_UI) || !knife_preview_poll(C) ||
      !ED_view3d_axismeld_maya_panel(C))
  {
    return false;
  }
  wmOperatorType *knife = WM_operatortype_find("MESH_OT_knife_tool", true);
  return knife && !WM_operator_find_modal_by_type(CTX_wm_window(C), knife);
}

static wmOperatorStatus knife_dissolve_invoke(bContext *C,
                                              wmOperator * /*op*/,
                                              const wmEvent *event)
{
  ARegion *region = CTX_wm_region(C);
  if (!ELEM(event->type, EVT_BACKSPACEKEY, EVT_DELKEY) || event->val != KM_PRESS ||
      event->modifier || event->keymodifier || !region || region->regiontype != RGN_TYPE_WINDOW ||
      BKE_area_find_region_xy(CTX_wm_area(C), RGN_TYPE_ANY, event->xy) != region ||
      !knife_dissolve_binding(C, *event))
  {
    return OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH;
  }
  if (event->flag & WM_EVENT_IS_REPEAT) {
    return OPERATOR_CANCELLED;
  }

  wmGizmoMap *map = region->runtime->gizmo_map;
  wmGizmoGroup *group = map ? WM_gizmomap_group_find(map, "MESH_GGT_knife_preview") : nullptr;
  Object *object = nullptr;
  bool stale = false;
  BMEdge *edge = group ? knife_highlighted_edge(C, int2(event->xy), object, stale) : nullptr;
  if (stale) {
    /* The user saw a different edge. Never fall through to deleting a selection. */
    ED_region_tag_redraw(region);
    return OPERATOR_CANCELLED;
  }
  if (!object || !edge) {
    return OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH;
  }

  /* Neither a successful join nor a rollback may leave borrowed geometry in the cursor. */
  knife_preview_refresh(C, group);
  const bool changed = knife_dissolve_highlighted(C, object, edge);
  ED_region_tag_redraw(region);
  return changed ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
}

void MESH_OT_axismeld_knife_dissolve(wmOperatorType *ot)
{
  ot->name = "Dissolve Highlighted Edge";
  ot->idname = "MESH_OT_axismeld_knife_dissolve";
  ot->description = "Join the faces on the highlighted Multi-Cut edge without removing its vertices";
  ot->poll = knife_dissolve_poll;
  ot->invoke = knife_dissolve_invoke;
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO;
}

static wmOperatorStatus knifetool_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  const int loop = RNA_enum_get(op->ptr, "axismeld_insert_loop");
  const bool quick_slice = RNA_boolean_get(op->ptr, "axismeld_quick_slice");
  const bool shift_slice = RNA_boolean_get(op->ptr, "axismeld_shift_slice");
  if ((loop || quick_slice || shift_slice) &&
      ((U.flag & USER_AXISMELD_BLENDER_UI) || !knife_preview_poll(C) ||
       WM_operator_find_modal_by_type(CTX_wm_window(C), op->type) ||
       (quick_slice && (loop || event->type != MIDDLEMOUSE || event->val != KM_PRESS_DRAG)) ||
       (shift_slice && (loop || quick_slice || !knife_shift_slice_gesture(C, *event)))))
  {
    return OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH;
  }
  const bool only_select = RNA_boolean_get(op->ptr, "only_selected");
  const bool cut_through = !RNA_boolean_get(op->ptr, "use_occlude_geometry");
  const bool xray = !RNA_boolean_get(op->ptr, "xray");
  const int visible_measurements = RNA_enum_get(op->ptr, "visible_measurements");
  const int angle_snapping = RNA_enum_get(op->ptr, "angle_snapping");
  const bool wait_for_input = RNA_boolean_get(op->ptr, "wait_for_input");
  const float angle_snapping_increment = RAD2DEGF(
      RNA_float_get(op->ptr, "angle_snapping_increment"));

  ViewContext vc = em_setup_viewcontext(C);

  if (wmGizmoMap *map = vc.region->runtime->gizmo_map) {
    if (wmGizmoGroup *group = WM_gizmomap_group_find(map, "MESH_GGT_knife_preview")) {
      knife_preview_refresh(C, group);
    }
  }

  Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode_unique_data(
      *vc.bmain, vc.scene, vc.view_layer, vc.v3d);
  KnifeIsolation isolation;
  if (!isolation.capture(vc, objects)) {
    BKE_report(op->reports, RPT_WARNING, "Isolated geometry changed, restart the cut");
    return OPERATOR_CANCELLED;
  }

  /* alloc new customdata */
  KnifeTool_OpData *kcd = MEM_new<KnifeTool_OpData>(__func__);
  op->customdata = kcd;
  kcd->isolation = std::move(isolation);
  knifetool_init(&vc,
                 kcd,
                 std::move(objects),
                 only_select,
                 cut_through,
                 xray,
                 visible_measurements,
                 angle_snapping,
                 angle_snapping_increment,
                 true);
  const ScrArea *area = CTX_wm_area(C);
  const bool first_click = !wait_for_input && event->type == LEFTMOUSE &&
                           event->val == KM_PRESS && !event->modifier && area &&
                           area->runtime.tool && STREQ(area->runtime.tool->idname, "builtin.knife");
  knife_axismeld_step_init(*kcd, op->ptr, first_click);
  if ((first_click || loop) && kcd->axismeld_edge_snap && ED_view3d_axismeld_maya_panel(C)) {
    knife_marker_colors(kcd->colors, op->ptr);
    kcd->axismeld_cut_segments = RNA_int_get(op->ptr, "axismeld_cut_segments");
    kcd->axismeld_loop_flow = RNA_float_get(op->ptr, "axismeld_loop_flow");
  }
  if ((first_click || loop) && !quick_slice && kcd->axismeld_edge_snap &&
      !(U.flag & USER_AXISMELD_BLENDER_UI) &&
      RNA_boolean_get(op->ptr, "axismeld_set_cut_smoothing"))
  {
    kcd->axismeld_smoothing_angle = RNA_float_get(op->ptr, "axismeld_smoothing_angle");
  }
  /* Balance the cursor restore in knifetool_exit_ex, including the one-shot path. */
  WM_cursor_modal_set(CTX_wm_window(C), WM_CURSOR_KNIFE);
  if (loop) {
    const bool inserted = knife_loop_insert(
        *kcd, float2(float(event->mval[0]), float(event->mval[1])), loop);
    knifetool_exit(op);
    return inserted ? OPERATOR_FINISHED : (OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH);
  }
  if (kcd->axismeld_snap_divisions && op->type->modalkeymap) {
    const wmKeyMap *map = WM_keymap_active(CTX_wm_manager(C), op->type->modalkeymap);
    kcd->reposition.enabled = map && !(map->flag & KEYMAP_USER_MODIFIED);
    kcd->axismeld_can_restart = first_click && !quick_slice && !shift_slice &&
                                 kcd->reposition.enabled && ED_view3d_axismeld_maya_panel(C);
    kcd->axismeld_maya_modifiers = first_click && kcd->reposition.enabled &&
                                     RNA_boolean_get(op->ptr, "axismeld_maya_modifiers");
    if ((kcd->axismeld_can_restart || quick_slice || shift_slice) &&
        RNA_boolean_get(op->ptr, "axismeld_maya_modifiers"))
    {
      knife_point_snap_init(C, *kcd, map, *event);
    }
  }

  kcd->slice.visible_only = RNA_boolean_get(op->ptr, "axismeld_slice_visible_only");
  RNA_float_get_array(op->ptr, "axismeld_extract_offset", kcd->slice.offset);
  if (((quick_slice || shift_slice) && !kcd->reposition.enabled) ||
      (shift_slice && !knife_shift_slice_face(*kcd, *event)))
  {
    knifetool_exit(op);
    return OPERATOR_CANCELLED | OPERATOR_PASS_THROUGH;
  }
  if (only_select) {
    bool faces_selected = false;
    for (Object *obedit : kcd->objects) {
      const BMesh *bm = BKE_editmesh_bmesh_get(obedit);
      if (bm->totfacesel != 0) {
        faces_selected = true;
      }
    }

    if (!faces_selected) {
      BKE_report(op->reports, RPT_ERROR, "Selected faces required");
      knifetool_cancel(C, op);
      return OPERATOR_CANCELLED;
    }
  }

  op->flag |= OP_IS_MODAL_CURSOR_REGION;

  /* Add a modal handler for this operator - handles loop selection. */
  WM_modal_tool_handoff_set(
      WM_event_add_modal_handler(C, op), [](wmOperator *step, int modal_action) {
        auto *data = static_cast<KnifeTool_OpData *>(step->customdata);
        if (data->step_edge || ED_numinput_is_editing_expression(data->num) ||
            (modal_action == KNF_MODAL_CYCLE_ANGLE_SNAP_EDGE && data->angle_snapping &&
             data->angle_snapping_mode == KNF_CONSTRAIN_ANGLE_MODE_RELATIVE &&
             data->snap_ref_edges_count))
        {
          return wmToolHandoff::Keep;
        }
        if (data->slice.active) {
          if (data->slice.button) {
            return wmToolHandoff::Keep;
          }
          return data->slice.valid && knife_points_same_view(*data) ? wmToolHandoff::Confirm :
                                                                     wmToolHandoff::Discard;
        }
        if (data->reposition.original) {
          return data->reposition.anchors.size() > 1 ? wmToolHandoff::Confirm :
                                                        wmToolHandoff::Discard;
        }
        return knife_has_cut_segment(data) ? wmToolHandoff::Confirm : wmToolHandoff::Discard;
      },
      [](const wmOperator *step, const wmKeyMapItem &item) -> short {
        const auto *data = static_cast<const KnifeTool_OpData *>(step->customdata);
        if (STREQ(item.idname, "WM_OT_axismeld_command") &&
            !ED_numinput_is_editing_expression(data->num))
        {
          const std::string command = RNA_string_get(item.ptr, "command");
          if (ELEM(command, "edit.duplicate", "mesh.duplicate_whole")) {
            return KNF_MODAL_DUPLICATE_OBJECT;
          }
        }
        return 0;
      },
      {knife_workspace_change, knife_workspace_refresh});

  if (quick_slice || shift_slice) {
    float2 start;
    WM_event_drag_start_mval_fl(event, kcd->region, start);
    copy_m4_m4(kcd->reposition.matrix, kcd->vc.rv3d->persmat);
    kcd->reposition.width = kcd->region->winx;
    kcd->reposition.height = kcd->region->winy;
    knife_slice_begin(
        *kcd, start, float2(float(event->mval[0]), float(event->mval[1])), quick_slice);
  }
  else if (!wait_for_input) {
    /* Avoid copy-paste logic. */
    wmEvent event_modal{};
    event_modal.prev_val = KM_NOTHING;
    event_modal.type = EVT_MODAL_MAP;
    event_modal.val = KNF_MODAL_ADD_CUT;

    copy_v2_v2_int(event_modal.mval, event->mval);

    wmOperatorStatus retval = knifetool_modal(C, op, &event_modal);
    OPERATOR_RETVAL_CHECK(retval);
    if (retval != OPERATOR_RUNNING_MODAL) {
      return retval;
    }
    if (first_click) {
      knife_slice_arm_start(*kcd, float2(float(event->mval[0]), float(event->mval[1])), *event);
    }
  }

  knife_update_header(C, op, kcd);

  return OPERATOR_RUNNING_MODAL;
}

void MESH_OT_knife_tool(wmOperatorType *ot)
{
  /* Description. */
  ot->name = "Knife Topology Tool";
  ot->idname = "MESH_OT_knife_tool";
  ot->description = "Cut new topology";

  /* Callbacks. */
  ot->invoke = knifetool_invoke;
  ot->modal = knifetool_modal;
  ot->cancel = knifetool_cancel;
  ot->poll = ED_operator_editmesh_view3d;

  /* Flags. */
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO | OPTYPE_BLOCKING;

  /* Properties. */
  PropertyRNA *prop;
  static const EnumPropertyItem loop_modes[] = {
      {KNIFE_LOOP_OFF, "OFF", 0, "Cut", ""},
      {KNIFE_LOOP_POINTER, "POINTER", 0, "Loop at Pointer", ""},
      {KNIFE_LOOP_CENTER, "CENTER", 0, "Loop at Midpoint", ""},
      {KNIFE_LOOP_STEP, "STEP", 0, "Loop at Edge Step", ""},
      {0, nullptr, 0, nullptr, nullptr},
  };
  prop = RNA_def_enum(ot->srna,
                      "axismeld_insert_loop",
                      loop_modes,
                      KNIFE_LOOP_OFF,
                      "Insert Edge Loop",
                      "Insert a loop before placing cut points");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna,
                         "axismeld_quick_slice",
                         false,
                         "Quick Slice",
                         "Drag to slice through the mesh and release to confirm");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna,
                         "axismeld_shift_slice",
                         false,
                         "Adjustable Face Slice",
                         "Shift-drag from a face before the first cut to position an adjustable slice");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna,
                         "axismeld_slice_clicks",
                         true,
                         "Two-Click Slice",
                         "Click empty space on opposite sides of the mesh to place a slice plane");
  RNA_def_property_flag(prop, PROP_HIDDEN);
  prop = RNA_def_float_vector_xyz(ot->srna,
                                  "axismeld_extract_offset",
                                  3,
                                  nullptr,
                                  -1.0e6f,
                                  1.0e6f,
                                  "Extract Offset",
                                  "World offset for Extract Faces on an adjustable slice",
                                  -10.0f,
                                  10.0f);
  RNA_def_property_subtype(prop, PROP_TRANSLATION);
  RNA_def_property_flag(prop, PROP_HIDDEN);
  prop = RNA_def_boolean(ot->srna,
                         "axismeld_slice_visible_only",
                         false,
                         "Slice Visible Faces Only",
                         "Use the Knife visibility test instead of cutting through the mesh");
  RNA_def_property_flag(prop, PROP_HIDDEN);
  static const EnumPropertyItem axismeld_snap_steps[] = {
      {2, "HALF", 0, "50%", ""},
      {4, "QUARTER", 0, "25%", ""},
      {5, "FIFTH", 0, "20%", ""},
      {10, "TENTH", 0, "10%", ""},
      {20, "TWENTIETH", 0, "5%", ""},
      {KNIFE_AXISMELD_CUSTOM_STEP, "CUSTOM", 0, "Custom", ""},
      {KNIFE_AXISMELD_PERCENT_STEP, "PERCENT", 0, "Percentage", ""},
      {0, nullptr, 0, nullptr, nullptr},
  };
  static const EnumPropertyItem visible_measurements_items[] = {
      {KNF_MEASUREMENT_NONE, "NONE", 0, "None", "Show no measurements"},
      {KNF_MEASUREMENT_BOTH, "BOTH", 0, "Both", "Show both distances and angles"},
      {KNF_MEASUREMENT_DISTANCE, "DISTANCE", 0, "Distance", "Show just distance measurements"},
      {KNF_MEASUREMENT_ANGLE, "ANGLE", 0, "Angle", "Show just angle measurements"},
      {0, nullptr, 0, nullptr, nullptr},
  };

  static const EnumPropertyItem angle_snapping_items[] = {
      {KNF_CONSTRAIN_ANGLE_MODE_NONE, "NONE", 0, "None", "No angle snapping"},
      {KNF_CONSTRAIN_ANGLE_MODE_SCREEN, "SCREEN", 0, "Screen", "Screen space angle snapping"},
      {KNF_CONSTRAIN_ANGLE_MODE_RELATIVE,
       "RELATIVE",
       0,
       "Relative",
       "Angle snapping relative to the previous cut edge"},
      {0, nullptr, 0, nullptr, nullptr},
  };

  RNA_def_boolean(ot->srna,
                  "use_occlude_geometry",
                  true,
                  "Occlude Geometry",
                  "Only cut the front most geometry");
  RNA_def_boolean(ot->srna, "only_selected", false, "Only Selected", "Only cut selected geometry");
  RNA_def_boolean(ot->srna, "xray", true, "X-Ray", "Show cuts hidden by geometry");
  prop = RNA_def_enum(ot->srna,
                      "axismeld_snap_step",
                      axismeld_snap_steps,
                      4,
                      "Edge Snap Step",
                      "Snap to interior edge steps while holding the midpoint snap key");
  RNA_def_property_flag(prop, PROP_HIDDEN);
  prop = RNA_def_int(ot->srna,
                     "axismeld_snap_divisions",
                     3,
                     2,
                     100,
                     "Edge Divisions",
                     "Snap to the nearest interior division without adding extra cuts",
                     2,
                     100);
  RNA_def_property_flag(prop, PROP_HIDDEN);
  prop = RNA_def_float(ot->srna,
                       "axismeld_snap_percent_value",
                       25.0f,
                       1.0f,
                       99.0f,
                       "Stored Edge Step Percentage",
                       "Step used only in percentage mode",
                       1.0f,
                       99.0f);
  RNA_def_property_flag(prop, PROP_HIDDEN);
  prop = RNA_def_property(ot->srna, "axismeld_snap_percent", PROP_FLOAT, PROP_PERCENTAGE);
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  RNA_def_property_float_default(prop, 25.0f);
  RNA_def_property_range(prop, 1.0f, 99.0f);
  RNA_def_property_ui_range(prop, 1.0f, 99.0f, 1.0f, 2);
  RNA_def_property_ui_text(prop, "Edge Snap Step", "Percentage of edge length between snap points");
  RNA_def_property_float_funcs_runtime(
      prop, knife_snap_percent_get, knife_snap_percent_set, nullptr, nullptr, nullptr);
  prop = RNA_def_boolean(ot->srna,
                         "axismeld_maya_modifiers",
                         true,
                         "Maya Cut Modifiers",
                         "After the first point, use Shift for edge steps and Ctrl to ignore snapping");
  RNA_def_property_flag(prop, PROP_HIDDEN);
  prop = RNA_def_float(ot->srna,
                       "axismeld_loop_flow",
                       0.0f,
                       0.0f,
                       1.0f,
                       "Loop Edge Flow",
                       "Fit a new loop to neighboring curvature. Unsupported strips stay straight",
                       0.0f,
                       1.0f);
  RNA_def_property_subtype(prop, PROP_FACTOR);
  RNA_def_property_flag(prop, PROP_HIDDEN);
  prop = RNA_def_int(ot->srna,
                     "axismeld_cut_segments",
                     1,
                     1,
                     32,
                     "New Edge Segments",
                     "Divide each new Multi-Cut or inserted loop edge into equal segments",
                     1,
                     8);
  RNA_def_property_flag(prop, PROP_HIDDEN);
  prop = RNA_def_boolean(ot->srna,
                         "axismeld_set_cut_smoothing",
                         false,
                         "Set New Edge Smoothing",
                         "Set sharpness only on new Multi-Cut and inserted loop edges");
  RNA_def_property_flag(prop, PROP_HIDDEN);
  prop = RNA_def_float(ot->srna,
                       "axismeld_smoothing_angle",
                       DEG2RADF(180.0f),
                       0.0f,
                       DEG2RADF(180.0f),
                       "Smoothing Angle",
                       "Smooth new edges up to this face angle, with 0 degrees always sharp "
                       "and 180 degrees always smooth. Face shading stays unchanged",
                       0.0f,
                       DEG2RADF(180.0f));
  RNA_def_property_subtype(prop, PROP_ANGLE);
  RNA_def_property_flag(prop, PROP_HIDDEN);
  for (const auto &item : knife_marker_defaults) {
    prop = RNA_def_float_color(
        ot->srna, item.id, 3, item.rgb, 0.0f, 1.0f, item.name, "Multi-Cut preview color", 0.0f, 1.0f);
    RNA_def_property_subtype(prop, PROP_COLOR_GAMMA);
    RNA_def_property_flag(prop, PROP_HIDDEN);
  }
  prop = RNA_def_boolean(
      ot->srna, "axismeld_expand_loop", false, "Loop & Edge Divisions", "Show loop and division settings");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_boolean(
      ot->srna, "axismeld_expand_slice", false, "Slice", "Show slice settings");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_boolean(
      ot->srna, "axismeld_expand_preview", false, "Preview", "Show preview settings");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_boolean(
      ot->srna, "axismeld_expand_more", false, "More Options", "Show additional settings and shortcuts");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);

  prop = RNA_def_boolean(ot->srna,
                         "axismeld_snap_first",
                         false,
                         "Snap First Point to Step",
                         "Use the edge step for the hover preview and first plain left click only");
  RNA_def_property_flag(prop, PROP_HIDDEN);

  prop = RNA_def_enum(ot->srna,
                      "visible_measurements",
                      visible_measurements_items,
                      KNF_MEASUREMENT_NONE,
                      "Measurements",
                      "Visible distance and angle measurements");
  RNA_def_property_translation_context(prop, BLT_I18NCONTEXT_ID_MESH);

  prop = RNA_def_enum(ot->srna,
                      "angle_snapping",
                      angle_snapping_items,
                      KNF_CONSTRAIN_ANGLE_MODE_NONE,
                      "Angle Snapping",
                      "Angle snapping mode");
  RNA_def_property_translation_context(prop, BLT_I18NCONTEXT_ID_MESH);

  prop = RNA_def_float(ot->srna,
                       "angle_snapping_increment",
                       DEG2RADF(KNIFE_DEFAULT_ANGLE_SNAPPING_INCREMENT),
                       DEG2RADF(KNIFE_MIN_ANGLE_SNAPPING_INCREMENT),
                       DEG2RADF(KNIFE_MAX_ANGLE_SNAPPING_INCREMENT),
                       "Angle Snap Increment",
                       "The angle snap increment used when in constrained angle mode",
                       DEG2RADF(KNIFE_MIN_ANGLE_SNAPPING_INCREMENT),
                       DEG2RADF(KNIFE_MAX_ANGLE_SNAPPING_INCREMENT));
  RNA_def_property_subtype(prop, PROP_ANGLE);

  prop = RNA_def_boolean(ot->srna, "wait_for_input", true, "Wait for Input", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);

  WM_gizmogrouptype_append(MESH_GGT_knife_preview);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Knife tool as a utility function
 *
 * Can be used for internal slicing operations.
 * \{ */

static bool edbm_mesh_knife_point_isect(const Span<Array<float2>> polys, const float2 cent_ss)
{
  int isect = 0;

  for (const Array<float2> &poly : polys) {
    isect += int(math::isect_point_poly(cent_ss, poly.as_span().drop_back(1)));
  }

  if (isect % 2) {
    return true;
  }
  return false;
}

void EDBM_mesh_knife(ViewContext *vc,
                     const Span<Object *> objects,
                     const Span<Array<float2>> polys,
                     bool use_tag,
                     bool cut_through)
{
  KnifeTool_OpData *kcd;

  /* Init. */
  {
    const bool only_select = false;
    const bool is_interactive = false; /* Can enable for testing. */
    const bool xray = false;
    const int visible_measurements = KNF_MEASUREMENT_NONE;
    const int angle_snapping = KNF_CONSTRAIN_ANGLE_MODE_NONE;
    const float angle_snapping_increment = KNIFE_DEFAULT_ANGLE_SNAPPING_INCREMENT;

    kcd = MEM_new<KnifeTool_OpData>(__func__);

    knifetool_init(vc,
                   kcd,
                   {objects},
                   only_select,
                   cut_through,
                   xray,
                   visible_measurements,
                   angle_snapping,
                   angle_snapping_increment,
                   is_interactive);

    kcd->ignore_edge_snapping = true;
    kcd->ignore_vert_snapping = true;
  }

  /* Execute. */
  {
    knife_recalc_ortho(kcd);

    for (const Array<float2> &poly : polys) {
      knife_start_cut(kcd, poly[0]);
      kcd->mode = MODE_DRAGGING;

      for (const float2 &mval : poly.as_span().drop_front(1)) {
        knifetool_update_mval(kcd, mval);
        knife_add_cut(kcd);
      }

      knife_finish_cut(kcd);
      kcd->mode = MODE_IDLE;
    }
  }

  /* Finish. */
  {
    /* See #knifetool_finish_ex for why multiple passes are needed. */
    for (int ob_index : kcd->objects.index_range()) {
      Object *ob = kcd->objects[ob_index];
      BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);

      if (use_tag) {
        BM_mesh_elem_hflag_enable_all(bm, BM_EDGE, BM_ELEM_TAG, false);
      }

      knifetool_finish_single_pre(kcd, ob_index);
    }

    for (Object *ob : kcd->objects) {
      BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);

      /* Tag faces inside! */
      if (use_tag) {
        BMEdge *e;
        BMIter iter;
        bool keep_search;

/* Use face-loop tag to store if we have intersected. */
#define F_ISECT_IS_UNKNOWN(f) BM_elem_flag_test(BM_FACE_FIRST_LOOP(f), BM_ELEM_TAG)
#define F_ISECT_SET_UNKNOWN(f) BM_elem_flag_enable(BM_FACE_FIRST_LOOP(f), BM_ELEM_TAG)
#define F_ISECT_SET_OUTSIDE(f) BM_elem_flag_disable(BM_FACE_FIRST_LOOP(f), BM_ELEM_TAG)
        {
          BMFace *f;
          BM_ITER_MESH (f, &iter, bm, BM_FACES_OF_MESH) {
            F_ISECT_SET_UNKNOWN(f);
            BM_elem_flag_disable(f, BM_ELEM_TAG);
          }
        }

        /* Tag all faces linked to cut edges. */
        BM_ITER_MESH (e, &iter, bm, BM_EDGES_OF_MESH) {
          /* Check are we tagged?, then we are an original face. */
          if (BM_elem_flag_test(e, BM_ELEM_TAG)) {
            continue;
          }

          BMFace *f;
          BMIter fiter;
          BM_ITER_ELEM (f, &fiter, e, BM_FACES_OF_EDGE) {
            float cent[3], cent_ss[2];
            BM_face_calc_point_in_face(f, cent);
            mul_m4_v3(ob->object_to_world().ptr(), cent);
            knife_project_v2(kcd, cent, cent_ss);
            if (edbm_mesh_knife_point_isect(polys, cent_ss)) {
              BM_elem_flag_enable(f, BM_ELEM_TAG);
            }
          }
        }

        /* Expand tags for faces which are not cut, but are inside the polys. */
        do {
          BMFace *f;
          keep_search = false;
          BM_ITER_MESH (f, &iter, bm, BM_FACES_OF_MESH) {
            if (BM_elem_flag_test(f, BM_ELEM_TAG) || !F_ISECT_IS_UNKNOWN(f)) {
              continue;
            }

            /* Am I connected to a tagged face via an un-tagged edge
             * (ie, not across a cut)? */
            BMLoop *l_first = BM_FACE_FIRST_LOOP(f);
            BMLoop *l_iter = l_first;
            bool found = false;

            do {
              if (BM_elem_flag_test(l_iter->e, BM_ELEM_TAG) != false) {
                /* Now check if the adjacent faces is tagged. */
                BMLoop *l_radial_iter = l_iter->radial_next;
                if (l_radial_iter != l_iter) {
                  do {
                    if (BM_elem_flag_test(l_radial_iter->f, BM_ELEM_TAG)) {
                      found = true;
                    }
                  } while ((l_radial_iter = l_radial_iter->radial_next) != l_iter &&
                           (found == false));
                }
              }
            } while ((l_iter = l_iter->next) != l_first && (found == false));

            if (found) {
              float cent[3], cent_ss[2];
              BM_face_calc_point_in_face(f, cent);
              mul_m4_v3(ob->object_to_world().ptr(), cent);
              knife_project_v2(kcd, cent, cent_ss);
              if ((kcd->cut_through ||
                   point_is_visible(kcd, cent, cent_ss, reinterpret_cast<BMElem *>(f))) &&
                  edbm_mesh_knife_point_isect(polys, cent_ss))
              {
                BM_elem_flag_enable(f, BM_ELEM_TAG);
                keep_search = true;
              }
              else {
                /* Don't lose time on this face again, set it as outside. */
                F_ISECT_SET_OUTSIDE(f);
              }
            }
          }
        } while (keep_search);

#undef F_ISECT_IS_UNKNOWN
#undef F_ISECT_SET_UNKNOWN
#undef F_ISECT_SET_OUTSIDE
      }
    }

    for (Object *ob : kcd->objects) {
      /* Defer freeing data until the BVH tree is finished with, see: #point_is_visible and
       * the docstring for #knifetool_finish_single_post. */
      knifetool_finish_single_post(kcd, ob);
    }

    knifetool_exit_ex(kcd);
    kcd = nullptr;
  }
}

/** \} */

}  // namespace blender
