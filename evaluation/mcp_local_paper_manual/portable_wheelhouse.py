"""Inventory a pinned CPython 3.12 Windows dependency wheelhouse from PyPI.

Run collect only on an approved internet-connected workstation. Verify has
no network path and compares all files against an independently pinned lock.
No wheel is imported or installed by this tool.
"""
import argparse
import email
import hashlib
import json
import re
import urllib.request
import zipfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

NAME = re.compile(r"[-_.]+")


def normalized(name):
    return NAME.sub("-", name).lower()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect(path):
    with zipfile.ZipFile(path) as z:
        metadata, = [n for n in z.namelist() if n.endswith(".dist-info/METADATA")]
        msg = email.message_from_bytes(z.read(metadata))
        license_files = sorted(n for n in z.namelist()
                               if ".dist-info/licenses/" in n or
                               re.search(r"\.dist-info/(?:LICEN[CS]E|COPYING|NOTICE)", n, re.I))
    return {"name": normalized(msg["Name"]), "version": msg["Version"],
            "filename": path.name, "bytes": path.stat().st_size,
            "sha256": digest(path),
            "license_expression": msg["License-Expression"],
            "license_classifiers": msg.get_all("Classifier", []),
            "license_files": license_files}


def validate_record(path):
    item = inspect(path)
    endpoint = "https://pypi.org/pypi/{name}/{version}/json".format(**item)
    with urllib.request.urlopen(endpoint, timeout=20) as response:
        if response.geturl() != endpoint:
            raise ValueError("Unexpected PyPI metadata redirect")
        index = json.load(response)
    matches = [record for record in index["urls"]
               if record["filename"] == item["filename"]]
    if len(matches) != 1:
        raise ValueError("Wheel missing from exact public version")
    match, = matches
    if (match["digests"]["sha256"] != item["sha256"] or
            match["size"] != item["bytes"] or match["yanked"]):
        raise ValueError("PyPI digest/size mismatch or yanked release")
    item["license_classifiers"] = [x for x in item["license_classifiers"]
                                   if x.startswith("License ::")]
    item["license_pypi_expression"] = index["info"].get("license_expression")
    item["license_legacy_present"] = bool(index["info"].get("license"))
    item["index_metadata_url"] = endpoint
    item["download_url"] = match["url"]
    if not item["download_url"].startswith("https://files.pythonhosted.org/"):
        raise ValueError("Unexpected distribution host")
    return item


def collect(wheels, pins):
    expected = {}
    for line in pins.read_text(encoding="ascii").splitlines():
        name, version = line.split("==")
        name = normalized(name)
        if name in expected:
            raise ValueError("Duplicate pin")
        expected[name] = version
    with ThreadPoolExecutor(max_workers=4) as pool:
        items = sorted(pool.map(validate_record, sorted(wheels.glob("*.whl"))),
                       key=lambda item: item["name"])
    if len(items) != len(expected) or {x["name"]: x["version"] for x in items} != expected:
        raise ValueError("Wheelhouse does not exactly match the pins")
    return {"schema": "ecargo-portable-wheelhouse-v1", "target": "cp312-win_amd64",
            "packages": items}


def requirements(manifest):
    return "".join(f"{x['name']}=={x['version']} --hash=sha256:{x['sha256']}\n"
                   for x in manifest["packages"])


def verify(wheels, manifest, expected_sha):
    if digest(manifest) != expected_sha:
        raise ValueError("Independent lock manifest digest mismatch")
    data = json.loads(manifest.read_bytes())
    if data["schema"] != "ecargo-portable-wheelhouse-v1" or data["target"] != "cp312-win_amd64":
        raise ValueError("Wrong lock version or target")
    items = data["packages"]
    names = {x["filename"] for x in items}
    if len(names) != len(items) or names != {p.name for p in wheels.iterdir()}:
        raise ValueError("Missing, duplicate or extra wheel")
    for item in items:
        name = item["filename"]
        if not re.fullmatch(r"[a-zA-Z0-9_.+-]+\.whl", name):
            raise ValueError("Unsafe wheel name")
        path = wheels / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Unexpected wheel path")
        if path.stat().st_size != item["bytes"] or digest(path) != item["sha256"]:
            raise ValueError("Wheel integrity failure")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    p = subs.add_parser("collect")
    p.add_argument("--wheels", type=Path, required=True)
    p.add_argument("--pins", type=Path, required=True)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--requirements", type=Path, required=True)
    p = subs.add_parser("verify")
    p.add_argument("--wheels", type=Path, required=True)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--manifest-sha256", required=True)
    p.add_argument("--requirements", type=Path, required=True)
    a = parser.parse_args()
    if a.action == "collect":
        data = collect(a.wheels, a.pins)
        a.manifest.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n",
                              encoding="utf-8", newline="\n")
        a.requirements.write_text(requirements(data), encoding="ascii", newline="\n")
    else:
        data = verify(a.wheels, a.manifest, a.manifest_sha256)
        if a.requirements.read_bytes() != requirements(data).encode("ascii"):
            raise ValueError("Requirement file not derived from manifest")
    print(json.dumps({"target": data["target"], "count": len(data["packages"]),
                      "bytes": sum(x["bytes"] for x in data["packages"]),
                      "manifest_sha256": digest(a.manifest)}, sort_keys=True))


if __name__ == "__main__":
    main()
