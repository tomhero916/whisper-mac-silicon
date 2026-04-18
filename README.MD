# Whisper Streamlit 文字起こしアプリ

Apple Silicon Mac 向けの、ローカル実行型 Whisper 文字起こしアプリ。Streamlit UI で手軽に操作でき、1時間を超える長尺音声にも対応します。

## 特徴

- **高精度**:Whisper `large-v3` モデルを使用(日本語精度は現状トップクラス)
- **高速**:Apple Silicon 最適化の `mlx-whisper` を利用、M4 で実時間の約6倍速
- **長尺対応**:VAD による自動チャンク分割 + チャンク単位の逐次処理
- **中断・再開可能**:処理中にクラッシュしても、続きから再開できる
- **ハルシネーション対策**:Whisper 特有の繰り返しハルシネーションを検出・除去
- **ブラウザ録音**:ファイルアップロード + その場で録音、両方に対応
- **柔軟な出力**:プレーンテキスト(.txt)と字幕形式(.srt)をサポート

## 動作要件

- macOS(Apple Silicon 推奨。M1〜M4 で動作確認)
- Python 3.10 以上
- ffmpeg

## インストール

詳細は [Setup.md](./Setup.md) を参照してください。最短手順は以下:

~~~bash
brew install ffmpeg
git clone https://github.com/tomhero916/whisper-mac-silicon.git
cd whisper-mac-silicon
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
~~~

初回起動時に Whisper `large-v3` モデル(約3GB)が自動ダウンロードされます。

## 使い方

1. ブラウザで起動画面が開いたら、音声ファイルをアップロードするか録音する
2. サイドバーで言語・プロンプトを選択
3. 「文字起こし開始」をクリック
4. 完了後、text_area で手修正 → `.txt` または `.srt` でダウンロード

## ディレクトリ構成

~~~
whisper-mac-silicon/
├── app.py
├── prompts.json
├── requirements.txt
├── LICENSE
├── README.md
├── Setup.md
├── .gitignore
└── core/
    ├── __init__.py
    ├── transcribe.py
    ├── audio.py
    ├── chunking.py
    ├── cache.py
    ├── formatters.py
    └── postprocess.py
~~~

## 既知の制約

- **ブラウザ録音は HTTPS または localhost でのみ動作**:ブラウザのマイクAPIのセキュリティ制約による
- **Whisper 固有のハルシネーション**:後処理で大半は除去できるが、完璧ではない
- **mlx-whisper の Metal エラー**:長尺処理中に稀にクラッシュする場合あり。再起動後「続きから再開する」で継続可能

## ライセンス

MIT License. 詳細は [LICENSE](./LICENSE) を参照してください。

## 関連リンク

- [OpenAI Whisper](https://github.com/openai/whisper)
- [mlx-whisper](https://github.com/ml-explore/mlx-examples/tree/main/whisper)
- [Streamlit](https://streamlit.io/)