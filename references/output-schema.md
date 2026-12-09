# 输出契约与结果格式

本文说明图形摘要 Skill 的结构化结果。实际 `/input/case.json` 中的
`output_contract` **优先于所有默认示例**；不能只按本文件默认键提交。

## 1. 输入读取

真实 case 常提供 `case_id`、原始材料、目标图号/格式/尺寸/分辨率、任务正文和
`output_contract`。这些只是可能字段；实际文件是什么就读取什么。
`output_contract` 可为字典（键=必需字段）、列表（字符串或带 `name/field/key` 的
对象）或缺失。存在时，结果必须逐项在顶层保留其字段；尚不能回答用 `null` 并在
`null_reasons` 写理由。缺失时使用 `init_result.py` 的默认契约，而不是自行发明键名。

`case_id` 只取明确的 `case_id/caseId/id/caseID`（允许嵌套 `case` 对象）。没有则不猜，
保留 `null` 并记录理由。不得把不同材料、论文、任务或文件名误标为此 ID。

```bash
python /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --work /app/work --output /app/output
```

脚本保留 `status:"running"` 和可增量更新字段，已推进的 result 默认不覆写。
若初始化探针失败，应保存报错文件并解释，不能只写一个看似 `complete` 的结果。

## 2. 图形摘要主源与核验报告

- `model.json`：完整的 A–D role panel、entity/relation/slot、可绘制的 chart 数据和 uncertainty；
- `abstract.svg`：可编辑分层 SVG；`data-generator` 标识版本，`data-entity-id`/
  `data-relation-id`/`data-series-id` 指回模型，`data-evidence-*` 支持来源定位；
- `model-check.json`：画前字段、角色、槽位、方向和数据完整性检查，错误代码与准确定义
  见 [abstract-schema.md](abstract-schema.md)；
- `render.json`：固定画布/阅读顺序、生成器和布局警告；
- `verify.json`：SVG 独立回读，包含实体、关系、图例和数值检查结果；
- `rendered_preview`、PNG/PDF 记录：真实路径、实际格式、像素尺寸、DPI、后端、
  颜色和字体/矢量文本检查。

部分结果不能隐藏 fail 或被拒操作。`verify.json.status="pass"` 表示源模型与 SVG 一致，
不是没有源提取错误。须与人的源检验/不确定性一并使用。

## 3. `result.json` 的推荐使用结构

```json
{
  "case_id": "actual-case-id-or-null-with-reason",
  "status": "partial",
  "editable_source": {
    "model": "/app/output/model.json",
    "svg": "/app/output/abstract.svg",
    "version": "editable-graphical-abstract 1.0"
  },
  "exported_artifacts": [
    {"path":"/app/output/abstract_300dpi.png", "format":"png", "dpi":300,
     "backend":"actual-recorded-backend", "checks":"export.json"},
    {"path":"/app/output/abstract.pdf", "format":"pdf",
     "backend":"actual-recorded-backend", "font_checks":"export.json"}
  ],
  "rendered_preview": "/app/output/abstract_300dpi.png",
  "entity_relation_table": "/app/output/model.json",
  "verification_report": "/app/output/verify.json",
  "sources": [
    {"path":"actual-material.pdf", "sha256":"actual-sha256",
     "role":"methods/source-data", "locators":["p.3 ¶2", "Supplement Table 1 row 3"]}
  ],
  "uncertainty": ["explicit direction ambiguity or export/font limitation, not a vague caveat"],
  "change_records": [
    {"step":"title-edit", "input_op":"ops[0]", "before":"...", "after":"...",
     "source":"user instruction", "preserved_elements":"edit-report.json"}
  ],
  "null_reasons": {"unfinished_original_contract_key":"specific unresolved reason"}
}
```

字段路径仅为默认命名；task.md 指定 figure 文件名、输出对象或额外字段时必须采用其要求。
模型图例、工作清单不能取代真实 SVG/PNG/PDF；若目标 backend 失败，status 应体现缺失项，
已有 SVG 仍应交付。实体/关系/数值的来源映射可以在 SVG data 属性、模型和一份补充清单
中共同存在，不要求把全部来源列表重复十几遍。

## 4. 状态与变更诚实性

| status | use when |
|---|---|
| `running` | 已建保底结果，内容/核验还在执行 |
| `completed` | 任务要求的真实源、四面板、关系/数据、导出/修改均已完成且必要核验通过 |
| `partial` | 有可交付东西，但缺关键材料、某项导出/科学要素或模板不适配；逐项指明 |
| `failed_input` | 输入不可读、缺契约必需数据或未升到可运行程度；附已诊断文件与项 |
| `failed_render` / `failed_export` | 分别有渲染或导出失败证据，不把临时失败掩饰为 finished |

平台原文若要求 `complete` 而非 `completed`，以原文词汇为准。任何自检分数、测试返回码、
本地对照推断都不得编造为 Benchmark 得分或效率增益。

每个结构修改记录输入/模型版本、实际修改的 id、目的、旧/新文件和重新核验报告；
外观 changes 则记录 `applied/refused` 数量和 untouched signatures。空 `ops` 不能叫
成功修改；refused 操作需理由，并保留原有用户稿。

## 5. 最终检查与默认目录

```bash
python /skills/weekly-skill/scripts/check_result.py \
  --case /input/case.json --result /app/output/result.json
```

默认工作文件：`/app/work/{model.json, sources/}`。
默认产物：`/app/output/{result.json, model.json, abstract.svg, abstract_300dpi.png,
abstract.pdf, verify.json, export.json}`。实际目标扩展名、DPI 或附加说明文件遇任务
指定时替换。所有脚本从 `/skills/weekly-skill/scripts/` 调用，不依赖作者个人文件。
