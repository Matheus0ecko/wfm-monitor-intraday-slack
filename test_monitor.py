import unittest
from unittest import mock

from monitor import IntervalStatus, agents_required, build_message, financial_impact, send_to_slack


def status(forecast, actual, scheduled, sl):
    return IntervalStatus("19:00", forecast, actual, scheduled, agents_required(actual), sl)


class MonitorTest(unittest.TestCase):
    def test_spike_with_low_sl_alerts(self):
        self.assertTrue(status(100, 140, 17, 0.40).alert)

    def test_small_deviation_does_not_alert(self):
        self.assertFalse(status(100, 105, 17, 0.70).alert)

    def test_drop_with_idle_agents_alerts(self):
        s = status(100, 60, 20, 0.99)
        self.assertLess(s.gap, -2)
        self.assertTrue(s.alert)

    def test_financial_impact(self):
        s = status(100, 60, 20, 0.99)
        impact = financial_impact([s])
        self.assertAlmostEqual(impact["horas_ociosas"], -s.gap * 0.5)

    def test_message_lists_only_alerts(self):
        msg = build_message([status(100, 140, 17, 0.40), status(100, 101, 17, 0.85)])
        self.assertIn("1 intervalo(s)", msg["text"])

    def test_dry_run_without_webhook(self):
        with mock.patch.dict("os.environ", {}, clear=True), mock.patch("builtins.print") as p:
            send_to_slack({"text": "oi"})
        p.assert_called()


if __name__ == "__main__":
    unittest.main()
