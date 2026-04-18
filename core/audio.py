"""音声前処理:ffmpeg正規化、VADによるチャンク分割。"""
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from silero_vad import load_silero_vad, get_speech_timestamps


SAMPLE_RATE = 16000  # Whisper / VAD が要求するサンプルレート
TARGET_CHUNK_SEC = 600  # 目標チャンク長 = 10分
MAX_CHUNK_SEC = 720     # 絶対上限 = 12分(長すぎるとWhisperがキツい)
MIN_CHUNK_SEC = 60      # 下限 = 1分(短すぎるとオーバーヘッドが無駄)


def normalize_audio(input_path: str) -> str:
    """ffmpegで16kHz mono wavに正規化。正規化済みファイルのパスを返す。"""
    output_path = tempfile.NamedTemporaryFile(
        suffix=".wav", delete=False
    ).name
    cmd = [
        "ffmpeg", "-y", "-i", input_path,
        "-ac", "1",           # mono
        "-ar", str(SAMPLE_RATE),  # 16kHz
        "-c:a", "pcm_s16le",
        output_path,
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return output_path


def get_audio_duration(wav_path: str) -> float:
    """WAVファイルの長さ(秒)を取得。"""
    info = sf.info(wav_path)
    return info.duration


def split_by_vad(wav_path: str) -> list[dict]:
    """VADで無音区間を検出し、~10分チャンクに分割。

    Returns:
        [{"start": 秒, "end": 秒, "path": チャンクファイルパス}, ...]
    """
    # 音声読み込み
    audio, sr = sf.read(wav_path, dtype="float32")
    assert sr == SAMPLE_RATE, f"Expected {SAMPLE_RATE}Hz, got {sr}"

    duration = len(audio) / SAMPLE_RATE

    # 短い音声はそのまま1チャンクとして返す
    if duration <= TARGET_CHUNK_SEC:
        return [{"start": 0.0, "end": duration, "path": wav_path}]

    # VAD実行
    model = load_silero_vad()
    audio_tensor = torch.from_numpy(audio)
    speech_timestamps = get_speech_timestamps(
        audio_tensor,
        model,
        sampling_rate=SAMPLE_RATE,
        return_seconds=True,
    )

    # 無音区間(speech間のギャップ)の位置リストを作る
    silence_points = []
    for i in range(len(speech_timestamps) - 1):
        gap_start = speech_timestamps[i]["end"]
        gap_end = speech_timestamps[i + 1]["start"]
        gap_mid = (gap_start + gap_end) / 2
        silence_points.append(gap_mid)

    # TARGET_CHUNK_SEC 付近の無音点でチャンク境界を決定
    chunk_boundaries = [0.0]
    current_start = 0.0
    while current_start + TARGET_CHUNK_SEC < duration:
        target = current_start + TARGET_CHUNK_SEC
        # target に最も近い無音点を探す
        candidates = [
            p for p in silence_points
            if current_start + MIN_CHUNK_SEC < p < current_start + MAX_CHUNK_SEC
        ]
        if candidates:
            # target に最も近いものを選ぶ
            boundary = min(candidates, key=lambda x: abs(x - target))
        else:
            # 無音点が見つからない(ずっと話し続けている)場合は強制分割
            boundary = current_start + TARGET_CHUNK_SEC

        chunk_boundaries.append(boundary)
        current_start = boundary

    chunk_boundaries.append(duration)

# 実際にチャンクファイルを生成(無音trim付き)
    chunks = []
    for i in range(len(chunk_boundaries) - 1):
        start = chunk_boundaries[i]
        end = chunk_boundaries[i + 1]
        start_sample = int(start * SAMPLE_RATE)
        end_sample = int(end * SAMPLE_RATE)
        chunk_audio = audio[start_sample:end_sample]

        # ★ 無音trim:チャンクの前後の無音を削る
        chunk_audio = _trim_silence(chunk_audio)

        chunk_path = tempfile.NamedTemporaryFile(
            suffix=".wav", delete=False
        ).name
        sf.write(chunk_path, chunk_audio, SAMPLE_RATE)

        chunks.append({
            "start": start,
            "end": end,
            "path": chunk_path,
        })

    return chunks


def _trim_silence(audio: np.ndarray, threshold: float = 0.01, padding_sec: float = 0.3) -> np.ndarray:
    """音声の前後の無音を削る(paddingは残す)。

    threshold: この振幅以下を無音とみなす
    padding_sec: trim後に前後に残す余白(ブツ切れ防止)
    """
    # 音声の絶対値が閾値を超える最初と最後のインデックスを探す
    abs_audio = np.abs(audio)
    non_silent = np.where(abs_audio > threshold)[0]

    if len(non_silent) == 0:
        # 全部無音ならそのまま返す(短い空白を返すことでWhisperがスキップできる)
        return audio[:int(0.5 * SAMPLE_RATE)]

    padding = int(padding_sec * SAMPLE_RATE)
    start = max(0, non_silent[0] - padding)
    end = min(len(audio), non_silent[-1] + padding)
    return audio[start:end]