"""Build either isolated runner ZIP. Does not deploy or read environment files."""

from argparse import ArgumentParser
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[3]


def _read(path: str) -> bytes:
    return (ROOT / path).read_bytes()


def build(out: Path, mode: str) -> None:
    probe = "infra/azure/flex_probe/"
    files = {name: _read(probe + name) for name in ("host.json", "requirements.txt")}
    if mode == "tls":
        for name in ("function_app.py", "probe_postgres_tls.py"):
            files[name] = _read(probe + name)
    else:
        files["function_app.py"] = _read("infra/azure/flex_sql_probe/function_app.py")
        files["smoke_setup_postgres.py"] = _read("backend/scripts/smoke_setup_postgres.py")
        files["scopepilot/__init__.py"] = b""
        for name in ("config.py", "resource_costs.py", "setup_resource_store.py"):
            files[f"scopepilot/{name}"] = _read(f"backend/scopepilot/{name}")
        pinned = _read("requirements.txt").decode().splitlines()
        for pkg in ("psycopg[binary]", "python-dotenv"):
            matches = [line for line in pinned if line.startswith(f"{pkg}==")]
            if len(matches) != 1:
                raise ValueError(f"Expected one pinned requirement for {pkg}")
            files["requirements.txt"] = files["requirements.txt"].rstrip() + "\n".encode() + matches[0].encode() + b"\n"
    for name, data in files.items():
        if name.endswith(".py"):
            compile(data, name, "exec")
    with ZipFile(out, "x", compression=ZIP_DEFLATED) as package:
        for name, data in sorted(files.items()):
            package.writestr(name, data)
    with ZipFile(out) as package:
        if package.testzip() is not None:
            raise RuntimeError("Invalid stage ZIP")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("tls", "sql"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.out, args.mode)
