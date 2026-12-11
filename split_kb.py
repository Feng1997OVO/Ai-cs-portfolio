# -*- coding: utf-8 -*-
"""把 knowledge.md 切成检索用的块。"""
import os
import re

SRC = "knowledge.md"
OUT = "kb_chunks"

os.makedirs(OUT, exist_ok=True)

with open(SRC, encoding="utf-8") as f:
    text = f.read()

blocks = {}

# --- 产品块：### 1. 看病保·门诊险 ---
for m in re.finditer(r"^### (\d+)\. (.+?)$\n(.*?)(?=^### |^## |\Z)", text, re.S | re.M):
    num, title, body = m.group(1), m.group(2).strip(), m.group(3).strip()
    body = re.sub(r"^-{3,}$", "", body, flags=re.M).strip()
    if not body:
        continue
    blocks[f"产品{num}"] = f"# {title}\n{body}"

# --- 通用块：## 二、责任免除 ---
for m in re.finditer(r"^## ([^#\n]+)$\n(.*?)(?=^## |\Z)", text, re.S | re.M):
    title, body = m.group(1).strip(), m.group(2).strip()
    if title.startswith("一、"):          # 产品参数整段，已经在产品块里了
        continue
    body = re.sub(r"^-{3,}$", "", body, flags=re.M).strip()
    if not body:
        continue
    key = "通用_" + re.sub(r"[^\w\u4e00-\u9fa5]", "", title)[:8]
    blocks[key] = f"# {title}\n{body}"

for k, v in blocks.items():
    with open(os.path.join(OUT, k + ".md"), "w", encoding="utf-8") as f:
        f.write(v)

print(f"切出 {len(blocks)} 块：")
for k, v in blocks.items():
    print(f"  {k}.md  ({len(v)} 字)  {v.splitlines()[0]}")