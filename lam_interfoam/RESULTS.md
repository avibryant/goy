# Laminate `interFoam` — 3D Two-Phase 2-Pass Zalesak-MULES + 3D CICSAM + Balanced-Force `p_rgh` + SA-URANS

## 1. Laminate Static & `W_dyn` Dynamic Cost Ledger (`lam_interfoam/interfoam.lam`)

| Metric | Value |
|---|---|
| Source Size | **`89` non-blank SLOC** (`92` total lines, **`2,501` syntactic tokens** / `2,467` AST lexemes; longest line `1,682` chars) |
| Dictionary Words | **82 words** (`35 [plumb]` sigil+digit + `47 [comp]` words) |
| **Static Cost `L_static`** | **`789.30`** (`L_compute = 701.50` + `L_plumbing = 87.80`; expanded `3,184.65` = **`4.03×` dictionary static compression**) |
| **Dynamic Op Cost `W_dyn_total`** | **`2,125.98`** (cut **`-39.7%`** from `3,526.77` via 0-div/0-`sqrt` algebraic CICSAM + `shift3d` East-face hoisting) |
| Expanded Primitive AST Size | `2,467` AST lexemes → **`17,343` expanded primitive lexemes** (**`7.03×` AST expansion**) |
| Zero-Extra-Memory 2-Pass VOF Architecture | Reuses `(p_prev, rhs)` in the 10-float `Cell` tuple to store `(r_plus, r_minus)` during VOF sub-cycles (**`40` bytes/cell unchanged**) |
| Dual-Backend Verification (`lam_interfoam/problems.json`) | **7/7 milestones (`14/14` 3D test cases) PASS** `./lam check -all -backend both` (`closed-tank dMass = 0.00e+00`) |

### Laminate `W_dyn`-Driven Algorithmic Optimizations & Explicit Velocity Clamping
1. **Division-Free, `sqrt`-Free Closed-Form 3D CICSAM Law**: Inspecting `./lam stats -problems` (`W_dyn`) revealed `@if1a + @if1b` consumed `2,234.66` dynamic op units (`63%` of total solver cost) due to NVD divisions and 3D normal `sqrt` calls across 6 faces. Multiplying normalized CICSAM increments by `|phi_lam| = c` cancels `1 - td`, `da_tot`, and `1 / c` identically:
   $$a_{\text{CICSAM}} = \mathrm{sgn}(\phi_{\text{lam}})\, s \cdot \mathrm{lerp}\!\Big(\min\big(c_{\text{hi}},\ \tfrac{1}{8} c(1-c)(u + 3d)\big),\ c_{\text{hi}},\ \gamma_f\Big), \quad c_{\text{hi}} = \min\big(c\,d,\ (1-c)u\big)$$
   with $\gamma_f = \min\!\big(1,\ 1.5 \Delta\alpha_{LR}^2 / (\max(\Delta\alpha_{LR}^2, \overline{g^2}) + 10^{-8})\big)$ — **0 NVD divisions, 0 `sqrt` calls, exact to `8.3e-17`**.
2. **`shift3d` East-Face View Hoisting (`ew_zip`)**: Evaluating only the 3 East faces (`+x, +y, +z`) per cell and pulling West faces via zero-copy `shift3d(-delta)` views cut `@if1a` `W_dyn` from `1,110.83 → 423.94` (**`2.62×`**) and `@if1b` `W_dyn` from `1,123.83 → 409.94` (**`2.74×`**).
3. **`pEqn.H` Flux-Consistent Schedule**: Executing VOF sub-cycles immediately after `@if4_prgh_poisson` (using predicted `U*` + `p_rgh` before `@if5_vel_correct`) supplies discrete face-flux solenoidality (`max |div_h phi| = 8.88e-11` on single-step test fixtures).
4. **Momentum Velocity Limiter (`±7.5 m/s` per axis in `@if5_vel_correct`)**: To maintain explicit CFL stability across violent air-phase jets with fixed Jacobi pressure sweeps, `@if5_vel_correct` clamps each corrected Cartesian velocity component to `[-7.5, +7.5] m/s`, giving a maximum 3D speed ceiling of $7.5\sqrt{3} \approx 12.99\text{ m/s}$.

---

## 2. Summary of Throughput, Logical Bandwidth & C99/Metal Parity Across All Four Runs

