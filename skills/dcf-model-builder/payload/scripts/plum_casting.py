"""梅花易数。

三个入口：时间起卦、数字起卦、方位起卦。三者的取数口径都在本文件顶部写死并输出到 facts，
不做「猜用户想用哪种」的隐式切换。

硬口径：
- 体用只按动爻位置定：动在下卦则下卦为用、上卦为体；动在上卦反之。
- 体用旺衰用节气月，不用农历月。原实现里起卦用农历月、旺衰用公历月，两套月序混用，
  会出现「月建说旺、旺衰说死」的自相矛盾。
- 本卦、互卦、变卦必须同时给出；缺一个即视为算错。
"""

import sys

sys.dont_write_bytecode = True

import calendar_core as core
import envelope_build as env
from guard_gate import InputError, load_table, need

TRIGRAM_CODE = {"乾": "111", "兑": "110", "离": "101", "震": "100",
                "巽": "011", "坎": "010", "艮": "001", "坤": "000"}
CODE_TRIGRAM = {value: key for key, value in TRIGRAM_CODE.items()}
TRIGRAM_ELEMENT = {"乾": "金", "兑": "金", "离": "火", "震": "木",
                   "巽": "木", "坎": "水", "艮": "土", "坤": "土"}
# 先天八卦数：乾一兑二离三震四巽五坎六艮七坤八
XIAN_TIAN = {1: "乾", 2: "兑", 3: "离", 4: "震", 5: "巽", 6: "坎", 7: "艮", 8: "坤"}
# 后天八卦数（方位起卦用）：坎一坤二震三巽四乾六兑七艮八离九
HOU_TIAN = {"坎": 1, "坤": 2, "震": 3, "巽": 4, "乾": 6, "兑": 7, "艮": 8, "离": 9}
DIRECTION_TRIGRAM = {
    "北": "坎", "东北": "艮", "东": "震", "东南": "巽",
    "南": "离", "西南": "坤", "西": "兑", "西北": "乾",
}

RULES = {
    "MH-TI-KE": ("《梅花易数》", "体克用，事在我掌握，可为"),
    "MH-YONG-SHENG": ("《梅花易数》", "用生体，外来之力就我，多吉"),
    "MH-BI-HE": ("《梅花易数》", "体用比和，事顺而无大阻"),
    "MH-TI-SHENG": ("《梅花易数》", "体生用，我有所耗，费力而未必得"),
    "MH-YONG-KE": ("《梅花易数》", "用克体，事来制我，宜避其锋"),
    "MH-TI-WANG": ("《梅花易数》", "体卦得月令，本身有气"),
    "MH-TI-SHUAI": ("《梅花易数》", "体卦失月令，本身无力"),
    "MH-HU-SHENG": ("《梅花易数》", "互卦生体，中途有助"),
    "MH-HU-KE": ("《梅花易数》", "互卦克体，中途有阻"),
    "MH-BIAN-SHENG": ("《梅花易数》", "变卦生体，结果向好"),
    "MH-BIAN-KE": ("《梅花易数》", "变卦克体，结果见制"),
}


def _atlas_by_pair():
    table = load_table("gua64_atlas.json", 8000)
    return {"%s-%s" % (row["upper"], row["lower"]): row for row in table["hexagrams"]}


def _hex(upper, lower):
    key = "%s-%s" % (upper, lower)
    row = _atlas_by_pair().get(key)
    need(row is not None, "卦名查不到：%s" % key)
    return {"name": row["name"], "code": row["code"], "upper": upper, "lower": lower}


def _code_to_hex(code):
    return _hex(CODE_TRIGRAM[code[3:6]], CODE_TRIGRAM[code[0:3]])


def _mutual(code):
    """互卦：二三四爻为下互，三四五爻为上互。"""
    lower = CODE_TRIGRAM[code[1:4]]
    upper = CODE_TRIGRAM[code[2:5]]
    return _hex(upper, lower)


def _changed(code, moving_line):
    index = moving_line - 1
    flipped = list(code)
    flipped[index] = "1" if flipped[index] == "0" else "0"
    return _hex(CODE_TRIGRAM["".join(flipped)[3:6]], CODE_TRIGRAM["".join(flipped)[0:3]])


def _state(month_element, element):
    relation = core.wuxing_relation(month_element, element)
    return {"同": "旺", "生": "相", "被生": "休", "克": "死", "被克": "囚"}[relation]


