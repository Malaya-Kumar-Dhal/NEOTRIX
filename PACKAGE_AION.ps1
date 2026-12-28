param([string]$OutputDirectory = "release")

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$commit = (git -C $projectRoot rev-parse --short HEAD).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Unable to identify the release commit.' }
$stage = Join-Path $projectRoot ('.release-stage-' + [guid]::NewGuid().ToString('N'))
$bundle = Join-Path $stage 'AION'
$output = if ([IO.Path]::IsPathRooted($OutputDirectory)) { $OutputDirectory } else { Join-Path $projectRoot $OutputDirectory }
New-Item -ItemType Directory -Path $bundle -Force | Out-Null
New-Item -ItemType Directory -Path $output -Force | Out-Null

$include = @(
  'backend/aion', 'backend/tests', 'backend/requirements.txt', 'backend/requirements.lock.txt',
  'tests', 'benchmarks', 'examples', 'frontend/src', 'frontend/tests', 'frontend/screenshots',
  'frontend/index.html', 'frontend/package.json', 'frontend/package-lock.json',
  'frontend/tsconfig.json', 'frontend/vite.config.ts',
  'pyproject.toml', 'README.md', 'ARCHITECTURE.md', 'BUILD_PROGRESS.md',
  'EVALUATION_REPORT.md', 'SECURITY.md', 'PROJECT_SKILL.md',
  'SETUP_AION.bat', 'START_AION.bat', 'VERIFY_AION.bat', 'PACKAGE_AION.ps1'
)
try {
  foreach ($relative in $include) {
    $source = Join-Path $projectRoot $relative
    if (-not (Test-Path -LiteralPath $source)) { throw "Missing release file: $relative" }
    $destination = Join-Path $bundle $relative
    New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force | Out-Null
    Copy-Item -LiteralPath $source -Destination $destination -Recurse -Force
  }
  Set-Content -LiteralPath (Join-Path $bundle 'VERSION.txt') -Value $commit -Encoding utf8
  $zip = Join-Path $output ("AION-$commit.zip")
  if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }
  Compress-Archive -LiteralPath $bundle -DestinationPath $zip -CompressionLevel Optimal
  Write-Output $zip
}
finally {
  $resolvedStage = (Resolve-Path -LiteralPath $stage -ErrorAction SilentlyContinue).Path
  if ($resolvedStage -and $resolvedStage.StartsWith($projectRoot + [IO.Path]::DirectorySeparatorChar,
                                                   [StringComparison]::OrdinalIgnoreCase)) {
    Remove-Item -LiteralPath $resolvedStage -Recurse -Force
  }
}
