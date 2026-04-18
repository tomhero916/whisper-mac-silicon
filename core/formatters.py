"""出力フォーマッタ。SRT変換、メタデータヘッダ生成。"""
from datetime import datetime


def format_timestamp_srt(seconds: float) -> str:
    """秒数を SRT形式のタイムスタンプ (HH:MM:SS,mmm) に変換。"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def to_srt(segments: list[dict]) -> str:
    """Whisperのsegmentsリストを SRT文字列に変換。"""
    lines = []
    for i, seg in enumerate(segments, start=1):
        start = format_timestamp_srt(seg["start"])
        end = format_timestamp_srt(seg["end"])
        text = seg["text"].strip()
        lines.append(f"{i}\n{start} --> {end}\n{text}\n")
    return "\n".join(lines)


def make_metadata_header(
    source_filename: str,
    model: str,
    language: str,
    initial_prompt: str | None,
) -> str:
    """テキスト出力の先頭に付けるメタデータヘッダ。"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    prompt_display = initial_prompt if initial_prompt else "(none)"
    header = f"""# 文字起こし結果
# 作成日時: {now}
# 元ファイル: {source_filename}
# モデル: {model}
# 言語: {language}
# initial_prompt: {prompt_display}
# ---

"""
    return header