# Synthetic graphical-abstract interface example

`abstract-demo/` 是唯一一组最小调用夹具。其 source.md 为本项目编写，用于测试四面板、
未知方向、数值条长度、颜色图例、稳定重绘和导出。该材料明确声明：**不是实际研究、真实
实验数据、科学结论或平台官方案例**。不得把其中的 Carrier A/B 或 1.0、1.4、2.0 引用为
真实生物学发现。

文件：

- `source.md`：有版本标记的显式合成材料输入；
- `model.json`：证据定位、实体/关系和真实渲染所依据的数值接口；
- `abstract.svg`：已生成的**合成示意输出**，包含可编辑节点、文本、关系、结条形与图例；
- `verify.json`：该输出对模型的真实回读结果，不包含平台评审结论。

```bash
python scripts/abstract_lib.py examples/abstract-demo/model.json \
  --out examples/abstract-demo/model-check.json
python scripts/make_abstract.py examples/abstract-demo/model.json \
  -o examples/abstract-demo/abstract.svg --report examples/abstract-demo/render.json
python scripts/verify_abstract.py examples/abstract-demo/model.json \
  examples/abstract-demo/abstract.svg --out examples/abstract-demo/verify.json
python scripts/export_svg.py examples/abstract-demo/abstract.svg \
  --outdir examples/abstract-demo/exports --dpi 300 --pdf
```

`python scripts/smoke_test.py` 在临时目录完成同一条链，另外故意篡改实际柱宽并要求验证器
拒绝，同时比较两次渲染的 SHA-256。需要实证风格复核时，先查看 export 生成的 PNG/PDF；
不要根据 SVG 文件名推测字体已嵌入或条长仍正确。
