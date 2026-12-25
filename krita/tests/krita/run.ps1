param(
    # Folder with <name>.kpl palettes and a <name>-expected.json beside each (make-samples.mjs writes them).
    # Without it the palette-import checks are skipped, with a note.
    [string]$Samples = "",
    # Scratch profile and outputs. Must be outside the repo. Default: %TEMP%\okpicker-harness
    [string]$Work = (Join-Path $env:TEMP "okpicker-harness"),
    # Where Krita 5.3.4 is installed
    [string]$KritaDir = "C:\Program Files\Krita (x64)",
    # per phase (1 does the checks, 2 is a restart in the light theme, 3 works the docker with a hand)
    [int]$TimeoutSec = 900,
    # Which phases to run. 2 needs the settings 1 left in the scratch profile
    [string]$Phases = "1,2,3",
    # Phase 3: only these walks (their names are in walks.py). All of them without it
    [string]$Walks = "",
    # Phase 3: Krita's theme, and the scale of the display it is made to believe in
    [ValidateSet("dark", "light")][string]$HandTheme = "dark",
    [string]$Scale = "",
    # Phase 3: with the pen of a tablet instead of the mouse
    [switch]$Pen,
    # Wipe the scratch profile first (first-run behaviour)
    [switch]$Fresh
)
# Runs the REAL Krita on the plugin in this repo, with a test plugin (okpicker_harness) that drives the docker.
# It runs on a PRIVATE desktop inside a Job Object (hidden.ps1), because Qt's offscreen platform crashes Krita
# 5.3.4 on Windows (KisOpenGL::initialize). Nothing here touches your screen, input, clipboard or Krita profile.
# Exit code: 0 all checks passed, 1 some failed, 3 a Krita is running (not started), 4 a guard refused.
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$repo = (Resolve-Path (Join-Path $here "..\..")).Path
$krita = Join-Path $KritaDir "bin\krita.com"

# 1. never start next to a Krita that is already running (a second Krita would hand its arguments to it)
$running = & tasklist.exe /FI "IMAGENAME eq krita.exe" /NH
if ($running -match "krita\.exe") {
    Write-Output "A krita.exe is already running (yours?). Not starting. tasklist said:"
    $running
    exit 3
}
function Refuse($msg) { Write-Output "REFUSED: $msg"; exit 4 }
if (-not (Test-Path $krita)) { Refuse "no Krita at $KritaDir (pass -KritaDir)" }
if ($Samples -and -not (Test-Path $Samples -PathType Container)) { Refuse "-Samples folder not found: $Samples" }

