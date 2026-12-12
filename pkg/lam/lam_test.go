package lam

import (
	"testing"

	"laminate/pkg/ast"
)

func TestLamVMAndCompilerParity(t *testing.T) {
	InitLamPrimitives()
	src := `
: ~^ [ ^ ] \ ~ ;
: ._ . _ ;
: .~_ . ~ _ ;
: cross [ . ] \ . ~ [ ~ ] \ * [ * ] \ - ;
: shoelace ^ 1 rotate [ cross ] zip 0.0 [ + ] reduce 0.5 * ;
@poly_area shoelace ;
@trapz ^ 0 1 slice [ 1 0 slice ] \ [ [ . ] \ . [ ~ ] \ + [ - 0.5 * ] \ * ] zip 0.0 [ + ] reduce ;
@sqrt_solve ^ 0.0 ~ , ~ [ [ . ~ - 1e-5 > ] ] \ [ [ ^ . + 0.5 * ^ ^ * ] \ < [ ~ .~_ , ] [ [ ._ ] \ , ] branch ] ' while . + 0.5 * ;
`
	c, err := ast.ParseCorpus(src)
	if err != nil {
		t.Fatalf("ParseCorpus: %v", err)
	}

	probs := []LamProblem{
		{
			ID: "poly_area",
			Tests: []LamTestCase{
				{
					In: []any{
						[]any{
							map[string]any{"pair": []any{-2.0, 0.0}},
							map[string]any{"pair": []any{2.0, 0.0}},
							map[string]any{"pair": []any{2.0, 2.0}},
							map[string]any{"pair": []any{-2.0, 2.0}},
						},
					},
					Out: 8.0,
				},
			},
		},
		{
			ID: "trapz",
			Tests: []LamTestCase{
				{
					In: []any{
						[]any{
							map[string]any{"pair": []any{0.0, 1.0}},
							map[string]any{"pair": []any{2.0, 3.0}},
							map[string]any{"pair": []any{5.0, 5.0}},
						},
					},
					Out: 16.0,
				},
			},
		},
		{
			ID: "sqrt_solve",
			Tests: []LamTestCase{
				{In: []any{9.0}, Out: 3.0},
				{In: []any{2.0}, Out: 1.4142135},
			},
		},
	}

	if _, err := VerifyLamCorpus(c, probs, true, "vm"); err != nil {
		t.Fatalf("VM verify failed: %v", err)
	}
	if _, err := VerifyLamCorpus(c, probs, true, "c"); err != nil {
		t.Fatalf("Compiled C99 (-O3) verify failed: %v", err)
	}
}
