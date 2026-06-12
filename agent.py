#!/usr/bin/env python3
"""
山河揽胜 · 每日旅游攻略 Agent
- 365个中国名山大川，一天一地点，一年转完一圈
- DeepSeek 生成图文攻略（景点介绍、路线、费用、美食、住宿、习俗）
- Wikipedia 自动搜图
- 通过 Server酱 推送到微信
"""

import os
import json
import requests
from datetime import datetime

import openai

from destinations import DESTINATIONS


# ────────────────────────────────────────
# 图片获取（Wikipedia）
# ────────────────────────────────────────

# 按分类的备用封面图（Unsplash 精选，稳定链接）
FALLBACK_IMAGES = {
    "五岳":    "https://images.unsplash.com/photo-1508739773434-c26b3d09e071?w=1200",
    "四大佛山": "https://images.unsplash.com/photo-1603210151471-a4b9b0980a7b?w=1200",
    "道教圣地": "https://images.unsplash.com/photo-1503220317375-aaad61436b1b?w=1200",
    "西藏":    "https://images.unsplash.com/photo-1544652478-6653e09f18a2?w=1200",
    "新疆":    "https://images.unsplash.com/photo-1506905925346-21bda4d32df4?w=1200",
    "云南":    "https://images.unsplash.com/photo-1518623489648-a173ef7824f3?w=1200",
    "四川":    "https://images.unsplash.com/photo-1501854140801-50d01698950b?w=1200",
    "东北":    "https://images.unsplash.com/photo-1477959858617-67f85cf4f1df?w=1200",
    "内蒙古":  "https://images.unsplash.com/photo-1504701954957-2010ec3bcec1?w=1200",
}
DEFAULT_FALLBACK = "https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?w=1200"


def get_destination_image(dest: dict) -> str:
    """从 Wikipedia 获取景点图片，失败时返回备用图"""
    try:
        resp = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "titles": dest["en"],
                "prop": "pageimages",
                "format": "json",
                "pithumbsize": 1200,
            },
            timeout=8,
        )
        pages = resp.json().get("query", {}).get("pages", {})
        for page in pages.values():
            if "thumbnail" in page:
                print(f"[图片] 获取成功：{page['thumbnail']['source'][:60]}...")
                return page["thumbnail"]["source"]
    except Exception as e:
        print(f"[图片] 获取失败: {e}")

    fallback = FALLBACK_IMAGES.get(dest.get("tag", ""), DEFAULT_FALLBACK)
    print(f"[图片] 使用备用图")
    return fallback


# ────────────────────────────────────────
# DeepSeek 生成攻略
# ────────────────────────────────────────

