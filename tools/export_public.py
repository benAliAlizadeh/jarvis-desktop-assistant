"""Write a clean release tree without local extras or Git history."""
import shutil
import sys
from pathlib import Path

if __package__:
    from .update import ROOT, verify
else:
    from update import ROOT, verify


def export(root):
    version, names = verify(root)
    target = root.parent / ("Jarvis-Public-" + version)
    target.mkdir(exist_ok=False)
    for name in sorted(names):
        path = target / name
        path.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(root / name, path)
    verify(target)
    return target


if __name__ == "__main__":
    try:
        print("Verified release folder:", export(ROOT))
        print("Review before publishing. Git has not been initialized. No uploads made.")
    except FileExistsError:
        sys.exit("Export already exists. Move the earlier copy first.")
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f"Export incomplete. Do not publish: {error}")
