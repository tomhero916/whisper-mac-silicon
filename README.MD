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
- **プロンプト プリセット**:用途別(会議、日英混在、技術系など)の initial_prompt 集

## 動作要件

- macOS(Apple Silicon 推奨。M1〜M4 で動作確認)
- Python 3.10 以上
- ffmpeg

Intel Mac や Linux でも `mlx-whisper` を他のバックエンド(例: `faster-whisper`)に差し替えれば動作しますが、本リポジトリはそこまで汎用化していません。

## インストール

詳細は [Setup.md](./Setup.md) を参照してください。最短手順は以下:

```bash
# ffmpeg
brew install ffmpeg

# リポジトリ取得
git clone https://github.com/tomohiroishida/whisper-mac-sillicon.git
cd whisper-mac-sillicon

# Python環境
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 起動
streamlit run app.py
```

初回起動時に Whisper `large-v3` モデル(約3GB)が自動ダウンロードされます。

## 使い方

1. ブラウザで起動画面が開いたら、音声ファイルをアップロードするか録音する
2. サイドバーで言語・プロンプトを選択
3. 「文字起こし開始」をクリック
4. 完了後、text_area で手修正 → `.txt` または `.srt` でダウンロード

## ディレクトリ構成
whisper-streamlit-mac/
├── app.py                  # Streamlit エントリポイント
├── prompts.json            # プリセットプロンプト
├── requirements.txt
├── core/
│   ├── transcribe.py       # mlx-whisper ラッパー
│   ├── audio.py            # ffmpeg変換、VADチャンク分割
│   ├── chunking.py         # チャンク処理オーケストレーション
│   ├── cache.py            # 中断・再開用キャッシュ管理
│   ├── formatters.py       # SRT / メタデータヘッダ生成
│   └── postprocess.py      # ハルシネーション除去
└── cache/                  # 実行時に自動生成(gitignore)

## 設計上のポイント

### ハルシネーション対策を2層で実施

Whisper large-v3 は日本語で「Beyond」「ご視聴ありがとうございました」のような**既知の繰り返しハルシネーション**を発生させることがあります。本アプリでは:

- **生成段階での予防**:無音 trim、temperature fallback、適切な閾値設定
- **後処理での検出・除去**:同一文字の連続、フレーズ反復、末尾スタッターを正規表現で検出

後処理は ON/OFF 切替可能(サイドバー)で、過剰除去時に無効化できます。

### 長尺対応は事前チャンク分割方式

1時間超の音声を一発で渡すとブラックボックス処理になる mlx-whisper の制約を回避するため、事前に VAD で無音点を検出し、約10分単位で分割。各チャンクを順次処理し、結果をリアルタイムで UI に追記します。

### 中断・再開キャッシュ

各チャンクの処理結果を JSON として個別ファイルに保存。音声ファイルのハッシュ + パラメータのハッシュをキーにすることで、同じ条件の再処理時に未完了チャンクだけを再開できます。

## 既知の制約

- **ブラウザ録音は HTTPS または localhost でのみ動作**:ブラウザのマイクAPIのセキュリティ制約による。LAN内の別マシンから `http://` で接続すると録音ボタンが無効化される
- **Whisper 固有のハルシネーション**:後処理で大半は除去できるが、完璧ではない。重要用途では目視確認推奨
- **mlx-whisper の Metal エラー**:長尺処理中に稀に Metal アサーション失敗でクラッシュする場合あり。その場合は再起動後「続きから再開する」で継続可能

## ライセンス

MIT License. 詳細は [LICENSE](./LICENSE) を参照してください。

## 関連リンク

- [OpenAI Whisper](https://github.com/openai/whisper)
- [mlx-whisper](https://github.com/ml-explore/mlx-examples/tree/main/whisper)
- [Streamlit](https://streamlit.io/)