"""择吉黄历。

只做可推导的部分，不硬凑：
- 建除以节气月定，`(日支序 - 月支序) mod 12`，0=建…6=破…11=闭。
- 六黄道 / 六黑道由建除直接推出（除危定执成开为黄道，建满平破收闭为黑道），
  不用「青龙起子/起寅」这类各家不同的手推起法。
- 彭祖百忌干支两条并列输出，永不做「是否命中」的判定。原实现用「当日天干是否包含在整句里」
  来判断命中，恒为真，等于每天都报同一句忌。
- 二十八宿值日与青龙十二神值日**不输出**：前者缺可校核的历元锚点，后者起法流派不一。
  宁可少给一项，不给一项每天都是错的。
"""

import sys

sys.dont_write_bytecode = True

import datetime as _dt

import calendar_core as core
import envelope_build as env
from guard_gate import InputError, need

WEEKDAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")

RULES = {
    "AL-OFFICER-YI": ("《协纪辨方书》体系", "建除所值之日各有宜事"),
    "AL-OFFICER-JI": ("《协纪辨方书》体系", "建除所值之日各有忌事"),
    "AL-ROAD": ("通书传统", "六黄道日百事较顺，六黑道日宜守"),
    "AL-CLASH": ("通书传统", "日支所冲之生肖，是日宜避大事"),
    "AL-PENGZU": ("彭祖百忌", "六十甲子各有忌条，干支两条并列"),
    "AL-ACTIVITY": ("通书传统", "所问事项落在宜或忌之中"),
}


def _table():
    from guard_gate import load_table
    return load_table("almanac_grids.json", 3000)


def officer_of(day_branch, jie_branch):
    """建除十二神序号：0 建 … 6 破 … 11 闭。"""
    return (core.BRANCHES.index(day_branch) - core.BRANCHES.index(jie_branch)) % 12


def analyze(moment, *, days=1, activity=None, zodiac=None):
    need(1 <= days <= 60, "查询天数应在 1–60 之间")
    table = _table()
    officers = table["jianchu"]
    pengzu = table["pengzu"]

    first = moment
    rows = []
    for offset in range(days):
        current = first + _dt.timedelta(days=offset)
        row = _one_day(current, officers, pengzu, zodiac)
        rows.append(row)

    main = rows[0]
    facts = dict(main)
    facts.pop("_moment")
    if days > 1:
        facts["range"] = [{key: value for key, value in row.items() if key != "_moment"} for row in rows]
    facts["activity_check"] = _check_activity(activity, main) if activity else None

    hits, actions = _rules(facts, activity)
    envelope = env.build(
        "almanac", facts,
        input_block={"at": moment.strftime("%Y-%m-%d %H:%M"), "tz": core.TZ_LABEL,
                     "days": days, "activity": activity, "zodiac": zodiac},
        rule_hits=hits,
        verdict={"mode": "rule-bound",
                 "statements": [{"text": item["statement"], "rule_ids": [item["id"]],
                                 "basis": item["bind"]} for item in hits]},
        actions=actions,
        meta={
            "engine": "almanac_day.py@0.1.0",
            "tables": ["almanac_grids@1", "lunar_grid_1900_2100@1"],
            "assumptions": [
                "建除以节气月定，不以公历月定",
                "黄黑道由建除推导，非青龙十二神值日",
                "彭祖百忌干支两条并列，不判定命中",
            ],
            "school_notes": {
                "jianchu_yi_ji": "各通书宜忌条目略有出入，本表取通行说法",
                "not_included": "二十八宿值日与青龙十二神值日不在本技能范围内，原因见 data/almanac_grids.json",
            },
            "unsupported": ["八字四柱", "紫微斗数", "二十八宿值日", "青龙十二神值日"],
        },
        provenance=[
            env.proof("facts.date", "calc", "calendar_core.pillars"),
            env.proof("facts.weekday", "calc", "datetime"),
            env.proof("facts.day_gz", "calc", "calendar_core.day_gz"),
            env.proof("facts.jie", "calc", "calendar_core.jie_month"),
            env.proof("facts.officer", "table", "data/almanac_grids.json"),
            env.proof("facts.clash", "calc", "calendar_core.BRANCH_CLASH"),
            env.proof("facts.pengzu", "table", "data/almanac_grids.json"),
            env.proof("facts.hours", "calc", "almanac_day._hours"),
            env.proof("facts.range", "calc", "almanac_day.analyze"),
            env.proof("facts.activity_check", "rule", "almanac_day._check_activity"),
            env.proof("facts.zodiac_hit", "calc", "almanac_day._one_day"),
        ],
    )
    return envelope


