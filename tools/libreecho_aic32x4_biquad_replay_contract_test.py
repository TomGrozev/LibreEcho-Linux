#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Source contract tests for the Lidar DAC biquad replay gate."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
CODEC = ROOT / "sound/soc/codecs/tlv320aic32x4.c"
DTS = ROOT / "arch/arm64/boot/dts/mediatek/libreecho-lidar-audio.dtsi"
BINDING = ROOT / "Documentation/devicetree/bindings/sound/ti,tlv320aic32x4.yaml"

PROPERTY = "libreecho,dac-biquad-replay"


def body_of(source: str, signature: str, end: str) -> str:
    start = source.index(signature)
    stop = source.index(end, start)
    return source[start:stop]


class Aic32x4BiquadReplayContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.codec = CODEC.read_text()

    def test_replay_is_parsed_next_to_mono_left(self) -> None:
        """Radar writes the biquad RAM itself; only Lidar sets the property."""
        parse_dt = body_of(self.codec, "static int aic32x4_parse_dt(",
                           "\n}\n")
        self.assertIn('of_property_read_bool(np, "libreecho,mono-left")',
                      parse_dt)
        self.assertIn(f'of_property_read_bool(np, "{PROPERTY}")', parse_dt)
        self.assertRegex(parse_dt,
                         r"(?m)^\s*aic32x4->dac_biquad_replay\s*=\s*$")

    def test_dac_power_up_without_the_property_writes_no_biquads(self) -> None:
        """The replay reset radar_puffin's crossover on every DAC power-up."""
        event = body_of(self.codec, "static int aic32x4_dac_event(", "\n}\n")
        write = event.index("aic32x4_write_biquads(component);")
        guard = event[:write]
        self.assertIn("SND_SOC_DAPM_PRE_PMU", guard)
        self.assertIn("aic32x4->dac_biquad_replay", guard,
                      "the PRE_PMU replay is not gated by the property")

    def test_lidar_controls_only_register_with_the_property(self) -> None:
        """The Lidar ABI must not ship in radar and biscuit kernels."""
        lidar = body_of(
            self.codec,
            "static const struct snd_kcontrol_new aic32x4_lidar_snd_controls[]",
            "};")
        self.assertIn('"DAC Biquad Coefficients"', lidar)
        self.assertIn('"DAC Mono Mix Switch"', lidar)

        base = body_of(self.codec,
                       "static const struct snd_kcontrol_new aic32x4_snd_controls[]",
                       "};")
        self.assertNotIn('"DAC Biquad Coefficients"', base)
        self.assertNotIn('"DAC Mono Mix Switch"', base)

        probe = body_of(self.codec, "static int aic32x4_component_probe(",
                        "\n}\n")
        gate = body_of(probe, "if (aic32x4->dac_biquad_replay) {",
                       "\n\t}")
        self.assertIn("snd_soc_add_component_controls", gate)
        self.assertIn("aic32x4_lidar_snd_controls", gate)

    def test_binding_documents_the_property(self) -> None:
        binding = BINDING.read_text()
        self.assertIn(f"  {PROPERTY}:", binding)
        self.assertRegex(binding, rf"{PROPERTY}:[\s\S]*?type: boolean")

    def test_lidar_dac_node_sets_the_property(self) -> None:
        dts = DTS.read_text()
        dac = body_of(dts, "dac: audio-codec@18 {", "\n\t};")
        self.assertIn(f"{PROPERTY};", dac)


if __name__ == "__main__":
    unittest.main()
