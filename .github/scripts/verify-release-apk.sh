#!/usr/bin/env bash
set -euo pipefail

apk=${1:?APK path required}
minimum=${2:-147} # Build #47 had versionCode 147.
expected=${XP_ANDROID_CERT_SHA256:-}
expected=${expected//:/}
expected=${expected,,}
[[ "$expected" =~ ^[0-9a-f]{64}$ ]] || { echo "Configure the known production certificate SHA-256" >&2; exit 1; }
[[ "$minimum" =~ ^(0|[1-9][0-9]*)$ ]] || exit 1
[[ -f "$apk" ]] || { echo "APK is missing: $apk" >&2; exit 1; }

sdk=${ANDROID_SDK_ROOT:-${ANDROID_HOME:-}}
: "${sdk:?Android SDK is required}"
build_tools=$(find "$sdk/build-tools" -mindepth 1 -maxdepth 1 -type d -printf '%f\n' | grep -E '^[0-9]+\.[0-9]+\.[0-9]+$' | sort -V | tail -1)
tools="$sdk/build-tools/$build_tools"
certs=$("$tools/apksigner" verify --print-certs "$apk")
actual=$(sed -nE 's/^Signer #[0-9]+ certificate SHA-256 digest: ([0-9a-fA-F]+)$/\1/p' <<< "$certs")
if [[ "${actual,,}" != "$expected" ]] || grep -Eqi '^Signer #[0-9]+ certificate DN:.*CN=Android Debug(,|$)' <<< "$certs"; then
  echo 'APK is not signed solely by the pinned release certificate' >&2
  exit 1
fi

badging=$("$tools/aapt2" dump badging "$apk")
package=$(sed -nE "s/^package: name='([^']+)' versionCode='([0-9]+)'.*/\1/p" <<< "$badging")
version=$(sed -nE "s/^package: name='[^']+' versionCode='([0-9]+)'.*/\1/p" <<< "$badging")
if [[ "$package" != com.expresphone.app || ! "$version" =~ ^[1-9][0-9]{0,9}$ ]] ||
   grep -q '^application-debuggable' <<< "$badging" ||
   (( version <= minimum || version > 2100000000 )); then
  echo 'APK has an unexpected package, debug flag, or versionCode' >&2
  exit 1
fi
printf '%s\n' "$version"