def _one_day(current, officers, pengzu, zodiac):
    pillars = core.pillars(current.replace(hour=12, minute=0))
    day_gz = pillars["day"]
    day_branch = day_gz[1]
    jie_branch = pillars["jie_branch"]
    index = officer_of(day_branch, jie_branch)
    officer = officers[index]
    clash_branch = core.BRANCH_CLASH[day_branch]
    clash_zodiac = core.ZODIAC[core.BRANCHES.index(clash_branch)]

    row = {
        "date": current.strftime("%Y-%m-%d"),
        "weekday": WEEKDAYS[current.weekday()],
        "day_gz": day_gz,
        "jie": {"name": pillars["jie_name"], "branch": jie_branch},
        "officer": {
            "name": officer["officer"],
            "index": index,
            "road": officer["road"],
            "note": officer["note"],
            "yi": officer["yi"],
            "ji": officer["ji"],
        },
        "clash": {
            "branch": clash_branch,
            "zodiac": clash_zodiac,
            "direction": core.BRANCH_DIRECTION[clash_branch],
        },
        "pengzu": {
            "stem_line": pengzu["stem"][day_gz[0]],
            "branch_line": pengzu["branch"][day_branch],
            "note": "两条并列给出，是否犯忌请自行判断；本技能不做命中判定",
        },
        "hours": _hours(current, day_gz),
        "zodiac_hit": bool(zodiac and zodiac == clash_zodiac),
        "_moment": current,
    }
    return row


def _hours(current, day_gz):
    out = []
    day_branch = day_gz[1]
    for branch in core.BRANCHES:
        stem = core.hour_gz_of(day_gz[0], branch)[0]
        if branch == day_branch:
            relation, mark = "同时支", "平"
        elif core.is_clash(day_branch, branch):
            relation, mark = "冲日支", "慎"
        elif core.is_combine(day_branch, branch):
            relation, mark = "合日支", "吉"
        else:
            relation, mark = "无关", "平"
        out.append({
            "branch": branch,
            "range": core.BRANCH_HOUR_RANGE[branch],
            "gz": stem + branch,
            "relation": relation,
            "mark": mark,
        })
    return out


def _check_activity(activity, main):
    yi = main["officer"]["yi"]
    ji = main["officer"]["ji"]
    matched_yi = [item for item in yi if item in activity or activity in item]
    matched_ji = [item for item in ji if item in activity or activity in item]
    if matched_ji:
        verdict = "忌"
        basis = "所问事项落在当日忌条：%s" % "、".join(matched_ji)
    elif matched_yi:
        verdict = "宜"
        basis = "所问事项落在当日宜条：%s" % "、".join(matched_yi)
    else:
        verdict = "平"
        basis = "建除条目未直接涉及所问事项，需结合具体时辰与他人属相另看"
    return {"activity": activity, "verdict": verdict, "basis": basis,
            "yi": yi, "ji": ji}


def _rules(facts, activity):
    hits, actions = [], []
    officer = facts["officer"]

    def add(rule_id, bind, statement, do=None, horizon="当日"):
        classic, clause = RULES[rule_id]
        action_ref = None
        if do:
            action_ref = "AC-%d" % (len(actions) + 1)
            actions.append(env.action(action_ref, do, horizon, rule_id))
        hits.append(env.hit(rule_id, classic, clause, bind, statement, action_ref=action_ref))

    add("AL-OFFICER-YI", ["facts.officer.yi"],
        "%s日建除值「%s」，宜：%s" % (facts["day_gz"], officer["name"], "、".join(officer["yi"])))
    add("AL-OFFICER-JI", ["facts.officer.ji"],
        "%s日建除值「%s」，忌：%s" % (facts["day_gz"], officer["name"], "、".join(officer["ji"])))
    add("AL-ROAD", ["facts.officer.road"],
        "是日为%s（建除「%s」）%s" % (
            officer["road"], officer["name"],
            "，宜行不宜守" if officer["road"] == "黄道" else "，宜守不宜行"),
        "把需要推进的事放到黄道日，黑道日只做整理与收尾" if officer["road"] == "黑道" else None,
        "当日")

    add("AL-CLASH", ["facts.clash.zodiac"],
        "日支%s冲%s，属%s者当日宜避大事" % (
            facts["clash"]["branch"], facts["clash"]["zodiac"], facts["clash"]["zodiac"]))

    add("AL-PENGZU", ["facts.pengzu.stem_line", "facts.pengzu.branch_line"],
        "彭祖百忌：%s；%s" % (facts["pengzu"]["stem_line"], facts["pengzu"]["branch_line"]))

    check = facts.get("activity_check")
    if check:
        add("AL-ACTIVITY", ["facts.activity_check.verdict"],
            "「%s」在当日判为「%s」：%s" % (check["activity"], check["verdict"], check["basis"]),
            "换到建除为「成」「开」「定」的日子再办" if check["verdict"] == "忌" else None, "择日")

    return hits, actions


