# -*- coding: utf-8 -*-
"""最小检索：产品块按卡片锁定，通用块按关键词命中。"""
import os

CHUNK_DIR = "kb_chunks"

# 业务词表（比中文分词可控，而且能解释「命中了什么」）
KEYWORDS = [
    "免赔额", "起付", "赔付比例", "限额", "保额", "等待期",
    "医院", "公立", "私立", "民营", "社保", "结算", "医保",
    "门诊", "住院", "急诊", "特需", "VIP",
    "既往症", "责任免除", "健康告知", "结节", "高血压", "糖尿病",
    "材料", "发票", "病历", "出院", "时效", "工作日",
    "转人工", "退保", "变更", "受益人", "运费险", "食安保",
    "特定疾病", "质子重离子", "特药", "互联网药品", "补牙", "牙齿",
    "怀孕", "生育", "体检", "美容",
]

# 卡片名 → 产品块
PRODUCT_MAP = [
    ("门诊险", "产品1"),
    ("住院险", "产品2"),
    ("宽享保", "产品3"),
]

# 没命中关键词时，至少给这两块
FALLBACK = ["通用_六固定动作"]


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


def retrieve(question, chunks, top_k=2):
    """从通用块里检索 top_k。返回 (内容列表, 命中词)。"""
    hits = [w for w in KEYWORDS if w in question]

    if not hits:
        return [chunks.get(k, "") for k in FALLBACK if k in chunks], []

    scored = []
    for k, v in chunks.items():
        if not k.startswith("通用_"):
            continue
        s = sum(1 for w in hits if w in v)
        if s:
            scored.append((s, k, v))

    scored.sort(key=lambda x: -x[0])
    picked = [v for _, _, v in scored[:top_k]]
    return picked, hits


def build_kb(question, card, chunks, top_k=2):
    """产品块 + 检索到的通用块。返回 (拼接文本, 命中词, 块数)。"""
    parts = []
    p = product_chunk(card, chunks)
    if p:
        parts.append(p)

    g, hits = retrieve(question, chunks, top_k)
    parts.extend(g)

    return "\n\n---\n\n".join(parts), hits, len(parts)