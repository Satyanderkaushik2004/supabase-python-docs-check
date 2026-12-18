"""Runs the Postgres Changes example from Supabase's Realtime guide, unchanged,
with the real async client. `subscribe()` is a coroutine; the example never
awaits it, so the channel never joins and no database change is ever delivered.
The client's network join is replaced by a recorder, nothing else is changed."""
import asyncio, gc, warnings
from supabase import acreate_client
from realtime._async.channel import AsyncRealtimeChannel

KEY = "eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.fake"
joins = []
_orig = AsyncRealtimeChannel.subscribe
async def recording_subscribe(self, *a, **k):
    joins.append(self.topic)          # reached only if the coroutine actually runs
AsyncRealtimeChannel.subscribe = recording_subscribe

async def main():
    supabase = await acreate_client("http://127.0.0.1:9", KEY)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        # ---- docs code: guides/realtime/postgres-changes.mdx ----
        changes = supabase.channel('schema-db-changes').on_postgres_changes(
          "*",
          schema="public",
          callback=lambda payload: print(payload)
        ).subscribe()
        # ----------------------------------------------------------
        await asyncio.sleep(0.2); del changes; gc.collect()
    print("docs version : channel joined ->", bool(joins), "|", [str(x.message) for x in w][:1])
    joins.clear()
    await supabase.channel('schema-db-changes').on_postgres_changes(
        "*", schema="public", callback=lambda p: print(p)).subscribe()
    print("with await   : channel joined ->", bool(joins))

asyncio.run(main())