| 3D Two-Phase Case | Grid Cells (`Buffer`) | Dispatches / Step | M1 GPU Step Time | Physical Step Rate (`MCUPS`) | Sub-Kernel Rate (`MDUPS`) | Logical R+W Bandwidth (vs. `68.25 GB/s` M1 DRAM) | C99 vs. Metal Parity (`alpha` / all 10 fields) |
|---|---:|---:|---:|---:|---:|---:|---|
| **Dam-Break + Obstacle** | `102,400` (`4.1 MB`) | `17` | `1.694 ms` | **`60.43 MCUPS`** (`30.7×` C99) | `1,027.39 MDUPS` (`1.03 GDUPS`) | `82.19 GB/s` (`120.4%`, SLC-assisted) | `4.17e-7` / `0.0094` (`20` steps) |
| **Hydrofoil Towing Tank** | `221,184` (`8.8 MB`) | `17` | `5.244 ms` | **`42.18 MCUPS`** (`19.0×` C99) | `717.08 MDUPS` | **`57.37 GB/s` (`84.1%`)** | `4.77e-6` / `0.0151` (`15` steps) |
| **MARIN 3D Dam-Break** | `573,440` (`22.9 MB`) | `27` | `35.74 ms` | **`16.05 MCUPS`** (`13.3×` C99) | `433.22 MDUPS` | **`34.66 GB/s` (`50.8%`)** | `8.345e-7` / `1.0 Pa` (`10` steps) |
| **Foil Breaking & Vent.** | `1,105,920` (`44.2 MB`) | `21` | `60.65 ms` | **`18.20 MCUPS`** (`13.7×` C99) | `382.12 MDUPS` | **`30.57 GB/s` (`44.8%`)** | `8.345e-7` / `1.0 Pa` (`5` steps) |

