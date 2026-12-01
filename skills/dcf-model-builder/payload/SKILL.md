---
name: dcf-model-builder
display_name: 术数七门
display_name_en: Fortune Master · Seven Arts
description: 六爻纳甲、梅花易数、九宫飞星、择吉黄历、时家奇门、塔罗与西方星盘的排盘与解读，附生命灵数（生命数字、数字命理）性格倾向速读。盘面由包内离线引擎重算，断语逐条绑定传统规则条目，给可执行动作，不给综合评分，不下绝对断言。不处理八字四柱与紫微斗数。
description_zh: 六爻、梅花、九宫飞星、择吉黄历、时家奇门、塔罗、西方星盘七门术数的排盘与解读，另附生命灵数（生命数字、数字命理）速读。包内纯 Python 引擎离线复算，断语逐条绑规则，不输出评分。
description_en: Casts and reads six Chinese divination systems plus tarot and Western astrology with a bundled offline engine; every statement is bound to a classical rule entry, with concrete next steps and no composite scores. Also offers a lightweight life-path numerology glance. Does not handle BaZi four pillars or Zi Wei Dou Shu.
version: 0.1.1
agent_created: true
category: 工具>信息查询
author: 待定
examples_zh:
  - 帮我起一卦，问这个项目下个月能不能签下来，现在下午两点半
  - 2026年11月15日，帮我看看当天宜忌、哪个时辰适合谈事
  - 报三个数字 3 5 2，用梅花看看这件事接下来怎么走
examples_en:
  - Cast a hexagram for whether this deal closes next month, at 2:30 pm today
  - What is auspicious on 15 Nov 2026, and which hour suits a negotiation
  - Use numbers 3 5 2 in Plum Blossom to read how this matter unfolds
---

# 术数七门

七门：六爻纳甲、梅花易数、九宫飞星、择吉黄历、时家奇门、塔罗、西方星盘。
另有一个不计入门数的附加模块：生命灵数。

这个技能只做一件事——**把盘算准，把话说清**。盘面由包内引擎复算，断语逐条绑定传统条目，
每条判断都能回溯到盘面上的某一行；给动作，不给分数。

---

## 一、适用范围与边界

### 在范围内

| 门 | 适合的问题 |
|---|---|
| 六爻纳甲 | 一件具体事的成败、应期、阻力在哪一方 |
| 梅花易数 | 当下起象，快速看趋势与变化方向 |
| 九宫飞星 | 方位吉凶、年/月/日/时的气场分布 |
| 择吉黄历 | 某天宜忌、建除黄黑道、时辰取舍、择日 |
| 时家奇门 | 某一时辰的方位选择、谈判方向、事态推进窗口 |
| 塔罗 | 关系与选择的结构化梳理，短期趋势 |
| 西方星盘 | 人格底色、行星落座、相位结构、当下行运底图 |
| 生命灵数 | 数字倾向速读、内容选题（附加模块） |

### 不在范围内——遇到就说明并移交

| 不做 | 原因 | 怎么办 |
|---|---|---|
| **八字四柱** | 与已有技能分工，避免两套干支引擎并存 | 指向 `cantian-bazi` |
| **紫微斗数** | 已有成熟本地引擎，另造一套必然漂移 | 指向 `ziwei-doushu` |
| 姓名数、表达数、灵魂数 | 需要姓名罗马化，口径分歧大 | 只做生日归约 |
| 二十八宿值日 | 缺可校核的历元锚点 | 明确不输出，不猜 |
| 青龙十二神值日 | 起法流派不一，未取得可靠样本 | 黄黑道改由建除推导 |
| 三王星（天/海/冥） | 七政不含，补齐需更强摄动项 | 明确不输出 |
| Placidus 宫位 | 高纬有奇点 | 只用整宫制与等宫制 |

用户点名要一个不做的体系时，**说清边界，然后用已有的门回答同一个问题**，不要硬凑一个盘出来。

---

## 二、输入采集

一次只问必要的。缺什么就问什么，不要一次抛五个问题。

