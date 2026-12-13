# Laminate — Agent-Native Concatenative Array Language & Symbolic GPU Compiler

**Laminate** (`.lam`, CLI `./lam`) is a 35-primitive point-free concatenative array language and symbolic pull-array compiler targeting **vectorized C99** and **Apple Metal GPU compute shaders**, designed so engineers and LLM coding agents can author, verify, differentiate, and fuse numerical kernels in **compact, dense point-free corpora (`876–2,501` tokens across `36–89` non-blank lines)**.

Named as a marine-composite counterpart to `Chine` (an external Swift/MLX hydrodynamics codebase used as a benchmark reference), **Laminate** treats each acyclic dictionary word (`: name body... ;`) as a zero-cost combinator **ply** and each multi-stage PDE schedule (`./lam pipeline -schedule ...`) as a **layup schedule**—curing the entire stack at compile time into monolithic Metal compute shaders and vectorized C99 loops.

### Documentation Split
1. **Part I — Language, Symbolic Compiler, Reverse-Mode AD & Agent `W_dyn` Pipeline:**
   - **This `README.md`** + Interactive GitHub Pages Guide: **[`docs/index.html`](docs/index.html)** *(zero CFD background required)*
2. **Part II — 3D Hydrodynamics & CFD Experiments (With Layman's Intro, Speed & Physics-Quality Scorecard):**
   - Markdown Guide: **[`docs/CFD.md`](docs/CFD.md)** + Interactive GPU Showcase: **[`docs/cfd.html`](docs/cfd.html)**

---

## Core Language & Compiler Architecture

### 1. Zero-Allocation Compile-Time Symbolic Stack (`SymVal` SROA) & Routing Sigils
- **Zero-cost tuples, closures, and helper plies:** Unboxed register pairs (`,` / `.`), stack routing (`^`, `_`, `~`, `\`), curried quotations (`'`), and cyclic stencil views (`rotate`, `shift3d`, `slice`) execute **100% at compile time** on an abstract symbolic stack (`SymVal`).
- **Flat SSA scalar lowering:** Nested structures (such as complex pairs, 3D vectors, or 10–20 field simulation cells) unbox completely to flat scalar C99/Metal registers — **zero heap allocation, zero struct/closure boxing, and zero runtime call overhead** across arbitrarily deep dictionary DAGs.

| Sigil | Stack Effect | Meaning | Lowered Runtime Cost |
|:---:|---|---|---|
| `^` | `a -- a a` | Duplicate top item | `0` SSA ops (`SymVal` reference alias) |
| `_` | `a --` | Discard top item | `0` SSA ops |
| `~` | `a b -- b a` | Swap top two items | `0` SSA ops |
| `\` | `a [Q] -- (Q) a` | Dip: run `Q` below top item `a` | `0` SSA ops (compile-time stack shelter) |
| `,` | `a b -- (a, b)` | Pack two values into an unboxed pair | `0` SSA ops (unboxed compile-time `SymPair`) |
| `.` | `(a, b) -- a b` | Unpack a pair onto the stack | `0` SSA ops |
| `'` | `a [Q] -- [a Q]` | Curry: capture value `a` onto quotation `Q` | `0` SSA ops (compile-time quotation capture) |

- **Compiler-enforced two-tier naming (`[plumb]` vs. `[comp]`):** Words built solely from routing sigils (`[plumb]`) **must** use sigils + digits only (`~^`, `._`, `..`, `~1`), visually separating zero-SSA register wiring from compute-bearing words (`[comp]`, e.g. `lerp`, `cis`, `c_mul`), which **must** contain at least one ASCII letter. Numbered `[plumb]` helpers (such as `~1` or `~2`) are corpus-local wiring definitions rather than global stdlib names, so token count (`./lam stats` / `wc -w`) rather than line count is the primary measure of corpus size.

### 2. Target-Aware Pull-Array SOAC Fusion (`C99` + `Apple Metal`) & Kernel Buffer ABI
- **28 Compute & SOAC primitives:** Arithmetic (`+ - * / %`), transcendentals (`sin cos exp sqrt`), comparisons/logic/branchless MUX (`= < > not and or select`), structured control (`i branch while`), parallel Second-Order Array Combinators (`map zip reduce`), and zero-copy views and index generation (`rotate shift3d slice at length iota`).
- **VM & C99 traps vs. non-trapping Apple Metal GPU semantics:** Because GPU compute shaders cannot abort mid-dispatch, `TargetMetal` uses total/clamped operations on runtime error cases where the VM and compiled C99 (`TargetC`) trap with a non-zero error:

| Runtime Edge Case | VM & Compiled C99 (`TargetC`) | Apple Metal GPU (`TargetMetal`) |
|---|---|---|
| Integer `/` or `%` by `0` | Runtime error / trap | Returns `0` (`euclid_div` / `euclid_mod`) |
| Float `/` by `0.0` | Runtime error / trap | IEEE-754 float division (`±Inf` / `NaN`) |
| `sqrt(x)` for negative `x` | Clamps `[-1e-6, 0]` to `0.0`; traps for `x < -1e-6` | Clamps all `x < 0` to `0.0` (`sqrt(max(0.0f, x))`) |
| `at` index out of bounds | Runtime error / trap | Clamps index to `[0, len - 1]` (`lam_clamp_at`) |
| `while` exceeding `25,000,000` steps | Runtime error / trap | Stops loop after `25,000,000` iterations and returns current state |
- **CPU L1 hoisting vs. GPU zero-spill streaming:** When lowering curried intermediate arrays, `TargetC` materializes shared lookup tables once in CPU L1 cache outside outer loops, whereas `TargetMetal` keeps arrays `> 64` floats lazy so GPU threads stream reductions directly in registers with **0 bytes of per-thread DRAM spill**.
- **Multi-kernel GPU layup schedules (`./lam pipeline`):** Compiles multi-stage iterative schedules (`"stageA:1,stageB:20,stageC:1"`) into persistent device-resident `MTLBuffer` ping-pong pipelines with zero host round-trips.
- **`float32` kernel buffer ABI (`±2^24` integer boundary precision):** Compiled C99 and Apple Metal entrypoints marshal all flattened input and output buffers (`in_buf`, `out_buf`) as IEEE-754 `float32`. Inside a kernel, `i32` arithmetic and loop/index expressions use full 32-bit signed integers, but integers crossing kernel input/output buffer boundaries are exact only up to **`±2^24` (`±16,777,216`)** and lose low-bit precision above that threshold.

### 3. Algebraic Source-to-Source Reverse-Mode AD (`./lam grad`)
- **Differentiation by stack duality (on Laminate's differentiable subset):** With no mutable variable aliasing or lexical environments, reverse-mode automatic differentiation acts as a word-by-word involution across linear and static-stencil compositions:
  $$(f\;g)^\dagger = g^\dagger\;f^\dagger,\quad \hat{}^\dagger = +,\quad +^\dagger = \hat{},\quad \_^\dagger = 0,\quad \sim^\dagger = \sim,\quad ,^\dagger = .,\quad ([Q]\;\backslash)^\dagger = [Q^\dagger]\;\backslash,\quad \mathrm{shift3d}(d)^\dagger = \mathrm{shift3d}(-d)$$
- **Pure `.lam -> .lam` synthesis:** `./lam grad` defunctionalizes higher-order quotations (`'`, `\`, `i`) and emits pure `.lam` VJP words using unboxed register-tuple tapes, which lower straight through `SymVal` SROA to zero-atomic Metal GPU adjoint shaders. Passing `-write` appends generated words to the end of the `.lam` file without reformatting existing definitions or stripping comments.
- **Which primitives `./lam grad` supports** (also shown by `./lam primitives` in the `GRAD` column and by `./lam grad -h`; `TestGradSupportTableMatchesBehavior` checks this table against the implementation):

  | Status | Primitives | What happens |
  |---|---|---|
  | **Differentiated** | `^ _ ~ \ , . '` and `i` · `+ - * /` · `sin cos exp sqrt` · `select` · `map` `zip` · `rotate` `shift3d` · `slice` `at` | Cotangents flow through. `select` sends the gradient to the chosen arm only. `sqrt` uses gradient `0` where `sqrt(x)` is `0`. The adjoint of `slice` is zero-padding and the adjoint of `at` is a one-hot array (both built with `iota`). |
  | **Accepted, zero gradient** | `%` · `= < >` · `not and or` · `length` · `iota` (and `i32 / i32`) | The result is an integer or a bool, so it carries no gradient. Use these freely for masks, indices and conditions. |
  | **Restricted** | `reduce` | Two kinds of fold. *Additive*: each step is `acc' = acc + f(elem)`, optionally guarded by a condition on `elem`. *Selection* (max, min, argmax, last match): each step either keeps the accumulator or replaces it with a value computed from `elem`; the choice may compare against the accumulator. The gradient of a selection fold goes to the one element that was selected, and on a tie to whichever element the fold itself picked. In both kinds the accumulator may be a scalar or a tuple and a curried context value may be used. Selection folds need a scalar or tuple element (not an array of arrays). |
  | **Restricted** | `branch` | The taken arm is differentiated and the condition is saved for the backward pass. Arms may differentiate scalars and tuples only: an arm that contains `map`, `zip`, `reduce`, `at` or `slice` on a differentiated value is rejected, as is an arm that captures a value with `'`. `branch` inside a `map` body is fine. |
  | **Rejected** (explicit error) | `while` | Unroll a fixed number of steps, or use `select`. |

  Limits of the array views: `slice` bounds must be integer literals; neither `slice` nor `at` is differentiated on an array of arrays; and because there is no scatter, an `at` inside a `map` (a gather) costs work proportional to the array length for every lookup in the backward pass.

  Examples of `reduce` folds:

  | Fold | `./lam grad` | Why |
  |---|---|---|
  | `0.0 [ + ] reduce` | accepted | sum |
  | `0.0 [ ^ * + ] reduce` | accepted | sum of squares: `acc + elem*elem` |
  | `0.0 [ ^ 0.0 > ~ 0.0 select + ] reduce` | accepted | sum of positive elements: the added term depends only on `elem` |
  | `0.0 ~ [ * + ] ' reduce` | accepted | scaled sum with a curried factor `k`: `acc + elem*k` |
  | `-1e30 [ , ^ . > ~ . select ] reduce` | accepted | maximum (selection): each step keeps `acc` or takes `elem` |
  | `1.0 [ * ] reduce` | rejected | product: the accumulator is multiplied |
  | `0.0 [ ~ 0.9 * + ] reduce` | rejected | decayed sum: the accumulator is scaled each step |
  | `-1e30 [ [ 0.9 * ] \ , ^ . > ~ . select ] reduce` | rejected | decayed maximum: the kept accumulator is scaled |

### 4. Agent-Native Multi-Backend Verification & Hardware-Aligned `W_dyn` Feedback
- **Multi-backend parity gate (`./lam check -backend vm|c|metal|both|all`):** Rejects cycles, enforces `[plumb]`/`[comp]` naming, verifies static C99 and Metal GPU tensor shapes, and checks float test fixtures. `-backend both` runs both the VM and IEEE-compliant compiled C99 (`clang -O3`, without `-ffast-math`) and compares their outputs directly (`1e-5`); on macOS hosts with a Metal GPU, `-backend metal` executes compiled Metal compute shaders directly and `-backend all` runs VM, C99, and Apple Metal (`fastMathEnabled = NO`) and cross-checks all three.
- **Portable static + dynamic cost ledger (`./lam stats -problems`):** Separates near-free routing sigils (`0.05` plumbing weight) from VM-instrumented dynamic hardware op counts per primary item (`W_dyn`: `ALU = 1.0`, `at = 1.5`, `SFU [/ % sqrt exp sin cos] = 4.0`, `while = +2.0/trip`), giving LLM agents immediate algorithmic feedback to hoist loop-invariant work and eliminate divisions/transcendentals without noisy GPU timers.

---

## Quickstart & CLI (`./lam`)

```bash
# Build and run the full compiler, VM, AD, and cost-model test suite
go test ./...
go build -buildvcs=false -o lam ./cmd/lam

# 1. List the 35 primitives (7 routing sigils + 28 compute/SOAC primitives)
./lam primitives

# 2. Verify acyclic DAG, sigil naming, static GPU shapes, and multi-backend parity (-backend both, or -backend all with Metal GPU)
./lam check -corpus lam_kochin/kochin.lam -problems lam_kochin/problems.json -all -backend both

# 3. Profile static ledger (L_compute + L_plumbing) and dynamic op cost (W_dyn)
./lam stats -corpus lam_kochin/kochin.lam -problems lam_kochin/problems.json

# 4. Differentiate a word or @entrypoint source-to-source (.lam -> .lam VJP)
./lam grad -corpus lam_kochin/kochin.lam -word cis -in "f32" -split

# 5. Compile an entrypoint or multi-stage layup schedule to standalone C99 & Apple Metal
./lam compile -corpus lam_kochin/kochin.lam -problems lam_kochin/bench_k5_4096.json -entry k5_kelvin_wake -out /tmp/kelvin_metal
./lam pipeline -corpus lam_vof/vof3d.lam -problems lam_vof/problems.json \
  -schedule "vof1_mules_limiters:1,vof2_mules_advance:1" -resize-arrays 2097152 -out /tmp/vof_128

# 6. Rebuild both GitHub Pages documents (docs/index.html + docs/cfd.html)
python3 scripts/build_gh_pages.py
```

---

## Summary of 3D Hydrodynamics & CFD Stress-Tests ([Full Plain-English Guide & Scorecard → `docs/CFD.md`](docs/CFD.md))

To test how far compact point-free Laminate specifications (`876–2,501` tokens / `36–89` non-blank lines across primal solvers; `2,986` tokens / `155` lines for primal + auto-generated adjoints) scale on 3D physics, we built six progressive solvers benchmarked on a fanless Apple M1 laptop:
- **`8.4×–25.2×` faster** 3D wave resistance & 2D Kelvin wakes than the external `Chine` Swift + GCD + Apple MLX reference (`1.80 ms` vs. `18.95 ms`).
- **`10.10 ms` 3D mesh wave-drag gradients** across all `3,072` vertex partials (`0` manual AD lines, cutting hull wave drag **`-28.4%`**; **`10.4×` faster** than 1-core C99 reverse AD at `105.3 ms`, and **`763×–1,512×` faster** than `Chine`'s `1,024`-pass 8-core CPU forward-mode `Dual3` baseline due to single-pass reverse-mode AD + GPU execution).
- **`30.6–57.4 GB/s` (`45%–84%` of the M1's `68.25 GB/s` DRAM bandwidth)** effective logical buffer throughput across `0.22M–1.11M`-cell 3D grids (and **`60.43M` full 17-stage cell time-steps/sec = `1.03 billion` sub-kernel cell dispatches/sec** on the cache-assisted `102k`-cell dam-break grid).
- **`0.64`-cell** water–air interface sharpness on $128^3 = 2.10\text{M}$ cells (`19.7×` lower $L_1$ shape error than Donor Upwind), agreement with **Martin & Moyce (1952)** surge-front kinematics and the official 1,000 Hz **SPHERIC Test 2 / MARIN (Kleefsman et al., 2005)** wave-tank gauges (`4.9 mm` RMSE on reservoir probe `H4`, `12.2 mm` RMSE on upstream probe `H2`, and `9.21 kPa` simulated `P1` impact peak vs. `9.76 kPa` 25 ms-averaged / `11.24 kPa` raw 1 kHz lab peak, with a ~`60 ms` impact lag and `0.58 kPa` plateau RMSE under 20 fixed Jacobi sweeps and a `±7.5 m/s` air-phase CFL clamp). See **[`docs/CFD.md`](docs/CFD.md)** and **[`docs/cfd.html`](docs/cfd.html)** for the full breakdown and interactive visualizations.

### Repository Layout
- [`pkg/ast/`](pkg/ast/) — Tokenizer, acyclic DAG AST, bidirectional `[plumb]`/`[comp]` sigil naming validation, and two-tier static cost ledger (`ast_test.go`).
- [`pkg/lam/`](pkg/lam/) — `SymVal` symbolic evaluator, target-aware pull-array C99 & Apple Metal codegen (`compile.go`), multi-stage GPU layup pipeline generator & dynamic toolchain resolver (`bench.go`), VM dynamic cost profiler (`vm.go`), and source-to-source reverse-mode AD (`grad.go`).
- [`cmd/lam/`](cmd/lam/) — Unified `lam` CLI (`primitives`, `check`, `stats`, `compile`, `pipeline`, `grad`).
- [`docs/index.html`](docs/index.html) & [`docs/cfd.html`](docs/cfd.html) (plus [`docs/CFD.md`](docs/CFD.md)) — Separate interactive documentation for **Part I: Language & Compiler Pipeline** and **Part II: 3D CFD & Hydrodynamics Experiments** (built by [`scripts/build_gh_pages.py`](scripts/build_gh_pages.py)).
- [`lam_hydro/`](lam_hydro/), [`lam_kochin/`](lam_kochin/), [`lam_ad/`](lam_ad/), [`lam_urans/`](lam_urans/), [`lam_vof/`](lam_vof/), [`lam_interfoam/`](lam_interfoam/) — Verified `.lam` physics corpora, test suites, benchmark fixtures, and emitted `.metal` shaders.
