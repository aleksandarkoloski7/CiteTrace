#!/usr/bin/env bash
# End-to-end check of the backend "Done when":
#   upload a PDF -> get a check id -> poll the status until done -> print the report -> get the CSV.
#
# Usage:  scripts/smoke_test.sh [path/to/paper.pdf]
# Env:    BASE_URL (default http://localhost:8000), SMOKE_TIMEOUT seconds (default 60)
# Needs:  curl and python3 (only for `python3 -m json.tool`). Exit code 0 only on success.
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8000}"
TIMEOUT="${SMOKE_TIMEOUT:-60}"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }
# Reads one string/number field from the compact JSON the API returns.
field() { sed -n "s/.*\"$1\":\"\{0,1\}\([^\",}]*\)\"\{0,1\}.*/\1/p"; }

PDF="${1:-}"
if [[ -z "$PDF" ]]; then
  PDF="$TMP_DIR/dummy.pdf"
  printf '%%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%%%EOF\n' > "$PDF"
  echo "No PDF given; using a dummy one."
fi
[[ -f "$PDF" ]] || fail "file not found: $PDF"

echo "==> Health"
curl -fsS "$BASE_URL/api/health" > /dev/null || fail "backend not reachable at $BASE_URL"

echo "==> POST /api/checks ($PDF)"
code=$(curl -sS -o "$TMP_DIR/created.json" -w '%{http_code}' \
  -F "file=@$PDF;type=application/pdf" "$BASE_URL/api/checks")
python3 -m json.tool "$TMP_DIR/created.json"
[[ "$code" == "202" ]] || fail "expected HTTP 202, got $code"
CHECK_ID=$(field check_id < "$TMP_DIR/created.json")
[[ -n "$CHECK_ID" ]] || fail "no check_id in the response"

echo "==> Polling GET /api/checks/$CHECK_ID"
status=""
for ((i = 0; i < TIMEOUT; i++)); do
  curl -fsS "$BASE_URL/api/checks/$CHECK_ID" > "$TMP_DIR/status.json"
  status=$(field status < "$TMP_DIR/status.json")
  echo "  status=$status percentage=$(field percentage < "$TMP_DIR/status.json")" \
       "step=$(field current_step < "$TMP_DIR/status.json")"
  [[ "$status" == "done" || "$status" == "failed" ]] && break
  sleep 1
done
python3 -m json.tool "$TMP_DIR/status.json"
[[ "$status" == "done" ]] || fail "check did not finish (status: ${status:-unknown})"

echo "==> GET /api/checks/$CHECK_ID/report"
curl -fsS "$BASE_URL/api/checks/$CHECK_ID/report" | python3 -m json.tool \
  || fail "report is not valid JSON"

echo "==> GET /api/checks/$CHECK_ID/export.csv"
curl -fsS -o "$TMP_DIR/report.csv" "$BASE_URL/api/checks/$CHECK_ID/export.csv" \
  || fail "CSV download failed"
cat "$TMP_DIR/report.csv"
[[ $(wc -l < "$TMP_DIR/report.csv") -ge 2 ]] || fail "CSV has no rows"

echo
echo "OK: check $CHECK_ID finished and the report and CSV were served."
