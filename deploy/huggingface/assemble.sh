#!/bin/sh
# Put together what the Hugging Face Space needs, in the folder given (default: space).
# Usage, from the repo root: sh deploy/huggingface/assemble.sh [folder]
set -eu
out="${1:-space}"
rm -rf "$out"
mkdir -p "$out/docker"
cp -r pyproject.toml uv.lock LICENSE src locales ui .streamlit "$out/"
cp docker/start-demo.sh "$out/docker/"
cat docker/Dockerfile deploy/huggingface/demo.Dockerfile > "$out/Dockerfile"
cp deploy/huggingface/README.md "$out/README.md"
find "$out" -name __pycache__ -type d -prune -exec rm -rf {} +
echo "Space ready in $out"
