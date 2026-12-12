package goya

import (
	"encoding/binary"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"strings"

	"goy/pkg/goy"
)

const (
	ClangBin = "/Library/Developer/CommandLineTools/usr/bin/clang"
	MacOSSDK = "/Library/Developer/CommandLineTools/SDKs/MacOSX.sdk"
)

type GoyaTestCase struct {
	In  []any `json:"in"`
	Out any   `json:"out"`
}

type GoyaProblem struct {
	ID          string         `json:"id"`
	Title       string         `json:"title"`
	Effect      string         `json:"effect"`
	Description string         `json:"description"`
	Tests       []GoyaTestCase `json:"tests"`
}

type GoyaResult struct {
	ProblemID string
	Passed    int
	Total     int
	Lexemes   int
	Error     string
}

func LoadGoyaProblems(path string) ([]GoyaProblem, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var probs []GoyaProblem
	if err := json.Unmarshal(data, &probs); err != nil {
		return nil, err
	}
	return probs, nil
}

// ParseJSONValue decodes a typed Goya Value from decoded JSON:
//   - float64 -> FloatVal(float32)
//   - bool -> BoolVal
//   - {"int": N} -> IntVal(int32)
//   - {"pair": [a, b]} -> PairVal(a, b)
//   - {"tuple": [a, b, c, ...]} -> right-nested PairVal(a, PairVal(b, ...))
//   - [e0, e1, ...] -> ArrayVal([e0, e1, ...])
func ParseJSONValue(raw any) (Value, error) {
	switch v := raw.(type) {
	case float64:
		return FloatVal(float32(v)), nil
	case bool:
		return BoolVal(v), nil
	case map[string]any:
		if iv, ok := v["int"]; ok {
			f, ok := iv.(float64)
			if !ok {
				return Value{}, fmt.Errorf("expected number in {\"int\": ...}")
			}
			return IntVal(int32(f)), nil
		}
		if pv, ok := v["pair"]; ok {
			arr, ok := pv.([]any)
			if !ok || len(arr) != 2 {
				return Value{}, fmt.Errorf("expected 2-element list in {\"pair\": [a, b]}")
			}
			a, err := ParseJSONValue(arr[0])
			if err != nil {
				return Value{}, err
			}
			b, err := ParseJSONValue(arr[1])
			if err != nil {
				return Value{}, err
			}
			return PairVal(a, b)
		}
		if tv, ok := v["tuple"]; ok {
			arr, ok := tv.([]any)
			if !ok || len(arr) < 2 {
				return Value{}, fmt.Errorf("expected >=2 elements in {\"tuple\": [...]}")
			}
			cur, err := ParseJSONValue(arr[len(arr)-1])
			if err != nil {
				return Value{}, err
			}
			for i := len(arr) - 2; i >= 0; i-- {
				lhs, err := ParseJSONValue(arr[i])
				if err != nil {
					return Value{}, err
				}
				cur, err = PairVal(lhs, cur)
				if err != nil {
					return Value{}, err
				}
			}
			return cur, nil
		}
		return Value{}, fmt.Errorf("unrecognized JSON value object %v", v)
	case []any:
		elems := make([]Value, len(v))
		for i, item := range v {
			ev, err := ParseJSONValue(item)
			if err != nil {
				return Value{}, err
			}
			elems[i] = ev
		}
		return ArrayVal(elems)
	default:
		return Value{}, fmt.Errorf("unsupported JSON value %T (%v)", raw, raw)
	}
}

