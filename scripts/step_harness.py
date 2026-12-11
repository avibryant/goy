#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MASTER = os.environ.get("GOY_MASTER_PROBLEMS", os.path.join(ROOT, "benchmarks", "problems.json"))
ONLINE_DIR = os.path.join(ROOT, "experiments", "online")
ACTIVE_PROBS = os.path.join(ONLINE_DIR, "active_problems.json")
CORPUS = os.path.join(ONLINE_DIR, "corpus.goy")
SNAP_DIR = os.path.join(ONLINE_DIR, "snapshots")
HISTORY = os.path.join(ONLINE_DIR, "history.json")
GOY_BIN = os.path.join(ROOT, "goy")


def load_master():
    with open(MASTER, "r") as f:
        return json.load(f)


def cmd_init():
    os.makedirs(SNAP_DIR, exist_ok=True)
    if not os.path.exists(CORPUS):
        with open(CORPUS, "w") as f:
            f.write("# === Dictionary ===\n# (empty)\n\n# === Solutions ===\n")
    with open(HISTORY, "w") as f:
        json.dump([], f, indent=2)
    print("Initialized online experiment directory.")


def cmd_reveal(k: int):
    probs = load_master()
    if k < 1 or k > len(probs):
        sys.exit(f"step {k} out of range 1..{len(probs)}")
    subset = probs[:k]
    with open(ACTIVE_PROBS, "w") as f:
        json.dump(subset, f, indent=2)
    p = probs[k - 1]
    print(f"Revealed step {k}/{len(probs)}: @{p['id']} — {p['title']} ({p['effect']})")
    print(f"Description: {p['description']}")
    print(f"Tests: {len(p['tests'])} cases")


def cmd_record(k: int):
    # Verify all problems 1..k pass and prune check passes
    res = subprocess.run(
        [GOY_BIN, "check", "-corpus", CORPUS, "-problems", ACTIVE_PROBS, "-all"],
        capture_output=True,
        text=True,
    )
    print(res.stdout, end="")
    if res.returncode != 0:
        print(res.stderr, file=sys.stderr)
        sys.exit(1)

    snap_path = os.path.join(SNAP_DIR, f"step_{k:02d}.goy")
    shutil.copyfile(CORPUS, snap_path)

    # Also compute mechanical Re-Pair from primitives on the current expanded corpus for comparison
    rp_path = os.path.join(SNAP_DIR, f"step_{k:02d}_prim_repair.goy")
    subprocess.run(
        [GOY_BIN, "repair", "-corpus", CORPUS, "-out", rp_path, "-from-primitives=true", "-problems", ACTIVE_PROBS],
        check=True,
        capture_output=True,
        text=True,
    )

    stats_res = subprocess.run(
        [GOY_BIN, "stats", "-corpus", CORPUS],
        capture_output=True,
        text=True,
        check=True,
    )
    print(stats_res.stdout)
    print(f"Saved snapshot to {snap_path}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: step_harness.py [init | reveal <k> | record <k>]")
    action = sys.argv[1]
    if action == "init":
        cmd_init()
    elif action == "reveal":
        cmd_reveal(int(sys.argv[2]))
    elif action == "record":
        cmd_record(int(sys.argv[2]))
    else:
        sys.exit(f"unknown action {action}")
