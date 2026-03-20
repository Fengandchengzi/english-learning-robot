#!/usr/bin/env python3
"""
English Learning Robot — 词汇卡生成脚本

用法：
  python vocab_card.py --data '<JSON数组>' --date "2026-03-14" --time "18-51-42"

  JSON 数组中每个元素格式：
  {
    "word": "streamline",
    "phonetic": "/ˈstriːm.laɪn/",
    "pos": "v.",
    "zh_def": "精简；优化",
    "en_def": "to make a process simpler and more efficient",
    "example": "We need to streamline the approval process to save time.",
    "img_prompt": "a simple flat illustration of a tangled workflow being simplified into a clean straight line"
  }

环境变量：
  LAOZHANG_API_KEY — 必须设置

输出目录：
  ~/english-learning-robot/<date>/<time>/cards/
"""

import argparse
import base64
import io
import json
import os
import sys
import textwrap
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

from PIL import Image, ImageDraw, ImageFont

API_URL = "https://api.laozhang.ai/v1/chat/completions"
IMAGE_MODEL = "gemini-3-pro-image-preview"
OUTPUT_BASE = Path.home() / "english-learning-robot"

# 卡片尺寸和颜色
CARD_WIDTH = 900
CARD_HEIGHT = 480
BG_COLOR = "#F0F5FF"
TEXT_COLOR = "#2D2D2D"
WORD_COLOR = "#1A1A2E"
PHONETIC_COLOR = "#6B7280"
ZH_DEF_COLOR = "#D97706"
EN_DEF_COLOR = "#4B5563"
EXAMPLE_COLOR = "#374151"
DIVIDER_COLOR = "#E5E0DB"

# 文字区域和图片区域
TEXT_AREA_WIDTH = 480
IMAGE_AREA_X = 500
IMAGE_AREA_Y = 40
IMAGE_SIZE = 360


def get_font(size: int, font_type: str = "default") -> ImageFont.FreeTypeFont:
    """加载字体。font_type: 'default'=中英文通用, 'ipa'=音标专用。"""
    if font_type == "ipa":
        # IPA 音标必须用 Arial Unicode（完整支持 ˈ ː ɪ ə 等符号）
        candidates = [
            "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
            "/Library/Fonts/Arial Unicode.ttf",
        ]
    else:
        # 中英文通用：优先 Hiragino Sans GB（中文好看）
        candidates = [
            "/System/Library/Fonts/Hiragino Sans GB.ttc",
            "/System/Library/Fonts/STHeiti Medium.ttc",
            "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
            "/Library/Fonts/Arial Unicode.ttf",
        ]
    for font_path in candidates:
        if os.path.exists(font_path):
            try:
                return ImageFont.truetype(font_path, size)
            except (OSError, IOError):
                continue
    return ImageFont.load_default()


