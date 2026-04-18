"""文字起こし処理のコア。Streamlitに依存しない層。"""
import mlx_whisper


DEFAULT_MODEL = "mlx-community/whisper-large-v3-mlx"


def transcribe(
    audio_path: str,
    model_repo: str = DEFAULT_MODEL,
    language: str = "ja",
    initial_prompt: str | None = None,
) -> dict:
    """音声ファイルを文字起こしする。"""
    result = mlx_whisper.transcribe(
        audio_path,
        path_or_hf_repo=model_repo,
        language=language,
        initial_prompt=initial_prompt,
        verbose=False,
        # --- ハルシネーション対策 ---
        # condition_on_previous_text=False,  ← この行を削除(Trueがデフォルト)
        temperature=(0.0, 0.2, 0.4, 0.6, 0.8, 1.0),  # ループ検出時のfallback
        compression_ratio_threshold=2.4,
        logprob_threshold=-1.0,
        no_speech_threshold=0.6,
    )
    return result


def transcribe_chunk(
    chunk_path: str,
    time_offset: float,
    language: str = "ja",
    initial_prompt: str | None = None,
) -> dict:
    """単一チャンクを文字起こしし、タイムスタンプを全体時刻にオフセット。"""
    result = transcribe(
        audio_path=chunk_path,
        language=language,
        initial_prompt=initial_prompt,
    )
    for seg in result.get("segments", []):
        seg["start"] += time_offset
        seg["end"] += time_offset
    return result