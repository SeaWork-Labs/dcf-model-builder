"""塔罗。

塔罗没有确定性计算层——抽牌是随机取样。所以这个模块的诚实做法是：
把随机**做成可复算的**，而不是假装它算出了什么。

- seed = sha256(问题 + 时间 + 可选盐)，洗牌用 Fisher–Yates 定序，seed 写进 facts，
  用户凭 seed 可以完全复现同一牌阵与正逆位。标 by=random，不标 calc。
- 正逆位由 seed 派生，约半数，不用隐式随机状态。
- 78 张不重复；抽数超过 78 直接报错，不静默循环。
- 只给关键词组合与位置语义，不做「牌阵能量指数」这类伪精确产物。
"""

import sys

sys.dont_write_bytecode = True

import hashlib
import json
import random

import envelope_build as env
from guard_gate import InputError, load_table, need

RULES = {
    "TR-POS": ("塔罗通行牌义体系", "牌义随所处位置与正逆位而变"),
    "TR-COVERAGE": ("塔罗通行牌义体系", "牌阵花色与大阿卡纳占比构成整体基调"),
}

SUIT_LABEL = {"major": "大阿卡纳", "wands": "权杖", "cups": "圣杯",
              "swords": "宝剑", "pentacles": "星币"}


def _deck():
    return load_table("tarot_deck78.json", 20000)


def make_seed(question, at, salt=""):
    raw = "%s|%s|%s" % (question or "", at, salt or "")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def shuffle_deck(seed):
    """Fisher–Yates 定序。同 seed 必得同序。"""
    deck = list(_deck()["cards"])
    rng = random.Random(int(seed, 16))
    for index in range(len(deck) - 1, 0, -1):
        swap = rng.randrange(index + 1)
        deck[index], deck[swap] = deck[swap], deck[index]
    return deck


def _orientation(seed, index):
    rng = random.Random(int(seed, 16) ^ (index + 1) * 0x9E3779B1)
    return "reversed" if rng.random() < 0.5 else "upright"


def draw(*, at, question=None, spread="three", seed=None, salt="", cards=None):
    table = _deck()
    need(spread in table["spreads"], "未知牌阵：%s（可用：%s）" % (spread, "、".join(table["spreads"])))
    spec = table["spreads"][spread]
    positions = spec["positions"]
    count = len(positions)

    if cards:
        need(len(cards) == count, "%s 需要 %d 张牌，收到 %d 张" % (spec["name"], count, len(cards)))
        chosen = [item for item in table["cards"] if item["id"] in cards]
        need(len(chosen) == count, "指定的牌 id 有误")
        chosen = [next(item for item in table["cards"] if item["id"] == cid) for cid in cards]
    else:
        seed = seed or make_seed(question, at, salt)
        chosen = shuffle_deck(seed)[:count]

    draws = []
    for index, card in enumerate(chosen):
        if cards:
            orientation = "upright"
        else:
            orientation = _orientation(seed, index)
        draws.append({
            "pos": index + 1,
            "position": positions[index],
            "card_id": card["id"],
            "name_zh": card["name_zh"],
            "name_en": card["name_en"],
            "arcana": card["arcana"],
            "suit": card.get("suit"),
            "orientation": orientation,
            "keywords": card["reversed"] if orientation == "reversed" else card["upright"],
            "by": "random" if not cards else "table",
        })

    coverage = {"major": 0, "wands": 0, "cups": 0, "swords": 0, "pentacles": 0, "reversed": 0}
    for item in draws:
        key = "major" if item["arcana"] == "major" else item["suit"]
        coverage[key] += 1
        if item["orientation"] == "reversed":
            coverage["reversed"] += 1

    facts = {
        "at": at,
        "spread": {"id": spread, "name": spec["name"], "positions": positions},
        "shuffle": {"algo": "sha256-seed + fisher-yates", "seed": seed if not cards else None,
                    "replayable": not bool(cards)},
        "draws": draws,
        "coverage": coverage,
        "direction": _direction(coverage, len(draws)),
    }

    hits, actions = _rules(facts)
    envelope = env.build(
        "tarot", facts,
        input_block={"at": at, "spread": spread, "question": question or "", "salt": salt or ""},
        rule_hits=hits,
        verdict={"mode": "rule-bound",
                 "statements": [{"text": item["statement"], "rule_ids": [item["id"]],
                                 "basis": item["bind"]} for item in hits]},
        actions=actions,
        meta={
            "engine": "tarot_spread.py@0.1.0",
            "tables": ["tarot_deck78@1"],
            "assumptions": [
                "抽牌为随机取样，非计算",
                "seed 由问题与时间派生，同 seed 复现同一牌阵",
                "逆位由 seed 派生，约半数",
            ],
            "school_notes": {
                "system": "塔罗，西洋牌阵体系",
                "meaning": "牌义为自撰关键词，参考通行体系，不抄手册原文",
                "no_index": "不输出牌阵能量指数或吉凶分",
            },
            "unsupported": ["八字四柱", "紫微斗数", "塔罗日运推送"],
        },
        provenance=[
            env.proof("facts.at", "calc", "tarot_spread.draw"),
            env.proof("facts.spread", "table", "data/tarot_deck78.json"),
            env.proof("facts.shuffle", "random", "tarot_spread.make_seed"),
            env.proof("facts.draws", "random", "tarot_spread.shuffle_deck"),
            env.proof("facts.coverage", "calc", "tarot_spread.draw"),
            env.proof("facts.direction", "rule", "tarot_spread._direction"),
        ],
    )
    return envelope


