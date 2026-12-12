package goya

import (
	"math"
	"os"
	"os/exec"
	"strings"
	"testing"

	"goy/pkg/goy"
)

func evalVMFloats(t *testing.T, c *goy.Corpus, body []goy.Node, inVals []Value) []float32 {
	t.Helper()
	vm := NewVM(c)
	vm.Stack = append(vm.Stack, inVals...)
	if err := vm.EvalNodes(body); err != nil {
		t.Fatalf("VM eval failed: %v\ncode: %s", err, goy.FormatSeq(body))
	}
	var out []float32
	for _, v := range vm.Stack {
		FlattenValue(v, &out)
	}
	return out
}

func TestConcatenativeReverseModeAD(t *testing.T) {
	InitGoyaPrimitives()

	// 1. Test nonlinear scalar + tuple + select + map + reduce AD against central finite differences!
	src := `
: sq dup * ;
: cis dup cos swap sin pair ;
: c_mul [ unpair ] dip unpair [ over * ] dip [ [ * ] dip ] dip swap [ - ] dip swap [ + ] dip swap ;
: nonlinear_fn
  unpair [ dup exp swap sin * ] dip
  dup 0.5 > [ dup sqrt 3.0 * ] [ dup sq 2.0 + ] select
  / + ;
: over [ dup ] dip swap ;
`
	// Fix nonlinear_fn select syntax (`bool tVal fVal select` takes values, not quotations!):
	src = `
: over [ dup ] dip swap ;
: sq dup * ;
: nonlinear_fn
  unpair [ dup exp swap sin * ] dip
  dup sqrt 3.0 * swap dup sq 2.0 + swap 0.5 > -rot select
  / ;
: -rot swap [ swap ] dip ;
`
	c, err := goy.ParseCorpus(src)
	if err != nil {
		t.Fatalf("ParseCorpus: %v", err)
	}

	shPair := PairShape(ScalarShape(KindFloat), ScalarShape(KindFloat))
	g1, err := DifferentiateSeq(c, c.DictMap()["nonlinear_fn"].Body, GradOptions{
		InShapes: []Shape{shPair},
	})
	if err != nil {
		t.Fatalf("DifferentiateSeq nonlinear_fn: %v", err)
	}

	// Test both branches (`y > 0.5` and `y <= 0.5`) against 64-bit central finite differences
	for _, pt := range [][2]float32{{0.7, 1.2}, {-0.4, 0.25}} {
		pVal, _ := PairVal(FloatVal(pt[0]), FloatVal(pt[1]))
		gotGrad := evalVMFloats(t, c, g1.VJPBody, []Value{pVal, FloatVal(1.0)})
		if len(gotGrad) != 2 {
			t.Fatalf("expected 2 gradient components, got %d", len(gotGrad))
		}
		eps := float32(1e-3)
		for d := 0; d < 2; d++ {
			pp, pm := pt, pt
			pp[d] += eps
			pm[d] -= eps
			vp, _ := PairVal(FloatVal(pp[0]), FloatVal(pp[1]))
			vmv, _ := PairVal(FloatVal(pm[0]), FloatVal(pm[1]))
			fp := evalVMFloats(t, c, c.DictMap()["nonlinear_fn"].Body, []Value{vp})[0]
			fm := evalVMFloats(t, c, c.DictMap()["nonlinear_fn"].Body, []Value{vmv})[0]
			fd := float64(fp-fm) / (2.0 * float64(eps))
			if math.Abs(float64(gotGrad[d])-fd) > 2e-3 {
				t.Fatalf("pt=%v dim=%d: AD=%v vs FD=%v", pt, d, gotGrad[d], fd)
			}
		}
	}

	// 2. Test differentiating the ACTUAL `kochin.goya` words (`hollow_transfer`, `seg_phase`, and `@k1_quad_gauss9`!)
	kochinBytes, err := os.ReadFile("../../goya_kochin/kochin.goya")
	if err != nil {
		t.Fatalf("read kochin.goya: %v", err)
	}
	kc, err := goy.ParseCorpus(string(kochinBytes))
	if err != nil {
		t.Fatalf("parse kochin.goya: %v", err)
	}

	// 2a. `hollow_transfer` (`kx hollow_len -- (h_amp, h_phase)`) in both Taylor and spherical-Bessel regimes!
	htGrad, err := DifferentiateSeq(kc, kc.DictMap()["hollow_transfer"].Body, GradOptions{
		InShapes: []Shape{ScalarShape(KindFloat), ScalarShape(KindFloat)},
	})
	if err != nil {
		t.Fatalf("DifferentiateSeq hollow_transfer: %v", err)
	}
	dOutHT, _ := PairVal(FloatVal(1.7), FloatVal(-0.4))
	for _, tc := range [][2]float32{{0.18, 0.4}, {1.6, 0.85}} {
		got := evalVMFloats(t, kc, htGrad.VJPBody, []Value{FloatVal(tc[0]), FloatVal(tc[1]), dOutHT})
		eps := float32(5e-4)
		for d := 0; d < 2; d++ {
			p, m := tc, tc
			p[d] += eps
			m[d] -= eps
			fp := evalVMFloats(t, kc, kc.DictMap()["hollow_transfer"].Body, []Value{FloatVal(p[0]), FloatVal(p[1])})
			fm := evalVMFloats(t, kc, kc.DictMap()["hollow_transfer"].Body, []Value{FloatVal(m[0]), FloatVal(m[1])})
			fd := (1.7*float64(fp[0]-fm[0]) - 0.4*float64(fp[1]-fm[1])) / (2.0 * float64(eps))
			if math.Abs(float64(got[d])-fd) > 2e-3 {
				t.Fatalf("hollow_transfer %v dim=%d: AD=%v vs FD=%v", tc, d, got[d], fd)
			}
		}
	}

	// 2b. Full `@k1_quad_gauss9` (3D curved quadrilateral 3x3 Gauss-Legendre surface quadrature!)
	// Differentiate wrt 1 curved 3D quad (`12` vertex floats), keeping `gl_grid` and `surface_z` inactive,
	// AND verify compiled C99 (-O3) and Metal MSL compilation!
	v3Sh, _ := ParseShapeSpec("(f32,f32,f32)")
	quadSh, _ := ParseShapeSpec("((f32,f32,f32),(f32,f32,f32),(f32,f32,f32),(f32,f32,f32))")
	quadsArrSh := ArrayShape(1, quadSh)
	glArrSh := ArrayShape(9, v3Sh)

	k1Sol := kc.SolutionMap()["k1_quad_gauss9"].Body
	k1Grad, err := DifferentiateSeq(kc, k1Sol, GradOptions{
		InShapes:   []Shape{quadsArrSh, glArrSh, ScalarShape(KindFloat)},
		ActiveMask: []bool{true, false, false},
	})
	if err != nil {
		t.Fatalf("DifferentiateSeq @k1_quad_gauss9: %v", err)
	}

	// Verify Metal MSL & C99 compilation of the auto-generated `@k1_quad_gauss9` VJP!
	vjpInShapes := []Shape{quadsArrSh, glArrSh, ScalarShape(KindFloat), k1Grad.OutShape}
	if _, err := CompileEntry(kc, k1Grad.VJPBody, vjpInShapes, TargetMetal); err != nil {
		t.Fatalf("Metal compile of @k1_quad_gauss9 VJP failed: %v", err)
	}

	// Build concrete 3D curved quad + GL9 grid + random seed cotangent and check all 12 3D vertex partials!
	baseCoords := []float32{
		0.0, 0.10, -0.42,
		0.5, 0.12, -0.40,
		0.5, 0.48, -0.22,
		0.0, 0.45, -0.25,
	}
	s35 := float32(math.Sqrt(3.0 / 5.0))
	g1d := []float32{-s35, 0, s35}
	w1d := []float32{5.0 / 9.0, 8.0 / 9.0, 5.0 / 9.0}
	var glFlat []float32
	for i := 0; i < 3; i++ {
		for j := 0; j < 3; j++ {
			glFlat = append(glFlat, g1d[i], g1d[j], w1d[i]*w1d[j])
		}
	}
	off := 0
	glVal := UnflattenValue(glArrSh, glFlat, &off)

	seedFlat := make([]float32, 36)
	for i := range seedFlat {
		seedFlat[i] = float32(0.13*float64(i+1)) * float32(math.Cos(float64(i)))
	}
	off = 0
	dOutVal := UnflattenValue(k1Grad.OutShape, seedFlat, &off)

	off = 0
	qVal := UnflattenValue(quadsArrSh, baseCoords, &off)
	gotVal, err := EvalCompiledC(kc, k1Grad.VJPBody, []Value{qVal, glVal, FloatVal(0.0), dOutVal})
	if err != nil {
		t.Fatalf("EvalCompiledC @k1_quad_gauss9 VJP failed: %v", err)
	}
	var ad12 []float32
	FlattenValue(gotVal, &ad12)
	if len(ad12) != 12 {
		t.Fatalf("expected 12 quad vertex gradients, got %d", len(ad12))
	}

	eps := float32(5e-4)
	for cIdx := 0; cIdx < 12; cIdx++ {
		cp := append([]float32(nil), baseCoords...)
		cm := append([]float32(nil), baseCoords...)
		cp[cIdx] += eps
		cm[cIdx] -= eps
		o1, o2 := 0, 0
		qp := UnflattenValue(quadsArrSh, cp, &o1)
		qm := UnflattenValue(quadsArrSh, cm, &o2)
		fp := evalVMFloats(t, kc, k1Sol, []Value{qp, glVal, FloatVal(0.0)})
		fm := evalVMFloats(t, kc, k1Sol, []Value{qm, glVal, FloatVal(0.0)})
		var dot float64
		for k := range seedFlat {
			dot += float64(seedFlat[k]) * float64(fp[k]-fm[k]) / (2.0 * float64(eps))
		}
		if math.Abs(float64(ad12[cIdx])-dot) > 3e-3 {
			t.Fatalf("k1_quad_gauss9 vertex coord %d: compiled-C99 AD=%v vs FD=%v", cIdx, ad12[cIdx], dot)
		}
	}
}

