"""Configuration and live revocation tests without database or external credentials."""

import asyncio
import json
import os
import time
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.evidence import candidate_runtime as runtime
from app.evidence.onnx_encoder import PROFILE, verify_assets


@pytest.fixture
def candidate(tmp_path):
    # In-memory private test key is never persisted. Only its public key is exposed
    # to the independent candidate resource.
    issuer_signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = issuer_signer.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    (tmp_path / "public.pem").write_bytes(public)
    config = {
        "issuer": "https://issuer.example.invalid",
        "resource": "http://127.0.0.1:8765/mcp",
        "public_keys": {"fixture-key": "public.pem"},
        "clients": ["fixture-client"],
        "registry": "registry.json",
        "model_dir": "model",
        "model_id": PROFILE.model_id,
        "model_revision": PROFILE.revision,
        "db_role": "fixture_reader",
        "retrieval_mode": "hybrid",
    }
    registry = {
        "subjects": {"fixture-a": "reader-a"},
        "active_tokens": [
            {
                "subject": "fixture-a",
                "client_id": "fixture-client",
                "jti": "fixture-id-a",
                "expires_at": int(time.time()) + 90,
            }
        ],
    }
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    (tmp_path / "registry.json").write_text(json.dumps(registry), encoding="utf-8")
    return config_path, config, registry, issuer_signer


def _signed(config, signer, **change):
    now = int(time.time())
    fields = {
        "iss": config["issuer"],
        "aud": config["resource"],
        "sub": "fixture-a",
        "iat": now,
        "exp": now + 90,
        "jti": "fixture-id-a",
        "client_id": "fixture-client",
        "scope": "evidence:read",
        **change,
    }
    return jwt.encode(
        fields, signer, algorithm="RS256", headers={"kid": "fixture-key", "typ": "at+jwt"}
    )


def test_registry_live_revocation_and_missing_file(candidate):
    path, config, registry, signer = candidate
    settings = runtime.read_settings(path)
    verifier = runtime.RegistryVerifier(settings)
    token = _signed(config, signer)

    def check():
        return asyncio.run(verifier.verify_token(token))

    assert check().claims["evidence_principal"] == "reader-a"
    for mutate in (
        {"subjects": {}, "active_tokens": []},
        {"subjects": registry["subjects"], "active_tokens": []},
        {
            "subjects": registry["subjects"],
            "active_tokens": [{**registry["active_tokens"][0], "expires_at": int(time.time()) - 1}],
        },
        {"subjects": {"fixture-a": "*"}, "active_tokens": registry["active_tokens"]},
        {
            "subjects": registry["subjects"],
            "active_tokens": [
                {**registry["active_tokens"][0], "token": "forbidden-raw-token-field"}
            ],
        },
    ):
        settings.registry.write_text(json.dumps(mutate), encoding="utf-8")
        assert check() is None
    settings.registry.write_text("{", encoding="utf-8")
    assert check() is None
    settings.registry.unlink()
    assert check() is None
    settings.registry.write_text(json.dumps(registry), encoding="utf-8")
    assert check() is not None


def test_registered_signed_claims_required(candidate):
    path, config, _, signer = candidate
    verifier = runtime.RegistryVerifier(runtime.read_settings(path))
    for change in (
        {"iss": "https://wrong.example.invalid"},
        {"aud": "http://127.0.0.1:8766/mcp"},
        {"sub": "unknown"},
        {"client_id": "unknown"},
        {"jti": "unknown"},
        {"exp": int(time.time()) - 1},
    ):
        assert asyncio.run(verifier.verify_token(_signed(config, signer, **change))) is None
    assert asyncio.run(verifier.verify_token("not-a-token")) is None


def test_strict_configuration_and_model_profile(candidate):
    path, config, _, _ = candidate
    for override in (
        {"model_revision": "different"},
        {"model_id": "different"},
        {"issuer": ""},
        {"resource": "http://0.0.0.0:8765/mcp"},
        {"resource": "http://127.0.0.1/mcp"},
        {"clients": []},
        {"clients": ["*"]},
        {"db_role": "postgres; drop schema public"},
        {"token": "unsafe-extra-field"},
    ):
        path.write_text(json.dumps({**config, **override}), encoding="utf-8")
        with pytest.raises(ValueError):
            runtime.read_settings(path)
    path.write_text('{"issuer": "first", "issuer": "second"}', encoding="utf-8")
    with pytest.raises(ValueError):
        runtime.read_settings(path)


