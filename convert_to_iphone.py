#!/usr/bin/env python3
"""Batch converter: MP4 -> iPhone-compatible MP4.

Quality modes:
- copy-or-lossless (default): if already iPhone-friendly, do stream-copy remux (no loss);
    otherwise do a strict lossless re-encode (x264 qp=0 + ALAC) when it can be guaranteed
    to not introduce additional loss.
- copy: only remux without re-encoding (no quality loss; fails if not already compatible).
- lossless: strict no-additional-loss re-encode (may create huge files).
- lossy: recompress with CRF (use when you prefer compatibility/smaller files).

Requires: ffmpeg + ffprobe disponíveis no PATH.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any, Iterable


VIDEO_EXTS = {".mp4"}


class QualityMode:
    COPY = "copy"
    LOSSLESS = "lossless"
    COPY_OR_LOSSLESS = "copy-or-lossless"
    LOSSY = "lossy"


def _is_video_file(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in VIDEO_EXTS


def _iter_videos(input_dir: Path, recursive: bool) -> Iterable[Path]:
    if recursive:
        yield from (p for p in input_dir.rglob("*") if _is_video_file(p))
    else:
        yield from (p for p in input_dir.iterdir() if _is_video_file(p))


def _ensure_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError(
            "Não encontrei 'ffmpeg' no PATH. Instale o ffmpeg e reinicie o terminal."
        )
    return ffmpeg


def _ensure_ffprobe() -> str:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise FileNotFoundError(
            "Não encontrei 'ffprobe' no PATH. O ffprobe vem junto com o ffmpeg; instale o pacote completo e reinicie o terminal."
        )
    return ffprobe


def _resolve_tool_path(explicit_path: str | None, tool_name: str) -> str:
    if explicit_path:
        p = Path(explicit_path)
        if p.exists() and p.is_file():
            return str(p)
        raise FileNotFoundError(
            f"Caminho informado para {tool_name} não existe: {explicit_path}"
        )
    env_key = f"{tool_name.upper()}_PATH"
    env_path = os.environ.get(env_key)
    if env_path:
        p = Path(env_path)
        if p.exists() and p.is_file():
            return str(p)
        raise FileNotFoundError(
            f"Variável {env_key} aponta para um arquivo inexistente: {env_path}"
        )

    # Portable mode: look for ffmpeg/ffprobe shipped next to the script/.exe
    exe_dir_candidates: list[Path] = []
    try:
        exe_dir_candidates.append(Path(sys.executable).resolve().parent)
    except Exception:
        pass
    try:
        exe_dir_candidates.append(Path(sys.argv[0]).resolve().parent)
    except Exception:
        pass
    # De-duplicate while preserving order
    seen: set[Path] = set()
    exe_dirs: list[Path] = []
    for d in exe_dir_candidates:
        if d not in seen:
            seen.add(d)
            exe_dirs.append(d)

    tool_filename = f"{tool_name}.exe" if os.name == "nt" else tool_name
    for base_dir in exe_dirs:
        for candidate in (
            base_dir / tool_filename,
            base_dir / "bin" / tool_filename,
            base_dir / "ffmpeg" / "bin" / tool_filename,
        ):
            if candidate.exists() and candidate.is_file():
                return str(candidate)

    if tool_name == "ffmpeg":
        return _ensure_ffmpeg()
    if tool_name == "ffprobe":
        return _ensure_ffprobe()
    raise ValueError(f"Tool desconhecida: {tool_name}")


def _probe_file(ffprobe: str, input_file: Path) -> dict[str, Any]:
    args = [
        ffprobe,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(input_file),
    ]
    # Capture as bytes to avoid Windows console encoding issues (cp1252) that can
    # crash decoding threads with UnicodeDecodeError.
    completed = subprocess.run(args, check=False, capture_output=True)

    stdout_b: bytes = completed.stdout or b""
    stderr_b: bytes = completed.stderr or b""

    def _decode(b: bytes) -> str:
        # ffprobe JSON is typically UTF-8; use replace as a safety net.
        try:
            return b.decode("utf-8")
        except UnicodeDecodeError:
            return b.decode("utf-8", errors="replace")

    stdout_s = _decode(stdout_b)
    stderr_s = _decode(stderr_b)

    if completed.returncode != 0:
        raise RuntimeError(
            f"ffprobe falhou para '{input_file}'.\nSTDERR: {stderr_s.strip()}"
        )

    # Some files may still produce empty output; fail with context.
    if not stdout_s.strip():
        raise RuntimeError(
            f"ffprobe não retornou JSON para '{input_file}'.\nSTDERR: {stderr_s.strip()}"
        )

    try:
        return json.loads(stdout_s)
    except json.JSONDecodeError as exc:
        preview = stdout_s.strip()[:500]
        raise RuntimeError(
            f"Saída do ffprobe não é JSON válido para '{input_file}': {exc}\n"
            f"STDOUT (início): {preview}\nSTDERR: {stderr_s.strip()}"
        ) from exc


def _first_stream(probe: dict[str, Any], codec_type: str) -> dict[str, Any] | None:
    for s in probe.get("streams", []) or []:
        if s.get("codec_type") == codec_type:
            return s
    return None


def _is_strict_lossless_safe(probe: dict[str, Any]) -> tuple[bool, str]:
    """Returns (ok, reason). Strict means: no additional loss is introduced.

    We only allow sources that are already 8-bit 4:2:0 (yuv420p/yuvj420p). Otherwise,
    converting to iPhone-friendly yuv420p would require chroma/bitdepth/range conversion.
    """

    v = _first_stream(probe, "video")
    if not v:
        return False, "Arquivo não tem stream de vídeo."

    pix_fmt = (v.get("pix_fmt") or "").lower()
    if not pix_fmt:
        return False, "Não consegui detectar o 'pix_fmt' do vídeo (ffprobe)."

    # 10-bit / 12-bit etc.
    if any(token in pix_fmt for token in ("10", "12", "16")):
        return (
            False,
            f"Vídeo parece ser >8-bit ({pix_fmt}). Converter para 8-bit (iPhone) causaria perda.",
        )

    if pix_fmt not in {"yuv420p", "yuvj420p"}:
        return (
            False,
            f"Vídeo não é 4:2:0 ({pix_fmt}). Converter para yuv420p causaria perda.",
        )

    return True, "ok"


def _is_iphone_friendly_for_copy(probe: dict[str, Any]) -> tuple[bool, str]:
    """Returns (ok, reason) for doing stream copy without quality loss.

    This is intentionally conservative. If ok, we can remux with -c copy + faststart.
    """

    v = _first_stream(probe, "video")
    if not v:
        return False, "Sem stream de vídeo."

    if (v.get("codec_name") or "").lower() != "h264":
        return False, "Vídeo não é H.264."

    pix_fmt = (v.get("pix_fmt") or "").lower()
    if pix_fmt not in {"yuv420p", "yuvj420p"}:
        return False, "Vídeo não está em yuv420p."

    a = _first_stream(probe, "audio")
    if a:
        acodec = (a.get("codec_name") or "").lower()
        if acodec not in {"aac", "alac"}:
            return False, "Áudio não é AAC/ALAC."

    return True, "ok"


def _build_ffmpeg_args_copy(
    ffmpeg: str,
    input_file: Path,
    output_file: Path,
    overwrite: bool,
) -> list[str]:
    return [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-stats",
        "-y" if overwrite else "-n",
        "-i",
        str(input_file),
        "-map",
        "0:v:0?",
        "-map",
        "0:a:0?",
        "-map_metadata",
        "0",
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        str(output_file),
    ]


def _build_ffmpeg_args_lossless(
    ffmpeg: str,
    input_file: Path,
    output_file: Path,
    overwrite: bool,
    preset: str,
) -> list[str]:
    # Lossless video: x264 qp=0.
    # Lossless audio: ALAC.
    # We only allow sources already in 8-bit 4:2:0 to keep this strictly "no additional loss".
    vf = "pad=ceil(iw/2)*2:ceil(ih/2)*2,format=yuv420p"
    return [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-stats",
        "-y" if overwrite else "-n",
        "-i",
        str(input_file),
        "-map",
        "0:v:0?",
        "-map",
        "0:a:0?",
        "-map_metadata",
        "0",
        "-movflags",
        "+faststart",
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-qp",
        "0",
        "-pix_fmt",
        "yuv420p",
        "-vf",
        vf,
        "-c:a",
        "alac",
        str(output_file),
    ]


def _build_ffmpeg_args(
    ffmpeg: str,
    input_file: Path,
    output_file: Path,
    overwrite: bool,
    modern: bool,
    crf: int,
    preset: str,
) -> list[str]:
    common = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-stats",
        "-y" if overwrite else "-n",
        "-i",
        str(input_file),
        "-map",
        "0:v:0?",
        "-map",
        "0:a:0?",
        "-map_metadata",
        "0",
        "-movflags",
        "+faststart",
    ]

    if modern:
        # More modern, keeps resolution/fps; still very compatible on iPhones.
        vf = "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p"
        v = [
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            preset,
            "-crf",
            str(crf),
            "-vf",
            vf,
        ]
    else:
        # Conservative for maximum acceptance (even older devices):
        # - Baseline profile (no B-frames), Level 3.1
        # - Limit width to 1280, keep aspect (-2 guarantees even height)
        # - Force 30fps
        vf = "scale='min(1280,iw)':-2:flags=lanczos,fps=30,format=yuv420p"
        v = [
            "-c:v",
            "libx264",
            "-profile:v",
            "baseline",
            "-level",
            "3.1",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            preset,
            "-crf",
            str(crf),
            "-vf",
            vf,
        ]

    a = [
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-ac",
        "2",
        "-ar",
        "48000",
    ]

    return common + v + a + [str(output_file)]


def _relative_to_input(input_dir: Path, file_path: Path) -> Path:
    try:
        return file_path.relative_to(input_dir)
    except ValueError:
        # Fallback: should not happen if iterating from input_dir
        return Path(file_path.name)


def convert_folder(
    input_dir: Path,
    output_dir: Path,
    recursive: bool,
    overwrite: bool,
    modern: bool,
    quality: str,
    ffmpeg_path: str | None,
    ffprobe_path: str | None,
    crf: int,
    preset: str,
) -> int:
    ffmpeg = _resolve_tool_path(ffmpeg_path, "ffmpeg")
    ffprobe = _resolve_tool_path(ffprobe_path, "ffprobe")

    videos = list(_iter_videos(input_dir, recursive=recursive))
    if not videos:
        print("Nenhum .mp4 encontrado na pasta de entrada.")
        return 0

    output_dir.mkdir(parents=True, exist_ok=True)

    failures = 0
    for idx, src in enumerate(videos, start=1):
        rel = _relative_to_input(input_dir, src)
        dst = output_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)

        # Keep name; ensure .mp4 extension
        dst = dst.with_suffix(".mp4")

        try:
            probe = _probe_file(ffprobe, src)
        except Exception as exc:
            print(f"ERRO lendo metadados (ffprobe) de '{src}': {exc}")
            failures += 1
            continue

        mode = quality
        if quality == QualityMode.COPY_OR_LOSSLESS:
            ok_copy, _ = _is_iphone_friendly_for_copy(probe)
            mode = QualityMode.COPY if ok_copy else QualityMode.LOSSLESS

        print(f"[{idx}/{len(videos)}] {src.name} -> {dst} ({mode})")

        if mode == QualityMode.COPY:
            ok_copy, reason = _is_iphone_friendly_for_copy(probe)
            if not ok_copy:
                print(
                    f"Pulando (copy) pois não é compatível para remux sem perda: {reason}\n"
                    "Dica: use --quality lossless (sem perda adicional) ou --quality lossy (maior compatibilidade)."
                )
                failures += 1
                continue
            args = _build_ffmpeg_args_copy(
                ffmpeg=ffmpeg,
                input_file=src,
                output_file=dst,
                overwrite=overwrite,
            )
        elif mode == QualityMode.LOSSLESS:
            ok_lossless, reason = _is_strict_lossless_safe(probe)
            if not ok_lossless:
                print(
                    "Não dá para garantir 'sem perda' neste arquivo: "
                    f"{reason}\n"
                    "Se você preferir compatibilidade ao invés de garantia de 0 perda, rode com: --quality lossy"
                )
                failures += 1
                continue
            args = _build_ffmpeg_args_lossless(
                ffmpeg=ffmpeg,
                input_file=src,
                output_file=dst,
                overwrite=overwrite,
                preset=preset,
            )
        else:
            # LOSSY
            args = _build_ffmpeg_args(
                ffmpeg=ffmpeg,
                input_file=src,
                output_file=dst,
                overwrite=overwrite,
                modern=modern,
                crf=crf,
                preset=preset,
            )

        try:
            completed = subprocess.run(args, check=False)
        except OSError as exc:
            print(f"ERRO executando ffmpeg para '{src}': {exc}")
            failures += 1
            continue

        if completed.returncode != 0:
            print(f"Falhou ao converter: {src}")
            failures += 1

    if failures:
        print(f"Concluído com erros: {failures} arquivo(s) falharam.")
        return 2

    print("Concluído: todos os arquivos foram convertidos.")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description=(
            "Converte todos os .mp4 de uma pasta para MP4 compatível com iPhone. "
            "Para 'não perder qualidade', use --quality copy-or-lossless (padrão)."
        )
    )
    p.add_argument("input_dir", type=Path, help="Pasta com os .mp4 de entrada")
    p.add_argument("output_dir", type=Path, help="Pasta onde salvar os convertidos")
    p.add_argument(
        "--recursive",
        action="store_true",
        help="Procura .mp4 também em subpastas",
    )
    p.add_argument(
        "--overwrite",
        action="store_true",
        help="Sobrescreve arquivos já existentes na saída",
    )
    p.add_argument(
        "--quality",
        default=QualityMode.COPY_OR_LOSSLESS,
        choices=[
            QualityMode.COPY_OR_LOSSLESS,
            QualityMode.COPY,
            QualityMode.LOSSLESS,
            QualityMode.LOSSY,
        ],
        help=(
            "Modo de qualidade: "
            "copy-or-lossless (padrão: tenta remux sem perda; senão lossless), "
            "copy (somente remux sem perda), "
            "lossless (re-encode sem perda adicional: x264 qp=0 + ALAC), "
            "lossy (re-encode com perda usando CRF)."
        ),
    )
    p.add_argument(
        "--ffmpeg",
        default=None,
        help=(
            "Caminho explícito para ffmpeg.exe (opcional). "
            "Alternativa: defina a variável de ambiente FFMPEG_PATH."
        ),
    )
    p.add_argument(
        "--ffprobe",
        default=None,
        help=(
            "Caminho explícito para ffprobe.exe (opcional). "
            "Alternativa: defina a variável de ambiente FFPROBE_PATH."
        ),
    )
    p.add_argument(
        "--modern",
        action="store_true",
        help="(Somente --quality lossy) Não limita para 720p/30fps; mantém resolução/fps (ainda compatível para iPhones modernos)",
    )
    p.add_argument(
        "--crf",
        type=int,
        default=23,
        help="(Somente --quality lossy) Qualidade do vídeo (x264 CRF). Menor = melhor/maior arquivo. Padrão: 23",
    )
    p.add_argument(
        "--preset",
        default="veryfast",
        choices=["ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow"],
        help="Preset do x264 (velocidade vs compressão). Padrão: veryfast",
    )
    return p.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)

    input_dir: Path = args.input_dir
    output_dir: Path = args.output_dir

    if not input_dir.exists() or not input_dir.is_dir():
        print("A pasta de entrada não existe ou não é uma pasta.")
        return 1

    try:
        return convert_folder(
            input_dir=input_dir,
            output_dir=output_dir,
            recursive=bool(args.recursive),
            overwrite=bool(args.overwrite),
            modern=bool(args.modern),
            quality=str(args.quality),
            ffmpeg_path=str(args.ffmpeg) if args.ffmpeg else None,
            ffprobe_path=str(args.ffprobe) if args.ffprobe else None,
            crf=int(args.crf),
            preset=str(args.preset),
        )
    except FileNotFoundError as exc:
        print(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
