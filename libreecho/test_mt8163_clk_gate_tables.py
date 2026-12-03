#!/usr/bin/env python3
"""Contract: MT8163 clock-gate tables outlive init.

Linux 6.1's mtk_clk_register_gates() copied each gate's register offsets and
bit into the clock at registration, so the mtk_gate tables could live in
init memory.  From 6.18 struct mtk_clk_gate keeps a pointer to the table entry
(cg->gate) and reads it on every enable, disable and status call.  A table in
__initconst/__initdata is freed and poisoned by free_initmem() just before
/init runs, so the next gate operation oopses and the board resets.
"""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
CLK = ROOT / "drivers/clk/mediatek/clk-mt8163.c"
GATE = ROOT / "drivers/clk/mediatek/clk-gate.c"


class ClkGateTableTests(unittest.TestCase):
    def test_gate_core_keeps_a_pointer(self):
        source = GATE.read_text()
        self.assertIn("const struct mtk_gate *gate;", source)

    def test_no_gate_table_is_freed_at_init(self):
        source = CLK.read_text()
        tables = re.findall(r"^static (?:const )?struct mtk_gate (\w+)\[\]([^=]*)=", source, re.M)
        self.assertGreaterEqual(len(tables), 7, "expected the MT8163 gate tables")
        freed = [name for name, attrs in tables if "__init" in attrs]
        self.assertEqual(freed, [], f"gate tables in init memory: {freed}")


if __name__ == "__main__":
    sys.exit(unittest.main())