def test_explicit_local_password_reader_dsn_only(monkeypatch):
    role = "reader"
    monkeypatch.delenv(runtime.DSN_ENV, raising=False)
    with pytest.raises(ValueError):
        runtime._database_url(role)
    for dsn in (
        "sqlite:///not-a-reader",
        "postgresql+psycopg://owner:invented@127.0.0.1:5555/fixture",
        "postgresql+psycopg://reader:invented@other.example.invalid:5555/fixture",
        "postgresql+psycopg://reader@127.0.0.1:5555/fixture",
        "postgresql+psycopg://reader:invented@127.0.0.1:5555/fixture?options=unsafe",
    ):
        monkeypatch.setenv(runtime.DSN_ENV, dsn)
        with pytest.raises(ValueError) as info:
            runtime._database_url(role)
        assert "invented" not in str(info.value)
    monkeypatch.setenv(
        runtime.DSN_ENV, "postgresql+psycopg://reader:invented@127.0.0.1:5555/fixture"
    )
    assert runtime._database_url(role).username == role


def test_startup_failure_does_not_disclose_configuration(candidate, monkeypatch):
    path, _, _, _ = candidate
    monkeypatch.setenv(runtime.DSN_ENV, "fixture-secret-value")
    with pytest.raises(RuntimeError, match="^MCP candidate unavailable$") as info:
        runtime.build_candidate(path)
    assert "fixture-secret-value" not in str(info.value)


def test_unavailable_and_invalid_models_fail_before_import(tmp_path):
    with pytest.raises(ValueError):
        verify_assets(tmp_path)
    assets = tmp_path / "onnx"
    assets.mkdir()
    (assets / "model.onnx").write_bytes(b"not the pinned model")
    with pytest.raises(ValueError, match="asset mismatch"):
        verify_assets(tmp_path)


def test_operator_file_mode(candidate):
    if os.name != "posix":
        pytest.skip("POSIX operator-mode test only")
    path, _, _, _ = candidate
    path.chmod(0o666)
    with pytest.raises(ValueError):
        runtime.read_settings(Path(path))


def test_lexical_only_requires_no_model_files_but_dense_requires_a_complete_profile(candidate):
    path, conf, _, _ = candidate
    lean = {k: v for k, v in conf.items() if k not in {"model_dir", "model_revision", "model_id"}}
    lean["retrieval_mode"] = "bm25"
    path.write_text(json.dumps(lean))
    assert runtime.read_settings(path).model_dir is None
    path.write_text(json.dumps({**conf, "retrieval_mode": "bm25"}))
    assert runtime.read_settings(path).model_dir is None
    for changes in (
        {"retrieval_mode": "dense"},
        {"retrieval_mode": "hybrid"},
        {"model_id": "unconfigured"},
    ):
        path.write_text(json.dumps({**lean, **changes}))
        with pytest.raises(ValueError):
            runtime.read_settings(path)


def test_bm25_operator_capacity_is_bounded_and_opt_in(candidate):
    path, config, _, _ = candidate
    bm25 = {
        key: value
        for key, value in config.items()
        if key not in {"model_dir", "model_id", "model_revision"}
    }
    bm25["retrieval_mode"] = "bm25"
    for profile in (bm25, {**config, "retrieval_mode": "bm25"}):
        path.write_text(json.dumps(profile), encoding="utf-8")
        assert runtime.read_settings(path).max_visible == 500
        for n in (1, 500, 1687, 2000):
            path.write_text(json.dumps({**profile, "max_visible": n}), encoding="utf-8")
            settings = runtime.read_settings(path)
            assert settings.max_visible == n and settings.model_dir is None
        for bad in (True, False, 0, -1, 2001, "1687", 1687.0, None, [], {}):
            path.write_text(json.dumps({**profile, "max_visible": bad}), encoding="utf-8")
            with pytest.raises(ValueError):
                runtime.read_settings(path)


def test_nonlexical_capacity_is_unchanged_and_unknown_fields_rejected(candidate):
    path, config, _, _ = candidate
    for mode in ("hybrid", "dense"):
        profile = {**config, "retrieval_mode": mode}
        path.write_text(json.dumps(profile), encoding="utf-8")
        assert runtime.read_settings(path).max_visible == 500
        for n in (500, 1687, 2000):
            path.write_text(json.dumps({**profile, "max_visible": n}), encoding="utf-8")
            with pytest.raises(ValueError):
                runtime.read_settings(path)
    path.write_text(
        json.dumps({**config, "retrieval_mode": "bm25", "max_visible": 2000, "allow_all": True}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        runtime.read_settings(path)
