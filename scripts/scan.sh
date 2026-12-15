#!/usr/bin/env bash
# Scan an image with Trivy. Prints HIGH and CRITICAL findings, fails only on CRITICAL.
# Trivy runs from its own pinned image, so CI and a laptop run exactly the same scanner.
set -euo pipefail
IMAGE="${1:?usage: scripts/scan.sh IMAGE[:TAG]}"
TRIVY_IMAGE="${TRIVY_IMAGE:-aquasec/trivy:0.77.0}"
cd "$(dirname "$0")/.."

trivy() {
  MSYS_NO_PATHCONV=1 docker run --rm \
    -v /var/run/docker.sock:/var/run/docker.sock \
    -v trivy-cache:/root/.cache \
    -v "$(pwd)/.trivyignore:/.trivyignore:ro" \
    "$TRIVY_IMAGE" image --no-progress --timeout 20m --scanners vuln --ignorefile /.trivyignore "$@"
}

echo "== report: HIGH and CRITICAL (informational) =="
trivy --severity HIGH,CRITICAL --exit-code 0 "$IMAGE"
echo "== gate: CRITICAL =="
trivy --severity CRITICAL --exit-code 1 "$IMAGE"
echo "No CRITICAL vulnerabilities in $IMAGE"
