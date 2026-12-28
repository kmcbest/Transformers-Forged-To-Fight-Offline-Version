#!/usr/bin/env python3
"""Cross-compile server_go for Windows x64, Android ARM64, Android ARMv7 (32-bit), and Android x86_64."""
import argparse
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

REPO = Path(__file__).resolve().parent.parent
GO_SRC = REPO / "server_go"
OUT_ROOT = REPO / "build" / "go_server"
WIN_OUT = OUT_ROOT / "win-amd64" / "tftf_server.exe"
ANDROID_OUT = OUT_ROOT / "android-arm64" / "libtftf_server.so"
ANDROID_ARMV7_OUT = OUT_ROOT / "android-armv7" / "libtftf_server.so"
ANDROID_X64_OUT = OUT_ROOT / "android-x64" / "libtftf_server_x64.so"


def find_go_bin() -> str:
    found = shutil.which("go")
    if found:
        return found
    candidates = [
        Path(r"C:\Program Files\Go\bin\go.exe"),
        Path.home() / "go" / "bin" / "go.exe",
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    raise FileNotFoundError("go executable not found in PATH or C:\\Program Files\\Go\\bin\\go.exe")


def run_go(go_bin: str, args: list[str], extra_env: dict[str, str] | None = None) -> None:
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    cmd = [go_bin, *args]
    print(">", " ".join(cmd), f"({extra_env})" if extra_env else "")
    subprocess.check_call(cmd, cwd=GO_SRC, env=env)


def verify_static_elf(path: Path, expected_machine: int, arch_label: str, elf_class: int = 2) -> None:
    data = path.read_bytes()
    min_hdr = 64 if elf_class == 2 else 52
    if len(data) < min_hdr or data[:4] != b"\x7fELF":
        raise RuntimeError(f"{path} is not an ELF binary")
    ei_class, ei_data = data[4], data[5]
    if ei_class != elf_class or ei_data != 1:
        raise RuntimeError(f"{path} expected ELF{'64' if elf_class == 2 else '32'} LSB, got class={ei_class} data={ei_data}")
    e_type, e_machine = struct.unpack_from("<HH", data, 16)
    if e_machine != expected_machine:
        raise RuntimeError(f"{path} expected {arch_label} ({expected_machine}), got {e_machine}")
    if elf_class == 2:
        e_phoff = struct.unpack_from("<Q", data, 32)[0]
        e_phentsize, e_phnum = struct.unpack_from("<HH", data, 54)
    else:
        e_phoff = struct.unpack_from("<I", data, 28)[0]
        e_phentsize, e_phnum = struct.unpack_from("<HH", data, 42)
    has_interp = False
    for i in range(e_phnum):
        p_type = struct.unpack_from("<I", data, e_phoff + i * e_phentsize)[0]
        if p_type == 3:  # PT_INTERP
            has_interp = True
            break
    if has_interp:
        raise RuntimeError(f"{path} contains PT_INTERP (not statically linked)")
    bits = "64" if elf_class == 2 else "32"
    print(f"Verified ELF{bits} LSB {arch_label} static binary: {path} ({len(data) / 1048576:.2f} MB, type={e_type})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Go TFTF server binaries.")
    parser.add_argument("--test", action="store_true", help="Run `go test ./...` before building")
    parser.add_argument("--target", choices=("all", "win", "android"), default="all")
    args = parser.parse_args()

    go_bin = find_go_bin()
    run_go(go_bin, ["version"])

    if args.test:
        run_go(go_bin, ["test", "-v", "./..."])

    if args.target in ("all", "win"):
        WIN_OUT.parent.mkdir(parents=True, exist_ok=True)
        run_go(
            go_bin,
            ["build", "-trimpath", "-ldflags=-s -w", "-o", str(WIN_OUT), "./cmd/tftf-server"],
            {"GOOS": "windows", "GOARCH": "amd64", "CGO_ENABLED": "0"},
        )
        print(f"Built Win64 binary: {WIN_OUT} ({WIN_OUT.stat().st_size / 1048576:.2f} MB)")

    if args.target in ("all", "android"):
        ANDROID_OUT.parent.mkdir(parents=True, exist_ok=True)
        run_go(
            go_bin,
            ["build", "-trimpath", "-ldflags=-s -w", "-o", str(ANDROID_OUT), "./cmd/tftf-server"],
            {"GOOS": "linux", "GOARCH": "arm64", "CGO_ENABLED": "0"},
        )
        verify_static_elf(ANDROID_OUT, 183, "AArch64", elf_class=2)

        ANDROID_ARMV7_OUT.parent.mkdir(parents=True, exist_ok=True)
        run_go(
            go_bin,
            ["build", "-trimpath", "-ldflags=-s -w", "-o", str(ANDROID_ARMV7_OUT), "./cmd/tftf-server"],
            {"GOOS": "linux", "GOARCH": "arm", "GOARM": "7", "CGO_ENABLED": "0"},
        )
        verify_static_elf(ANDROID_ARMV7_OUT, 40, "ARMv7", elf_class=1)

        ANDROID_X64_OUT.parent.mkdir(parents=True, exist_ok=True)
        run_go(
            go_bin,
            ["build", "-trimpath", "-ldflags=-s -w", "-o", str(ANDROID_X64_OUT), "./cmd/tftf-server"],
            {"GOOS": "linux", "GOARCH": "amd64", "CGO_ENABLED": "0"},
        )
        verify_static_elf(ANDROID_X64_OUT, 62, "x86_64", elf_class=2)


if __name__ == "__main__":
    main()
