"""Reproducible headless experiments. Also used by the desktop's child process."""
import csv
import json
from pathlib import Path
import random
import statistics
import sys
import numpy as np

from hydro import advance, inertia, parameters
from simulation import CONFIG, benchmark

COLUMNS = ('t','u','v','r','ml','mr')
AXES = ('u','v','r')


def synthetic(path, cfg, steps=2000):
    """Still water manoeuvres for testing parameter recovery. No sensor noise."""
    p = parameters(cfg.get('hydro', {}))
    speed, ml, mr = (0.,0.,0.), 0., 0.
    rng = random.Random(cfg['seed'])
    with open(path,'w', newline='', encoding='utf-8') as out:
        writer = csv.writer(out)
        writer.writerow(COLUMNS)
        writer.writerow((0,*speed,ml,mr))
        for i in range(steps):
            if i%75 == 0:
                left, right = rng.uniform(-.6,1), rng.uniform(-.6,1)
            ml += (left-ml)*.02/p['motor_tau']
            mr += (right-mr)*.02/p['motor_tau']
            speed = advance(speed,(ml,mr),(0,0,0),cfg['mass'],cfg['track'],p,.02)
            writer.writerow(((i+1)*.02,*speed,ml,mr))


def calibrate(path, cfg):
    """Estimate linear and quadratic damping. Last 25% is never used for fitting."""
    with open(path,encoding='utf-8-sig',newline='') as source:
        rows = csv.DictReader(source)
        samples = np.array([[float(row[key]) for key in COLUMNS] for row in rows])
    if len(samples)<81 or not np.isfinite(samples).all() or (abs(samples[:,4:])>1).any():
        raise ValueError('En az 81 geçerli ölçüm ve −1…1 aralığında motor değerleri gerekiyor.')
    dt = np.diff(samples[:,0])
    if (dt < .001).any() or (dt > .200001).any():
        raise ValueError('Örnekler sıralı ve 1–200 ms aralıklı olmalı.')
    p = parameters(cfg.get('hydro',{}))
    a,b,j = inertia(cfg['mass'],p)
    u,v,r = samples[:-1,1:4].T
    ml,mr = samples[1:,4:].T
    force = np.array([p['thrust']*(ml+mr)+b*v*r, -a*u*r,
                      p['thrust']*cfg['track']*(mr-ml)/2+(a-b)*u*v])
    target = force.T - np.diff(samples[:,1:4],axis=0)*[a,b,j]/dt[:,None]
    end = len(dt)*3//4
    fit, errors = {}, {}
    for i,axis in enumerate(AXES):
        vel = samples[:-1,i+1]
        design = np.column_stack((vel,vel*abs(vel)))
        if np.linalg.cond(design[:end]) > 1000 or np.max(abs(vel[:end])) < .05:
            raise ValueError(f'{axis} ekseninde yeterli hız değişimi yok.')
        pair = np.linalg.lstsq(design[:end],target[:end,i],rcond=None)[0]
        keys = ('d'+axis, 'q'+axis)
        fit.update(zip(keys, map(float,pair)))
        def rmse(coeff):
            residual = (target[end:,i]-design[end:]@coeff)/(a,b,j)[i]
            return float(np.sqrt(np.mean(residual**2)))
        errors[axis] = dict(before=rmse([p[k] for k in keys]), after=rmse(pair))
    return dict(hydro=parameters(p|fit), errors=errors, train=end, validation=len(dt)-end,
                mass=cfg['mass'], track=cfg['track'])


def trials(cfg, count, seconds, vary=True):
    if not 1 <= count <= 1000 or not 1 <= seconds <= 3600:
        raise ValueError('Deney boyutu sınır dışında.')
    for seed in range(cfg['seed'],cfg['seed']+count):
        case = dict(cfg, seed=seed)
        if vary:
            rng = random.Random(seed)
            case.update(current=rng.uniform(0,.3), current_dir=rng.uniform(0,360),
                        wind=rng.uniform(0,3), gps_noise=rng.uniform(.02,.35),
                        gps_delay=rng.uniform(0,.25), lidar_loss=rng.uniform(0,.05))
        for row in benchmark(case,duration=seconds,seeds=[seed]):
            yield row | {k:case[k] for k in ('current','current_dir','wind','gps_noise','gps_delay','lidar_loss')}


def summarize(rows):
    stats = {}
    for mode in dict.fromkeys(row['mode'] for row in rows):
        group = [r for r in rows if r['mode']==mode]
        result = dict(n=len(group), contacts=sum(r['collisions']>0 for r in group))
        for key in ('count','distance','wh','Alan tarama','GPS hedefleri','collisions'):
            values = [row[key] for row in group if row[key] is not None]
            if not values:
                continue
            spread = statistics.stdev(values) if len(values)>1 else None
            result[key] = dict(mean=statistics.mean(values), median=statistics.median(values),
                               sd=spread, ci95_halfwidth=1.96*spread/len(values)**.5 if spread is not None else None)
        stats[mode] = result
    return stats


def save_csv(path, rows):
    with open(path,'w',encoding='utf-8-sig',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def main(argv):
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--config',default='{}')
    parser.add_argument('--count',type=int,default=10)
    parser.add_argument('--seconds',type=int,default=120)
    parser.add_argument('--fixed',action='store_true')
    parser.add_argument('--csv')
    parser.add_argument('--calibrate')
    parser.add_argument('--synthetic')
    parser.add_argument('--shadow')
    args = parser.parse_args(argv)
    cfg = CONFIG | json.loads(args.config)
    if args.calibrate:
        print(json.dumps(calibrate(args.calibrate,cfg),allow_nan=False))
    elif args.synthetic:
        synthetic(args.synthetic,cfg)
    elif args.shadow:
        from navigation import shadow_log
        with Path(args.shadow).open(encoding='utf-8') as f:
            shadow_log(f,sys.stdout)
    else:
        rows = []
        for result in trials(cfg,args.count,args.seconds,not args.fixed):
            rows.append(result)
            print(json.dumps(result,allow_nan=False),flush=True)
        if args.csv:
            save_csv(args.csv,rows)
            Path(args.csv+'.json').write_text(json.dumps(dict(config=cfg,summary=summarize(rows),
                count=args.count,seconds=args.seconds,vary=not args.fixed),indent=2),encoding='utf-8')


if __name__ == '__main__':
    main(sys.argv[1:])
