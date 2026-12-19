#!/usr/bin/env bash
# Only for an idle, reserved lab switch. Never stops an existing process.
set -e
work="$(cd "$(dirname "$0")" && pwd)"
cd "${SDE:-/root/bf-sde-9.10.0}"
source ./set_sde.bash
cd "$work"
export LD_LIBRARY_PATH=/usr/local/lib:$SDE_INSTALL/lib:$LD_LIBRARY_PATH
export PATH=$SDE_INSTALL/bin:$PATH
if ps -eo comm | grep -q '^bf_switchd'; then echo busy; exit 1; fi
test -c /dev/bf0
p="${BUILD_DIR:-$SDE/build_week5_sidekick}/week5_sidekick/tofino"
rel=$(realpath --relative-to="$SDE_INSTALL" "$p")
sed "s|share/tofinopd/week5_sidekick|$rel|g" "$p/week5_sidekick.conf" > "$work/local.conf"
test -s "$SDE_INSTALL/$rel/pipe/tofino.bin"
test -s "$p/bf-rt.json"
test -s "$p/pipe/context.json"
if ps -eo comm | grep -q '^bf_switchd'; then echo busy; exit 1; fi
nohup "$SDE_INSTALL/bin/bf_switchd" --install-dir "$SDE_INSTALL" --conf-file "$work/local.conf" --init-mode=cold --server-listen-local-only --status-port 7777 --background > "$work/switchd.log" 2>&1 </dev/null &
pid=$!
echo "$pid" > sidekick.pid
for i in {1..50}; do
    if grep -q 'initialized 1 devices' switchd.log; then break; fi
    kill -0 "$pid" || break
    sleep 1
done
tail -5 switchd.log
ps -p "$pid" -o pid,comm
grep 'initialized 1 devices' switchd.log