// VerifyGoyaCorpus verifies solved milestones using the selected backend ("vm" or "c").
func VerifyGoyaCorpus(c *goy.Corpus, probs []GoyaProblem, requireAll bool, backend string) ([]GoyaResult, error) {
	InitGoyaPrimitives()
	if err := c.ValidateAndSortDAG(); err != nil {
		return nil, err
	}
	probMap := make(map[string]GoyaProblem, len(probs))
	for _, p := range probs {
		probMap[p.ID] = p
	}
	solMap := c.SolutionMap()
	for _, s := range c.Solutions {
		if _, ok := probMap[s.ProblemID]; !ok {
			return nil, fmt.Errorf("corpus contains unknown problem @%s", s.ProblemID)
		}
	}

	var results []GoyaResult
	var firstErr error

	for _, p := range probs {
		sol, hasSol := solMap[p.ID]
		if !hasSol {
			if requireAll {
				msg := fmt.Sprintf("missing solution for @%s", p.ID)
				results = append(results, GoyaResult{ProblemID: p.ID, Total: len(p.Tests), Error: msg})
				if firstErr == nil {
					firstErr = fmt.Errorf("%s", msg)
				}
			}
			continue
		}

		res := GoyaResult{
			ProblemID: p.ID,
			Total:     len(p.Tests),
			Lexemes:   sol.Lexemes(),
		}

		for tIdx, tc := range p.Tests {
			inVals := make([]Value, len(tc.In))
			inShapes := make([]Shape, len(tc.In))
			for i, rawIn := range tc.In {
				iv, err := ParseJSONValue(rawIn)
				if err != nil {
					return nil, fmt.Errorf("@%s test #%d input %d: %w", p.ID, tIdx+1, i, err)
				}
				inVals[i] = iv
				inShapes[i] = iv.Shape
			}
			wantVal, err := ParseJSONValue(tc.Out)
			if err != nil {
				return nil, fmt.Errorf("@%s test #%d output: %w", p.ID, tIdx+1, err)
			}

			var gotVal Value
			if backend == "c" {
				gotVal, err = EvalCompiledC(c, sol.Body, inVals)
			} else {
				vm := NewVM(c)
				vm.Stack = append(vm.Stack, inVals...)
				err = vm.EvalNodes(sol.Body)
				if err == nil {
					if len(vm.Stack) != 1 {
						err = fmt.Errorf("expected 1 output item on stack, got %d", len(vm.Stack))
					} else {
						gotVal = vm.Stack[0]
					}
				}
			}
			if err != nil {
				res.Error = fmt.Sprintf("test #%d (%s): %v", tIdx+1, backend, err)
				if firstErr == nil {
					firstErr = fmt.Errorf("@%s %s", p.ID, res.Error)
				}
				break
			}
			// Also verify static compilability to Metal MSL even during fast VM checks!
			if backend == "vm" {
				if _, cErr := CompileEntry(c, sol.Body, inShapes, TargetMetal); cErr != nil {
					res.Error = fmt.Sprintf("test #%d: VM ran but Metal compiler rejected shape: %v", tIdx+1, cErr)
					if firstErr == nil {
						firstErr = fmt.Errorf("@%s %s", p.ID, res.Error)
					}
					break
				}
			}
			if !ValuesApproxEqual(gotVal, wantVal, 1.5e-4, 1.5e-4) {
				res.Error = fmt.Sprintf("test #%d (%s): expected %s, got %s",
					tIdx+1, backend, wantVal.String(), gotVal.String())
				if firstErr == nil {
					firstErr = fmt.Errorf("@%s %s", p.ID, res.Error)
				}
				break
			}
			res.Passed++
		}
		results = append(results, res)
	}
	return results, firstErr
}

func writeFloat32File(path string, data []float32) error {
	buf := make([]byte, len(data)*4)
	for i, f := range data {
		binary.LittleEndian.PutUint32(buf[i*4:], math.Float32bits(f))
	}
	return os.WriteFile(path, buf, 0644)
}

func readFloat32File(path string, count int) ([]float32, error) {
	buf, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	if len(buf) != count*4 {
		return nil, fmt.Errorf("expected %d bytes, got %d", count*4, len(buf))
	}
	out := make([]float32, count)
	for i := 0; i < count; i++ {
		out[i] = math.Float32frombits(binary.LittleEndian.Uint32(buf[i*4:]))
	}
	return out, nil
}