def generate_image(prompt: str, api_key: str) -> Image.Image | None:
    """调用 nano banana pro API 生成配图，返回 PIL Image 或 None。"""
    payload = json.dumps({
        "model": IMAGE_MODEL,
        "stream": False,
        "messages": [{"role": "user", "content": prompt}],
    }).encode()

    req = Request(
        API_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )

    try:
        with urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode())

        # 从响应中提取 base64 图片
        content = data["choices"][0]["message"]["content"]

        # 尝试多种 base64 提取方式
        img_data = None

        # 方式1：content 本身就是 base64
        if not content.startswith(("{", "[", "http", "<", "!")):
            try:
                img_data = base64.b64decode(content)
            except Exception:
                pass

        # 方式2：从 markdown 图片标签中提取 base64
        if img_data is None and "data:image" in content:
            import re
            match = re.search(r"data:image/[^;]+;base64,([A-Za-z0-9+/=\s]+)", content)
            if match:
                img_data = base64.b64decode(match.group(1))

        # 方式3：content 是包含 inline_data 的结构
        if img_data is None:
            try:
                parts = data["choices"][0]["message"].get("parts", [])
                for part in parts:
                    if "inline_data" in part:
                        img_data = base64.b64decode(part["inline_data"]["data"])
                        break
            except (KeyError, TypeError):
                pass

        if img_data:
            return Image.open(io.BytesIO(img_data))

        print(f"  [WARN] 无法从响应中提取图片数据", file=sys.stderr)
        return None

    except HTTPError as e:
        print(f"  [FAIL] 生图 API 调用失败: HTTP {e.code}", file=sys.stderr)
        return None
    except URLError as e:
        print(f"  [FAIL] 生图 API 调用失败: {e.reason}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"  [FAIL] 生图异常: {e}", file=sys.stderr)
        return None


def draw_text_wrapped(draw: ImageDraw.ImageDraw, text: str, x: int, y: int,
                      font: ImageFont.FreeTypeFont, fill: str, max_width: int) -> int:
    """绘制自动换行文本，返回绘制后的 y 坐标。"""
    # 估算每行字符数
    avg_char_width = font.size * 0.55
    chars_per_line = max(int(max_width / avg_char_width), 10)
    lines = textwrap.wrap(text, width=chars_per_line)
    line_height = font.size + 6
    for line in lines:
        draw.text((x, y), line, font=font, fill=fill)
        y += line_height
    return y


def create_card(word_data: dict, illustration: Image.Image | None, output_path: Path):
    """生成一张词汇卡图片。"""
    card = Image.new("RGB", (CARD_WIDTH, CARD_HEIGHT), BG_COLOR)
    draw = ImageDraw.Draw(card)

    # 字体（中英文用 Hiragino Sans GB，音标用 Arial Unicode）
    font_word = get_font(36)
    font_phonetic = get_font(18, font_type="ipa")
    font_zh = get_font(22)
    font_en = get_font(18)
    font_example = get_font(16)
    font_label = get_font(13)

    # 左侧文字区域
    x = 60
    y = 60
    text_max_width = TEXT_AREA_WIDTH - 60

    # 单词
    draw.text((x, y), word_data["word"], font=font_word, fill=WORD_COLOR)
    y += 50

    # 音标
    draw.text((x, y), word_data["phonetic"], font=font_phonetic, fill=PHONETIC_COLOR)
    y += 35

    # 分割线
    draw.line([(x, y), (x + text_max_width, y)], fill=DIVIDER_COLOR, width=1)
    y += 15

    # 词性 + 中文释义（同一行）
    pos_zh = f'{word_data["pos"]}  {word_data["zh_def"]}'
    draw.text((x, y), pos_zh, font=font_zh, fill=ZH_DEF_COLOR)
    y += 35

    # 英文释义
    y = draw_text_wrapped(draw, word_data["en_def"], x, y, font_en, EN_DEF_COLOR, text_max_width)
    y += 15

    # 分割线
    draw.line([(x, y), (x + text_max_width, y)], fill=DIVIDER_COLOR, width=1)
    y += 15

    # 例句标签
    draw.text((x, y), "EXAMPLE", font=font_label, fill=PHONETIC_COLOR)
    y += 20

    # 例句
    y = draw_text_wrapped(draw, word_data["example"], x, y, font_example, EXAMPLE_COLOR, text_max_width)

    # 右侧配图
    if illustration:
        # 按比例缩放，适配右侧可用区域，不拉伸变形
        max_w = CARD_WIDTH - IMAGE_AREA_X - 40  # 右侧可用宽度（留边距）
        max_h = CARD_HEIGHT - 80                 # 可用高度（上下留边距）
        orig_w, orig_h = illustration.size
        scale = min(max_w / orig_w, max_h / orig_h)
        new_w = int(orig_w * scale)
        new_h = int(orig_h * scale)
        illustration = illustration.resize((new_w, new_h), Image.LANCZOS)
        # 在可用区域内居中放置
        img_x = IMAGE_AREA_X + (max_w - new_w) // 2
        img_y = 40 + (max_h - new_h) // 2
        card.paste(illustration, (img_x, img_y))
    else:
        # 无配图时显示占位
        placeholder_x = IMAGE_AREA_X + 50
        placeholder_y = CARD_HEIGHT // 2 - 10
        draw.text((placeholder_x, placeholder_y), "[No Image]", font=font_en, fill=PHONETIC_COLOR)

    card.save(output_path, "PNG")


def main():
    parser = argparse.ArgumentParser(description="English Learning Robot 词汇卡生成")
    parser.add_argument("--data", required=True, help="JSON 格式的词汇数据数组")
    parser.add_argument("--date", required=True, help="日期字符串，如 2026-03-14")
    parser.add_argument("--time", required=True, help="时间字符串，如 18-51-42")
    args = parser.parse_args()

    try:
        words = json.loads(args.data)
    except json.JSONDecodeError as e:
        print(f"错误：JSON 解析失败: {e}", file=sys.stderr)
        sys.exit(1)

    api_key = os.environ.get("LAOZHANG_API_KEY", "")
    if not api_key:
        print("错误：环境变量 LAOZHANG_API_KEY 未设置", file=sys.stderr)
        print('请运行：export LAOZHANG_API_KEY="your-api-key"', file=sys.stderr)
        sys.exit(1)

    cards_dir = OUTPUT_BASE / args.date / args.time / "cards"
    cards_dir.mkdir(parents=True, exist_ok=True)

    print("=== 词汇卡生成 ===")
    print(f"单词数: {len(words)} | 日期: {args.date} {args.time}")
    print(f"输出目录: {cards_dir}")
    print()

    success = 0
    for i, word_data in enumerate(words, 1):
        word = word_data["word"]
        print(f"[{i}/{len(words)}] {word}")

        # 生成配图
        print(f"  🎨 生成配图...")
        illustration = generate_image(word_data.get("img_prompt", word), api_key)
        if illustration:
            print(f"  [OK] 配图生成成功")
        else:
            print(f"  [WARN] 配图生成失败，将使用无图模式")

        # 生成卡片
        output_path = cards_dir / f"card_{word}.png"
        try:
            create_card(word_data, illustration, output_path)
            print(f"  [OK] {output_path}")
            success += 1
        except Exception as e:
            print(f"  [FAIL] 卡片生成失败: {e}")

    print()
    print(f"=== 生成完毕: {success}/{len(words)} 成功 ===")
    print(f"文件位于: {cards_dir}/")

    if success < len(words):
        sys.exit(1)


if __name__ == "__main__":
    main()
