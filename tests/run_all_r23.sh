#!/bin/bash
# Runs every backend test file one at a time (pytest -n 0) and summarises results
set -a
export REACT_APP_BACKEND_URL=$(grep REACT_APP_BACKEND_URL /app/frontend/.env | cut -d= -f2-)
export MONGO_URL=$(grep MONGO_URL /app/backend/.env | cut -d= -f2- | tr -d '"')
export DB_NAME=$(grep DB_NAME /app/backend/.env | cut -d= -f2- | tr -d '"')
set +a
cd /app/backend
OUT=/app/test_reports/pytest/r23
mkdir -p $OUT
: > $OUT/summary.txt
for f in tests/test_*.py; do
  n=$(basename $f .py)
  timeout 900 python -m pytest -n 0 -q -p no:cacheprovider $f --junitxml=$OUT/$n.xml > $OUT/$n.log 2>&1
  echo "$n exit=$? $(tail -1 $OUT/$n.log)" >> $OUT/summary.txt
done
echo DONE >> $OUT/summary.txt
