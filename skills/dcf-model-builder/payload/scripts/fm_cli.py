"""统一入口：子命令分发、自测、包体闸门。

用法：
    python -B scripts/fm_cli.py cal --at "2026-11-15 14:30"
    python -B scripts/fm_cli.py selftest [cal|hexagram|plum|...]
    python -B scripts/fm_cli.py check-package [--strict]

自测分三级：
    A 外部权威可核 —— 必须全绿，红了就是算错
    B 内部自洽 —— 允许红，但必须在输出里显式记录
    C 只验契约 —— 不验数值，只验信封结构
"""

import sys

sys.dont_write_bytecode = True

import datetime as _dt
import json
import os
import re

import calendar_core as core
import envelope_build as env
from guard_gate import (
    DATA_DIR, GateError, InputError, PKG_ROOT, SCRIPT_DIR, TPL_DIR,
    TABLE_MIN_BYTES, emit, fail, load_table, need, parse_moment,
)

ALLOWED_DIRS = {"scripts", "data", "templates", "references"}
WRITE_ALLOWED = {"report_paint.py", "guard_gate.py", "fm_cli.py"}
CAL_PATTERNS = (r"jdn\s*\(", r"%\s*60\b", r"def\s+pillars\b")


# ---------------------------------------------------------------- 子命令

def cmd_cal(options):
    moment = parse_moment(options.get("at") or "") if options.get("at") else None
    need(moment is not None, "cal 需要 --at 指定时间，例如 --at \"2026-11-15 14:30\"")
    day_boundary = options.get("day_boundary", "zishi")

    pillars = core.pillars(moment, day_boundary)
    day_idx = core.day_index(moment, day_boundary)
    lunar = core.solar_to_lunar(moment.year, moment.month, moment.day)

    payload = {
        "kind": "calendar-facts",
        "at": moment.strftime("%Y-%m-%d %H:%M"),
        "tz": core.TZ_LABEL,
        "pillars": pillars,
        "xun": core.xun(day_idx),
        "month_break": core.month_break(pillars["jie_branch"]),
        "lunar": lunar,
        "hour_branch": core.hour_branch(moment.hour, moment.minute),
        "hour_range": core.BRANCH_HOUR_RANGE[core.hour_branch(moment.hour, moment.minute)],
        "day_boundary": day_boundary,
        "notes": [
            "年柱以立春换年，月柱以十二节换月，日柱按子初换日" if day_boundary == "zishi"
            else "日柱按 00:00 换日",
            "节气时刻由太阳视黄经定气推算，误差通常在 20 分钟内",
        ],
    }
    emit(payload)


def _at_or_now(options):
    text = options.get("at")
    if not text:
        from guard_gate import now_moment
        return now_moment()
    return parse_moment(text)


