# RanchaAlerta · inicia la API (puerto 8000) y el panel (puerto 3000) en Windows.
#   powershell -ExecutionPolicy Bypass -File iniciar.ps1          (primera vez: agrega -Demo)
param([switch]$Demo)
$raiz = $PSScriptRoot
$py = Join-Path $raiz '.venv\Scripts\python.exe'
if (-not (Test-Path (Join-Path $raiz '.env'))) { & $py (Join-Path $raiz 'scripts\setup_env.py') }
if ($Demo) { & $py (Join-Path $raiz 'scripts\seed.py') }
Start-Process -FilePath $py -ArgumentList '-m','uvicorn','api.main:app','--app-dir','app','--port','8000' -WorkingDirectory $raiz -WindowStyle Minimized
Start-Process -FilePath 'npx.cmd' -ArgumentList 'next','start','-p','3000' -WorkingDirectory (Join-Path $raiz 'app\web') -WindowStyle Minimized
Start-Sleep -Seconds 4
Start-Process 'http://localhost:3000'
Write-Host 'Panel: http://localhost:3000  ·  API: http://localhost:8000/api/docs'
Write-Host "Usuarios de demo: $(Join-Path $raiz 'app\data_runtime\CREDENCIALES_DEMO.txt')"
