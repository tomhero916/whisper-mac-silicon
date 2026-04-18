"""チャンク処理のオーケストレーション。キャッシュ対応版。"""
import gc
import tempfile
import time
from typing import Iterator

import soundfile as sf

from core.audio import normalize_audio, split_by_vad, get_audio_duration, SAMPLE_RATE
from core.transcribe import transcribe_chunk
from core.cache import (
    compute_audio_hash,
    compute_params_hash,
    get_cache_dir,
    save_meta,
    load_meta,
    save_chunk_result,
    load_chunk_result,
    get_completed_chunks,
    save_chunks_info,
    load_chunks_info,
)


def _cleanup_between_chunks():
    """チャンク処理間の Metal / メモリ管理。"""
    try:
        import mlx.core as mx
        mx.metal.clear_cache()
    except (ImportError, AttributeError):
        pass
    gc.collect()
    time.sleep(0.5)  # Metal の非同期処理完了待ち


def _rebuild_chunks_from_info(normalized_path: str, chunks_info: list[dict]) -> list[dict]:
    """chunks.jsonから、チャンクファイル(wav)を再生成。"""
    from core.audio import _trim_silence

    audio, sr = sf.read(normalized_path, dtype="float32")
    chunks = []
    for info in chunks_info:
        start_sample = int(info["start"] * SAMPLE_RATE)
        end_sample = int(info["end"] * SAMPLE_RATE)
        chunk_audio = audio[start_sample:end_sample]
        chunk_audio = _trim_silence(chunk_audio)

        chunk_path = tempfile.NamedTemporaryFile(
            suffix=".wav", delete=False
        ).name
        sf.write(chunk_path, chunk_audio, SAMPLE_RATE)
        chunks.append({
            "start": info["start"],
            "end": info["end"],
            "path": chunk_path,
        })
    return chunks


def process_audio_chunked(
    input_path: str,
    source_filename: str,
    language: str = "ja",
    initial_prompt: str | None = None,
    resume: bool = False,
) -> Iterator[dict]:
    """音声を分割して順次処理。キャッシュがあればスキップして再開。"""

    audio_hash = compute_audio_hash(input_path)
    params_hash = compute_params_hash(language, initial_prompt)
    cache_dir = get_cache_dir(audio_hash, params_hash)

    existing_meta = load_meta(cache_dir)
    existing_chunks_info = load_chunks_info(cache_dir)

    if resume and existing_meta and existing_chunks_info:
        total_duration = existing_meta["total_duration"]
        normalized_path = normalize_audio(input_path)
        chunks = _rebuild_chunks_from_info(normalized_path, existing_chunks_info)
    else:
        normalized_path = normalize_audio(input_path)
        total_duration = get_audio_duration(normalized_path)
        chunks = split_by_vad(normalized_path)

        save_meta(cache_dir, {
            "source_filename": source_filename,
            "audio_hash": audio_hash,
            "params_hash": params_hash,
            "language": language,
            "initial_prompt": initial_prompt,
            "total_chunks": len(chunks),
            "total_duration": total_duration,
        })
        save_chunks_info(cache_dir, chunks)

    completed = get_completed_chunks(cache_dir, len(chunks)) if resume else set()

    yield {
        "type": "init",
        "total_chunks": len(chunks),
        "total_duration": total_duration,
        "already_completed": sorted(completed),
    }

    # 既完了のチャンクを先に流す
    for i in sorted(completed):
        cached = load_chunk_result(cache_dir, i)
        if cached:
            yield {
                "type": "chunk_done",
                "chunk_index": i,
                "total_chunks": len(chunks),
                "text": cached["text"],
                "segments": cached["segments"],
                "chunk_start": chunks[i]["start"],
                "chunk_end": chunks[i]["end"],
                "total_duration": total_duration,
                "from_cache": True,
            }

    # 未処理のチャンクを順次処理
    for i, chunk in enumerate(chunks):
        if i in completed:
            continue

        yield {
            "type": "chunk_start",
            "chunk_index": i,
            "total_chunks": len(chunks),
            "chunk_start": chunk["start"],
            "chunk_end": chunk["end"],
            "total_duration": total_duration,
        }

        result = transcribe_chunk(
            chunk_path=chunk["path"],
            time_offset=chunk["start"],
            language=language,
            initial_prompt=initial_prompt,
        )

        save_chunk_result(cache_dir, i, {
            "text": result["text"],
            "segments": result.get("segments", []),
        })

        yield {
            "type": "chunk_done",
            "chunk_index": i,
            "total_chunks": len(chunks),
            "text": result["text"],
            "segments": result.get("segments", []),
            "chunk_start": chunk["start"],
            "chunk_end": chunk["end"],
            "total_duration": total_duration,
            "from_cache": False,
        }

        # ★ 追加:チャンク処理後のメモリクリーンアップ
        _cleanup_between_chunks()

    yield {
        "type": "finished",
        "total_chunks": len(chunks),
        "total_duration": total_duration,
    }