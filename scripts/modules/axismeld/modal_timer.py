# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Rate limit modal viewport checks using the timer owned by each session."""


def timer_advanced(session):
    # Python events do not expose the originating wmTimer. The window manager
    # updates time_duration only when that timer steps. Always pass TIMER on.
    duration = session.timer.time_duration
    if duration == session.timer_elapsed:
        return False
    session.timer_elapsed = duration
    return True
