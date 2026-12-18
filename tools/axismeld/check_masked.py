# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Serial Windows checks for masked edit-mode object duplicates in two viewports."""
from pathlib import Path
import sys


sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_isolation as serial

sys.path.insert(0, str(serial.TESTS))
import axismeld_masked_audit as audit


CHECKS = {
    'copy-save': ('masked_copy', '--case', 'save'),
    'copy-history': ('masked_history', '--only', 'all'),
    'copy-object': ('masked_render_pick', '--case', 'object'),
    'copy-material': ('masked_render_pick', '--case', 'material'),
    'copy-membership': ('masked_membership',),
    'copy-flip': ('masked_validity', '--case', 'flip'),
    'copy-replace': ('masked_validity', '--case', 'replace'),
    'copy-snap': ('masked_snap', '--case', 'all'),
    'copy-individual': ('masked_individual', '--case', 'all'),
    'copy-object-xray': ('masked_render_pick', '--case', 'object', '--xray'),
    'copy-material-xray': ('masked_render_pick', '--case', 'material', '--xray'),
}
QUICK = ('copy-save', 'copy-history')
GROUPS = {
    'lifecycle': (*QUICK, 'copy-membership'),
    'pick': ('copy-object', 'copy-material'),
    'validity': ('copy-flip', 'copy-replace'),
    'snap': ('copy-snap', 'copy-individual'),
    'xray': ('copy-object-xray', 'copy-material-xray'),
}
HELPERS = ('monitor_runner', 'test_environment', 'panel_isolate_window', 'duplicate_scope',
           'isolate_loop_events', 'masked_pick', 'isolate_snap_events',
           'knife_evidence', 'knife_workspace_audit')


def parse(argv):
    serial.require(tuple(CHECKS) == audit.CASES, 'masked audit and launcher plans differ')
    return serial.parse(argv, checks=CHECKS, groups=GROUPS, quick=QUICK, description=__doc__)


def identify(exe, tests):
    result = serial.sources(exe, tests)
    # serial.sources signs check_isolation and the packaged runtime. Bind the actual
    # audit implementation here even when --fixtures selects another trusted tree.
    paths = [Path(__file__).resolve(), Path(audit.__file__).resolve()]
    paths.extend(tests / ('axismeld_' + name + '.py') for name in HELPERS)
    for path in paths:
        serial.require(path.resolve(strict=True) == path and path.is_file(), 'unexpected helper: ' + path.name)
        result['helpers'][path.name] = serial.digest(path)
    return result


def run(args):
    return serial.run(args, checks=CHECKS, fixture_cases=CHECKS, identify=identify, verify_case=audit.evidence)


def main(argv=None):
    args = parse(argv)
    if args.list:
        for key in args.plan:
            print('*' if key in QUICK else ' ', key, *CHECKS[key])
        return 0
    try:
        serial.require(sys.platform == 'win32', 'Windows required')
        with serial.exclusive():
            return 0 if run(args) else 1
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
