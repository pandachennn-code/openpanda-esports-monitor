#!/usr/bin/env python3
"""微博采集器 - 支持免登录(模式A) 和 带Cookie(模式B)"""
import requests
import json
import time
import re
import warnings
warnings.filterwarnings("ignore")

BASE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Referer": "https://weibo.com",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

HOT_SEARCH_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Referer": "https://weibo.com/hot/search",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "X-Requested-With": "XMLHttpRequest",
}


def get_session(cookie: str = None) -> requests.Session:
    s = requests.Session()
    s.headers.update(BASE_HEADERS)
    if cookie:
        s.headers.update({"Cookie": cookie})
    return s


def get_hot_search(cookie: str = None) -> list:
    """获取微博热搜榜（免登录可用）"""
    session = get_session(cookie)
    session.headers.update(HOT_SEARCH_HEADERS)
    
    # 尝试多个接口
    urls = [
        ("https://weibo.com/ajax/side/hotSearch", {}),
        ("https://m.weibo.cn/api/container/getIndex",
         {"containerid": "106003type=25&t=3&disable_hot=1&filter_type=realtimehot"}),
    ]
    
    for url, params in urls:
        try:
            resp = session.get(url, params=params, timeout=10)
            if resp.status_code != 200:
                continue
            data = resp.json()
            
            # PC端接口格式
            if "data" in data and "realtime" in data.get("data", {}):
                realtime = data["data"]["realtime"]
                items = []
                for item in realtime:
                    word = item.get("word", item.get("note", ""))
                    if word:
                        items.append({
                            "keyword": word,
                            "hot_value": str(item.get("num", "")),
                            "scheme": "",
                        })
                return items[:50]
            
            # 移动端接口格式
            cards = data.get("data", {}).get("cards", [])
            items = []
            for card in cards:
                for item in card.get("card_group", []):
                    desc = item.get("desc", "")
                    if desc:
                        keyword = re.sub(r'#', '', desc).strip()
                        items.append({
                            "keyword": keyword,
                            "hot_value": item.get("desc_extr", ""),
                            "scheme": item.get("scheme", ""),
                        })
            if items:
                return items[:50]
                
        except Exception as e:
            print(f"  [微博热搜失败] {e}")
            continue
    return []


def search_weibo(keyword: str, pages: int = 3, cookie: str = None) -> list:
    """搜索微博内容 - 使用PC端接口"""
    session = get_session(cookie)
    posts = []
    
    # PC端搜索接口（最稳定）
    for page in range(1, pages + 1):
        try:
            url = "https://s.weibo.com/weibo"
            params = {"q": keyword, "page": page, "typeall": 1}
            resp = session.get(url, params=params, timeout=12)
            
            if resp.status_code in (200, 301, 302):
                # 从HTML中提取微博内容
                text = resp.text
                # 提取 action-type=feed_list_item 的内容
                content_pattern = r'class="txt"[^>]*>(.*?)</p>'
                contents = re.findall(content_pattern, text, re.DOTALL)
                
                # 更宽泛的匹配
                if not contents:
                    content_pattern2 = r'<p[^>]+class="[^"]*txt[^"]*"[^>]*>(.*?)</p>'
                    contents = re.findall(content_pattern2, text, re.DOTALL)
                
                for content in contents:
                    clean = re.sub(r'<[^>]+>', '', content)
                    clean = re.sub(r'\s+', ' ', clean).strip()
                    if len(clean) > 8:
                        posts.append({
                            "platform": "weibo", "type": "post",
                            "content": clean,
                            "like": 0, "comment_count": 0, "repost": 0,
                            "user": "", "time": "", "mid": "",
                        })
                
                if contents:
                    print(f"  [微博] 第{page}页采集 {len(contents)} 条")
                time.sleep(1.5)
            else:
                # 如果PC端失败，直接跳过（微博反爬较严）
                print(f"  [微博] 搜索返回 {resp.status_code}，跳过")
                break
        except Exception as e:
            print(f"  [微博搜索p{page}失败] {e}")
            break
    
    return posts


def get_comments(mid: str, cookie: str = None) -> list:
    """获取微博评论（需要登录态才能获取完整评论）"""
    if not cookie:
        return []  # 免登录模式跳过评论
    
    session = get_session(cookie)
    comments = []
    url = "https://m.weibo.cn/comments/hotflow"
    params = {"id": mid, "mid": mid, "max_id_type": 0}
    
    try:
        resp = session.get(url, params=params, timeout=10)
        data = resp.json()
        if data.get("ok") == 1:
            for c in data.get("data", {}).get("data", []):
                text = re.sub(r'<[^>]+>', '', c.get("text", ""))
                comments.append({
                    "platform": "weibo",
                    "type": "comment",
                    "content": text.strip(),
                    "like": c.get("like_count", 0),
                    "user": c.get("user", {}).get("screen_name", ""),
                    "time": c.get("created_at", ""),
                })
    except Exception as e:
        print(f"  [微博评论失败] {e}")
    
    return comments


def check_hot_search_rank(keyword: str, hot_list: list) -> dict:
    """检查关键词是否在热搜榜上"""
    for i, item in enumerate(hot_list):
        if keyword.lower() in item["keyword"].lower():
            return {"rank": i + 1, "keyword": item["keyword"], "hot_value": item["hot_value"]}
    return None


def collect(keyword: str, cookie: str = None) -> dict:
    """主入口：热搜 + 搜索微博内容"""
    print(f"\n🔥 [微博] 搜索「{keyword}」...")
    
    # 获取热搜榜
    hot_list = get_hot_search(cookie)
    hot_rank = check_hot_search_rank(keyword, hot_list)
    if hot_rank:
        print(f"  📈 热搜第 {hot_rank['rank']} 位：{hot_rank['keyword']} ({hot_rank['hot_value']})")
    else:
        print(f"  未在热搜榜前50")
    
    # 搜索微博
    posts = search_weibo(keyword, pages=3, cookie=cookie)
    print(f"  找到 {len(posts)} 条微博")
    
    # 获取高互动微博的评论（模式B）
    all_comments = []
    if cookie and posts:
        top_posts = sorted(posts, key=lambda x: x["comment_count"], reverse=True)[:3]
        for post in top_posts:
            if post["mid"]:
                comments = get_comments(post["mid"], cookie)
                all_comments.extend(comments)
                time.sleep(0.5)
    
    return {
        "platform": "weibo",
        "keyword": keyword,
        "hot_search": hot_rank,
        "hot_list_top10": hot_list[:10],
        "posts": posts,
        "comments": all_comments,
        "total": len(posts) + len(all_comments),
    }


if __name__ == "__main__":
    result = collect("英雄联盟")
    print(f"\n总采集: {result['total']} 条")
    print("热搜TOP5:")
    for item in result["hot_list_top10"][:5]:
        print(f"  {item['keyword']} {item['hot_value']}")
