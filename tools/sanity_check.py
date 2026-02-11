import importlib
mods=['entities','systems','world','spawns','maps.cordon','maps.garbage','main','run_heartbeat']
ok=True
for m in mods:
    try:
        importlib.import_module(m)
        print('Imported',m)
    except Exception as e:
        print('ERR',m,':',e)
        ok=False
if ok:
    print('SANITY CHECK: OK')
