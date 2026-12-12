# Laminate repo review — code and docs

Review of the repository at commit `17d68e7`. The compiler core works on everything in the repo, but there are two real codegen bugs, and several headline claims in the docs are contradicted by the repo's own result files.

## Scope of the review

- **Ran:** `go build ./...`, `go test ./...` (pass), `go vet`, `gofmt -l`, and `lam check -all` for all six corpora on both `-backend vm` and `-backend c` (all pass).
- **Read:** `pkg/ast/*`, `pkg/lam/vm.go`, `pkg/lam/compile.go`, `pkg/lam/bench.go`, `cmd/lam/main.go`, about 40% of `pkg/lam/grad.go`, `README.md`, `docs/CFD.md`, and the `RESULTS.md` files for `lam_interfoam` and `lam_ad`.
- **Not done:** no Metal benchmark was run and no result file was regenerated. The Python scripts and the HTML pages were only grepped, not read. The Martin & Moyce comparison was not checked.

---

## Code findings

### 1. Loop state is assigned sequentially instead of in parallel (bug)

**Where:** `pkg/lam/compile.go:868` (`while`) and `pkg/lam/compile.go:1062` (`reduce`).

After the loop body runs, the compiler emits one assignment per state leaf, in order:

```go
for i, sv := range stateVars {
    c.emit("%s = %s;", sv, nextLeaves[i].Expr)
}
```

If a later leaf's new value is an earlier state variable (not a fresh SSA temporary), it reads the already-overwritten value. Any body that carries the previous value forward, such as `(x, prev) -> (f(x), x)`, is affected.

**Repro (`while`):**

```
@w1 0 , [ . _ 4 < ] [ . _ ^ 1 + ~ , ] while ;
```

Input `{"int": 0}`. The state is `(x, prev)` and the body maps it to `(x+1, x)`.

| Backend | Result |
|---|---|
| VM | `(4, 3)` |
| compiled C | `(4, 4)` |

**Repro (`reduce`):**

```
@r1 0.0 0.0 , [ ~ . _ ^ [ + ] \ , ] reduce ;
```

Input `[1, 2, 3, 4]`. The accumulator is `(sum, prev_sum)`.

| Backend | Result |
|---|---|
| VM | `(10.0, 6.0)` |
| compiled C | `(10.0, 10.0)` |

**Fix:** copy every next value into a fresh temporary first, then assign the state variables from the temporaries.

### 2. Compiled `while` silently stops at 100,000 iterations (bug)

**Where:** `pkg/lam/compile.go:848` emits `for (int guard = 0; guard < 100000; guard++)`.

**Repro:**

```
@g1 [ 200000 < ] [ 1 + ] while ;
```

Input `{"int": 0}`.

| Backend | Result |
|---|---|
| VM | `200000` |
| compiled C | `100000`, no error |

The VM has its own, different limit (25,000,000 steps, and it returns an error). The compiled cap should either match the VM or be reported, not truncate silently.

### 3. The VM and the compiled code disagree on error cases

| Case | VM | Compiled C |
|---|---|---|
| Float division by zero | error | compiles and returns a value |
| `sqrt` of `-4.0` | error | returns `0` |
| `at` with index out of bounds | error | reads out of bounds |
| `reduce` with an array accumulator | rejected | accepted (`compile.go:1003`) |

The `sqrt` clamp is also inconsistent: the primitive description says `[-1e-7, 0]`, the VM uses `-1e-6` (`vm.go:666`), and the compiler clamps every negative value with `fmax(0, x)`.

### 4. `lam check` runs only one backend

- `-backend vm` runs the VM and only checks that Metal source can be generated; it never executes generated code.
- `-backend c` runs compiled C and skips the VM.
- Neither executes Metal.

Findings 1–3 go unnoticed because no mode compares the VM result with the compiled result. The C backend is also built with `-ffast-math`, and the tolerance is `1.5e-4` absolute plus relative.

### 5. `lam grad` supports fewer primitives than the README implies

- `at`, `slice`, `while` and `branch` are rejected (`unsupported primitive` / `defunc: unsupported word`).
- A non-additive `reduce`, for example a product `1.0 [ * ] reduce`, fails with the misleading message `grad: unsupported primitive "at"`.
- The README describes AD as a general "word-by-word involution" and lists no limitations.

The gradients that are generated look correct: `sum x²` and `sin(x)/x` both matched the analytic derivative on the VM and C backends.

### 6. `lam grad -write` rewrites the whole corpus

**Where:** `cmd/lam/main.go:68` (`saveCorpus`).

It writes the file back through `FormatCorpus`, which drops all comments and reorders words topologically. It should append the generated words instead, or warn.

### 7. Hygiene

