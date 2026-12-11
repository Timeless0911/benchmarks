import collections
import glob
import json
import re
import sys

totals = {}
for method in ('sync', 'async1', 'async4'):
    counts = collections.Counter()
    per_tid = {}
    for file in glob.glob(f'{sys.argv[1]}/{method}.*'):
        thread_counts = collections.Counter()
        with open(file) as log:
            for line in log:
                if 'dts-write-trace-' not in line or not re.search(r'\.d\.ts[">]', line):
                    continue
                call = re.match(r'(openat|openat2|write|writev|pwrite64|close)\(', line)
                if call:
                    thread_counts[call[1]] += 1
        if thread_counts:
            per_tid[file.split('.')[-1]] = thread_counts
            counts.update(thread_counts)
    totals[method] = {'counts': counts, 'threads': per_tid}
print('TRACE_COUNTS', json.dumps(totals))
with open('trace-summary.json','w') as dest:
    json.dump(totals,dest)
