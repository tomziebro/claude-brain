# claude-brain installer for Windows.
# Run from the repo folder:  powershell -ExecutionPolicy Bypass -File .\install.ps1
# Safe to re-run (idempotent). Backs up ~/.claude/settings.json once to settings.json.bak-brain.
$ErrorActionPreference = "Stop"
$brain = $PSScriptRoot

# Find a real Python 3.8+ (skips the Microsoft Store stub).
$py = $null
foreach ($cand in @(@("py", "-3"), @("python"), @("python3"))) {
    if (-not (Get-Command $cand[0] -ErrorAction SilentlyContinue)) { continue }
    $rest = @($cand | Select-Object -Skip 1)
    try {
        $out = & $cand[0] @rest -c "import sys; assert sys.version_info >= (3, 8); print(sys.executable)" 2>$null
    } catch { continue }
    if ($LASTEXITCODE -eq 0 -and $out -and (Test-Path $out.Trim())) { $py = $out.Trim(); break }
}
if (-not $py) {
    Write-Error "Python 3.8+ not found. Install it from python.org (tick 'Add python.exe to PATH'), then re-run."
    exit 1
}
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Warning "git not found. Install Git for Windows (Claude Code needs Git Bash anyway). Sync is off until then."
}
Write-Host "python: $py"
& $py "$brain\tools\brain.py" install
