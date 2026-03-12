# Conversor de vídeo para iPhone (MP4)

Este projeto converte **todos os vídeos `.mp4` de uma pasta** para um MP4 **altamente compatível com iPhone**.

O script:
- Lê todos os `.mp4` de uma pasta (opcionalmente com subpastas)
- Converte e grava os arquivos convertidos em **outra pasta**
- Mantém a estrutura de subpastas (quando usado com `--recursive`)

## Requisitos

- **Python 3.10+**
- **ffmpeg** instalado e disponível no `PATH`

### Instalar Python no Windows (se `python` não funcionar)

Se ao rodar aparecer algo como "Python was not found", instale o Python e marque a opção **Add python.exe to PATH**.

Opção A (Winget):

```powershell
winget install --id Python.Python.3.12
```

Depois feche e reabra o terminal.

### Instalar ffmpeg no Windows (opções)

Opção A (Winget):

```powershell
winget install --id Gyan.FFmpeg
```

Opção B: baixar manualmente
- Baixe um build do FFmpeg e adicione a pasta `bin` ao `PATH`.

Para verificar:

```powershell
ffmpeg -version
```

Se der erro "ffmpeg não é reconhecido", você tem 2 opções:

1) Colocar o ffmpeg no `PATH` (mais simples a longo prazo), ou
2) Informar o caminho diretamente no script (sem mexer no `PATH`).

Exemplo usando caminho direto (ajuste para o seu PC):

```powershell
python .\convert_to_iphone.py "C:\entrada" "C:\saida" --recursive --ffmpeg "C:\ffmpeg\bin\ffmpeg.exe" --ffprobe "C:\ffmpeg\bin\ffprobe.exe"
```

Alternativa via variável de ambiente (sessão atual do PowerShell):

```powershell
$env:FFMPEG_PATH = "C:\ffmpeg\bin\ffmpeg.exe"
$env:FFPROBE_PATH = "C:\ffmpeg\bin\ffprobe.exe"
python .\convert_to_iphone.py "C:\entrada" "C:\saida" --recursive
```

## Como usar

Na pasta do projeto, rode:

```powershell
python .\convert_to_iphone.py "C:\caminho\entrada" "C:\caminho\saida" --recursive
```

## Gerar um executável (.exe)

Você pode gerar um executável para rodar sem Python instalado.

1) Rodar o setup (instala Python + FFmpeg + cria venv + instala PyInstaller):

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\setup_windows.ps1
```

2) Gerar o executável:

```powershell
.\build_exe.exe.ps1
```

O executável vai ficar em:
- `dist\ConversorVideoParaIphone.exe`

E um pacote portátil (executável + ffmpeg) vai ficar em:
- `portable\ConversorVideoParaIphone.exe`
- `portable\ffmpeg\bin\ffmpeg.exe`
- `portable\ffmpeg\bin\ffprobe.exe`

Uso (igual ao script):

```powershell
.\dist\ConversorVideoParaIphone.exe "C:\entrada" "C:\saida" --recursive
```

Observação: o `.exe` ainda precisa do **FFmpeg/FFprobe** instalados (ou você informa `--ffmpeg`/`--ffprobe` ou `FFMPEG_PATH`/`FFPROBE_PATH`).
No pacote `portable\` isso já vem junto e o app detecta automaticamente.

### Garantir "sem perda" de qualidade

Por padrão o script usa `--quality copy-or-lossless`:

- Se o arquivo já estiver no combo aceito (MP4 + **H.264 yuv420p** + **AAC/ALAC**), ele faz **remux** (`-c copy`) e coloca `faststart` **sem recomprimir**.
- Se não estiver, ele tenta reencodar em modo **lossless** (**x264 `qp=0`**) e áudio **ALAC** (lossless), mantendo resolução/fps originais.

Importante: para ser uma garantia real de “sem perda adicional”, o modo `lossless` **só roda** quando o vídeo de origem já é **8-bit 4:2:0** (`yuv420p`/`yuvj420p`).
Se o seu arquivo for, por exemplo, **10-bit** ou **4:2:2**, converter para o padrão mais aceito no iPhone (8-bit 4:2:0) inevitavelmente envolve conversão (perda). Nesse caso o script aborta e sugere usar `--quality lossy`.

Exemplo (padrão, recomendado para “não perder qualidade”):

```powershell
python .\convert_to_iphone.py "C:\entrada" "C:\saida" --recursive
```

Forçar somente remux sem perda (falha se não for compatível):

```powershell
python .\convert_to_iphone.py "C:\entrada" "C:\saida" --recursive --quality copy
```

Forçar reencode lossless (pode gerar arquivos bem maiores):

```powershell
python .\convert_to_iphone.py "C:\entrada" "C:\saida" --recursive --quality lossless
```

### Opções úteis

- Sobrescrever arquivos já existentes na saída:

```powershell
python .\convert_to_iphone.py "C:\entrada" "C:\saida" --recursive --overwrite
```

- Modo **mais conservador** (padrão):
  - H.264 Baseline (Level 3.1)
  - `yuv420p`
  - **limita largura a 1280px** e força **30fps**
  - AAC estéreo 48kHz

Esse é o padrão porque tende a ser o que “mais passa em tudo” (inclusive aparelhos mais antigos).

Para usar esse perfil de compatibilidade com recompressão (perda), rode com:

```powershell
python .\convert_to_iphone.py "C:\entrada" "C:\saida" --recursive --quality lossy
```

- Modo **iPhones modernos** (mantém resolução/fps; ainda muito compatível):

```powershell
python .\convert_to_iphone.py "C:\entrada" "C:\saida" --recursive --quality lossy --modern
```

## Observações importantes

- “100% de certeza” depende também do **arquivo de origem** (se estiver corrompido) e do **app** onde você vai importar (Fotos, Arquivos, WhatsApp etc.).
- O formato gerado aqui é o combo mais comum e aceito: **MP4 + H.264 + AAC**, com `faststart`.

## Troubleshooting

- Erro: `Não encontrei 'ffmpeg' no PATH`
  - Instale o FFmpeg e reabra o terminal, ou use `--ffmpeg`/`--ffprobe`.
- Erro: `Python was not found` / `python não é reconhecido`
  - Instale o Python e marque **Add python.exe to PATH**, depois reabra o terminal.
- Se algum arquivo falhar:
  - O script continua com os demais e no final mostra quantos falharam.
