#!/usr/bin/env python3
"""
NLP 分析模块：词频 + 情绪 + 关键观点
优化：
  - TF-IDF 替代 Counter（避免单视频词频污染）
  - 按内容类型分组情绪打分（弹幕/评论/帖子策略不同）
  - 语义去重（编辑距离）+ 字面去重
  - 并行情绪打分（ThreadPoolExecutor）
"""
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import math
import warnings
warnings.filterwarnings("ignore")

import jieba
import jieba.analyse
from snownlp import SnowNLP

# ─── 停用词 ────────────────────────────────────────────
STOP_WORDS = {
    "的", "了", "是", "在", "我", "有", "和", "就", "不", "人", "都",
    "一", "一个", "上", "也", "很", "到", "说", "要", "去", "你", "会",
    "着", "没有", "看", "好", "自己", "这", "那", "来", "大", "太",
    "可以", "他", "她", "它", "们", "吗", "吧", "呢", "啊", "哦",
    "哈", "哈哈", "哈哈哈", "哈哈哈哈", "啦", "嗯", "呀", "哇", "草",
    "噶", "啊啊", "嗷", "哇哦", "哎", "哎哎", "唉", "嘿", "哇哇",
    "hhh", "hhhh", "哈哈哈哈哈", "哈哈哈哈哈哈",
    "这个", "那个", "还有", "真的", "什么", "怎么", "这么", "不是",
    "就是", "一样", "但是", "所以", "因为", "如果", "虽然", "已经",
    "还是", "只是", "还要", "一直", "一起", "然后", "再说", "感觉",
    "觉得", "知道", "时候", "为什么", "没有", "可是", "对吧",
    "www", "http", "gt", "lt", "amp", "nbsp", "span", "div",
    "视频", "up主", "主播", "直播", "弹幕", "评论", "点赞", "回复",
    "转发", "关注", "视频号", "投稿", "投币", "收藏",
    "2023", "2024", "2025", "2026", "年", "月", "日", "号",
    "！！！", "！！", "??", "？？", "...", "~~",
    "其实", "确实", "毕竟", "反正", "总之", "说实话", "好吧", "好的",
    "好像", "感觉上", "基本上", "说不定", "可能", "应该", "必须",
}

# ─── 电竞情绪词典 ───────────────────────────────────────
POSITIVE_WORDS = {
    "牛", "厉害", "强", "神", "赢", "冠军", "carry", "稳", "帅",
    "完美", "太强了", "绝了", "无敌", "666", "冲", "爆", "翻盘",
    "逆转", "稳健", "发挥", "出色", "操作", "精彩", "高光", "碾压",
    "秒杀", "制霸", "统治", "全场最佳", "mvp", "yyds", "绝杀",
}

NEGATIVE_WORDS = {
    "菜", "输", "败", "烂", "差", "弱", "送", "坑", "摆烂", "划水",
    "失误", "送人头", "被打", "一塌糊涂", "惨", "崩", "被虐", "吊打",
    "垃圾", "废物", "拖后腿", "怎么了", "不行", "打不过", "被压制",
    "翻车", "崩盘", "太差了", "失望", "退役", "换人", "被针对",
}

# 弹幕情绪词补充（弹幕更口语化）
DANMAKU_POSITIVE = POSITIVE_WORDS | {"nb", "牛批", "冲冲冲", "赢了", "6666", "太猛", "恐怖"}
DANMAKU_NEGATIVE = NEGATIVE_WORDS | {"送了", "完了", "废了", "寄", "不行了", "崩了"}


