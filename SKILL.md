---
name: editable-graphical-abstract
description: Create or faithfully edit a single-page scientific graphical abstract from actual source materials. Uses fixed A research question, B method, C core results, D conclusion panels; evidence-bound entities and relations; actual numeric bar encodings with units, domains, zero baselines and matching legends; deterministic editable SVG; independent read-back; PNG/PDF export and source-aware changes. Use when an Agent is asked to make a graphical abstract, visual research summary or editable figure summarizing source material.
---

# 可编辑科研图形摘要

目标：从实际材料形成**问题—方法—核心结果—结论**的单页视觉摘要。主产物是
`model.json`、分层可编辑 `abstract.svg`、真实 PNG/PDF、来源映射与核验报告。
不把正文拼图缩放堆叠，不把合理推断冒充源数据，不把只读 PNG 当成可编辑源。

平台安装本 Skill 在 `/skills/weekly-skill`，工作文件在 `/app/work`，最终材料在
`/app/output`。默认执行预算 64 requests / 900 s / 16384 response tokens；先保存保底结果
和已核验中间版本，再改进。若实际 task.md 有不同路径或明确要求，以该案任务为准。

```bash
export SKILL=/skills/weekly-skill
export PYTHONUTF8=1
export MPLCONFIGDIR=/app/work/.mpl
```

## 核心约束

1. **材料优先**：读取实际 `/input/case.json`、task.md、论文/表格/SVG/图片和
   `environment/resources.yaml`（若有）。不得以生物、材料、器件等标签推定内容。
2. **四要素都不是空话**：A 问题、B 方法、C 结果、D 结论各有忠实提炼和支持引文；
   结果到结论保留样本、条件、限定。科学不确定性不是用虚线或图例遮盖的对象。
3. **方向按语义，数据按记录**：箭头指向实际目标，不取决于画面左右；数字必须来自
   随案真实记录，不从图像像素测出精确值，不把缺失当 0。
4. **图例由模型生成**：同一类型的颜色、线、端标在路径与图例中必须相同。面板色
   只区分章节，数据系列色专属于对应记录，不能混为数值色阶。
5. **复现与可修改**：同一模型生成逐字节一致的 SVG；每个主要元素保留 id、语义属性、
   来源与定位。结构修改回到模型重跑，外观局部修改也同步模型，不篡改图面来通过验证。
6. **诚实边界**：SVG 与合同格式通过只证明一致性，不证明模型的科学解释必然正确。

## 1. 读任务并创建保底结果

```bash
mkdir -p /app/work /app/output
find /input -maxdepth 3 -type f -print
sed -n '1,300p' /input/task.md                 # 路径以实际发现为准
python "$SKILL/scripts/init_result.py" \
  --case /input/case.json --work /app/work --output /app/output
```

从 case 原文读取 `case_id`、图号、目标尺寸、DPI、色彩、格式、是否真的要求 chart，
以及 `output_contract` 的每个字段。保留其键与结构，不以后续默认列表替换原契约。
脚本初始化 `case_id/status/sources/uncertainty` 和全部契约字段；没有明确 case ID 时
`case_id:null` 并说明理由，不把论文 ID、材料 ID 或文件名冒充 `case_id`。

## 2. 读取真实材料并建立可定位摘录

```bash
MATERIAL=/input/materials       # 替换为实际目录，或逐个指定材料文件
python "$SKILL/scripts/parse_sources.py" \
  --input "$MATERIAL" --out /app/work/sources/inventory.json
```

真实 PDF 优先直接提取文本，同时保留 sha256 与页码；需要时以实际 PDF 用 pdftotext/
pdftoppm/OCR 或环境提供的工具解析。来源图示、附加 SVG、Office 文件分别识别，不因文件
扩展名猜内容。索引器不做语义抽取，Agent 仍须阅读研究问题、方法、图题、数据表、
注释和限制。

按“原文—面板—要点”记录：哪些必须上图，哪些只进图注/结果说明；不为了信息密度把一些
材料支持的条件删掉。检查数据是否真可绘制，详见 [references/data-readiness.md](references/data-readiness.md)。

## 3. 编写四面板模型

阅读 [references/abstract-schema.md](references/abstract-schema.md)，由 Agent 亲自
选择核心实体、关系、结果与结论；脚本不能替代这部分科学判断。

