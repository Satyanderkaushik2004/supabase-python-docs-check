"""Run each Python code block from Supabase guide pages that use the supabase
client against a local fake server; report blocks that fail before sending any
request. Usage: python3 run_guide_examples.py <docs content dir> <relative mdx>..."""
import asyncio, json, re, sys, textwrap
from pathlib import Path
import supabase as supabase_pkg
from run_reference_examples import Handler, REQUESTS, point_client_at
from http.server import HTTPServer
import threading

srv = HTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_port}"
KEY = "eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.fake"
root = Path(sys.argv[1]); out = []
for rel in sys.argv[2:]:
    text = (root / rel).read_text()
    for m in re.finditer(r"```python[^\n]*\n(.*?)```", text, re.S):
        code = textwrap.dedent(m.group(1)); line = text[:m.start()].count("\n") + 1
        if not re.search(r"create_client|supabase\.(table|storage|auth|functions|rpc|channel|from_|realtime|postgrest|schema)", code):
            continue
        code = point_client_at(code)
        env = {"_URL": URL, "_KEY": KEY, "os": __import__("os")}
        REQUESTS.clear()
        try:
            if "await " in code and not re.search(r"^async def|^\s*asyncio\.run", code, re.M):
                src = "async def _ex():\n    supabase = await acreate_client(_URL, _KEY)\n" + textwrap.indent(code, "    ")
                env["acreate_client"] = supabase_pkg.acreate_client
                exec(compile(src, f"{rel}:{line}", "exec"), env)
                asyncio.run(asyncio.wait_for(env["_ex"](), 5))
            else:
                env["supabase"] = supabase_pkg.create_client(URL, KEY)
                exec(compile(code, f"{rel}:{line}", "exec"), env)
            st, err = "ok", ""
        except BaseException as e:
            st, err = "error", f"{type(e).__name__}: {(str(e).splitlines() or [''])[0]}"[:180]
        out.append({"page": rel, "line": line, "status": st, "error": err, "requests_sent": len(REQUESTS), "code": code})
json.dump(out, open("guide_results.json", "w"), indent=1)
print(len(out), "blocks")
for o in out:
    if o["status"] == "error" and o["requests_sent"] == 0:
        print(f"{o['page']}:{o['line']}  {o['error']}")
