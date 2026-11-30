import time
from adaption import Adaption

c = Adaption()
while True:
    r = c.autoscientist.get("9b8caeb0-44b1-4857-997a-6101568001de")
    d = c.datasets.get_status("a5f0127d-2d1e-47ba-a92e-5ff86b0f4957")
    p = d.progress
    ts = time.strftime("%H:%M:%S")
    print(f"[{ts}] v1: {r.status} ({r.iterations_completed}/{r.max_iterations}, WR={r.best_win_rate}) | batch4: {d.status} ({p.processed_rows if p else 0}/{p.total_rows if p else 40500})")
    if r.status != "running" and d.status != "running":
        break
    time.sleep(60)