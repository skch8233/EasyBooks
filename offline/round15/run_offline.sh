#!/bin/bash
# Usage: run_offline.sh <backend_dir> <port> <db> <datadir> <frontend_dir>  — runs an offline server with internet blocked.
set -e
BK=$1; PORT=$2; DBN=$3; DATA=$4; FRONT=$5
mkdir -p "$DATA" "$FRONT/static"
[ -f "$FRONT/index.html" ] || echo "<html>api only</html>" > "$FRONT/index.html"
PUB=$(grep '^LICENCE_PUBLIC_KEY=' /app/backend/.env | cut -d= -f2- | tr -d '"')
cd /tmp
env -i PATH="$PATH" HOME=/tmp PYTHONPATH=/app/offline/round15/nonet MONGO_URL="mongodb://127.0.0.1:27017" DB_NAME="$DBN" JWT_SECRET="offline-test-secret-123456789" \
  LICENCE_PUBLIC_KEY="$PUB" EB_DATA_DIR="$DATA" FRONTEND_DIR="$FRONT" EB_PORT="$PORT" EB_MACHINE_ID="test-pc-1" \
  /root/.venv/bin/python -c "import sys; sys.argv=['x']; sys.path.insert(0,'$BK'); exec(open('/app/offline/server/offline_server.py').read().replace('HERE.parent.parent / \"backend\"', 'Path(\"$BK\")'))"
