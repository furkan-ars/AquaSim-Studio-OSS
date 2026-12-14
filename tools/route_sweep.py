"""Print paired navigation results for 20 fixed synthetic maps as CSV."""
import csv
import sys
from tools.compare_routes import ROUTE, compare

SEEDS = range(1, 21)
FIELDS = ('seed', 'mode', 'seconds', 'targets', 'completed', 'metres', 'Wh', 'collisions')


def rows(seeds=SEEDS, seconds=120):
    for seed in seeds:
        first, second = compare(seed, seconds)
        if first[3] != second[3]:
            raise ValueError(f"Different maps for seed {seed}")
        for mode, state, _, _ in (first, second):
            yield (seed, mode, round(state['t'], 2), state['reached'],
                   int(state['reached'] == len(ROUTE)), round(state['distance'], 3),
                   round(state['wh'], 3), state['collisions'])


def write_csv(stream, seeds=SEEDS, seconds=120):
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(FIELDS)
    writer.writerows(rows(seeds, seconds))


if __name__ == '__main__':
    write_csv(sys.stdout)
