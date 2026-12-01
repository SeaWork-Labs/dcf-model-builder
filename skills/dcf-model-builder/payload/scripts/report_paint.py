"""报告渲染：单模板 + 主题注入。

不做十份独立样例。一个 templates/report_shell.html，九个体系各一段渲染函数，
只保留命中体系的内容块，主题从 templates/palette.json 注入。

分区是物理的：盘面事实区只放 by=calc|table 的内容，演绎区只放 by=reading|random，
两区不共容器。这样「把演绎说成算出」在版面上就无处藏身。
"""

import sys

sys.dont_write_bytecode = True

import html
import json
import os

import envelope_build as env
from guard_gate import TPL_DIR, InputError, need, resolve_out

TITLE_MAP = {
    "hexagram": ("六爻纳甲", "HEXAGRAM · NAJIA"),
    "plum": ("梅花易数", "PLUM BLOSSOM"),
    "luoshu": ("九宫飞星", "FLYING STARS"),
    "almanac": ("择吉黄历", "ALMANAC"),
    "qimen": ("时家奇门", "QI MEN · TURNING PLATE"),
    "tarot": ("塔罗", "TAROT SPREAD"),
    "sky": ("西方星盘", "NATAL WHEEL"),
    "numeral": ("生命灵数", "NUMEROLOGY · GLANCE"),
}

LAYOUT9 = ((4, 9, 2), (3, 5, 7), (8, 1, 6))

_SLOT_NAMES = ("初爻", "二爻", "三爻", "四爻", "五爻", "上爻")


def _esc(value):
    return html.escape(str(value if value is not None else ""), quote=True)


def _load_palette():
    path = os.path.join(TPL_DIR, "palette.json")
    need(os.path.isfile(path), "色板缺失：templates/palette.json")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _human_time(stamp):
    """把 2026-11-15T16:48:12+08:00 变成 2026年11月15日 16:48。"""
    text = str(stamp or "")
    core_part = text.split("+")[0].replace("T", " ")
    parts = core_part.split(" ")
    if len(parts) != 2:
        return text
    date_bits = parts[0].split("-")
    time_bits = parts[1].split(":")
    if len(date_bits) != 3 or len(time_bits) < 2:
        return text
    return "%s年%s月%s日 %s:%s" % (date_bits[0], int(date_bits[1]), int(date_bits[2]),
                                   time_bits[0], time_bits[1])


def _tokens_css(theme):
    keys = ("bg", "paper", "ink", "ink_soft", "accent", "accent2",
            "line", "good", "warn", "bad", "seal", "shadow")
    body = ";".join("--%s:%s" % (key.replace("_", "-"), theme[key]) for key in keys
                    if key in theme)
    return ":root{%s}" % body


def _table(headers, rows, *, cls=""):
    head = "".join("<th%s>%s</th>" % (' class="num"' if item.startswith("#") else "", _esc(item.lstrip("#")))
                   for item in headers)
    body = []
    for row in rows:
        if isinstance(row, dict):
            tr_cls = row.get("cls", "")
            cells = row["cells"]
        else:
            tr_cls, cells = "", row
        tds = "".join(
            "<td%s>%s</td>" % (' class="num"' if str(cell).startswith("^") else "",
                               _esc(str(cell).lstrip("^")))
            for cell in cells)
        body.append('<tr class="%s">%s</tr>' % (tr_cls, tds))
    return '<table class="%s"><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (
        cls, head, "".join(body))


def _facts(pairs):
    cells = "".join('<div class="fact"><div class="k">%s</div><div class="v">%s</div></div>'
                    % (_esc(k), _esc(v)) for k, v in pairs)
    return '<div class="panel"><div class="fact-grid">%s</div></div>' % cells


def _section(title, en, body):
    return "<section><h2>%s<span class=\"en\">%s</span></h2>%s</section>" % (
        _esc(title), _esc(en), body)


# ---------------------------------------------------------------- 各体系盘面

def _hexagram(facts):
    hex_row = facts["hexagram"]
    calendar = facts["calendar"]
    pillars = calendar["pillars"]
    out = [_facts([
        ("卦", hex_row["name"]),
        ("宫", "%s宫·%s" % (hex_row["palace"], hex_row["generation"])),
        ("四柱", "%s %s %s %s" % (pillars["year"], pillars["month"], pillars["day"], pillars["hour"])),
        ("月建", calendar["jie_branch"]),
        ("旬空", "、".join(calendar["xun"]["void"])),
        ("月破", calendar["month_break_branch"]),
    ])]

    rows = []
    for item in reversed(facts["slots"]):
        change = item["change"]
        change_text = ""
        if change:
            change_text = "→ %s %s %s" % (change["stem_branch"], change["kin"], change["moving_to"])
        rows.append({
            "cls": "moving" if item["moving"] else "",
            "cells": [item["slot_name"], item["beast"], item["stem_branch"],
                      item["kin"], item.get("role") or "",
                      ("%s%s%s" % (item["month_state"],
                                   " 空" if item["void"] else "",
                                   " 破" if item["month_break"] else "")) + change_text],
        })
    out.append('<div class="panel">%s</div>' % _table(
        ["爻位", "六神", "干支", "六亲", "世应", "旺衰 / 动变"], rows))

    if facts.get("changed_hexagram"):
        out.append('<div class="panel"><p class="small">变卦：%s（%s上%s下）　用神：%s%s</p></div>' % (
            _esc(facts["changed_hexagram"]["name"]), _esc(facts["changed_hexagram"]["upper"]),
            _esc(facts["changed_hexagram"]["lower"]),
            _esc(facts["use_target"]["kind"]),
            "（用神多现，取%s）" % _SLOT_NAMES[facts["use_target"]["primary"] - 1]
            if facts["use_target"]["multi"] and facts["use_target"]["primary"] else ""))
    return "".join(out)


def _plum(facts):
    ti = facts["ti_yong"]
    out = [_facts([
        ("本卦", facts["origin_hex"]["name"]),
        ("互卦", facts["mutual_hex"]["name"]),
        ("变卦", facts["changed_hex"]["name"]),
        ("动爻", "%d 爻" % facts["moving_line"]),
        ("体", "%s（%s）" % (ti["ti"], ti["ti_element"])),
        ("用", "%s（%s）" % (ti["yong"], ti["yong_element"])),
        ("体用", ti["relation"]),
        ("月令", "%s月 体%s 用%s" % (facts["season"]["jie_branch"],
                                    facts["season"]["ti_state"], facts["season"]["yong_state"])),
    ])]
    out.append('<div class="panel"><p class="small">%s</p></div>' % _esc(facts["seed_data"]["formula"]))
    return "".join(out)


def _grid9(rows, *, mode):
    cells = []
    for line in LAYOUT9:
        for palace in line:
            row = rows[str(palace)]
            if mode == "luoshu":
                hot = row["star"] in (5, 2)
                cool = row["star"] in (8, 9)
                cells.append(
                    '<div class="cell %s%s"><div class="dir">%s · %s</div>'
                    '<div class="main">%s</div><div class="sub">%s</div></div>' % (
                        "center" if palace == 5 else "",
                        " hot" if hot else (" cool" if cool else ""),
                        _esc(row["palace"]), _esc(row["direction"]),
                        _esc(row["name"]), _esc(row["element"])))
            else:
                extras = "".join(
                    '<div class="sub">%s</div>' % _esc(row.get(key))
                    for key in ("heaven_stem", "earth_stem", "door", "god")
                    if row.get(key))
                cells.append(
                    '<div class="cell %s"><div class="dir">%s · %s</div>'
                    '<div class="main">%s</div>%s</div>' % (
                        "center" if palace == 5 else "",
                        _esc(palace), _esc(_QIMEN_DIR.get(palace, "")),
                        _esc(row.get("heaven_star") or row.get("earth_star") or "—"),
                        extras))
    return '<div class="grid9">%s</div>' % "".join(cells)


_QIMEN_DIR = {1: "正北", 2: "西南", 3: "正东", 4: "东南", 5: "中",
              6: "西北", 7: "正西", 8: "东北", 9: "正南"}


def _luoshu(facts):
    out = [_facts([
        ("层级", facts["scope"]),
        ("年入中", "%d 星" % facts["center"]["year"]),
        ("月入中", "%d 星" % facts["center"]["month"]),
        ("日入中", "%d 星" % facts["center"]["day"]),
        ("时入中", "%d 星" % facts["center"]["hour"]),
        ("太岁", "%s（%s）" % (facts["year_context"]["tai_sui"],
                             facts["year_context"]["tai_sui_direction"])),
        ("岁破", "%s" % facts["year_context"]["sui_po"]),
        ("三煞", facts["year_context"]["san_sha"]),
    ])]
    out.append(_grid9(facts["grid"], mode="luoshu"))
    alerts = "".join('<div class="card"><div class="cap">%s</div><div class="body">%s</div></div>' % (
        _esc(a["kind"]), _esc(a.get("direction") or a.get("branch") or ""))
        for a in facts["alerts"])
    out.append('<div class="cards">%s</div>' % alerts)
    return "".join(out)


def _almanac(facts):
    out = [_facts([
        ("公历", "%s %s" % (facts["date"], facts["weekday"])),
        ("日柱", facts["day_gz"]),
        ("月建", "%s（%s月）" % (facts["jie"]["name"], facts["jie"]["branch"])),
        ("建除", "%s日·%s" % (facts["officer"]["name"], facts["officer"]["road"])),
        ("日冲", "%s（属%s）" % (facts["clash"]["branch"], facts["clash"]["zodiac"])),
        ("彭祖", "干支两条并列"),
    ])]
    out.append('<div class="cards"><div class="card"><div class="cap">宜</div>'
               '<div class="body">%s</div></div>'
               '<div class="card"><div class="cap">忌</div><div class="body">%s</div></div>'
               '<div class="card"><div class="cap">彭祖百忌</div><div class="body">%s<br>%s</div></div></div>' % (
                   _esc("、".join(facts["officer"]["yi"])),
                   _esc("、".join(facts["officer"]["ji"])),
                   _esc(facts["pengzu"]["stem_line"]),
                   _esc(facts["pengzu"]["branch_line"])))

    rows = [[item["range"], item["gz"], item["relation"], item["mark"]] for item in facts["hours"]]
    out.append('<div class="panel">%s</div>' % _table(["时辰", "时柱", "与日支", "宜忌"], rows))

    if facts.get("range"):
        brief = [[row["date"], row["weekday"], row["day_gz"], row["officer"]["name"],
                  row["officer"]["road"], "是" if row["zodiac_hit"] else ""] for row in facts["range"]]
        out.append('<div class="panel">%s</div>' % _table(
            ["日期", "星期", "日柱", "建除", "黄黑道", "冲生肖"], brief))
    return "".join(out)


def _qimen(facts):
    fu, shi = facts["zhi_fu"], facts["zhi_shi"]
    out = [_facts([
        ("节气", "%s（%s）" % (facts["term"]["name"], facts["fu_tou"]["yuan"])),
        ("符头", facts["fu_tou"]["gz"]),
        ("局", "%s遁 %d 局" % (facts["dun"], facts["ju_number"])),
        ("时辰", "%s（%s）" % (facts["hour_gz"], facts["hour_xun"]["name"])),
        ("值符", "%s → %d 宫" % (fu["star"], fu["now_palace"])),
        ("值使", "%s → %d 宫" % (shi["door"], shi["now_palace"])),
    ])]
    out.append(_grid9(facts["palace_rows"], mode="qimen"))
    out.append('<p class="small">九宫按 4-9-2 / 3-5-7 / 8-1-6 排列。每格自上而下：九星、天盘干/地盘干、八门、八神。</p>')
    return "".join(out)


def _tarot(facts):
    out = [_facts([
        ("牌阵", facts["spread"]["name"]),
        ("张数", "%d 张" % len(facts["draws"])),
        ("逆位", "%d 张" % facts["coverage"]["reversed"]),
        ("seed", facts["shuffle"]["seed"] or "手工指定"),
        ("可复现", "是" if facts["shuffle"]["replayable"] else "否"),
    ])]
    cards = []
    for item in facts["draws"]:
        cards.append(
            '<div class="card"><div class="cap">%s</div><div class="ttl">%s%s</div>'
            '<div class="body">%s<br><span class="small">%s</span></div></div>' % (
                _esc(item["position"]),
                _esc(item["name_zh"]),
                "·逆位" if item["orientation"] == "reversed" else "·正位",
                _esc("、".join(item["keywords"])),
                _esc(item["name_en"])))
    out.append('<div class="cards">%s</div>' % "".join(cards))
    return "".join(out)


def _sky(facts):
    angles = facts["angles"]
    out = [_facts([
        ("上升", "%s %.1f°" % (angles["asc_sign"], angles["asc"] % 30)),
        ("天顶", "%s %.1f°" % (angles["mc_sign"], angles["mc"] % 30)),
        ("宫位制", "整宫" if facts["house_system"] == "whole" else "等宫"),
        ("地点", "%.2fN %.2fE" % (facts["place"]["latitude"], facts["place"]["longitude"])),
        ("月相", "%s（照亮 %.0f%%）" % (facts["moon_phase"]["name"],
                                    facts["moon_phase"]["illumination"] * 100)),
    ])]
    rows = [[body["label"], body["sign"], "%.1f°" % body["deg_in_sign"],
             "%d 宫" % body["house"], "逆" if body["retrograde"] else "顺",
             ("留" if body["stationary"] else "%+.3f°" % body["daily_motion"])]
            for body in facts["bodies"]]
    out.append('<div class="panel">%s</div>' % _table(
        ["星", "星座", "度数", "宫位", "行度", "日位移"], rows))

    if facts["aspects"]:
        arows = [["%s—%s" % (item["a"], item["b"]), item["type"],
                  "%.2f°" % item["orb"], "可判" if item["judgeable"] else "误差内不可判"]
                 for item in facts["aspects"]]
        out.append('<div class="panel">%s</div>' % _table(["两星", "相位", "容许度", "判定"], arows))
    return "".join(out)


def _numeral(facts):
    chain = facts["reduction_chain"]
    out = [_facts([
        ("归约数", facts["number"]),
        ("主题", facts["title"]),
        ("归约链", " → ".join(str(item) for item in chain["chain"])),
        ("大师数", "是" if chain["master"] else "否"),
    ])]
    out.append('<div class="cards">%s</div>' % "".join(
        '<div class="card"><div class="cap">%s</div><div class="body">%s</div></div>' % (
            _esc(cap), _esc(text))
        for cap, text in (("优势", facts["meaning"]["strength"]),
                          ("代价", facts["meaning"]["cost"]),
                          ("失衡", facts["meaning"]["imbalance"]))))
    hooks = (facts.get("content_hooks") or [])
    if hooks:
        out.append('<div class="panel"><p class="small">内容钩子（可直接用于短视频开头）</p><ol>%s</ol></div>'
                   % "".join("<li>%s</li>" % _esc(item) for item in hooks))
    return "".join(out)


RENDERERS = {
    "hexagram": _hexagram, "plum": _plum, "luoshu": _luoshu, "almanac": _almanac,
    "qimen": _qimen, "tarot": _tarot, "sky": _sky, "numeral": _numeral,
}


# ---------------------------------------------------------------- 组装
#
# 报告分两层，这一层是产品结构，不是排版偏好：
#   正文层——一句总断、现在什么形状、分维度、动作、收尾。给读者看。
#   附录层——盘面明细、规则条目、字段来源、口径与运行号。给追溯用，默认折叠。
# 规则号、字段路径、引擎名一律不进正文。读者不该为了看懂结论先补习我们的工作台。

NOTE_LINE = {
    "tarot": "牌义与牌阵组合属推演，抽牌为随机取样；已记录种子，同一副牌可复现。",
    "numeral": "数字归约可复算；数字与性格的对应关系取自现代通行说法，属参考，不是结论。",
    "sky": "行星位置由星历算出；星座与宫位的含义属传统解读，不是计算结果。",
    "qimen": "盘面按转盘拆补法排出；格局取象与应事属推演，不同流派可以给出不同解释。",
    "luoshu": "年星与月星可逐年复核；日星与时星各家算法不同，参考为主。",
}


def _brief_pairs(envelope):
    """盘面摘要：只挑读者认得出、且能支撑结论的几项。"""
    system = envelope["system"]
    facts = envelope["facts"]
    if system == "hexagram":
        changed = facts.get("changed_hexagram")
        moving = "、".join(_SLOT_NAMES[i - 1] for i in facts["moving_slots"]) or "无"
        return [("本卦", facts["hexagram"]["name"]),
                ("变卦", changed["name"] if changed else "六爻安静"),
                ("时刻", facts["calendar"]["at"]),
                ("动爻", moving)]
    if system == "plum":
        return [("本卦", facts["origin_hex"]["name"]),
                ("互卦", facts["mutual_hex"]["name"]),
                ("变卦", facts["changed_hex"]["name"]),
                ("动爻", "%d 爻" % facts["moving_line"])]
    if system == "almanac":
        return [("日期", "%s %s" % (facts["date"], facts["weekday"])),
                ("建除", "%s日·%s" % (facts["officer"]["name"], facts["officer"]["road"])),
                ("宜", "、".join(facts["officer"]["yi"][:3])),
                ("忌", "、".join(facts["officer"]["ji"][:3]))]
    if system == "luoshu":
        ctx = facts["year_context"]
        return [("层级", facts["scope"]),
                ("太岁", "%s（%s）" % (ctx["tai_sui"], ctx["tai_sui_direction"])),
                ("岁破", "%s方" % ctx["sui_po"]),
                ("三煞", ctx["san_sha"])]
    if system == "qimen":
        return [("节气", facts["term"]["name"]),
                ("局", "%s遁 %d 局" % (facts["dun"], facts["ju_number"])),
                ("时刻", facts["at"])]
    if system == "tarot":
        return [("牌阵", facts["spread"]["name"]),
                ("张数", "%d 张" % len(facts["draws"])),
                ("逆位", "%d 张" % facts["coverage"]["reversed"])]
    if system == "sky":
        angles = facts["angles"]
        return [("上升", angles["asc_sign"]),
                ("天顶", angles["mc_sign"]),
                ("月相", facts["moon_phase"]["name"])]
    if system == "numeral":
        return [("归约数", facts["number"]),
                ("主题", facts["title"])]
    return []


def _brief(envelope):
    pairs = _brief_pairs(envelope)
    if not pairs:
        return ""
    items = "".join('<span class="brief-item"><b>%s</b>%s</span>' % (_esc(k), _esc(v))
                    for k, v in pairs)
    return '<div class="brief">%s</div>' % items


def _lead(envelope):
    prose = envelope.get("prose") or {}
    if not prose.get("headline"):
        return ""
    return '<div class="lead">%s</div>' % _esc(prose["headline"])


