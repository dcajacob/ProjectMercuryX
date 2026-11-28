"""Osculating apsides from native Earth-relative telemetry (SI units)."""
import math

mu = 3.986004418e14
earth_radius = 6371010.0

def orbit(row):
    r = [float(row[k]) for k in ('rx', 'ry', 'rz')]
    v = [float(row[k]) for k in ('vx', 'vy', 'vz')]
    radius = math.sqrt(sum(x*x for x in r))
    speed2 = sum(x*x for x in v)
    a = 1 / (2/radius - speed2/mu)
    h = [r[1]*v[2] - r[2]*v[1], r[2]*v[0] - r[0]*v[2], r[0]*v[1] - r[1]*v[0]]
    e = math.sqrt(max(0, 1 - sum(x*x for x in h)/(mu*a)))
    return {'perigee_km': (a*(1-e) - earth_radius)/1000, 'apogee_km': (a*(1+e) - earth_radius)/1000}
