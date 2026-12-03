#!/usr/bin/env python3
"""Contract: a boot that stalls resets, and leaves a log behind.

The bootloader starts the MT8163 RGU watchdog before Linux and the watchdog
core then feeds it from a kernel worker for as long as nothing in userspace
opens /dev/watchdog.  With no deadline, a boot that stalls with the kernel
still alive (a blocked probe, an init that never gets going) is fed forever:
the board never resets, the bootloader never counts the failed try and the
A/B fallback never happens.

WATCHDOG_OPEN_TIMEOUT stops that kernel feeding once the deadline passes
unless userspace (libreecho-init's watchdog feeder) has taken the watchdog
over.  The RGU's second stage then resets the board; ramoops already holds
the console log and the pmsg boot markers, which survive that warm reset.

The pretimeout uses the noop governor, which only logs the event.  On MT8163
the RGU interrupt also carries other request sources, so the panic governor
would turn any of those into a reboot.  Soft lockups panic (and reset), and
hung tasks are reported to the console log before the deadline expires.
"""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
DEFCONFIG = ROOT / "arch/arm/configs/mt8163_arm32_defconfig"
SOC_DTSI = ROOT / "arch/arm/boot/dts/mediatek/mt8163.dtsi"

# Long enough for kernel start, deferred probes and libreecho-init reaching
# its feeder on a cold first boot; short enough that a stuck boot falls back
# to the previous slot after three tries in roughly ten minutes.
OPEN_TIMEOUT_RANGE = range(120, 301)


def config_values() -> dict[str, str]:
    values = {}
    for line in DEFCONFIG.read_text().splitlines():
        match = re.fullmatch(r"(CONFIG_\w+)=(.*)", line)
        if match:
            values[match.group(1)] = match.group(2)
    return values


class BootWatchdogDeadlineTests(unittest.TestCase):
    def setUp(self):
        self.config = config_values()

    def test_open_deadline_is_set(self):
        value = self.config.get("CONFIG_WATCHDOG_OPEN_TIMEOUT")
        self.assertIsNotNone(value, "kernel would feed a boot-enabled watchdog forever")
        self.assertIn(int(value), OPEN_TIMEOUT_RANGE)

    def test_pretimeout_only_logs(self):
        for option in ("CONFIG_WATCHDOG_PRETIMEOUT_GOV",
                       "CONFIG_WATCHDOG_PRETIMEOUT_GOV_NOOP",
                       "CONFIG_WATCHDOG_PRETIMEOUT_DEFAULT_GOV_NOOP"):
            self.assertEqual(self.config.get(option), "y", option)
        self.assertIn("# CONFIG_WATCHDOG_PRETIMEOUT_GOV_PANIC is not set",
                      DEFCONFIG.read_text().splitlines())

    def test_lockups_panic_and_hung_tasks_report(self):
        self.assertEqual(self.config.get("CONFIG_SOFTLOCKUP_DETECTOR"), "y")
        self.assertEqual(self.config.get("CONFIG_BOOTPARAM_SOFTLOCKUP_PANIC"), "y")
        self.assertEqual(self.config.get("CONFIG_DETECT_HUNG_TASK"), "y")
        self.assertLess(int(self.config.get("CONFIG_DEFAULT_HUNG_TASK_TIMEOUT", "120")),
                        int(self.config["CONFIG_WATCHDOG_OPEN_TIMEOUT"]))

    def test_panic_resets_the_board(self):
        self.assertEqual(self.config.get("CONFIG_PANIC_ON_OOPS"), "y")
        self.assertGreater(int(self.config.get("CONFIG_PANIC_TIMEOUT", "0")), 0)

    def test_rgu_has_the_pretimeout_interrupt(self):
        source = SOC_DTSI.read_text()
        node = re.search(r"toprgu@10007000\s*\{(.*?)\};", source, re.S)
        self.assertIsNotNone(node)
        self.assertIn('"mediatek,mt8163-rgu"', node.group(1))
        self.assertIn("interrupts =", node.group(1))


if __name__ == "__main__":
    sys.exit(unittest.main())
