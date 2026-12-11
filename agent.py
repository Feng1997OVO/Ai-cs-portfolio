"""agent.py —— 把四块拼成一条链路。

用户输入
  → extract.py 抽意图 + 槽位
  → 代码路由（关键词守卫 → 无效 / 转人工 / 正常回答）+ 熔断
  → 注入知识库 + 保单上下文
  → 模型生成回答

用法：
    python agent.py                 交互模式
    python agent.py --test          跑 26 条用例，输出 results_agent.md

依赖同目录：extract.py / knowledge.md / chatbot.py（取主 prompt）/ cases_round1.json
"""
import re
import json
import os
import sys
import time
from datetime import datetime

import requests
from dotenv import load_dotenv

from extract import extract                     # 意图 + 槽位
from retriever import load_chunks, build_kb

try:
    from chatbot import build_system_prompt as _b
    BASE_PROMPT = _b()
except ImportError:
    from chatbot import SYSTEM_PROMPT as BASE_PROMPT

load_dotenv()
URL = "https://api.deepseek.com/v1/chat/completions"
API_KEY = os.getenv("DEEPSEEK_API_KEY")

USE_RAG = True          # False = 走原来的全量注入
_KB_CHUNKS = None
_LAST_KB_NOTE = ""

KNOWLEDGE = "knowledge.md"
CASES = "cases_round1.json"
OUT = "results_agent_v8_材料清单按产品裁剪.md"

# ---------------------------------------------------------------- 固定话术
REPLY_INVALID = "[送心]请问您想咨询哪一份保险的问题呢？\n请点击【选择保单】按钮，选择您要咨询的保单。"

REPLY_TRANSFER = "好的，这边为您转接人工专员，请稍候。"

TRANSFER_HINT = re.compile(r"转接|转专员|转人工|人工客服|为您转")

# ---------------------------------------------------------------- 路由规则
# 这些意图不调大模型，直接转人工
ROUTE_TRANSFER = {"转人工", "投诉","非本线业务"}

# 这些意图不调大模型，直接发标准话术
ROUTE_INVALID = {"无效沟通"}

# 关键词守卫：命中就强制转人工，优先级高于意图
GUARD_TRANSFER = [
    "变更", "退保", "受益人", "投保人", "被保人",
    "过户", "改信息", "修改信息",
    "运费险", "快递", "食安", "放心借", "贷款",
]

# 各意图该重点看知识库的哪一段
INTENT_HINT = {
    "理赔可行性": "重点用【产品参数】的责任范围 / 等待期 / 医院范围，按「生效 → 等待期 → 医院 → 责任」逐层判断。",
    "责任免除": "重点用【责任免除】段。命中即直接答「不在保，无法理赔」，不判断等待期与既往症。",
    "既往症": "重点用【产品参数】的既往症政策 + 严重既往症 A–E 类清单。",
    "健康告知": "重点用【健康告知】段。先查「可正常投保」清单，再查「禁止清单」。",
    "费用口径": "重点用【产品参数】的免赔额、赔付比例、限额、共享关系。注意分段与口径。",
    "材料清单": "重点用【材料清单】段。按场景直接下发，**不要追问**。",
    "拒赔原因": "本地没有案件系统，查不到具体拒赔原因 → 说明查不到，并转专员核实。",
    "进度查询": "重点用【时效口径】段，给四段式。具体案件进度本地查不到 → 转专员。",
    "转人工": "直接转接。",
    "投诉": "先安抚一句，再转人工。",
    "无效沟通": "直接发标准话术。",
}


def load_knowledge():
    with open(KNOWLEDGE, "r", encoding="utf-8") as f:
        return f.read()


def route(intent, question=""):
    """代码决定动作，不交给模型判断。

    顺序：关键词守卫 → 无效 → 转人工 → 正常回答。
    守卫放最前，是为了兜住「意图分错但明显该转人工」的情况。
    """
    q = question or ""
    if any(k in q for k in GUARD_TRANSFER):
        return "transfer"
    if intent in ROUTE_INVALID:
        return "invalid"
    if intent in ROUTE_TRANSFER:
        return "transfer"
    return "answer"
def post_check(reply, action):
    """生成后校验：说了要转，就必须真转。"""
    if action == "answer" and TRANSFER_HINT.search(reply):
        return "transfer", reply
    return action, reply


def build_system(intent, question, card, start, today, kb):
    global _KB_CHUNKS, _LAST_KB_NOTE

    if USE_RAG:
        if _KB_CHUNKS is None:
            _KB_CHUNKS = load_chunks()
        kb, used = build_kb(intent, card, _KB_CHUNKS)
        kb_note = f"【按意图注入 {len(used)} 块 / {len(kb)} 字；{intent} → {'、'.join(used) or '无'}】"
    else:
        kb_note = f"【全量注入 {len(kb)} 字】"

    _LAST_KB_NOTE = kb_note

    parts = [
        BASE_PROMPT,
        "",
        "【今天的日期：" + today + "】",
        "【本会话已选保单：" + (card or "未选") + "】",
        "【保单起始时间：" + (start or "未知") + "】",
        "",
        kb_note,
        "================= 知识库 =================",
        kb,
        "==========================================",
        "",
        "【本轮意图：" + intent + "】",
        INTENT_HINT.get(intent, ""),
    ]
    return "\n".join(parts)


