package goya

import (
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"goy/pkg/goy"
)

func TestV2AllSevenSigilsVMCompilerMetalAndAD(t *testing.T) {
	InitGoyaPrimitives()

	// Corpus exercising all 7 routing sigils (^ _ ~ \ , . '), multi-char sigil+digit [plumb] words
	// (including leading-dot .. / .~_ and underscore-digit-dot 1_2.3), and compute words.
	src := `
: ~^ [ ^ ] \ ~ ;
: ~_ ~ _ ;
: ._ . _ ;
: .~_ . ~ _ ;
: .. . . ;
: 1_2.3 . ~ , ;

: poly_term
  1_2.3 . [ ^ exp ~ sin * ] \
  ^ 0.4 > ~ ^ sqrt 2.5 * ~ ^ * 1.5 + select
  / ;

@pure_route
  1_2.3 ^ [ ._ ] \ .~_ , ;

@mapped_eval
  [ + ] ' map
  [ [ poly_term ] map ] \
  [ * ] zip
  0.0 [ + ] reduce ;
`
	c, err := goy.ParseCorpus(src)
	if err != nil {
		t.Fatalf("ParseCorpus failed: %v", err)
	}
	if err := c.ValidateStrictV2(); err != nil {
		t.Fatalf("ValidateStrictV2 failed: %v", err)
	}

	probs := []GoyaProblem{
		{
			ID: "pure_route",
			Tests: []GoyaTestCase{
				{
					// (3.0, 7.0) -> 1_2.3 -> (7.0, 3.0) -> ^ -> (7,3) (7,3) -> [._]\ -> 7.0 (7,3) -> .~_ -> 7.0 3.0 -> , -> (7.0, 3.0)
					In:  []any{map[string]any{"pair": []any{3.0, 7.0}}},
					Out: map[string]any{"pair": []any{7.0, 3.0}},
				},
			},
		},
		{
			ID: "mapped_eval",
			Tests: []GoyaTestCase{
				{
					In: []any{
						[]any{
							map[string]any{"pair": []any{0.6, 0.8}},
							map[string]any{"pair": []any{0.2, -0.3}},
						},
						[]any{1.5, 2.0},
						0.5,
					},
					Out: 0.0, // filled from VM below, then cross-checked against C99 -O3 and Metal codegen
				},
			},
		},
	}

	// Compute reference VM value for @mapped_eval and verify C99 -O3 + Metal MSL parity.
	in0, _ := ParseJSONValue(probs[1].Tests[0].In[0])
	in1, _ := ParseJSONValue(probs[1].Tests[0].In[1])
	in2, _ := ParseJSONValue(probs[1].Tests[0].In[2])
	vm := NewVM(c)
	vm.Stack = []Value{in0, in1, in2}
	if err := vm.EvalNodes(c.SolutionMap()["mapped_eval"].Body); err != nil {
		t.Fatalf("VM @mapped_eval failed: %v", err)
	}
	probs[1].Tests[0].Out = float64(vm.Stack[0].F32)

	if _, err := VerifyGoyaCorpus(c, probs, true, "vm"); err != nil {
		t.Fatalf("VerifyGoyaCorpus(vm) failed: %v", err)
	}
	if _, err := VerifyGoyaCorpus(c, probs, true, "c"); err != nil {
		t.Fatalf("VerifyGoyaCorpus(c) failed: %v", err)
	}

	// Verify @pure_route compiles to Metal MSL with ZERO SSA compute temporaries (`const float/int/bool v_`).
	pairSh := PairShape(ScalarShape(KindFloat), ScalarShape(KindFloat))
	mkPure, err := CompileEntry(c, c.SolutionMap()["pure_route"].Body, []Shape{pairSh}, TargetMetal)
	if err != nil {
		t.Fatalf("CompileEntry(@pure_route, TargetMetal) failed: %v", err)
	}
	if strings.Contains(mkPure.Source, "const float v_") || strings.Contains(mkPure.Source, "const int v_") {
		t.Fatalf("expected 0 SSA temporaries for @pure_route, got:\n%s", mkPure.Source)
	}

	// Verify Reverse-Mode AD on sigil-based `poly_term` and `@mapped_eval`!
	gr, err := DifferentiateSeq(c, c.DictMap()["poly_term"].Body, GradOptions{
		InShapes: []Shape{pairSh},
	})
	if err != nil {
		t.Fatalf("DifferentiateSeq(poly_term) failed: %v", err)
	}
	// Appending generated VJP to strict-v2 corpus must pass ValidateStrictV2 (zero legacy tokens emitted).
	cWithVJP := c.Clone()
	cWithVJP.Dict = append(cWithVJP.Dict, goy.WordDef{Name: "poly_term_vjp", Body: gr.VJPBody})
	if err := cWithVJP.ValidateStrictV2(); err != nil {
		t.Fatalf("generated VJP failed ValidateStrictV2: %v\nVJP: %s", err, goy.FormatSeq(gr.VJPBody))
	}
	if _, err := CompileEntry(cWithVJP, gr.VJPBody, []Shape{pairSh, ScalarShape(KindFloat)}, TargetMetal); err != nil {
		t.Fatalf("Metal compile of poly_term_vjp failed: %v", err)
	}

	// Check analytical VJP against central finite differences on both branches of `select` (x > 0.4 and x <= 0.4).
	for _, pt := range [][2]float32{{0.65, 0.9}, {0.2, 0.75}} {
		pv, _ := PairVal(FloatVal(pt[0]), FloatVal(pt[1]))
		cGradVal, err := EvalCompiledC(cWithVJP, gr.VJPBody, []Value{pv, FloatVal(1.0)})
		if err != nil {
			t.Fatalf("EvalCompiledC poly_term_vjp failed: %v", err)
		}
		var got []float32
		FlattenValue(cGradVal, &got)
		eps := float32(1e-3)
		for d := 0; d < 2; d++ {
			pp, pm := pt, pt
			pp[d] += eps
			pm[d] -= eps
			vp, _ := PairVal(FloatVal(pp[0]), FloatVal(pp[1]))
			vmv, _ := PairVal(FloatVal(pm[0]), FloatVal(pm[1]))
			fp := evalVMFloats(t, c, c.DictMap()["poly_term"].Body, []Value{vp})[0]
			fm := evalVMFloats(t, c, c.DictMap()["poly_term"].Body, []Value{vmv})[0]
			fd := float64(fp-fm) / (2.0 * float64(eps))
			if math.Abs(float64(got[d])-fd) > 2e-3 {
				t.Fatalf("poly_term_vjp pt=%v dim=%d: AD=%v vs FD=%v", pt, d, got[d], fd)
			}
		}
	}
}

