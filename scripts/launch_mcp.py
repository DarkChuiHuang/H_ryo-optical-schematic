"""Shared background job launcher. Also accessible via runpy inside Blender MCP."""
import os
import subprocess
from pathlib import Path


def launch(layout, library, hdri, out, percent=100, gpu=False, blender=None):
    if blender is None:
        import bpy
        blender = bpy.app.binary_path
    if bool(library) != bool(hdri):
        raise ValueError("Provide both library and hdri, or pass None for both")
    layout = Path(layout).resolve(strict=True)
    out = Path(out).resolve()
    out.mkdir(exist_ok=True, parents=True)
    if any(out.iterdir()):
        raise FileExistsError(f"Choose a new or empty output directory: {out}")
    script = Path(__file__).with_name("build_scene.py")
    args = [str(blender), "-b", "--factory-startup", "--disable-autoexec",
            "--python-exit-code", "3", "--python", str(script), "--", "--layout", str(layout),
            "--out", str(out), "--percent", str(percent)]
    if library:
        args.extend(["--library", str(Path(library).resolve(strict=True)),
                     "--hdri", str(Path(hdri).resolve(strict=True))])
    if gpu:
        args.append("--gpu")
    log_path = out / "build.log"
    with log_path.open("xb") as log:
        proc = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
    return proc
