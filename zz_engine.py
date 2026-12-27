"""Install one engine with the usual servers blocked, then run the installer's own import check."""
import sys, time
sys.path.insert(0, "backend")
from services import sidecar_install as si
engine, family = sys.argv[1], sys.argv[2]
si._host_family = lambda: family  # the runner has no GPU
spec = si.SPECS[engine]
job = si._new_job(engine)
t = time.time()
step = ""
try:
    si.managed_checkout(spec).mkdir(parents=True, exist_ok=True)
    for step, fn in (("source", si._step_fetch_source), ("venv", si._step_create_venv), ("deps", si._step_install_deps)):
        fn(spec, job)
    step = "import"
    si._probe_venv_import(spec, si.managed_checkout(spec))
    print("PROOF", engine, "import OK", f"{time.time()-t:.0f}s")
except Exception as e:
    print("PROOF", engine, "FAILED at", step, type(e).__name__, str(e)[:1200].replace("\n", " | "), f"{time.time()-t:.0f}s")
    for line in list(job.get("log") or [])[-45:]: print("PROOF raw", str(line)[:260])
for line in list(job.get("log") or []):
    if "mirrors.al" in str(line) or "could not provide" in str(line) or "gh-proxy" in str(line): print("PROOF log", str(line)[:200])
