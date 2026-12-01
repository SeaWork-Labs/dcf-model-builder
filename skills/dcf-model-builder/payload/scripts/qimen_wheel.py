"""时家奇门（转盘 · 拆补法）。

只做转盘派，不做飞盘派。两派的盘面不同，混着做必然自相矛盾，所以这里写死并在 school_notes 声明。

三个必须做对的地方（原实现在这三处全错）：
1. 八门、九星、八神同移一律走**后天八卦环序** 坎1→艮8→震3→巽4→离9→坤2→兑7→乾6。
   洛书飞序（中5→乾6→兑7→艮8→离9→坎1→坤2→震3→巽4）只属于飞盘派，用在转盘上整盘门星错位。
2. 三元按**符头拆补**定：以最近一个甲日或己日的地支定上中下元，一元五天（六十时辰）。
   原实现按旬首把一元压成二十天，节气内上下元切换点会系统性偏移。
3. **天禽恒随天芮**寄坤二宫，不分阴阳。原实现写成「阳遁寄坤二、阴遁寄艮八」，阴遁盘全错。

转盘的核心性质是三盘刚性同步旋转：值符星、值使门、值符神同时落到时干宫，其余按环序跟随。
因此九星与八门的相对位置在整个盘面上保持不变——这正是「转盘」与「飞盘」的分野。
"""

import sys

sys.dont_write_bytecode = True

import calendar_core as core
import envelope_build as env
from guard_gate import InputError, load_table, need

THREE_LUCKY = ("开门", "休门", "生门")
THREE_UNLUCKY = ("死门", "惊门", "伤门")

RULES = {
    "QM-JU": ("《奇门遁甲统宗》", "节气定阴阳遁与局数，三元按符头拆补"),
    "QM-ZHI-FU": ("《奇门遁甲统宗》", "值符随时干，加于时干所落之宫"),
    "QM-ZHI-SHI": ("《奇门遁甲统宗》", "值使门随之同移，与值符同宫"),
    "QM-LUCKY-DOOR": ("《奇门遁甲统宗》", "开休生为三吉门，所临之方宜用事"),
    "QM-UNLUCKY-DOOR": ("《奇门遁甲统宗》", "死惊伤为三凶门，所临之方宜避"),
    "QM-QING-LONG": ("《奇门遁甲统宗》", "地盘戊上见天盘丙，为青龙返首"),
    "QM-FEI-NIAO": ("《奇门遁甲统宗》", "地盘丙上见天盘戊，为飞鸟跌穴"),
    "QM-SAN-QI": ("《奇门遁甲统宗》", "乙丙丁为三奇，所临之宫得奇"),
}


def _tables():
    return load_table("qimen_plates.json", 3000)


def fu_tou_index(day_idx):
    """符头：最近的甲日或己日。甲己日在六十甲子中序号皆能被 5 整除。"""
    return day_idx - (day_idx % 5)


def yuan_of(branch):
    table = _tables()
    need(branch in table["yuan_rule"], "未知地支：%s" % branch)
    return table["yuan_rule"][branch]


def earth_plate(ju_number, dun):
    """地盘三奇六仪。阳遁自局数宫顺布，阴遁逆布，按宫号 1–9 循环。"""
    table = _tables()
    order = table["stem_order"]
    plates = {}
    for step, stem in enumerate(order):
        if dun == "阳":
            palace = ((ju_number - 1 + step) % 9) + 1
        else:
            palace = ((ju_number - 1 - step) % 9) + 1
        plates[stem] = palace
    return plates


def _hour_cycle_index(hour_gz):
    for index in range(60):
        if core.STEMS[index % 10] == hour_gz[0] and core.BRANCHES[index % 12] == hour_gz[1]:
            return index
    raise InputError("时柱不在六十甲子内：%s" % hour_gz)


def _palace_of_stem(plates, stem):
    need(stem in plates, "地盘查不到天干：%s" % stem)
    return plates[stem]


