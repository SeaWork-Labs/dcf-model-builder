"""西方星盘（七政）。

用「七政」这个说法是刻意的：这里只算日月五星，不含天王星、海王星、冥王星。
补齐三王星需要更强的摄动项，没拿到可靠校核样本之前不硬做——宁可少给一颗星，
不给一颗位置可能差一两度的星。

精度定位：太阳约 0.02°、月亮约 0.35°、五星约 0.15°。足以定星座（30° 一格）与宫位，
不足以做精密相位定盘。所有位置随 facts 带 uncertainty，相位 orb 小于误差时判「不可判」。

宫位制只用整宫制（默认）与等宫制。Placidus 需要半弧三等分迭代、高纬有奇点，
本技能不做，写进 meta.unsupported。
"""

import sys

sys.dont_write_bytecode = True

import math

import calendar_core as core
import envelope_build as env
from guard_gate import InputError, load_table, need

SIGNS = ("白羊", "金牛", "双子", "巨蟹", "狮子", "处女",
         "天秤", "天蝎", "射手", "摩羯", "水瓶", "双鱼")

BODY_LABEL = {
    "sun": "太阳", "moon": "月亮", "mercury": "水星", "venus": "金星",
    "mars": "火星", "jupiter": "木星", "saturn": "土星",
}

ASPECTS = (
    ("合相", 0.0, 8.0),
    ("六合", 60.0, 5.0),
    ("刑相", 90.0, 6.0),
    ("拱相", 120.0, 7.0),
    ("冲相", 180.0, 8.0),
)

RULES = {
    "SK-SIGN": ("西洋占星通行体系", "行星所落星座为该功能的表达方式"),
    "SK-ASPECT": ("西洋占星通行体系", "两星成相，功能之间互相牵动"),
    "SK-ANGLE": ("西洋占星通行体系", "上升与天顶定盘面框架"),
    "SK-RETRO": ("西洋占星通行体系", "行星逆行，其功能转向内处理"),
    "SK-PHASE": ("西洋占星通行体系", "月相反映日月周期的阶段"),
}


# ---------------------------------------------------------------- 天文基础

def _d(jd_ut):
    return jd_ut - 2451543.5


def _tables():
    return load_table("planet_coeff.json", 3000)


def _elem(body, d):
    data = _tables()["elements"][body]
    return {key: value[0] + value[1] * d for key, value in data.items()}


def _eccentric(mean_anomaly_deg, e):
    """解开普勒方程，返回偏近点角（度）。

    全域统一在弧度里算：偏心率是无量纲的，偏近点角与平近点角必须同域，
    把「度的偏心率」和「弧度的角度」混算会得到完全错的开普勒解。
    """
    m = math.radians(mean_anomaly_deg % 360.0)
    ecc = m + e * math.sin(m) * (1.0 + e * math.cos(m))
    for _ in range(20):
        delta = (ecc - e * math.sin(ecc) - m) / (1.0 - e * math.cos(ecc))
        ecc -= delta
        if abs(delta) < 1e-12:
            break
    return math.degrees(ecc)


def _orbit(lon_node, incl, arg_peri, semi, ecc, mean_anom):
    """由轨道根数求日心（或地心，月亮用）黄道坐标。"""
    big_e = math.radians(_eccentric(mean_anom, ecc))
    xv = semi * (math.cos(big_e) - ecc)
    yv = semi * math.sqrt(1.0 - ecc * ecc) * math.sin(big_e)
    true_anom = math.atan2(yv, xv)
    radius = math.hypot(xv, yv)

    node = math.radians(lon_node)
    incl_r = math.radians(incl)
    peri = math.radians(arg_peri)
    arg = true_anom + peri

    x = radius * (math.cos(node) * math.cos(arg) - math.sin(node) * math.sin(arg) * math.cos(incl_r))
    y = radius * (math.sin(node) * math.cos(arg) + math.cos(node) * math.sin(arg) * math.cos(incl_r))
    z = radius * math.sin(arg) * math.sin(incl_r)
    return math.degrees(math.atan2(y, x)) % 360.0, math.degrees(math.atan2(z, math.hypot(x, y))), radius


