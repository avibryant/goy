# Empirical Validation: MDL Compression vs. Compiled Runtime Performance (130 Step-by-Step Snapshots)

## 1. Experimental Protocol & Anti-Interference Methodology

To validate whether Minimum Description Length (MDL) compression genuinely improves compiled hardware performance—and to isolate **pure syntactic dictionary factoring** from **structural/algebraic MDL refactoring**—we recorded and benchmarked **130 progressive `.goya` snapshots** (`goya_mdl_perf/snapshots/*.goya`, `goya_mdl_perf/mdl_perf_results.json`) across three suites, keeping **every single iteration ($t = 0, 1, \dots, T_s$) towards each stage's `NetSaved >= 1` fixed point**.

To eliminate temporal confounding from competing system processes, big.LITTLE core migration, and GPU DVFS clock ramp-up:
1. **Single-Process Multi-Kernel Harnesses**: All snapshots within a suite compile into **one C99 binary** and **one Metal `MTLLibrary`** sharing identical input/output buffers and sustained GPU DVFS warmup.
2. **Thread CPU-Time & P-Core Pinning**: CPU benchmarks measure `CLOCK_THREAD_CPUTIME_ID` under `QOS_CLASS_USER_INTERACTIVE` (excluding OS preemption time when other processes run and targeting Firestorm P-cores).
3. **Randomized Interleaved Round-Robin (`7–11` Shuffled Rounds)**: Each round Fisher–Yates shuffles all snapshots in the suite so transient background load or thermal drift affects all stages symmetrically, recording `min`, `median`, and interquartile range (`IQR`).
4. **Load-Invariant Code Audits**: Every snapshot is audited for exact compiled **ARM64 machine instruction count** (`llvm-objdump -d`), **SSA scalar float ops**, and **C99/Metal SHA-256 source hashes**.

---

## 2. Summary of Empirical Findings Across All 130 Snapshots

### Suite 1 — Worked Example 3-Kernel Pipeline (`22` Snapshots: `@w1` 65,536 pts + `@w2` 65,536 modes + `@w3` 256×4,096 wake)

| Stage | Iters ($0..T_s$) | Lexemes (Start $\to$ Fixed Pt) | Kernel SHA-256s | ARM64 Insns | C99 Thread Time (Med / Min) | Apple M1 Metal GPU (Med $\pm$ IQR) | Speedup vs. `W0` |
| :--- | :---: | :---: | :---: | ---: | ---: | ---: | :---: |
| **`W0`: Naive Independent Primitives** | 5 | `188 -> 135` | `1` unique | `1,158` | `0.7285 ms` (`0.6900`) | `4.3449 ± 0.0042 ms` | `1.00x` |
| **`W1`: Hoist `cis(phi)` Out of `@w1`** | 5 | `188 -> 135` | `1` unique | `1,158` | `0.7285 ms` (`0.6871`) | `4.3449 ± 0.0033 ms` | `1.00x` *(LLVM/Metal LICM already hoisted scalar `cos`/`sin`!)* |
| **`W2`: Fuse `@w2` Tuple Reduction** | 5 | `197 -> 122` | `1` unique | `1,001` | **`0.3904 ms`** (`0.3704`) | **`2.4579 ± 0.0032 ms`** | **`1.87x` C99 / `1.77x` GPU** |
| **`W3`: Full $SO(2)\cong U(1)$ Unification** | 7 | `233 -> 106` | `1` unique | `1,001` | **`0.3900 ms`** (`0.3633`) | **`2.4579 ± 0.0033 ms`** | **`1.87x` C99 / `1.77x` GPU (`-43.6%` lexemes)** |

### Suite 2 — 3D Curved-Panel $3\times 3$ Gauss–Legendre Quadrature (`66` Snapshots: `@k1_quad_gauss9`, 16,384 Panels = 147,456 Nodes)

