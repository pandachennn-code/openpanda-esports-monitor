#!/usr/bin/env python3
"""
报告生成模块
优化：
  - 动态洞察生成（基于词频+情绪+热搜联动分析）
  - 内容类型情绪分层展示（弹幕 vs 评论 vs 帖子）
  - 同时输出 JSON 结构化数据（方便下游接入）
"""
import json
import os
from datetime import datetime


def sentiment_bar(pct: float, width: int = 20) -> str:
    filled = int(pct / 100 * width)
    return "█" * filled + "░" * (width - filled)


def _generate_dynamic_insights(analysis: dict, raw_data: dict) -> list:
    """
    动态洞察生成 —— 基于实际数据组合出有价值的洞察，而非硬编码规则。
    输出：[(emoji, insight_text), ...]
    """
    insights = []
    keyword = analysis.get("keyword", "")
    sentiment = analysis.get("sentiment", {})
    keywords = analysis.get("top_keywords", [])
    type_sentiment = analysis.get("type_sentiment", {})
    weibo_data = raw_data.get("weibo", {})
    hot = weibo_data.get("hot_search")

    pos_pct = sentiment.get("正向率", 0)
    neg_pct = sentiment.get("负向率", 0)
    avg_score = sentiment.get("平均情绪", 0.5)
    top_words = [w for w, _ in keywords[:5]] if keywords else []

    # ── 1. 情绪基调洞察 ─────────────────────────────────
    if pos_pct >= 65:
        insights.append(("✅", f"用户情绪强烈正向（{pos_pct}%），是内容扩散的黄金窗口期"))
    elif pos_pct >= 50:
        insights.append(("📈", f"情绪偏正向（{pos_pct}%），话题有向上动能，可加大内容投放"))
    elif neg_pct >= 45:
        insights.append(("⚠️", f"负面情绪占比高达 {neg_pct}%，需优先排查用户核心痛点，避免持续发酵"))
    elif neg_pct >= 30:
        insights.append(("🔍", f"负面情绪（{neg_pct}%）值得关注，建议分析负向代表性声音中的高频投诉点"))

    # ── 2. 弹幕 vs 评论 情绪差异洞察 ─────────────────────
    danmaku_sent = type_sentiment.get("danmaku", {})
    comment_sent = type_sentiment.get("comment", {})
    if danmaku_sent and comment_sent:
        d_pos = danmaku_sent.get("正向", 0)
        d_total = sum(danmaku_sent.values()) or 1
        c_pos = comment_sent.get("正向", 0)
        c_total = sum(comment_sent.values()) or 1
        d_pos_pct = round(d_pos / d_total * 100, 1)
        c_pos_pct = round(c_pos / c_total * 100, 1)
        gap = abs(d_pos_pct - c_pos_pct)
        if gap >= 15:
            if d_pos_pct > c_pos_pct:
                insights.append(("🎯", f"弹幕正向率({d_pos_pct}%)远高于评论({c_pos_pct}%)——即时观看体验好，但深度思考后评价下滑，赛事内容易爽但耐看性不足"))
            else:
                insights.append(("💬", f"评论正向率({c_pos_pct}%)高于弹幕({d_pos_pct}%)——理性讨论比即时情绪更正向，内容有深度，适合做深度解析类内容"))

    # ── 3. 热词洞察 ──────────────────────────────────────
    if top_words:
        # 检查是否有竞品词
        competitors = {"王者", "王者荣耀", "moba", "端游"}
        comp_hits = [w for w in top_words if any(c in w for c in competitors)]
        if comp_hits:
            insights.append(("🆚", f"高频词中出现竞品关联词「{'、'.join(comp_hits)}」，说明用户存在横向比较心智，可在内容中主动建立差异化认知"))

        # 检查是否有皮肤/消费词
        consume_words = {"皮肤", "抽", "活动", "优惠", "购买", "联名"}
        consume_hits = [w for w in top_words if any(c in w for c in consume_words)]
        if consume_hits:
            insights.append(("💰", f"高频词「{'、'.join(consume_hits)}」显示用户对消费内容关注度高，是转化运营的优质切入口"))

        # 检查是否有情绪性梗词
        meme_words = {"牛马", "打工", "摸鱼", "下班", "班味"}
        meme_hits = [w for w in keywords[:10] for m in meme_words if m in w[0]]
        if meme_hits:
            insights.append(("😄", f"打工人情绪梗词高频出现，职场化内容策略有明显共鸣，建议延续相关主题"))

        # 核心词内容建议
        insights.append(("🏷️", f"当前核心讨论词：{'、'.join(top_words[:3])}——内容创作优先围绕这些词切入，与用户对话语境对齐"))

    # ── 4. 热搜洞察 ──────────────────────────────────────
    if hot:
        insights.append(("🔥", f"已登上微博热搜第 {hot['rank']} 位（热度值 {hot.get('hot_value','')}），传播窗口期内建议配合热搜词加大内容投放"))
    else:
        if pos_pct >= 55 and top_words:
            insights.append(("📌", f"话题正向且有讨论度，但暂未登热搜——建议以「{'、'.join(top_words[:2])}」为话题词联合 KOL 冲榜"))
        else:
            insights.append(("📌", f"当前未登微博热搜，话题传播以垂直圈层为主，适合做精准运营而非大众扩散"))

    # ── 5. 数据量洞察 ────────────────────────────────────
    total = analysis.get("total_count", 0)
    raw = analysis.get("raw_count", total)
    dedup = analysis.get("dedup_removed", 0)
    if raw > 0 and dedup / raw > 0.3:
        insights.append(("🔄", f"数据去重率达 {dedup/raw*100:.0f}%，说明存在大量重复弹幕/刷屏，真实讨论人群基数比原始数据显示的更小"))

    return insights


