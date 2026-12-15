import unittest
from scripts.stat_chart_audit_v050 import audit, RULES

FIXTURE = """function updateCharts() {
if (chartHist) {
Number.isFinite(Number(row?.assets)); Number(h.assets); Number(h.cost);
}
if (chartDetrend) {}
label: '實際淨值', spanGaps: true
chartFire.update();
if (chartSML) {
parseFloat(item.annualizedReturnRate) || 0; capPlotReturn(rawY); parseFloat(item.beta) || 0;
}
if (chartCML) {
capPlotStdDev(parseFloat(item.stdDev) || 0); capPlotReturn(rawY);
x: Math.min(sm * 2, 40), y: rf + 2 * (rm - rf)
}
if (chartRolling) {
filter(v => v !== null); if (windowData.length < 2) continue;
annVol > 0 ? (annRet - rf) / annVol : 0
}
drawCorrelationMatrix();
}"""


def rows(s):
    return {r['id']: r for r in audit(s)['findings']}


class ChartAuditTests(unittest.TestCase):
    def test_detect_all_signatures(self):
        out = audit(FIXTURE)
        self.assertEqual(len(out['findings']), 7)
        self.assertTrue(all(r['status']=='PATTERN_DETECTED' and r['lines'] for r in out['findings']))
        self.assertFalse(out['runtime_verified'])
        self.assertFalse(out['execution_permission'])
        self.assertEqual(rows(FIXTURE)['NAV_NULL_COERCION']['lines'], [3,3])

    def test_each_pattern_mutation(self):
        for rule, _, _, _, patterns in RULES:
            with self.subTest(rule=rule):
                modified = FIXTURE.replace(patterns[0], 'different_expression')
                self.assertEqual(rows(modified)[rule]['status'], 'PATTERN_NOT_FOUND_REVIEW_REQUIRED')

    def test_missing_region_is_not_pass(self):
        self.assertTrue(all(r['status']=='UNREVIEWED' for r in audit('')['findings']))
        modified = FIXTURE.replace('if (chartHist) {', 'if (other) {')
        self.assertEqual(rows(modified)['NAV_NULL_COERCION']['status'], 'UNREVIEWED')

    def test_outside_region_not_used(self):
        modified = FIXTURE.replace('Number(h.assets)', 'safeValue') + '\nNumber(h.assets)'
        self.assertEqual(rows(modified)['NAV_NULL_COERCION']['status'], 'PATTERN_NOT_FOUND_REVIEW_REQUIRED')

    def test_ambiguous_region(self):
        modified = FIXTURE.replace('if (chartHist) {', 'if (chartHist) {\nif (chartHist) {')
        self.assertEqual(rows(modified)['NAV_NULL_COERCION']['status'], 'UNREVIEWED')

    def test_l01_helper_substring_not_coercion(self):
        modified=FIXTURE.replace('Number(h.cost)','statChartNumber(h.cost)')
        self.assertEqual(rows(modified)['COST_NULL_COERCION']['status'],'PATTERN_NOT_FOUND_REVIEW_REQUIRED')
        self.assertEqual(rows(FIXTURE)['COST_NULL_COERCION']['status'],'PATTERN_DETECTED')

    def test_invalid_type(self):
        with self.assertRaises(TypeError):
            audit(None)


if __name__ == '__main__':
    unittest.main()
