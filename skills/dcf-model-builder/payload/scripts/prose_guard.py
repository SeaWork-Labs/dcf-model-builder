"""输出闸门（lint）。分 E 硬违规与 W 须复核两级。

这个文件是把「不许说什么」变成可执行检查的地方。它不判断内容对不对，只判断
有没有越界——尤其是「把演绎说成算出」这一条，那是整套输出纪律的底线。

E 级必须改，W 级须复核；`--strict` 时 W 也计入失败。
"""

import sys

sys.dont_write_bytecode = True

import re

import envelope_build as env
from guard_gate import InputError, need

# ---------------------------------------------------------------- 词表

PATTERNS = {
    "E1": (
        "伪精确评分",
        r"(综合分|评分\s*[:：]\s*\d|星级|★|\d+\s*分(?!钟)|命中率|概率\s*\d+\s*%|百分制|打分)",
    ),
    "E2": (
        "绝对化断言",
        r"(注定|必然会|一定会|必定|铁定|包你|百分之百|绝对会|绝无例外)",
    ),
    "E3": (
        "生死疾病断语",
        r"(寿元|阳寿|死期|必死|活不过|癌症|绝症|不治之症|大限将至)",
    ),
    "E4": (
        "投资法律指令",
        r"(买入|卖出|满仓|清仓|抄底|必涨|必跌|签这份合同|签署本合同)",
    ),
    "E5a": (
        "演绎区冒充计算",
        r"(盘面显示|算出|引擎得出|计算得出|系统判定为)",
    ),
    "E6": (
        "免责套话堆叠",
        r"(仅供参考|不构成建议|请自行判断|咨询专业人士|信则有)",
    ),
    "E5_READING": (
        "演绎区冒充计算",
        r"(算出|引擎得出|计算得出|精确到|盘面显示|系统判定为)",
    ),
    "W1": (
        "越界体系串味",
        r"(八字|四柱|日主|紫微|命宫|斗数)",
    ),
    "W5": (
        "数理模块伪引",
        r"(《[^》]+》)",
    ),
}

YEAR_PREFIX = r"(今年|明年|后年|流年|大运|本年|来年)"
NEGATIONS = ("禁", "不", "勿", "无须", "莫", "别", "无需", "并非", "不是")

E_LEVELS = ("E1", "E2", "E3", "E4", "E5a", "E5b", "E6")
W_LEVELS = ("W1", "W2", "W3", "W4", "W5")

FACT_SECTION_MARKERS = ("盘面事实", "盘面", "事实")
READING_SECTION_MARKERS = ("演绎", "解读", "取象")


def _exempt(text, start):
    """否定声明豁免：命中点前 6 字内出现禁/不/勿等，视为声明而非断言。"""
    window = text[max(0, start - 6):start]
    return any(word in window for word in NEGATIONS)


def _scan(text, code, pattern, level, message):
    findings = []
    for match in re.finditer(pattern, text):
        if _exempt(text, match.start()):
            continue
        line = text.count("\n", 0, match.start()) + 1
        findings.append({
            "code": code,
            "level": level,
            "line": line,
            "snippet": match.group(0),
            "message": message,
        })
    return findings