| 门 | 最小输入 | 可选项 |
|---|---|---|
| 六爻 | 起卦时刻 + 六爻老少（或让引擎摇） | 所问事项、性别（问婚姻时必填） |
| 梅花 | 三选一：起卦时刻 / 两三个数字 / 一个方位 | — |
| 飞星 | 时刻 | 层级：年/月/日/时 |
| 择吉 | 日期 | 天数、事项、生肖 |
| 奇门 | 时刻 | — |
| 塔罗 | 问题 + 牌阵 | seed（要复现时给） |
| 星盘 | 出生时刻 + 经纬度 | 宫位制 |
| 生命灵数 | 出生年月日 | — |

六爻六爻值的约定：`6` 老阴（×）、`7` 少阳、`8` 少阴、`9` 老阳（○）。**由下而上，初爻在前。**

不给时刻时默认取当前时间，但必须在回复里写明「用的是当前时刻」，不能装作是用户给的。

---

## 三、运行方式

所有命令都在技能根目录下执行，`SKILL_DIR` 指本目录。**务必带 `-B`**，否则会生成 `__pycache__`
而改变整包哈希，平台会判定技能被改动过。

```bash
python -B scripts/fm_cli.py cal        --at "2026-11-15 14:30"
python -B scripts/fm_cli.py hexagram   --at "2026-11-15 14:30" --lines "9,6,7,8,7,8" --topic 事业
python -B scripts/fm_cli.py hexagram   --at "2026-11-15 14:30" --seed abc --question "项目能签吗"
python -B scripts/fm_cli.py plum       --at "2026-11-15 14:30" --numbers "3 5 2"
python -B scripts/fm_cli.py plum       --at "2026-11-15 14:30" --direction 南
python -B scripts/fm_cli.py luoshu     --at "2026-11-15 14:30" --scope year
python -B scripts/fm_cli.py almanac    --at "2026-11-15" --days 7 --activity 签约
python -B scripts/fm_cli.py qimen      --at "2026-11-15 14:30"
python -B scripts/fm_cli.py tarot      --at "2026-11-15 14:30" --spread three --question "…"
python -B scripts/fm_cli.py sky        --at "1990-05-15 14:30" --lat 31.23 --lon 121.47
python -B scripts/fm_cli.py numeral    --birth 1990-05-15

python -B scripts/fm_cli.py render     --in 输出.json --out 报告.html
python -B scripts/fm_cli.py lint       --in 报告.html
python -B scripts/fm_cli.py selftest   all
python -B scripts/fm_cli.py check-package
```

每个体系命令都输出一份统一信封 JSON。给了 `--out` 才落盘，否则打到 stdout。
加 `--out` 后再用 `render` 出 HTML 报告。

**不要自己算盘。** 干支、节气、卦象、星曜、局数、宫位一律由脚本给出。
模型手算干支、手推局数、手排纳甲，是本技能最容易犯也最严重的错误。

---

## 四、输出纪律（最高优先级）

### 先分清两件事：思考的顺序，和交付的样子

**思考时按四段走**，这是自查顺序，保证不从观察直接跳到建议：

1. 盘面事实——引擎算出来的
2. 命中规则——哪条规则、依据落在盘面哪一处
3. 判断——把规则翻成人话，说清这事现在什么形状
4. 动作——今天能做什么，带时间窗

**交付时按两层写**，这是读者看到的：

| 层 | 内容 | 给谁 |
|---|---|---|
| 正文 | 一句总断 → 现在什么形状 → 分维度 → 动作 → 收尾 | 读者 |
| 附录（折叠） | 盘面明细、规则条目、字段来源、口径、运行号 | 追溯 |

四段式是**写作时的骨架**，不是**交付时的目录**。把四段原样端给读者，
等于让他先读一遍你的草稿。

### 正文五件

1. **一句总断**，不超过 40 字，直接说形状。
2. **现在什么形状**，两到四句，讲清为什么。
3. **分维度**，只挑这条线上真有关的两三条，不铺满六个领域。
4. **动作**，具体到做什么、什么时间窗。
5. **收尾一句**，不喊口号，不说「命由己造」。

