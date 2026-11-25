"""Serve the 3D viewer locally and save frames it posts in record mode (#record), for the hero video.

  python -m tools.capture_server --out results/video_frames     # then open http://localhost:8770/#record
  ffmpeg -framerate 30 -i results/video_frames/%05d.png -c:v libx264 -pix_fmt yuv420p -crf 18 results/hero.mp4

Local use only: binds to 127.0.0.1 and writes only numbered PNG files into --out.
"""
from __future__ import annotations

import argparse
import re
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Handler(SimpleHTTPRequestHandler):
    out: Path = ROOT / "results" / "video_frames"

    def do_POST(self):
        m = re.fullmatch(r"/frame/(\d{1,5})", self.path)
        if not m:
            self.send_error(404)
            return
        n = int(self.headers.get("Content-Length", 0))
        data = self.rfile.read(n)
        if not data.startswith(b"\x89PNG"):
            self.send_error(400, "PNG expected")
            return
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / f"{int(m.group(1)):05d}.png").write_bytes(data)
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):  # quiet
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "video_frames")
    ap.add_argument("--port", type=int, default=8770)
    a = ap.parse_args(argv)
    Handler.out = a.out.resolve()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), partial(Handler, directory=str(ROOT / "docs" / "viewer")))
    print(f"serving docs/viewer on http://127.0.0.1:{a.port}/  frames -> {Handler.out}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
