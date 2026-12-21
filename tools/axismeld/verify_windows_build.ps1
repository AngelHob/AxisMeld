# SPDX-FileCopyrightText: 2026 AxisMeld contributors
# SPDX-License-Identifier: GPL-2.0-or-later

param(
  [Parameter(Mandatory = $true)]
  [string]$InstallDir,

  [string]$SourceDir = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path,
  [string]$ExpectedVersion
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'
$rootFiles = @(Get-ChildItem -LiteralPath $InstallDir -File -Force)
$applications = @($rootFiles | Where-Object { $_.Name -in 'AxisMeld.exe', 'blender.exe' })
if ($applications.Count -ne 1) {
  throw 'Expected exactly one AxisMeld application binary.'
}
$exe = $applications[0].FullName
if ($applications[0].Name -eq 'AxisMeld.exe' -and
    ($rootFiles | Where-Object { $_.Name -ne 'AxisMeld.exe' -and $_.Extension -in '.exe', '.bat', '.cmd' })) {
  throw 'The public package has an extra launch entry.'
}

$versionOutput = @(& $exe --version 2>&1)
if ($LASTEXITCODE -ne 0) {
  throw "--version failed with exit code $LASTEXITCODE"
}
if (-not $ExpectedVersion) {
  $identity = Get-Content -Raw -LiteralPath (Join-Path $SourceDir 'source/blender/axismeld/intern/identity.cc')
  $versions = [regex]::Matches($identity, '(?m)^static constexpr std::string_view preview_version = "([^"]+)";\r?$')
  if ($versions.Count -ne 1) {
    throw 'Expected one native preview version'
  }
  $ExpectedVersion = $versions[0].Groups[1].Value
}
if ($ExpectedVersion -cnotmatch '\A(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}\z' -and
    -not ($PSBoundParameters.ContainsKey('ExpectedVersion') -and $ExpectedVersion -ceq '0.1.0-dev')) {
  throw 'Invalid AxisMeld version'
}
$versionPattern = '^AxisMeld ' + [regex]::Escape($ExpectedVersion) + ' \(based on Blender (?<major>\d+)\.(?<minor>\d+)\.(?<patch>\d+)(?: (?:Alpha|Beta|Release Candidate|LTS))?\)$'
$validVersionLines = @(
  "AxisMeld $ExpectedVersion (based on Blender 5.3.0)",
  "AxisMeld $ExpectedVersion (based on Blender 5.3.0 Alpha)",
  "AxisMeld $ExpectedVersion (based on Blender 5.3.0 Beta)",
  "AxisMeld $ExpectedVersion (based on Blender 5.3.0 Release Candidate)",
  "AxisMeld $ExpectedVersion (based on Blender 4.5.1 LTS)"
)
$invalidVersionLines = @(
  "AxisMeld $ExpectedVersion (based on Blender 5.3)",
  "AxisMeld $ExpectedVersion (based on Blender 5.3.0 Preview)",
  "AxisMeld $ExpectedVersion (based on Blender 5.3.0 Release)",
  "AxisMeld $ExpectedVersion (based on Blender 5.3.0 LTS extra)"
)
foreach ($line in $validVersionLines) {
  if ($line -notmatch $versionPattern) {
    throw "Version parser rejected supported Blender lifecycle: $line"
  }
}
foreach ($line in $invalidVersionLines) {
  if ($line -match $versionPattern) {
    throw "Version parser accepted malformed Blender lifecycle: $line"
  }
}

$firstLine = [string]$versionOutput[0]
if ($firstLine -cnotmatch $versionPattern) {
  throw "Unexpected version line: $firstLine"
}

$versionInfo = (Get-Item -LiteralPath $exe).VersionInfo
# The release copy is renamed without modifying native PE resources.
$expectedVersionInfo = [ordered]@{
  CompanyName = 'AxisMeld Project'
  FileDescription = 'AxisMeld - Maya-style workflow built on Blender'
  InternalName = 'blender.exe'
  LegalCopyright = 'GPLv3; Blender Authors and AxisMeld contributors'
  OriginalFilename = 'blender.exe'
  ProductName = 'AxisMeld'
}
foreach ($field in $expectedVersionInfo.Keys) {
  if ($versionInfo.$field -ne $expectedVersionInfo[$field]) {
    throw "Unexpected ${field}: $($versionInfo.$field)"
  }
}

# PowerShell variable names ignore case. Keep the CLI product string separate
# from the kernel Version used by Windows resources and the taskbar.
$kernelVersion = [Version]::new(
  [int]$Matches.major,
  [int]$Matches.minor,
  [int]$Matches.patch,
  0
)
if ($versionInfo.FileVersionRaw -ne $kernelVersion) {
  throw "Unexpected FileVersion: $($versionInfo.FileVersionRaw)"
}
if ($versionInfo.ProductVersionRaw -ne $kernelVersion) {
  throw "Unexpected ProductVersion: $($versionInfo.ProductVersionRaw)"
}

$appUserModelId = "axismeld.$($kernelVersion.Major).$($kernelVersion.Minor)"

$cmakeSource = Get-Content -Raw -LiteralPath (Join-Path $SourceDir 'CMakeLists.txt')
$expectedAppId = '-DBLENDER_WIN_APPID="axismeld.${BLENDER_VERSION_MAJOR}.${BLENDER_VERSION_MINOR}"'
$expectedFriendlyName = '-DBLENDER_WIN_APPID_FRIENDLY_NAME="AxisMeld ${BLENDER_VERSION_MAJOR}.${BLENDER_VERSION_MINOR}"'
if (-not $cmakeSource.Contains($expectedAppId)) {
  throw "Missing AxisMeld AppUserModel ID definition: $expectedAppId"
}
if (-not $cmakeSource.Contains($expectedFriendlyName)) {
  throw "Missing AxisMeld AppUserModel friendly-name definition: $expectedFriendlyName"
}

$resourceSource = Get-Content -Raw -LiteralPath (
  Join-Path $SourceDir 'release\windows\icons\winblender.rc'
)
foreach ($field in $expectedVersionInfo.Keys) {
  $expectedResource = 'VALUE "{0}", "{1}"' -f $field, $expectedVersionInfo[$field]
  if (-not $resourceSource.Contains($expectedResource)) {
    throw "Missing Windows resource definition: $expectedResource"
  }
}

$portableReadme = Join-Path $InstallDir 'portable\README.txt'
if (-not (Test-Path -LiteralPath $portableReadme)) {
  throw "Missing portable profile marker: $portableReadme"
}

[pscustomobject]@{
  Result = 'PASS'
  Executable = $exe
  Version = $firstLine
  ProductName = $versionInfo.ProductName
  CompanyName = $versionInfo.CompanyName
  FileDescription = $versionInfo.FileDescription
  AppUserModelId = $appUserModelId
  PortableProfile = $portableReadme
}
