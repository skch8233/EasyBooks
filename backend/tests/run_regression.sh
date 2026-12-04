cd /app/backend
set -a; . ./.env; set +a
export REACT_APP_BACKEND_URL=$(grep REACT_APP_BACKEND_URL ../frontend/.env | cut -d= -f2)
OUT=/app/test_reports/regression_summary.txt
: > $OUT
for f in tests/test_*.py; do
  r=$(timeout 600 python -m pytest $f -n 0 -q -p no:cacheprovider 2>&1 | tail -40)
  echo "== $f :: $(echo "$r" | tail -1)" >> $OUT
  echo "$r" | grep -E "^FAILED|^ERROR" >> $OUT
done
echo DONE >> $OUT
