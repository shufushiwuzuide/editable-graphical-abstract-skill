# Graphical abstract model schema

`model.json` 是唯一主源。渲染、回读、编辑和导出均围绕它工作；不得先在画图软件里绘制，
再编造一个事后模型。科学判断由 Agent 对照实际材料完成；这里定义的次坐标/槽位只是明确
的版式选择，不是材料提供的实验事实。

## 四要素骨架与结果表达

四要素单页摘要是唯一骨架：`problem / method / results / conclusion` 四面板固定。顶层 `figure_type`
标记**结果面板用哪种图型表达**（从案例 task 识别），不是脱离四要素的独立图型：

- `graphical_abstract`（缺省）：四要素摘要，结果面板用文字 + 可选图表；
- `mechanism`：生物通路（`entities` 生物 `kind` + `relations` 的 `activates/inhibits/binds/modifies/transports` + `groups` 区室/膜），实体默认落在 `results` 面板；
- `schematic`：示意图（通用实体 + 关系）；
- `flowchart`：流程图（步骤实体 + `precedes` 顺序关系）；
- `chart`：数据图表（`chart` 的 `bar`/`line`/`scatter`/`color_ramp`/`area`，固定在 `results` 面板）。

所有表达同样要求逐字 `evidence`、数字溯源和可编辑导出。某表达的材料不完整时仍写 `partial`
并在 `gap_categories` 记限制。

## 四面板

顶层包含 `title`、`figure_type`、`panels`、`entities`、`relations`，可选 `chart`、
`uncertainties` 和 `physical_width_mm`。基础单页为 1200×800 SVG 单位。若任务仅给物理宽度，使用
`physical_width_mm`，高度保持画布长宽比；不得按错误目标尺寸拉伸单页。

`panels` 必须各含一个以下角色，且不能重复：

| role | reading position | content responsibility |
|---|---|---|
| `problem` | A 左上 | 研究问题、对象与未决方向；可把待定方向标成 unknown，不预设效果 |
| `method` | B 右上 | 主要方法链与要保留的关键条件 |
| `results` | C 左下 | 来源支持的主要观察或真实数值；不把统计推断缺省为已证明 |
| `conclusion` | D 右下 | 结果支持的结论及样本/条件/因果限定，不扩张到未研究情境 |

某个面板所需的材料确实不存在时，该面板写 `"status": "not_supported"` 与 `note`（说明缺什么，≤120 字），
省略 `statement` 与 `evidence`：渲染为带斜纹的缺口框，四面板仍齐，回读核对标记与说明文字，
`result.json` 记 `partial`，缺口进 `gap_categories.missing_material`。有 `status` 而非 `not_supported` 的面板
按普通面板校验，缺引文即失败。

```json
{
  "id":"M", "role":"method", "title":"Prepare, incubate, measure",
  "statement":"One short, source-bounded visual takeaway.",
  "evidence":{"quote":"Verbatim supporting passage...","locator":"methods p.3 ¶2",
              "source":"paper.pdf sha256:a1b2c3..."}
}
```

四个角色固定阅读顺序，与 JSON 排列顺序无关。每个面板都要有一句提炼 `statement` 与
支持它的来源引文。它是视觉要点的忠实概括，不等于允许增加源中没有的新因果或结果。
过长提炼会收到警告，仍须人工打开 PNG 检查；不能强行缩小到不可读。

## 科学实体

| field | meaning |
|---|---|
| `id` | 唯一模型 id，供 SVG 与来源定位索引使用 |
| `panel` | `problem`、`method`、`results`、`conclusion` 之一 |
| `slot` | 普通面板 0–5，先按 3 列×2 行定位；有 chart 的结果面板只允许 0–2 |
| `label` | 忠实缩短的实体名、对象或条件；不用任意同义词替换科学含义 |
| `kind` | `object/material/molecule/cell/sample/method/process/result/conclusion/decision/other`；生物来源另加 `protein/gene/receptor/complex/small_molecule/compartment/tissue` |
| `type` | 源中更具体的说明（可选数据属性） |
| `bio_class` | 可选：`gene/protein/cell/material/...`；不将基因与蛋白混同 |
| `authoritative_id` | 可选：真实源支持的 accession/id；没有就不补 |
| `compartment` | 可选：已说明的空间归属，保存在 SVG 元数据中；不假装重建膜几何 |
| `color` | 可选 `#RRGGBB`；不加来源当然无法成为数值图例 |
| `evidence` | `quote`、`locator`、`source`，可加 `doi`；关系必须提供，实体缺引文会警告 |

当前模板是实体关系摘要，不是 CAD、三维细胞结构或显微图像重建。若任务要求真实显微图、
复杂膜拓扑或完整全精细通路，此模板只能完成其中受支持的部分，其余应记为限制。

## 区室分组（`groups`）

生物机制图里实体常归属某个空间区室（细胞膜、胞质、胞核、胞外）。用顶层 `groups` 表达，
渲染为包住成员的虚线框加区室标签，回读核对每个成员都落在框内。

