#!/usr/bin/env python3
"""Local label review page for the frozen termination corpus.

  review_labels.py                 # development split, http://127.0.0.1:8765
  review_labels.py --split reserved

Shows each question with its draft label, expected answer and gold evidence highlighted in the
contract, beside the latest model answers for the current prompt version. Decisions are appended
to eval/termination/adjudications.jsonl (no contract text). Binds to 127.0.0.1 only; contract text
is served from the local CUAD download and never written to disk.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from clausetrace.corpus import load_corpus
from clausetrace.harness import review
from clausetrace.harness.runner import RUNS_DIR

PAGE = ROOT / "backend/clausetrace/harness/review_page.html"
DECISIONS = ROOT / "eval/termination/adjudications.jsonl"
MAX_BODY = 64_000


def make_handler(manifest, cases, texts, runs, split, decisions_path, port):
    cases_by_id = {c["id"]: c for c in cases}
    origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    def answer_keys():
        state = review.build_state(manifest, cases, runs, decisions_path, split)
        return state, {c["id"]: {a["request_key"]: a["run_id"] for a in c["answers"]} for c in state["cases"]}

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, body, kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/":
                return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if self.path == "/api/state":
                return self._send(200, answer_keys()[0])
            if self.path.startswith("/api/documents/"):
                doc_id = self.path.rsplit("/", 1)[1]
                allowed = {d for c in cases_by_id.values() for d in c["document_ids"]}
                if doc_id in allowed and doc_id in texts:
                    return self._send(200, {"id": doc_id, "text": texts[doc_id]})
            self._send(404, {"error": "Not found."})

        def do_POST(self):
            if self.path != "/api/decisions":
                return self._send(404, {"error": "Not found."})
            # Only this page may write: a cross-site form post cannot set this origin or JSON type.
            if self.headers.get("Origin") not in origins or \
                    not self.headers.get("Content-Type", "").startswith("application/json"):
                return self._send(403, {"error": "Forbidden."})
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= MAX_BODY:
                return self._send(413, {"error": "Body too large."})
            try:
                payload = json.loads(self.rfile.read(length))
                _, keys = answer_keys()
                record = review.validate_decision(payload, cases_by_id, keys)
            except (ValueError, json.JSONDecodeError) as exc:
                return self._send(400, {"error": str(exc)})
            review.append_decision(decisions_path, record)
            self._send(200, record)

        def log_message(self, fmt, *args):
            if not self.path.startswith("/api/documents/"):
                sys.stderr.write("%s\n" % (fmt % args))

    return Handler


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--split", choices=["dev", "reserved"], default="dev")
    p.add_argument("--port", type=int, default=8765)
    args = p.parse_args()
    manifest, cases, texts = load_corpus()
    # Reserved labels are reviewed blind: model answers there would bias the labels they are scored on.
    runs = review.latest_runs(RUNS_DIR, args.split) if args.split == "dev" else []
    server = ThreadingHTTPServer(("127.0.0.1", args.port),
                                 make_handler(manifest, cases, texts, runs, args.split, DECISIONS, args.port))
    print(f"Reviewing {args.split} split with {len(runs)} model run(s): "
          f"{', '.join(r['model'] for r in runs) or 'none'}")
    print(f"Open http://127.0.0.1:{args.port}  (decisions -> {DECISIONS.relative_to(ROOT)}; Ctrl-C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
