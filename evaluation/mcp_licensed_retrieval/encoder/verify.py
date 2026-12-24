"""Verify the SHA-256 and byte length of exact pinned model assets locally."""
from pathlib import Path
import hashlib
import json

root = Path(__file__).resolve().parent
manifest = json.loads((root/'model-file-manifest.json').read_text(encoding='utf-8'))
for name,item in manifest['files'].items():
    f = root/'model'/name
    assert f.stat().st_size == item['bytes'], name
    with f.open('rb') as data:
        assert hashlib.file_digest(data,'sha256').hexdigest()==item['sha256'], name
    print(name, 'verified')