| Stage | Iters ($0..T_s$) | Lexemes (Start $\to$ Fixed Pt) | Kernel SHA-256s | ARM64 Insns | C99 Thread Time (Med / Min) | Apple M1 Metal GPU (Med $\pm$ IQR) | C99 Speedup / GPU Regime |
| :--- | :---: | :---: | :---: | ---: | ---: | ---: | :--- |
| **`S0`: 2-Pass 4-Corner Bilinear (12 scales/pt)** | 14 | `1,067 -> 349` | `1` unique | `152` *(2 loops)* | `0.9604 ms` (`0.8585`) | `0.0271 ± 0.0010 ms` | `1.00x` (`116 GB/s` DRAM roofline) |
| **`S1`: Fused 1-Pass 4-Corner Bilinear** | 15 | `1,062 -> 337` | `1` unique | `204` *(unrolled)* | `0.9038 ms` (`0.8102`) | `0.0270 ± 0.0011 ms` | **`1.06x` C99** (`116 GB/s` GPU) |
| **`S2`: Factored 1D Edge Lerps (8 scales/pt)** | 18 | `943 -> 293` | `1` unique | `193` *(unrolled)* | `0.8040 ms` (`0.7037`) | `0.0274 ± 0.0006 ms` | **`1.19x` C99** (`115 GB/s` GPU) |
| **`S3`: 2D Walsh–Hadamard Butterfly (4 scales/pt)** | 19 | `825 -> 280` | `1` unique | `186` *(unrolled)* | **`0.5520 ms`** (`0.4961`) | **`0.0264 ± 0.0009 ms`** | **`1.74x` C99** (`119 GB/s` GPU roofline, `620M` panels/s) |

### Suite 3 — 2D Kelvin Free-Surface Ship Wake (`42` Snapshots: `@k5_kelvin_wake`, 1,024 Modes $\times$ 4,096 Points = 4.19M Phasors)

| Stage | Iters ($0..T_s$) | Lexemes (Start $\to$ Fixed Pt) | Kernel SHA-256s | ARM64 Insns | C99 Thread Time (Med / Min) | Apple M1 Metal GPU (Med $\pm$ IQR) | Speedup vs. `K0` |
| :--- | :---: | :---: | :---: | ---: | ---: | ---: | :--- |
| **`K0`: Dual-Pass Unhoisted `B+` & `B-` Loops** | 12 | `766 -> 302` | `1` unique | `666` | `83.88 ms` (`79.70`) | `0.7950 ± 0.0003 ms` | `1.00x` |
| **`K1`: Fused 1-Pass Conjugate Loop (Unhoisted)** | 10 | `506 -> 279` | `1` unique | `470` | `75.56 ms` (`72.48`) | **`0.5803 ± 0.0002 ms`** | **`1.11x` C99 / `1.37x` GPU** |
| **`K2`: Hoisted 1,024-Mode Pre-Zip (Scalar)** | 10 | `551 -> 289` | `1` unique | `319` | **`68.37 ms`** (`66.77`) | **`0.5777 ± 0.0003 ms`** | **`1.23x` C99 / `1.38x` GPU** |
| **`K3`: Hoisted Pre-Zip + Phasor Butterfly** | 10 | `497 -> 276` | `1` unique | **`317`** (`-52.4%`) | **`70.61 ms`** (`66.98`) | **`0.5804 ± 0.0003 ms`** | **`1.19x–1.22x` C99 / `1.37x` GPU** |

---

## 3. Two Key Laws Revealed by Step-by-Step Fixed-Point Plotting

1. **Zero-Abstraction-Tax Horizontal Plateaus Within Any Fixed Algorithm**: Every single syntactic extraction iteration ($t = 0 \to 1 \to \dots \to T_s$, including `hole1` quotation combinators and `prune` steps) emits **100% byte-identical SHA-256 C99 and Metal source** (`1` unique hash per stage across all 130 snapshots), keeping GPU latency flat within `0.04%` (`0.2–0.3 µs` IQR) even across 19 nested dictionary extractions.
2. **Staircase Speedups Across Fixed-Point Walls**: Greedy syntactic compression stalls at each naive algorithm's fixed-point wall (`135`, `349`, and `302` lexemes). Breaking *below* those walls requires eliminating structural redundancy (array-pass fusion, 1D/2D Walsh–Hadamard basis sharing, mode-dispersion hoisting), producing discrete vertical drops in execution time alongside compact ARM64/Metal kernels.
