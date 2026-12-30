#!/usr/bin/env bash
# Source this script on Linux x86-64 with a fresh tools directory.
set -euo pipefail
umask 077
tools_dir="${1:?Pass an external toolchain directory}"
mkdir -p "$tools_dir"
tools_dir="$(cd "$tools_dir" && pwd)"
install_archive() {
    local url="$1" digest="$2" dest="$3" path="$tools_dir/${1##*/}"
    if [[ ! -f "$path" ]]; then
        curl --proto '=https' --proto-redir '=https' -fsSL --retry 3 -o "$path.download" "$url"
        mv "$path.download" "$path"
    fi
    printf '%s  %s\n' "$digest" "$path" | sha256sum -c -
    mkdir "$tools_dir/$dest"
    tar -xzf "$path" -C "$tools_dir/$dest"
}
base=https://github.com/MarrowMC/marrow/releases/download/v0.3.26
install_archive "$base/marrow-v0.3.26-linux-x86_64.tar.gz" \
    60be4014cbe244145eea92ce2549eb478cfe778708497eca4dcefe744322c595 marrow
install_archive "$base/marrow-sdk-v0.3.26.tar.gz" \
    07f8c09daac77c173279cff10e680bcb9390b56281b2e5badd08269f6643ef59 sdk
install_archive https://github.com/anomalyco/blood/releases/download/v0.0.26/blood-0.0.26-linux-x86_64.tar.gz \
    48d8559540831112ae35d5699db990eec5176566eee8e3ac29505fd34e62c1e6 blood
export PATH="$tools_dir/marrow/bin:$tools_dir/blood:$PATH"
export MARROW_LIB="$tools_dir/marrow/lib/libmarrow.so" MARROW_SDK="$tools_dir/sdk"
export BLOOD_STD_STORE="$tools_dir/blood/std-store"
export BLOOD_CACHE_DIR="$tools_dir/cache" BLOOD_TOOLCHAIN=local BLOOD_TOOLCHAIN_AUTO=0 BLOOD_OFFLINE=1
mkdir -m 700 "$BLOOD_CACHE_DIR"
export BLOOD_CC="${BLOOD_CC:-$(command -v clang)}"
test -x "$BLOOD_CC"
marrow --version
blood --version
