#!/bin/bash
cd /app/backend; set -a; . ./.env; set +a; export REACT_APP_BACKEND_URL=http://localhost:8001
: > /app/test_reports/seq.log
for f in tests/test_*.py; do
  case $f in *demo_ratelimit*) continue;; esac
  echo "== $f :: $(timeout 240 python -m pytest -q -n 0 -p no:cacheprovider $f 2>&1 | tail -1) :: mongod $(pgrep -x mongod)" >> /app/test_reports/seq.log
done
echo DONE >> /app/test_reports/seq.log
