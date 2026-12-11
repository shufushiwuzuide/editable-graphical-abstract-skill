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

## 阶段与验收指标

每一阶段都有能判真假的产出，前一阶段不过不进入下一阶段。

| 阶段 | 做什么 | 验收指标 | 判据来源 |
|---|---|---|---|
| 1 读任务 | 读 `case.json`、task.md、材料、`environment/resources.yaml`；建材料索引 | 每个材料文件有路径、类型、哈希与可读文本量 | 索引与文件系统一致 |
| 2 立模型 | 四面板 + 实体 + 关系 + 数值，每条绑引文与定位；写下一句选型理由 `visual_thesis` | 四角色齐备；无引文的实体/关系为零；选型理由指明版式与结论的论证关系 | `abstract_lib.py` 校验通过 |
| 3 渲染 | 由模型生成分层 SVG，图例与比例尺按实际使用生成 | 两次渲染字节一致；每个元素有 id 与语义属性 | `stable_hash` 一致 |
| 4 回读 | 逐项核对文本、位置、箭头端侧、条形长度与数值 | 无 fail；warn 逐条说明 | `verify_abstract.py` 状态 |
| 5 导出 | PNG 300 dpi 与单页矢量 PDF，记录实际后端与降级 | 长宽比、DPI、页数、页框比例一致 | `verify_deliverable.py` |
| 6 收尾 | 一次调用完成交付审计、清单与契约核对 | 清单自洽、哈希可复算、契约字段零缺失、硬失败为零 | `finalize.py` 结论 |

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
独立引文和固定颜色；条形显示 domain 必须递增且含 0（`encoding:"color_ramp"` 的连续
色阶只要求递增有限区间，见 schema）。未知关系方向用 `unknown`、间接用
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
- series 数值对源、SVG 真实矩形宽度与位置、线性 domain、零基线、显示值、单位和颜色；
- `encoding:"color_ramp"` 的连续色阶与条形走同一回读路径：核对色带 from/to、每个标记的
  data-value、线性圆心位置与填充色（插值色或已通过 ±3/255 校验的声明色）、domain 两端
  刻度与单位；条形专有判据在色阶分支跳过，但容差和证据要求不降低。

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

## 6b. 收尾：审计、清单与契约（一次调用）

```bash
python "$SKILL/scripts/finalize.py" --model /app/work/model.json \
  --svg /app/output/abstract.svg --png /app/output/abstract_300dpi.png \
  --pdf /app/output/abstract.pdf --outputs /app/output --work /app/work \
  --inputs /input --result /app/output/result.json --case /input/case.json
```

一次调用跑完三件事并给出单一 JSON 结论，检查项与单独执行时完全一致：

| 环节 | 判据 |
|---|---|
| 交付物审计 | 画布为正；PNG 长宽比与画布一致、DPI 元数据真实（文件名写 300 不算）；PDF 可解析、单页、页框比一致；字体字典有对应字体流或为 Type3/CharProcs（嵌入），未嵌入则记风险；图例项齐全、单位上页；声明了 `scale_bar` 就必须真的画出；每条数值图形自带数值标签 |
| 清单 | 每个文件的角色、字节数、sha256；输入材料的版本指纹；按面板、实体、关系、数值汇出的来源条目（来源名、定位、引文头部）；回读与审计的 pass／warn／fail 三态；人工确认状态；不含时间戳，两次生成字节一致，`--check` 可复算 |
| 契约 | `output_contract` 全部字段出现在顶层，缺字段或 null 必须有理由；`case_id` 与 status 匹配实际输入 |

风险提示（写进 `uncertainty`，不判失败）：灰度下两色过近、二色觉模拟下过近但带数值标签、
有物理实体却未声明比例尺、声明字体本机缺失、字体未嵌入。

比例尺只在源给出真实尺度时声明（`"scale_bar": {"label": "2 µm", "length_units": 90}`），
不得自拟。硬失败只留给"交付物不可用"：文件缺失、画布非法、PDF 打不开或页数不对、比例失衡。

## 7. 结构化结果与修改记录

**人工确认是必填项。** 打开导出的 PNG 与原始材料对照后，把判断写进 `/app/work/confirm.json`：

```json
{"items": [
  {"item": "panel statements vs quoted passages", "decision": "confirmed",
   "basis": "re-read paper.pdf p.3 ¶2", "by": "author"},
  {"item": "legend colours vs values", "decision": "corrected",
   "basis": "ramp end point did not match Table 1; re-rendered", "by": "author"}
]}
```

`decision` 取 `confirmed`／`corrected`／`rejected`。未提交该文件时清单写
`pending` 并列出五项待查（面板陈述、关系方向、数值与图例、标签可读性、导出规格），
格式损坏写 `invalid`，两者都不算通过；有 `corrected` 或 `rejected` 时写
`partially_confirmed` 或 `contains_rejection`，并保留原始决定。`sources_and_changes`
这一契约字段应同时写入元素来源、版本、数据映射与这份确认结果。

清单不替代回读：它证明"交付了什么、追到哪、检查结果如何"，不证明模型的科学解释正确。

将 `model.json`、`abstract.svg`、PNG/PDF、材料索引、模型校验、`verify.json`、
`deliverable.json`、`manifest.json` 与来源映射加入 `result.json`；附 `sources`、
`uncertainties`、`change_records`、`validation` 与 `export_checks`。不得以文字说明代替
真实图稿，不得污染正式 result 以本地测试分数。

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
