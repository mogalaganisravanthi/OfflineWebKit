import json
import zipfile
from pathlib import PurePosixPath


def safe_archive_name(name: str) -> str:
    path = PurePosixPath(name.replace("\\", "/"))
    if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("Unsafe path in generated archive.")
    if ":" in path.parts[0]:
        raise ValueError("Unsafe path in generated archive.")
    return str(path)


def create_archive(destination, files: dict[str, bytes], readme: str, report: dict):
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name, content in files.items():
            archive.writestr(safe_archive_name(name), content)
        archive.writestr("README.txt", readme.encode("utf-8"))
        archive.writestr("conversion-report.json", json.dumps(report, indent=2).encode("utf-8"))
