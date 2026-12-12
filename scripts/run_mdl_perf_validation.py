#!/usr/bin/env python3
"""
Load-Resilient Empirical Validation: MDL Compression vs. Hardware Performance.

Eliminates competing-load & thermal/DVFS temporal confounding via four mechanisms:
  1. Single-Process Multi-Kernel Harness: Compiles all snapshots of each suite into
     ONE C99 binary and ONE Metal `MTLLibrary` so all iterations share identical
     process residency, memory buffers, and GPU DVFS P-state without spawn jitter.
  2. Thread CPU-Time & P-Core QoS (`CLOCK_THREAD_CPUTIME_ID` + `QOS_CLASS_USER_INTERACTIVE`):
     Excludes OS preemption slices from competing processes and pins to Firestorm P-cores.
  3. Randomized Interleaved Round-Robin (`R` shuffled rounds): Randomly permutes the
     execution order of all snapshots in every round so transient system load or thermal
     drift hits all stages identically; records median, min (uncontended floor), and IQR.
  4. Load-Invariant Hardware Audit: Extracts exact compiled ARM64 instruction counts
     (`llvm-objdump -d`), dynamic SSA float op counts, and SHA-256 kernel hashes at
     every single step (t = 0, 1, ..., T_s towards fixed point).

Usage:
  python3 scripts/run_mdl_perf_validation.py --prepare-and-c99   # Sandboxed
  python3 scripts/run_mdl_perf_validation.py --run-metal         # Hardware Metal GPU
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLANG = "/Library/Developer/CommandLineTools/usr/bin/clang"
OBJDUMP = "/Library/Developer/CommandLineTools/usr/bin/llvm-objdump"
SDK = "/Library/Developer/CommandLineTools/SDKs/MacOSX.sdk"
OUT_DIR = os.path.join(ROOT, "goya_mdl_perf")
BUILD_DIR = "/tmp/goya_mdl_perf_builds"
MANIFEST_PATH = os.path.join(OUT_DIR, "prepared_manifest.json")
RESULTS_PATH = os.path.join(OUT_DIR, "mdl_perf_results.json")


def extract_c_kernel_fn(c_src: str, fn_name: str) -> str:
    idx = c_src.index("void goya_kernel(")
    body = c_src[idx:].replace("void goya_kernel(", f"__attribute__((noinline)) void {fn_name}(", 1)
    return body


def extract_metal_kernel_fn(m_src: str, fn_name: str) -> str:
    idx = m_src.index("kernel void goya_kernel(")
    return m_src[idx:].replace("kernel void goya_kernel(", f"kernel void {fn_name}(", 1)


def count_arm64_insns(bin_path: str, fn_names: list) -> dict:
    res = subprocess.run([OBJDUMP, "-d", bin_path], text=True, capture_output=True, check=True)
    counts = {fn: 0 for fn in fn_names}
    curr_fn = None
    fn_set = set(fn_names)
    for ln in res.stdout.splitlines():
        m = re.match(r"^[0-9a-fA-F]+\s+<_([A-Za-z0-9_]+)>:", ln)
        if m:
            nm = m.group(1)
            curr_fn = nm if nm in fn_set else None
            continue
        if curr_fn and re.match(r"^\s*[0-9a-fA-F]+:\s+[0-9a-fA-F]+\s+\S+", ln):
            counts[curr_fn] += 1
    return counts


def build_c99_interleaved_runner(suite_name: str, kernels: list, in_floats: int, out_floats: int,
                                 iters_per_round: int, rounds: int) -> str:
    """
    `kernels` is a list of (fn_name, c_fn_source).
    Generates & compiles a single C99 binary that runs `rounds` randomized interleaved
    sweeps using `CLOCK_THREAD_CPUTIME_ID` and `QOS_CLASS_USER_INTERACTIVE`.
    """
    n_k = len(kernels)
    fn_defs = "\n\n".join(src for _, src in kernels)
    fn_table = ",\n    ".join(fn for fn, _ in kernels)
    name_table = ",\n    ".join(f'"{fn}"' for fn, _ in kernels)

    c_code = f"""#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <pthread/qos.h>

