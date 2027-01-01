import unittest
from datetime import date, datetime, timezone
from aos.us_market import sessions, quote


class UsClose(unittest.TestCase):
    def test_calendar(self):
        cal = sessions(date(2026, 3, 6))
        self.assertEqual(cal['2026-03-06'], ['14:30', '21:00'])
        self.assertEqual(cal['2026-03-09'], ['13:30', '20:00'])
        self.assertNotIn('2026-03-08', cal)
        cal = sessions(date(2026, 11, 25))
        self.assertNotIn('2026-11-26', cal)
        self.assertEqual(cal['2026-11-27'], ['14:30', '18:00'])
        self.assertGreaterEqual(len(cal), 21)

    def test_quote(self):
        day = date(2026, 3, 9)
        stamp = int(datetime(2026, 3, 9, 13, 30, tzinfo=timezone.utc).timestamp())
        row = dict(meta=dict(symbol='^GSPC', currency='USD', priceHint=3), timestamp=[stamp],
                   indicators=dict(quote=[dict(close=[5123.125])]))
        doc = dict(chart=dict(error=None, result=[row]))
        self.assertEqual(quote(doc, '^GSPC', day), '5123.125')
        row['meta']['priceHint']=2
        row['indicators']['quote'][0]['close']=[162.99000549316406]
        self.assertEqual(quote(doc, '^GSPC', day), '162.99')
        for symbol, target in [('XLK', day), ('^GSPC',date(2026, 3, 10))]:
            with self.assertRaises(ValueError):
                quote(doc, symbol, target)
        for val in [0, None, float('nan'), True, -1]:
            row['indicators']['quote'][0]['close']=[val]
            with self.assertRaises(ValueError):
                quote(doc, '^GSPC', day)
