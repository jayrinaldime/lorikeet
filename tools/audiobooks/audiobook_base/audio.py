"""Chapter WAV synthesis and ffmpeg MP3 encoding."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
from tqdm import tqdm

from .models import SAMPLE_RATE, Chapter
from .text import split_into_chunks

WAV_FLUSH_SAMPLES = (
    10 * 1024 * 1024
) // 4  # ~10 MB float32 buffer before flushing to disk


def encode_mp3(
    wav_path: Path,
    mp3_path: Path,
    bitrate: str,
    title: str,
    album: str,
    artist: str,
    track_num: int,
    total_tracks: int,
    cover_path: Path | None = None,
) -> None:
    """Encode WAV to MP3 with ID3v2 metadata and optional cover art using ffmpeg."""
    tmp_mp3 = mp3_path.with_suffix(".tmp.mp3")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav_path)]

    if cover_path is not None and cover_path.exists():
        cmd += [
            "-i",
            str(cover_path),
            "-map",
            "0:a",
            "-map",
            "1:v",
            "-c:v",
            "copy",
            "-metadata:s:v",
            "title=Album cover",
            "-metadata:s:v",
            "comment=Cover (front)",
        ]

    cmd += [
        "-c:a",
        "libmp3lame",
        "-b:a",
        bitrate,
        "-ar",
        str(SAMPLE_RATE),
        "-id3v2_version",
        "3",
        "-metadata",
        f"title={title}",
        "-metadata",
        f"album={album}",
        "-metadata",
        f"artist={artist}",
        "-metadata",
        f"track={track_num}/{total_tracks}",
        str(tmp_mp3),
    ]

    result = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        tmp_mp3.unlink(missing_ok=True)
        raise RuntimeError(f"ffmpeg failed: {result.stderr.strip()}")
    tmp_mp3.replace(mp3_path)


def synthesize_chapter_to_wav(
    pipeline,
    chapter: Chapter,
    wav_path: Path,
    voice: str,
    speed: float,
    pause_seconds: float,
    announce_title: bool,
    flush_samples: int = WAV_FLUSH_SAMPLES,
) -> float:
    """Synthesize all paragraphs of a chapter to a WAV file with ~10 MB RAM buffering."""
    import soundfile as sf

    paragraphs = list(chapter.paragraphs)
    if announce_title and paragraphs:
        first_norm = paragraphs[0].lower().strip(" .:;-")
        title_norm = chapter.title.lower().strip(" .:;-")
        if not first_norm.startswith(title_norm):
            paragraphs.insert(0, chapter.title)

    # Flatten into (chunk_text, is_end_of_paragraph)
    work_items: list[tuple[str, bool]] = []
    for para in paragraphs:
        chunks = split_into_chunks(para)
        for i, chunk in enumerate(chunks):
            work_items.append((chunk, i == len(chunks) - 1))

    silence = (
        np.zeros(int(SAMPLE_RATE * pause_seconds), dtype=np.float32)
        if pause_seconds > 0
        else None
    )
    buffer: list[np.ndarray] = []
    buffered_samples = 0
    total_samples = 0

    pbar = tqdm(
        work_items,
        desc=f"Ch {chapter.index:02d}",
        unit="chunk",
        leave=False,
    )
    with sf.SoundFile(
        str(wav_path), mode="w", samplerate=SAMPLE_RATE, channels=1, subtype="PCM_16"
    ) as wav_file:

        def flush() -> None:
            nonlocal buffered_samples
            if not buffer:
                return
            wav_file.write(np.concatenate(buffer))
            buffer.clear()
            buffered_samples = 0

        for chunk_text, is_para_end in pbar:
            for _, _, audio in pipeline(
                chunk_text, voice=voice, speed=speed, split_pattern=r"\n+"
            ):
                if audio is not None and len(audio) > 0:
                    arr = np.asarray(audio, dtype=np.float32)
                    buffer.append(arr)
                    buffered_samples += len(arr)
                    total_samples += len(arr)
            if is_para_end and silence is not None and total_samples > 0:
                buffer.append(silence)
                buffered_samples += len(silence)
                total_samples += len(silence)
            if buffered_samples >= flush_samples:
                flush()

        flush()
        if total_samples == 0:
            wav_file.write(np.zeros(SAMPLE_RATE, dtype=np.float32))
            total_samples = SAMPLE_RATE

    return total_samples / SAMPLE_RATE
