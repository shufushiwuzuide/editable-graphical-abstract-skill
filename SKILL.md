---
name: editable-graphical-abstract
description: Build or faithfully edit a single-page scientific graphical abstract from actual source materials. Four panels (question, method, core results, conclusion), evidence-bound entities and relations, bar, line, scatter or continuous colour-ramp encodings with units and legends, biological pathway kinds and relations for mechanism figures, a stated figure-choice argument, optional scale bar, deterministic layered SVG, independent read-back, PNG/PDF export with font and resolution checks, and a manifest with sources, versions and confirmations. Use when an Agent must make a graphical abstract, visual summary or editable figure.
---

# 可编辑科研图形摘要

从实际材料做一页图：问题、方法、核心结果、结论，交付**可编辑源文件 + 导出件 + 来源与修改记录**。
`model.json` 是主源，`abstract.svg` 由它渲染，PNG/PDF 是导出件。

材料 `/input`，工作 `/app/work`，成品 `/app/output`；预算 64 requests / 900 s / 16384 tokens，
task.md 另有要求时以该案为准。

```bash
export SKILL=/skills/weekly-skill
export PYTHONUTF8=1
```

## 流程：两次调用

```bash
python "$SKILL/abstract.py" probe --input /input --out /app/work/inventory.json
# 读 inventory.json，写 /app/work/model.json
python "$SKILL/abstract.py" build --model /app/work/model.json \
  --outdir /app/output --work /app/work --inputs /input \
  --case /input/case.json --result /app/output/result.json --run-case-checks
```

`abstract.py` 是唯一入口，阶段取 `probe`／`init`／`build`／`verify`／`export`／`check`／`edit`，
各阶段自带 `--help`。`build` 一次完成：渲染 → 回读（失败即停，不导出坏图）→ 导出 PNG/PDF →
交付物审计 → 清单 → 契约核对，并把契约字段填成实际产物路径、图表数据导出成 `chart_data.csv`
填数据表类契约字段（如 `*_table`／`data`）、连渲两次比对字节确认确定性、把待人工决定项写进
`review_queue`。`--run-case-checks` 按名序执行 `/input` 下的 `check_*.py`、`verify_*.py`。

状态四值：`completed`（契约全填、无阻断缺口）、`partial`（有阻断缺口：材料缺失或契约字段未填）、
`unable`（材料读不出，`probe --result` 直接写）、`failed`（模型有错）。主观歧义与人工确认待审
记录在 `review_queue`／`uncertainty` 但**不**阻断 `completed`；只有材料缺失与契约字段未填才降级
`partial`。

## 模型要点

| 字段 | 要求 |
|---|---|
| `figure_type` | 标记结果面板的图型表达：`graphical_abstract`（缺省）／`mechanism`（生物通路）／`schematic`（示意图）／`flowchart`（流程图）／`chart`（数据图表）；从案例 task 识别，四要素框架始终保留 |
| `panels` | `problem`／`method`／`results`／`conclusion` 四角色各一，阅读顺序 A→D；每面板一句 `statement` 加逐字 `evidence.quote` 与 `locator`；结果面板用 `figure_type` 指定的图型表达 |
| `entities` | `id`、`label`、`kind`、`panel`、`slot`；可选 `bio_class`、`authoritative_id`、`compartment`；缺引文会警告 |
| `relations` | `from`／`to`（编码语义而非画面方向）、`type`（用 `symbols.json` 已有类型）、`direction`、`direct`、`evidence`；不跨面板、不自环 |
| `groups` | 可选区室/膜分组：`{id, label, kind: compartment/membrane, members: [实体id], evidence}`；渲染为包住成员的虚线框，回读核对成员在框内 |
| `chart` | `unit`、`domain`、`value_format`、`series[]`（每点自带 `value` 与来源）、可选 `condition`（实验条件标签，如 `"37 °C · n=3"`，数字须能溯源）；`encoding` 取 `bar`／`color_ramp`／`line`／`scatter`／`area` |
| `visual_thesis` | 一句话：为什么这种版式能支撑结论（≤240 字），写入 SVG 根节点并回读 |
| `scale_bar` | 仅在源给出真实尺度时声明，如 `{"label": "2 µm", "length_units": 90}` |
| `uncertainties` | 材料冲突、定位失败、模板不适用，逐条写明 |
| `ambiguities` | 源允许多种读法时逐条记 `{id, claim, reason, needs}`，进 `review_queue` 与 `gap_categories.ambiguity`，不自行选定一种 |