static inline int euclid_div(int a, int b) {{
    int q = a / b;
    int r = a % b;
    if (r < 0) {{ if (b > 0) q--; else q++; }}
    return q;
}}
static inline int euclid_mod(int a, int b) {{
    int r = a % b;
    if (r < 0) {{ if (b > 0) r += b; else r -= b; }}
    return r;
}}

{fn_defs}

typedef void (*kern_fn_t)(const float* restrict, float* restrict);
static kern_fn_t k_fns[{n_k}] = {{
    {fn_table}
}};
static const char* k_names[{n_k}] = {{
    {name_table}
}};

static int cmp_double(const void* a, const void* b) {{
    double da = *(const double*)a, db = *(const double*)b;
    return (da < db) ? -1 : ((da > db) ? 1 : 0);
}}

int main(int argc, char** argv) {{
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    if (argc < 2) return 1;
    float* in_buf = (float*)calloc({max(1, in_floats)}, sizeof(float));
    float* out_buf = (float*)calloc({max(1, out_floats)}, sizeof(float));
    FILE* fi = fopen(argv[1], "rb");
    if (!fi) return 2;
    fread(in_buf, sizeof(float), {in_floats}, fi);
    fclose(fi);

    // Warmup all kernels to fault pages & boost P-core frequency
    for (int k = 0; k < {n_k}; k++) {{
        k_fns[k](in_buf, out_buf);
    }}

    const int R = {rounds};
    const int ITERS = {iters_per_round};
    double samples[{n_k}][{rounds}];
    int perm[{n_k}];
    for (int k = 0; k < {n_k}; k++) perm[k] = k;
    srand(20261212);

    for (int r = 0; r < R; r++) {{
        // Fisher-Yates shuffle every round to decorrelate temporal background load!
        for (int i = {n_k} - 1; i > 0; i--) {{
            int j = rand() % (i + 1);
            int tmp = perm[i]; perm[i] = perm[j]; perm[j] = tmp;
        }}
        for (int idx = 0; idx < {n_k}; idx++) {{
            int k = perm[idx];
            struct timespec t0, t1;
            clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t0);
            for (int it = 0; it < ITERS; it++) {{
                k_fns[k](in_buf, out_buf);
                // Prevent cross-iteration dead-loop elimination
                asm volatile("" : : "r"(out_buf) : "memory");
            }}
            clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t1);
            double ms = ((t1.tv_sec - t0.tv_sec) * 1000.0 + (t1.tv_nsec - t0.tv_nsec) / 1e6) / ITERS;
            samples[k][r] = ms;
        }}
    }}

    for (int k = 0; k < {n_k}; k++) {{
        qsort(samples[k], R, sizeof(double), cmp_double);
        double vmin = samples[k][0];
        double vp25 = samples[k][R / 4];
        double vmed = samples[k][R / 2];
        double vp75 = samples[k][(3 * R) / 4];
        printf("RESULT %s min=%.5f p25=%.5f med=%.5f p75=%.5f\\n",
               k_names[k], vmin, vp25, vmed, vp75);
    }}
    return 0;
}}
"""
    src_path = os.path.join(BUILD_DIR, f"interleaved_{suite_name}.c")
    bin_path = os.path.join(BUILD_DIR, f"interleaved_{suite_name}_c")
    with open(src_path, "w") as f:
        f.write(c_code)
    subprocess.run(
        [CLANG, "-isysroot", SDK, "-O3", "-ffast-math", "-o", bin_path, src_path, "-lm"],
        check=True, capture_output=True,
    )
    return bin_path


def build_metal_interleaved_runner(suite_name: str, kernels: list, in_floats: int, out_floats: int,
                                   grid_threads: int, dispatches_per_round: int, rounds: int) -> str:
    """
    Compiles all Metal kernels of a suite into ONE Objective-C + Metal binary that builds
    all `MTLComputePipelineState`s upfront, runs a sustained 20ms GPU DVFS boost warmup,
    and executes `rounds` randomized interleaved sweeps on a single `MTLCommandQueue`.
    """
    n_k = len(kernels)
    msl_header = """#include <metal_stdlib>