def analyze(moment):
    table = _tables()
    pillars = core.pillars(moment)
    day_idx = core.day_index(moment)
    day_gz = pillars["day"]
    hour_gz = pillars["hour"]

    ft_index = fu_tou_index(day_idx)
    ft_gz = core.STEMS[ft_index % 10] + core.BRANCHES[ft_index % 12]
    yuan = yuan_of(core.BRANCHES[ft_index % 12])

    term_name, term_index, term_at = core.current_term(moment)
    record = table["ju_table"][term_name]
    yuan_slot = {"上元": 0, "中元": 1, "下元": 2}[yuan]
    ju_number = record["ju"][yuan_slot]
    dun = record["dun"]

    plates = earth_plate(ju_number, dun)
    hour_index = _hour_cycle_index(hour_gz)
    xun_index = (hour_index // 10) * 10
    xun_name = core.STEMS[xun_index % 10] + core.BRANCHES[xun_index % 12]
    dun_stem = table["xun_stem"][xun_name]

    fu_palace = _palace_of_stem(plates, dun_stem)
    shi_stem = hour_gz[0]
    shi_note = None
    if shi_stem == "甲":
        # 甲遁不现于地盘。时干为甲即旬首时，值符归本位，盘面不转。
        shi_palace = fu_palace
        shi_note = "时干为甲，甲遁不现，值符归本位，盘面不转"
    else:
        shi_palace = _palace_of_stem(plates, shi_stem)

    fu_note = None
    if fu_palace == 5:
        fu_palace = 2
        fu_note = "旬首遁干落中五，天禽寄坤二，按坤二起值符"
    if shi_palace == 5:
        shi_palace = 2
        shi_note = "时干落中五，寄坤二"

    ring = table["ring"]
    shift = (ring.index(shi_palace) - ring.index(fu_palace)) % 8

    stars = table["stars"]
    doors = table["doors"]
    gods = table["gods"]

    palace_rows = {}
    for palace in (1, 2, 3, 4, 5, 6, 7, 8, 9):
        earth_stem = next((stem for stem, site in plates.items() if site == palace), None)
        row = {
            "earth_stem": earth_stem,
            "earth_star": stars[str(palace)] if palace != 5 else stars["5"],
            "heaven_stem": None,
            "heaven_star": None,
            "door": None,
            "god": None,
        }
        if palace == 5:
            row["note"] = "中五无门无神，天禽寄坤二，随天芮同宫"
        palace_rows[palace] = row

    for palace in ring:
        ring_index = ring.index(palace)
        source = ring[(ring_index - shift) % 8]
        palace_rows[palace]["heaven_star"] = stars[str(source)]
        palace_rows[palace]["heaven_stem"] = next(
            (stem for stem, site in plates.items() if site == source), None)
        palace_rows[palace]["door"] = doors[str(source)]

    for step, god in enumerate(gods):
        if dun == "阳":
            palace = ring[(ring.index(shi_palace) + step) % 8]
        else:
            palace = ring[(ring.index(shi_palace) - step) % 8]
        palace_rows[palace]["god"] = god

    ruipalace = next((p for p in ring if palace_rows[p]["heaven_star"] == "天芮"), None)
    if ruipalace is not None:
        palace_rows[ruipalace]["heaven_star_extra"] = "天禽"

    geju = []
    for palace in ring:
        row = palace_rows[palace]
        if row["earth_stem"] == "戊" and row["heaven_stem"] == "丙":
            geju.append({"id": "QM-QING-LONG", "name": "青龙返首", "palace": palace,
                         "bind": ["palace_rows.%d.earth_stem" % palace]})
        if row["earth_stem"] == "丙" and row["heaven_stem"] == "戊":
            geju.append({"id": "QM-FEI-NIAO", "name": "飞鸟跌穴", "palace": palace,
                         "bind": ["palace_rows.%d.earth_stem" % palace]})

    san_qi = [palace for palace in ring if palace_rows[palace]["heaven_stem"] in ("乙", "丙", "丁")]

    facts = {
        "at": moment.strftime("%Y-%m-%d %H:%M"),
        "day_gz": day_gz,
        "hour_gz": hour_gz,
        "fu_tou": {"gz": ft_gz, "yuan": yuan,
                   "note": table["yuan_note"]},
        "term": {"name": term_name, "index": term_index,
                 "at": term_at.strftime("%Y-%m-%d %H:%M")},
        "dun": dun,
        "ju_number": ju_number,
        "hour_xun": {"name": xun_name, "dun_stem": dun_stem},
        "zhi_fu": {
            "star": "天禽" if fu_note else stars[str(fu_palace)],
            "origin_palace": fu_palace,
            "now_palace": shi_palace,
            "note": fu_note,
        },
        "zhi_shi": {
            "door": doors[str(fu_palace)],
            "origin_palace": fu_palace,
            "now_palace": shi_palace,
            "note": shi_note,
        },
        "palace_rows": {str(key): value for key, value in palace_rows.items()},
        "geju": geju,
        "san_qi_palaces": san_qi,
        "shift": shift,
    }

    hits, actions = _rules(facts)
    envelope = env.build(
        "qimen", facts,
        input_block={"at": moment.strftime("%Y-%m-%d %H:%M"), "tz": core.TZ_LABEL,
                     "pan": "zhuan"},
        rule_hits=hits,
        verdict={"mode": "rule-bound",
                 "statements": [{"text": item["statement"], "rule_ids": [item["id"]],
                                 "basis": item["bind"]} for item in hits]},
        actions=actions,
        meta={
            "engine": "qimen_wheel.py@0.1.0",
            "tables": ["qimen_plates@1"],
            "assumptions": [
                "时家奇门，转盘派",
                "三元按符头拆补，一元五天",
                "阴阳遁以冬至、夏至分界",
                "天禽随天芮寄坤二",
                "三盘刚性同步旋转：值符星、值使门、值符神同落时干宫",
            ],
            "school_notes": {
                "pan": "飞盘派与本盘不同，本技能只做转盘",
                "yuan": "置闰法、茅山法与本盘不同，本技能只做拆补法",
                "qin": "天禽有「恒居坤二」与「随天芮同宫」两说，本技能取后者",
                "zhi_shi": "值使所加之宫派内有分歧，本技能取与时干宫同宫（转盘刚性旋转）",
            },
            "unsupported": ["八字四柱", "紫微斗数", "飞盘奇门"],
        },
        provenance=[
            env.proof("facts.at", "calc", "calendar_core.pillars"),
            env.proof("facts.day_gz", "calc", "calendar_core.day_gz"),
            env.proof("facts.hour_gz", "calc", "calendar_core.hour_gz"),
            env.proof("facts.fu_tou", "calc", "qimen_wheel.fu_tou_index"),
            env.proof("facts.term", "calc", "calendar_core.current_term"),
            env.proof("facts.dun", "table", "data/qimen_plates.json"),
            env.proof("facts.ju_number", "table", "data/qimen_plates.json"),
            env.proof("facts.hour_xun", "calc", "qimen_wheel._hour_cycle_index"),
            env.proof("facts.zhi_fu", "calc", "qimen_wheel.analyze"),
            env.proof("facts.zhi_shi", "calc", "qimen_wheel.analyze"),
            env.proof("facts.palace_rows", "calc", "qimen_wheel.earth_plate + ring rotation"),
            env.proof("facts.geju", "rule", "qimen_wheel.RULES"),
            env.proof("facts.san_qi_palaces", "calc", "qimen_wheel.analyze"),
            env.proof("facts.shift", "calc", "qimen_wheel.analyze"),
        ],
    )
    return envelope


def _rules(facts):
    hits, actions = [], []

    def add(rule_id, bind, statement, do=None, horizon="当期"):
        classic, clause = RULES[rule_id]
        action_ref = None
        if do:
            action_ref = "AC-%d" % (len(actions) + 1)
            actions.append(env.action(action_ref, do, horizon, rule_id))
        hits.append(env.hit(rule_id, classic, clause, bind, statement, action_ref=action_ref))

    add("QM-JU", ["facts.term.name", "facts.fu_tou.yuan", "facts.ju_number"],
        "%s%s，%s，%s遁%d局" % (facts["term"]["name"], facts["fu_tou"]["yuan"],
                             "符头" + facts["fu_tou"]["gz"], facts["dun"], facts["ju_number"]))

    rows = facts["palace_rows"]
    fu = facts["zhi_fu"]
    shi = facts["zhi_shi"]
    fu_row = rows[str(fu["now_palace"])]
    add("QM-ZHI-FU", ["facts.zhi_fu.star", "facts.zhi_fu.now_palace"],
        "值符%s落%s宫（%s方），上见天盘干%s" % (
            fu["star"], fu["now_palace"], _direction(fu["now_palace"]),
            fu_row["heaven_stem"] or "无"))
    add("QM-ZHI-SHI", ["facts.zhi_shi.door", "facts.zhi_shi.now_palace"],
        "值使%s同落此宫，门星同气" % shi["door"])

    door = fu_row["door"]
    if door in THREE_LUCKY:
        add("QM-LUCKY-DOOR", ["facts.palace_rows.%d.door" % fu["now_palace"]],
            "此宫得%s，为三吉门之一" % door,
            "把要推进的事放到这个方位去做", "当期")
    elif door in THREE_UNLUCKY:
        add("QM-UNLUCKY-DOOR", ["facts.palace_rows.%d.door" % fu["now_palace"]],
            "此宫得%s，为三凶门之一，宜避其锋" % door,
            "换一个吉门方位，或改期再谈", "当期")

    for item in facts["geju"]:
        add(item["id"], item["bind"],
            "%s宫成「%s」之局" % (_direction(item["palace"]), item["name"]))

    if facts["san_qi_palaces"]:
        add("QM-SAN-QI", ["facts.san_qi_palaces"],
            "三奇分布于%s" % "、".join("%s宫（%s方）" % (p, _direction(p))
                                       for p in facts["san_qi_palaces"]))

    return hits, actions


_DIRECTION = {1: "正北", 2: "西南", 3: "正东", 4: "东南", 5: "中",
              6: "西北", 7: "正西", 8: "东北", 9: "正南"}


def _direction(palace):
    return _DIRECTION.get(palace, "未知")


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

    def winter_solstice():
        table = _tables()
        return table["ju_table"]["冬至"] == {"dun": "阳", "ju": [1, 7, 4]}, \
            "实际 %s" % table["ju_table"]["冬至"]

    check("冬至上元阳遁一局", "A", winter_solstice)

    def summer_solstice():
        table = _tables()
        return table["ju_table"]["夏至"] == {"dun": "阴", "ju": [9, 3, 6]}, \
            "实际 %s" % table["ju_table"]["夏至"]

    check("夏至上元阴遁九局", "A", summer_solstice)

    def ju_table_shape():
        table = _tables()
        return len(table["ju_table"]) == 24 and all(
            len(item["ju"]) == 3 for item in table["ju_table"].values()), "24 节 × 3 元"

    check("七十二局齐备", "A", ju_table_shape)

    def earth_yang_one():
        plates = earth_plate(1, "阳")
        got = {plates[stem]: stem for stem in plates}
        want = {1: "戊", 2: "己", 3: "庚", 4: "辛", 5: "壬", 6: "癸", 7: "丁", 8: "丙", 9: "乙"}
        return got == want, "实际 %s" % dict(sorted(got.items()))

    check("阳遁一局地盘", "A", earth_yang_one)

    def chart_2026():
        env_ = analyze(_dt.datetime(2026, 11, 15, 14, 30))
        facts = env_["facts"]
        got = [facts["dun"], facts["ju_number"], facts["fu_tou"]["yuan"],
               facts["fu_tou"]["gz"], facts["hour_xun"]["name"], facts["zhi_fu"]["star"]]
        want = ["阴", 3, "下元", "己丑", "甲寅", "天柱"]
        return got == want, "实际 %s" % got

    check("2026-11-15 14:30 阴遁三局·下元·符头己丑·值符天柱", "A", chart_2026)

    def three_plate_integrity():
        problems = []
        base = _dt.datetime(2026, 1, 1)
        for offset in range(0, 40):
            moment = base + _dt.timedelta(days=offset * 9, hours=3)
            facts = analyze(moment)["facts"]
            rows = facts["palace_rows"]
            ring = _tables()["ring"]
            for palace in ring:
                row = rows[str(palace)]
                if not row["heaven_star"] or not row["door"] or not row["god"]:
                    problems.append((facts["at"], palace, "缺项"))
            stems = [rows[str(p)]["earth_stem"] for p in range(1, 10)]
            if sorted(stems) != sorted("戊己庚辛壬癸丁丙乙"):
                problems.append((facts["at"], "地盘干不齐"))
        return not problems, "40 盘校验，问题 %d 处 %s" % (len(problems), problems[:3])

    check("每盘 8 宫星门神齐备、地盘九干不重", "A", three_plate_integrity)

    def qin_with_rui():
        bad = []
        base = _dt.datetime(2026, 3, 1)
        for offset in range(0, 30):
            moment = base + _dt.timedelta(days=offset * 3, hours=5)
            rows = analyze(moment)["facts"]["palace_rows"]
            rui = [p for p, row in rows.items() if row["heaven_star"] == "天芮"]
            qin = [p for p, row in rows.items() if row.get("heaven_star_extra") == "天禽"]
            if rui != qin:
                bad.append((moment.strftime("%Y-%m-%d"), rui, qin))
        return not bad, "30 盘校验，天禽与天芮不同宫 %d 处" % len(bad)

    check("天禽恒随天芮同宫", "B", qin_with_rui)

    def fu_at_shi_stem():
        """值符星必落时干宫。这是转盘的定义性质。"""
        bad = []
        base = _dt.datetime(2026, 5, 1)
        for offset in range(0, 24):
            moment = base + _dt.timedelta(hours=offset * 7)
            facts = analyze(moment)["facts"]
            rows = facts["palace_rows"]
            now = facts["zhi_fu"]["now_palace"]
            if rows[str(now)]["heaven_star"] not in (facts["zhi_fu"]["star"], "天芮"):
                bad.append(facts["at"])
        return not bad, "24 盘校验，值符离位 %d 处" % len(bad)

    check("值符随时干落宫", "B", fu_at_shi_stem)

    def envelope_ok():
        env_ = analyze(_dt.datetime(2026, 11, 15, 14, 30))
        problems = env.validate(env_)
        return not problems, "信封校验：%s" % ("通过" if not problems else problems)

    check("奇门信封合法", "C", envelope_ok)

    return cases