def generate_report(analysis: dict, raw_data: dict,
                    output_json_path: str = None) -> str:
    """生成 Markdown 格式报告，并可选输出 JSON 结构化数据"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    keyword = analysis.get("keyword", "")
    total = analysis.get("total_count", 0)
    sentiment = analysis.get("sentiment", {})
    keywords = analysis.get("top_keywords", [])
    reps = analysis.get("representative_comments", {})
    type_sentiment = analysis.get("type_sentiment", {})

    bilibili_data = raw_data.get("bilibili", {})
    weibo_data = raw_data.get("weibo", {})
    hupu_data = raw_data.get("hupu", {})

    pos_pct = sentiment.get("正向率", 0)
    neu_pct = sentiment.get("中性率", 0)
    neg_pct = sentiment.get("负向率", 0)
    avg_score = sentiment.get("平均情绪", 0.5)
    hot = weibo_data.get("hot_search")

    if avg_score >= 0.65:
        overall_mood = "😊 整体氛围积极正向"
    elif avg_score >= 0.5:
        overall_mood = "😐 整体氛围偏中性，略有正向"
    elif avg_score >= 0.4:
        overall_mood = "😕 整体氛围中性偏负面"
    else:
        overall_mood = "😤 整体氛围负面情绪较多"

    lines = []
    lines.append(f"# 📊 「{keyword}」电竞舆情分析报告")
    lines.append(f"\n> 生成时间：{now}  |  数据总量：{total} 条  |  {overall_mood}")
    lines.append("")

    # ── 数据来源 ────────────────────────────────────────
    lines.append("## 📡 数据来源")
    lines.append("")
    b_videos = len(bilibili_data.get("videos", []))
    b_comments = len(bilibili_data.get("comments", []))
    b_danmaku = len(bilibili_data.get("danmaku", []))
    w_posts = len(weibo_data.get("posts", []))
    w_comments = len(weibo_data.get("comments", []))
    hot_str = f"热搜第{hot['rank']}位" if hot else "未上热搜"
    h_posts = len(hupu_data.get("posts", []))
    h_replies = len(hupu_data.get("replies", []))

    lines.append("| 平台 | 数据量 | 说明 |")
    lines.append("|------|--------|------|")
    lines.append(f"| 🎬 B站 | {b_comments + b_danmaku} 条 | {b_videos}个视频，{b_comments}条评论 + {b_danmaku}条弹幕 |")
    lines.append(f"| 🔥 微博 | {w_posts + w_comments} 条 | {hot_str}，{w_posts}条微博 |")
    lines.append(f"| 🐯 虎扑 | {h_replies} 条 | {h_posts}个帖子，{h_replies}条楼层 |")

    dedup = analysis.get("dedup_removed", 0)
    if dedup > 0:
        lines.append(f"\n> ⚙️ 语义去重后有效数据：{total} 条（去除重复 {dedup} 条）")
    lines.append("")

    # ── 情绪分析 ────────────────────────────────────────
    lines.append("## 💬 情绪分析")
    lines.append("")
    lines.append("| 情绪类型 | 占比 | 数量 |")
    lines.append("|---------|------|------|")
    lines.append(f"| 😊 正向  | {pos_pct}% | {sentiment.get('正向', 0)} 条 |")
    lines.append(f"| 😐 中性  | {neu_pct}% | {sentiment.get('中性', 0)} 条 |")
    lines.append(f"| 😤 负向  | {neg_pct}% | {sentiment.get('负向', 0)} 条 |")
    lines.append("")
    lines.append("```")
    lines.append(f"正向 {pos_pct:5.1f}% {sentiment_bar(pos_pct)}")
    lines.append(f"中性 {neu_pct:5.1f}% {sentiment_bar(neu_pct)}")
    lines.append(f"负向 {neg_pct:5.1f}% {sentiment_bar(neg_pct)}")
    lines.append("```")
    lines.append(f"\n> 综合情绪指数：**{avg_score:.2f}**（0=极负向，1=极正向，0.5=中性）")
    lines.append("")

    # 各内容类型情绪分层
    if type_sentiment:
        lines.append("**各内容类型情绪分层：**")
        lines.append("")
        type_labels = {"danmaku": "🎬 弹幕", "comment": "💬 评论",
                       "reply": "🐯 帖子", "post": "🔥 微博"}
        for ctype, counts in type_sentiment.items():
            total_t = sum(counts.values())
            if total_t == 0:
                continue
            label = type_labels.get(ctype, ctype)
            p = round(counts.get("正向", 0) / total_t * 100, 1)
            n = round(counts.get("负向", 0) / total_t * 100, 1)
            lines.append(f"- {label}（共{total_t}条）：正向 {p}% / 负向 {n}%")
        lines.append("")

    # ── 高频词 ──────────────────────────────────────────
    lines.append("## 🔥 高频词 TOP20（TF-IDF 加权）")
    lines.append("")
    if keywords:
        kw_display = [f"`{word}({count})`" for word, count in keywords[:20]]
        lines.append("  ".join(kw_display))
    lines.append("")

    # ── 代表性声音 ──────────────────────────────────────
    lines.append("## 💬 代表性声音")
    lines.append("")
    for label, emoji, key in [("正向", "😊", "正向代表"), ("负向", "😤", "负向代表"), ("中性", "😐", "热议话题")]:
        items = reps.get(key, [])
        if items:
            lines.append(f"**{emoji} {label}声音**")
            for t in items[:3]:
                lines.append(f"> {t[:120]}")
            lines.append("")

    # ── 微博相关热搜 ────────────────────────────────────
    if weibo_data.get("hot_list_top10"):
        kw_parts = [keyword, keyword[:2], keyword[:3]]
        esports_kw = ["英雄联盟", "lol", "lpl", "s赛", "edg", "blg", "jdg",
                      "t1", "faker", "手游", "野核", "赛事", "电竞", "决赛"]
        related = [item for item in weibo_data["hot_list_top10"]
                   if any(k.lower() in item["keyword"].lower() for k in kw_parts + esports_kw)]
        if related:
            lines.append("## 📈 微博相关热搜")
            lines.append("")
            for i, item in enumerate(related[:5], 1):
                lines.append(f"🔴 **{i}.** {item['keyword']}  `{item.get('hot_value','')}`")
            lines.append("")
        else:
            lines.append("## 📈 微博热搜")
            lines.append(f"\n> 当前热搜中暂无「{keyword}」相关话题，电竞话题热度较低或未到赛事节点。\n")

    # ── 动态运营洞察 ────────────────────────────────────
    lines.append("## 🎯 运营洞察")
    lines.append("")
    insights = _generate_dynamic_insights(analysis, raw_data)
    for emoji, text in insights:
        lines.append(f"- {emoji} {text}")
    lines.append("")

    lines.append("---")
    lines.append(f"*本报告由 esports-monitor Skill 自动生成 · {now}*")

    report_md = "\n".join(lines)

    # ── 可选：输出 JSON 结构化数据 ─────────────────────
    if output_json_path:
        json_data = {
            "generated_at": now,
            "keyword": keyword,
            "total_count": total,
            "sentiment": {
                "positive_pct": pos_pct,
                "neutral_pct": neu_pct,
                "negative_pct": neg_pct,
                "avg_score": avg_score,
                "by_type": type_sentiment,
            },
            "top_keywords": [{"word": w, "count": c} for w, c in keywords[:20]],
            "hot_search": hot,
            "insights": [{"emoji": e, "text": t} for e, t in insights],
            "platform_counts": {
                "bilibili": b_comments + b_danmaku,
                "weibo": w_posts + w_comments,
                "hupu": h_replies,
            },
        }
        try:
            with open(output_json_path, "w", encoding="utf-8") as f:
                json.dump(json_data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"  [JSON输出失败] {e}")

    return report_md