def _polarity(ti_element, yong_element):
    relation = core.wuxing_relation(ti_element, yong_element)
    return {
        "克": ("吉", "体克用"),
        "被生": ("吉", "用生体"),
        "同": ("吉", "体用比和"),
        "生": ("耗", "体生用"),
        "被克": ("凶", "用克体"),
    }[relation]


# ---------------------------------------------------------------- 起卦

def _from_time(moment):
    lunar = core.solar_to_lunar(moment.year, moment.month, moment.day)
    year_branch_order = core.BRANCHES.index(core.pillars(moment)["year"][1]) + 1
    month_number = lunar["month"]
    day_number = lunar["day"]
    hour_order = core.BRANCHES.index(core.hour_branch(moment.hour, moment.minute)) + 1

    base = year_branch_order + month_number + day_number
    upper_num = base % 8 or 8
    lower_num = (base + hour_order) % 8 or 8
    moving = (base + hour_order) % 6 or 6
    return {
        "source": "time",
        "seed_data": {
            "year_branch_order": year_branch_order,
            "lunar_month": month_number,
            "lunar_day": day_number,
            "hour_order": hour_order,
            "formula": "上卦=(年支序+农历月+农历日)%8，下卦=(上式+时支序)%8，动爻=总数%6，余 0 取 8/6",
        },
        "upper": XIAN_TIAN[upper_num],
        "lower": XIAN_TIAN[lower_num],
        "moving": moving,
    }


def _from_numbers(numbers):
    need(len(numbers) in (2, 3), "数字起卦需要 2 个或 3 个数，收到 %d 个" % len(numbers))
    values = [int(item) for item in numbers]
    need(all(value > 0 for value in values), "起卦数字必须为正整数")
    upper_num = values[0] % 8 or 8
    lower_num = values[1] % 8 or 8
    if len(values) == 3:
        moving = values[2] % 6 or 6
        formula = "上卦=n1%8，下卦=n2%8，动爻=n3%6，余 0 取 8/6（三数法）"
    else:
        moving = (values[0] + values[1]) % 6 or 6
        formula = "上卦=n1%8，下卦=n2%8，动爻=(n1+n2)%6，余 0 取 8/6（两数法）"
    return {
        "source": "numbers" if len(values) == 3 else "numbers-pair",
        "seed_data": {"numbers": values, "formula": formula},
        "upper": XIAN_TIAN[upper_num],
        "lower": XIAN_TIAN[lower_num],
        "moving": moving,
    }


def _from_direction(direction, moment):
    need(direction in DIRECTION_TRIGRAM, "方位只能是：%s" % "、".join(DIRECTION_TRIGRAM))
    upper = DIRECTION_TRIGRAM[direction]
    hour_order = core.BRANCHES.index(core.hour_branch(moment.hour, moment.minute)) + 1
    lower_num = hour_order % 8 or 8
    moving = (HOU_TIAN[upper] + hour_order) % 6 or 6
    return {
        "source": "direction",
        "seed_data": {
            "direction": direction,
            "hour_order": hour_order,
            "formula": "上卦取方位所属卦，下卦=时支序%8，动爻=(方位后天数+时支序)%6",
        },
        "upper": upper,
        "lower": XIAN_TIAN[lower_num],
        "moving": moving,
    }


# ---------------------------------------------------------------- 主流程

