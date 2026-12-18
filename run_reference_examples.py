"""Run every Python example in Supabase's Python API reference
(apps/docs/spec/supabase_py_v2.yml) against a local fake server and list the
ones that fail before any request reaches the server, i.e. failures caused by
the example code itself (wrong method, wrong argument, bad syntax), not by the
fake server's replies.

Usage: python3 run_reference_examples.py <path to supabase_py_v2.yml>
"""
import asyncio
import json
import re
import sys
import textwrap
import threading
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer

import yaml
import supabase as supabase_pkg

REQUESTS = []


class Handler(BaseHTTPRequestHandler):
    def _reply(self):
        n = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(n) if n else b""
        REQUESTS.append((self.command, self.path, body[:200]))
        payload = b"[]" if "/rest/v1/" in self.path else b"{}"
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = _reply

    def log_message(self, *a):
        pass


def point_client_at(code):
    """Replace the arguments of a top-level `create_client(...)` call
    (balanced parentheses) with the fake server's URL and key."""
    out, i = [], 0
    for m in re.finditer(r"(?<![.\w])create_client\(", code):
        if m.start() < i:
            continue
        depth, j = 1, m.end()
        while depth:
            depth += {"(": 1, ")": -1}.get(code[j], 0)
            j += 1
        out.append(code[i:m.start()] + "create_client(_URL, _KEY)")
        i = j
    return "".join(out) + code[i:]


def main(spec_path):
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}"
    key = "eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.fake"

    spec = yaml.safe_load(open(spec_path))
    out = []
    for fn in spec["functions"]:
        for ex in fn.get("examples") or []:
            m = re.search(r"```python\n(.*?)```", ex.get("code") or "", re.S)
            if not m:
                continue
            code = textwrap.dedent(m.group(1))
            code = point_client_at(code)
            is_async = "await " in code
            env = {"_URL": url, "_KEY": key, "asyncio": asyncio, "os": __import__("os")}
            REQUESTS.clear()
            try:
                if is_async:
                    body = textwrap.indent(code, "    ")
                    src = ("async def _example():\n"
                           "    supabase = await acreate_client(_URL, _KEY)\n" + body + "\n")
                    env["acreate_client"] = supabase_pkg.acreate_client
                    exec(compile(src, f"{fn['id']}:{ex.get('id')}", "exec"), env)
                    asyncio.run(asyncio.wait_for(env["_example"](), 5))
                else:
                    env["supabase"] = supabase_pkg.create_client(url, key)
                    exec(compile(code, f"{fn['id']}:{ex.get('id')}", "exec"), env)
                status, err = "ok", ""
            except BaseException as e:  # noqa: BLE001
                status = "error"
                err = f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}"[:200]
            out.append({"function": fn["id"], "example": ex.get("id"), "name": ex.get("name"),
                        "status": status, "error": err, "requests_sent": len(REQUESTS),
                        "code": code})
    json.dump(out, open("reference_results.json", "w"), indent=1)
    errs = [o for o in out if o["status"] == "error"]
    print(f"supabase-py {supabase_pkg.__version__}: {len(out)} examples, {len(errs)} raise")
    for o in errs:
        print(f"[{o['requests_sent']} req] {o['function']} / {o['example']}: {o['error']}")


if __name__ == "__main__":
    main(sys.argv[1])
