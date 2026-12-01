"""统一输出信封：构造、校验、来源标注。

这个文件存在的唯一理由，是让「伪精确」在结构上无处安放：
- 信封里没有 score / rating / confidence 这类字段的位置，`validate` 会扫全树拒收。
- 每个 facts 叶子字段都必须被 provenance 覆盖，且 by 只能是五个值之一。
- 断语必须绑规则，动作必须指向断语所绑的规则；绑不上就不许出。

渲染层依赖这三条做物理分区：只有 calc 与 table 的内容能进「盘面事实」区。
"""

import sys

sys.dont_write_bytecode = True

import datetime as _dt
import hashlib
import json

from guard_gate import InputError, need

SCHEMA_VERSION = "fm-envelope/1"

BY_VALUES = ("calc", "table", "rule", "reading", "random")

BY_LABEL = {
    "calc": "可复算",
    "table": "查表",
    "rule": "传统规则",
    "reading": "演绎",
    "random": "随机取样",
}

SYSTEM_ZH = {
    "hexagram": "六爻纳甲",
    "plum": "梅花易数",
    "luoshu": "九宫飞星",
    "almanac": "择吉黄历",
    "qimen": "时家奇门",
    "tarot": "塔罗",
    "sky": "西方星盘",
    "numeral": "数字命理",
}

# 结构上禁止出现的键名（大小写不敏感）。这不是风格偏好，是硬约束：
# 一个分数一旦进了信封，早晚会被当成预测效力来读。
FORBIDDEN_KEYS = (
    "score", "scores", "rating", "ratings", "confidence", "probability",
    "percentile", "hitrate", "stars", "grade", "fortune_score", "luck_score",
)

_VERDICT_MODES = ("rule-bound", "reading-only")


def stamp(moment=None):
    moment = moment or _dt.datetime.now().replace(microsecond=0)
    return moment


def build(system, facts, *, input_block=None, rule_hits=None, verdict=None,
          actions=None, meta=None, provenance=None, generated_at=None, run_id=None,
          prose=None):
    """组装信封。调用方只需给 facts 与 provenance，其余给合理默认。

    `prose` 是给人看的正文，由写作层填：一句总断、现在什么形状、分维度、收尾。
    没有 prose 时信封仍然合法——机器读得懂，只是没人看得懂，渲染层会如实提示。
    """
    need(system in SYSTEM_ZH, "未知体系：%s" % system)
    moment = stamp(generated_at)

    rule_hits = list(rule_hits or [])
    actions = list(actions or [])
    provenance = list(provenance or [])

    if verdict is None:
        verdict = {
            "mode": "rule-bound" if rule_hits else "reading-only",
            "statements": [],
        }

    if run_id is None:
        seed = json.dumps([system, facts, input_block], ensure_ascii=False, sort_keys=True)
        digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:6]
        run_id = "fm-%s-%s-%s" % (moment.strftime("%Y%m%dT%H%M%S"), system, digest)

    meta = dict(meta or {})
    meta.setdefault("schema", SCHEMA_VERSION)
    meta.setdefault("tz", "北京时间")
    meta.setdefault("unsupported", ["八字四柱", "紫微斗数"])
    meta.setdefault("assumptions", [])

    return {
        "schema_version": SCHEMA_VERSION,
        "system": system,
        "system_zh": SYSTEM_ZH[system],
        "run_id": run_id,
        "generated_at": moment.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "input": dict(input_block or {}),
        "facts": facts,
        "rule_hits": rule_hits,
        "verdict": verdict,
        "prose": _normalize_prose(prose),
        "actions": actions,
        "meta": meta,
        "provenance": provenance,
    }


PROSE_FIELDS = ("headline", "shape", "facets", "closing")