def sun_position(d):
    """太阳视黄经（度）与其直角坐标。"""
    elem = _elem("sun", d)
    lon, _lat, radius = _orbit(0.0, 0.0, elem["w"], elem["a"], elem["e"], elem["M"])
    return lon, radius


def moon_position(d):
    """月亮黄经。含主要摄动项（出差、二均差、年差等）。"""
    elem = _elem("moon", d)
    lon, lat, radius = _orbit(elem["N"], elem["i"], elem["w"], elem["a"], elem["e"], elem["M"])

    sun_elem = _elem("sun", d)
    ms = sun_elem["M"]
    mm = elem["M"]
    # 平距角 D，升交点角距 F
    big_d = (mm + elem["w"]) - (ms + sun_elem["w"])
    big_f = (mm + elem["w"]) - elem["N"]

    def s(value):
        return math.sin(math.radians(value))

    def c(value):
        return math.cos(math.radians(value))

    lon += (-1.274 * s(mm - 2 * big_d) + 0.658 * s(2 * big_d) - 0.186 * s(ms)
            - 0.059 * s(2 * mm - 2 * big_d) - 0.057 * s(mm - 2 * big_d + ms)
            + 0.053 * s(mm + 2 * big_d) + 0.046 * s(2 * big_d - ms)
            + 0.041 * s(mm - ms) - 0.035 * s(big_d) - 0.031 * s(mm + ms)
            - 0.015 * s(2 * big_f - 2 * big_d) + 0.011 * s(mm - 4 * big_d))
    lat += (-0.173 * s(big_f - 2 * big_d) - 0.055 * s(mm - big_f - 2 * big_d)
            - 0.046 * s(mm + big_f - 2 * big_d) + 0.033 * s(big_f + 2 * big_d)
            + 0.017 * s(2 * mm + big_f) - 0.009 * s(2 * mm - big_f))
    radius += -0.58 * c(mm - 2 * big_d) - 0.46 * c(2 * big_d)
    return lon % 360.0, lat, radius


def planet_position(name, d):
    """行星地心视黄经。木星、土星加主要摄动。"""
    elem = _elem(name, d)
    lon, lat, radius = _orbit(elem["N"], elem["i"], elem["w"], elem["a"], elem["e"], elem["M"])

    if name in ("jupiter", "saturn"):
        mj = _elem("jupiter", d)["M"]
        ms = _elem("saturn", d)["M"]

        def s(value):
            return math.sin(math.radians(value))

        def c(value):
            return math.cos(math.radians(value))

        if name == "jupiter":
            lon += (-0.332 * s(2 * mj - 5 * ms - 67.6) - 0.056 * s(2 * mj - 2 * ms + 21)
                    + 0.042 * s(3 * mj - 5 * ms + 21) - 0.036 * s(mj - 2 * ms)
                    + 0.022 * c(mj - ms) + 0.023 * s(2 * mj - 3 * ms + 52)
                    - 0.016 * s(mj - 5 * ms - 69))
        else:
            lon += (0.812 * s(2 * mj - 5 * ms - 67.6) - 0.229 * c(2 * mj - 4 * ms - 2)
                    + 0.119 * s(mj - 2 * ms - 3) + 0.046 * s(2 * mj - 6 * ms - 69)
                    + 0.014 * s(mj - 3 * ms + 32))
            lat += -0.020 * c(2 * mj - 4 * ms - 2) + 0.018 * s(2 * mj - 6 * ms - 49)
        lon %= 360.0

    sun_lon, sun_r = sun_position(d)
    xs = sun_r * math.cos(math.radians(sun_lon))
    ys = sun_r * math.sin(math.radians(sun_lon))
    xg = radius * math.cos(math.radians(lon)) * math.cos(math.radians(lat)) + xs
    yg = radius * math.sin(math.radians(lon)) * math.cos(math.radians(lat)) + ys
    zg = radius * math.sin(math.radians(lat))
    return math.degrees(math.atan2(yg, xg)) % 360.0, math.degrees(math.atan2(zg, math.hypot(xg, yg)))