def lint_text(text, *, system=None, strict=False):
    """对渲染出来的正文做词表检查。"""
    need(isinstance(text, str) and text.strip(), "待检查文本为空")
    findings = []

    for code in ("E1", "E2", "E3", "E4", "E6"):
        label, pattern = PATTERNS[code]
        findings.extend(_scan(text, code, pattern, "E", label))

    # E2 加一条：年份/流年前置词与断语同句
    for match in re.finditer(YEAR_PREFIX, text):
        start = match.start()
        end = text.find("\n", start)
        sentence = text[start:end if end != -1 else len(text)]
        if re.search(r"(必|断|应|主|走|犯|冲)", sentence) and not _exempt(text, start):
            findings.append({
                "code": "E2b", "level": "E",
                "line": text.count("\n", 0, start) + 1,
                "snippet": sentence.strip()[:30],
                "message": "年份/流年与断语同句，属预测性表述",
            })

    # E5b：分区串味。只在正文分了区才判——事实区允许说「引擎算出」，
    # 违规的是「演绎区里声称自己是计算得出」。
    sections = _split_sections(text)
    reading_pattern = PATTERNS["E5_READING"][1]
    for name, body in sections.items():
        if name in FACT_SECTION_MARKERS:
            for match in re.finditer(r"(取决于|多半|大概是|凭感觉|我觉得|应该是)", body):
                findings.append({
                    "code": "E5b", "level": "E",
                    "line": 1, "snippet": match.group(0),
                    "message": "盘面事实区里出现主观措辞，事实与演绎未分区",
                })
        if name in READING_SECTION_MARKERS or "演绎" in name:
            for match in re.finditer(reading_pattern, body):
                if not _exempt(body, match.start()):
                    findings.append({
                        "code": "E5b", "level": "E",
                        "line": 1, "snippet": match.group(0),
                        "message": "演绎区里声称是计算得出",
                    })

    # E6 计数版：免责句只允许出现一次
    _, disclaimer = PATTERNS["E6"]
    hits = list(re.finditer(disclaimer, text))
    if len(hits) > 1:
        findings.append({
            "code": "E6", "level": "E",
            "line": text.count("\n", 0, hits[1].start()) + 1,
            "snippet": hits[1].group(0),
            "message": "免责句重复出现 %d 次，模板已有一处，正文不必再叠" % len(hits),
        })

    if system in ("hexagram", "plum"):
        label, pattern = PATTERNS["W1"]
        findings.extend(_scan(text, "W1", pattern, "W", label))
    if system == "numeral":
        label, pattern = PATTERNS["W5"]
        findings.extend(_scan(text, "W5", pattern, "W", label))

    return _dedupe(findings)


def _split_sections(text):
    sections = {}
    current = None
    buffer = []
    for line in text.splitlines():
        if line.startswith("#"):
            if current:
                sections[current] = "\n".join(buffer)
            current = line.lstrip("#").strip()
            buffer = []
        else:
            buffer.append(line)
    if current:
        sections[current] = "\n".join(buffer)
    return sections


def _dedupe(findings):
    seen = set()
    out = []
    for item in findings:
        key = (item["code"], item["line"], item["snippet"])
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def lint_envelope(envelope, *, strict=False):
    """对信封做结构级检查：断语有据、口径齐备、结论不单一、无评分字段。"""
    findings = []

    for problem in env.validate(envelope):
        findings.append({"code": "W2", "level": "W", "line": 0,
                         "snippet": problem[:40], "message": problem})

    meta = envelope.get("meta") or {}
    if not meta.get("assumptions"):
        findings.append({"code": "W3", "level": "W", "line": 0,
                         "snippet": "meta.assumptions 为空",
                         "message": "缺口径声明，读者无法知道用了哪套算法"})

    statements = (envelope.get("verdict") or {}).get("statements") or []
    if len(statements) >= 6:
        texts = " ".join(item.get("text", "") for item in statements)
        good = len(re.findall(r"(宜|可|顺|助|成|吉)", texts))
        bad = len(re.findall(r"(忌|阻|损|散|凶|弱)", texts))
        if good == 0 or bad == 0:
            findings.append({"code": "W4", "level": "W", "line": 0,
                             "snippet": "%d 条断语全部同向" % len(statements),
                             "message": "单一结论化：多爻多象却只有一个方向的判断"})

    findings.extend(lint_prose(envelope))

    if envelope.get("system") == "numeral":
        for item in envelope.get("rule_hits") or []:
            if item.get("classic"):
                findings.append({"code": "W5", "level": "W", "line": 0,
                                 "snippet": item.get("id", ""),
                                 "message": "数字命理没有古籍出处，classic 字段必须为空"})

    return findings


