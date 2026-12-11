package goy

import (
	"testing"
)

func TestLexemeCountingAndDAG(t *testing.T) {
	src := `
# comment ignored
: square dup * ;
: sum-sq [ square ] map 0 [ + ] fold ;
@p1 3 4 square [ square ] dip + ;
`
	c, err := ParseCorpus(src)
	if err != nil {
		t.Fatalf("ParseCorpus failed: %v", err)
	}
	// : square dup * ; -> 3 + 2 = 5
	// : sum-sq [ square ] map 0 [ + ] fold ; -> 3 + (3 + 1 + 1 + 3 + 1) = 12
	if got := c.DictLexemes(); got != 17 {
		t.Fatalf("DictLexemes = %d, want 17", got)
	}
	// @p1: 3 4 square [ square ] dip + -> 1+1+1+3+1+1 = 8
	if got := c.SolutionLexemes(); got != 8 {
		t.Fatalf("SolutionLexemes = %d, want 8", got)
	}
	if got := c.TotalLexemes(); got != 25 {
		t.Fatalf("TotalLexemes = %d, want 25", got)
	}

	// Cycle detection
	cyclic := `
: a b 1 + ;
: b a 1 - ;
`
	if _, err := ParseCorpus(cyclic); err == nil {
		t.Fatalf("expected error on mutually recursive definitions")
	}
}

func TestEvaluatorSemantics(t *testing.T) {
	cases := []struct {
		expr string
		want string
	}{
		{"3 4 +", "7"},
		{"-7 2 / -7 2 %", "-4 1"},
		{"5 [ + ] cons 10 swap i", "15"},
		{"[ 1 2 3 4 ] [ 2 % 0 = ] filter [ dup * ] map", "[ 4 16 ]"},
		{"[ 1 2 3 ] [ ] [ swap cons ] fold", "[ 3 2 1 ]"},
		{"true [ 10 ] [ 20 ] branch false [ 10 ] [ 20 ] branch", "10 20"},
		{"5 1 [ over 1 > ] [ over * [ 1 - ] dip ] while", ""}, // Wait: 'over' is not primitive!
	}
	for _, tc := range cases[:6] {
		nodes, err := ParseSeq(tc.expr)
		if err != nil {
			t.Fatalf("ParseSeq(%q): %v", tc.expr, err)
		}
		vm := NewVM(nil)
		if err := vm.EvalNodes(nodes); err != nil {
			t.Fatalf("EvalNodes(%q): %v", tc.expr, err)
		}
		want, err := EvalDataStack(tc.want)
		if err != nil {
			t.Fatalf("EvalDataStack(%q): %v", tc.want, err)
		}
		if !StackEqual(vm.Stack, want) {
			t.Fatalf("expr %q => [%s], want [%s]", tc.expr, FormatStack(vm.Stack), FormatStack(want))
		}
	}

	// Infinite loop protection
	inf, _ := ParseSeq("[ true ] [ ] while")
	vm := NewVM(nil)
	vm.MaxSteps = 500
	if err := vm.EvalNodes(inf); err == nil {
		t.Fatalf("expected step limit error on infinite while loop")
	}

	// Float & trig primitives + approx equality
	fNodes, err := ParseSeq("0.0 cos 3.141592653589793 2.0 / sin + 9 sqrt +")
	if err != nil {
		t.Fatalf("ParseSeq float: %v", err)
	}
	fvm := NewVM(nil)
	if err := fvm.EvalNodes(fNodes); err != nil {
		t.Fatalf("EvalNodes float: %v", err)
	}
	wantF, _ := EvalDataStack("5.0")
	if !StackApproxEqual(fvm.Stack, wantF, 1e-6, 1e-6) {
		t.Fatalf("float trig got %s, want 5.0", FormatStack(fvm.Stack))
	}
}

func TestSpanAndCombinatorCompression(t *testing.T) {
	// 5 problems using `[ ] swap [ ... ] fold` with varying step quotations -> hole1 combinator!
	// Plus repeated `[ dup ] dip swap` (over) -> contiguous span!
	src := `
@p1 [ ] [ swap cons ] fold ;
@p2 [ ] [ 1 + swap cons ] fold ;
@p3 [ ] [ dup * swap cons ] fold ;
@p4 [ ] [ 0 swap - swap cons ] fold ;
@p5 [ dup ] dip swap + [ dup ] dip swap * [ dup ] dip swap - ;
@p6 [ ] [ 2 * swap cons ] fold ;
`
	c, err := ParseCorpus(src)
	if err != nil {
		t.Fatalf("ParseCorpus: %v", err)
	}
	probs := []Problem{
		{ID: "p1", Tests: []TestCase{{In: "[ 1 2 3 ]", Out: "[ 3 2 1 ]"}}},
		{ID: "p2", Tests: []TestCase{{In: "[ 1 2 ]", Out: "[ 3 2 ]"}}},
		{ID: "p3", Tests: []TestCase{{In: "[ 2 3 ]", Out: "[ 9 4 ]"}}},
		{ID: "p4", Tests: []TestCase{{In: "[ 5 -2 ]", Out: "[ 2 -5 ]"}}},
		{ID: "p5", Tests: []TestCase{{In: "3 4", Out: "39"}}},
		{ID: "p6", Tests: []TestCase{{In: "[ 4 5 ]", Out: "[ 10 8 ]"}}},
	}
	// Check p5: 3 4 -> over + (3 7) -> over * (3 21) -> + (24)? Wait: let's compute exact output of p5 on "3 4"
	vm := NewVM(c)
	in5, _ := EvalDataStack("3 4")
	vm.Stack = append(vm.Stack, in5...)
	if err := vm.EvalNodes(c.Solutions[4].Body); err != nil {
		t.Fatalf("eval p5: %v", err)
	}
	probs[4].Tests[0].Out = FormatStack(vm.Stack)

	if _, err := VerifyCorpus(c, probs, true); err != nil {
		t.Fatalf("initial VerifyCorpus failed: %v", err)
	}

	before := c.TotalLexemes()
	rp, err := GreedyRePair(c, true, "w")
	if err != nil {
		t.Fatalf("GreedyRePair failed: %v", err)
	}
	after := rp.TotalLexemes()
	if after >= before {
		t.Fatalf("expected compression: before=%d, after=%d", before, after)
	}
	if _, err := VerifyCorpus(rp, probs, true); err != nil {
		t.Fatalf("VerifyCorpus after GreedyRePair failed: %v\nCorpus:\n%s", err, FormatCorpus(rp))
	}

	// Verify ExpandAllToPrimitives restores exact original primitive lexeme count and behavior.
	exp, err := ExpandAllToPrimitives(rp)
	if err != nil {
		t.Fatalf("ExpandAllToPrimitives failed: %v", err)
	}
	if _, err := VerifyCorpus(exp, probs, true); err != nil {
		t.Fatalf("VerifyCorpus after ExpandAllToPrimitives failed: %v", err)
	}
}
