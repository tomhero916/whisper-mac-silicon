# セットアップ手順

## 前提

- macOS(Apple Silicon 推奨:M1 / M2 / M3 / M4)
- Homebrew インストール済み
- Python 3.10 以上

## 1. 依存ツールのインストール

### ffmpeg

音声ファイル(mp3, m4a, webm 等)の処理に必要です。

```bash
brew install ffmpeg
```

インストール確認:

```bash
ffmpeg -version
```

### Python

macOS 標準の Python でも動きますが、Homebrew 版を推奨します:

```bash
brew install python@3.12
```

## 2. リポジトリのクローン

```bash
git clone https://github.com/tomohiroishida/whisper-mac-silicon.git
cd whisper-mac-silicon
```

## 3. Python 仮想環境の作成

プロジェクト専用の仮想環境を作ります。依存関係の衝突を避けるため、グローバル環境へのインストールは非推奨です。

```bash
python3 -m venv .venv
source .venv/bin/activate
```

## 4. Python パッケージのインストール

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

初回インストールに数分かかります(mlx, torch, silero-vad など大きめのパッケージを含むため)。

## 5. 起動

```bash
streamlit run app.py
```

ブラウザが自動で開き、`http://localhost:8502` にアプリが表示されます。

初回起動時は Whisper `large-v3` モデル(約3GB)が Hugging Face から自動ダウンロードされます。ダウンロード先は `~/.cache/huggingface/` で、2回目以降は即座にロードされます。

## 動作確認

1. 短い音声ファイル(例:1〜3分の日本語音声)をアップロード
2. 「文字起こし開始」をクリック
3. 進捗バーが動き、数十秒〜数分で結果が表示される
4. `.txt` でダウンロードできる

## Dock からワンクリック起動(オプション)

毎回ターミナルから起動するのが面倒な場合、`.command` ファイルを作って Dock に登録できます。

```bash
cat > launch.command << 'EOF'
#!/bin/bash
cd "$(dirname "$0")"
source .venv/bin/activate
streamlit run app.py
EOF

chmod +x launch.command
```

生成された `launch.command` を Finder で Dock(区切り線より右側)にドラッグすれば、ワンクリック起動できるようになります。

## LAN 内の他マシンからアクセスしたい場合

Mac をサーバーとして使い、他のデバイス(スマホや別PC)からアクセスする設定:

```bash
streamlit run app.py \
    --server.port 8502 \
    --server.address 0.0.0.0 \
    --server.headless true
```

- `--server.address 0.0.0.0`:外部からの接続を許可
- `--server.headless true`:起動時にブラウザを自動起動しない

アクセス URL:`http://<Mac の IP>:8502`

**注意**:ブラウザ録音機能(`st.audio_input`)は HTTPS または localhost 接続でのみ動作します。LAN 経由の HTTP 接続では録音ボタンが無効化されるため、録音したい場合はローカル(Mac本体)で操作してください。

## トラブルシューティング

### `ffmpeg not found` エラー

ffmpeg が PATH に通っていません。`brew install ffmpeg` を再実行してください。

### `ModuleNotFoundError: No module named 'core'`

プロジェクトルート以外から起動しています。以下を確認:

- `cd whisper-mac-silicon` 済みであること
- `core/__init__.py` が存在すること(空ファイルでOK)

### モデルダウンロードが失敗する

ネットワークエラーの場合、一度リトライしてください。途中まで落ちたキャッシュは `~/.cache/huggingface/` にあり、次回以降は続きから再開されます。

### Metal エラーでクラッシュする

mlx-whisper の既知の問題で、稀に発生します: