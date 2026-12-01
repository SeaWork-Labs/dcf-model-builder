"""六爻纳甲（京房八宫）。

分工：本文件只算盘面与命中规则，不解卦。断语由上层模型按 rule_hits 写，且每条必须绑规则号。

几条硬口径（写死，不做多派切换）：
- 月建取节气月，不取农历月、不取公历月。
- 日柱由 calendar_core 统一给出，本文件禁止自行推算干支。
- 六神起法：甲乙青龙、丙丁朱雀、戊勾陈、己螣蛇、庚辛白虎、壬癸玄武。
  择日派把戊己并作勾陈，那是另一套；本口径与六爻通行本一致，记录在 school_notes。
- 变爻六亲取本卦宫五行为我（另一派取变卦宫，记入 school_notes）。
- 月破与日冲是两个独立字段，不合并成一个「破」。
"""

import sys

sys.dont_write_bytecode = True

import random

import calendar_core as core
import envelope_build as env
from guard_gate import InputError, load_table, need

SLOT_NAMES = ("初爻", "二爻", "三爻", "四爻", "五爻", "上爻")

BEASTS = ("青龙", "朱雀", "勾陈", "螣蛇", "白虎", "玄武")
BEAST_START = {"甲": 0, "乙": 0, "丙": 1, "丁": 1, "戊": 2,
               "己": 3, "庚": 4, "辛": 4, "壬": 5, "癸": 5}

# 京房纳甲：每卦六位，初爻在前。内卦取前三位，外卦取后三位。
NAJIA = {
    "乾": (("甲", "子"), ("甲", "寅"), ("甲", "辰"), ("壬", "午"), ("壬", "申"), ("壬", "戌")),
    "坤": (("乙", "未"), ("乙", "巳"), ("乙", "卯"), ("癸", "丑"), ("癸", "亥"), ("癸", "酉")),
    "震": (("庚", "子"), ("庚", "寅"), ("庚", "辰"), ("庚", "午"), ("庚", "申"), ("庚", "戌")),
    "巽": (("辛", "丑"), ("辛", "亥"), ("辛", "酉"), ("辛", "未"), ("辛", "巳"), ("辛", "卯")),
    "坎": (("戊", "寅"), ("戊", "辰"), ("戊", "午"), ("戊", "申"), ("戊", "戌"), ("戊", "子")),
    "离": (("己", "卯"), ("己", "丑"), ("己", "亥"), ("己", "酉"), ("己", "未"), ("己", "巳")),
    "艮": (("丙", "辰"), ("丙", "午"), ("丙", "申"), ("丙", "戌"), ("丙", "子"), ("丙", "寅")),
    "兑": (("丁", "巳"), ("丁", "卯"), ("丁", "丑"), ("丁", "亥"), ("丁", "酉"), ("丁", "未")),
}

# 化进神：同五行顺行一格；化退神即其反
JIN_PAIRS = {
    "亥": "子", "寅": "卯", "巳": "午", "申": "酉",
    "丑": "辰", "辰": "未", "未": "戌", "戌": "丑",
}
TUI_PAIRS = {value: key for key, value in JIN_PAIRS.items()}

# 所问事项 → 用神六亲
TOPIC_KIN = {
    "财运": "妻财", "买卖": "妻财", "求财": "妻财", "失物": "妻财",
    "事业": "官鬼", "功名": "官鬼", "考试": "官鬼", "诉讼": "官鬼", "疾病": "官鬼",
    "婚姻": None,  # 依性别定，见 _resolve_use
    "出行": "世", "行人": "世", "家宅": "父母", "文书": "父母",
    "子女": "子孙", "生育": "子孙",
}

KIN_ORDER = ("父母", "兄弟", "子孙", "妻财", "官鬼")

RULES = {
    "HG-SHI-KONG": ("《增删卜易》", "世爻旬空，所占之事本体不实，出旬填实方有着落"),
    "HG-SHI-PO": ("《增删卜易》", "世爻月破，事体受损，纵成亦有折"),
    "HG-SHI-DONG": ("《增删卜易》", "世爻发动，事由己起，主动权在我"),
    "HG-USE-KONG": ("《增删卜易》", "用神旬空，所问之人或事暂不在位"),
    "HG-USE-FU": ("《卜筮正宗》", "用神不上卦，取伏神论，事有隐情未显"),
    "HG-HUI-KE": ("《增删卜易》", "动爻化回头克，中途受制，事多反复"),
    "HG-HUI-SHENG": ("《增删卜易》", "动爻化回头生，得后续之力，事后转顺"),
    "HG-JIN": ("《增删卜易》", "动爻化进神，势头递进，愈演愈明"),
    "HG-TUI": ("《增删卜易》", "动爻化退神，势头递减，后继乏力"),
    "HG-SHENG-SHI": ("《黄金策》", "动爻生世，外来助力可用"),
    "HG-KE-SHI": ("《黄金策》", "动爻克世，外来阻力当前"),
    "HG-CHONG": ("《增删卜易》", "六冲之卦，事多散而不聚，宜速不宜缓"),
    "HG-HE": ("《增删卜易》", "六合之卦，事多聚而不散，宜缓不宜急"),
    "HG-MANY": ("《增删卜易》", "四爻以上发动，事无定主，头绪纷乱"),
    "HG-QUIET": ("《增删卜易》", "六爻安静，事态未动，宜守成不宜造次"),
    "HG-SHI-AN": ("《增删卜易》", "静爻旺相逢日冲为暗动，衰休逢日冲为日破"),
    "HG-USE-DONG": ("《增删卜易》", "用神发动，所问之事本身正在变化"),
    "HG-USE-WANG": ("《增删卜易》", "用神得月建生扶，所问之事有力可成"),
    "HG-USE-SHUAI": ("《增删卜易》", "用神失令又无日辰生扶，所问之事力弱"),
}


# ---------------------------------------------------------------- 盘面

def _atlas():
    return load_table("gua64_atlas.json", 8000)


def _index_atlas():
    table = _atlas()
    return {row["code"]: row for row in table["hexagrams"]}


def _kin(palace_element, branch):
    relation = core.wuxing_relation(palace_element, core.branch_wuxing(branch))
    return {"同": "兄弟", "生": "子孙", "被生": "父母", "克": "妻财", "被克": "官鬼"}[relation]


def _line_code(values):
    """六爻数值（6 老阴 / 7 少阳 / 8 少阴 / 9 老阳）→ 本卦六位码，初爻在前。"""
    need(len(values) == 6, "六爻需要恰好 6 个数值，收到 %d 个" % len(values))
    code = []
    for value in values:
        need(value in (6, 7, 8, 9), "爻值只能是 6/7/8/9，收到 %s" % value)
        code.append("1" if value in (7, 9) else "0")
    return "".join(code)


def _changed_code(values):
    code = []
    for value in values:
        if value == 6:
            code.append("1")
        elif value == 9:
            code.append("0")
        else:
            code.append("1" if value == 7 else "0")
    return "".join(code)


def _hex_of(code):
    atlas = _index_atlas()
    need(code in atlas, "卦码 %s 不在 64 卦图谱内" % code)
    return atlas[code]


def _naJia_slots(hex_row):
    upper, lower = hex_row["upper"], hex_row["lower"]
    lower_rows = NAJIA[lower][:3]
    upper_rows = NAJIA[upper][3:]
    return tuple(lower_rows) + tuple(upper_rows)


def _month_state(month_element, branch):
    relation = core.wuxing_relation(month_element, core.branch_wuxing(branch))
    return {"同": "旺", "生": "相", "被生": "休", "克": "死", "被克": "囚"}[relation]


def _day_action(day_branch, branch):
    if day_branch == branch:
        return "临"
    if core.is_clash(day_branch, branch):
        return "冲"
    if core.is_combine(day_branch, branch):
        return "合"
    relation = core.wuxing_relation(core.branch_wuxing(day_branch), core.branch_wuxing(branch))
    return {"生": "生", "克": "克", "同": "比", "被生": "泄", "被克": "耗"}[relation]


def _is_chong_gua(code):
    slots = _naJia_slots(_hex_of(code))
    branches = [item[1] for item in slots]
    return all(core.is_clash(branches[i], branches[i + 3]) for i in range(3))


def _is_he_gua(code):
    slots = _naJia_slots(_hex_of(code))
    branches = [item[1] for item in slots]
    return all(core.is_combine(branches[i], branches[i + 3]) for i in range(3))


def _pick_primary(slots, use_slots):
    """用神多现时取旺者：动爻优先，其次得月建、得日辰；空亡减分。"""
    best, best_score = None, -1
    for slot in use_slots:
        item = slots[slot - 1]
        score = 0
        if item["moving"]:
            score += 4
        if item["month_state"] in ("旺", "相"):
            score += 2
        if item["day_action"] in ("生", "临", "合"):
            score += 2
        if item["void"]:
            score -= 1
        if score > best_score:
            best, best_score = slot, score
    return best


def _shou_gua_code(palace):
    """本宫首卦（八纯卦）的六位码。"""
    trigram_code = {"乾": "111", "兑": "110", "离": "101", "震": "100",
                    "巽": "011", "坎": "010", "艮": "001", "坤": "000"}[palace]
    return trigram_code + trigram_code


def _resolve_use(topic, use, gender):
    if use:
        need(use in KIN_ORDER or use == "世", "用神只能是 %s 或 世" % "、".join(KIN_ORDER))
        return use, "显式指定"
    if not topic:
        return "世", "未指定所问，以世爻为用"
    need(topic in TOPIC_KIN, "未知所问：%s（可用：%s）" % (topic, "、".join(TOPIC_KIN)))
    target = TOPIC_KIN[topic]
    if target is None:
        need(gender in ("男", "女"), "问婚姻需要 --gender 男/女 才能定用神")
        return ("妻财" if gender == "男" else "官鬼"), "问婚姻：%s问%s" % (
            gender, "妻财（对方）" if gender == "男" else "官鬼（对方）")
    return target, "按所问取用"


# ---------------------------------------------------------------- 主流程

def analyze(values, moment, *, topic=None, use=None, gender=None,
            question=None, day_boundary="zishi", cast_method="manual"):
    code = _line_code(values)
    changed = _changed_code(values)
    hex_row = _hex_of(code)
    changed_row = _hex_of(changed) if changed != code else None

    pillars = core.pillars(moment, day_boundary)
    day_idx = core.day_index(moment, day_boundary)
    xun = core.xun(day_idx)
    month_branch = pillars["jie_branch"]
    day_branch = pillars["day"][1]
    month_element = core.branch_wuxing(month_branch)
    break_branch = core.month_break(month_branch)

    use_target, use_reason = _resolve_use(topic, use, gender)
    palace_element = hex_row["palace_element"]

    slots = []
    for position, (stem, branch) in enumerate(_naJia_slots(hex_row), start=1):
        moving = values[position - 1] in (6, 9)
        entry = {
            "slot": position,
            "slot_name": SLOT_NAMES[position - 1],
            "yin_yang": "阳" if code[position - 1] == "1" else "阴",
            "moving": moving,
            "stem_branch": stem + branch,
            "branch": branch,
            "kin": _kin(palace_element, branch),
            "role": "世" if position == hex_row["shi"] else ("应" if position == hex_row["ying"] else ""),
            "beast": BEASTS[(BEAST_START[pillars["day"][0]] + position - 1) % 6],
            "void": branch in xun["void"],
            "month_break": branch == break_branch,
            "day_clash": _day_action(day_branch, branch) == "冲",
            "month_state": _month_state(month_element, branch),
            "day_action": _day_action(day_branch, branch),
            "change": None,
        }
        if moving:
            target_branch = _changed_branch(position, hex_row, values)
            entry["change"] = {
                "stem_branch": target_branch,
                "kin": _kin(palace_element, target_branch[-1]),
                "moving_to": _moving_label(branch, target_branch[-1]),
                "back_relation": core.relation_label(
                    core.branch_wuxing(branch), core.branch_wuxing(target_branch[-1])),
            }
        slots.append(entry)

    use_slots = [item["slot"] for item in slots if item["kin"] == use_target] \
        if use_target != "世" else [hex_row["shi"]]
    hidden = []
    if not use_slots:
        hidden = _hidden_slots(hex_row, use_target)

    primary = _pick_primary(slots, use_slots) if use_slots else None

    facts = {
        "cast": {
            "method": cast_method,
            "raw_values": list(values),
            "mapping": "6 老阴 / 7 少阳 / 8 少阴 / 9 老阳",
        },
        "calendar": {
            "at": moment.strftime("%Y-%m-%d %H:%M"),
            "pillars": {key: pillars[key] for key in ("year", "month", "day", "hour")},
            "jie_name": pillars["jie_name"],
            "jie_branch": month_branch,
            "lunar": core.solar_to_lunar(moment.year, moment.month, moment.day)["label"],
            "xun": xun,
            "month_break_branch": break_branch,
            "day_boundary": day_boundary,
        },
        "hexagram": {
            "name": hex_row["name"],
            "code": code,
            "upper": hex_row["upper"],
            "lower": hex_row["lower"],
            "palace": hex_row["palace"],
            "palace_element": palace_element,
            "generation": hex_row["generation"],
            "shi_slot": hex_row["shi"],
            "ying_slot": hex_row["ying"],
        },
        "changed_hexagram": None if changed_row is None else {
            "name": changed_row["name"],
            "code": changed,
            "upper": changed_row["upper"],
            "lower": changed_row["lower"],
        },
        "slots": slots,
        "moving_slots": [item["slot"] for item in slots if item["moving"]],
        "use_target": {
            "kind": use_target,
            "reason": use_reason,
            "slots": use_slots,
            "primary": primary,
            "multi": len(use_slots) > 1,
        },
        "hidden_slots": hidden,
        "shape": {
            "is_chong": _is_chong_gua(code),
            "is_he": _is_he_gua(code),
            "moving_count": sum(1 for item in slots if item["moving"]),
        },
    }

    hits, actions = _rules(facts, use_target)
    verdict = {
        "mode": "rule-bound",
        "statements": [
            {
                "text": item["statement"],
                "rule_ids": [item["id"]],
                "basis": item["bind"],
            }
            for item in hits
        ],
    }

    meta = {
        "engine": "hexagram_najia.py@0.1.0",
        "tables": ["gua64_atlas@1", "lunar_grid_1900_2100@1"],
        "assumptions": [
            "月建取节气月（立春换寅）",
            "日柱%s换日" % ("子初（23:00 起算次日）" if day_boundary == "zishi" else "00:00"),
            "六神以日干起，戊起勾陈、己起螣蛇",
            "变爻六亲取本卦宫五行为我",
        ],
        "school_notes": {
            "beast_start": "择日派将戊己并作勾陈起；本技能按六爻通行本，己日螣蛇起",
            "change_kin": "另一派取变卦宫五行定六亲，本技能取本卦宫",
            "rule_source": "条文为传统通行断语的整理，出处标到书名，未逐条校对页码",
        },
        "unsupported": ["八字四柱", "紫微斗数"],
        "question": question or "",
    }

    provenance = [
        env.proof("facts.cast", "calc", "hexagram_najia._line_code"),
        env.proof("facts.calendar", "calc", "calendar_core.pillars"),
        env.proof("facts.hexagram", "table", "data/gua64_atlas.json"),
        env.proof("facts.slots", "calc", "hexagram_najia._kin/_month_state/_day_action"),
        env.proof("facts.moving_slots", "calc", "hexagram_najia._changed_code"),
        env.proof("facts.use_target", "rule", "hexagram_najia.TOPIC_KIN"),
        env.proof("facts.hidden_slots", "calc", "hexagram_najia._hidden_slots"),
        env.proof("facts.shape", "calc", "hexagram_najia._is_chong_gua/_is_he_gua"),
    ]

    envelope = env.build(
        "hexagram", facts,
        input_block={
            "at": moment.strftime("%Y-%m-%d %H:%M"),
            "tz": core.TZ_LABEL,
            "cast_method": cast_method,
            "day_boundary": day_boundary,
            "topic": topic,
            "use": use,
            "gender": gender,
        },
        rule_hits=hits,
        verdict=verdict,
        actions=actions,
        meta=meta,
        provenance=provenance,
    )
    envelope["provenance"].append(env.proof("facts.changed_hexagram", "table", "data/gua64_atlas.json"))
    return envelope


def _changed_branch(position, hex_row, values):
    """动爻变出的干支：取变卦对应爻位的纳甲。"""
    changed = _changed_code(values)
    changed_row = _hex_of(changed)
    stem, branch = _naJia_slots(changed_row)[position - 1]
    return stem + branch


def _moving_label(origin, target):
    if JIN_PAIRS.get(origin) == target:
        return "化进神"
    if TUI_PAIRS.get(origin) == target:
        return "化退神"
    return "化出"


def _hidden_slots(hex_row, kin):
    """用神不上卦时，从本宫首卦同位取伏神。"""
    if kin == "世" or kin is None:
        return []
    first = _hex_of(_shou_gua_code(hex_row["palace"]))
    out = []
    for position, (stem, branch) in enumerate(_naJia_slots(first), start=1):
        if _kin(first["palace_element"], branch) == kin:
            out.append({
                "under_slot": position,
                "stem_branch": stem + branch,
                "kin": kin,
                "state": "伏于%s之下" % SLOT_NAMES[position - 1],
            })
    return out


# ---------------------------------------------------------------- 规则

def _rules(facts, use_target):
    hits = []
    actions = []
    slots = facts["slots"]
    shi = facts["hexagram"]["shi_slot"]
    shi_slot = slots[shi - 1]
    use_slots = facts["use_target"]["slots"]

    def add(rule_id, bind, statement, do=None, horizon="待定"):
        classic, clause = RULES[rule_id]
        action_ref = None
        if do:
            action_ref = "AC-%d" % (len(actions) + 1)
            actions.append(env.action(action_ref, do, horizon, rule_id))
        hits.append(env.hit(rule_id, classic, clause, bind, statement, action_ref=action_ref))

    if shi_slot["void"]:
        add("HG-SHI-KONG", ["facts.slots[%d].void" % (shi - 1)],
            "世爻%s旬空，所占之事眼下尚未落到实处" % shi_slot["stem_branch"],
            "把判断点推到出旬之后，看对方或事态是否主动落地", "一句之内")
    if shi_slot["month_break"]:
        add("HG-SHI-PO", ["facts.slots[%d].month_break" % (shi - 1)],
            "世爻%s逢月破，事体本身已有折损" % shi_slot["stem_branch"])
    if shi_slot["moving"]:
        add("HG-SHI-DONG", ["facts.slots[%d].moving" % (shi - 1)],
            "世爻发动，此事的推力主要来自你这一方")
    elif shi_slot["day_clash"]:
        strong = shi_slot["month_state"] in ("旺", "相")
        add("HG-SHI-AN", ["facts.slots[%d].day_clash" % (shi - 1),
                          "facts.slots[%d].month_state" % (shi - 1)],
            "世爻%s静而逢日辰冲，%s" % (
                shi_slot["stem_branch"],
                "月令有气，属暗动，事情在暗处已有推动" if strong
                else "月令无气，属日破，事情本体已受损"),
            "留意近期没有明说却在推进的变量" if strong else None,
            "近期")

    primary = facts["use_target"].get("primary")
    if primary:
        item = slots[primary - 1]
        extra = "（用神多现，取%s为准）" % item["slot_name"] if facts["use_target"]["multi"] else ""
        if item["void"]:
            add("HG-USE-KONG", ["facts.slots[%d].void" % (primary - 1)],
                "用神%s在%s旬空，所问之人或事暂不在位%s" % (item["stem_branch"], item["slot_name"], extra),
                "先确认真实意愿是否已经到位，再谈推进", "一句之内")
        if item["moving"]:
            add("HG-USE-DONG", ["facts.slots[%d].moving" % (primary - 1)],
                "用神%s在%s发动，所问之事本身正在变动%s" % (item["stem_branch"], item["slot_name"], extra))
        if item["month_state"] in ("旺", "相") or item["day_action"] in ("生", "临", "合"):
            add("HG-USE-WANG", ["facts.slots[%d].month_state" % (primary - 1),
                                "facts.slots[%d].day_action" % (primary - 1)],
                "用神%s得月建或日辰生扶，所问之事有力%s" % (item["stem_branch"], extra))
        elif item["month_state"] in ("休", "囚", "死") and item["day_action"] in ("克", "泄", "耗"):
            add("HG-USE-SHUAI", ["facts.slots[%d].month_state" % (primary - 1),
                                "facts.slots[%d].day_action" % (primary - 1)],
                "用神%s既失月令又无日辰生扶，所问之事力弱%s" % (item["stem_branch"], extra))
    if not use_slots and facts["hidden_slots"]:
        add("HG-USE-FU", ["facts.hidden_slots[0].state"],
            "用神不上卦，伏于%s，事有未显之情" % facts["hidden_slots"][0]["state"])

    for slot in facts["moving_slots"]:
        item = slots[slot - 1]
        change = item["change"]
        if not change:
            continue
        origin, target = core.branch_wuxing(item["branch"]), core.branch_wuxing(change["stem_branch"][-1])
        if core.wuxing_relation(target, origin) == "克":
            add("HG-HUI-KE", ["facts.slots[%d].change.back_relation" % (slot - 1)],
                "%s动而化%s，回头克本爻，此路中途受制" % (item["slot_name"], change["stem_branch"]),
                "给这条路径留一个退路，不要把它当成唯一选项", "事中")
        if core.wuxing_relation(target, origin) == "生":
            add("HG-HUI-SHENG", ["facts.slots[%d].change.back_relation" % (slot - 1)],
                "%s动而化%s，回头生本爻，后续反有助力" % (item["slot_name"], change["stem_branch"]))
        if change["moving_to"] == "化进神":
            add("HG-JIN", ["facts.slots[%d].change.moving_to" % (slot - 1)],
                "%s化进神，势头向前递进" % item["slot_name"])
        elif change["moving_to"] == "化退神":
            add("HG-TUI", ["facts.slots[%d].change.moving_to" % (slot - 1)],
                "%s化退神，势头向后递减" % item["slot_name"])
        relation = core.wuxing_relation(core.branch_wuxing(item["branch"]), core.branch_wuxing(shi_slot["branch"]))
        if relation == "生":
            add("HG-SHENG-SHI", ["facts.slots[%d].branch" % (slot - 1)],
                "%s发动生世，外来之力可用" % item["slot_name"])
        elif relation == "克":
            add("HG-KE-SHI", ["facts.slots[%d].branch" % (slot - 1)],
                "%s发动克世，当前阻力在外部" % item["slot_name"])

    if facts["shape"]["is_chong"]:
        add("HG-CHONG", ["facts.shape.is_chong"],
            "本卦为六冲之卦，事多散而难聚",
            "事项宜短周期收口，不要拉长战线", "短期内")
    if facts["shape"]["is_he"]:
        add("HG-HE", ["facts.shape.is_he"],
            "本卦为六合之卦，事多聚而难散")
    if facts["shape"]["moving_count"] >= 4:
        add("HG-MANY", ["facts.shape.moving_count"],
            "四爻以上发动，头绪纷乱，此时不宜下定论")
    elif facts["shape"]["moving_count"] == 0:
        add("HG-QUIET", ["facts.shape.moving_count"],
            "六爻安静，事态本身尚未启动")

    return hits, actions


# ---------------------------------------------------------------- 起卦

def _coin_values(seed, rounds=6):
    rng = random.Random(seed)
    out = []
    for _ in range(rounds):
        total = sum(rng.choice((2, 3)) for _ in range(3))
        out.append(total)
    return out


def cast(*, at, raw=None, seed=None, count=1, topic=None, use=None,
         gender=None, question=None, day_boundary="zishi"):
    """起卦入口。raw 给六爻数值即为手工起卦；不给则按 seed 摇铜钱。"""
    moment = _parse(at)
    if raw:
        values = [int(item) for item in raw]
        method = "manual"
    else:
        seed = seed or ("%s|%s" % (at, question or ""))
        values = _coin_values(seed)
        method = "coin"
    need(len(values) == 6, "需要 6 个爻值")

    envelope = analyze(values, moment, topic=topic, use=use, gender=gender,
                       question=question, day_boundary=day_boundary, cast_method=method)
    envelope["facts"]["cast"]["replay"] = {
        "seed": seed if method == "coin" else None,
        "note": "同 seed 必复现同一六爻；手工起卦不回填 seed",
    }
    envelope["provenance"].append(env.proof("facts.cast.replay", "random" if method == "coin" else "calc",
                                            "hexagram_najia._coin_values"))
    return envelope


def _parse(text):
    from guard_gate import parse_moment
    return parse_moment(text)


# ---------------------------------------------------------------- 自测

def selftest():
    import datetime as _dt

    cases = []

    def check(name, grade, fn):
        try:
            ok, detail = fn()
        except Exception as exc:  # noqa: BLE001
            ok, detail = False, "%s: %s" % (type(exc).__name__, exc)
        cases.append({"name": name, "grade": grade, "ok": bool(ok), "detail": detail})

    def qian_najia():
        row = _hex_of("111111")
        got = [stem + branch for stem, branch in _naJia_slots(row)]
        want = ["甲子", "甲寅", "甲辰", "壬午", "壬申", "壬戌"]
        return got == want, "实际 %s" % got

    check("乾为天纳甲", "A", qian_najia)

    def ding_first_slot():
        row = _hex_of("011101")
        got = _naJia_slots(row)[0]
        kin = _kin(row["palace_element"], got[1])
        return (got[0] + got[1], kin) == ("辛丑", "子孙"), "实际 %s%s" % (got[0] + got[1], kin)

    check("火风鼎初爻 辛丑·子孙", "A", ding_first_slot)

    def ding_shi_ying():
        row = _hex_of("011101")
        return (row["palace"], row["shi"], row["ying"]) == ("离", 2, 5), \
            "实际 %s 世%s 应%s" % (row["palace"], row["shi"], row["ying"])

    check("火风鼎 离宫二世 世2应5", "A", ding_shi_ying)

    def palace_completeness():
        table = _atlas()
        rows = table["hexagrams"]
        codes = {row["code"] for row in rows}
        palaces = {}
        for row in rows:
            palaces.setdefault(row["palace"], []).append(row)
        ok = len(rows) == 64 and len(codes) == 64 and all(len(v) == 8 for v in palaces.values())
        return ok, "%d 卦 / %d 码 / 八宫各 %s" % (len(rows), len(codes), sorted({len(v) for v in palaces.values()}))

    check("64 卦八宫各八", "A", palace_completeness)

    def najia_48():
        seen = 0
        for trigram in NAJIA:
            seen += len(NAJIA[trigram])
        unique = {item for rows in NAJIA.values() for item in rows}
        return seen == 48 and len(unique) == 48, "%d 值 / %d 唯一" % (seen, len(unique))

    check("纳甲 48 值无重复", "A", najia_48)

    def six_chong_set():
        got = sorted(row["name"] for row in _atlas()["hexagrams"] if _is_chong_gua(row["code"]))
        want = sorted(["乾为天", "兑为泽", "离为火", "震为雷", "巽为风",
                       "坎为水", "艮为山", "坤为地", "天雷无妄", "雷天大壮"])
        return got == want, "实际 %s" % got

    check("六冲卦共十卦", "B", six_chong_set)

    def six_he_set():
        got = sorted(row["name"] for row in _atlas()["hexagrams"] if _is_he_gua(row["code"]))
        want = sorted(["地天泰", "天地否", "雷地豫", "地雷复",
                       "泽水困", "水泽节", "山火贲", "火山旅"])
        return got == want, "实际 %s" % got

    check("六合卦共八卦", "B", six_he_set)

    def full_chart():
        values = [9, 6, 7, 8, 7, 8]
        env_ = analyze(values, _dt.datetime(2026, 11, 15, 14, 30))
        problems = env.validate(env_)
        return not problems, "信封校验：%s" % ("通过" if not problems else problems)

    check("处方式盘面信封合法", "C", full_chart)

    def beast_roll():
        moment = _dt.datetime(2026, 11, 15, 14, 30)  # 癸巳日，玄武起初爻
        env_ = analyze([7] * 6, moment)
        got = [item["beast"] for item in env_["facts"]["slots"]]
        want = ["玄武", "青龙", "朱雀", "勾陈", "螣蛇", "白虎"]
        return got == want, "实际 %s" % got

    check("癸日六神起玄武", "A", beast_roll)

    return cases
