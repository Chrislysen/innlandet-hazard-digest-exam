"""Reproduce handoff findings C, D, E on the current code; print JSON evidence."""
import json
import math
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT / "src"))
from hazard import config, draft, evaluate, normalize, validate  # noqa: E402

out = {}

# E: lexical gaps in contract v2 (Hamar flood, 29-30 Oct 2026)
it = normalize.Item("3403-flood", "3403", "Hamar", "flood", 3,
                    [{"date": "2026-10-29", "level": 2}, {"date": "2026-10-30", "level": 3}],
                    ["Oransje nivå: betydelig fare for flom."])
sentences = [("text_en", "Hamar: NVE has a flood warning for 29/10/2026."),
             ("text_nb", "Hamar: NVE har et flomvarsel for 29.10.2026."),
             ("text_en", "Hamar: NVE has a flood warning at level three."),
             ("text_nb", "Hamar: NVE har et flomvarsel på nivå tre."),
             ("text_nb", "Hamar: NVE har et flomvarsel for neste dag."),
             ("text_en", "Hamar: NVE has a flood warning at oransje level."),
             ("text_nb", "Hamar: NVE har et flomvarsel på orange nivå.")]
res = []
for field, text in sentences:
    d = draft.draft_template([it])
    d["entries"][0][field] = text
    r = validate.validate([it], d)
    res.append({"field": field, "text": text, "accepted": r.ok, "problems": r.problems})
out["E_contract_v2_gaps"] = res

# C: rendered-facts parser accepts wrong colour words and ignores the heading maximum
items = [{"id": "3403-flood", "municipality_name": "Hamar", "hazard": "flood"}]
digest = ("## Hamar — flood (highest level 4)\n"
          "**Facts from source data:** flom / flood · per dag / by day: 2026-10-29 rød/red (2) · 2026-10-30 banana/apple (3)\n")
out["C_rendered_pairs"] = sorted(map(list, evaluate.rendered_pairs(digest, items)))

# D: cost accounting with mocked CLI results
class FakeProc:
    def __init__(self, cost):
        env = {"type": "result", "is_error": False, "structured_output": {"entries": []}}
        if cost != "missing":
            env["total_cost_usd"] = cost
        self.stdout, self.stderr, self.returncode = json.dumps(env), "", 0

def run_with(costs, n_items=30, budget=0.20):
    grants, it_costs = [], iter(costs)
    its = [normalize.Item(f"{k}-flood", str(k), f"M{k}", "flood", 2, [{"date": "2026-10-29", "level": 2}], [])
           for k in range(n_items)]
    def fake_run(cmd, **kw):
        grants.append(float(cmd[cmd.index("--max-budget-usd") + 1]))
        return FakeProc(next(it_costs))
    with mock.patch.object(draft.subprocess, "run", fake_run):
        try:
            d = draft.draft_claude(its, None, budget)
            return {"grants": grants, "reported_cost": d["cost_usd"], "ok": True}
        except Exception as e:
            return {"grants": grants, "error": str(e)[:200], "cost": getattr(e, "cost_usd", None)}

out["D_missing_cost"] = run_with(["missing", "missing"])
out["D_negative_cost"] = run_with([-0.10, 0.0])
out["D_nan_cost"] = run_with([float("nan"), 0.0])
out["D_overrun_single"] = run_with([0.31], n_items=1, budget=0.25)
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
