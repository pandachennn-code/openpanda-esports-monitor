# 🎮 openpanda-esports-monitor

> 电竞赛事舆情采集分析 Skill — 输入关键词，自动爬取 B站 + 微博 + 虎扑，分析用户情绪和热议词，输出运营报告。

[![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## ✨ 功能特性

- **三平台采集**：B站（弹幕+评论）、微博（热搜+内容）、虎扑（帖子+楼层）
- **双模式支持**：模式A 免登录（基础版） / 模式B 带 Cookie（完整版）
- **NLP 分析**：高频词提取（jieba）、情绪打分（SnowNLP）、电竞词典修正
- **自动去重**：过滤重复弹幕，保证关键词统计真实性
- **运营报告**：Markdown 格式，含情绪分布、高频词、代表性声音、运营洞察

---

## 🚀 快速开始

### 安装依赖

```bash
pip install requests jieba snownlp -i https://mirrors.aliyun.com/pypi/simple/
```

### 运行

```bash
# 模式A：免登录（基础版）
python3 main.py "英雄联盟赛事"
python3 main.py "LPL 2026"
python3 main.py "英雄联盟手游"

# 模式B：带登录态（完整版）
python3 main.py "英雄联盟赛事" \
  --bili-cookie "SESSDATA=xxx;bili_jct=xxx" \
  --weibo-cookie "SUB=xxx"
```

---

## 📁 项目结构

```
esports-monitor/
├── SKILL.md          # Skill 使用说明
├── README.md         # 本文件
├── main.py           # 主入口
├── crawlers/
│   ├── bilibili.py   # B站采集（弹幕+评论，支持近30天过滤）
│   ├── weibo.py      # 微博采集（热搜榜+搜索内容）
│   └── hupu.py       # 虎扑采集（帖子+楼层）
├── analyzer/
│   ├── sentiment.py  # NLP分析（词频+情绪+去重）
│   └── report.py     # 报告生成
└── output/           # 报告输出目录（.gitignore 排除）
```

---

## 📊 报告示例

```
# 📊 「英雄联盟赛事」电竞舆情分析报告

> 生成时间：2026-03-31 10:00  |  数据总量：8292 条  |  😐 整体氛围偏中性

## 💬 情绪分析
正向  39.8% ████████░░░░░░░░░░░░
中性  32.3% ██████░░░░░░░░░░░░░░
负向  27.8% █████░░░░░░░░░░░░░░░

综合情绪指数：0.55

## 🔥 高频词 TOP20
G2(285) bin(202) 安妮(196) 打野(187) 赵信(179)...

## 🎯 运营洞察
- ✅ 用户整体情绪积极，适合趁热打铁做内容扩散
- 🏷️ 核心讨论词：G2、bin、安妮，内容创作可围绕这些词切入
```

---

## 🔑 模式B：如何获取 Cookie

**B站 Cookie：**
1. 电脑浏览器登录 bilibili.com
2. F12 → Application → Cookies → bilibili.com
3. 复制 `SESSDATA` 和 `bili_jct` 的值
4. 格式：`SESSDATA=xxx;bili_jct=xxx`

**微博 Cookie：**
1. 电脑浏览器登录 weibo.com
2. F12 → Application → Cookies → weibo.com
3. 复制 `SUB` 字段的值
4. 格式：`SUB=xxx`

---

## ⚙️ 参数说明

| 参数 | 说明 | 默认值 |
|------|------|--------|
| keyword | 搜索关键词（必填） | - |
| --bili-cookie | B站Cookie | 空 |
| --weibo-cookie | 微博Cookie | 空 |
| --max-videos | B站最多采集视频数 | 5 |
| --no-hupu | 跳过虎扑采集 | false |
| --output | 报告输出路径 | 自动生成 |

---

## ⚠️ 已知限制

- **微博**：反爬较严，免登录模式下搜索内容较少，建议提供 Cookie
- **虎扑**：部分网络环境下 DNS 解析可能失败
- **B站**：自动优先近30天内视频，但历史赛事弹幕量更大
- **情绪分析**：基于 SnowNLP + 电竞词典，准确率约 70-75%，弹幕类短文本有误判

---

## 📄 License

MIT © pandachennn-code
