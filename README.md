# Goy (`gzip` + `Joy`)

Experiments in **MDL concatenative code compression** and **emergent vocabulary invention** with LLM agents.

Because composition in a Joy-style concatenative language is associative juxtaposition, any balanced span of words and quotations is already a valid word definition with **zero parameter-binding or call-site syntax tax**. Counting every word reference (regardless of identifier length), literal, `[`, `]`, `:`, and `;` as `1` lexeme turns Forth/Joy factoring into exact grammar compression (`NetSaved = uses * (k - 1) - (k + 3) >= 1`) without penalizing thoughtful semantic names.

Because Goy disallows named self-recursion in favor of anonymous combinators (`while`, `fold`, `map`, `filter`, `branch`, `dip`, `i`), every dictionary word is a pure acyclic DAG macro—allowing deterministic tooling to inline the entire codebase down to base primitives or re-compress from scratch at any step.

## Quickstart

```bash
go test ./...
go build -o goy ./cmd/goy
go build -buildvcs=false -o goya ./cmd/goya

# 1. Goya (Unboxed Tuples + Parallel SOACs -> C99 SIMD & Apple Metal GPU):
./goya check -corpus goya_hydro/hydrostatics.goya -problems goya_hydro/problems.json -all -backend c
./goya stats -corpus goya_hydro/hydrostatics.goya
./goya compile -corpus goya_hydro/hydrostatics.goya -problems goya_hydro/bench_4096.json -entry g5_batch_2dof_eq -out /tmp/goya_metal

# 2. Original Goy (Homoiconic Lists) 1-DOF + 2-DOF hull hydrostatics simulator:
./goy check -corpus hydro/hydrostatics.goy -problems hydro/problems.json -all
./goy stats -corpus hydro/hydrostatics.goy

# 3. 15-problem general curriculum experiment:
./goy check -corpus experiments/online/corpus.goy -problems benchmarks/problems.json -all
```

## CLI Commands (`./goy`)
- `goy primitives` — List the 27 base primitives and their stack effects.
- `goy eval [-corpus file.goy] "<expr>"` — Evaluate an expression and report resulting stack, lexemes, and VM steps.
- `goy check -corpus file.goy -problems probs.json [-all]` — Validate acyclic dictionary DAG and run test suites (`1e-5` float tolerance).
- `goy stats -corpus file.goy` — Exact lexeme ledger, per-word cost/uses/`NetSaved`, and primitive expansion ratio.
- `goy suggest -corpus file.goy` — Deterministic contiguous span & 1-hole/2-hole quotation-combinator miner + multi-step Re-Pair lookahead.
- `goy extract` / `goy inline` / `goy prune` / `goy repair` / `goy expand` — Deterministic test-gated AST refactoring tools.

## Experiments

1. **[15-Problem Online Compression vs. Baselines](RESULTS.md)** ([`experiments/online/corpus.goy`](experiments/online/corpus.goy))
   - Sequential blinded authoring + structural refactoring + naming (`221` lexemes) vs. idiomatic raw primitives (`340`), blind mechanical Re-Pair (`292`), and branchless code-golfed primitives + Re-Pair (`259`).
2. **[3D Polygonal Boat Hull Hydrostatics & 2-DOF Free-Trim Simulator](hydro/RESULTS.md)** ([`hydro/hydrostatics.goy`](hydro/hydrostatics.goy))
   - Built incrementally across 11 milestones from 27 primitives: 2D rotations, Sutherland–Hodgman waterline clipping, Green's-theorem section moments, wetted waterplane inertia, 3D station trapezoidal integration, Pegasus regula-falsi root-finding, coupled 2-DOF sinkage + pitch free-trim equilibrium, $GZ(\phi)$ curves, AVS capsize zero-crossings, and dynamical stability energy.
   - Compresses **19,239 expanded primitive lexemes** into **1,051 total lexemes (`5.5%`, 18.3x compression)** across a 10-level deep, 53-word named dictionary DAG matching the mechanical Re-Pair floor to the single lexeme.
3. **[Goya: Unboxed Tuples & Parallel Array SOACs Compiling to Apple Metal GPU](goya_hydro/RESULTS.md)** ([`goya_hydro/hydrostatics.goya`](goya_hydro/hydrostatics.goya), [`goya_hydro/generated_2dof.metal`](goya_hydro/generated_2dof.metal))
   - Replaces heap-allocated `cons`/`uncons` lists with compile-time unboxed `pair`/`unpair` tuples and parallel array combinators (`map`, `zip`, `reduce`, `rotate`, `slice`, `at`, `select`, `curry`, `while`).
   - Compresses **23,786 expanded primitive lexemes** into **856 total lexemes (`3.6%`, 27.8x compression — beating blind Re-Pair's `865`)** and lowers directly to zero-allocation C99 (`50,494` 2-DOF solves/sec) and an Apple M1 Metal compute shader achieving **3.28 million coupled 2-DOF free-trim equilibrium solves/sec (`72,000x` speedup, `1.15e-6` max error)**.
4. **[Head-to-Head vs. `Chine`: 3D Kochin Wave-Resistance & 2D Kelvin Ship-Wake Engine](goya_kochin/RESULTS.md)** ([`goya_kochin/kochin.goya`](goya_kochin/kochin.goya), [`docs/index.html`](docs/index.html))
   - Compresses `Chine`'s 769-SLOC / 6,332-token Swift + MLX/Metal 3D Kochin free-surface wave-resistance & 2D Kelvin ship-wake subsystem into **51 SLOC / 1,011 lexemes** (`6.3x` smaller source, expanding `5.0x` to `5,058` primitives).
   - Outperforms `Chine` across every kernel on Apple M1: **11.7x** faster 3D curved-quad Gauss–Legendre quadrature in single-core C99 (`7.9 µs` vs. `92.7 µs` via an emergent 2D Walsh–Hadamard bilinear basis), **3.1x** faster 1,024-mode 3D body+wake Kochin spectrum on Metal (`1.18 ms` vs. `3.64 ms` MLX-Metal hybrid), and **25.2x** faster 4,096-point 2D Kelvin ship-wake synthesis (`0.61 ms` vs. `15.31 ms` 8-core GCD, `3.5e-7` $R_W$ parity).