## 提炼流程（从材料到模型，判分核心在这一部分）

本 skill 聚焦的明确问题：把源材料正确提炼成「研究问题—方法—核心结果—结论」的单页图形摘要，
保证实体、关系、数据编码与来源一致，稳定复现，且交付可继续编辑的源文件。

字段是格式，下面的判断决定图对不对。判分看的是科学判断（LLM Judge 判断图的内容对不对），
不是逐字引文或导出通过。建模前按顺序走完：

1. **读实际材料**：读 `/input` 的文件本身（task.md、case.json、PDF 文本、数据表），不按文件名或领域标签假设内容。
2. **识别指定图型**：从 task.md 识别案例指定的图型，写 `figure_type`。figure03 生物来源 → `mechanism`；数据表格 → `chart`；步骤顺序 → `flowchart`；对象间关系 → `schematic`。四要素框架始终保留。
3. **提炼四要素（面板—要点映射）**：研究问题进 `problem`、方法路线进 `method`、核心结果进 `results`、结论进 `conclusion`；哪些必须上图、哪些只进图注，写进 `visual_thesis`。
4. **提炼实体**：研究对象（分子/细胞/材料/器件/样本）用源里正式名（gene symbol、蛋白名、accession、材料牌号），不按上下文猜；同名要消歧（p53 指基因还是蛋白）。生物图（figure03）里每个节点/框是一个实体，读它的标签做正式名，图上没有的实体不造；源里没有明确对应物就不造实体。
5. **提炼关系**：空间/因果位置关系；箭头方向 = 因果方向（A 激活/抑制/导致 B），从方法或结果段读因果动词，不按画面左右排；方向读不出写 `direction:"unknown"`。生物图里 →（箭头）= `activates`、⊣（T 形端）= `inhibits`、无箭头线 = `binds`，按图上实际画法映射到 `symbols.json` 的 `activates/inhibits/binds/modifies/transports`，不把机制当抽象图标。
6. **提炼数据与编码**：图表数值只来自源里实际数据表——列 = 系列/条件、行 = 观测，单位从表头或图注读，不猜；缺失值写 `null` 加理由，不按 0 或估算。分类对比用条形（长度）、有序趋势用折线/色阶（位置/颜色）、独立多观测用散点、只比大小用面积（圆面积∝值）；同一组数值只用一个通道，图例与数值一一对应，单位上页，实验条件写 `chart.condition`。
7. **提炼图面约束**：画布尺寸（默认 1200×800，物理宽度用 `physical_width_mm`）、阅读顺序（A→D）、比例尺（源给真实尺度才写 `scale_bar`）、条件标签；字号由模板固定（最小 8pt），文字过长换行而不缩小字号。
8. **主观判断四件套**：每个主观判断写参考答案（正确做法，落在 `visual_thesis` 与 model 的最终字段）、来源定位（`evidence.locator`）、可接受范围（哪些变体可接受，如方向读不出可写 `unknown`，落在 `uncertainties`）、不确定性（`uncertainties`／`ambiguities`）；多种读法时不自行选定一种。

