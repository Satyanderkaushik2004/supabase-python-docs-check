# supabase-python-docs-check

Scripts that run the Python code examples from the Supabase docs against the
current `supabase` package and report the ones that are broken.

Each example runs unchanged, except that the client points at a local fake
server. For Realtime, the real async channel is used, and only the socket join
and sends are recorded instead of sent, so an example passes only if it really
reaches `subscribe()`.

Tested with `supabase==2.34.3`, Python 3.13.

| Docs | Before fix | After fix |
| --- | --- | --- |
| Realtime guides | 31 / 32 broken | 0 / 32 |
| Vector Buckets guides | 9 / 23 broken | 0 / 23 |
| Python API reference (5 examples) | 5 broken | 0 |

## Run

```bash
pip install supabase pyyaml
git clone --depth 1 --filter=blob:none --sparse https://github.com/supabase/supabase
git -C supabase sparse-checkout set apps/docs/content apps/docs/spec

python run_realtime_guides.py supabase/apps/docs/content/guides/realtime
python run_vector_guides.py supabase/apps/docs/content/guides/storage/vector
python run_reference_examples.py supabase/apps/docs/spec/supabase_py_v2.yml
```

`check_realtime_subscribe.py` and `check_presence_track.py` show the two
Realtime problems on their own. `results/` holds the output from before and after
the fix.

`run_reference_examples.py` and `run_guide_examples.py` list every example that
raises. Many of those are expected (placeholders such as `access_token`, files
that don't exist, no signed-in user, or a fake server reply that fails
validation), so read the error before calling an example broken.
