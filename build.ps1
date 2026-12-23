$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
python -m PyInstaller --noconfirm --clean --windowed --onefile --name BitClaimSync app.py
if ($LASTEXITCODE) { throw 'Build failed' }
