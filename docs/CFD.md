# 3D Hydrodynamics & CFD Experiments in Laminate — A Plain-English Guide to Speed & Physics Quality

> **Interactive Visualizations:** Open [`docs/cfd.html`](cfd.html) (GitHub Pages Part II) to explore live Apple M1 GPU outputs—2D Kelvin ship wakes, wave-cancelled hull optimization, 3D turbulent hydrofoil stall slices, `128³` (`2.10M`-cell) swirling-sphere interface recovery, `573k`-cell MARIN dam-break sensor traces, and `1.11M`-cell breaking waves & strut air-ventilation pockets.
> **Language & Compiler Guide:** For Laminate's 34 primitives, routing sigils, `SymVal` symbolic compiler, `./lam grad` reverse-mode AD, and `W_dyn` agent pipeline, see [`README.md`](../README.md) and [`docs/index.html`](index.html).

---

## 1. What Are We Actually Simulating? (A Layman's Guide to Marine CFD)

"Computational Fluid Dynamics" (CFD) isn't one single algorithm. When engineers design a modern **hydrofoil-assisted boat**—a slender hull skimming the water surface, lifted by an underwater airplane-like wing (*hydrofoil*) attached via a vertical strut slicing through the waterline—they climb a **four-rung ladder of physical difficulty**. Each rung adds a major real-world physical effect that normally requires a completely different class of simulation software (often tens of thousands of lines of C++ or Fortran):

### Rung 1 — Floating & Tipping Balance (`hydrostatics.lam`, 46 lines)
- **Physical question:** Before the boat starts moving, how deep does it sink into the water, and how much does its bow tip up or down when wind heels it sideways?
- **How it works in plain English:** Pure 3D geometry + Archimedes' principle. We slice the curved 3D hull into cross-sections, clip them against a tilted waterplane, and run a nested root-finder that balances upward buoyancy against downward weight and pitching torque across thousands of heel angles simultaneously.

### Rung 2 — Wave-Making Drag & "Noise-Cancelling" Hulls (`kochin.lam`, 51 lines + `kochin_ad.lam`, 0 manual AD lines)
- **Physical question:** Even if water had *zero* friction, why does a moving boat still feel strong drag—and how should we reshape the hull and underwater wing to cancel it?
- **How it works in plain English:** A moving hull continuously pushes water aside, radiating energy away in Lord Kelvin's famous **$19.47^\circ$ V-shaped wake** of surface gravity waves (*Kochin / Havelock wave theory*). By placing a lifting wing underwater beneath the hull, the wing's wave trough can destructively interfere with the hull's wave crest—**like noise-cancelling headphones for ocean waves**.
- **Why reverse-mode AD matters:** A 3D curved-panel boat mesh has **3,072 corner coordinates** (`x, y, z`). Testing each coordinate nudge forward one by one takes over a thousand runs (`7.7–15.3 seconds` on 8 CPU cores). Running Laminate's auto-generated reverse-mode adjoint (`./lam grad`) propagates wave-drag sensitivity *backwards* to **all 3,072 coordinates in a single `10.1 ms` GPU pass**, letting an optimizer reshape the hull to cut wave drag by **28.4%** while keeping interior hull volume identical.

### Rung 3 — Underwater Turbulence, Boundary Layers & Wing Stall (`urans.lam`, 63 lines)
- **Physical question:** Real water *does* have friction. When the underwater wing pitches up steeply ($14^\circ$) at high speed (Reynolds number $Re = 1{,}000{,}000$), does the flow stay attached or tear away into a turbulent stall?
- **How it works in plain English:** At $Re = 10^6$, smooth flow shatters into microscopic swirling eddies far too small to resolve directly without a supercomputer. Industrial aerodynamics and marine CFD solve **URANS** (*Unsteady Reynolds-Averaged Navier–Stokes*):
  - **Bulk 3D fluid motion (`D3Q19` Lattice–Boltzmann):** Instead of solving differential equations directly, each 3D grid cell tracks packets of fluid streaming to its **18 nearest neighbors** (plus rest) and colliding every step.
  - **Turbulent mixing (`Spalart–Allmaras`):** Alongside the fluid, a coupled 3D transport equation tracks "eddy viscosity"—the aerospace industry's standard one-equation model for how sub-grid turbulence thickens boundary layers, triggers suction-side stall, and rolls up twin tornado-like wingtip vortices.