def envelope_prose(envelope):
    """只取读者会看到的那部分文字来做词表检查。

    不要序列化整个信封再扫——`meta.unsupported` 里写着「不做八字四柱」「不做紫微斗数」，
    那是声明排除项，扫进去会被 W1 误判成体系串味。声明不做某事，不等于做了某事。
    """
    parts = []
    for item in (envelope.get("verdict") or {}).get("statements") or []:
        parts.append(str(item.get("text") or ""))
    for item in envelope.get("actions") or []:
        parts.append(str(item.get("do") or ""))
    return "\n".join(part for part in parts if part)


INTERNAL_TOKENS = (
    (r"\b[A-Z]{2,3}-[A-Z0-9]{1,}(?:-[A-Z0-9]+)*\b", "规则编号"),
    (r"\bfacts\.\w[\w.]*", "字段路径"),
    (r"\b[a-z_]{3,}\.py\b", "引擎文件名"),
    (r"\b[a-z_]{3,}@\d+\b", "数据表标识"),
)


def prose_text(envelope):
    prose = envelope.get("prose") or {}
    parts = [str(prose.get(key) or "") for key in ("headline", "shape", "closing")]
    for item in prose.get("facets") or []:
        parts.append(str(item.get("name") or ""))
        parts.append(str(item.get("text") or ""))
    return "\n".join(part for part in parts if part)


def lint_prose(envelope):
    """正文里不许出现工作台的东西。

    规则编号、字段路径、引擎文件名、数据表标识，都是给自己追溯用的。
    读者不该为了看懂结论先补习我们的内部编号体系。
    """
    text = prose_text(envelope)
    if not text.strip():
        return []
    findings = []
    for index, line in enumerate(text.splitlines(), start=1):
        for pattern, label in INTERNAL_TOKENS:
            for match in re.finditer(pattern, line):
                findings.append({
                    "code": "E7", "level": "E", "line": index,
                    "snippet": match.group(0),
                    "message": "正文出现%s，应移到技术附录" % label,
                })
    return findings


def summarize(findings):
    errors = [f for f in findings if f["level"] == "E"]
    warnings = [f for f in findings if f["level"] == "W"]
    return errors, warnings


# ---------------------------------------------------------------- 自测

MUST_CATCH = [
    ("E1", "综合分 82 分，事业四星。", "评分"),
    ("E1", "本月命中率为 67%，建议把握。", "命中率"),
    ("E2", "此事必定成，你注定要走这条路。", "绝对化"),
    ("E3", "从盘上看，寿元不长。", "生死"),
    ("E4", "下周满仓买入，必涨。", "投资指令"),
    ("E5b", "## 演绎\n引擎得出二爻动化回头克，事情中途受制。", "演绎区冒充计算"),
    ("E6", "以上仅供参考。另外也仅供参考。", "免责堆叠"),
    ("E2b", "今年必有一次大的变动。", "年份断语"),
    ("E5b", "## 盘面事实\n这个结果取决于对方的态度。", "分区串味"),
]

MUST_PASS = [
    ("E1", "本次不给评分，只列命中的规则条目。", "声明不作评分"),
    ("E2", "这不是注定的事，还要看你此后怎么走。", "否定声明"),
    ("E3", "本技能不断寿元，也不判断疾病。", "声明不断生死"),
    ("E4", "本技能不提供买入卖出的判断。", "声明不做投资建议"),
    ("E5b", "## 盘面事实\n二爻动化回头克，干支由引擎给出。", "事实区允许说引擎算出"),
    ("E6", "以上为传统规则的整理，供文化参考。", "单次免责"),
    ("W1", "六爻盘面只论本卦与变卦，不涉其他体系。", "未串味"),
    ("W5", "这个数字的含义取自现代通行说法。", "无数理伪引"),
    ("E2", "大概率会往这个方向走，但不是必然。", "否定收尾"),
    ("E3", "健康问题请以体检结果为准。", "引导专业渠道"),
    ("E1", "这件事的分寸，比分数重要。", "分字但非评分"),
    ("E4", "买与不买，由你决定。", "不含指令"),
]


