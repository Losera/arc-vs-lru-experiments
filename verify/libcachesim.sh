#!/usr/bin/env bash
# Fetch (once) and build libCacheSim at a pinned commit, outside the repository.
# usage: verify/libcachesim.sh      env: LCS_DIR (default ~/.cache/arc-vs-lru/libCacheSim)
set -euo pipefail
LCS_DIR=${LCS_DIR:-$HOME/.cache/arc-vs-lru/libCacheSim}
LCS_COMMIT=7f5efb5930ddb339cb72cc51ec31687b5ad172b2
if [ ! -d "$LCS_DIR/.git" ]; then
    mkdir -p "$(dirname "$LCS_DIR")"
    git clone --quiet https://github.com/1a1a11a/libCacheSim "$LCS_DIR" ||
        git clone --quiet https://github.com/cacheMon/libCacheSim "$LCS_DIR"
fi
cd "$LCS_DIR"
if [ "$(git rev-parse HEAD)" != "$LCS_COMMIT" ]; then
    git fetch --quiet origin
    git -c advice.detachedHead=false checkout --quiet "$LCS_COMMIT"
fi
# Tracked sources must be pristine: a locally edited checkout is not the pinned code.
if ! git diff --quiet HEAD -- libCacheSim CMakeLists.txt; then
    echo "libCacheSim checkout at $LCS_DIR has local modifications" >&2
    exit 1
fi
stamp=_build/.verify-commit
if [ ! -x _build/bin/cachesim ] || [ ! -x _build/bin/traceConv ] || [ ! -f _build/liblibCacheSim.a ] ||
    [ "$(cat "$stamp" 2>/dev/null)" != "$LCS_COMMIT" ]; then
    cmake -G Ninja -B _build -DENABLE_TESTS=OFF -DCMAKE_BUILD_TYPE=Release >_build.log 2>&1
    ninja -C _build cachesim traceConv >>_build.log 2>&1
    echo "$LCS_COMMIT" >"$stamp"
fi
echo "libCacheSim $LCS_COMMIT built in $LCS_DIR/_build"
