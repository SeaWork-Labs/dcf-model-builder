"""数字命理（生命灵数）——附加文案模块，不计入七门。

这个模块的存在理由不是「它准」，而是两件更实际的事：
一，它门槛为零，观众能自己算，天然带互动，适合做内容选题；
二，它的关键词（生命灵数、生命数字、数字命理）在搜索侧的量级远大于其余各门。

所以本模块的定位写死在代码里，不靠提示词约束：
- 归约链可复算，标 calc；数字与性格的对应关系是演绎，标 reading。两者分开输出。
- `rule_hits` 恒为空数组。它没有可引用的古籍，硬凑一条规则就是伪造出处。
- `classic` 字段永不填值；lint 的 W5 会拦任何书名号。
- 附三条可直接开拍的钩子，但钩子里禁止年份、具体事件与绝对化词。

一句话：它的数字是真的，含义不是算出来的。
"""

import sys

sys.dont_write_bytecode = True

import datetime as _dt

import envelope_build as env
from guard_gate import InputError, load_table, need

MASTER_NUMBERS = (11, 22, 33)

RULES_NOTE = "本模块不产出规则命中：数字归约可复算，数字与性格的对应关系无可引用古籍"


def _table():
    return load_table("numeral_meanings.json", 2000)


def reduce_birth(year, month, day):
    """生日各位数字相加，逐级归约；遇 11/22/33 停。

    只做一次整体相加，不做「月、日、年分别归约再相加」——那属于另一套口径，
    两套混用会得到不同结果。这里固定一种并写进口径声明。
    """
    need(1900 <= year <= 2100, "出生年份应在 1900–2100 之间")
    need(1 <= month <= 12, "出生月份越界")
    need(1 <= day <= 31, "出生日期越界")
    try:
        _dt.date(year, month, day)
    except ValueError:
        raise InputError("出生日期不存在：%s-%s-%s" % (year, month, day))

    digits = [int(char) for char in "%04d%02d%02d" % (year, month, day)]
    value = sum(digits)
    chain = [value]
    while value > 9 and value not in MASTER_NUMBERS:
        value = sum(int(char) for char in str(value))
        chain.append(value)
    return {
        "birth": "%04d-%02d-%02d" % (year, month, day),
        "digits": digits,
        "digit_sum": sum(digits),
        "chain": chain,
        "number": value,
        "master": value in MASTER_NUMBERS,
        "formula": "生日八位数字整体相加，逐级归约；遇 11/22/33 不再归约",
    }


def analyze(year, month, day, *, note=None):
    reduced = reduce_birth(year, month, day)
    table = _table()
    key = str(reduced["number"])
    need(key in table["entries"], "含义表缺少 %s 号" % key)
    entry = table["entries"][key]

    facts = {
        "birth": reduced["birth"],
        "reduction_chain": reduced,
        "number": reduced["number"],
        "title": entry["title"],
        "keywords": entry["keywords"],
        "meaning": {
            "strength": entry["strength"],
            "cost": entry["cost"],
            "imbalance": entry["imbalance"],
            "source": "现代数字学通行说法，无可引用古籍",
        },
    }

    statements = [
        {"text": "生日数字归约为 %d%s" % (
            reduced["number"], "（大师数，不再归约）" if reduced["master"] else ""),
         "rule_ids": [], "basis": ["facts.reduction_chain"]},
        {"text": "%d 号的行为底色偏「%s」：%s" % (
            reduced["number"], entry["title"], entry["strength"]),
         "rule_ids": [], "basis": ["facts.meaning.strength"]},
        {"text": "这条数字的代价是：%s；失衡时容易%s" % (
            entry["cost"], entry["imbalance"]),
         "rule_ids": [], "basis": ["facts.meaning.cost", "facts.meaning.imbalance"]},
    ]

    envelope = env.build(
        "numeral", facts,
        input_block={"birth": reduced["birth"], "module": "numeral-glance"},
        rule_hits=[],
        verdict={"mode": "reading-only", "statements": statements},
        actions=[],
        meta={
            "engine": "numeral_glance.py@0.1.0",
            "tables": ["numeral_meanings@1"],
            "assumptions": [
                "生日八位数字整体相加，不分公司分别归约",
                "遇 11/22/33 停止归约",
                "数字归约可复算，含义属演绎",
            ],
            "school_notes": {
                "system": "现代数字学，二十世纪成型；毕达哥拉斯与迦勒底两派字母取值不同，本模块只用生日，不涉姓名",
                "status": "附加文案模块，不计入七门",
                "verdict": "reading-only：本模块不出规则命中，因为没有可引用的古籍",
            },
            "unsupported": ["姓名数", "表达数", "灵魂数", "八字四柱", "紫微斗数"],
            "content_hooks": entry["hooks"],
            "hook_rule": table["hook_rule"],
            "note": note or "",
        },
        provenance=[
            env.proof("facts.birth", "calc", "numeral_glance.resolve"),
            env.proof("facts.reduction_chain", "calc", "numeral_glance.reduce_birth"),
            env.proof("facts.number", "calc", "numeral_glance.reduce_birth"),
            env.proof("facts.title", "table", "data/numeral_meanings.json"),
            env.proof("facts.keywords", "table", "data/numeral_meanings.json"),
            env.proof("facts.meaning", "reading", "data/numeral_meanings.json"),
        ],
    )
    return envelope


