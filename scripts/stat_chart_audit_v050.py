"""Scoped, read-only chart source audit. Literal signatures, not a JS parser."""
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'assets/js/src/app.bundle.source.js'
RULES = (
    ('NAV_NULL_COERCION', 'HIGH', 'if (chartHist) {', 'if (chartDetrend) {',
     ('Number.isFinite(Number(row?.assets))', 'Number(h.assets)')),
    ('COST_NULL_COERCION', 'HIGH', 'if (chartHist) {', 'if (chartDetrend) {',
     ('Number(h.cost)',)),
    ('FIRE_ACTUAL_GAP_BRIDGE', 'MEDIUM', "label: '實際淨值'", 'chartFire.update();',
     ('spanGaps: true',)),
    ('SML_CLIPPED_OR_ZERO_POINT', 'HIGH', 'if (chartSML) {', 'if (chartCML) {',
     ('parseFloat(item.annualizedReturnRate) || 0', 'capPlotReturn(rawY)', 'parseFloat(item.beta) || 0')),
    ('CML_CLIPPED_OR_ZERO_POINT', 'HIGH', 'if (chartCML) {', 'if (chartRolling) {',
     ('capPlotStdDev(parseFloat(item.stdDev) || 0)', 'capPlotReturn(rawY)')),
    ('CML_REFERENCE_ENDPOINT', 'HIGH', 'if (chartCML) {', 'if (chartRolling) {',
     ('x: Math.min(sm * 2, 40), y: rf + 2 * (rm - rf)',)),
    ('ROLLING_INCOMPLETE_OR_ZERO_SHARPE', 'MEDIUM', 'if (chartRolling) {', 'drawCorrelationMatrix();',
     ('filter(v => v !== null)', 'if (windowData.length < 2) continue', 'annVol > 0 ? (annRet - rf) / annVol : 0')),
)


def audit(source):
    """Report known literal patterns within the updateCharts region, never PASS."""
    if type(source) is not str:
        raise TypeError('source must be text')
    start = source.find('function updateCharts() {')
    stop = source.find('drawCorrelationMatrix();', start) if start >= 0 else -1
    rows = []
    for rule, severity, first, last, patterns in RULES:
        row = dict(id=rule, severity=severity, status='UNREVIEWED', lines=[])
        if start >= 0 and stop > start:
            # Include the final delimiter for the rolling region.
            end = stop + len('drawCorrelationMatrix();')
            left = source.find(first, start, end)
            right = source.find(last, left + len(first), end) if left >= 0 else -1
            if left >= 0 and right > left:
                # Ambiguous duplicate start anchors require manual inspection.
                if source.find(first, left + len(first), right) < 0:
                    # Do not match Number(...) inside a larger identifier such as statChartNumber.
                    region=source[left:right]
                    hits=[]
                    for p in patterns:
                        match=re.search(r'(?<![\w$])'+re.escape(p),region)
                        hits.append(left+match.start() if match else -1)
                    row['status'] = 'PATTERN_DETECTED' if all(i >= 0 for i in hits) else 'PATTERN_NOT_FOUND_REVIEW_REQUIRED'
                    row['lines'] = [source.count('\n', 0, i) + 1 for i in hits if i >= 0]
        rows.append(row)
    return dict(version='STAT_V050', scope='LITERAL_SOURCE_OBSERVATIONS_ONLY',
                runtime_verified=False, financial_validity_verified=False,
                execution_permission=False, findings=rows)


if __name__ == '__main__':
    print(json.dumps(audit((ROOT / SOURCE).read_text(encoding='utf-8')), indent=2))
