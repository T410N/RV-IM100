#!/usr/bin/env bash
# Build the current Sail RISC-V model (configurable memory map, reset PC = ELF
# entry) for the AAPG-vs-Sail comparison.  Uses its own opam switch, so the
# riscof-sail switch (Sail 0.18 + model 0.6, used by RISCOF) is untouched.
set -euo pipefail
SW=sail020; SRC=/home/khwl/sail-riscv; B=$SRC/build_sail020
echo ">>> opam update $(date +%T)"; opam update -y
if ! opam switch list -s | grep -qx $SW; then
  echo ">>> create switch $SW $(date +%T)"; opam switch create $SW ocaml-base-compiler.4.14.2 -y
fi
echo ">>> install sail $(cat $SRC/cmake/sail_required_version.txt) $(date +%T)"
opam install -y --switch=$SW "sail.$(cat $SRC/cmake/sail_required_version.txt)"
eval "$(opam env --switch=$SW --set-switch)"
sail --version
ulimit -s unlimited   # the Sail compiler overflows the default 8 MB stack on the full model
echo ">>> configure + build $(date +%T)"
cmake -S $SRC -B $B -G Ninja -DCMAKE_BUILD_TYPE=RelWithDebInfo
cmake --build $B --target sail_riscv_sim -j 8
ls -la $B/c_emulator/sail_riscv_sim
echo "SAIL_BUILD_OK $(git -C $SRC rev-parse --short HEAD) $(date +%T)"
