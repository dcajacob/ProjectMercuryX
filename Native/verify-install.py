"""Check the installed build and scenario bytes against both flight reports."""
import json
import sys
from pathlib import Path

from verification.runtime_provenance import check_runtime, runtime_hashes, sha256

runtime = Path(sys.argv[1])
qualification = runtime / 'qualification'
actual = runtime_hashes(runtime)
verified = []
for name in ('results.json', 'carpenter-results.json'):
    report = json.loads((qualification / name).read_text())
    check_runtime(report['runtime_sha256'], actual, name)
    for replay in report['flight_replays']:
        if replay['result'] != 'passed':
            raise SystemExit(f"Failed flight replay: {replay['case']}")
        verified.append(replay['save_sha256'])

manifest = json.loads((qualification / 'launcher-manifest.json').read_text())
for row in manifest:
    if sha256(runtime / row['scenario']) != row['scenario_sha256']:
        raise SystemExit(f"Scenario checksum differs: {row['scenario']}")
save_dir = runtime / 'resources/Scenarios/Mercury - Native Linux Saves'
if sorted(verified) != sorted(sha256(path) for path in save_dir.glob('*.scn')):
    raise SystemExit('Installed saves differ from the flight reports')
print(f'Verified native runtime, {len(manifest)} launcher scenarios and {len(verified)} replay saves.')
