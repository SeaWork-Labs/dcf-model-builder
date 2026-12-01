"""唯一历法内核。

本包内任何涉及干支、节气、农历、月建、旬空、真太阳时的运算都必须走这里。
其它模块一律禁止自行实现日柱锚点或节气推算——参考实现里同一套日干支算法在五个文件中
各写一遍、用了三个不同锚点，导致同一天在不同子命令下给出不同日柱。这条被 check-package 硬拦。

对外约定：
- 所有函数只做确定性计算，不读当前时间（要「现在」由调用方显式传入）。
- 节气用天文算法（太阳视黄经定气），农历月序用 1900–2100 冻结表。
- 两者若冲突以表为准，并在 warnings 里说明。
"""

import sys

sys.dont_write_bytecode = True

import datetime as _dt
import math

from guard_gate import DataError, InputError, check_year, load_table, need

# 本引擎统一以北京时间为内部钟面：用户输入不写时区即视为北京时间，
# 节气时刻也以北京时间给出。天文量（太阳黄经、星历）在内部临时换算成 UT，
# 换算只在 moment_to_jd_utc 一处发生，避免「某个函数偷偷用 UT」这类时区漂移。
TZ_HOURS = 8.0
TZ_LABEL = "北京时间"

STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
ZODIAC = "鼠牛虎兔龙蛇马羊猴鸡狗猪"

WUXING = ("木", "火", "土", "金", "水")

STEM_WUXING = {
    "甲": "木", "乙": "木", "丙": "火", "丁": "火", "戊": "土",
    "己": "土", "庚": "金", "辛": "金", "壬": "水", "癸": "水",
}

BRANCH_WUXING = {
    "子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火",
    "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水",
}

# 地支与生肖、时辰、方位的固定对应
BRANCH_HOUR_RANGE = {
    "子": "23:00-00:59", "丑": "01:00-02:59", "寅": "03:00-04:59", "卯": "05:00-06:59",
    "辰": "07:00-08:59", "巳": "09:00-10:59", "午": "11:00-12:59", "未": "13:00-14:59",
    "申": "15:00-16:59", "酉": "17:00-18:59", "戌": "19:00-20:59", "亥": "21:00-22:59",
}

BRANCH_DIRECTION = {
    "子": "正北", "丑": "东北偏北", "寅": "东北偏东", "卯": "正东", "辰": "东南偏东",
    "巳": "东南偏南", "午": "正南", "未": "西南偏南", "申": "西南偏西", "酉": "正西",
    "戌": "西北偏西", "亥": "西北偏北",
}

# 六冲、六合、三合、三会
BRANCH_CLASH = {
    "子": "午", "丑": "未", "寅": "申", "卯": "酉", "辰": "戌", "巳": "亥",
    "午": "子", "未": "丑", "申": "寅", "酉": "卯", "戌": "辰", "亥": "巳",
}

BRANCH_COMBINE = {
    "子": "丑", "丑": "子", "寅": "亥", "卯": "戌", "辰": "酉", "巳": "申",
    "午": "未", "未": "午", "申": "巳", "酉": "辰", "戌": "卯", "亥": "寅",
}

BRANCH_HARM = {
    "子": "未", "丑": "午", "寅": "巳", "卯": "辰", "辰": "卯", "巳": "寅",
    "午": "丑", "未": "子", "申": "亥", "酉": "戌", "戌": "酉", "亥": "申",
}

SAN_HE = ("申子辰", "亥卯未", "寅午戌", "巳酉丑")
SAN_HUI = ("寅卯辰", "巳午未", "申酉戌", "亥子丑")

# 24 节气：自立春起，太阳视黄经 315°，每 15° 一个
TERM_NAMES = (
    "立春", "雨水", "惊蛰", "春分", "清明", "谷雨",
    "立夏", "小满", "芒种", "夏至", "小暑", "大暑",
    "立秋", "处暑", "白露", "秋分", "寒露", "霜降",
    "立冬", "小雪", "大雪", "冬至", "小寒", "大寒",
)
TERM_LONGITUDE = tuple((315 + 15 * i) % 360 for i in range(24))

# 「节」才是换月建的十二个（气不换月）
JIE_TERM_INDEX = (0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22)
JIE_BRANCH = "寅卯辰巳午未申酉戌亥子丑"