// EvalCompiledC compiles an entrypoint to C99 (-O3 -ffast-math), runs it on `inVals`, and returns the result Value.
func EvalCompiledC(c *goy.Corpus, body []goy.Node, inVals []Value) (Value, error) {
	inShapes := make([]Shape, len(inVals))
	var inFlat []float32
	for i, v := range inVals {
		inShapes[i] = v.Shape
		FlattenValue(v, &inFlat)
	}
	ck, err := CompileEntry(c, body, inShapes, TargetC)
	if err != nil {
		return Value{}, err
	}

	tmpDir, err := os.MkdirTemp("", "goya_c_*")
	if err != nil {
		return Value{}, err
	}
	defer os.RemoveAll(tmpDir)

	inPath := filepath.Join(tmpDir, "in.bin")
	outPath := filepath.Join(tmpDir, "out.bin")
	if err := writeFloat32File(inPath, inFlat); err != nil {
		return Value{}, err
	}

	driverSrc := ck.Source + fmt.Sprintf(`
#include <stdio.h>
#include <stdlib.h>
int main(int argc, char** argv) {
    float* in_buf = (float*)calloc(%d, sizeof(float));
    float* out_buf = (float*)calloc(%d, sizeof(float));
    FILE* fi = fopen(argv[1], "rb");
    if (!fi) return 1;
    fread(in_buf, sizeof(float), %d, fi);
    fclose(fi);
    goya_kernel(in_buf, out_buf);
    FILE* fo = fopen(argv[2], "wb");
    if (!fo) return 2;
    fwrite(out_buf, sizeof(float), %d, fo);
    fclose(fo);
    return 0;
}
`, maxInt(1, ck.InFloats), maxInt(1, ck.OutFloats), ck.InFloats, ck.OutFloats)

	cPath := filepath.Join(tmpDir, "kern.c")
	binPath := filepath.Join(tmpDir, "kern")
	if err := os.WriteFile(cPath, []byte(driverSrc), 0644); err != nil {
		return Value{}, err
	}
	cmd := exec.Command(ClangBin, "-isysroot", MacOSSDK, "-O3", "-ffast-math", "-o", binPath, cPath, "-lm")
	if out, err := cmd.CombinedOutput(); err != nil {
		return Value{}, fmt.Errorf("clang C compile failed: %v\n%s\nSource:\n%s", err, string(out), ck.Source)
	}
	runCmd := exec.Command(binPath, inPath, outPath)
	if out, err := runCmd.CombinedOutput(); err != nil {
		return Value{}, fmt.Errorf("C kernel execution failed: %v (%s)", err, string(out))
	}
	outFlat, err := readFloat32File(outPath, ck.OutFloats)
	if err != nil {
		return Value{}, err
	}
	off := 0
	return UnflattenValue(ck.OutShape, outFlat, &off), nil
}