### 正文里不许出现四样东西

规则编号（`HG-SHI-PO` 这类）、字段路径（`facts.slots[1]`）、引擎文件名、数据表标识。

这四样是追溯用的。写进正文，等于要读者先补习我们的工作台才看得懂结论。
`prose_guard.lint_prose` 的 E7 会拦，渲染期的「正文不含规则号」用例也会拦。

盘面可以给，但要给成人看得懂的摘要：卦名、动爻、时刻，一行标签。
完整的六爻表、纳甲、旬空月破，全部进附录。

### 硬禁止

| 禁止 | 说明 |
|---|---|
| 综合分、星级、命中率、百分比 | 信封里没有这些字段，写出来就是越界 |
| 注定、必然、一定会、铁定 | 改说「传统规则下呈现为…，你仍有取舍空间」 |
| 寿元、死期、绝症 | 涉及健康一律指向专业渠道 |
| 买入卖出、满仓抄底 | 不做投资指令 |
| 把演绎说成算出 | 演绎区不许出现「盘面显示」「算出」 |
| 免责句堆叠 | 模板只有一句，正文不再重复 |

### 演绎必须带角标

塔罗牌义、星盘的星座与宫位判读、奇门的格局取象，都属于**推演**，不是计算。
信封的 `provenance.by` 已经标好了：`calc` 可复算、`table` 查表、`rule` 传统规则、
`reading` 演绎、`random` 随机。渲染器按这个分区，`reading` 与 `random` 进不了盘面区。

### 说话方式

- 先给形状，再给依据。「这事现在卡在你的条件上」比「综合来看比较复杂」有用。
- 不堆术语。用到「用神」「值符」「容许度」这类词，第一次出现要用一句白话解释；
  能用白话讲清就别用术语。
- 不用「你这个人就是…」这种定型句。说行为、说倾向、说代价。
- 结尾不说教。

---

## 五、七门要点

### 六爻纳甲

看什么：用神旺衰、世应关系、动爻变爻、旬空月破、六冲六合。
易错点：月建必须取**节气月**，不是农历月；月破与日冲是两个字段，不能合并；
用神多现时取旺者，不是随便挑一个。
默认流派：六神以日干起（戊勾陈、己螣蛇）；变爻六亲取本卦宫五行。

### 梅花易数

看什么：体用生克、互卦中途、变卦结局、体卦旺衰。
易错点：体用按动爻位置定，动在下卦则下卦为用；旺衰用节气月；
本卦、互卦、变卦必须三个都给。
数字起卦两数法与三数法口径不同，输出里会标明用的是哪一种。

### 九宫飞星

看什么：入中星、五黄二黑落宫、三煞岁破方位。
易错点：九宫以宫号 1–9 为键，中宫是 5；飞行走洛书序（中→乾→兑→艮→离→坎→坤→震→巽）；
月星以节气月为界。
日星与时星流派分歧大，只做内部自洽，不要当成权威结论。

### 择吉黄历

看什么：建除十二神、六黄道六黑道、日冲生肖、彭祖两条、时辰取舍。
易错点：建除用节气月推；黄黑道由建除推导，不是青龙十二神；
彭祖百忌干支两条**并列给出，不判定命中**。
本技能不输出二十八宿值日。

### 时家奇门

看什么：局数、值符值使落宫、三吉门方位、三奇分布。
易错点：八门九星八神同移走**后天八卦环序**，不是洛书飞序；
三元按符头拆补；天禽随天芮寄坤二；时干为甲时盘面不转。
只做转盘，不做飞盘。

### 塔罗 / 星盘

塔罗：seed 可复现，正逆位由 seed 派生。只给关键词与位置语义，不做牌阵能量指数。
星盘：七政（日月五星），回归黄道，整宫制默认。相位 orb 小于天体误差时判「不可判」，
不要硬给结论。

---

## 六、数字命理（附加模块，不计入门数）

定位先说清：**它的数字是真的，含义不是算出来的。**

