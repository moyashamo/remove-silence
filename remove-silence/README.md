# remove-silence

MP3ファイルから無音部分を自動カットするPythonスクリプト。
ffmpegを直接使用するため、大きなファイルでもメモリ問題が発生しません。

## 必要なもの

- Python 3.10以上
- ffmpeg（パスが通っていること）

## 使い方

### 基本（無音を除去して `_trimmed` 付きで出力）

```bash
python remove_silence.py "入力ファイル.mp3"
```

### 出力先を指定

```bash
python remove_silence.py "入力ファイル.mp3" -o "出力ファイル.mp3"
```

### オプション一覧

| オプション | 説明 | デフォルト |
|---|---|---|
| `-o`, `--output` | 出力ファイルのパス | `入力ファイル名_trimmed.mp3` |
| `-t`, `--threshold` | 無音と判定するdBしきい値 | `-40` |
| `-s`, `--min-silence` | 無音と判定する最小継続時間（ミリ秒） | `500` |
| `-b`, `--bitrate` | 出力ビットレート | `192k` |

### 例

```bash
# しきい値を -35dB に変更（より多くの無音を検出）
python remove_silence.py input.mp3 -t -35

# 1秒以上の無音だけを除去
python remove_silence.py input.mp3 -s 1000

# すべて組み合わせ
python remove_silence.py input.mp3 -t -35 -s 1000 -b 256k -o output.mp3
```

### ヘルプ

```bash
python remove_silence.py --help
```
