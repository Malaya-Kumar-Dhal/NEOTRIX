param([string]$OutputDirectory = "release", [string]$ArchiveName = "")

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$commit = (git -C $projectRoot rev-parse --short HEAD).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Unable to identify the release commit.' }
$stage = Join-Path $projectRoot ('.release-stage-' + [guid]::NewGuid().ToString('N'))
$bundle = Join-Path $stage 'NEOTRIX'
$output = if ([IO.Path]::IsPathRooted($OutputDirectory)) { $OutputDirectory } else { Join-Path $projectRoot $OutputDirectory }
New-Item -ItemType Directory -Path $bundle -Force | Out-Null
New-Item -ItemType Directory -Path $output -Force | Out-Null

$include = @(
  'backend/neotrix', 'backend/tests', 'backend/requirements.txt', 'backend/requirements.lock.txt',
  'tests', 'benchmarks', 'examples', 'scripts', 'reports', 'TEST_DATA', 'TEST_REPORTS', 'TEST_SCREENSHOTS',
  'COMPLETION_CHECKLIST.md', 'frontend/src', 'frontend/tests', 'frontend/screenshots',
  'frontend/index.html', 'frontend/package.json', 'frontend/package-lock.json', 'frontend/playwright.config.ts',
  'frontend/tsconfig.json', 'frontend/vite.config.ts',
  'pyproject.toml', 'README.md', 'ARCHITECTURE.md', 'BUILD_PROGRESS.md',
  'EVALUATION_REPORT.md', 'GROQ_INTEGRATION_REPORT.md', 'SECURITY.md', 'PROJECT_SKILL.md', '.env.example',
  'SETUP_NEOTRIX.bat', 'START_NEOTRIX.bat', 'VERIFY_NEOTRIX.bat', 'PACKAGE_NEOTRIX.ps1'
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
  $name = if ([string]::IsNullOrWhiteSpace($ArchiveName)) { "NEOTRIX-$commit.zip" } else { $ArchiveName }
  if ([IO.Path]::GetFileName($name) -ne $name -or -not $name.EndsWith('.zip', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'ArchiveName must be a simple .zip filename.'
  }
  $zip = Join-Path $output $name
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
