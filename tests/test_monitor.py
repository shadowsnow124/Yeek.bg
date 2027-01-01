import ctypes
import time
import unittest
from unittest import mock

from yeek import monitor
from yeek.monitor import Monitor


class Readings(unittest.TestCase):
    def test_numbers_make_sense(self):
        answer = Monitor().read()
        self.assertTrue(0 <= answer["cpu"] <= 100)
        self.assertTrue(0 < answer["ram"]["used"] < answer["ram"]["total"])
        if answer["gpu"]:
            self.assertTrue(0 <= answer["gpu"]["load"] <= 100)
            self.assertTrue(0 <= answer["gpu"]["used"] <= answer["gpu"]["total"])

    def test_processor_load_is_measured_since_the_last_reading(self):
        with mock.patch.object(monitor, "_cpu_times", side_effect=[(1000, 2000), (1030, 2040)]), \
                mock.patch.object(Monitor, "_gpu", return_value=None):
            self.assertEqual(Monitor().read()["cpu"], 25)  # 30 of 40 were idle

    def test_an_old_reading_is_not_averaged_in(self):
        with mock.patch.object(monitor, "_cpu_times", side_effect=[(0, 0), (9000, 9000), (9005, 9020)]), \
                mock.patch.object(Monitor, "_gpu", return_value=None):
            test = Monitor()
            test._cpu_when -= 60
            self.assertEqual(test.read()["cpu"], 75)  # only the last 20 count: 5 idle

    def test_finds_the_card_the_models_use(self):
        nvml = mock.Mock()
        nvml.nvmlInit_v2.return_value = nvml.nvmlDeviceGetHandleByPciBusId_v2.return_value = 0
        nvml.nvmlDeviceGetUtilizationRates.return_value = nvml.nvmlDeviceGetMemoryInfo.return_value = 0
        with mock.patch.object(ctypes, "WinDLL", return_value=nvml):
            self.assertIsNotNone(Monitor("00000000:01:00.0")._gpu())
        self.assertEqual(nvml.nvmlDeviceGetHandleByPciBusId_v2.call_args[0][0], b"00000000:01:00.0")
        nvml.nvmlDeviceGetHandleByIndex_v2.assert_not_called()

    def test_two_pages_share_one_reading(self):
        test = Monitor()
        with mock.patch.object(test, "_measure", side_effect=[{"n": 1}, {"n": 2}]):
            self.assertEqual([test.read()["n"], test.read()["n"]], [1, 1])
            test._when = time.monotonic() - 1
            self.assertEqual(test.read()["n"], 2)

    def test_without_an_nvidia_card(self):
        with mock.patch.object(ctypes, "WinDLL", side_effect=OSError) as load:
            test = Monitor()
            self.assertIsNone(test._gpu())
            self.assertIsNone(test._gpu())
        load.assert_called_once()  # not looked for again every second


if __name__ == "__main__":
    unittest.main()
