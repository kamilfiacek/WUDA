#!/usr/bin/env bash
# Generates traffic for the monitoring dashboard: question list, valid vote,
# vote without a choice, vote for a non-existent choice and a 404.
# Usage: ./monitoring/traffic.sh [iterations]   (default 50)
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost}"
HOST_HEADER="${HOST_HEADER:-wuda.local}"
ITERATIONS="${1:-50}"
JAR="$(mktemp)"
trap 'rm -f "$JAR"' EXIT

req() { curl -s -o /dev/null -w '%{http_code}' -H "Host: $HOST_HEADER" -c "$JAR" -b "$JAR" "$@"; }
page() { curl -s -H "Host: $HOST_HEADER" -c "$JAR" -b "$JAR" "$1"; }

questions=$(page "$BASE_URL/polls/" | grep -oE 'href="/polls/[0-9]+/"' | grep -oE '[0-9]+' || true)
[[ -n "$questions" ]] || { echo "No published questions at $BASE_URL/polls/ - add some in /admin/" >&2; exit 1; }

for ((i = 1; i <= ITERATIONS; i++)); do
    q=$(shuf -n1 <<<"$questions")
    choices=$(page "$BASE_URL/polls/$q/" | grep -oE 'name="choice" id="choice[0-9]+" value="[0-9]+"' | grep -oE '[0-9]+"$' | tr -d '"' || true)
    token=$(awk '$6 == "csrftoken" { print $7 }' "$JAR")
    vote="$BASE_URL/polls/$q/vote/"

    list=$(req "$BASE_URL/polls/")
    ok=skip
    [[ -n "$choices" ]] && ok=$(req -X POST -d "csrfmiddlewaretoken=$token" -d "choice=$(shuf -n1 <<<"$choices")" "$vote")
    none=$(req -X POST -d "csrfmiddlewaretoken=$token" "$vote")
    bad=$(req -X POST -d "csrfmiddlewaretoken=$token" -d "choice=999999" "$vote")
    missing=$(req "$BASE_URL/polls/no-such-page/")

    echo "[$i/$ITERATIONS] question=$q list=$list vote=$ok no-choice=$none bad-choice=$bad 404=$missing"
    sleep 0.5
done
