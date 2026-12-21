"""Install only the requested modules in .venv-vision. Do not access devices or launch a browser."""
from importlib import import_module
from importlib.metadata import version, PackageNotFoundError
import subprocess
import sys

from jarvis.vision import ASSETS, DATA
from tools.downloads import download

PACKAGES = {
    "1": ("tesserocr", "2.13.0", "tesserocr"),
    "2": ("opencv-python-headless", "5.1.0.95", "cv2"),
    "3": ("playwright", "1.66.1", "playwright.sync_api"),
}


def install(choice):
    choices = list(PACKAGES) if choice == "4" else [choice]
    for key in choices:
        name, pinned, module = PACKAGES[key]
        try:
            installed = version(name) == pinned
        except PackageNotFoundError:
            installed = False
        if not installed:
            subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                            "--only-binary=:all:", "--timeout", "90", "--retries", "5",
                            f"{name}=={pinned}"], check=True)
        import_module(module)
        if key == "1":
            for lang, spec in ASSETS.items():
                filename = lang + ".traineddata"
                url = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/" + filename
                download(DATA / filename, spec, [url], filename)
            import tesserocr
            with tesserocr.PyTessBaseAPI(path=str(DATA), lang="fas+eng") as api:
                if not {"fas", "eng"}.issubset(api.GetLoadedLanguages()):
                    raise RuntimeError("OCR language check failed")
        print(name, "ready")
    subprocess.run([sys.executable, "-m", "pip", "check"], check=True)


def main(args):
    if len(args) != 1 or args[0] not in (*PACKAGES, "4"):
        raise SystemExit("Run Setup-Vision.bat")
    try:
        install(args[0])
    except KeyboardInterrupt:
        raise SystemExit("Vision setup cancelled. Run Setup-Vision.bat again to resume.") from None
    except (ImportError, OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Vision setup stopped. {exc}") from None
    print("Ready. Start Jarvis and open Vision.")


if __name__ == "__main__":
    main(sys.argv[1:])
