import unittest
from evaluate import extract,text_metrics,edit_distance,score
class TestMetrics(unittest.TestCase):
    def test_edit_distance(self):
        self.assertEqual(edit_distance("kitten","sitting"),3)
        self.assertEqual(edit_distance("","test"),4)
        self.assertEqual(text_metrics("a b","a c")["word_edits"],1)
    def sample(self):
        return [{"text":v,"confidence":0.95} for v in ["Seller: SYNTHETIC TEST","Receipt ID: DI-101-A1","Purchase Date: 2026-01-03","Currency: USD","Subtotal: 10.00","Tax: 1.00","Total: 11.00"]]
    def test_valid(self):self.assertEqual(extract(self.sample())["disposition"],"ACCEPT")
    def test_bad_arithmetic(self):
        lines=self.sample();lines[-1]["text"]="Total: 10.99";self.assertEqual(extract(lines)["disposition"],"REJECT")
    def test_missing_total(self):self.assertEqual(extract(self.sample()[:-1])["disposition"],"ABSTAIN")
    def test_low_confidence(self):
        lines=self.sample();lines[-1]["confidence"]=0.59;self.assertEqual(extract(lines)["disposition"],"ABSTAIN")
    def test_duplicate_total(self):self.assertEqual(extract(self.sample()+[self.sample()[-1]])["disposition"],"ABSTAIN")
    def test_invalid_date(self):
        lines=self.sample();lines[2]["text"]="Purchase Date: 2026-02-31";self.assertEqual(extract(lines)["disposition"],"ABSTAIN")
    def test_uncertain_numeric_format(self):
        lines=self.sample();lines[-1]["text"]="Total: 11.OO";self.assertEqual(extract(lines)["disposition"],"ABSTAIN")
    def test_candidate_label_only(self):
        lines=self.sample();lines[2]["text"]="Pürchase Date: 2026-01-03";lines[-2]["text"]="Тах: 1.00"
        self.assertEqual(extract(lines)["disposition"],"ABSTAIN")
        self.assertEqual(extract(lines,"normalized-labels")["disposition"],"ACCEPT")
        lines[-1]["text"]="Total: 11:00"
        self.assertEqual(extract(lines,"normalized-labels")["disposition"],"ABSTAIN")
    def test_candidate_confusable_identifier_not_repaired(self):
        lines=self.sample();lines[1]["text"]="Receipt ID: DI-101-А1"
        self.assertEqual(extract(lines,"normalized-labels")["disposition"],"ABSTAIN")
    def test_candidate_duplicate_normalized_label(self):
        lines=self.sample()+[{"text":"Тах: 1.00","confidence":0.99}]
        self.assertEqual(extract(lines,"normalized-labels")["disposition"],"ABSTAIN")
if __name__=="__main__":unittest.main()
