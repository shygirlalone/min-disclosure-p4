#!/usr/bin/env bash
# Compile only, always into a new directory. No install or switch interaction.
set -e
here="$(cd "$(dirname "$0")" && pwd)"
: "${SDE:?Set SDE to an existing Tofino SDE directory}"
: "${OUT:?Set OUT to a new absolute path}"
[[ "$OUT" = /* && ! -e "$OUT" ]] || exit 2
mkdir -- "$OUT"
cd "$SDE"
source ./set_sde.bash
set -eo pipefail
cd "$OUT"
cp "$here/targets.txt" .
cp -r "$here/p4" ./sources
cp "$here/manifest.json" .
fail=0
while read -r n; do
  [[ "$n" =~ ^[a-z0-9_]+$ ]] || exit 2
  mkdir "$n"
  (
    cd "$n" || exit 1
    cmake "$SDE/p4studio/" -DCMAKE_INSTALL_PREFIX="$SDE_INSTALL" \
       -DCMAKE_MODULE_PATH="$SDE/cmake" -DP4_NAME="$n" \
       -DP4_PATH="$OUT/sources/$n.p4" >configure.log 2>&1 || exit 1
    make -j2 "$n" >compile.log 2>&1 || exit 1
    test -s "$n/tofino/pipe/logs/metrics.json"
  ) && echo "OK $n" || { echo "FAILED $n"; fail=1; }
done < targets.txt
exit "$fail"
