$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
python make_icon.py
if ($LASTEXITCODE) { throw "Icon build failed" }
python -m PyInstaller --noconfirm --clean --windowed --onefile --icon assets/claim.ico --add-data "assets/claim.ico:assets" --name BitClaimSync app.py
if ($LASTEXITCODE) { throw 'Build failed' }