# ─── 文本清洗 ───────────────────────────────────────────
def clean_text(text: str) -> str:
    text = re.sub(r'http\S+', '', text)
    text = re.sub(r'@\S+', '', text)
    text = re.sub(r'#\S+#', '', text)
    text = re.sub(r'[^\u4e00-\u9fff\w\s]', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


# ─── 语义去重 ───────────────────────────────────────────
def _edit_distance_ratio(a: str, b: str) -> float:
    """简化版编辑距离相似度（仅用于短文本快速判断）"""
    if not a or not b:
        return 0.0
    max_len = max(len(a), len(b))
    if max_len == 0:
        return 1.0
    # 用字符集重叠度代替完整编辑距离（性能更好）
    set_a, set_b = set(a), set(b)
    overlap = len(set_a & set_b)
    return overlap / max_len


def semantic_dedup(texts: list, threshold: float = 0.85) -> list:
    """
    语义去重：
    1. 字面完全相同的去重
    2. 极短文本（<= 4字）完全去重（弹幕「666」「冲」等）
    3. 相似度 > threshold 的视为重复
    """
    # 第一步：字面去重
    seen_exact = {}
    step1 = []
    for t in texts:
        if t not in seen_exact:
            seen_exact[t] = True
            step1.append(t)

    # 第二步：极短文本去重（弹幕类）
    seen_short = set()
    step2 = []
    for t in step1:
        if len(t) <= 4:
            if t not in seen_short:
                seen_short.add(t)
                step2.append(t)
        else:
            step2.append(t)

    # 第三步：相似度去重（只对中等长度文本，避免过度去重）
    result = []
    fingerprints = []
    for text in step2:
        if len(text) < 8:
            result.append(text)
            continue
        is_dup = False
        for fp in fingerprints[-50:]:  # 只与最近50条比较，控制性能
            if _edit_distance_ratio(text, fp) > threshold:
                is_dup = True
                break
        if not is_dup:
            result.append(text)
            fingerprints.append(text)

    return result


# ─── TF-IDF 关键词提取 ──────────────────────────────────
def extract_keywords_tfidf(texts: list, top_n: int = 20,
                           custom_stopwords: set = None) -> list:
    """
    TF-IDF 关键词提取，避免单一高频视频词汇污染全局结果。
    将文本分成若干"文档组"，计算 TF-IDF 得分。
    """
    stop = STOP_WORDS.copy()
    if custom_stopwords:
        stop.update(custom_stopwords)

    # 将文本分组（每100条作为一个"文档"，模拟多文档 TF-IDF）
    chunk_size = max(50, len(texts) // 20)
    chunks = [texts[i:i+chunk_size] for i in range(0, len(texts), chunk_size)]
    if not chunks:
        return []

    # 对每个 chunk 统计词频 → TF
    chunk_word_counts = []
    total_word_counts = Counter()

    for chunk in chunks:
        wc = Counter()
        for text in chunk:
            text = clean_text(text)
            if len(text) < 2:
                continue
            for w in jieba.cut(text):
                w = w.strip()
                if len(w) >= 2 and w not in stop and not w.isdigit():
                    wc[w] += 1
                    total_word_counts[w] += 1
        chunk_word_counts.append(wc)

    # 计算 IDF
    n_chunks = len(chunk_word_counts)
    idf = {}
    for word in total_word_counts:
        doc_freq = sum(1 for wc in chunk_word_counts if wc.get(word, 0) > 0)
        idf[word] = math.log((n_chunks + 1) / (doc_freq + 1)) + 1

    # TF-IDF 得分 = 总词频 × IDF（用全局词频做 TF）
    tfidf_scores = {
        word: count * idf.get(word, 1.0)
        for word, count in total_word_counts.items()
    }

    # 返回 top_n，格式与原接口兼容 [(word, score), ...]
    sorted_words = sorted(tfidf_scores.items(), key=lambda x: -x[1])
    # 保留整数计数以保持报告可读性
    return [(word, total_word_counts[word]) for word, _ in sorted_words[:top_n]]


# ─── 按内容类型分组情绪分析 ────────────────────────────────
def _score_single(text: str, content_type: str = "comment") -> dict:
    """对单条文本打分，根据内容类型选择不同策略"""
    text_clean = clean_text(text)
    if not text_clean:
        return {"score": 0.5, "label": "中性", "confidence": "low"}

    # 弹幕：极短文本，字典匹配为主
    if content_type == "danmaku" and len(text_clean) <= 10:
        words = set(jieba.cut(text_clean))
        pos_hit = len(words & DANMAKU_POSITIVE)
        neg_hit = len(words & DANMAKU_NEGATIVE)
        if pos_hit > neg_hit:
            score = min(1.0, 0.7 + pos_hit * 0.1)
        elif neg_hit > pos_hit:
            score = max(0.0, 0.3 - neg_hit * 0.1)
        else:
            score = 0.5
        label = "正向" if score >= 0.65 else ("负向" if score <= 0.35 else "中性")
        return {"score": round(score, 3), "label": label, "confidence": "medium"}

    # 评论/帖子：SnowNLP + 词典修正
    try:
        base_score = SnowNLP(text_clean).sentiments
    except Exception:
        base_score = 0.5

    pos_words = DANMAKU_POSITIVE if content_type == "danmaku" else POSITIVE_WORDS
    neg_words = DANMAKU_NEGATIVE if content_type == "danmaku" else NEGATIVE_WORDS
    words = set(jieba.cut(text_clean))
    adjustment = (len(words & pos_words) - len(words & neg_words)) * 0.1
    final_score = max(0.0, min(1.0, base_score + adjustment))
    label = "正向" if final_score >= 0.65 else ("负向" if final_score <= 0.35 else "中性")
    confidence = "high" if abs(final_score - 0.5) > 0.2 else "low"

    return {"score": round(final_score, 3), "label": label, "confidence": confidence}


def batch_sentiment_by_type(data_items: list) -> dict:
    """
    并行情绪打分，按内容类型分组处理。
    data_items: [{"content": str, "type": "danmaku"|"comment"|"reply"|"post", ...}]
    """
    results = {"正向": 0, "中性": 0, "负向": 0, "scores": [], "by_type": {}}

    # 并行打分
    def score_item(item):
        text = item.get("content", "")
        ctype = item.get("type", "comment")
        return _score_single(text, ctype)

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {executor.submit(score_item, item): item for item in data_items}
        for future in as_completed(futures):
            item = futures[future]
            try:
                r = future.result()
                results[r["label"]] += 1
                results["scores"].append(r["score"])
                ctype = item.get("type", "comment")
                if ctype not in results["by_type"]:
                    results["by_type"][ctype] = {"正向": 0, "中性": 0, "负向": 0}
                results["by_type"][ctype][r["label"]] += 1
            except Exception:
                pass

    total = len(data_items)
    if total > 0:
        results["正向率"] = round(results["正向"] / total * 100, 1)
        results["中性率"] = round(results["中性"] / total * 100, 1)
        results["负向率"] = round(results["负向"] / total * 100, 1)
        results["平均情绪"] = round(sum(results["scores"]) / total, 3)

    return results


def extract_representative_comments(data_items: list, n: int = 3) -> dict:
    """提取代表性评论，优先选取评论类（比弹幕更有信息量）"""
    scored = []
    for item in data_items:
        text = item.get("content", "")
        ctype = item.get("type", "comment")
        if len(text) < 8 or len(text) > 300:
            continue
        r = _score_single(text, ctype)
        # 优先评论和帖子
        weight = 1.5 if ctype in ("comment", "reply", "post") else 1.0
        scored.append({
            "text": text, "score": r["score"],
            "label": r["label"], "type": ctype, "weight": weight
        })

    pos = sorted(
        [x for x in scored if x["label"] == "正向"],
        key=lambda x: (-x["score"], -x["weight"])
    )
    neg = sorted(
        [x for x in scored if x["label"] == "负向"],
        key=lambda x: (x["score"], -x["weight"])
    )
    neu = sorted(
        [x for x in scored if x["label"] == "中性"],
        key=lambda x: -x["weight"]
    )

    return {
        "正向代表": [x["text"] for x in pos[:n]],
        "负向代表": [x["text"] for x in neg[:n]],
        "中性代表": [x["text"] for x in neu[:n]],
    }


# ─── 主分析入口 ──────────────────────────────────────────
def analyze(all_data: list, keyword: str) -> dict:
    """
    主分析入口
    all_data: list of {"content": str, "platform": str, "type": str, ...}
    """
    valid_data = [d for d in all_data if d.get("content") and len(d["content"]) > 3]

    if not valid_data:
        return {"error": "无有效数据"}

    texts = [d["content"] for d in valid_data]

    # 语义去重（比原来只做字面去重更精准）
    raw_count = len(texts)
    unique_texts = semantic_dedup(texts)
    dedup_count = raw_count - len(unique_texts)
    if dedup_count > 0:
        print(f"  ⚙️ 语义去重：{raw_count} → {len(unique_texts)} 条（去除 {dedup_count} 条）")

    # 重建去重后的 data_items（保留 type/platform 字段）
    unique_set = set(unique_texts)
    deduped_data = [d for d in valid_data if d["content"] in unique_set]
    # 再次字面去重（防止 set 顺序问题）
    seen = set()
    deduped_data_final = []
    for d in deduped_data:
        if d["content"] not in seen:
            seen.add(d["content"])
            deduped_data_final.append(d)

    print(f"\n🔬 开始分析 {len(deduped_data_final)} 条内容（并行处理）...")

    # TF-IDF 关键词
    keywords = extract_keywords_tfidf(
        [d["content"] for d in deduped_data_final], top_n=20
    )

    # 并行情绪打分（按类型分组）
    sentiment = batch_sentiment_by_type(deduped_data_final)

    # 代表性评论
    representatives = extract_representative_comments(deduped_data_final, n=3)

    # 平台/类型分布
    platform_dist = Counter(d.get("platform", "unknown") for d in all_data)
    type_dist = Counter(d.get("type", "unknown") for d in all_data)

    # 各内容类型情绪概览
    type_sentiment = sentiment.get("by_type", {})

    return {
        "keyword": keyword,
        "total_count": len(deduped_data_final),
        "raw_count": raw_count,
        "dedup_removed": dedup_count,
        "platform_distribution": dict(platform_dist),
        "type_distribution": dict(type_dist),
        "type_sentiment": type_sentiment,
        "top_keywords": keywords,
        "sentiment": sentiment,
        "representative_comments": representatives,
    }