// BuildMetalBenchmarkBinary compiles an entrypoint into a standalone Objective-C + Metal GPU benchmark executable
// alongside a C -O3 CPU benchmark executable in `outDir` so both CPU and Apple Silicon GPU throughput can be measured cleanly.
func BuildBenchmarkBinaries(c *goy.Corpus, body []goy.Node, inVals []Value, outDir string) (*CompiledKernel, *CompiledKernel, error) {
	if err := os.MkdirAll(outDir, 0755); err != nil {
		return nil, nil, err
	}
	inShapes := make([]Shape, len(inVals))
	var inFlat []float32
	for i, v := range inVals {
		inShapes[i] = v.Shape
		FlattenValue(v, &inFlat)
	}
	if err := writeFloat32File(filepath.Join(outDir, "input.bin"), inFlat); err != nil {
		return nil, nil, err
	}

	cKern, err := CompileEntry(c, body, inShapes, TargetC)
	if err != nil {
		return nil, nil, err
	}
	mKern, err := CompileEntry(c, body, inShapes, TargetMetal)
	if err != nil {
		return nil, nil, err
	}

	if err := os.WriteFile(filepath.Join(outDir, "kernel.c"), []byte(cKern.Source), 0644); err != nil {
		return nil, nil, err
	}
	if err := os.WriteFile(filepath.Join(outDir, "kernel.metal"), []byte(mKern.Source), 0644); err != nil {
		return nil, nil, err
	}

	// 1. Standalone C -O3 benchmark binary
	cBenchSrc := cKern.Source + fmt.Sprintf(`
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
int main(int argc, char** argv) {
    int iters = (argc > 3) ? atoi(argv[3]) : 100;
    float* in_buf = (float*)calloc(%d, sizeof(float));
    float* out_buf = (float*)calloc(%d, sizeof(float));
    FILE* fi = fopen(argv[1], "rb");
    if (!fi) return 1;
    fread(in_buf, sizeof(float), %d, fi);
    fclose(fi);
    // warmup
    goya_kernel(in_buf, out_buf);
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    for (int it = 0; it < iters; it++) {
        goya_kernel(in_buf, out_buf);
    }
    clock_gettime(CLOCK_MONOTONIC, &t1);
    double elapsed_ms = (t1.tv_sec - t0.tv_sec) * 1000.0 + (t1.tv_nsec - t0.tv_nsec) / 1e6;
    printf("C_O3: iters=%%d grid_items=%d total_ms=%%.3f per_iter_ms=%%.4f items_per_sec=%%.0f\n",
           iters, elapsed_ms, elapsed_ms / iters, ((double)iters * %d) / (elapsed_ms / 1000.0));
    FILE* fo = fopen(argv[2], "wb");
    if (!fo) return 2;
    fwrite(out_buf, sizeof(float), %d, fo);
    fclose(fo);
    return 0;
}
`, maxInt(1, cKern.InFloats), maxInt(1, cKern.OutFloats), cKern.InFloats, cKern.GridThreads, cKern.GridThreads, cKern.OutFloats)

	cBenchPath := filepath.Join(outDir, "bench_c.c")
	if err := os.WriteFile(cBenchPath, []byte(cBenchSrc), 0644); err != nil {
		return nil, nil, err
	}
	cCmd := exec.Command(ClangBin, "-isysroot", MacOSSDK, "-O3", "-ffast-math", "-o", filepath.Join(outDir, "bench_c"), cBenchPath, "-lm")
	if out, err := cCmd.CombinedOutput(); err != nil {
		return nil, nil, fmt.Errorf("compile bench_c failed: %v\n%s", err, string(out))
	}

	// 2. Standalone Apple Metal GPU benchmark binary
	escapedMSL := strings.ReplaceAll(mKern.Source, `\`, `\\`)
	escapedMSL = strings.ReplaceAll(escapedMSL, `"`, `\"`)
	escapedMSL = strings.ReplaceAll(escapedMSL, "\n", `\n"`+"\n"+`"`)

	mBenchSrc := fmt.Sprintf(`#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
#include <stdio.h>
#include <stdlib.h>

static const char* kMetalSrc = "%s";

int main(int argc, char** argv) {
    @autoreleasepool {
        int iters = (argc > 3) ? atoi(argv[3]) : 100;
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) { fprintf(stderr, "No Metal GPU device available\n"); return 1; }
        NSError* err = nil;
        MTLCompileOptions* opts = [[MTLCompileOptions alloc] init];
        opts.fastMathEnabled = YES;
        id<MTLLibrary> lib = [dev newLibraryWithSource:[NSString stringWithUTF8String:kMetalSrc] options:opts error:&err];
        if (!lib) { fprintf(stderr, "Metal compile error: %%s\n", [[err localizedDescription] UTF8String]); return 2; }
        id<MTLFunction> fn = [lib newFunctionWithName:@"goya_kernel"];
        id<MTLComputePipelineState> pso = [dev newComputePipelineStateWithFunction:fn error:&err];
        if (!pso) { fprintf(stderr, "Pipeline error: %%s\n", [[err localizedDescription] UTF8String]); return 3; }
        id<MTLCommandQueue> q = [dev newCommandQueue];

        size_t inBytes = %d * sizeof(float);
        size_t outBytes = %d * sizeof(float);
        id<MTLBuffer> bIn = [dev newBufferWithLength:inBytes options:MTLResourceStorageModeShared];
        id<MTLBuffer> bOut = [dev newBufferWithLength:outBytes options:MTLResourceStorageModeShared];

        FILE* fi = fopen(argv[1], "rb");
        if (!fi) return 4;
        fread([bIn contents], sizeof(float), %d, fi);
        fclose(fi);

        NSUInteger nThreads = %d;
        NSUInteger tgSize = pso.maxTotalThreadsPerThreadgroup;
        if (tgSize > nThreads) tgSize = nThreads;
        if (tgSize == 0) tgSize = 1;

        // Warmup dispatch
        {
            id<MTLCommandBuffer> cb = [q commandBuffer];
            id<MTLComputeCommandEncoder> enc = [cb computeCommandEncoder];
            [enc setComputePipelineState:pso];
            [enc setBuffer:bIn offset:0 atIndex:0];
            [enc setBuffer:bOut offset:0 atIndex:1];
            [enc dispatchThreads:MTLSizeMake(nThreads, 1, 1) threadsPerThreadgroup:MTLSizeMake(tgSize, 1, 1)];
            [enc endEncoding];
            [cb commit];
            [cb waitUntilCompleted];
        }

        // Timed batch dispatches encoded into command buffer(s)
        double t0 = CACurrentMediaTime();
        double gpuTimeSec = 0.0;
        id<MTLCommandBuffer> cb = [q commandBuffer];
        for (int it = 0; it < iters; it++) {
            id<MTLComputeCommandEncoder> enc = [cb computeCommandEncoder];
            [enc setComputePipelineState:pso];
            [enc setBuffer:bIn offset:0 atIndex:0];
            [enc setBuffer:bOut offset:0 atIndex:1];
            [enc dispatchThreads:MTLSizeMake(nThreads, 1, 1) threadsPerThreadgroup:MTLSizeMake(tgSize, 1, 1)];
            [enc endEncoding];
        }
        [cb commit];
        [cb waitUntilCompleted];
        double t1 = CACurrentMediaTime();
        gpuTimeSec = cb.GPUEndTime - cb.GPUStartTime;
        double wallMs = (t1 - t0) * 1000.0;
        double gpuMs = gpuTimeSec * 1000.0;
        if (gpuMs <= 0.0) gpuMs = wallMs;

        printf("METAL_GPU (%%s): iters=%%d grid_threads=%d gpu_ms=%%.3f wall_ms=%%.3f per_iter_gpu_us=%%.2f items_per_sec=%%.0f\n",
               [[dev name] UTF8String], iters, gpuMs, wallMs, (gpuMs * 1000.0) / iters,
               ((double)iters * %d) / (gpuMs / 1000.0));

        FILE* fo = fopen(argv[2], "wb");
        if (!fo) return 5;
        fwrite([bOut contents], sizeof(float), %d, fo);
        fclose(fo);
        return 0;
    }
}
`, escapedMSL, maxInt(1, mKern.InFloats), maxInt(1, mKern.OutFloats), mKern.InFloats,
		mKern.GridThreads, mKern.GridThreads, mKern.GridThreads, mKern.OutFloats)

	mBenchPath := filepath.Join(outDir, "bench_metal.m")
	if err := os.WriteFile(mBenchPath, []byte(mBenchSrc), 0644); err != nil {
		return nil, nil, err
	}
	mCmd := exec.Command(ClangBin, "-isysroot", MacOSSDK, "-x", "objective-c", "-fobjc-arc", "-O3",
		"-framework", "Foundation", "-framework", "Metal", "-framework", "QuartzCore",
		"-o", filepath.Join(outDir, "bench_metal"), mBenchPath)
	if out, err := mCmd.CombinedOutput(); err != nil {
		return nil, nil, fmt.Errorf("compile bench_metal failed: %v\n%s", err, string(out))
	}

	return cKern, mKern, nil
}

func maxInt(a, b int) int {
	if a > b {
		return a
	}
	return b
}
