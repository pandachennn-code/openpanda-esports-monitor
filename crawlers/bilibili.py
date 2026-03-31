#!/usr/bin/env python3
"""B站采集器 - 支持免登录(模式A) 和 带Cookie(模式B)"""
import requests
import json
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
    # 模拟基础浏览器指纹，避免412
    "Cookie": "buvid3=mock_buvid3_value; b_nut=1700000000; CURRENT_FNVAL=4048;",
}

def get_session(cookie: str = None) -> requests.Session:
    s = requests.Session()
    s.headers.update(BASE_HEADERS)
    if cookie:
        # 用户提供的Cookie优先级更高，覆盖默认
        s.headers.update({"Cookie": cookie})
    return s


def search_videos(keyword: str, page: int = 1, page_size: int = 20, cookie: str = None) -> list:
    """搜索关键词相关视频 - 优先近期内容"""
    session = get_session(cookie)
    import time as time_mod
    
    # 近30天时间戳
    now = int(time_mod.time())
    thirty_days_ago = now - 30 * 24 * 3600
    
    # 尝试多种参数组合
    param_sets = [
        # 近30天 + 按播放量
        {"search_type": "video", "keyword": keyword, "page": page,
         "page_size": page_size, "order": "click",
         "duration": 0, "tids_1": 0, "pubtime_begin_s": thirty_days_ago,
         "pubtime_end_s": now, "wts": now},
        # 近90天
        {"search_type": "video", "keyword": keyword, "page": page,
         "page_size": page_size, "order": "click",
         "pubtime_begin_s": now - 90 * 24 * 3600,
         "pubtime_end_s": now},
        # 不限时间，按最新
        {"search_type": "video", "keyword": keyword, "page": page,
         "page_size": page_size, "order": "pubdate"},
        # 不限时间，按热度
        {"search_type": "video", "keyword": keyword, "page": page,
         "page_size": page_size, "order": "click"},
    ]
    
    for params in param_sets:
        try:
            url = "https://api.bilibili.com/x/web-interface/search/type"
            resp = session.get(url, params=params, timeout=12)
            if resp.status_code == 412:
                continue
            data = resp.json()
            if data.get("code") == 0:
                results = data["data"].get("result", [])
                if not results:
                    continue
                videos = []
                for v in results:
                    videos.append({
                        "bvid": v.get("bvid", ""),
                        "aid": v.get("aid", 0),
                        "title": re.sub(r'<[^>]+>', '', v.get("title", "")),
                        "play": v.get("play", 0),
                        "danmaku": v.get("video_review", 0),
                        "comment": v.get("review", 0),
                        "author": v.get("author", ""),
                        "pubdate": v.get("pubdate", 0),
                    })
                return videos
            time.sleep(0.5)
        except Exception as e:
            print(f"  [B站搜索失败] {e}")
    return []


def get_comments(bvid: str, pages: int = 3, cookie: str = None) -> list:
    """获取视频评论（每页约20条）"""
    session = get_session(cookie)
    comments = []
    # 先获取 aid
    aid = _bvid_to_aid(bvid, session)
    if not aid:
        return comments
    
    for page in range(1, pages + 1):
        url = "https://api.bilibili.com/x/v2/reply"
        params = {"type": 1, "oid": aid, "pn": page, "ps": 20, "sort": 2}
        try:
            resp = session.get(url, params=params, timeout=10)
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


def get_danmaku(bvid: str, cookie: str = None) -> list:
    """获取视频弹幕"""
    session = get_session(cookie)
    danmaku = []
    # 获取 cid
    cid = _get_cid(bvid, session)
    if not cid:
        return danmaku
    
    url = f"https://comment.bilibili.com/{cid}.xml"
    try:
        resp = session.get(url, timeout=15)
        resp.encoding = "utf-8"
        # 解析 XML 弹幕
        pattern = r'<d p="([^"]+)">([^<]+)</d>'
        matches = re.findall(pattern, resp.text)
        for params_str, text in matches:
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


def _bvid_to_aid(bvid: str, session: requests.Session) -> int:
    url = "https://api.bilibili.com/x/web-interface/view"
    try:
        resp = session.get(url, params={"bvid": bvid}, timeout=10)
        data = resp.json()
        if data.get("code") == 0:
            return data["data"]["aid"]
    except:
        pass
    return None


def _get_cid(bvid: str, session: requests.Session) -> int:
    url = "https://api.bilibili.com/x/web-interface/view"
    try:
        resp = session.get(url, params={"bvid": bvid}, timeout=10)
        data = resp.json()
        if data.get("code") == 0:
            pages = data["data"].get("pages", [])
            if pages:
                return pages[0]["cid"]
    except:
        pass
    return None


def collect(keyword: str, max_videos: int = 5, cookie: str = None) -> dict:
    """主入口：搜索 + 采集评论和弹幕"""
    print(f"\n🎬 [B站] 搜索「{keyword}」...")
    videos = search_videos(keyword, cookie=cookie)[:max_videos]
    print(f"  找到 {len(videos)} 个视频")
    
    all_comments = []
    all_danmaku = []
    
    for v in videos:
        print(f"  📹 {v['title'][:30]}... (播放:{v['play']:,})")
        comments = get_comments(v["bvid"], pages=2, cookie=cookie)
        danmaku = get_danmaku(v["bvid"], cookie=cookie)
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


if __name__ == "__main__":
    result = collect("LPL英雄联盟", max_videos=3)
    print(f"\n总采集: {result['total']} 条")
