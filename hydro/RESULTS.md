# 3D Boat Hull Hydrostatics Simulator in Goy (1-DOF & 2-DOF Free-Trim)

## Overview
Starting from **27 base primitives** (`dup`, `drop`, `swap`, `dip`, `+`, `-`, `*`, `/`, `%`, `sin`, `cos`, `sqrt`, `=`, `<`, `>`, `not`, `and`, `or`, `cons`, `uncons`, `empty?`, `i`, `branch`, `while`, `map`, `filter`, `fold`) and an empty dictionary, sequential `flash` agents incrementally built and compressed an 11-milestone 3D polygonal boat-hull hydrostatics and intact-stability simulator supporting both **fixed-trim 1-DOF** and **coupled 2-DOF free-trim (sinkage + pitch/trim)** equilibrium in [hydrostatics.goy](hydrostatics.goy).

All **49 test cases** across analytically verified barge, $45^\circ$ V-hull, and 5-station flared hard-chine skiff fixtures (including exact $GM_T$, wall-sided $GZ$, $90^\circ$ knockdown, longitudinal $GM_L$ trim check, off-center $LCG$ trim, and free-trim capsize curves) pass within `1e-5` in **629 ms**.

## Compression Trajectory Across All 11 Milestones (`M1..M11`)

| Milestone | Capability Added | Dict Words | Dict Lexemes | Entrypoints | **Compressed Total** | **Expanded Primitives** | **Ratio (Comp / Exp)** |
| :---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **M1** | `m1_heel_transform` (2D rotation) | 0 | 0 | 44 | **44** | 44 | `100.0%` (`1.0x`) |
| **M2** | `m2_section_hydro` (Sutherland–Hodgman clip + Green's moments) | 13 | 182 | 137 | **319** | 558 | `57.2%` (`1.7x`) |
| **M3** | `m3_section_waterplane` (wetted breadth & $I_T$ slices) | 16 | 261 | 121 | **382** | 1,259 | `30.3%` (`3.3x`) |
| **M4** | `m4_hull_volume_cb` (3D station volume & $\mathbf{B}$) | 18 | 318 | 119 | **437** | 2,011 | `21.7%` (`4.6x`) |
| **M5** | `m5_hull_metacentric` ($A_{WP}, LCF, TCF, BM_T, GM_T$) | 21 | 447 | 69 | **516** | 3,722 | `13.9%` (`7.2x`) |
| **M6** | `m6_equilibrium_zwl` (scale-free 1-DOF sinkage root-finder) | 27 | 464 | 163 | **627** | 4,732 | `13.3%` (`7.5x`) |
| **M7** | `m7_gz_curve` (1-DOF equilibrium $GZ(\phi)$ curve sweep) | 29 | 567 | 95 | **662** | 6,460 | `10.2%` (`9.8x`) |
| **M8** | `m8_stability_metrics` (1-DOF $GM_0$, $\max GZ$, AVS, energy) | 40 | 696 | 124 | **820** | 9,201 | `8.9%` (`11.2x`) |
| **M9** | `m9_pitched_hull_cb` (3D heeled + pitched volume & world $\mathbf{B}$) | 41 | 694 | 163 | **857** | 10,169 | `8.4%` (`11.9x`) |
| **M10** | `m10_equilibrium_2dof` (coupled 2-DOF sinkage + trim solver) | 50 | 784 | 194 | **978** | 13,664 | `7.2%` (`14.0x`) |
| **M11** | `m11_free_trim_stability` (2-DOF free-trim capsize summary) | **53** | **945** | **106** | **1,051** | **19,239** | **`5.5%` (`18.3x`)** |

## The 10-Level Emergent Abstraction DAG (53 Words, All `NetSaved >= +1`)
- **Depth 1**: `pair`, `fst`, `dip-dup`, `dip-swap`, `drop2-fn`, `reverse`, `vec0`, `dip-pull`, `neg`, `map-with`, `dx-half`, `choose`, `tan-keep`
- **Depth 2**: `unpair`, `keep`, `over`, `rot`, `triple`
- **Depth 3**: `snd`, `2dup`, `dip-over`, `dip-unpair`, `unpair-swap`, `both`, `norm-tail`
- **Depth 4**: `cross`, `vadd`, `pair-fold`, `shift-poly-z`, `2snd`, `both-pos?`, `trapz-step`
- **Depth 5**: `heel-pt`, `edge-fold`, `x-zero`, `hull-trapz`, `trim-hull`
- **Depth 6**: `heel-poly`, `poly-2area`, `clip-zwl`, `solve-root` *(Pegasus regula-falsi)*, `pitch-cb`, `curve-metrics`
- **Depth 7**: `heel-hull`, `section-hydro-world`, `section-waterplane-world`, `eq-zwl-world`
- **Depth 8**: `hull-hydro-world`, `with-heeled-hull`
- **Depth 9**: `hull-metacentric-world`, `gz-curve`, `eval-trim`
- **Depth 10**: `eq-2dof-core` *(composed by `@m11_free_trim_stability` at Depth 11)*