*(Note: At `102,400` cells, each `4.1 MB` ping-pong buffer fits partially in the Apple M1's System Level Cache across the 17 sub-kernel dispatches, so logical buffer traffic `82.19 GB/s` exceeds external DRAM wire bandwidth. On `0.22M–1.11M`-cell DRAM-resident grids, logical buffer throughput spans `44.8%–84.1%` of `68.25 GB/s`. The `1.0` all-fields max difference on MARIN and `1.11M` ventilation occurs in unnormalized dynamic pressure `p_rgh` measured in Pascals, where peak pressures are `~8,485 Pa`.)*

---

## 3. High-Resolution Validation A — MARIN / Kleefsman et al. (2005) 3D Dam-Break With Instrumented Box (`160 × 56 × 64 = 573,440` Cells)

- **Setup**: Full `3.22 m × 1.00 m × 1.26 m` MARIN tank (`dx = 2.038 cm`, `5,734,400` state floats), initial reservoir `1.228 m × 0.550 m`, 3D instrumented box at `x ∈ [2.3955, 2.5565 m], |y| ≤ 0.2015 m, z ≤ 0.161 m`, `27` GPU dispatches/step (`20` Heavy-Ball `p_rgh` sweeps + `2×` 2-pass 3D CICSAM-MULES), `2,000` steps (`t = 0..1.25 s` = **`54,000` GPU dispatches = `30.97 Billion` 3D sub-kernel cell dispatches**).
- **Throughput, Conservation & Active Velocity Clamp**:
  - Apple M1 Metal GPU: **`16.05 MCUPS` / `433.22 MDUPS`** (`35.74 ms/step`, `34.66 GB/s` = `50.8%` M1 DRAM bandwidth, **`13.32×` faster** than 1-core C99 `-O3` at `475.95 ms/step`); 10-step (`270`-dispatch) C99 vs. Metal parity is **`8.345 × 10⁻⁷`** on VOF `alpha` and **`1.0 Pa`** across all 10 fields (`p_rgh`).
  - Strict boundedness **`alpha ∈ [0.000, 1.000]`** and total water volume drift **`dV/V0 = -5.41 × 10⁻⁴` (`0.054%`)** across `54,000` dispatches (`Z_max = 0.948 m`). During post-impact splash (`t ≥ 0.65 s`), the `@if5_vel_correct` `±7.5 m/s` per-axis velocity limiter is active in high-speed air/spray cells (`u_max = 12.99 m/s = 7.5 * sqrt(3)`).
- **Comparison Against Digitized MARIN Sensors (Kleefsman et al., *J. Comput. Phys.* 206, 2005; `marin_highres_results.json`)**:
  - **Wave Probe `H2` (`x = 2.228 m` upstream of box — close surge arrival match)**: Dry `0.000 m` until surge arrival at **`t = 0.425 s` (`0.063 m` sim vs. `0.075 m` exp at `0.42 s`)**, climbing to **`0.153 m` at `t = 0.875 s`** (`0.165 m` exp) and peaking at **`0.200 m`** during reflected run-up (vs. `0.270 m` exp reflected peak at `1.00 s`).
  - **Front-Face Impact Pressure Sensor `P1` (`x = 2.395 m, z = 0.021 m` — impact timing matches, peak overshoots digitized curve)**: Zero until impact right after `t = 0.425 s`, reaching a sharp simulated slamming peak of **`8.485 kPa` at `t = 0.475 s`** (`7.523 kPa` at `0.50 s`, 3D box force `F_x = 300.84 N`) and relaxing onto a **`4.61 → 3.25 kPa`** dynamic stagnation plateau—overshooting the digitized Kleefsman reference curve in `run_interfoam_marin.py` (`4.45 kPa` peak at `0.43 s`, `3.05 kPa` at `0.50 s`, and `2.3 → 1.4 kPa` plateau) by ~`1.9×`.
  - **Wave Probe `H4` (`x = 0.582 m` reservoir — slower drawdown)**: Reservoir height drops smoothly (`0.550 m` at $t=0$ → `0.457 m` at `0.425 s` → `0.335 m` at `0.80 s` → `0.230 m` at `1.20 s`), draining noticeably slower than the digitized MARIN probe (`0.420 m` at `0.40 s` → `0.185 m` at `0.80 s` → `0.112 m` at `1.20 s`), due to limited long-wavelength pressure relaxation from using `20` fixed Jacobi sweeps/step without multigrid and the `±7.5 m/s` velocity clamp.

---

## 4. High-Resolution Validation B — `1,105,920`-Cell (`192 × 72 × 80`, `dx = 2.0 cm`) 3D Hydrofoil Wave-Breaking & Yawed T-Strut Ventilation Study

- **Setup**: `1,105,920` 3D cells (`11,059,200` state floats = `44.24 MB`/buffer), pitched NACA-4415 hydrofoil ($C = 0.56\text{ m} = 28\Delta x, \alpha = 12^\circ$) + $7^\circ$-leeway yawed surface-piercing NACA-0015 T-strut ($C_{\text{st}} = 0.40\text{ m} = 20\Delta x$) at $U_\infty = 1.85\text{ m/s}$, `21` dispatches/step, `480` steps (`10,080` dispatches = **`11.15 Billion` sub-kernel cell dispatches per case**).
- **Sustained Million-Cell M1 GPU Performance**: **`18.20 MCUPS` / `382.12 MDUPS`** (`60.65 ms/step`, `30.57 GB/s` = `44.8%` M1 DRAM bandwidth, **`13.66×` faster** than 1-core C99 `-O3` at `829.99 ms/step`); 5-step (`105`-dispatch) C99 vs. Metal parity is **`8.345 × 10⁻⁷`** on VOF `alpha` and **`1.0 Pa`** across all 10 fields.
- **Submergence & Interface-Sharpness Findings**: Reducing submergence from deep ($h/C = 0.75$) to shallow ($h/C = 0.28$) induces free-surface wave-breaking ($|\partial_x \eta|_{\max} = 0.927$, `42.8°`) and **reduces hydrofoil lift by `-45.8%`** (`763.08 N → 413.75 N`), while the yawed strut's subsurface ventilation pocket shrinks in absolute depth (`130.0 mm → 90.0 mm`, representing `57%` of the shallower submergence depth $h = 0.157\text{ m}$). Comparing Case 2 vs. Case 3 at identical shallow submergence ($h/C = 0.28$) isolates VOF sharpening: 3D CICSAM holds the breaking interface at **`0.66` cells** (`2.72×` sharper than unsharpened Van Leer TVD at `1.78` cells).

| 1.11M-Cell 3D Towing-Tank Case | Submergence $h/C$ ($Fr_h$) | Lift $F_z$ (N) | Drag $F_x$ (N) | Wave $[\eta_{\min}, \eta_{\max}]$ (mm) | Breaking Slope $|\partial_x \eta|_{\max}$ | Strut Ventilation Pocket | Interface Thickness (Diffuse Cells) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. Deep + 3D CICSAM (`c_alpha=1.0`)** | `0.75` (`0.91`) | **`763.08 N`** | `313.11 N` | `[-147.0, +142.5]` | `0.710` (`35.4°`) | `130.0 mm` (`31%` of $h$) | **`0.85` cells** (`9,255`) |
| **2. Shallow Breaking + 3D CICSAM (`c_alpha=1.0`)** | `0.28` (`1.49`) | **`413.75 N` (`-45.8%` vs. Deep)** | `239.54 N` | `[-115.6, +173.8]` | **`0.927` (`42.8°`)** | **`90.0 mm`** (`57%` of $h$) | **`0.66` cells (`7,124`)** |
| **3. Shallow Breaking + Van Leer TVD (`c_alpha=0.0`)** | `0.28` (`1.49`) | `413.46 N` | `240.20 N` | `[-119.3, +170.0]` | `0.477` (`25.5°`, **`-48.5%`**) | `90.0 mm` (smeared) | `1.78` cells (`19,370`, **`2.72×` blur**) |
