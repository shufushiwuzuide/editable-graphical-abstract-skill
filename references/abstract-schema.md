# Graphical abstract model schema

`model.json` 是唯一主源。渲染、回读、编辑和导出均围绕它工作；不得先在画图软件里绘制，
再编造一个事后模型。科学判断由 Agent 对照实际材料完成；这里定义的次坐标/槽位只是明确
的版式选择，不是材料提供的实验事实。

## 四面板

顶层包含 `title`、`panels`、`entities`、`relations`，可选 `chart`、`uncertainties` 和
`physical_width_mm`。基础单页为 1200×800 SVG 单位。若任务仅给物理宽度，使用
`physical_width_mm`，高度保持画布长宽比；不得按错误目标尺寸拉伸单页。

`panels` 必须各含一个以下角色，且不能重复：

| role | reading position | content responsibility |
|---|---|---|
| `problem` | A 左上 | 研究问题、对象与未决方向；可把待定方向标成 unknown，不预设效果 |
| `method` | B 右上 | 主要方法链与要保留的关键条件 |
| `results` | C 左下 | 来源支持的主要观察或真实数值；不把统计推断缺省为已证明 |
| `conclusion` | D 右下 | 结果支持的结论及样本/条件/因果限定，不扩张到未研究情境 |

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
| `kind` | `object/material/molecule/cell/sample/method/process/result/conclusion/decision/other` |
| `type` | 源中更具体的说明（可选数据属性） |
| `bio_class` | 可选：`gene/protein/cell/material/...`；不将基因与蛋白混同 |
| `authoritative_id` | 可选：真实源支持的 accession/id；没有就不补 |
| `compartment` | 可选：已说明的空间归属，保存在 SVG 元数据中；不假装重建膜几何 |
| `color` | 可选 `#RRGGBB`；不加来源当然无法成为数值图例 |
| `evidence` | `quote`、`locator`、`source`，可加 `doi`；关系必须提供，实体缺引文会警告 |

当前模板是实体关系摘要，不是 CAD、三维细胞结构或显微图像重建。若任务要求真实显微图、
复杂膜拓扑或完整全精细通路，此模板只能完成其中受支持的部分，其余应记为限制。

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
单位、线性映射和图例。数值反例与颜色图例不一致会失败。

它**不能证明模型自己对原始材料的科学解释正确**，也不能只有引用存在就赋予源所没有的
因果强度。对原文、上下文与图注的再次阅读已由 Agent 进行，未明确项进入 uncertainties。