def _normalize_prose(prose):
    """正文四段：一句总断 / 现在什么形状 / 分维度 / 收尾。缺的留空，不硬凑。"""
    if not prose:
        return {"headline": "", "shape": "", "facets": [], "closing": ""}
    need(isinstance(prose, dict), "prose 必须是对象")
    out = {
        "headline": str(prose.get("headline") or "").strip(),
        "shape": str(prose.get("shape") or "").strip(),
        "facets": [],
        "closing": str(prose.get("closing") or "").strip(),
    }
    for item in prose.get("facets") or []:
        need(isinstance(item, dict) and item.get("name") and item.get("text"),
             "prose.facets 每项都要有 name 与 text")
        out["facets"].append({"name": str(item["name"]).strip(),
                              "text": str(item["text"]).strip()})
    return out


def has_prose(envelope):
    prose = envelope.get("prose") or {}
    return bool(prose.get("headline") or prose.get("shape") or prose.get("facets"))


def proof(field, by, ref):
    need(by in BY_VALUES, "来源标注非法：%s" % by)
    return {"field": field, "by": by, "ref": ref}


def hit(rule_id, classic, clause, bind, statement, *, school="通行", action_ref=None):
    """构造一条规则命中。classic 为空即视为「无出处」，只允许在演绎体系里出现。"""
    return {
        "id": rule_id,
        "layer": "rule",
        "classic": classic,
        "clause": clause,
        "bind": list(bind),
        "statement": statement,
        "school": school,
        "action_ref": action_ref,
    }


def statement(text, rule_ids, basis=None):
    return {"text": text, "rule_ids": list(rule_ids), "basis": list(basis or [])}


def action(action_id, do, horizon, why):
    return {"id": action_id, "do": do, "horizon": horizon, "why": why}


# ---------------------------------------------------------------- 校验

def validate(envelope):
    """返回问题列表。空列表 = 通过。"""
    problems = []

    if envelope.get("schema_version") != SCHEMA_VERSION:
        problems.append("schema_version 应为 %s" % SCHEMA_VERSION)

    system = envelope.get("system")
    if system not in SYSTEM_ZH:
        problems.append("未知体系：%s" % system)

    problems.extend(_scan_forbidden(envelope, ""))
    problems.extend(_check_prose(envelope))

    hit_ids = set()
    for index, item in enumerate(envelope.get("rule_hits") or []):
        where = "rule_hits[%d]" % index
        for key in ("id", "classic", "clause", "bind", "statement"):
            if key not in item:
                problems.append("%s 缺字段 %s" % (where, key))
        if not str(item.get("id") or "").strip():
            problems.append("%s 的 id 为空" % where)
        if not item.get("bind"):
            problems.append("%s（%s）没有 bind，无法回溯到盘面" % (where, item.get("id")))
        hit_ids.add(item.get("id"))

    verdict = envelope.get("verdict") or {}
    mode = verdict.get("mode")
    if mode not in _VERDICT_MODES:
        problems.append("verdict.mode 非法：%s" % mode)

    if mode == "reading-only" and envelope.get("rule_hits"):
        problems.append("verdict.mode 为 reading-only，但 rule_hits 非空")
    if mode == "rule-bound" and not envelope.get("rule_hits"):
        problems.append("verdict.mode 为 rule-bound，但 rule_hits 为空")

    for index, item in enumerate(verdict.get("statements") or []):
        where = "verdict.statements[%d]" % index
        ids = item.get("rule_ids") or []
        if not item.get("text"):
            problems.append("%s 缺 text" % where)
        if mode == "rule-bound":
            if not ids:
                problems.append("%s 没有绑定任何规则" % where)
            for rule_id in ids:
                if rule_id not in hit_ids:
                    problems.append("%s 引用了不存在的规则 %s" % (where, rule_id))

    declared_actions = {item.get("id") for item in envelope.get("actions") or []}
    for index, item in enumerate(envelope.get("actions") or []):
        where = "actions[%d]" % index
        for key in ("id", "do", "horizon", "why"):
            if not item.get(key):
                problems.append("%s 缺字段 %s" % (where, key))
        why = item.get("why")
        if mode == "rule-bound" and why not in hit_ids:
            problems.append("%s 的 why（%s）不是已命中的规则" % (where, why))

    for item in envelope.get("rule_hits") or []:
        ref = item.get("action_ref")
        if ref and ref not in declared_actions:
            problems.append("规则 %s 的 action_ref（%s）没有对应动作" % (item.get("id"), ref))

    for index, item in enumerate(envelope.get("provenance") or []):
        where = "provenance[%d]" % index
        if item.get("by") not in BY_VALUES:
            problems.append("%s 的 by 非法：%s" % (where, item.get("by")))
        if not item.get("field"):
            problems.append("%s 缺 field" % where)

    problems.extend(_check_coverage(envelope))
    return problems


