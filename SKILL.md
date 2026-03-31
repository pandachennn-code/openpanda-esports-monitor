# esports-monitor — 电竞舆情采集分析 Skill

> 输入一个游戏/赛事关键词，自动爬取 B站 + 微博 + 虎扑，分析用户情绪和热议词，输出运营报告。

## 快速使用

```bash
# 模式A：免登录（基础版）
python3 main.py "英雄联盟赛事"
python3 main.py "LPL 2026"
python3 main.py "英雄联盟手游赛事"

# 模式B：带登录态（完整版）
python3 main.py "英雄联盟赛事" \
  --bili-cookie "SESSDATA=xxx;bili_jct=xxx" \
  --weibo-cookie "SUB=xxx"
```

## 参数说明

| 参数 | 说明 | 默认值 |
|------|------|--------|
| keyword | 搜索关键词（必填） | - |
| --bili-cookie | B站Cookie（提升评论数量） | 空 |
| --weibo-cookie | 微博Cookie（获取完整微博） | 空 |
| --max-videos | B站最多采集视频数 | 5 |
| --no-hupu | 跳过虎扑采集 | false |
| --output | 报告输出路径 | 自动生成 |

## 如何获取 Cookie（模式B）

**B站：**
1. 电脑浏览器登录 bilibili.com
2. F12 → Application → Cookies → bilibili.com
3. 复制 `SESSDATA` 和 `bili_jct` 的值
4. 格式：`SESSDATA=xxx;bili_jct=xxx`

**微博：**
1. 电脑浏览器登录 weibo.com
2. F12 → Application → Cookies → weibo.com
3. 复制 `SUB` 字段的值
4. 格式：`SUB=xxx`

## 输出说明

报告保存在 `output/` 目录，格式为 Markdown，包含：
- 📡 三平台数据来源汇总
- 💬 情绪分析（正向/中性/负向占比）
- 🔥 高频词 TOP20（已去重、去停用词）
- 💬 各情绪代表性声音
- 📈 相关微博热搜
- 🎯 运营洞察建议

## 文件结构

```
esports-monitor/
├── SKILL.md          # 本文件
├── main.py           # 主入口
├── crawlers/
│   ├── bilibili.py   # B站采集（弹幕+评论）
│   ├── weibo.py      # 微博采集（热搜+内容）
│   └── hupu.py       # 虎扑采集（帖子+楼层）
├── analyzer/
│   ├── sentiment.py  # NLP分析（词频+情绪）
│   └── report.py     # 报告生成
└── output/           # 输出报告目录
```

## 已知限制

- **微博内容**：反爬较严，免登录模式下微博搜索内容较少，建议提供Cookie
- **虎扑**：部分域名需要网络环境支持
- **B站时效性**：自动优先近30天内视频，但热门历史赛事视频弹幕量更大
- **情绪分析**：基于 SnowNLP + 电竞词典，准确率约70-75%，弹幕类短文本有误判
