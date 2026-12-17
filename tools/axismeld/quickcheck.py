# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the standalone onboarding checks without a Blender installation."""

from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
CHECKS = (
    ("tools/axismeld/installer/test_build.py",),
    ("tests/python/axismeld_workflows_test.py",),
    ("tests/python/axismeld_shelf_config_test.py",),
    ("tests/python/axismeld_shelf_separator_test.py",),
    ("tests/python/axismeld_animation_render_test.py",),
    ("tests/python/axismeld_help_feedback_test.py",),
    ("tests/python/axismeld_render_engine_test.py",),
    ("tests/python/axismeld_workspace_config_test.py",),
    ("tests/python/axismeld_workspace_presets_test.py",),
    ("tests/python/axismeld_menubar_integration_test.py",),
    ("tests/python/axismeld_exchange_test.py",),
    ("tests/python/axismeld_exchange_ui_test.py",),
    ("tests/python/axismeld_direct_test.py",),
    ("tests/python/axismeld_hud_test.py",),
    ("tests/python/axismeld_channel_actions_test.py",),
    ("tests/python/axismeld_time_slider_test.py",),
    ("tests/python/axismeld_time_bookmarks_test.py",),
    ("tests/python/axismeld_hotbox_lists_test.py",),
    ("tests/python/axismeld_outliner_flow_test.py",),
    ("tests/python/axismeld_set_management_test.py",),
    ("tests/python/axismeld_quick_sets_test.py",),
    ("tests/python/axismeld_graph_flow_test.py",),
    ("tests/python/axismeld_view_isolation_test.py",),
    ("tests/python/axismeld_view_bookmarks_test.py",),
    ("tests/python/axismeld_viewport_presets_test.py",),
    ("tests/python/axismeld_input_audit_test.py",),
    ("tools/utils/axismeld_input_audit.py", "--check"),
    ("tools/testing_site/tests/validate_site.py",),
)


def main():
    # Fresh interpreters prevent the Blender API mocks from leaking across tests.
    for index, args in enumerate(CHECKS, 1):
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", *args]
        print(f"[{index}/{len(CHECKS)}] python -I -B -X utf8 {' '.join(args)}", flush=True)
        result = subprocess.run(cmd, cwd=ROOT)
        if result.returncode:
            print(f"Failed: {args[0]} (exit {result.returncode})", file=sys.stderr)
            return result.returncode
    print(f"PASS: {len(CHECKS)} standalone checks. GUI and native builds were not tested.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
