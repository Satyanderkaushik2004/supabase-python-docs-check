"""Run the Python snippets from Supabase's Vector Buckets docs, unchanged,
against a local fake Storage server, and report which ones break.

Usage: python3 run_vector_guides.py <path to apps/docs/content/guides/storage/vector>
"""
import json
import re
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import types

import supabase as supabase_pkg

# Stand-in for the OpenAI SDK so the snippets need no API key or network.
_fake_openai = types.ModuleType("openai")


class _Obj(types.SimpleNamespace):
    pass


class OpenAI:
    def __init__(self, *a, **k):
        self.embeddings = _Obj(create=lambda model, input: _Obj(
            data=[_Obj(embedding=[0.1, 0.2, 0.3]) for _ in (input if isinstance(input, list) else [input])]))
        self.chat = _Obj(completions=_Obj(create=lambda **k: _Obj(
            choices=[_Obj(message=_Obj(content="answer"))])))


_fake_openai.OpenAI = OpenAI
sys.modules["openai"] = _fake_openai

FAKE_RESPONSES = {
    "CreateVectorBucket": {},
    "CreateIndex": {},
    "DeleteIndex": {},
    "PutVectors": {},
    "DeleteVectors": {},
    "ListIndexes": {"indexes": [{"indexName": "documents-openai"}]},
    "GetIndex": {"index": {"indexName": "documents-openai", "vectorBucketName": "embeddings",
                           "dataType": "float32", "dimension": 1536, "distanceMetric": "cosine"}},
    "QueryVectors": {"vectors": [{"key": "doc-1", "distance": 0.12, "metadata": {"title": "Doc 1"}}]},
    "GetVectors": {"vectors": [{"key": "doc-1", "metadata": {"title": "Doc 1"}}]},
    "ListVectors": {"vectors": [{"key": "doc-1", "metadata": {"title": "Doc 1"}}], "nextToken": None},
}
CALLS = []


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        op = self.path.rstrip("/").split("/")[-1]
        body = self.rfile.read(int(self.headers.get("content-length", 0)) or 0)
        CALLS.append((op, json.loads(body or b"{}")))
        payload = json.dumps(FAKE_RESPONSES.get(op, {})).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *a):
        pass


def main(docs_dir: str) -> None:
    Path("embeddings.jsonl").write_text('{"key": "a", "embedding": [0.1, 0.2]}\n')
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    # a syntactically valid (fake) JWT so the client accepts the key
    key = "eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.fake"
    client = supabase_pkg.create_client(url, key)

    print(f"supabase-py {supabase_pkg.__version__}\n")
    results = []
    for page in ["creating-vector-buckets", "storing-vectors", "querying-vectors", "working-with-indexes"]:
        text = (Path(docs_dir) / f"{page}.mdx").read_text()
        env = {"_URL": url, "_KEY": key, "supabase": client,
               "query_vector": [0.1, 0.2, 0.3], "os": __import__("os"),
               "vectors": [__import__("storage3.types", fromlist=["x"]).VectorObject(key="k", data={"float32": [0.1]})],
               "bucket": client.storage.vectors().from_("embeddings"),
               "index": client.storage.vectors().from_("embeddings").index("documents-openai")}
        for n, m in enumerate(re.finditer(r"```python\n(.*?)```", text, re.S), 1):
            line = text[: m.start()].count("\n") + 1
            code = m.group(1)
            # Only change: point the client at the local fake server.
            code = re.sub(r"create_client\([^)]*\)", "create_client(_URL, _KEY)", code)
            # placeholder in the docs, not a bug: fill it with a real list
            code = code.replace("[...embedding...]", "[0.1, 0.2, 0.3]")
            env["index"] = client.storage.vectors().from_("embeddings").index("documents-openai")
            CALLS.clear()
            try:
                compiled = compile(code, f"{page}.mdx:{line}", "exec")
                exec(compiled, env)
                status, detail = "OK", ""
                if any(op == "PutVectors" for op, _ in CALLS) is False and "index.put(" in code:
                    status, detail = "BROKEN", "put() never reached the server (error swallowed by the snippet)"
            except Exception as e:  # noqa: BLE001
                status = "BROKEN"
                detail = f"{type(e).__name__}: {e}".splitlines()[0][:150]
            results.append((page, line, status, detail))
            print(f"[{status:6}] {page}.mdx line {line}  {detail}")
    broken = sum(r[2] == "BROKEN" for r in results)
    print(f"\n{broken} of {len(results)} Python snippets fail.")
    Path("results.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main(sys.argv[1])
