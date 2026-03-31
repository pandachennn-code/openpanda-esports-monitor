#!/usr/bin/env python3
"""B站采集器 - 支持免登录(模式A) 和 带Cookie(模式B)
优化：合并重复 view 请求，减少50%元数据请求
"""
import requests
import time
import re
import warnings
warnings.filterwarnings("ignore")

BASE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Referer": "https://www.bilibili.com",
    "Origin": "https://www.bilibili.com",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Cookie": "buvid3=mock_buvid3_value; b_nut=1700000000; CURRENT_FNVAL=4048;",
}


def get_session(cookie: str = None) -> requests.Session:
    s = requests.Session()
    s.headers.update(BASE_HEADERS)
    if cookie:
        s.headers.update({"Cookie": cookie})
    return s


def search_videos(keyword: str, page: int = 1, page_size: int = 20, cookie: str = None) -> list:
    """搜索关键词相关视频 - 优先近期内容"""
    session = get_session(cookie)
    now = int(time.time())
    thirty_days_ago = now - 30 * 24 * 3600

    param_sets = [
        {"search_type": "video", "keyword": keyword, "page": page,
         "page_size": page_size, "order": "click",
         "duration": 0, "tids_1": 0,
         "pubtime_begin_s": thirty_days_ago, "pubtime_end_s": now, "wts": now},
        {"search_type": "video", "keyword": keyword, "page": page,
         "page_size": page_size, "order": "click",
         "pubtime_begin_s": now - 90 * 24 * 3600, "pubtime_end_s": now},
        {"search_type": "video", "keyword": keyword, "page": page,
         "page_size": page_size, "order": "pubdate"},
        {"search_type": "video", "keyword": keyword, "page": page,
         "page_size": page_size, "order": "click"},
    ]

    for params in param_sets:
        try:
            resp = session.get(
                "https://api.bilibili.com/x/web-interface/search/type",
                params=params, timeout=12
            )
            if resp.status_code == 412:
                continue
            data = resp.json()
            if data.get("code") == 0:
                results = data["data"].get("result", [])
                if not results:
                    continue
                return [
                    {
                        "bvid": v.get("bvid", ""),
                        "aid": v.get("aid", 0),
                        "title": re.sub(r'<[^>]+>', '', v.get("title", "")),
                        "play": v.get("play", 0),
                        "danmaku": v.get("video_review", 0),
                        "comment": v.get("review", 0),
                        "author": v.get("author", ""),
                        "pubdate": v.get("pubdate", 0),
                    }
                    for v in results
                ]
            time.sleep(0.5)
        except Exception as e:
            print(f"  [B站搜索失败] {e}")
    return []


def _get_video_meta(bvid: str, session: requests.Session) -> dict:
    """一次请求同时获取 aid 和 cid（合并原来两个重复请求）"""
    try:
        resp = session.get(
            "https://api.bilibili.com/x/web-interface/view",
            params={"bvid": bvid}, timeout=10
        )
        data = resp.json()
        if data.get("code") == 0:
            d = data["data"]
            pages = d.get("pages", [])
            return {
                "aid": d.get("aid"),
                "cid": pages[0]["cid"] if pages else None,
            }
    except Exception:
        pass
    return {"aid": None, "cid": None}


def get_comments(aid: int, pages: int = 3, cookie: str = None) -> list:
    """获取视频评论（每页约20条）"""
    if not aid:
        return []
    session = get_session(cookie)
    comments = []
    for page in range(1, pages + 1):
        try:
            resp = session.get(
                "https://api.bilibili.com/x/v2/reply",
                params={"type": 1, "oid": aid, "pn": page, "ps": 20, "sort": 2},
                timeout=10
            )
            data = resp.json()
            if data.get("code") == 0:
                replies = data.get("data", {}).get("replies", []) or []
                for r in replies:
                    comments.append({
                        "platform": "bilibili",
                        "type": "comment",
                        "content": r.get("content", {}).get("message", ""),
                        "like": r.get("like", 0),
                        "time": r.get("ctime", 0),
                        "user": r.get("member", {}).get("uname", ""),
                    })
                if len(replies) < 20:
                    break
            time.sleep(0.5)
        except Exception as e:
            print(f"  [B站评论p{page}失败] {e}")
            break
    return comments


def get_danmaku(cid: int, cookie: str = None) -> list:
    """获取视频弹幕"""
    if not cid:
        return []
    session = get_session(cookie)
    danmaku = []
    try:
        resp = session.get(f"https://comment.bilibili.com/{cid}.xml", timeout=15)
        resp.encoding = "utf-8"
        for params_str, text in re.findall(r'<d p="([^"]+)">([^<]+)</d>', resp.text):
            params = params_str.split(",")
            danmaku.append({
                "platform": "bilibili",
                "type": "danmaku",
                "content": text.strip(),
                "time_in_video": float(params[0]) if params else 0,
                "time": int(params[4]) if len(params) > 4 else 0,
            })
    except Exception as e:
        print(f"  [B站弹幕失败] {e}")
    return danmaku


def collect(keyword: str, max_videos: int = 5, cookie: str = None) -> dict:
    """主入口：搜索 + 一次性获取元数据 + 并行采集评论和弹幕"""
    print(f"\n🎬 [B站] 搜索「{keyword}」...")
    videos = search_videos(keyword, cookie=cookie)[:max_videos]
    print(f"  找到 {len(videos)} 个视频")

    all_comments = []
    all_danmaku = []
    session = get_session(cookie)

    for v in videos:
        print(f"  📹 {v['title'][:30]}... (播放:{v['play']:,})")
        # 一次请求同时拿 aid + cid，合并原来两个重复调用
        meta = _get_video_meta(v["bvid"], session)
        comments = get_comments(meta["aid"], pages=2, cookie=cookie)
        danmaku = get_danmaku(meta["cid"], cookie=cookie)
        all_comments.extend(comments)
        all_danmaku.extend(danmaku)
        print(f"     评论:{len(comments)} 弹幕:{len(danmaku)}")
        time.sleep(1)

    return {
        "platform": "bilibili",
        "keyword": keyword,
        "videos": videos,
        "comments": all_comments,
        "danmaku": all_danmaku,
        "total": len(all_comments) + len(all_danmaku),
    }
