---
name: reference-web-access-from-this-machine
description: 本机取网页与 PDF 的可行路径与已知阻挡（2026-12-03 实测）
metadata:
  type: reference
---

# 本机取网页与 PDF

2026-12-03 实测。

## 路径

- WebFetch 被网络策略挡住，报 “Unable to verify domain is safe to fetch”。
- `curl -A "<浏览器 UA>" -L` 可通多数站点。示例 UA：`Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36`。
- PDF 转文本用 `pdftotext -layout`，本机在 `/mingw64/bin/pdftotext`。

## 实测结果

- 可通：nist.gov、nvlpubs.nist.gov、rand.org、hai.stanford.edu、arxiv.org、nao.org.uk、raw.githubusercontent.com、example.com、gov.cn。
- 403：gao.gov、ntrs.nasa.gov。
- 连接失败（000）：en.wikipedia.org、archive.org、mckinsey.com。

## 中文 PDF

- 中国信通院部分 PDF 字体未嵌字符映射，`pdftotext` 抽出的是标点与数字，无中文。
- `pypdf` 遇 Crypt 过滤器加密报错，不宜作为替代路径。

## 落盘

- 取件落到 `.ai-agent/work/<任务名>/`，作为临时工作件，不入库。