```json
"groups": [
  {"id":"membrane", "label":"Plasma membrane", "kind":"membrane",
   "members":["REC"], "evidence":{"quote":"...","locator":"fig 3","source":"paper.pdf"}}
]
```

| field | meaning |
|---|---|
| `id` | 唯一组 id |
| `label` | 区室名，忠实于源；不用任意同义词 |
| `kind` | `compartment`（区室）或 `membrane`（膜） |
| `members` | 非空实体 id 列表，必须是 `entities` 里已有的 id |
| `evidence` | 逐字引文；区室归属也须能追到源 |

区室只是二维平面里的空间归属标注，不是膜几何重建；实体可同时带 `compartment` 文本字段
与 `groups` 归属，两者都保留在 SVG 元数据里供回读。

## 关系

每条记录含 `id`、`from`、`to`、`type`、`direction`、`label`、`direct` 和 `evidence`。
源、目标必须是本模型存在的实体且位于同一面板，不能自环、跨面板连线或悬空。跨面板的
阅读顺序由 A–D 显式指导，不把时间/因果推断默默编码为跨图箭头。

- `from/to` 编码科学语义，不是“左到右”画面方向。
- 类型与端标、流颜色、线型来自 `symbols/symbols.json`，图例由实际使用的关系种类生成。
- 未知方向用 `direction:"unknown"`；非直接证据用 `direct:false`；两者保持虚线。
- `label` 仅记录明确的过程标签，如 P、Ub、fold change；值字段另归数值数据。
- 当前一页最多四种关系通道、6 个节点/普通面板。超出时先区分核心摘要与完整附图，
  不能省略材料要求的条件或增加新的简化关系。必要时以 partial 报告模板不适用。

`symbols.json` 还保留一般关系图语义：箭头的激活/转运/过程、T 端标抑制、无向连接、
物料/能量/信息流等。新语义必须先改全部生成、验证、编辑和导出流程，不能只增加图例文字。

## 实际源数据

```json
"chart": {
  "id":"readout", "panel":"results",
  "unit":"normalized cell association (a.u.)",
  "domain":[0,2.4], "value_format":"{:.1f}",
  "series":[
    {"id":"control", "label":"Control", "value":1.0, "color":"#64748B",
     "evidence":{"quote":"Control = 1.0 a.u.","locator":"Supplement Table 1 row 3",
                 "source":"supplement.xlsx sha256:..."}}
  ]
}
```

最多三个系列，每一点都有自身原始来源。`value` 必须为有限数值；`null`、文字 unknown
或不明确的“约 2”不是 0、2 或可精确绘制的数值。每个系列 `id` 唯一，颜色为固定
`#RRGGBB`，实际条与图例共享。`value_format` 仅支持 `"{:.2f}"`、`"{:.3g}"` 这样的格式
（最大 60 位），不可任意注入格式说明。

`domain` 是显式图形显示范围，必须为递增有限区间且包含 0；任务是规定范围时使用它，
否则可基于真实值选择合适范围并把为什么截断/舍入写进取舍说明。`domain` 不是数据。
条的长度为实际值与 0 基线经共同线性尺度的距离；非线性、概率、对数或按组单独缩放不是
本模板所表达的内容。`unit` 非空且必须与源一致。测量数据不足时 `chart:null`，
结果面板仍只表达可靠定性结果，不生成任意长度或颜色的假数据条。

## 折线／散点编码（多观测值的位置映射）

`chart.encoding` 取 `"line"` 或 `"scatter"` 时，每个 series 的数值不再编码为条形长度，而是
编码为点在 domain 内的线性位置（x 位置 = (value−min)/(max−min) 映射到绘图区，y 为该点
在 series 顺序中的行）。`line` 用一条折线按 series 顺序串起各点，适合表达一组有序观测的
趋势；`scatter` 不连线，适合表达彼此独立的多观测值。

- `domain` 只需有限递增区间，**不要求包含 0**；不含 0 时省略零轴。
- 每个 series 必须有固定 `#RRGGBB` 颜色和独立数值引文；折线／散点最多容纳 8 个点。
- 每点位置与 `chart_geometry` 的 value_x 一致，回读以 `data_position` 核对（容差 0.011）。
- 折线只是把有序点串起来，不暗示相邻点之间存在源里未给出的插值；分类色不得充当数值色阶。

## 面积编码（只比大小）

`chart.encoding` 取 `"area"` 时，每个 series 的数值编码为圆的**面积**：半径 `Rmax·√(值/domain 最大值)`，
面积与数值成正比。它适用于一组同量纲数值只需要比较"谁大谁小、差多少"的情形，不表示方向或趋势。

- `domain` 必须有限递增且**包含 0**（零值坍缩为零面积），与条形一致。
- 每个 series 必须有固定 `#RRGGBB` 颜色和独立数值引文；面积最多 3 个圆。
- 圆半径由 `area_radius`（渲染与回读共用）决定，回读以 `data_area` 核对（容差 0.011）。

## 条件标签

`chart.condition` 是可选实验条件标注（如 `"37 °C · n=3"`），渲染在结果面板底部，
回读以 `chart_condition` 核对。条件里的每个数字同样要能追到来源（数字溯源覆盖条件标签）。

