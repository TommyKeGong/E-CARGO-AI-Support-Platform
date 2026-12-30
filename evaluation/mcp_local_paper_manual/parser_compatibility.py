"""Compare deterministic, ordinary fictional PDFs under two exact parser locks.

Only this module's generated fixtures are admitted. Nothing is read from real
papers or supplied PDFs; no model or network service is invoked.
"""
import argparse
import io
import json
from pathlib import Path

import pypdf
from ecargo_evidence_local.service import Evidence
from pypdf.generic import (
    ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject,
)

from reviewed_host_stdio import fixture as host_fixture
from reviewed_manifest import normalized_page, require_runtime, sha
from reviewed_starter import build_fixture


def ordinary_pdf():
    writer = pypdf.PdfWriter()
    writer.add_metadata({"/Title": "Fictional résumé – café", "/Author": "Fictional author"})
    for commands in (
        b"BT /F1 12 Tf 30 250 Td <436166e9206e61ef7665206661e7616465> Tj ET",
        b"BT /F1 12 Tf 30 250 Td (inter-) Tj 0 -18 Td (operable  text) Tj ET",
        b"BT /F1 12 Tf 30 250 Td <806c657320816f77657273> Tj ET",
        rb"BT /F1 12 Tf 30 250 Td (Fictional \(brackets\) and spaces.) Tj ET",
    ):
        page = writer.add_blank_page(width=300, height=300)
        encoding = DictionaryObject({
            NameObject("/Type"): NameObject("/Encoding"),
            NameObject("/BaseEncoding"): NameObject("/WinAnsiEncoding"),
            NameObject("/Differences"): ArrayObject([
                NumberObject(128), NameObject("/fi"), NameObject("/fl"),
            ]),
        })
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
            NameObject("/Encoding"): encoding,
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})
        })
        stream = DecodedStreamObject()
        stream.set_data(commands)
        page[NameObject("/Contents")] = writer._add_object(stream)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def generated():
    local, local_manifest, _, _ = build_fixture()
    host, host_manifest, _ = host_fixture()
    files = {"local-" + k: v for k, v in local.items()}
    files.update({"host-" + k: v for k, v in host.items()})
    files["ordinary.pdf"] = ordinary_pdf()
    return files, {"local_manifest": sha(local_manifest), "host_manifest": sha(host_manifest)}


def snapshot(directory, create):
    profile = require_runtime()
    files, manifests = generated()
    records = {}
    if create:
        directory.mkdir()
    for name, generated_raw in sorted(files.items()):
        path = directory / name
        if create:
            path.write_bytes(generated_raw)
        raw = path.read_bytes()
        # No arbitrary PDF parsing: a candidate may read only the frozen exact
        # fixture bytes when its own deterministic writer agrees.
        if raw != generated_raw:
            raise ValueError(f"Generated edition bytes differ: {name}")
        reader = pypdf.PdfReader(io.BytesIO(raw))
        pages = []
        for page in range(1, len(reader.pages) + 1):
            extracted = reader.pages[page - 1].extract_text()
            text = normalized_page(reader, page)
            starts = sorted({0, min(2, max(0, len(text) - 1))})
            spans = []
            for start in starts:
                if not text or start == len(text):
                    continue
                end = len(text)
                excerpt = text[start:end]
                locator = f"p{page}:{start}-{end}"
                row = Evidence(
                    "fixture", sha(raw), locator, "Fictional fixture", excerpt,
                    f"https://example.invalid/fixture#page={page}", page, None, None,
                    "Fictional", "https://example.invalid/license",
                )
                spans.append({"locator": locator, "sha256": sha(excerpt.encode()), "id": row.id})
            pages.append({"physical_page": page, "raw_sha256": sha(extracted.encode()),
                          "normalized_sha256": sha(text.encode()), "length": len(text),
                          "spans": spans})
        records[name] = {"edition_sha256": sha(raw), "pages": pages,
                         "metadata_title": reader.metadata.title}
        if name == "ordinary.pdf":
            actual = [normalized_page(reader, i) for i in range(1, 5)]
            if actual != ["Café naïve façade", "interoperable text", "files flowers",
                          "Fictional (brackets) and spaces."]:
                raise ValueError("Fictional ordinary character/line semantics changed")
    return {"extraction_profile": profile, "parser": pypdf.__version__,
            "manifests": manifests, "documents": records}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--create", action="store_true")
    a = p.parse_args()
    print(json.dumps(snapshot(a.directory, a.create), ensure_ascii=False, indent=2, sort_keys=True))
