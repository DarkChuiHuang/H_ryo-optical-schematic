---
name: H_ryo-optical-schematic
description: Turn 2D optical setups and interferometer diagrams into editable Blender scenes with Ryo-style lighting, oblique renders and top views. 用于把论文实验装置图、光路原理图或 Ryo 教程重建为三维光路，核对分束、往返、共享镜面和光纤连接。
---

# Ryo 三维光路图

Use this folder as the skill root. Read the source diagram and caption, map physical components and ports to a layout JSON, then render and verify both views. The CLI needs no MCP or agent-specific API. Use the user's language for the handoff.

## 读图与建模

1. 以用户指定的原理图和图注为准，其他参考图只用于指定细节。沿每个源追到各终端，区分透射、反射、分束、合束、往返、光纤与电连接。交叉处用端口与箭头判断是否相连。只在关键端口无法判定时请求局部清晰图。无标尺时用示意比例。
2. 将新布局写在可写的工作目录，保留原图与已有成果。参考[偏振原图](examples/polarization-input.svg)和[对应布局](examples/polarization.json)、[共享反射镜](examples/shared-ports.json)或[双 DMD 与光纤](examples/tutorial.json)。一个实物只建一次。同一位置往返复用 ID，不同入射点用 `ports`，路径引用如 `M.A`。只有复现教程时才照搬教程布局。
3. 光束应穿过有效面。光纤从接头沿轴伸出，平顺落台、受台面承托后再抬升。按新布局设置标签、光束颜色、视角与留白。字段说明、特殊器件和可选 MCP 调用见[操作指南](references/操作指南.md)。

## 运行与验证

以下命令在本技能根目录执行。也可从任意目录用脚本绝对路径。替换布局和输出路径，给每次试渲与正式渲染使用不同的新目录。Windows 可把 `python` 换为 `py`，其他系统可用 `python3`。

```sh
python scripts/run.py --layout examples/polarization.json --check
python scripts/run.py --layout examples/polarization.json --out ./preview --builtin --percent 25
```

- **有 Blender 和 Python**。先校验新布局，按实际情况选择渲染方式。有原版元件库与 HDRI 时传 `--assets-dir "素材目录"` 获取教程外观。没有外部素材时用 `--builtin`，沿用随附材质与灯光，器件为简化模型。正式渲染去掉 `--percent 25`。找不到 Blender 时指定 `--blender "可执行文件路径"`。
- **只有 Blender 或 MCP**。按[操作指南](references/操作指南.md)用 Blender 自带 Python 在独立后台进程执行。避免在用户正在编辑的场景里运行建模脚本。
- **没有 Blender**。可用 Python 标准库执行 `--check`，交付布局、检查状态和可复现命令。没有执行权限时注明未运行。缺少支持的器件几何时说明具体限制，保留真实端口关系。
- **验收**。渲染完成后会重开工程自动检查。确认退出码为 0 且日志含 `PASS:`。再用 `top.png` 与原图逐支核对端口和反射方向，用 `render.png` 检查接头、标签、玻璃分面、倒影、局部光晕和白台面，参照[成片标准](references/成片标准.md)与[参考图](references/成片参考.png)。程序检查无法判断是否忠实读图，也不做物理光线追迹。

交付 `optical-setup.blend`、`layout.json`、`render.png`、`top.png`，说明使用的模型、影响读图的推定及尚未验证的内容。
