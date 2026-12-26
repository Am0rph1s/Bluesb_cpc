"""Supply the missing build resources from an existing local project copy."""
import argparse
from pathlib import Path
import shutil

from build import PROJ, build_resource_paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Local project with the required resources")
    parser.add_argument("--dry-run", action="store_true", help="List missing files without copying")
    args = parser.parse_args()
    source = args.source.resolve()
    target = Path(PROJ).resolve()
    if source == target or not source.is_dir():
        parser.error("Provide a different, existing project directory.")

    missing = [Path(name) for name in build_resource_paths() if not (target / name).is_file()]
    absent = [name for name in missing if not (source / name).is_file()]
    if absent:
        detail = "\n".join(f"  - {name.as_posix()}" for name in absent)
        parser.exit(1, f"Source project is missing these inputs:\n{detail}\n")
    for name in missing:
        dst = target / name
        print(name.as_posix())
        if args.dry_run:
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        with (source / name).open("rb") as src:
            with dst.open("xb") as out:
                try:
                    shutil.copyfileobj(src, out)
                    out.flush()
                except BaseException:
                    out.close()
                    dst.unlink()
                    raise
    action = "would be copied" if args.dry_run else "copied"
    print(f"{len(missing)} files {action}.")


if __name__ == "__main__":
    main()
