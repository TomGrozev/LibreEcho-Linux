#!/usr/bin/env python3
"""Contract: the Radar-Puffin TLV320AIC32x4 reset line is active low.

Linux 6.1 read reset-gpios through the legacy GPIO number API, which ignored
the flags cell.  From 6.18 the upstream driver requests the line with
GPIOD_OUT_HIGH (reset asserted) and releases it with a logical 0, which only
drives the pin high when the line is flagged GPIO_ACTIVE_LOW.  An active-high
flag holds the codec in reset and the speaker path never probes.
"""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
DTS = ROOT / "arch/arm/boot/dts/mediatek/libreecho-radar-puffin.dts"
DRIVER = ROOT / "sound/soc/codecs/tlv320aic32x4.c"
RESET_PIN = 0x33
ACTIVE_LOW = ("0x01", "1", "GPIO_ACTIVE_LOW")


def codec_node(text: str) -> str:
    start = text.index("tlv320aic32x4@18 {")
    depth = 0
    for i in range(text.index("{", start), len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[start:i + 1]
    raise AssertionError("unterminated tlv320aic32x4@18 node")


def pio_refs(text: str):
    """Yield (property, pin, flags) for every <&pio pin flags> reference."""
    for m in re.finditer(r"([\w,-]+)\s*=\s*<&pio\s+(\w+)\s+(\w+)>", text):
        yield m.group(1), int(m.group(2), 0), m.group(3)


class ResetPolarity(unittest.TestCase):
    def setUp(self):
        self.dts = DTS.read_text()

    def test_codec_reset_is_active_low(self):
        refs = [r for r in pio_refs(codec_node(self.dts))
                if r[0] == "reset-gpios"]
        self.assertEqual(len(refs), 1, refs)
        _, pin, flags = refs[0]
        self.assertEqual(pin, RESET_PIN)
        self.assertIn(flags, ACTIVE_LOW,
                      "aic32x4 reset-gpios must be GPIO_ACTIVE_LOW")

    def test_reset_pin_has_no_other_consumer(self):
        users = [r for r in pio_refs(self.dts) if r[1] == RESET_PIN]
        self.assertEqual([u[0] for u in users], ["reset-gpios"], users)

    def test_driver_assumes_active_low(self):
        src = DRIVER.read_text()
        self.assertRegex(
            src, r'devm_gpiod_get_optional\([^;]*"reset",\s*GPIOD_OUT_HIGH\)')
        self.assertIn("gpiod_set_value_cansleep(aic32x4->rstn_gpio, 0)", src)


if __name__ == "__main__":
    sys.exit(0 if unittest.main(exit=False).result.wasSuccessful() else 1)
