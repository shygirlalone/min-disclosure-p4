#!/usr/bin/env bash
# Compile only. No installation, process restart, port setup or pipeline swap.
set -e
here="$(cd "$(dirname "$0")" && pwd)"
cd "${SDE:-/root/bf-sde-9.10.0}"
source ./set_sde.bash
set -euo pipefail
build="${BUILD_DIR:-$SDE/build_week5_plus}"
mkdir -p "$build"
cd "$build"
cp "$here/plus.p4" "$build/week5_plus.p4"
cmake "$SDE/p4studio/" -DCMAKE_INSTALL_PREFIX="$SDE_INSTALL" \
    -DCMAKE_MODULE_PATH="$SDE/cmake" -DP4_NAME=week5_plus \
    -DP4_PATH="$build/week5_plus.p4" 2>&1 | tee configure.log
make -j4 week5_plus 2>&1 | tee compile.log
find . -type f \( -name resources.json -o -name context.json -o -name '*.conf' \)