def generate_guide(dest: dict, date_str: str) -> tuple[str, str]:
    """使用 DeepSeek 生成旅游攻略，返回 (副标题, 正文)"""
    client = openai.OpenAI(
        api_key=os.environ["DEEPSEEK_API_KEY"],
        base_url="https://api.deepseek.com",
    )

    prompt = f"""你是一位经验丰富的旅行作家，擅长写出既实用又有文化温度的旅行攻略。

今天是 {date_str}，请为以下目的地写一篇完整的旅游攻略：

**目的地：{dest['name']}（{dest['province']}）**
**分类：{dest['tag']}**

**输出格式（严格遵守）：**
第一行：SUBTITLE: <一句让人心动的导读，20字以内，如"天下第一奇山，此生必去的绝境"，要有画面感>
第二行空行，之后输出正文。

正文包含以下版块，每版块用标题分隔，内容充实有趣：

### 📍 目的地简介
2~3段，介绍景区的地理特征、历史文化背景、最独特的看点，语言生动，让人读了就想去。

### 🗓️ 最佳旅行时间
说明一年四季各有什么特色，重点推荐最佳季节及原因。

### 🚄 从北京出发怎么去
详细说明：
- 推荐交通方式（高铁/飞机/自驾），注明大致时长和费用
- 到达后景区内交通建议

### 💰 费用参考（人均）
列出：门票、交通（北京往返）、住宿（每晚均价）、餐饮，给出总预算区间（经济/舒适两档）。

### 🍜 当地必吃美食
推荐 4~5 种当地特色美食或小吃，每种用一两句话说明特色和推荐理由。

### 🏨 住宿推荐
分经济型和舒适型各推荐 1~2 种住宿类型或区域，说明选择理由。

### 🎎 当地习俗与注意事项
3~5 条实用提示，包括当地文化习俗、禁忌、注意事项、拍照建议等。

### 📸 必打卡景点
列出 4~5 个核心打卡点，每个简短描述最佳拍摄角度或游览建议。

### 💡 旅行小贴士
2~3 条独家建议，让这次旅程更完美（避坑/省钱/最佳路线等）。

要求：
- 语言生动有温度，像朋友亲历分享，不要像枯燥的说明书
- 费用数据尽量贴近实际，不要虚报
- 格式适合手机阅读，每版块之间空一行
"""

    response = client.chat.completions.create(
        model="deepseek-chat",
        max_tokens=3000,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = response.choices[0].message.content

    lines = raw.strip().splitlines()
    subtitle = ""
    body_start = 0
    for i, line in enumerate(lines):
        if line.startswith("SUBTITLE:"):
            subtitle = line[len("SUBTITLE:"):].strip()
            body_start = i + 1
            break
    content = "\n".join(lines[body_start:]).strip()

    return subtitle, content


# ────────────────────────────────────────
# 微信推送（Server酱）
# ────────────────────────────────────────

def send_to_wechat(dest: dict, image_url: str, subtitle: str,
                   content: str, date_str: str) -> bool:
    """通过 Server酱 推送到微信"""
    send_key = os.environ.get("SERVERCHAN_KEY", "")

    month_day = datetime.strptime(date_str, "%Y-%m-%d").strftime("%m/%d")
    title = f"山河揽胜 · 旅游攻略 · {dest['name']} {month_day}"

    cover = f"![{dest['name']}]({image_url})"
    sub_line = f"> ✈️ {subtitle}" if subtitle else ""
    tag_line = f"**{dest['province']} · {dest['tag']}**"

    full_content = f"{cover}\n\n{sub_line}\n\n{tag_line}\n\n{content}"

    if not send_key:
        print("[推送] 未配置 SERVERCHAN_KEY，跳过推送")
        print(f"标题: {title}\n{full_content[:200]}...")
        return False

    try:
        resp = requests.post(
            f"https://sctapi.ftqq.com/{send_key}.send",
            data={"title": title, "desp": full_content},
            timeout=15,
        )
        result = resp.json()
        if result.get("code") == 0:
            print(f"[推送] 成功！{title} | {subtitle}")
            return True
        else:
            print(f"[推送] 失败: {result}")
            return False
    except Exception as e:
        print(f"[推送] 请求异常: {e}")
        return False


# ────────────────────────────────────────
# 主流程
# ────────────────────────────────────────

def main():
    today = datetime.now().strftime("%Y-%m-%d")

    # 按今年第几天取模，循环使用 365 个目的地
    day_of_year = datetime.now().timetuple().tm_yday - 1  # 0-based
    dest = DESTINATIONS[day_of_year % len(DESTINATIONS)]

    print(f"\n{'='*45}")
    print(f"山河揽胜 Agent 启动 — {today}")
    print(f"今日目的地：{dest['name']}（{dest['province']}）")
    print(f"{'='*45}\n")

    # 1. 获取图片
    image_url = get_destination_image(dest)

    # 2. 生成攻略
    print("正在生成攻略...\n")
    subtitle, content = generate_guide(dest, today)

    # 3. 推送微信
    send_to_wechat(dest, image_url, subtitle, content, today)

    print("\n✅ 完成！")


if __name__ == "__main__":
    main()
