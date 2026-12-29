# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Registry polling for isolated Windows installer tests."""

ERROR_KEY_DELETED = 1018


def registration_pending(read_registration, key):
    """Only an absent key is final. Callers keep their existing timeout."""
    try:
        return read_registration(key) is not None
    except OSError as exc:
        if getattr(exc, 'winerror', None) != ERROR_KEY_DELETED:
            raise
        # The asynchronous worker deleted the open key during enumeration.
        # Close that handle and require a fresh observation on the next poll.
        return True
