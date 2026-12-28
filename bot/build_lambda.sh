#!/usr/bin/env bash
# Builds dist/bot.zip, the package of the bot's function: the locked dependencies and the bot's code.
# The binaries are for the Lambda runtime (Python 3.12, x86_64), whatever this machine runs.
# boto3 is left out: the runtime has it. pandas is not needed: the bot does not read the statements.
set -euo pipefail
cd "$(dirname "$0")/.."

build="$(mktemp -d)"
archive="$PWD/dist/bot.zip"
max_mb=250  # Lambda's limit for an unzipped package
mkdir -p dist

uv export --quiet --frozen --only-group bot-lambda --no-hashes --output-file "$build/requirements.txt" >/dev/null
uv pip install --quiet --target "$build/package" --python-version 3.12 --python-platform x86_64-manylinux_2_28 \
  --only-binary :all: --requirement "$build/requirements.txt"
cp -r bot budget_core db storage "$build/package/"

find "$build/package" -type f -name '*.pyc' -delete
# Lambda needs read access for everyone; mktemp makes the folder private.
chmod -R a+rX "$build/package"

size_mb=$(( $(du -sb "$build/package" | cut -f1) / 1048576 ))
if (( size_mb >= max_mb )); then
  echo "build_lambda: ${size_mb} MB unzipped, the limit is ${max_mb} MB" >&2
  exit 1
fi

(cd "$build/package" && python3 -m zipfile -c "$archive" ./*)
echo "dist/bot.zip: ${size_mb} MB unzipped, $(( $(stat -c %s "$archive") / 1048576 )) MB zipped"