## 色阶编码（连续变量）

`chart.encoding` 缺省为 `"bar"`，即上面的长度编码；取值改为 `"color_ramp"` 时，同一份
来源数值改用连续色阶表达。它适用于源数据本身就是连续量、且点与点之间的远近有意义的情形：
剂量、表达水平、浓度、温度、时间等。分类条件（处理组、基因型、材料种类）不是连续变量，
应继续用条形或文字标签。

```json
"chart": {
  "id":"dose_ramp", "panel":"results", "encoding":"color_ramp",
  "unit":"a.u.", "domain":[0.5,12.0], "value_format":"{:.1f}",
  "ramp":{"from":"#FDE68A","to":"#B91C1C"},
  "series":[
    {"id":"low_dose", "label":"Low dose", "value":2.4, "color":"#F2C578",
     "evidence":{"quote":"Low dose = 2.4 a.u.","locator":"Table 1 row 2",
                 "source":"source.md line 16"}}
  ]
}
```

| field | meaning |
|---|---|
| `ramp.from` / `ramp.to` | 渐变两端，必须是 `#RRGGBB`；`from` 对应 `domain` 最小值，`to` 对应最大值 |
| `series[].value` | 必填有限数值，且必须落在 `domain` 区间内；位置 = (value−min)/(max−min) |
| `series[].color` | 可选 `#RRGGBB`；缺省时渲染器按 value 的线性位置插值取色 |
| `domain` | 色阶只需有限递增区间，**不要求包含 0**（没有零基线概念） |

颜色插值在 sRGB 三个通道上线性进行，使渲染器与回读器从同一模型得到完全相同的
`#RRGGBB`。若显式给出 `series[].color`，它必须与插值结果在每通道 ±3/255 以内一致；
超出时 `abstract_lib.py` 报 `series_colour_mismatch`，因为图例颜色已经不再对应该数值。
色阶最多容纳 4 个点（条形仍是最多 3 个系列），每点都要有自己的数值来源引文。

渲染结果包含：一条 `<linearGradient>` 填充的水平色带（`data-role="ramp-strip"`，带
`data-from`/`data-to`），domain 两端与中点的刻度文字（带单位，`data-role="ramp-tick"`），
以及每个 series 一个圆形标记（`data-role="ramp-marker"`，带 `data-value`、`data-cx`、
`data-color`、`data-series-id`）和它旁边的 label 与数值文本。色带、标记、刻度都有稳定
id；标记圆心 x 与数值在 domain 中的线性位置一致，容差 0.011 画布单位。

**边界：色阶不是分类色。** 不能把一个分类调色板（为区分类别而选的颜色）直接当作色阶，
也不能用色阶给无序类别强行排出高低。反过来，色阶端点不应复用面板强调色或系列分类色。
只有源数据给出真实连续数值时才声明色阶；没有数值就 `chart:null`，不凭颜色深浅暗示
不存在的数量差异。

## 选型理由（`visual_thesis`）

题面第一项是"选什么图、为什么这张图能说明问题"。这个判断必须写下来，否则读者无法区分
"设计"与"应付"：

```json
"visual_thesis": "三种条件只有一个测量读数不同，因此共享零基线的等长条形就是论证本身；画通路图会暗示源并未检验的机制。"
```

一句话，≤240 字符，指明**版式选择与结论之间的论证关系**，不是论文摘要。渲染时写入根节点
`<metadata data-role="visual-thesis">`，回读比对模型与页内文本，清单同样记录；缺失时模型
校验给 `visual_thesis_missing` 警告，类型错误或超长报错。

## 比例尺（仅当源给出真实尺度）

物理对象（细胞、材料、器件、样本）没有比例尺就无法被定量阅读，但自拟尺度比没有更糟。
因此比例尺只在源材料明确给出尺度时声明：

```json
"scale_bar": {"label": "2 µm", "length_units": 90, "x": 1152, "y": 700}
```

`length_units` 是画布单位长度，`label` 必须与源写法一致（含单位符号）。缺失时渲染器不画，
`verify_deliverable.py` 在有细胞/材料/样本/器件类实体而无比例尺时给出
`scale_bar_absent_for_physical_entities` 提示，由 Agent 决定记入 `uncertainty` 还是回到材料补证据。

## 回读的严格范围

`verify_abstract.py` 检查四个角色、来源与面板陈述、各实体的文本和位置、科学标识、
关系类型/方向/箭头几何、虚线、图例样式，以及真实条形矩形的 x、width、零基线、显示值、
单位、线性映射和图例。数值反例与颜色图例不一致会失败。色阶编码走同一回读入口，但跳过
条形专有的 `data_length`、`data_zero_baseline`、`data_x/width` 判据，改为核对色带
from/to、每个标记的 data-value/圆心位置/填充色、domain 两端刻度与单位；任一不符即 fail。

它**不能证明模型自己对原始材料的科学解释正确**，也不能只有引用存在就赋予源所没有的
因果强度。对原文、上下文与图注的再次阅读已由 Agent 进行，未明确项进入 uncertainties。
