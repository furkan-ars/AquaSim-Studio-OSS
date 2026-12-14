"""Two reproducible lake runs. Use python -m tools.compare_routes from the project root."""
import argparse
from math import isfinite
from pathlib import Path

from engine import DT
from simulation import Simulation, ROUTE


def compare(seed=42, seconds=120):
    for mode in ("waypoint", "astar"):
        sim = Simulation(dict(seed=seed, geometric=True, chart_known=True,
                              obstacle_count=7, trash_count=35))
        sim.cmd.update(mode=mode, belt=True)
        path = [(0., 0.)]
        for i in range(round(seconds / DT)):
            sim.step()
            if (i + 1) % 10 == 0:
                state = sim.frame()
                path.append((state["x"], state["y"]))
        state = sim.frame()
        if not all(isfinite(state[k]) for k in ("distance", "wh", "t")):
            raise ValueError("Non-finite simulation result")
        yield mode, state, path, sim.chart()


def plot(seed, runs):
    """Render local coordinates with equal x and y scales. Only fixed obstacles are shown."""
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 488" width="1100" height="488">',
             f'<title>{runs[0][1]["t"]:.0f} s · seed {seed} · fixed obstacles and actual trajectories</title>',
             '<rect width="1100" height="488" rx="18" fill="#091827"/>',
             '<g font-family="Arial, sans-serif" fill="#f1f6fa">']
    for col, (mode, s, path, chart) in enumerate(runs):
        x0 = 38 + 540*col
        color = ['#ffc572', '#48e2cb'][col]
        name = ['GPS waypoints', 'A*'][col]
        parts.extend([f'<g transform="translate({x0} 0)">',
                      f'<text y="44" fill="{color}" font-size="25" font-weight="bold">{name}</text>',
                      f'<text x="480" y="44" font-size="20" text-anchor="end">{s["reached"]} / {len(ROUTE)}</text>',
                      '<rect y="68" width="480" height="320" fill="#102a40"/>'])
        for x in range(0,481,80):
            parts.append(f'<path d="M{x} 68v320" stroke="#24475b"/>')
        for y in range(68,389,80):
            parts.append(f'<path d="M0 {y}h480" stroke="#24475b"/>')
        for ob in chart:
            parts.append(f'<circle cx="{240+8*ob["x"]:.2f}" cy="{228-8*ob["y"]:.2f}" r="{8*ob["r"]:.2f}" fill="#71869a"/>')
        coords = ' '.join(f'{240+8*x:.1f},{228-8*y:.1f}' for x,y in path)
        parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="3" points="{coords}"/>')
        for i,(x,y) in enumerate(ROUTE,1):
            parts.append(f'<circle cx="{240+x*8}" cy="{228-y*8}" r="5" fill="white"/>')
            parts.append(f'<text x="{249+x*8}" y="{220-y*8}" font-size="15">{i}</text>')
        parts.append(f'<text y="426" font-size="21">{s["distance"]:.2f} m  ·  {s["wh"]:.2f} Wh</text></g>')
    parts.append(f'<text x="38" y="464" fill="#abc5d6" font-size="16">Seed {seed}   /   {runs[0][1]["t"]:.0f} s   /   10 m grid   /   Fixed obstacles only</text></g></svg>')
    return '\n'.join(parts)+'\n'


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--svg', type=Path, help='Write a new local SVG file')
    args = parser.parse_args()
    runs = list(compare(args.seed))
    print("mode       targets    distance (m)    energy (Wh)    collisions")
    for mode, state, _, _ in runs:
        print(f"{mode:10} {state['reached']}/{len(ROUTE)} {state['distance']:15.2f}"
              f" {state['wh']:14.2f} {state['collisions']:13}")
    if args.svg:
        with args.svg.open('x', encoding='utf8') as stream:
            stream.write(plot(args.seed, runs))
