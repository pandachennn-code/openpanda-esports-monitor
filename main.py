#!/usr/bin/env python3
"""
esports-monitor - 电竞赛事舆情采集分析 Skill

用法：
  python3 main.py "英雄联盟赛事"                        # 模式A：免登录
  python3 main.py "英雄联盟赛事" --bili-cookie "xxx"    # 模式B：带B站Cookie
  python3 main.py "LPL" --weibo-cookie "xxx"            # 带微博Cookie

Cookie 也可通过环境变量传入（推荐，更安全）：
  export BILI_COOKIE="SESSDATA=xxx;bili_jct=xxx"
  export WEIBO_COOKIE="SUB=xxx"
  python3 main.py "英雄联盟赛事"
"""
import sys
import os
import argparse
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
warnings.filterwarnings("ignore")

sys.path.insert(0, os.path.dirname(__file__))

from crawlers.bilibili import collect as bili_collect
from crawlers.weibo import collect as weibo_collect
from crawlers.hupu import collect as hupu_collect
from analyzer.sentiment import analyze
from analyzer.report import generate_report
from cache import CacheManager


def parse_args():
    parser = argparse.ArgumentParser(description="电竞舆情采集分析")
    parser.add_argument("keyword", help="搜索关键词，如「英雄联盟赛事」「LPL」")
    parser.add_argument("--bili-cookie", default="", help="B站Cookie（也可用 BILI_COOKIE 环境变量）")
    parser.add_argument("--weibo-cookie", default="", help="微博Cookie（也可用 WEIBO_COOKIE 环境变量）")
    parser.add_argument("--max-videos", type=int, default=5, help="B站最多采集视频数（默认5）")
    parser.add_argument("--output", default="", help="输出文件路径（默认自动生成）")
    parser.add_argument("--no-hupu", action="store_true", help="跳过虎扑采集")
    parser.add_argument("--no-cache", action="store_true", help="忽略缓存，强制重新采集")
    return parser.parse_args()


def print_cookie_guide():
    print("""
╔══════════════════════════════════════════════════════════╗
║          🔑 模式B：如何获取登录态 Cookie                  ║
╠══════════════════════════════════════════════════════════╣
║                                                          ║
║  📺 B站 Cookie：                                         ║
║    1. 电脑浏览器登录 bilibili.com                        ║
║    2. 按 F12 → Application → Cookies → bilibili.com     ║
║    3. 找到 SESSDATA 和 bili_jct，复制值                  ║
║    推荐：export BILI_COOKIE="SESSDATA=xxx;bili_jct=xxx"  ║
║                                                          ║
║  🔥 微博 Cookie：                                        ║
║    1. 电脑浏览器登录 weibo.com                           ║
║    2. 按 F12 → Application → Cookies → weibo.com        ║
║    3. 找到 SUB 字段，复制值                              ║
║    推荐：export WEIBO_COOKIE="SUB=xxx"                   ║
║                                                          ║
║  💡 有了Cookie可以获取：更多评论、完整微博内容            ║
╚══════════════════════════════════════════════════════════╝
""")


def run(keyword: str, bili_cookie: str = "", weibo_cookie: str = "",
        max_videos: int = 5, no_hupu: bool = False,
        output_path: str = "", no_cache: bool = False):

    # 优先从环境变量读取 Cookie（比命令行参数更安全）
    bili_cookie = bili_cookie or os.environ.get("BILI_COOKIE", "")
    weibo_cookie = weibo_cookie or os.environ.get("WEIBO_COOKIE", "")

    mode = "B（带登录态）" if (bili_cookie or weibo_cookie) else "A（免登录）"
    print(f"\n{'='*55}")
    print(f"  🎮 电竞舆情分析启动")
    print(f"  关键词：{keyword}")
    print(f"  模式：{mode}")
    print(f"{'='*55}")

    if not (bili_cookie or weibo_cookie):
        print("\n💡 当前为免登录模式，数据量有限。")
        print("   如需完整数据，请设置 BILI_COOKIE / WEIBO_COOKIE 环境变量\n")

    cache = CacheManager()

    # ── 并发采集三平台 ────────────────────────────────────
    raw_data = {}
    all_content = []

    def _bili():
        cached = cache.get("bilibili", keyword) if not no_cache else None
        if cached:
            print(f"  📦 B站：命中缓存（{cached['total']} 条）")
            return "bilibili", cached
        result = bili_collect(keyword, max_videos=max_videos, cookie=bili_cookie or None)
        cache.set("bilibili", keyword, result)
        return "bilibili", result

    def _weibo():
        cached = cache.get("weibo", keyword, ttl=3600) if not no_cache else None
        if cached:
            print(f"  📦 微博：命中缓存（{cached['total']} 条）")
            return "weibo", cached
        result = weibo_collect(keyword, cookie=weibo_cookie or None)
        cache.set("weibo", keyword, result)
        return "weibo", result

    def _hupu():
        if no_hupu:
            return "hupu", {}
        cached = cache.get("hupu", keyword) if not no_cache else None
        if cached:
            print(f"  📦 虎扑：命中缓存（{cached['total']} 条）")
            return "hupu", cached
        result = hupu_collect(keyword)
        cache.set("hupu", keyword, result)
        return "hupu", result

    print(f"\n🚀 三平台并发采集中...")
    tasks = [_bili, _weibo, _hupu]
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {executor.submit(task): task.__name__ for task in tasks}
        for future in as_completed(futures):
            try:
                platform, result = future.result()
                raw_data[platform] = result
                if result:
                    total = result.get("total", 0)
                    print(f"  ✅ {platform}：{total} 条")
                    if platform == "bilibili":
                        all_content.extend(result.get("comments", []))
                        all_content.extend(result.get("danmaku", []))
                    elif platform == "weibo":
                        all_content.extend(result.get("posts", []))
                        all_content.extend(result.get("comments", []))
                    elif platform == "hupu":
                        all_content.extend(result.get("replies", []))
            except Exception as e:
                print(f"  ❌ {futures[future]} 采集失败：{e}")

    total = len(all_content)
    print(f"\n{'─'*55}")
    print(f"  📦 三平台合计：{total} 条内容")

    if total == 0:
        print("  ⚠️ 未采集到任何内容，请检查网络或关键词")
        return None

    # ── NLP 分析 ──────────────────────────────────────────
    analysis = analyze(all_content, keyword)

    # ── 生成报告 ──────────────────────────────────────────
    report_md = generate_report(analysis, raw_data)

    # ── 保存报告 ──────────────────────────────────────────
    if not output_path:
        safe_kw = keyword.replace(" ", "_").replace("/", "_")[:20]
        date_str = datetime.now().strftime("%Y%m%d_%H%M")
        output_path = os.path.join(
            os.path.dirname(__file__), "output",
            f"{safe_kw}_{date_str}.md"
        )

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(report_md)

    print(f"\n{'='*55}")
    print(f"  ✅ 报告已生成：{output_path}")
    print(f"{'='*55}\n")
    print(report_md)

    return {"analysis": analysis, "report_path": output_path, "raw_data": raw_data}


if __name__ == "__main__":
    args = parse_args()
    if not args.bili_cookie and not args.weibo_cookie \
            and not os.environ.get("BILI_COOKIE") \
            and not os.environ.get("WEIBO_COOKIE"):
        print_cookie_guide()
    run(
        keyword=args.keyword,
        bili_cookie=args.bili_cookie,
        weibo_cookie=args.weibo_cookie,
        max_videos=args.max_videos,
        no_hupu=args.no_hupu,
        output_path=args.output,
        no_cache=args.no_cache,
    )