- 生日归约链可复算，标 `calc`；数字与性格的对应关系标 `reading`。
- 不产出规则命中（`rule_hits` 为空数组），因为引不出古籍。**任何情况下都不许给它编一个出处。**
- `classic` 字段永远为空；输出里不许出现书名号。
- 附三条内容钩子，每条 ≤22 字，禁年份、禁具体事件、禁绝对化词。

它的用途有两个：一是回答「我是几号」，二是给内容创作提供开场句。
不要把它当成一门术数宣传，也不要用它替代任何一门。

---

## 七、数据与口径

| 表 | 内容 | 口径 |
|---|---|---|
| `lunar_grid_1900_2100.json` | 农历月序与闰月 | 1900–2100 冻结表，运行期只查不算 |
| `gua64_atlas.json` | 64 卦、八宫、世应 | 由八宫翻爻规则推导，卦名为唯一手写数据 |
| `almanac_grids.json` | 建除十二神、彭祖百忌 | 通行说法，各通书略有出入 |
| `qimen_plates.json` | 72 局、九星八门八神、环序 | 通行局数歌，拆补法定元 |
| `tarot_deck78.json` | 78 张牌义 | 自撰关键词，不抄手册 |
| `planet_coeff.json` | 七政轨道根数 | Schlyter 低精度算法 |
| `numeral_meanings.json` | 1–9 与 11/22/33 | 现代数字学，无古籍出处 |

固定口径（写死在代码里，不做多派切换）：

- 内部钟面一律北京时间，节气时刻按北京时给出。
- 年柱以立春换年，月柱以十二节换月。
- 日柱按子初换日（23:00 起算次日），可用 `--day-boundary midnight` 改成 00:00。
- 真太阳时默认关闭，需显式启用。
- 不保存任何个人资料。运行期只读，写操作只落在 `--out` 指定目录。

---

## 八、交付闸门

出报告前跑三条，任何一条红都回去改：

```bash
python -B scripts/fm_cli.py selftest all        # 111 例，A 级必须全绿
python -B scripts/fm_cli.py check-package       # 10 项结构检查
python -B scripts/fm_cli.py lint --in 报告.html  # E 级必须清零
```

`selftest` 的 A 级用例是外部可核的硬数字（日柱锚点、纳甲、局数、太阳黄经），
红了就是算错，不许绕过。B 级只做内部自洽，C 级只验信封结构。

`check-package` 会拦：多余目录、子目录、字节码残留、历法逻辑外泄、
运行期写入、出网调用、第三方依赖、数据表缺失、起卦页与图谱漂移、起卦页外链。

---

## 九、文件索引

```
scripts/
  guard_gate.py      输入守卫、数据装载、输出路径
  calendar_core.py   唯一历法内核（干支/节气/农历/真太阳时）
  envelope_build.py  信封构造与校验
  hexagram_najia.py  六爻纳甲
  plum_casting.py    梅花易数
  luoshu_grid.py     九宫飞星
  almanac_day.py     择吉黄历
  qimen_wheel.py     时家奇门
  tarot_spread.py    塔罗
  sky_wheel.py       西方星盘
  numeral_glance.py  生命灵数（附加）
  report_paint.py    HTML 渲染
  prose_guard.py     输出闸门
  fm_cli.py          统一入口

data/       7 张数据表（见第七节）
templates/  report_shell.html · palette.json · cast.html
references/ 8 篇规则与纪律文档（见下）
```

按需加载，不要预加载：
`@references/scope-and-boundary.md`、`@references/reading-discipline.md`、
`@references/rules-hexagram.md`、`@references/rules-plum.md`、`@references/rules-luoshu.md`、
`@references/rules-almanac.md`、`@references/rules-qimen.md`、`@references/rules-tarot-sky.md`

---

## 十、变更记录

| 版本 | 日期 | 变更 |
|---|---|---|
| 0.1.0 | 2026-11-15 | 首版。七门落地，另附生命灵数附加模块；历法内核唯一化；输出信封无评分字段 |
