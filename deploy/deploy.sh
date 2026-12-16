#!/usr/bin/env bash
# Build the H910P custom firmware in Docker and (optionally) flash it to an NMC.
# Run on the Docker host (dockeradm) from a checkout of this repository:
#   deploy/deploy.sh build            build + test, never touches the card
#   deploy/deploy.sh flash            flash the last built image (asks for the card password)
#   deploy/deploy.sh all              build, then flash
# Config: deploy/deploy.env (see deploy.env.example). The card password is only ever typed at the prompt.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${DEPLOY_ENV:-$ROOT/deploy/deploy.env}"
IMAGE_TAG="h910p-build:local"
BIN_NAME="H910P_01.18.0005_INSTRUMENT_PANEL_EXPERIMENTAL.bin"
SUCCESS_TEXT="SUCCESS : Firmware was successfully written in FLASH"

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
say() { printf '\n== %s\n' "$*"; }

[[ -f "$ENV_FILE" ]] || die "Missing $ENV_FILE (copy deploy/deploy.env.example and edit it)"
# shellcheck disable=SC1090
source "$ENV_FILE"
[[ "$DELL_ZIP" = /* ]] || DELL_ZIP="$ROOT/${DELL_ZIP#./}"
DELL_ZIP_URL="${DELL_ZIP_URL:-https://dl.dell.com/FOLDER01892886M/1/NMC_Firmware_01_18_0005_X2JYN.zip}"
: "${NMC_HOST:?}" "${NMC_USER:?}" "${DELL_ZIP:?}" "${DELL_ZIP_SHA256:?}" "${MAX_IMAGE_BYTES:?}"
command -v docker >/dev/null || die "docker is required on this host"

build() {
  if [[ ! -f "$DELL_ZIP" ]]; then
    [[ -n "${DELL_ZIP_URL:-}" ]] || die "Dell archive not found at $DELL_ZIP and DELL_ZIP_URL is not set in $ENV_FILE"
    say "Downloading the Dell archive on this host"
    mkdir -p "$(dirname "$DELL_ZIP")"
    curl -fL --retry 3 -A 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36' \
      -e 'https://www.dell.com/' -H 'Accept: application/octet-stream' ${DELL_ZIP_TOKEN:+-H "Authorization: Bearer $DELL_ZIP_TOKEN"} -o "$DELL_ZIP.part" "$DELL_ZIP_URL" || { rm -f "$DELL_ZIP.part"; die "Download failed from DELL_ZIP_URL (check the URL and DELL_ZIP_TOKEN)"; }
    mv "$DELL_ZIP.part" "$DELL_ZIP"
  fi
  printf '%s  %s\n' "$DELL_ZIP_SHA256" "$DELL_ZIP" | sha256sum -c - >/dev/null || die "Dell archive SHA-256 does not match Dell's published value"
  mkdir -p "$ROOT/originals" "$ROOT/build" "$ROOT/dist"
  [[ "$DELL_ZIP" -ef "$ROOT/originals/NMC_Firmware_01_18_0005_X2JYN.zip" ]] || install -m 0644 "$DELL_ZIP" "$ROOT/originals/NMC_Firmware_01_18_0005_X2JYN.zip"

  say "Building toolchain image"
  docker build -q -t "$IMAGE_TAG" -f "$ROOT/deploy/Dockerfile" "$ROOT" >/dev/null

  say "Running tests and building firmware (offline, does not contact the card)"
  docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -v "$ROOT:/work" -w /work "$IMAGE_TAG" bash -ec '
    python3 -m unittest test_auth_credentials.py
    node test_session_restore.js
    node test_schema_contract.js
    python3 build_native.py > build/build.log
    tail -n 40 build/build.log'

  local bin="$ROOT/build/$BIN_NAME"
  [[ -f "$bin" ]] || die "Build did not produce $BIN_NAME"
  local size sha rev
  size=$(wc -c < "$bin"); sha=$(sha256sum "$bin" | cut -d' ' -f1)
  rev=$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo local)
  (( size <= MAX_IMAGE_BYTES )) || die "Image is $size bytes, above Dell's $MAX_IMAGE_BYTES limit"
  grep -q 'terser not found' "$ROOT/build/build.log" && die "terser was not used; the image is not the intended build"
  cp "$bin" "$ROOT/dist/H910P_Custom_UI_${rev}.bin"
  printf '%s  H910P_Custom_UI_%s.bin\n' "$sha" "$rev" > "$ROOT/dist/H910P_Custom_UI_${rev}.bin.sha256"
  printf '%s\n' "$ROOT/dist/H910P_Custom_UI_${rev}.bin" > "$ROOT/dist/.last"
  say "Built $size bytes, SHA-256 $sha"
  echo "Image: dist/H910P_Custom_UI_${rev}.bin (limit $MAX_IMAGE_BYTES)"
}

curl_in_docker() { docker run --rm -i -v "$ROOT/dist:/dist" "$IMAGE_TAG" curl "$@"; }

flash() {
  [[ -f "$ROOT/dist/.last" ]] || die "No built image; run: deploy/deploy.sh build"
  local bin base size
  bin="$(cat "$ROOT/dist/.last")"; base="$(basename "$bin")"
  [[ -f "$bin" ]] || die "Missing $bin"
  (cd "$ROOT/dist" && sha256sum -c "$base.sha256" >/dev/null) || die "Image checksum mismatch"
  size=$(wc -c < "$bin"); (( size <= MAX_IMAGE_BYTES )) || die "Image too large"

  say "Checking the card at $NMC_HOST"
  curl -sS --connect-timeout 10 -o /dev/null "http://$NMC_HOST/default.htm" || die "Cannot reach http://$NMC_HOST from this host"
  local pass cfg
  read -r -p "Username for $NMC_HOST [$NMC_USER]: " u; NMC_USER="${u:-$NMC_USER}"
  read -r -s -p "Password for $NMC_USER@$NMC_HOST: " pass; echo
  # curl config strings treat backslash and double quote specially
  cfg=$(printf 'user = "%s:%s"\n' "${NMC_USER//\\/\\\\}" "$(printf '%s' "$pass" | sed 's/\\/\\\\/g; s/"/\\"/g')")
  local code
  code=$(printf '%s' "$cfg" | docker run --rm -i "$IMAGE_TAG" curl -sS -K - --http1.0 --connect-timeout 10 -o /dev/null -w '%{http_code}' "http://$NMC_HOST/app_upload.htm") || die "Authentication probe failed"
  [[ "$code" == 200 ]] || die "Card returned HTTP $code for /app_upload.htm (401 = wrong login; otherwise enable 'Firmware upgrade' on the card). Not flashing."

  cat <<MSG

About to flash $base ($size bytes) to $NMC_HOST. This is EXPERIMENTAL firmware.
The card restarts. Recovery if it does not come back is the serial Settings port (docs/serial-settings-port.md).
MSG
  read -r -p "Type the card address ($NMC_HOST) to continue: " answer
  [[ "$answer" == "$NMC_HOST" ]] || die "Not confirmed. Nothing was sent."

  say "Uploading"
  local out="$ROOT/dist/upload-$(date +%Y%m%d-%H%M%S)"
  printf '%s' "$cfg" | docker run --rm -i -v "$ROOT/dist:/dist" "$IMAGE_TAG" curl -sS -K - --http1.0 --basic \
    --header 'Expect:' --header 'Connection: close' --connect-timeout 15 --max-time 300 \
    --form "file=@/dist/${base};filename=Dell_nmc_01_18_0005.bin;type=application/octet-stream" \
    --dump-header "/dist/$(basename "$out")-headers.txt" --output "/dist/$(basename "$out")-response.html" \
    --write-out '\nHTTP Status: %{http_code}\nBytes Sent: %{size_upload}\n' "http://$NMC_HOST/Forms/app_upload_1" || echo "(upload connection ended early; checking card status)"
  unset pass cfg

  say "Waiting for the card (up to 5 minutes)"
  local i up=0
  for i in $(seq 1 60); do
    if curl -sS --connect-timeout 3 -o /dev/null "http://$NMC_HOST/default.htm" 2>/dev/null; then up=1; (( i > 6 )) && break; fi
    sleep 5
  done
  (( up )) || die "Card did not answer after the upload. Use the serial Settings port to recover."
  echo "Card is answering. Verify in a private browser window:"
  echo "  http://$NMC_HOST/app_upload.htm  -> must show: $SUCCESS_TEXT"
  echo "  http://$NMC_HOST/default.htm     -> sign in, check dashboard, Network and Access pages"
  grep -q "$SUCCESS_TEXT" "$out-response.html" 2>/dev/null && echo "Upload response contained the Dell success message." || echo "Upload response did not contain the success message; a 302 alone is NOT confirmation."
}

case "${1:-}" in
  build) build ;;
  flash) flash ;;
  all)   build; flash ;;
  *) die "usage: $0 {build|flash|all}" ;;
esac