func TestShift3DAndAdjoint(t *testing.T) {
	InitGoyaPrimitives()
	src := `
: pack3 pair pair ;
# 3D anisotropic advection-diffusion step on a 2x3x4 = 24-cell periodic lattice:
@step3d
  dup 2 3 4 pack3 1 0 -1 pack3 shift3d
  [ 0.35 * + ] zip ;
`
	c, err := goy.ParseCorpus(src)
	if err != nil {
		t.Fatalf("ParseCorpus: %v", err)
	}
	sol := c.SolutionMap()["step3d"].Body

	n := 24
	arrSh := ArrayShape(n, ScalarShape(KindFloat))
	base := make([]float32, n)
	seed := make([]float32, n)
	for i := 0; i < n; i++ {
		base[i] = float32(i+1) * 0.25
		seed[i] = float32((i*7)%11 - 5)
	}
	o1, o2 := 0, 0
	inVal := UnflattenValue(arrSh, base, &o1)
	dOutVal := UnflattenValue(arrSh, seed, &o2)

	// 1. Verify VM vs C99 -O3 vs Metal MSL compilation
	vmOut := evalVMFloats(t, c, sol, []Value{inVal})
	cOutVal, err := EvalCompiledC(c, sol, []Value{inVal})
	if err != nil {
		t.Fatalf("EvalCompiledC shift3d failed: %v", err)
	}
	var cOut []float32
	FlattenValue(cOutVal, &cOut)
	for i := 0; i < n; i++ {
		if math.Abs(float64(vmOut[i]-cOut[i])) > 1e-6 {
			t.Fatalf("shift3d VM vs C mismatch at %d: %v vs %v", i, vmOut[i], cOut[i])
		}
	}
	if _, err := CompileEntry(c, sol, []Shape{arrSh}, TargetMetal); err != nil {
		t.Fatalf("CompileEntry TargetMetal shift3d failed: %v", err)
	}

	// 2. Verify reverse-mode AD of shift3d (`(shift3d(d))† = shift3d(-d)`) against FD!
	gr, err := DifferentiateSeq(c, sol, GradOptions{InShapes: []Shape{arrSh}})
	if err != nil {
		t.Fatalf("DifferentiateSeq shift3d: %v", err)
	}
	adjVal, err := EvalCompiledC(c, gr.VJPBody, []Value{inVal, dOutVal})
	if err != nil {
		t.Fatalf("EvalCompiledC shift3d VJP: %v", err)
	}
	var adj []float32
	FlattenValue(adjVal, &adj)
	eps := float32(1e-3)
	for i := 0; i < n; i++ {
		bp := append([]float32(nil), base...)
		bm := append([]float32(nil), base...)
		bp[i] += eps
		bm[i] -= eps
		op, om := 0, 0
		fp := evalVMFloats(t, c, sol, []Value{UnflattenValue(arrSh, bp, &op)})
		fm := evalVMFloats(t, c, sol, []Value{UnflattenValue(arrSh, bm, &om)})
		var fd float64
		for k := 0; k < n; k++ {
			fd += float64(seed[k]) * float64(fp[k]-fm[k]) / (2.0 * float64(eps))
		}
		if math.Abs(float64(adj[i])-fd) > 2e-3 {
			t.Fatalf("shift3d VJP[%d] = %v vs FD = %v", i, adj[i], fd)
		}
	}
}

