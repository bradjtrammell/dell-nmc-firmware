#!/usr/bin/env bash
# Build the H910P custom firmware in Docker and (optionally) flash it to an NMC.
# Run on the Docker host (dockeradm) from a checkout of this repository:
#   deploy/deploy.sh build            build + test, never touches the card
#   deploy/deploy.sh flash            flash the last built image (asks for the card password)
#   deploy/deploy.sh verify           read-only check of last built image against live card
#   deploy/deploy.sh all              build, then flash
# Config: deploy/deploy.env (see deploy.env.example). The card password is only ever typed at the prompt.
set -Eeuo pipefail
umask 077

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
    node test_redesign_contract.js
    node test_config_write_contract.js
    node test_access_editor.js
    node test_update_discovery.js
    python3 -m unittest test_packer_capacity.py test_asset_codec.py test_js_assembly.py test_live_ui_verification.py test_deploy_wait.py test_access_inventory.py
    python3 build_native.py > build/build.log 2>&1 || { cat build/build.log; exit 1; }
    tail -n 40 build/build.log
    python3 -m unittest test_native_entry.py test_final_firmware_assets.py -v'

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

prepare_image() {
  [[ -f "$ROOT/dist/.last" ]] || die "No built image; run: deploy/deploy.sh build"
  command -v curl >/dev/null && command -v base64 >/dev/null || die "curl and base64 are required on this host"
  bin="$(cat "$ROOT/dist/.last")"; base="$(basename "$bin")"
  [[ -f "$bin" ]] || die "Missing $bin"
  (cd "$ROOT/dist" && sha256sum -c "$base.sha256" >/dev/null) || die "Image checksum mismatch"
  size=$(wc -c < "$bin"); (( size <= MAX_IMAGE_BYTES )) || die "Image too large"

}

card_login() {
  say "Checking the card at $NMC_HOST"
  local base_code
  base_code=$(curl -sS --noproxy '*' --http1.0 --connect-timeout 10 --max-time 15 -o /dev/null -w '%{http_code}' "http://$NMC_HOST/app_upload.htm") || die "Cannot reach http://$NMC_HOST from this host"
  echo "Without a login the card answers HTTP $base_code (401 is expected)."

  # The login travels as an explicit Authorization header (the same way the UI sends it), kept in a private temp file.
  local u pass code
  read -r -p "Username for $NMC_HOST [$NMC_USER]: " u; NMC_USER="${u:-$NMC_USER}"
  read -r -s -p "Password for $NMC_USER@$NMC_HOST: " pass; echo
  mkdir -p "$ROOT/build"
  PRIVATE_DIR=$(mktemp -d "$ROOT/build/.verify.XXXXXX")
  trap 'rm -rf -- "$PRIVATE_DIR"' EXIT
  hdr="$PRIVATE_DIR/auth-header"
  printf 'Authorization: Basic %s\n' "$(printf '%s:%s' "$NMC_USER" "$pass" | base64 -w0)" > "$hdr"
  unset pass
  code=$(curl -sS --noproxy '*' --http1.0 --connect-timeout 10 --max-time 15 -H "@$hdr" -D "$ROOT/dist/probe-headers.txt" -o /dev/null -w '%{http_code}' "http://$NMC_HOST/app_upload.htm") || die "Authentication probe failed to connect"
  if [[ "$code" != 200 ]]; then
    echo "Card answered HTTP $code to the login for user '$NMC_USER'. Response headers:"; sed 's/\r$//' "$ROOT/dist/probe-headers.txt"
    die "Login not accepted by the card. Not flashing. (User names are case-sensitive and limited to 10 characters on this card.)"
  fi
  echo "Login accepted."
}

