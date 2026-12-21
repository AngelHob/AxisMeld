# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One preview version in native source. No date or build number from the host clock."""
from datetime import date
import re

IDENTITY = 'source/blender/axismeld/intern/identity.cc'
LAST_LEGACY_SOURCE = '41e803d8ea437aeacfad471e60fef10c05fe89a6'
LAST_LEGACY_VERSION = '2026.12.21-RC6'
LEGACY_BINARY = '0.1.0-dev'
FIRST_VERSION = '0.1.1'
SEMVER = r'(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}'
TAG_PATTERN = re.compile(rf'axismeld-({SEMVER})-preview')
LEGACY_TAG = re.compile(r'axismeld-([0-9]{4}\.[0-9]{2}\.[0-9]{2})-rc([1-9][0-9]*)-preview')


def version_key(version):
    if not re.fullmatch(SEMVER, version):
        raise ValueError(f'Expected MAJOR.MINOR.PATCH, got {version!r}')
    return tuple(int(part) for part in version.split('.'))


def source_version(text, *, historical=False):
    values = re.findall(r'^static constexpr std::string_view preview_version = "([^"]+)";\r?$', text, re.M)
    if historical and not values and 'return "0.1.0-dev";' in text:
        return LEGACY_BINARY
    if len(values) != 1:
        raise ValueError('Expected one native preview_version')
    version_key(values[0])
    return values[0]


def tag_for(version):
    return 'axismeld-' + version.lower() + '-preview'


def check_increase(version, previous_tag, tags=()):
    current = version_key(version)
    previous = TAG_PATTERN.fullmatch(previous_tag or '')
    if previous_tag == tag_for(LAST_LEGACY_VERSION):
        if version != FIRST_VERSION:
            raise ValueError(f'RC6 must migrate to {FIRST_VERSION}')
    elif not previous or version_key(previous[1]) < version_key(FIRST_VERSION):
        raise ValueError('Supply the previous semantic version or the final RC6 tag')

    for tag in (previous_tag, *tags):
        if match := TAG_PATTERN.fullmatch(tag):
            key = version_key(match[1])
            if current <= key:
                raise ValueError(f'Preview {version} must be newer than {match[1]}')
            if not previous or key > version_key(previous[1]):
                raise ValueError(f'Previous release predates {tag}')
        elif match := LEGACY_TAG.fullmatch(tag):
            # Historical tags may coexist with semantic tags. Never silently skip a later RC.
            day, rc = LAST_LEGACY_VERSION.split('-RC')
            if (date.fromisoformat(match[1].replace('.', '-')), int(match[2])) > (
                    date.fromisoformat(day.replace('.', '-')), int(rc)):
                raise ValueError(f'Unexpected date-based release after RC6: {tag}')


def check_manifest(manifest, version):
    version_key(version)
    if not (manifest.get('projectVersion') == version
            and manifest.get('buildId') == manifest.get('nativeBuildId') == tag_for(version)):
        raise ValueError('Manifest preview version or build ID differs')
    if not isinstance(manifest['build'].get('rehearsal'), bool):
        raise ValueError('Missing or invalid rehearsal flag')
    if not manifest['build']['rehearsal']:
        check_increase(version, manifest.get('previousBuildId'))
        source = manifest.get('previousSourceCommit')
        if (not re.fullmatch('[a-f0-9]{40}', source or '') or
                (source == LAST_LEGACY_SOURCE) != (version == FIRST_VERSION)):
            raise ValueError('Wrong previous release source')


def check_installer_identity(version, receipt, manifest):
    # Old installers predate projectVersion. Keep checking their original hashes and build IDs.
    if re.fullmatch(SEMVER, version):
        check_manifest(manifest, version)
        if (receipt.get('projectVersion') != version or receipt.get('buildId') != tag_for(version)
                or manifest['build']['rehearsal']):
            raise ValueError('Wrong installer release identity')
    elif not re.fullmatch(r'[0-9]{4}\.[0-9]{2}\.[0-9]{2}-[A-Za-z][A-Za-z0-9-]{0,31}', version):
        raise ValueError('Invalid installer version')
    elif manifest.get('buildId') != tag_for(version):
        raise ValueError('Wrong historical installer build ID')


def line_pattern(version):
    return re.compile(r'AxisMeld ' + re.escape(version) + r' \(based on Blender [0-9]+\.[0-9]+\.[0-9]+'
                      r'(?: (?:Alpha|Beta|Release Candidate|LTS))?\)')
