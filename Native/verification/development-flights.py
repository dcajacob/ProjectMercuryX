#!/usr/bin/env python3
"""Fly the original development scenarios, reload Scout in orbit and open every checkpoint."""
import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from earth_orbit import orbit
from flight_replay import run_flight
from runtime_provenance import runtime_hashes, sha256, verify_record


@dataclass(frozen=True)
class Mission:
    case: str
    scenario: str
    digest: str
    ship: str
    module: str
    duration: int
    final_state: int


MISSIONS = (
    Mission('little-joe-2', 'Program development/Little Joe 2', '0d3a5b406fce7465904e8af733ae198b8d064e69e2a289e1c79c4e201f6b016e',
            'Little Joe 2', 'ProjectMercuryLittleJoe', 850, 4),
    Mission('mercury-scout-1', 'Program development/Mercury-Scout 1', '56f0716a5c2b38dbe6d903fad3cd25e45df74d341a273f282a1327a80f3e3677',
            'MS-1', 'ProjectMercuryScout', 750, 3),
    Mission('little-joe-mini', 'Hypothetical missions/From coast to coast mini edition', 'e902b8f2b2df3bec6fea0cc23cdf730bb93e0bd22e95b2a5c0b2ebbffe2f84ff',
            'Little Joe 2', 'ProjectMercuryLittleJoe', 710, 4),
    Mission('beach-abort', 'Program development/Beach Abort', '8b66aa71058ac91ffed95be6a12b03359b10d61bcfd290ae31a5fb1e20e564a8',
            'Beach Abort', 'ProjectMercuryAtlas', 155, 6),
)


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def saved_fields(path, ship):
    match = re.search(rf'^{re.escape(ship)}:[^\n]+\n(.*?)^END$', path.read_text(), re.M | re.S)
    require(match, f'{path}: missing saved vessel {ship}')
    return dict(line.strip().split(maxsplit=1) for line in match[1].splitlines() if ' ' in line.strip())


def events_in_order(log, events):
    position = 0
    for event in events:
        position = log.index(event, position) + len(event)


