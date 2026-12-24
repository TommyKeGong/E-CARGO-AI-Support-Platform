from __future__ import annotations

import json
import uuid
from copy import deepcopy

import pytest
from app.evidence.approval_catalog import ApprovalCatalog
from app.evidence.operator_input import canonical, parse_request, sha
from app.evidence.review_draft import create_queue, main, normalized_pdf_page
from fixtures import private_write, request, source, synthetic_pdf

TEXT = "FICTIONAL SECRET CONTENT NOT FOR EXPORT. Another invented sentence."
TEXT2 = "Another wholly fabricated statement for deterministic comparison."


@pytest.fixture
def sample(tmp_path):
    tmp_path.chmod(0o700)
    artifact = tmp_path / "example.txt"
    private_write(artifact, TEXT.encode())
    s = source(artifact, "a", start=0, end=25)
    return tmp_path, s


def get(q):
    return q["sources"][0]["candidates"][0]


def test_pending_metadata_only(sample):
    directory, s = sample
    q = create_queue(request(s), directory)
    c = get(q)
    assert c["status"] == "pending" and c["holds"] == []
    assert c["observed_text_sha"] == sha(TEXT[:25].encode())
    assert q["release_authority"] is False
    assert TEXT[:25] not in json.dumps(q) and "external_transfer" not in q
    assert c["candidate_id"].startswith("draft-excerpt-v1_")
    assert all(
        k not in c for k in ("approval_id", "authority_sha", "text", "passage", "body")
    )


def test_known_license_is_not_approval_and_unknown_holds(sample):
    directory, s = sample
    s["declared_license_url"] = "https://example.invalid/unrecognized-license"
    s["publication_version"] = None
    s["title"] = None
    q = create_queue(request(s), directory)
    c = get(q)
    assert c["status"] == "hold"
    assert {
        "unsupported-declared-license",
        "missing-publication-version",
        "missing-title",
    } <= set(c["holds"])
    assert c["observed_text_sha"] is not None and q["release_authority"] is False


def test_unknown_or_changed_version_no_extraction(sample):
    directory, s = sample
    for pin, reason in [
        (None, "missing-expected-artifact-sha"),
        ("f" * 64, "artifact-hash-mismatch"),
    ]:
        s["expected_artifact_sha"] = pin
        q = create_queue(request(s), directory)
        c = get(q)
        assert c["status"] == "hold" and reason in c["holds"]
        assert q["sources"][0]["observed_artifact_sha"] == sha(TEXT.encode())
        assert c["observed_text_sha"] is None


def test_wrong_page_range_and_text_hash_held(sample):
    directory, s = sample
    cases = [
        ("physical_page", 2, "physical-page-out-of-range"),
        ("end", 100, "normalized-range-out-of-bounds"),
        ("expected_text_sha", "f" * 64, "candidate-text-hash-mismatch"),
    ]
    for name, value, hold in cases:
        changed = deepcopy(s)
        changed["excerpts"][0][name] = value
        c = get(create_queue(request(changed), directory))
        assert c["status"] == "hold" and hold in c["holds"]


def test_page_count_mismatch_and_missing_extraction_profile_hold(sample):
    directory, s = sample
    for field, value in [
        ("page_count", 2),
        ("normalization", None),
        ("normalization", "unsupported-v9"),
    ]:
        altered = deepcopy(s)
        altered[field] = value
        c = get(create_queue(request(altered), directory))
        assert c["status"] == "hold" and c["observed_text_sha"] is None


def test_reorder_deterministic(sample):
    directory, s = sample
    second = directory / "another.txt"
    private_write(second, TEXT2.encode())
    t = source(second, "b")
    span = deepcopy(s["excerpts"][0])
    span.update(candidate_ref="part-b", start=26, end=35)
    s["excerpts"].append(span)
    r = request(s, t)
    q = create_queue(r, directory)
    changed = deepcopy(r)
    changed["sources"].reverse()
    changed["candidate_recipients"].reverse()
    for item in changed["sources"]:
        item["candidate_recipients"].reverse()
        item["excerpts"].reverse()
    assert canonical(q) == canonical(create_queue(changed, directory))


def test_binding_changes_identity_no_approval(sample):
    directory, s = sample
    baseline = create_queue(request(s), directory)
    for change in [
        lambda x: x.update(publication_version="fictional edition two"),
        lambda x: x.update(source_url="https://example.invalid/other-citation"),
        lambda x: x["excerpts"][0].update(start=1),
        lambda x: x["excerpts"][0].update(candidate_recipients=["reviewer-two"]),
    ]:
        altered = deepcopy(s)
        change(altered)
        q = create_queue(request(altered), directory)
        assert (
            q["queue_id"] != baseline["queue_id"]
            and get(q)["candidate_id"] != get(baseline)["candidate_id"]
        )
        assert q["release_authority"] is False
    private_write(directory / s["artifact"], (TEXT + " changed edition").encode())
    new = deepcopy(s)
    new["expected_artifact_sha"] = sha((TEXT + " changed edition").encode())
    new["publication_version"] = "explicit new fixture edition"
    q = create_queue(request(new), directory)
    assert (
        q["queue_id"] != baseline["queue_id"]
        and get(q)["candidate_id"] != get(baseline)["candidate_id"]
    )


