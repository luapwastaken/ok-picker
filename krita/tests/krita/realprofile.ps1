# Prints the state of every place Krita could write inside your REAL profile, one line each, so two snapshots can
# be compared. Read-only: it creates nothing. run.ps1 takes one before the run and one after, and reports a difference.
$roaming = $env:APPDATA
$local = $env:LOCALAPPDATA
$temp = $env:TEMP
$paths = @(
    (Join-Path $roaming "krita"),
    (Join-Path $local "kritarc"),
    (Join-Path $local "kritadisplayrc"),
    (Join-Path $local "krita"),
    (Join-Path $local "kritacrash.log"),
    (Join-Path $local "klanguageoverridesrc"),
    (Join-Path $temp "krita-opengl.txt"),
    (Join-Path $temp "krita")
)
foreach ($p in $paths) {
    if (Test-Path $p) {
        $i = Get-Item $p
        "{0}  EXISTS  {1}  {2}" -f $p, $i.LastWriteTimeUtc.ToString("o"), $(if ($i.PSIsContainer) { "dir" } else { $i.Length })
    } else {
        "{0}  absent" -f $p
    }
}
Get-ChildItem $temp -Filter "qtsingleapp*" -ErrorAction SilentlyContinue | ForEach-Object { "{0}  EXISTS(qtsingleapp lock)" -f $_.FullName }
Get-ChildItem $temp -Filter "krita*" -ErrorAction SilentlyContinue | ForEach-Object { "{0}  EXISTS(temp krita*)" -f $_.FullName }
Get-ChildItem $roaming, $local -Filter "*krita*" -ErrorAction SilentlyContinue | ForEach-Object { "{0}  EXISTS(glob)" -f $_.FullName }