def _prose_body(envelope):
    prose = envelope.get("prose") or {}
    parts = []
    if prose.get("shape"):
        parts.append('<div class="panel"><p>%s</p></div>' % _esc(prose["shape"]))
    if prose.get("facets"):
        parts.append('<div class="cards">%s</div>' % "".join(
            '<div class="card"><div class="cap">%s</div><div class="body">%s</div></div>'
            % (_esc(item["name"]), _esc(item["text"])) for item in prose["facets"]))
    if not parts:
        return ('<div class="notice">这份只有盘面与规则，还没有可读的正文解读。'
                '正文需由解读层补上。</div>')
    return "".join(parts)


def _closing(envelope):
    prose = envelope.get("prose") or {}
    if not prose.get("closing"):
        return ""
    return '<p class="closing">%s</p>' % _esc(prose["closing"])


def _note_line(envelope):
    text = NOTE_LINE.get(envelope["system"])
    if not text:
        return ""
    return '<p class="note">%s</p>' % _esc(text)


def _rules_section(envelope):
    hits = envelope.get("rule_hits") or []
    if not hits:
        return ""
    rows = []
    for item in hits:
        rows.append([
            item["id"],
            item["statement"],
            "%s　%s" % (item.get("classic", ""), item.get("clause", "")),
            "、".join(item.get("bind") or []),
        ])
    return _section("规则条目", "每条断语都能回溯到盘面", '<div class="panel">%s</div>' % _table(
        ["编号", "断语", "出处与条文", "触发依据"], rows, cls="rules"))


def _reading_section(envelope):
    """演绎说明与字段来源。属于追溯信息，放附录。"""
    derived = [item for item in envelope.get("provenance") or []
               if item.get("by") in ("reading", "random")]
    system = envelope["system"]
    blocks = []
    if system == "tarot":
        coverage = envelope["facts"]["coverage"]
        blocks.append('<p class="item">牌面分布：大阿卡纳 %d、权杖 %d、圣杯 %d、宝剑 %d、'
                      '星币 %d，逆位 %d。%s</p>' % (
                          coverage["major"], coverage["wands"], coverage["cups"],
                          coverage["swords"], coverage["pentacles"], coverage["reversed"],
                          _esc("；".join(envelope["facts"]["direction"]))))
    for item in derived:
        blocks.append('<p class="item">%s<span class="small">　来源：%s</span></p>'
                      % (_esc(_FIELD_LABEL.get(item["field"], item["field"])),
                         _esc(item.get("ref", ""))))
    if not blocks:
        return ""
    return _section("推演与来源", "哪些不是算出来的", '<div class="panel">%s</div>' % "".join(blocks))


_FIELD_LABEL = {
    "facts.meaning": "数字与性格的对应关系",
    "facts.draws": "抽到的牌与正逆位",
    "facts.shuffle": "洗牌取样的种子",
    "facts.aspects": "相位判读",
}


def _actions_section(envelope):
    actions = envelope.get("actions") or []
    if not actions:
        return ""
    items = "".join('<li>%s<span class="why">时间窗：%s</span></li>' % (
        _esc(item["do"]), _esc(item["horizon"])) for item in actions)
    return _section("接下来做什么", "具体到动作与时间窗", '<ul class="acts">%s</ul>' % items)


def _meta_section(envelope):
    meta = envelope.get("meta") or {}
    pairs = [
        ("引擎", meta.get("engine", "")),
        ("口径", "；".join(meta.get("assumptions") or []) or "未声明"),
        ("流派", "；".join("%s：%s" % (k, v) for k, v in (meta.get("school_notes") or {}).items())),
        ("未纳入", "、".join(meta.get("unsupported") or []) or "无"),
        ("数据表", "、".join(meta.get("tables") or [])),
        ("运行号", envelope.get("run_id", "")),
    ]
    body = "".join("<dt>%s</dt><dd>%s</dd>" % (_esc(k), _esc(v)) for k, v in pairs if v)
    return _section("口径与边界", "用了哪套算法、哪些没做", '<div class="panel meta"><dl>%s</dl></div>' % body)