def test_duplicates_and_overlap_fail(sample):
    directory, s = sample
    with pytest.raises(ValueError):
        create_queue(request(s, deepcopy(s)), directory)
    for ref, start, end in [("part-a", 26, 35), ("part-b", 1, 20)]:
        altered = deepcopy(s)
        span = deepcopy(s["excerpts"][0])
        span.update(candidate_ref=ref, start=start, end=end)
        altered["excerpts"].append(span)
        with pytest.raises(ValueError):
            create_queue(request(altered), directory)
    other = directory / "duplicate.txt"
    private_write(other, TEXT.encode())
    with pytest.raises(ValueError):
        create_queue(request(s, source(other, "b")), directory)


def test_unapproved_candidate_scope_fails(sample):
    directory, s = sample
    altered = deepcopy(s)
    altered["excerpts"][0]["candidate_recipients"] = ["unlisted-person"]
    with pytest.raises(ValueError):
        create_queue(request(altered), directory)
    altered = deepcopy(s)
    altered["candidate_recipients"] = ["reviewer-one", "reviewer-one"]
    with pytest.raises(ValueError):
        create_queue(request(altered), directory)


def test_approval_fields_and_missing_schema_fail(sample):
    directory, s = sample
    for field in ["approval_id", "external_transfer", "reviewer", "reviewed_at"]:
        altered = deepcopy(s)
        altered[field] = "invented"
        with pytest.raises(ValueError):
            create_queue(request(altered), directory)
    altered = deepcopy(s)
    del altered["title"]
    with pytest.raises(ValueError):
        create_queue(request(altered), directory)
    altered = deepcopy(s)
    altered["excerpts"][0]["end"] = 3601
    with pytest.raises(ValueError):
        create_queue(request(altered), directory)


def test_pdf_exact_normalized_character_and_hash(tmp_path):
    tmp_path.chmod(0o700)
    pdf = tmp_path / "fictional.pdf"
    body = "SYNTHETIC PDF WORDS NEVER EXPORT. Entirely fictional."
    synthetic_pdf(pdf, body)
    s = source(pdf, "pdf", pdf=True, start=5, end=23)
    import pypdf

    reader = pypdf.PdfReader(pdf)
    normalized = normalized_pdf_page(reader.pages[0])
    c = get(create_queue(request(s), tmp_path))
    assert c["status"] == "pending" and c["observed_text_sha"] == sha(
        normalized[5:23].encode()
    )
    assert normalized[5:23] not in json.dumps(c)


def test_unavailable_symlink_and_unsafe_permissions_hold(sample):
    directory, s = sample
    link = directory / "linked.txt"
    link.symlink_to(directory / s["artifact"])
    altered = deepcopy(s)
    altered["artifact"] = link.name
    c = get(create_queue(request(altered), directory))
    assert c["status"] == "hold" and "artifact-unavailable" in c["holds"]
    (directory / s["artifact"]).chmod(0o666)
    c = get(create_queue(request(s), directory))
    assert c["status"] == "hold" and "artifact-unavailable" in c["holds"]


def test_cli_never_overwrites_and_l1_rejects_draft(sample, capsys):
    directory, s = sample
    input_file = directory / "request.json"
    private_write(input_file, canonical(request(s)))
    output = directory / "queue.json"
    argv = [
        "--request",
        str(input_file),
        "--source-dir",
        str(directory),
        "--output",
        str(output),
    ]
    assert main(argv) == 0
    response = json.loads(capsys.readouterr().out)
    assert (
        response["pending"] == 1
        and response["hold"] == 0
        and response["release_authority"] is False
    )
    data = output.read_bytes()
    assert output.stat().st_mode & 0o777 == 0o600 and TEXT[:25].encode() not in data
    assert main(argv) == 1 and output.read_bytes() == data
    assert (
        json.loads(capsys.readouterr().out)["status"]
        == "draft-unavailable-or-unconfirmed"
    )
    # Even forwarding the exact draft digest does not satisfy L1 approved-catalog schema.
    with pytest.raises(ValueError):
        ApprovalCatalog(
            output, directory, sha(data), str(uuid.uuid4()), frozenset(["reviewer-one"])
        )
    with pytest.raises(ValueError):
        parse_request(json.loads(data), frozenset(["reviewer-one"]))
    link = directory / "output-link.json"
    link.symlink_to(output)
    assert (
        main([*argv[:-1], str(link)]) == 1
        and output.read_bytes() == data
        and link.is_symlink()
    )
