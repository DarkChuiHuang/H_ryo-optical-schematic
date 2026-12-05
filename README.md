# Ryo 三维光路图

Codex 技能。把二维实验光路图转成可编辑的 Blender 工程，输出斜视渲染、正俯视核对图和布局 JSON。随附影棚预设、偏振分析示例和双 DMD 教程布局。

![偏振分析示例](examples/polarization-render.png)

## 在 Codex 中使用

将仓库克隆到项目的 `.agents/skills/ryo-optical-schematic` 目录，然后在 Codex 中调用 `$ryo-optical-schematic`，并附上原理图。技能入口和工作流程见 [SKILL.md](SKILL.md)。

```sh
git clone https://github.com/DarkChuiHuang/ryo-optical-schematic.git .agents/skills/ryo-optical-schematic
```

## 准备渲染环境

使用 Blender 5.2.3。可以通过 Blender MCP 启动后台渲染，也可以直接运行 Blender 命令行。渲染需要本地的 `Optical components pack V1.blend` 和 `brown_photostudio_02_1k.exr`。请从各作者页面获取，运行时传入实际文件路径。[Ryo Mizuta 元件库](https://ryomizutagraphics.gumroad.com/l/OpticalComponentsV1) · [Poly Haven HDRI](https://polyhaven.com/a/brown_photostudio_02)

在技能目录中运行以下命令可渲染偏振分析示例。将 `blender` 和外部素材路径替换成实际位置，输出目录使用新目录。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 3 --python scripts/build_scene.py -- --layout examples/polarization.json --library "/path/to/Optical components pack V1.blend" --hdri "/path/to/brown_photostudio_02_1k.exr" --out ./polarization-output --gpu
```

配置字段、MCP 调用与成品检查见 [操作指南](references/操作指南.md) 和 [成片标准](references/成片标准.md)。使用元件库模型发表作品时，请按作者要求署名。
