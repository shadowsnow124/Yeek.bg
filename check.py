"""Makes sure everything Yeek.bg needs is here, then starts it. Yeek.bg.bat runs this."""
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = ["app.py", "get_models.py", "requirements.txt"] + [f"yeek/{name}" for name in (
    "__init__.py", "engine.py", "images.py", "monitor.py", "server.py", "worker.py",
    "static/index.html", "static/app.css", "static/app.js", "static/settings.js", "static/InterVariable.woff2")]
# Model: (its mode in the app, download size in MB)
MODELS = {
    "BiRefNet_lite": ("Fast", 178),
    "BiRefNet": ("Quality", 445),
    "BiRefNet_HR": ("Max", 445),
    "BiRefNet_HR-matting": ("Hair & fur", 445),
}


def missing_files() -> list[str]:
    return [name for name in FILES if not (ROOT / name).is_file() or not (ROOT / name).stat().st_size]


def wrong_libraries() -> list[str]:
    """Libraries that are missing, or not the version this app was made for."""
    wrong = []
    for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        name, pinned, wanted = line.strip().partition("==")
        if not pinned or name.startswith(("#", "-")):
            continue
        try:
            if version(name) != wanted:
                wrong.append(name)
        except PackageNotFoundError:
            wrong.append(name)
    return wrong


def say(name: str, problem: str = "") -> None:
    print(f"  {name:<15}{problem or 'OK'}", flush=True)


def check_models() -> list[str]:
    import get_models
    bad = []
    for name, (mode, _) in MODELS.items():
        folder = ROOT / "models" / name
        if get_models.ready(folder, get_models.MODELS[name][1]):
            say(mode)
        else:
            bad.append(name)
            say(mode, "DAMAGED" if (folder / "model.safetensors").is_file() else "MISSING")
    return bad


def wants_download(names: list[str]) -> bool:
    size = sum(MODELS[name][1] for name in names)
    print(f"\nModes that won't work until this is fixed: {', '.join(MODELS[name][0] for name in names)}")
    try:
        return input(f"Download now, up to {size} MB? Type Y or N, then press Enter: ").strip().lower() in ("y", "yes")
    except EOFError:  # nobody is there to answer
        print()
        return False


def main() -> int:
    print("Checking Yeek.bg...", flush=True)
    if files := missing_files():
        say("Program files", "MISSING: " + ", ".join(files))
        print("\nDownload Yeek.bg again from https://github.com/shadowsnow124/Yeek.bg and put these files back.")
        return 1
    say("Program files")
    import app
    if app.already_running():
        app.main()  # only opens the browser
        return 0

    if libraries := wrong_libraries():
        say("Libraries", "MISSING OR OLD: " + ", ".join(libraries))
        print("\nRun Setup.bat to fix this, then start Yeek.bg again.")
        return 1
    say("Libraries")

    bad = check_models()
    if bad and wants_download(bad):
        import get_models
        try:
            get_models.main()
        except SystemExit as problem:
            print(f"\n{problem}")
        bad = [name for name in bad if not get_models.ready(ROOT / "models" / name, get_models.MODELS[name][1])]
        if not bad:
            print("\nAll models are ready.")
    if bad:
        print("\nStarting anyway. The other modes still work." if len(bad) < len(MODELS)
              else "\nStarting anyway, but no mode works until a model is downloaded. Run Setup.bat to get them.")
    print(flush=True)
    app.main(blocked=bad)
    return 0


if __name__ == "__main__":
    sys.exit(main())