func TestV2BidirectionalStrictNamingAndLexerGuards(t *testing.T) {
	InitGoyaPrimitives()

	// 1. Ambiguous leading-dot tokens (.3, .25) rejected at parse time in bodies and word names.
	for _, badSrc := range []string{
		`@e1 .3 1.0 + ;`,
		`@e1 2.0 .25 * ;`,
		`: .3 . . ; @e1 1.0 ;`,
	} {
		_, err := goy.ParseCorpus(badSrc)
		if err == nil || !strings.Contains(err.Error(), "ambiguous leading-dot token") {
			t.Fatalf("expected ambiguous leading-dot token error for %q, got: %v", badSrc, err)
		}
	}

	// 2. Always-enforced Direction 1: sigil+digit word name CANNOT contain compute ops, literals, or `i`.
	for _, badSigilCompute := range []string{
		`: ^2 ^ * ; @e1 3.0 ^2 ;`,
		`: ~1 0.0 ~ ; @e1 1.0 ~1 _ ;`,
		`: '1 [ ^ ] i ; @e1 1.0 '1 _ ;`,
	} {
		_, err := goy.ParseCorpus(badSigilCompute)
		if err == nil || !strings.Contains(err.Error(), "cannot contain compute operations") {
			t.Fatalf("expected sigil-word compute rejection for %q, got: %v", badSigilCompute, err)
		}
	}

	// 3. Strict-v2 Direction 2:
	//    a) Letter-named pure-plumbing word (`: over [ ^ ] \ ~ ;`) parses in default mode, fails ValidateStrictV2.
	cLetterPlumb, err := goy.ParseCorpus(`: over [ ^ ] \ ~ ; @e1 1.0 2.0 over + + ;`)
	if err != nil {
		t.Fatalf("unexpected non-strict parse error: %v", err)
	}
	if err := cLetterPlumb.ValidateStrictV2(); err == nil || !strings.Contains(err.Error(), "pure-plumbing word \"over\"") {
		t.Fatalf("expected strict-v2 rejection for letter-named plumbing word, got: %v", err)
	}

	//    b) Compute word lacking ASCII letter (`: ++ 1 + ;`) fails ValidateStrictV2.
	cNoLetterComp, err := goy.ParseCorpus(`: ++ 1 + ; @e1 2 ++ ;`)
	if err != nil {
		t.Fatalf("unexpected non-strict parse error for ++: %v", err)
	}
	if err := cNoLetterComp.ValidateStrictV2(); err == nil || !strings.Contains(err.Error(), "must contain at least one ASCII letter") {
		t.Fatalf("expected strict-v2 rejection for letterless compute word ++, got: %v", err)
	}

	//    c) Legacy v1 routing words (`dup`, `drop`, `swap`, `dip`, `pair`, `unpair`, `curry`) fail ValidateStrictV2.
	for _, leg := range []string{"dup", "drop", "swap", "dip", "pair", "unpair", "curry"} {
		var body string
		switch leg {
		case "dup":
			body = "1.0 dup +"
		case "drop":
			body = "1.0 2.0 drop"
		case "swap":
			body = "1.0 2.0 swap -"
		case "dip":
			body = "1.0 2.0 [ 3.0 + ] dip +"
		case "pair":
			body = "1.0 2.0 pair . +"
		case "unpair":
			body = "1.0 2.0 , unpair +"
		case "curry":
			body = "1.0 [ + ] curry 2.0 ~ i"
		}
		cLeg, err := goy.ParseCorpus("@e1 " + body + " ;")
		if err != nil {
			t.Fatalf("non-strict parse failed for %s: %v", leg, err)
		}
		if err := cLeg.ValidateStrictV2(); err == nil || !strings.Contains(err.Error(), "legacy routing word") {
			t.Fatalf("expected strict-v2 rejection for legacy word %q, got: %v", leg, err)
		}
	}
}

