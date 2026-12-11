# Goy (`gzip` + `Joy`) Compression Experiment Results

## Setup
- **Base Language**: 24 primitives (`dup`, `drop`, `swap`, `dip`, `+`, `-`, `*`, `/`, `%`, `=`, `<`, `>`, `not`, `and`, `or`, `cons`, `uncons`, `empty?`, `i`, `branch`, `while`, `map`, `filter`, `fold`), unified homoiconic lists/quotations, acyclic word definitions (`: name body... ;`).
- **MDL Lexeme Objective**: Every word reference (regardless of name length), literal, `[`, `]`, `:`, `;` = `1` lexeme. Word definition `: name body ;` costs `len(body) + 3`. Every word in the dictionary must strictly earn `NetSaved >= 1`.
- **Protocol**: 15 progressive tasks (`p01_hypot_sq` through `p15_primes_up_to`). In the online regime, fresh `flash` agents solved tasks strictly sequentially (`k = 1..15`) with future problems hidden from the workspace, using only `corpus.goy` (existing dictionary + prior solutions) and `./goy` deterministic tooling (`check`, `stats`, `suggest`, `extract`, `inline`, `prune`, `expand`).

## Headline Comparison (All 15 Problems Passing)

| Regime | Dict Words | Dict Lexemes | Solution Lexemes | **Total Lexemes** | vs. Idiomatic Raw |Expanded Primitives |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **1. Idiomatic Raw Primitives** (`flash`, no dict) | 0 | 0 | 340 | **340** | — | 340 |
| **2. Idiomatic Raw + Mechanical Re-Pair** (`gzip` + hole combinators) | 8 (`w1..w8`) | 75 | 217 | **292** | `-14.1%` | 340 |
| **3. Superoptimized Golfed Primitives** (`Carbon-High`, 2h branchless hacks) | 0 | 0 | 268 | **268** | `-21.2%` | 268 |
| **4. Golfed Primitives + Mechanical Re-Pair** | 4 (`w1..w4`) | 31 | 228 | **259** | `-23.8%` | 268 |
| **5. Online Cumulative Dict + Structural Rewrites + Naming** (`flash`) | 8 (named) | 84 | 137 | **221** | **`-35.0%`** | 400 |

## Step-by-Step Progression (`k = 1..15`)

| Step | Problem | Idiomatic Raw | Raw + Re-Pair | **Online Compressed** | Online Expanded | Active Dictionary (`NetSaved >= 1`) |
| ---: | --- | ---: | ---: | ---: | ---: | --- |
| 1 | `p01_hypot_sq` | 6 | 6 | **6** | 6 | *(empty)* |
| 2 | `p02_abs_diff` | 18 | 18 | **17** | 17 | *(empty)* |
| 3 | `p03_clamp` | 49 | 46 | **47** | 54 | `dupd`, `select` |
| 4 | `p04_gcd` | 75 | 72 | **61** | 89 | `over` *(replaced `dupd`)*, `select`, `abs` |
| 5 | `p05_sum_squares` | 82 | 79 | **68** | 96 | `over`, `select`, `abs` |
| 6 | `p06_l1_norm` | 98 | 89 | **74** | 114 | `over`, `select`, `abs` |
| 7 | `p07_count_in_range` | 121 | 112 | **95** | 139 | `over`, `select`, `abs` |
| 8 | `p08_iota` | 141 | 132 | **115** | 159 | `over`, `select`, `abs` |
| 9 | `p09_factorial` | 159 | 150 | **125** | 184 | `over`, `select`, `abs`, `iota` |
| 10 | `p10_reverse` | 166 | 157 | **132** | 191 | `over`, `select`, `abs`, `iota` |
| 11 | `p11_palindrome` | 175 | 163 | **139** | 200 | `over`, `select`, `abs`, `iota`, `reverse` |
| 12 | `p12_range_span` | 224 | 205 | **156** | 279 | `over`, `select`, `max`, `abs`, `iota`, `reverse` |
| 13 | `p13_dot_product` | 241 | 221 | **170** | 304 | `over`, `select`, `max`, `abs`, `iota`, `reverse`, `map-sum` |
| 14 | `p14_collatz_steps` | 273 | 252 | **201** | 335 | `over`, `select`, `max`, `abs`, `iota`, `reverse`, `map-sum` |
| 15 | `p15_primes_up_to` | 340 | 292 | **221** | 400 | `over`, `select`, `max`, `abs`, `iota`, `reverse`, `map-sum`, `count-with` |

## Final Emergent Corpus (`experiments/online/corpus.goy`)

```goy
# === Dictionary ===
: over [ dup ] dip swap ;
: select [ swap ] [ ] branch drop ;
: max over over < select ;
: abs dup -1 * max ;
: iota [ ] swap [ dup 0 > ] [ dup 1 - [ swap cons ] dip ] while drop ;
: reverse [ ] [ swap cons ] fold ;
: map-sum map 0 [ + ] fold ;
: count-with cons filter [ drop 1 ] map-sum ;

# === Solutions ===
@p01_hypot_sq dup * swap dup * + ;
@p02_abs_diff - abs ;
@p03_clamp [ max ] dip over over > select ;
@p04_gcd [ dup 0 = not ] [ swap over % ] while drop abs ;
@p05_sum_squares [ dup * ] map-sum ;
@p06_l1_norm [ abs ] map-sum ;
@p07_count_in_range [ [ over > swap ] dip > or not ] cons count-with ;
@p08_iota iota ;
@p09_factorial iota 1 [ * ] fold ;
@p10_reverse reverse ;
@p11_palindrome dup reverse = ;
@p12_range_span uncons over [ swap over over over > select [ max ] dip ] fold - ;
@p13_dot_product [ [ uncons swap ] dip * ] map-sum swap drop ;
@p14_collatz_steps 0 swap [ dup 1 > ] [ dup 2 % 0 = [ 2 / ] [ 3 * 1 + ] branch swap 1 + swap ] while drop ;
@p15_primes_up_to iota [ dup iota swap [ swap % 0 = ] count-with 2 = ] filter ;
```
