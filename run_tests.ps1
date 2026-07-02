$ErrorActionPreference = "Stop"
$env:PYTHONDONTWRITEBYTECODE = "1"

$freeCadCmd = "C:\Program Files\FreeCAD 1.1\bin\FreeCADCmd.exe"
if (-not (Test-Path -LiteralPath $freeCadCmd)) {
    throw "FreeCADCmd.exe was not found at $freeCadCmd"
}

$runner = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "tests\run_tests.py")).Path
$runnerForPython = $runner.Replace("\", "/").Replace("'", "\'")
$pythonCode = "_p=r'$runnerForPython'; exec(compile(open(_p, encoding='utf-8').read(), _p, 'exec'), {'__file__': _p, '__name__': '__main__'})"

& $freeCadCmd -c $pythonCode
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
