# editable-graphical-abstract

一个面向真实科研材料的图形摘要 Agent Skill：从研究问题、方法、核心结果与结论建立
四面板模型，稳定生成可编辑 SVG，独立检查方向、数据、图例及版式，再真实导出 PNG/PDF。

公开仓库：<https://github.com/shufushiwuzuide/editable-graphical-abstract-skill>

## 解决的问题

常规图形摘要很容易把“内容压缩”变成“证据丢条件”：正向箭头代替未决假设，名称相同的
基因与蛋白混成一个对象，三组图被再次归一化成难以比较的深浅色，或只留下 PNG。此 Skill
将每条要素写成带来源的模型，并提供固定的单页角色顺序与可复核编码：

- **A 问题 → B 方法 → C 结果 → D 结论**，不随 JSON 顺序随机换位；
- **关系可回读**：from/to、端标、箭头尖端与目标节点的几何关系，direct/unknown 虚线；
- **数据可回读**：实际源数值、单位、零基线、线性 domain、矩形宽度和末端文字分别核对；
- **图例同源**：使用的关系种类、线型、颜色、marker 与各源数据系列生成对应图例；
- **记录与图形一致**：真实条宽和 `data-*` 中声明的长度任一被篡改都会失败；
- **单页可编辑**：`model.json` 主源、分组 SVG 与可修改文本；保留版本与修改记录；
- **降级可说明**：无源数值时不造彩条，材料/字体/导出/模板限制分开报告。

这些检查评价的是可视化与记录的一致性，不判断科学意图。图例/格式通过也不自动证明
Agent 对原文的科学提取完全正确。所有正式案例仍须回原文、图题和数据记录复核。

## 接口

```bash
export SKILL=/skills/weekly-skill
python "$SKILL/scripts/abstract_lib.py" /app/work/model.json \
  --out /app/work/model-check.json
python "$SKILL/scripts/make_abstract.py" /app/work/model.json \
  -o /app/output/abstract.svg --report /app/work/render.json
python "$SKILL/scripts/verify_abstract.py" /app/work/model.json /app/output/abstract.svg \
  --out /app/output/verify.json
python "$SKILL/scripts/export_svg.py" /app/output/abstract.svg \
  --outdir /app/output --dpi 300 --pdf
```

[SKILL.md](SKILL.md) 给出完整的 `/input → /app/work → /app/output` 流程、面板抽取规则、
source-preserving title/structure/numeric 编辑和异常处理。基础生成/校验只依赖 Python 3
标准库。导出优先实际可用 CairoSVG/浏览器，使用 matplotlib/PIL 作受控降级；
CJK 字体与实际导出后端写入报告而不是默认假定存在。

## 资源

| 路径 | 作用 |
|---|---|
| `scripts/abstract_lib.py` | schema、面板布局、画前校验/独立入口、源-数值共享定义 |
| `scripts/abstract_geometry.py` | 实体矩形和关系箭头几何 |
| `scripts/make_abstract.py` | 稳定四面板 SVG、数据条形图/连续色阶及共享图例 |
| `scripts/verify_abstract.py` | 非生成器复述式 SVG 回读、关系与源数值核验 |
| `scripts/parse_sources.py` | 可读文本/PDF、页/行定位与 sha256 清单 |
| `scripts/init_result.py`, `check_result.py` | 按 case 原始契约生成并检查结构化工单 |
| `scripts/edit_svg.py` | `ops` 指定的原 SVG 局部修改、来源与未变元素签名 |
| `scripts/export_svg.py` | PNG/PDF 真实导出、字体/DPI/后端及矢量文本检查 |
| `references/abstract-schema.md` | 模型、slot、关系、数据编码与容量边界 |
| `references/data-readiness.md` | 实际源数据、缺失、估计、变换和不宜编码情况 |
| `references/output-schema.md` | case_id、状态、来源、修改和模板的结构化结果说明 |
| `symbols/symbols.json` | 通用/机制关系类型、端标、线型及颜色 |
| `examples/abstract-demo/` | 合成输入、模型、已核验 SVG 和真实回读报文；`color-ramp-demo/` 为连续色阶夹具 |

运行时镜像 `/input/case.json` 的 `output_contract`，交付真实 `abstract.svg`、PNG/PDF、
模型与来源/修改/验证记录。相对于读取 PDF 后临时布图，固定版式可比较不同输入的布局
稳定性；相对于只按“看起来像”检查，关系与数值都可按规范独立回读。以上属于方法差异，
不是未经平台对照得出的效率或得分断言。

## 示例与回归

```bash
python scripts/smoke_test.py
```

由显式标注为 synthetic 的夹具验证：model check = 0、render = 0、verify = 0、
故意缩短实际条宽或移动色阶标记的 verify_fails = 1（预期错误检测）、相同输入 SVG
哈希一致、export = 0。条形与色阶两种 encoding 都走这条回归链。
另外测试了缺失 series 向前来源（`series_no_evidence`）和真实标题修改（applied=1、
125→125 个元素、未预期变化为空），以及 XML 重写后的生成器版本保留。

## 适用边界

- 单页严格定义 A–D 阅读顺序，不自动完成作者层面的叙事优先级、统计推断或审美选择；
- 每面板最多 6 个节点（有结果编码时 3 个），最多 3 个结果系列（连续色阶 4 个点）
  和 4 类关系通道；
- 发散值可有正负，但所有值在同一线性 domain 下围绕 0 比较；不适合需要单独归一化、
  对数尺度、复杂误差模型、热图、散点图或显微结构的任务；
- biological identifier/compartment 以元数据保留，但不推断空间拓扑，也不创建三维结构；
- 模板不足先保留源、可编辑计划、有效局部产物与请求确认，不能伪造“完成”。

维护符号或数据编码时必须测试真实 SVG 回读、负例、重复渲染与实际导出图，而不是只更新
图例或说明文字。正式运行**不得复制示例的数值或结论**，也不能把示例状态冒充平台测试结果。