def analyze(moment, *, source="time", numbers=None, direction=None):
    if source == "time":
        picked = _from_time(moment)
    elif source == "numbers":
        need(numbers, "数字起卦需要 --numbers")
        picked = _from_numbers(numbers)
    elif source == "direction":
        need(direction, "方位起卦需要 --direction")
        picked = _from_direction(direction, moment)
    else:
        raise InputError("起卦方式只能是 time / numbers / direction")

    upper, lower, moving = picked["upper"], picked["lower"], picked["moving"]
    origin = _hex(upper, lower)
    mutual = _mutual(origin["code"])
    changed = _changed(origin["code"], moving)

    ti, yong = (upper, lower) if moving in (1, 2, 3) else (lower, upper)
    ti_element, yong_element = TRIGRAM_ELEMENT[ti], TRIGRAM_ELEMENT[yong]
    polarity, polarity_label = _polarity(ti_element, yong_element)

    pillars = core.pillars(moment)
    month_element = core.branch_wuxing(pillars["jie_branch"])

    mutual_element_upper = TRIGRAM_ELEMENT[mutual["upper"]]
    mutual_element_lower = TRIGRAM_ELEMENT[mutual["lower"]]
    changed_element = TRIGRAM_ELEMENT[changed["upper"]]

    facts = {
        "source": picked["source"],
        "seed_data": picked["seed_data"],
        "upper": {"trigram": upper, "element": ti_element if ti == upper else yong_element,
                  "number": [k for k, v in XIAN_TIAN.items() if v == upper][0]},
        "lower": {"trigram": lower, "element": ti_element if ti == lower else yong_element,
                  "number": [k for k, v in XIAN_TIAN.items() if v == lower][0]},
        "moving_line": moving,
        "origin_hex": origin,
        "mutual_hex": mutual,
        "changed_hex": changed,
        "ti_yong": {
            "ti": ti, "ti_element": ti_element,
            "yong": yong, "yong_element": yong_element,
            "relation": polarity_label, "polarity": polarity,
            "rule": "动爻在下卦则下卦为用、上卦为体；动在上卦反之",
        },
        "season": {
            "jie_name": pillars["jie_name"],
            "jie_branch": pillars["jie_branch"],
            "ti_state": _state(month_element, ti_element),
            "yong_state": _state(month_element, yong_element),
        },
        "graph": {
            "mutual_relation": core.relation_label(ti_element, mutual_element_lower),
            "changed_relation": core.relation_label(ti_element, changed_element),
            "note": "互卦取上互五行、变卦取上卦五行与体卦相较",
        },
    }

    hits, actions = _rules(facts)
    envelope = env.build(
        "plum", facts,
        input_block={"at": moment.strftime("%Y-%m-%d %H:%M"), "tz": core.TZ_LABEL,
                     "source": picked["source"]},
        rule_hits=hits,
        verdict={"mode": "rule-bound",
                 "statements": [{"text": item["statement"], "rule_ids": [item["id"]],
                                 "basis": item["bind"]} for item in hits]},
        actions=actions,
        meta={
            "engine": "plum_casting.py@0.1.0",
            "tables": ["gua64_atlas@1"],
            "assumptions": ["体用按动爻所在卦定", "旺衰取节气月", "先天八卦数起卦"],
            "school_notes": {"mutual": "互卦另有以二至四为下、三至五为上之外的说法，本技能取通行法"},
            "unsupported": ["八字四柱", "紫微斗数"],
        },
        provenance=[
            env.proof("facts.source", "calc", "plum_casting._from_*"),
            env.proof("facts.seed_data", "calc", "plum_casting._from_*"),
            env.proof("facts.upper", "table", "data/gua64_atlas.json"),
            env.proof("facts.lower", "table", "data/gua64_atlas.json"),
            env.proof("facts.moving_line", "calc", "plum_casting._from_*"),
            env.proof("facts.origin_hex", "table", "data/gua64_atlas.json"),
            env.proof("facts.mutual_hex", "calc", "plum_casting._mutual"),
            env.proof("facts.changed_hex", "calc", "plum_casting._changed"),
            env.proof("facts.ti_yong", "calc", "plum_casting._polarity"),
            env.proof("facts.season", "calc", "calendar_core.jie_month"),
            env.proof("facts.graph", "calc", "calendar_core.wuxing_relation"),
        ],
    )
    return envelope


