# Reverse-Mode Differentiable Laminate (`./lam grad`) vs. `Chine` Forward-Mode `Dual3` AD

## 1. Overview & Concatenative Adjoint Duality

`./lam grad` (`pkg/lam/grad.go`) implements a deterministic **source-to-source Reverse-Mode Automatic Differentiation** compiler pass that differentiates `.lam` programs *into pure `.lam` programs* with **zero hand-written derivative code**:

1. **Higher-Order Quotation Defunctionalization (`DefunctionalizeSeq`)**: Eliminates stack-resident quotations (`curry`, `i`, `dip`, `pair_map`, `pair_with`, `pair_zip`, `sum_cp`) into a flat first-order `.lam` AST where quotations appear only as static block arguments to `map`, `zip`, `reduce`, and `branch`.
2. **Concatenative Reverse-Mode AD (`DifferentiateSeq`)**: Exploits linear stack dualities with zero tape overhead:
   - `(f g)† = g† f†`
   - `dup† = +`, `+† = dup`, `drop† = zero`, `swap† = swap`
   - `pair† = unpair`, `unpair† = pair`, `([Q] dip)† = [Q†] dip`
   - Nonlinear scalar & SOAC operations (`*`, `/`, `sin`, `cos`, `exp`, `sqrt`, `select`, `map`, `zip`, identity-additive `reduce`) pack a minimal unboxed right-nested `pair` tape in registers (`SROA`).
3. **MDL Compression Rediscovers AD Algebra**: Expanding the combined primal + reverse-mode VJP corpus produces `16,502` primitive lexemes (`12,447` pre-compression lexemes). Running `./lam repair -from-primitives=false` + `./lam prune` compresses the entire forward + adjoint 3D mesh-to-Kochin wave-resistance engine **5.55x** down to **`2,972` lexemes** (`156` lines, `152` words, `0` unprofitable words) — spontaneously rediscovering `mul_fwd_tape` / `mul_bwd_pair` (the product rule), `select_fwd_tape` / `select_f32_bwd` (branch-mask routing), `map_unzip_tape` / `zip_unzip_bwd` (reverse SOAC unzipping), `safe_sqrt_bwd`, and the self-adjoint 2D Walsh–Hadamard bilinear butterfly!

---

## 2. Numerical Parity (`3,072` 3D Curved-Panel Vertex Partial Derivatives)

Craft configuration: **`256` curved 3D panels** (`160` starboard hull & transom panels + `96` cambered main/aft submerged hydrofoil panels = **`3,072` 3D vertex coordinates**, `2,304` 3x3 Gauss–Legendre quadrature points) + **`32` trailing-edge lifting-wake segments** $\times$ **`1,024` wave modes** at $V = 7.5\text{ m/s}$ ($Fn \approx 0.85$).

- Primal wave resistance:
  - 64-bit Python reference: `40.192671 N`
  - `Chine` `Dual3` (64-bit): `40.192648 N`
  - `Laminate` Apple M1 Metal GPU (32-bit): `40.192645 N` (`6.38e-7` relative error)
- Maximum C99 `-O3` vs. Apple M1 Metal GPU difference across all `3,072` 3D vertex partials: **`9.537e-7 N/m`**.

| 3D Mesh DOF `(panel, corner, axis)` | Component | 64-bit Central FD | `Chine` `Dual3` (f64) | `Laminate` Metal GPU (f32) | `|Laminate - FD64|` |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `(  0, 0, x)` | Transom stern + hollow transfer | `-0.0563780` | `-0.0563780` | `-0.0563780` | `1.71e-8` |
| `(  0, 1, y)` | Transom stern beam | `-0.2351044` | `-0.2351043` | `-0.2351044` | `9.03e-9` |
| `(  0, 2, z)` | Transom stern draft | `+3.4749436` | `+3.4749428` | `+3.4749436` | `1.90e-9` |
| `( 35, 1, y)` | Aft-quarter curved hull | `-0.7794628` | `-0.7794626` | `-0.7794626` | `1.56e-7` |
| `( 85, 2, y)` | Midship waterline hull | `+0.0102292` | `+0.0102291` | `+0.0102291` | `1.12e-7` |
| `(142, 3, z)` | Forward bow entry hull | `+0.1504941` | `+0.1504940` | `+0.1504943` | `2.55e-7` |
| `(165, 0, z)` | Main hydrofoil camber/depth | `+0.1855637` | `+0.1855636` | `+0.1855638` | `1.09e-7` |
| `(190, 2, x)` | Main hydrofoil chord | `-0.2839806` | `-0.2839806` | `-0.2839808` | `1.97e-7` |
| `(235, 1, z)` | Aft hydrofoil camber/depth | `-0.4004798` | `-0.4004797` | `-0.4004796` | `2.54e-7` |

---

## 3. Apple M1 Speed & Codebase Comparison: `Laminate` Reverse-Mode vs. `Chine` `Dual3` Forward-Mode

| Benchmark / Metric (`256` panels, `32` wakes, `~1,024` wave modes) | `Chine` `KochinAD.swift` (`Dual3`) | `Laminate` `kochin_ad.lam` (Reverse AD) | Speedup / Ratio |
| :--- | ---: | ---: | ---: |
| **Hand-Written AD Source Lines** | `2,144` SLOC (`KochinAD` + `ADPrimitives`) | **`0` SLOC** (`./lam grad` auto-VJP) | **Zero manual AD** |
| **Total Primal + AD Source Size** | `2,913` SLOC (`~24,000` tokens) | **`156` lines (`2,972` lexemes)** | **~8.1x smaller** |
| **3 Global Shape DOFs** (`1` `Dual3` pass, 8-core GCD) | `14.919 ms` (`1-core`: `62.70 ms`) | **`10.104 ms`** (returns all `3,072` DOFs!) | **1.48x faster** |
| **66 Global Hull+Foil Shape DOFs** (`22` `Dual3` passes, 8c) | `328.227 ms` (`1-core`: `1,379.4 ms`) | **`10.104 ms`** (Apple M1 Metal GPU) | **32.5x faster** |
| **All 3,072 3D Vertex Partials** (8-core sparse `panelIsMoving`) | `7,712.9 ms` (`1,024` `Dual3` passes) | **`10.104 ms`** (`1-core C99`: `105.29 ms`) | **763x faster GPU** (`73.3x` 1c C99) |
| **All 3,072 3D Vertex Partials** (8-core dense tangent basis) | `15,277.5 ms` (`1,024` `Dual3` passes) | **`10.104 ms`** (`0.008 + 1.043 + 9.054 ms`) | **1,512x faster GPU** |

---

## 4. 3D Constant-Displacement Hull + Hydrofoil Wave-Cancellation Shape Optimization

Using `scripts/optimize_hull_ad.py` driving Laminate's compiled adjoint kernels across `40` smooth 3D hull beam/waterline, submerged bow-bulb, keel-rocker, and main/aft hydrofoil reflex-camber modes (`3,072` 3D vertex partials chained through exact closed-form displaced-volume preservation $\nabla(\boldsymbol{\theta}) \equiv \nabla_0 = 1.777506\text{ m}^3$ per demihull, $|\Delta\nabla| < 10^{-15}\text{ m}^3$):

- **Baseline Havelock Wave Resistance ($R_W$)**: `40.1927 N`
- **Optimized Wave-Cancelled Craft ($R_W$)**: **`28.7977 N` (`-28.35%` wave drag reduction!)**
- **Displaced Hull Volume**: `1.777506 m^3 -> 1.777506 m^3` (**exact constant displacement**)
- **Wall-Clock Optimization Time**: `4.72 s` (`10` L-BFGS iterations)