```json
{
  "title":"Short source-faithful study synopsis",
  "panels":[
    {"id":"P","role":"problem","title":"Question",
     "statement":"A source-bounded unresolved question.",
     "evidence":{"quote":"Actual supporting passage","locator":"p.1 ¶2","source":"paper.pdf"}},
    {"id":"M","role":"method","title":"Method",
     "statement":"Principal method chain.",
     "evidence":{"quote":"Actual methods passage","locator":"p.3 ¶1","source":"paper.pdf"}},
    {"id":"R","role":"results","title":"Main result",
     "statement":"Observed result with its scope.",
     "evidence":{"quote":"Actual results passage","locator":"p.5 ¶2","source":"paper.pdf"}},
    {"id":"C","role":"conclusion","title":"Conclusion",
     "statement":"Supported conclusion, retaining conditions.",
     "evidence":{"quote":"Actual conclusion passage","locator":"p.7 ¶3","source":"paper.pdf"}}
  ],
  "entities":[
    {"id":"S","panel":"method","slot":0,"label":"Sample","kind":"sample",
     "evidence":{"quote":"Samples were ...","locator":"p.3 ¶1","source":"paper.pdf"}}
  ],
  "relations":[],
  "chart":null
}
```

以上只是**接口片段，不是科研结论**。若加 `chart`，每个 series 均须真实数值、单位、
独立引文和固定颜色；显示 domain 必须递增且含 0。未知关系方向用 `unknown`、间接用
`direct:false`；不预设影响一定为正。预期平台含生物机制材料（例如 figure03）时，
保留基因/蛋白/细胞等对象区别、修饰标签和区室归属，不把机制当作因果抽象图标。

画前执行：

```bash
python "$SKILL/scripts/abstract_lib.py" /app/work/model.json \
  --out /app/work/model-check.json
```

exit 0 才进入渲染（保留并解释 warning）。四角色缺失、重复 ID/槽位、悬空关系、
nullable numeric、缺单位、缺每个 series 的数值证据、无零基线 domain、颜色非法均拒绝。
单页模板最多三条数据系列、四类关系通道和普通面板 6 个实体；超过容量时先区分核心摘要
与完整附图，不能静默删条件或捏造关系。模板不适用部分标 partial。

## 4. 稳定渲染分层 SVG

```bash
python "$SKILL/scripts/make_abstract.py" /app/work/model.json \
  -o /app/output/abstract.svg --report /app/work/render.json
```

固定角色顺序和显式 slot 消除随机换版；状态与不确定性随模型保留，而不是每次生成新版。
节点/关系/面板/系列/图例均为独立 SVG 组，文字为实际 `<text>`，而非路径化截图。
来源写入 `data-evidence-*`；series 保留数值、颜色、引文与计算长度元数据。
如果任务提供物理宽度，使用 `physical_width_mm` 并保持单页长宽比，不任意扭曲。

## 5. 独立回读并检查视觉输出

```bash
python "$SKILL/scripts/verify_abstract.py" /app/work/model.json /app/output/abstract.svg \
  --out /app/output/verify.json
```

回读文件并检查：

- A–D 角色、标题、提炼、面板矩形、实体标签、槽位、科学标识和来源属性；
- from/to、类型、方向、端标、箭头尖端的实际位置、虚线与图例样式；
- series 数值对源、SVG 真实矩形宽度与位置、线性 domain、零基线、显示值、单位和颜色。

坐标比较采用与两位小数序列化一致的 `0.011` 单位容差，不降低数值/语义要求。
**未检查源文本到模型的语义提取**由 Agent 再次对照实际材料完成。任何 fail 均在模型或
原始提取层修复并完整重跑；不能仅删检查项。长期感叹号/问号贴在节点、标签或条图溢出等
视觉问题，要在 PNG 目检中修复，不仅看 JSON pass。

## 6. 真实导出和校验

```bash
python "$SKILL/scripts/export_svg.py" /app/output/abstract.svg \
  --outdir /app/output --dpi 300 --pdf
```

按实际工具情况走 cairosvg → 浏览器 → matplotlib → PIL（PNG）后端，记录实际 backend、
失败降级、像素尺寸、DPI、RGB/RGBA、PDF 文本对象与矢量情况。目标参数不同时使用 task.md。
`cairosvg` 仅在必要时安装。matplotlib 支持 CJK 字体选择、虚线、彩色/双端箭头及
TrueType 矢量文本；找不到 CJK 字体必须报告，不得声称中文已正确嵌入。

打开 PNG 核验视觉层级和条件注释；PDF 优先真实矢量后端，不能仅根据 `.pdf` 后缀声称可
检索。保留 `abstract.svg`、源数据和核验历史，PNG/PDF 是其实际导出件而非主源。

## 6b. 交付物审计（导出之后必跑）

```bash
python "$SKILL/scripts/verify_deliverable.py" \
  --svg /app/output/abstract.svg --png /app/output/abstract_300dpi.png \
  --pdf /app/output/abstract.pdf --model /app/work/model.json \
  --out /app/work/deliverable.json
```

审计对象是**交付物本身**，不是模型，共六项硬检查加四类风险提示：

