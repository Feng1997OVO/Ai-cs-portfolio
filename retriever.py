# -*- coding: utf-8 -*-
"""v6 意图路由：按意图给知识块，不做关键词检索。

和 v5 的区别：
  v5  关键词命中 → 决定给哪些块（覆盖率 50%，13/26 无命中）
  v6  意图分类   → 决定给哪些块（映射固定，覆盖率 100%）
"""
import os

CHUNK_DIR = "kb_chunks"

# 意图 → 需要的知识块（顺序 = 拼接顺序）
INTENT_KB = {
    "理赔可行性": ["产品", "通用_二责任免除"],
    "责任免除":   ["通用_二责任免除", "产品"],
    "既往症":     ["产品", "通用_二责任免除"],
    "健康告知":   ["产品", "通用_三健康告知"],
    "费用口径":   ["产品"],
    "材料清单":   ["产品","通用_四材料清单"],
    "进度查询":   ["通用_五时效口径"],
    "拒赔原因":   ["通用_六固定动作"],
    "转人工":     [],
    "投诉":       [],
    "非本线业务":  [],
    "无效沟通":   [],
}

# 卡片名 → 产品块
PRODUCT_MAP = [
    ("门诊险", "产品1"),
    ("住院险", "产品2"),
    ("宽享保", "产品3"),
]

# 意图没匹配上时，给这三块兜底
FALLBACK = ["通用_二责任免除", "通用_五时效口径", "通用_六固定动作"]


def load_chunks():
    chunks = {}
    for fn in os.listdir(CHUNK_DIR):
        if fn.endswith(".md"):
            with open(os.path.join(CHUNK_DIR, fn), encoding="utf-8") as f:
                chunks[fn[:-3]] = f.read()
    return chunks


def product_chunk(card, chunks):
    """按卡片名锁定产品块，不做检索。"""
    for kw, key in PRODUCT_MAP:
        if kw in (card or ""):
            return chunks.get(key, "")
    return ""


def build_kb(intent, card, chunks):
    """按意图给块。返回 (拼接文本, 块名列表)。"""
    keys = INTENT_KB.get(intent)
    if keys is None:                 # 意图不在表里 → 兜底
        keys = FALLBACK

    parts, used = [], []
    for k in keys:
        if k == "产品":
            p = product_chunk(card, chunks)
            if p:
                parts.append(p)
                used.append("产品块")
        else:
            if k in chunks:
                parts.append(chunks[k])
                used.append(k.replace("通用_", ""))

    return "\n\n---\n\n".join(parts), used