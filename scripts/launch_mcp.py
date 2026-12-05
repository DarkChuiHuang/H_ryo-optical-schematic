"""Load this file with runpy from the Blender MCP Python tool. Supply explicit paths."""
import os
import subprocess
from pathlib import Path

import bpy


def launch(layout, library, hdri, out, percent=100, gpu=False):
    layout, library, hdri = [Path(p).resolve(strict=True) for p in (layout, library, hdri)]
    out = Path(out).resolve()
    out.mkdir(exist_ok=True, parents=True)
    script = Path(__file__).with_name("build_scene.py")
    args = [bpy.app.binary_path, "-b", "--factory-startup", "--disable-autoexec",
            "--python-exit-code", "3", "--python", str(script), "--", "--layout", str(layout),
            "--library", str(library), "--hdri", str(hdri), "--out", str(out), "--percent", str(percent)]
    if gpu:
        args.append("--gpu")
    log_path = out / "build.log"
    with log_path.open("xb") as log:
        proc = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
    return proc
