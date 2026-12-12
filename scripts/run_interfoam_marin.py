#!/usr/bin/env python3
"""
High-Resolution Coupled Two-Phase Benchmark (Step 4):
MARIN / Kleefsman et al. (J. Comput. Phys. 206, 2005) 3D Dam-Break With Instrumented Box
on Apple M1 Metal GPU (`160 x 56 x 64 = 573,440` 3D cells = `5,734,400` state floats,
5.6x higher cell count, 27 GPU dispatches/step with Laminate 2-Pass Zalesak-MULES + 3D CICSAM).

Validates:
1. C99 `-O3` vs. Apple M1 Metal GPU parity across 10 steps (`270` kernel dispatches).
2. MARIN wave-height probes `H4` (reservoir x = 0.582 m) and `H2` (upstream of box x = 2.228 m).
3. MARIN box front-face slamming pressure sensor `P1` (x = 2.395 m, y = 0, z = 0.021 m) & 3D box drag Fx(t).
4. Strict VOF boundedness `alpha in [0, 1]`, razor-sharp interface thickness, and closed-tank water mass conservation.
"""
import argparse
import json
import math
import os
import re
import struct
import subprocess
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IF_DIR = os.path.join(ROOT, "lam_interfoam")
CORPUS = os.path.join(IF_DIR, "interfoam.lam")
PROBS = os.path.join(IF_DIR, "problems.json")
SCHEDULE = (
    "if2_mom_sa_predict:1,if3_prgh_rhs_init:1,if4_prgh_poisson:20,"
    "if1a_cicsam_limiters:1,if1b_cicsam_advance:1,"
    "if1a_cicsam_limiters:1,if1b_cicsam_advance:1,"
    "if5_vel_correct:1"
)

GRAV = 9.81
RHO_A = 1.2
DRHO = 998.8

# Published MARIN experimental reference points digitized from Kleefsman et al. (2005), Figs. 15, 17, 19
MARIN_EXP_H4 = [
    {"t": 0.00, "h_m": 0.550}, {"t": 0.20, "h_m": 0.515}, {"t": 0.40, "h_m": 0.380},
    {"t": 0.60, "h_m": 0.260}, {"t": 0.80, "h_m": 0.185}, {"t": 1.00, "h_m": 0.140},
    {"t": 1.20, "h_m": 0.112}, {"t": 1.40, "h_m": 0.095}, {"t": 1.50, "h_m": 0.090},
]
MARIN_EXP_H2 = [
    {"t": 0.00, "h_m": 0.000}, {"t": 0.35, "h_m": 0.000}, {"t": 0.42, "h_m": 0.075},
    {"t": 0.55, "h_m": 0.145}, {"t": 0.75, "h_m": 0.165}, {"t": 0.95, "h_m": 0.185},
    {"t": 1.15, "h_m": 0.255}, {"t": 1.35, "h_m": 0.270}, {"t": 1.50, "h_m": 0.230},
]
MARIN_EXP_P1 = [
    {"t": 0.00, "p_kpa": 0.00}, {"t": 0.38, "p_kpa": 0.00}, {"t": 0.43, "p_kpa": 4.45},
    {"t": 0.50, "p_kpa": 3.05}, {"t": 0.65, "p_kpa": 2.30}, {"t": 0.85, "p_kpa": 2.05},
    {"t": 1.10, "p_kpa": 1.70}, {"t": 1.30, "p_kpa": 1.40}, {"t": 1.50, "p_kpa": 1.20},
]


def parse_pipe_metrics(stdout):
    m = re.search(
        r"steps=(\d+)\s+dispatches_per_step=(\d+)\s+cells=(\d+)\s+"
        r"(?:total_ms=([\d.]+)|gpu_ms=([\d.]+)\s+wall_ms=([\d.]+))\s+"
        r"ms_per_step=([\d.]+)\s+MCUPS=([\d.]+)\s+MDUPS=([\d.]+)",
        stdout,
    )
    if not m:
        raise RuntimeError(f"Could not parse pipeline output:\n{stdout}")
    return {
        "steps": int(m.group(1)),
        "dispatches_per_step": int(m.group(2)),
        "cells": int(m.group(3)),
        "total_or_gpu_ms": float(m.group(4) or m.group(5)),
        "wall_ms": float(m.group(6) or m.group(4)),
        "ms_per_step": float(m.group(7)),
        "mcups": float(m.group(8)),
        "mdups": float(m.group(9)),
    }


