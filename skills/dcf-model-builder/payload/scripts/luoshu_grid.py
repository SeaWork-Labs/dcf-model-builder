"""九宫飞星（玄空紫白）。

结构性要求：九宫一律以宫号 "1"–"9" 为 key，中宫是 "5"。不存在「下标 0 也当中宫」这种写法——
那样必然有一个宫位永远取不到星，原实现就是这样丢掉离宫的。

飞星不是「按顺序把星号往下排」，而是沿洛书飞序走：中5→乾6→兑7→艮8→离9→坎1→坤2→震3→巽4。
"""

import sys

sys.dont_write_bytecode = True

import calendar_core as core
import envelope_build as env
from guard_gate import need

# 宫号 → (卦名, 方位, 五行)
PALACE_ATLAS = {
    1: ("坎", "正北", "水"),
    2: ("坤", "西南", "土"),
    3: ("震", "正东", "木"),
    4: ("巽", "东南", "木"),
    5: ("中", "中宫", "土"),
    6: ("乾", "西北", "金"),
    7: ("兑", "正西", "金"),
    8: ("艮", "东北", "土"),
    9: ("离", "正南", "火"),
}

FLY_ORDER = (5, 6, 7, 8, 9, 1, 2, 3, 4)

STAR_INFO = {
    1: ("一白", "水"), 2: ("二黑", "土"), 3: ("三碧", "木"),
    4: ("四绿", "木"), 5: ("五黄", "土"), 6: ("六白", "金"),
    7: ("七赤", "金"), 8: ("八白", "土"), 9: ("九紫", "火"),
}

# 三元九运：2024–2043 为九运
PERIOD_TABLE = ((1864, 1883, 1), (1884, 1903, 2), (1904, 1923, 3),
                (1924, 1943, 4), (1944, 1963, 5), (1964, 1983, 6),
                (1984, 2003, 7), (2004, 2023, 8), (2024, 2043, 9))

# 月紫白起点：按年支三合组分三档
MONTH_BASE = {
    "子": 8, "午": 8, "卯": 8, "酉": 8,
    "辰": 5, "戌": 5, "丑": 5, "未": 5,
    "寅": 2, "申": 2, "巳": 2, "亥": 2,
}

# 三煞：年支三合局所冲之方
SAN_SHA = {
    "寅": "北方", "午": "北方", "戌": "北方",
    "申": "南方", "子": "南方", "辰": "南方",
    "巳": "东方", "酉": "东方", "丑": "东方",
    "亥": "西方", "卯": "西方", "未": "西方",
}

RULES = {
    "FX-WU-HUANG": ("《紫白诀》", "五黄所到之方宜静不宜动，忌修造动土"),
    "FX-ER-HEI": ("《紫白诀》", "二黑为病符，所到之方宜居守不宜久坐"),
    "FX-BA-BAI": ("《紫白诀》", "八白为左辅财星，所到之方宜开宜动"),
    "FX-JIU-ZI": ("《紫白诀》", "九紫为右弼喜庆之星，所到之方宜聚"),
    "FX-SAN-SHA": ("《通书》", "三煞之方忌动土修造"),
    "FX-SUI-PO": ("《通书》", "岁破之方不可兴工"),
}


def year_center(year):
    """年入中星。锚点校验：2020 七赤、2024 三碧、2026 一白。"""
    return (11 - int(year) % 9) % 9 or 9


def month_center(year_branch, jie_branch):
    """月入中星。以节气月为界：寅月为正月，逐月递减一位。"""
    base = MONTH_BASE[year_branch]
    position = (core.BRANCHES.index(jie_branch) - 2) % 12
    return ((base - position - 1) % 9) + 1


def day_center(day_idx, yang_dun):
    """日入中星。采日家紫白：阳遁甲子日一白入中，阴遁甲子日九紫入中。"""
    if yang_dun:
        return (day_idx % 9) + 1
    return ((8 - day_idx) % 9) + 1


def hour_center(day_star, hour_order, yang_dun):
    """时入中星。本技能自定口径：自日星起，阳遁顺推、阴遁逆推时辰。"""
    sign = 1 if yang_dun else -1
    return ((day_star - 1 + sign * hour_order) % 9) + 1


def build_grid(center, reverse=False):
    """由入中星铺九宫。返回 {"1": {...}, ..., "9": {...}}，九键齐备。"""
    need(1 <= center <= 9, "入中星越界：%s" % center)
    sign = -1 if reverse else 1
    grid = {}
    for step, palace in enumerate(FLY_ORDER):
        star = ((center - 1 + sign * step) % 9) + 1
        name, element = STAR_INFO[star]
        trigram, direction, _palace_element = PALACE_ATLAS[palace]
        grid[str(palace)] = {
            "star": star,
            "name": name,
            "element": element,
            "palace": trigram,
            "direction": direction,
        }
    return grid