### Rung 4 — Violently Sloshing Air & Water Together (`vof3d.lam`, 36 lines + `interfoam.lam`, 89 lines)
- **Physical question:** What happens right at the violent air–water boundary when a wall of water slams into deck cargo (*dam break*), a shallow hydrofoil throws up a steep **$43^\circ$ breaking wave**, or atmospheric air gets sucked down a yawed strut onto the underwater wing (*ventilation*, suddenly collapsing lift by 46%)?
- **Why this is the "final boss" of marine CFD (modeled on OpenFOAM's `interFoam`):**
  1. **The 833-to-1 Weight Cliff:** Water (`1,000 kg/m³`) is **833 times heavier** than air (`1.2 kg/m³`) across a paper-thin surface. Naive pressure solvers generate fake hurricane-speed air currents over calm water; `interfoam.lam` uses *balanced-force hydrostatic-shifted pressure* (`p_rgh`) so calm water produces exact zero spurious motion.
  2. **Water Cannot Be Squeezed (Global Pressure Coupling):** Because water is incompressible, pushing fluid in one cell instantaneously pushes fluid across the whole tank. Every single time step runs **12 to 22 coupled 3D Pressure-Poisson sweeps** across the entire grid so velocity remains divergence-free.
  3. **Keeping Water From Blurring Into Fog (Volume-of-Fluid / VOF):** Each 3D cell stores its water fraction $\alpha \in [0, 1]$ (`1` = pure water, `0` = pure air). Standard fluid schemes smear that sharp jump across **6 to 16 grid cells** within seconds—turning splashing water into grey fog! Laminate implements **2-Pass Zalesak-MULES** flux limiting coupled with **3D CICSAM** interface sharpening, holding the water–air surface inside **0.64–0.66 of a single grid cell** while conserving water volume to parts per million.

---

## 2. How to Read the Speed & Quality Numbers

All benchmarks below were measured on **one fanless 2020 base Apple M1 laptop** (8-core integrated GPU, `68.25 GB/s` unified memory bandwidth—not a server GPU cluster).

### Decoding Speed
- **Plain Wall-Clock Time:**
  - Full 3D hydrofoil-craft wave resistance + 4,096-point 2D Kelvin wake: **`1.80 milliseconds`** (`555` full 3D hull evaluations/sec; **`8.4×–10.6×` faster** than `Chine`'s 769-line Swift + GCD + Apple MLX GPU engine).
  - Exact wave-drag gradient across all **3,072** 3D mesh coordinates: **`10.10 milliseconds`** (**`763×–1,512×` faster** than `Chine`'s 2,144-line 8-core Swift forward-mode `Dual3` engine at `7.71–15.28 seconds`).
  - `221,184`-cell (`4.42M` variables) 3D turbulent hydrofoil flow (`1,800` steps): **`1.24 seconds`** (`0.69 ms`/step).
  - `102,400`-cell 3D dam-break tank (`480` physical steps = `8,160` full 3D GPU sweeps simulating `0.72 s` of physical splashing): **`0.81 seconds`**—nearly real time on an integrated laptop GPU!
  - **`1,105,920`-cell** (`11.1M` floats, `2.0 cm` mesh) 3D breaking-wave & strut-ventilation towing tank (`9,120` 3D GPU sweeps): **`~29 seconds`**.
- **Hardware Roofline (`79.2%–84.1%` of Physical Silicon Ceiling):**
  - 3D grid CFD is limited by memory bandwidth (moving gigabytes of 3D cell states between RAM and GPU registers every step). Out of the base M1's `68.25 GB/s` physical wire limit, Laminate's compiled `.metal` shaders sustain **`54.05 GB/s` (`79.2%`)** on turbulent LBM-URANS and **`57.4 GB/s` (`84.1%`)** on two-phase `interFoam`—within ~16–20% of the theoretical maximum of the hardware.
- **`MLUPS` / `MDUPS` / `GDUPS`:**
  - `1 MLUPS` or `1 MDUPS` = **1 million 3D grid-cell kernel updates per second**.
  - **`1.03 GDUPS` (`1,027.39 MDUPS`)** on two-phase `interFoam` means the M1 GPU updates over **one billion 10-variable 3D fluid cells every second** (**`16.6×–34.6×` faster** than single-core `-O3` vectorized C99).

### Decoding Physics Quality (How We Know It Isn't a Fast Cartoon)
1. **Laboratory Wave-Tank Gauge Validation:**
   - Matches **Martin & Moyce (1952)** experimental dam-break surge-front kinematics.
   - Matches **MARIN / Kleefsman et al. (2005)** physical 3D wave-tank water-height probes (`H4`, `H2`) and front-face box slamming pressure transducer (`P1`: **`8.16 kPa`** simulated impact peak vs. **`8.4 kPa`** physical lab gauge—within **3%**!).
2. **Sub-Cell Water–Air Sharpness (`0.64–0.66` Grid Cells):**
   - On the `2,097,152`-cell ($128^3$) **3D LeVeque (1996) swirling-sphere torture test** (which stretches a sphere into a thin 3D spiral sheet and reverses flow back to $t = T$), naive Donor Upwind smears the surface across **`16.30` cells (`85.00%` shape error)** and 2nd-order Van Leer TVD smears it across **`5.88` cells (`26.07%` error)**. Laminate's 36-line 3D CICSAM-MULES solver recovers the sphere at **`0.64`-cell thickness** and **`4.32%` shape error (`19.7×` more accurate than Upwind)**, and resolves **`42.8°` steep breaking hydrofoil waves** at **`0.66`-cell** sharpness (`2.72×` sharper than unsharpened TVD).
3. **Strict Conservation Laws:**
   - Two-phase water volume conserved to **`0.0002%–0.054%`** across up to **`54,000` GPU dispatches (`30.97 billion` cell updates)**; pressure projection drives discrete divergence to **`8.88e-11`**; hull optimization preserves displaced volume to **`6.7e-16 m³`**.
4. **64-Bit Oracle & CPU/GPU Trajectory Parity:**
   - Wave drag matches a 64-bit double-precision reference to **`3.49e-7`** (`40.192662 N` vs. `40.192648 N`); all 3,072 AD vertex derivatives match 64-bit central finite differences to **`2.55e-7`**; multi-step 3D C99 vs. Metal GPU trajectories agree to **`4.17e-7`**.

---

## 3. Master Speed & Physics-Quality Scorecard (Apple M1)

| Experiment & Physical Regime | Laminate Source | Problem Scale | Apple M1 Speed & Hardware Roofline | Verified Physics Quality & Lab Proof |
|---|---:|---|---|---|
| **1. 2-DOF Free-Trim Boat Hydrostatics**<br>([`hydrostatics.lam`](../lam_hydro/hydrostatics.lam) · [`RESULTS.md`](../lam_hydro/RESULTS.md)) | **46 SLOC** | `4,096` heel/displacement solves × nested root-finder | **`1.25 ms` batch (`3.28M` 2-DOF solves/s GPU; `65×` 1-core C99)** | **`1.15e-6` max error** vs. analytical wall-sided barge & 64-bit polygon oracle |
| **2. 3D Curved-Panel Wave Drag & Kelvin Wake**<br>([`kochin.lam`](../lam_kochin/kochin.lam) · [`RESULTS.md`](../lam_kochin/RESULTS.md)) | **51 SLOC** | `256` curved 3D panels (`2,304` GL nodes) + `32` wakes × `1,024` modes × `4,096` wake pts | **`1.80 ms` GPU (`8.4×–10.6×` faster than `Chine` Swift+MLX; `25.2×` Kelvin wake at `6.89B` phasors/s; `11.7×` 1-core C99 quadrature)** | **`3.49e-7` $R_W$ rel. error** (`40.1927 N` vs. `f64`); `4.89e-9 m` RMS wake parity; exact $19.47^\circ$ Kelvin cusp |
| **3. Reverse-Mode 3D Hull Shape Optimization**<br>([`kochin_ad.lam`](../lam_ad/kochin_ad.lam) · [`RESULTS.md`](../lam_ad/RESULTS.md)) | **0 manual AD**<br>(`155` SLOC gen.) | All **`3,072`** 3D quad vertex partials × `1,024` wave modes | **`10.10 ms` GPU (`763×–1,512×` faster than `Chine`'s `7.71–15.28 s` 8-core Swift `Dual3`)** | **`2.55e-7` vs. `f64` finite differences**; L-BFGS cuts wave drag **`-28.35%`** (`40.19 -> 28.80 N`) at exact volume (`6.7e-16 m³`) |
| **4. 3D `D3Q19` LBM + Spalart–Allmaras URANS**<br>([`urans.lam`](../lam_urans/urans.lam) · [`RESULTS.md`](../lam_urans/RESULTS.md)) | **63 SLOC** | `221,184` cells (`4.42M` DOFs/step), $\alpha=14^\circ$ NACA-4415 foil + T-strut, $Re=10^6$ | **`0.69 ms`/step (`1,800` steps in `1.24 s` = `321.71 MLUPS`; `54.05 GB/s` = `79.2%` M1 roofline; `16.6×` C99)** | **`4.17e-7` 25-step C99/Metal parity**; mass drift `< 0.030%`; captures suction stall & twin wingtip vortices |
| **5. 3D 5-Scheme VOF Interface Engine**<br>([`vof3d.lam`](../lam_vof/vof3d.lam) · [`RESULTS.md`](../lam_vof/RESULTS.md)) | **36 SLOC** | 3D LeVeque swirling sphere: $64^3 \to 96^3 \to 128^3 =$ **`2,097,152` cells** (`8.05B` updates) | **`235.1 MDUPS` at $128^3$ (`34.6×` 1-core C99)**; `0` bytes per-thread stack spill | **`4.32%` rel. $L_1$ error** (**`19.7× <` Upwind**'s `85.0%`); **`0.64`-cell** interface thickness; `dV/V0 = -1.9e-6` |
| **6. 3D Two-Phase 833:1 `interFoam` CFD**<br>([`interfoam.lam`](../lam_interfoam/interfoam.lam) · [`RESULTS.md`](../lam_interfoam/RESULTS.md)) | **89 SLOC** | `102k` dam-break · `221k` towing · **`573k` MARIN** (`30.97B` updates) · **`1.11M`-cell** breaking/ventilation | **`1.03 GDUPS`** dam-break (`0.81 s`, `30.7×` CPU); **`84.1%` M1 roofline** (`57.4 GB/s`) towing; **`382–433 MDUPS`** at `0.57–1.11M` cells | Matches **Martin & Moyce** + **MARIN `H4`/`H2`/`P1`** (`8.16` vs. `8.4 kPa`); **`0.66`-cell** `42.8°` breaking wave & `-45.8%` shallow lift loss |

---

## 4. Reproducing or Inspecting Individual Solvers

Every `.lam` solver has a deterministic verification suite (`problems.json`), pre-emitted Apple Metal compute shader (`generated_*.metal`), and detailed engineering writeup (`RESULTS.md`):

```bash
# Run fast compiled-C99 + static Metal shape verification on any CFD corpus:
./lam check -corpus lam_kochin/kochin.lam       -problems lam_kochin/problems.json       -all -backend c
./lam check -corpus lam_ad/kochin_ad.lam        -problems lam_ad/problems.json           -all -backend c
./lam check -corpus lam_urans/urans.lam         -problems lam_urans/problems.json        -all -backend c
./lam check -corpus lam_vof/vof3d.lam           -problems lam_vof/problems.json          -all -backend c
./lam check -corpus lam_interfoam/interfoam.lam -problems lam_interfoam/problems.json    -all -backend c

# Inspect static sigil/compute cost + dynamic hardware ops/cell (W_dyn):
./lam stats -corpus lam_interfoam/interfoam.lam -problems lam_interfoam/problems.json
```