def _emit_result(payload, options, default_name):
    """默认打到 stdout；给了 --out 才落盘，且只落到用户指定目录。"""
    target = options.get("out")
    if not target:
        emit(payload)
        return
    from guard_gate import resolve_out
    path = resolve_out(target, default_name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    sys.stderr.write("已写入 %s\n" % path)


def cmd_hexagram(options):
    import hexagram_najia as engine

    moment = _at_or_now(options)
    raw = options.get("lines")
    values = [int(item) for item in str(raw).replace(",", " ").split()] if raw else None
    envelope = engine.cast(
        at=moment.strftime("%Y-%m-%d %H:%M"),
        raw=values,
        seed=options.get("seed"),
        topic=options.get("topic"),
        use=options.get("use"),
        gender=options.get("gender"),
        question=options.get("question"),
        day_boundary=options.get("day_boundary", "zishi"),
    )
    _emit_result(envelope, options, "hexagram.json")


def cmd_plum(options):
    import plum_casting as engine

    moment = _at_or_now(options)
    numbers = None
    if options.get("numbers"):
        numbers = [int(item) for item in str(options["numbers"]).replace(",", " ").split()]
    source = options.get("source") or ("numbers" if numbers else
                                       "direction" if options.get("direction") else "time")
    envelope = engine.analyze(moment, source=source, numbers=numbers,
                              direction=options.get("direction"))
    _emit_result(envelope, options, "plum.json")


def cmd_luoshu(options):
    import luoshu_grid as engine

    moment = _at_or_now(options)
    envelope = engine.analyze(moment, scope=options.get("scope", "year"))
    _emit_result(envelope, options, "luoshu.json")


def cmd_almanac(options):
    import almanac_day as engine

    moment = _at_or_now(options)
    days = int(options.get("days", 1))
    envelope = engine.analyze(moment, days=days, activity=options.get("activity"),
                              zodiac=options.get("zodiac"))
    _emit_result(envelope, options, "almanac.json")


def cmd_qimen(options):
    import qimen_wheel as engine

    moment = _at_or_now(options)
    envelope = engine.analyze(moment)
    _emit_result(envelope, options, "qimen.json")


def cmd_numeral(options):
    import numeral_glance as engine

    birth = options.get("birth")
    need(birth, "numeral 需要 --birth，例如 --birth 1990-05-15")
    parts = str(birth).replace("/", "-").split("-")
    need(len(parts) == 3, "生日格式应为 1990-05-15")
    envelope = engine.analyze(int(parts[0]), int(parts[1]), int(parts[2]),
                              note=options.get("note"))
    _emit_result(envelope, options, "numeral.json")


def cmd_tarot(options):
    import tarot_spread as engine

    moment = _at_or_now(options)
    cards = None
    if options.get("cards"):
        cards = [item.strip() for item in str(options["cards"]).replace(",", " ").split()]
    envelope = engine.draw(
        at=moment.strftime("%Y-%m-%d %H:%M"),
        question=options.get("question"),
        spread=options.get("spread", "three"),
        seed=options.get("seed"),
        salt=options.get("salt") or "",
        cards=cards,
    )
    _emit_result(envelope, options, "tarot.json")


def cmd_sky(options):
    import sky_wheel as engine

    moment = _at_or_now(options)
    envelope = engine.analyze(
        moment,
        latitude=float(options.get("lat", 31.23)),
        longitude=float(options.get("lon", 121.47)),
        tz=float(options.get("tz", 8.0)),
        houses=options.get("houses", "whole"),
    )
    _emit_result(envelope, options, "sky.json")


def cmd_render(options):
    import report_paint as painter

    source = options.get("in") or options.get("input")
    need(source, "render 需要 --in 指定信封 JSON")
    need(os.path.isfile(source), "文件不存在：%s" % source)
    with open(source, "r", encoding="utf-8") as fh:
        payload = json.load(fh)
    prose_path = options.get("prose")
    if prose_path:
        need(os.path.isfile(prose_path), "正文文件不存在：%s" % prose_path)
        with open(prose_path, "r", encoding="utf-8") as fh:
            payload["prose"] = json.load(fh)
    path = painter.render(payload, options.get("out"), theme=options.get("theme"))
    sys.stderr.write("已写入 %s\n" % path)


def cmd_lint(options):
    import prose_guard as guard

    source = options.get("in") or options.get("input")
    need(source, "lint 需要 --in 指定待检文件")
    from guard_gate import resolve_out  # noqa: F401 - 保持导入一致性
    need(os.path.isfile(source), "文件不存在：%s" % source)
    with open(source, "r", encoding="utf-8") as fh:
        raw = fh.read()

    if raw.lstrip().startswith("{"):
        payload = json.loads(raw)
        findings = guard.lint_envelope(payload, strict=options.get("strict"))
        findings.extend(guard.lint_text(guard.envelope_prose(payload),
                                        system=payload.get("system")))
    else:
        findings = guard.lint_text(raw, strict=options.get("strict"))

    errors, warnings = guard.summarize(findings)
    for item in findings:
        print("[%s] %s 第%d行 %s — %s" % (item["level"], item["code"],
                                          item["line"], item["snippet"], item["message"]))
    print("\n阻断 %d 条，待复核 %d 条" % (len(errors), len(warnings)))
    if errors or (options.get("strict") and warnings):
        raise SystemExit(1)


# ---------------------------------------------------------------- 自测

def _check(name, grade, fn):
    try:
        ok, detail = fn()
    except GateError as exc:
        return {"name": name, "grade": grade, "ok": False, "detail": str(exc)}
    except Exception as exc:  # noqa: BLE001 - 自测要如实报出任何异常，不吞
        return {"name": name, "grade": grade, "ok": False, "detail": "%s: %s" % (type(exc).__name__, exc)}
    return {"name": name, "grade": grade, "ok": bool(ok), "detail": detail}


def _eq(actual, expected):
    return actual == expected, "实际 %r / 期望 %r" % (actual, expected)


def _near(actual, expected, tol):
    ok = abs(actual - expected) <= tol
    return ok, "实际 %s / 期望 %s ±%s" % (round(actual, 4), expected, tol)


def _cal_cases():
    cases = []

    def day_case(text, expected):
        def run():
            moment = _dt.datetime.strptime(text, "%Y-%m-%d").replace(hour=10)
            return _eq(core.day_gz(moment), expected)
        return run

    for text, expected in (
        ("1949-10-01", "甲子"), ("2000-01-01", "戊午"),
        ("2000-01-07", "甲子"), ("2026-11-15", "癸巳"),
    ):
        cases.append(_check("日柱 %s" % text, "A", day_case(text, expected)))

    def four_pillars():
        p = core.pillars(_dt.datetime(2026, 11, 15, 14, 30))
        actual = [p["year"], p["month"], p["day"], p["hour"]]
        return _eq(actual, ["丙午", "己亥", "癸巳", "己未"])

    cases.append(_check("四柱 2026-11-15 14:30", "A", four_pillars))

    def month_branch():
        p = core.pillars(_dt.datetime(2026, 11, 15, 14, 30))
        return _eq([p["jie_name"], p["jie_branch"]], ["立冬", "亥"])

    cases.append(_check("月建取节气月", "A", month_branch))

    def xun_case():
        idx = core.day_index(_dt.datetime(2026, 11, 15, 14, 30))
        got = core.xun(idx)
        return _eq([got["head"], got["void"]], ["甲申", ["午", "未"]])

    cases.append(_check("旬首与旬空", "A", xun_case))

    def month_break_case():
        return _eq(core.month_break("亥"), "巳")

    cases.append(_check("月破 = 月建所冲", "A", month_break_case))

    def lunar_case():
        got = core.solar_to_lunar(2026, 11, 15)
        return _eq([got["month"], got["day"], got["leap"]], [10, 7, False])

    cases.append(_check("农历 2026-11-15", "A", lunar_case))

    def leap_2033():
        return _eq(core.leap_months(2033), 11)

    cases.append(_check("农历 2033 闰十一月", "A", leap_2033))

    def leap_2023():
        return _eq(core.leap_months(2023), 2)

    cases.append(_check("农历 2023 闰二月", "A", leap_2023))

    def lunar_roundtrip():
        start = _dt.date(1900, 2, 1)
        end = _dt.date(2100, 11, 1)
        cursor = start
        checked = 0
        while cursor <= end:
            lunar = core.solar_to_lunar(cursor.year, cursor.month, cursor.day)
            back = core.lunar_to_solar(lunar["year"], lunar["month"], lunar["day"], lunar["leap"])
            if back != (cursor.year, cursor.month, cursor.day):
                return False, "往返失败 %s → %s → %s" % (cursor, lunar, back)
            checked += 1
            cursor += _dt.timedelta(days=37)
        return True, "往返一致 %d 组" % checked

    cases.append(_check("农历公历双向往返", "A", lunar_roundtrip))

    def lichun():
        moment = core.term_moment(2026, 0)
        ok = moment.year == 2026 and moment.month == 2 and moment.day in (3, 4)
        return ok, "立春落 %s（应为 2026-02-04）" % moment.strftime("%Y-%m-%d %H:%M")

    cases.append(_check("2026 立春日期", "A", lichun))

    def dongzhi():
        moment = core.term_moment(2026, 21)
        ok = moment.month == 12 and 20 <= moment.day <= 22
        return ok, "冬至落 %s（应为 2026-12-21 或 22）" % moment.strftime("%Y-%m-%d %H:%M")

    cases.append(_check("2026 冬至日期", "A", dongzhi))

    def sun_longitude():
        jd = core.moment_to_jd_utc(_dt.datetime(2000, 1, 1, 20, 0))
        return _near(core.solar_apparent_longitude(jd), 280.37, 0.05)

    cases.append(_check("太阳视黄经 2000-01-01 12:00 UT", "A", sun_longitude))

    def zishi():
        before = core.day_gz(_dt.datetime(2026, 11, 15, 22, 59))
        after = core.day_gz(_dt.datetime(2026, 11, 15, 23, 0))
        return _eq([before, after], ["癸巳", "甲午"])

    cases.append(_check("子初换日进位", "A", zishi))

    def true_solar():
        got = core.true_solar_time(_dt.datetime(2026, 11, 15, 14, 30), 121.47)
        return _near(got["longitude_minutes"], 5.88, 0.05)

    cases.append(_check("真太阳时经度差（上海 121.47E）", "A", true_solar))

    def lichun_boundary():
        before = core.pillars(_dt.datetime(2026, 2, 4, 3, 0))
        after = core.pillars(_dt.datetime(2026, 2, 4, 5, 0))
        ok = (before["year"], before["month"]) == ("乙巳", "己丑") and \
             (after["year"], after["month"]) == ("丙午", "庚寅")
        return ok, "03:00 %s%s / 05:00 %s%s" % (
            before["year"], before["month"], after["year"], after["month"])

    cases.append(_check("立春前后 年柱月柱切换", "B", lichun_boundary))
    return cases


ENGINE_NAMES = ("hexagram", "plum", "luoshu", "almanac", "qimen", "tarot", "sky", "numeral")
GATE_NAMES = ("guard", "paint")


def cmd_selftest(options):
    targets = options.get("targets") or ["all"]
    run_all = "all" in targets
    cases = []
    if run_all or "cal" in targets:
        cases.extend(_cal_cases())
    wanted = (list(ENGINE_NAMES) + list(GATE_NAMES)) if run_all \
        else [name for name in targets if name != "cal"]
    for name in wanted:
        module = _engine_module(name)
        if module is None:
            fail("没有名为 %s 的体系" % name)
        cases.extend(module.selftest())

    if not cases:
        fail("没有可执行的用例")

    hard_fail = 0
    soft_fail = 0
    lines = []
    for item in cases:
        mark = "OK  " if item["ok"] else ("FAIL" if item["grade"] == "A" else "soft")
        if not item["ok"]:
            if item["grade"] == "A":
                hard_fail += 1
            else:
                soft_fail += 1
        lines.append("[%s] %s %s  %s" % (mark, item["grade"], item["name"], item["detail"]))

    print("\n".join(lines))
    total = len(cases)
    print("\n合计 %d 例：通过 %d，A 级失败 %d，B/C 级失败 %d"
          % (total, total - hard_fail - soft_fail, hard_fail, soft_fail))
    if hard_fail:
        raise SystemExit(1)


def _engine_module(name):
    table = {
        "hexagram": "hexagram_najia",
        "plum": "plum_casting",
        "luoshu": "luoshu_grid",
        "almanac": "almanac_day",
        "qimen": "qimen_wheel",
        "tarot": "tarot_spread",
        "sky": "sky_wheel",
        "numeral": "numeral_glance",
        "guard": "prose_guard",
        "paint": "report_paint",
    }
    module_name = table.get(name)
    if not module_name:
        return None
    try:
        return __import__(module_name)
    except ImportError:
        return _MissingEngine(name)


class _MissingEngine:
    def __init__(self, name):
        self.name = name

    def selftest(self):
        return [_check("%s 引擎尚未落地" % self.name, "A", lambda: (False, "模块文件不存在"))]


# ---------------------------------------------------------------- 包体闸门

def _py_files():
    out = []
    for folder, _dirs, files in os.walk(PKG_ROOT):
        for name in files:
            if name.endswith(".py"):
                out.append(os.path.join(folder, name))
    return sorted(out)


def _read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def cmd_check_package(options):
    strict = bool(options.get("strict"))
    results = []

    def add(level, title, detail):
        results.append({"level": level, "title": title, "detail": detail})

    # 1 目录白名单
    extras = [name for name in sorted(os.listdir(PKG_ROOT))
              if os.path.isdir(os.path.join(PKG_ROOT, name)) and name not in ALLOWED_DIRS
              and not name.startswith(".")]
    add("FAIL" if extras else "OK", "目录白名单", "多出目录：%s" % extras if extras else "只有 scripts/data/templates/references")

    # 2 scripts 下不得有子目录
    subs = [name for name in sorted(os.listdir(SCRIPT_DIR))
            if os.path.isdir(os.path.join(SCRIPT_DIR, name))]
    add("FAIL" if subs else "OK", "scripts 无子目录", "存在：%s" % subs if subs else "平铺")

    # 3 字节码残留
    bytecode = []
    for folder, _dirs, files in os.walk(PKG_ROOT):
        bytecode.extend(name for name in files if name.endswith((".pyc", ".pyo")))
    add("FAIL" if bytecode else "OK", "无字节码残留", "存在：%s" % bytecode if bytecode else "干净")

    # 4 历法单点
    offenders = []
    for path in _py_files():
        name = os.path.basename(path)
        if name in ("calendar_core.py", "fm_cli.py"):
            continue
        text = _read(path)
        for pattern in CAL_PATTERNS:
            if re.search(pattern, text):
                offenders.append("%s 命中 %s" % (name, pattern))
    add("FAIL" if offenders else "OK", "历法只在 calendar_core", "；".join(offenders) if offenders else "未发现重复实现")

    # 5 运行期写入
    writers = []
    for path in _py_files():
        name = os.path.basename(path)
        if name in WRITE_ALLOWED:
            continue
        text = _read(path)
        if re.search(r"open\s*\([^)]*['\"][wa]", text) or "os.makedirs" in text:
            writers.append(name)
    add("FAIL" if writers else "OK", "运行期只读", "违规写入：%s" % writers if writers else "写操作只出现在渲染与守卫")

    # 6 网络
    net = []
    for path in _py_files():
        if os.path.basename(path) == "fm_cli.py":
            continue  # 本文件自身持有这些模式串
        text = _read(path)
        for pattern in ("import urllib", "import requests", "import socket", "http://", "https://"):
            if pattern in text:
                net.append("%s 含 %s" % (os.path.basename(path), pattern))
    add("FAIL" if net else "OK", "零网络", "；".join(net) if net else "无出网调用")

    # 7 仅标准库
    third_party = []
    for path in _py_files():
        for line in _read(path).splitlines():
            match = re.match(r"\s*(?:from|import)\s+([A-Za-z_][\w]*)", line)
            if not match:
                continue
            root = match.group(1)
            if root in sys.stdlib_module_names or root in (
                "guard_gate", "calendar_core", "envelope_build",
                "hexagram_najia", "plum_casting", "luoshu_grid", "almanac_day",
                "qimen_wheel", "tarot_spread", "sky_wheel", "numeral_glance",
                "report_paint", "prose_guard",
            ):
                continue
            third_party.append("%s: %s" % (os.path.basename(path), root))
    add("FAIL" if third_party else "OK", "零第三方依赖", "；".join(sorted(set(third_party))) if third_party else "全部标准库")

    # 8 数据表
    missing = []
    pending = []
    for name, floor in TABLE_MIN_BYTES.items():
        path = os.path.join(DATA_DIR, name)
        if not os.path.isfile(path):
            (missing if strict else pending).append(name)
            continue
        size = os.path.getsize(path)
        if size < floor:
            missing.append("%s 仅 %d 字节" % (name, size))
    if missing:
        add("FAIL", "数据表完整", "；".join(missing))
    elif pending:
        add("PEND", "数据表完整", "待落地：%s" % "、".join(pending))
    else:
        add("OK", "数据表完整", "%d 张表齐备" % len(TABLE_MIN_BYTES))

    # 9 起卦页的 64 卦名表必须与图谱一致（防止两处各维护一份而漂移）
    cast_path = os.path.join(TPL_DIR, "cast.html")
    if not os.path.isfile(cast_path):
        add("FAIL", "起卦页与图谱一致", "templates/cast.html 缺失")
    else:
        text = _read(cast_path)
        match = re.search(r"const GUA = (\{.*?\});", text, re.S)
        if not match:
            add("FAIL", "起卦页与图谱一致", "找不到 const GUA 表")
        else:
            try:
                embedded = json.loads(match.group(1))
            except ValueError as exc:
                add("FAIL", "起卦页与图谱一致", "表无法解析：%s" % exc)
            else:
                atlas = load_table("gua64_atlas.json", 8000)
                expect = {row["code"]: row["name"] for row in atlas["hexagrams"]}
                drift = [key for key in expect if embedded.get(key) != expect[key]]
                extra = [key for key in embedded if key not in expect]
                if drift or extra:
                    add("FAIL", "起卦页与图谱一致",
                        "漂移 %d 处、多余 %d 处" % (len(drift), len(extra)))
                else:
                    add("OK", "起卦页与图谱一致", "64 卦名一一对应")
        if re.search(r'https?://|src="/', text):
            add("FAIL", "起卦页无外链", "含外部地址或绝对路径")
        else:
            add("OK", "起卦页无外链", "零外链、零图片依赖")

    width = max(len(item["title"]) for item in results)
    for item in results:
        print("[%-4s] %s  %s" % (item["level"], item["title"].ljust(width), item["detail"]))
    bad = [item for item in results if item["level"] == "FAIL"]
    print("\n%d 项检查：%d 通过，%d 待落地，%d 失败"
          % (len(results), sum(1 for i in results if i["level"] == "OK"),
             sum(1 for i in results if i["level"] == "PEND"), len(bad)))
    if bad:
        raise SystemExit(1)


# ---------------------------------------------------------------- 分发

COMMANDS = {
    "cal": cmd_cal,
    "hexagram": cmd_hexagram,
    "plum": cmd_plum,
    "luoshu": cmd_luoshu,
    "almanac": cmd_almanac,
    "qimen": cmd_qimen,
    "numeral": cmd_numeral,
    "tarot": cmd_tarot,
    "sky": cmd_sky,
    "render": cmd_render,
    "lint": cmd_lint,
    "selftest": cmd_selftest,
    "check-package": cmd_check_package,
}


def _parse(argv):
    if not argv:
        fail("用法：fm_cli.py <命令> [参数]，命令见 --help")
    if argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        print("可用命令：" + "、".join(COMMANDS))
        raise SystemExit(0)

    command = argv[0]
    options = {"targets": []}
    index = 1
    while index < len(argv):
        token = argv[index]
        if token.startswith("--"):
            key = token[2:].replace("-", "_")
            if index + 1 < len(argv) and not argv[index + 1].startswith("--"):
                options[key] = argv[index + 1]
                index += 2
            else:
                options[key] = True
                index += 1
        else:
            options["targets"].append(token)
            index += 1
    return command, options


def main(argv):
    command, options = _parse(argv)
    if command not in COMMANDS:
        fail("未知命令：%s（可用：%s）" % (command, "、".join(COMMANDS)))
    try:
        COMMANDS[command](options)
    except GateError as exc:
        fail("出错：%s" % exc)


if __name__ == "__main__":
    main(sys.argv[1:])