| 检查 | 判据 |
|---|---|
| `svg_canvas_positive` | 画布宽高为正；有 `physical_width_mm` 时按此换算 |
| `png_aspect_matches_svg` / `png_dpi_at_least_200` | PNG 长宽比与画布一致；DPI 元数据真实写入（文件名写 300 不等于文件带 300） |
| `pdf_header` / `pdf_single_page` / `pdf_aspect_matches_svg` | PDF 可解析、单页、页框比例与画布一致 |
| `legend_series_complete` / `legend_unit_on_page` | 每个系列有图例项，单位出现在页面上 |
| `scale_bar_rendered` | 模型声明 `scale_bar` 时，比例尺与标签必须真的画出来 |
| `encoding_has_value_labels` | 每条数值图形自带数值标签，颜色不是唯一通道 |

风险提示（不判 fail，但必须写进 `uncertainty`）：`grayscale_encodings_close`（两个编码
在灰度下过近）、`cvd_close_but_labelled`（红色盲/绿色盲模拟下过近，但每条带数值标签，
仍可读）、`scale_bar_absent_for_physical_entities`（有细胞/材料/样本/器件类实体却没声明
比例尺）、`font_not_installed`（声明字体本机缺失）。

比例尺只在源材料给出真实尺度时声明，形如
`"scale_bar": {"label": "2 µm", "length_units": 90}`；不得按图面美观自拟尺度。CVD 模拟
在 `verify_deliverable.py` 内按线性 RGB 近似做 red-green 二色觉变换，只用于发现同色陷阱，
不替代人工判读。

## 7. 结构化结果与修改记录

将 `model.json`、`abstract.svg`、PNG/PDF、材料索引、模型校验、`verify.json`、
导出报告、关键要素与来源映射加入 `result.json`。原始契约字段必须全部在顶层覆盖，`case_id`
和状态匹配实际输入；附 `sources`、`uncertainties`、`change_records`、`validation` 与
`export_checks`。不得以文字说明代替真实图稿，不得污染正式 result 以本地测试分数。

```bash
python "$SKILL/scripts/check_result.py" \
  --case /input/case.json --result /app/output/result.json
```

缺失材料、含义歧义、工具失败和不适用的模板边界分开记录；能完成的先交付，`completed`
不掩盖未满足的目标格式/必需科学要素。

## 已有图修改

先备份原 SVG 和模型，留存 before 检查。主源建议随修改演进，但旧版本不可覆盖。

| change | operation | fidelity check |
|---|---|---|
| 标题等局部外观 | 编辑器 `ops` 修改 SVG，同时同步模型标题/对应字段 | 实际 applied 数量、未变元素签名、重新回读与导出 |
| 实体/连接/方向/阶段/取舍 | 更新实际来源和模型，完整重渲染新版本 | before/after model、实体验证、图例、箭头几何 |
| 新数值或新组 | 修改数值、单位、domain、颜色源与 series 源；必要时补充真实chart工具 | 条形和图例重新计算，必须能追原数据 |
| 源有冲突或无法定位 | 保留原文与定位，拒绝作无凭据的外观修改 | uncertainty/人工确认与 partial 状态 |

最小修改操作的实际键是 **`ops`**，标题值是 **`text`**：

```json
{"ops":[{"op":"set_title","text":"Revised source-bound summary",
          "reason":"user requested a title-only edit","source":"user instruction"}]}
```

```bash
python "$SKILL/scripts/edit_svg.py" /app/work/abstract_before.svg /app/work/edits.json \
  -o /app/output/abstract_edited.svg --out /app/output/edit-report.json
python "$SKILL/scripts/verify_abstract.py" /app/work/model.json /app/output/abstract_edited.svg \
  --out /app/output/verify_edited.json
```

`ops` 缺失或为空现在直接 exit 2，不能以相同的 before/after 文件声称修改成功。
refused/failed 操作 exit 3，记录拒绝原因与未变状态；允许 applied 与其他 refused 并存，
不能把报告头状态当整体科学验收。字符串修改后的 model 要与文本镜像一致。
根节点的 `data-generator` 在 XML 重写后被保留，因此仍可进行版本检查。

## 最小示例与维护

`examples/abstract-demo/` 是明确标注的**全合成接口夹具**，含 source、model、真实
editable 示例输出 `abstract.svg` 与 `verify.json`，不构成真实论文发现、基准白板或
统计实验。图上 1.0、1.4、2.0 仅为该文件的测试输入。

```bash
python "$SKILL/scripts/smoke_test.py"
```

测试包含合法模型、生成、回读、故意改变实际柱宽的反例非零退出、同输入源 SVG 哈希一致、
PNG/PDF 导出。增加或改动逻辑时添加失败用例，并实际查看导出的 PNG；逻辑改动不得只更新
说明文档。其他限制见 [references/abstract-schema.md](references/abstract-schema.md)。
