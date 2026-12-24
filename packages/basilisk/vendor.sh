#!/usr/bin/env bash
# Refreshes vendor/ with exactly the upstream files the build needs, unmodified.
#   ./vendor.sh BASILISK_CHECKOUT EIGEN_SOURCE MUJOCO_PACKAGE
# After changing versions, update vendor/README.md and rerun every test: Basilisk's C++ is not a
# stable interface.
set -euo pipefail
cd "$(dirname "$0")"
basilisk=$(cd "$1" && pwd -P) eigen=$(cd "$2" && pwd -P) mujoco=$(cd "$3" && pwd -P)
sources=$(sed 's/#.*//' vendor/sources.txt)
rm -rf vendor/basilisk vendor/eigen
mkdir -p vendor/basilisk vendor/eigen
{
    for f in $sources; do
        case $f in *.c) cc=clang flags= ;; *) cc=clang++ flags=-std=c++20 ;; esac
        $cc $flags -MM -w -I"$basilisk/src" -isystem "$eigen" -isystem "$mujoco/include" "$basilisk/src/$f"
    done
    clang++ -std=c++20 -MM -w -I"$basilisk/src" -isystem "$eigen" -isystem "$mujoco/include" cpp/*.cpp
} | tr ' ' '\n' | grep "^$basilisk/" | while read -r f; do
    echo "$(cd "$(dirname "$f")" && pwd -P)/$(basename "$f")"
done | sort -u | while read -r f; do
    to=vendor/basilisk/${f#"$basilisk"/}
    mkdir -p "$(dirname "$to")"
    cp "$f" "$to"
done
cp "$basilisk/LICENSE" vendor/basilisk/
# Whole, because which files Eigen needs depends on the processor.
cp -R "$eigen/Eigen" "$eigen"/COPYING.* vendor/eigen/