def generate(intent, question, card, start, today, kb):
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    data = {
        "model": "deepseek-chat",
        "messages": [
            {"role": "system", "content": build_system(intent, question, card, start, today, kb)},
            {"role": "user", "content": question},
        ],
        "temperature": 0.1,
    }
    resp = requests.post(URL, headers=headers, json=data, timeout=90)
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def respond(question, card=None, start=None, today=None, kb=None, state=None):
    """一条完整链路：抽意图 → 路由 → 熔断 → 生成。返回 dict。"""
    kb = kb or load_knowledge()
    today = today or datetime.now().strftime("%Y-%m-%d")
    state = state if state is not None else {"invalid_streak": 0}

    # 1. 抽意图
    info = extract(question)
    intent = info.get("intent", "其他")

    # 2. 代码路由
    action = route(intent, question)

    # 3. 熔断：连续两次判无效，说明判定本身错了 → 转人工
    if action == "invalid":
        state["invalid_streak"] += 1
        if state["invalid_streak"] >= 2:
            state["invalid_streak"] = 0
            return {"intent": intent, "action": "transfer",
                    "reply": REPLY_TRANSFER, "fallback": "invalid_streak"}
    else:
        state["invalid_streak"] = 0

    # 4. 按动作产出
    if action == "invalid":
        return {"intent": intent, "action": action, "reply": REPLY_INVALID}
    if action == "transfer":
        return {"intent": intent, "action": action, "reply": REPLY_TRANSFER}

    reply = generate(intent, question, card, start, today, kb)
    action, reply = post_check(reply, action)
    return {"intent": intent, "action": action, "reply": reply}


# ---------------------------------------------------------------- 交互模式
def chat_loop():
    kb = load_knowledge()
    today = datetime.now().strftime("%Y-%m-%d")
    state = {"invalid_streak": 0}

    print("=" * 56)
    print("  保险理赔客服 Agent · 交互模式")
    print("  输入 Q 退出")
    print("=" * 56)
    card = input("已选保单（留空=未选）：").strip() or None
    start = input("保单起始时间（YYYY-MM-DD，留空=未知）：").strip() or None
    print("-" * 56)

    while True:
        q = input("客户：").strip()
        if q.upper() == "Q":
            break
        if not q:
            continue
        start_t = time.time()
        try:
            r = respond(q, card, start, today, kb, state)
        except Exception as e:
            print(" [异常]", e)
            continue
        cost = time.time() - start_t
        note = "（熔断）" if r.get("fallback") else ""
        print(f"[意图 {r['intent']} ｜ 动作 {r['action']}{note} ｜ {cost:.1f}s]")
        print("客服：", r["reply"])
        print("-" * 56)


# ---------------------------------------------------------------- 批量测试
def run_tests():
    kb = load_knowledge()
    today = "2026-12-05"
    with open(CASES, "r", encoding="utf-8") as f:
        cases = json.load(f)

    lines = [
        "# 链路测试（agent.py）　" + datetime.now().strftime("%Y-%m-%d %H:%M"),
        "",
        f"共 {len(cases)} 条　|　今天 = {today}",
        "",
    ]
    ok = 0
    for i, c in enumerate(cases, 1):
        print(f"[{i}/{len(cases)}] #{c['id']} {c['intent']}")
        try:
            # 每条用例独立会话，避免熔断状态互相污染
            r = respond(c["question"], c.get("card"), c.get("start"), today, kb,
                        {"invalid_streak": 0})
        except Exception as e:
            r = {"intent": "-", "action": "error", "reply": "[调用失败] " + str(e)}

        flag = "OK " if r["intent"] == c["intent"] else "XX "
        if r["intent"] == c["intent"]:
            ok += 1

        lines += [
            f"## #{c['id']}　{flag}期望 {c['intent']}　实际 {r['intent']}　动作 {r['action']}",
            "",
            f"**注入**：{_LAST_KB_NOTE}",
            "**问**：" + c["question"].replace("\n", " "),
            "",
            "**应含**：" + (c.get("expect_in") or "—").replace("\n", " "),
            "",
            "**不应含**：" + (c.get("expect_not") or "—").replace("\n", " "),
            "",
            "**答**：",
            "",
            r["reply"],
            "",
            "---",
            "",
        ]
        time.sleep(1)

    lines.insert(4, f"意图准确：{ok}/{len(cases)} = {ok / len(cases) * 100:.0f}%\n")
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"\n意图准确：{ok}/{len(cases)}")
    print("已保存：", OUT)


if __name__ == "__main__":
    if "--test" in sys.argv:
        run_tests()
    else:
        chat_loop()
