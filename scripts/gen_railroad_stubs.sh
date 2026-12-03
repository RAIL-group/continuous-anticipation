#!/usr/bin/env bash
# Regenerate typings/railroad/_bindings.pyi from the installed railroad extension.
# railroad's wheel ships the compiled module without its .pyi, so ty would see every C++ type
# (State, Fluent, Action, GroundedEffect, transition) as Unknown. Run after changing the pin.
set -euo pipefail
cd "$(dirname "$0")/.."
out="$(mktemp -d)"
uv run --with pybind11-stubgen python -m pybind11_stubgen railroad._bindings -o "$out" >/dev/null
mkdir -p typings/railroad
# Same post-processing as railroad's setup.py: drop the self-qualified module prefix.
sed 's/railroad\._bindings\.//g' "$out/railroad/_bindings.pyi" > typings/railroad/_bindings.pyi
rm -rf "$out"
echo "wrote typings/railroad/_bindings.pyi"
