"""Build or verify the sealed 73cf201 local trial without publishing or installing it."""

from __future__ import annotations

import argparse
import hashlib
import io
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDES = "a94f7ba9f10c500204b247bc8404302c0980579e"
WHEEL = "ecargo_evidence_local-1.0.0+git.73cf201762f6-py3-none-any.whl"
ZIP_SHA = "193dbae865a2919779bde85c2647aaf1f31bd30514f49692ae3fdfdfe15d2ebf"
ZIP_LENGTH = 32219
TIME = (
    2026,
    12,
    24,
    5,
    5,
    32,
)  # Reconstruct the historical container, not the current time.
PARTS = {
    "START-HERE.zh.md": (
        "docs/mcp-start-here.zh.md",
        "26f0b1bd8a963bc0fbe91c3490440fd9c430838217f48cc4aeacb0822b61a258",
    ),
    "constraints-py312.txt": (
        "evaluation/mcp_local_kit/constraints-py312.txt",
        "0097bfe634ce2d048f03a1dc4ee1ea992ac6c80561c21b3fdbcb63eb525c3d0b",
    ),
    WHEEL: (None, "4be939da5157ddf68cecbff8b7b05e9f143c059c3c35cfb40226e9b75e689773"),
    "evaluation/mcp_local_client_config_v2/test_config.py": (
        "evaluation/mcp_local_client_config_v2/test_config.py",
        "dd2b1460e6be2b115b18784765e03dcce83afbfe473ff5bb8d9d60800cb8436b",
    ),
    "scripts/print_mcp_local_config.py": (
        "scripts/print_mcp_local_config.py",
        "e978f5de86860b4fdc695897e94bf0aa2ad48c729bdae180866f16708794ba17",
    ),
    "scripts/print_mcp_local_config_v2.py": (
        "scripts/print_mcp_local_config_v2.py",
        "ae1c7f9ae9bd479c4e943625edadb94a4c8aceccc4645bd4e8943ddc55371531",
    ),
    "scripts/try_mcp_local_evidence.py": (
        "scripts/try_mcp_local_evidence.py",
        "c5b7e60eae5cb176015ec773bfcd22ba196016db13883789675b731f406c4535",
    ),
}


def digest(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def exact_file(path: Path, size: int) -> bytes:
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_size != size:
        raise ValueError("input must be the regular file of the expected size")
    with path.open("rb") as f:
        b = f.read(size + 1)
    if len(b) != size:
        raise ValueError("input size changed")
    return b


def manifest() -> bytes:
    return "".join(
        f"{sha}  {name}\n" for name, (_, sha) in sorted(PARTS.items())
    ).encode()


def check(data: bytes) -> None:
    if len(data) != ZIP_LENGTH or digest(data) != ZIP_SHA:
        raise ValueError("archive byte identity differs from the sealed release")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if (
            z.namelist() != sorted(["SHA256SUMS.txt", *PARTS])
            or z.read("SHA256SUMS.txt") != manifest()
        ):
            raise ValueError("archive member set or manifest does not match")
        for name, (_, sha) in PARTS.items():
            if digest(z.read(name)) != sha:
                raise ValueError("archive payload mismatch: " + name)


def build(wheel: Path) -> bytes:
    payload = {"SHA256SUMS.txt": manifest()}
    for name, (git_path, sha) in PARTS.items():
        if git_path is None:
            b = exact_file(wheel, 19712)
        else:
            b = subprocess.check_output(
                ["git", "-C", str(ROOT), "cat-file", "blob", f"{GUIDES}:{git_path}"],
                stderr=subprocess.DEVNULL,
            )
        if digest(b) != sha:
            raise ValueError("fixed source or prebuilt wheel content differs: " + name)
        payload[name] = b
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, b in sorted(payload.items()):
            info = zipfile.ZipInfo(name, TIME)
            info.create_system = 3
            info.external_attr = 0o600 << 16
            z.writestr(info, b, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    data = out.getvalue()
    check(data)
    return data


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    subs = p.add_subparsers(dest="action", required=True)
    v = subs.add_parser(
        "verify", help="verify the exact existing ZIP without extraction or execution"
    )
    v.add_argument("archive", type=Path)
    b = subs.add_parser(
        "build",
        help="rebuild from fixed Git blobs and the independently verified local wheel",
    )
    b.add_argument("--wheel", type=Path, required=True)
    b.add_argument(
        "--out",
        type=Path,
        required=True,
        help="a new file; existing files are never overwritten",
    )
    args = p.parse_args()
    try:
        if args.action == "verify":
            check(exact_file(args.archive, ZIP_LENGTH))
        else:
            data = build(args.wheel)
            with args.out.open("xb") as f:
                f.write(data)
    except (
        OSError,
        ValueError,
        subprocess.CalledProcessError,
        zipfile.BadZipFile,
    ) as exc:
        print(
            f"Not verified ({type(exc).__name__}). Check the pinned checkout, source wheel, compression runtime and output path.",
            file=sys.stderr,
        )
        return 1
    print(f"Verified 7 payloads and manifest; {ZIP_LENGTH} bytes; SHA-256 {ZIP_SHA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
