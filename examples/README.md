# Synthetic graphical-abstract interface examples

`abstract-demo/` 是最小条形编码夹具；`abstract-demo/color-ramp-demo/` 是最小连续色阶
夹具。两组 source.md 均为本项目编写，用于测试四面板、未知方向、数值编码、颜色图例、
稳定重绘和导出。材料明确声明：**不是实际研究、真实实验数据、科学结论或平台官方案例**。
不得把其中的 Carrier A/B、Mock/Low/Mid/High dose 或 1.0、1.4、2.0、0.8、2.4、6.1、
11.4 引用为真实生物学发现。

`abstract-demo/` 文件：

- `source.md`：有版本标记的显式合成材料输入；
- `model.json`：证据定位、实体/关系和真实渲染所依据的数值接口（`encoding` 缺省为条形）；
- `abstract.svg`：已生成的**合成示意输出**，包含可编辑节点、文本、关系、条形与图例；
- `verify.json`：该输出对模型的真实回读结果，不包含平台评审结论。

`abstract-demo/color-ramp-demo/` 文件：

- `source.md`：显式声明为合成演示数据的连续变量输入（单位为 a.u. 的表达水平）；
- `model.json`：`chart.encoding:"color_ramp"`，含 `ramp.from/to`、4 个真实数值点、
  domain 端点与每点独立 evidence；其中两点显式给出与插值一致的 `color`，两点留空由
  渲染器按 domain 线性位置插值；
- 该目录默认不预置 SVG/verify，按下面命令生成到临时位置。

```bash
python scripts/abstract_lib.py examples/abstract-demo/model.json \
  --out examples/abstract-demo/model-check.json
python scripts/make_abstract.py examples/abstract-demo/model.json \
  -o examples/abstract-demo/abstract.svg --report examples/abstract-demo/render.json
python scripts/verify_abstract.py examples/abstract-demo/model.json \
  examples/abstract-demo/abstract.svg --out examples/abstract-demo/verify.json
python scripts/export_svg.py examples/abstract-demo/abstract.svg \
  --outdir examples/abstract-demo/exports --dpi 300 --pdf

python scripts/make_abstract.py examples/abstract-demo/color-ramp-demo/model.json \
  -o /tmp/color-ramp-demo/abstract.svg
python scripts/verify_abstract.py examples/abstract-demo/color-ramp-demo/model.json \
  /tmp/color-ramp-demo/abstract.svg --out /tmp/color-ramp-demo/verify.json
```

`python scripts/smoke_test.py` 在临时目录完成同一条链（递归扫描
`examples/**/model.json`，两种编码都覆盖），另外故意篡改实际柱宽或色阶标记位置并要求
验证器拒绝，同时比较两次渲染的 SHA-256。需要实证风格复核时，先查看 export 生成的
PNG/PDF；不要根据 SVG 文件名推测字体已嵌入或编码仍然正确。
