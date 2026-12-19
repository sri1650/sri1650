"""Verify the new experiment and unchanged numerical-core provenance."""
from __future__ import annotations
import argparse
import io
import json
import platform
import time
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def run(path):
    modules=['tests_experiment']
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(m) for m in modules)
    start=time.perf_counter();stream=io.StringIO();result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    print(stream.getvalue(),end='')
    record={'tests_run':result.testsRun,'passed':result.wasSuccessful(),'failures':len(result.failures),
        'errors':len(result.errors),'skipped':len(result.skipped),'modules':modules,
        'elapsed_s':time.perf_counter()-start,'python':platform.python_version(),'platform':platform.platform(),
        'scope':'Targeted experiment/invariant verification using nominal deterministic cases only, with v0.3 byte-identity checks; not a new hardware validation',
        'details':stream.getvalue()}
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(record,indent=2)+'\n')
    if not result.wasSuccessful():raise SystemExit(1)
    return record

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,default=ROOT/'results'/'verification.json')
    run(ap.parse_args().out)