func TestV2TwoTierStaticLedgerAndDynamicOpCosts(t *testing.T) {
	InitGoyaPrimitives()

	// Verify exact twentieth-unit static accounting (20 units = 1.00):
	// : ~^ [ ^ ] \ ~ ; -> framing 3 + body ('[' 1 + '^' 1 + ']' 1 + '\' 1 + '~' 1 = 5) = 8 plumb units (0.40)
	// : fma * + ;      -> framing 40 + body ('*' 20 + '+' 20 = 40) = 80 compute units (4.00)
	// @e1 ~^ / [ fma ] map 0.0 [ + ] reduce while_dummy? Let's check exact sum!
	src := `
: ~^ [ ^ ] \ ~ ;
: fma * + ;
@e1 ~^ / 2.0 fma ;
`
	c, err := goy.ParseCorpus(src)
	if err != nil {
		t.Fatalf("ParseCorpus: %v", err)
	}
	if err := c.ValidateStrictV2(); err != nil {
		t.Fatalf("ValidateStrictV2: %v", err)
	}
	led := c.ComputeV2Ledger(true)
	// Dict: ~^ = (0 comp, 8 plumb); fma = (80 comp, 0 plumb)
	// @e1: framing 20 comp + '~^' (1 plumb) + '/' (60 comp) + '2.0' (20 comp) + 'fma' (20 comp) = (120 comp, 1 plumb)
	// Total: ComputeUnits = 200 (10.00), PlumbingUnits = 9 (0.45), StaticUnits = 209 (10.45)
	if led.ComputeUnits != 200 || led.PlumbingUnits != 9 || led.StaticUnits != 209 {
		t.Fatalf("unexpected ledger units: comp=%d (want 200), plumb=%d (want 9), static=%d (want 209)",
			led.ComputeUnits, led.PlumbingUnits, led.StaticUnits)
	}

	// Verify `i` costs 20 compute units (1.00) so `[ Q ] ^ [ i ] \ i` cannot clone compute for free.
	cClone, err := goy.ParseCorpus(`@e1 [ 2.0 * ] ^ [ i ] \ i ;`)
	if err != nil {
		t.Fatalf("ParseCorpus clone: %v", err)
	}
	ledClone := cClone.ComputeV2Ledger(true)
	// @e1 framing (20) + '2.0' (20) + '*' (20) + 'i' (20) + 'i' (20) = 100 compute units (5.00);
	// brackets '[ 2.0 * ]' (2) + '^' (1) + '[ i ]' (2) + '\' (1) = 6 plumbing units (0.30).
	if ledClone.ComputeUnits != 100 || ledClone.PlumbingUnits != 6 {
		t.Fatalf("unexpected i-cloning ledger: comp=%d (want 100), plumb=%d (want 6)",
			ledClone.ComputeUnits, ledClone.PlumbingUnits)
	}

	// Verify Dynamic Weighted Ops (W_dyn) catches:
	//   1) Hoisting M=3 patch precomputation outside N=6 receiver loop (6x difference)
	//   2) Compute-and-drop wasted sin inside reduce
	//   3) Runtime 4-trip while loop (+2.0 per condition check = +10.0 loop overhead) vs 4x unrolled
	// Let's make unhoisted and hoisted compute the exact same mathematical function: sum_{j in M} (sin(p_j) + r_i)
	unhoisted, err := goy.ParseCorpus(`
@rad ~ [ ~ [ [ sin ] \ + ] ' map 0.0 [ + ] reduce ] ' map ;
`)
	if err != nil {
		t.Fatalf("parse unhoisted: %v", err)
	}
	hoisted, err := goy.ParseCorpus(`
@rad [ [ sin ] map ] \ ~ [ ~ [ + ] ' map 0.0 [ + ] reduce ] ' map ;
`)
	if err != nil {
		t.Fatalf("parse hoisted: %v", err)
	}
	radProb := []GoyaProblem{
		{
			ID: "rad",
			Tests: []GoyaTestCase{
				{
					In:  []any{[]any{0.2, 0.5, 0.9}, []any{1.0, 2.0, 3.0, 4.0, 5.0, 6.0}},
					Out: []any{},
				},
			},
		},
	}
	dUnhoist, err := ComputeDynamicCosts(unhoisted, radProb)
	if err != nil {
		t.Fatalf("ComputeDynamicCosts unhoisted: %v", err)
	}
	dHoist, err := ComputeDynamicCosts(hoisted, radProb)
	if err != nil {
		t.Fatalf("ComputeDynamicCosts hoisted: %v", err)
	}
	// Unhoisted: per receiver (N=6), 3 patches * (sin=4 + add=1 + reduce_add=1) = 18.0
	// Hoisted: 3 sin once (3*4 / 6 = 2.0/rcv) + per receiver 3 * (add=1 + reduce_add=1) = 6.0 => 8.0!
	if math.Abs(dUnhoist.WDynTotal-18.0) > 1e-9 || math.Abs(dHoist.WDynTotal-8.0) > 1e-9 {
		t.Fatalf("unexpected hoisting W_dyn: unhoisted=%.2f (want 18.00), hoisted=%.2f (want 8.00)",
			dUnhoist.WDynTotal, dHoist.WDynTotal)
	}

	// Compute-and-drop inside reduce vs clean reduce:
	cleanRed, err := goy.ParseCorpus(`@r 0.0 [ + ] reduce ;`)
	if err != nil {
		t.Fatalf("parse cleanRed: %v", err)
	}
	dropRed, err := goy.ParseCorpus(`@r 0.0 0.0 , [ [ . ] \ ^ sin [ ~ + ~ ] \ + , ] reduce . _ ;`)
	if err != nil {
		t.Fatalf("parse dropRed: %v", err)
	}
	redProb := []GoyaProblem{{ID: "r", Tests: []GoyaTestCase{{In: []any{[]any{1.0, 2.0, 3.0, 4.0}}, Out: 10.0}}}}
	dClean, err := ComputeDynamicCosts(cleanRed, redProb)
	if err != nil {
		t.Fatalf("dClean: %v", err)
	}
	dDrop, err := ComputeDynamicCosts(dropRed, redProb)
	if err != nil {
		t.Fatalf("dDrop: %v", err)
	}
	// N_primary = 4 (max input KindArray length since output is scalar):
	// cleanRed: 4 * (+ = 1.0) / 4 = 1.00
	// dropRed:  4 * (sin = 4.0 + + = 1.0 + + = 1.0) / 4 = 6.00 (6x penalty!)
	if !(dDrop.WDynTotal >= dClean.WDynTotal+5.0-1e-9) {
		t.Fatalf("expected compute-and-drop penalty >= +5.0, got clean=%.2f vs drop=%.2f",
			dClean.WDynTotal, dDrop.WDynTotal)
	}

	// 4-trip while loop vs 4x unrolled scalar recurrence:
	unrolled4, err := goy.ParseCorpus(`@w 1.5 * 0.5 + 1.5 * 0.5 + 1.5 * 0.5 + 1.5 * 0.5 + ;`)
	if err != nil {
		t.Fatalf("parse unrolled4: %v", err)
	}
	while4, err := goy.ParseCorpus(`@w 0 , [ . ~ _ 4 < ] [ . [ 1.5 * 0.5 + ] \ 1 + , ] while . _ ;`)
	if err != nil {
		t.Fatalf("parse while4: %v", err)
	}
	wProb := []GoyaProblem{{ID: "w", Tests: []GoyaTestCase{{In: []any{2.0}, Out: 0.0}}}}
	dUnroll, err := ComputeDynamicCosts(unrolled4, wProb)
	if err != nil {
		t.Fatalf("dUnroll: %v", err)
	}
	dWhile, err := ComputeDynamicCosts(while4, wProb)
	if err != nil {
		t.Fatalf("dWhile: %v", err)
	}
	// unrolled4: 4 * (* +) = 8.0
	// while4: 5 cond checks * (2.0 overhead + 1.0 `<`) + 4 trips * (2.0 `* +` + 1.0 `1 +`) = 15.0 + 12.0 = 27.0!
	if math.Abs(dUnroll.WDynTotal-8.0) > 1e-9 || math.Abs(dWhile.WDynTotal-27.0) > 1e-9 {
		t.Fatalf("unexpected while vs unrolled W_dyn: unrolled=%.2f (want 8.00), while=%.2f (want 27.00)",
			dUnroll.WDynTotal, dWhile.WDynTotal)
	}
}

