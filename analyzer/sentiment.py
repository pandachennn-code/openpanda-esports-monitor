#!/usr/bin/env python3
"""NLP 分析模块：词频 + 情绪 + 关键观点"""
import re
import jieba
import jieba.analyse
from snownlp import SnowNLP
from collections import Counter
import warnings
warnings.filterwarnings("ignore")

# 电竞领域停用词（大幅扩充）
STOP_WORDS = {
    # 基础虚词
    "的", "了", "是", "在", "我", "有", "和", "就", "不", "人", "都",
    "一", "一个", "上", "也", "很", "到", "说", "要", "去", "你", "会",
    "着", "没有", "看", "好", "自己", "这", "那", "来", "大", "太",
    "可以", "他", "她", "它", "们", "吗", "吧", "呢", "啊", "哦",
    # 语气词
    "哈", "哈哈", "哈哈哈", "哈哈哈哈", "啦", "嗯", "呀", "哇", "草",
    "噶", "啊啊", "嗷", "哇哦", "哎", "哎哎", "唉", "嘿", "哇哇",
    "hhh", "hhhh", "哈哈哈哈哈", "哈哈哈哈哈哈",
    # 无意义代词/连词
    "这个", "那个", "还有", "真的", "什么", "怎么", "这么", "不是",
    "就是", "一样", "但是", "所以", "因为", "如果", "虽然", "已经",
    "还是", "只是", "还要", "一直", "一起", "然后", "再说", "感觉",
    "觉得", "知道", "时候", "为什么", "没有", "可是", "但是", "对吧",
    # 平台词
    "www", "http", "gt", "lt", "amp", "nbsp", "span", "div",
    "视频", "up主", "主播", "直播", "弹幕", "评论", "点赞", "回复",
    "转发", "关注", "视频号", "投稿", "投币", "收藏",
    # 无意义数字词
    "2023", "2024", "2025", "2026", "年", "月", "日", "号",
    # 重复感叹词
    "！！！", "！！", "??", "？？", "...", "~~",
    # 口语填充
    "其实", "确实", "毕竟", "反正", "总之", "说实话", "好吧", "好的",
    "好像", "感觉上", "基本上", "说不定", "可能", "应该", "必须",
}

# 情绪词典补充（电竞场景）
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


def clean_text(text: str) -> str:
    """清洗文本"""
    text = re.sub(r'http\S+', '', text)
    text = re.sub(r'@\S+', '', text)
    text = re.sub(r'#\S+#', '', text)
    text = re.sub(r'[^\u4e00-\u9fff\w\s]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def extract_keywords(texts: list, top_n: int = 20, custom_stopwords: set = None) -> list:
    """提取高频关键词"""
    stop = STOP_WORDS.copy()
    if custom_stopwords:
        stop.update(custom_stopwords)
    
    all_words = []
    for text in texts:
        text = clean_text(text)
        if len(text) < 2:
            continue
        words = jieba.cut(text)
        for w in words:
            w = w.strip()
            if len(w) >= 2 and w not in stop and not w.isdigit():
                all_words.append(w)
    
    counter = Counter(all_words)
    return counter.most_common(top_n)


def analyze_sentiment(text: str) -> dict:
    """分析单条文本情绪"""
    text_clean = clean_text(text)
    if not text_clean:
        return {"score": 0.5, "label": "中性", "confidence": "low"}
    
    # SnowNLP 基础分数
    try:
        s = SnowNLP(text_clean)
        base_score = s.sentiments  # 0~1，越高越正向
    except:
        base_score = 0.5
    
    # 电竞词典修正
    words = set(jieba.cut(text_clean))
    pos_hit = len(words & POSITIVE_WORDS)
    neg_hit = len(words & NEGATIVE_WORDS)
    
    # 综合打分
    adjustment = (pos_hit - neg_hit) * 0.1
    final_score = max(0.0, min(1.0, base_score + adjustment))
    
    if final_score >= 0.65:
        label = "正向"
    elif final_score <= 0.35:
        label = "负向"
    else:
        label = "中性"
    
    confidence = "high" if abs(final_score - 0.5) > 0.2 else "low"
    
    return {
        "score": round(final_score, 3),
        "label": label,
        "confidence": confidence,
    }


def batch_sentiment(texts: list) -> dict:
    """批量情绪分析，返回分布统计"""
    results = {"正向": 0, "中性": 0, "负向": 0, "scores": []}
    
    for text in texts:
        r = analyze_sentiment(text)
        results[r["label"]] += 1
        results["scores"].append(r["score"])
    
    total = len(texts)
    if total > 0:
        results["正向率"] = round(results["正向"] / total * 100, 1)
        results["中性率"] = round(results["中性"] / total * 100, 1)
        results["负向率"] = round(results["负向"] / total * 100, 1)
        results["平均情绪"] = round(sum(results["scores"]) / total, 3)
    
    return results


def extract_representative_comments(texts: list, n: int = 3) -> dict:
    """提取代表性评论（各情绪分类各取最典型的）"""
    scored = []
    for text in texts:
        if len(text) < 5 or len(text) > 200:
            continue
        r = analyze_sentiment(text)
        scored.append({"text": text, "score": r["score"], "label": r["label"]})
    
    # 按情绪分组，取每组最极端的
    pos = sorted([x for x in scored if x["label"] == "正向"], key=lambda x: -x["score"])
    neg = sorted([x for x in scored if x["label"] == "负向"], key=lambda x: x["score"])
    neu = [x for x in scored if x["label"] == "中性"]
    
    return {
        "正向代表": [x["text"] for x in pos[:n]],
        "负向代表": [x["text"] for x in neg[:n]],
        "中性代表": [x["text"] for x in neu[:n]],
    }


def analyze(all_data: list, keyword: str) -> dict:
    """
    主分析入口
    all_data: list of {"content": str, "platform": str, "type": str, ...}
    """
    texts = [d["content"] for d in all_data if d.get("content") and len(d["content"]) > 3]
    
    if not texts:
        return {"error": "无有效数据"}
    
    # 去重：相同内容只保留一条（避免重复弹幕污染关键词统计）
    unique_texts = list(dict.fromkeys(texts))
    dedup_count = len(texts) - len(unique_texts)
    if dedup_count > 0:
        print(f"  ⚙️ 去重：{len(texts)} → {len(unique_texts)} 条（去除 {dedup_count} 条重复）")
    texts = unique_texts
    
    print(f"\n🔬 开始分析 {len(texts)} 条内容...")
    
    # 1. 关键词
    keywords = extract_keywords(texts, top_n=20)
    
    # 2. 情绪分布
    sentiment = batch_sentiment(texts)
    
    # 3. 代表性评论
    representatives = extract_representative_comments(texts, n=3)
    
    # 4. 平台分布
    platform_dist = Counter(d.get("platform", "unknown") for d in all_data)
    
    # 5. 内容类型分布
    type_dist = Counter(d.get("type", "unknown") for d in all_data)
    
    return {
        "keyword": keyword,
        "total_count": len(texts),
        "platform_distribution": dict(platform_dist),
        "type_distribution": dict(type_dist),
        "top_keywords": keywords,
        "sentiment": sentiment,
        "representative_comments": representatives,
    }
