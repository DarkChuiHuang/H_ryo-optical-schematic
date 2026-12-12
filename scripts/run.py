"""Agent-neutral command line. Requires only standard Python for layout checks."""
import argparse
import os
from pathlib import Path
import shutil
import sys

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
from launch_mcp import launch
from ryo_layout import read_layout


def find_blender(requested):
    name = requested or os.environ.get("BLENDER_BIN")
    if name:
        path = shutil.which(os.path.expanduser(name))
        if not path:
            raise FileNotFoundError(f"Blender not executable: {name}. Check --blender or BLENDER_BIN.")
        return path
    path = shutil.which("blender")
    if path:
        return path
    if sys.platform == "darwin":
        app = Path("/Applications/Blender.app/Contents/MacOS/Blender")
        if app.is_file():
            return str(app)
    if os.name == "nt" and os.environ.get("ProgramFiles"):
        root = Path(os.environ["ProgramFiles"])/"Blender Foundation"
        for candidate in sorted(root.glob("Blender 5.*/blender.exe"), reverse=True):
            return str(candidate)
    raise FileNotFoundError("Blender not found. Set --blender or BLENDER_BIN (tested with 5.2.3), "
                            "or use --check for layout validation only.")


def assets(args):
    if args.builtin:
        return None, None
    if args.library or args.hdri:
        if not (args.library and args.hdri) or args.assets_dir:
            raise ValueError("Use --library and --hdri together, or use --assets-dir")
        files = (args.library, args.hdri)
    else:
        folder = args.assets_dir or os.environ.get("RYO_ASSETS_DIR")
        if not folder:
            return None, None
        folder = Path(folder).expanduser()
        files = (folder/"Optical components pack V1.blend", folder/"brown_photostudio_02_1k.exr")
    for file in files:
        if not file.expanduser().is_file():
            raise FileNotFoundError(f"Missing asset: {file}. Correct the paths or request --builtin.")
    return tuple(file.expanduser().resolve() for file in files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", type=Path, required=True, help="input JSON file")
    parser.add_argument("--check", action="store_true",
                        help="check layout only, without Blender, assets or output files")
    parser.add_argument("--out", type=Path, help="new or empty render folder")
    parser.add_argument("--blender", help="Blender executable (or BLENDER_BIN, PATH)")
    parser.add_argument("--builtin", action="store_true", help="use procedural models, ignore RYO_ASSETS_DIR")
    parser.add_argument("--assets-dir", type=Path, help="Ryo library and HDRI folder (or RYO_ASSETS_DIR)")
    parser.add_argument("--library", type=Path, help="alternative path to the Ryo V1 component library")
    parser.add_argument("--hdri", type=Path, help="alternative path to the Brown Photostudio 02 EXR")
    parser.add_argument("--percent", type=int, default=100, choices=range(1, 101), metavar="1..100")
    parser.add_argument("--gpu", action="store_true", help="try Cycles GPU, otherwise CPU")
    args = parser.parse_args()
    if not args.check and not args.out:
        parser.error("--out is required to render")
    if args.builtin and (args.assets_dir or args.library or args.hdri):
        parser.error("--builtin conflicts with explicit external assets")
    try:
        layout = args.layout.expanduser().resolve()
        spec, ports = read_layout(layout)
        print(f"Layout OK: {len(spec['components'])} components, {len(ports)} ports, "
              f"{len(spec['paths'])} paths, {len(spec.get('fibres', []))} fibres.", flush=True)
        if args.check:
            return 0
        library, hdri = assets(args)
        blender = find_blender(args.blender)
        look = SCRIPTS.parent/"assets"/"ryo-look.blend"
        if not look.is_file():
            raise FileNotFoundError(f"Missing bundled preset: {look}. Copy the whole skill folder.")
        out = args.out.expanduser().resolve()
        mode = "Ryo library + HDRI" if library else "built-in schematic models + neutral lighting"
        print(f"Rendering with {mode}. Log: {out/'build.log'}", flush=True)
        job = launch(layout, library, hdri, out, args.percent, args.gpu, blender)
        code = job.wait()
        lines = (out/"build.log").read_text(encoding="utf-8", errors="replace").splitlines()
        passed = next((s for s in reversed(lines) if s.startswith("PASS: ")), None)
        if code or not passed:
            print("\n".join(lines[-16:]), file=sys.stderr)
            print(f"Render or verification failed (Blender exit {code}). See {out/'build.log'}", file=sys.stderr)
            return code or 1
        print(passed)
        return 0
    except (OSError, ValueError, OverflowError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    raise SystemExit(main())
