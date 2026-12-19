"""Optional recorded-replay fault injection; write a NEW file, keep source unchanged."""
from pathlib import Path
import argparse
import numpy as np
from localisation import load_npz, save_npz

def inject(d,kind,start,end,delay):
    if start<d['t'][0] or end> d['t'][-1] or end<=start:raise ValueError('Invalid fault interval')
    if delay<=0:raise ValueError('Delay must be positive')
    x={k:v.copy() for k,v in d.items()};idx=np.flatnonzero((x['t']>=start)&(x['t']<end));x['event']=np.full(len(x['t']),'unlabelled',dtype='U24')
    if not len(idx):raise ValueError('No affected frames')
    if kind=='dropout':x['scan_xy'][idx]=np.nan;x['stamp'][idx]=np.nan;x['event'][idx]='dropout'
    elif kind=='delay':
        prior=np.searchsorted(d['t'],d['t'][idx]-delay,side='right')-1
        if np.any(prior<0):raise ValueError('Fault starts too early for specified delay')
        x['scan_xy'][idx]=d['scan_xy'][prior];x['stamp'][idx]=d['stamp'][prior];x['event'][idx]='stale_scan'
    else:raise ValueError('Unknown fault')
    x['source']=np.array(str(d['source'])+'__injected_'+kind)
    return x
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('input',type=Path);p.add_argument('output',type=Path);p.add_argument('--kind',choices=['dropout','delay'],required=True);p.add_argument('--start',type=float,required=True);p.add_argument('--end',type=float,required=True);p.add_argument('--delay',type=float,default=1.5);a=p.parse_args();
    if a.input.resolve()==a.output.resolve():raise ValueError('Do not overwrite original replay')
    a.output.parent.mkdir(exist_ok=True,parents=True);save_npz(a.output,inject(load_npz(a.input),a.kind,a.start,a.end,a.delay))
