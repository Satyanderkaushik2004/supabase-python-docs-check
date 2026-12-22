"""Run every Python block of Supabase's Realtime guides with the real async
client (as the guides intend). The socket join and sends are replaced by
recorders. Reports blocks that error, and blocks that create a channel but
never actually subscribe (an un-awaited coroutine)."""
import asyncio, datetime, gc, re, sys, textwrap, warnings
from pathlib import Path
import supabase as sp
from realtime import RealtimeSubscribeStates
from realtime._async.channel import AsyncRealtimeChannel as C
from realtime.types import ChannelStates

KEY = "eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.fake"
log = []
async def fake_subscribe(self, callback=None, *a, **k):
    log.append(("subscribe", self.topic))
    self.state = ChannelStates.JOINED
    if callback: callback(RealtimeSubscribeStates.SUBSCRIBED, None)
    return self
async def fake_send(self, *a, **k): log.append(("send", self.topic))
async def fake_unsub(self): log.append(("unsubscribe", self.topic))
async def fake_set_auth(self, token): log.append(("set_auth", token))
from realtime._async.client import AsyncRealtimeClient
AsyncRealtimeClient.set_auth = fake_set_auth
C.subscribe = fake_subscribe; C.send_broadcast = fake_send; C.send_presence = fake_send; C.unsubscribe = fake_unsub

async def run(code, name):
    client = await sp.acreate_client("http://127.0.0.1:9", KEY)
    async def fake_sign_in(credentials): log.append(("sign_in", credentials["email"]))
    client.auth.sign_in_with_password = fake_sign_in
    env = {"supabase": client, "asyncio": asyncio, "datetime": datetime,
           "RealtimeSubscribeStates": RealtimeSubscribeStates, "print": lambda *a, **k: None}
    if "datetime.now(" in code and "datetime.datetime" not in code:
        env["datetime"] = datetime.datetime
    env["channel"] = client.channel("test")
    env["room_one"] = client.channel("room_01")
    src = "async def _ex():\n" + textwrap.indent(code, "    ") + "\n    await asyncio.sleep(0.05)\n"
    exec(compile(src, name, "exec"), env)
    await asyncio.wait_for(env["_ex"](), 5)

def main(root):
    total = bad = 0
    for f in sorted(Path(root).glob("*.mdx")):
        t = f.read_text()
        for m in re.finditer(r"```python[^\n]*\n(.*?)```", t, re.S):
            code = textwrap.dedent(m.group(1)); line = t[:m.start()].count("\n") + 1
            if not re.search(r"\.(subscribe|track|untrack|send_broadcast\w*|unsubscribe)\(", code):
                continue
            code = re.sub(r"(?m)^.*create_client\(.*$", "", code)
            total += 1; log.clear()
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                try:
                    asyncio.run(run(code, f"{f.name}:{line}")); gc.collect(); err = ""
                except BaseException as e:
                    err = f"{type(e).__name__}: {(str(e).splitlines() or [''])[0]}"[:120]
            lost = sorted({str(x.message) for x in w if "never awaited" in str(x.message)})
            if err or lost:
                bad += 1
                print(f"[BROKEN] {f.name}:{line}  {err or ''} {('; '.join(lost))}")
    print(f"\n{bad} of {total} Realtime Python examples are broken.")

main(sys.argv[1])
