package goya

import (
	"testing"

	"goy/pkg/goy"
)

func TestGoyaVMAndCompilerParity(t *testing.T) {
	InitGoyaPrimitives()
	// Compute shoelace polygon area via parallel cyclic rotate + zip + reduce, plus a while root-finder!
	src := `
: cross unpair [ unpair ] dip swap [ swap ] dip * [ * ] dip - ;
: shoelace dup 1 rotate [ cross ] zip 0.0 [ + ] reduce 0.5 * ;
@poly_area shoelace ;
@sqrt_bisect [ 0.0 swap pair ] keep [ [ unpair - 0.0 swap - 1e-6 > ] dip drop ] [ unpair [ 2dup + 0.5 * dup dup * ] dip [ < ] dip swap [ [ swap drop ] dip swap pair ] [ nip_r ] branch ] while drop unpair + 0.5 * ;
`
	// Let's write a clean sqrt bisection using select so it tests while + select + pair + curry!
	src = `
: fst unpair drop ;
: snd unpair swap drop ;
: cross unpair [ unpair ] dip swap [ swap ] dip * [ * ] dip - ;
: shoelace dup 1 rotate [ cross ] zip 0.0 [ + ] reduce 0.5 * ;
@poly_area shoelace ;
@batch_scale [ [ * ] curry map ] curry map ;
@sqrt_solve [ 0.0 swap pair ] dip [ unpair swap - 1e-6 > ] [ [ unpair 2.0 / [ 2.0 / ] dip + ] dip over dup * > [ swap fst swap pair ] [ snd pair ] branch ] curry while unpair + 0.5 * ;
`
	// Wait: `over` is not primitive, let's define `: over [ dup ] dip swap ;`!
	src = `
: over [ dup ] dip swap ;
: fst unpair drop ;
: snd unpair swap drop ;
: cross [ unpair ] dip unpair swap [ swap ] dip * [ * ] dip - ;
: shoelace dup 1 rotate [ cross ] zip 0.0 [ + ] reduce 0.5 * ;
@poly_area shoelace ;
@trapz dup 0 1 slice [ 1 0 slice ] dip [ [ unpair ] dip unpair [ swap ] dip + [ - 0.5 * ] dip * ] zip 0.0 [ + ] reduce ;
@sqrt_solve dup 0.0 swap pair swap [ [ unpair swap - 1e-5 > ] ] dip [ [ dup unpair + 0.5 * dup dup * ] dip < [ swap snd pair ] [ [ fst ] dip pair ] branch ] curry while unpair + 0.5 * ;
`
	c, err := goy.ParseCorpus(src)
	if err != nil {
		t.Fatalf("ParseCorpus: %v", err)
	}

	probs := []GoyaProblem{
		{
			ID: "poly_area",
			Tests: []GoyaTestCase{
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
			Tests: []GoyaTestCase{
				{
					In: []any{
						[]any{
							map[string]any{"pair": []any{0.0, 1.0}},
							map[string]any{"pair": []any{2.0, 3.0}},
							map[string]any{"pair": []any{5.0, 5.0}},
						},
					},
					Out: 16.0, // 0.5*(1+3)*2 + 0.5*(3+5)*3 = 4 + 12 = 16
				},
			},
		},
		{
			ID: "sqrt_solve",
			Tests: []GoyaTestCase{
				{In: []any{9.0}, Out: 3.0},
				{In: []any{2.0}, Out: 1.4142135},
			},
		},
	}

	if _, err := VerifyGoyaCorpus(c, probs, true, "vm"); err != nil {
		t.Fatalf("VM verify failed: %v", err)
	}
	if _, err := VerifyGoyaCorpus(c, probs, true, "c"); err != nil {
		t.Fatalf("Compiled C99 (-O3) verify failed: %v", err)
	}
}
