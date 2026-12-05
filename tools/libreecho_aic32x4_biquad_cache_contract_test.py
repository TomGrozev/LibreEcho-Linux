#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Source contract tests for the Lidar AIC32x4 cache and DSP page quirks."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
CODEC = ROOT / "sound/soc/codecs/tlv320aic32x4.c"
HEADER = ROOT / "sound/soc/codecs/tlv320aic32x4.h"
BUS_DRIVERS = (
    ROOT / "sound/soc/codecs/tlv320aic32x4-i2c.c",
    ROOT / "sound/soc/codecs/tlv320aic32x4-spi.c",
)
PROPERTY = "libreecho,lidar-codec-quirks"


def body_of(source: str, start_marker: str, end_marker: str) -> str:
    start = source.index(start_marker)
    return source[start:source.index(end_marker, start)]


class Aic32x4BiquadCacheContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.codec = CODEC.read_text()
        self.header = HEADER.read_text()

    def test_property_gates_the_cache_in_both_bus_drivers(self) -> None:
        """Without the property the codec must keep the upstream no-cache path."""
        self.assertRegex(
            self.codec,
            r"of_property_read_bool\([^;]*\n?[^;]*" + re.escape(PROPERTY))
        for driver in BUS_DRIVERS:
            source = driver.read_text()
            self.assertIn(PROPERTY, source,
                          f"{driver.name} does not look at the DT property")
            self.assertRegex(
                source,
                r"if\s*\(!of_property_read_bool\([\s\S]*?"
                r"cache_type\s*=\s*REGCACHE_NONE;",
                f"{driver.name} enables the cache without the property")

    def test_shared_config_keeps_the_cache_for_the_quirk(self) -> None:
        config = body_of(self.codec,
                         "const struct regmap_config aic32x4_regmap_config",
                         "EXPORT_SYMBOL(aic32x4_regmap_config)")
        self.assertIn("REGCACHE_MAPLE", config)

    def test_page_selector_stays_cacheable(self) -> None:
        """A volatile PSEL would defeat the page fix entirely."""
        callback = body_of(self.codec, "static bool aic32x4_volatile_reg",
                           "\n}")
        self.assertNotIn("AIC32X4_PSEL", callback)

    def test_self_clearing_registers_are_volatile(self) -> None:
        callback = body_of(self.codec, "static bool aic32x4_volatile_reg",
                           "\n}")
        for reg in ("AIC32X4_DINCTL", "AIC32X4_SCLKCTL",
                    "AIC32X4_REG(0, 46)", "AIC32X4_REG(0, 47)",
                    "AIC32X4_REG(1, 62)"):
            self.assertIn(reg, callback)

    def test_dsp_window_reaches_the_biquad_pages(self) -> None:
        match = re.search(
            r"#define\s+AIC32X4_MAX_DSP_REG\s+AIC32X4_REG\((\d+),\s*(\d+)\)",
            self.header)
        self.assertIsNotNone(match, "no AIC32X4_MAX_DSP_REG definition")
        page = int(match.group(1))
        self.assertGreaterEqual(page, 45,
                                "DSP window stops before the biquad pages")
        self.assertIn("AIC32X4_MAX_DSP_REG", self.codec)

    def test_powered_driver_wait_is_behind_the_property(self) -> None:
        """The flag of an unpowered headphone driver never sets."""
        mute = body_of(self.codec,
                       "static int aic32x4_apply_playback_mute",
                       "\nstatic int aic32x4_mute(")
        quirk = mute.index("lidar_codec_quirks")
        outpwr = mute.index("AIC32X4_OUTPWRCTL")
        self.assertLess(quirk, outpwr)
        self.assertIn("AIC32X4_OUTPWR_HPL", mute)
        self.assertIn("AIC32X4_OUTPWR_HPR", mute)


if __name__ == "__main__":
    unittest.main()
