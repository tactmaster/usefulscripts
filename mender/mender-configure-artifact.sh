#!/bin/sh
# Build a signed mender-configure Artifact, equivalent to the one the Mender
# server generates when you apply a configuration from the UI
# (mender-server deployments app.go GenerateConfigurationImage), but signed so
# devices with ArtifactVerifyKey(s) set will accept it. Without -k it builds
# an unsigned one, like the server's, e.g. to deploy as a normal release.
#
# Upload it and deploy it like any other Artifact. The device reports the
# applied config back, so it still shows in the UI's Configuration tab, as
# long as it is within the server limits (100 keys, keys and values of at most
# 4096 characters).
#
# Notes:
# - The config must be a flat JSON object of string values (deviceconfig API).
# - It REPLACES the whole device config; include every key, not just changes.

set -eu

usage() {
    # Help on request goes to stdout; usage errors go to stderr.
    [ "${1:-2}" -eq 0 ] || exec 1>&2
    cat <<EOF
Usage: $(basename "$0") -c CONFIG.json -t DEVICE_TYPE [-t DEVICE_TYPE...] [-k PRIVATE_KEY] [-n NAME] [-o OUT]

  -c  config JSON file (flat object, string values only)
  -t  compatible device type (repeatable)
  -k  private signing key (PEM; RSA, ECDSA or ED25519); omit for unsigned
  -n  artifact name (default: configure-<UTC timestamp>)
  -o  output file (default: <name>.mender)
  -K  public key: verify the result after writing (optional)
EOF
    exit "${1:-2}"
}

CONFIG= KEY= NAME= OUT= PUBKEY= DEVICE_ARGS=
while getopts "c:t:k:n:o:K:h" opt; do
    case "$opt" in
        c) CONFIG=$OPTARG ;;
        t) DEVICE_ARGS="$DEVICE_ARGS --compatible-types $OPTARG" ;;
        k) KEY=$OPTARG ;;
        n) NAME=$OPTARG ;;
        o) OUT=$OPTARG ;;
        K) PUBKEY=$OPTARG ;;
        h) usage 0 ;;
        *) usage ;;
    esac
done

[ -n "$CONFIG" ] && [ -n "$DEVICE_ARGS" ] || usage
if [ -n "$PUBKEY" ] && [ -z "$KEY" ]; then
    echo "error: -K needs -k; an unsigned Artifact has no signature to check" >&2
    exit 2
fi
for bin in mender-artifact jq; do
    command -v "$bin" >/dev/null || { echo "error: $bin not found" >&2; exit 1; }
done
[ -r "$CONFIG" ] || { echo "error: cannot read $CONFIG" >&2; exit 1; }
if [ -n "$KEY" ]; then
    [ -r "$KEY" ] || { echo "error: cannot read $KEY" >&2; exit 1; }
    set -- -k "$KEY"
else
    set --
fi

if ! jq -e 'type == "object" and all(.[]; type == "string")' "$CONFIG" >/dev/null 2>&1; then
    echo "error: $CONFIG must be a flat JSON object with string values only" >&2
    echo "       (e.g. {\"timezone\": \"Europe/Oslo\", \"port\": \"8080\"})" >&2
    exit 1
fi

NAME=${NAME:-configure-$(date -u +%Y%m%dT%H%M%SZ)}
OUT=${OUT:-$NAME.mender}

if [ -z "$KEY" ]; then
    echo "warning: no -k given, building an UNSIGNED Artifact; devices with ArtifactVerifyKey(s) set will reject it" >&2
fi

# shellcheck disable=SC2086 # DEVICE_ARGS is intentionally word-split
mender-artifact --compression none write module-image \
    -T mender-configure \
    -n "$NAME" \
    $DEVICE_ARGS \
    -m "$CONFIG" \
    --no-default-software-version \
    --no-default-clears-provides \
    --provides "data-partition.mender-configure.version:$NAME" \
    --clears-provides "data-partition.mender-configure.*" \
    "$@" \
    -o "$OUT"

echo "wrote $OUT"

if [ -n "$PUBKEY" ]; then
    mender-artifact validate -k "$PUBKEY" "$OUT"
fi