def _appendix(envelope):
    """技术附录：默认折叠。懂行的人能核，不懂的人不受打扰。"""
    inner = [
        _section("盘面明细", "完整排盘", RENDERERS[envelope["system"]](envelope["facts"])),
        _rules_section(envelope),
        _reading_section(envelope),
        _meta_section(envelope),
    ]
    return ('<details class="appendix"><summary>技术附录：盘面明细、规则条目与口径（不读也不影响看结论）'
            '</summary>%s</details>' % "".join(inner))


def render(envelope, out_path=None, theme=None, open_browser=False):
    problems = env.validate(envelope)
    need(not problems, "信封校验未通过，拒绝渲染：\n- " + "\n- ".join(problems))

    system = envelope["system"]
    need(system in RENDERERS, "该体系暂无渲染器：%s" % system)
    title_zh, title_en = TITLE_MAP[system]
    theme_id = theme or system
    if theme_id not in _load_palette()["themes"]:
        theme_id = "default"
    palette = _load_palette()["themes"][theme_id]

    template_path = os.path.join(TPL_DIR, "report_shell.html")
    need(os.path.isfile(template_path), "模板缺失：templates/report_shell.html")
    with open(template_path, "r", encoding="utf-8") as fh:
        shell = fh.read()

    sections = [
        _lead(envelope),
        _brief(envelope),
        _prose_body(envelope),
        _actions_section(envelope),
        _closing(envelope),
        _note_line(envelope),
        _appendix(envelope),
    ]

    moment_text = str((envelope.get("input") or {}).get("at") or "")
    question = str((envelope.get("input") or {}).get("question") or "").strip()
    tags = ['<span class="tag key">%s</span>' % _esc(title_zh)]
    if question:
        tags.append('<span class="tag">所问：%s</span>' % _esc(question))
    if envelope.get("verdict", {}).get("mode") == "reading-only":
        tags.append('<span class="tag">推演为主</span>')

    page = (shell
            .replace("/*@TOKENS@*/", _tokens_css(palette))
            .replace("{{THEME_ID}}", _esc(theme_id))
            .replace("{{IS_DARK}}", "1" if palette.get("dark") else "0")
            .replace("{{KICKER}}", _esc(title_en))
            .replace("{{TITLE}}", _esc(title_zh))
            .replace("{{SUBTITLE}}", _esc("时刻 %s" % moment_text if moment_text else title_zh))
            .replace("{{TAGS}}", "".join(tags))
            .replace("{{SECTIONS}}", "".join(sections))
            .replace("{{GENERATED}}", _esc(_human_time(envelope.get("generated_at")))))

    target = resolve_out(out_path, "%s-%s.html" % (system, envelope.get("run_id", "report")[-6:]))
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(page)
    return target


# ---------------------------------------------------------------- 自测