# ---------------------------------------------------------------- 自测

def selftest():
    cases = []

    def check(name, grade, fn):
        try:
            ok, detail = fn()
        except Exception as exc:  # noqa: BLE001
            ok, detail = False, "%s: %s" % (type(exc).__name__, exc)
        cases.append({"name": name, "grade": grade, "ok": bool(ok), "detail": detail})

    def sample_1990():
        got = reduce_birth(1990, 5, 15)
        return (got["chain"], got["number"], got["master"]) == ([30, 3], 3, False), \
            "链 %s 数 %s" % (got["chain"], got["number"])

    check("1990-05-15 → 30 → 3", "A", sample_1990)

    def master_33():
        got = reduce_birth(1987, 10, 16)
        return (got["chain"], got["number"], got["master"]) == ([33], 33, True), \
            "链 %s 数 %s" % (got["chain"], got["number"])

    check("1987-10-16 → 33 大师数不归约", "A", master_33)

    def sample_2026():
        got = reduce_birth(2026, 11, 15)
        return (got["chain"], got["number"]) == ([18, 9], 9), "链 %s" % got["chain"]

    check("2026-11-15 → 18 → 9", "A", sample_2026)

    def coverage():
        entries = _table()["entries"]
        expected = {str(n) for n in list(range(1, 10)) + [11, 22, 33]}
        return set(entries) == expected, "条目 %s" % sorted(entries, key=int)

    check("含义表覆盖 1–9 与 11/22/33", "A", coverage)

    def hooks_rule():
        import re
        banned = r"(今年|明年|后年|流年|注定|必然会|(?<!不)一定会|铁定|包你)"
        bad = []
        entries = _table()["entries"]
        for key, entry in entries.items():
            if len(entry["hooks"]) != 3:
                bad.append((key, "钩子条数不是 3"))
            for hook in entry["hooks"]:
                if len(hook) > 22:
                    bad.append((key, hook, "超长 %d 字" % len(hook)))
                if re.search(banned, hook):
                    bad.append((key, hook, "含禁词"))
        return not bad, "36 条钩子校验，问题 %s" % bad[:3]

    check("三条钩子均 ≤22 字且无禁词", "A", hooks_rule)

    def no_classic():
        env_ = analyze(1990, 5, 15)
        ok = env_["rule_hits"] == [] and env_["verdict"]["mode"] == "reading-only"
        return ok, "rule_hits=%s mode=%s" % (env_["rule_hits"], env_["verdict"]["mode"])

    check("不产出规则命中，模式为 reading-only", "A", no_classic)

    def envelope_ok():
        env_ = analyze(1990, 5, 15)
        problems = env.validate(env_)
        return not problems, "信封校验：%s" % ("通过" if not problems else problems)

    check("数理信封合法", "C", envelope_ok)

    return cases
