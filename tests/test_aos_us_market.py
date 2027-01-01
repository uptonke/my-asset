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

    def test_recovery_window(self):
        from aos import us_market as us
        for now in (datetime(2027, 1, 1, 18), datetime(2027, 1, 3, 12), datetime(2027, 1, 4, 16, 59)):
            days = us.capture_days(now.replace(tzinfo=us.NY))
            self.assertEqual(days[0], date(2026, 12, 31))
            self.assertNotIn(date(2027, 1, 1), days)
            self.assertTrue(all(0 <= (now.date()-d).days <= 7 for d in days))
        self.assertEqual(us.capture_days(datetime(2027, 1, 4, 17, tzinfo=us.NY))[:2],
                         [date(2027, 1, 4), date(2026, 12, 31)])

    def test_historical_observations(self):
        from aos import us_market as us
        d = date(2026, 12, 31)
        csv = 'observation_date,DGS2\n2026-12-30,4.5\n2027-01-04,6.5\n'
        self.assertEqual(us.observation(d, 'DGS2', csv), ['2026-12-30', '4.5'])
        stamps = [int(datetime(2026, 12, n, 10, tzinfo=us.NY).timestamp()) for n in (30,31)]
        row = dict(meta=dict(symbol='^GSPC', currency='USD', priceHint=2), timestamp=stamps,
                   indicators=dict(quote=[dict(close=[4900,5100])]))
        doc = dict(chart=dict(error=None, result=[row]))
        self.assertEqual(us.observation(d, 'SPX', doc), ['2026-12-31', '5100.00'])
        with self.assertRaises(ValueError):
            us.observation(date(2026, 12, 29), 'SPX', doc)
