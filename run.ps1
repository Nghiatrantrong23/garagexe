$ErrorActionPreference = 'Stop'
$garageLocalPython = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
$garageRuntimeFile = Join-Path $PSScriptRoot 'runtime.local.json'
if (Test-Path -LiteralPath $garageLocalPython) {
    $garagePython = $garageLocalPython
} elseif (Test-Path -LiteralPath $garageRuntimeFile) {
    $garagePython = (Get-Content -LiteralPath $garageRuntimeFile -Raw | ConvertFrom-Json).python
} else {
    throw 'Chua co moi truong Python. Xem huong dan cai dat trong README.md.'
}
if (-not (Test-Path -LiteralPath $garagePython)) {
    throw 'Khong tim thay Python. Hay tao lai .venv theo README.md.'
}
$env:PYTHONDONTWRITEBYTECODE = '1'
Start-Process -FilePath $garagePython -ArgumentList ('"' + (Join-Path $PSScriptRoot 'main.py') + '"') -WorkingDirectory $PSScriptRoot -WindowStyle Hidden