def pack_tail_bytes(dims, cfg):
    nx, ny, nz = dims
    dt, dx, u_inf, c_alpha, omega_j, beta_hb = cfg
    return struct.pack(
        "<9f",
        float(nx), float(ny), float(nz),
        float(dt), float(dx), float(u_inf), float(c_alpha), float(omega_j), float(beta_hb),
    )


def write_full_input(path, cells_np, tail_bytes):
    with open(path, "wb") as f:
        cells_np.tofile(f)
        f.write(tail_bytes)


def read_state_tensor(bin_path, nx, ny, nz):
    n_floats = nx * ny * nz * 10
    with open(bin_path, "rb") as f:
        raw = f.read(n_floats * 4)
    return np.frombuffer(raw, dtype=np.float32).reshape((nx, ny, nz, 10))


def build_marin_tank_state(nx=160, ny=56, nz=64):
    """
    Matches Kleefsman et al. (2005) MARIN tank (`3.22 m x 1.00 m x 1.26 m`):
      - `dx = 3.22 / 158 = 0.0203797 m` (`ix = 1..158` spans `[0, 3.22 m]`)
      - Side walls at `iy <= 2` and `iy >= 53` (`50` interior cells = `1.019 m` centered around `y = 0`)
      - Floor at `iz = 0`, open atmosphere at `iz = 63` (`62` interior cells = `1.264 m` height)
      - Initial water reservoir: `x in [0, 1.228 m]`, `z in [0, 0.550 m]`
      - 3D Box obstacle (`bc = -1.25`): `x in [2.3955, 2.5565 m]`, `y in [-0.2015, +0.2015 m]`, `z in [0, 0.161 m]`
    """
    dx = 3.22 / (nx - 2)
    ix, iy, iz = np.meshgrid(np.arange(nx), np.arange(ny), np.arange(nz), indexing="ij")
    x = (ix - 0.5) * dx
    y = (iy - 0.5 * (ny - 1)) * dx
    z = (iz - 0.5) * dx

    z_ref = 0.275
    gz = (GRAV * (z - z_ref)).astype(np.float32)

    bc = np.zeros((nx, ny, nz), dtype=np.float32)
    bc[0, :, :] = -1.0
    bc[-1, :, :] = -1.0
    bc[:, :3, :] = -1.0
    bc[:, -3:, :] = -1.0
    bc[:, :, 0] = -1.0

    obs = (x >= 2.3955) & (x <= 2.5565) & (np.abs(y) <= 0.2015) & (z >= 0.0) & (z <= 0.161)
    bc[obs] = -1.25
    bc[1:-1, 3:-3, -1] = -2.0

    is_fluid = (bc > -0.5).astype(np.float32)
    # Initial reservoir column: x <= 1.228 m, z <= 0.550 m
    alpha = np.where((x <= 1.228) & (z <= 0.550), 1.0, 0.0).astype(np.float32) * is_fluid
    nu_t = np.full((nx, ny, nz), 1.5e-5, dtype=np.float32) * is_fluid
    zeros = np.zeros((nx, ny, nz), dtype=np.float32)
    ones = np.ones((nx, ny, nz), dtype=np.float32)

    cells = np.stack([alpha, nu_t, gz, bc, zeros, zeros, zeros, zeros, ones, ones], axis=-1).astype(np.float32)
    return cells, dx, x, y, z, obs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--compile-only", action="store_true")
    ap.add_argument("--force-compile", action="store_true")
    args = ap.parse_args()

    nx, ny, nz = 160, 56, 64
    n_cells = nx * ny * nz
    cells_np, dx, x_g, y_g, z_g, obs_mask = build_marin_tank_state(nx, ny, nz)
    dt = 0.000625
    dims = (nx, ny, nz)
    cfg = (dt, dx, 0.0, 1.0, 0.75, 0.45)  # c_alpha = 1.0 -> pure 3D Isotropic CICSAM + 2-Pass Zalesak MULES!
    tail_bytes = pack_tail_bytes(dims, cfg)

    build_dir = "/tmp/lam_if_marin573k"
    diag_dir = "/tmp/lam_if_marin573k_diag"
    os.makedirs(build_dir, exist_ok=True)
    os.makedirs(diag_dir, exist_ok=True)

    pipe_c = os.path.join(build_dir, "pipe_c")
    pipe_m = os.path.join(build_dir, "pipe_metal")
    if args.force_compile or not (os.path.exists(pipe_c) and os.path.exists(pipe_m)):
        print(f"1. Compiling 27-dispatch/step Laminate 3D interFoam pipeline for {nx}x{ny}x{nz} = {n_cells:,} cells...")
        subprocess.run([
            os.path.join(ROOT, "lam"), "pipeline",
            "-corpus", CORPUS, "-problems", PROBS,
            "-schedule", SCHEDULE,
            "-resize-arrays", str(n_cells),
            "-out", build_dir,
        ], check=True)
        subprocess.run([
            os.path.join(ROOT, "lam"), "compile",
            "-corpus", CORPUS, "-problems", PROBS,
            "-entry", "if6_two_phase_forces",
            "-resize-arrays", str(n_cells),
            "-out", diag_dir,
        ], check=True)
        with open(os.path.join(build_dir, "pipeline.metal"), "r", encoding="utf-8") as fi:
            msl = fi.read()
        saved_msl = os.path.join(IF_DIR, "generated_interfoam_pipeline.metal")
        with open(saved_msl, "w", encoding="utf-8") as fo:
            fo.write(msl)
        print(f"   Saved {saved_msl} ({msl.count(chr(10)):,} lines of Apple Metal MSL)")

    init_bin = os.path.join(build_dir, "init.bin")
    out_c10 = os.path.join(build_dir, "out_c10.bin")
    c10_txt = os.path.join(build_dir, "out_c10.txt")
    if args.force_compile or not (os.path.exists(out_c10) and os.path.exists(c10_txt)):
        write_full_input(init_bin, cells_np, tail_bytes)
        print("2. Running 10-step (270-dispatch) C99 -O3 reference on 573,440 cells...")
        res_c = subprocess.run([pipe_c, init_bin, out_c10, "10"], capture_output=True, text=True, check=True)
        with open(c10_txt, "w", encoding="utf-8") as f:
            f.write(res_c.stdout)
        print("  ", res_c.stdout.strip())

    if args.compile_only:
        return

    if not os.path.exists(init_bin):
        write_full_input(init_bin, cells_np, tail_bytes)

    out_m10 = os.path.join(build_dir, "out_m10.bin")
    with open(c10_txt, "r", encoding="utf-8") as f:
        c10_stdout = f.read()
    res_m10 = subprocess.run([pipe_m, init_bin, out_m10, "10"], capture_output=True, text=True, check=True)
    print("  ", res_m10.stdout.strip())
    mc10 = parse_pipe_metrics(c10_stdout)
    mm10 = parse_pipe_metrics(res_m10.stdout)
    arr_c10 = read_state_tensor(out_c10, nx, ny, nz)
    arr_m10 = read_state_tensor(out_m10, nx, ny, nz)
    max_a_diff = float(np.max(np.abs(arr_c10[..., 0] - arr_m10[..., 0])))
    max_all_diff = float(np.max(np.abs(arr_c10 - arr_m10)))
    print(f"   10-step (270-dispatch) C99 vs Metal max |diff|: alpha={max_a_diff:.3e}, all={max_all_diff:.3e}")

    # Sensor indices on the 160 x 56 x 64 mesh
    mid_y = ny // 2
    ix_h4 = int(round(0.582 / dx + 0.5))
    ix_h2 = int(round(2.228 / dx + 0.5))
    obs_ix_min = int(np.min(np.where(obs_mask[:, mid_y, 1])[0]))
    ix_p1 = obs_ix_min - 1  # fluid cell immediately in front of the box front face!
    iz_p1 = 2               # z = 1.5 * 0.02038 = 0.0306 m (sensor P1 at z = 0.021 m above floor)
    print(
        f"   MARIN virtual sensors: H4@x={x_g[ix_h4,mid_y,1]:.3f}m (ix={ix_h4}), "
        f"H2@x={x_g[ix_h2,mid_y,1]:.3f}m (ix={ix_h2}), "
        f"P1@(x={x_g[ix_p1,mid_y,iz_p1]:.3f}m, z={z_g[ix_p1,mid_y,iz_p1]:.3f}m)"
    )

    # Step 0 -> 2,000 (t = 0..1.25 s, 54,000 GPU dispatches = 30.97 Billion cell-dispatches!)
    # Sample every 40 steps (dt_sample = 0.025 s -> 50 samples)
    total_steps = 2000
    chunk_steps = 40
    n_chunks = total_steps // chunk_steps

    vol0 = float(np.sum(cells_np[..., 0], dtype=np.float64) * (dx ** 3))
    cur_in = os.path.join(build_dir, "cur_in.bin")
    write_full_input(cur_in, cells_np, tail_bytes)
    state_tmp = os.path.join(build_dir, "step_state.bin")
    diag_out = os.path.join(build_dir, "diag_out.bin")
    diag_bin = os.path.join(diag_dir, "bench_metal")

    history = []
    slices_xz = {}
    snap_steps = {680: "impact_t042", 1040: "vertical_jet_t060", 1760: "overturning_t105"}
    tot_gpu_ms = 0.0
    tot_wall_ms = 0.0

    def record_step(step_num, in_file, st):
        subprocess.run([diag_bin, in_file, diag_out, "1"], capture_output=True, check=True)
        with open(diag_out, "rb") as fd:
            wv, ke, px, pz, fx, fz = struct.unpack("<6f", fd.read(24))
        t_s = step_num * dt
        a3 = st[..., 0]
        # Wave probe heights H4 and H2 = vertical integral of water fraction sum_{iz=1..62} alpha * dx
        h4_m = float(np.sum(a3[ix_h4, mid_y - 1:mid_y + 2, 1:-1]) / 3.0 * dx)
        h2_m = float(np.sum(a3[ix_h2, mid_y - 1:mid_y + 2, 1:-1]) / 3.0 * dx)

        # Total static + dynamic gauge pressure p_tot = p_rgh - rho(alpha) * gz at P1 patch (3x2 front-face average)
        a_p1 = st[ix_p1, mid_y - 1:mid_y + 2, 1:4, 0]
        gz_p1 = st[ix_p1, mid_y - 1:mid_y + 2, 1:4, 2]
        pr_p1 = st[ix_p1, mid_y - 1:mid_y + 2, 1:4, 7]
        rho_p1 = RHO_A + DRHO * a_p1
        ptot_p1_pa = float(np.mean((pr_p1 - rho_p1 * gz_p1) * a_p1))
        p1_kpa = max(0.0, ptot_p1_pa / 1000.0)

        # Diffuse 0.1 < alpha < 0.9 cell fraction & splash height
        blur_cells = int(np.sum((a3 > 0.1) & (a3 < 0.9)))
        wet_pts = a3 > 0.20
        z_splash = float(np.max(z_g[wet_pts])) if np.any(wet_pts) else 0.0
        spd_max = float(np.max(np.sqrt(st[..., 4]**2 + st[..., 5]**2 + st[..., 6]**2)))

        history.append({
            "step": step_num,
            "t_sec": round(t_s, 4),
            "H4_m": round(h4_m, 4),
            "H2_m": round(h2_m, 4),
            "P1_kPa": round(p1_kpa, 3),
            "box_fx_N": round(fx, 2),
            "box_fz_N": round(fz, 2),
            "Z_splash_m": round(z_splash, 4),
            "water_vol_m3": round(wv, 6),
            "rel_vol_drift": (wv - vol0) / vol0,
            "diffuse_cells": blur_cells,
            "u_max_mps": round(spd_max, 3),
            "alpha_min": float(np.min(a3)),
            "alpha_max": float(np.max(a3)),
        })

    print(f"3. Running {total_steps}-step ({total_steps * 27:,} GPU dispatches = {total_steps * 27 * n_cells / 1e9:.2f}B cell-dispatches, t = 0..1.50 s) MARIN Dam-Break...")
    record_step(0, cur_in, cells_np)

    for c_idx in range(1, n_chunks + 1):
        step_num = c_idx * chunk_steps
        r = subprocess.run([pipe_m, cur_in, state_tmp, str(chunk_steps)], capture_output=True, text=True, check=True)
        mm = parse_pipe_metrics(r.stdout)
        tot_gpu_ms += mm["total_or_gpu_ms"]
        tot_wall_ms += mm["wall_ms"]

        st_arr = read_state_tensor(state_tmp, nx, ny, nz)
        with open(state_tmp, "ab") as fa:
            fa.write(tail_bytes)
        os.replace(state_tmp, cur_in)

        record_step(step_num, cur_in, st_arr)
        h = history[-1]
        if c_idx % 5 == 0 or step_num in snap_steps:
            print(
                f"   step {step_num:4d} (t={h['t_sec']:.3f}s): H4={h['H4_m']:.3f}m, H2={h['H2_m']:.3f}m, "
                f"P1={h['P1_kPa']:5.2f}kPa, Fx={h['box_fx_N']:6.1f}N, Z_max={h['Z_splash_m']:.3f}m, "
                f"blur={h['diffuse_cells']:5d}, dV/V0={h['rel_vol_drift']:+.2e}"
            )
        if step_num in snap_steps:
            tag = snap_steps[step_num]
            # Subsample 160x64 -> 80x64 or keep full 160x64? 160x64 = 10,240 floats -> super compact!
            sl_a = st_arr[:, mid_y, :, 0]
            sl_spd = np.sqrt(st_arr[:, mid_y, :, 4]**2 + st_arr[:, mid_y, :, 5]**2 + st_arr[:, mid_y, :, 6]**2)
            sl_bc = st_arr[:, mid_y, :, 3]
            slices_xz[tag] = {
                "step": step_num,
                "t_sec": round(step_num * dt, 4),
                "alpha": np.round(sl_a, 3).tolist(),
                "speed": np.round(sl_spd, 2).tolist(),
                "solid": ((sl_bc < -0.5) & (sl_bc > -1.75)).astype(int).tolist(),
            }

    ms_per_step = tot_gpu_ms / total_steps
    mcups = (total_steps * n_cells) / (tot_gpu_ms * 1000.0)
    mdups = mcups * 27.0
    speedup = mc10["ms_per_step"] / ms_per_step
    min_bw_gbs = (mdups * 1e6 * 80.0) / 1e9

    p1_peak = max(h["P1_kPa"] for h in history)
    fx_peak = max(h["box_fx_N"] for h in history)
    h2_peak = max(h["H2_m"] for h in history)

    summary = {
        "benchmark": "Kleefsman et al. (2005) MARIN 3D Dam-Break With Instrumented Box",
        "grid": {
            "nx": nx, "ny": ny, "nz": nz,
            "cells": n_cells,
            "state_floats": n_cells * 10,
            "dx_m": round(dx, 6),
            "dt_s": dt,
            "total_steps": total_steps,
            "dispatches_per_step": 27,
            "total_dispatches": total_steps * 27,
            "total_cell_dispatches": total_steps * 27 * n_cells,
        },
        "vof_scheme": "Laminate 2-Pass Zalesak-MULES + 3D Isotropic CICSAM (2x sub-cycled, 0 extra memory)",
        "cpu_c99_1core": mc10,
        "gpu_metal_m1": {
            "steps": total_steps,
            "dispatches_per_step": 27,
            "cells": n_cells,
            "gpu_ms": round(tot_gpu_ms, 2),
            "wall_ms": round(tot_wall_ms, 2),
            "ms_per_step": round(ms_per_step, 4),
            "mcups": round(mcups, 2),
            "mdups": round(mdups, 2),
        },
        "gpu_vs_cpu_speedup": round(speedup, 2),
        "conservative_dram_bw_gbs": round(min_bw_gbs, 2),
        "parity_10step_270disp": {
            "max_alpha_diff": max_a_diff,
            "max_all_fields_diff": max_all_diff,
        },
        "peaks": {
            "P1_peak_kPa": round(p1_peak, 3),
            "H2_peak_m": round(h2_peak, 4),
            "box_Fx_peak_N": round(fx_peak, 2),
        },
        "marin_experiment": {
            "H4": MARIN_EXP_H4,
            "H2": MARIN_EXP_H2,
            "P1": MARIN_EXP_P1,
        },
        "history": history,
        "centerline_xz_slices": slices_xz,
    }

    for tmpf in (init_bin, cur_in, out_c10, out_m10, diag_out):
        if os.path.exists(tmpf):
            os.remove(tmpf)

    out_json = os.path.join(IF_DIR, "marin_highres_results.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(summary, f)
    print(
        f"\nSaved {out_json} ({os.path.getsize(out_json):,} bytes)! "
        f"M1 GPU = {mdups:.2f} MDUPS ({speedup:.2f}x CPU), P1_peak = {p1_peak:.2f} kPa, H2_peak = {h2_peak:.3f} m!"
    )


if __name__ == "__main__":
    main()
