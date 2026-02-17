"""MP3ファイルから無音部分を自動カットするスクリプト。

ffmpegを直接使用するため、メモリ問題が発生しません。

使い方:
    python remove_silence.py input.mp3
    python remove_silence.py input.mp3 -o output.mp3
    python remove_silence.py input.mp3 --threshold -35 --min-silence 700
    python remove_silence.py input.mp3 --padding 300

必要なもの:
    ffmpeg（パスが通っていること）
"""

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple


def run_cmd(cmd: List[str]) -> subprocess.CompletedProcess:
    """subprocessをバイナリモードで実行し、UTF-8でデコードして返す。"""
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    result.stdout = result.stdout.decode("utf-8", errors="replace")
    result.stderr = result.stderr.decode("utf-8", errors="replace")
    return result


def get_duration(file_path: str) -> float:
    """ffprobeでファイルの長さ（秒）を取得する。"""
    result = run_cmd([
        "ffprobe", "-v", "quiet",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(file_path),
    ])
    return float(result.stdout.strip())


def detect_silence(
    input_path: str,
    silence_thresh: int,
    min_silence_len: int,
) -> List[Tuple[float, float]]:
    """ffmpegのsilencedetectフィルターで無音区間を検出する。

    Returns:
        (start, end) のリスト。各タプルは無音区間の開始・終了時刻（秒）。
    """
    stop_duration = min_silence_len / 1000.0
    af_filter = (
        f"silencedetect="
        f"noise={silence_thresh}dB:"
        f"d={stop_duration}"
    )

    result = run_cmd([
        "ffmpeg", "-i", str(input_path),
        "-af", af_filter,
        "-f", "null", "-",
    ])

    stderr = result.stderr
    silences = []
    starts = re.findall(r"silence_start: ([\d.]+)", stderr)
    ends = re.findall(r"silence_end: ([\d.]+)", stderr)

    for s, e in zip(starts, ends):
        silences.append((float(s), float(e)))

    return silences


def remove_silence(
    input_path: str,
    output_path: Optional[str] = None,
    silence_thresh: int = -40,
    min_silence_len: int = 500,
    padding: int = 200,
    bitrate: str = "192k",
) -> Path:
    """MP3ファイルから無音部分を除去して保存する。

    Args:
        input_path: 入力MP3ファイルのパス。
        output_path: 出力MP3ファイルのパス。省略時は「_trimmed」を付与。
        silence_thresh: 無音と判定するdBしきい値（デフォルト: -40dB）。
        min_silence_len: 無音と判定する最小継続時間（ミリ秒、デフォルト: 500）。
        padding: 発話の前後に残す余白（ミリ秒、デフォルト: 200）。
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

    # 無音区間を検出
    print("無音区間を検出中...")
    silences = detect_silence(str(input_file), silence_thresh, min_silence_len)

    if not silences:
        print("無音区間が検出されませんでした。")
        run_cmd(["ffmpeg", "-i", str(input_file), "-c", "copy", "-y", str(output_file)])
        return output_file

    # 無音区間から発話区間を算出（パディング付き）
    pad_sec = padding / 1000.0
    speech_segments = []  # type: List[Tuple[float, float]]

    # 最初の発話区間: 0 〜 最初の無音の開始（+パディング）
    first_end = min(silences[0][0] + pad_sec, silences[0][1])
    if first_end > 0.01:
        speech_segments.append((0.0, first_end))

    # 無音と無音の間の発話区間
    for i in range(len(silences) - 1):
        seg_start = max(silences[i][1] - pad_sec, silences[i][0])
        seg_end = min(silences[i + 1][0] + pad_sec, silences[i + 1][1])
        if seg_end - seg_start > 0.01:
            speech_segments.append((seg_start, seg_end))

    # 最後の発話区間: 最後の無音の終了（-パディング）〜 ファイル末尾
    last_start = max(silences[-1][1] - pad_sec, silences[-1][0])
    if original_duration - last_start > 0.01:
        speech_segments.append((last_start, original_duration))

    if not speech_segments:
        print("発話区間が見つかりませんでした。")
        return output_file

    print(f"検出: {len(silences)}個の無音区間、{len(speech_segments)}個の発話区間")
    print("発話区間を結合中（1回のffmpeg処理）...")

    # filter_complexスクリプトで一括処理（ffmpeg1回で完了）
    # 各セグメントをatrimで切り出し、concatで結合
    with tempfile.TemporaryDirectory() as tmpdir:
        filter_lines = []
        concat_inputs = []

        for i, (start, end) in enumerate(speech_segments):
            filter_lines.append(
                f"[0:a]atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-STARTPTS[s{i}];"
            )
            concat_inputs.append(f"[s{i}]")

        # 最後のconcatフィルター
        concat_str = "".join(concat_inputs)
        filter_lines.append(
            f"{concat_str}concat=n={len(speech_segments)}:v=0:a=1[out]"
        )

        filter_script = "\n".join(filter_lines)

        # filter_complex_scriptファイルに書き出す（コマンドライン長制限回避）
        script_file = Path(tmpdir) / "filter.txt"
        with open(script_file, "w", encoding="utf-8") as f:
            f.write(filter_script)

        cmd = [
            "ffmpeg", "-y",
            "-i", str(input_file),
            "-filter_complex_script", str(script_file),
            "-map", "[out]",
            "-b:a", bitrate,
            str(output_file),
        ]

        result = run_cmd(cmd)
        if result.returncode != 0:
            raise RuntimeError(f"ffmpegエラー:\n{result.stderr}")

    output_duration = get_duration(str(output_file))
    removed = original_duration - output_duration

    print(f"入力:     {input_file.name} ({original_duration:.1f}秒)")
    print(f"出力:     {output_file.name} ({output_duration:.1f}秒)")
    print(f"除去:     {removed:.1f}秒 の無音を削除しました")
    print(f"パディング: {padding}ms（発話の前後に余白を残しました）")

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
        "-p", "--padding", type=int, default=200,
        help="発話の前後に残す余白（ミリ秒、デフォルト: 200）",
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
            padding=args.padding,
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