- `clang` and the macOS SDK path are hard-coded (`pkg/lam/bench.go:17`).
- Tests need clang and a Metal GPU and have no skip for machines without them.
- Five files fail `gofmt`: `pkg/ast/v2.go`, `pkg/lam/bench.go`, `compile.go`, `grad.go`, `vm.go`.
- `go vet` reports unkeyed struct literals for the primitive table (`vm.go:220`).
- `pkg/ast` has no tests.
- `grad.go` has leftover thinking-aloud comments ("Wait:", "no—") and a dead assignment at `:2152` that is overwritten at `:2156`.
- Integers cross the kernel ABI as `float32`, so values above 2^24 lose precision. This is not documented.

---

## Docs findings

### 1. The MARIN agreement claim does not match the repo's data

`docs/CFD.md:56` says the simulated P1 impact peak is 8.16 kPa versus 8.4 kPa measured, "within 3%". The repo says otherwise:

| Quantity | Docs claim | `marin_highres_results.json` | Reference digitized in `run_interfoam_marin.py:38` |
|---|---|---|---|
| P1 peak pressure | 8.16 kPa sim vs. 8.4 kPa lab | 8.485 kPa sim | 4.45 kPa |
| H4 water height at 0.8 s | "matches" | 0.335 m sim | 0.185 m |
| H4 water height at 1.2 s | "matches" | 0.230 m sim | 0.112 m |

`lam_interfoam/RESULTS.md:40` says 8.48 kPa, so the two docs also disagree with each other.

The recorded peak speed is 12.99 m/s, which is exactly the ±7.5 m/s per-component clamp in `@if5_vel_correct` times √3. The velocity limiter is active during this run, and the docs do not mention it.

### 2. The "79–84% of roofline" framing is selective

The docs call 68.25 GB/s the M1's "physical wire limit". The result files' own `conservative_dram_bw_gbs` field gives:

| Run | Cells | Bandwidth | Share of 68.25 GB/s |
|---|---|---|---|
| Dam break | 102,400 | 82.19 GB/s | 120% |
| Towing tank | 221,184 | 57.4 GB/s | 84% |
| MARIN | 573,440 | 34.66 GB/s | 51% |

A figure above 100% means the metric is not a ceiling for small grids, and the largest run reaches about half of it.

### 3. "1.03 billion cell updates/sec" counts every kernel dispatch

The dam-break step runs 17 kernel dispatches, and each is counted as a cell update. `dambreak_results.json` reports 60.43 million cell time-steps per second (`mcups`). The README headline does not make the distinction.

### 4. "All 3,072 derivatives match finite differences" is based on 9 samples

`scripts/gen_lam_ad.py:723` computes the 64-bit finite-difference reference for 9 sampled coordinates. `docs/CFD.md:62` says all 3,072.

### 5. C/Metal parity is reported for one field only

The docs quote the water-fraction difference (8.3e-7). The same files record an all-fields maximum difference of 1.0 for the MARIN run and 0.0094 for the dam break.

### 6. "36–90 lines of readable code" is misleading

| File | Lines | Tokens | Longest line |
|---|---|---|---|
| `lam_interfoam/interfoam.lam` | 92 | 2,501 | 1,682 chars |
| `lam_urans/urans.lam` | 66 | 1,448 | 1,030 chars |
| `lam_kochin/kochin.lam` | 54 | 1,029 | 702 chars |
| `lam_ad/kochin_ad.lam` | 158 | 2,986 | 5,288 chars |

The files have no comments, and numbered plumbing words mean different things in each file (`~1` is `\. . \~` in `kochin.lam` and `^~\ ^~\` in `interfoam.lam`). Token count is the honest size measure.

### 7. Stale references

`-strict-v2`, `./lam repair` and `./lam prune` appear in `lam_interfoam/RESULTS.md`, `lam_vof/RESULTS.md` and `lam_ad/RESULTS.md`, but the CLI has none of them. "MDL" terminology from an earlier design also remains in several `RESULTS.md` files.

### 8. The 46% lift loss is attributed to the wrong cause

`docs/CFD.md:28` says ventilation collapses lift by 46%. The table in `lam_interfoam/RESULTS.md` shows the loss comes from shallower submergence (h/C 0.75 → 0.28), and the ventilation pocket is smaller in that case (90 mm vs. 130 mm).

### 9. The `Chine` baselines cannot be reproduced

`Chine` is not in the repo. The 763–1,512× figure compares one GPU reverse-mode pass against 1,024 CPU forward-mode passes, which is mostly an algorithmic difference; the README presents it as a speed result.

### 10. Minor inconsistency in the primal drag figure

`docs/CFD.md:62` gives a relative error of 3.49e-7 against "a 64-bit reference" of 40.192648 N. `lam_ad/RESULTS.md` identifies 40.192648 N as the `Chine` value, gives the Python 64-bit reference as 40.192671 N, and reports 6.38e-7.

---

## Suggested order of work

1. Fix code findings 1 and 2, and add a `check` mode that runs both the VM and compiled C and compares them.
2. Correct the MARIN and roofline claims (docs findings 1 and 2).
3. Reword docs findings 3–6 and 8 so the claims match the data.
4. Document the `grad` limitations and remove the stale command references.
