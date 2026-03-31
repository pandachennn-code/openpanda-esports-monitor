#!/usr/bin/env python3
"""报告生成模块"""
from datetime import datetime


def sentiment_bar(pct: float, width: int = 20) -> str:
    filled = int(pct / 100 * width)
    return "█" * filled + "░" * (width - filled)


def generate_report(analysis: dict, raw_data: dict) -> str:
    """生成 Markdown 格式的舆情分析报告"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    keyword = analysis.get("keyword", "")
    total = analysis.get("total_count", 0)
    sentiment = analysis.get("sentiment", {})
    keywords = analysis.get("top_keywords", [])
    reps = analysis.get("representative_comments", {})
    platform_dist = analysis.get("platform_distribution", {})
    
    # 平台数据汇总
    bilibili_data = raw_data.get("bilibili", {})
    weibo_data = raw_data.get("weibo", {})
    hupu_data = raw_data.get("hupu", {})
    
    pos_pct = sentiment.get("正向率", 0)
    neu_pct = sentiment.get("中性率", 0)
    neg_pct = sentiment.get("负向率", 0)
    avg_score = sentiment.get("平均情绪", 0.5)
    
    # 情绪判断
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
    
    # 平台数据来源
    lines.append("## 📡 数据来源")
    lines.append("")
    
    # B站
    b_videos = len(bilibili_data.get("videos", []))
    b_comments = len(bilibili_data.get("comments", []))
    b_danmaku = len(bilibili_data.get("danmaku", []))
    lines.append(f"| 平台 | 数据量 | 说明 |")
    lines.append(f"|------|--------|------|")
    lines.append(f"| 🎬 B站 | {b_comments + b_danmaku} 条 | {b_videos}个视频，{b_comments}条评论 + {b_danmaku}条弹幕 |")
    
    # 微博
    w_posts = len(weibo_data.get("posts", []))
    w_comments = len(weibo_data.get("comments", []))
    hot = weibo_data.get("hot_search")
    hot_str = f"热搜第{hot['rank']}位" if hot else "未上热搜"
    lines.append(f"| 🔥 微博 | {w_posts + w_comments} 条 | {hot_str}，{w_posts}条微博 |")
    
    # 虎扑
    h_posts = len(hupu_data.get("posts", []))
    h_replies = len(hupu_data.get("replies", []))
    lines.append(f"| 🐯 虎扑 | {h_replies} 条 | {h_posts}个帖子，{h_replies}条楼层 |")
    lines.append("")
    
    # 情绪分析
    lines.append("## 💬 情绪分析")
    lines.append("")
    lines.append(f"| 情绪类型 | 占比 | 数量 |")
    lines.append(f"|---------|------|------|")
    lines.append(f"| 😊 正向  | {pos_pct}% | {sentiment.get('正向', 0)} 条 |")
    lines.append(f"| 😐 中性  | {neu_pct}% | {sentiment.get('中性', 0)} 条 |")
    lines.append(f"| 😤 负向  | {neg_pct}% | {sentiment.get('负向', 0)} 条 |")
    lines.append("")
    lines.append(f"```")
    lines.append(f"正向 {pos_pct:5.1f}% {sentiment_bar(pos_pct)}")
    lines.append(f"中性 {neu_pct:5.1f}% {sentiment_bar(neu_pct)}")
    lines.append(f"负向 {neg_pct:5.1f}% {sentiment_bar(neg_pct)}")
    lines.append(f"```")
    lines.append(f"\n> 综合情绪指数：**{avg_score:.2f}**（0=极负向，1=极正向，0.5=中性）")
    lines.append("")
    
    # 高频词
    lines.append("## 🔥 高频词 TOP20")
    lines.append("")
    if keywords:
        kw_display = []
        for i, (word, count) in enumerate(keywords[:20]):
            kw_display.append(f"`{word}({count})`")
        lines.append("  ".join(kw_display))
    lines.append("")
    
    # 代表性声音
    lines.append("## 💬 代表性声音")
    lines.append("")
    
    pos_list = reps.get("正向代表", [])
    neg_list = reps.get("负向代表", [])
    neu_list = reps.get("中性代表", [])
    
    if pos_list:
        lines.append("**😊 正向声音**")
        for t in pos_list[:3]:
            lines.append(f"> {t[:100]}")
        lines.append("")
    
    if neg_list:
        lines.append("**😤 负向声音**")
        for t in neg_list[:3]:
            lines.append(f"> {t[:100]}")
        lines.append("")
    
    if neu_list:
        lines.append("**😐 热议话题**")
        for t in neu_list[:3]:
            lines.append(f"> {t[:100]}")
        lines.append("")
    
    # 微博热搜（只显示跟关键词相关的）
    if weibo_data.get("hot_list_top10"):
        # 筛选与关键词相关的热搜
        kw_parts = [keyword, keyword[:2], keyword[:3]]
        # 电竞通用词
        esports_kw = ["英雄联盟", "lol", "lpl", "s赛", "s14", "edg", "blg", "jdg",
                      "t1", "faker", "手游", "野核", "赛事", "电竞", "决赛", "总决赛"]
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
    
    # 运营洞察
    lines.append("## 🎯 运营洞察")
    lines.append("")
    
    # 自动生成洞察
    insights = []
    
    if pos_pct >= 60:
        insights.append(f"✅ 用户整体情绪积极，「{keyword}」话题正向传播势头良好，适合趁热打铁做内容扩散")
    elif neg_pct >= 40:
        insights.append(f"⚠️ 负面情绪占比较高({neg_pct}%)，需关注用户核心不满点，及时回应")
    else:
        insights.append(f"📊 用户情绪中性偏正，话题讨论度尚可但热度有限，可通过话题运营提升互动")
    
    if hot:
        insights.append(f"🔥 已登上微博热搜第 {hot['rank']} 位，传播窗口期内建议加大内容投放")
    else:
        insights.append(f"📌 暂未登上微博热搜，可借助 KOL 联动或热点话题尝试冲上热搜")
    
    if keywords:
        top3 = [w for w, _ in keywords[:3]]
        insights.append(f"🏷️ 当前核心讨论词：{'、'.join(top3)}，内容创作可围绕这些词切入")
    
    for insight in insights:
        lines.append(f"- {insight}")
    
    lines.append("")
    lines.append("---")
    lines.append(f"*本报告由 esports-monitor Skill 自动生成 · {now}*")
    
    return "\n".join(lines)
