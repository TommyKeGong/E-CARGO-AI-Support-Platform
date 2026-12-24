"""Schema-only adaptation to runner's separate functional control receipts.

Preserves the frozen r1-score.py, qrels, all row/family math, controls logic,
thresholds and validity rules. The pre-score CLI expected 108 combined control
rows; real receipt includes 60 and approved synthetic receipt 48 separately.
"""
import argparse
import importlib.util
import json
import sys
from pathlib import Path
from hashlib import sha256

FROZEN_SCORE_SHA = "b03f2acca691ecd319659ca747942b2e58c2b9e74308c5ead04af26e1ad154e7"
SYNTHETIC_SHA = "2478b96c37a40faaaf5dca67b53beae1c696f5321080d54b09cdc2d135744e23"
REAL_CONTROLS={"C01","C02","C03","C04","C07","C10","C11","C12","C13","C14"}
SYNTHETIC_CONTROLS={"C05","C06","C08","C09","C15","C16","C17","C18"}


def main():
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument("--frozen-score",type=Path,required=True)
    p.add_argument("--synthetic-wire",type=Path,required=True)
    a,tail=p.parse_known_args()
    if sha256(a.frozen_score.read_bytes()).hexdigest()!=FROZEN_SCORE_SHA or sha256(a.synthetic_wire.read_bytes()).hexdigest()!=SYNTHETIC_SHA:
        raise ValueError("Frozen scorer or synthetic receipt mismatch")
    spec=importlib.util.spec_from_file_location("frozen_r1_score", a.frozen_score)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    original=m.control_marks
    synthetic=json.loads(a.synthetic_wire.read_text())
    def combine(real_rows, controls, expected_ids=None):
        if expected_ids is not None:
            return original(real_rows,controls,expected_ids)
        real=original(real_rows,controls,REAL_CONTROLS)
        synth=original(synthetic["functional_controls"],controls,SYNTHETIC_CONTROLS)
        combined={}
        for k in real:
            # Reuse frozen control criteria verbatim. Both suites must be complete.
            combined[k]={"passed":real[k]["passed"]+synth[k]["passed"],
                         "denominator":real[k]["denominator"]+synth[k]["denominator"],
                         "details":sorted(real[k]["details"]+synth[k]["details"],key=lambda r:r["id"]),
                         "real_suite":real[k]["passed"],"real_denominator":real[k]["denominator"],
                         "synthetic_suite":synth[k]["passed"],"synthetic_denominator":synth[k]["denominator"],
                         "synthetic_receipt_sha256":SYNTHETIC_SHA}
        return combined
    m.control_marks=combine
    sys.argv=[str(a.frozen_score),*tail]
    m.main()


if __name__=="__main__":
    main()
