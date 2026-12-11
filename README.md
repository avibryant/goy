# Goy (`gzip` + `Joy`)

Experiments in **MDL concatenative code compression** and **emergent vocabulary invention** with LLM agents.

Because composition in a Joy-style concatenative language is associative juxtaposition, any balanced span of words and quotations is already a valid word definition with **zero parameter-binding or call-site syntax tax**. Counting every word reference (regardless of identifier length), literal, `[`, `]`, `:`, and `;` as `1` lexeme turns Forth/Joy factoring into exact grammar compression (`NetSaved = uses * (k - 1) - (k + 3) >= 1`) without penalizing thoughtful semantic names.

Because Goy disallows named self-recursion in favor of anonymous combinators (`while`, `fold`, `map`, `filter`, `branch`, `dip`, `i`), every dictionary word is a pure acyclic DAG macro—allowing deterministic tooling to inline the entire codebase down to base primitives or re-compress from scratch at any step.

## Quickstart

```bash
go test ./...
go build -o goy ./cmd/goy

# Verify and inspect the 1-DOF + 2-DOF 3D boat hull hydrostatics simulator:
./goy check -corpus hydro/hydrostatics.goy -problems hydro/problems.json -all
./goy stats -corpus hydro/hydrostatics.goy
./goy suggest -corpus hydro/hydrostatics.goy

# Verify and inspect the 15-problem general curriculum experiment:
./goy check -corpus experiments/online/corpus.goy -problems benchmarks/problems.json -all
./goy stats -corpus experiments/online/corpus.goy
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
