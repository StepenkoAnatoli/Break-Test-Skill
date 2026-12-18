import unittest
if __package__:
    from .repro import check
else:
    from repro import check


class Record(unittest.TestCase):
    def test_pair(self):
        r=dict(probe="test x",gate="test all",signature="Expected 3",input="two rows")
        for k in ("baseline_gate","repro","repeat","fixed","fixed_gate"):
            bad=k in ("repro","repeat")
            r[k]=dict(exit=int(bad),command="test all" if k.endswith("gate") else "test x",
                      evidence="Expected 3" if bad else "passed")
        self.assertTrue(check(r))
        self.assertFalse(check(dict(r,repeat=dict(r["repeat"],evidence="network error"))))
        self.assertFalse(check(dict(r,fixed_gate=dict(r["fixed_gate"],command="true"))))