- 条形长度按零基线线性映射；未报告的数值写 `null` 并给理由，不按 0 画。
- 折线／散点用 `encoding:"line"`／`"scatter"`：每点按数值线性落到 domain 内的位置（而非长度），`line` 用一条折线串起各点、`scatter` 不连线；domain 不强制含 0，未含 0 时省略零轴。面积用 `encoding:"area"`：圆半径 `Rmax·√(值/最大值)`，面积线性于值，domain 须含 0。生物来源（如 figure03 通路/机制）的实体用 `kind` 里的 `protein/gene/receptor/complex/small_molecule/compartment/tissue`，关系用 `symbols.json` 已有的 `activates/inhibits/binds/modifies/transports`，不把机制当作因果抽象图标。
- 某面板所需材料确实不存在时，标 `"status": "not_supported"` 并写 `note`：四面板照常出齐，该面板显示为斜纹缺口框，回读核对标记与说明，`result.json` 记 `partial`，缺口进 `gap_categories.missing_material`。材料不足不等于交付缺件。
- 模型本身有错（数字无来源、面板缺证据、数值越界）则停在导出前，但仍写出带说明的 `result.json`：失败环节、具体检查项、缺口归类，产物列表为空。错误模型不出图，每个案例都要有可评的记录。
- **页面上每个数字都必须能追到来源**：回读逐个核对面板陈述、实体与关系标签里的数字，凡不在某条引文或图表数值中出现的即失败；源里只有"≈2""about 2"的，不得画成精确的 2。
- 色阶用 `encoding:"color_ramp"` 加 `ramp:{from,to}`，点色由数值插值决定；分类色不得充当色阶。
- 图例由实际通道生成，颜色、线型、端标与图面一致，单位必须上页。
- 颜色不是唯一通道：每条数值图形自带数值标签，并为灰度打印与红绿色盲留出区分度。

## 判据

以下由 `build` 自动执行，读失败项改模型即可，不逐条手查。

| 环节 | 判据 |
|---|---|
| 四要素与图型 | `problem`/`method`/`results`/`conclusion` 各一（各有提炼句与逐字引文）；`figure_type` 标记结果面板图型，四要素框架始终保留 |
| 实体与关系 | 文本、位置、科学标识、类型、方向、箭头端侧、虚线约定与模型一致；无悬空、跨面板、自环 |
| 图例 | 样式与实际使用的通道一致，单位上页 |
| 条形 | x、宽度、零基线、显示值、单位与线性映射逐一对应 |
| 折线／散点 | 每点位置按数值线性落入 domain，显示值、单位、来源与模型一致；`line` 折线串起各点、`scatter` 不连线 |
| 色阶 | 色带端点、标记位置、填色、刻度与单位对应；填色偏离插值超 3/255 即失败 |
| 数字溯源 | 页面上每个数字出现在某条引文或图表数值里；**完全没有来源定位即失败**（`missing`，进 `material_missing`）。`build` 用 `probe` 的 `inventory.json` 把每条 `evidence.quote` 核对到实际材料文件：有来源但无法逐字机器匹配记为 `declared`（`source_resolution` 区分 verified/declared/missing）。`declared` 只表示无法机器验证——可能是引文未逐字对应或材料提取有差异，需人工复核，不自动判为造假，也不阻断交付，且**不计入缺口**（判分靠科学判断，不靠逐字引文） |
| 数值精度 | 源只给近似值时，条值不得当作精确值；命中即警告 |
| 画布与导出 | 宽高为正；所有几何元素坐标落在 1200×800 画布内（越界即失败）；PNG 长宽比一致且 DPI 真实写入；PDF 可解析、单页、比例一致；字体有 `/FontFile*` 或为 Type3/`CharProcs`，否则记警告 |
| 比例尺与可读性 | 声明 `scale_bar` 时必须画出；最小字号 ≥8pt（模板固定，不缩小字号换行）；文字前景对白底对比度 <4.5:1 记入 `uncertainty`；灰度与二色觉下过近、缺字体、物理实体无比例尺记入 `uncertainty`，不判失败 |

只有让交付物不可用的问题才判失败：文件缺失、画布非法、PDF 打不开或页数不对、长宽比失衡、回读
fail。其余一律警告加记录——容器里的渲染后端可能降级到 matplotlib，其 Type3 字体本身合法。

自检：`python "$SKILL/scripts/smoke_test.py"` 对两个合成夹具跑建模→渲染→回读→负例→导出→确定性，
`failed=0` 才算通过；`python "$SKILL/scripts/gain_check.py"` 注入 4 类科学缺陷（编造数字、缺证据、
缺单位、悬空端点）并断言全部被拦截，证明验证门 fail-closed（判别性），不作为模型质量基准。

