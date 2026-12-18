"""Shows that the Presence guide's on_subscribe callback never tracks the user:
it calls the async `track()` without awaiting it, so the presence message is
never sent. Uses the real AsyncRealtimeChannel; only its network send is
replaced by a recorder."""
import asyncio, datetime, warnings
from supabase import acreate_client
from realtime import RealtimeSubscribeStates

KEY = "eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.fake"

async def main():
    supabase = await acreate_client("http://127.0.0.1:9", KEY)
    sent = []
    async def record(self, event, data): sent.append((event, data))

    # ---- docs code (guides/realtime/presence.mdx, "Sending state") ----
    room_one = supabase.channel('room_01')
    type(room_one).send_presence = record
    user_status = {"user": 'user-1', "online_at": datetime.datetime.now().isoformat()}
    def on_subscribe(status, err):
        if status != RealtimeSubscribeStates.SUBSCRIBED:
            return
        room_one.track(user_status)
    # --------------------------------------------------------------------
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        on_subscribe(RealtimeSubscribeStates.SUBSCRIBED, None)   # what subscribe() calls once joined
        await asyncio.sleep(0.2); import gc; gc.collect()
    print("docs version   -> presence messages sent:", len(sent), "| warning:", [str(x.message) for x in w][:1])

    sent.clear()
    def on_subscribe_fixed(status, err):
        if status != RealtimeSubscribeStates.SUBSCRIBED:
            return
        asyncio.create_task(room_one.track(user_status))
    on_subscribe_fixed(RealtimeSubscribeStates.SUBSCRIBED, None)
    await asyncio.sleep(0.2)
    print("fixed version  -> presence messages sent:", len(sent), sent[:1])
    print("presenceState exists on channel:", hasattr(room_one, "presenceState"),
          "| presence_state exists:", hasattr(room_one, "presence_state"))

asyncio.run(main())