def selftest():
    import datetime as _dt
    import tempfile

    cases = []

    def check(name, grade, fn):
        try:
            ok, detail = fn()
        except Exception as exc:  # noqa: BLE001
            ok, detail = False, "%s: %s" % (type(exc).__name__, exc)
        cases.append({"name": name, "grade": grade, "ok": bool(ok), "detail": detail})

    def palette_shape():
        palette = _load_palette()
        keys = ("bg", "paper", "ink", "ink_soft", "accent", "accent2",
                "line", "good", "warn", "bad", "seal", "shadow")
        bad = []
        for name, theme in palette["themes"].items():
            for key in keys:
                if key not in theme:
                    bad.append("%s 缺 %s" % (name, key))
                elif key != "shadow" and not str(theme[key]).startswith("#"):
                    bad.append("%s.%s 非十六进制" % (name, key))
        return not bad, "9 套主题 × 12 token：%s" % ("齐备" if not bad else bad[:3])

    check("色板 9 套 × 12 token 齐备", "A", palette_shape)

    def render_hexagram():
        import hexagram_najia
        envelope = hexagram_najia.analyze([9, 6, 7, 8, 7, 8], _dt.datetime(2026, 11, 15, 14, 30))
        envelope["prose"] = {
            "headline": "事有折损，人还在位。",
            "shape": "这件事的骨架已经缺了一块，但你现在的位置是稳的。",
            "facets": [{"name": "阻力", "text": "压你的是节奏，不是你自己没力。"}],
            "closing": "先分清压你的是事还是节奏。",
        }
        path = render(envelope, os.path.join(tempfile.gettempdir(), "fm-hexagram.html"))
        text = open(path, encoding="utf-8").read()
        body = text.split('<div class="wrap">', 1)[1]
        visible = body.split('<details class="appendix">')[0]
        ok = ("水火既济" in visible and 'class="lead"' in visible
              and "<details" in body and "事有折损，人还在位。" in visible)
        return ok, "生成 %d 字节" % len(text)

    check("六爻报告：正文在明、附录折叠", "A", render_hexagram)

    def no_internal_in_body():
        """正文区不许出现规则号与字段路径——这是「不给用户看工作台」的硬检查。"""
        import hexagram_najia
        envelope = hexagram_najia.analyze([9, 6, 7, 8, 7, 8], _dt.datetime(2026, 11, 15, 14, 30))
        envelope["prose"] = {"headline": "一句总断", "shape": "形状", "facets": [], "closing": ""}
        path = render(envelope, os.path.join(tempfile.gettempdir(), "fm-clean.html"))
        text = open(path, encoding="utf-8").read()
        visible = text.split('<div class="wrap">', 1)[1].split('<details class="appendix">')[0]
        leaks = []
        for token in ("HG-", "facts.", "hexagram_najia", "gua64_atlas", "run_id", "字段"):
            if token in visible:
                leaks.append(token)
        return not leaks, "正文泄漏：%s" % (leaks or "无")

    check("正文不含规则号与字段路径", "A", no_internal_in_body)

    def missing_prose_notice():
        import hexagram_najia
        envelope = hexagram_najia.analyze([7] * 6, _dt.datetime(2026, 11, 15, 14, 30))
        path = render(envelope, os.path.join(tempfile.gettempdir(), "fm-noprose.html"))
        text = open(path, encoding="utf-8").read()
        return "还没有可读的正文解读" in text, "缺正文时如实提示"

    check("缺正文时给出提示而非空白", "A", missing_prose_notice)

    def render_all():
        import almanac_day
        import luoshu_grid
        import numeral_glance
        import plum_casting
        import qimen_wheel
        import sky_wheel
        import tarot_spread
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        payloads = [
            plum_casting.analyze(moment, source="numbers", numbers=[3, 5, 2]),
            luoshu_grid.analyze(moment),
            almanac_day.analyze(moment, days=2),
            qimen_wheel.analyze(moment),
            tarot_spread.draw(at="2026-11-15 14:30", question="x", seed="abc"),
            sky_wheel.analyze(moment),
            numeral_glance.analyze(1990, 5, 15),
        ]
        sizes = []
        for payload in payloads:
            path = render(payload, os.path.join(tempfile.gettempdir(),
                                                "fm-%s.html" % payload["system"]))
            sizes.append((payload["system"], os.path.getsize(path)))
        return all(size > 4000 for _name, size in sizes), "七门各出 1 份：%s" % sizes

    check("其余七门渲染端到端", "A", render_all)

    def reject_invalid():
        bad = {"schema_version": "fm-envelope/1", "system": "hexagram", "facts": {},
               "rule_hits": [], "verdict": {"mode": "rule-bound", "statements": []},
               "actions": [], "meta": {}, "provenance": []}
        try:
            render(bad, os.path.join(tempfile.gettempdir(), "fm-bad.html"))
        except InputError:
            return True, "非法信封被拒渲染"
        return False, "未拒绝"

    check("非法信封拒绝渲染", "A", reject_invalid)

    return cases
