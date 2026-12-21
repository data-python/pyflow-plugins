# doggen 模板（来自 SpringBootCodeGenerator）

本目录的 `template.json` 与 `templates/code-generator/**/*.ftl` 复制自
[moshowgame/SpringBootCodeGenerator](https://github.com/moshowgame/SpringBootCodeGenerator)
（又名「大狼狗代码生成器」），用于 pyflow 第四套代码生成器 [3-3] 大狼狗代码生成。

- 许可：MIT，Copyright (c) 2020 Moshow K ZHENG(Moshow/郑锴/大狼狗)，全文见同目录 `LICENSE.txt`。
- 模板为 FreeMarker 方言；pyflow 在 `pyapp/samples/p33_doggen.py` 内自带轻量 FreeMarker 子集渲染器，
  不依赖 Java / FreeMarker 运行时。
- 如上游模板有更新，重新复制 `src/main/resources/template.json` 与
  `src/main/resources/templates/code-generator/` 即可；渲染器只需覆盖现有 48 个模板用到的那部分语法。