verify_live() {
  local paths path code live
  live=$(mktemp -d "$PRIVATE_DIR/live.XXXXXX") || return 1
  paths=$(docker run --rm --network none -u "$(id -u):$(id -g)" -v "$ROOT:/work:ro" -w /work "$IMAGE_TAG" python3 tools/verify_live_ui.py plan "/work/dist/$base" </dev/null) || return 1
  say "Checking Dell FLASH status page (read only)"
  code=$(curl -sS --compressed --noproxy '*' --http1.0 --connect-timeout 5 --max-time 15 -H "@$hdr" -H 'Cache-Control: no-cache' -o "$PRIVATE_DIR/flash-status.htm" -w '%{http_code}' "http://$NMC_HOST/app_upload.htm") || code=000
  if [[ "$code" == 200 ]] && grep -Fq "$SUCCESS_TEXT" "$PRIVATE_DIR/flash-status.htm"; then
    echo "Dell reports successful FLASH write."
  else
    echo "Dell FLASH status: HTTP $code; explicit success text not present."
  fi
  if [[ "$code" != 200 ]]; then
    return 1
  fi
  say "Checking all live UI resources (read only)"
  while IFS= read -r path; do
    mkdir -p "$(dirname "$live$path")"
    code=$(curl -sS --compressed --noproxy '*' --http1.0 --connect-timeout 5 --max-time 15 -H "@$hdr" -H 'Cache-Control: no-cache' -o "$live$path" -w '%{http_code}' "http://$NMC_HOST$path" </dev/null) || code=000
    if [[ "$code" != 200 ]]; then
      echo "HTTP $code: $path; capture interrupted, will not compare partial resources."
      rm -f "$live$path"
      return 1
    fi
  done <<< "$paths"
  if ! docker run --rm --network none -u "$(id -u):$(id -g)" -v "$ROOT:/work:ro" -w /work "$IMAGE_TAG" python3 tools/verify_live_ui.py compare "/work/dist/$base" "/work/build/$(basename "$PRIVATE_DIR")/$(basename "$live")" </dev/null; then
    return 1
  fi
  echo "Live UI matches the verified firmware image."
  echo "Management: http://$NMC_HOST/default.htm (use a private window or hard refresh)"
  echo "Flash status: http://$NMC_HOST/app_upload.htm"
}

verify() {
  prepare_image
  card_login
  verify_live || die "Live image not confirmed; no firmware was uploaded. Do not reflash blindly."
}

wait_for_live() {
  local deadline=$((SECONDS + 600)) attempt=0
  say "Waiting for the exact new firmware (10-minute retry window)"
  while (( SECONDS < deadline )); do
    attempt=$((attempt + 1))
    echo "Live verification attempt $attempt"
    if verify_live; then return 0; fi
    if (( SECONDS >= deadline )); then break; fi
    echo "New firmware not confirmed yet; waiting 15 seconds before rechecking."
    sleep 15
  done
  die "Live UI verification timed out. No automatic reflash attempted. Run deploy/deploy.sh verify after the card returns."
}

flash() {
  prepare_image
  card_login
  local answer code
  cat <<MSG

About to flash $base ($size bytes) to $NMC_HOST. This is EXPERIMENTAL firmware.
The card restarts. Recovery if it does not come back is the serial Settings port (docs/serial-settings-port.md).
If the card refuses the upload with 401 although the login worked above, open http://$NMC_HOST/set_net.htm and check that Network Settings > Firmware Upload is Enabled.
MSG
  read -r -p "Confirm flash target [$NMC_HOST] (Enter to accept; type cancel to abort): " answer || die "Not confirmed. Nothing was sent."
  [[ "${answer:-$NMC_HOST}" == "$NMC_HOST" ]] || die "Not confirmed. Nothing was sent."

  say "Uploading"
  local out="$ROOT/dist/upload-$(date +%Y%m%d-%H%M%S)"
  curl -sS --noproxy '*' --http1.0 -H "@$hdr" --header 'Expect:' --header 'Connection: close' --connect-timeout 15 --max-time 300 \
    --form "file=@${bin};filename=Dell_nmc_01_18_0005.bin;type=application/octet-stream" \
    --dump-header "$out-headers.txt" --output "$out-response.html" \
    --write-out '\nHTTP Status: %{http_code}\nBytes Sent: %{size_upload}\n' "http://$NMC_HOST/Forms/app_upload_1" || echo "(upload connection ended early; checking card status)"

  # A 302 or early HTTP 200 may precede the actual delayed reboot.
  # Wait for the exact new payload, not merely a responding web server.
  wait_for_live

}

case "${1:-}" in
  build) build ;;
  flash) flash ;;
  verify) verify ;;
  all)   build; flash ;;
  *) die "usage: $0 {build|flash|verify|all}" ;;
esac
