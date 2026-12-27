#!/usr/bin/env bash
# Builds dist/anonymize_statements.zip, the package of both functions: the locked dependencies, budget_core/ and ingestion/.
# The binaries are for the Lambda runtime (Python 3.12, x86_64), whatever this machine runs.
# boto3 is left out: the runtime has it.
set -euo pipefail
cd "$(dirname "$0")/.."

build="$(mktemp -d)"
archive="$PWD/dist/anonymize_statements.zip"
max_mb=250  # Lambda's limit for an unzipped package
mkdir -p dist

uv export --quiet --frozen --only-group ingestion --no-hashes --output-file "$build/requirements.txt" >/dev/null
uv pip install --quiet --target "$build/package" --python-version 3.12 --python-platform x86_64-manylinux_2_28 \
  --only-binary :all: --requirement "$build/requirements.txt"
cp -r budget_core ingestion "$build/package/"

# Not needed to write local Parquet: Arrow's cloud and network clients, headers and tests.
find "$build/package/pyarrow" -type f \
  \( -name 'libarrow_flight.so*' -o -name 'libarrow_s3.so*' -o -name 'libarrow_gcs.so*' -o -name 'libarrow_azure.so*' \
     -o -name '_flight*.so' -o -name '_s3fs*.so' -o -name '_gcsfs*.so' -o -name '_azurefs*.so' \
     -o -path '*/pyarrow/include/*' -o -path '*/pyarrow/tests/*' \) -delete
find "$build/package/pandas/tests" -type f -delete
find "$build/package" -type f -name '*.pyc' -delete
# Lambda needs read access for everyone; mktemp makes the folder private.
chmod -R a+rX "$build/package"

size_mb=$(( $(du -sb "$build/package" | cut -f1) / 1048576 ))
if (( size_mb >= max_mb )); then
  echo "build_lambda: ${size_mb} MB unzipped, the limit is ${max_mb} MB" >&2
  exit 1
fi

(cd "$build/package" && python3 -m zipfile -c "$archive" ./*)
echo "dist/anonymize_statements.zip: ${size_mb} MB unzipped, $(( $(stat -c %s "$archive") / 1048576 )) MB zipped"