def fly(mission, runtime, output, hashes):
    original = runtime/'resources/Scenarios/Project Mercury'/(mission.scenario + '.scn')
    require(sha256(original) == mission.digest, f'{mission.case}: original scenario changed')
    run_flight(runtime, output, mission.case, original, mission.duration * 60, 1/60,
               [(3600, 25)], render_every=1024, coast_ship=mission.ship)
    case = output/mission.case
    record = verify_record(case, hashes)
    require(record['input.scn'] == mission.digest, f'{case}: replay used the wrong scenario')
    fields = saved_fields(case/'saved.scn', mission.ship)
    require(int(fields['STATE']) == mission.final_state, f'{case}: incorrect final vessel state')
    log = (case/'console.log').read_text()
    events = ['Attached!', 'Released!']
    wallops = mission.case == 'little-joe-2'
    scout = mission.ship == 'MS-1'
    if scout:
        events += [f'Creating Scout stage nr. {i}' for i in (1, 2, 3)]
    else:
        if mission.ship == 'Little Joe 2':
            events += ['Booster cutoff T+', 'Automatic escape at T+']
            cutoff, escape = [float(re.search(prefix + r'([\d.]+)', log)[1]) for prefix in
                              (r'Booster cutoff T\+', r'Automatic escape at T\+')]
            if wallops:
                events.extend(['Firing tower jett', 'Tower jettison at T+'])
                jettison = float(re.search(r'Tower jettison at T\+([\d.]+)', log)[1])
                require(abs(cutoff - 58) < 0.3 and abs(escape - 58.98) < 0.15 and
                        abs(jettison - 69.4) < 0.15, f'{case}: incorrect Wallops event times: {cutoff}, {escape}, {jettison}')
            else:
                require(abs((escape - cutoff) - 1.0) < 0.08, f'{case}: escape was not one second after cutoff')
        if not wallops:
            events.append('Firing tower jett')
        events += ['Drogue deployed', 'Main deployed', 'sep main on contact']
    events_in_order(log, events)

    liftoff = contact = None
    peak = peak_time = 0.0
    escape_altitude = None
    pad_mass = cutoff_mass = ignition_mass = pre_escape_speed = None
    near_surface_sink = previous_sample = None
    previous_boost_sample = previous_acceleration = None
    largest_acceleration_step = None
    max_q = max_speed = (0.0, 0.0)
    with (case/'evidence/flight-state.csv').open() as stream:
        for row in csv.DictReader(stream):
            require(row['object'] == mission.ship, f'{case}: incorrect telemetry vessel')
            time = float(row['seconds'])
            altitude = float(row['altitude_mean'])
            require(math.isfinite(altitude), f'{case}: nonfinite altitude at {time}')
            if altitude > peak:
                peak, peak_time = altitude, time
            if wallops and pad_mass is None:
                pad_mass = float(row['mass'])
            if liftoff is None and row['ground'] == '0':
                liftoff = time
            if wallops and liftoff is not None:
                met = time - liftoff
                if escape_altitude is None and met >= escape:
                    escape_altitude = altitude
                if previous_sample is not None:
                    previous_time, previous_altitude = previous_sample
                    if near_surface_sink is None and previous_altitude > 50 >= altitude and time > previous_time:
                        near_surface_sink = (previous_altitude - altitude) / (time - previous_time)
                previous_sample = time, altitude
                # Sample the intact stack and the escape article separately. The
                # staging mass drop identifies the physical separation tick.
                mass = float(row['mass'])
                # No staging occurs around T+50. A change of more than 1 g
                # in one 60 Hz frame detects the former instantaneous step.
                if 48 <= met <= 52:
                    speed = float(row['airspeed'])
                    if previous_boost_sample is not None:
                        last_time, last_speed = previous_boost_sample
                        acceleration = (speed - last_speed) / (time - last_time)
                        if previous_acceleration is not None:
                            step = abs(acceleration - previous_acceleration)
                            largest_acceleration_step = max(largest_acceleration_step or 0.0, step)
                        previous_acceleration = acceleration
                    previous_boost_sample = time, speed
                if cutoff <= met < escape + 0.2:
                    if mass > 3000:
                        cutoff_mass = mass
                        pre_escape_speed = float(row['airspeed'])
                    elif ignition_mass is None:
                        ignition_mass = mass
                if met <= 75.0:
                    max_q = max(max_q, (float(row['dynamic_pressure']), met))
                if ignition_mass is not None and met <= escape + 2.0:
                    max_speed = max(max_speed, (float(row['airspeed']), met))
            if liftoff is not None and contact is None and row['ground'] == '1':
                contact = dict(seconds=time, airspeed_mps=float(row['airspeed']))
    require(liftoff is not None and 60 <= liftoff < 61, f'{case}: missing commanded liftoff')
    require(int(row['tick']) == mission.duration * 60 - 1 or
            int(row['tick']) == mission.duration * 60, f'{case}: incomplete flight telemetry')
    result = dict(case=mission.case, save_sha256=record['saved.scn'], liftoff_s=liftoff,
                  peak_altitude_km=peak/1000, events=events)
    if wallops:
        # TM X-629 pp. 15-17, figures 7 and 9; SP-4001 (Dec 4, 1959) for escape altitude.
        # Tolerances accommodate the original still-air scenario and phase-averaged burns.
        apogee_met = peak_time - liftoff
        require(escape_altitude is not None and abs(escape_altitude - 96000 * 0.3048) < 2000,
                f'{case}: escape altitude {escape_altitude} m')
        require(abs(max_q[0] - 2980 * 47.88026) < 15000 and abs(max_q[1] - 31) < 2,
                f'{case}: peak ascent dynamic pressure {max_q}')
        # X-561 table II (flight 3) and X-629 p. 4. At the first separated
        # sample the escape motor may already have consumed one tick of fuel.
        require(abs(pad_mass - 43554 * 0.45359237) < 20 and cutoff_mass is not None and
                abs(cutoff_mass - 12540 * 0.45359237) < 15 and ignition_mass is not None and
                abs(ignition_mass - (2386 + 1015 + 18) * 0.45359237) < 5,
                f'{case}: incorrect pad, cutoff or escape mass: {pad_mass}, {cutoff_mass}, {ignition_mass}')
        require(largest_acceleration_step is not None and largest_acceleration_step < 9.80665,
                f'{case}: discontinuous booster acceleration near T+50: {largest_acceleration_step} m/s²')
        result['largest_acceleration_step_48_52s_mps2'] = largest_acceleration_step
        reference_speed = 5725 * 0.3048
        speed_error = max_speed[0] - reference_speed
        require(abs(max_speed[1] - 60) < 2,
                f'{case}: peak escape speed {max_speed}; NASA {reference_speed:.1f} m/s')
        result.update(pad_mass_kg=pad_mass, cutoff_mass_kg=cutoff_mass, ignition_mass_kg=ignition_mass,
                      pre_escape_speed_mps=pre_escape_speed, escape_gain_mps=max_speed[0] - pre_escape_speed,
                      peak_escape_speed_error_mps=speed_error)
        result.update(cutoff_met_s=cutoff, escape_met_s=escape, escape_altitude_km=escape_altitude / 1000,
                      jettison_met_s=jettison, peak_dynamic_pressure_pa=max_q[0], max_q_met_s=max_q[1],
                      peak_escape_speed_mps=max_speed[0], peak_speed_met_s=max_speed[1], apogee_met_s=apogee_met)
    if scout:
        apsides = orbit(row)
        require(row['ground'] == '0' and contact is None and fields['FAIRING'] == '0'
                and abs(float(row['mass']) - 97.5) < 0.1, f'{case}: powered stage or fairing still present')
        require(abs(apsides['perigee_km'] - 386) < 30 and abs(apsides['apogee_km'] - 685) < 50,
                f'{case}: outside scenario orbit tolerance: {apsides}')
        result.update(apsides)
    else:
        require(peak > (400 if mission.case == 'beach-abort' else 30000)
                and contact and contact['airspeed_mps'] < 12 and row['ground'] == '1',
                f'{case}: capsule did not complete a parachute recovery')
        result.update(touchdown=contact)
        if wallops:
            require(near_surface_sink is not None, f'{case}: missing main-chute descent through 50 m')
            result.update(splashdown_met_s=contact['seconds'] - liftoff, near_surface_sink_mps=near_surface_sink)
    return result


