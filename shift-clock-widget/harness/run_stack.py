#!/usr/bin/env python3
"""Backend stack for the browser harness. Never touches a real Staffbase instance.

  python3 run_stack.py sim    # the backend's in-memory simulation
  python3 run_stack.py live   # the real backend code path (PATCH, read-back, retries) against the mock Groups API

Serves on 127.0.0.1:8793 and allows the harness origin (127.0.0.1/localhost :8800).
"""
import sys, tempfile, threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
import os  # noqa: E402
_env = os.environ.get("SHIFT_CLOCK_BACKEND")
BACKEND = Path(_env) if _env else next(c for c in (HERE.parent.parent / "shift-clock-backend", HERE.parent.parent / "clock-widget") if c.is_dir())
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "tests"))
import server  # noqa: E402
from mock_staffbase import MockStaffbase  # noqa: E402

mode = sys.argv[1] if len(sys.argv) > 1 else "sim"
tmp = Path(tempfile.mkdtemp())
cfg = server.Config(
    mode=mode, allowed_users={"u1": "Test User"}, default_user="u1", state_file=tmp / "state.json",
    allowed_origins={"http://localhost:8800", "http://127.0.0.1:8800"},
    sim_latency=0.5, verify_interval=0.2, verify_timeout=6, min_interval=0.0,
    swap_reply_seconds=float(os.environ.get("SWAP_REPLY_SECONDS", "6")),   # short, so a swap answers while you watch
)
if mode == "live":
    sb = MockStaffbase(users=("u1",), delay=0.8).start()          # Staffbase shows a change ~0.8 s late
    cfg.api_base, cfg.token, cfg.group_id = sb.api_base, "mock-token", "g1"
httpd, app = server.make_server(cfg, host="127.0.0.1", port=8793)
print(f"harness backend: mode={mode} http://127.0.0.1:8793  (user u1, group {cfg.group_name})", flush=True)
httpd.serve_forever()
