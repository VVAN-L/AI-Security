import tempfile
import unittest
from pathlib import Path
from compare import evaluate, SITES


class EvaluationTest(unittest.TestCase):
    def test_budgets_duplicates_invalid_and_spaces(self):
        targets=dict(zip(SITES,[{b'a'},{b' b '},{b'c'},{b'd'}]))
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'guesses.txt'
            p.write_bytes(b'a\na\n\n b \nc\n')
            rows,stats=evaluate(p,targets,[1,2,4,5,10])
            lookup={(r['test_site'],r['budget']):r for r in rows}
            self.assertEqual(stats['rows'],5)
            self.assertEqual(stats['invalid'],1)
            self.assertEqual(stats['first_hit_positions']['rockyou'],[1])
            self.assertEqual(lookup['000webhost',4]['hits'],1)
            self.assertEqual(lookup['taobao',4]['hits'],0)
            self.assertEqual(lookup['taobao',5]['hits'],1)
            self.assertEqual(lookup['taobao',10]['status'],'under_budget')
            p.write_bytes(b'')
            rows,stats=evaluate(p,targets,[1])
            self.assertEqual(stats['rows'],0)
            self.assertTrue(all(r['hits']==0 for r in rows))


if __name__=='__main__':
    unittest.main()
