"""Whisper文字起こしアプリ - Streamlitエントリポイント(完成版)"""
import glob
import json
import os
import tempfile
import time
from datetime import datetime
from pathlib import Path

import streamlit as st

from core.transcribe import DEFAULT_MODEL
from core.chunking import process_audio_chunked
from core.formatters import to_srt, make_metadata_header
from core.postprocess import clean_hallucinations
from core.cache import (
    compute_audio_hash,
    compute_params_hash,
    has_resumable_session,
)


st.set_page_config(page_title="Whisper 文字起こし", page_icon="🎙️", layout="wide")


# ---- 起動時の一時ファイルクリーンアップ ----
def cleanup_old_temp_files() -> int:
    """起動時に前回までの一時ファイルを削除(1時間以上古いものだけ)。"""
    tmp_dir = tempfile.gettempdir()
    patterns = [
        os.path.join(tmp_dir, "whisper_input_*"),
        os.path.join(tmp_dir, "tmp*.wav"),
    ]
    removed = 0
    cutoff = time.time() - 3600  # 1時間前
    for pattern in patterns:
        for f in glob.glob(pattern):
            try:
                if os.path.getmtime(f) < cutoff:
                    os.remove(f)
                    removed += 1
            except OSError:
                pass
    return removed


if "cleanup_done" not in st.session_state:
    removed = cleanup_old_temp_files()
    st.session_state["cleanup_done"] = True
    if removed > 0:
        st.toast(f"🧹 一時ファイル {removed} 個を削除しました", icon="✨")

st.title("🎙️ Whisper 文字起こし")


st.caption("Whisper large-v3 による日本語文字起こし")


# ---- プリセット読み込み ----
@st.cache_data
def load_prompts() -> dict:
    prompts_path = Path(__file__).parent / "prompts.json"
    if not prompts_path.exists():
        return {"汎用(日本語)": "句読点を適切に含む、整った日本語の文章で書き起こしてください。"}
    with open(prompts_path, encoding="utf-8") as f:
        return json.load(f)


PROMPTS = load_prompts()


# ---- サイドバー ----
with st.sidebar:
    st.header("設定")
    language = st.selectbox("言語", ["ja", "en", "auto"], index=0)

    st.divider()
    st.subheader("プロンプト")
    preset_name = st.selectbox(
        "プリセット",
        list(PROMPTS.keys()) + ["カスタム"],
        index=0,
    )
    default_prompt = "" if preset_name == "カスタム" else PROMPTS[preset_name]
    initial_prompt = st.text_area(
        "initial_prompt(編集可)",
        value=default_prompt,
        height=120,
        key=f"prompt_{preset_name}",
    )

    st.divider()
    st.subheader("ポストプロセス")
    enable_cleanup = st.checkbox("ハルシネーション自動除去", value=True)

    st.divider()
    st.subheader("出力オプション")
    include_metadata = st.checkbox("メタデータヘッダを含める", value=True)

# サイドバーの末尾に追加
def get_cache_size_mb() -> float:
    cache_dir = Path(__file__).parent / "cache"
    if not cache_dir.exists():
        return 0.0
    total = sum(f.stat().st_size for f in cache_dir.rglob("*") if f.is_file())
    return total / (1024 * 1024)

with st.sidebar:
    # ... 既存のUI ...
    st.divider()
    cache_size = get_cache_size_mb()
    st.caption(f"💾 キャッシュ: {cache_size:.1f} MB")

# ---- メイン:入力タブ ----
tab_upload, tab_record = st.tabs(["📁 ファイルアップロード", "🎤 ブラウザ録音"])

audio_source = None  # (bytes, filename) のタプル

with tab_upload:
    uploaded_file = st.file_uploader(
        "音声ファイルをアップロード",
        type=["mp3", "wav", "m4a", "mp4", "webm"],
        key="uploader",
    )
    if uploaded_file is not None:
        st.audio(uploaded_file)
        audio_source = (uploaded_file.getvalue(), uploaded_file.name)

with tab_record:
    recorded = st.audio_input("ここをクリックして録音", key="recorder")
    if recorded is not None:
        st.audio(recorded)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        # getvalue() が返すのは実体に応じた形式。MIMEから拡張子を決める
        mime_type = recorded.type if hasattr(recorded, 'type') else "audio/wav"
        ext = "webm" if "webm" in mime_type else "wav"
        rec_name = f"recording_{timestamp}.{ext}"
        
        audio_source = (recorded.getvalue(), rec_name)

        st.download_button(
            label="🎵 録音ファイルをダウンロード",
            data=recorded.getvalue(),
            file_name=rec_name,
            mime=mime_type,
            use_container_width=True,
        )

# ---- 再開判定 ----
resume_available = False
resume_info = None
tmp_path_str = None

if audio_source is not None:
    audio_bytes, source_filename = audio_source

    # 一時ファイル保存(ハッシュ計算用)
    tmp_dir = tempfile.gettempdir()
    tmp_path = Path(tmp_dir) / f"whisper_input_{hash(audio_bytes)}"
    tmp_path.write_bytes(audio_bytes)
    tmp_path_str = str(tmp_path)

    # キャッシュ確認
    audio_hash = compute_audio_hash(tmp_path_str)
    params_hash = compute_params_hash(
        language if language != "auto" else None,
        initial_prompt or None,
    )
    resume_info = has_resumable_session(audio_hash, params_hash)

    if resume_info:
        status = resume_info.get("_status")
        if status == "resumable":
            done = resume_info["_completed_count"]
            total = resume_info["total_chunks"]
            st.warning(
                f"⏸️ 前回の処理が途中で中断されています "
                f"({done}/{total} チャンク完了済み)"
            )
            resume_available = True
        elif status == "completed":
            st.info("ℹ️ この音声+設定での処理は既に完了済みです。キャッシュから即座に表示できます。")
            resume_available = True