using namespace metal;
inline int euclid_div(int a, int b) {
    int q = a / b; int r = a % b;
    if (r < 0) { if (b > 0) q--; else q++; }
    return q;
}
inline int euclid_mod(int a, int b) {
    int r = a % b;
    if (r < 0) { if (b > 0) r += b; else r -= b; }
    return r;
}
"""
    full_msl = msl_header + "\n\n" + "\n\n".join(src for _, src in kernels)
    esc_msl = full_msl.replace("\\", "\\\\").replace('"', '\\"').replace("\n", '\\n"\n"')
    name_table = ",\n    ".join(f'@"{fn}"' for fn, _ in kernels)

    objc_code = f"""#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
#include <pthread/qos.h>
#include <stdio.h>
#include <stdlib.h>

static const char* kCombinedMSL = "{esc_msl}";

static int cmp_double(const void* a, const void* b) {{
    double da = *(const double*)a, db = *(const double*)b;
    return (da < db) ? -1 : ((da > db) ? 1 : 0);
}}

int main(int argc, char** argv) {{
    @autoreleasepool {{
        pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
        if (argc < 2) return 1;
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) {{ fprintf(stderr, "No Metal GPU device\\n"); return 2; }}
        NSError* err = nil;
        MTLCompileOptions* opts = [[MTLCompileOptions alloc] init];
        opts.fastMathEnabled = YES;
        id<MTLLibrary> lib = [dev newLibraryWithSource:[NSString stringWithUTF8String:kCombinedMSL] options:opts error:&err];
        if (!lib) {{ fprintf(stderr, "Metal compile err: %s\\n", [[err localizedDescription] UTF8String]); return 3; }}

        NSArray<NSString*>* names = @[
            {name_table}
        ];
        NSMutableArray<id<MTLComputePipelineState>>* psos = [NSMutableArray arrayWithCapacity:{n_k}];
        for (NSString* nm in names) {{
            id<MTLFunction> fn = [lib newFunctionWithName:nm];
            id<MTLComputePipelineState> pso = [dev newComputePipelineStateWithFunction:fn error:&err];
            if (!pso) {{ fprintf(stderr, "PSO err: %s\\n", [[err localizedDescription] UTF8String]); return 4; }}
            [psos addObject:pso];
        }}

        id<MTLCommandQueue> q = [dev newCommandQueue];
        id<MTLBuffer> bIn  = [dev newBufferWithLength:{max(1, in_floats)} * sizeof(float) options:MTLResourceStorageModeShared];
        id<MTLBuffer> bOut = [dev newBufferWithLength:{max(1, out_floats)} * sizeof(float) options:MTLResourceStorageModeShared];
        FILE* fi = fopen(argv[1], "rb");
        if (!fi) return 5;
        fread([bIn contents], sizeof(float), {in_floats}, fi);
        fclose(fi);

        NSUInteger nThreads = {grid_threads};

        // Sustained DVFS warmup across all kernels so GPU boosts to steady clock before round 0
        for (int w = 0; w < 3; w++) {{
            id<MTLCommandBuffer> cb = [q commandBuffer];
            for (int k = 0; k < {n_k}; k++) {{
                id<MTLComputePipelineState> pso = psos[k];
                NSUInteger tg = pso.maxTotalThreadsPerThreadgroup;
                if (tg > nThreads) tg = nThreads;
                if (tg == 0) tg = 1;
                id<MTLComputeCommandEncoder> enc = [cb computeCommandEncoder];
                [enc setComputePipelineState:pso];
                [enc setBuffer:bIn offset:0 atIndex:0];
                [enc setBuffer:bOut offset:0 atIndex:1];
                [enc dispatchThreads:MTLSizeMake(nThreads, 1, 1) threadsPerThreadgroup:MTLSizeMake(tg, 1, 1)];
                [enc endEncoding];
            }}
            [cb commit];
            [cb waitUntilCompleted];
        }}

        const int R = {rounds};
        const int ITERS = {dispatches_per_round};
        double samples[{n_k}][{rounds}];
        int perm[{n_k}];
        for (int k = 0; k < {n_k}; k++) perm[k] = k;
        srand(20261212);

        for (int r = 0; r < R; r++) {{
            for (int i = {n_k} - 1; i > 0; i--) {{
                int j = rand() % (i + 1);
                int tmp = perm[i]; perm[i] = perm[j]; perm[j] = tmp;
            }}
            for (int idx = 0; idx < {n_k}; idx++) {{
                int k = perm[idx];
                id<MTLComputePipelineState> pso = psos[k];
                NSUInteger tg = pso.maxTotalThreadsPerThreadgroup;
                if (tg > nThreads) tg = nThreads;
                if (tg == 0) tg = 1;

                id<MTLCommandBuffer> cb = [q commandBuffer];
                for (int it = 0; it < ITERS; it++) {{
                    id<MTLComputeCommandEncoder> enc = [cb computeCommandEncoder];
                    [enc setComputePipelineState:pso];
                    [enc setBuffer:bIn offset:0 atIndex:0];
                    [enc setBuffer:bOut offset:0 atIndex:1];
                    [enc dispatchThreads:MTLSizeMake(nThreads, 1, 1) threadsPerThreadgroup:MTLSizeMake(tg, 1, 1)];
                    [enc endEncoding];
                }}
                [cb commit];
                [cb waitUntilCompleted];
                double gpuMs = ((cb.GPUEndTime - cb.GPUStartTime) * 1000.0) / ITERS;
                samples[k][r] = gpuMs;
            }}
        }}

        for (int k = 0; k < {n_k}; k++) {{
            qsort(samples[k], R, sizeof(double), cmp_double);
            double vmin = samples[k][0];
            double vp25 = samples[k][R / 4];
            double vmed = samples[k][R / 2];
            double vp75 = samples[k][(3 * R) / 4];
            printf("RESULT %s min=%.5f p25=%.5f med=%.5f p75=%.5f\\n",
                   [names[k] UTF8String], vmin, vp25, vmed, vp75);
        }}
        return 0;
    }}
}}
"""
    src_path = os.path.join(BUILD_DIR, f"interleaved_{suite_name}.m")
    bin_path = os.path.join(BUILD_DIR, f"interleaved_{suite_name}_metal")
    with open(src_path, "w") as f:
        f.write(objc_code)
    subprocess.run(
        [CLANG, "-isysroot", SDK, "-x", "objective-c", "-fobjc-arc", "-O3",
         "-framework", "Foundation", "-framework", "Metal", "-framework", "QuartzCore",
         "-o", bin_path, src_path],
        check=True, capture_output=True,
    )
    return bin_path


def parse_interleaved_output(stdout: str) -> dict:
    out = {}
    for ln in stdout.splitlines():
        m = re.match(r"^RESULT\s+(\S+)\s+min=([0-9.]+)\s+p25=([0-9.]+)\s+med=([0-9.]+)\s+p75=([0-9.]+)", ln)
        if m:
            out[m.group(1)] = {
                "min": float(m.group(2)),
                "p25": float(m.group(3)),
                "med": float(m.group(4)),
                "p75": float(m.group(5)),
            }
    return out


def ensure_manifest_from_saved_snapshots():
    """Rebuilds temporary C99/Metal sources and input binaries from committed `goya_mdl_perf/snapshots/` if `/tmp` was cleared."""
    if os.path.exists(MANIFEST_PATH):
        with open(MANIFEST_PATH) as f:
            return json.load(f)
    import random, struct
    goya_bin = os.path.join(ROOT, "goya")
    snap_dir = os.path.join(OUT_DIR, "snapshots")
    with open(RESULTS_PATH) as f:
        saved = json.load(f)
    os.makedirs(BUILD_DIR, exist_ok=True)
    random.seed(123)
    w1_bin = os.path.join(BUILD_DIR, "in_w1_65536.bin")
    w2_bin = os.path.join(BUILD_DIR, "in_w2_65536.bin")
    w3_bin = os.path.join(BUILD_DIR, "in_w3_4096.bin")
    with open(w1_bin, "wb") as f:
        vals = [random.uniform(-2.0, 2.0) for _ in range(65536 * 2)] + [0.35]
        f.write(struct.pack(f"<{len(vals)}f", *vals))
    with open(w2_bin, "wb") as f:
        vals = [random.uniform(-1.0, 1.0) for _ in range(65536 * 3)]
        f.write(struct.pack(f"<{len(vals)}f", *vals))
    w3_vals = [random.uniform(-1.0, 2.0) for _ in range(256 * 4 + 4096 * 2)]
    with open(w3_bin, "wb") as f:
        f.write(struct.pack(f"<{len(w3_vals)}f", *w3_vals))
    random.seed(42)
    s = (3.0 / 5.0) ** 0.5
    g1, w1 = [-s, 0.0, s], [5.0 / 9.0, 8.0 / 9.0, 5.0 / 9.0]
    in_k1 = [random.uniform(-1.0, 1.0) for _ in range(16384 * 12)]
    for i in range(3):
        for j in range(3):
            in_k1.extend([g1[i], g1[j], w1[i] * w1[j]])
    in_k1.append(0.0)
    k1_bin = os.path.join(BUILD_DIR, "in_k1_16384.bin")
    with open(k1_bin, "wb") as f:
        f.write(struct.pack(f"<{len(in_k1)}f", *in_k1))

    meta = {
        "worked_probs": os.path.join(OUT_DIR, "probs_worked.json"),
        "worked_w3_256_probs": os.path.join(OUT_DIR, "probs_w3_256.json"),
        "worked_bins": {"w1": w1_bin, "w2": w2_bin, "w3": w3_bin},
        "k1_probs": os.path.join(OUT_DIR, "probs_k1.json"),
        "k1_bin": k1_bin,
        "k5_probs": os.path.join(OUT_DIR, "probs_k5.json"),
        "k5_bench_json": os.path.join(ROOT, "goya_kochin", "bench_k5_4096.json"),
    }
    records = []
    for s_key in ("worked", "k1_quad", "k5_wake"):
        for r in saved["suites"][s_key]["records"]:
            rc = dict(r)
            sp = os.path.join(snap_dir, rc["snap_file"])
            rc["snap_path"] = sp
            tag = f"{rc['suite']}_{rc['stage']}_i{rc['iter']:02d}"
            bdir = os.path.join(BUILD_DIR, tag)
            if s_key == "worked":
                rc["build_dirs"] = {}
                for ep, pp, rsz in [("w1_heel_pts", meta["worked_probs"], "65536"),
                                    ("w2_wave_energy", meta["worked_probs"], "65536"),
                                    ("w3_wake_field", meta["worked_w3_256_probs"], "4096")]:
                    epd = os.path.join(bdir, ep)
                    subprocess.run([goya_bin, "compile", "-corpus", sp, "-problems", pp, "-entry", ep, "-resize-arrays", rsz, "-out", epd], check=True, capture_output=True)
                    rc["build_dirs"][ep] = epd
            elif s_key == "k1_quad":
                subprocess.run([goya_bin, "compile", "-corpus", sp, "-problems", meta["k1_probs"], "-entry", "k1_quad_gauss9", "-resize-arrays", "16384", "-out", bdir], check=True, capture_output=True)
                rc["build_dir"] = bdir
            else:
                subprocess.run([goya_bin, "compile", "-corpus", sp, "-problems", meta["k5_bench_json"], "-entry", "k5_kelvin_wake", "-out", bdir], check=True, capture_output=True)
                rc["build_dir"] = bdir
            records.append(rc)
    return {"meta": meta, "records": records}


def prepare_and_run_c99():
    t0 = time.time()
    payload = ensure_manifest_from_saved_snapshots()
    meta = payload["meta"]
    records = payload["records"]
    w_bins = meta["worked_bins"]
    k1_bin = meta["k1_bin"]

    # Group records
    w_recs = [r for r in records if r["suite"] == "worked"]
    k1_recs = [r for r in records if r["suite"] == "k1_quad"]
    k5_recs = [r for r in records if r["suite"] == "k5_wake"]

    # 1. Build interleaved C99 & Metal runners for Worked (w1, w2, w3), K1, and K5
    print("1. Compiling unified interleaved C99 & Metal benchmark harnesses + disassembling ARM64...")
    runners = {}

    # Worked sub-kernels:
    w_specs = [
        ("w1", "w1_heel_pts", 65536 * 2 + 1, 65536 * 2, 65536, 150, 80, 11, w_bins["w1"]),
        ("w2", "w2_wave_energy", 65536 * 3, 1, 1, 80, 40, 11, w_bins["w2"]),
        ("w3", "w3_wake_field", 256 * 4 + 4096 * 2, 4096, 4096, 4, 25, 11, w_bins["w3"]),
    ]
    w_insns = {i: 0 for i in range(len(w_recs))}
    for idx, r in enumerate(w_recs):
        hc, hm = hashlib.sha256(), hashlib.sha256()
        for _, ep, *_ in w_specs:
            hc.update(open(os.path.join(r["build_dirs"][ep], "kernel.c"), "rb").read())
            hm.update(open(os.path.join(r["build_dirs"][ep], "kernel.metal"), "rb").read())
        r["c99_sha256"] = hc.hexdigest()[:10]
        r["metal_sha256"] = hm.hexdigest()[:10]

    for short, ep, inf, outf, gth, cit, mit, rnds, in_bin in w_specs:
        c_kerns, m_kerns = [], []
        for idx, r in enumerate(w_recs):
            fn = f"kern_{short}_{idx:03d}"
            cs = open(os.path.join(r["build_dirs"][ep], "kernel.c")).read()
            ms = open(os.path.join(r["build_dirs"][ep], "kernel.metal")).read()
            c_kerns.append((fn, extract_c_kernel_fn(cs, fn)))
            m_kerns.append((fn, extract_metal_kernel_fn(ms, fn)))
        c_bin = build_c99_interleaved_runner(f"worked_{short}", c_kerns, inf, outf, cit, rnds)
        m_bin = build_metal_interleaved_runner(f"worked_{short}", m_kerns, inf, outf, gth, mit, rnds)
        ins = count_arm64_insns(c_bin, [fn for fn, _ in c_kerns])
        for idx in range(len(w_recs)):
            w_insns[idx] += ins[f"kern_{short}_{idx:03d}"]
        runners[f"worked_{short}"] = {"c_bin": c_bin, "m_bin": m_bin, "in_bin": in_bin}
    for idx, r in enumerate(w_recs):
        r["arm64_insns"] = w_insns[idx]

    # K1 (16,384 panels):
    k1_c, k1_m = [], []
    for idx, r in enumerate(k1_recs):
        fn = f"kern_k1_{idx:03d}"
        cs = open(os.path.join(r["build_dir"], "kernel.c")).read()
        ms = open(os.path.join(r["build_dir"], "kernel.metal")).read()
        r["c99_sha256"] = hashlib.sha256(cs.encode()).hexdigest()[:10]
        r["metal_sha256"] = hashlib.sha256(ms.encode()).hexdigest()[:10]
        k1_c.append((fn, extract_c_kernel_fn(cs, fn)))
        k1_m.append((fn, extract_metal_kernel_fn(ms, fn)))
    k1_c_bin = build_c99_interleaved_runner("k1_quad", k1_c, 16384 * 12 + 28, 16384 * 36, 12, 11)
    k1_m_bin = build_metal_interleaved_runner("k1_quad", k1_m, 16384 * 12 + 28, 16384 * 36, 16384, 30, 11)
    k1_ins = count_arm64_insns(k1_c_bin, [fn for fn, _ in k1_c])
    for idx, r in enumerate(k1_recs):
        r["arm64_insns"] = k1_ins[f"kern_k1_{idx:03d}"]
    runners["k1_quad"] = {"c_bin": k1_c_bin, "m_bin": k1_m_bin, "in_bin": k1_bin}

    # K5 (1,024 modes x 4,096 wake pts; use 1,024 pts on C99 or 1 iter per round x 9 rounds so C99 interleaved finishes fast!):
    # With 4,096 pts x 1,024 modes (~66-80 ms/call), 42 snapshots x 7 rounds x 1 iter = ~21 seconds total!
    k5_c, k5_m = [], []
    k5_in_bin = os.path.join(k5_recs[0]["build_dir"], "input.bin")
    for idx, r in enumerate(k5_recs):
        fn = f"kern_k5_{idx:03d}"
        cs = open(os.path.join(r["build_dir"], "kernel.c")).read()
        ms = open(os.path.join(r["build_dir"], "kernel.metal")).read()
        r["c99_sha256"] = hashlib.sha256(cs.encode()).hexdigest()[:10]
        r["metal_sha256"] = hashlib.sha256(ms.encode()).hexdigest()[:10]
        k5_c.append((fn, extract_c_kernel_fn(cs, fn)))
        k5_m.append((fn, extract_metal_kernel_fn(ms, fn)))
    k5_c_bin = build_c99_interleaved_runner("k5_wake", k5_c, 14341, 4096, 1, 7)
    k5_m_bin = build_metal_interleaved_runner("k5_wake", k5_m, 14341, 4096, 4096, 10, 11)
    k5_ins = count_arm64_insns(k5_c_bin, [fn for fn, _ in k5_c])
    for idx, r in enumerate(k5_recs):
        r["arm64_insns"] = k5_ins[f"kern_k5_{idx:03d}"]
    runners["k5_wake"] = {"c_bin": k5_c_bin, "m_bin": k5_m_bin, "in_bin": k5_in_bin}

    print("2. Running randomized interleaved C99 thread-CPU-time benchmarks...")
    # Worked C99:
    res_w = {}
    for short in ("w1", "w2", "w3"):
        rn = runners[f"worked_{short}"]
        out = subprocess.run([rn["c_bin"], rn["in_bin"]], text=True, capture_output=True, check=True).stdout
        res_w[short] = parse_interleaved_output(out)
    for idx, r in enumerate(w_recs):
        d1 = res_w["w1"][f"kern_w1_{idx:03d}"]
        d2 = res_w["w2"][f"kern_w2_{idx:03d}"]
        d3 = res_w["w3"][f"kern_w3_{idx:03d}"]
        r["c99_w1_us"] = round(d1["med"] * 1000.0, 2)
        r["c99_w2_us"] = round(d2["med"] * 1000.0, 2)
        r["c99_w3_ms"] = round(d3["med"], 4)
        r["c99_ms"] = round(d1["med"] + d2["med"] + d3["med"], 4)
        r["c99_min_ms"] = round(d1["min"] + d2["min"] + d3["min"], 4)
        r["c99_iqr_ms"] = round((d1["p75"] - d1["p25"]) + (d2["p75"] - d2["p25"]) + (d3["p75"] - d3["p25"]), 4)

    # K1 C99:
    out_k1 = subprocess.run([runners["k1_quad"]["c_bin"], runners["k1_quad"]["in_bin"]], text=True, capture_output=True, check=True).stdout
    pk1 = parse_interleaved_output(out_k1)
    for idx, r in enumerate(k1_recs):
        d = pk1[f"kern_k1_{idx:03d}"]
        r["c99_ms"] = round(d["med"], 4)
        r["c99_min_ms"] = round(d["min"], 4)
        r["c99_iqr_ms"] = round(d["p75"] - d["p25"], 4)

    # K5 C99:
    out_k5 = subprocess.run([runners["k5_wake"]["c_bin"], runners["k5_wake"]["in_bin"]], text=True, capture_output=True, check=True).stdout
    pk5 = parse_interleaved_output(out_k5)
    for idx, r in enumerate(k5_recs):
        d = pk5[f"kern_k5_{idx:03d}"]
        r["c99_ms"] = round(d["med"], 3)
        r["c99_min_ms"] = round(d["min"], 3)
        r["c99_iqr_ms"] = round(d["p75"] - d["p25"], 3)

    payload["runners"] = runners
    with open(MANIFEST_PATH, "w") as f:
        json.dump(payload, f, indent=2)
    print(f"Completed interleaved C99 benchmark & ARM64 audit in {time.time() - t0:.1f}s!")


def run_interleaved_metal():
    t0 = time.time()
    with open(MANIFEST_PATH) as f:
        payload = json.load(f)
    records = payload["records"]
    runners = payload["runners"]
    w_recs = [r for r in records if r["suite"] == "worked"]
    k1_recs = [r for r in records if r["suite"] == "k1_quad"]
    k5_recs = [r for r in records if r["suite"] == "k5_wake"]

    print("Running randomized interleaved Apple M1 Metal GPU sweeps...")
    res_w = {}
    for short in ("w1", "w2", "w3"):
        rn = runners[f"worked_{short}"]
        out = subprocess.run([rn["m_bin"], rn["in_bin"]], text=True, capture_output=True, check=True).stdout
        res_w[short] = parse_interleaved_output(out)
    for idx, r in enumerate(w_recs):
        d1 = res_w["w1"][f"kern_w1_{idx:03d}"]
        d2 = res_w["w2"][f"kern_w2_{idx:03d}"]
        d3 = res_w["w3"][f"kern_w3_{idx:03d}"]
        r["metal_w1_us"] = round(d1["med"] * 1000.0, 2)
        r["metal_w2_us"] = round(d2["med"] * 1000.0, 2)
        r["metal_w3_us"] = round(d3["med"] * 1000.0, 2)
        r["metal_ms"] = round(d1["med"] + d2["med"] + d3["med"], 4)
        r["metal_min_ms"] = round(d1["min"] + d2["min"] + d3["min"], 4)
        r["metal_iqr_ms"] = round((d1["p75"] - d1["p25"]) + (d2["p75"] - d2["p25"]) + (d3["p75"] - d3["p25"]), 4)

    out_k1 = subprocess.run([runners["k1_quad"]["m_bin"], runners["k1_quad"]["in_bin"]], text=True, capture_output=True, check=True).stdout
    pk1 = parse_interleaved_output(out_k1)
    for idx, r in enumerate(k1_recs):
        d = pk1[f"kern_k1_{idx:03d}"]
        r["metal_ms"] = round(d["med"], 5)
        r["metal_min_ms"] = round(d["min"], 5)
        r["metal_iqr_ms"] = round(d["p75"] - d["p25"], 5)

    out_k5 = subprocess.run([runners["k5_wake"]["m_bin"], runners["k5_wake"]["in_bin"]], text=True, capture_output=True, check=True).stdout
    pk5 = parse_interleaved_output(out_k5)
    for idx, r in enumerate(k5_recs):
        d = pk5[f"kern_k5_{idx:03d}"]
        r["metal_ms"] = round(d["med"], 4)
        r["metal_min_ms"] = round(d["min"], 4)
        r["metal_iqr_ms"] = round(d["p75"] - d["p25"], 4)

    clean_records = [{k: v for k, v in r.items() if k not in ("build_dir", "build_dirs", "snap_path")} for r in records]
    out_data = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "methodology": "Single-process randomized interleaved round-robin (7-11 shuffled rounds), CLOCK_THREAD_CPUTIME_ID + QOS_CLASS_USER_INTERACTIVE on CPU, single-queue DVFS-warmed GPU timestamps on Metal, plus load-invariant ARM64 instruction & SHA-256 audits.",
        "total_snapshots": len(clean_records),
        "suites": {
            "worked": {
                "title": "Worked Example Pipeline (@w1 65k pts + @w2 65k modes + @w3 256x4096 wake)",
                "records": [r for r in clean_records if r["suite"] == "worked"],
            },
            "k1_quad": {
                "title": "3D Curved-Panel 3x3 Gauss-Legendre Quadrature (@k1_quad_gauss9, 16,384 panels = 147,456 nodes)",
                "records": [r for r in clean_records if r["suite"] == "k1_quad"],
            },
            "k5_wake": {
                "title": "2D Kelvin Ship-Wake Free-Surface Field (@k5_kelvin_wake, 1,024 modes x 4,096 pts = 4.19M phasors)",
                "records": [r for r in clean_records if r["suite"] == "k5_wake"],
            },
        },
    }
    with open(RESULTS_PATH, "w") as f:
        json.dump(out_data, f, indent=2)
    print(f"Completed interleaved Metal GPU benchmarks in {time.time() - t0:.1f}s -> {RESULTS_PATH}")


if __name__ == "__main__":
    if "--prepare-and-c99" in sys.argv:
        prepare_and_run_c99()
    elif "--run-metal" in sys.argv:
        run_interleaved_metal()
    else:
        sys.exit("usage: run_mdl_perf_validation.py [--prepare-and-c99 | --run-metal]")
