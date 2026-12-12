#!/usr/bin/env python3
"""
Builds the self-contained GitHub Pages report (`docs/index.html` + `docs/.nojekyll`)
for the Goy / Goya vs. Chine MDL-compressed concatenative hydrodynamics experiments,
embedding real GPU wave-elevation & Kochin spectrum data and syntax-highlighted
source code comparisons from Chine (Swift + MLX/Metal) and Goya (.goya + .metal).
"""
import html
import json
import math
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KOCHIN_DIR = os.path.join(ROOT, "goya_kochin")
AD_DIR = os.path.join(ROOT, "goya_ad")
URANS_DIR = os.path.join(ROOT, "goya_urans")
IF_DIR = os.path.join(ROOT, "goya_interfoam")
MDL_PERF_DIR = os.path.join(ROOT, "goya_mdl_perf")
DOCS_DIR = os.path.join(ROOT, "docs")

# ---------------------------------------------------------------------------
# 1. Load Real Physics Data & Goya Sources
# ---------------------------------------------------------------------------
with open(os.path.join(KOCHIN_DIR, "chine_fixture.json")) as f:
    fx = json.load(f)
with open(os.path.join(KOCHIN_DIR, "bench_k3_1024.json")) as f:
    b3 = json.load(f)
with open(os.path.join(KOCHIN_DIR, "bench_k5_4096.json")) as f:
    b5 = json.load(f)
with open(os.path.join(KOCHIN_DIR, "history.json")) as f:
    kochin_hist = json.load(f)
with open(os.path.join(KOCHIN_DIR, "kochin.goya")) as f:
    kochin_goya_src = f.read().strip()
with open(os.path.join(KOCHIN_DIR, "generated_k3_kochin.metal")) as f:
    k3_metal_lines = f.read().splitlines()
with open(os.path.join(KOCHIN_DIR, "generated_k5_kelvin.metal")) as f:
    k5_metal_lines = f.read().splitlines()

with open(os.path.join(AD_DIR, "opt_results.json")) as f:
    ad_opt = json.load(f)
with open(os.path.join(AD_DIR, "kochin_ad.goya")) as f:
    kochin_ad_src = f.read().strip()
with open(os.path.join(AD_DIR, "generated_ad2_vertex_grad.metal")) as f:
    ad2_metal_lines = f.read().splitlines()

with open(os.path.join(URANS_DIR, "urans_sim_results.json")) as f:
    urans_sim = json.load(f)
with open(os.path.join(URANS_DIR, "urans.goya")) as f:
    urans_goya_src = f.read().strip()
with open(os.path.join(URANS_DIR, "generated_u4_urans.metal")) as f:
    u4_metal_lines = f.read().splitlines()

with open(os.path.join(IF_DIR, "dambreak_results.json")) as f:
    if_dambreak_raw = json.load(f)
with open(os.path.join(IF_DIR, "towing_results.json")) as f:
    if_towing_raw = json.load(f)
with open(os.path.join(IF_DIR, "interfoam.goya")) as f:
    interfoam_goya_src = f.read().strip()
with open(os.path.join(IF_DIR, "generated_interfoam_pipeline.metal")) as f:
    if_metal_lines = f.read().splitlines()

with open(os.path.join(MDL_PERF_DIR, "mdl_perf_results.json")) as f:
    mdl_perf_data = json.load(f)

# Compact slice payloads for instant browser rendering
if_dambreak_viz = {
    "grid": if_dambreak_raw["grid"],
    "martin_moyce": if_dambreak_raw["martin_moyce_experiment"],
    "history": if_dambreak_raw["history"],
    "slices": {
        k: {
            "t_sec": v["t_sec"],
            "alpha": [[round(x, 2) for x in row] for row in v["alpha"]],
            "speed": [[round(x, 2) for x in row] for row in v["speed"]],
            "solid": v["solid"],
        }
        for k, v in if_dambreak_raw["centerline_xz_slices"].items()
    },
}
if_towing_viz = {
    "grid": if_towing_raw["grid"],
    "physics": if_towing_raw["physics"],
    "history": if_towing_raw["history"],
    "free_surface_xy": if_towing_raw["free_surface_xy"],
    "semispan_xz": {
        "nx": if_towing_raw["semispan_xz_slice"]["nx"],
        "nz": if_towing_raw["semispan_xz_slice"]["nz"],
        "z_ref_cell": if_towing_raw["semispan_xz_slice"]["z_ref_cell"],
        "alpha": [[round(x, 2) for x in row] for row in if_towing_raw["semispan_xz_slice"]["alpha"]],
        "speed_ratio": [[round(x, 2) for x in row] for row in if_towing_raw["semispan_xz_slice"]["speed_ratio"]],
        "solid": if_towing_raw["semispan_xz_slice"]["solid"],
    },
}

zeta_4096 = [round(v * 1000.0, 3) for v in b5[0]["tests"][0]["out"]]  # in millimeters!

vel, rho, grav = fx["velocity"], fx["density"], fx["gravity"]
nu = grav / (vel * vel)
pref_rw = rho * (grav ** 2) / (math.pi * (vel ** 4) * math.sqrt(nu))

spec_items = b3[0]["tests"][0]["out"]
# Downsample 1024 modes slightly or keep 256 points for crisp spectrum curve + full integral
spec_sigmas = []
spec_drw = []
for m in range(0, len(spec_items), 2):
    sig, w = fx["sigma_weights"][m]
    bp, bm = spec_items[m]["pair"]
    bt_re = bp["pair"][0] + bm["pair"][0]
    bt_im = bp["pair"][1] + bm["pair"][1]
    lam = math.sqrt((nu + sig * sig) / nu)
    drw = pref_rw * (bt_re * bt_re + bt_im * bt_im) * lam
    spec_sigmas.append(round(sig, 4))
    spec_drw.append(round(drw, 4))


# ---------------------------------------------------------------------------
# 2. Lightweight Deterministic Syntax Highlighters (Swift, Metal C++, Goya)
# ---------------------------------------------------------------------------
GOYA_PRIMS = {
    "dup", "drop", "swap", "dip", "pair", "unpair", "i", "curry",
    "+", "-", "*", "/", "%", "sin", "cos", "exp", "sqrt",
    "=", "<", ">", "select", "not", "and", "or", "branch", "while",
    "map", "zip", "reduce", "rotate", "shift3d", "slice", "at", "length",
    "cons", "uncons", "empty?", "filter", "fold",
}

NUM_RE = re.compile(r"^-?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?f?$", re.IGNORECASE)


def hl_goya(code: str) -> str:
    out_lines = []
    for raw_line in code.splitlines():
        comment = ""
        line = raw_line
        if "#" in raw_line:
            idx = raw_line.index("#")
            line = raw_line[:idx]
            comment = f'<span class="hl-cmt">{html.escape(raw_line[idx:])}</span>'

        # Tokenize keeping whitespace
        parts = re.split(r"(\s+|\[|\]|:|;)", line)
        buf = []
        expect_def_name = False
        for p in parts:
            if not p:
                continue
            if p.isspace():
                buf.append(p)
                continue
            esc = html.escape(p)
            if p == ":":
                buf.append(f'<span class="hl-kw">{esc}</span>')
                expect_def_name = True
            elif p == ";":
                buf.append(f'<span class="hl-kw">{esc}</span>')
                expect_def_name = False
            elif expect_def_name:
                buf.append(f'<span class="hl-def">{esc}</span>')
                expect_def_name = False
            elif p.startswith("@"):
                buf.append(f'<span class="hl-entry">{esc}</span>')
            elif p in ("[", "]"):
                buf.append(f'<span class="hl-brk">{esc}</span>')
            elif p in ("true", "false") or NUM_RE.match(p):
                buf.append(f'<span class="hl-num">{esc}</span>')
            elif p in GOYA_PRIMS:
                buf.append(f'<span class="hl-prim">{esc}</span>')
            else:
                buf.append(f'<span class="hl-word">{esc}</span>')
        out_lines.append("".join(buf) + comment)
    return "\n".join(out_lines)


SWIFT_KW = {
    "public", "private", "internal", "func", "let", "var", "for", "in", "if",
    "else", "while", "continue", "break", "return", "struct", "init", "defer",
    "guard", "import", "lazy", "true", "false", "nil", "self",
}
SWIFT_TYPES = {
    "Double", "Float", "Int", "Int32", "Bool", "Vec3", "Quad", "PanelMesh",
    "MorinoSolution", "MLXArray", "MLXFast", "Device", "DispatchQueue",
    "Foundation", "MetalKernelHolder", "PreparedKochinPanels", "KernelBackend",
    "ADScalar", "Dual3", "DualD", "ADVec3", "ADQuad", "ADPanelMesh",
}

EX5_CHINE_AD = """// Chine: Sources/ChineKernels/KochinAD.swift (951 SLOC + 1,193 SLOC ADPrimitives)
// Hand-duplicated generic forward-mode Dual3 (only 3 derivatives per pass -> 1,024 passes for 3,072 vertices!)
@_specialize(exported: true, where T == Dual3)
public func quadGauss3x3AD<T: ADScalar>(
    _ vertices: [ADQuad<T>], panelIsMoving: [Bool]? = nil
) -> (pts: [[ADVec3<T>]], weights: [[T]]) {
    ...
    for p in 0..<n {
        let q = vertices[p]
        var rawW = [T](repeating: .zero, count: 9)
        var sumW = T.zero
        for g in 0..<9 {
            ptsOut[p][g] = n0Arr[g]*q.p0 + n1Arr[g]*q.p1 + n2Arr[g]*q.p2 + n3Arr[g]*q.p3
            let dXi  = dxi0[g]*q.p0  + dxi1[g]*q.p1  + dxi2[g]*q.p2  + dxi3[g]*q.p3
            let dEta = deta0[g]*q.p0 + deta1[g]*q.p1 + deta2[g]*q.p2 + deta3[g]*q.p3
            let crSq = dXi.cross(dEta).normSq
            let jac  = (crSq.primal > 1e-26) ? (crSq + 1e-32).sqrt() : T(1e-16)
            rawW[g]  = jac * w2d[g]
            sumW     = sumW + rawW[g]
        }
        let invSum = T.one / ((sumW.primal >= 1e-24) ? sumW : T(1e-24))
        for g in 0..<9 { wOut[p][g] = rawW[g] * invSum }
    }
    return (ptsOut, wOut)
}"""

EX5_GOYA_AD = """# Zero hand-written derivatives! `./goya grad` differentiates .goya -> .goya via stack duality:
#   (f g)† = g† f†,  dup† = +,  +† = dup,  drop† = 0,  swap† = swap,  pair† = unpair
# Then `./goya repair` compresses 16,502 -> 2,972 lexemes (5.55x) & rediscovers AD rules:
: mul_fwd_tape     pair dup unpair * swap ;                 # Saves (a, b) on unboxed register tape
: mul_bwd_pair     unpair [ over * ] dip_swap muld ;        # Product rule: dy -> (b*dy, a*dy)
: accum_adj        swapd + paird ;                          # Fan-out adjoint: dup† = +
: select_fwd_tape  [ dupd ] dip select swap ;               # Saves branch mask on register tape
: safe_sqrt_bwd    dup 1e-18 > dup [ swap 1.0 select / ] dip_swap 0.0 select dup drop dup ;
: zip_unzip_bwd    zip dup q_fst map swap q_snd map ;       # Reverse-mode SOAC map unzipper
: cross_det_fwd    q_snd dip snd unpair2 -rot mul_fwd_tape ;
: quad_add_adj     unpair2 pair_v3_add_adj [ pair_v3_add_adj ] dip_pair ;

# Pass 0 (256 GPU threads, 0.008 ms) + Pass 1 (1,024 mode threads, 1.04 ms)
# + Pass 2 (256 panel threads streaming 1,024 modes in registers -> all 3,072 3D vertex partials in 9.05 ms!)
@ad0_prep_panels      [ unpaird pair panel_prep ] curry_map ;
@ad1_mode_adjoints    ... ; # 1,024 wave modes -> R_W + dR_W/d(B+, B-) via auto-synthesized havelock_mode_vjp
@ad2_mesh_vertex_grad ... ; # 256 curved 3D panels -> 3,072 exact 3D vertex partials (10.10 ms total GPU!)"""

EX5_METAL_AD2 = "\n".join(ad2_metal_lines[:68] + ["    // ... streams 1,024 modes in accbuf_168[41] registers + runs panel_prep_vjp -> 12 vertex partials ..."] + ad2_metal_lines[-20:])

EX6_METAL_U4 = "\n".join(u4_metal_lines[:62] + ["    // ... 19 zero-copy shift3d D3Q19 pulls + Hermite RLBM collision + 3D Spalart-Allmaras PDE ..."] + u4_metal_lines[-24:])

# Stage 3 (@if4_prgh_poisson) from generated_interfoam_pipeline.metal (lines 1527..1706)
EX7_METAL_IF = "\n".join(
    if_metal_lines[:28]
    + ["", "// ... Stages 0..2 (@if1_vof_mules_step, @if2_mom_sa_predict, @if3_prgh_rhs_init) ..."]
    + if_metal_lines[1526:1582]
    + ["    // ... 6-face 833:1 variable-density beta_f = 2/(rho_P + rho_N) + Heavy-Ball relaxation ..."]
    + if_metal_lines[1682:1706]
)

METAL_KW = {
    "kernel", "void", "device", "const", "uint", "int", "float", "bool",
    "for", "if", "else", "return", "inline", "using", "namespace", "metal",
}
METAL_FN = {
    "sqrt", "sin", "cos", "exp", "max", "min", "fabs",
    "thread_position_in_grid", "buffer",
}


def hl_c_like(code: str, keywords: set, types_or_fns: set) -> str:
    token_re = re.compile(
        r'(//[^\n]*|#[a-zA-Z_][^\n]*|"(?:\\.|[^"\\])*"|@[a-zA-Z_]\w*|\b[A-Za-z_]\w*\b|-?\d+(?:\.\d+)?(?:e[+-]?\d+)?f?)'
    )
    out = []
    last = 0
    for m in token_re.finditer(code):
        if m.start() > last:
            out.append(html.escape(code[last:m.start()]))
        tok = m.group(0)
        esc = html.escape(tok)
        if tok.startswith("//"):
            out.append(f'<span class="hl-cmt">{esc}</span>')
        elif tok.startswith("#"):
            out.append(f'<span class="hl-kw">{esc}</span>')
        elif tok.startswith('"'):
            out.append(f'<span class="hl-str">{esc}</span>')
        elif tok.startswith("@"):
            out.append(f'<span class="hl-kw">{esc}</span>')
        elif tok in keywords:
            out.append(f'<span class="hl-kw">{esc}</span>')
        elif tok in types_or_fns:
            out.append(f'<span class="hl-prim">{esc}</span>')
        elif NUM_RE.match(tok):
            out.append(f'<span class="hl-num">{esc}</span>')
        else:
            out.append(esc)
        last = m.end()
    if last < len(code):
        out.append(html.escape(code[last:]))
    return "".join(out)


# ---------------------------------------------------------------------------
# 3. Real Code Excerpts From Chine & Goya
# ---------------------------------------------------------------------------

EX0_GOYA_HYDRO = """# Cyclic polygon hydrostatic section via Green's theorem (hydrostatics.goya)
: unit-vec   dup cos swap sin pair ;
: cross      unpair-under unpair swap swap-under * mul-under - ;
: clamp-pt   [ dup snd pos? ] dip swap-under swap select ;
: adj-pairs  dup 0 1 slice swap 1 0 slice ;

: section-hydro
  [ swap unit-vec swap-pair [ unpair [ rot-cw unpair ] dip - pair ] curry map
    dup 1 rotate [ x-intercept 0.0 pair unpair-under
      dup [ clamp-pt ] dip-swap [ clamp-pt ] dip
      pack-keep unzip-pair + add-pair [ unpair cross ] dip
      dup-under scale-head * pair2 ] zip
    zero3 [ vadd3 ] reduce ] keep-top
  swap-unpair [ 0.5 * dup mul-under swap ] dip
  unpair [ 6.0 / ] dip 6.0 / swap-under + pair
  pack-keep drop pos? swap zero3 select ;"""

EX1_CHINE_K1 = """// Chine: Sources/ChineKernels/Kochin.swift (quadGauss3x3, 55 lines)
public func quadGauss3x3(_ vertices: [Quad]) -> (pts: [[Vec3]], weights: [[Double]]) {
    let sqrt35 = Foundation.sqrt(3.0 / 5.0)
    let g1d = [-sqrt35, 0.0, sqrt35], w1d = [5.0 / 9.0, 8.0 / 9.0, 5.0 / 9.0]
    var xis: [Double] = [], etas: [Double] = [], w2d: [Double] = []
    for i in 0..<3 {
        for j in 0..<3 {
            xis.append(g1d[i]); etas.append(g1d[j]); w2d.append(w1d[i] * w1d[j])
        }
    }
    let n = vertices.count
    var ptsOut = Array(repeating: Array(repeating: Vec3.zero, count: 9), count: n)
    var wOut = Array(repeating: [Double](repeating: 0.0, count: 9), count: n)

    for p in 0..<n {
        let q = vertices[p]
        var rawW = [Double](repeating: 0.0, count: 9)
        var sumW = 0.0
        for g in 0..<9 {
            let xi = xis[g], eta = etas[g]
            let n0 = 0.25 * (1.0 - xi) * (1.0 - eta)
            let n1 = 0.25 * (1.0 + xi) * (1.0 - eta)
            let n2 = 0.25 * (1.0 + xi) * (1.0 + eta)
            let n3 = 0.25 * (1.0 - xi) * (1.0 + eta)
            ptsOut[p][g] = n0 * q.p0 + n1 * q.p1 + n2 * q.p2 + n3 * q.p3

            let dXi  = -0.25*(1.0 - eta)*q.p0 + 0.25*(1.0 - eta)*q.p1
                      + 0.25*(1.0 + eta)*q.p2 - 0.25*(1.0 + eta)*q.p3
            let dEta = -0.25*(1.0 - xi)*q.p0  - 0.25*(1.0 + xi)*q.p1
                      + 0.25*(1.0 + xi)*q.p2  + 0.25*(1.0 - xi)*q.p3
            let jac = Foundation.sqrt(dXi.cross(dEta).normSq + 1e-32)
            let rw = jac * w2d[g]
            rawW[g] = rw; sumW += rw
        }
        let invSum = 1.0 / max(sumW, 1e-24)
        for g in 0..<9 { wOut[p][g] = rawW[g] * invSum }
    }
    return (ptsOut, wOut)
}"""

EX1_GOYA_K1 = """# Goya: goya_kochin/kochin.goya (@k1_quad_gauss9 + 3D basis combinators)
: pair_map      unpaird dup swapd i [ i ] dip_pair ;
: pair_with     curry pair_map ;
: v3_add        unpair2 c_add [ + ] dip_pair ;
: v3_scale      unpaird dup swapd c_scale muld pair ;
: v3_fma2       [ unpaird v3_scale v3_add ] pair_with ;
: v3_sum_diff   unpair dup2 v3_add -rot swap -1.0 v3_scale v3_add pair ;
: v3_det_yz     [ snd ] dip snd unpair2 -rot * muld - ;
: v3_cross_step dup2 v3_det_yz -rot [ unpack3 swapd rpair pair ] dip unpack3 swapd rpair pair ;

# 2D Walsh-Hadamard bilinear basis per quad -> 4 paired v3_fma2 ops per Gauss point!
@k1_quad_gauss9
  pair [
    [ [ unpack3 paird unpair rpair pair [ v3_sum_diff ] pair_map
        unpair unpair2 pair paird pair
        [ v3_sum_diff [ 0.25 v3_scale ] pair_map ] pair_map ] dip_swap ] unpair_dip
    [ [ [ unpack3 -rot ] dip dup [ snd ] pair_map -rot swap v3_fma2
        dup snd [ rpair swap v3_fma2 ] dip unpaird
        v3_cross_step v3_cross_step v3_det_yz sum_sq2 swap sq + 1e-30 + sqrt
        rot * pair ] curry_map ] dip
    [ dup 0.0 [ snd + ] reduce 1e-20 max ] dip rpair
    [ unpair2 / [ unpack3d - 0.0 dup2 < -rot select ] dip_pair pack3 ] curry_map
  ] curry_map ;"""

EX2_CHINE_K2 = """// Chine: Sources/ChineKernels/Kochin.swift (hollowTransfer & segmentPhaseTransform)
public func hollowTransfer(kx: Double, hollowLength: Double) -> (amp: Double, phaseShift: Double) {
    let beta = 0.5 * kx * hollowLength
    let amp: Double
    if abs(beta) < 1e-3 {
        let b2 = beta * beta
        amp = 1.0 - 0.1 * b2 + (b2 * b2) / 280.0
    } else {
        amp = 3.0 * (Foundation.sin(beta) - beta * Foundation.cos(beta)) / (beta * beta * beta)
    }
    return (amp, -beta)
}

public func segmentPhaseTransform(
    xa: Double, ya: Double, za: Double, xb: Double, yb: Double, zb: Double,
    kx: Double, ky: Double, kappa: Double, sign: Double
) -> (re: Double, im: Double) {
    let reA = za * kappa, reB = zb * kappa, dRe = reB - reA
    let imA = -(xa * kx + sign * ya * ky), imB = -(xb * kx + sign * yb * ky), dIm = imB - imA
    let mag2 = dRe * dRe + dIm * dIm
    if mag2 < 1e-8 {
        let expMid = Foundation.exp(0.5 * (reA + reB)), imMid = 0.5 * (imA + imB)
        return (expMid * Foundation.cos(imMid), expMid * Foundation.sin(imMid))
    }
    let expA = Foundation.exp(reA), expB = Foundation.exp(reB)
    let numRe = expB * Foundation.cos(imB) - expA * Foundation.cos(imA)
    let numIm = expB * Foundation.sin(imB) - expA * Foundation.sin(imA)
    return ((numRe * dRe + numIm * dIm) / mag2, (numIm * dRe - numRe * dIm) / mag2)
}"""

EX2_GOYA_K2 = """# Goya: goya_kochin/kochin.goya (point-free complex phasors & simultaneous ±sign pair_with)
: cis        dup cos swap sin pair ;
: c_exp      [ exp ] unpair_dip cis swap c_scale ;
: c_mul      dup2 unpair2 * muld - -rot unpair2 -rot * muld + pair ;
: pair_diff  unpair swap [ - ] pair_zip ;

: hollow_transfer
  * 0.5 * dup -1.0 * swap dup sq dup 0.04 < swap
  dup -1.0 15120.0 / * 1.0 280.0 / + over * -0.1 + * 1.0 + swapd
  [ dup dup cis unpair -rot * - 3.0 * swap dup sq * [ over ] dip 1.0 swap select / ]
  dip_swap select rpair ;

: seg_phase
  paird [ unpair2 unpair2 * muld pair muld pair ] pair_with
  1.0 -1.0 pair swap [
    swap [ unpack3d swap [ * + -1.0 * ] dip rpair ] pair_with
    dup pair_diff [ dup unpair c_add 0.5 c_scale c_exp swap [ c_exp ] pair_map pair_diff ] dip
    dup [ unpair -1.0 * pair c_mul ] dip unpair sum_sq2
    dup 0.0001 < dup rot 1.0 swap select swapd [ / ] pair_with swapd select
  ] pair_with ;

@k2_hollow_and_segment  over unpair drop swap hollow_transfer [ seg_phase ] dip_swap pair ;"""

EX3_CHINE_K3 = """// Chine: Sources/ChineKernels/MetalPanelKernels.swift (Hybrid MLX GPU panels + CPU GCD wakes)
lazy var kochinPanelKernel = MLXFast.metalKernel(
    name: "hp_kochin_gl9",
    inputNames: ["sigmaNodes", "panelVecs", "quadData", "iParams", "fParams"],
    outputNames: ["bpReOut", "bpImOut", "bmReOut", "bmImOut"],
    source: \"\"\"
        uint m = thread_position_in_grid.x;
        if ((int)m >= iParams[0]) return;
        float sig = sigmaNodes[m], nu = fParams[0], kappa = nu + sig * sig;
        float kx = sqrt(nu * kappa), ky = sig * sqrt(kappa);
        // ... 75 lines of embedded MSL string for body panels ONLY ...
        bpReOut[m] = accPRe; bpImOut[m] = accPIm; bmReOut[m] = accMRe; bmImOut[m] = accMIm;
    \"\"\"
)

// Host dispatch: allocate 5 MLXArrays -> GPU body panels -> copy 4 arrays to CPU -> GCD wake loop
(bpReF, bpImF, bmReF, bmImF) = Device.withDefaultDevice(.gpu) {
    let outs = holder.kochinPanelKernel(
        [MLXArray(sigF32, [mCount]), MLXArray(panelVecs, [nB, 6]),
         MLXArray(quadData, [nB, 36]), MLXArray(iParams, [2]), MLXArray(fParams, [3])],
        grid: (gridX, 1, 1), threadGroup: (64, 1, 1),
        outputShapes: [[mCount], [mCount], [mCount], [mCount]],
        outputDTypes: [.float32, .float32, .float32, .float32]
    )
    eval(outs)
    return (outs[0].asArray(Float.self), outs[1].asArray(Float.self),
            outs[2].asArray(Float.self), outs[3].asArray(Float.self))
}
// Lifting-foil wake segments fall back to 8-core CPU DispatchQueue.concurrentPerform:
if nw > 0 {
    DispatchQueue.concurrentPerform(iterations: mCount) { m in
        for k in 0..<nw {
            if prep.zMaxW[k] <= zCut { continue }
            let wc = prep.wakeContribution(k: k, kx: kx, ky: ky, kappa: kappa, lam: lam, sTan: sTan)
            pRePtr[m] += wc.dpRe; pImPtr[m] += wc.dpIm; mRePtr[m] += wc.dmRe; mImPtr[m] += wc.dmIm
        }
    }
}"""

EX3_GOYA_K3 = """# Goya: goya_kochin/kochin.goya (BOTH 2,304 GL body nodes & 32 wakes fused in one word)
: cp_add     [ c_add ] pair_zip ;
: sum_cp     [ [ 0.0 dup pair dup pair ] dip ] dip curry reduce ;
: wave_disp  over sq over + swap sqrt rot pair over sqrt c_scale dup2 unpair drop / rot ;

: kochin_mode
  swap [ unpack3 swapd unpair swap ] dip swap wave_disp swapd over unpair swap /
  [ unpaird pack3 ] dip rot pair [ dup ] dip_pair -rot
  unpaird dup unpair drop rot hollow_transfer swapd unpair muld pack3 swapd
  # 1. Stream across 256 curved body panels x 9 Gauss-Legendre points in GPU registers:
  [ unpaird swapd unpair swapd [ unpack3 unpack3 [ paird swapd pair ] dip ] dip
    swap 0.5 > swap 1.0 0.0 pair select paird [ rot dup ] unpair_dip pair swap -rotd
    unpair unpair paird rot swap pair rot unpair rot unpair2 * muld -
    [ pmul_sum_diff ] dip [ rpair ] pair_with
    [ [ unpair -rot unpair2 unpair2 unpaird swapd * dup -45.0 > -rot exp * 0.0 select
        muld [ [ * swap - ] dip ] dip [ dup2 + -rot - pair -1.0 c_scale ] dip
        [ [ cis ] dip c_scale ] pair_with cp_add ] sum_cp ] dip_swap
    [ c_mul ] pair_zip cp_add ] sum_cp
  # 2. Stream across all 32 3D lifting-wake segments in the SAME GPU thread:
  swap dup snd snd [
    [ unpack3d unpair swapd [ * ] pair_zip dup unpair -1.0 swap muld pack3
      [ dup snd snd [ [ over snd snd over snd snd max ] dip_swap ] dip * -45.0 >
        [ seg_phase ] dip ] dip swapd [ c_mul ] pair_zip [ over ] dip cp_add rot select
    ] curry reduce
  ] dip_pair ;

# Entire 1,024-thread GPU spectrum entrypoint = 8 lexemes!
@k3_kochin_spectrum  pack3d swap [ kochin_mode unpair drop ] curry_map ;"""

EX3_METAL_K3 = "\n".join(
    k3_metal_lines[15:35]
    + ["    // ... [hollow_transfer SSA registers v_14 .. v_36] ..."]
    + k3_metal_lines[57:92]
    + ["            // ... [cis(-px-py) & cis(-px+py) accumulated into acc_57..acc_60] ..."]
    + k3_metal_lines[114:120]
    + ["        // ... [complex panel contribution folded into acc_37..acc_40] ..."]
    + k3_metal_lines[135:157]
    + ["        // ... [3D wake segment Fourier-Laplace transform folded into acc_106..acc_109] ..."]
    + k3_metal_lines[268:282]
)

EX4_CHINE_K5 = """// Chine: Sources/ChineKernels/Kochin.swift (computeFreeSurfaceElevation, CPU 8-core GCD)
let pref = -gravity / (Double.pi * velocity * velocity * velocity * sqrtNu)
var zetaOut = [Double](repeating: 0.0, count: nPts)

zetaOut.withUnsafeMutableBufferPointer { zBuf in
    let zPtr = zBuf.baseAddress!
    DispatchQueue.concurrentPerform(iterations: nPts) { idx in
        let x = xPts[idx], y = yPts[idx]
        let env = 0.5 * (1.0 + Foundation.tanh((x - xSrcMean) / 0.5))
        var sum = 0.0
        for m in 0..<mCount {
            let px = x * kxs[m], py = y * kys[m]
            let pPlus = px + py, pMinus = px - py
            let tPlus  = -(bpRe[m] * Foundation.sin(pPlus)  + bpIm[m] * Foundation.cos(pPlus))
            let tMinus = -(bmRe[m] * Foundation.sin(pMinus) + bmIm[m] * Foundation.cos(pMinus))
            sum += 0.5 * (tPlus + tMinus) * lams[m] * weights[m]
        }
        zPtr[idx] = env * pref * sum
    }
}"""

