"""第二轮测试：知识库全量注入 + 26 条用例。

用法：
    python run_round2.py

需要同目录有三个文件：
    knowledge.md        知识库（可随时改，不用改代码）
    cases_round1.json   26 条用例
    chatbot.py          主 prompt
"""

import json
import os
import time
from datetime import datetime

import requests
from dotenv import load_dotenv

try:
    from chatbot import build_system_prompt as _b
    BASE_PROMPT = _b()
except ImportError:
    from chatbot import SYSTEM_PROMPT as BASE_PROMPT

load_dotenv()
URL = "https://api.deepseek.com/v1/chat/completions"
API_KEY = os.getenv("DEEPSEEK_API_KEY")

TODAY = "2026-12-05"
CASES = "cases_round1.json"
KNOWLEDGE = "knowledge.md"
OUT = "results_round2.md"


def load_knowledge():
    with open(KNOWLEDGE, "r", encoding="utf-8") as f:
        return f.read()


def build_system(case, kb):
    """主 prompt + 知识库 + 本条保单上下文"""
    parts = [
        BASE_PROMPT,
        "",
        "【今天的日期：" + TODAY + "】",
        "",
        "================= 知识库 =================",
        kb,
        "==========================================",
        "",
        "【本会话已选保单：" + (case.get("card") or "未选") + "】",
        "【保单起始时间：" + (case.get("start") or "未知") + "】",
    ]
    return "\n".join(parts)


def ask(case, kb):
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    data = {
        "model": "deepseek-chat",
        "messages": [
            {"role": "system", "content": build_system(case, kb)},
            {"role": "user", "content": case["question"]},
        ],
        "temperature": 0.1,
    }
    resp = requests.post(URL, headers=headers, json=data, timeout=90)
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def main():
    kb = load_knowledge()
    with open(CASES, "r", encoding="utf-8") as f:
        cases = json.load(f)

    print("知识库字数：", len(kb), "｜用例：", len(cases), "条")

    lines = [
        "# 第二轮测试（知识库全量注入）　" + datetime.now().strftime("%Y-%m-%d %H:%M"),
        "",
        "共 " + str(len(cases)) + " 条　|　今天 = " + TODAY + "　|　知识库 " + str(len(kb)) + " 字",
        "",
    ]

    for i, c in enumerate(cases, 1):
        print(f"[{i}/{len(cases)}] #{c['id']} {c['intent']}")
        try:
            ans = ask(c, kb)
        except Exception as e:
            ans = "[调用失败] " + str(e)

        lines += [
            "## #" + str(c["id"]) + "　" + str(c["intent"]) + "　（" + str(c["product"]) + "）",
            "",
            "**问**：" + c["question"].replace("\n", " "),
            "",
            "**应含**：" + (c.get("expect_in") or "—").replace("\n", " "),
            "",
            "**不应含**：" + (c.get("expect_not") or "—").replace("\n", " "),
            "",
            "**答**：",
            "",
            ans,
            "",
            "---",
            "",
        ]
        time.sleep(1)

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("\n已保存：", OUT)


if __name__ == "__main__":
    main()