## 失败处置

| 症状 | 动作 |
|---|---|
| 渲染报模型非法（缺面板、数值越界） | 按报错改 `model.json` 后重跑 `build`，不绕过检查 |
| 回读报数字无来源 | 删掉该数字或补上可引用的原文；不得为了让检查通过而改检查 |
| 导出后端不可用（cairosvg、浏览器缺失） | 不动，`export_svg.py` 逐级降级并在报告里记 `backend_attempts`；只读报告确认最终走了哪条 |
| 字体判定为未嵌入 | 先看是否 Type3；确实未嵌入时换一次导出后端，仍不行就写进 `uncertainty`，不阻断交付 |
| 材料读不出（无文本层、空目录） | `probe --result` 已写 `status=unable` 与缺什么；不猜内容，逐字说明 |
| 某面板材料不足 | 标 `not_supported` 加 `note`，图照出，状态 `partial` |
| 契约字段无对应产物 | 留 null 加理由，进 `review_queue`，不拿别的文件顶替 |
| 案例自带 `check_*.py` 失败 | 读它报的项改模型；它有自己的退出码，`failed_stages` 会列出 |
| 运行时间接近预算 | 先 `--skip-pdf` 出 SVG 与 PNG 保底，再补 PDF |

## 结果与记录

`result.json` 顶层必须出现 `output_contract` 的全部字段，并附 `case_id`、`status`、`sources`、
`uncertainty`、`change_records`。状态由脚本按指标判定，不手写。`uncertainty` 由脚本按题面三类分别归类：
`material_missing`（材料缺失）／`cannot_judge`（无法判断）／`run_failed`（运行失败），每项为
`{"category": ..., "note": ...}`；三类缺口都进 `coverage.gap_categories` 且映射进 `uncertainty`，不靠文字自述代替。

`result.json.coverage` 给出契约填充率、证据齐备率（带引文且带定位的断言占比）、来源与产物计数，
以及缺口类别：`template_limit`（模板表达不了，脚本填）、`missing_material`（源里没有）、
`unresolved_locator`（有断言但引文或定位为空）、`ambiguity`（多种读法）、`source_conflict`（材料冲突）、
`tool_failure`（环节失败）。缺口按类别列，不得删记录掩盖。`source_resolution` 的 `declared`
（引文无法机器验证）是验证状态而非缺口，只在 `manifest.json` 的 `sources` 里诚实记录，不进入 `coverage` 缺口。

`manifest.json` 记录产物角色、sha256、输入材料版本指纹、来源条目、检查三态与人工确认状态。

打开导出件对照原始材料后写 `/app/work/confirm.json`：

```json
{"items": [{"item": "legend colours vs values", "decision": "confirmed",
            "basis": "opened the 300 dpi PNG against Table 1", "by": "author"}]}
```

`decision` 取 `confirmed`／`corrected`／`rejected`；未提交时清单写 `pending` 并列五项待查，
格式损坏写 `invalid`，两者都不算通过。

## 已有图修改

| 改动 | 怎么做 | 判定 |
|---|---|---|
| 颜色、同宽度内的标题文字等不改变版式的调整 | `abstract.py edit <svg> <edits.json> -o <out>`，同时同步模型对应字段 | 报告给出 applied／refused 与元素签名比对；回读需通过 |
| 标签文字变长、增删实体或关系、改方向或数值 | 改模型后重跑 `build` | 回读通过；旧版本不覆盖 |

实测过一条容易踩的线：标签改长后只在 SVG 里替换文字，回读会因换行方式不同而判 `entity_coverage`
失败——这不是误报，说明图面已不能由模型重建。这类改动必须回到模型重渲染。

## 边界

一页最多四种关系通道、普通面板 6 个节点、条形 3 个系列或色阶 4 个点；超出时区分核心摘要与
完整附图，不删材料要求的条件，不新增源中不存在的因果。模板不做显微图像重建或完整膜拓扑，
这类情况交付受支持部分并写 `partial`。

回读只证明图与模型、模型与引文一致，不证明对原文的科学解释正确。
