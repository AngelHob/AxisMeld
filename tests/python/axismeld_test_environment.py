# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Keep test installs independent of personal, studio and portable overrides."""
import os
from pathlib import Path


def isolated_environment(directory):
    root = Path(directory).resolve(strict=True)
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(('BLENDER_USER_', 'BLENDER_SYSTEM_'))
           and k.upper() not in {'PYTHONPATH', 'PYTHONHOME', 'BLENDER_CUSTOM_SPLASH', 'AXISMELD_USER_CONFIG'}}
    user = root / 'user'
    for key, folder in (('RESOURCES', user), ('CONFIG', user / 'config'),
                        ('SCRIPTS', user / 'scripts'), ('EXTENSIONS', user / 'extensions'),
                        ('DATAFILES', user / 'datafiles')):
        folder.mkdir(parents=True, exist_ok=True)
        env['BLENDER_USER_' + key] = str(folder)
    env['TEMP'] = env['TMP'] = env['TMPDIR'] = str(root)
    env['AXISMELD_TEST_ROOT'] = str(root)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    return env


def gpu_backend_args(env):
    """An isolated test can select its graphics backend without editing user preferences."""
    backend = env.get('AXISMELD_TEST_GPU_BACKEND', '').strip().lower()
    if not backend:
        return []
    if backend not in {'opengl', 'vulkan', 'metal'}:
        raise ValueError(f'Unsupported test GPU backend: {backend!r}')
    return ['--gpu-backend', backend]