# ---- 実行ボタン ----
if audio_source is not None:
    audio_bytes, source_filename = audio_source

    if resume_available:
        col_a, col_b = st.columns(2)
        with col_a:
            start_new = st.button("🆕 最初からやり直す", use_container_width=True)
        with col_b:
            is_resumable = resume_info.get("_status") == "resumable"
            resume_clicked = st.button(
                "▶️ 続きから再開する" if is_resumable else "▶️ キャッシュから表示",
                type="primary",
                use_container_width=True,
            )
        execute = start_new or resume_clicked
        do_resume = resume_clicked
    else:
        execute = st.button("文字起こし開始", type="primary")
        do_resume = False

    if execute:
        status_box = st.empty()
        progress_bar = st.progress(0.0)
        elapsed_box = st.empty()
        live_text_box = st.empty()

        all_text_parts = []
        all_segments = []
        total_chunks = 0
        total_duration = 0.0
        start_time = time.time()
        chunks_done = 0

        try:
            for event in process_audio_chunked(
                input_path=tmp_path_str,
                source_filename=source_filename,
                language=language if language != "auto" else None,
                initial_prompt=initial_prompt or None,
                resume=do_resume,
            ):
                if event["type"] == "init":
                    total_chunks = event["total_chunks"]
                    total_duration = event["total_duration"]
                    already = len(event.get("already_completed", []))
                    status_box.info(
                        f"📊 音声長: {total_duration/60:.1f}分 / "
                        f"チャンク数: {total_chunks}"
                        + (f" / 既完了: {already}" if already > 0 else "")
                    )

                elif event["type"] == "chunk_start":
                    idx = event["chunk_index"]
                    status_box.info(
                        f"🔄 チャンク {idx+1}/{event['total_chunks']} を処理中... "
                        f"(音声 {event['chunk_start']/60:.1f}〜{event['chunk_end']/60:.1f}分)"
                    )

                elif event["type"] == "chunk_done":
                    all_text_parts.append(event["text"])
                    all_segments.extend(event["segments"])
                    chunks_done += 1

                    progress = event["chunk_end"] / total_duration
                    progress_bar.progress(min(progress, 1.0))

                    elapsed = time.time() - start_time
                    if chunks_done > 0 and not event.get("from_cache"):
                        remaining = total_chunks - chunks_done
                        time_per_chunk = elapsed / chunks_done
                        eta = time_per_chunk * remaining
                        elapsed_box.caption(
                            f"⏱️ 経過: {elapsed/60:.1f}分 / "
                            f"推定残り: {eta/60:.1f}分 / "
                            f"処理済み: {chunks_done}/{total_chunks}"
                        )

                    with live_text_box.container():
                        st.caption(f"処理中の結果(リアルタイム) - {chunks_done}/{total_chunks} チャンク")
                        st.text("\n\n".join(all_text_parts))

                elif event["type"] == "finished":
                    progress_bar.progress(1.0)
                    elapsed = time.time() - start_time
                    status_box.success(f"✅ 完了 / 総処理時間: {elapsed/60:.1f}分")

        except Exception as e:
            st.error(f"エラーが発生しました: {e}")
            raise

        live_text_box.empty()

        st.session_state["result"] = {
            "text": "\n".join(all_text_parts),
            "segments": all_segments,
            "source_filename": source_filename,
            "model": DEFAULT_MODEL,
            "language": language,
            "initial_prompt": initial_prompt,
        }


# ---- 結果表示 ----
if "result" in st.session_state:
    r = st.session_state["result"]
    raw_text = r["text"]

    # ポストプロセス
    if enable_cleanup:
        cleaned_text, cleanup_log = clean_hallucinations(raw_text, verbose=True)
        if cleanup_log:
            with st.expander(f"🧹 ハルシネーション除去: {len(cleanup_log)}件の処理"):
                for entry in cleanup_log:
                    st.caption(f"• {entry}")
    else:
        cleaned_text = raw_text

    st.subheader("結果")
    edited_text = st.text_area(
        "文字起こし結果(編集可)",
        value=cleaned_text,
        height=400,
    )

    # ダウンロード
    source_stem = Path(r["source_filename"]).stem
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = f"{source_stem}_{timestamp}"

    if include_metadata:
        header = make_metadata_header(
            source_filename=r["source_filename"],
            model=r["model"],
            language=r["language"],
            initial_prompt=r["initial_prompt"],
        )
        txt_output = header + edited_text
    else:
        txt_output = edited_text

    srt_output = to_srt(r["segments"]) if r["segments"] else ""

    col1, col2 = st.columns(2)
    with col1:
        st.download_button(
            label="📥 .txt でダウンロード",
            data=txt_output,
            file_name=f"{base_name}.txt",
            mime="text/plain",
            use_container_width=True,
        )
    with col2:
        st.download_button(
            label="📥 .srt でダウンロード",
            data=srt_output,
            file_name=f"{base_name}.srt",
            mime="text/plain",
            use_container_width=True,
            disabled=not srt_output,
        )