"""Reproduce the controlled v0.4 wake-cost/startup experiment and its report."""
from __future__ import annotations
import argparse
import os
from pathlib import Path
import subprocess
import sys
import webbrowser
ROOT=Path(__file__).resolve().parent

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--quick',action='store_true',help='Three nuisance draws per family; 273 total navigation cases')
    ap.add_argument('--out',type=Path,help='New reproduction directory');ap.add_argument('--workers',type=int,default=2)
    ap.add_argument('--no-open',action='store_true');args=ap.parse_args()
    if args.workers<1:ap.error('Positive worker count required')
    output=(args.out or ROOT/'reproductions'/('quick' if args.quick else 'full')).resolve()
    if output==ROOT:ap.error('Choose a reproduction directory; supplied results are preserved')
    output.mkdir(parents=True,exist_ok=True);env=os.environ.copy()
    for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):env[key]='1'
    def execute(script,*arguments):
        print('\n'+script,flush=True)
        subprocess.run([sys.executable,str(ROOT/script),*map(str,arguments)],cwd=ROOT,env=env,check=True)
    execute('run_checks.py','--out',output/'results'/'verification.json')
    execute('predictions.py','--out',output)
    options=['--out',output/'results','--workers',args.workers]
    if args.quick:options.append('--quick')
    execute('run_experiments.py',*options)
    execute('build_outputs.py','--input',output,'--output',output)
    print('\nCOMPLETE. All outputs saved to:\n'+str(output),flush=True)
    if not args.no_open:
        try:webbrowser.open((output/'Capsule_Explorer_v04.html').as_uri())
        except Exception as exc:print('Open the HTML viewer manually: '+str(exc))

if __name__=='__main__':main()