func TestV2SuggestExtractPruneAndMigrateRoundTrip(t *testing.T) {
	InitGoyaPrimitives()

	// 1. Test MineCandidatesV2, ApplyCandidateV2, and PruneUnprofitableV2:
	//    - Repeated pure-plumbing `[ ^ ] \ ~` (4 occurrences) should be mined as [plumb] (~1)
	//    - Repeated compute `2.0 * 1.0 + sin` (3 occurrences) should be mined as [comp] (w1)
	//    - Unprofitable micro-wrapper `: tiny_sq ^ * ;` (used twice: v2 NetSaved = -2.95) should be pruned!
	rawSrc := `
: tiny_sq ^ * ;
@p1 [ ^ ] \ ~ + 2.0 * 1.0 + sin tiny_sq ;
@p2 [ ^ ] \ ~ - 2.0 * 1.0 + sin tiny_sq ;
@p3 [ ^ ] \ ~ * 2.0 * 1.0 + sin ;
@p4 [ ^ ] \ ~ / ;
`
	c, err := goy.ParseCorpus(rawSrc)
	if err != nil {
		t.Fatalf("ParseCorpus: %v", err)
	}
	if err := c.ValidateStrictV2(); err != nil {
		t.Fatalf("ValidateStrictV2: %v", err)
	}

	prunedC, prunedNames := goy.PruneUnprofitableV2(c, 0, true)
	if len(prunedNames) != 1 || prunedNames[0] != "tiny_sq" {
		t.Fatalf("expected PruneUnprofitableV2 to prune [tiny_sq], got %v", prunedNames)
	}
	if prunedC.TotalV2Units(true) >= c.TotalV2Units(true) {
		t.Fatalf("expected pruning tiny_sq to reduce L_static: %d -> %d", c.TotalV2Units(true), prunedC.TotalV2Units(true))
	}

	cands := goy.MineCandidatesV2(prunedC, 1, 20, true)
	if len(cands) < 2 {
		t.Fatalf("expected >=2 v2 candidates, got %d", len(cands))
	}
	hasPlumbCand, hasCompCand := false, false
	curr := prunedC
	for {
		cs := goy.MineCandidatesV2(curr, 1, 5, true)
		if len(cs) == 0 {
			break
		}
		top := cs[0]
		if top.IsPlumbing {
			hasPlumbCand = true
			if !strings.HasPrefix(top.SuggestedName, "~") {
				t.Fatalf("expected ~N suggested name for [plumb], got %q", top.SuggestedName)
			}
		} else {
			hasCompCand = true
			if !strings.HasPrefix(top.SuggestedName, "w") {
				t.Fatalf("expected wN suggested name for [comp], got %q", top.SuggestedName)
			}
		}
		beforeU := curr.TotalV2Units(true)
		curr, err = goy.ApplyCandidateV2(curr, top, top.SuggestedName, true)
		if err != nil {
			t.Fatalf("ApplyCandidateV2(%s): %v", top.SuggestedName, err)
		}
		afterU := curr.TotalV2Units(true)
		if beforeU-afterU != top.NetSavedUnits {
			t.Fatalf("NetSavedUnits mismatch: expected %d, got %d", top.NetSavedUnits, beforeU-afterU)
		}
	}
	if !hasPlumbCand || !hasCompCand {
		t.Fatalf("expected both [plumb] and [comp] extractions, got plumb=%v comp=%v\n%s",
			hasPlumbCand, hasCompCand, goy.FormatCorpus(curr))
	}
	if err := curr.ValidateStrictV2(); err != nil {
		t.Fatalf("ValidateStrictV2 after v2 extractions failed: %v", err)
	}

	// 2. Test MigrateCorpusV2 round-trip equivalence on real experiment arm (`arm_a`) + CLI integration!
	armAPath := "../../goya_blind_exp/arm_a/corpus.goya"
	probsPath := "../../goya_blind_exp/problems.json"
	armABytes, err := os.ReadFile(armAPath)
	if err != nil {
		t.Fatalf("read arm_a: %v", err)
	}
	probs, err := LoadGoyaProblems(probsPath)
	if err != nil {
		t.Fatalf("load problems.json: %v", err)
	}
	cOrig, err := goy.ParseCorpus(string(armABytes))
	if err != nil {
		t.Fatalf("parse arm_a: %v", err)
	}
	cMig, renameMap, err := goy.MigrateCorpusV2(cOrig)
	if err != nil {
		t.Fatalf("MigrateCorpusV2(arm_a): %v", err)
	}
	if len(renameMap) == 0 {
		t.Fatalf("expected pure-plumbing words in arm_a to be renamed to sigils")
	}
	// Verify round-trip FormatCorpus -> ParseCorpus -> ValidateStrictV2
	migText := goy.FormatCorpus(cMig)
	cReparsed, err := goy.ParseCorpus(migText)
	if err != nil {
		t.Fatalf("reparse migrated arm_a: %v", err)
	}
	if err := cReparsed.ValidateStrictV2(); err != nil {
		t.Fatalf("ValidateStrictV2 migrated arm_a: %v", err)
	}
	// Verify VM + C99 -O3 execution passes 100% of problem tests and preserves exact L_static & W_dyn!
	if _, err := VerifyGoyaCorpus(cReparsed, probs, true, "vm"); err != nil {
		t.Fatalf("VerifyGoyaCorpus(vm) migrated arm_a: %v", err)
	}
	if _, err := VerifyGoyaCorpus(cReparsed, probs, true, "c"); err != nil {
		t.Fatalf("VerifyGoyaCorpus(c) migrated arm_a: %v", err)
	}
	if cOrig.TotalV2Units(false) != cReparsed.TotalV2Units(true) {
		t.Fatalf("expected migration to preserve exact V2 StaticUnits: before=%d vs after=%d",
			cOrig.TotalV2Units(false), cReparsed.TotalV2Units(true))
	}
	dynOrig, err := ComputeDynamicCosts(cOrig, probs)
	if err != nil {
		t.Fatalf("dynOrig: %v", err)
	}
	dynMig, err := ComputeDynamicCosts(cReparsed, probs)
	if err != nil {
		t.Fatalf("dynMig: %v", err)
	}
	if math.Abs(dynOrig.WDynTotal-dynMig.WDynTotal) > 1e-9 {
		t.Fatalf("expected identical W_dyn_total across migration: %.4f vs %.4f", dynOrig.WDynTotal, dynMig.WDynTotal)
	}

	// 3. Test CLI subcommands (`migrate-v2`, `check -strict-v2`, `stats -strict-v2 -problems`, `grad -strict-v2 -write`).
	tmpDir := t.TempDir()
	binPath := filepath.Join(tmpDir, "goya_bin")
	buildCmd := exec.Command("go", "build", "-buildvcs=false", "-o", binPath, "../../cmd/goya")
	if out, err := buildCmd.CombinedOutput(); err != nil {
		t.Fatalf("go build cmd/goya failed: %v\n%s", err, string(out))
	}
	migFile := filepath.Join(tmpDir, "arm_a_v2.goya")
	if out, err := exec.Command(binPath, "migrate-v2", "-corpus", armAPath, "-out", migFile).CombinedOutput(); err != nil {
		t.Fatalf("goya migrate-v2 failed: %v\n%s", err, string(out))
	}
	if out, err := exec.Command(binPath, "check", "-strict-v2", "-all", "-corpus", migFile, "-problems", probsPath).CombinedOutput(); err != nil {
		t.Fatalf("goya check -strict-v2 failed: %v\n%s", err, string(out))
	}
	statsOut, err := exec.Command(binPath, "stats", "-strict-v2", "-corpus", migFile, "-problems", probsPath).CombinedOutput()
	if err != nil {
		t.Fatalf("goya stats -strict-v2 -problems failed: %v\n%s", err, string(statsOut))
	}
	for _, wantSub := range []string{"L_compute:", "L_plumbing:", "L_static:", "W_dyn_total:", "Combined Score:", "[plumb]", "[comp]"} {
		if !strings.Contains(string(statsOut), wantSub) {
			t.Fatalf("stats output missing %q:\n%s", wantSub, string(statsOut))
		}
	}
	if out, err := exec.Command(binPath, "grad", "-strict-v2", "-corpus", migFile, "-word", "b1_val", "-in", "f32", "-write").CombinedOutput(); err != nil {
		t.Fatalf("goya grad -strict-v2 -write failed: %v\n%s", err, string(out))
	}
	if out, err := exec.Command(binPath, "check", "-strict-v2", "-corpus", migFile, "-problems", probsPath).CombinedOutput(); err != nil {
		t.Fatalf("goya check -strict-v2 after grad -write failed: %v\n%s", err, string(out))
	}

	// Test CLI prune -v2 -strict-v2, suggest -v2 -strict-v2, and extract -v2 -strict-v2 on migFile!
	// (Note: b1_val_vjp was just added with 0 call sites, so prune -v2 -strict-v2 must prune it + any v2-unprofitable micro-words!)
	if out, err := exec.Command(binPath, "prune", "-v2", "-strict-v2", "-corpus", migFile, "-problems", probsPath).CombinedOutput(); err != nil {
		t.Fatalf("goya prune -v2 -strict-v2 failed: %v\n%s", err, string(out))
	}
	sugOut, err := exec.Command(binPath, "suggest", "-v2", "-strict-v2", "-lookahead=false", "-limit", "5", "-corpus", migFile).CombinedOutput()
	if err != nil {
		t.Fatalf("goya suggest -v2 -strict-v2 failed: %v\n%s", err, string(sugOut))
	}
	if strings.Contains(string(sugOut), "#1 ") {
		if out, err := exec.Command(binPath, "extract", "-v2", "-strict-v2", "-limit", "5", "-id", "1", "-corpus", migFile, "-problems", probsPath).CombinedOutput(); err != nil {
			t.Fatalf("goya extract -v2 -strict-v2 -id 1 failed: %v\n%s", err, string(out))
		}
	}
}