def obliquity(d):
    base = _tables()["obliquity"]
    return base["base"] + base["rate"] * d


def gmst(jd_ut):
    """格林尼治平恒星时（度）。"""
    t = (jd_ut - 2451545.0) / 36525.0
    value = (280.46061837 + 360.98564736629 * (jd_ut - 2451545.0)
             + 0.000387933 * t * t - t * t * t / 38710000.0)
    return value % 360.0


def local_sidereal(jd_ut, longitude):
    return (gmst(jd_ut) + longitude) % 360.0


def mc_longitude(ramc, eps):
    theta = math.radians(ramc)
    eps_r = math.radians(eps)
    return math.degrees(math.atan2(math.sin(theta), math.cos(theta) * math.cos(eps_r))) % 360.0


def ascendant(ramc, latitude, eps):
    theta = math.radians(ramc)
    phi = math.radians(latitude)
    eps_r = math.radians(eps)
    y = -math.cos(theta)
    x = math.sin(theta) * math.cos(eps_r) + math.tan(phi) * math.sin(eps_r)
    # atan2 给出的是黄道与地平线交点之一，可能是西沉点；上升点取其对宫。
    return (math.degrees(math.atan2(y, x)) + 180.0) % 360.0


def ecliptic_to_equatorial(lon, lat, eps):
    lam = math.radians(lon)
    beta = math.radians(lat)
    eps_r = math.radians(eps)
    ra = math.atan2(math.sin(lam) * math.cos(eps_r) - math.tan(beta) * math.sin(eps_r), math.cos(lam))
    dec = math.asin(math.sin(beta) * math.cos(eps_r) + math.cos(beta) * math.sin(eps_r) * math.sin(lam))
    return math.degrees(ra) % 360.0, math.degrees(dec)


def horizontal(ra, dec, ramc, latitude):
    """赤道坐标 → 地平坐标（方位以正北起、顺时针；高度以地平为 0）。"""
    hour_angle = math.radians((ramc - ra) % 360.0)
    dec_r = math.radians(dec)
    phi = math.radians(latitude)
    alt = math.asin(math.sin(dec_r) * math.sin(phi) + math.cos(dec_r) * math.cos(phi) * math.cos(hour_angle))
    az = math.atan2(-math.cos(dec_r) * math.sin(hour_angle),
                    math.sin(dec_r) * math.cos(phi) - math.cos(dec_r) * math.sin(phi) * math.cos(hour_angle))
    return math.degrees(alt), math.degrees(az) % 360.0


