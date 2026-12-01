"""输入守卫与数据装载。本文件不做任何计算，只负责「宁可停，不可猜」。

设计原则：
1. 所有越界、缺参、表缺失，一律抛中文单行错误，不静默兜底。
2. 数据表只读装载并缓存；运行期不往包内写任何文件。
3. 输出目录只允许由调用方显式指定，默认落在当前工作目录的 output/。
"""

import sys

sys.dont_write_bytecode = True

import json
import os

PKG_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PKG_ROOT, "data")
TPL_DIR = os.path.join(PKG_ROOT, "templates")
REF_DIR = os.path.join(PKG_ROOT, "references")
SCRIPT_DIR = os.path.join(PKG_ROOT, "scripts")

# 数据表覆盖范围：所有涉及年代推算的入口都必须先过这道门。
MIN_YEAR = 1900
MAX_YEAR = 2100

# 每张表的体积下限，用于识别「表被截断/替换成占位文件」。
TABLE_MIN_BYTES = {
    "lunar_grid_1900_2100.json": 18000,
    "gua64_atlas.json": 8000,
    "almanac_grids.json": 4000,
    "qimen_plates.json": 3000,
    "tarot_deck78.json": 20000,
    "planet_coeff.json": 3000,
    "numeral_meanings.json": 2000,
}

_LOADED = {}


class GateError(Exception):
    """本技能所有可预期错误的基类，消息必须是给人看的一行中文。"""


class InputError(GateError):
    """用户输入不成立（越界、格式错、缺必填）。"""


class DataError(GateError):
    """包内数据表缺失或损坏。"""


def need(condition, message, cls=InputError):
    if not condition:
        raise cls(message)


def check_year(year, label="年份"):
    need(
        MIN_YEAR <= int(year) <= MAX_YEAR,
        "%s %s 超出可算范围（仅支持 %d–%d）" % (label, year, MIN_YEAR, MAX_YEAR),
    )


def load_table(name, min_bytes=None):
    """按文件名装载 data/ 下的 JSON 表，首次装载后缓存。"""
    if name in _LOADED:
        return _LOADED[name]
    path = os.path.join(DATA_DIR, name)
    need(os.path.isfile(path), "数据表缺失：data/%s" % name, DataError)
    floor = TABLE_MIN_BYTES.get(name) if min_bytes is None else min_bytes
    if floor:
        size = os.path.getsize(path)
        need(
            size >= floor,
            "数据表异常：data/%s 仅 %d 字节，低于下限 %d，疑似被截断" % (name, size, floor),
            DataError,
        )
    try:
        with open(path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
    except ValueError as exc:
        raise DataError("数据表无法解析：data/%s（%s）" % (name, exc))
    _LOADED[name] = payload
    return payload


def table_exists(name):
    return os.path.isfile(os.path.join(DATA_DIR, name))


def parse_moment(text):
    """把 "2026-11-15 14:30" / "2026-11-15T14:30" / "2026-11-15" 统一成 datetime。

    只接受显式的年月日与可选时分，不猜时区、不取当前时间——取当前时间属于隐式输入，
    会让同一条命令在不同时刻给出不同结果。
    """
    import datetime as _dt

    need(isinstance(text, str) and text.strip(), "时间参数为空")
    raw = text.strip().replace("T", " ").replace("/", "-")
    raw = raw.split("+")[0].strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return _dt.datetime.strptime(raw, fmt)
        except ValueError:
            continue
    raise InputError("时间格式无法识别：%s（应为 2026-11-15 或 2026-11-15 14:30）" % text)


def now_moment():
    """显式取当前时间。仅当调用方明确表示「用现在」时才走这里。"""
    import datetime as _dt

    return _dt.datetime.now().replace(microsecond=0)


def resolve_out(path=None, name="report.html"):
    """解析输出路径。只允许写到调用方指定目录或 cwd/output，绝不写进技能包。"""
    if path:
        target = os.path.abspath(path)
        if os.path.isdir(target):
            target = os.path.join(target, name)
    else:
        target = os.path.join(os.getcwd(), "output", name)
    folder = os.path.dirname(target)
    need(
        not os.path.abspath(folder).startswith(PKG_ROOT + os.sep),
        "拒绝写入技能包目录：%s（平台按整包哈希判断技能是否被改动）" % folder,
    )
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    return target


def emit(payload):
    """把结构化结果打到 stdout，供上层程序或模型读取。"""
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False))


def fail(message, code=2):
    sys.stderr.write(message.rstrip() + "\n")
    raise SystemExit(code)
