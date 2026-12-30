# Builds lion_v4.blend from your baseline. The baseline is only read.
param(
    [string]$Blender = "C:\Program Files\Blender Foundation\Blender 5.0\blender.exe",
    [string]$Baseline = "C:\Users\user\Downloads\Animal_GitHub\LionWork\00_baseline.blend",
    [double]$Density = 1.0
)
$ErrorActionPreference = "Stop"
$script = Join-Path $PSScriptRoot "lion_upgrade.py"
foreach ($f in @($Blender, $Baseline, $script)) {
    if (-not (Test-Path -LiteralPath $f)) { throw "Not found: $f" }
}
$outDir = Join-Path (Split-Path $Baseline) ("v4_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
New-Item -ItemType Directory -Path $outDir | Out-Null
$out = Join-Path $outDir "lion_v4.blend"

$before = (Get-FileHash -LiteralPath $Baseline).Hash
$ErrorActionPreference = "Continue"   # PowerShell 5.1 treats Blender's warnings as errors otherwise
& $Blender --background $Baseline --python-exit-code 1 --python $script -- --output $out --density $Density
$code = $LASTEXITCODE
$ErrorActionPreference = "Stop"

if ((Get-FileHash -LiteralPath $Baseline).Hash -ne $before) { throw "Baseline changed on disk. Stop and check it." }
if ($code -ne 0 -or -not (Test-Path -LiteralPath $out)) { throw "Build failed (exit code $code). Send me the output above." }
Write-Host "Done: $out"
