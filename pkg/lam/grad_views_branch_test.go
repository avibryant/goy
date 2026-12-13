package lam

import (
	"math"
	"strings"
	"testing"

	"laminate/pkg/ast"
)

// floatLeafMask reports, for each flat ABI slot of shape s, whether it is an f32 leaf.
func floatLeafMask(s Shape, out *[]bool) {
	switch s.Kind {
	case KindFloat:
		*out = append(*out, true)
	case KindInt, KindBool:
		*out = append(*out, false)
	case KindPair:
		floatLeafMask(*s.Left, out)
		floatLeafMask(*s.Right, out)
	case KindArray:
		for i := 0; i < s.ArrayLen; i++ {
			floatLeafMask(*s.Elem, out)
		}
	}
}

// TestGradSliceAtBranchIota checks reverse-mode AD through `slice`, `at`, `branch`, and `iota`
// against central finite differences on the VM, and checks VM vs. compiled C parity of the VJP.
func TestGradSliceAtBranchIota(t *testing.T) {
	InitLamPrimitives()
	arr := func(xs ...float32) Value {
		vs := make([]Value, len(xs))
		for i, x := range xs {
			vs[i] = FloatVal(x)
		}
		av, _ := ArrayVal(vs)
		return av
	}
	pairArr := func(xs ...[2]float32) Value {
		vs := make([]Value, len(xs))
		for i, x := range xs {
			vs[i], _ = PairVal(FloatVal(x[0]), FloatVal(x[1]))
		}
		av, _ := ArrayVal(vs)
		return av
	}

	rows := func(rs ...Value) Value {
		av, _ := ArrayVal(rs)
		return av
	}

	pairOf := func(a, b Value) Value {
		pv, _ := PairVal(a, b)
		return pv
	}

	cases := []struct {
		name string
		src  string
		ins  []Value
		mask []bool // nil: every input with float leaves is active
	}{
		{"at literal index", "2 at ^ *", []Value{arr(1, 2, 3, 4)}, nil},
		{"at runtime index", "at ^ *", []Value{arr(1, 2, 3, 4), IntVal(1)}, nil},
		{"at pair element", "1 at . *", []Value{pairArr([2]float32{1, 2}, [2]float32{3, 4}, [2]float32{5, 6})}, nil},
		{"at used twice", "^ 0 at ~ 3 at *", []Value{arr(1.5, 2, 3, -2)}, nil},
		{"slice interior", "1 1 slice [ ^ * ] map 0.0 [ + ] reduce", []Value{arr(1, 2, 3, 4, 5)}, nil},
		{"slice head", "0 3 slice [ ^ * ] map 0.0 [ + ] reduce", []Value{arr(1, 2, 3, 4, 5)}, nil},
		{"slice squared differences", "^ 1 0 slice ~ 0 1 slice [ - ^ * ] zip 0.0 [ + ] reduce", []Value{arr(1, 3, 2, 5, 4)}, nil},
		{"slice of slice", "1 0 slice 1 1 slice [ ^ ^ * * ] map 0.0 [ + ] reduce", []Value{arr(1, 2, 3, 4, 5)}, nil},
		{"slice then at", "1 1 slice 1 at ^ *", []Value{arr(1, 2, 3, 4, 5)}, nil},
		{"branch taken", "^ 0.0 > [ ^ * ] [ -1.0 * ] branch", []Value{FloatVal(2)}, nil},
		{"branch not taken", "^ 0.0 > [ ^ * ] [ -1.0 * ] branch", []Value{FloatVal(-3)}, nil},
		{"branch two inputs, T", "~ ^ 0.0 > [ ~ * ] [ ~ / ] branch", []Value{FloatVal(2), FloatVal(3)}, nil},
		{"branch two inputs, F", "~ ^ 0.0 > [ ~ * ] [ ~ / ] branch", []Value{FloatVal(-2), FloatVal(3)}, nil},
		{"branch arms reach different depths, T", "~ ^ 0.0 > [ * 0.0 ~ ] [ sin ] branch +", []Value{FloatVal(2), FloatVal(3)}, nil},
		{"branch arms reach different depths, F", "~ ^ 0.0 > [ * 0.0 ~ ] [ sin ] branch +", []Value{FloatVal(-2), FloatVal(3)}, nil},
		{"branch one arm without tape, T", "^ 0.0 > [ 2.0 * ] [ ^ * ] branch", []Value{FloatVal(1.5)}, nil},
		{"branch one arm without tape, F", "^ 0.0 > [ 2.0 * ] [ ^ * ] branch", []Value{FloatVal(-1.5)}, nil},
		{"branch no tapes", "^ 0.0 > [ 2.0 * ] [ 3.0 * ] branch", []Value{FloatVal(-1.5)}, nil},
		{"branch result reused", "^ 0.0 > [ ^ * ] [ sin ] branch ^ *", []Value{FloatVal(1.25)}, nil},
		{"nested branch", "^ 0.0 > [ ^ 1.0 > [ ^ * ] [ sin ] branch ] [ -1.0 * ] branch", []Value{FloatVal(0.5)}, nil},
		{"branch inside map", "[ ^ 0.0 > [ ^ * ] [ -1.0 * ] branch ] map 0.0 [ + ] reduce", []Value{arr(1, -2, 3, -4)}, nil},
		{"branch after at", "^ 0 at ~ 1 at ^ 0.0 > [ * ] [ + ] branch", []Value{arr(2, 3, 4)}, nil},
		{"iota weights", "^ iota [ * ] zip 0.0 [ + ] reduce", []Value{arr(1, 2, 3, 4)}, nil},
		// Captured (curried) arrays that are differentiated, and inactive arrays of arrays.
		{"glm, beta active", "[ [ [ * ] zip 0.0 [ + ] reduce ] ' map ] \\ [ - ^ * ] zip 0.0 [ + ] reduce -0.5 *", []Value{rows(arr(1, 2), arr(-1, 0.5), arr(2, -3)), arr(0.5, -1), arr(1, 2, 3)}, []bool{false, true, false}},
		{"glm, X and beta active", "[ [ [ * ] zip 0.0 [ + ] reduce ] ' map ] \\ [ - ^ * ] zip 0.0 [ + ] reduce -0.5 *", []Value{rows(arr(1, 2), arr(-1, 0.5), arr(2, -3)), arr(0.5, -1), arr(1, 2, 3)}, []bool{true, true, false}},
		{"glm, all active", "[ [ [ * ] zip 0.0 [ + ] reduce ] ' map ] \\ [ - ^ * ] zip 0.0 [ + ] reduce -0.5 *", []Value{rows(arr(1, 2), arr(-1, 0.5), arr(2, -3)), arr(0.5, -1), arr(1, 2, 3)}, nil},
		{"captured array, linear body", "[ 0.0 [ + ] reduce + ] ' map 0.0 [ ^ * + ] reduce", []Value{arr(1, 2, 3), arr(0.5, -1)}, nil},
		{"captured array, array inactive", "[ 0.0 [ ^ * + ] reduce * ] ' map 0.0 [ + ] reduce", []Value{arr(1, 2, 3), arr(0.5, -1)}, []bool{false, true}},
		{"captured (intercept, weights) in map", "[ . ~ [ [ * ] zip 0.0 [ + ] reduce ] \\ + ] ' map 0.0 [ ^ * + ] reduce",
			[]Value{rows(arr(1, 2), arr(-1, 0.5), arr(2, -3)), pairOf(FloatVal(0.3), arr(0.5, -1))}, nil},
		{"captured (scale, weights) in additive reduce", "0.0 ~ [ . 0.0 [ ^ * + ] reduce * * + ] ' reduce",
			[]Value{arr(1, 2, 3), pairOf(FloatVal(0.3), arr(0.5, -1))}, nil},
		{"captured array in additive reduce", "0.0 ~ [ 0.0 [ ^ * + ] reduce * + ] ' reduce", []Value{arr(1, 2, 3), arr(0.5, -1)}, nil},
		{"captured array in additive reduce, array inactive", "0.0 ~ [ 0.0 [ ^ * + ] reduce * + ] ' reduce",
			[]Value{arr(1, 2, 3), arr(0.5, -1)}, []bool{false, true}},
		{"inactive 2D array mapped, active scalar", "~ [ 0.0 [ + ] reduce ] map ~ [ * ^ * ] ' map 0.0 [ + ] reduce",
			[]Value{rows(arr(1, 2), arr(-1, 0.5), arr(2, -3)), FloatVal(1.5)}, []bool{false, true}},
		{"inactive 2D array reduced, active scalar", "[ 0.0 [ 0.0 [ + ] reduce + ] reduce ] \\ ^ * *",
			[]Value{rows(arr(1, 2), arr(-1, 0.5), arr(2, -3)), FloatVal(1.5)}, []bool{false, true}},
		{"inactive 2D array and captured array, active scalar", "[ [ [ * ] zip 0.0 [ + ] reduce ] ' map 0.0 [ + ] reduce ] \\ ^ * *",
			[]Value{rows(arr(1, 2), arr(-1, 0.5), arr(2, -3)), arr(0.5, -1), FloatVal(1.5)}, []bool{false, false, true}},
		{"max", "-100.0 [ , ^ . > ~ . select ] reduce", []Value{arr(1, 4, 2, 3)}, nil},
		{"min", "100.0 [ , ^ . < ~ . select ] reduce ^ *", []Value{arr(3, 4, -2, 5)}, nil},
		{"max of squares", "-100.0 [ ^ * , ^ . > ~ . select ] reduce", []Value{arr(1, -4, 2, 3)}, nil},
		{"max, initial value wins", "[ , ^ . > ~ . select ] reduce", []Value{arr(1, 4, 2, 3), FloatVal(7)}, nil},
		{"max, initial value loses", "[ , ^ . > ~ . select ] reduce ^ *", []Value{arr(1, 4, 2, 3), FloatVal(2)}, nil},
		{"max after map", "[ sin ] map -100.0 [ , ^ . > ~ . select ] reduce", []Value{arr(1, 4, 2, 3)}, nil},
		{"max scaled by captured value", "-100.0 ~ [ * , ^ . > ~ . select ] ' reduce", []Value{arr(1, 4, 2, 3), FloatVal(1.5)}, nil},
		{"value at the largest key", "-100.0 0.0 , [ , ^ . [ . _ ] \\ . _ > ~ . select ] reduce . *",
			[]Value{pairArr([2]float32{1, 5}, [2]float32{4, 6}, [2]float32{2, 7})}, nil},
		{"last positive element", "0.0 [ ^ 0.0 > ~ [ ~ ] \\ ~ select ] reduce ^ *", []Value{arr(1, 1, -1, 1, -2)}, nil},
		{"range (max and min together)",
			"-100.0 100.0 , [ [ . ] \\ ^ [ ~ ] \\ , ^ . < ~ . select [ , ^ . > ~ . select ] \\ , ] reduce . -",
			[]Value{arr(3, 4, -2, 5, 1)}, nil},
		{"max inside map (row maxima)", "[ -100.0 [ , ^ . > ~ . select ] reduce ] map 0.0 [ + ] reduce",
			[]Value{rows(arr(1, 5, 2), arr(4, 2, 3), arr(2, 6, 7))}, nil},
	}

	for _, tc := range cases {
		seq, err := ast.ParseSeq(tc.src)
		if err != nil {
			t.Fatalf("%s: parse: %v", tc.name, err)
		}
		inShapes := make([]Shape, len(tc.ins))
		var active []int
		for i, v := range tc.ins {
			inShapes[i] = v.Shape
			if (tc.mask == nil && makeADVal(v.Shape, true).AnyActive()) || (tc.mask != nil && tc.mask[i]) {
				active = append(active, i)
			}
		}
		g, err := DifferentiateSeq(&ast.Corpus{}, seq, GradOptions{InShapes: inShapes, ActiveMask: tc.mask})
		if err != nil {
			t.Errorf("%s: DifferentiateSeq: %v", tc.name, err)
			continue
		}

		// Evaluate the generated VJP with d_out = 1.
		vjpIns := append(append([]Value{}, tc.ins...), FloatVal(1.0))
		got := evalVMFloats(t, nil, g.VJPBody, vjpIns)

		// Central finite differences over every f32 leaf of every active input.
		var want []float64
		for _, ai := range active {
			var flat []float32
			FlattenValue(tc.ins[ai], &flat)
			var mask []bool
			floatLeafMask(inShapes[ai], &mask)
			for j := range flat {
				if !mask[j] {
					want = append(want, 0)
					continue
				}
				eval := func(delta float32) float64 {
					pert := append([]float32{}, flat...)
					pert[j] += delta
					off := 0
					ins := append([]Value{}, tc.ins...)
					ins[ai] = UnflattenValue(inShapes[ai], pert, &off)
					return float64(evalVMFloats(t, nil, seq, ins)[0])
				}
				const eps = 1e-2
				want = append(want, (eval(eps)-eval(-eps))/(2*eps))
			}
		}
		if len(got) != len(want) {
			t.Errorf("%s: VJP produced %d values, expected %d\nvjp: %s", tc.name, len(got), len(want), ast.FormatSeq(g.VJPBody))
			continue
		}
		for j := range want {
			if math.Abs(float64(got[j])-want[j]) > 2e-2*(1+math.Abs(want[j])) {
				t.Errorf("%s: gradient[%d] = %v, finite difference = %v\nvjp: %s", tc.name, j, got[j], want[j], ast.FormatSeq(g.VJPBody))
				break
			}
		}

		// VM vs. compiled C parity of the VJP (single active input, so the VJP leaves one value).
		if len(active) == 1 && HasCCompiler() {
			cVal, err := EvalCompiledC(&ast.Corpus{}, g.VJPBody, vjpIns)
			if err != nil {
				t.Errorf("%s: compiled C VJP failed: %v", tc.name, firstLine(err.Error()))
				continue
			}
			var cFlat []float32
			FlattenValue(cVal, &cFlat)
			for j := range got {
				if math.Abs(float64(got[j]-cFlat[j])) > 1e-4*(1+math.Abs(float64(got[j]))) {
					t.Errorf("%s: VM gradient[%d] = %v but compiled C = %v", tc.name, j, got[j], cFlat[j])
					break
				}
			}
		}
	}

	// At a tie the function is not differentiable, so finite differences do not apply. The gradient
	// must go to exactly one of the tied elements: the one the forward fold actually selected.
	for _, tie := range []struct {
		src  string
		want []float32
	}{
		// `acc > elem ? acc : elem` takes the element on a tie: the last of the tied elements wins.
		{"-100.0 [ , ^ . > ~ . select ] reduce", []float32{0, 0, 1, 0}},
		// `acc < elem ? elem : acc` keeps the accumulator on a tie: the first of the tied elements wins.
		{"-100.0 [ , ^ . < ~ . ~ select ] reduce", []float32{1, 0, 0, 0}},
	} {
		seq, err := ast.ParseSeq(tie.src)
		if err != nil {
			t.Fatalf("parse %q: %v", tie.src, err)
		}
		in := arr(4, 1, 4, 3)
		if v := evalVMFloats(t, nil, seq, []Value{in}); v[0] != 4 {
			t.Fatalf("`%s` should compute the maximum 4, got %v", tie.src, v)
		}
		g, err := DifferentiateSeq(&ast.Corpus{}, seq, GradOptions{InShapes: []Shape{in.Shape}})
		if err != nil {
			t.Fatalf("`%s`: %v", tie.src, err)
		}
		got := evalVMFloats(t, nil, g.VJPBody, []Value{in, FloatVal(1)})
		for j := range tie.want {
			if got[j] != tie.want[j] {
				t.Errorf("`%s` on a tie: gradient = %v, want %v", tie.src, got, tie.want)
				break
			}
		}
	}

	// Documented limits: these must be rejected with a diagnostic, not mis-differentiated.
	rejected := []struct{ src, shapes, wantMsg string }{
		{"^ 0 at 0.0 > [ [ ^ * ] map ] [ [ 2.0 * ] map ] branch 0.0 [ + ] reduce", "[4]f32", "branch arms"},
		{"^ ^ ^ 0.0 > ~ [ * ] ' [ ^ * ] branch", "f32", "capture"},
		{"1 at 0 at", "[3][2]f32", "array of arrays"},
		{"0 1 slice 0 at 0 at", "[3][2]f32", "array of arrays"},
		{"[ 10.0 < ] [ 2.0 * ] while", "f32", "while"},
		{"1.0 [ * ] reduce", "[4]f32", "non-additive reduce"},
		{"0.0 [ ~ 0.9 * + ] reduce", "[4]f32", "non-additive reduce"},
		{"-100.0 [ [ 0.9 * ] \\ , ^ . > ~ . select ] reduce", "[4]f32", "non-additive reduce"},
	}
	for _, rc := range rejected {
		seq, err := ast.ParseSeq(rc.src)
		if err != nil {
			t.Fatalf("parse %q: %v", rc.src, err)
		}
		sh, err := ParseShapeSpec(rc.shapes)
		if err != nil {
			t.Fatalf("shape %q: %v", rc.shapes, err)
		}
		_, err = DifferentiateSeq(&ast.Corpus{}, seq, GradOptions{InShapes: []Shape{sh}})
		if err == nil {
			t.Errorf("`%s` should be rejected by lam grad", rc.src)
		} else if !strings.Contains(err.Error(), rc.wantMsg) {
			t.Errorf("`%s`: expected an error mentioning %q, got: %v", rc.src, rc.wantMsg, err)
		}
	}
}

func firstLine(s string) string {
	if i := strings.IndexByte(s, '\n'); i >= 0 {
		return s[:i]
	}
	return s
}