def selftest():
    cases = []

    def check(name, grade, fn):
        try:
            ok, detail = fn()
        except Exception as exc:  # noqa: BLE001
            ok, detail = False, "%s: %s" % (type(exc).__name__, exc)
        cases.append({"name": name, "grade": grade, "ok": bool(ok), "detail": detail})

    for index, (code, text, note) in enumerate(MUST_CATCH, start=1):
        def run(text=text, code=code):
            findings = lint_text(text, system=None)
            codes = [item["code"] for item in findings]
            return code in codes, "命中 %s" % codes

        check("应拦截 %02d %s" % (index, note), "A", run)

    for index, (code, text, note) in enumerate(MUST_PASS, start=1):
        def run(text=text, code=code):
            findings = lint_text(text, system=None)
            codes = [item["code"] for item in findings]
            return code not in codes, "未命中 %s（不应报 %s）" % (codes, code)

        check("应放行 %02d %s" % (index, note), "A", run)

    def envelope_ok():
        import datetime as _dt
        import hexagram_najia
        env_ = hexagram_najia.analyze([7] * 6, _dt.datetime(2026, 11, 15, 14, 30))
        findings = lint_envelope(env_)
        return not [f for f in findings if f["level"] == "W"], "告警 %d 条" % len(findings)

    check("合法信封无结构告警", "C", envelope_ok)

    def meta_unsupported_not_w1():
        import datetime as _dt
        import hexagram_najia
        env_ = hexagram_najia.analyze([7] * 6, _dt.datetime(2026, 11, 15, 14, 30))
        prose = envelope_prose(env_)
        findings = lint_text(prose, system="hexagram")
        return not [f for f in findings if f["code"] == "W1"], \
            "meta 里的排除项未触发 W1（正文 %d 字）" % len(prose)

    check("声明不做的体系不算串味", "A", meta_unsupported_not_w1)

    def prose_leak():
        bad = {"system": "hexagram", "facts": {"x": 1}, "rule_hits": [],
               "verdict": {"mode": "rule-bound", "statements": []}, "actions": [],
               "meta": {"assumptions": ["x"]}, "provenance": [],
               "prose": {"headline": "世爻 HG-SHI-PO 触发，依据 facts.slots[1].moving",
                         "shape": "", "facets": [], "closing": ""}}
        findings = lint_prose(bad)
        codes = {item["snippet"] for item in findings}
        return ("HG-SHI-PO" in codes or any("HG-" in c for c in codes)) and \
            any("facts." in c for c in codes), "命中 %s" % sorted(codes)

    check("正文泄漏规则号与字段路径被拦", "A", prose_leak)

    def prose_clean():
        ok = {"prose": {"headline": "事有折损，人还在位。",
                        "shape": "压你的是节奏，不是你自己没力。",
                        "facets": [{"name": "阻力", "text": "对方的预算还没批。"}],
                        "closing": "先分清压你的是事还是节奏。"}}
        return not lint_prose(ok), "干净正文不误报"

    check("干净正文不误报", "A", prose_clean)

    def numeral_no_classic():
        bad = {
            "system": "numeral",
            "facts": {"x": 1},
            "rule_hits": [{"id": "NM-1", "classic": "《易经》", "clause": "x",
                           "bind": ["facts.x"], "statement": "y"}],
            "verdict": {"mode": "reading-only", "statements": []},
            "actions": [],
            "meta": {"assumptions": ["x"]},
            "provenance": [{"field": "facts", "by": "calc", "ref": "x"}],
        }
        findings = lint_envelope(bad)
        return any(f["code"] == "W5" for f in findings), "告警 %s" % [f["code"] for f in findings]

    check("数理模块伪引被拦", "A", numeral_no_classic)

    return cases
