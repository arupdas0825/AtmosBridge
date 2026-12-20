import unittest
import pandas as pd
from scripts.train_model import prepare, split, metrics, ridge


class Forecast(unittest.TestCase):
    def test_alignment(self):
        dates = pd.date_range("2024-01-01", periods=150, freq="h")
        raw = pd.DataFrame(dict(year=dates.year, month=dates.month, day=dates.day,
                                hour=dates.hour, TEMP=20, base_pm25=range(len(dates))))
        frame = prepare(raw.drop(15))
        self.assertNotIn(dates[3], frame.index)
        self.assertTrue(((frame.target-frame.base_pm25)==12).all())
        a,b = split(frame)
        self.assertLess(a.index.max()+pd.Timedelta(hours=12), b.index.min())
        self.assertLess(metrics(b.target, ridge(a,b))["mae"], 2)
        self.assertEqual(metrics(b.target, b.base_pm25)["rmse"], 12)
        with self.assertRaises(ValueError):
            prepare(pd.concat([raw, raw]))
