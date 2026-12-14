#!/bin/zsh
set -eu
cd "$(dirname "$0")"
export PATH="$PWD/.venv/bin:$PATH"
cmake -S aquasim_core -B build/native -G Ninja -DCMAKE_BUILD_TYPE=Release -DPython_EXECUTABLE="$PWD/.venv/bin/python"
cmake --build build/native --parallel 3
ctest --test-dir build/native --output-on-failure
cmake --install build/native --prefix "$PWD"
