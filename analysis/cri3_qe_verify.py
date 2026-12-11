"""Verify that the pinned QE executable initializes all four dry-run inputs."""

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from analysis.cri3_qe_dry_run import build_output, write_output

QE_SHA256 = "38f0204a405f25f7b6375439380ba2dc44f3436d0ee066fe37161a50971f975b"
CPU_ENV = {
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "HWLOC_COMPONENTS": "-cuda,-nvml,-rsmi,-opencl,-levelzero",
    "UCX_MODULES": "",
    "UCX_TLS": "self,tcp",
    "FI_PROVIDER": "tcp",
    "MPIR_CVAR_ENABLE_GPU": "0",
}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect_log(text):
    return {
        "qe_7_6": bool(re.search(r"Program PWSCF v\.7\.6\b", text)),
        "initialization_written": "Writing config-init" in text,
        "job_done": len(re.findall(r"^\s*JOB DONE\.\s*$", text, re.M)) == 1,
        "sixteen_atoms": bool(re.search(r"number of atoms/cell\s*=\s*16\b", text)),
        "expected_hubbard_projector": bool(re.search(r"Hubbard projectors:\s*ortho-atomic", text)),
        "scf_result_absent": not re.search(
            r"^\s*!\s*total energy\s*=|convergence has been achieved", text, re.M | re.I
        ),
    }


def verify(pw, pseudos, out, timeout):
    pw = pw.resolve(strict=True)
    if sha256(pw) != QE_SHA256:
        raise ValueError("pw.x does not match the reviewed QE 7.6 Linux x86-64 executable")
    manifest, decks, extras = build_output(pseudos)
    write_output(out, {**decks, **extras})
    out = out.resolve(strict=True)
    no_ucx_plugins = out / "empty-ucx-plugin-dir"
    no_ucx_plugins.mkdir()
    env = {**os.environ, **CPU_ENV, "UCX_MODULE_DIR": str(no_ucx_plugins)}
    rows = []
    for job in manifest["jobs"]:
        cwd = out / job["path"]
        deck = out / job["deck"]
        if sha256(deck) != job["deck_sha256"]:
            raise ValueError(f"{job['name']}: input bytes differ from the generated dry-run deck")
        status = "completed"
        with (cwd / "stdout.log").open("xb") as stdout, (cwd / "stderr.log").open("xb") as stderr:
            process = subprocess.Popen([str(pw), "-in", "input.in"], cwd=cwd,
                                       stdin=subprocess.DEVNULL, env=env, stdout=stdout, stderr=stderr)
            try:
                exit_code = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                status = "timeout"
                process.kill()
                try:
                    exit_code = process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    status = "timeout-kill-pending"
                    exit_code = None
        text = (cwd / "stdout.log").read_text(encoding="utf-8", errors="replace")
        markers = inspect_log(text)
        row = {
            "name": job["name"],
            "deck_sha256": job["deck_sha256"],
            "stdout_sha256": sha256(cwd / "stdout.log"),
            "stderr_sha256": sha256(cwd / "stderr.log"),
            "status": status,
            "exit_code": exit_code,
            "checks": markers,
            "passed": status == "completed" and exit_code == 0 and all(markers.values()),
        }
        rows.append(row)
        if status == "timeout-kill-pending":
            break
    result = {
        "schema": "babe-cri3-qe-initialization-check/1",
        "manifest_sha256": sha256(out / "manifest.json"),
        "qe_executable_sha256": QE_SHA256,
        "jobs": rows,
        "passed": len(rows) == 4 and all(row["passed"] for row in rows),
    }
    (out / "initialization.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                                             encoding="utf-8")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pw", type=Path, required=True)
    parser.add_argument("--pseudos", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=30)
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    try:
        result = verify(args.pw, args.pseudos, args.out, args.timeout)
    except (OSError, ValueError) as error:
        parser.exit(2, f"QE initialization check: {error}\n")
    for row in result["jobs"]:
        print(f"{row['name']}: {'initialized' if row['passed'] else row['status'] + ' (not verified)'}")
    print(args.out / "initialization.json")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
