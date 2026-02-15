"""MP3ファイルから無音部分を自動カットするスクリプト。

ffmpegを直接使用するため、メモリ問題が発生しません。

使い方:
    python remove_silence.py input.mp3
    python remove_silence.py input.mp3 -o output.mp3
    python remove_silence.py input.mp3 --threshold -35 --min-silence 700

必要なもの:
    ffmpeg（パスが通っていること）
"""

import argparse
import subprocess
import sys
from pathlib import Path


def get_duration(file_path: str) -> float:
    """ffprobeでファイルの長さ（秒）を取得する。"""
    result = subprocess.run(
        [
            "ffprobe", "-v", "quiet",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(file_path),
        ],
        capture_output=True, text=True,
    )
    return float(result.stdout.strip())


def remove_silence(
    input_path: str,
    output_path: str | None = None,
    silence_thresh: int = -40,
    min_silence_len: int = 500,
    bitrate: str = "192k",
) -> Path:
    """MP3ファイルから無音部分を除去して保存する。

    Args:
        input_path: 入力MP3ファイルのパス。
        output_path: 出力MP3ファイルのパス。省略時は「_trimmed」を付与。
        silence_thresh: 無音と判定するdBしきい値（デフォルト: -40dB）。
        min_silence_len: 無音と判定する最小継続時間（ミリ秒、デフォルト: 500）。
        bitrate: 出力ビットレート（デフォルト: 192k）。

    Returns:
        出力ファイルのPath。
    """
    input_file = Path(input_path)
    if not input_file.exists():
        raise FileNotFoundError(f"ファイルが見つかりません: {input_file}")

    if output_path is None:
        output_file = input_file.with_stem(input_file.stem + "_trimmed")
    else:
        output_file = Path(output_path)

    original_duration = get_duration(str(input_file))

    stop_duration = min_silence_len / 1000.0

    af_filter = (
        f"silenceremove="
        f"stop_periods=-1:"
        f"stop_duration={stop_duration}:"
        f"stop_threshold={silence_thresh}dB"
    )

    cmd = [
        "ffmpeg",
        "-i", str(input_file),
        "-af", af_filter,
        "-b:a", bitrate,
        "-y",
        str(output_file),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpegエラー:\n{result.stderr}")

    output_duration = get_duration(str(output_file))
    removed = original_duration - output_duration

    print(f"入力:     {input_file.name} ({original_duration:.1f}秒)")
    print(f"出力:     {output_file.name} ({output_duration:.1f}秒)")
    print(f"除去:     {removed:.1f}秒 の無音を削除しました")

    return output_file


def main() -> None:
    parser = argparse.ArgumentParser(
        description="MP3ファイルから無音部分を自動カットする"
    )
    parser.add_argument("input", help="入力MP3ファイルのパス")
    parser.add_argument("-o", "--output", help="出力MP3ファイルのパス（省略時は _trimmed を付与）")
    parser.add_argument(
        "-t", "--threshold", type=int, default=-40,
        help="無音と判定するdBしきい値（デフォルト: -40）",
    )
    parser.add_argument(
        "-s", "--min-silence", type=int, default=500,
        help="無音と判定する最小継続時間（ミリ秒、デフォルト: 500）",
    )
    parser.add_argument(
        "-b", "--bitrate", default="192k",
        help="出力ビットレート（デフォルト: 192k）",
    )

    args = parser.parse_args()

    try:
        remove_silence(
            input_path=args.input,
            output_path=args.output,
            silence_thresh=args.threshold,
            min_silence_len=args.min_silence,
            bitrate=args.bitrate,
        )
    except FileNotFoundError as e:
        print(f"エラー: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"エラー: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
