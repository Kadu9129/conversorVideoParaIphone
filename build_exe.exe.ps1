$ErrorActionPreference = "Stop"

Write-Host "== Build: gerando executável (.exe) ==" -ForegroundColor Cyan

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
  throw "venv não encontrado. Rode primeiro: .\\setup_windows.ps1"
}

$py = ".\.venv\Scripts\python.exe"

& $py -m pip install -r .\requirements.txt | Out-Host

# Output: dist\ConversorVideoParaIphone.exe
& $py -m PyInstaller --onefile --clean --name "ConversorVideoParaIphone" .\convert_to_iphone.py | Out-Host

Write-Host "Executável gerado em: .\\dist\\ConversorVideoParaIphone.exe" -ForegroundColor Green
Write-Host "Exemplo de uso:" -ForegroundColor Green
Write-Host ".\\dist\\ConversorVideoParaIphone.exe \"C:\\entrada\" \"C:\\saida\" --recursive" -ForegroundColor Green

Write-Host "== Build: criando pacote portátil (portable\\) ==" -ForegroundColor Cyan

$portableDir = ".\\portable"
$portableFfmpegBin = Join-Path $portableDir "ffmpeg\\bin"

if (Test-Path $portableDir) {
  Remove-Item -Recurse -Force $portableDir
}

New-Item -ItemType Directory -Path $portableFfmpegBin | Out-Null

Copy-Item ".\\dist\\ConversorVideoParaIphone.exe" -Destination $portableDir

# Prefer local ffmpeg folder if present (repo already has ffmpeg\\bin)
$localFfmpeg = ".\\ffmpeg\\bin\\ffmpeg.exe"
$localFfprobe = ".\\ffmpeg\\bin\\ffprobe.exe"

if ((Test-Path $localFfmpeg) -and (Test-Path $localFfprobe)) {
  Copy-Item $localFfmpeg -Destination $portableFfmpegBin
  Copy-Item $localFfprobe -Destination $portableFfmpegBin
  if (Test-Path ".\\ffmpeg\\LICENSE") {
    Copy-Item ".\\ffmpeg\\LICENSE" -Destination (Join-Path $portableDir "ffmpeg")
  }
} else {
  # Fallback: copy from PATH if available
  $ffmpegCmd = Get-Command ffmpeg -ErrorAction SilentlyContinue
  $ffprobeCmd = Get-Command ffprobe -ErrorAction SilentlyContinue
  if (-not $ffmpegCmd -or -not $ffprobeCmd) {
    throw "Não encontrei ffmpeg/ffprobe nem em .\\ffmpeg\\bin nem no PATH. Instale o FFmpeg ou coloque os executáveis em .\\ffmpeg\\bin."
  }
  Copy-Item $ffmpegCmd.Source -Destination $portableFfmpegBin
  Copy-Item $ffprobeCmd.Source -Destination $portableFfmpegBin
}

Write-Host "Pacote portátil criado em: .\\portable\\" -ForegroundColor Green
Write-Host "Uso:" -ForegroundColor Green
Write-Host ".\\portable\\ConversorVideoParaIphone.exe \"C:\\entrada\" \"C:\\saida\" --recursive" -ForegroundColor Green