def _rules(facts):
    hits, actions = [], []

    def add(rule_id, bind, statement, do=None, horizon="待定"):
        classic, clause = RULES[rule_id]
        action_ref = None
        if do:
            action_ref = "AC-%d" % (len(actions) + 1)
            actions.append(env.action(action_ref, do, horizon, rule_id))
        hits.append(env.hit(rule_id, classic, clause, bind, statement, action_ref=action_ref))

    label = facts["ti_yong"]["relation"]
    mapping = {
        "体克用": ("MH-TI-KE", "体%s克用%s，事在我掌握" % (facts["ti_yong"]["ti_element"],
                                                        facts["ti_yong"]["yong_element"]),
                   "可以主动推进，节奏由自己定"),
        "用生体": ("MH-YONG-SHENG", "用%s生体%s，外力来就" % (facts["ti_yong"]["yong_element"],
                                                          facts["ti_yong"]["ti_element"]), None),
        "体用比和": ("MH-BI-HE", "体用同属%s，气类相和" % facts["ti_yong"]["ti_element"], None),
        "体生用": ("MH-TI-SHENG", "体%s生用%s，我有所耗" % (facts["ti_yong"]["ti_element"],
                                                        facts["ti_yong"]["yong_element"]),
                   "先算清这笔投入的回收周期，再决定是否加码"),
        "用克体": ("MH-YONG-KE", "用%s克体%s，事来制我" % (facts["ti_yong"]["yong_element"],
                                                       facts["ti_yong"]["ti_element"]),
                   "不要正面顶，换时间窗或换切入点"),
    }
    rule_id, statement, do = mapping[label]
    add(rule_id, ["facts.ti_yong.relation"], statement, do, "事中")

    if facts["season"]["ti_state"] in ("旺", "相"):
        add("MH-TI-WANG", ["facts.season.ti_state"],
            "体卦在%s月处%s，本身有气" % (facts["season"]["jie_branch"], facts["season"]["ti_state"]))
    elif facts["season"]["ti_state"] in ("休", "囚", "死"):
        add("MH-TI-SHUAI", ["facts.season.ti_state"],
            "体卦在%s月处%s，本身力弱" % (facts["season"]["jie_branch"], facts["season"]["ti_state"]))

    mutual_relation = facts["graph"]["mutual_relation"]
    if mutual_relation in ("生我",):
        add("MH-HU-SHENG", ["facts.graph.mutual_relation"], "互卦生体，中途得助")
    elif mutual_relation in ("克我",):
        add("MH-HU-KE", ["facts.graph.mutual_relation"], "互卦克体，中途遇阻")

    changed_relation = facts["graph"]["changed_relation"]
    if changed_relation in ("生我",):
        add("MH-BIAN-SHENG", ["facts.graph.changed_relation"], "变卦生体，结果偏顺")
    elif changed_relation in ("克我",):
        add("MH-BIAN-KE", ["facts.graph.changed_relation"], "变卦克体，结果受制")

    return hits, actions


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

    def numbers_352():
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        env_ = analyze(moment, source="numbers", numbers=[3, 5, 2])
        facts = env_["facts"]
        got = [facts["origin_hex"]["name"], facts["moving_line"], facts["ti_yong"]["ti"]]
        return got == ["火风鼎", 2, "离"], "实际 %s" % got

    check("数字 3 5 2 → 火风鼎·动2·体离", "A", numbers_352)

    def mutual_case():
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        facts = analyze(moment, source="numbers", numbers=[3, 5, 2])["facts"]
        return facts["mutual_hex"]["name"] == "泽天夬", "实际 %s" % facts["mutual_hex"]["name"]

    check("火风鼎互卦为泽天夬", "A", mutual_case)

    def changed_case():
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        facts = analyze(moment, source="numbers", numbers=[3, 5, 2])["facts"]
        return facts["changed_hex"]["name"] == "火山旅", "实际 %s" % facts["changed_hex"]["name"]

    check("火风鼎动二爻变火山旅", "A", changed_case)

    def ti_yong_rule():
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        facts = analyze(moment, source="numbers", numbers=[3, 5, 2])["facts"]
        got = [facts["ti_yong"]["relation"], facts["ti_yong"]["polarity"]]
        return got == ["用生体", "吉"], "实际 %s" % got

    check("动二爻 下卦为用 木生火", "A", ti_yong_rule)

    def time_source():
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        facts = analyze(moment, source="time")["facts"]
        seed = facts["seed_data"]
        ok = seed["year_branch_order"] == 7 and seed["lunar_month"] == 10 and seed["lunar_day"] == 7
        return ok, "年支序%s 月%s 日%s" % (seed["year_branch_order"], seed["lunar_month"], seed["lunar_day"])

    check("时间起卦取农历十月初七·午年", "A", time_source)

    def direction_source():
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        facts = analyze(moment, source="direction", direction="南")["facts"]
        return facts["upper"]["trigram"] == "离", "实际 %s" % facts["upper"]["trigram"]

    check("方位起卦 南→离", "A", direction_source)

    def mirror_rule():
        """动爻在上卦时，上卦为用、下卦为体。"""
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        facts = analyze(moment, source="numbers", numbers=[3, 5, 5])["facts"]
        ok = facts["moving_line"] == 5 and facts["ti_yong"]["ti"] == "巽"
        return ok, "动%s 体%s" % (facts["moving_line"], facts["ti_yong"]["ti"])

    check("动上卦则下卦为体", "A", mirror_rule)

    def envelope_ok():
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        env_ = analyze(moment, source="numbers", numbers=[3, 5, 2])
        problems = env.validate(env_)
        return not problems, "信封校验：%s" % ("通过" if not problems else problems)

    check("梅花信封合法", "C", envelope_ok)

    return cases