def _direction(coverage, total):
    major = coverage["major"]
    notes = []
    if major * 2 >= total:
        notes.append("大阿卡纳占比过半，议题偏结构性，不是一时一事")
    if coverage["reversed"] * 2 > total:
        notes.append("逆位过半，牌面多指向内转或未展开的部分")
    if coverage["swords"] >= 2:
        notes.append("宝剑偏多，冲突与判断的成色重")
    if coverage["cups"] >= 2:
        notes.append("圣杯偏多，情绪与关系是主线")
    if not notes:
        notes.append("牌面分布均衡，宜按位置逐张看")
    return notes


def _rules(facts):
    hits, actions = [], []

    def add(rule_id, bind, statement, do=None, horizon="待定"):
        classic, clause = RULES[rule_id]
        action_ref = None
        if do:
            action_ref = "AC-%d" % (len(actions) + 1)
            actions.append(env.action(action_ref, do, horizon, rule_id))
        hits.append(env.hit(rule_id, classic, clause, bind, statement, action_ref=action_ref))

    for index, item in enumerate(facts["draws"]):
        add("TR-POS", ["facts.draws[%d].orientation" % index, "facts.draws[%d].keywords" % index],
            "%s位是%s%s（%s）：%s" % (
                item["position"], item["name_zh"],
                "·逆位" if item["orientation"] == "reversed" else "·正位",
                item["name_en"], "、".join(item["keywords"])))

    add("TR-COVERAGE", ["facts.coverage"],
        "；".join(facts["direction"]),
        "先按牌面分布定基调，再回到具体那张牌的动词上", "本次")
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

    def deck_shape():
        cards = _deck()["cards"]
        ids = {card["id"] for card in cards}
        suits = {}
        for card in cards:
            suits[card.get("suit", "major")] = suits.get(card.get("suit", "major"), 0) + 1
        return len(cards) == 78 and len(ids) == 78 and suits.get("major") == 22 \
            and all(suits[s] == 14 for s in ("wands", "cups", "swords", "pentacles")), \
            "共 %d 张，分布 %s" % (len(cards), suits)

    check("78 张 = 22 大阿 + 4 花色各 14", "A", deck_shape)

    def replay():
        first = draw(at="2026-11-15 14:30", question="这个项目能签吗", seed="abc123")["facts"]["draws"]
        second = draw(at="2026-11-15 14:30", question="这个项目能签吗", seed="abc123")["facts"]["draws"]
        return [c["card_id"] for c in first] == [c["card_id"] for c in second] and \
            [c["orientation"] for c in first] == [c["orientation"] for c in second], "同 seed 复现"

    check("同 seed 必复现同一牌阵", "A", replay)

    def no_duplicate():
        facts = draw(at="2026-11-15 14:30", question="x", spread="celtic10")["facts"]
        ids = [item["card_id"] for item in facts["draws"]]
        return len(ids) == len(set(ids)) == 10, "抽 %d 张，去重后 %d 张" % (len(ids), len(set(ids)))

    check("十张牌阵无重复", "A", no_duplicate)

    def reverse_rate():
        total = 0
        reversed_count = 0
        for index in range(1000):
            seed = make_seed("q%d" % index, "2026-11-15 14:30")
            facts = draw(at="2026-11-15 14:30", question="q%d" % index, spread="three", seed=seed)["facts"]
            total += len(facts["draws"])
            reversed_count += facts["coverage"]["reversed"]
        rate = reversed_count / total
        return 0.45 <= rate <= 0.55, "逆位率 %.3f（1000 次抽样）" % rate

    check("逆位率 45–55%", "A", reverse_rate)

    def spread_mismatch():
        try:
            draw(at="2026-11-15 14:30", question="x", spread="three", cards=["M00", "M01"])
        except InputError:
            return True, "正确报错"
        return False, "未报错"

    check("抽牌数与牌阵不符时报错", "A", spread_mismatch)

    def envelope_ok():
        env_ = draw(at="2026-11-15 14:30", question="x", spread="cross5")
        problems = env.validate(env_)
        return not problems, "信封校验：%s" % ("通过" if not problems else problems)

    check("塔罗信封合法", "C", envelope_ok)

    return cases
