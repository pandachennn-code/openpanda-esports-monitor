#!/usr/bin/env python3
"""虎扑采集器 - 无需登录态，全量可用"""
import requests
import json
import time
import re
import warnings
warnings.filterwarnings("ignore")

BASE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://bbs.hupu.com",
    "Accept": "application/json, text/plain, */*",
}

ESPORTS_BOARDS = {
    "lol":    "10423",  # 英雄联盟版块
    "lolm":   "10424",  # 英雄联盟手游
    "esports": "10422", # 电竞综合
}


def get_session() -> requests.Session:
    s = requests.Session()
    s.headers.update(BASE_HEADERS)
    return s


def search_posts(keyword: str, pages: int = 3) -> list:
    """搜索虎扑帖子"""
    session = get_session()
    posts = []
    
    for page in range(1, pages + 1):
        url = "https://search.hupu.com/bbs"
        params = {
            "kw": keyword,
            "page": page,
            "type": "thread",
        }
        try:
            resp = session.get(url, params=params, timeout=10)
            # 解析HTML获取帖子
            title_pattern = r'<a[^>]+href="(/bbs/\d+\.html)"[^>]*class="[^"]*post-title[^"]*"[^>]*>([^<]+)</a>'
            matches = re.findall(title_pattern, resp.text)
            
            # 也用另一种模式
            alt_pattern = r'href="(https://bbs\.hupu\.com/\d+\.html)"[^>]*>([^<]{5,100})</a>'
            alt_matches = re.findall(alt_pattern, resp.text)
            
            for url_path, title in (matches + alt_matches):
                title = title.strip()
                if title and keyword.replace(" ", "") in title.replace(" ", ""):
                    post_id = re.search(r'/(\d+)\.html', url_path)
                    if post_id:
                        posts.append({
                            "post_id": post_id.group(1),
                            "title": title,
                            "url": f"https://bbs.hupu.com/{post_id.group(1)}.html",
                        })
            
            time.sleep(0.8)
        except Exception as e:
            print(f"  [虎扑搜索p{page}失败] {e}")
            break
    
    # 去重
    seen = set()
    unique_posts = []
    for p in posts:
        if p["post_id"] not in seen:
            seen.add(p["post_id"])
            unique_posts.append(p)
    
    return unique_posts


def get_board_posts(board_id: str, pages: int = 2) -> list:
    """获取版块最新帖子"""
    session = get_session()
    posts = []
    
    for page in range(1, pages + 1):
        url = f"https://bbs.hupu.com/{board_id}-{page}.html"
        try:
            resp = session.get(url, timeout=10)
            # 解析帖子列表
            pattern = r'href="https://bbs\.hupu\.com/(\d+)\.html"[^>]*title="([^"]+)"'
            matches = re.findall(pattern, resp.text)
            for post_id, title in matches:
                if len(title) > 5:
                    posts.append({
                        "post_id": post_id,
                        "title": title.strip(),
                        "url": f"https://bbs.hupu.com/{post_id}.html",
                    })
            time.sleep(0.8)
        except Exception as e:
            print(f"  [虎扑版块p{page}失败] {e}")
            break
    
    # 去重
    seen = set()
    unique = []
    for p in posts:
        if p["post_id"] not in seen:
            seen.add(p["post_id"])
            unique.append(p)
    return unique


def get_post_replies(post_id: str, max_pages: int = 3) -> list:
    """获取帖子楼层评论"""
    session = get_session()
    replies = []
    
    for page in range(1, max_pages + 1):
        url = f"https://bbs.hupu.com/{post_id}-{page}.html"
        try:
            resp = session.get(url, timeout=10)
            resp.encoding = "utf-8"
            
            # 提取楼层内容
            floor_pattern = r'<div[^>]+class="[^"]*floor-content[^"]*"[^>]*>(.*?)</div>'
            floors = re.findall(floor_pattern, resp.text, re.DOTALL)
            
            # 更通用的评论提取
            quote_pattern = r'<div[^>]+class="[^"]*j-r-list-c-desc[^"]*"[^>]*>(.*?)</div>'
            quotes = re.findall(quote_pattern, resp.text, re.DOTALL)
            
            # 尝试提取 span 中的文字
            content_pattern = r'<span[^>]+class="[^"]*pl[^"]*"[^>]*>(.*?)</span>'
            contents = re.findall(content_pattern, resp.text, re.DOTALL)
            
            for content in (floors + quotes + contents):
                text = re.sub(r'<[^>]+>', '', content).strip()
                text = re.sub(r'\s+', ' ', text)
                if len(text) > 5 and len(text) < 500:
                    replies.append({
                        "platform": "hupu",
                        "type": "reply",
                        "content": text,
                        "post_id": post_id,
                    })
            
            if not (floors or quotes or contents):
                break
            time.sleep(0.8)
        except Exception as e:
            print(f"  [虎扑帖子{post_id}p{page}失败] {e}")
            break
    
    # 去重
    seen = set()
    unique = []
    for r in replies:
        if r["content"] not in seen:
            seen.add(r["content"])
            unique.append(r)
    return unique


def collect(keyword: str, cookie: str = None) -> dict:
    """主入口：搜索帖子 + 采集回复"""
    print(f"\n🐯 [虎扑] 搜索「{keyword}」...")
    
    # 搜索相关帖子
    posts = search_posts(keyword, pages=2)
    
    # 如果搜索结果少，补充版块帖子
    if len(posts) < 5:
        board_key = "lol" if "联盟" in keyword or "lpl" in keyword.lower() else "esports"
        board_id = ESPORTS_BOARDS.get(board_key, ESPORTS_BOARDS["esports"])
        board_posts = get_board_posts(board_id, pages=1)
        # 过滤相关的
        kw_parts = keyword.replace("英雄联盟", "").replace("赛事", "").strip().split()
        for p in board_posts:
            if any(k in p["title"] for k in (kw_parts + [keyword[:4]])):
                if p["post_id"] not in {x["post_id"] for x in posts}:
                    posts.append(p)
    
    print(f"  找到 {len(posts)} 个相关帖子")
    
    # 采集回复
    all_replies = []
    for post in posts[:8]:  # 最多取8个帖子
        print(f"  📝 {post['title'][:35]}...")
        replies = get_post_replies(post["post_id"], max_pages=2)
        post["reply_count"] = len(replies)
        all_replies.extend(replies)
        time.sleep(0.5)
    
    print(f"  共采集 {len(all_replies)} 条回复")
    
    return {
        "platform": "hupu",
        "keyword": keyword,
        "posts": posts,
        "replies": all_replies,
        "total": len(all_replies),
    }


if __name__ == "__main__":
    result = collect("英雄联盟赛事")
    print(f"\n总采集: {result['total']} 条")