# 五虎遁：年干 → 寅月天干；五鼠遁：日干 → 子时天干
_MONTH_FIRST = {0: 2, 1: 4, 2: 6, 3: 8, 4: 0}
_HOUR_FIRST = {0: 0, 1: 2, 2: 4, 3: 6, 4: 8}

_JIE_CACHE = {}
_LUNAR_CACHE = {}


# ---------------------------------------------------------------- 儒略日基础

def jdn(year, month, day):
    """公历年月日 → 儒略日数（整数）。日柱计算用这个，与被广泛引用的锚点一致。"""
    a = (14 - month) // 12
    y = year + 4800 - a
    m = month + 12 * a - 3
    return day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045


def date_from_jdn(value):
    """儒略日数 → (年, 月, 日)。"""
    a = int(value) + 32044
    b = (4 * a + 3) // 146097
    c = a - 146097 * b // 4
    d = (4 * c + 3) // 1461
    e = c - 1461 * d // 4
    m = (5 * e + 2) // 153
    day = e - (153 * m + 2) // 5 + 1
    month = m + 3 - 12 * (m // 10)
    year = 100 * b + d - 4800 + m // 10
    return year, month, day


def jd_at_midnight(year, month, day):
    return jdn(year, month, day) - 0.5


def moment_to_jd(moment):
    """datetime → 儒略日，钟面按北京时间解释。内部比较一律用这个。"""
    base = jd_at_midnight(moment.year, moment.month, moment.day)
    return base + (moment.hour + moment.minute / 60.0 + moment.second / 3600.0) / 24.0


def moment_to_jd_utc(moment):
    """datetime（北京时间）→ UT 儒略日。只供天文量计算使用。"""
    return moment_to_jd(moment) - TZ_HOURS / 24.0


def jd_to_moment(jd):
    """儒略日 → datetime（到秒）。"""
    total_seconds = (jd + 0.5 - jdn(2000, 1, 1)) * 86400.0
    return _dt.datetime(2000, 1, 1) + _dt.timedelta(seconds=round(total_seconds))


# ---------------------------------------------------------------- 天文量

def _delta_t_days(year_fraction):
    """TT 与 UT 的差（天）。用 Espenak–Meeus 的 2005–2050 段近似。

    本技能只用到分钟级精度，这段近似在 1900–2100 内的偏差远小于 1 分钟。
    """
    t = year_fraction - 2000.0
    return (62.92 + 0.32217 * t + 0.005589 * t * t) / 86400.0


def solar_apparent_longitude(jd_tt):
    """太阳视黄经（度，0–360）。Meeus 低精度式，误差约 0.01°。"""
    t = (jd_tt - 2451545.0) / 36525.0
    l0 = 280.46646 + 36000.76983 * t + 0.0003032 * t * t
    m = 357.52911 + 35999.05029 * t - 0.0001537 * t * t
    mr = math.radians(m)
    center = (
        (1.914602 - 0.004817 * t - 0.000014 * t * t) * math.sin(mr)
        + (0.019993 - 0.000101 * t) * math.sin(2 * mr)
        + 0.000289 * math.sin(3 * mr)
    )
    omega = math.radians(125.04 - 1934.136 * t)
    return (l0 + center - 0.00569 - 0.00478 * math.sin(omega)) % 360.0


def _wrap180(value):
    return (value + 180.0) % 360.0 - 180.0


def term_jd_utc(year, index):
    """某年第 index 个节气（0=立春）的儒略日，UT。"""
    need(0 <= index < 24, "节气序号越界：%s" % index)
    target = TERM_LONGITUDE[index]
    anchor = jd_at_midnight(year, 1, 1)
    # 1 月 1 日太阳视黄经约 280.4°，按日行 0.98565° 线性外推做初值，再牛顿迭代收敛。
    # 初值带 8 小时的钟面偏差不影响收敛——迭代会把黄经差吃干净。
    estimate = anchor + ((target - 280.4) % 360.0) / 0.98565
    for _ in range(10):
        error = _wrap180(target - solar_apparent_longitude(estimate))
        estimate += error / 0.98565
        if abs(error) < 1e-7:
            break
    return estimate - _delta_t_days(year + (estimate - anchor) / 365.2422)


def term_jd(year, index):
    """某年第 index 个节气的儒略日，钟面按北京时间。"""
    return term_jd_utc(year, index) + TZ_HOURS / 24.0


def term_moment(year, index):
    return jd_to_moment(term_jd(year, index))


def current_term(moment):
    """当前所处的节气（24 个，含中气）。返回 (名称, 序号, 交节时刻)。

    与 jie_month 的区别：jie_month 只认「节」，用于换月建；本函数认全部 24 个，
    奇门定局要用到中气。
    """
    jd = moment_to_jd(moment)
    best = None
    for year in (moment.year - 1, moment.year, moment.year + 1):
        for index, name in enumerate(TERM_NAMES):
            jd_term = term_jd(year, index)
            if jd_term <= jd and (best is None or jd_term > best[0]):
                best = (jd_term, name, index)
    need(best is not None, "节气定位失败，请检查输入时间")
    return best[1], best[2], jd_to_moment(best[0])


def terms_of_year(year):
    """该年 24 个节气：名称、黄经、北京时刻、UT 时刻。"""
    out = []
    for i, name in enumerate(TERM_NAMES):
        jd_cst = term_jd(year, i)
        jd_utc = jd_cst - TZ_HOURS / 24.0
        out.append({
            "index": i,
            "name": name,
            "longitude": TERM_LONGITUDE[i],
            "is_jie": i in JIE_TERM_INDEX,
            "at": jd_to_moment(jd_cst).strftime("%Y-%m-%d %H:%M"),
            "utc": jd_to_moment(jd_utc).strftime("%Y-%m-%d %H:%M"),
            "tz": TZ_LABEL,
        })
    return out


def _jie_terms(year):
    """该年 12 个「节」：儒略日 / 名称 / 对应月建地支。"""
    if year in _JIE_CACHE:
        return _JIE_CACHE[year]
    rows = []
    for slot, term_index in enumerate(JIE_TERM_INDEX):
        rows.append((term_jd(year, term_index), TERM_NAMES[term_index], JIE_BRANCH[slot]))
    _JIE_CACHE[year] = rows
    return rows


def jie_month(moment):
    """定位所在节气月。返回 (节气名, 月建地支, 该节 datetime)。

    月建只认「节」不认「气」：立春换寅、惊蛰换卯……大雪换子、小寒换丑。
    """
    _, name, branch, at = _jie_with_time(moment)
    return name, branch, at


# ---------------------------------------------------------------- 干支

def day_index(moment, day_boundary="zishi"):
    """日柱序号（甲子=0）。

    子初换日：23:00 起算次日。另一派 00:00 换日，可通过 day_boundary 切换。
    """
    need(day_boundary in ("zishi", "midnight"), "day_boundary 只能是 zishi 或 midnight")
    effective = moment
    if day_boundary == "zishi" and moment.hour >= 23:
        effective = moment + _dt.timedelta(days=1)
    return (jdn(effective.year, effective.month, effective.day) + 49) % 60


def day_gz(moment, day_boundary="zishi"):
    idx = day_index(moment, day_boundary)
    return STEMS[idx % 10] + BRANCHES[idx % 12]


def hour_branch(hour, minute=0):
    need(0 <= hour <= 23, "小时越界：%s" % hour)
    return BRANCHES[((hour + 1) // 2) % 12]


def hour_gz_of(day_stem, branch):
    """给定日干与时辰地支，推时柱干支（五鼠遁）。"""
    need(branch in BRANCHES, "未知时辰地支：%s" % branch)
    first = _HOUR_FIRST[STEMS.index(day_stem) % 5]
    return STEMS[(first + BRANCHES.index(branch)) % 10] + branch


def hour_gz(moment, day_boundary="zishi"):
    """时柱。时干由日干五鼠遁推，日干取换日之后的日柱。"""
    idx = day_index(moment, day_boundary)
    stem_first = _HOUR_FIRST[(idx % 10) % 5]
    branch = hour_branch(moment.hour, moment.minute)
    stem = STEMS[(stem_first + BRANCHES.index(branch)) % 10]
    return stem + branch


def year_gz_for(solar_year):
    """以立春换年的年柱。solar_year 是「干支年」的年份数字。"""
    idx = (solar_year - 4) % 60
    return STEMS[idx % 10] + BRANCHES[idx % 12]


def pillars(moment, day_boundary="zishi"):
    """四柱全量。返回年/月/日/时柱、月建、节气名、节气时刻、干支年。"""
    lichun = term_jd(moment.year, 0)
    solar_year = moment.year if moment_to_jd(moment) >= lichun else moment.year - 1
    year = year_gz_for(solar_year)

    _, jie_name, jie_branch, jie_at = _jie_with_time(moment)
    position = (BRANCHES.index(jie_branch) - 2) % 12
    year_stem_slot = STEMS.index(year[0]) % 5
    month_stem = STEMS[(_MONTH_FIRST[year_stem_slot] + position) % 10]
    month = month_stem + jie_branch

    day = day_gz(moment, day_boundary)
    hour = hour_gz(moment, day_boundary)

    return {
        "year": year,
        "month": month,
        "day": day,
        "hour": hour,
        "solar_year": solar_year,
        "jie_name": jie_name,
        "jie_branch": jie_branch,
        "jie_at": jie_at.strftime("%Y-%m-%d %H:%M"),
        "day_boundary": day_boundary,
    }


def _jie_with_time(moment):
    jd = moment_to_jd(moment)
    best = None
    for year in (moment.year - 1, moment.year, moment.year + 1):
        for jd_term, name, branch in _jie_terms(year):
            if jd_term <= jd and (best is None or jd_term > best[0]):
                best = (jd_term, name, branch)
    need(best is not None, "节气定位失败，请检查输入时间")
    return best[0], best[1], best[2], jd_to_moment(best[0])


def xun(day_idx):
    """日柱所在旬与旬空。旬空是「本旬缺的两个地支」。"""
    head = (day_idx // 10) * 10
    return {
        "head": STEMS[head % 10] + BRANCHES[head % 12],
        "void": [BRANCHES[(head + 10) % 12], BRANCHES[(head + 11) % 12]],
        "index": head,
    }


def month_break(jie_branch):
    """月破：月建所冲之支。"""
    return BRANCH_CLASH[jie_branch]


# ---------------------------------------------------------------- 农历

def _lunar_table():
    if not _LUNAR_CACHE:
        _LUNAR_CACHE.update(load_table("lunar_grid_1900_2100.json", 18000))
    return _LUNAR_CACHE


def _iso_date(text):
    parts = text.split("-")
    return int(parts[0]), int(parts[1]), int(parts[2])


def _month_labels(leap_month):
    labels = []
    for month in range(1, 13):
        labels.append((month, False))
        if leap_month == month:
            labels.append((month, True))
    return labels


def lunar_year_first_jdn(year):
    table = _lunar_table()
    key = str(int(year))
    need(key in table["years"], "农历表未覆盖 %s 年" % year, DataError)
    return jdn(*_iso_date(table["years"][key]["first_day"]))


def solar_to_lunar(year, month, day):
    """公历 → 农历。返回年/月/日/是否闰月/月大小/该农历年天数。"""
    check_year(year)
    target = jdn(year, month, day)
    table = _lunar_table()
    years = table["years"]

    key = str(year)
    if target < lunar_year_first_jdn(year):
        key = str(year - 1)
    need(key in years, "农历表未覆盖 %s 年" % key, DataError)

    record = years[key]
    start = jdn(*_iso_date(record["first_day"]))
    labels = _month_labels(record["leap_month"])
    offset = target - start
    need(offset >= 0, "农历换算越界")

    for slot, length in enumerate(record["month_lengths"]):
        if offset < length:
            lunar_month, is_leap = labels[slot]
            return {
                "year": int(key),
                "month": lunar_month,
                "day": offset + 1,
                "leap": is_leap,
                "month_days": length,
                "year_days": sum(record["month_lengths"]),
                "label": ("闰" if is_leap else "") + _month_name(lunar_month) + _day_name(offset + 1),
            }
        offset -= length
    raise DataError("农历换算失败：%s-%s-%s 落在月序表之外" % (year, month, day))


def lunar_to_solar(lunar_year, lunar_month, lunar_day, is_leap=False):
    """农历 → 公历。闰月必须显式指定，不做「有闰就取闰」的猜测。"""
    check_year(lunar_year)
    need(1 <= lunar_month <= 12, "农历月份越界：%s" % lunar_month)
    table = _lunar_table()
    key = str(int(lunar_year))
    need(key in table["years"], "农历表未覆盖 %s 年" % lunar_year, DataError)
    record = table["years"][key]
    labels = _month_labels(record["leap_month"])
    need(
        (lunar_month, bool(is_leap)) in labels,
        "%s 年不存在%s月" % (lunar_year, ("闰" if is_leap else "") + _month_name(lunar_month)),
    )
    slot = labels.index((lunar_month, bool(is_leap)))
    need(1 <= lunar_day <= record["month_lengths"][slot], "该月只有 %d 天" % record["month_lengths"][slot])
    offset = sum(record["month_lengths"][:slot]) + lunar_day - 1
    return date_from_jdn(jdn(*_iso_date(record["first_day"])) + offset)


def _month_name(month):
    names = ("正", "二", "三", "四", "五", "六", "七", "八", "九", "十", "冬", "腊")
    return names[month - 1] + "月"


def _day_name(day):
    tens = ("初", "十", "廿", "三")
    units = ("十", "一", "二", "三", "四", "五", "六", "七", "八", "九")
    if day == 10:
        return "初十"
    if day == 20:
        return "二十"
    if day == 30:
        return "三十"
    return tens[day // 10] + units[day % 10]


def leap_months(year):
    """该农历年若有闰月，返回月份号，否则 0。"""
    record = _lunar_table()["years"].get(str(int(year)))
    return record["leap_month"] if record else 0


# ---------------------------------------------------------------- 真太阳时

def equation_of_time_minutes(moment):
    """均时差（分钟）。NOAA 近似式，误差 < 0.5 分钟。"""
    day_of_year = moment.timetuple().tm_yday
    gamma = 2.0 * math.pi / 365.0 * (day_of_year - 1 + (moment.hour - 12) / 24.0)
    return 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma)
        - 0.040849 * math.sin(2 * gamma)
    )


def true_solar_time(moment, longitude, tz_hours=8.0):
    """北京时间 → 真太阳时。经度差与均时差分别返回，便于向用户交代换算链。"""
    need(-180 <= longitude <= 180, "经度越界：%s" % longitude)
    longitude_minutes = (longitude - 15.0 * tz_hours) * 4.0
    eot = equation_of_time_minutes(moment)
    adjusted = moment + _dt.timedelta(minutes=longitude_minutes + eot)
    return {
        "moment": adjusted,
        "longitude_minutes": round(longitude_minutes, 2),
        "equation_minutes": round(eot, 2),
        "total_minutes": round(longitude_minutes + eot, 2),
        "note": "真太阳时 = 平太阳时 + 经度差（每度 4 分钟）+ 均时差",
    }


# ---------------------------------------------------------------- 五行关系

def stem_wuxing(stem):
    need(stem in STEM_WUXING, "未知天干：%s" % stem)
    return STEM_WUXING[stem]


def branch_wuxing(branch):
    need(branch in BRANCH_WUXING, "未知地支：%s" % branch)
    return BRANCH_WUXING[branch]


def wuxing_relation(source, target):
    """返回 source 对 target 的关系：同 / 生 / 被生 / 克 / 被克。"""
    need(source in WUXING and target in WUXING, "未知五行：%s / %s" % (source, target))
    if source == target:
        return "同"
    i, j = WUXING.index(source), WUXING.index(target)
    if (i + 1) % 5 == j:
        return "生"
    if (j + 1) % 5 == i:
        return "被生"
    if (i + 2) % 5 == j:
        return "克"
    return "被克"


def relation_label(source, target):
    """把五行关系翻成体用/飞伏惯用说法。"""
    table = {"同": "比和", "生": "我生", "被生": "生我", "克": "我克", "被克": "克我"}
    return table[wuxing_relation(source, target)]


def is_clash(a, b):
    return BRANCH_CLASH.get(a) == b


def is_combine(a, b):
    return BRANCH_COMBINE.get(a) == b


def is_harm(a, b):
    return BRANCH_HARM.get(a) == b


def san_he_of(branch):
    for group in SAN_HE:
        if branch in group:
            return group
    return None
