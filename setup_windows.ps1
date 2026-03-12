Param(
  [string]$PythonWingetId = "Python.Python.3.12",
  [string]$FfmpegWingetId = "Gyan.FFmpeg"
)

$ErrorActionPreference = "Stop"

Write-Host "== Setup: Python + FFmpeg + venv ==" -ForegroundColor Cyan

function Assert-Command([string]$Name) {
  if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
    throw "Comando '$Name' não encontrado. Instale/ative e tente novamente."
  }
}

# winget is the simplest path on Windows 10/11
Assert-Command "winget"

Write-Host "Instalando Python via winget: $PythonWingetId" -ForegroundColor Yellow
winget install --id $PythonWingetId --silent --accept-package-agreements --accept-source-agreements | Out-Host

Write-Host "Instalando FFmpeg via winget: $FfmpegWingetId" -ForegroundColor Yellow
winget install --id $FfmpegWingetId --silent --accept-package-agreements --accept-source-agreements | Out-Host

# Refresh PATH in current session (best-effort)
$env:Path = [System.Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [System.Environment]::GetEnvironmentVariable('Path','User')

$pythonCmd = (Get-Command python -ErrorAction SilentlyContinue)
if (-not $pythonCmd) {
  Write-Host "Aviso: 'python' ainda não está no PATH nesta sessão." -ForegroundColor Yellow
  Write-Host "Feche e reabra o PowerShell e rode este script novamente (ou rode: python --version)." -ForegroundColor Yellow
}

Write-Host "Criando venv .venv" -ForegroundColor Yellow
if (-not (Test-Path ".\.venv")) {
  python -m venv .venv
}

Write-Host "Instalando dependências (PyInstaller)" -ForegroundColor Yellow
.\.venv\Scripts\python.exe -m pip install --upgrade pip | Out-Host
.\.venv\Scripts\python.exe -m pip install -r .\requirements.txt | Out-Host

Write-Host "Concluído. Agora rode: .\\build_exe.exe.ps1" -ForegroundColor Green