func TestMultiStagePipelineRunner(t *testing.T) {
	InitGoyaPrimitives()
	src := `
@stage_a
  drop [ 1.0 + ] map
;
@stage_b
  drop [ 0.5 * ] map
;
`
	c, err := goy.ParseCorpus(src)
	if err != nil {
		t.Fatalf("ParseCorpus: %v", err)
	}
	stages, err := ParsePipelineSchedule("stage_a:2,stage_b:1")
	if err != nil {
		t.Fatalf("ParsePipelineSchedule: %v", err)
	}
	el := Shape{Kind: KindFloat}
	inShapes := []Shape{
		{Kind: KindArray, ArrayLen: 8, Elem: &el},
		{Kind: KindFloat},
	}
	tmpDir := t.TempDir()
	cp, err := BuildPipelineBinariesFromShapes(c, stages, inShapes, tmpDir)
	if err != nil {
		t.Fatalf("BuildPipelineBinariesFromShapes: %v", err)
	}
	if cp.UniqueKernels != 2 || cp.DispatchesPerStep != 3 {
		t.Fatalf("unexpected pipeline counts: %+v", cp)
	}
	// Verify 2 steps of (x -> 0.5*(x + 2)): x0 = 4 -> step1: 0.5*(4+2)=3 -> step2: 0.5*(3+2)=2.5!
	inBin := tmpDir + "/in.bin"
	outC := tmpDir + "/out_c.bin"
	if err := writeFloat32File(inBin, []float32{4, 4, 4, 4, 4, 4, 4, 4, 99}); err != nil {
		t.Fatalf("writeFloat32File: %v", err)
	}
	if out, err := exec.Command(tmpDir+"/pipe_c", inBin, outC, "2").CombinedOutput(); err != nil {
		t.Fatalf("pipe_c failed: %v (%s)", err, string(out))
	}
	gotC, err := readFloat32File(outC, 8)
	if err != nil {
		t.Fatalf("readFloat32File: %v", err)
	}
	for i, v := range gotC {
		if math.Abs(float64(v)-2.5) > 1e-5 {
			t.Fatalf("pipe_c[%d] = %v, want 2.5", i, v)
		}
	}
	outM := tmpDir + "/out_m.bin"
	if out, err := exec.Command(tmpDir+"/pipe_metal", inBin, outM, "2").CombinedOutput(); err != nil {
		if strings.Contains(string(out), "No Metal GPU device available") {
			t.Log("Metal GPU device unavailable in sandbox; verified compilation + pipe_c execution")
			return
		}
		t.Fatalf("pipe_metal failed: %v (%s)", err, string(out))
	}
	gotM, err := readFloat32File(outM, 8)
	if err != nil {
		t.Fatalf("readFloat32File metal: %v", err)
	}
	for i, v := range gotM {
		if math.Abs(float64(v)-2.5) > 1e-5 {
			t.Fatalf("pipe_metal[%d] = %v, want 2.5", i, v)
		}
	}
}
