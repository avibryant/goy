# Laminate — Agent-Native Concatenative Array Language & Symbolic GPU Compiler

**Laminate** (`.lam`, CLI `./lam`) is a 34-primitive point-free concatenative array language and symbolic pull-array compiler targeting **vectorized C99** and **Apple Metal GPU compute shaders**, designed so both human engineers and LLM agents can author, verify, differentiate, and fuse high-performance numerical kernels in **36–90 lines of readable code**.

Named as a marine-composite counterpart to `Chine`, **Laminate** treats each acyclic dictionary word (`: name body... ;`) as a zero-cost combinator **ply** and each multi-stage PDE schedule (`./lam pipeline -schedule ...`) as a **layup schedule**—curing the entire stack at compile time into monolithic, zero-void Metal compute shaders.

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

- **Compiler-enforced two-tier naming (`[plumb]` vs. `[comp]`):** Words built solely from routing sigils (`[plumb]`) **must** use sigils + digits only (`~^`, `._`, `..`, `~1`), visually separating zero-SSA register wiring from compute-bearing words (`[comp]`, e.g. `lerp`, `cis`, `c_mul`), which **must** contain at least one ASCII letter.

### 2. Target-Aware Pull-Array SOAC Fusion (`C99` + `Apple Metal`)
- **27 Compute & SOAC primitives:** Arithmetic (`+ - * / %`), transcendentals (`sin cos exp sqrt`), comparisons/logic/branchless MUX (`= < > not and or select`), structured control (`i branch while`), parallel Second-Order Array Combinators (`map zip reduce`), and zero-copy views (`rotate shift3d slice at length`).
- **CPU L1 hoisting vs. GPU zero-spill streaming:** When lowering curried intermediate arrays, `TargetC` materializes shared lookup tables once in CPU L1 cache outside outer loops, whereas `TargetMetal` keeps arrays `> 64` floats lazy so GPU threads stream reductions directly in registers with **0 bytes of per-thread DRAM spill**.
- **Multi-kernel GPU layup schedules (`./lam pipeline`):** Compiles multi-stage iterative schedules (`"stageA:1,stageB:20,stageC:1"`) into persistent device-resident `MTLBuffer` ping-pong pipelines with zero host round-trips.

### 3. Algebraic Source-to-Source Reverse-Mode AD (`./lam grad`)
- **Differentiation by stack duality:** With no mutable variable aliasing or lexical environments, reverse-mode automatic differentiation is an exact word-by-word involution on concatenative programs:
  $$(f\;g)^\dagger = g^\dagger\;f^\dagger,\quad \hat{}^\dagger = +,\quad +^\dagger = \hat{},\quad \_^\dagger = 0,\quad \sim^\dagger = \sim,\quad ,^\dagger = .,\quad ([Q]\;\backslash)^\dagger = [Q^\dagger]\;\backslash,\quad \mathrm{shift3d}(d)^\dagger = \mathrm{shift3d}(-d)$$
- **Pure `.lam -> .lam` synthesis:** `./lam grad` defunctionalizes higher-order quotations and emits pure `.lam` VJP words using unboxed register-tuple tapes, which lower straight through `SymVal` SROA to zero-atomic Metal GPU adjoint shaders.

### 4. Agent-Native Verification & Hardware-Aligned `W_dyn` Feedback
- **Millisecond deterministic gate (`./lam check`):** Rejects cycles, enforces `[plumb]`/`[comp]` naming, verifies static GPU tensor shapes, and checks float test fixtures in milliseconds before native compilation.
- **Portable static + dynamic cost ledger (`./lam stats -problems`):** Separates near-free routing sigils (`0.05` plumbing weight) from VM-instrumented dynamic hardware op counts per primary item (`W_dyn`: `ALU = 1.0`, `at = 1.5`, `SFU [/ % sqrt exp sin cos] = 4.0`, `while = +2.0/trip`), giving LLM agents immediate algorithmic feedback to hoist loop-invariant work and eliminate divisions/transcendentals without noisy GPU timers.

---

## Quickstart & CLI (`./lam`)

```bash
# Build and run the full compiler, VM, AD, and cost-model test suite
go test ./...
go build -buildvcs=false -o lam ./cmd/lam

# 1. List the 34 primitives (7 routing sigils + 27 compute/SOAC primitives)
./lam primitives

# 2. Verify acyclic DAG, sigil naming, static GPU shapes, and test fixtures (VM or compiled C99)
./lam check -corpus lam_kochin/kochin.lam -problems lam_kochin/problems.json -all -backend c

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

To test how far 36–89 lines of Laminate scale on real 3D physics, we built six progressive solvers benchmarked on a fanless Apple M1 laptop—achieving **`8.4×–25.2×`** speedups over Swift + Apple MLX GPU, **`763×–1,512×`** faster 3D reverse-mode mesh gradients (`0` manual AD lines, cutting hull wave drag **`-28.4%`**), **`79%–84%`** of the M1's physical memory-bandwidth roofline (up to **`1.03 billion`** 3D two-phase cell updates/sec), **`0.64`-cell** water–air interface sharpness on $128^3 = 2.10\text{M}$ cells, and direct agreement with **Martin & Moyce** and **MARIN** laboratory wave-tank sensors. See **[`docs/CFD.md`](docs/CFD.md)** and **[`docs/cfd.html`](docs/cfd.html)** for the plain-English introduction, speed/quality breakdown, and interactive visualizations.

### Repository Layout
- [`pkg/ast/`](pkg/ast/) — Tokenizer, acyclic DAG AST, bidirectional `[plumb]`/`[comp]` sigil naming validation, and two-tier static cost ledger.
- [`pkg/lam/`](pkg/lam/) — `SymVal` symbolic evaluator, target-aware pull-array C99 & Apple Metal codegen (`compile.go`), multi-stage GPU layup pipeline generator (`bench.go`), VM dynamic cost profiler (`vm.go`), and source-to-source reverse-mode AD (`grad.go`).
- [`cmd/lam/`](cmd/lam/) — Unified `lam` CLI (`primitives`, `check`, `stats`, `compile`, `pipeline`, `grad`).
- [`docs/index.html`](docs/index.html) & [`docs/cfd.html`](docs/cfd.html) (plus [`docs/CFD.md`](docs/CFD.md)) — Separate interactive documentation for **Part I: Language & Compiler Pipeline** and **Part II: 3D CFD & Hydrodynamics Experiments** (built by [`scripts/build_gh_pages.py`](scripts/build_gh_pages.py)).
- [`lam_hydro/`](lam_hydro/), [`lam_kochin/`](lam_kochin/), [`lam_ad/`](lam_ad/), [`lam_urans/`](lam_urans/), [`lam_vof/`](lam_vof/), [`lam_interfoam/`](lam_interfoam/) — Verified `.lam` physics corpora, test suites, benchmark fixtures, and emitted `.metal` shaders.