EX4_GOYA_K5 = """# Goya: goya_kochin/kochin.goya (@k5_kelvin_wake: hoisted on C99, zero-spill pull-array on Metal)
: pmul_sum_diff  [ * ] pair_zip unpair dup2 + -rot - pair ;
: sym_fold       over unpair c_add dup pair rot select ;

@k5_kelvin_wake
  [ [ unpair over sq / dup sqrt rot 3.14159265 * / 0.5 * swap ] unpair_dip
    unpack3 swap -rotd pack3d rot pair
    [ [ [ rot swap sym_fold swap unpair swap ] unpair_dip
        [ wave_disp ] unpair_dip / sq sq -1.0 * exp * rot *
        swap [ [ c_scale ] pair_with ] dip_pair ] curry zip ] dip ] dip
  paird swap [
    [ swap ] unpair_dip
    [ over unpair drop - 4.0 * 40.0 dup2 < -rot select -40.0 max exp 1.0 + 1.0 swap / ] unpair_dip *
    [ 0.0 swap [ unpaird pmul_sum_diff [ cis ] pair_map [ c_mul snd ] pair_zip unpair + + ] curry reduce ] dip *
  ] curry_map ;"""

EX4_METAL_K5 = "\n".join(k5_metal_lines[15:62] + ["        // ... [super-Gaussian filter & complex phasor dot product in registers] ..."] + k5_metal_lines[85:103])


def hl_cli(text: str) -> str:
    """Syntax-highlights ./goya deterministic CLI sessions cleanly."""
    out = []
    for raw in text.splitlines():
        esc = html.escape(raw)
        if raw.startswith("$ "):
            out.append(f'<span class="hl-entry">{esc}</span>')
        elif raw.startswith("#"):
            out.append(f'<span class="hl-cmt">{esc}</span>')
        elif "PASS" in raw or raw.startswith("Extracted ") or raw.startswith("Pruned ") or raw.startswith("Compiled "):
            out.append(f'<span class="hl-def">{esc}</span>')
        elif "UNPROFITABLE" in raw or raw.startswith("NOTE:"):
            out.append(f'<span class="hl-brk">{esc}</span>')
        elif "Re-Pair floor:" in raw or "Summary:" in raw or "TOTAL CORPUS:" in raw:
            out.append(f'<span class="hl-prim">{esc}</span>')
        else:
            out.append(esc)
    return "\n".join(out)


WORKED_S1_GOYA = """# Stage 1: Naive independent primitive solutions (188 lexemes, 0 dict words)

# M1: Recomputes cos/sin inside per-vertex map; hand-wires 2D rotation terms
@w1_heel_pts
  [ dup cos swap sin pair
    [ dup ] dip swap [ dup ] dip swap
    [ unpair ] dip unpair [ swap ] dip * [ * ] dip -
    [ [ unpair ] dip unpair swap [ swap ] dip * [ * ] dip + ] dip
    swap pair ] curry map ;

# M2: Reversed (sin, cos) pair + two separate scalar map+reduce passes for Re & Im
@w2_wave_energy
  [ dup sin swap cos pair
    [ dup ] dip swap [ dup ] dip swap
    [ unpair ] dip unpair swap [ swap ] dip * [ * ] dip -
    [ [ unpair ] dip unpair [ swap ] dip * [ * ] dip + ] dip
    swap pair ] zip
  dup [ unpair drop ] map 0.0 [ + ] reduce dup *
  swap [ unpair swap drop ] map 0.0 [ + ] reduce dup * + ;

# M3: Inline real-only phase projection a*cos(kx*x + ky*y) - b*sin(kx*x + ky*y)
@w3_wake_field
  swap [ swap [ 0.0 ] dip
    [ [ unpair ] dip [ unpair ] dip unpair [ swap ] dip * [ * ] dip +
      [ unpair ] dip dup cos [ sin * ] dip swap [ * ] dip - +
    ] curry reduce ] curry map ;"""

WORKED_S1_CLI = """$ ./goya check -corpus naive_raw.goya -problems problems.json -all
  PASS  @w1_heel_pts              2/2 tests  (55 lexemes) [vm]
  PASS  @w2_wave_energy           2/2 tests  (82 lexemes) [vm]
  PASS  @w3_wake_field            1/1 tests  (51 lexemes) [vm]

Summary: 3/3 passed | Dict: 0 lexemes (0 words) | TOTAL: 188 lexemes

$ ./goya suggest -corpus naive_raw.goya -limit 5
Current total: 188 lexemes (Dict: 0, Entrypoints: 188)

  ID   KIND  OCCS  COST NET_SAVE  DEFINITION
  #1   span     5    12      +28  [ swap ] dip * [ * ] dip
  #2   span     5    11      +24  [ swap ] dip * [ * ]
  #3   span     3    17      +22  [ unpair ] dip unpair [ swap ] dip * [ * ] dip
  #4   span     3    16      +20  [ unpair ] dip unpair [ swap ] dip * [ * ]
  #5   span     7     7      +14  [ unpair ] dip

Incremental Re-Pair floor:     135 lexemes (-53)
From-Primitives Re-Pair floor: 135 lexemes (-53)
# ^ Blind syntax compression stalls at 135 lexemes because @w1, @w2, @w3
#   disagree on (cos,sin) vs (sin,cos), 2-pass vs tuple reduce, & inline Re()."""

WORKED_S2_GOYA = """# Stage 2: Agent-driven algebraic alignment (still 0 dict words = 233 primitives!)
# Agent recognizes SO(2) hull rotation == U(1) complex phasor multiplication:
#   1. Hoists cis(phi) = (cos, sin) out of @w1's vertex loop (faster + cleaner!)
#   2. Unifies @w2 onto (cos, sin) + single-pass complex tuple reduction
#   3. Expresses @w3 via the exact same dot-product + cis + c_mul pipeline

@w1_heel_pts
  dup cos swap sin pair
  [ [ dup ] dip swap [ dup ] dip swap
    [ unpair ] dip unpair [ swap ] dip * [ * ] dip -
    [ [ unpair ] dip unpair swap [ swap ] dip * [ * ] dip + ] dip
    swap pair ] curry map ;

@w2_wave_energy
  [ dup cos swap sin pair
    [ dup ] dip swap [ dup ] dip swap
    [ unpair ] dip unpair [ swap ] dip * [ * ] dip -
    [ [ unpair ] dip unpair swap [ swap ] dip * [ * ] dip + ] dip
    swap pair ] zip
  0.0 dup pair [ [ unpair ] dip unpair [ swap ] dip + [ + ] dip pair ] reduce
  dup [ unpair ] dip unpair [ swap ] dip * [ * ] dip + ;

@w3_wake_field
  swap [ swap [ 0.0 ] dip
    [ [ unpair ] dip [ unpair ] dip unpair [ swap ] dip * [ * ] dip +
      dup cos swap sin pair
      [ dup ] dip swap [ dup ] dip swap
      [ unpair ] dip unpair [ swap ] dip * [ * ] dip -
      [ [ unpair ] dip unpair swap [ swap ] dip * [ * ] dip + ] dip
      swap pair unpair drop + ] curry reduce ] curry map ;"""

WORKED_S2_CLI = """$ ./goya check -corpus unified_raw.goya -problems problems.json -all
  PASS  @w1_heel_pts              2/2 tests  (55 lexemes) [vm]
  PASS  @w2_wave_energy           2/2 tests  (91 lexemes) [vm]
  PASS  @w3_wake_field            1/1 tests  (87 lexemes) [vm]

Summary: 3/3 passed | Dict: 0 lexemes | TOTAL: 233 lexemes (expanded: 233)

$ ./goya suggest -corpus unified_raw.goya -limit 4
Current total: 233 lexemes (Dict: 0, Entrypoints: 233)

  ID   KIND  OCCS  COST NET_SAVE  DEFINITION                          SITES
  #1   span     3    49      +86  [ dup ] dip swap ... swap pair      [@w1, @w2, @w3]
  #2   span     3    48      +84  [ dup ] dip swap ... dip swap       [@w1, @w2, @w3]
  #3   span     3     8       +4  dup cos swap sin pair               [@w1, @w2, @w3]

Incremental Re-Pair floor:     112 lexemes (-121)
From-Primitives Re-Pair floor: 112 lexemes (-121)
# ^ Even though raw primitives expanded (188 -> 233), aligning the algebra
#   immediately unlocked a +86 NetSaved complex-multiply span across all 3 tasks!"""

WORKED_S3_GOYA = """# Stage 3: Final compressed corpus after semantic extraction + ./goya prune
# 4 domain words (54 lexemes) + 3 entrypoints (52 lexemes) = 106 total lexemes!

# === Dictionary ===
: unpair2  [ unpair ] dip unpair [ swap ] dip ;
: pmul2    unpair2 * [ * ] dip ;
: cis      dup cos swap sin pair ;
: c_mul    [ dup ] dip swap [ dup ] dip swap pmul2 -
           [ unpair swap pair pmul2 + ] dip swap pair ;

# === Solutions ===
@w1_heel_pts
  cis [ c_mul ] curry map ;

@w2_wave_energy
  [ cis c_mul ] zip
  0.0 dup pair [ unpair2 + [ + ] dip pair ] reduce
  dup pmul2 + ;

@w3_wake_field
  swap [ swap [ 0.0 ] dip
    [ [ unpair ] dip pmul2 + cis c_mul unpair drop + ] curry reduce
  ] curry map ;"""

WORKED_S3_CLI = """$ ./goya extract -corpus corpus.goya -problems problems.json -id 1 -name c_mul
Extracted "c_mul": 233 -> 147 lexemes (-86)
# Agent also extracts unpaird, unpair2, pmul, dot2, cis & expresses Im(c_mul) via dot2:
$ ./goya prune -corpus corpus.goya -problems problems.json
Pruned 2 words (unpaird, pmul): 110 -> 109 lexemes (-1)
# Extracting candidate #1 (`unpair2 * [ * ] dip` as `pmul2`) + `goya prune` reaches 106:

$ ./goya stats -corpus corpus.goya
=== Goya Lexeme Ledger ===
  Dictionary:            54 lexemes  (4 words)
  Entrypoints:           52 lexemes  (3 problems)
  TOTAL CORPUS:         106 lexemes  (-43.6% vs naive 188; -21.5% vs blind Re-Pair 135)
  Expanded Primitives:  239 lexemes  (44.4% of expanded, -133 net)

=== Dictionary Words ===
  WORD         COST  USES NET_SAVE  BODY
  unpair2        12     2       +4  [ unpair ] dip unpair [ swap ] dip
  pmul2           9     4      +11  unpair2 * [ * ] dip
  cis             8     3       +4  dup cos swap sin pair
  c_mul          25     3      +38  [ dup ] dip swap ... swap pair"""

WORKED_S4_METAL_W1 = """// Generated by: ./goya compile -corpus corpus.goya -entry w1_heel_pts
// Notice: ALL `pair`, `unpair`, `dip`, `curry`, `unpair2`, `pmul2`, `cis`, `c_mul`
// vanished on the compile-time SymVal stack -> 9 flat SSA float/int registers!
kernel void goya_kernel(
    device const float* in_buf [[buffer(0)]],
    device float* out_buf [[buffer(1)]],
    uint gid [[thread_position_in_grid]]
) {
    if (gid >= 4u) return;
    const float v_1 = cos(in_buf[8]);
    const float v_2 = sin(in_buf[8]);
    const int   v_3 = (0 + (((int)gid)) * 2);
    const float v_4 = (in_buf[(v_3 + 1)] * v_2);
    const float v_5 = (in_buf[v_3] * v_1);
    const float v_6 = (v_5 - v_4);
    const float v_7 = (in_buf[(v_3 + 1)] * v_1);
    const float v_8 = (in_buf[v_3] * v_2);
    const float v_9 = (v_8 + v_7);
    out_buf[(((int)gid) * 2)]     = v_6;
    out_buf[((((int)gid) * 2) + 1)] = v_9;
}"""

WORKED_S4_METAL_W3 = """// Generated by: ./goya compile -corpus corpus.goya -entry w3_wake_field
// Outer `curry map` -> Metal GPU grid (`gid`); inner `curry reduce` -> zero-spill
// register loop (`acc_2`), dead-code-eliminating even the unused Im(c_mul) store!
kernel void goya_kernel(
    device const float* in_buf [[buffer(0)]],
    device float* out_buf [[buffer(1)]],
    uint gid [[thread_position_in_grid]]
) {
    if (gid >= 4u) return;
    const int v_1 = (12 + (((int)gid)) * 2);
    float acc_2 = 0.0f;
    for (int ri_3 = 0; ri_3 < 3; ri_3++) {
        const int   v_4  = (0 + (ri_3) * 4);
        const float v_5  = (in_buf[((v_4 + 2) + 1)] * in_buf[(v_1 + 1)]);
        const float v_6  = (in_buf[(v_4 + 2)] * in_buf[v_1]);
        const float v_7  = (v_6 + v_5);
        const float v_8  = cos(v_7);
        const float v_9  = sin(v_7);
        const float v_10 = (in_buf[(v_4 + 1)] * v_9);
        const float v_11 = (in_buf[v_4] * v_8);
        const float v_12 = (v_11 - v_10);
        acc_2 = (acc_2 + v_12);
    }
    out_buf[(((int)gid) * 1)] = acc_2;
}"""

SVG_MDL_SPEED = """<svg class="diagram-svg" viewBox="0 0 1120 432" role="img" aria-label="Five causal pathways from MDL compression to runtime hardware performance">
  <defs>
    <linearGradient id="mdlLeftGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0f172a"/>
      <stop offset="100%" stop-color="#0c4a6e"/>
    </linearGradient>
    <marker id="arrBlue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 9 5 L 0 9 z" fill="#0284c7"/>
    </marker>
    <marker id="arrEmerald" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 9 5 L 0 9 z" fill="#059669"/>
    </marker>
  </defs>

  <!-- Column Headers -->
  <text x="135" y="20" text-anchor="middle" font-size="11" font-weight="700" fill="#475569" letter-spacing="0.06em">INFORMATION-THEORETIC OBJECTIVE</text>
  <text x="514" y="20" text-anchor="middle" font-size="11" font-weight="700" fill="#0369a1" letter-spacing="0.06em">STRUCTURAL TRANSFORMATION IN .GOYA AST</text>
  <text x="938" y="20" text-anchor="middle" font-size="11" font-weight="700" fill="#047857" letter-spacing="0.06em">COMPILED HARDWARE CONSEQUENCE</text>

  <!-- Left Objective Box -->
  <rect x="18" y="52" width="234" height="340" rx="14" fill="url(#mdlLeftGrad)" stroke="#0284c7" stroke-width="1.5"/>
  <text x="135" y="86" text-anchor="middle" font-size="12" font-weight="700" fill="#38bdf8" letter-spacing="0.06em">STRICT MDL PRESSURE</text>
  <text x="135" y="114" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="13" font-weight="700" fill="#f8fafc">min L(Dict) + L(Prog|Dict)</text>
  <line x1="38" y1="132" x2="232" y2="132" stroke="#1e3a5f" stroke-width="1"/>

  <text x="36" y="160" font-size="12" fill="#e2e8f0" font-weight="600">&bull; 1 word ref = 1 lexeme</text>
  <text x="48" y="178" font-size="11" fill="#94a3b8">(zero identifier-length tax)</text>
  <text x="36" y="208" font-size="12" fill="#e2e8f0" font-weight="600">&bull; Def cost = len(body) + 3</text>
  <text x="48" y="226" font-family="JetBrains Mono, monospace" font-size="10.5" fill="#7dd3fc">NetSaved = u(k-1)-(k+3) &ge; 1</text>
  <text x="36" y="256" font-size="12" fill="#e2e8f0" font-weight="600">&bull; Pure acyclic DAG macros</text>
  <text x="48" y="274" font-size="11" fill="#94a3b8">(no named self-recursion)</text>
  <text x="36" y="304" font-size="12" fill="#e2e8f0" font-weight="600">&bull; 34 parallel primitives</text>
  <text x="48" y="322" font-size="11" fill="#94a3b8">pair/unpair + map/zip/reduce</text>
  <rect x="32" y="344" width="206" height="30" rx="7" fill="rgba(52,211,153,0.14)" stroke="rgba(52,211,153,0.4)"/>
  <text x="135" y="363" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10.2" font-weight="700" fill="#6ee7b7">Shortest AST = Clean Algebra</text>

  <!-- Bezier fan-out curves from Left Box to 5 Center Boxes -->
  <path d="M 252 175 C 282 175, 276 66, 304 66" fill="none" stroke="#0284c7" stroke-width="1.8" marker-end="url(#arrBlue)"/>
  <path d="M 252 198 C 280 198, 280 144, 304 144" fill="none" stroke="#0284c7" stroke-width="1.8" marker-end="url(#arrBlue)"/>
  <path d="M 252 222 L 304 222" fill="none" stroke="#0284c7" stroke-width="1.8" marker-end="url(#arrBlue)"/>
  <path d="M 252 246 C 280 246, 280 300, 304 300" fill="none" stroke="#0284c7" stroke-width="1.8" marker-end="url(#arrBlue)"/>
  <path d="M 252 269 C 282 269, 276 378, 304 378" fill="none" stroke="#0284c7" stroke-width="1.8" marker-end="url(#arrBlue)"/>

  <!-- Row 1: Algebraic Reformulation -->
  <rect x="310" y="34" width="408" height="64" rx="10" fill="#f0f9ff" stroke="#7dd3fc" stroke-width="1.4"/>
  <text x="326" y="57" font-size="12.5" font-weight="700" fill="#0c4a6e">1. Algebraic Basis Sharing (Work Hoisting)</text>
  <text x="326" y="77" font-size="11" fill="#334155">2D Walsh&ndash;Hadamard basis (<tspan font-family="JetBrains Mono, monospace">v3_sum_diff</tspan>) replaces 4-corner blends</text>
  <line x1="718" y1="66" x2="766" y2="66" stroke="#059669" stroke-width="1.8" marker-end="url(#arrEmerald)"/>
  <rect x="774" y="34" width="328" height="64" rx="10" fill="#ecfdf5" stroke="#6ee7b7" stroke-width="1.4"/>
  <text x="790" y="57" font-size="12.5" font-weight="700" fill="#065f46">11.7&times; Faster Single-Core C99</text>
  <text x="790" y="77" font-size="11" fill="#047857">7.9 &mu;s vs. 92.7 &mu;s Swift (4 register FMAs/node)</text>

  <!-- Row 2: Zero-Cost Symbolic Tuples -->
  <rect x="310" y="112" width="408" height="64" rx="10" fill="#f0f9ff" stroke="#7dd3fc" stroke-width="1.4"/>
  <text x="326" y="135" font-size="12.5" font-weight="700" fill="#0c4a6e">2. Compile-Time Symbolic Tuple Factoring</text>
  <text x="326" y="155" font-size="11" fill="#334155"><tspan font-family="JetBrains Mono, monospace">pair/unpair/dip/curry</tspan> run purely on compile-time <tspan font-family="JetBrains Mono, monospace">SymVal</tspan></text>
  <line x1="718" y1="144" x2="766" y2="144" stroke="#059669" stroke-width="1.8" marker-end="url(#arrEmerald)"/>
  <rect x="774" y="112" width="328" height="64" rx="10" fill="#ecfdf5" stroke="#6ee7b7" stroke-width="1.4"/>
  <text x="790" y="135" font-size="12.5" font-weight="700" fill="#065f46">0 Heap Allocs &middot; 72,000&times; Boxed VM</text>
  <text x="790" y="155" font-size="11" fill="#047857">SROA unboxes nested tuples to flat SSA floats</text>

  <!-- Row 3: Whole-Kernel Fusion -->
  <rect x="310" y="190" width="408" height="64" rx="10" fill="#f0f9ff" stroke="#7dd3fc" stroke-width="1.4"/>
  <text x="326" y="213" font-size="12.5" font-weight="700" fill="#0c4a6e">3. Cross-Kernel Physics Unification</text>
  <text x="326" y="233" font-size="11" fill="#334155">Shared <tspan font-family="JetBrains Mono, monospace">kochin_mode</tspan> (+206 saved) shrinks <tspan font-family="JetBrains Mono, monospace">@k3</tspan> to 8 lexemes</text>
  <line x1="718" y1="222" x2="766" y2="222" stroke="#059669" stroke-width="1.8" marker-end="url(#arrEmerald)"/>
  <rect x="774" y="190" width="328" height="64" rx="10" fill="#ecfdf5" stroke="#6ee7b7" stroke-width="1.4"/>
  <text x="790" y="213" font-size="12.5" font-weight="700" fill="#065f46">3.08&times; Faster Fused Metal Kernel</text>
  <text x="790" y="233" font-size="11" fill="#047857">1.18 ms GPU (eliminates GPU&harr;CPU wake split)</text>

  <!-- Row 4: Pull-Array Streaming -->
  <rect x="310" y="268" width="408" height="64" rx="10" fill="#f0f9ff" stroke="#7dd3fc" stroke-width="1.4"/>
  <text x="326" y="291" font-size="12.5" font-weight="700" fill="#0c4a6e">4. Point-Free Parallel SOAC Pipelines</text>
  <text x="326" y="311" font-size="11" fill="#334155"><tspan font-family="JetBrains Mono, monospace">map / zip / reduce / shift3d</tspan> beat verbose index loops</text>
  <line x1="718" y1="300" x2="766" y2="300" stroke="#059669" stroke-width="1.8" marker-end="url(#arrEmerald)"/>
  <rect x="774" y="268" width="328" height="64" rx="10" fill="#ecfdf5" stroke="#6ee7b7" stroke-width="1.4"/>
  <text x="790" y="291" font-size="12.5" font-weight="700" fill="#065f46">25.2&times; Wake &middot; 321.7 MLUPS URANS</text>
  <text x="790" y="311" font-size="11" fill="#047857">Lazy pull-arrays = 0 B local array spills on GPU</text>

  <!-- Row 5: Adjoint Rediscovery -->
  <rect x="310" y="346" width="408" height="64" rx="10" fill="#f0f9ff" stroke="#7dd3fc" stroke-width="1.4"/>
  <text x="326" y="369" font-size="12.5" font-weight="700" fill="#0c4a6e">5. Primal + Adjoint Graph Deduplication</text>
  <text x="326" y="389" font-size="11" fill="#334155"><tspan font-family="JetBrains Mono, monospace">goya grad + repair</tspan> shrinks 16,502 &rarr; 2,972 lexemes (5.55&times;)</text>
  <line x1="718" y1="378" x2="766" y2="378" stroke="#059669" stroke-width="1.8" marker-end="url(#arrEmerald)"/>
  <rect x="774" y="346" width="328" height="64" rx="10" fill="#ecfdf5" stroke="#6ee7b7" stroke-width="1.4"/>
  <text x="790" y="369" font-size="12.5" font-weight="700" fill="#065f46">763&times;&ndash;1,512&times; 3D Mesh Gradients</text>
  <text x="790" y="389" font-size="11" fill="#047857">10.10 ms for 3,072 partials &middot; tight GPU I-cache</text>
</svg>"""

