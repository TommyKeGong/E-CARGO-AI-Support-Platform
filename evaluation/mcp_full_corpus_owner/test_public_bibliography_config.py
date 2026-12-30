"""Actual config parsing controls; no database connections or model calls."""
import argparse,json,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"backend"))
from app.evidence.candidate_runtime import read_settings

def main():
    p=argparse.ArgumentParser();p.add_argument("--report",type=Path,required=True);a=p.parse_args()
    base={"issuer":"https://issuer.example.invalid","resource":"http://127.0.0.1:17777/mcp","public_keys":{"key":"key.pem"},"clients":["a"],"registry":"registry.json","db_role":"mcp_reader","retrieval_mode":"bm25"}
    tests=[]
    with tempfile.TemporaryDirectory() as td:
        f=Path(td)/"cfg.json"
        def parse(d):
            f.write_text(json.dumps(d),encoding="utf-8");return read_settings(f)
        assert parse(base).public_bibliography_manifest is None
        tests.append("old-config-default-unchanged")
        opts={"public_bibliography_manifest":"catalog.json","public_bibliography_sha256":"1"*64,"recipient_profile":"recipient-bound-v1"}
        settings=parse(base|opts);assert settings.public_bibliography_manifest.name=="catalog.json" and settings.public_bibliography_sha256=="1"*64
        tests.append("exact-pair-accepted")
        mutations=[
            ("missing-sha",{k:v for k,v in opts.items() if k!="public_bibliography_sha256"}),
            ("missing-manifest",{k:v for k,v in opts.items() if k!="public_bibliography_manifest"}),
            ("wrong-digest",opts|{"public_bibliography_sha256":"bad"}),
            ("path-traversal",opts|{"public_bibliography_manifest":"../catalog.json"}),
            ("absolute-path",opts|{"public_bibliography_manifest":str(Path(td).resolve()/"catalog.json")}),
            ("missing-recipient-profile",{k:v for k,v in opts.items() if k!="recipient_profile"}),
        ]
        for name,change in mutations:
            try:parse(base|change)
            except ValueError:tests.append(name+"-denied")
            else:raise AssertionError(name)
    observed=dict(config_parser_actual_imported=True,tests=tests,passed=len(tests),database_connections=0,model_calls=0)
    (a.report/"Public-Bibliography-Config-Observed.json").write_text(json.dumps(observed,indent=2),encoding="utf-8")
    print(json.dumps(observed))
if __name__=="__main__":main()