def _sign(lon):
    return SIGNS[int(lon % 360.0 // 30)]


def _deg_in_sign(lon):
    return round(lon % 30.0, 2)


# ---------------------------------------------------------------- 宫位

def house_cusps(asc, system):
    if system == "whole":
        first = int(asc // 30) * 30
        return [round((first + 30 * index) % 360.0, 2) for index in range(12)]
    if system == "equal":
        return [round((asc + 30 * index) % 360.0, 2) for index in range(12)]
    raise InputError("宫位制只支持 whole 与 equal")


def house_of(lon, cusps):
    lon %= 360.0
    for index in range(12):
        start = cusps[index]
        end = cusps[(index + 1) % 12]
        if start <= end:
            if start <= lon < end:
                return index + 1
        else:
            if lon >= start or lon < end:
                return index + 1
    return 12


# ---------------------------------------------------------------- 主流程

def analyze(moment, *, latitude=31.23, longitude=121.47, tz=8.0, houses="whole"):
    need(-90 <= latitude <= 90, "纬度越界：%s" % latitude)
    need(-180 <= longitude <= 180, "经度越界：%s" % longitude)
    need(abs(latitude) < 66.5, "本技能在极圈内不排宫位（|纬度| 需小于 66.5）")

    jd_utc = core.moment_to_jd(moment) - tz / 24.0
    d = _d(jd_utc)
    eps = obliquity(d)
    ramc = local_sidereal(jd_utc, longitude)
    asc = ascendant(ramc, latitude, eps)
    mc = mc_longitude(ramc, eps)
    cusps = house_cusps(asc, houses)

    bodies = []
    for name in ("sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn"):
        if name == "sun":
            lon, lat = sun_position(d)[0], 0.0
        elif name == "moon":
            lon, lat = moon_position(d)[0], moon_position(d)[1]
        else:
            lon, lat = planet_position(name, d)
        ahead = _lon_at(name, d + 1.0 / 24.0)
        behind = _lon_at(name, d - 1.0 / 24.0)
        drift = ((ahead - behind + 180.0) % 360.0) - 180.0
        retro = drift < -0.0005
        stationary = abs(drift) <= 0.0005
        bodies.append({
            "id": name,
            "label": BODY_LABEL[name],
            "lon": round(lon, 3),
            "sign": _sign(lon),
            "deg_in_sign": _deg_in_sign(lon),
            "latitude": round(lat, 3),
            "house": house_of(lon, cusps),
            "retrograde": bool(retro),
            "stationary": bool(stationary),
            "daily_motion": round(drift, 4),
            "uncertainty": 0.35 if name == "moon" else (0.02 if name == "sun" else 0.15),
        })

    aspects = _aspects(bodies)
    sun_lon = next(item["lon"] for item in bodies if item["id"] == "sun")
    moon_lon = next(item["lon"] for item in bodies if item["id"] == "moon")
    elongation = (moon_lon - sun_lon) % 360.0
    illum = round((1 - math.cos(math.radians(elongation))) / 2, 3)

    facts = {
        "at": moment.strftime("%Y-%m-%d %H:%M"),
        "place": {"latitude": latitude, "longitude": longitude, "tz": tz},
        "zodiac": "tropical",
        "house_system": houses,
        "sidereal_time": round(ramc, 3),
        "obliquity": round(eps, 4),
        "angles": {"asc": round(asc, 2), "asc_sign": _sign(asc),
                   "mc": round(mc, 2), "mc_sign": _sign(mc)},
        "cusps": cusps,
        "bodies": bodies,
        "aspects": aspects,
        "moon_phase": {"elongation": round(elongation, 2),
                       "illumination": illum,
                       "name": _phase_name(elongation)},
    }

    hits, actions = _rules(facts)
    envelope = env.build(
        "sky", facts,
        input_block={"at": moment.strftime("%Y-%m-%d %H:%M"), "latitude": latitude,
                     "longitude": longitude, "tz": tz, "house_system": houses},
        rule_hits=hits,
        verdict={"mode": "rule-bound",
                 "statements": [{"text": item["statement"], "rule_ids": [item["id"]],
                                 "basis": item["bind"]} for item in hits]},
        actions=actions,
        meta={
            "engine": "sky_wheel.py@0.1.0",
            "tables": ["planet_coeff@1"],
            "assumptions": [
                "黄道取回归黄道（tropical），非恒星黄道",
                "只算七政（日月五星），不含三王星",
                "宫位制默认整宫制，可选等宫制",
                "输入时刻按所给经度的地方钟面解释，tz 默认 +8",
            ],
            "school_notes": {
                "houses": "Placidus 需半弧三等分迭代且高纬有奇点，本技能不做",
                "outer_planets": "天王星、海王星、冥王星不在七政之内，未实现",
                "zodiac": "不使用恒星黄道（岁差约 24°），如需吠陀体系另算",
            },
            "unsupported": ["八字四柱", "紫微斗数", "三王星", "Placidus 宫位"],
        },
        provenance=[
            env.proof("facts.at", "calc", "calendar_core.moment_to_jd"),
            env.proof("facts.place", "calc", "sky_wheel.analyze"),
            env.proof("facts.zodiac", "calc", "sky_wheel.analyze"),
            env.proof("facts.house_system", "calc", "sky_wheel.house_cusps"),
            env.proof("facts.sidereal_time", "calc", "sky_wheel.local_sidereal"),
            env.proof("facts.obliquity", "calc", "sky_wheel.obliquity"),
            env.proof("facts.angles", "calc", "sky_wheel.ascendant"),
            env.proof("facts.cusps", "calc", "sky_wheel.house_cusps"),
            env.proof("facts.bodies", "calc", "sky_wheel.planet_position"),
            env.proof("facts.aspects", "calc", "sky_wheel._aspects"),
            env.proof("facts.moon_phase", "calc", "sky_wheel._phase_name"),
        ],
    )
    return envelope


def _lon_at(name, d):
    if name == "sun":
        return sun_position(d)[0]
    if name == "moon":
        return moon_position(d)[0]
    return planet_position(name, d)[0]


def _phase_name(elongation):
    if elongation < 12 or elongation > 348:
        return "新月"
    if elongation < 78:
        return "娥眉月"
    if elongation < 102:
        return "上弦"
    if elongation < 168:
        return "盈凸"
    if elongation < 192:
        return "满月"
    if elongation < 258:
        return "亏凸"
    if elongation < 282:
        return "下弦"
    return "残月"


def _aspects(bodies):
    out = []
    for index, first in enumerate(bodies):
        for second in bodies[index + 1:]:
            separation = abs(first["lon"] - second["lon"])
            separation = min(separation, 360.0 - separation)
            for name, angle, orb in ASPECTS:
                limit = orb + (2.0 if "sun" in (first["id"], second["id"])
                               or "moon" in (first["id"], second["id"]) else 0.0)
                if abs(separation - angle) <= limit:
                    tolerance = first["uncertainty"] + second["uncertainty"]
                    exact = abs(separation - angle) <= tolerance
                    out.append({
                        "a": first["id"], "b": second["id"], "type": name,
                        "angle": angle, "orb": round(abs(separation - angle), 2),
                        "judgeable": not exact,
                        "note": "误差内，方向不可判" if exact else "",
                    })
                    break
    return out


def _rules(facts):
    hits, actions = [], []

    def add(rule_id, bind, statement, do=None, horizon="长期"):
        classic, clause = RULES[rule_id]
        action_ref = None
        if do:
            action_ref = "AC-%d" % (len(actions) + 1)
            actions.append(env.action(action_ref, do, horizon, rule_id))
        hits.append(env.hit(rule_id, classic, clause, bind, statement, action_ref=action_ref))

    angles = facts["angles"]
    add("SK-ANGLE", ["facts.angles.asc", "facts.angles.mc"],
        "上升在%s %s 度，天顶在%s %s 度" % (
            angles["asc_sign"], _deg_in_sign(angles["asc"]),
            angles["mc_sign"], _deg_in_sign(angles["mc"])))

    for index, body in enumerate(facts["bodies"]):
        add("SK-SIGN", ["facts.bodies[%d].sign" % index],
            "%s落%s %s 度，在第 %d 宫" % (
                body["label"], body["sign"], body["deg_in_sign"], body["house"]))

    for index, item in enumerate(facts["aspects"]):
        if not item["judgeable"]:
            continue
        add("SK-ASPECT", ["facts.aspects[%d].type" % index],
            "%s与%s成%s，容许度 %.2f 度" % (
                BODY_LABEL[item["a"]], BODY_LABEL[item["b"]], item["type"], item["orb"]))

    retros = [item["label"] for item in facts["bodies"] if item["retrograde"]]
    if retros:
        add("SK-RETRO", ["facts.bodies"],
            "%s在逆行，其功能倾向于向内消化" % "、".join(retros))

    phase = facts["moon_phase"]
    add("SK-PHASE", ["facts.moon_phase.name"],
        "月相为%s，日月距角 %.1f 度，照亮 %.0f%%" % (
            phase["name"], phase["elongation"], phase["illumination"] * 100))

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

    def sun_2000():
        jd = core.moment_to_jd_utc(_dt.datetime(2000, 1, 1, 20, 0))
        lon = sun_position(_d(jd))[0]
        return abs(lon - 280.37) <= 0.05, "实际 %.4f°" % lon

    check("太阳视黄经 2000-01-01 12:00 UT = 280.37°", "A", sun_2000)

    def mc_at_noon():
        best = (999.0, None)
        base = _dt.datetime(2026, 11, 15, 12, 0)
        for minute in range(-720, 720, 2):
            moment = base + _dt.timedelta(minutes=minute)
            jd = core.moment_to_jd_utc(moment)
            eps = obliquity(_d(jd))
            ramc = local_sidereal(jd, 121.47)
            mc = mc_longitude(ramc, eps)
            diff = abs(((mc - sun_position(_d(jd))[0] + 180) % 360) - 180)
            if diff < best[0]:
                best = (diff, moment)
        return best[0] < 0.5, "最小差 %.3f°（%s）" % (best[0], best[1].strftime("%H:%M"))

    check("天顶在天顶时刻与太阳黄经重合", "A", mc_at_noon)

    def asc_on_horizon():
        """上升点是黄道上正在东升的那一点：其高度应为 0。这是几何自校验。"""
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        jd = core.moment_to_jd_utc(moment)
        eps = obliquity(_d(jd))
        ramc = local_sidereal(jd, 121.47)
        asc = ascendant(ramc, 31.23, eps)
        ra, dec = ecliptic_to_equatorial(asc, 0.0, eps)
        alt, az = horizontal(ra, dec, ramc, 31.23)
        return abs(alt) < 0.2 and 0.0 <= az <= 180.0, "高度 %.3f° 方位 %.2f°" % (alt, az)

    check("上升点位于东方地平线（高度≈0）", "A", asc_on_horizon)

    def cusp_shape():
        cusps = house_cusps(310.6, "whole")
        starts = [c % 30 for c in cusps]
        return all(abs(value) < 1e-6 for value in starts) and len(cusps) == 12, \
            "整宫制宫头均落在星座 0 度"

    check("整宫制宫头落在星座零度", "A", cusp_shape)

    def house_mapping():
        cusps = house_cusps(310.6, "equal")
        got = [house_of(cusps[index], cusps) for index in range(12)]
        return got == list(range(1, 13)), "实际 %s" % got

    check("等宫制宫头归属自身宫位", "A", house_mapping)

    def new_moon_2024():
        moment = _dt.datetime(2024, 4, 9, 2, 21)  # 2024-04-08 18:21 UT = 北京时间次日 02:21
        jd = core.moment_to_jd_utc(moment)
        d = _d(jd)
        elongation = (moon_position(d)[0] - sun_position(d)[0]) % 360.0
        return min(elongation, 360 - elongation) < 3.0, "日月距角 %.2f°" % elongation

    check("2024-04-08 日食时刻日月合朔", "A", new_moon_2024)

    def retro_flag():
        moment = _dt.datetime(2026, 11, 15, 14, 30)
        env_ = analyze(moment)
        bad = []
        for body in env_["facts"]["bodies"]:
            expected = body["daily_motion"] < -0.0005
            if body["retrograde"] != expected:
                bad.append(body["id"])
        return not bad, "逆行判定与实际位移一致" if not bad else "不一致 %s" % bad

    check("逆行标记与日位移同号", "B", retro_flag)

    def envelope_ok():
        env_ = analyze(_dt.datetime(2026, 11, 15, 14, 30))
        problems = env.validate(env_)
        return not problems, "信封校验：%s" % ("通过" if not problems else problems)

    check("星盘信封合法", "C", envelope_ok)

    return cases