def compare_wallops(flight):
    # X-561 fig. 21 (read from the radar curve), X-629 pp. 13-18.
    # The speed comparisons allow 1% for chart reading and model differences.
    references = {
        'pre_escape_speed_mps': (5190 * 0.3048, 0.01 * 5190 * 0.3048),
        'peak_escape_speed_mps': (5725 * 0.3048, 0.01 * 5725 * 0.3048),
        'peak_altitude_km': (279000 * 0.3048 / 1000, 3),
        'apogee_met_s': (170, 10),
        'near_surface_sink_mps': (35 * 0.3048, 0.5),
        'splashdown_met_s': (676, 10),
    }
    comparisons = {}
    for name, (reference, tolerance) in references.items():
        measured = flight[name]
        passed = abs(measured - reference) <= tolerance
        comparisons[name] = dict(measured=measured, reference=reference, tolerance=tolerance, passed=passed)
        print(f'Wallops {name}: {measured:.3f}, NASA {reference:.3f} ± {tolerance:.3f}: '
              f'{"PASS" if passed else "FAIL"}', flush=True)
    return comparisons


def scout_orbit(runtime, output, hashes):
    name = 'scout-linked-orbit'
    source = output/'mercury-scout-1/saved.scn'
    # Switch the tracking payload off for the first minute, then back on.
    run_flight(runtime, output, name, source, 48800, 0.125, [(8, 25), (488, 25)],
               render_every=2048, coast_ship='MS-1')
    case = output/name
    record = verify_record(case, hashes)
    require(record['input.scn'] == sha256(source), f'{case}: broken insertion save chain')
    start = saved_fields(source, 'MS-1')
    end = saved_fields(case/'saved.scn', 'MS-1')
    expected_drain = 6100 - 60 + 60 * 0.05
    require(start['PAYLOADPOWER'] == end['PAYLOADPOWER'] == '1' and
            abs(float(start['BATTERY']) - float(end['BATTERY']) - expected_drain) < 1,
            f'{case}: tracking payload power or charge discontinuity on reload')
    # Return to the starting radial direction after traversing the far side of Earth.
    with (case/'evidence/flight-state.csv').open() as stream:
        rows = csv.DictReader(stream)
        first = next(rows)
        r0 = [float(first['r' + axis]) for axis in 'xyz']
        v0 = [float(first['v' + axis]) for axis in 'xyz']
        radial = sum(x*v for x, v in zip(r0, v0)) / sum(x*x for x in r0)
        tangent = [v - radial*x for v, x in zip(v0, r0)]
        far_side = False
        period = None
        minimum = math.inf
        maximum = -math.inf
        for row in rows:
            require(row['ground'] == '0' and abs(float(row['mass']) - 97.5) < 0.1,
                    f'{case}: coast lost orbit or dry mass')
            altitude = float(row['altitude_mean'])/1000
            minimum, maximum = min(minimum, altitude), max(maximum, altitude)
            r = [float(row['r' + axis]) for axis in 'xyz']
            if sum(x*y for x, y in zip(r, r0)) < 0:
                far_side = True
            elif far_side and period is None and sum(x*y for x, y in zip(tangent, r)) >= 0:
                period = float(row['seconds'])
    require(int(row['tick']) in (48799, 48800) and period and abs(period - 5736) < 90 and
            abs(minimum - 386) < 30 and abs(maximum - 685) < 50,
            f'{case}: incomplete revolution: {minimum}, {maximum} km, {period} s')
    return dict(case=name, save_sha256=record['saved.scn'], period_s=period,
                minimum_altitude_km=minimum, maximum_altitude_km=maximum)