def _period(year):
    for start, end, number in PERIOD_TABLE:
        if start <= year <= end:
            return number
    return None


def _dun(moment):
    """阳遁：冬至后至夏至前；阴遁：夏至后至冬至前。"""
    jd = core.moment_to_jd(moment)
    xiazhi = core.term_jd(moment.year, 9)
    dongzhi = core.term_jd(moment.year, 21)
    yang = jd < xiazhi or jd >= dongzhi
    return ("阳", True) if yang else ("阴", False)


def _find_palace(grid, star):
    for key, item in grid.items():
        if item["star"] == star:
            return int(key)
    return None


def analyze(moment, *, scope="year"):
    need(scope in ("year", "month", "day", "hour"), "scope 只能是 year/month/day/hour")
    pillars = core.pillars(moment)
    solar_year = pillars["solar_year"]
    year_branch = pillars["year"][1]
    jie_branch = pillars["jie_branch"]
    day_idx = core.day_index(moment)
    dun_label, yang = _dun(moment)

    centers = {
        "year": year_center(solar_year),
        "month": month_center(year_branch, jie_branch),
        "day": day_center(day_idx, yang),
        "hour": hour_center(day_center(day_idx, yang),
                            core.BRANCHES.index(core.hour_branch(moment.hour, moment.minute)),
                            yang),
    }
    grid = build_grid(centers[scope], reverse=False)

    alerts = []
    for star, rule_id in ((5, "FX-WU-HUANG"), (2, "FX-ER-HEI"),
                          (8, "FX-BA-BAI"), (9, "FX-JIU-ZI")):
        palace = _find_palace(grid, star)
        if palace is None:
            continue
        info = grid[str(palace)]
        alerts.append({
            "kind": "star_%d" % star,
            "star": info["name"],
            "palace": info["palace"],
            "direction": info["direction"],
            "rule": rule_id,
        })

    san_sha = SAN_SHA[year_branch]
    sui_po = core.BRANCH_CLASH[year_branch]
    alerts.append({"kind": "san_sha", "direction": san_sha, "rule": "FX-SAN-SHA"})
    alerts.append({
        "kind": "sui_po",
        "branch": sui_po,
        "direction": core.BRANCH_DIRECTION[sui_po],
        "rule": "FX-SUI-PO",
    })

    facts = {
        "at": moment.strftime("%Y-%m-%d %H:%M"),
        "scope": scope,
        "dun": dun_label,
        "jie": {"name": pillars["jie_name"], "branch": jie_branch},
        "center": centers,
        "grid": grid,
        "alerts": alerts,
        "year_context": {
            "solar_year": solar_year,
            "year_gz": pillars["year"],
            "tai_sui": year_branch,
            "tai_sui_direction": core.BRANCH_DIRECTION[year_branch],
            "sui_po": sui_po,
            "san_sha": san_sha,
            "period": _period(solar_year),
        },
    }

    hits, actions = _rules(facts)
    envelope = env.build(
        "luoshu", facts,
        input_block={"at": moment.strftime("%Y-%m-%d %H:%M"), "tz": core.TZ_LABEL, "scope": scope},
        rule_hits=hits,
        verdict={"mode": "rule-bound",
                 "statements": [{"text": item["statement"], "rule_ids": [item["id"]],
                                 "basis": item["bind"]} for item in hits]},
        actions=actions,
        meta={
            "engine": "luoshu_grid.py@0.1.0",
            "tables": ["lunar_grid_1900_2100@1"],
            "assumptions": [
                "年星按 (11 - 年%9) % 9 定入中，2024–2043 为九运",
                "月星以节气月为界，寅月为正月",
                "日星采日家紫白，阳遁甲子日一白入中、阴遁甲子日九紫入中",
                "时星自日星起，阳遁顺推、阴遁逆推时辰",
            ],
            "school_notes": {
                "day_hour": "日家与时家紫白流派分歧较大，本技能固定一种口径，自测只做内部自洽，不作为权威结论",
                "month": "另有以公历月取月星的做法，本技能不采用",
            },
            "unsupported": ["八字四柱", "紫微斗数"],
        },
        provenance=[
            env.proof("facts.at", "calc", "calendar_core.pillars"),
            env.proof("facts.scope", "calc", "luoshu_grid.analyze"),
            env.proof("facts.dun", "calc", "luoshu_grid._dun"),
            env.proof("facts.jie", "calc", "calendar_core.jie_month"),
            env.proof("facts.center.year", "calc", "luoshu_grid.year_center"),
            env.proof("facts.center.month", "calc", "luoshu_grid.month_center"),
            env.proof("facts.center.day", "calc", "luoshu_grid.day_center"),
            env.proof("facts.center.hour", "calc", "luoshu_grid.hour_center"),
            env.proof("facts.grid", "calc", "luoshu_grid.build_grid"),
            env.proof("facts.alerts", "rule", "luoshu_grid.RULES"),
            env.proof("facts.year_context", "calc", "calendar_core.pillars"),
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

    for index, alert in enumerate(facts["alerts"]):
        if alert["kind"] == "star_5":
            add("FX-WU-HUANG", ["facts.alerts[%d].palace" % index],
                "五黄落%s（%s），此方宜静" % (alert["palace"], alert["direction"]),
                "此方位本期不要动土、敲打或大挪家具", "本期")
        elif alert["kind"] == "star_2":
            add("FX-ER-HEI", ["facts.grid.%s.star" % _palace_key(facts, 2)],
                "二黑落%s（%s），为病符位" % (alert["palace"], alert["direction"]))
        elif alert["kind"] == "star_8":
            add("FX-BA-BAI", ["facts.grid.%s.star" % _palace_key(facts, 8)],
                "八白落%s（%s），为财星位" % (alert["palace"], alert["direction"]),
                "把常用的工作位或出入口放在此方，先做一件小事", "本期")
        elif alert["kind"] == "star_9":
            add("FX-JIU-ZI", ["facts.grid.%s.star" % _palace_key(facts, 9)],
                "九紫落%s（%s），为喜庆位" % (alert["palace"], alert["direction"]))
        elif alert["kind"] == "san_sha":
            add("FX-SAN-SHA", ["facts.year_context.san_sha"],
                "本年三煞在%s，忌动土修造" % alert["direction"])
        elif alert["kind"] == "sui_po":
            add("FX-SUI-PO", ["facts.year_context.sui_po"],
                "本年岁破在%s（%s），不宜兴工" % (alert["branch"], alert["direction"]))
    return hits, actions


def _palace_key(facts, star):
    for key, item in facts["grid"].items():
        if item["star"] == star:
            return key
    return "5"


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

    def year_centers():
        got = {year: year_center(year) for year in (2020, 2024, 2025, 2026, 2032)}
        want = {2020: 7, 2024: 3, 2025: 2, 2026: 1, 2032: 4}
        return got == want, "实际 %s" % got

    check("年入中 2020/2024/2026/2032", "A", year_centers)

    def grid_2026():
        grid = build_grid(1)
        found = {star: key for key, item in grid.items() for star in [item["star"]]}
        ok = found.get(5) == "9" and found.get(2) == "6" and found.get(9) == "4"
        return ok, "五黄在%s 二黑在%s 九紫在%s" % (found.get(5), found.get(2), found.get(9))

    check("2026 一白入中：五黄离9 二黑乾6 九紫巽4", "A", grid_2026)

    def grid_integrity():
        grid = build_grid(7)
        stars = sorted(item["star"] for item in grid.values())
        return sorted(grid) == [str(i) for i in range(1, 10)] and stars == list(range(1, 10)), \
            "键 %s 星 %s" % (sorted(grid), stars)

    check("九宫九键且星值 1–9 各一次", "A", grid_integrity)

    def month_2026():
        got = month_center("午", "亥")
        return got == 8, "实际 %s" % got

    check("2026 亥月入中八白", "A", month_2026)

    def day_jiazi():
        yang = day_center(0, True)
        yin = day_center(0, False)
        return (yang, yin) == (1, 9), "阳遁 %s / 阴遁 %s" % (yang, yin)

    check("甲子日 阳遁一白 / 阴遁九紫", "A", day_jiazi)

    def fly_sequence():
        grid = build_grid(5)
        order = [(grid[str(p)]["star"]) for p in FLY_ORDER]
        return order == [5, 6, 7, 8, 9, 1, 2, 3, 4], "实际 %s" % order

    check("五黄入中顺飞洛书序", "A", fly_sequence)

    def san_sha():
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        facts = analyze(moment)["facts"]
        ctx = facts["year_context"]
        return (ctx["san_sha"], ctx["sui_po"]) == ("北方", "子"), \
            "三煞 %s / 岁破 %s" % (ctx["san_sha"], ctx["sui_po"])

    check("2026 丙午 三煞北方 岁破在子", "A", san_sha)

    def dun_switch():
        summer = analyze(_dt.datetime(2026, 7, 1, 12, 0))["facts"]["dun"]
        winter = analyze(_dt.datetime(2026, 2, 1, 12, 0))["facts"]["dun"]
        return (summer, winter) == ("阴", "阳"), "7月 %s / 2月 %s" % (summer, winter)

    check("夏至后阴遁 冬至后阳遁", "A", dun_switch)

    def envelope_ok():
        env_ = analyze(_dt.datetime(2026, 11, 15, 14, 30))
        problems = env.validate(env_)
        return not problems, "信封校验：%s" % ("通过" if not problems else problems)

    check("飞星信封合法", "C", envelope_ok)

    return cases
