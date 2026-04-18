"""チャンク結果のキャッシュ管理。中断・再開用。"""
import hashlib
import json
from pathlib import Path


CACHE_ROOT = Path(__file__).parent.parent / "cache"


def compute_audio_hash(audio_path: str) -> str:
    """音声ファイルのSHA256ハッシュ(最初の1MBだけで高速化)。"""
    h = hashlib.sha256()
    with open(audio_path, "rb") as f:
        h.update(f.read(1024 * 1024))
    return h.hexdigest()[:16]


def compute_params_hash(language: str, initial_prompt: str | None) -> str:
    """処理パラメータのハッシュ。"""
    params_str = f"{language}|{initial_prompt or ''}"
    return hashlib.sha256(params_str.encode("utf-8")).hexdigest()[:8]


def get_cache_dir(audio_hash: str, params_hash: str) -> Path:
    """キャッシュディレクトリのパスを返す(作成もする)。"""
    cache_dir = CACHE_ROOT / f"{audio_hash}_{params_hash}"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def save_meta(cache_dir: Path, meta: dict) -> None:
    """メタ情報を保存。"""
    with open(cache_dir / "meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)


def load_meta(cache_dir: Path) -> dict | None:
    """メタ情報を読み込み。"""
    path = cache_dir / "meta.json"
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_chunk_result(cache_dir: Path, chunk_index: int, result: dict) -> None:
    """チャンクの文字起こし結果を保存。"""
    path = cache_dir / f"chunk_{chunk_index:03d}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)


def load_chunk_result(cache_dir: Path, chunk_index: int) -> dict | None:
    """保存済みのチャンク結果を読み込み。"""
    path = cache_dir / f"chunk_{chunk_index:03d}.json"
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def get_completed_chunks(cache_dir: Path, total_chunks: int) -> set[int]:
    """完了済みチャンクのindexセットを返す。"""
    completed = set()
    for i in range(total_chunks):
        if (cache_dir / f"chunk_{i:03d}.json").exists():
            completed.add(i)
    return completed


def save_chunks_info(cache_dir: Path, chunks: list[dict]) -> None:
    """VAD分割結果を保存。"""
    chunks_meta = [
        {"start": c["start"], "end": c["end"]} for c in chunks
    ]
    with open(cache_dir / "chunks.json", "w", encoding="utf-8") as f:
        json.dump(chunks_meta, f, indent=2)


def load_chunks_info(cache_dir: Path) -> list[dict] | None:
    """保存済みのチャンク情報を読み込み。"""
    path = cache_dir / "chunks.json"
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def has_resumable_session(audio_hash: str, params_hash: str) -> dict | None:
    """再開可能なセッションがあるか確認。"""
    cache_dir = CACHE_ROOT / f"{audio_hash}_{params_hash}"
    if not cache_dir.exists():
        return None
    meta = load_meta(cache_dir)
    if meta is None:
        return None
    total = meta.get("total_chunks", 0)
    completed = get_completed_chunks(cache_dir, total)
    if len(completed) == 0:
        meta["_status"] = "empty"
        return meta
    elif len(completed) == total and total > 0:
        meta["_status"] = "completed"
        meta["_completed_count"] = len(completed)
        return meta
    else:
        meta["_status"] = "resumable"
        meta["_completed_count"] = len(completed)
        return meta