# 2. the scratch folder: outside the repo, and either new, empty or one this script made before
$Work = [IO.Path]::GetFullPath($Work)
$repoPrefix = $repo.TrimEnd("\") + "\"
if (($Work.TrimEnd("\") + "\").StartsWith($repoPrefix, [StringComparison]::OrdinalIgnoreCase)) { Refuse "-Work must be outside the repo ($repo)" }
$marker = Join-Path $Work ".okpicker-harness"
if ((Test-Path $Work) -and -not (Test-Path $marker) -and (Get-ChildItem $Work -Force | Select-Object -First 1)) {
    Refuse "$Work is not empty and was not made by this script; pick another -Work folder"
}
$home2 = Join-Path $Work "home"
$out = Join-Path $Work "out"
if ($Fresh -and (Test-Path $home2)) { Remove-Item $home2 -Recurse -Force }
New-Item -ItemType Directory -Force $Work, $out | Out-Null
Set-Content -Path $marker -Value "scratch folder of tests/krita/run.ps1; safe to delete" -Encoding ASCII
Get-ChildItem $out -File -ErrorAction SilentlyContinue | Remove-Item -Force

# 3. the scratch profile: settings that turn the plugins on, the plugins under test (copies), the palettes
foreach ($d in @("AppData\Roaming\krita\pykrita", "AppData\Roaming\krita\palettes", "AppData\Local", "Temp", "Documents")) {
    New-Item -ItemType Directory -Force (Join-Path $home2 $d) | Out-Null
}
$local = Join-Path $home2 "AppData\Local"
if (-not (Test-Path (Join-Path $local "kritarc"))) {
    Set-Content -Path (Join-Path $local "kritarc") -Value @("[python]", "enable_ok_picker=true", "enable_okpicker_harness=true") -Encoding ASCII
    Set-Content -Path (Join-Path $local "kritadisplayrc") -Value @("[General]", "OpenGLRenderer=none") -Encoding ASCII
}
$pyk = Join-Path $home2 "AppData\Roaming\krita\pykrita"
foreach ($n in @("ok_picker", "okpicker_harness")) {
    if (Test-Path "$pyk\$n") { Remove-Item "$pyk\$n" -Recurse -Force }
}
Copy-Item "$repo\ok_picker" "$pyk\ok_picker" -Recurse                # the plugin under test: a copy, never edited
Copy-Item "$repo\ok_picker.desktop" "$pyk\ok_picker.desktop" -Force
Copy-Item "$here\okpicker_harness" "$pyk\okpicker_harness" -Recurse
Copy-Item "$here\okpicker_harness.desktop" "$pyk\okpicker_harness.desktop" -Force
Get-ChildItem $pyk -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
$palettes = Join-Path $home2 "AppData\Roaming\krita\palettes"
Get-ChildItem $palettes -Filter "*.kpl" -File | Remove-Item -Force
if ($Samples) {
    Get-ChildItem $Samples -Filter "*.kpl" -File | ForEach-Object { Copy-Item $_.FullName (Join-Path $palettes $_.Name) -Force }
} else {
    Write-Output "NOTE: no -Samples folder given, so the palette-import checks will be skipped."
}

# 4. what Krita could touch in your real profile, before and after
$before = & "$here\realprofile.ps1"

# 5. isolation: every path Qt derives from the profile lands in the scratch folder. The environment is put back afterwards.
$names = @("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "QT_QPA_PLATFORM", "OKH_OUT", "OKH_SAMPLES", "OKH_PHASE", "OKH_THEME", "OKH_WATCHDOG", "OKH_WALKS", "OKH_PEN", "QT_SCALE_FACTOR")
$saved = @{}
foreach ($n in $names) { $saved[$n] = [Environment]::GetEnvironmentVariable($n, "Process") }
$sw = [Diagnostics.Stopwatch]::StartNew()

# Krita's theme is the Theme entry of the [theme] group of kritarc
function Set-Theme($name) {
    $rc = Join-Path $local "kritarc"
    $keep = New-Object System.Collections.Generic.List[string]
    $skip = $false
    foreach ($line in (Get-Content $rc)) {
        if ($line -match "^\[(.*)\]$") { $skip = ($Matches[1] -eq "theme") }
        if (-not $skip -and $line -notmatch "^Theme=") { $keep.Add($line) }
    }
    $keep.Add("")
    $keep.Add("[theme]")
    $keep.Add("Theme=$name")
    Set-Content -Path $rc -Value $keep -Encoding ASCII
}

function Invoke-Phase($n, $theme, $themeName) {
    Set-Theme $themeName
    try {
        $env:USERPROFILE = $home2
        $env:HOME = $home2
        $env:APPDATA = "$home2\AppData\Roaming"
        $env:LOCALAPPDATA = $local
        $env:TEMP = "$home2\Temp"
        $env:TMP = "$home2\Temp"
        $env:QT_QPA_PLATFORM = "windows"
        $env:OKH_OUT = $out
        $env:OKH_SAMPLES = if ($Samples) { (Resolve-Path $Samples).Path } else { "" }
        $env:OKH_PHASE = "$n"
        $env:OKH_THEME = $theme
        $env:OKH_WATCHDOG = "$($TimeoutSec - 40)"
        $env:OKH_WALKS = $Walks
        $env:OKH_PEN = if ($Pen) { "1" } else { "" }
        if ($n -eq 3 -and $Scale) { $env:QT_SCALE_FACTOR = $Scale }
        $cmd = Join-Path $out "go$n.cmd"
        Set-Content -Path $cmd -Encoding ASCII -Value @(
            "@echo off",
            "`"$krita`" --nosplash > `"$out\krita$n.stdout.txt`" 2> `"$out\krita$n.stderr.txt`"",
            "echo %ERRORLEVEL% > `"$out\krita$n.exitcode.txt`""
        )
        & "$here\hidden.ps1" -CmdFile $cmd -TimeoutSec $TimeoutSec
    } finally {
        foreach ($k in $names) { [Environment]::SetEnvironmentVariable($k, $saved[$k], "Process") }
    }
    if (Test-Path "$out\krita$n.exitcode.txt") { Write-Output ("phase {0}: krita exit code {1}" -f $n, (Get-Content "$out\krita$n.exitcode.txt").Trim()) }
}

# phase 1: the checks, in Krita's dark theme; phase 2: a restart in the bright theme, which finds the saved settings;
# phase 3: the docker worked by a hand, with real window messages
$wanted = @([int[]]($Phases -split "[ ,]+"))  # as text: with -File PowerShell reads 1,2 as the number 12
$themes = @{ dark = "Krita dark"; light = "Krita bright" }
if ($wanted -contains 1) { Invoke-Phase 1 "dark" $themes["dark"] }
if ($wanted -contains 2) {
    if ($wanted -notcontains 1 -or (Test-Path "$out\results-1.json")) { Invoke-Phase 2 "light" $themes["light"] }
    else { Write-Output "phase 1 left no results; not starting phase 2" }
}
if ($wanted -contains 3) { Invoke-Phase 3 $HandTheme $themes[$HandTheme] }
Write-Output ("{0:n1} s" -f $sw.Elapsed.TotalSeconds)

# 6. the real profile must be exactly as it was
$after = & "$here\realprofile.ps1"
if (@(Compare-Object $before $after).Count -eq 0) {
    Write-Output "your real Krita profile is untouched (before and after snapshots match)"
} else {
    Write-Output "WARNING: your real Krita profile changed during the run:"
    Compare-Object $before $after | ForEach-Object { Write-Output ("  {0} {1}" -f $_.SideIndicator, $_.InputObject) }
}

# 7. the harness's own summary, every phase
$failed = 0
foreach ($n in $wanted) {
    $results = Join-Path $out "results-$n.json"
    if (-not (Test-Path $results)) { Write-Output "phase ${n}: no results-$n.json: the harness did not get to run (see $out\krita$n.stderr.txt)"; $failed = 1; continue }
    $r = Get-Content $results -Raw | ConvertFrom-Json
    if (-not $r.summary) { Write-Output "phase ${n}: the run ended before the summary (fatal: $($r.fatal))"; $failed = 1; continue }
    Write-Output ("phase {0}: {1} checks, {2} passed, {3} failed, harness {4} s. Results and screenshots: {5}" -f $n, $r.summary.checks, $r.summary.passed, @($r.summary.failed).Count, $r.summary.seconds, $out)
    foreach ($f in @($r.summary.failed)) { Write-Output "  FAILED: $f" }
    foreach ($sk in @($r.summary.skipped)) { Write-Output "  SKIPPED: $sk" }
    if (@($r.summary.failed).Count -gt 0) { $failed = 1 }
}
exit $failed
