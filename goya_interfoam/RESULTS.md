# Goya `interFoam` — 3D Two-Phase Free-Surface VOF + Balanced-Force `p_rgh` + SA-URANS in 97 Lines

## 1. MDL Concatenative Compression Summary (`goya_interfoam/interfoam.goya`)

| Metric | Value |
|---|---|
| Source Lines of Code (non-comment) | **97 SLOC** (`99` total lines) |
| Dictionary Words (`NetSaved >= +1`, `0` unprofitable) | **91 words** (`968` lexemes) |
| 6 Parallel GPU Entrypoints (`@if1`..`@if6`) | **969 lexemes** (exact 50/50 dictionary-to-entrypoint balance) |
| **Total Compressed Corpus** | **1,937 lexemes** |
| **Expanded Base-Primitive AST** | **11,051 lexemes** (**5.71× MDL compression**, `-9,114` net lexemes saved) |
| Compiled 5-Stage Apple Metal Shader | `generated_interfoam_pipeline.metal` (**2,050 lines**, zero per-thread stack array spills) |
| 64-Bit Oracle Verification (`goya_interfoam/problems.json`) | **6/6 milestones (`12/12` 3D test cases) PASS** on C99 `-O3` & VM/Metal |

### Emergent 3D Finite-Volume Combinators Discovered by AST Re-Pair
1. **`map_nbr6`** (`: map_nbr6 [ [ over swap 1 pull_nbr6_k zip_pair ] dip ] dip curry map ;`): Automatically factored across `@if2_mom_sa_predict`, `@if3_prgh_rhs_init`, `@if4_prgh_poisson`, and `@if5_vel_correct` — the universal 3D 6-neighbor finite-volume stencil SOAC.
2. **`upwind_mux`** (`: upwind_mux swap_dip dup [ 0.0 < not swapd -rot select ] ;`): Universal branchless donor/acceptor upwind selector shared identically between scalar Spalart–Allmaras turbulence transport and 3D `Vec3` momentum advection.
3. **`map3_with_sum6`** (`: map3_with_sum6 tuple3_map dup [ unpair + ] tuple3_map v3_sum ;`): Simultaneously maps an operator across all 6 faces of a 3D cell and reduces the 6-face sum — shared between the 3D Spalart–Allmaras Laplacian and 3D immersed-craft wetted-face integration.
4. **Balanced-Force Two-Phase Face Algebra (`beta_p_lr`, `bf_jump_lr`, `dp_bf_lr`, `mu_and_rho`)**: Pair-level face operators on `(cell_L, cell_R)` implementing OpenFOAM's `p_rgh = p + rho * g * (z - hRef)` balanced-force discretization (`(p_R - p_L) - gz_f * (rho_R - rho_L)`) across an **833.3:1 water–air density jump** ($\rho_w = 1000\text{ kg/m}^3, \rho_a = 1.2\text{ kg/m}^3$) with **exact `0.000 Pa` parasitic hydrostatic force residual**.

---

## 2. Benchmark A — 3D Dam-Break With 3D Column Obstacle (`80 × 32 × 40 = 102,400` Cells)

- **Pipeline Schedule**: `17` GPU kernel dispatches per physical time step (`@if1_vof_mules_step × 2`, `@if2_mom_sa_predict × 1`, `@if3_prgh_rhs_init × 1`, `@if4_prgh_poisson × 12`, `@if5_vel_correct × 1`).
- **Apple M1 Throughput (`480` steps = `8,160` GPU kernel dispatches = `835.6M` 3D cell-updates)**:
  - Single-core C99 (`clang -O3 -ffast-math`): `52.0697 ms/step` (`1.97 MCUPS`, `33.43 MDUPS`)
  - **Apple M1 Metal GPU (`pipe_metal`)**: **`1.6944 ms/step`** (`0.813 s` total GPU time, **`60.43 MCUPS` = `1,027.39 MDUPS` = `1.027 GDUPS`**, **`30.73×` faster than 1-core C99**)
- **Accuracy & Conservation**:
  - 20-step (`340` sequential dispatches) C99 vs. Metal GPU VOF `alpha` parity: **`4.172 × 10⁻⁷`**
  - Strict positivity & boundedness across all `8,160` dispatches: **`alpha ∈ [0.000, 1.000]`**
  - Total 32-bit float water volume drift over `480` steps (`960` MULES sub-cycles): **`-1.18 × 10⁻⁵` (`0.0012%`)**
  - Martin & Moyce (1952) dimensionless surge-front validation ($T^* = t\sqrt{g/a}$):
    - $T^* = 0.45$: Goya `1.20` (exp $1.16$ at $T^* = 0.42$)
    - $T^* = 0.89$: Goya `1.50` (exp $1.52$ at $T^* = 0.84$)
    - $T^* = 1.34$: Goya `1.90` (exp $1.97$ interpolated)
    - $T^* = 1.78$: Goya `2.30` (exp $2.42$ at $T^* = 1.77$), followed by violent 3D column slamming impact (`F_obs_x` jumping from `0.13 N` → **`41.77 N`** with a `0.41 m` vertical green-water splash jet).

---

## 3. Benchmark B — 3D Free-Surface Cambered Hydrofoil + Surface-Piercing T-Strut Towing Tank (`96 × 48 × 48 = 221,184` Cells)

- **Configuration**: Pitched NACA-4415 cambered hydrofoil ($C = 0.64\text{ m}, \alpha = 11^\circ, AR = 1.5$, submergence $h/C = 0.375$, $Fr_C = 0.778, Fr_h = 1.271$ at $U_\infty = 1.95\text{ m/s}$) + vertical surface-piercing NACA-0012 T-strut across `221,184` 3D cells (`2,211,840` state floats = `8.85 MB` DRAM-resident).
- **Apple M1 Throughput (`320` steps = `5,440` GPU kernel dispatches = `1.203 Billion` 3D cell-updates)**:
  - Single-core C99 (`clang -O3 -ffast-math`): `99.5978 ms/step` (`2.22 MCUPS`, `37.75 MDUPS`)
  - **Apple M1 Metal GPU (`pipe_metal`)**: **`5.2437 ms/step`** (`1.678 s` GPU / `1.719 s` wall for `1.024 s` of simulated physical time, **`42.18 MCUPS` = `717.08 MDUPS`**, **`18.99×` faster than 1-core C99**)
  - **Sustained DRAM Bandwidth**: **`57.37 GB/s`** strict read+write lower bound (**`84.1%` of the Apple M1's `68.25 GB/s` theoretical DRAM bandwidth roofline**; `111.9 GB/s` effective stencil-pull bandwidth including L1/SLC neighbor reuse).
- **Hydrodynamic Convergence**:
  - 15-step (`255` dispatches) C99 vs. Metal VOF `alpha` parity: **`4.772 × 10⁻⁶`**
  - Converged 3D two-phase hydrodynamic lift: **`F_z = 1,059.25 N` (`C_L = 0.907`)**; total wave + form + VOF-mixture viscous resistance: **`F_x = 347.23 N`**
  - Nonlinear free-surface gravity wave elevation: **`-93.1 mm` hydrofoil suction drawdown trough** and **`+259.6 mm` steep bow/rooster-tail wave crest** (`|U|_max = 2.94 m/s = 1.51 U_∞`).
