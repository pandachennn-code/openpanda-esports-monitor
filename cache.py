#!/usr/bin/env python3
"""
SQLite 缓存层 - 避免对同一关键词重复爬取
默认 TTL：
  - bilibili: 6小时（弹幕变化慢）
  - weibo:    1小时（热搜变化快）
  - hupu:     6小时
"""
import sqlite3
import json
import time
import os
import hashlib

DB_PATH = os.path.join(os.path.dirname(__file__), ".cache", "esports_cache.db")

DEFAULT_TTL = {
    "bilibili": 6 * 3600,
    "weibo":    1 * 3600,
    "hupu":     6 * 3600,
}


class CacheManager:
    def __init__(self, db_path: str = DB_PATH):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self._init_db()

    def _init_db(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS cache (
                key TEXT PRIMARY KEY,
                platform TEXT,
                keyword TEXT,
                data TEXT,
                created_at REAL
            )
        """)
        self.conn.commit()

    def _make_key(self, platform: str, keyword: str) -> str:
        raw = f"{platform}:{keyword}"
        return hashlib.md5(raw.encode()).hexdigest()

    def get(self, platform: str, keyword: str, ttl: int = None) -> dict:
        """获取缓存，超过 TTL 则返回 None"""
        ttl = ttl or DEFAULT_TTL.get(platform, 3600)
        key = self._make_key(platform, keyword)
        try:
            row = self.conn.execute(
                "SELECT data, created_at FROM cache WHERE key = ?", (key,)
            ).fetchone()
            if row:
                data_json, created_at = row
                if time.time() - created_at < ttl:
                    return json.loads(data_json)
                else:
                    # 缓存过期，删除
                    self.conn.execute("DELETE FROM cache WHERE key = ?", (key,))
                    self.conn.commit()
        except Exception:
            pass
        return None

    def set(self, platform: str, keyword: str, data: dict):
        """写入缓存"""
        key = self._make_key(platform, keyword)
        try:
            self.conn.execute(
                """INSERT OR REPLACE INTO cache
                   (key, platform, keyword, data, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (key, platform, keyword, json.dumps(data, ensure_ascii=False), time.time())
            )
            self.conn.commit()
        except Exception as e:
            print(f"  [缓存写入失败] {e}")

    def clear(self, platform: str = None, keyword: str = None):
        """清空缓存（可选按平台或关键词过滤）"""
        if platform and keyword:
            key = self._make_key(platform, keyword)
            self.conn.execute("DELETE FROM cache WHERE key = ?", (key,))
        elif platform:
            self.conn.execute("DELETE FROM cache WHERE platform = ?", (platform,))
        else:
            self.conn.execute("DELETE FROM cache")
        self.conn.commit()
        print(f"  🗑️ 缓存已清空")

    def stats(self) -> dict:
        """查看缓存统计"""
        rows = self.conn.execute(
            "SELECT platform, COUNT(*), MIN(created_at), MAX(created_at) FROM cache GROUP BY platform"
        ).fetchall()
        result = {}
        now = time.time()
        for platform, count, min_t, max_t in rows:
            result[platform] = {
                "count": count,
                "oldest_ago": f"{(now - min_t) / 3600:.1f}h",
                "newest_ago": f"{(now - max_t) / 60:.1f}min",
            }
        return result

    def __del__(self):
        try:
            self.conn.close()
        except Exception:
            pass
