"""Fictional-only counterbalance and input validation tests."""

from collections import Counter
import json
import unittest

from plan_order import ARMS, make_order, sha


def fictional(n):
    return "".join(json.dumps({"id":f"fictional-{i:02d}",
                                "question":f"Invented question {i}?"})+"\n"
                   for i in range(n)).encode()


class Plan(unittest.TestCase):
    def test_both_stages_balanced(self):
        for stage,n in (("smoke",3),("holdout",12)):
            raw=fictional(n)
            out=make_order(raw,sha(raw),stage)
            self.assertEqual(out,make_order(raw,sha(raw),stage))
            self.assertEqual(len(out),n*3)
            self.assertEqual(len({r["question_id"] for r in out}),n)
            self.assertTrue(all(r["status"]=="not_run" and "question" not in r for r in out))
            self.assertEqual(Counter((r["arm"],r["within_question_order"]) for r in out),
                             {(arm,pos):n//3 for arm in ARMS for pos in (1,2,3)})
            per=Counter(tuple(r["arm"] for r in out[i:i+3]) for i in range(0,len(out),3))
            self.assertEqual(len(per),3 if stage=="smoke" else 6)
            self.assertEqual(set(per.values()),{1 if stage=="smoke" else 2})

    def test_wrong_pin_and_count(self):
        raw=fictional(3)
        for candidate,digest,stage in ((raw,"0"*64,"smoke"),(raw,sha(raw),"holdout")):
            with self.assertRaises(ValueError):
                make_order(candidate,digest,stage)

    def test_no_answer_or_duplicate_keys_allowed(self):
        a=fictional(2)
        for tail in (
            b'{"id":"fictional-02","question":"new","answer":"not allowed"}\n',
            b'{"id":"fictional-00","question":"duplicated ID"}\n',
            b'{"id":"fictional-02","question":"one","question":"two"}\n',
            b'{"id":"fictional-02","question":" invented QUESTION 1? "}\n',
        ):
            raw=a+tail
            with self.assertRaises(ValueError):
                make_order(raw,sha(raw),"smoke")


if __name__=="__main__":
    unittest.main(verbosity=2)
