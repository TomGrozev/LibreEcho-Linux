#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Source contract tests for the Lidar board DTS dead-node removals."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
DTS = ROOT / "arch/arm64/boot/dts/mediatek/libreecho-lidar.dts"
WDT_BINDING = (ROOT / "Documentation/devicetree/bindings/watchdog/"
               "mediatek,mtk-wdt.yaml")


class LidarDtsNodeContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dts = DTS.read_text()

    def test_duplicate_bl31_carve_out_is_not_reintroduced(self) -> None:
        """The board re-added a secmon window mt8516.dtsi already reserves."""
        self.assertNotIn("atf@43000000", self.dts)
        self.assertNotIn("/delete-node/ secmon@43000000", self.dts)

    def test_unused_core_regulator_is_not_reintroduced(self) -> None:
        """A fixed regulator with no consumer came back into the board file."""
        self.assertNotIn("regulator-core", self.dts)

    def test_pwrap_compatible_override_is_not_reintroduced(self) -> None:
        """No driver or binding matches mediatek,mt8167-pwrap."""
        self.assertNotIn("mediatek,mt8167-pwrap", self.dts)

    def test_watchdog_binding_documents_the_toprgu_syscon_child(self) -> None:
        """The board's TOPRGU is a syscon with a reboot-mode child."""
        binding = WDT_BINDING.read_text()
        self.assertIn("const: syscon", binding)
        self.assertIn("const: simple-mfd", binding)
        self.assertIn(
            "$ref: /schemas/power/reset/syscon-reboot-mode.yaml#", binding)
        self.assertIn("unevaluatedProperties: false", binding)
        self.assertIn('"mediatek,mt8516-wdt", "mediatek,mt6589-wdt",',
                      self.dts)
        self.assertIn('"syscon", "simple-mfd"', self.dts)


if __name__ == "__main__":
    unittest.main()
