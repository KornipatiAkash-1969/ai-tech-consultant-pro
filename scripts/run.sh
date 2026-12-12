#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ "${1:-}" == "--test" ]]; then
  (cd "$ROOT/task1-knowledge-brain" && python -m pytest -p no:cacheprovider tests/test_knowledge_brain.py -v)
  (cd "$ROOT/task2-inbox-agent" && npx tsc --noEmit && npm test)
  (cd "$ROOT/task3-meeting-to-scope" && python -m pytest -p no:cacheprovider tests/test_meeting_scope.py -v)
  (cd "$ROOT/frontend" && npm run build)
  exit 0
fi

if [[ "${1:-}" == "--eval" ]]; then
  (cd "$ROOT/task1-knowledge-brain" && python -m uvicorn app.main:app --host 127.0.0.1 --port 8001) &
  KB_PID=$!
  trap 'kill $KB_PID 2>/dev/null || true' EXIT
  sleep 2
  (cd "$ROOT/task1-knowledge-brain" && python evaluation/run_eval.py)
  (cd "$ROOT/task2-inbox-agent" && npm run eval)
  (cd "$ROOT/task3-meeting-to-scope" && python evaluation/run_eval.py)
  exit 0
fi

trap 'kill 0' EXIT

(cd "$ROOT/task1-knowledge-brain" && python -m uvicorn app.main:app --host 127.0.0.1 --port 8001) &
sleep 2
(cd "$ROOT/task2-inbox-agent" && npm run start) &
(cd "$ROOT/task3-meeting-to-scope" && python -m uvicorn app.main:app --host 127.0.0.1 --port 8003) &
(cd "$ROOT/frontend" && npm run dev) &

echo "AI Tech Consultant running:"
echo "  Task 1: http://127.0.0.1:8001/docs"
echo "  Task 2: http://127.0.0.1:8002/health"
echo "  Task 3: http://127.0.0.1:8003/docs"
echo "  UI    : http://127.0.0.1:3000"
wait
