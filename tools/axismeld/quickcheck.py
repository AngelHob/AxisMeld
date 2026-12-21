# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the standalone onboarding checks without a Blender installation."""

import argparse
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
CHECKS = (
    ("tools/axismeld/installer/test_build.py",),
    ("tools/axismeld/installer/test_verify_upgrade.py",),
    ("tests/python/axismeld_windows_delivery_test.py",),
    ("tests/python/axismeld_delivery_targets_test.py",),
    ("tests/python/axismeld_workflows_test.py",),
    ("tests/python/axismeld_shelf_config_test.py",),
    ("tests/python/axismeld_cloud_retirement_test.py",),
    ("tests/python/axismeld_shelf_separator_test.py",),
    ("tests/python/axismeld_shelf_duplicate_test.py",),
    ("tests/python/axismeld_animation_render_test.py",),
    ("tests/python/axismeld_help_feedback_test.py",),
    ("tests/python/axismeld_crash_report_test.py",),
    ("tests/python/axismeld_render_engine_test.py",),
    ("tests/python/axismeld_workspace_config_test.py",),
    ("tests/python/axismeld_workspace_presets_test.py",),
    ("tests/python/axismeld_menubar_integration_test.py",),
    ("tests/python/axismeld_exchange_test.py",),
    ("tests/python/axismeld_exchange_ui_test.py",),
    ("tests/python/axismeld_direct_test.py",),
    ("tests/python/axismeld_max_read_test.py",),
    ("tests/python/axismeld_max_instances_test.py",),
    ("tests/python/axismeld_max_mesh_patch_test.py",),
    ("tests/python/axismeld_max_reference_test.py",),
    ("tests/python/axismeld_max_xref_view_test.py",),
    ("tests/python/axismeld_max_xref_texture_test.py",),
    ("tests/python/axismeld_max_corner_normals_test.py",),
    ("tests/python/axismeld_max_named_sets_test.py",),
    ("tests/python/axismeld_max_set_guard_test.py",),
    ("tests/python/axismeld_max_subobject_sets_test.py",),
    ("tests/python/axismeld_max_component_import_test.py",),
    ("tests/python/axismeld_max_component_labels_test.py",),
    ("tests/python/axismeld_max_component_binding_test.py",),
    ("tests/python/axismeld_max_component_route_test.py",),
    ("tests/python/axismeld_max_subobject_edits_test.py",),
    ("tests/python/axismeld_max_quick_sets_test.py",),
    ("tests/python/axismeld_maya_quick_sets_test.py",),
    ("tests/python/axismeld_maya_mesh_patch_test.py",),
    ("tests/python/axismeld_maya_reference_test.py",),
    ("tests/python/axismeld_maya_isolate_sets_test.py",),
    ("tests/python/axismeld_bookmark_names_test.py",),
    ("tests/python/axismeld_face_bookmark_bindings_test.py",),
    ("tests/python/axismeld_face_bookmark_integrity_test.py",),
    ("tests/python/axismeld_face_bookmark_members_test.py",),
    ("tests/python/axismeld_excluded_sets_test.py",),
    ("tests/python/axismeld_face_bookmark_history_test.py",),
    ("tests/python/axismeld_face_bookmark_toggle_test.py",),
    ("tests/python/axismeld_bookmark_interop_test.py",),
    ("tests/python/axismeld_face_bookmark_visible_test.py",),
    ("tests/python/axismeld_delete_impact_test.py",),
    ("tests/python/axismeld_face_bookmark_worker_test.py",),
    ("tests/python/axismeld_maya_bookmark_guard_test.py",),
    ("tests/python/axismeld_maya_config_test.py",),
    ("tests/python/axismeld_isolate_exchange_local_test.py",),
    ("tests/python/axismeld_isolate_bindings_test.py",),
    ("tests/python/axismeld_maya_name_conflict.py",),
    ("tests/python/axismeld_hud_test.py",),
    ("tests/python/axismeld_channel_actions_test.py",),
    ("tests/python/axismeld_channel_targets_test.py",),
    ("tests/python/axismeld_common_header_test.py",),
    ("tests/python/axismeld_prepare_nurbs_proto_test.py",),
    ("tests/python/axismeld_uv_recovery_test.py",),
    ("tests/python/axismeld_time_slider_test.py",),
    ("tests/python/axismeld_time_bookmarks_test.py",),
    ("tests/python/axismeld_hotbox_lists_test.py",),
    ("tests/python/axismeld_hotbox_sets_test.py",),
    ("tests/python/axismeld_append_preview_test.py",),
    ("tests/python/axismeld_modeling_registry_test.py",),
    ("tools/axismeld/build_modeling_coverage.py", "--check-native"),
    ("tests/python/axismeld_maya_menu_binding_test.py",),
    ("tests/python/axismeld_workspace_menu_catalog_test.py",),
    ("tests/python/axismeld_outliner_flow_test.py",),
    ("tests/python/axismeld_set_management_test.py",),
    ("tests/python/axismeld_set_continuity_test.py",),
    ("tests/python/axismeld_quick_sets_test.py",),
    ("tests/python/axismeld_duplicate_identity_test.py",),
    ("tests/python/axismeld_component_duplicate_test.py",),
    ("tests/python/axismeld_partition_validation.py",),
    ("tests/python/axismeld_partition_transfer.py",),
    ("tests/python/axismeld_join_boundary_test.py",),
    ("tests/python/axismeld_join_objects_test.py",),
    ("tests/python/axismeld_join_validation_test.py",),
    ("tests/python/axismeld_mesh_points_test.py",),
    ("tests/python/axismeld_edit_points_test.py",),
    ("tests/python/axismeld_descendant_points_test.py",),
    ("tests/python/axismeld_check_isolation_test.py",),
    ("tests/python/axismeld_check_knife_test.py",),
    ("tests/python/axismeld_check_interactions_test.py",),
    ("tests/python/axismeld_masked_audit_test.py",),
    ("tests/python/axismeld_component_labels_test.py",),
    ("tests/python/axismeld_component_snapshot_test.py",),
    ("tests/python/axismeld_graph_flow_test.py",),
    ("tests/python/axismeld_view_isolation_test.py",),
    ("tests/python/axismeld_isolation_source_test.py",),
    ("tests/python/axismeld_isolation_consistency.py",),
    ("tests/python/axismeld_view_bookmarks_test.py",),
    ("tests/python/axismeld_viewport_presets_test.py",),
    ("tests/python/axismeld_menu_shortcut_test.py",),
    ("tests/python/axismeld_input_audit_test.py",),
    ("tools/utils/axismeld_input_audit.py", "--check"),
    ("tools/testing_site/tests/validate_site.py",),
)


def main():
    catalog = {Path(args[0]).stem: args for args in CHECKS}
    if len(catalog) != len(CHECKS):
        raise ValueError("Each standalone check must have a distinct script name")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--list", action="store_true", help="List check names and exit")
    group.add_argument("--only", nargs="+", action="extend", choices=tuple(catalog), metavar="NAME",
                       help="Run named checks once in catalog order. Use --list for names.")
    options = parser.parse_args()
    if options.list:
        print(*catalog, sep="\n")
        return 0
    selected = set(options.only or catalog)
    checks = [args for name, args in catalog.items() if name in selected]
    # Fresh interpreters prevent the Blender API mocks from leaking across tests.
    for index, args in enumerate(checks, 1):
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", *args]
        print(f"[{index}/{len(checks)}] python -I -B -X utf8 {' '.join(args)}", flush=True)
        result = subprocess.run(cmd, cwd=ROOT)
        if result.returncode:
            print(f"Failed: {args[0]} (exit {result.returncode})", file=sys.stderr)
            return result.returncode
    coverage = f"{len(checks)}/{len(CHECKS)} selected" if options.only else str(len(CHECKS))
    print(f"PASS: {coverage} standalone checks. GUI and native builds were not tested.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
