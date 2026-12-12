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
        <div class="sub">51 SLOC Kochin (1,011 lexemes), 156 SLOC Auto-Adjoint, 64 SLOC 3D URANS (7.3&times; MDL)</div>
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
        <div class="val amber">321.7 MLUPS</div>
        <div class="lbl">3D Re=10<sup>6</sup> LBM-SA URANS</div>
        <div class="sub">221,184 3D cells (4.42M DOFs/step) in 0.69 ms/step on M1 GPU (79.2% of DRAM roofline!)</div>
      </div>
    </div>
  </div>
</header>

<nav class="toc">
  <div class="container">
    <a href="#wake-viz">Live GPU Kelvin Wake</a>
    <a href="#journey">From Goy to Goya</a>
    <a href="#benchmarks">Chine vs. Goya Benchmarks</a>
    <a href="#compression">MDL Compression</a>
    <a href="#code-examples">Source Comparisons</a>
    <a href="#full-source">51-Line Kochin</a>
    <a href="#adjoint-opt">Reverse-Mode AD &amp; Hull Opt</a>
    <a href="#urans-3d">3D GPU URANS (321.7 MLUPS)</a>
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
  <!-- SECTION 3: HEAD-TO-HEAD PERFORMANCE & PARITY BENCHMARKS               -->
  <!-- ===================================================================== -->
  <section id="benchmarks">
    <h2>3. Head-to-Head Benchmark: <code class="inline">Chine</code> (Swift / GCD / MLX-Metal) vs. <code class="inline">Goya</code></h2>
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
  <!-- SECTION 4: CODE SIZE & MDL COMPRESSION TRAJECTORY                     -->
  <!-- ===================================================================== -->
  <section id="compression">
    <h2>4. Codebase Size &amp; MDL Dictionary Growth (<code class="inline">K1 &rarr; K5</code>)</h2>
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
  <!-- SECTION 5: SIDE-BY-SIDE SOURCE CODE EXAMPLES                          -->
  <!-- ===================================================================== -->
  <section id="code-examples">
    <h2>5. Side-by-Side Source Code Examples &amp; Architectural Insights</h2>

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
  <!-- SECTION 6: COMPLETE 51-SLOC / 1,011-LEXEME GOYA SOURCE                -->
  <!-- ===================================================================== -->
  <section id="full-source">
    <h2>6. Complete 51-Line <code class="inline">kochin.goya</code> Hydrodynamics Engine (1,011 Lexemes)</h2>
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
  <!-- SECTION 7: REVERSE-MODE DIFFERENTIABLE GOYA & 3D HULL OPTIMIZATION    -->
  <!-- ===================================================================== -->
  <section id="adjoint-opt">
    <h2>7. Reverse-Mode Differentiable Goya (<code class="inline">./goya grad</code>) &amp; 3D Wave-Cancellation Hull Optimization</h2>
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
  <!-- SECTION 8: 3D GPU LBM D3Q19 + SPALART-ALLMARAS URANS (Re = 10^6)      -->
  <!-- ===================================================================== -->
  <section id="urans-3d">
    <h2>8. 3D GPU Lattice&ndash;Boltzmann D3Q19 + Spalart&ndash;Allmaras Unsteady RANS (<em>Re</em> = 10<sup>6</sup>, 321.7 MLUPS in 64 Lines)</h2>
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
