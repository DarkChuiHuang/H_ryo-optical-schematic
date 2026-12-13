# H_ryo-optical-schematic · Ryo 三维光路图 · Optical schematics for Blender

把二维光路图重建为可编辑的 Blender 工程，生成斜视图、正俯视图和布局 JSON。支持具备文件和命令行能力的 agent，也可手动运行。读图和编写布局由 agent 或使用者完成，脚本从 JSON 建模。

![偏振分析示例，使用原版元件库与 HDRI](examples/polarization-render.png)

## 给另一个 agent 使用

**Codex 调用** · `$H_ryo-optical-schematic`

如果客户端严格执行 [Agent Skills 命名规范](https://agentskills.io/specification#name-field)，请将安装副本的目录名和 `SKILL.md` 的 `name` 一并改为 `h-ryo-optical-schematic`，并把 `agents/openai.yaml` 默认提示词里的调用名换成 `$h-ryo-optical-schematic`。

解压后将整个 `H_ryo-optical-schematic/` 文件夹放入对应项目目录，确保 `SKILL.md` 在这一层，旁边有 `scripts/`、`assets/` 和 `examples/`。私有仓库需要访问权限，离线分发可直接使用压缩包。

| 宿主与官方说明 | 从项目根目录起的入口 |
|---|---|
| [Codex](https://developers.openai.com/codex/skills/) · [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `.agents/skills/H_ryo-optical-schematic/SKILL.md` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/H_ryo-optical-schematic/SKILL.md` |
| 其他能读文件、运行命令的 agent | 任意可读目录，提示中给出 `SKILL.md` 的位置 |

表中是按官方文档整理的发现路径。云端 agent 还需要在实际执行命令的机器上能访问 Blender、布局与所选素材。

普通 agent 可以直接读取 [SKILL.md](SKILL.md)。`agents/openai.yaml` 仅用于界面展示。给它原理图和这段话即可开始。

> 请读取 H_ryo-optical-schematic/SKILL.md，按附图重建光路。先检查布局，再用 Blender 渲染并核对分支和端口。给我工程、布局、斜视图和俯视图，注明简化与推定。

**For other agents** — Read [SKILL.md](SKILL.md) from the extracted folder, map the user's diagram to a new layout using [the sample](examples/polarization.json), run the checks below and compare the top view with the source. No MCP server, API key or Python packages are required. Blender is required for 3D output. Use `--builtin` for procedural components or `--assets-dir` for the original assets.

## 先试一个例子

在技能根目录运行。建议使用 Python 3.10 以上，Windows 也可以用 `py`，macOS / Linux 可用 `python3`。渲染脚本在 Windows 与 Blender 5.2.3 LTS 上实测。下面第一行仅检查布局，不启动 Blender。

```sh
python scripts/run.py --check --layout examples/polarization.json
python scripts/run.py --layout examples/polarization.json --out ./preview --builtin --percent 25
```

`--layout`、`--out` 与素材相对路径都按当前工作目录解析。可以从其他目录使用脚本的绝对路径。选择新的或空的输出目录，去掉 `--percent 25` 得到布局指定的全尺寸。默认用 CPU，`--gpu` 尝试启用可用的 Cycles GPU。

| 需要 | 参数或做法 |
|---|---|
| 指定 Blender | `--blender "可执行文件路径"` 或设置 `BLENDER_BIN`。未指定时搜索 PATH 及部分常见安装位置 |
| 不下载外部素材 | `--builtin` 使用程序化示意器件、中性环境和随附的材质、反光卡、灯光及辉光预设。外形和反射会与原版示例有区别 |
| 复现教程外观 | `--assets-dir "素材目录"` 或 `RYO_ASSETS_DIR`。目录含 `Optical components pack V1.blend` 和 `brown_photostudio_02_1k.exr`。文件名不同时分别指定 `--library`、`--hdri` |
| 只有 Blender 自带的 Python，或使用 MCP | [后台命令与 MCP 调用](references/操作指南.md) |
| 共享器件与往返 | [双光束共用一面镜子](examples/shared-ports.json) · [双 DMD 与光纤](examples/tutorial.json) |

没有指定外部素材时默认使用内置简化器件。明确指定的素材缺失时会报错，避免意外更换模型。外部素材需自行获取。[Ryo Mizuta 元件库](https://ryomizutagraphics.gumroad.com/l/OpticalComponentsV1) · [Poly Haven HDRI](https://polyhaven.com/a/brown_photostudio_02)。使用原版元件库发表作品时请按作者要求署名。

## 验收

渲染会自动重开工程。命令返回 0 且日志 `build.log` 出现 `PASS:` 表示工程检查通过。交付物为 `optical-setup.blend`、`layout.json`、`render.png` 和 `top.png`。检查异常会返回非零状态。用[成片标准](references/成片标准.md)对照检查原理图与输出。光束是示意路径，脚本不计算光的实际传播或偏振演化。
