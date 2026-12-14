"""Three body velocities relative to water. Diagonal added inertia in kg, kg m²."""
import math

DEFAULT_HYDRO = dict(thrust=18., motor_tau=.2, added_u=0., added_v=0., added_r=0.,
                     du=9., qu=10., dv=32., qv=14., dr=10., qr=2.)


def parameters(overrides):
    if not isinstance(overrides, dict) or overrides.keys() - DEFAULT_HYDRO.keys():
        raise ValueError("Bilinmeyen hidrodinamik parametre")
    p = DEFAULT_HYDRO | overrides
    if any(type(x) not in (float, int) or not math.isfinite(x) or x < 0 for x in p.values()):
        raise ValueError("Geçersiz hidrodinamik katsayı")
    if not .02 <= p['motor_tau'] <= 10 or not 0 < p['thrust'] <= 100 or max(p.values()) > 500:
        raise ValueError("Katsayı simülasyon sınırlarının dışında")
    return p


def inertia(mass, p):
    return mass+p['added_u'], mass+p['added_v'], mass*6.25/12+p['added_r']


def advance(velocity, motors, external, mass, track, p, dt):
    u, v, r = velocity
    left, right = motors
    x, y, n = external
    a, b, j = inertia(mass, p)
    x += p['thrust']*(left+right) - (p['du']+p['qu']*abs(u))*u + b*v*r
    y -= (p['dv']+p['qv']*abs(v))*v + a*u*r
    n += p['thrust']*track*(right-left)/2 - (p['dr']+p['qr']*abs(r))*r + (a-b)*u*v
    return u+dt*x/a, v+dt*y/b, r+dt*n/j
