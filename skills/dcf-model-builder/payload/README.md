# fortune-master 维护说明

面向维护者，不面向使用者。使用者看 `SKILL.md`。

## 安装与校验

```bash
# 源码仓
cd C:/dev/wb-skills/fortune-master
python -B scripts/fm_cli.py selftest all      # 111 例，A 级必须全绿
python -B scripts/fm_cli.py check-package     # 10 项结构检查

# 全绿后安装到用户级
cp -r . ~/.workbuddy/skills/fortune-master
cd ~/.workbuddy/skills/fortune-master
python -B scripts/fm_cli.py check-package
```

**必须带 `-B`。** 不带会生成 `scripts/__pycache__/`，整包哈希变化，平台判定技能被改动。
代码里已设 `sys.dont_write_bytecode = True`，但命令行加 `-B` 是第二道保险。

## 设计约束（改代码前先读）

1. **历法只有一个入口**。所有干支、节气、农历、月建、旬空的运算必须在 `calendar_core.py`。
   `check-package` 第 4 项会扫其它文件里是否出现 `jdn(`、`% 60`、`def pillars`，命中即红。
   这条来自参考实现的事故：同一套日干支算法在五个文件里各写一遍、用了三个不同锚点。
2. **计算层只吐 JSON**。所有引擎返回信封，不返回排版好的文本。渲染单独一层。
3. **运行期只读**。写操作只允许在 `report_paint.py`、`guard_gate.py`、`fm_cli.py`，
   且只能写到用户指定目录。`check-package` 第 5 项会拦。
4. **信封没有评分字段**。`envelope_build.py` 会递归扫描 `score/rating/confidence` 等键名，
   出现即校验失败。不要在 `meta` 里开洞。
5. **断语必须绑规则**。`verdict.mode` 为 `rule-bound` 时，每条 statement 必须有 `rule_ids`
   且指向已命中的规则；`reading-only` 时 `rule_hits` 必须为空数组。

## 数据表维护

七张表都在 `data/`，都是构建期生成的静态数据，运行期只读。

| 表 | 重新生成方式 |
|---|---|
| `lunar_grid_1900_2100.json` | 从已验证的农历表转换（只取数据不取代码），转换后用六个年份复核 |
| `gua64_atlas.json` | 由八卦二进制 + 京房八宫翻爻规则推导，卦名是唯一手写数据 |
| `almanac_grids.json` | 建除十二神、彭祖百忌，通行说法 |
| `qimen_plates.json` | 72 局局数歌、九星八门八神本位、后天八卦环序 |
| `tarot_deck78.json` | 78 张牌义关键词，自撰 |
| `planet_coeff.json` | Schlyter 低精度轨道根数与摄动项 |
| `numeral_meanings.json` | 1–9 与 11/22/33 含义与内容钩子 |

### 改完 `gua64_atlas.json` 必须同步起卦页

`templates/cast.html` 里内嵌了一份 `const GUA = {...}` 的 64 卦名表。
它是构建期注入的，不是手写的。图谱一改，两者就会漂移。`check-package` 第 9 项专门比对这两处，
不一致直接红。

重新注入的办法：读 `data/gua64_atlas.json`，取 `code → name` 的 64 条映射，
序列化成 JSON，替换 `cast.html` 里 `const GUA = ` 到紧随的分号之间的内容。

## 几条已知取舍（不是遗漏）

| 项 | 状态 | 原因 |
|---|---|---|
| 二十八宿值日 | 不做 | 缺可校核的历元锚点。编一个会让每一天都错，宁可不用 |
| 青龙十二神值日 | 不做 | 起法流派不一（青龙起子/起寅各有传承），未取得可靠样本 |
| 飞盘奇门 | 不做 | 与转盘是两套盘面，混做必然自相矛盾 |
| 三王星 | 不做 | 七政不含；补齐需更强摄动项，误差可能到一两度 |
| Placidus 宫位 | 不做 | 半弧三等分迭代，高纬有奇点 |
| 八字四柱 | 不做 | 与 cantian-bazi 分工 |
| 紫微斗数 | 不做 | 已有 ziwei-doushu，两套同源引擎必然漂移 |
| 姓名数 / 表达数 | 不做 | 需姓名罗马化，口径分歧大 |

这些都在 `meta.unsupported` 与 `data/*.json` 的 `not_included` 里显式登记，
不是悄悄省略。

## 自测分级怎么读

- **A 级**：外部可核的硬数字。日柱锚点、纳甲 48 值、64 卦八宫、72 局、太阳黄经、日食合朔。
  红了就是算错，不许绕过。
- **B 级**：内部自洽。六冲卦十卦、六合卦八卦、建除为破 ⟺ 支冲月建、天禽随天芮。
  允许红，但必须在输出里记录。
- **C 级**：只验信封结构。不断言数值。

新增引擎时，`selftest()` 返回 `[{name, grade, ok, detail}]` 的列表即可被 `fm_cli` 汇总。

## 上架注意

- frontmatter 只用平台认识的字段：`name / description / description_zh / description_en /
  display_name / display_name_en / version / agent_created / category / author / examples_zh / examples_en`。
  不要写 `keywords / runtime / network`，平台不认，只是噪声。
- `category` 选 **工具>信息查询**。
- `description_zh` 里保留了「生命灵数、生命数字、数字命理」三个词。这是搜索侧的曝光来源，
  不要因为「它不是一门术数」就把词删掉。
- 上架前把 `author` 填上。
