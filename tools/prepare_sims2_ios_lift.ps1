[CmdletBinding()]
param(
    [string]$GameRoot,

    [string]$UpstreamRoot = (Join-Path $env:LOCALAPPDATA "Ts2IosPort\pc_decomp_ts2"),

    [string]$OutputZip = (Join-Path ([Environment]::GetFolderPath("Desktop")) "sims2-ios-generated-source.zip"),

    [int]$Jobs = 6
)

$OutputZip = [System.IO.Path]::GetFullPath($OutputZip)

$ErrorActionPreference = "Stop"
$UpstreamCommit = "3bebe11e1067af564a3e43e3b943a6a8ed82413b"
$ExpectedExe = "7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88"
$ExpectedDll = "41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1"
$UpstreamUrl = "https://github.com/phys-winner/pc_decomp_ts2.git"
$HelperUrl = "https://raw.githubusercontent.com/NoMood2542/Ts2-ios-port/f60fc84a99f5939494d6c8edbffae9af8be45d65/tools/prepare_ios_generated_sources.py"

$Git = (Get-Command git -ErrorAction Stop).Source
$Python = (Get-Command python -ErrorAction Stop).Source

if (-not (Test-Path -LiteralPath (Join-Path $UpstreamRoot ".git"))) {
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $UpstreamRoot) | Out-Null
    & $Git clone --no-checkout $UpstreamUrl $UpstreamRoot
    if ($LASTEXITCODE -ne 0) { throw "Git clone failed ($LASTEXITCODE)" }
}

& $Git -C $UpstreamRoot fetch --depth 1 origin $UpstreamCommit
if ($LASTEXITCODE -ne 0) { throw "Fetching pinned upstream commit failed ($LASTEXITCODE)" }
& $Git -C $UpstreamRoot checkout --detach $UpstreamCommit
if ($LASTEXITCODE -ne 0) { throw "Checking out pinned upstream commit failed ($LASTEXITCODE)" }
& $Git -C $UpstreamRoot submodule update --init --recursive
if ($LASTEXITCODE -ne 0) { throw "Initializing upstream submodules failed ($LASTEXITCODE)" }

$LiftReports = @(
    (Join-Path $UpstreamRoot "generated\sims2-x86\report.json"),
    (Join-Path $UpstreamRoot "generated\ijl15-x86\report.json")
)
$CanReuseGenerated = $true
foreach ($ReportPath in $LiftReports) {
    if (-not (Test-Path -LiteralPath $ReportPath -PathType Leaf)) {
        $CanReuseGenerated = $false
        break
    }
    try {
        $Report = Get-Content -LiteralPath $ReportPath -Raw | ConvertFrom-Json
        if ($Report.status -ne "GENERATED" -or -not $Report.sources -or $Report.sources.Count -lt 1) {
            $CanReuseGenerated = $false
            break
        }
        $ReportDir = Split-Path -Parent $ReportPath
        foreach ($Source in $Report.sources) {
            if (-not (Test-Path -LiteralPath (Join-Path $ReportDir $Source) -PathType Leaf)) {
                $CanReuseGenerated = $false
                break
            }
        }
    } catch {
        $CanReuseGenerated = $false
    }
    if (-not $CanReuseGenerated) { break }
}

if ($CanReuseGenerated) {
    Write-Host "Existing Sims2 and ijl15 generated outputs are complete. Reusing them; skipping the upstream lift."
} else {
    if ([string]::IsNullOrWhiteSpace($GameRoot)) {
        throw "No complete generated outputs were found. Supply -GameRoot to lift the pinned game executable and ijl15.dll."
    }
    $GameRoot = (Resolve-Path $GameRoot).Path
    $ExePath = Join-Path $GameRoot "EP9\TSBin\Sims2EP9.exe"
    $DllPath = Join-Path $GameRoot "EP9\TSBin\ijl15.dll"
    if (-not (Test-Path -LiteralPath $ExePath -PathType Leaf)) {
        throw "Missing Sims2EP9.exe: $ExePath"
    }
    if (-not (Test-Path -LiteralPath $DllPath -PathType Leaf)) {
        throw "Missing ijl15.dll: $DllPath"
    }

    $ExeHash = (Get-FileHash -LiteralPath $ExePath -Algorithm SHA256).Hash.ToLowerInvariant()
    $DllHash = (Get-FileHash -LiteralPath $DllPath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($ExeHash -ne $ExpectedExe) {
        throw "Sims2EP9.exe hash mismatch. This port is pinned to $ExpectedExe; found $ExeHash."
    }
    if ($DllHash -ne $ExpectedDll) {
        throw "ijl15.dll hash mismatch. This port is pinned to $ExpectedDll; found $DllHash."
    }

    $OriginalDir = Join-Path $UpstreamRoot "original"
    New-Item -ItemType Directory -Force -Path $OriginalDir | Out-Null
    Copy-Item -LiteralPath $ExePath -Destination (Join-Path $OriginalDir "Sims2EP9.exe") -Force
    Copy-Item -LiteralPath $DllPath -Destination (Join-Path $OriginalDir "ijl15.dll") -Force
}
$PortJson = Join-Path $UpstreamRoot "port.json"
if (-not (Test-Path -LiteralPath $PortJson)) {
    Copy-Item -LiteralPath (Join-Path $UpstreamRoot "port.example.json") -Destination $PortJson
}

$HelperPath = Join-Path $UpstreamRoot "tools\prepare_ios_generated_sources.py"
Invoke-WebRequest -Uri $HelperUrl -OutFile $HelperPath

Push-Location $UpstreamRoot
try {
    $Venv = Join-Path $UpstreamRoot ".venv-ios-lift"
    if (-not (Test-Path -LiteralPath (Join-Path $Venv "Scripts\python.exe"))) {
        & $Python -m venv $Venv
        if ($LASTEXITCODE -ne 0) { throw "Creating Python virtual environment failed ($LASTEXITCODE)" }
    }
    $Python = Join-Path $Venv "Scripts\python.exe"

    Write-Host "Installing pinned Python requirements into the isolated virtual environment..."
    & $Python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "pip install failed ($LASTEXITCODE)" }

    if (-not $CanReuseGenerated) {
        Write-Host "Lifting Sims2EP9.exe and ijl15.dll. This can take a long time."
        & $Python tools/lift_sims2.py --module Sims2EP9 --module ijl15 --jobs $Jobs
        if ($LASTEXITCODE -ne 0) { throw "Sims 2 lifting failed ($LASTEXITCODE)" }
    }

    Write-Host "Applying upstream generated-code transforms and creating a source-only bundle..."
    & $Python tools/prepare_ios_generated_sources.py --output $OutputZip
    if ($LASTEXITCODE -ne 0) { throw "Generated source packaging failed ($LASTEXITCODE)" }
}
finally {
    Pop-Location
}

$BundleHash = (Get-FileHash -LiteralPath $OutputZip -Algorithm SHA256).Hash.ToLowerInvariant()
Write-Host ""
Write-Host "PRIVATE GENERATED SOURCE BUNDLE READY"
Write-Host "File:   $OutputZip"
Write-Host "SHA256: $BundleHash"
Write-Host "The ZIP excludes original/ and generated/input/ game binaries."
Write-Host "It still contains game-derived source code. Keep it private; do not commit it to the public port repository."
