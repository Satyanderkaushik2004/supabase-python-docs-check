"""Assemble the Python tabs of the Getting started, Presence and Broadcast guides into one
script each, the way a reader would, and run them against a local server that speaks the
auth and Realtime protocols. Private channels only accept a signed-in user's token.
Only the project URL and key are replaced, so a missing import or sign-in fails."""
import asyncio
import base64
import json
import re
import sys
import tempfile
import textwrap
import time
from pathlib import Path
from aiohttp import web, WSMsgType

b = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
jwt = lambda role: f"{b({'alg':'HS256','typ':'JWT'})}.{b({'role':role,'sub':'u1','exp':int(time.time())+3600})}.c2ln"
ANON, USER = jwt("anon"), jwt("authenticated")
UID = "11111111-1111-1111-1111-111111111111"
events = []

async def token(req):
    events.append("sign_in")
    now = "2026-01-01T00:00:00Z"
    return web.json_response({"access_token": USER, "token_type": "bearer", "expires_in": 3600,
        "expires_at": int(time.time())+3600, "refresh_token": "r", "user": {"id": UID, "aud": "authenticated",
        "role": "authenticated", "email": "email@example.com", "app_metadata": {}, "user_metadata": {},
        "created_at": now, "updated_at": now, "identities": []}})

async def ws(req):
    w = web.WebSocketResponse(); await w.prepare(req)
    async for m in w:
        if m.type != WSMsgType.TEXT: continue
        d = json.loads(m.data); arr = isinstance(d, list)
        if arr: jr, ref, topic, ev, pl = d
        else: jr, ref, topic, ev, pl = d.get("join_ref"), d.get("ref"), d["topic"], d["event"], d["payload"]
        async def out(e, p, r=None):
            await w.send_str(json.dumps([jr, r, topic, e, p] if arr else
                {"event": e, "topic": topic, "payload": p, "ref": r, "join_ref": jr}))
        ok = {"status": "ok", "response": {"postgres_changes": []}}
        if ev == "phx_join":
            if pl["config"].get("private") and pl.get("access_token") != USER:
                events.append("join_refused")
                await out("phx_reply", {"status": "error", "response": {"reason": "Unauthorized"}}, ref)
            else:
                events.append("joined"); await out("phx_reply", ok, ref)
        elif ev == "broadcast":
            events.append("broadcast"); await out("broadcast", pl)
        elif ev == "presence":
            events.append("presence_" + pl.get("event", "?")); await out("phx_reply", ok, ref)
        else: await out("phx_reply", ok, ref)
    return w

def blocks(path):
    return [textwrap.dedent(x) for x in re.findall(r"^[ \t]*```python[^\n]*\n(.*?)^[ \t]*```", path.read_text(), re.S | re.M)]

async def main(root):
    app = web.Application(); app.router.add_post("/auth/v1/token", token)
    app.router.add_get("/realtime/v1/{x:.*}", ws)
    r = web.AppRunner(app); await r.setup(); s = web.TCPSite(r, "127.0.0.1", 0); await s.start()
    url = f"http://127.0.0.1:{s._server.sockets[0].getsockname()[1]}"
    failed = 0
    for page, want, need in (("getting_started", ("supabase.channel(", "message_handler"), {"sign_in", "joined", "broadcast"}),
                       ("presence", ("online_at",), {"joined", "presence_track"}),
                       ("broadcast", ("hello, world",), {"joined", "broadcast"})):
        bl = blocks(Path(root) / f"{page}.mdx")
        setup = next(x for x in bl if "create_client" in x)
        body = "\n".join(next(x for x in bl[1:] if k in x) for k in want)
        marker = "    # Add the examples below here\n"
        if marker in setup: src = setup.replace(marker, textwrap.indent(body, "    "))
        elif "create_supabase" in setup:
            src = setup + "\nasync def main():\n    supabase = await create_supabase()\n" + textwrap.indent(body, "    ") + "\n    await asyncio.sleep(9)\nasyncio.run(main())\n"
        elif "async def main" in setup: src = setup + "\n" + textwrap.indent(body, "    ")
        else: src = setup + "\n" + body
        src = src.replace("https://<project>.supabase.co", url)
        src = re.sub(r"<sb_publishable_[^>]*>", ANON, src)
        f = Path(tempfile.mkdtemp()) / "example.py"; f.write_text(src); events.clear()
        p = await asyncio.create_subprocess_exec(sys.executable, "-u", str(f), stdout=-1, stderr=-1)
        early = True
        try: await asyncio.wait_for(p.wait(), 4)
        except asyncio.TimeoutError: early = False; p.kill()
        o, e = await p.communicate(); missing = need - set(events)
        good = not early and not missing and not e.strip(); failed += not good
        print(f"[{'OK' if good else 'BROKEN'}] {page}.mdx  server saw {events}" + (f"  output: {o.decode().strip()}" if o.strip() else ""))
        if not good: print("   ", "exited early;" if early else "", (e.decode().strip().splitlines() or [""])[-1][:200])
    await r.cleanup(); print(f"\n{failed} of 3 pages are broken."); sys.exit(bool(failed))
asyncio.run(main(sys.argv[1]))
