#!/usr/bin/env python3
"""
English Learning Robot — TTS 语音生成脚本

用法：
  python tts_generate.py --mode <passage|vocab|all> --voice <male|female> \
                         --text "短文全文" [--vocab-text "格式化的词汇文本"] \
                         --date "2026-03-14" --time "09-30-15"

  vocab-text 格式示例（逗号=短停顿，......=长停顿）：
    streamline, to make a process simpler and more efficient, We need to streamline the approval process to save time.
    ......
    bottleneck, a point of congestion that slows down a process, Data labeling is the biggest bottleneck in our AI pipeline.

环境变量：
  LAOZHANG_API_KEY — 必须设置

输出目录：
  ~/english-learning-robot/<date>/<time>/
"""

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

API_URL = "https://api.laozhang.ai/v1/audio/speech"
MODEL = "tts-1-hd"
OUTPUT_BASE = Path.home() / "english-learning-robot"

VOICE_MAP = {
    "female": "nova",
    "male": "onyx",
}


def call_tts(text: str, output_path: Path, voice_name: str, api_key: str) -> tuple[Path, bool, str]:
    """调用 TTS API 生成单个音频文件，返回 (路径, 是否成功, 信息)。"""
    payload = json.dumps({"model": MODEL, "input": text, "voice": voice_name}).encode()
    req = Request(
        API_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urlopen(req, timeout=60) as resp:
            output_path.write_bytes(resp.read())
        return output_path, True, "OK"
    except HTTPError as e:
        return output_path, False, f"HTTP {e.code}"
    except URLError as e:
        return output_path, False, str(e.reason)


def main():
    parser = argparse.ArgumentParser(description="English Learning Robot TTS 语音生成")
    parser.add_argument("--mode", required=True, choices=["passage", "vocab", "all"],
                        help="生成模式：passage=仅短文 | vocab=仅生词 | all=两者都生成")
    parser.add_argument("--voice", required=True, choices=["male", "female"],
                        help="声音性别：male=男声(onyx) | female=女声(nova)")
    parser.add_argument("--text", default="", help="短文全文（纯文本，无markdown格式）")
    parser.add_argument("--vocab-text", default="", dest="vocab_text",
                        help="格式化的词汇文本（单词,英文释义,例句，单词间用......分隔）")
    parser.add_argument("--date", required=True, help="日期字符串，如 2026-03-14")
    parser.add_argument("--time", required=True, help="时间字符串，如 09-30-15（时-分-秒）")
    args = parser.parse_args()

    # 参数校验
    if args.mode in ("passage", "all") and not args.text.strip():
        print("错误：mode={} 时 --text 为必填参数".format(args.mode), file=sys.stderr)
        sys.exit(1)
    if args.mode in ("vocab", "all") and not args.vocab_text.strip():
        print("错误：mode={} 时 --vocab-text 为必填参数".format(args.mode), file=sys.stderr)
        sys.exit(1)

    api_key = os.environ.get("LAOZHANG_API_KEY", "")
    if not api_key:
        print("错误：环境变量 LAOZHANG_API_KEY 未设置", file=sys.stderr)
        print("请运行：export LAOZHANG_API_KEY=\"your-api-key\"", file=sys.stderr)
        sys.exit(1)

    voice_name = VOICE_MAP[args.voice]
    session_dir = OUTPUT_BASE / args.date / args.time
    session_dir.mkdir(parents=True, exist_ok=True)

    print(f"=== TTS 语音生成 ===")
    print(f"模式: {args.mode} | 声音: {args.voice} ({voice_name}) | 日期: {args.date} {args.time}")
    print(f"输出目录: {session_dir}")
    print()

    results = []

    # 生成短文语音
    if args.mode in ("passage", "all"):
        print("📖 生成短文朗读...")
        path, ok, msg = call_tts(args.text, session_dir / "passage.mp3", voice_name, api_key)
        results.append((path, ok, msg))
        print(f"  [{'OK' if ok else 'FAIL'}] {path}" + ("" if ok else f" ({msg})"))

    # 生成词汇语音（单文件，包含所有单词的发音+释义+例句）
    if args.mode in ("vocab", "all"):
        print("📝 生成词汇语音...")
        path, ok, msg = call_tts(args.vocab_text, session_dir / "vocabulary.mp3", voice_name, api_key)
        results.append((path, ok, msg))
        print(f"  [{'OK' if ok else 'FAIL'}] {path}" + ("" if ok else f" ({msg})"))

    # 汇总
    success = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print()
    print(f"=== 生成完毕: {success}/{total} 成功 ===")
    print(f"文件位于: {session_dir}/")

    if success < total:
        sys.exit(1)


if __name__ == "__main__":
    main()
