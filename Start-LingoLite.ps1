$ErrorActionPreference = 'Stop'
$lingoPython = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
if (-not (Test-Path -LiteralPath $lingoPython)) {
    throw 'Please follow README.md to create .venv and install requirements first.'
}
Start-Process -FilePath $lingoPython -ArgumentList @('-m', 'lingolite') -WorkingDirectory $PSScriptRoot -WindowStyle Hidden