# ---------------------------------------------------------------- 自测

def selftest():
    cases = []

    def check(name, grade, fn):
        try:
            ok, detail = fn()
        except Exception as exc:  # noqa: BLE001
            ok, detail = False, "%s: %s" % (type(exc).__name__, exc)
        cases.append({"name": name, "grade": grade, "ok": bool(ok), "detail": detail})

    def breach():
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        facts = analyze(moment)["facts"]
        got = [facts["officer"]["name"], facts["officer"]["index"], facts["officer"]["road"]]
        return got == ["破", 6, "黑道"], "实际 %s" % got

    check("2026-11-15 亥月巳日 建除值破·黑道", "A", breach)

    def clash():
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        facts = analyze(moment)["facts"]
        return facts["clash"]["zodiac"] == "猪" and facts["clash"]["branch"] == "亥", \
            "冲 %s（%s）" % (facts["clash"]["branch"], facts["clash"]["zodiac"])

    check("癸巳日冲亥·属猪", "A", clash)

    def pengzu_pair():
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        facts = analyze(moment)["facts"]
        got = [facts["pengzu"]["stem_line"], facts["pengzu"]["branch_line"]]
        want = ["癸不词讼理弱敌强", "巳不远行财物伏藏"]
        return got == want, "实际 %s" % got

    check("癸巳日彭祖干支双条", "A", pengzu_pair)

    def breach_truth():
        """建除为破 ⟺ 日支冲月建；建除为建 ⟺ 日支同月建。"""
        bad = []
        for offset in range(0, 400, 3):
            moment = _dt.datetime(2026, 1, 1) + _dt.timedelta(days=offset)
            facts = analyze(moment)["facts"]
            day_branch = facts["day_gz"][1]
            jie_branch = facts["jie"]["branch"]
            name = facts["officer"]["name"]
            if (name == "破") != core.is_clash(day_branch, jie_branch):
                bad.append(("%s 破判据" % facts["date"], name))
            if (name == "建") != (day_branch == jie_branch):
                bad.append(("%s 建判据" % facts["date"], name))
        return not bad, "400 天内不一致 %d 处 %s" % (len(bad), bad[:3])

    check("建除为破 ⟺ 日支冲月建", "B", breach_truth)

    def all_twelve():
        seen = set()
        for offset in range(60):
            moment = _dt.datetime(2026, 1, 1) + _dt.timedelta(days=offset)
            seen.add(analyze(moment)["facts"]["officer"]["name"])
        return len(seen) == 12, "60 天内出现 %d 个建除神" % len(seen)

    check("六十日内建除十二神齐现", "B", all_twelve)

    def hours_marks():
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        facts = analyze(moment)["facts"]
        marks = {item["branch"]: item["mark"] for item in facts["hours"]}
        ok = len(facts["hours"]) == 12 and marks["巳"] == "平" and marks["申"] == "吉" and marks["亥"] == "慎"
        return ok, "巳%s 申%s 亥%s" % (marks.get("巳"), marks.get("申"), marks.get("亥"))

    check("十二时辰 合日支为吉 冲日支为慎", "A", hours_marks)

    def activity():
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        facts = analyze(moment, activity="签约")["facts"]
        return facts["activity_check"]["verdict"] == "忌", \
            "签约判为 %s" % facts["activity_check"]["verdict"]

    check("破日签约判忌", "A", activity)

    def range_mode():
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        facts = analyze(moment, days=7)["facts"]
        return len(facts["range"]) == 7, "返回 %d 天" % len(facts["range"])

    check("七天区间输出", "A", range_mode)

    def envelope_ok():
        env_ = analyze(_dt.datetime(2026, 11, 15, 14, 30), days=3, activity="签约")
        problems = env.validate(env_)
        return not problems, "信封校验：%s" % ("通过" if not problems else problems)

    check("择吉信封合法", "C", envelope_ok)

    return cases