def launcher_checks(runtime, output, flights):
    fixtures = []
    scenarios = runtime/'resources/Scenarios'
    with tempfile.TemporaryDirectory(prefix='Mercury development checks ', dir=scenarios) as directory:
        for mission, result in zip(MISSIONS, flights):
            original = scenarios/'Project Mercury'/(mission.scenario + '.scn')
            checkpoint = Path(directory)/(mission.case + '.scn')
            shutil.copyfile(output/mission.case/'saved.scn', checkpoint)
            for scenario, digest in ((original, mission.digest), (checkpoint, result['save_sha256'])):
                fixture = dict(scenario=str(scenario.relative_to(runtime)), scenario_sha256=digest,
                               vessel=mission.ship, interactive=True,
                               module=[f'ProjectMercury/{mission.module}.so', 'ProjectMercury/LittleJoeRamp.so'])
                if scenario == checkpoint:
                    fixture['saved_state'] = [f'  STATE {mission.final_state}']
                fixtures.append(fixture)
        manifest = output/'launcher-manifest.json'
        manifest.write_text(json.dumps(fixtures, indent=2) + '\n')
        subprocess.run([Path(__file__).with_name('run-session.sh'), runtime, output/'launcher', 'launcher'],
                       env=dict(os.environ, MERCURY_LAUNCHER_MANIFEST=str(manifest)), check=True)
        results = json.loads((output/'launcher/results.json').read_text())
        require([row['path'] for row in results] == [f['scenario'] for f in fixtures],
                'Incomplete development launcher checks')


if __name__ == '__main__':
    runtime, output = (Path(arg).resolve() for arg in sys.argv[1:])
    hashes = runtime_hashes(runtime)
    with ThreadPoolExecutor(max_workers=2) as pool:
        flights = list(pool.map(lambda mission: fly(mission, runtime, output, hashes), MISSIONS))
    coast = scout_orbit(runtime, output, hashes)
    wallops = compare_wallops(next(f for f in flights if f['case'] == 'little-joe-2'))
    (output/'results.json').write_text(json.dumps(dict(runtime_sha256=hashes, flights=flights,
                                                      linked_orbit=coast, wallops_comparison=wallops), indent=2) + '\n')
    launcher_checks(runtime, output, flights)
    misses = [name for name, check in wallops.items() if not check['passed']]
    require(not misses, f'Wallops flight missed NASA references: {", ".join(misses)}')
    print('PASS four original launches, one linked orbit and eight normal-launcher checks')