SVG_AGENT_LOOP = """<svg class="diagram-svg" viewBox="0 0 1080 468" role="img" aria-label="Nested dual-loop Goya workflow: inner syntactic fixed-point loop inside outer post-fixed-point algebraic re-alignment loop">
  <defs>
    <marker id="arrWorkflow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 9 5 L 0 9 z" fill="#475569"/>
    </marker>
    <marker id="arrLoop" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 9 5 L 0 9 z" fill="#0284c7"/>
    </marker>
    <marker id="arrOuter" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 9 5 L 0 9 z" fill="#7c3aed"/>
    </marker>
    <marker id="arrDone" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 9 5 L 0 9 z" fill="#059669"/>
    </marker>
  </defs>

  <!-- Legend -->
  <rect x="20" y="10" width="16" height="16" rx="4" fill="#f5f3ff" stroke="#7c3aed" stroke-width="1.6"/>
  <text x="42" y="22" font-size="11.3" font-weight="700" fill="#5b21b6">Agent-Driven (SOAC Design, Naming &amp; Post-Fixed-Point Re-Alignment)</text>

  <rect x="556" y="10" width="16" height="16" rx="4" fill="#ecfeff" stroke="#0284c7" stroke-width="1.6"/>
  <text x="578" y="22" font-size="11.3" font-weight="700" fill="#0369a1">Deterministic Engine (./goya Verifier, AST Miner, Refactor, AD &amp; GPU)</text>

  <!-- Top Swimlane: Agent-Driven (with upper feedback channel y=46..84) -->
  <rect x="16" y="38" width="1048" height="172" rx="12" fill="#faf5ff" stroke="#ddd6fe" stroke-width="1.2"/>
  <text x="32" y="58" font-size="10.3" font-weight="700" fill="#6d28d9" letter-spacing="0.06em">AGENT-DRIVEN SEMANTIC LAYER</text>

  <!-- Step 2 (Agent: Initial SOAC Solution) -->
  <rect x="112" y="92" width="222" height="100" rx="10" fill="#ffffff" stroke="#8b5cf6" stroke-width="1.8"/>
  <rect x="124" y="102" width="84" height="19" rx="9" fill="#ede9fe"/>
  <text x="166" y="115" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10" font-weight="700" fill="#6d28d9">2 &middot; AGENT</text>
  <text x="124" y="137" font-size="12.2" font-weight="700" fill="#1e1b4b">Initial SOAC Synthesis</text>
  <text x="124" y="156" font-size="10.9" fill="#475569">Draft <tspan font-family="JetBrains Mono, monospace">@k</tspan> with <tspan font-family="JetBrains Mono, monospace">pair/unpair</tspan></text>
  <text x="124" y="172" font-size="10.9" fill="#475569">&amp; <tspan font-family="JetBrains Mono, monospace">map/zip/reduce/select</tspan></text>

  <!-- Step 5a (Agent: Concept Selection & Naming inside Inner Loop) -->
  <rect x="412" y="92" width="236" height="100" rx="10" fill="#ffffff" stroke="#8b5cf6" stroke-width="1.8"/>
  <rect x="424" y="102" width="128" height="19" rx="9" fill="#ede9fe"/>
  <text x="488" y="115" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="9.8" font-weight="700" fill="#6d28d9">5a &middot; INNER LOOP</text>
  <text x="424" y="137" font-size="12.2" font-weight="700" fill="#1e1b4b">Concept Choice &amp; Naming</text>
  <text x="424" y="156" font-size="10.9" fill="#475569">Pick domain abstraction over noise;</text>
  <text x="424" y="172" font-size="10.9" fill="#475569">coin semantic name (0 lexeme tax)</text>

  <!-- Step 6 (Agent: Post-Fixed-Point Algebraic Re-Alignment — OUTER LOOP!) -->
  <rect x="716" y="92" width="330" height="100" rx="10" fill="#f5f3ff" stroke="#7c3aed" stroke-width="2.2"/>
  <rect x="728" y="102" width="214" height="19" rx="9" fill="#ddd6fe"/>
  <text x="835" y="115" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="9.8" font-weight="700" fill="#5b21b6">6 &middot; OUTER LOOP (AT FIXED POINT)</text>
  <text x="728" y="137" font-size="12.4" font-weight="700" fill="#2e1065">Algebraic Re-Alignment &amp; Unfreezing</text>
  <text x="728" y="156" font-size="10.8" fill="#4c1d95">Inspect compact <tspan font-family="JetBrains Mono, monospace">stats</tspan>; <tspan font-family="JetBrains Mono, monospace">inline</tspan> blocking words &amp;</text>
  <text x="728" y="172" font-size="10.8" fill="#4c1d95">rewrite <tspan font-family="JetBrains Mono, monospace">@1..@k</tspan> algebra so near-misses unify</text>

  <!-- Bottom Swimlane: Deterministic Toolchain -->
  <rect x="16" y="246" width="1048" height="206" rx="12" fill="#f0f9ff" stroke="#bae6fd" stroke-width="1.2"/>
  <text x="32" y="266" font-size="10.3" font-weight="700" fill="#0369a1" letter-spacing="0.06em">DETERMINISTIC ./GOYA TOOLCHAIN &amp; HARNESS LAYER</text>

  <!-- Step 1 (Det) -->
  <rect x="28" y="280" width="144" height="114" rx="10" fill="#ffffff" stroke="#0284c7" stroke-width="1.8"/>
  <rect x="38" y="290" width="108" height="19" rx="9" fill="#e0f2fe"/>
  <text x="92" y="303" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="9.6" font-weight="700" fill="#0369a1">1 &middot; HARNESS</text>
  <text x="38" y="325" font-size="12" font-weight="700" fill="#0f172a">Blinded Reveal</text>
  <text x="38" y="342" font-family="JetBrains Mono, monospace" font-size="10.2" fill="#0369a1">step_harness.py</text>
  <text x="38" y="359" font-size="10.6" fill="#475569">Exposes <tspan font-family="JetBrains Mono, monospace">@k</tspan> tests;</text>
  <text x="38" y="374" font-size="10.6" fill="#475569">hides <tspan font-family="JetBrains Mono, monospace">@k+1..N</tspan></text>

  <!-- Step 3 (Det) -->
  <rect x="198" y="280" width="186" height="114" rx="10" fill="#ffffff" stroke="#0284c7" stroke-width="1.8"/>
  <rect x="208" y="290" width="116" height="19" rx="9" fill="#e0f2fe"/>
  <text x="266" y="303" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="9.6" font-weight="700" fill="#0369a1">3 &middot; VERIFIER</text>
  <text x="208" y="325" font-size="12" font-weight="700" fill="#0f172a">DAG &amp; Test Gate</text>
  <text x="208" y="342" font-family="JetBrains Mono, monospace" font-size="10.2" fill="#0369a1">./goya check -all</text>
  <text x="208" y="359" font-size="10.6" fill="#475569">Acyclic sort, Metal</text>
  <text x="208" y="374" font-size="10.6" fill="#475569">shapes &amp; 1e-5 parity</text>

  <!-- Step 4 (Det) -->
  <rect x="410" y="280" width="194" height="114" rx="10" fill="#ffffff" stroke="#0284c7" stroke-width="1.8"/>
  <rect x="420" y="290" width="122" height="19" rx="9" fill="#e0f2fe"/>
  <text x="481" y="303" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="9.6" font-weight="700" fill="#0369a1">4 &middot; AST MINER</text>
  <text x="420" y="325" font-size="12" font-weight="700" fill="#0f172a">Pattern &amp; Floor Miner</text>
  <text x="420" y="342" font-family="JetBrains Mono, monospace" font-size="10.2" fill="#0369a1">./goya suggest/stats</text>
  <text x="420" y="359" font-size="10.6" fill="#475569">Mines <tspan font-family="JetBrains Mono, monospace">span + hole1/2</tspan></text>
  <text x="420" y="374" font-size="10.6" fill="#475569">&amp; Re-Pair floors</text>

  <!-- Step 5b (Det) -->
  <rect x="628" y="280" width="166" height="114" rx="10" fill="#ffffff" stroke="#0284c7" stroke-width="1.8"/>
  <rect x="638" y="290" width="124" height="19" rx="9" fill="#e0f2fe"/>
  <text x="700" y="303" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="9.6" font-weight="700" fill="#0369a1">5b &middot; REFACTOR</text>
  <text x="638" y="325" font-size="12" font-weight="700" fill="#0f172a">Safe AST Rewrite</text>
  <text x="638" y="342" font-family="JetBrains Mono, monospace" font-size="10.2" fill="#0369a1">extract / prune</text>
  <text x="638" y="359" font-size="10.6" fill="#475569">Test-gated rewrite;</text>
  <text x="638" y="374" font-size="10.6" fill="#475569">drops NetSaved &le; 0</text>

  <!-- Syntactic Fixed-Point Wall Gate -->
  <rect x="816" y="292" width="108" height="90" rx="10" fill="#fffbeb" stroke="#d97706" stroke-width="1.9"/>
  <text x="870" y="315" text-anchor="middle" font-size="10.2" font-weight="700" fill="#b45309">FIXED POINT</text>
  <text x="870" y="335" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10.6" font-weight="700" fill="#92400e">NetSaved &lt; 1</text>
  <text x="870" y="354" text-anchor="middle" font-size="10.2" fill="#78350f">Re-alignable</text>
  <text x="870" y="368" text-anchor="middle" font-size="10.2" fill="#78350f">or converged?</text>

  <!-- Step 7 (Det) -->
  <rect x="946" y="280" width="104" height="114" rx="10" fill="#ecfdf5" stroke="#059669" stroke-width="1.8"/>
  <rect x="954" y="290" width="88" height="19" rx="9" fill="#d1fae5"/>
  <text x="998" y="303" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="9.4" font-weight="700" fill="#065f46">7 &middot; CODEGEN</text>
  <text x="954" y="325" font-size="11.6" font-weight="700" fill="#064e3b">AD &amp; GPU</text>
  <text x="954" y="342" font-family="JetBrains Mono, monospace" font-size="9.8" fill="#047857">grad/compile</text>
  <text x="954" y="359" font-size="10.2" fill="#065f46">Auto-VJP &rarr;</text>
  <text x="954" y="374" font-size="10.2" fill="#065f46">C99 &amp; .metal</text>

  <!-- 1 -> 2 -> 3 -> 4 -->
  <path d="M 100 280 C 100 225, 175 225, 175 196" fill="none" stroke="#475569" stroke-width="1.8" marker-end="url(#arrWorkflow)"/>
  <line x1="254" y1="192" x2="254" y2="274" stroke="#475569" stroke-width="1.8" marker-end="url(#arrWorkflow)"/>
  <line x1="384" y1="337" x2="404" y2="337" stroke="#475569" stroke-width="1.8" marker-end="url(#arrWorkflow)"/>

  <!-- INNER LOOP: 4 -> 5a -> 5b -> 4 -->
  <path d="M 505 280 C 505 232, 505 220, 505 196" fill="none" stroke="#0284c7" stroke-width="1.8" marker-end="url(#arrLoop)"/>
  <path d="M 595 192 C 595 230, 685 232, 685 274" fill="none" stroke="#0284c7" stroke-width="1.8" marker-end="url(#arrLoop)"/>
  <path d="M 705 394 C 675 430, 535 430, 505 398" fill="none" stroke="#0284c7" stroke-width="1.8" stroke-dasharray="5,3" marker-end="url(#arrLoop)"/>
  <text x="605" y="438" text-anchor="middle" font-size="10.4" font-weight="700" fill="#0369a1">INNER SYNTACTIC LOOP (t = 0..T): extract &amp; prune while NetSaved &ge; 1</text>

  <!-- 5b -> FIXED POINT -->
  <line x1="794" y1="337" x2="810" y2="337" stroke="#d97706" stroke-width="1.8" marker-end="url(#arrWorkflow)"/>

  <!-- OUTER LOOP: FIXED POINT -> 6 (Algebraic Re-Alignment) -> Open Corridor x=366 -> 3 (./goya check -all) -->
  <line x1="870" y1="292" x2="870" y2="198" stroke="#7c3aed" stroke-width="2.2" marker-end="url(#arrOuter)"/>
  <text x="914" y="230" font-size="10.2" font-weight="700" fill="#6d28d9">near-miss / wall</text>

  <path d="M 870 92 L 870 64 L 366 64 L 366 274" fill="none" stroke="#7c3aed" stroke-width="2.2" stroke-dasharray="6,3" marker-end="url(#arrOuter)"/>
  <text x="618" y="57" text-anchor="middle" font-size="10.5" font-weight="700" fill="#5b21b6">OUTER ALGEBRAIC RE-ALIGNMENT LOOP: re-verify via check &amp; descend to a lower fixed point</text>

  <!-- FIXED POINT -> 7 (Converged) -->
  <line x1="924" y1="337" x2="940" y2="337" stroke="#059669" stroke-width="2.0" marker-end="url(#arrDone)"/>
</svg>"""

SVG_WORKED_ESCAPE = """<svg class="diagram-svg" viewBox="0 0 1080 252" role="img" aria-label="Iterative post-fixed-point algebraic re-alignment staircase from 188 to 135 to 122 to 106 lexemes">
  <defs>
    <marker id="arrAmber" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 9 5 L 0 9 z" fill="#d97706"/>
    </marker>
    <marker id="arrBlueSm" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 9 5 L 0 9 z" fill="#0284c7"/>
    </marker>
    <marker id="arrViolet" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 9 5 L 0 9 z" fill="#7c3aed"/>
    </marker>
    <marker id="arrGreen" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 9 5 L 0 9 z" fill="#059669"/>
    </marker>
  </defs>

  <!-- Box 0: Initial Naive Raw (188) -->
  <rect x="16" y="106" width="150" height="86" rx="10" fill="#f8fafc" stroke="#94a3b8" stroke-width="1.8"/>
  <text x="28" y="128" font-size="10.2" font-weight="700" fill="#475569">NAIVE RAW (W0)</text>
  <text x="28" y="152" font-family="JetBrains Mono, monospace" font-size="17" font-weight="700" fill="#0f172a">188 lex</text>
  <text x="28" y="170" font-size="10.3" fill="#64748b">0.73ms C &middot; 4.34ms GPU</text>

  <!-- Inner Loop #1 arrow (188 -> FP #1 135) -->
  <line x1="166" y1="149" x2="222" y2="149" stroke="#0284c7" stroke-width="1.9" marker-end="url(#arrBlueSm)"/>
  <text x="194" y="139" text-anchor="middle" font-size="9.6" font-weight="700" fill="#0369a1">t=0..4</text>

  <!-- Box 1: Fixed Point #1 (135 lex) -->
  <rect x="228" y="100" width="184" height="98" rx="10" fill="#fffbeb" stroke="#f59e0b" stroke-width="1.9"/>
  <text x="240" y="122" font-size="10.2" font-weight="700" fill="#b45309">FIXED POINT #1 (WALL)</text>
  <text x="240" y="146" font-family="JetBrains Mono, monospace" font-size="16.5" font-weight="700" fill="#92400e">135 lex (&minus;28%)</text>
  <text x="240" y="165" font-size="10.2" fill="#78350f">0.73ms C &middot; 4.34ms GPU</text>
  <text x="240" y="181" font-size="10.2" fill="#92400e">NetSaved &lt; 1 reached</text>

  <!-- Dead-end callout above FP #1 for Blind Re-Pair -->
  <path d="M 320 100 L 320 56" fill="none" stroke="#d97706" stroke-width="1.7" stroke-dasharray="4,3" marker-end="url(#arrAmber)"/>
  <rect x="196" y="14" width="268" height="36" rx="18" fill="#fef3c7" stroke="#fcd34d"/>
  <text x="330" y="36" text-anchor="middle" font-size="10.8" font-weight="700" fill="#92400e">Blind Re-Pair terminates permanently here</text>

  <!-- Outer Re-Align #1 (FP #1 135 -> unfreeze 197 -> Inner Loop -> FP #2 122) -->
  <path d="M 412 149 C 436 149, 440 214, 466 214 C 492 214, 496 149, 518 149" fill="none" stroke="#7c3aed" stroke-width="2.0" stroke-dasharray="5,3" marker-end="url(#arrViolet)"/>
  <text x="466" y="124" text-anchor="middle" font-size="9.8" font-weight="700" fill="#6d28d9">Re-Align #1</text>
  <text x="466" y="137" text-anchor="middle" font-size="9.4" fill="#5b21b6">(197 raw &rarr; t=0..4)</text>
  <text x="466" y="234" text-anchor="middle" font-size="9.6" font-weight="600" fill="#6d28d9">fuse @w2 tuple reduce</text>

  <!-- Box 2: Fixed Point #2 (122 lex, 1.87x speedup!) -->
  <rect x="524" y="100" width="184" height="98" rx="10" fill="#faf5ff" stroke="#8b5cf6" stroke-width="1.9"/>
  <text x="536" y="122" font-size="10.2" font-weight="700" fill="#6d28d9">FIXED POINT #2</text>
  <text x="536" y="146" font-family="JetBrains Mono, monospace" font-size="16.5" font-weight="700" fill="#4c1d95">122 lex (&minus;35%)</text>
  <text x="536" y="165" font-size="10.2" font-weight="700" fill="#047857">0.39ms C &middot; 2.46ms GPU</text>
  <text x="536" y="181" font-size="10.2" fill="#5b21b6">1.87&times; C99 / 1.77&times; GPU!</text>

  <!-- Outer Re-Align #2 (FP #2 122 -> unfreeze 233 -> Inner Loop + prune -> FP #3 106) -->
  <path d="M 708 149 C 732 149, 736 214, 762 214 C 788 214, 792 149, 814 149" fill="none" stroke="#7c3aed" stroke-width="2.0" stroke-dasharray="5,3" marker-end="url(#arrViolet)"/>
  <text x="762" y="124" text-anchor="middle" font-size="9.8" font-weight="700" fill="#6d28d9">Re-Align #2</text>
  <text x="762" y="137" text-anchor="middle" font-size="9.4" fill="#5b21b6">(233 raw &rarr; t=0..6)</text>
  <text x="762" y="234" text-anchor="middle" font-size="9.6" font-weight="600" fill="#6d28d9">unify @w3 SO(2)&cong;U(1)</text>

  <!-- Box 3: Global Fixed Point #3 (106 lex -> 9 SSA floats) -->
  <rect x="820" y="94" width="244" height="110" rx="10" fill="#ecfdf5" stroke="#10b981" stroke-width="2.0"/>
  <text x="834" y="116" font-size="10.2" font-weight="700" fill="#047857">FIXED POINT #3 (CONVERGED)</text>
  <text x="834" y="140" font-family="JetBrains Mono, monospace" font-size="17" font-weight="700" fill="#064e3b">106 lex (&minus;43.6%)</text>
  <text x="834" y="159" font-size="10.3" font-weight="700" fill="#065f46">0.39ms C &middot; 2.46ms GPU &middot; 9 SSA regs</text>
  <text x="834" y="176" font-size="10.2" fill="#047857">4 words (<tspan font-family="JetBrains Mono, monospace">unpair2, pmul2, cis, c_mul</tspan>)</text>
  <text x="834" y="191" font-size="10.2" fill="#047857"><tspan font-family="JetBrains Mono, monospace">@w1</tspan> = 6 lexemes &middot; 0 tuple ops in Metal</text>
</svg>"""


