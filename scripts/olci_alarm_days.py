"""Per plant and year: yellow+ / orange+ / grey days with leave-out percentiles, for each mode given.
Usage: DBW_DB=<db> python scripts/olci_alarm_days.py n20_else_dineof,olci 2021 2026"""
import sys
from collections import Counter
from datetime import date
from dbw import registry, store
from dbw.assess import Assessor
from dbw.score import Level

modes = sys.argv[1].split(",")
y0, y1 = int(sys.argv[2]), int(sys.argv[3])
boxes = registry.load()
plants = [b.id for b in boxes if b.kind == "plant"]
conn = store.connect()
res = {}
for m in modes:
    a = Assessor(conn, boxes, mode=m, leave_out=True)
    for p in plants:
        for y in range(y0, y1 + 1):
            end = min(date(y, 12, 31), date(2026, 12, 6))
            c = Counter(sc.level for sc in a.assess_range(p, date(y, 1, 1), end).values())
            res[(m, p, y)] = (sum(v for k, v in c.items() if k >= Level.YELLOW), sum(v for k, v in c.items() if k >= Level.ORANGE), c[Level.GREY], sum(c.values()))
print("plant            year  " + "  ".join(f"{m[:18]:>26}" for m in modes))
print("                       " + "  ".join(f"{'Y+  O+  grey/days':>26}" for m in modes))
for p in plants:
    for y in range(y0, y1 + 1):
        print(f"{p:16} {y}  " + "  ".join(f"{'%3d %3d %4d/%3d' % res[(m, p, y)]:>26}" for m in modes))