def _check_prose(envelope):
    """正文结构校验。prose 可以整段缺失，但一旦给了就不能是半成品。"""
    if "prose" not in envelope:
        return []
    prose = envelope.get("prose")
    if prose is None:
        return []
    if not isinstance(prose, dict):
        return ["prose 必须是对象"]
    problems = []
    for key in ("headline", "shape", "closing"):
        if key in prose and prose[key] is not None and not isinstance(prose[key], str):
            problems.append("prose.%s 必须是字符串" % key)
    facets = prose.get("facets")
    if facets is not None:
        if not isinstance(facets, list):
            problems.append("prose.facets 必须是数组")
        else:
            for index, item in enumerate(facets):
                if not isinstance(item, dict) or not item.get("name") or not item.get("text"):
                    problems.append("prose.facets[%d] 需要 name 与 text" % index)
    return problems


def _scan_forbidden(node, path):
    problems = []
    if isinstance(node, dict):
        for key, value in node.items():
            lower = str(key).lower()
            if lower in FORBIDDEN_KEYS:
                problems.append("禁止字段 %s%s（信封不接受评分/置信度类字段）"
                                % (path + "." if path else "", key))
            problems.extend(_scan_forbidden(value, (path + "." if path else "") + str(key)))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            problems.extend(_scan_forbidden(value, "%s[%d]" % (path, index)))
    return problems


def _leaves(node, path, out):
    if isinstance(node, dict):
        if not node:
            out.append(path)
        for key, value in node.items():
            _leaves(value, "%s.%s" % (path, key), out)
    elif isinstance(node, list):
        if not node:
            out.append(path)
        for index, value in enumerate(node):
            _leaves(value, "%s[%d]" % (path, index), out)
    else:
        out.append(path)


def _tokens(path):
    cleaned = path.replace("[", ".").replace("]", "")
    return [part for part in cleaned.split(".") if part]


def _matches(pattern_tokens, leaf_tokens):
    """前缀匹配：`facts.slots[*].kin` 覆盖 `facts.slots[0].kin`，
    `facts.pillars` 覆盖其下所有叶子。`*` 匹配任意单段。"""
    if not pattern_tokens or len(pattern_tokens) > len(leaf_tokens):
        return False
    for pattern, leaf in zip(pattern_tokens, leaf_tokens):
        if pattern == "*":
            continue
        if pattern != leaf:
            return False
    return True


def _check_coverage(envelope):
    """facts 的每个叶子字段都必须被某条 provenance 覆盖。"""
    leaves = []
    _leaves(envelope.get("facts") or {}, "facts", leaves)
    patterns = [_tokens(item.get("field", "")) for item in envelope.get("provenance") or []]
    for pattern in patterns:
        if pattern == ["facts"]:
            return ["provenance 不允许用 facts 整体兜底，必须指到具体区块"]
    missing = []
    for leaf in leaves:
        leaf_tokens = _tokens(leaf)
        if not any(_matches(p, leaf_tokens) for p in patterns):
            missing.append(leaf)
    if missing:
        sample = "、".join(missing[:4])
        more = "" if len(missing) <= 4 else " 等 %d 处" % len(missing)
        return ["以下字段没有来源标注：%s%s" % (sample, more)]
    return []


def ensure_valid(envelope):
    problems = validate(envelope)
    if problems:
        raise InputError("信封校验未通过：\n- " + "\n- ".join(problems))
    return envelope
