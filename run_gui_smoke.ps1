$ErrorActionPreference = "Stop"

$existing = Get-Process | Where-Object { $_.ProcessName -like "FreeCAD*" }
if ($existing) {
    throw "Close FreeCAD before running the isolated GUI smoke test."
}

$freeCad = "C:\Program Files\FreeCAD 1.1\bin\FreeCAD.exe"
if (-not (Test-Path -LiteralPath $freeCad)) {
    throw "FreeCAD.exe was not found at $freeCad"
}

$script = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "tests\gui_smoke.py")).Path
$result = Join-Path $env:TEMP ("grinding-relief-gui-smoke-" + [Guid]::NewGuid() + ".txt")
$env:GRINDING_RELIEF_GUI_SMOKE_RESULT = $result
$process = $null
$startedAt = Get-Date

try {
    $process = Start-Process `
        -FilePath $freeCad `
        -ArgumentList @(('"' + $script + '"')) `
        -WindowStyle Hidden `
        -PassThru

    $deadline = (Get-Date).AddSeconds(20)
    while ((Get-Date) -lt $deadline -and -not (Test-Path -LiteralPath $result)) {
        Start-Sleep -Milliseconds 200
    }
    if (-not (Test-Path -LiteralPath $result)) {
        throw "FreeCAD GUI smoke test produced no result within 20 seconds."
    }

    $outcome = Get-Content -LiteralPath $result -Raw
    Write-Output $outcome
    if (-not $outcome.StartsWith("PASS")) {
        throw "FreeCAD GUI smoke test failed."
    }
}
finally {
    Remove-Item Env:\GRINDING_RELIEF_GUI_SMOKE_RESULT -ErrorAction SilentlyContinue
    if ($process -and (Get-Process -Id $process.Id -ErrorAction SilentlyContinue)) {
        Stop-Process -Id $process.Id -Force
    }
    Get-Process | Where-Object {
        $_.ProcessName -like "FreeCAD*" -and
        $_.Path -eq $freeCad -and
        $_.StartTime -ge $startedAt.AddSeconds(-2)
    } | Stop-Process -Force
    if (Test-Path -LiteralPath $result) {
        Remove-Item -LiteralPath $result -Force
    }
}
