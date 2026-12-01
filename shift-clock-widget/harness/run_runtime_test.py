#!/usr/bin/env python3
"""Throwaway SIMULATED backend + bundle host for loading the widget into a real Staffbase page.

  python3 run_runtime_test.py <staffbase-origin> [port]

Holds NO Staffbase credentials and never calls Staffbase (mode=sim), so clocking in/out here changes nothing in any
group. It serves the built bundle at /bundle.js and the widget API for exactly one browser origin. Because it is
simulated and powerless, it accepts whichever user id the widget sends, so the test can use the real signed-in identity.
"""
import sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = next(c for c in (HERE.parent.parent / "shift-clock-backend", HERE.parent.parent / "clock-widget") if c.is_dir())
sys.path.insert(0, str(BACKEND))
import server  # noqa: E402

origin = sys.argv[1].rstrip("/")
port = int(sys.argv[2]) if len(sys.argv) > 2 else 8794
bundle = HERE.parent / "dist" / "farazhussain.shift-clock-widget.js"

cfg = server.Config(mode="sim", allowed_users={"placeholder": "Runtime test"}, default_user="placeholder", allowed_origins={origin},
                    state_file=Path(tempfile.mkdtemp()) / "state.json", sim_latency=0.6, verify_interval=0.2, min_interval=0.0)
app = server.ClockApp(cfg)
app.resolve_user = lambda uid: uid or "placeholder"        # sim only: no credentials, no consequences
Base = server.make_handler(app)


class Handler(Base):
    def do_GET(self):
        if self.path.split("?")[0] == "/bundle.js":
            self._send(200, ctype="application/javascript; charset=utf-8", raw=bundle.read_bytes())
        else:
            super().do_GET()


httpd = server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
httpd.daemon_threads = True
print(f"runtime-test backend (SIMULATED, no Staffbase access) on 127.0.0.1:{port}; one origin: {origin}", flush=True)
httpd.serve_forever()
