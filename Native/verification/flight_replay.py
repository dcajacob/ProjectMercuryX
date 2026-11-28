"""Fly a scenario and record its controls, checkpoint and runtime provenance."""
from pathlib import Path
import os
import shutil
import subprocess


def run_flight(runtime, output, name, source, ticks, step, keys=(), render_every=257,
               coast_ship=None, trace_recovery=False):
    runner = Path(__file__).with_name('run-session.sh')
    case = output / name
    case.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, case / 'input.scn')
    rows = ['tick,phase,action,value']
    for tick, key in keys:
        rows.extend([f'{tick},before,key,{key}', f'{tick+1},before,key,{-key}'])
    rows.append(f'{ticks-1},after,save,0')
    (case/'replay.csv').write_text('\n'.join(rows)+'\n')
    command = [runner, runtime, case, str(ticks), str(step), str(render_every)]
    if coast_ship:
        command.append(coast_ship)
    env = dict(os.environ, MERCURY_TRACE_RECOVERY_CLOCK="1") if trace_recovery else None
    subprocess.run(command, check=True, env=env)
    text = (case / 'console.log').read_text(errors='replace')
    if 'Saved finalized production scenario:' not in text or 'terminating.' not in text:
        raise RuntimeError(f'Incomplete native session: {name}')
    print(f'Finished replay {name}', flush=True)
