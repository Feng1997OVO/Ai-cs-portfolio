"""第一轮测试：把 26 条真实用例跑一遍，输出可对照的报告。

用法：
    python run_round1.py

依赖：cases_round1.json 放同目录；chatbot.py 里要有主 prompt。
"""

import json
import time
from datetime import datetime

import requests
from dotenv import load_dotenv
import os

# ---- 主 prompt：兼容两种写法 ----
try:
    from chatbot import build_system_prompt as _b
    BASE_PROMPT = _b()
except ImportError:
    from chatbot import SYSTEM_PROMPT as BASE_PROMPT

load_dotenv()
URL = "https://api.deepseek.com/v1/chat/completions"
API_KEY = os.getenv("DEEPSEEK_API_KEY")

TODAY = "2026-12-05"      # 统一按 12-05 处理；问题里写了对话日期的以问题为准
CASES_FILE = "cases_round1.json"


def build_system(case):
    """在主 prompt 后面拼上「已选保单 / 起始时间 / 今天」"""
    extra = [
        "",
        "【已选保单：" + (case.get("card") or "未选") + "】",
        "【保单起始时间：" + (case.get("start") or "未知") + "】",
        "【今天：" + TODAY + "】",
    ]
    return BASE_PROMPT + "\n".join(extra)


def ask(case):
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    data = {
        "model": "deepseek-chat",
        "messages": [
            {"role": "system", "content": build_system(case)},
            {"role": "user", "content": case["question"]},
        ],
        "temperature": 0.1,
    }
    resp = requests.post(URL, headers=headers, json=data, timeout=60)
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def main():
    with open(CASES_FILE, "r", encoding="utf-8") as f:
        cases = json.load(f)

    lines = [
        "# 第一轮测试　" + datetime.now().strftime("%Y-%m-%d %H:%M"),
        "",
        "共 " + str(len(cases)) + " 条　|　统一今天 = " + TODAY,
        "",
    ]

    for i, c in enumerate(cases, 1):
        print(f"[{i}/{len(cases)}] #{c['id']} {c['intent']}")
        try:
            ans = ask(c)
        except Exception as e:
            ans = "[调用失败] " + str(e)

        lines += [
            "## #" + str(c["id"]) + "　" + str(c["intent"]) + "　（" + str(c["product"]) + "）",
            "",
            "**卡片**：" + str(c.get("card") or "—") + "　**起始**：" + str(c.get("start") or "—"),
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

    path = "results_round1.md"
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("\n已保存：", path)


if __name__ == "__main__":
    main()