# ---------------------------------------------------------------------------
# 4. Assemble Self-Contained HTML Report
# ---------------------------------------------------------------------------
HTML_PAGE = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Gzip Meets Joy on the GPU — MDL-Compressed Concatenative Hydrodynamics vs. Swift &amp; Metal</title>
<style>
  :root {{
    --bg: #f8fafc;
    --surface: #ffffff;
    --ink: #0f172a;
    --ink-muted: #475569;
    --ink-subtle: #64748b;
    --border: #e2e8f0;
    --accent: #0284c7;
    --accent-dark: #0369a1;
    --teal: #0d9488;
    --emerald: #059669;
    --amber: #d97706;
    --rose: #e11d48;
    --code-bg: #0b1120;
    --code-header: #131c31;
    --code-border: #1e293b;
    --font-sans: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    --font-serif: "Charter", "Bitstream Charter", "Sitka Text", Cambria, Georgia, serif;
    --font-mono: "JetBrains Mono", "SF Mono", "Fira Code", Menlo, Consolas, monospace;
  }}

  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font-family: var(--font-sans);
    line-height: 1.65;
    -webkit-font-smoothing: antialiased;
  }}

  .hero {{
    background: linear-gradient(155deg, #07101f 0%, #0c2340 55%, #0a3652 100%);
    color: #f8fafc;
    padding: 4.5rem 1.5rem 3.75rem;
    border-bottom: 1px solid #1e3a5f;
  }}
  .container {{
    max-width: 1120px;
    margin: 0 auto;
  }}
  .eyebrow {{
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 0.78rem;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #38bdf8;
    background: rgba(56, 189, 248, 0.12);
    border: 1px solid rgba(56, 189, 248, 0.28);
    padding: 0.28rem 0.7rem;
    border-radius: 999px;
    margin-bottom: 1.1rem;
  }}
  .hero h1 {{
    font-size: clamp(1.95rem, 3.6vw, 2.95rem);
    line-height: 1.16;
    letter-spacing: -0.025em;
    margin: 0 0 1.1rem;
    max-width: 940px;
  }}
  .hero p.lead {{
    font-size: 1.12rem;
    line-height: 1.65;
    color: #cbd5e1;
    max-width: 860px;
    margin: 0 0 2rem;
  }}

  .stat-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
    gap: 1rem;
  }}
  .stat-card {{
    background: rgba(15, 23, 42, 0.62);
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 12px;
    padding: 1.15rem 1.25rem;
    backdrop-filter: blur(8px);
  }}
  .stat-card .val {{
    font-family: var(--font-mono);
    font-size: 1.85rem;
    font-weight: 700;
    color: #38bdf8;
    line-height: 1.15;
  }}
  .stat-card .val.emerald {{ color: #34d399; }}
  .stat-card .val.amber {{ color: #fbbf24; }}
  .stat-card .lbl {{
    font-size: 0.88rem;
    font-weight: 600;
    color: #f1f5f9;
    margin-top: 0.35rem;
  }}
  .stat-card .sub {{
    font-size: 0.78rem;
    color: #94a3b8;
    margin-top: 0.2rem;
  }}

  nav.toc {{
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    position: sticky;
    top: 0;
    z-index: 30;
  }}
  nav.toc .container {{
    display: flex;
    gap: 1.4rem;
    overflow-x: auto;
    padding: 0.7rem 1.5rem;
    font-size: 0.86rem;
    font-weight: 600;
    white-space: nowrap;
  }}
  nav.toc a {{
    color: var(--ink-muted);
    text-decoration: none;
  }}
  nav.toc a:hover {{ color: var(--accent); }}

  main.container {{
    padding: 2.75rem 1.5rem 5rem;
  }}
  section {{
    margin-bottom: 3.75rem;
  }}
  h2 {{
    font-size: 1.65rem;
    letter-spacing: -0.02em;
    margin: 0 0 0.75rem;
    padding-bottom: 0.5rem;
    border-bottom: 2px solid var(--border);
  }}
  h3 {{
    font-size: 1.2rem;
    letter-spacing: -0.01em;
    margin: 1.9rem 0 0.6rem;
  }}
  p {{
    margin: 0 0 1rem;
    color: #1e293b;
  }}
  code.inline {{
    font-family: var(--font-mono);
    font-size: 0.86em;
    background: #e2e8f0;
    color: #0f172a;
    padding: 0.14em 0.42em;
    border-radius: 5px;
  }}

  .card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 1.4rem 1.5rem;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
  }}

  /* Interactive Wake + Spectrum Grid */
  .viz-grid {{
    display: grid;
    grid-template-columns: 1.35fr 1fr;
    gap: 1.25rem;
    align-items: stretch;
  }}
  @media (max-width: 920px) {{
    .viz-grid {{ grid-template-columns: 1fr; }}
  }}
  .viz-header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin-bottom: 0.7rem;
  }}
  .viz-title {{
    font-size: 0.96rem;
    font-weight: 700;
    color: var(--ink);
  }}
  .viz-controls {{
    display: flex;
    align-items: center;
    gap: 0.75rem;
    font-size: 0.8rem;
    color: var(--ink-muted);
  }}
  .viz-controls label {{
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    cursor: pointer;
    user-select: none;
  }}
  canvas.physics-canvas {{
    width: 100%;
    height: auto;
    border-radius: 9px;
    border: 1px solid #cbd5e1;
    display: block;
    background: #071324;
    cursor: crosshair;
  }}
  .viz-footer {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin-top: 0.6rem;
    font-family: var(--font-mono);
    font-size: 0.76rem;
    color: var(--ink-subtle);
  }}
  .colorbar {{
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
  }}
  .colorbar-grad {{
    width: 110px;
    height: 10px;
    border-radius: 4px;
    background: linear-gradient(90deg, #0c4a6e 0%, #0284c7 28%, #f8fafc 46%, #f59e0b 74%, #b91c1c 100%);
    border: 1px solid #cbd5e1;
  }}

  /* Tables */
  .table-wrap {{
    overflow-x: auto;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    margin: 1.1rem 0 1.5rem;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.89rem;
  }}
  th, td {{
    padding: 0.72rem 0.95rem;
    text-align: left;
    border-bottom: 1px solid var(--border);
  }}
  th {{
    background: #f1f5f9;
    font-weight: 700;
    color: #334155;
    font-size: 0.8rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }}
  tr:last-child td {{ border-bottom: none; }}
  td.num, th.num {{
    text-align: right;
    font-family: var(--font-mono);
    font-size: 0.85rem;
  }}
  tr.highlight-row {{
    background: #f0f9ff;
    font-weight: 600;
  }}
  .badge {{
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 0.75rem;
    font-weight: 700;
    padding: 0.15rem 0.5rem;
    border-radius: 999px;
  }}
  .badge-fast {{ background: #dcfce7; color: #166534; }}
  .badge-blue {{ background: #e0f2fe; color: #075985; }}
  .badge-amber {{ background: #fef3c7; color: #92400e; }}
  .badge-purple {{ background: #ede9fe; color: #5b21b6; }}
  .badge-win {{
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 0.75rem;
    font-weight: 700;
    padding: 0.15rem 0.55rem;
    border-radius: 999px;
    background: #dcfce7;
    color: #166534;
  }}

  .diagram-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 1.15rem 1.25rem 1rem;
    margin: 1.2rem 0 1.6rem;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    overflow-x: auto;
  }}
  .diagram-svg {{
    width: 100%;
    min-width: 760px;
    height: auto;
    display: block;
    font-family: var(--font-sans);
  }}
  .diagram-caption {{
    font-size: 0.81rem;
    color: var(--ink-subtle);
    margin-top: 0.65rem;
    padding-top: 0.55rem;
    border-top: 1px solid var(--border);
  }}

  /* Benchmark Bar Charts */
  .bar-group {{
    margin: 1.1rem 0 1.5rem;
  }}
  .bar-row {{
    display: grid;
    grid-template-columns: 245px 1fr 115px;
    align-items: center;
    gap: 0.85rem;
    margin-bottom: 0.55rem;
    font-size: 0.85rem;
  }}
  @media (max-width: 680px) {{
    .bar-row {{ grid-template-columns: 1fr; gap: 0.25rem; margin-bottom: 0.85rem; }}
  }}
  .bar-label {{
    font-weight: 600;
    color: #334155;
  }}
  .bar-track {{
    background: #f1f5f9;
    height: 22px;
    border-radius: 6px;
    overflow: hidden;
    position: relative;
  }}
  .bar-fill {{
    height: 100%;
    border-radius: 6px;
    transition: width 0.4s ease;
  }}
  .bar-fill.chine-cpu {{ background: #94a3b8; }}
  .bar-fill.chine-mlx {{ background: #f59e0b; }}
  .bar-fill.goya-sync {{ background: #0ea5e9; }}
  .bar-fill.goya-gpu  {{ background: linear-gradient(90deg, #059669, #10b981); }}
  .bar-val {{
    font-family: var(--font-mono);
    font-size: 0.82rem;
    text-align: right;
    font-weight: 600;
    color: #0f172a;
  }}

  /* Side-by-Side Source Code Panels */
  .code-compare {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 1rem;
    margin: 1rem 0 1.75rem;
  }}
  @media (max-width: 980px) {{
    .code-compare {{ grid-template-columns: 1fr; }}
  }}
  .code-pane {{
    background: var(--code-bg);
    border: 1px solid var(--code-border);
    border-radius: 12px;
    overflow: hidden;
    display: flex;
    flex-direction: column;
  }}
  .code-head {{
    background: var(--code-header);
    border-bottom: 1px solid var(--code-border);
    padding: 0.6rem 0.95rem;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.79rem;
    color: #cbd5e1;
  }}
  .code-head .lang-tag {{
    font-family: var(--font-mono);
    font-weight: 700;
    color: #f8fafc;
  }}
  .code-head .meta-tag {{
    font-family: var(--font-mono);
    font-size: 0.73rem;
    padding: 0.14rem 0.48rem;
    border-radius: 6px;
    background: rgba(56, 189, 248, 0.14);
    color: #7dd3fc;
  }}
  .code-head .meta-tag.emerald {{
    background: rgba(52, 211, 153, 0.15);
    color: #6ee7b7;
  }}
  .code-head .meta-tag.amber {{
    background: rgba(251, 191, 36, 0.15);
    color: #fcd34d;
  }}
  pre.code-body {{
    margin: 0;
    padding: 0.95rem 1.05rem;
    overflow-x: auto;
    font-family: var(--font-mono);
    font-size: 0.77rem;
    line-height: 1.55;
    color: #e2e8f0;
    flex: 1;
  }}

  /* Tabs for 3-way code showcase (Chine MLX vs Goya Source vs Goya Generated Metal) */
  .tab-bar {{
    display: flex;
    gap: 0.4rem;
    background: #e2e8f0;
    padding: 0.3rem;
    border-radius: 9px;
    width: fit-content;
    margin-bottom: 0.75rem;
    flex-wrap: wrap;
  }}
  .tab-btn {{
    border: none;
    background: transparent;
    padding: 0.42rem 0.85rem;
    border-radius: 7px;
    font-family: var(--font-sans);
    font-size: 0.82rem;
    font-weight: 600;
    color: #475569;
    cursor: pointer;
  }}
  .tab-btn.active {{
    background: #ffffff;
    color: #0f172a;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
  }}
  .tab-panel {{ display: none; }}
  .tab-panel.active {{ display: block; }}

  /* Syntax Highlighting Colors */
  .hl-cmt   {{ color: #64748b; font-style: italic; }}
  .hl-kw    {{ color: #f472b6; font-weight: 600; }}
  .hl-def   {{ color: #34d399; font-weight: 700; }}
  .hl-entry {{ color: #fbbf24; font-weight: 700; }}
  .hl-brk   {{ color: #fb7185; font-weight: 700; }}
  .hl-prim  {{ color: #38bdf8; }}
  .hl-word  {{ color: #c4b5fd; }}
  .hl-num   {{ color: #fb923c; }}
  .hl-str   {{ color: #a7f3d0; }}

  .callout {{
    background: #f0f9ff;
    border-left: 4px solid var(--accent);
    padding: 0.95rem 1.2rem;
    border-radius: 0 10px 10px 0;
    margin: 1.15rem 0;
    font-size: 0.93rem;
  }}
  .callout.emerald {{
    background: #ecfdf5;
    border-left-color: var(--emerald);
  }}

  .phase-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
    gap: 1.1rem;
    margin: 1.2rem 0;
  }}
  .phase-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 1.2rem 1.3rem;
  }}
  .phase-card .step-tag {{
    font-family: var(--font-mono);
    font-size: 0.74rem;
    font-weight: 700;
    text-transform: uppercase;
    color: var(--accent);
    letter-spacing: 0.05em;
  }}
  .phase-card h4 {{
    margin: 0.3rem 0 0.55rem;
    font-size: 1.05rem;
  }}
  .phase-card p {{
    font-size: 0.88rem;
    color: var(--ink-muted);
    margin: 0;
  }}

  details.full-corpus {{
    margin-top: 1.25rem;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    overflow: hidden;
  }}
  details.full-corpus summary {{
    padding: 0.9rem 1.2rem;
    font-weight: 700;
    cursor: pointer;
    background: #f8fafc;
    user-select: none;
  }}
  details.full-corpus summary:hover {{ color: var(--accent); }}

  footer {{
    border-top: 1px solid var(--border);
    padding: 2rem 1.5rem;
    text-align: center;
    font-size: 0.84rem;
    color: var(--ink-subtle);
  }}
</style>
</head>
<body>

<header class="hero">
  <div class="container">
    <div class="eyebrow">MDL Concatenative Code Compression &middot; Apple Metal GPU</div>
    <h1>Gzip Meets Joy on the GPU: Benchmarking MDL-Compressed Concatenative Hydrodynamics Against Swift &amp; Metal</h1>
    <p class="lead">
      What happens when an agent writes physics simulations in a 33-primitive Joy-style concatenative array language
      (<strong>Goya</strong>), compresses the program AST into a cumulative dictionary under strict Minimum Description Length
      (every word must save net lexemes, regardless of name length), and compiles that compressed AST directly to C99 and
      Apple Metal compute shaders? We pitted Goya head-to-head against <strong>Chine</strong>&rsquo;s production Swift, GCD, and
      MLX-Metal 3D Kochin wave-resistance &amp; Kelvin ship-wake engine.
    </p>
    <div class="stat-grid">
      <div class="stat-card">
        <div class="val emerald">6.26&times;&ndash;8.1&times;</div>
        <div class="lbl">Smaller Concatenative Source</div>
        <div class="sub">51 SLOC Kochin, 156 SLOC Auto-Adjoint, 64 SLOC 3D URANS, 97 SLOC 3D interFoam</div>
      </div>
      <div class="stat-card">
        <div class="val">25.2&times;</div>
        <div class="lbl">Faster GPU Wave &amp; Wake</div>
        <div class="sub">0.61 ms Kelvin wake (6.89B phasors/s) &amp; 3.08&times; faster Kochin vs. Chine MLX-Metal</div>
      </div>
      <div class="stat-card">
        <div class="val emerald">763&times;&ndash;1,512&times;</div>
        <div class="lbl">Faster 3D Reverse-Mode AD</div>
        <div class="sub">All 3,072 3D vertex partials in 10.10 ms GPU vs. Chine Dual3 (0 hand-written AD lines, &minus;28.4% R<sub>W</sub>)</div>
      </div>
      <div class="stat-card">
        <div class="val amber">1.03 GDUPS</div>
        <div class="lbl">3D GPU URANS &amp; interFoam</div>
        <div class="sub">321.7 MLUPS D3Q19-SA &amp; 1,027 MDUPS 833:1 Two-Phase VOF-URANS (84.1% M1 DRAM roofline!)</div>
      </div>
    </div>
  </div>
</header>

<nav class="toc">
  <div class="container">
    <a href="#wake-viz">Live GPU Kelvin Wake</a>
    <a href="#journey">From Goy to Goya</a>
    <a href="#mdl-performance">Why MDL = Speed</a>
    <a href="#agent-workflow">Agent Loop &amp; Worked Example</a>
    <a href="#benchmarks">Chine vs. Goya Benchmarks</a>
    <a href="#compression">MDL Trajectory</a>
    <a href="#code-examples">Source Comparisons</a>
    <a href="#full-source">51-Line Kochin</a>
    <a href="#adjoint-opt">Reverse-Mode AD &amp; Hull Opt</a>
    <a href="#urans-3d">3D GPU URANS (321.7 MLUPS)</a>
    <a href="#interfoam-3d">3D Two-Phase interFoam (1.03 GDUPS)</a>
  </div>
</nav>

<main class="container">

  <!-- ===================================================================== -->
  <!-- SECTION 1: LIVE GPU KELVIN SHIP-WAKE & KOCHIN SPECTRUM VISUALIZATION  -->
  <!-- ===================================================================== -->
  <section id="wake-viz">
    <h2>1. Real Apple M1 Metal Output: 3D Hydrofoil-Craft Kelvin Wake &amp; Kochin Spectrum</h2>
    <p>
      Both codebases were evaluated on the exact same 3D hydrofoil-assisted boat mesh cruising at
      <strong>V = 7.5 m/s</strong> (14.6 knots, length Froude number <em>Fr</em> = 0.847):
      <strong>256 curved 3D quadrilateral body panels</strong> (160 demihull panels with 10 stern-transom hollow panels +
      96 submerged cambered main &amp; aft lifting-hydrofoil panels = <strong>2,304 Gauss&ndash;Legendre 3D surface nodes</strong>)
      and <strong>32 trailing-edge horseshoe wake segments</strong>, integrated across <strong>1,024 wave modes</strong>
      and reconstructed over <strong>4,096 free-surface field points</strong>.
    </p>

    <div class="viz-grid">
      <div class="card">
        <div class="viz-header">
          <div class="viz-title">2D Kelvin Free-Surface Elevation &zeta;(x, y) &mdash; Computed by <code class="inline">@k5_kelvin_wake</code> (0.61 ms GPU)</div>
          <div class="viz-controls">
            <label><input type="checkbox" id="toggle-cusp" checked> &plusmn;19.47&deg; Kelvin Cusp Wedge</label>
            <label><input type="checkbox" id="toggle-hull" checked> Hull &amp; Hydrofoils</label>
          </div>
        </div>
        <canvas id="wake-canvas" class="physics-canvas" width="680" height="390"></canvas>
        <div class="viz-footer">
          <div class="colorbar">
            <span>&minus;20.5 mm</span>
            <span class="colorbar-grad"></span>
            <span>+36.5 mm</span>
          </div>
          <span id="wake-readout">Hover wake field to inspect (x, y, &zeta;)</span>
        </div>
      </div>

      <div class="card">
        <div class="viz-header">
          <div class="viz-title">Havelock Wave-Resistance Spectrum dR<sub>W</sub>/d&sigma; &mdash; <code class="inline">@k3_kochin_spectrum</code></div>
          <div class="viz-controls">
            <span>&int; dR<sub>W</sub> = <strong>40.1927 N</strong></span>
          </div>
        </div>
        <canvas id="spec-canvas" class="physics-canvas" width="500" height="390"></canvas>
        <div class="viz-footer">
          <span>1,024 wave modes (&sigma; &isin; [0.01, 18.01])</span>
          <span id="spec-readout">Transverse + diverging foil/hull interference</span>
        </div>
      </div>
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 2: THE 3-STAGE EXPERIMENTAL ARC                               -->
  <!-- ===================================================================== -->
  <section id="journey">
    <h2>2. The Research Arc: From Immutable Joy Lists to Zero-Allocation GPU SOACs</h2>
    <p>
      Our core hypothesis is that <strong>concatenative languages are uniquely suited to LLM-driven MDL compression</strong>:
      because composition is just juxtaposition without variable-binding alpha-renaming overhead, any recurring semantic
      pattern or higher-order control structure factors cleanly into a dictionary word (<code class="inline">: name body... ;</code>,
      costing <code class="inline">len(body) + 3</code> lexemes where every word reference costs <strong>1 lexeme regardless of name length</strong>).
      Agents are therefore rewarded for inventing genuinely reusable abstractions and giving them clear, expressive domain names.
    </p>

    <div class="phase-grid">
      <div class="phase-card">
        <div class="step-tag">Experiment I &middot; Goy (24 Primitives)</div>
        <h4>Online MDL Refactoring Beats Mechanical Re-Pair &amp; Code Golf</h4>
        <p>
          Across 15 progressive tasks, raw primitives required <strong>340 lexemes</strong>, mechanical AST Re-Pair reached
          <strong>292</strong>, and 2 hours of branchless arithmetic code-golf + Re-Pair reached <strong>259</strong>. An online
          agent refactoring shared structure into 8 named words (<code class="inline">over</code>, <code class="inline">select</code>,
          <code class="inline">iota</code>, <code class="inline">map-sum</code>, <code class="inline">count-with</code>) reached
          <strong>221 lexemes (&minus;35%)</strong>. Scaling up to an 11-milestone 2-DOF free-trim boat hydrostatics engine achieved
          <strong>18.3&times; compression</strong> (1,051 vs. 19,239 lexemes)&mdash;but boxed immutable <code class="inline">cons</code>
          lists capped throughput at <strong>45.6 solves/sec</strong>.
        </p>
      </div>

      <div class="phase-card">
        <div class="step-tag">Experiment II &middot; Goya (33 Primitives)</div>
        <h4>Unboxed Compile-Time Pairs + Pull-Array GPU SOACs (72,000&times; Speedup)</h4>
        <p>
          To make concatenative code scream on GPUs without sacrificing point-free compression, <strong>Goya</strong> replaces linked lists
          with <strong>compile-time symbolic register pairs</strong> (<code class="inline">pair</code> / <code class="inline">unpair</code>,
          lowering to zero-cost SSA scalar registers) and <strong>parallel Second-Order Array Combinators</strong>
          (<code class="inline">map</code>, <code class="inline">zip</code>, <code class="inline">reduce</code>,
          <code class="inline">rotate</code>, <code class="inline">slice</code>, <code class="inline">curry</code>,
          <code class="inline">select</code>). Rebuilding 2-DOF free-trim hydrostatics achieved <strong>27.8&times; compression</strong>
          (856 vs. 23,786 lexemes) and <strong>3,283,267 2-DOF solves/sec</strong> on Apple M1 Metal.
        </p>
      </div>

      <div class="phase-card">
        <div class="step-tag">Experiment III &middot; Head-to-Head vs. Chine</div>
        <h4>3D Curved-Panel Kochin Wave Resistance &amp; 2D Kelvin Wake</h4>
        <p>
          To test Goya against serious production numerical code, we extracted <strong>Chine</strong>&rsquo;s 3D Kochin free-surface
          wave-resistance &amp; Kelvin ship-wake subsystem (~770 SLOC of optimized Swift, Accelerate/GCD multi-threading, and a
          hand-written <code class="inline">MLXFast.metalKernel</code> GPU shader). Goya compressed all 5 capabilities into
          <strong>51 lines / 1,011 lexemes</strong> while running <strong>8.4&times;&ndash;10.6&times; faster end-to-end</strong>
          on the same Apple M1 chip.
        </p>
      </div>
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 3: WHY MDL COMPRESSION LEADS TO BETTER PERFORMANCE            -->
  <!-- ===================================================================== -->
  <section id="mdl-performance">
    <h2>3. Why Minimum Description Length (MDL) Compression Drives Faster Execution</h2>
    <p>
      At first glance, optimizing for <strong>source-code compactness</strong> and optimizing for <strong>GPU hardware throughput</strong>
      sound orthogonal&mdash;or even adversarial, since traditional code-golf trades clarity and vectorizability for cryptic bit-hacks,
      while micro-abstracting imperative code introduces function-call, closure, or tuple-boxing overhead.
      Goya flips this relationship through three design invariants:
    </p>
    <div class="phase-grid">
      <div class="phase-card">
        <div class="step-tag">Invariant 1 &middot; Uniform Lexeme Metric</div>
        <h4>Zero Naming Tax Rewards True Factoring</h4>
        <p>
          Every word reference costs <strong>1 lexeme regardless of identifier length</strong>, and a definition
          <code class="inline">: name body... ;</code> costs <code class="inline">k + 3</code> lexemes
          (<code class="inline">NetSaved = uses&middot;(k&minus;1) &minus; (k+3) &ge; 1</code>). The only way to shrink
          <code class="inline">L(Dict) + L(Solutions)</code> is to eliminate redundant computation and unify shared mathematical structure.
        </p>
      </div>
      <div class="phase-card">
        <div class="step-tag">Invariant 2 &middot; Acyclic Symbolic Stack</div>
        <h4>Zero-Cost Abstraction Boundaries</h4>
        <p>
          Disallowing named self-recursion turns the dictionary into a pure acyclic DAG. During compilation,
          <code class="inline">pair</code>, <code class="inline">unpair</code>, <code class="inline">dup</code>,
          <code class="inline">swap</code>, <code class="inline">dip</code>, <code class="inline">curry</code>, and
          <code class="inline">shift3d</code> execute purely on an abstract compile-time stack (<code class="inline">SymVal</code>),
          emitting <strong>zero runtime tuple instructions or heap allocations</strong>.
        </p>
      </div>
      <div class="phase-card">
        <div class="step-tag">Invariant 3 &middot; Parallel SOAC Vocabulary</div>
        <h4>Point-Free Combinators Expose GPU Fusion</h4>
        <p>
          Imperative index arithmetic and mutable accumulators consume many lexemes. MDL pushes programs toward declarative
          Second-Order Array Combinators (<code class="inline">map</code>, <code class="inline">zip</code>,
          <code class="inline">reduce</code>) and branchless <code class="inline">select</code>, giving the compiler
          exact producer&ndash;consumer visibility for kernel fusion and lazy pull-array register streaming.
        </p>
      </div>
    </div>

    <div class="diagram-card">
      <div class="viz-title" style="margin-bottom:0.45rem;">Five Empirical Pathways From MDL Lexeme Pressure to Hardware Speedup</div>
      {SVG_MDL_SPEED}
      <div class="diagram-caption">
        <strong>Generalization &amp; Scaling Bonus:</strong> MDL compression also accelerates <em>future</em> milestone authoring.
        Once core physics operators are factored into the DAG, adding the entire Havelock wave-resistance solver (<code class="inline">K4</code>)
        required only <strong>+68 net lexemes</strong> (+1,689 expanded primitives), keeping the reasoning context small and bug-resistant.
      </div>
    </div>

    <h3 id="mdl-perf-validation">Empirical Validation: Plotting Hardware Performance Across All 130 Fixed-Point Compression Steps</h3>
    <p>
      Does compressing a <code class="inline">.goya</code> program <em>actually</em> make the compiled machine code faster, or could
      dictionary abstraction layers introduce overhead? To test this rigorously with language, compiler (<code class="inline">SymVal</code> SROA),
      <code class="inline">clang -O3 -ffast-math</code> flags, and Apple M1 hardware held <strong>100% constant</strong>, we saved and
      benchmarked <strong>130 intermediate <code class="inline">.goya</code> snapshots</strong> (<code class="inline">goya_mdl_perf/</code>)
      across three suites&mdash;recording <strong>every single dictionary-extraction iteration (<code class="inline">t = 0, 1, &hellip;, T<sub>s</sub></code>)
      all the way to each stage&rsquo;s <code class="inline">NetSaved &ge; 1</code> fixed point</strong>.
    </p>
    <div class="callout">
      <strong>Anti-Interference Methodology (Eliminating Competing-Load &amp; DVFS Artifacts):</strong>
      All snapshots in a suite compile into a <strong>single multi-kernel C99 binary</strong> and a <strong>single Metal <code class="inline">MTLLibrary</code></strong>,
      and execute across <strong>7&ndash;11 Fisher&ndash;Yates randomized interleaved rounds</strong>. CPU timings measure pure
      on-CPU thread time (<code class="inline">CLOCK_THREAD_CPUTIME_ID</code> under <code class="inline">QOS_CLASS_USER_INTERACTIVE</code>,
      immune to OS preemption sleep), GPU timings use hardware command-buffer timestamps after sustained DVFS warmup, and every
      snapshot is audited for load-invariant <strong>ARM64 instruction counts</strong> (<code class="inline">llvm-objdump -d</code>)
      and <strong>SHA-256 kernel hashes</strong>.
    </div>

    <div class="card" style="margin-bottom:1.1rem; padding:0.9rem 1.2rem; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.75rem;">
      <div>
        <span style="font-weight:700; font-size:0.92rem; color:var(--ink);">Select Validation Suite (130 Saved Snapshots):</span>
        <span style="font-size:0.8rem; color:var(--ink-subtle); margin-left:0.4rem;">X-axis moves left &rarr; right as lexemes shrink; diamonds mark fixed-point walls</span>
      </div>
      <select id="mdl-perf-suite" style="font-size:0.84rem; font-weight:600; padding:0.38rem 0.7rem; border-radius:8px; border:1px solid #94a3b8; background:#ffffff; color:#0f172a;">
        <option value="k5_wake" selected>2D Kelvin Ship-Wake Field (@k5_kelvin_wake &middot; 42 steps: K0&rarr;K3, 766&rarr;276 lexemes)</option>
        <option value="worked">Worked Example 3-Kernel Pipeline (@w1+@w2+@w3 &middot; 22 steps: W0&rarr;W3, 233&rarr;106 lexemes)</option>
        <option value="k1_quad">3D Curved-Panel 3&times;3 GL Quadrature (@k1_quad_gauss9 &middot; 66 steps: S0&rarr;S3, 1,067&rarr;280 lexemes)</option>
      </select>
    </div>

    <div class="viz-grid">
      <div class="card">
        <div class="viz-header">
          <div class="viz-title">Single-Core C99 Latency (<code class="inline">CLOCK_THREAD_CPUTIME_ID</code>, <code class="inline">-O3</code>) vs. Compression</div>
          <div class="viz-controls"><span id="mdl-c99-badge" class="badge badge-fast">Down &amp; Right = Faster &amp; Smaller</span></div>
        </div>
        <canvas id="mdl-c99-canvas" class="physics-canvas" width="680" height="390"></canvas>
        <div class="viz-footer">
          <span>Dots: every extraction step <code class="inline">t=0..T</code> (&plusmn;IQR bars) &middot; &loz; = Fixed Point</span>
          <span id="mdl-c99-readout">Hover any step to inspect snapshot, SHA-256 &amp; ARM64 insns</span>
        </div>
      </div>

      <div class="card">
        <div class="viz-header">
          <div class="viz-title">Apple M1 Metal GPU Kernel Time (<code class="inline">GPUEndTime &minus; GPUStartTime</code>) vs. Compression</div>
          <div class="viz-controls"><span id="mdl-metal-badge" class="badge badge-blue">Interleaved Single-Queue Rounds</span></div>
        </div>
        <canvas id="mdl-metal-canvas" class="physics-canvas" width="500" height="390"></canvas>
        <div class="viz-footer">
          <span>Vertical dashed line: Stage 0 blind Re-Pair wall</span>
          <span id="mdl-metal-readout">Hover any step to compare CPU &amp; GPU timings</span>
        </div>
      </div>
    </div>

    <div class="table-wrap" style="margin-top:1.15rem;">
      <table>
        <thead>
          <tr>
            <th>Validation Suite &amp; Stage Progression</th>
            <th class="num">Snapshots<br>(Iters)</th>
            <th class="num">Fixed-Point<br>Lexemes</th>
            <th class="num">Unique SHA<br>Per Stage</th>
            <th class="num">ARM64<br>Insns</th>
            <th class="num">1-Core C99<br>(Med Thread Time)</th>
            <th class="num">Apple M1 Metal<br>(Med &plusmn; IQR)</th>
            <th>Key Hardware Finding</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>Worked Pipeline</strong> (<code class="inline">W0 &rarr; W3</code>)<br><span style="font-size:0.77rem;color:var(--ink-subtle);">65k 2D rotations + 65k phasor energy + 256&times;4,096 wake</span></td>
            <td class="num">22</td>
            <td class="num">135 &rarr; <strong>106</strong><br><span style="font-size:0.75rem;color:var(--emerald);">(&minus;43.6% vs raw)</span></td>
            <td class="num">1 / stage<br><span style="font-size:0.74rem;color:var(--ink-subtle);">0% dict tax</span></td>
            <td class="num">1,158 &rarr; <strong>1,001</strong></td>
            <td class="num">0.729 &rarr; <strong>0.390 ms</strong><br><span class="badge badge-fast">1.87&times; faster</span></td>
            <td class="num">4.345 &rarr; <strong>2.458 ms</strong><br><span class="badge badge-fast">1.77&times; (&plusmn;3.3 &mu;s)</span></td>
            <td style="font-size:0.82rem;"><code class="inline">W0&rarr;W1</code> overlaps (LLVM/Metal LICM already hoists scalar <code class="inline">cos/sin</code>); <code class="inline">W1&rarr;W2</code> tuple-reduce fusion halves CPU &amp; GPU time.</td>
          </tr>
          <tr>
            <td><strong>3D Quad 3&times;3 GL</strong> (<code class="inline">S0 &rarr; S3</code>)<br><span style="font-size:0.77rem;color:var(--ink-subtle);"><code class="inline">@k1_quad_gauss9</code>: 16,384 curved panels = 147,456 nodes</span></td>
            <td class="num">66</td>
            <td class="num">349 &rarr; <strong>280</strong><br><span style="font-size:0.75rem;color:var(--emerald);">(3.81&times; vs S0 raw)</span></td>
            <td class="num">1 / stage<br><span style="font-size:0.74rem;color:var(--ink-subtle);">19 dict layers</span></td>
            <td class="num">204 &rarr; <strong>186</strong><br><span style="font-size:0.74rem;color:var(--ink-subtle);">(unrolled 1-pass)</span></td>
            <td class="num">0.960 &rarr; <strong>0.552 ms</strong><br><span class="badge badge-fast">1.74&times; staircase</span></td>
            <td class="num">27.1 &rarr; <strong>26.4 &mu;s</strong><br><span class="badge badge-blue">119 GB/s roofline</span></td>
            <td style="font-size:0.82rem;">Monotonic 4-step C99 descent (<code class="inline">0.96&rarr;0.90&rarr;0.80&rarr;0.55 ms</code>); on M1 GPU all 66 kernels saturate unified memory bandwidth (620M panels/s).</td>
          </tr>
          <tr class="highlight-row">
            <td><strong>2D Kelvin Ship Wake</strong> (<code class="inline">K0 &rarr; K3</code>)<br><span style="font-size:0.77rem;color:var(--ink-subtle);"><code class="inline">@k5_kelvin_wake</code>: 1,024 modes &times; 4,096 pts = 4.19M phasors</span></td>
            <td class="num">42</td>
            <td class="num">302 &rarr; <strong>276</strong><br><span style="font-size:0.75rem;color:var(--emerald);">(2.78&times; vs K0 raw)</span></td>
            <td class="num">1 / stage<br><span style="font-size:0.74rem;color:var(--ink-subtle);">0.3 &mu;s GPU IQR</span></td>
            <td class="num">666 &rarr; <strong>317</strong><br><span style="font-size:0.74rem;color:var(--emerald);">(&minus;52.4% code)</span></td>
            <td class="num">83.88 &rarr; <strong>68.4&ndash;70.6 ms</strong><br><span class="badge badge-fast">1.22&times; faster</span></td>
            <td class="num">0.7950 &rarr; <strong>0.5804 ms</strong><br><span class="badge badge-fast">1.37&times; (&plusmn;0.3 &mu;s)</span></td>
            <td style="font-size:0.82rem;">Fusing <code class="inline">B+/B-</code> cuts GPU time 27% (<code class="inline">K0&rarr;K1</code>); hoisting 1,024-mode dispersion into L1 cuts CPU another 10% (<code class="inline">K1&rarr;K2/K3</code>) &amp; halves ARM64 instructions.</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 4: AGENT + DETERMINISTIC CO-DESIGN & WORKED EXAMPLE           -->
  <!-- ===================================================================== -->
  <section id="agent-workflow">
    <h2>4. How an Agent Writes Goya: Deterministic Tooling vs. Agent-Driven Synthesis</h2>
    <p>
      Goya programs are neither hand-golfed nor compressed by a blind black-box optimizer. Instead, authoring runs as a
      tight co-design loop between an <strong>LLM agent</strong> (responsible for mathematical formulation, cross-milestone
      algebraic alignment, and semantic naming) and the <strong>deterministic <code class="inline">./goya</code> CLI engine</strong>
      (responsible for test-gating, exhaustive AST span &amp; hole-combinator mining, DAG refactoring, reverse-mode AD, and
      C99/Metal code generation).
    </p>

    <div class="diagram-card">
      <div class="viz-title" style="margin-bottom:0.45rem;">Nested Dual-Loop Co-Design: Inner Syntactic Fixed-Point Loop Inside Outer Algebraic Re-Alignment Loop</div>
      {SVG_AGENT_LOOP}
      <div class="diagram-caption">
        <strong>Two Nested Loops (Why Fixed Points Are Not the End):</strong> The <strong>Inner Syntactic Loop</strong>
        (<code class="inline">4 &harr; 5</code>, blue) extracts spans and higher-order combinators until hitting a
        <code class="inline">NetSaved &lt; 1</code> fixed-point wall. Once syntactic clutter is factored away, the compact
        dictionary in <code class="inline">./goya stats</code> exposes <em>near-miss</em> symmetries&mdash;triggering the
        <strong>Outer Algebraic Re-Alignment Loop</strong> (<code class="inline">Fixed Point &rarr; 6 &rarr; 3</code>, purple),
        where the agent <code class="inline">inline</code>s blocking words, rewrites <code class="inline">@1..@k</code> into
        shared algebra, re-verifies via <code class="inline">check</code>, and descends to a strictly lower fixed point.
      </div>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Pipeline Phase</th>
            <th>Owner</th>
            <th>Exact Operation &amp; Role in the Nested Loop</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>1. Curriculum Reveal</strong></td>
            <td><span class="badge badge-blue">Deterministic</span></td>
            <td><code class="inline">step_harness.py reveal k</code> exposes milestone <code class="inline">@k</code> stack signature and float fixtures while keeping <code class="inline">k+1..N</code> hidden from the workspace (true online dictionary emergence).</td>
          </tr>
          <tr>
            <td><strong>2. Initial SOAC Synthesis</strong></td>
            <td><span class="badge badge-purple">Agent-Driven</span></td>
            <td>Drafts <code class="inline">@k</code> using unboxed <code class="inline">pair</code>/<code class="inline">unpair</code> tuples, parallel <code class="inline">map</code>/<code class="inline">zip</code>/<code class="inline">reduce</code> pipelines, and branchless <code class="inline">select</code>, reusing existing dictionary words where immediately applicable.</td>
          </tr>
          <tr>
            <td><strong>3. DAG, Shape &amp; Test Gate</strong></td>
            <td><span class="badge badge-blue">Deterministic</span></td>
            <td><code class="inline">./goya check -all</code> topologically sorts the dictionary, rejects recursion/cycles, validates static Metal GPU tensor shapes, and gates both initial drafts and every post-fixed-point algebraic rewrite within <code class="inline">1e-5</code>.</td>
          </tr>
          <tr>
            <td><strong>4. Span &amp; Combinator Mining</strong><br><span style="font-size:0.75rem;color:var(--accent);">(Inner Loop)</span></td>
            <td><span class="badge badge-blue">Deterministic</span></td>
            <td><code class="inline">./goya suggest</code> &amp; <code class="inline">stats</code> exhaustively mine balanced contiguous spans (&le;24 nodes) plus 1-hole/2-hole quotation combinators (<code class="inline">A [Q] B &rarr; [Q] fn</code> via <code class="inline">dip</code>), computing exact Re-Pair lookahead floors.</td>
          </tr>
          <tr>
            <td><strong>5. Naming, Extract &amp; Prune</strong><br><span style="font-size:0.75rem;color:var(--accent);">(Inner Loop &rarr; Fixed Pt)</span></td>
            <td><span class="badge badge-purple">Agent</span> + <span class="badge badge-blue">Det.</span></td>
            <td>Agent selects domain-coherent candidates and coins semantic names (0 lexeme tax); <code class="inline">./goya extract</code> &amp; <code class="inline">prune</code> deterministically rewrite the AST and drop <code class="inline">NetSaved &le; 0</code> words, repeating (<code class="inline">t = 0..T</code>) until hitting the <code class="inline">NetSaved &lt; 1</code> fixed-point wall.</td>
          </tr>
          <tr class="highlight-row">
            <td><strong>6. Post-Fixed-Point Algebraic Re-Alignment</strong><br><span style="font-size:0.75rem;color:#6d28d9;">(Outer Loop: Wall &rarr; Step 3)</span></td>
            <td><span class="badge badge-purple">Agent-Driven</span> + <span class="badge badge-blue">inline</span></td>
            <td><em>How Goya escapes syntactic local minima:</em> inspecting the compact fixed-point dictionary reveals near-miss equations (e.g., <code class="inline">(cos,sin)</code> vs. <code class="inline">(sin,cos)</code>, split passes vs. tuple <code class="inline">reduce</code>, 4-corner blends vs. 2D Walsh&ndash;Hadamard). The agent unfreezes blocking words (<code class="inline">./goya inline</code>), aligns the algebra across <code class="inline">@1..@k</code>, re-verifies at <strong>Step 3</strong>, and re-runs the Inner Loop to a lower fixed point&mdash;iterating until convergence.</td>
          </tr>
          <tr>
            <td><strong>7. Auto-Adjoint &amp; GPU Codegen</strong></td>
            <td><span class="badge badge-fast">100% Deterministic</span></td>
            <td>Once converged, <code class="inline">./goya grad</code> synthesizes pure <code class="inline">.goya</code> reverse-mode VJPs via stack duality, and <code class="inline">./goya compile</code> lowers <code class="inline">SymVal</code> pull-arrays to zero-allocation C99 (<code class="inline">-O3</code>) &amp; Apple Metal (<code class="inline">.metal</code>).</td>
          </tr>
        </tbody>
      </table>
    </div>

    <h3>Worked Example &mdash; Unifying 2D Hull Rotation &amp; Complex Wave Phasors (<code class="inline">188 &rarr; 233 &rarr; 106</code> Lexemes &rarr; 9 SSA Registers)</h3>
    <p>
      To see every step on a self-contained hydrodynamics example you can verify by hand, consider three progressive 2D milestones:
      <strong>M1 (<code class="inline">@w1_heel_pts</code>)</strong> rotates hull section vertices <code class="inline">(y, z)</code> by heel angle <code class="inline">&phi;</code>;
      <strong>M2 (<code class="inline">@w2_wave_energy</code>)</strong> modulates complex wave amplitudes <code class="inline">(re, im)</code> by phase shifts <code class="inline">&theta;<sub>m</sub></code> and returns coherent energy <code class="inline">|&Sigma; A<sub>m</sub>e<sup>i&theta;<sub>m</sub></sup>|&sup2;</code>; and
      <strong>M3 (<code class="inline">@w3_wake_field</code>)</strong> reconstructs free-surface wave elevation <code class="inline">&zeta;(x, y) = &Sigma; Re(A<sub>m</sub>e<sup>i(k<sub>x</sub>x + k<sub>y</sub>y)</sup>)</code>.
    </p>

    <div class="diagram-card">
      <div class="viz-title" style="margin-bottom:0.45rem;">Iterative Post-Fixed-Point Staircase on the Worked Example (<code class="inline">188 &rarr; FP#1 135 &rarr; FP#2 122 &rarr; FP#3 106</code>)</div>
      {SVG_WORKED_ESCAPE}
      <div class="diagram-caption">
        Each curved purple transition (<code class="inline">Re-Align #1</code>, <code class="inline">Re-Align #2</code>) starts
        <em>from</em> a converged syntactic fixed point: unfreezing and unifying the algebra temporarily <em>increases</em> raw
        primitive count (<code class="inline">135 &rarr; 197</code>, then <code class="inline">122 &rarr; 233</code>), which no
        monotone greedy compressor can do, before the next deterministic Inner Loop descends to a lower fixed point and faster kernel.
      </div>
    </div>

    <div class="tab-bar" data-tab-group="worked">
      <button class="tab-btn active" onclick="switchTab('worked', 's1', this)">1. Naive Primitives (188 &rarr; 135 Ceiling)</button>
      <button class="tab-btn" onclick="switchTab('worked', 's2', this)">2. Agent Algebraic Alignment (233 &rarr; +86 Span)</button>
      <button class="tab-btn" onclick="switchTab('worked', 's3', this)">3. Extract + Prune Ledger (106 Lexemes)</button>
      <button class="tab-btn" onclick="switchTab('worked', 's4', this)">4. Compiled Metal Shaders (0 Tuple Ops)</button>
    </div>

    <div class="tab-panel active" data-tab-panel="worked:s1">
      <div class="code-compare">
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Stage 1 &middot; naive_raw.goya (Independent Formulas)</span>
            <span class="meta-tag amber">188 lexemes &middot; Per-vertex sin/cos &amp; 2-pass reduce</span>
          </div>
          <pre class="code-body">{hl_goya(WORKED_S1_GOYA)}</pre>
        </div>
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Deterministic CLI &middot; ./goya check &amp; ./goya suggest</span>
            <span class="meta-tag amber">Re-Pair ceiling stuck at 135 lexemes</span>
          </div>
          <pre class="code-body">{hl_cli(WORKED_S1_CLI)}</pre>
        </div>
      </div>
    </div>

    <div class="tab-panel" data-tab-panel="worked:s2">
      <div class="code-compare">
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Stage 2 &middot; unified_raw.goya (Agent SO(2) &cong; U(1) Alignment)</span>
            <span class="meta-tag">233 raw lexemes &middot; Canonical (cos, sin) + tuple reduce</span>
          </div>
          <pre class="code-body">{hl_goya(WORKED_S2_GOYA)}</pre>
        </div>
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Deterministic CLI &middot; ./goya suggest Discovers +86 Span</span>
            <span class="meta-tag emerald">Lookahead floor drops from 135 &rarr; 112 lexemes</span>
          </div>
          <pre class="code-body">{hl_cli(WORKED_S2_CLI)}</pre>
        </div>
      </div>
    </div>

    <div class="tab-panel" data-tab-panel="worked:s3">
      <div class="code-compare">
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Stage 3 &middot; corpus.goya (4 Named Words, @w1 = 6 Lexemes)</span>
            <span class="meta-tag emerald">106 total lexemes (&minus;43.6% vs. naive &middot; 2.25&times; expansion)</span>
          </div>
          <pre class="code-body">{hl_goya(WORKED_S3_GOYA)}</pre>
        </div>
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Deterministic CLI &middot; ./goya extract, prune &amp; stats</span>
            <span class="meta-tag emerald">0 unprofitable words &middot; All NetSaved &ge; +4</span>
          </div>
          <pre class="code-body">{hl_cli(WORKED_S3_CLI)}</pre>
        </div>
      </div>
    </div>

    <div class="tab-panel" data-tab-panel="worked:s4">
      <div class="code-compare">
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Compiled Metal &middot; @w1_heel_pts (`cis [ c_mul ] curry map`)</span>
            <span class="meta-tag emerald">9 flat SSA registers &middot; Hoisted cos/sin &middot; 0 tuple ops</span>
          </div>
          <pre class="code-body">{hl_c_like(WORKED_S4_METAL_W1, METAL_KW, METAL_FN)}</pre>
        </div>
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Compiled Metal &middot; @w3_wake_field (Fused Pull-Array Reduce)</span>
            <span class="meta-tag emerald">Single scalar acc_2 register &middot; Dead-code-eliminated Im()</span>
          </div>
          <pre class="code-body">{hl_c_like(WORKED_S4_METAL_W3, METAL_KW, METAL_FN)}</pre>
        </div>
      </div>
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 5: HEAD-TO-HEAD PERFORMANCE & PARITY BENCHMARKS               -->
  <!-- ===================================================================== -->
  <section id="benchmarks">
    <h2>5. Head-to-Head Benchmark: <code class="inline">Chine</code> (Swift / GCD / MLX-Metal) vs. <code class="inline">Goya</code></h2>
    <p>
      All timings below were measured on the same <strong>Apple M1</strong> (8 CPU cores, 8 GPU cores) after warmup iterations.
      For complete fairness on GPU dispatch overhead, we report <strong>both</strong> Goya&rsquo;s unbatched synchronous host-to-GPU
      round-trip latency (<code class="inline">[cb commit]; [cb waitUntilCompleted];</code> + buffer readback inside the loop, matching
      MLX&rsquo;s synchronous <code class="inline">eval(outs)</code>) and pipelined command-buffer GPU kernel execution time.
    </p>

    <div class="card">
      <div class="viz-title" style="margin-bottom:0.35rem;">End-to-End Pipeline Wall Time (<code class="inline">k1</code> Quadrature + <code class="inline">k3</code> 1,024-Mode Spectrum + <code class="inline">k5</code> 4,096-Point Kelvin Wake)</div>
      <div style="font-size:0.8rem; color:var(--ink-subtle); margin-bottom:0.9rem;">Lower is better (milliseconds per full hydrofoil-craft evaluation on Apple M1)</div>
      <div class="bar-group">
        <div class="bar-row">
          <div class="bar-label">Chine 8-Core GCD CPU (f64)</div>
          <div class="bar-track"><div class="bar-fill chine-cpu" style="width:100%;"></div></div>
          <div class="bar-val">24.96 ms</div>
        </div>
        <div class="bar-row">
          <div class="bar-label">Chine MLX-Metal Hybrid + GCD</div>
          <div class="bar-track"><div class="bar-fill chine-mlx" style="width:75.9%;"></div></div>
          <div class="bar-val">18.95 ms</div>
        </div>
        <div class="bar-row">
          <div class="bar-label">Goya Metal GPU (Sync Round-Trip)</div>
          <div class="bar-track"><div class="bar-fill goya-sync" style="width:9.0%;"></div></div>
          <div class="bar-val">2.25 ms</div>
        </div>
        <div class="bar-row">
          <div class="bar-label">Goya Metal GPU (Pipelined Kernel)</div>
          <div class="bar-track"><div class="bar-fill goya-gpu" style="width:7.2%;"></div></div>
          <div class="bar-val">1.80 ms</div>
        </div>
      </div>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Workload (256 Panels, 32 Wakes, 1,024 Modes, 4,096 Pts)</th>
            <th class="num">Chine 8-Core GCD<br>(Swift -O, f64)</th>
            <th class="num">Chine MLX-Metal<br>(GPU + GCD)</th>
            <th class="num">Goya 1-Core C99<br>(clang -O3, f32)</th>
            <th class="num">Goya Metal Sync<br>(commit + wait)</th>
            <th class="num">Goya Metal GPU<br>(Kernel Time)</th>
            <th class="num">Goya Speedup<br>vs. Best Chine</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>k1: 3D Quad 3&times;3 GL Quadrature</strong><br><span style="font-size:0.78rem;color:var(--ink-subtle);">256 curved panels &rarr; 2,304 surface nodes &amp; Jacobians</span></td>
            <td class="num">0.0927 ms<br><span style="font-size:0.75rem;color:var(--ink-subtle);">1-core Swift</span></td>
            <td class="num">&mdash;<br><span style="font-size:0.75rem;color:var(--ink-subtle);">CPU in Chine</span></td>
            <td class="num"><strong>0.0079 ms</strong><br><span style="font-size:0.75rem;color:var(--ink-subtle);">32.2M panels/s</span></td>
            <td class="num">0.160 ms</td>
            <td class="num"><strong>0.0053 ms</strong><br><span style="font-size:0.75rem;color:var(--ink-subtle);">48.4M panels/s</span></td>
            <td class="num"><span class="badge badge-fast">11.7&times; (1-core C99)</span><br><span class="badge badge-blue">17.5&times; (GPU)</span></td>
          </tr>
          <tr>
            <td><strong>k3: 3D Body + Lifting-Wake Kochin Spectrum</strong><br><span style="font-size:0.78rem;color:var(--ink-subtle);">2,304 GL nodes + 32 wakes &times; 1,024 wave modes</span></td>
            <td class="num">9.653 ms<br><span style="font-size:0.75rem;color:var(--ink-subtle);">106k modes/s</span></td>
            <td class="num">3.640 ms<br><span style="font-size:0.75rem;color:var(--ink-subtle);">281k modes/s</span></td>
            <td class="num">33.876 ms<br><span style="font-size:0.75rem;color:var(--ink-subtle);">1 CPU core</span></td>
            <td class="num"><strong>1.345 ms</strong><br><span style="font-size:0.75rem;color:var(--ink-subtle);">761k modes/s</span></td>
            <td class="num"><strong>1.181 ms</strong><br><span style="font-size:0.75rem;color:var(--ink-subtle);">867k modes/s</span></td>
            <td class="num"><span class="badge badge-fast">3.08&times; vs. MLX</span><br><span class="badge badge-blue">8.17&times; vs. CPU</span></td>
          </tr>
          <tr>
            <td><strong>k5: 2D Kelvin Ship-Wake Elevation Field</strong><br><span style="font-size:0.78rem;color:var(--ink-subtle);">1,024 modes &times; 4,096 pts = 4.19M wave phasors</span></td>
            <td class="num">15.309 ms<br><span style="font-size:0.75rem;color:var(--ink-subtle);">274M phasors/s</span></td>
            <td class="num">&mdash;<br><span style="font-size:0.75rem;color:var(--ink-subtle);">CPU in Chine</span></td>
            <td class="num">69.405 ms<br><span style="font-size:0.75rem;color:var(--ink-subtle);">1 CPU core</span></td>
            <td class="num"><strong>0.900 ms</strong><br><span style="font-size:0.75rem;color:var(--ink-subtle);">4.66B phasors/s</span></td>
            <td class="num"><strong>0.609 ms</strong><br><span style="font-size:0.75rem;color:var(--ink-subtle);">6.89B phasors/s</span></td>
            <td class="num"><span class="badge badge-fast">17.0&times; (sync)</span><br><span class="badge badge-blue">25.2&times; (GPU)</span></td>
          </tr>
          <tr class="highlight-row">
            <td><strong>End-to-End Total (k1 + k3 + k5)</strong></td>
            <td class="num">24.963 ms</td>
            <td class="num">18.949 ms</td>
            <td class="num">103.289 ms</td>
            <td class="num">2.253 ms</td>
            <td class="num">1.795 ms</td>
            <td class="num"><span class="badge badge-fast">8.4&times; &ndash; 10.6&times;</span></td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="callout emerald">
      <strong>32-Bit GPU Numerical Accuracy:</strong> Across all 1,024 complex wave modes and 4,096 free-surface elevation points,
      Goya&rsquo;s compiled Metal shaders agree with the 64-bit reference oracle to <strong>1.18&times;10<sup>&minus;6</sup></strong>
      relative spectrum error, <strong>4.89&times;10<sup>&minus;9</sup> m</strong> RMS free-surface elevation error, and
      <strong>40.192662 N vs. 40.192648 N</strong> Havelock wave-making resistance (<strong>3.49&times;10<sup>&minus;7</sup></strong> relative error).
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 6: CODE SIZE & MDL COMPRESSION TRAJECTORY                     -->
  <!-- ===================================================================== -->
  <section id="compression">
    <h2>6. Codebase Size &amp; MDL Dictionary Growth (<code class="inline">K1 &rarr; K5</code>)</h2>
    <p>
      In <code class="inline">Chine</code>, accelerating body panels on Metal required maintaining two separate implementations
      of the physics: 608 lines of 64-bit Swift/GCD in <code class="inline">Kochin.swift</code> plus 230 lines of MLX host buffer
      packing and an embedded Metal C++ shader string in <code class="inline">MetalPanelKernels.swift</code> (<strong>6,332 syntactic tokens</strong> total).
      In <code class="inline">Goya</code>, a single <strong>51-SLOC / 1,011-lexeme</strong> specification compiles to both C99 and Metal.
    </p>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Step</th>
            <th>Milestone Added</th>
            <th class="num">Dict Words</th>
            <th class="num">Dict Lexemes</th>
            <th class="num">Entrypoints</th>
            <th class="num">Compressed Total</th>
            <th class="num">Expanded Primitives</th>
            <th class="num">Expansion Factor</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>K1</strong></td>
            <td><code class="inline">@k1_quad_gauss9</code> (3D curved quad 9-pt GL quadrature)</td>
            <td class="num">14</td>
            <td class="num">143</td>
            <td class="num">137</td>
            <td class="num"><strong>280</strong></td>
            <td class="num">825</td>
            <td class="num"><span class="badge badge-blue">2.95&times; (33.9%)</span></td>
          </tr>
          <tr>
            <td><strong>K2</strong></td>
            <td><code class="inline">@k2_hollow_and_segment</code> (transom hollow + 3D wake transform)</td>
            <td class="num">21</td>
            <td class="num">197</td>
            <td class="num">287</td>
            <td class="num"><strong>484</strong></td>
            <td class="num">1,275</td>
            <td class="num"><span class="badge badge-blue">2.63&times; (38.0%)</span></td>
          </tr>
          <tr>
            <td><strong>K3</strong></td>
            <td><code class="inline">@k3_kochin_spectrum</code> (parallel body + wake spectrum kernel)</td>
            <td class="num">32</td>
            <td class="num">403</td>
            <td class="num">415</td>
            <td class="num"><strong>818</strong></td>
            <td class="num">2,866</td>
            <td class="num"><span class="badge badge-blue">3.50&times; (28.5%)</span></td>
          </tr>
          <tr>
            <td><strong>K4</strong></td>
            <td><code class="inline">@k4_wave_resistance</code> (Havelock wave-making resistance R<sub>W</sub>)</td>
            <td class="num">41</td>
            <td class="num">677</td>
            <td class="num">209</td>
            <td class="num"><strong>886</strong></td>
            <td class="num">4,555</td>
            <td class="num"><span class="badge badge-fast">5.14&times; (19.5%)</span></td>
          </tr>
          <tr class="highlight-row">
            <td><strong>K5</strong></td>
            <td><code class="inline">@k5_kelvin_wake</code> (parallel 2D Kelvin free-surface wake field)</td>
            <td class="num">46</td>
            <td class="num">712</td>
            <td class="num">299</td>
            <td class="num"><strong>1,011</strong></td>
            <td class="num">5,058</td>
            <td class="num"><span class="badge badge-fast">5.00&times; (20.0%)</span></td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="callout">
      <strong>Notice Milestone K4 (+68 net lexemes for +1,689 expanded primitives):</strong> When <code class="inline">@k4_wave_resistance</code>
      was revealed, entrypoint lexemes actually <em>dropped</em> from 415 to 209 because the agent factored the entire 3D panel+wake
      Fourier&ndash;Laplace evaluator into <code class="inline">kochin_mode</code> (<code class="inline">NetSaved = +206</code>), shrinking
      <code class="inline">@k3_kochin_spectrum</code> to just <strong>8 lexemes</strong>.
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 7: SIDE-BY-SIDE SOURCE CODE EXAMPLES                          -->
  <!-- ===================================================================== -->
  <section id="code-examples">
    <h2>7. Side-by-Side Source Code Examples &amp; Architectural Insights</h2>

    <!-- EXAMPLE 1: K1 -->
    <h3>Example A &mdash; 3D Curved Quad 3&times;3 Gauss&ndash;Legendre Quadrature (<code class="inline">k1</code>: 11.7&times; Single-Core Speedup)</h3>
    <p>
      Why did Goya&rsquo;s single-core C99 code evaluate 256 curved 3D quadrilateral panels in <strong>7.9 &mu;s</strong> compared to
      Chine&rsquo;s <strong>92.7 &mu;s</strong> in optimized Swift (<code class="inline">-O</code>)? Aside from eliminating heap-allocated
      nested arrays (<code class="inline">[[Vec3]]</code>), <strong>MDL lexeme pressure caused the agent to invent a better algorithm</strong>:
      instead of evaluating four bilinear shape functions <code class="inline">n0..n3</code> and eight tangent derivatives at every Gauss point
      (12 vector scales + 9 vector adds per point), the agent transformed the 4 quad corners once via a <strong>2D Walsh&ndash;Hadamard basis</strong>
      (<code class="inline">v3_sum_diff</code> + <code class="inline">pair_map</code>), reducing each of the 9 Gauss points to four register
      fused multiply-adds (<code class="inline">v3_fma2</code>).
    </p>
    <div class="code-compare">
      <div class="code-pane">
        <div class="code-head">
          <span class="lang-tag">Chine &middot; Swift (Kochin.swift)</span>
          <span class="meta-tag amber">55 lines &middot; 92.7 &mu;s (CPU)</span>
        </div>
        <pre class="code-body">{hl_c_like(EX1_CHINE_K1, SWIFT_KW, SWIFT_TYPES)}</pre>
      </div>
      <div class="code-pane">
        <div class="code-head">
          <span class="lang-tag">Goya &middot; Concatenative SOACs (kochin.goya)</span>
          <span class="meta-tag emerald">103 lexemes &middot; 7.9 &mu;s C99 / 5.3 &mu;s Metal</span>
        </div>
        <pre class="code-body">{hl_goya(EX1_GOYA_K1)}</pre>
      </div>
    </div>

    <!-- EXAMPLE 2: K2 -->
    <h3>Example B &mdash; Transom Hollow &amp; Removable-Singularity 3D Wake-Segment Transform (<code class="inline">k2</code>)</h3>
    <p>
      A lifting hydrofoil&rsquo;s trailing-edge wake sheet contributes a singular Fourier&ndash;Laplace segment integral
      <code class="inline">(exp(w_B) - exp(w_A)) / (w_B - w_A)</code> that must smoothly switch to a midpoint Taylor expansion
      when <code class="inline">|w_B - w_A|&sup2; &lt; 10&#8315;&#8308;</code>, evaluated at both starboard/port conjugate wave angles
      (<code class="inline">sign = +1</code> and <code class="inline">sign = &minus;1</code>). Where Swift calls
      <code class="inline">segmentPhaseTransform</code> twice with named scalar coordinates, Goya lifts complex arithmetic onto
      nested register pairs (<code class="inline">cis</code>, <code class="inline">c_exp</code>, <code class="inline">c_mul</code>)
      and maps simultaneously across <code class="inline">1.0 -1.0 pair</code> via <code class="inline">pair_with</code>.
    </p>
    <div class="code-compare">
      <div class="code-pane">
        <div class="code-head">
          <span class="lang-tag">Chine &middot; Swift (Kochin.swift)</span>
          <span class="meta-tag amber">43 lines &middot; Imperative branches</span>
        </div>
        <pre class="code-body">{hl_c_like(EX2_CHINE_K2, SWIFT_KW, SWIFT_TYPES)}</pre>
      </div>
      <div class="code-pane">
        <div class="code-head">
          <span class="lang-tag">Goya &middot; Point-Free Complex Pairs (kochin.goya)</span>
          <span class="meta-tag emerald">Branchless tuple select &middot; Simultaneous &plusmn;sign</span>
        </div>
        <pre class="code-body">{hl_goya(EX2_GOYA_K2)}</pre>
      </div>
    </div>

    <!-- EXAMPLE 3: K3 (3-WAY TABBED / SIDE-BY-SIDE) -->
    <h3>Example C &mdash; 3D Body + Lifting-Wake Kochin Spectrum (<code class="inline">k3</code>: 3.08&times; Faster Than Chine MLX-Metal)</h3>
    <p>
      In <code class="inline">Chine</code>, <code class="inline">kochinSpectrumHybrid</code> only ported body panels to an
      <code class="inline">MLXFast.metalKernel</code> string, allocating 5 <code class="inline">MLXArray</code> tensors per call,
      copying 4 output arrays back to Swift, and falling back to CPU <code class="inline">DispatchQueue.concurrentPerform</code>
      for the 32 lifting-foil wake segments (<strong>3.64 ms</strong>). In <code class="inline">Goya</code>, the 8-lexeme
      <code class="inline">@k3_kochin_spectrum</code> compiles <em>both</em> the 2,304 body-panel GL nodes and all 32 lifting wakes
      into a <strong>single zero-allocation 282-line Apple Metal compute kernel</strong> running in <strong>1.18 ms</strong>.
    </p>

    <div class="tab-bar" data-tab-group="k3">
      <button class="tab-btn active" onclick="switchTab('k3', 'compare', this)">Side-by-Side: Chine MLX vs. Goya</button>
      <button class="tab-btn" onclick="switchTab('k3', 'metal', this)">Compiled Output: generated_k3_kochin.metal (282 lines)</button>
    </div>

    <div class="tab-panel active" data-tab-panel="k3:compare">
      <div class="code-compare">
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Chine &middot; Swift + Embedded MSL (MetalPanelKernels.swift)</span>
            <span class="meta-tag amber">230 lines &middot; 3.64 ms (GPU panels + CPU wakes)</span>
          </div>
          <pre class="code-body">{hl_c_like(EX3_CHINE_K3, SWIFT_KW, SWIFT_TYPES)}</pre>
        </div>
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Goya &middot; Unified Body + Wake Source (kochin.goya)</span>
            <span class="meta-tag emerald">8-lexeme entrypoint &middot; 1.18 ms fused Metal GPU</span>
          </div>
          <pre class="code-body">{hl_goya(EX3_GOYA_K3)}</pre>
        </div>
      </div>
    </div>

    <div class="tab-panel" data-tab-panel="k3:metal">
      <div class="code-pane" style="margin-bottom:1.75rem;">
        <div class="code-head">
          <span class="lang-tag">Goya Compiler Output &middot; goya_kochin/generated_k3_kochin.metal (Excerpt)</span>
          <span class="meta-tag">0 heap/stack arrays &middot; Pure SSA registers &middot; 1,024 GPU threads</span>
        </div>
        <pre class="code-body">{hl_c_like(EX3_METAL_K3, METAL_KW, METAL_FN)}</pre>
      </div>
    </div>

    <!-- EXAMPLE 4: K5 -->
    <h3>Example D &mdash; 2D Kelvin Ship-Wake Field &amp; Target-Aware Pull-Array Fusion (<code class="inline">k5</code>: 25.2&times; Faster)</h3>
    <p>
      In <code class="inline">@k5_kelvin_wake</code>, the program zips <code class="inline">spectrum</code> and
      <code class="inline">sigma_weights</code> through <code class="inline">wave_disp</code> and <code class="inline">sym_fold</code>
      before mapping across the 4,096 <code class="inline">xy_points</code>. When compiling to <strong>C99 (<code class="inline">TargetC</code>)</strong>,
      Goya materializes that 1,024-mode table once in L1 cache outside the 4,096-point loop (hoisting 1,024 <code class="inline">sqrt</code>/<code class="inline">exp</code>
      calls). When compiling to <strong>Apple Metal (<code class="inline">TargetMetal</code>)</strong>, materializing 6,144 floats inside
      every GPU thread would spill 24 KB/thread to DRAM (3.42 ms); Goya&rsquo;s target-aware pull-array rule keeps curried arrays
      <code class="inline">&gt; 64</code> floats lazy on GPU, fusing mode dispersion directly into the per-point register reduction loop
      and cutting GPU execution to <strong>0.609 ms</strong> (<strong>6.89 billion complex wave-phasors/sec</strong>).
    </p>

    <div class="tab-bar" data-tab-group="k5">
      <button class="tab-btn active" onclick="switchTab('k5', 'compare', this)">Side-by-Side: Chine GCD vs. Goya</button>
      <button class="tab-btn" onclick="switchTab('k5', 'metal', this)">Compiled Output: generated_k5_kelvin.metal (103 lines)</button>
      <button class="tab-btn" onclick="switchTab('k5', 'hydro', this)">Bonus: Goya Zero-Copy Views in 2-DOF Hydrostatics</button>
    </div>

    <div class="tab-panel active" data-tab-panel="k5:compare">
      <div class="code-compare">
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Chine &middot; 8-Core GCD CPU (Kochin.swift)</span>
            <span class="meta-tag amber">15.31 ms &middot; 268k field pts/sec</span>
          </div>
          <pre class="code-body">{hl_c_like(EX4_CHINE_K5, SWIFT_KW, SWIFT_TYPES)}</pre>
        </div>
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Goya &middot; Pull-Array GPU Kernel (kochin.goya)</span>
            <span class="meta-tag emerald">118 lexemes &middot; 0.61 ms GPU (6.73M pts/sec)</span>
          </div>
          <pre class="code-body">{hl_goya(EX4_GOYA_K5)}</pre>
        </div>
      </div>
    </div>

    <div class="tab-panel" data-tab-panel="k5:metal">
      <div class="code-pane" style="margin-bottom:1.75rem;">
        <div class="code-head">
          <span class="lang-tag">Goya Compiler Output &middot; goya_kochin/generated_k5_kelvin.metal (Excerpt)</span>
          <span class="meta-tag">Zero per-thread array spills &middot; 5.6&times; faster than materialized local array</span>
        </div>
        <pre class="code-body">{hl_c_like(EX4_METAL_K5, METAL_KW, METAL_FN)}</pre>
      </div>
    </div>

    <div class="tab-panel" data-tab-panel="k5:hydro">
      <div class="code-pane" style="margin-bottom:1.75rem;">
        <div class="code-head">
          <span class="lang-tag">Goya 2-DOF Hydrostatics &middot; goya_hydro/hydrostatics.goya (Green&rsquo;s Theorem via Cyclic Rotate)</span>
          <span class="meta-tag emerald">27.8&times; compression &middot; 3.28M 2-DOF equilibrium solves/sec on Apple M1</span>
        </div>
        <pre class="code-body">{hl_goya(EX0_GOYA_HYDRO)}</pre>
      </div>
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 8: COMPLETE 51-SLOC / 1,011-LEXEME GOYA SOURCE                -->
  <!-- ===================================================================== -->
  <section id="full-source">
    <h2>8. Complete 51-Line <code class="inline">kochin.goya</code> Hydrodynamics Engine (1,011 Lexemes)</h2>
    <p>
      Below is the entire MDL-compressed Goya source file implementing all five hydrodynamics milestones
      (<code class="inline">@k1_quad_gauss9</code> through <code class="inline">@k5_kelvin_wake</code>). Every one of the
      46 dictionary words strictly earns positive lexeme savings (<code class="inline">NetSaved &ge; +1</code> after
      <code class="inline">./goya prune</code>), expanding <strong>5.0&times;</strong> to 5,058 primitive operations.
    </p>
    <div class="code-pane">
      <div class="code-head">
        <span class="lang-tag">goya_kochin/kochin.goya &mdash; Full Corpus (46 Dictionary Words + 5 Entrypoints)</span>
        <span class="meta-tag emerald">712 dict + 299 entry = 1,011 lexemes (expanded: 5,058)</span>
      </div>
      <pre class="code-body">{hl_goya(kochin_goya_src)}</pre>
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 9: REVERSE-MODE DIFFERENTIABLE GOYA & 3D HULL OPTIMIZATION    -->
  <!-- ===================================================================== -->
  <section id="adjoint-opt">
    <h2>9. Reverse-Mode Differentiable Goya (<code class="inline">./goya grad</code>) &amp; 3D Wave-Cancellation Hull Optimization</h2>
    <p>
      Because concatenative programs have no named variables or mutable aliasing, <strong>Reverse-Mode Automatic Differentiation
      is an algebraic involution on the language itself</strong>: composition reverses <code class="inline">(f g)&dagger; = g&dagger; f&dagger;</code>,
      fan-out becomes addition <code class="inline">dup&dagger; = +</code>, addition becomes fan-out <code class="inline">+&dagger; = dup</code>,
      discarding becomes zero <code class="inline">drop&dagger; = 0</code>, <code class="inline">swap&dagger; = swap</code>,
      <code class="inline">pair&dagger; = unpair</code>, <code class="inline">([Q] dip)&dagger; = [Q&dagger;] dip</code>, and
      <code class="inline">shift3d(d)&dagger; = shift3d(&minus;d)</code>. We built <code class="inline">./goya grad</code>
      (<code class="inline">pkg/goya/grad.go</code>), which defunctionalizes higher-order quotations and differentiates
      <code class="inline">.goya</code> programs <em>into pure <code class="inline">.goya</code> programs</em> with unboxed
      register-tuple tapes (<code class="inline">SROA</code>)&mdash;<strong>zero lines of hand-written derivative code</strong>.
    </p>
    <div class="callout emerald">
      <strong>Emergent Discovery &mdash; MDL Compression Rediscovers the Rules of Calculus:</strong>
      Differentiating the full 3D curved-quad Gauss&ndash;Legendre quadrature, diagonal cross-product normal/area source/doublet
      projection, 1,024-mode Kochin spectrum, and Havelock wave-drag integral expands to <strong>16,502 primitive lexemes</strong>.
      Running <code class="inline">./goya repair</code> compresses the combined primal + reverse-mode adjoint engine <strong>5.55&times;
      down to 2,972 lexemes</strong> (156 lines, 0 unprofitable words) and <em>spontaneously extracts</em> the product rule
      (<code class="inline">mul_fwd_tape</code> / <code class="inline">mul_bwd_pair</code>), branch-mask routing
      (<code class="inline">select_fwd_tape</code>), reverse SOAC unzipping (<code class="inline">zip_unzip_bwd</code>),
      and the self-adjoint 2D Walsh&ndash;Hadamard bilinear butterfly!
    </div>

    <div class="card" style="margin-bottom:1.25rem; overflow-x:auto;">
      <div class="viz-title" style="margin-bottom:0.65rem;">Head-to-Head 3D Mesh Gradient Benchmark: <code class="inline">Chine</code> Forward-Mode <code class="inline">Dual3</code> vs. <code class="inline">Goya</code> Reverse-Mode Metal GPU (256 Curved Panels = 3,072 3D Vertex Coordinates, ~1,024 Modes)</div>
      <table class="bench-table">
        <thead>
          <tr>
            <th>Gradient Workload / Metric</th>
            <th>Chine <code class="inline">KochinAD.swift</code> (<code class="inline">Dual3</code>)</th>
            <th>Goya <code class="inline">kochin_ad.goya</code> (Reverse AD)</th>
            <th>Speedup / Advantage</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>Hand-Written AD Source Code</strong></td>
            <td>2,144 SLOC (<code class="inline">KochinAD</code> + <code class="inline">ADPrimitives</code>)</td>
            <td><strong>0 SLOC</strong> (<code class="inline">./goya grad</code> auto-synthesized)</td>
            <td><span class="badge-win">Zero manual AD</span></td>
          </tr>
          <tr>
            <td><strong>Combined Primal + AD Source</strong></td>
            <td>2,913 SLOC (~24,000 tokens)</td>
            <td><strong>156 lines (2,972 lexemes)</strong></td>
            <td><span class="badge-win">~8.1&times; smaller</span></td>
          </tr>
          <tr>
            <td><strong>3 Global Shape DOFs</strong> (1 <code class="inline">Dual3</code> pass, 8-core GCD)</td>
            <td>14.919 ms (1-core: 62.70 ms)</td>
            <td><strong>10.104 ms</strong> (returns all 3,072 DOFs!)</td>
            <td><span class="badge-win">1.48&times; faster</span></td>
          </tr>
          <tr>
            <td><strong>66 Global Hull+Foil Shape DOFs</strong> (22 <code class="inline">Dual3</code> passes, 8c)</td>
            <td>328.227 ms (1-core: 1,379.4 ms)</td>
            <td><strong>10.104 ms</strong> (Apple M1 Metal GPU)</td>
            <td><span class="badge-win">32.5&times; faster</span></td>
          </tr>
          <tr>
            <td><strong>All 3,072 3D Vertex Partials</strong> (8-core sparse <code class="inline">panelIsMoving</code>)</td>
            <td>7,712.9 ms (1,024 <code class="inline">Dual3</code> passes)</td>
            <td><strong>10.104 ms</strong> (1-core C99: 105.29 ms)</td>
            <td><span class="badge-win">763&times; faster GPU</span></td>
          </tr>
          <tr>
            <td><strong>All 3,072 3D Vertex Partials</strong> (8-core dense tangent basis)</td>
            <td>15,277.5 ms (1,024 <code class="inline">Dual3</code> passes)</td>
            <td><strong>10.104 ms</strong> (max FD64 err: 2.55&times;10<sup>&minus;7</sup>)</td>
            <td><span class="badge-win">1,512&times; faster GPU</span></td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="viz-grid">
      <div class="card">
        <div class="viz-header">
          <div class="viz-title">Wave-Cancellation Kelvin Wake Comparison &mdash; Baseline (40.19 N) vs. Optimized (28.80 N)</div>
          <div class="viz-controls">
            <select id="ad-wake-mode" style="font-size:0.8rem; padding:0.2rem 0.45rem; border-radius:6px; border:1px solid #cbd5e1;">
              <option value="opt" selected>Optimized Craft Wake (28.80 N, &minus;28.35%)</option>
              <option value="init">Baseline Craft Wake (40.19 N)</option>
              <option value="diff">Wave Cancellation &Delta;&zeta; = &zeta;_opt &minus; &zeta;_base</option>
            </select>
          </div>
        </div>
        <canvas id="ad-wake-canvas" class="physics-canvas" width="680" height="360"></canvas>
        <div class="viz-footer">
          <span>Cyan dashed: baseline WL &middot; Emerald solid: wave-cancelled WL</span>
          <span id="ad-wake-readout">Hover wake to compare &zeta;_base vs. &zeta;_opt</span>
        </div>
      </div>

      <div class="card">
        <div class="viz-header">
          <div class="viz-title">Constant-Volume Adjoint L-BFGS (&nabla; &equiv; 1.777506 m&sup3;) &amp; Hull Beam y(x)</div>
          <div class="viz-controls">
            <span><strong>&minus;28.35% R<sub>W</sub></strong> &middot; |&Delta;&nabla;| = 6.7&times;10<sup>&minus;16</sup> m&sup3;</span>
          </div>
        </div>
        <canvas id="ad-opt-canvas" class="physics-canvas" width="500" height="360"></canvas>
        <div class="viz-footer">
          <span>Top: R<sub>W</sub> L-BFGS descent (40 shape modes)</span>
          <span>Bottom: Waterline &amp; bow-cheek beam y(x)</span>
        </div>
      </div>
    </div>

    <div class="tab-bar" data-tab-group="ad" style="margin-top:1.25rem;">
      <button class="tab-btn active" onclick="switchTab('ad', 'compare', this)">Chine Forward Dual3 vs. Goya Auto-Adjoint</button>
      <button class="tab-btn" onclick="switchTab('ad', 'metal', this)">Compiled GPU Adjoint: generated_ad2_vertex_grad.metal (976 lines)</button>
      <button class="tab-btn" onclick="switchTab('ad', 'full', this)">Full 156-Line kochin_ad.goya (2,972 Lexemes)</button>
    </div>

    <div class="tab-panel active" data-tab-panel="ad:compare">
      <div class="code-compare">
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Chine &middot; Hand-Written Generic Forward AD (KochinAD.swift)</span>
            <span class="meta-tag amber">2,144 AD SLOC &middot; 7.71s&ndash;15.28s for 3,072 partials</span>
          </div>
          <pre class="code-body">{hl_c_like(EX5_CHINE_AD, SWIFT_KW, SWIFT_TYPES)}</pre>
        </div>
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Goya &middot; Source-to-Source Reverse AD (./goya grad + Re-Pair)</span>
            <span class="meta-tag emerald">0 manual AD lines &middot; 10.10 ms GPU for all 3,072 partials</span>
          </div>
          <pre class="code-body">{hl_goya(EX5_GOYA_AD)}</pre>
        </div>
      </div>
    </div>

    <div class="tab-panel" data-tab-panel="ad:metal">
      <div class="code-pane" style="margin-bottom:1.5rem;">
        <div class="code-head">
          <span class="lang-tag">Goya Compiler Output &middot; goya_ad/generated_ad2_vertex_grad.metal (Excerpt)</span>
          <span class="meta-tag">256 GPU threads &middot; Zero global atomics &middot; Register-resident 41-float cotangent accumulator</span>
        </div>
        <pre class="code-body">{hl_c_like(EX5_METAL_AD2, METAL_KW, METAL_FN)}</pre>
      </div>
    </div>

    <div class="tab-panel" data-tab-panel="ad:full">
      <div class="code-pane" style="margin-bottom:1.5rem;">
        <div class="code-head">
          <span class="lang-tag">goya_ad/kochin_ad.goya &mdash; Complete Primal + Auto-Differentiated Adjoint Corpus (152 Words)</span>
          <span class="meta-tag emerald">2,972 lexemes (5.55&times; compressed from 16,502 primitives)</span>
        </div>
        <pre class="code-body" style="max-height:440px; overflow-y:auto;">{hl_goya(kochin_ad_src)}</pre>
      </div>
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 10: 3D GPU LBM D3Q19 + SPALART-ALLMARAS URANS (Re = 10^6)     -->
  <!-- ===================================================================== -->
  <section id="urans-3d">
    <h2>10. 3D GPU Lattice&ndash;Boltzmann D3Q19 + Spalart&ndash;Allmaras Unsteady RANS (<em>Re</em> = 10<sup>6</sup>, 321.7 MLUPS in 64 Lines)</h2>
    <p>
      To push Goya from potential-flow boundary integrals into full <strong>3D viscous turbulent CFD</strong>, we added one
      33rd primitive&mdash;<code class="inline">shift3d</code> (a zero-copy 3D cyclic pull-array view with lazy single-component
      immutable buffer loads)&mdash;plus a GPU-resident <code class="inline">MTLBuffer</code> ping-pong time-stepper
      (<code class="inline">sim_metal</code>), and wrote a complete <strong>3D Regularized D3Q19 Lattice&ndash;Boltzmann +
      Spalart&ndash;Allmaras One-Equation Eddy-Viscosity Unsteady RANS</strong> solver (<code class="inline">goya_urans/urans.goya</code>).
    </p>
    <p>
      By grouping opposite D3Q19 lattice velocities into pairs <code class="inline">(f_plus, f_minus)</code> inside a nested
      register tuple <code class="inline">(f0, (Axis6, Edge12))</code>, <strong>3D kinetic streaming, solid-wall no-slip bounce-back,
      2nd-order Hermite ghost-mode regularization (<code class="inline">&Pi;<sup>neq</sup></code>), and 3D 6-neighbor Spalart&ndash;Allmaras
      upwind/diffusion PDE stencils all share the exact same 3-tuple combinator vocabulary</strong>
      (<code class="inline">tuple3_map</code>, <code class="inline">tuple3_zip</code>, <code class="inline">split_mass_mom3</code>,
      <code class="inline">seq_dip2</code>). The entire 5-milestone 3D turbulent CFD solver compresses <strong>7.30&times;</strong>
      into <strong>64 SLOC / 1,430 lexemes</strong> (expanding <strong>20.86&times;</strong> on <code class="inline">@u4_d3q19_sa_urans_step</code>)
      and sustains <strong>321.71 MLUPS</strong> (<strong>54.05 GB/s = 79.2% of the Apple M1&rsquo;s theoretical DRAM bandwidth roofline</strong>)
      across a <strong>96 &times; 48 &times; 48 = 221,184-cell</strong> (4.42M DOFs/step) 3D pitched NACA-4415 cambered hydrofoil
      (&alpha; = 14&deg;) + vertical surface-piercing NACA-0012 T-strut at <strong><em>Re</em> = 1.0 &times; 10<sup>6</sup></strong>!
    </p>

    <div class="card" style="margin-bottom:1.25rem; overflow-x:auto;">
      <div class="viz-title" style="margin-bottom:0.65rem;">Apple M1 3D D3Q19 + Spalart&ndash;Allmaras URANS Throughput &amp; Conservation (96&times;48&times;48 = 221,184 Cells, 4,423,680 DOFs/Step, <em>Re</em> = 10<sup>6</sup>)</div>
      <table class="bench-table">
        <thead>
          <tr>
            <th>Backend / Verification Metric</th>
            <th>Latency / Step</th>
            <th>Throughput (MLUPS)</th>
            <th>Sustained DRAM BW / Accuracy</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>Goya Single-Core C99 (<code class="inline">clang -O3 -ffast-math</code>)</strong></td>
            <td>11.4254 ms</td>
            <td>19.36 MLUPS</td>
            <td>3.25 GB/s (1.00&times; baseline)</td>
          </tr>
          <tr>
            <td><strong>Goya Apple M1 Metal GPU (<code class="inline">sim_metal</code>, 1,800 steps in 1.24 s)</strong></td>
            <td><strong>0.6875 ms</strong></td>
            <td><strong>321.71 MLUPS</strong></td>
            <td><span class="badge-win">54.05 GB/s (79.2% M1 roofline &middot; 16.62&times; CPU)</span></td>
          </tr>
          <tr>
            <td><strong>25-Step C99 vs. Metal GPU Trajectory Parity (4.42M floats)</strong></td>
            <td colspan="2">Max |f<sub>C99</sub> &minus; f<sub>Metal</sub>| = <strong>4.172 &times; 10<sup>&minus;7</sup></strong></td>
            <td><span class="badge-win">Mass drift &lt; 0.030% &middot; Peak &nu;<sub>t</sub>/&nu;<sub>0</sub> = 7,993&times;</span></td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="viz-grid">
      <div class="card">
        <div class="viz-header">
          <div class="viz-title">Mid-Semispan Plane (x&ndash;z, y=17) &mdash; Stalled &alpha;=14&deg; NACA-4415 Hydrofoil at t=1,800</div>
          <div class="viz-controls">
            <select id="urans-field-mode" style="font-size:0.8rem; padding:0.2rem 0.45rem; border-radius:6px; border:1px solid #cbd5e1;">
              <option value="speed" selected>Velocity Magnitude |u| / U&infin;</option>
              <option value="eddy">SA Turbulent Eddy Viscosity log10(1 + &nu;_t / &nu;_0)</option>
              <option value="vort">Vorticity &omega; &middot; (C / U&infin;)</option>
            </select>
          </div>
        </div>
        <canvas id="urans-mid-canvas" class="physics-canvas" width="680" height="360"></canvas>
        <div class="viz-footer">
          <span>Suction-side acceleration, separated shear layer &amp; turbulent wake</span>
          <span id="urans-mid-readout">Hover x&ndash;z slice to inspect flow</span>
        </div>
      </div>

      <div class="card">
        <div class="viz-header">
          <div class="viz-title">Downstream Cross-Wake Plane (y&ndash;z, x=50) &mdash; Twin Wingtip Vortices + T-Strut</div>
          <div class="viz-controls">
            <span>0.5C aft of TE &middot; 3D Tip Rollup</span>
          </div>
        </div>
        <canvas id="urans-wake-canvas" class="physics-canvas" width="500" height="360"></canvas>
        <div class="viz-footer">
          <span>Dashed outline: projected foil + vertical T-strut</span>
          <span id="urans-wake-readout">Hover y&ndash;z wake plane</span>
        </div>
      </div>
    </div>

    <div class="tab-bar" data-tab-group="urans" style="margin-top:1.25rem;">
      <button class="tab-btn active" onclick="switchTab('urans', 'goya', this)">Complete 64-Line urans.goya Solver (1,430 Lexemes, 7.3&times; MDL)</button>
      <button class="tab-btn" onclick="switchTab('urans', 'metal', this)">Compiled GPU Shader: generated_u4_urans.metal (792 Lines, Zero Spills)</button>
    </div>

    <div class="tab-panel active" data-tab-panel="urans:goya">
      <div class="code-pane">
        <div class="code-head">
          <span class="lang-tag">goya_urans/urans.goya &mdash; Complete 3D D3Q19 Regularized LBM + Spalart&ndash;Allmaras URANS Corpus (58 Words + 5 Entrypoints)</span>
          <span class="meta-tag emerald">1,430 lexemes (expanded: 10,443 &middot; @u4 expands 20.86&times;)</span>
        </div>
        <pre class="code-body">{hl_goya(urans_goya_src)}</pre>
      </div>
    </div>

    <div class="tab-panel" data-tab-panel="urans:metal">
      <div class="code-pane">
        <div class="code-head">
          <span class="lang-tag">Goya Compiler Output &middot; goya_urans/generated_u4_urans.metal (Excerpt)</span>
          <span class="meta-tag">221,184 GPU threads &middot; Single-component immutable shift3d loads &middot; 321.71 MLUPS</span>
        </div>
        <pre class="code-body">{hl_c_like(EX6_METAL_U4, METAL_KW, METAL_FN)}</pre>
      </div>
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 11: 3D TWO-PHASE FREE-SURFACE INTERFOAM (833:1 VOF + P_RGH)   -->
  <!-- ===================================================================== -->
  <section id="interfoam-3d">
    <h2>11. 3D Two-Phase Free-Surface <code class="inline">interFoam</code> (833:1 Air&ndash;Water MULES VOF + Balanced-Force <code class="inline">p_rgh</code> + SA-URANS in 97 Lines)</h2>
    <p>
      Single-phase weakly-compressible Lattice&ndash;Boltzmann cannot easily sustain an <strong>833:1 water-to-air density jump</strong>
      (&rho;<sub>w</sub> = 1,000 kg/m&sup3;, &rho;<sub>a</sub> = 1.2 kg/m&sup3;) across a violently overturning gravitational free surface.
      In production naval CFD (including <code class="inline">ChineOpenFOAM</code>), that requires OpenFOAM&rsquo;s finite-volume
      <strong><code class="inline">interFoam</code></strong> pipeline: multidimensional bounded <strong>MULES Volume-of-Fluid</strong>
      (<code class="inline">&alpha; &isin; [0, 1]</code>) with Weller algebraic interface compression, <strong>balanced-force
      hydrostatic-shifted pressure</strong> (<code class="inline">p_rgh = p + &rho;g(z &minus; hRef)</code> so the 833&times; density jump
      produces <em>exact zero</em> parasitic hydrostatic currents), a <strong>variable-density elliptic Pressure-Poisson solve</strong>
      <code class="inline">&nabla;&middot;((1/&rho;_f)&nabla;p_rgh) = rhs</code> every time step, and <strong>Egorov free-surface-damped
      Spalart&ndash;Allmaras</strong> turbulence.
    </p>
    <div class="callout emerald">
      <strong>Emergent 3D Finite-Volume Combinators &amp; Multi-Kernel GPU PIMPLE Pipeline (<code class="inline">./goya pipeline</code>):</strong>
      Writing all six <code class="inline">interFoam</code> stages (<code class="inline">@if1_vof_mules_step</code> &times;2,
      <code class="inline">@if2_mom_sa_predict</code>, <code class="inline">@if3_prgh_rhs_init</code>,
      <code class="inline">@if4_prgh_poisson</code> &times;12 Heavy-Ball sweeps, <code class="inline">@if5_vel_correct</code>, and
      <code class="inline">@if6_two_phase_forces</code>) over a balanced 10-float cell tuple compresses <strong>5.71&times;</strong>
      from <strong>11,051 primitive lexemes down to 1,937 lexemes</strong> (<strong>97 SLOC</strong>, 91 words, 0 unprofitable words).
      AST Re-Pair spontaneously factors out the 3D 6-neighbor finite-volume SOAC (<code class="inline">map_nbr6</code>), a universal
      upwind donor/acceptor selector shared between turbulence and 3D momentum (<code class="inline">upwind_mux</code>), a 6-face
      mapper+reducer (<code class="inline">map3_with_sum6</code>), and pair-level balanced-force operators
      (<code class="inline">beta_p_lr</code>, <code class="inline">bf_jump_lr</code>, <code class="inline">dp_bf_lr</code>).
    </div>

    <div class="card" style="margin-bottom:1.25rem; overflow-x:auto;">
      <div class="viz-title" style="margin-bottom:0.65rem;">Apple M1 3D Two-Phase <code class="inline">interFoam</code> Benchmarks (833.3:1 Water/Air Density Ratio, 17 GPU PIMPLE/MULES/Poisson Dispatches per Physical Step)</div>
      <table class="bench-table">
        <thead>
          <tr>
            <th>3D Two-Phase Case &amp; Backend</th>
            <th>Latency / Step</th>
            <th>Throughput</th>
            <th>Conservation, Roofline &amp; Validation</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>3D Dam-Break + Column Obstacle</strong> (80&times;32&times;40 = 102,400 cells) &middot; 1-Core C99 <code class="inline">-O3</code></td>
            <td>52.0697 ms</td>
            <td>33.43 MDUPS (1.97 MCUPS)</td>
            <td>20-step (340 disp.) VOF &alpha; parity vs. GPU: <strong>4.17&times;10<sup>&minus;7</sup></strong></td>
          </tr>
          <tr>
            <td><strong>3D Dam-Break + Column Obstacle</strong> &middot; <strong>Apple M1 Metal GPU</strong> (480 steps = 8,160 disp. in 0.81 s)</td>
            <td><strong>1.6944 ms</strong></td>
            <td><strong>1,027.39 MDUPS (1.03 GDUPS)</strong></td>
            <td><span class="badge-win">30.73&times; CPU &middot; &Delta;V/V<sub>0</sub> = &minus;1.18&times;10<sup>&minus;5</sup> &middot; Matches Martin &amp; Moyce</span></td>
          </tr>
          <tr>
            <td><strong>3D Free-Surface Cambered Hydrofoil + Piercing T-Strut</strong> (96&times;48&times;48 = 221,184 cells) &middot; 1-Core C99</td>
            <td>99.5978 ms</td>
            <td>37.75 MDUPS (2.22 MCUPS)</td>
            <td>15-step (255 disp.) VOF &alpha; parity vs. GPU: <strong>4.77&times;10<sup>&minus;6</sup></strong></td>
          </tr>
          <tr>
            <td><strong>3D Free-Surface Hydrofoil + T-Strut</strong> &middot; <strong>Apple M1 Metal GPU</strong> (320 steps = 1.20B cell-updates in 1.68 s)</td>
            <td><strong>5.2437 ms</strong></td>
            <td><strong>717.08 MDUPS (42.18 MCUPS)</strong></td>
            <td><span class="badge-win">18.99&times; CPU &middot; 57.4 GB/s (84.1% M1 DRAM roofline) &middot; C<sub>L</sub> = 0.907</span></td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="viz-grid">
      <div class="card">
        <div class="viz-header">
          <div class="viz-title">3D Dam-Break With Obstacle (833:1 &rho;) &amp; Martin&ndash;Moyce Surge Validation</div>
          <div class="viz-controls">
            <select id="if-db-snap" style="font-size:0.8rem; padding:0.2rem 0.45rem; border-radius:6px; border:1px solid #cbd5e1;">
              <option value="pre_impact">t = 0.180 s &middot; Gravity Collapse Surge</option>
              <option value="slamming_jet" selected>t = 0.405 s &middot; 3D Obstacle Slamming (37.5 N)</option>
              <option value="overturning_wave">t = 0.675 s &middot; Vertical Green-Water Splash (40.8 N)</option>
            </select>
          </div>
        </div>
        <canvas id="if-dambreak-canvas" class="physics-canvas" width="600" height="370"></canvas>
        <div class="viz-footer">
          <span>Top: Centerline VOF &alpha; &amp; |U| &middot; Bottom: Martin &amp; Moyce X/a(T*) + Force F<sub>x</sub>(t)</span>
          <span id="if-db-readout">Hover dam-break slice to inspect &alpha; &amp; |U|</span>
        </div>
      </div>

      <div class="card">
        <div class="viz-header">
          <div class="viz-title">3D Free-Surface Hydrofoil + Piercing T-Strut (<em>Fr<sub>h</sub></em>=1.27, L=1,059 N)</div>
          <div class="viz-controls">
            <select id="if-tow-mode" style="font-size:0.8rem; padding:0.2rem 0.45rem; border-radius:6px; border:1px solid #cbd5e1;">
              <option value="xz" selected>Semispan x&ndash;z Slice: Two-Phase VOF &alpha; + Speed |U|/U&infin;</option>
              <option value="xy">Top-Down 2D Free-Surface Wave Elevation &eta;(x, y) [mm]</option>
            </select>
          </div>
        </div>
        <canvas id="if-towing-canvas" class="physics-canvas" width="580" height="370"></canvas>
        <div class="viz-footer">
          <span>Drawdown trough &minus;93 mm over foil &middot; +260 mm nonlinear wave crest</span>
          <span id="if-tow-readout">Hover towing tank to inspect two-phase flow</span>
        </div>
      </div>
    </div>

    <div class="tab-bar" data-tab-group="interfoam" style="margin-top:1.25rem;">
      <button class="tab-btn active" onclick="switchTab('interfoam', 'goya', this)">Complete 97-Line interfoam.goya Solver (1,937 Lexemes, 5.71&times; MDL)</button>
      <button class="tab-btn" onclick="switchTab('interfoam', 'metal', this)">Compiled 5-Stage GPU Shader: generated_interfoam_pipeline.metal (2,050 Lines)</button>
    </div>

    <div class="tab-panel active" data-tab-panel="interfoam:goya">
      <div class="code-pane">
        <div class="code-head">
          <span class="lang-tag">goya_interfoam/interfoam.goya &mdash; Complete 3D Two-Phase MULES VOF + Balanced-Force p_rgh + SA-URANS Corpus (91 Words + 6 Entrypoints)</span>
          <span class="meta-tag emerald">968 dict + 969 entry = 1,937 lexemes (expanded: 11,051)</span>
        </div>
        <pre class="code-body" style="max-height:460px; overflow-y:auto;">{hl_goya(interfoam_goya_src)}</pre>
      </div>
    </div>

    <div class="tab-panel" data-tab-panel="interfoam:metal">
      <div class="code-pane">
        <div class="code-head">
          <span class="lang-tag">Goya Compiler Output &middot; goya_interfoam/generated_interfoam_pipeline.metal (Stage 3 @if4_prgh_poisson Excerpt)</span>
          <span class="meta-tag">17 GPU dispatches/step &middot; Zero array spills &middot; 1,027.39 MDUPS on Apple M1</span>
        </div>
        <pre class="code-body">{hl_c_like(EX7_METAL_IF, METAL_KW, METAL_FN)}</pre>
      </div>
    </div>
  </section>

</main>

<footer>
  <div class="container">
    Built with <strong>Goy &amp; Goya</strong> &mdash; Concatenative MDL AST Compression &amp; Symbolic Pull-Array C99 / Apple Metal Compiler.
  </div>
</footer>

<script>
// Tab switcher for 3-way code showcases
function switchTab(group, name, btn) {{
  document.querySelectorAll('[data-tab-group="' + group + '"] .tab-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.querySelectorAll('[data-tab-panel^="' + group + ':"]').forEach(p => {{
    p.classList.toggle('active', p.getAttribute('data-tab-panel') === group + ':' + name);
  }});
}}

// Real Apple M1 Metal GPU 64x64 Kelvin Wake Field (zeta in mm, x in [-4, 24] m, y in [0, 10] m)
const WAKE_NX = 64, WAKE_NY = 64;
const WAKE_X0 = -4.0, WAKE_X1 = 24.0;
const WAKE_Y_MAX = 10.0;
const ZETA_MM = {json.dumps(zeta_4096, separators=(",", ":"))};

// Real 1,024-mode Havelock Wave-Resistance Spectrum (subsampled 2x -> 512 points)
const SPEC_SIGMA = {json.dumps(spec_sigmas, separators=(",", ":"))};
const SPEC_DRW   = {json.dumps(spec_drw, separators=(",", ":"))};

function sampleWakeMM(x, absY) {{
  const fx = Math.max(0, Math.min(WAKE_NX - 1.0001, ((x - WAKE_X0) / (WAKE_X1 - WAKE_X0)) * (WAKE_NX - 1)));
  const fy = Math.max(0, Math.min(WAKE_NY - 1.0001, (absY / WAKE_Y_MAX) * (WAKE_NY - 1)));
  const ix = Math.floor(fx), iy = Math.floor(fy);
  const tx = fx - ix, ty = fy - iy;
  const i00 = ZETA_MM[ix * WAKE_NY + iy];
  const i10 = ZETA_MM[(ix + 1) * WAKE_NY + iy];
  const i01 = ZETA_MM[ix * WAKE_NY + (iy + 1)];
  const i11 = ZETA_MM[(ix + 1) * WAKE_NY + (iy + 1)];
  return (1 - tx) * ((1 - ty) * i00 + ty * i01) + tx * ((1 - ty) * i10 + ty * i11);
}}

// Diverging ocean-wave colormap (-20.5 mm -> +36.5 mm, centered at 0 mm)
function wakeColorRGB(zmm) {{
  if (zmm < 0) {{
    const t = Math.min(1, Math.max(0, -zmm / 20.5));
    // 0 -> slate/white (241,245,249), 0.45 -> sky (2,132,199), 1.0 -> deep navy (8,47,73)
    if (t < 0.45) {{
      const u = t / 0.45;
      return [
        Math.round(241 + u * (14 - 241)),
        Math.round(245 + u * (145 - 245)),
        Math.round(249 + u * (212 - 249))
      ];
    }} else {{
      const u = (t - 0.45) / 0.55;
      return [
        Math.round(14 + u * (8 - 14)),
        Math.round(145 + u * (47 - 145)),
        Math.round(212 + u * (73 - 212))
      ];
    }}
  }} else {{
    const t = Math.min(1, Math.max(0, zmm / 36.5));
    // 0 -> (241,245,249), 0.45 -> amber (245,158,11), 1.0 -> crimson crest (185,28,28)
    if (t < 0.45) {{
      const u = t / 0.45;
      return [
        Math.round(241 + u * (245 - 241)),
        Math.round(245 + u * (158 - 245)),
        Math.round(249 + u * (11 - 249))
      ];
    }} else {{
      const u = (t - 0.45) / 0.55;
      return [
        Math.round(245 + u * (185 - 245)),
        Math.round(158 + u * (28 - 158)),
        Math.round(11 + u * (28 - 11))
      ];
    }}
  }}
}}

function renderWakeCanvas() {{
  const canvas = document.getElementById('wake-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const W = canvas.width, H = canvas.height;
  const padL = 46, padR = 16, padT = 16, padB = 34;
  const pw = W - padL - padR, ph = H - padT - padB;

  ctx.fillStyle = '#0b1120';
  ctx.fillRect(0, 0, W, H);

  const img = ctx.createImageData(pw, ph);
  const data = img.data;
  for (let py = 0; py < ph; py++) {{
    const yPhys = WAKE_Y_MAX * (1 - 2 * (py / (ph - 1)));
    const absY = Math.abs(yPhys);
    for (let px = 0; px < pw; px++) {{
      const xPhys = WAKE_X0 + (WAKE_X1 - WAKE_X0) * (px / (pw - 1));
      const z = sampleWakeMM(xPhys, absY);
      const rgb = wakeColorRGB(z);
      const off = (py * pw + px) * 4;
      data[off] = rgb[0];
      data[off + 1] = rgb[1];
      data[off + 2] = rgb[2];
      data[off + 3] = 255;
    }}
  }}
  ctx.putImageData(img, padL, padT);

  const xToPx = x => padL + ((x - WAKE_X0) / (WAKE_X1 - WAKE_X0)) * pw;
  const yToPy = y => padT + ((WAKE_Y_MAX - y) / (2 * WAKE_Y_MAX)) * ph;

  // Centerline y = 0
  ctx.save();
  ctx.strokeStyle = 'rgba(15, 23, 42, 0.25)';
  ctx.setLineDash([4, 4]);
  ctx.beginPath();
  ctx.moveTo(padL, yToPy(0));
  ctx.lineTo(padL + pw, yToPy(0));
  ctx.stroke();
  ctx.restore();

  // Optional +/- 19.47 deg Kelvin cusp rays from bow/source centroid (x = 4.0 m)
  if (document.getElementById('toggle-cusp').checked) {{
    const tanKelvin = 1.0 / Math.sqrt(8.0); // tan(19.4712 deg) = 0.35355
    const xOrigin = 0.5;
    const dxMax = WAKE_X1 - xOrigin;
    ctx.save();
    ctx.strokeStyle = 'rgba(15, 23, 42, 0.72)';
    ctx.lineWidth = 1.5;
    ctx.setLineDash([6, 4]);
    [-1, 1].forEach(sgn => {{
      ctx.beginPath();
      ctx.moveTo(xToPx(xOrigin), yToPy(0));
      ctx.lineTo(xToPx(WAKE_X1), yToPy(sgn * dxMax * tanKelvin));
      ctx.stroke();
    }});
    ctx.fillStyle = 'rgba(15, 23, 42, 0.85)';
    ctx.font = '600 11px -apple-system, BlinkMacSystemFont, sans-serif';
    ctx.fillText('19.47° Kelvin cusp', xToPx(15.2), yToPy(5.8));
    ctx.restore();
  }}

  // Optional 8m boat hull + main/aft submerged hydrofoils (x in [0, 8],船 bow at x=0..8? Note: wake propagates toward +x!)
  if (document.getElementById('toggle-hull').checked) {{
    ctx.save();
    // In fixture: transom x=0, bow/aft foil x=0..8, wake propagates downstream toward +x
    ctx.fillStyle = 'rgba(15, 23, 42, 0.88)';
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    // Smooth demihull mirrored silhouette x in [0, 8], half-beam 0.95 m
    for (let i = 0; i <= 32; i++) {{
      const u = i / 32;
      const x = u * 8.0;
      const b = 0.95 * Math.sin(0.5 * Math.PI * (1.0 - 0.82 * u * u));
      const px = xToPx(x), py = yToPy(b);
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }}
    for (let i = 32; i >= 0; i--) {{
      const u = i / 32;
      const x = u * 8.0;
      const b = -0.95 * Math.sin(0.5 * Math.PI * (1.0 - 0.82 * u * u));
      ctx.lineTo(xToPx(x), yToPy(b));
    }}
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Hydrofoils at x = 2.6..2.92 and x = 6.1..6.42, span y in [-0.8, 0.8]
    ctx.strokeStyle = '#34d399';
    ctx.lineWidth = 2.4;
    [2.76, 6.26].forEach(xf => {{
      ctx.beginPath();
      ctx.moveTo(xToPx(xf), yToPy(-0.85));
      ctx.lineTo(xToPx(xf), yToPy(0.85));
      ctx.stroke();
    }});
    ctx.restore();
  }}

  // Axes ticks & labels
  ctx.strokeStyle = '#475569';
  ctx.lineWidth = 1;
  ctx.strokeRect(padL, padT, pw, ph);

  ctx.fillStyle = '#cbd5e1';
  ctx.font = '11px "JetBrains Mono", Menlo, monospace';
  ctx.textAlign = 'center';
  for (let x = -4; x <= 24; x += 4) {{
    const px = xToPx(x);
    ctx.fillText(x + 'm', px, H - 12);
  }}
  ctx.textAlign = 'right';
  for (let y = -10; y <= 10; y += 5) {{
    const py = yToPy(y);
    ctx.fillText((y > 0 ? '+' : '') + y + 'm', padL - 6, py + 4);
  }}
}}

function renderSpectrumCanvas() {{
  const canvas = document.getElementById('spec-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const W = canvas.width, H = canvas.height;
  const padL = 50, padR = 16, padT = 20, padB = 34;
  const pw = W - padL - padR, ph = H - padT - padB;

  ctx.fillStyle = '#0b1120';
  ctx.fillRect(0, 0, W, H);

  const maxSig = 8.0; // 99.9% of wave energy lives in sigma in [0, 8]
  let maxY = 0;
  for (let i = 0; i < SPEC_DRW.length; i++) {{
    if (SPEC_SIGMA[i] <= maxSig && SPEC_DRW[i] > maxY) maxY = SPEC_DRW[i];
  }}
  maxY *= 1.08;

  const sToPx = s => padL + (s / maxSig) * pw;
  const vToPy = v => padT + ph - (v / maxY) * ph;

  // Grid lines
  ctx.strokeStyle = 'rgba(148, 163, 184, 0.14)';
  ctx.lineWidth = 1;
  for (let g = 0; g <= 4; g++) {{
    const py = padT + (g / 4) * ph;
    ctx.beginPath(); ctx.moveTo(padL, py); ctx.lineTo(padL + pw, py); ctx.stroke();
  }}

  // Filled area under dRw/dsigma
  const grad = ctx.createLinearGradient(0, padT, 0, padT + ph);
  grad.addColorStop(0, 'rgba(56, 189, 248, 0.50)');
  grad.addColorStop(1, 'rgba(56, 189, 248, 0.02)');

  ctx.beginPath();
  ctx.moveTo(sToPx(0), vToPy(0));
  for (let i = 0; i < SPEC_SIGMA.length; i++) {{
    if (SPEC_SIGMA[i] > maxSig) break;
    ctx.lineTo(sToPx(SPEC_SIGMA[i]), vToPy(SPEC_DRW[i]));
  }}
  ctx.lineTo(sToPx(maxSig), vToPy(0));
  ctx.closePath();
  ctx.fillStyle = grad;
  ctx.fill();

  // Stroke curve
  ctx.beginPath();
  for (let i = 0; i < SPEC_SIGMA.length; i++) {{
    if (SPEC_SIGMA[i] > maxSig) break;
    const px = sToPx(SPEC_SIGMA[i]), py = vToPy(SPEC_DRW[i]);
    if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
  }}
  ctx.strokeStyle = '#38bdf8';
  ctx.lineWidth = 2;
  ctx.stroke();

  ctx.strokeStyle = '#475569';
  ctx.lineWidth = 1;
  ctx.strokeRect(padL, padT, pw, ph);

  ctx.fillStyle = '#cbd5e1';
  ctx.font = '11px "JetBrains Mono", Menlo, monospace';
  ctx.textAlign = 'center';
  for (let s = 0; s <= 8; s += 2) {{
    ctx.fillText('σ=' + s, sToPx(s), H - 12);
  }}
  ctx.textAlign = 'right';
  for (let g = 0; g <= 4; g++) {{
    const val = maxY * (1 - g / 4);
    ctx.fillText(val.toFixed(0) + ' N', padL - 6, padT + (g / 4) * ph + 4);
  }}
}}

document.getElementById('toggle-cusp').addEventListener('change', renderWakeCanvas);
document.getElementById('toggle-hull').addEventListener('change', renderWakeCanvas);

const wakeCanvas = document.getElementById('wake-canvas');
wakeCanvas.addEventListener('mousemove', e => {{
  const rect = wakeCanvas.getBoundingClientRect();
  const cx = (e.clientX - rect.left) * (wakeCanvas.width / rect.width);
  const cy = (e.clientY - rect.top) * (wakeCanvas.height / rect.height);
  const padL = 46, padR = 16, padT = 16, padB = 34;
  const pw = wakeCanvas.width - padL - padR, ph = wakeCanvas.height - padT - padB;
  if (cx < padL || cx > padL + pw || cy < padT || cy > padT + ph) return;
  const x = WAKE_X0 + ((cx - padL) / pw) * (WAKE_X1 - WAKE_X0);
  const y = WAKE_Y_MAX * (1 - 2 * ((cy - padT) / ph));
  const z = sampleWakeMM(x, Math.abs(y));
  document.getElementById('wake-readout').textContent =
    'x = ' + x.toFixed(2) + ' m, y = ' + (y >= 0 ? '+' : '') + y.toFixed(2) + ' m → ζ = ' + (z >= 0 ? '+' : '') + z.toFixed(2) + ' mm';
}});

renderWakeCanvas();
renderSpectrumCanvas();

// =========================================================================
// Section 7: Reverse-Mode AD & 3D Wave-Cancellation Hull Optimization Plots
// =========================================================================
const AD_OPT = {json.dumps(ad_opt, separators=(",", ":"))};

function sampleADWakeMM(grid2d, xs, ys, x, absY) {{
  const nx = xs.length, ny = ys.length;
  const x0 = xs[0], x1 = xs[nx - 1], yMax = ys[ny - 1];
  const fx = Math.max(0, Math.min(nx - 1.0001, ((x - x0) / (x1 - x0)) * (nx - 1)));
  const fy = Math.max(0, Math.min(ny - 1.0001, (absY / yMax) * (ny - 1)));
  const ix = Math.floor(fx), iy = Math.floor(fy);
  const tx = fx - ix, ty = fy - iy;
  const v00 = grid2d[ix][iy] * 1000.0;
  const v10 = grid2d[ix + 1][iy] * 1000.0;
  const v01 = grid2d[ix][iy + 1] * 1000.0;
  const v11 = grid2d[ix + 1][iy + 1] * 1000.0;
  return (1 - tx) * ((1 - ty) * v00 + ty * v01) + tx * ((1 - ty) * v10 + ty * v11);
}}

function renderADWakeCanvas() {{
  const canvas = document.getElementById('ad-wake-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const W = canvas.width, H = canvas.height;
  const padL = 46, padR = 16, padT = 16, padB = 32;
  const pw = W - padL - padR, ph = H - padT - padB;
  const mode = document.getElementById('ad-wake-mode').value;
  const xs = AD_OPT.wake_initial.xs, ys = AD_OPT.wake_initial.ys;
  const x0 = xs[0], x1 = xs[xs.length - 1], yMax = ys[ys.length - 1];

  ctx.fillStyle = '#0b1120';
  ctx.fillRect(0, 0, W, H);
  const img = ctx.createImageData(pw, ph);
  const data = img.data;
  for (let py = 0; py < ph; py++) {{
    const yPhys = yMax * (1 - 2 * (py / (ph - 1)));
    const absY = Math.abs(yPhys);
    for (let px = 0; px < pw; px++) {{
      const xPhys = x0 + (x1 - x0) * (px / (pw - 1));
      const zInit = sampleADWakeMM(AD_OPT.wake_initial.zeta, xs, ys, xPhys, absY);
      const zOpt  = sampleADWakeMM(AD_OPT.wake_optimized.zeta, xs, ys, xPhys, absY);
      const val = (mode === 'init') ? zInit : ((mode === 'opt') ? zOpt : (zOpt - zInit) * 1.8);
      const rgb = wakeColorRGB(val);
      const off = (py * pw + px) * 4;
      data[off] = rgb[0]; data[off + 1] = rgb[1]; data[off + 2] = rgb[2]; data[off + 3] = 255;
    }}
  }}
  ctx.putImageData(img, padL, padT);

  const xToPx = x => padL + ((x - x0) / (x1 - x0)) * pw;
  const yToPy = y => padT + ((yMax - y) / (2 * yMax)) * ph;

  // Overlay baseline waterline (cyan dashed) vs optimized waterline (emerald solid)
  const hx = AD_OPT.hull_curves.x;
  const wl0 = AD_OPT.hull_curves.waterline_y_init;
  const wl1 = AD_OPT.hull_curves.waterline_y_opt;

  function drawHullWL(wlArr, stroke, dash, fill) {{
    ctx.save();
    if (dash) ctx.setLineDash(dash);
    ctx.strokeStyle = stroke;
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    for (let i = 0; i < hx.length; i++) {{
      const px = xToPx(hx[i]), py = yToPy(wlArr[i]);
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }}
    for (let i = hx.length - 1; i >= 0; i--) {{
      ctx.lineTo(xToPx(hx[i]), yToPy(-wlArr[i]));
    }}
    ctx.closePath();
    if (fill) {{ ctx.fillStyle = fill; ctx.fill(); }}
    ctx.stroke();
    ctx.restore();
  }}
  drawHullWL(wl1, '#10b981', null, 'rgba(15, 23, 42, 0.80)');
  drawHullWL(wl0, '#38bdf8', [4, 3], null);

  ctx.strokeStyle = '#475569';
  ctx.strokeRect(padL, padT, pw, ph);
  ctx.fillStyle = '#cbd5e1';
  ctx.font = '11px "JetBrains Mono", Menlo, monospace';
  ctx.textAlign = 'center';
  for (let x = 0; x <= 20; x += 4) ctx.fillText(x + 'm', xToPx(x), H - 10);
  ctx.textAlign = 'right';
  [-8, -4, 0, 4, 8].forEach(y => ctx.fillText((y > 0 ? '+' : '') + y + 'm', padL - 6, yToPy(y) + 4));
}}

function renderADOptCanvas() {{
  const canvas = document.getElementById('ad-opt-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const W = canvas.width, H = canvas.height;
  ctx.fillStyle = '#0b1120';
  ctx.fillRect(0, 0, W, H);

  // Top subplot: R_W optimization convergence
  const padL = 52, padR = 16;
  const tTop = 18, hTop = 135;
  const pw = W - padL - padR;
  const hist = AD_OPT.history;
  const maxIt = hist[hist.length - 1].iter;
  const rwMin = 25.0, rwMax = 42.0;

  ctx.strokeStyle = 'rgba(148, 163, 184, 0.14)';
  for (let g = 0; g <= 3; g++) {{
    const py = tTop + (g / 3) * hTop;
    ctx.beginPath(); ctx.moveTo(padL, py); ctx.lineTo(padL + pw, py); ctx.stroke();
  }}
  ctx.beginPath();
  hist.forEach((pt, idx) => {{
    const px = padL + (pt.iter / Math.max(1, maxIt)) * pw;
    const py = tTop + hTop - ((pt.r_wave - rwMin) / (rwMax - rwMin)) * hTop;
    if (idx === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
  }});
  ctx.strokeStyle = '#34d399';
  ctx.lineWidth = 2.4;
  ctx.stroke();

  hist.forEach(pt => {{
    const px = padL + (pt.iter / Math.max(1, maxIt)) * pw;
    const py = tTop + hTop - ((pt.r_wave - rwMin) / (rwMax - rwMin)) * hTop;
    ctx.fillStyle = '#6ee7b7';
    ctx.beginPath(); ctx.arc(px, py, 3.0, 0, 2 * Math.PI); ctx.fill();
  }});
  ctx.strokeStyle = '#475569';
  ctx.lineWidth = 1;
  ctx.strokeRect(padL, tTop, pw, hTop);
  ctx.fillStyle = '#cbd5e1';
  ctx.font = '10.5px "JetBrains Mono", Menlo, monospace';
  ctx.textAlign = 'right';
  [40, 34, 28].forEach(v => {{
    const py = tTop + hTop - ((v - rwMin) / (rwMax - rwMin)) * hTop;
    ctx.fillText(v + ' N', padL - 6, py + 3);
  }});
  ctx.textAlign = 'left';
  ctx.fillStyle = '#94a3b8';
  ctx.fillText('R_W: 40.19 N → 28.80 N (-28.35%, exact V_half = 1.7775 m³)', padL + 8, tTop + 15);

  // Bottom subplot: Baseline vs Optimized Waterline & Submerged Cheek Half-Beam y(x)
  const tBot = 186, hBot = 142;
  const hx = AD_OPT.hull_curves.x;
  const wl0 = AD_OPT.hull_curves.waterline_y_init;
  const wl1 = AD_OPT.hull_curves.waterline_y_opt;
  const ch0 = AD_OPT.hull_curves.submerged_cheek_y_init;
  const ch1 = AD_OPT.hull_curves.submerged_cheek_y_opt;
  const yMaxB = 1.22;

  for (let g = 0; g <= 3; g++) {{
    const py = tBot + (g / 3) * hBot;
    ctx.strokeStyle = 'rgba(148, 163, 184, 0.14)';
    ctx.beginPath(); ctx.moveTo(padL, py); ctx.lineTo(padL + pw, py); ctx.stroke();
  }}
  function plotBeam(arr, color, dash) {{
    ctx.save();
    if (dash) ctx.setLineDash(dash);
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.0;
    ctx.beginPath();
    for (let i = 0; i < hx.length; i++) {{
      const px = padL + (hx[i] / 8.0) * pw;
      const py = tBot + hBot - (arr[i] / yMaxB) * hBot;
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }}
    ctx.stroke();
    ctx.restore();
  }}
  plotBeam(wl0, '#38bdf8', [5, 4]);
  plotBeam(wl1, '#34d399', null);
  plotBeam(ch0, '#94a3b8', [3, 3]);
  plotBeam(ch1, '#fbbf24', null);

  ctx.strokeStyle = '#475569';
  ctx.strokeRect(padL, tBot, pw, hBot);
  ctx.fillStyle = '#cbd5e1';
  ctx.textAlign = 'right';
  [1.0, 0.5, 0.0].forEach(v => {{
    const py = tBot + hBot - (v / yMaxB) * hBot;
    ctx.fillText(v.toFixed(1) + 'm', padL - 6, py + 3);
  }});
  ctx.textAlign = 'center';
  [0, 2, 4, 6, 8].forEach(x => ctx.fillText('x=' + x + 'm', padL + (x / 8.0) * pw, H - 10));
  ctx.textAlign = 'left';
  ctx.fillStyle = '#94a3b8';
  ctx.fillText('WL y(x): base (cyan) vs opt (green) · Bilge: opt (amber)', padL + 8, tBot + 15);
}}

document.getElementById('ad-wake-mode').addEventListener('change', renderADWakeCanvas);
const adWakeCanvas = document.getElementById('ad-wake-canvas');
adWakeCanvas.addEventListener('mousemove', e => {{
  const rect = adWakeCanvas.getBoundingClientRect();
  const cx = (e.clientX - rect.left) * (adWakeCanvas.width / rect.width);
  const cy = (e.clientY - rect.top) * (adWakeCanvas.height / rect.height);
  const padL = 46, padR = 16, padT = 16, padB = 32;
  const pw = adWakeCanvas.width - padL - padR, ph = adWakeCanvas.height - padT - padB;
  if (cx < padL || cx > padL + pw || cy < padT || cy > padT + ph) return;
  const xs = AD_OPT.wake_initial.xs, ys = AD_OPT.wake_initial.ys;
  const x = xs[0] + ((cx - padL) / pw) * (xs[xs.length - 1] - xs[0]);
  const y = ys[ys.length - 1] * (1 - 2 * ((cy - padT) / ph));
  const z0 = sampleADWakeMM(AD_OPT.wake_initial.zeta, xs, ys, x, Math.abs(y));
  const z1 = sampleADWakeMM(AD_OPT.wake_optimized.zeta, xs, ys, x, Math.abs(y));
  document.getElementById('ad-wake-readout').textContent =
    'x=' + x.toFixed(1) + 'm, y=' + y.toFixed(1) + 'm → ζ_base=' + z0.toFixed(1) + 'mm, ζ_opt=' + z1.toFixed(1) + 'mm';
}});
renderADWakeCanvas();
renderADOptCanvas();

// =========================================================================
// Section 8: 3D GPU LBM D3Q19 + Spalart-Allmaras URANS Interactive Slices
// =========================================================================
const URANS = {json.dumps(urans_sim, separators=(",", ":"))};

function viridisLikeRGB(t) {{
  const c = Math.max(0, Math.min(1, t));
  if (c < 0.33) {{
    const u = c / 0.33;
    return [Math.round(15 + u * (30 - 15)), Math.round(23 + u * (115 - 23)), Math.round(52 + u * (165 - 52))];
  }} else if (c < 0.66) {{
    const u = (c - 0.33) / 0.33;
    return [Math.round(30 + u * (52 - 30)), Math.round(115 + u * (205 - 115)), Math.round(165 + u * (135 - 165))];
  }} else {{
    const u = (c - 0.66) / 0.34;
    return [Math.round(52 + u * (251 - 52)), Math.round(205 + u * (191 - 205)), Math.round(135 + u * (36 - 135))];
  }}
}}

function vortColorRGB(v, vmax) {{
  const t = Math.max(-1, Math.min(1, v / vmax));
  if (t < 0) {{
    const u = -t;
    return [Math.round(241 * (1 - u) + 14 * u), Math.round(245 * (1 - u) + 116 * u), Math.round(249 * (1 - u) + 214 * u)];
  }} else {{
    const u = t;
    return [Math.round(241 * (1 - u) + 220 * u), Math.round(245 * (1 - u) + 38 * u), Math.round(249 * (1 - u) + 38 * u)];
  }}
}}

function bilerpGrid(grid, n1, n2, f1, f2) {{
  const c1 = Math.max(0, Math.min(n1 - 1.0001, f1));
  const c2 = Math.max(0, Math.min(n2 - 1.0001, f2));
  const i1 = Math.floor(c1), i2 = Math.floor(c2);
  const t1 = c1 - i1, t2 = c2 - i2;
  return (1 - t1) * ((1 - t2) * grid[i1][i2] + t2 * grid[i1][i2 + 1]) +
         t1 * ((1 - t2) * grid[i1 + 1][i2] + t2 * grid[i1 + 1][i2 + 1]);
}}

function renderURANSCanvases() {{
  const mode = document.getElementById('urans-field-mode').value;

  // 1. Mid-semispan x-z slice (96 x 48)
  const midC = document.getElementById('urans-mid-canvas');
  if (midC) {{
    const ctx = midC.getContext('2d');
    const W = midC.width, H = midC.height;
    const padL = 44, padR = 16, padT = 16, padB = 32;
    const pw = W - padL - padR, ph = H - padT - padB;
    ctx.fillStyle = '#0b1120'; ctx.fillRect(0, 0, W, H);

    const ms = URANS.midspan_slice;
    const grid = (mode === 'speed') ? ms.speed_ratio : ((mode === 'eddy') ? ms.eddy_visc_ratio : ms.vorticity_y);
    const img = ctx.createImageData(pw, ph);
    const data = img.data;
    for (let py = 0; py < ph; py++) {{
      const fz = (1 - py / (ph - 1)) * (ms.nz - 1);
      const izNear = Math.round(fz);
      for (let px = 0; px < pw; px++) {{
        const fx = (px / (pw - 1)) * (ms.nx - 1);
        const ixNear = Math.round(fx);
        let rgb;
        if (ms.solid[ixNear][izNear]) {{
          rgb = [226, 232, 240];
        }} else {{
          const val = bilerpGrid(grid, ms.nx, ms.nz, fx, fz);
          if (mode === 'speed') rgb = viridisLikeRGB(val / 1.35);
          else if (mode === 'eddy') rgb = viridisLikeRGB(Math.log10(1 + Math.max(0, val)) / 3.85);
          else rgb = vortColorRGB(val, 12.0);
        }}
        const off = (py * pw + px) * 4;
        data[off] = rgb[0]; data[off + 1] = rgb[1]; data[off + 2] = rgb[2]; data[off + 3] = 255;
      }}
    }}
    ctx.putImageData(img, padL, padT);
    ctx.strokeStyle = '#475569'; ctx.strokeRect(padL, padT, pw, ph);
    ctx.fillStyle = '#cbd5e1'; ctx.font = '11px "JetBrains Mono", Menlo, monospace';
    ctx.textAlign = 'center';
    [0, 24, 48, 72, 95].forEach(x => ctx.fillText('x=' + x, padL + (x / 95) * pw, H - 10));
    ctx.textAlign = 'right';
    [0, 16, 32, 47].forEach(z => ctx.fillText('z=' + z, padL - 6, padT + (1 - z / 47) * ph + 4));
  }}

  // 2. Cross-wake y-z slice at x = 50 (48 x 48)
  const wkC = document.getElementById('urans-wake-canvas');
  if (wkC) {{
    const ctx = wkC.getContext('2d');
    const W = wkC.width, H = wkC.height;
    const padL = 44, padR = 16, padT = 16, padB = 32;
    const pw = W - padL - padR, ph = H - padT - padB;
    ctx.fillStyle = '#0b1120'; ctx.fillRect(0, 0, W, H);

    const cs = URANS.crosswake_slice;
    const grid = (mode === 'speed') ? cs.speed_ratio : ((mode === 'eddy') ? cs.eddy_visc_ratio : cs.vorticity_x);
    const img = ctx.createImageData(pw, ph);
    const data = img.data;
    for (let py = 0; py < ph; py++) {{
      const fz = (1 - py / (ph - 1)) * (cs.nz - 1);
      const izN = Math.round(fz);
      for (let px = 0; px < pw; px++) {{
        const fy = (px / (pw - 1)) * (cs.ny - 1);
        const iyN = Math.round(fy);
        const val = bilerpGrid(grid, cs.ny, cs.nz, fy, fz);
        let rgb;
        if (mode === 'speed') rgb = viridisLikeRGB(val / 1.35);
        else if (mode === 'eddy') rgb = viridisLikeRGB(Math.log10(1 + Math.max(0, val)) / 3.85);
        else rgb = vortColorRGB(val, 6.0);
        // Subtle projected hydrofoil + T-strut silhouette border
        if (cs.foil_strut_silhouette[iyN][izN]) {{
          rgb = [Math.round(rgb[0] * 0.72 + 70), Math.round(rgb[1] * 0.72 + 70), Math.round(rgb[2] * 0.72 + 70)];
        }}
        const off = (py * pw + px) * 4;
        data[off] = rgb[0]; data[off + 1] = rgb[1]; data[off + 2] = rgb[2]; data[off + 3] = 255;
      }}
    }}
    ctx.putImageData(img, padL, padT);
    ctx.strokeStyle = '#475569'; ctx.strokeRect(padL, padT, pw, ph);
    ctx.fillStyle = '#cbd5e1'; ctx.font = '11px "JetBrains Mono", Menlo, monospace';
    ctx.textAlign = 'center';
    [0, 12, 24, 36, 47].forEach(y => ctx.fillText('y=' + y, padL + (y / 47) * pw, H - 10));
    ctx.textAlign = 'right';
    [0, 16, 32, 47].forEach(z => ctx.fillText('z=' + z, padL - 6, padT + (1 - z / 47) * ph + 4));
  }}
}}

document.getElementById('urans-field-mode').addEventListener('change', renderURANSCanvases);
const uMidC = document.getElementById('urans-mid-canvas');
uMidC.addEventListener('mousemove', e => {{
  const rect = uMidC.getBoundingClientRect();
  const cx = (e.clientX - rect.left) * (uMidC.width / rect.width);
  const cy = (e.clientY - rect.top) * (uMidC.height / rect.height);
  const padL = 44, padR = 16, padT = 16, padB = 32;
  const pw = uMidC.width - padL - padR, ph = uMidC.height - padT - padB;
  if (cx < padL || cx > padL + pw || cy < padT || cy > padT + ph) return;
  const ms = URANS.midspan_slice;
  const ix = Math.min(ms.nx - 1, Math.max(0, Math.round(((cx - padL) / pw) * (ms.nx - 1))));
  const iz = Math.min(ms.nz - 1, Math.max(0, Math.round((1 - (cy - padT) / ph) * (ms.nz - 1))));
  if (ms.solid[ix][iz]) {{
    document.getElementById('urans-mid-readout').textContent = '(x=' + ix + ', z=' + iz + ') → Solid NACA-4415 Hydrofoil';
  }} else {{
    document.getElementById('urans-mid-readout').textContent =
      '(x=' + ix + ', z=' + iz + ') → |u|/U∞=' + ms.speed_ratio[ix][iz].toFixed(2) +
      ', ω_y=' + ms.vorticity_y[ix][iz].toFixed(1) + ', ν_t/ν_0=' + ms.eddy_visc_ratio[ix][iz].toFixed(0) + '×';
  }}
}});
const uWkC = document.getElementById('urans-wake-canvas');
uWkC.addEventListener('mousemove', e => {{
  const rect = uWkC.getBoundingClientRect();
  const cx = (e.clientX - rect.left) * (uWkC.width / rect.width);
  const cy = (e.clientY - rect.top) * (uWkC.height / rect.height);
  const padL = 44, padR = 16, padT = 16, padB = 32;
  const pw = uWkC.width - padL - padR, ph = uWkC.height - padT - padB;
  if (cx < padL || cx > padL + pw || cy < padT || cy > padT + ph) return;
  const cs = URANS.crosswake_slice;
  const iy = Math.min(cs.ny - 1, Math.max(0, Math.round(((cx - padL) / pw) * (cs.ny - 1))));
  const iz = Math.min(cs.nz - 1, Math.max(0, Math.round((1 - (cy - padT) / ph) * (cs.nz - 1))));
  document.getElementById('urans-wake-readout').textContent =
    '(y=' + iy + ', z=' + iz + ') → |u|/U∞=' + cs.speed_ratio[iy][iz].toFixed(2) +
    ', ω_x=' + cs.vorticity_x[iy][iz].toFixed(1) + ', ν_t/ν_0=' + cs.eddy_visc_ratio[iy][iz].toFixed(0) + '×';
}});
renderURANSCanvases();

// =========================================================================
// Section 11: 3D Two-Phase Free-Surface interFoam Interactive Visualizations
// =========================================================================
const IF_DB  = {json.dumps(if_dambreak_viz, separators=(",", ":"))};
const IF_TOW = {json.dumps(if_towing_viz, separators=(",", ":"))};

function twoPhaseRGB(alpha, spdNorm) {{
  // Blend dark slate-air (alpha=0) with ocean cyan/blue-water (alpha=1) modulated by flow speed!
  const a = Math.max(0, Math.min(1, alpha));
  const s = Math.max(0, Math.min(1, spdNorm));
  const airR = 13 + s * 35,  airG = 20 + s * 42,  airB = 38 + s * 58;
  const watR = 10 + s * 65,  watG = 105 + s * 130, watB = 185 + s * 68;
  // Crisp white foam highlight right along the 0.35 < alpha < 0.65 free-surface interface!
  const foam = Math.max(0, 1.0 - Math.abs(a - 0.5) / 0.22) * 0.55;
  const r = airR * (1 - a) + watR * a;
  const g = airG * (1 - a) + watG * a;
  const b = airB * (1 - a) + watB * a;
  return [
    Math.min(255, Math.round(r * (1 - foam) + 248 * foam)),
    Math.min(255, Math.round(g * (1 - foam) + 250 * foam)),
    Math.min(255, Math.round(b * (1 - foam) + 252 * foam)),
  ];
}}

function renderInterFoamDamBreak() {{
  const canvas = document.getElementById('if-dambreak-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const W = canvas.width, H = canvas.height;
  ctx.fillStyle = '#0b1120';
  ctx.fillRect(0, 0, W, H);

  const snapKey = document.getElementById('if-db-snap').value;
  const sl = IF_DB.slices[snapKey];
  const nx = IF_DB.grid.nx, nz = IF_DB.grid.nz;

  // Top subplot: x-z centerline two-phase VOF + velocity + 3D column obstacle
  const padL = 46, padR = 16, topT = 14, topH = 178;
  const pw = W - padL - padR;
  const img = ctx.createImageData(pw, topH);
  const data = img.data;
  for (let py = 0; py < topH; py++) {{
    const fz = (1 - py / (topH - 1)) * (nz - 1);
    const izN = Math.round(fz);
    for (let px = 0; px < pw; px++) {{
      const fx = (px / (pw - 1)) * (nx - 1);
      const ixN = Math.round(fx);
      let rgb;
      if (sl.solid[ixN][izN]) {{
        rgb = [203, 213, 225];
      }} else {{
        const a = bilerpGrid(sl.alpha, nx, nz, fx, fz);
        const spd = bilerpGrid(sl.speed, nx, nz, fx, fz);
        rgb = twoPhaseRGB(a, spd / 3.8);
      }}
      const off = (py * pw + px) * 4;
      data[off] = rgb[0]; data[off + 1] = rgb[1]; data[off + 2] = rgb[2]; data[off + 3] = 255;
    }}
  }}
  ctx.putImageData(img, padL, topT);
  ctx.strokeStyle = '#475569';
  ctx.strokeRect(padL, topT, pw, topH);
  ctx.fillStyle = '#e2e8f0';
  ctx.font = '10.5px "JetBrains Mono", Menlo, monospace';
  ctx.textAlign = 'left';
  ctx.fillText('y=0.32m centerline (t=' + sl.t_sec.toFixed(3) + 's) · 3D Obstacle [0.90..1.06m]', padL + 8, topT + 14);
  ctx.textAlign = 'right';
  [0.0, 0.4, 0.8].forEach(zm => {{
    const py = topT + (1 - zm / 0.8) * topH;
    ctx.fillText(zm.toFixed(1) + 'm', padL - 5, py + 3);
  }});

  // Bottom subplot: Left half = Martin & Moyce X/a(T*), Right half = 3D Obstacle Slamming Force Fx(t)
  const botT = 216, botH = 124;
  const subW = Math.floor((pw - 38) / 2);

  // Left chart: Martin & Moyce surge front X_front / a vs T* in [0, 2.2]
  const lx0 = padL;
  ctx.strokeStyle = 'rgba(148, 163, 184, 0.15)';
  for (let g = 0; g <= 3; g++) {{
    const py = botT + (g / 3) * botH;
    ctx.beginPath(); ctx.moveTo(lx0, py); ctx.lineTo(lx0 + subW, py); ctx.stroke();
  }}
  const tMax = 2.2, xMin = 1.0, xMax = 2.9;
  const tToPx = ts => lx0 + (ts / tMax) * subW;
  const xToPy = xa => botT + botH - ((xa - xMin) / (xMax - xMin)) * botH;

  ctx.beginPath();
  let started = false;
  IF_DB.history.forEach(h => {{
    if (h.T_star > tMax) return;
    const px = tToPx(h.T_star), py = xToPy(h.X_front_over_a);
    if (!started) {{ ctx.moveTo(px, py); started = true; }} else ctx.lineTo(px, py);
  }});
  ctx.strokeStyle = '#38bdf8'; ctx.lineWidth = 2.2; ctx.stroke();

  IF_DB.martin_moyce.forEach(pt => {{
    if (pt.T_star > tMax) return;
    ctx.fillStyle = '#fbbf24';
    ctx.beginPath(); ctx.arc(tToPx(pt.T_star), xToPy(pt.X_over_a), 3.6, 0, 2 * Math.PI); ctx.fill();
  }});
  ctx.strokeStyle = '#475569'; ctx.lineWidth = 1; ctx.strokeRect(lx0, botT, subW, botH);
  ctx.fillStyle = '#cbd5e1'; ctx.textAlign = 'left';
  ctx.fillText('Surge X/a: Goya (cyan) vs Exp (●)', lx0 + 6, botT + 14);
  ctx.textAlign = 'center';
  [0, 1, 2].forEach(ts => ctx.fillText('T*=' + ts, tToPx(ts), H - 10));

  // Right chart: 3D Obstacle Impact Force Fx(t) [N] over t in [0, 0.72s]
  const rx0 = padL + subW + 38;
  for (let g = 0; g <= 3; g++) {{
    const py = botT + (g / 3) * botH;
    ctx.strokeStyle = 'rgba(148, 163, 184, 0.15)';
    ctx.beginPath(); ctx.moveTo(rx0, py); ctx.lineTo(rx0 + subW, py); ctx.stroke();
  }}
  const fMax = 46.0, tEnd = 0.72;
  ctx.beginPath();
  IF_DB.history.forEach((h, i) => {{
    const px = rx0 + (h.t_sec / tEnd) * subW;
    const py = botT + botH - (Math.max(0, h.obstacle_fx_N) / fMax) * botH;
    if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
  }});
  ctx.strokeStyle = '#34d399'; ctx.lineWidth = 2.2; ctx.stroke();
  // Vertical marker for selected snapshot time!
  const markX = rx0 + (sl.t_sec / tEnd) * subW;
  ctx.save(); ctx.strokeStyle = '#fbbf24'; ctx.setLineDash([4, 3]);
  ctx.beginPath(); ctx.moveTo(markX, botT); ctx.lineTo(markX, botT + botH); ctx.stroke(); ctx.restore();

  ctx.strokeStyle = '#475569'; ctx.strokeRect(rx0, botT, subW, botH);
  ctx.fillStyle = '#cbd5e1'; ctx.textAlign = 'left';
  ctx.fillText('3D Obstacle Slamming Fx(t) [0..42 N]', rx0 + 6, botT + 14);
  ctx.textAlign = 'center';
  [0.0, 0.36, 0.72].forEach(tm => ctx.fillText(tm.toFixed(2) + 's', rx0 + (tm / tEnd) * subW, H - 10));
}}

function renderInterFoamTowing() {{
  const canvas = document.getElementById('if-towing-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const W = canvas.width, H = canvas.height;
  const padL = 48, padR = 16, padT = 16, padB = 34;
  const pw = W - padL - padR, ph = H - padT - padB;
  ctx.fillStyle = '#0b1120';
  ctx.fillRect(0, 0, W, H);

  const mode = document.getElementById('if-tow-mode').value;
  const dx = IF_TOW.grid.dx_m;

  if (mode === 'xz') {{
    const sl = IF_TOW.semispan_xz;
    const nx = sl.nx, nz = sl.nz;
    const img = ctx.createImageData(pw, ph);
    const data = img.data;
    for (let py = 0; py < ph; py++) {{
      const fz = (1 - py / (ph - 1)) * (nz - 1);
      const izN = Math.round(fz);
      for (let px = 0; px < pw; px++) {{
        const fx = (px / (pw - 1)) * (nx - 1);
        const ixN = Math.round(fx);
        let rgb;
        if (sl.solid[ixN][izN]) {{
          rgb = [226, 232, 240];
        }} else {{
          const a = bilerpGrid(sl.alpha, nx, nz, fx, fz);
          const sr = bilerpGrid(sl.speed_ratio, nx, nz, fx, fz);
          rgb = twoPhaseRGB(a, sr / 1.50);
        }}
        const off = (py * pw + px) * 4;
        data[off] = rgb[0]; data[off + 1] = rgb[1]; data[off + 2] = rgb[2]; data[off + 3] = 255;
      }}
    }}
    ctx.putImageData(img, padL, padT);
    // Calm water level reference line z_ref = 1.04 m
    const pyRef = padT + (1 - sl.z_ref_cell / (nz - 1)) * ph;
    ctx.save(); ctx.strokeStyle = 'rgba(251, 191, 36, 0.75)'; ctx.setLineDash([5, 4]);
    ctx.beginPath(); ctx.moveTo(padL, pyRef); ctx.lineTo(padL + pw, pyRef); ctx.stroke(); ctx.restore();

    ctx.strokeStyle = '#475569'; ctx.strokeRect(padL, padT, pw, ph);
    ctx.fillStyle = '#e2e8f0'; ctx.font = '10.5px "JetBrains Mono", Menlo, monospace';
    ctx.textAlign = 'left';
    ctx.fillText('Semispan y=+0.26m · Amber dashed: undisturbed waterplane z=1.04m', padL + 8, padT + 15);
    ctx.textAlign = 'center';
    [0, 1, 2, 3, 3.8].forEach(xm => ctx.fillText(xm.toFixed(1) + 'm', padL + (xm / (nx * dx)) * pw, H - 11));
    ctx.textAlign = 'right';
    [0.0, 0.5, 1.0, 1.5, 1.9].forEach(zm => ctx.fillText(zm.toFixed(1) + 'm', padL - 5, padT + (1 - zm / (nz * dx)) * ph + 3));
  }} else {{
    const fs = IF_TOW.free_surface_xy;
    const nx = fs.nx, ny = fs.ny;
    const img = ctx.createImageData(pw, ph);
    const data = img.data;
    for (let py = 0; py < ph; py++) {{
      const fy = (1 - py / (ph - 1)) * (ny - 1);
      const iyN = Math.round(fy);
      for (let px = 0; px < pw; px++) {{
        const fx = (px / (pw - 1)) * (nx - 1);
        const ixN = Math.round(fx);
        let rgb;
        if (fs.strut_mask[ixN][iyN]) {{
          rgb = [226, 232, 240];
        }} else {{
          const eta = bilerpGrid(fs.eta_mm, nx, ny, fx, fy);
          rgb = wakeColorRGB(eta * 0.16);
          if (fs.foil_mask[ixN][iyN]) {{
            rgb = [Math.round(rgb[0] * 0.80 + 15), Math.round(rgb[1] * 0.80 + 45), Math.round(rgb[2] * 0.80 + 35)];
          }}
        }}
        const off = (py * pw + px) * 4;
        data[off] = rgb[0]; data[off + 1] = rgb[1]; data[off + 2] = rgb[2]; data[off + 3] = 255;
      }}
    }}
    ctx.putImageData(img, padL, padT);
    ctx.strokeStyle = '#475569'; ctx.strokeRect(padL, padT, pw, ph);
    ctx.fillStyle = '#0f172a'; ctx.font = '600 10.5px "JetBrains Mono", Menlo, monospace';
    ctx.textAlign = 'left';
    ctx.fillText('2D Free-Surface Elevation η(x,y) · White: piercing T-strut · Shaded: submerged foil', padL + 8, padT + 15);
    ctx.fillStyle = '#cbd5e1';
    ctx.textAlign = 'center';
    [0, 1, 2, 3, 3.8].forEach(xm => ctx.fillText(xm.toFixed(1) + 'm', padL + (xm / (nx * dx)) * pw, H - 11));
    ctx.textAlign = 'right';
    [-0.9, -0.45, 0.0, 0.45, 0.9].forEach(ym => {{
      const py = padT + (0.5 - ym / (ny * dx)) * ph;
      ctx.fillText((ym >= 0 ? '+' : '') + ym.toFixed(1) + 'm', padL - 5, py + 3);
    }});
  }}
}}

document.getElementById('if-db-snap').addEventListener('change', renderInterFoamDamBreak);
document.getElementById('if-tow-mode').addEventListener('change', renderInterFoamTowing);

const ifDbC = document.getElementById('if-dambreak-canvas');
ifDbC.addEventListener('mousemove', e => {{
  const rect = ifDbC.getBoundingClientRect();
  const cx = (e.clientX - rect.left) * (ifDbC.width / rect.width);
  const cy = (e.clientY - rect.top) * (ifDbC.height / rect.height);
  const padL = 46, padR = 16, topT = 14, topH = 178;
  const pw = ifDbC.width - padL - padR;
  if (cx < padL || cx > padL + pw || cy < topT || cy > topT + topH) return;
  const sl = IF_DB.slices[document.getElementById('if-db-snap').value];
  const ix = Math.min(IF_DB.grid.nx - 1, Math.max(0, Math.round(((cx - padL) / pw) * (IF_DB.grid.nx - 1))));
  const iz = Math.min(IF_DB.grid.nz - 1, Math.max(0, Math.round((1 - (cy - topT) / topH) * (IF_DB.grid.nz - 1))));
  const xm = ((ix + 0.5) * IF_DB.grid.dx_m).toFixed(2), zm = ((iz + 0.5) * IF_DB.grid.dx_m).toFixed(2);
  document.getElementById('if-db-readout').textContent = sl.solid[ix][iz]
    ? '(x=' + xm + 'm, z=' + zm + 'm) → Solid 3D Obstacle / Wall'
    : '(x=' + xm + 'm, z=' + zm + 'm) → α_water=' + sl.alpha[ix][iz].toFixed(2) + ', |U|=' + sl.speed[ix][iz].toFixed(2) + ' m/s';
}});

const ifTowC = document.getElementById('if-towing-canvas');
ifTowC.addEventListener('mousemove', e => {{
  const rect = ifTowC.getBoundingClientRect();
  const cx = (e.clientX - rect.left) * (ifTowC.width / rect.width);
  const cy = (e.clientY - rect.top) * (ifTowC.height / rect.height);
  const padL = 48, padR = 16, padT = 16, padB = 34;
  const pw = ifTowC.width - padL - padR, ph = ifTowC.height - padT - padB;
  if (cx < padL || cx > padL + pw || cy < padT || cy > padT + ph) return;
  const mode = document.getElementById('if-tow-mode').value;
  const dx = IF_TOW.grid.dx_m;
  if (mode === 'xz') {{
    const sl = IF_TOW.semispan_xz;
    const ix = Math.min(sl.nx - 1, Math.max(0, Math.round(((cx - padL) / pw) * (sl.nx - 1))));
    const iz = Math.min(sl.nz - 1, Math.max(0, Math.round((1 - (cy - padT) / ph) * (sl.nz - 1))));
    document.getElementById('if-tow-readout').textContent = sl.solid[ix][iz]
      ? '(x=' + (ix * dx).toFixed(2) + 'm, z=' + (iz * dx).toFixed(2) + 'm) → Submerged NACA-4415 Foil'
      : '(x=' + (ix * dx).toFixed(2) + 'm, z=' + (iz * dx).toFixed(2) + 'm) → α=' + sl.alpha[ix][iz].toFixed(2) + ', |U|/U∞=' + sl.speed_ratio[ix][iz].toFixed(2);
  }} else {{
    const fs = IF_TOW.free_surface_xy;
    const ix = Math.min(fs.nx - 1, Math.max(0, Math.round(((cx - padL) / pw) * (fs.nx - 1))));
    const iy = Math.min(fs.ny - 1, Math.max(0, Math.round((1 - (cy - padT) / ph) * (fs.ny - 1))));
    const ym = ((iy + 0.5 - 0.5 * fs.ny) * dx).toFixed(2);
    document.getElementById('if-tow-readout').textContent =
      '(x=' + (ix * dx).toFixed(2) + 'm, y=' + ym + 'm) → Free-surface η = ' + (fs.eta_mm[ix][iy] >= 0 ? '+' : '') + fs.eta_mm[ix][iy].toFixed(1) + ' mm';
  }}
}});

renderInterFoamDamBreak();
renderInterFoamTowing();

// =========================================================================
// Section 3: Interactive 130-Snapshot MDL Performance vs. Compression Plots
// =========================================================================
const MDL_PERF = {json.dumps(mdl_perf_data["suites"], separators=(",", ":"))};
let mdlHoveredIdx = -1;
let mdlPointCoords = {{ c99: [], metal: [] }};

const STAGE_PALETTE = ['#fb7185', '#fbbf24', '#38bdf8', '#34d399', '#c084fc'];

function drawMDLTrajectoryCanvas(canvasId, metricKey, iqrKey, unitMode, suiteKey) {{
  const canvas = document.getElementById(canvasId);
  if (!canvas) return [];
  const ctx = canvas.getContext('2d');
  const W = canvas.width, H = canvas.height;
  const padL = 56, padR = 20, padT = 36, padB = 40;
  const pw = W - padL - padR, ph = H - padT - padB;

  ctx.fillStyle = '#071324';
  ctx.fillRect(0, 0, W, H);

  const recs = MDL_PERF[suiteKey].records;
  const scale = (unitMode === 'us') ? 1000.0 : 1.0;
  const unitLbl = (unitMode === 'us') ? 'µs' : 'ms';

  const lexVals = recs.map(r => r.total_lexemes);
  const maxLex = Math.max(...lexVals);
  const minLex = Math.min(...lexVals);
  const lexSpan = Math.max(10, maxLex - minLex);
  const xHi = maxLex + lexSpan * 0.06; // Left side (uncompressed)
  const xLo = Math.max(0, minLex - lexSpan * 0.08); // Right side (compressed)

  const yVals = recs.map(r => (r[metricKey] + (r[iqrKey] || 0) * 0.5) * scale);
  const yMax = Math.max(...yVals) * 1.16;
  const yMin = 0.0;

  const toX = lex => padL + ((xHi - lex) / (xHi - xLo)) * pw;
  const toY = val => padT + ph - ((val - yMin) / (yMax - yMin)) * ph;

  // Subtle gridlines
  ctx.strokeStyle = 'rgba(148, 163, 184, 0.14)';
  ctx.lineWidth = 1;
  for (let g = 1; g <= 4; g++) {{
    const gy = padT + (g / 5) * ph;
    ctx.beginPath(); ctx.moveTo(padL, gy); ctx.lineTo(padL + pw, gy); ctx.stroke();
  }}

  // Group records by stage in order
  const stages = [];
  const stageMap = {{}};
  recs.forEach((r, idx) => {{
    if (!stageMap[r.stage]) {{
      stageMap[r.stage] = {{ id: r.stage, label: r.stage_label, rows: [] }};
      stages.push(stageMap[r.stage]);
    }}
    stageMap[r.stage].rows.push({{ r, idx }});
  }});

  // Draw Stage 0 blind syntactic Re-Pair fixed-point vertical wall
  const s0Fixed = stages[0].rows[stages[0].rows.length - 1].r;
  const wallX = toX(s0Fixed.total_lexemes);
  ctx.save();
  ctx.setLineDash([5, 4]);
  ctx.strokeStyle = 'rgba(251, 113, 133, 0.55)';
  ctx.lineWidth = 1.4;
  ctx.beginPath(); ctx.moveTo(wallX, padT); ctx.lineTo(wallX, padT + ph); ctx.stroke();
  ctx.restore();
  ctx.fillStyle = '#fda4af';
  ctx.font = '10px "JetBrains Mono", Menlo, monospace';
  ctx.textAlign = (wallX > padL + pw * 0.62) ? 'right' : 'left';
  ctx.fillText('Stage 0 Re-Pair Wall (' + s0Fixed.total_lexemes + ' lex)', wallX + (ctx.textAlign === 'right' ? -6 : 6), padT + ph - 8);

  // Outer-loop re-alignment jump arcs: from Stage s FIXED POINT (diamond) -> Stage s+1 iter 0 (unfrozen/re-aligned start)
  ctx.save();
  ctx.setLineDash([4, 3]);
  ctx.strokeStyle = 'rgba(192, 132, 252, 0.55)';
  ctx.lineWidth = 1.4;
  for (let sIdx = 0; sIdx < stages.length - 1; sIdx++) {{
    const fpPrev = stages[sIdx].rows[stages[sIdx].rows.length - 1].r;
    const stNext = stages[sIdx + 1].rows[0].r;
    const x0 = toX(fpPrev.total_lexemes), y0 = toY(fpPrev[metricKey] * scale);
    const x1 = toX(stNext.total_lexemes), y1 = toY(stNext[metricKey] * scale);
    ctx.beginPath();
    ctx.moveTo(x0, y0);
    ctx.quadraticCurveTo((x0 + x1) * 0.5, Math.min(y0, y1) - 10, x1, y1);
    ctx.stroke();
  }}
  // Also connect the sequence of Fixed-Point Pareto diamonds lightly
  ctx.setLineDash([2, 3]);
  ctx.strokeStyle = 'rgba(226, 232, 240, 0.30)';
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  stages.forEach((st, sIdx) => {{
    const fp = st.rows[st.rows.length - 1].r;
    const px = toX(fp.total_lexemes), py = toY(fp[metricKey] * scale);
    if (sIdx === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
  }});
  ctx.stroke();
  ctx.restore();

  const hitList = [];

  // Draw each stage's horizontal fixed-point iteration trajectory & points
  stages.forEach((st, sIdx) => {{
    const col = STAGE_PALETTE[sIdx % STAGE_PALETTE.length];
    ctx.strokeStyle = col;
    ctx.lineWidth = 2.0;
    ctx.beginPath();
    st.rows.forEach((item, k) => {{
      const px = toX(item.r.total_lexemes);
      const py = toY(item.r[metricKey] * scale);
      if (k === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }});
    ctx.stroke();

    st.rows.forEach(item => {{
      const r = item.r;
      const val = r[metricKey] * scale;
      const iqr = (r[iqrKey] || 0) * scale;
      const px = toX(r.total_lexemes), py = toY(val);
      hitList.push({{ px, py, idx: item.idx, r, col }});

      // IQR vertical error bar
      if (iqr > 0) {{
        const yTop = toY(Math.min(yMax, val + 0.5 * iqr));
        const yBot = toY(Math.max(0, val - 0.5 * iqr));
        ctx.strokeStyle = col;
        ctx.globalAlpha = 0.55;
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.moveTo(px, yTop); ctx.lineTo(px, yBot);
        ctx.moveTo(px - 2.5, yTop); ctx.lineTo(px + 2.5, yTop);
        ctx.moveTo(px - 2.5, yBot); ctx.lineTo(px + 2.5, yBot);
        ctx.stroke();
        ctx.globalAlpha = 1.0;
      }}

      const isHov = (item.idx === mdlHoveredIdx);
      if (r.is_fixed_point) {{
        // Diamond marker for fixed-point wall
        const rad = isHov ? 7.5 : 5.8;
        ctx.fillStyle = col;
        ctx.beginPath();
        ctx.moveTo(px, py - rad);
        ctx.lineTo(px + rad, py);
        ctx.lineTo(px, py + rad);
        ctx.lineTo(px - rad, py);
        ctx.closePath();
        ctx.fill();
        ctx.strokeStyle = '#0f172a';
        ctx.lineWidth = 1.3;
        ctx.stroke();
        if (isHov) {{
          ctx.strokeStyle = '#ffffff';
          ctx.lineWidth = 2.0;
          ctx.stroke();
        }}
      }} else {{
        const rad = isHov ? 5.5 : 3.3;
        ctx.fillStyle = isHov ? '#ffffff' : col;
        ctx.beginPath();
        ctx.arc(px, py, rad, 0, Math.PI * 2);
        ctx.fill();
      }}
    }});
  }});

  // Legend along top strip
  let lx = padL;
  ctx.font = '10.5px -apple-system, BlinkMacSystemFont, "Inter", sans-serif';
  ctx.textAlign = 'left';
  stages.forEach((st, sIdx) => {{
    const col = STAGE_PALETTE[sIdx % STAGE_PALETTE.length];
    const fp = st.rows[st.rows.length - 1].r;
    const shortLbl = st.id + ' (' + st.rows.length + ' steps → ' + fp.total_lexemes + ' lex)';
    ctx.fillStyle = col;
    ctx.fillRect(lx, 12, 9, 9);
    ctx.fillStyle = '#e2e8f0';
    ctx.fillText(shortLbl, lx + 13, 20);
    lx += ctx.measureText(shortLbl).width + 24;
  }});

  // Axes frame & ticks
  ctx.strokeStyle = '#475569';
  ctx.lineWidth = 1.1;
  ctx.strokeRect(padL, padT, pw, ph);

  ctx.fillStyle = '#cbd5e1';
  ctx.font = '10.5px "JetBrains Mono", Menlo, monospace';
  ctx.textAlign = 'right';
  for (let g = 0; g <= 4; g++) {{
    const v = yMin + (1 - g / 4) * (yMax - yMin);
    const gy = padT + (g / 4) * ph;
    const fmt = (v >= 20) ? v.toFixed(1) : ((v >= 1) ? v.toFixed(2) : v.toFixed(3));
    ctx.fillText(fmt + unitLbl, padL - 6, gy + 3);
  }}

  ctx.textAlign = 'center';
  for (let g = 0; g <= 4; g++) {{
    const lxVal = Math.round(xHi - (g / 4) * (xHi - xLo));
    const gx = padL + (g / 4) * pw;
    ctx.fillText(lxVal + '', gx, padT + ph + 16);
  }}
  ctx.fillStyle = '#94a3b8';
  ctx.fillText('Total Corpus Lexemes (left → right = iterative compression towards fixed point)', padL + pw / 2, H - 7);

  return hitList;
}}

function renderMDLPerfCanvases() {{
  const suiteKey = document.getElementById('mdl-perf-suite').value;
  const cUnit = 'ms';
  const mUnit = (suiteKey === 'k1_quad') ? 'us' : 'ms';

  const recs = MDL_PERF[suiteKey].records;
  const rStart = recs.find(r => r.is_fixed_point); // Stage 0 fixed point
  const rEnd = recs[recs.length - 1];              // Final stage fixed point
  const cSpeedup = (rStart.c99_ms / rEnd.c99_ms).toFixed(2);
  const mSpeedup = (rStart.metal_ms / rEnd.metal_ms).toFixed(2);

  document.getElementById('mdl-c99-badge').textContent =
    cSpeedup + '× C99 Speedup (' + rStart.total_lexemes + ' → ' + rEnd.total_lexemes + ' fixed-pt lex)';
  document.getElementById('mdl-metal-badge').textContent =
    (suiteKey === 'k1_quad')
      ? '119 GB/s Roofline (~26.4 µs · 620M panels/s)'
      : (mSpeedup + '× Metal GPU Speedup (±' + (rEnd.metal_iqr_ms * 1000).toFixed(1) + ' µs IQR)');

  mdlPointCoords.c99 = drawMDLTrajectoryCanvas('mdl-c99-canvas', 'c99_ms', 'c99_iqr_ms', cUnit, suiteKey);
  mdlPointCoords.metal = drawMDLTrajectoryCanvas('mdl-metal-canvas', 'metal_ms', 'metal_iqr_ms', mUnit, suiteKey);
}}

function bindMDLHover(canvasId, coordKey) {{
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  canvas.addEventListener('mousemove', e => {{
    const rect = canvas.getBoundingClientRect();
    const cx = (e.clientX - rect.left) * (canvas.width / rect.width);
    const cy = (e.clientY - rect.top) * (canvas.height / rect.height);
    const pts = mdlPointCoords[coordKey] || [];
    let best = -1, bestD2 = 900; // 30px radius
    for (let i = 0; i < pts.length; i++) {{
      const dx = pts[i].px - cx, dy = pts[i].py - cy;
      const d2 = dx * dx + dy * dy;
      if (d2 < bestD2) {{ bestD2 = d2; best = i; }}
    }}
    const nextIdx = (best >= 0) ? pts[best].idx : -1;
    if (nextIdx !== mdlHoveredIdx) {{
      mdlHoveredIdx = nextIdx;
      renderMDLPerfCanvases();
    }}
    if (best >= 0) {{
      const r = pts[best].r;
      const fpTag = r.is_fixed_point ? ' [FIXED POINT]' : (' [iter ' + r.iter + ']');
      document.getElementById('mdl-c99-readout').textContent =
        r.stage + fpTag + ' · ' + r.total_lexemes + ' lex (' + r.dict_words + 'w, ' + r.arm64_insns + ' ARM64 insns, SHA ' + r.c99_sha256 + ')';
      const mStr = (r.metal_ms < 0.1)
        ? ((r.metal_ms * 1000).toFixed(2) + ' ± ' + (r.metal_iqr_ms * 1000).toFixed(2) + ' µs')
        : (r.metal_ms.toFixed(4) + ' ± ' + r.metal_iqr_ms.toFixed(4) + ' ms');
      document.getElementById('mdl-metal-readout').textContent =
        'C99: ' + r.c99_ms.toFixed(3) + ' ms · Metal: ' + mStr;
    }}
  }});
  canvas.addEventListener('mouseleave', () => {{
    if (mdlHoveredIdx !== -1) {{
      mdlHoveredIdx = -1;
      renderMDLPerfCanvases();
    }}
  }});
}}

document.getElementById('mdl-perf-suite').addEventListener('change', () => {{
  mdlHoveredIdx = -1;
  renderMDLPerfCanvases();
}});
bindMDLHover('mdl-c99-canvas', 'c99');
bindMDLHover('mdl-metal-canvas', 'metal');
renderMDLPerfCanvases();
</script>
</body>
</html>
"""

os.makedirs(DOCS_DIR, exist_ok=True)
out_html = os.path.join(DOCS_DIR, "index.html")
with open(out_html, "w", encoding="utf-8") as f:
    f.write(HTML_PAGE)

with open(os.path.join(DOCS_DIR, ".nojekyll"), "w", encoding="utf-8") as f:
    f.write("")

print(f"Generated {out_html} ({len(HTML_PAGE):,} bytes) and docs/.nojekyll!")
