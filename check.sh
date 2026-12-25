#!/bin/bash
# Check the proof, build the program and run every test.
# Prints one line for each step, and exits 1 if any of them failed.
cd "$(dirname "$0")" || exit 1
log=$(mktemp)
trap 'rm -f "$log"' EXIT
failed=0

step() {  # step NAME COMMAND...
    local name=$1
    shift
    if "$@" > "$log" 2>&1 < /dev/null; then
        echo "ok      $name"
    else
        echo "FAILED  $name"
        tail -n 15 "$log" | cut -c1-300
        failed=1
    fi
}

step "proof" bazel build //:scutch
step "program" bazel build //cli
step "tests" python3 tools/test_cli.py
step "deliberate breaks are refused" python3 tools/break_it.py
step "false facts are refused" python3 tools/false_facts.py
exit $failed
