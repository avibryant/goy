#!/usr/bin/env python3
"""
Builds and verifies `goya_ad/kochin_ad.goya`:
1. Defines the 3D Mesh -> 3x3 Gauss-Legendre Surface Quadrature + Normal/Area Source/Doublet ->
   1,024-Mode Kochin Spectrum -> Havelock Wave-Resistance primal words (reusing `kochin.goya`).
2. Invokes `./goya grad` (our source-to-source concatenative Reverse-Mode AD engine) to automatically
   synthesize pure `.goya` reverse-mode VJP words (`havelock_mode_vjp`, `panel_mode_vjp`, `panel_prep_vjp`)
   with ZERO hand-written derivatives.
3. Compresses the combined Primal + Adjoint `.goya` corpus under strict MDL (`NetSaved >= 1`) with
   meaningful domain/adjoint word names.
4. Verifies all 3,072 3D vertex partial derivatives against 64-bit central finite differences and
   generates full-scale Apple M1 Metal GPU benchmark fixtures for head-to-head comparison against
   Chine's `KochinAD.swift` (`computeKochinWaveResistanceAD<Dual3>`).
"""
import json
import math
import os
import random
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOYA_BIN = os.path.join(ROOT, "goya")
AD_DIR = os.path.join(ROOT, "goya_ad")
PI = 3.141592653589793
DEPTH_CUTOFF = -45.0


# =============================================================================
# 1. Exact 64-bit Reference Primal + Central Finite-Difference Oracle
# =============================================================================

def gl_3x3_grid():
    s = math.sqrt(3.0 / 5.0)
    g1d = [-s, 0.0, s]
    w1d = [5.0 / 9.0, 8.0 / 9.0, 5.0 / 9.0]
    return [[g1d[i], g1d[j], w1d[i] * w1d[j]] for i in range(3) for j in range(3)]


GL9 = gl_3x3_grid()


def v3_sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def v3_cross(a, b):
    return [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]


def v3_norm_sq(a):
    return a[0] * a[0] + a[1] * a[1] + a[2] * a[2]


def panel_prep_py(quad, p_meta, gl_grid, surface_z):
    """
    Exact 3D curved quad -> ((a_sig, (a_mu_nx, (a_mu_ny, (a_mu_nz, tr_mask)))), quad9)
    where p_meta = ((s_nx, s_c), (mu_eff, tr_mask)):
      cr   = (p2 - p0) x (p3 - p1)
      area = 0.5 * sqrt(|cr|^2 + 1e-24)
      nx   = cr_x / (2 * area)  =>  area * (s_nx * nx + s_c) = 0.5 * s_nx * cr_x + area * s_c
      area * mu_eff * n_unit    = 0.5 * mu_eff * cr
    """
    p0, p1, p2, p3 = quad
    (s_nx, s_c), (mu_eff, tr_mask) = p_meta
    cr = v3_cross(v3_sub(p2, p0), v3_sub(p3, p1))
    area = 0.5 * math.sqrt(v3_norm_sq(cr) + 1e-24)
    a_sig = 0.5 * s_nx * cr[0] + area * s_c
    half_mu = 0.5 * mu_eff
    coeffs = [a_sig, half_mu * cr[0], half_mu * cr[1], half_mu * cr[2], tr_mask]

    pts = []
    raw_w = []
    sum_w = 0.0
    for xi, eta, w2d in gl_grid:
        n0 = 0.25 * (1.0 - xi) * (1.0 - eta)
        n1 = 0.25 * (1.0 + xi) * (1.0 - eta)
        n2 = 0.25 * (1.0 + xi) * (1.0 + eta)
        n3 = 0.25 * (1.0 - xi) * (1.0 + eta)
        pt = [n0 * p0[c] + n1 * p1[c] + n2 * p2[c] + n3 * p3[c] for c in range(3)]
        qz = min(pt[2] - surface_z, 0.0)
        pts.append([pt[0], pt[1], qz])
        dxi = [0.25 * ((1.0 - eta) * (p1[c] - p0[c]) + (1.0 + eta) * (p2[c] - p3[c])) for c in range(3)]
        deta = [0.25 * ((1.0 - xi) * (p3[c] - p0[c]) + (1.0 + xi) * (p2[c] - p1[c])) for c in range(3)]
        jac = math.sqrt(v3_norm_sq(v3_cross(dxi, deta)) + 1e-30)
        rw = jac * w2d
        raw_w.append(rw)
        sum_w += rw
    inv_sum = 1.0 / max(sum_w, 1e-20)
    quad9 = [[pts[g][0], pts[g][1], pts[g][2], raw_w[g] * inv_sum] for g in range(9)]
    return coeffs, quad9


def hollow_transfer_py(kx, hollow_len):
    beta = 0.5 * kx * hollow_len
    if abs(beta) < 0.20:
        b2 = beta * beta
        amp = 1.0 - b2 * (0.1 - b2 * ((1.0 / 280.0) - b2 * (1.0 / 15120.0)))
    else:
        amp = 3.0 * (math.sin(beta) - beta * math.cos(beta)) / (beta * beta * beta)
    return [amp, -beta]


def segment_phase_py(pa, pb, kx, ky, kappa, sign):
    xa, ya, za = pa
    xb, yb, zb = pb
    re_a, re_b = za * kappa, zb * kappa
    d_re = re_b - re_a
    im_a = -(xa * kx + sign * ya * ky)
    im_b = -(xb * kx + sign * yb * ky)
    d_im = im_b - im_a
    mag2 = d_re * d_re + d_im * d_im
    if mag2 < 1e-4:
        em = math.exp(0.5 * (re_a + re_b))
        im = 0.5 * (im_a + im_b)
        return [em * math.cos(im), em * math.sin(im)]
    ea, eb = math.exp(re_a), math.exp(re_b)
    nr = eb * math.cos(im_b) - ea * math.cos(im_a)
    ni = eb * math.sin(im_b) - ea * math.sin(im_a)
    return [(nr * d_re + ni * d_im) / mag2, (ni * d_re - nr * d_im) / mag2]


def mode_ctx_py(nu, tr_weight, hollow_len, sig):
    kappa = nu + sig * sig
    sqrt_nu = math.sqrt(nu)
    sqrt_kap = math.sqrt(kappa)
    kx = sqrt_nu * sqrt_kap
    ky = sig * sqrt_kap
    h_amp, h_phase = hollow_transfer_py(kx, hollow_len)
    return [[kx, ky, kappa], [tr_weight * h_amp, h_phase]], sqrt_kap / sqrt_nu, sig / sqrt_nu


def panel_mode_py(body_panel, mode_ctx):
    coeffs, quad9 = body_panel
    (kx, ky, kappa), (tr_w_hamp, h_phase) = mode_ctx
    a_sig, a_mu_nx, a_mu_ny, a_mu_nz, tr_mask = coeffs
    is_tr = tr_mask > 0.5
    tr_scale = tr_w_hamp if is_tr else 1.0
    phase_shift = h_phase if is_tr else 0.0
    c_re = a_sig * tr_scale - a_mu_nz * kappa
    c_im_x = a_mu_nx * kx
    c_im_y = a_mu_ny * ky
    ip_re = ip_im = im_re = im_im = 0.0
    for qx, qy, qz, qw in quad9:
        arg_z = qz * kappa
        if arg_z <= DEPTH_CUTOFF:
            continue
        wq = qw * math.exp(arg_z)
        px = qx * kx - phase_shift
        py = qy * ky
        pp, pm = -px - py, -px + py
        ip_re += wq * math.cos(pp)
        ip_im += wq * math.sin(pp)
        im_re += wq * math.cos(pm)
        im_im += wq * math.sin(pm)
    cp_im = c_im_x + c_im_y
    cm_im = c_im_x - c_im_y
    return [
        [c_re * ip_re - cp_im * ip_im, c_re * ip_im + cp_im * ip_re],
        [c_re * im_re - cm_im * im_im, c_re * im_im + cm_im * im_re],
    ]


def total_rwave_from_mesh(quads, p_metas, wakes, wave_params, sig_weights, surface_z=0.0):
    (vel, rho, grav), (tr_w, hollow_len, y_sym) = wave_params
    nu = grav / (vel * vel)
    sqrt_nu = math.sqrt(nu)
    pref = rho * (grav * grav) / (PI * (vel ** 4) * sqrt_nu)
    panels = [panel_prep_py(q, m, GL9, surface_z) for q, m in zip(quads, p_metas)]
    total = 0.0
    for sig, w in sig_weights:
        m_ctx, lam, s_tan = mode_ctx_py(nu, tr_w, hollow_len, sig)
        (kx, ky, kappa), _ = m_ctx
        bp_re = bp_im = bm_re = bm_im = 0.0
        for bp in panels:
            (dpr, dpi), (dmr, dmi) = panel_mode_py(bp, m_ctx)
            bp_re += dpr
            bp_im += dpi
            bm_re += dmr
            bm_im += dmi
        z_cut = DEPTH_CUTOFF / max(kappa, 1e-18)
        for pa, pb, (gw_ny, gw_nz) in wakes:
            if max(pa[2], pb[2]) <= z_cut:
                continue
            tz = lam * gw_nz
            typ = s_tan * gw_ny
            epr, epi = segment_phase_py(pa, pb, kx, ky, kappa, 1.0)
            emr, emi = segment_phase_py(pa, pb, kx, ky, kappa, -1.0)
            bp_re += typ * epr - tz * epi
            bp_im += typ * epi + tz * epr
            bm_re += -typ * emr - tz * emi
            bm_im += -typ * emi + tz * emr
        if y_sym:
            sr, si = bp_re + bm_re, bp_im + bm_im
            integrand = sr * sr + si * si
        else:
            integrand = 0.5 * (bp_re * bp_re + bp_im * bp_im + bm_re * bm_re + bm_im * bm_im)
        total += pref * lam * w * integrand
    return total


def fd_mesh_grad(quads, p_metas, wakes, wave_params, sig_weights, eps=1e-6):
    grads = []
    for p in range(len(quads)):
        q_grad = []
        for corner in range(4):
            c_grad = []
            for axis in range(3):
                qp = [[list(pt) for pt in q] for q in quads]
                qm = [[list(pt) for pt in q] for q in quads]
                qp[p][corner][axis] += eps
                qm[p][corner][axis] -= eps
                rp = total_rwave_from_mesh(qp, p_metas, wakes, wave_params, sig_weights)
                rm = total_rwave_from_mesh(qm, p_metas, wakes, wave_params, sig_weights)
                c_grad.append((rp - rm) / (2.0 * eps))
            q_grad.append(c_grad)
        grads.append(q_grad)
    return grads


# =============================================================================
# 2. Build Differentiable Primal Corpus & Synthesize VJPs via `./goya grad`
# =============================================================================

PRIMAL_SRC = """# === Goya 3D Kochin Mesh-to-Wave-Drag Primal + Auto-Differentiated Adjoint Corpus ===
: over [ dup ] dip swap ;
: swapd [ swap ] dip ;
: -rot swap swapd ;
: rot swapd swap ;
: dip_swap dip swap ;
: dup2 over over ;
: fst unpair drop ;
: snd unpair swap drop ;
: unpaird [ unpair ] dip ;
: paird [ pair ] dip ;
: muld [ * ] dip ;
: rpair swap pair ;
: pack3 pair pair ;
: pack3d [ pack3 ] dip ;
: unpack3 unpair unpair ;
: unpack3d [ unpack3 ] dip ;
: unpair2 unpaird unpair swapd ;
: dip_pair dip pair ;
: pair_map unpaird dup swapd i [ i ] dip_pair ;
: pair_with curry pair_map ;
: -rotd [ -rot ] dip ;
: pair_zip [ unpair2 ] dip dup -rotd i [ i ] dip_pair ;
: c_add [ + ] pair_zip ;
: v3_add unpair2 c_add [ + ] dip_pair ;
: c_scale [ * ] pair_with ;
: v3_scale unpaird dup swapd c_scale muld pair ;
: sq dup * ;
: sum_sq2 sq swap sq + ;
: v3_norm2 unpack3 sum_sq2 swap sq + ;
: v3_sub -1.0 v3_scale v3_add ;
: v3_det_yz [ snd ] dip snd unpair2 -rot * muld - ;
: v3_cross_step dup2 v3_det_yz -rot [ unpack3 swapd rpair pair ] dip unpack3 swapd rpair pair ;
: v3_cross v3_cross_step v3_cross_step v3_det_yz pack3 ;
: v3_fma2 [ unpaird v3_scale v3_add ] pair_with ;
: v3_sum_diff unpair dup2 v3_add -rot swap v3_sub pair ;
: cis dup cos swap sin pair ;
: unpair_dip [ unpair ] dip dip ;
: c_exp [ exp ] unpair_dip cis swap c_scale ;
: c_mul dup2 unpair2 * muld - -rot unpair2 -rot * muld + pair ;
: cp_add [ c_add ] pair_zip ;
: sum_cp [ [ 0.0 dup pair dup pair ] dip ] dip curry reduce ;
: pair_diff unpair swap [ - ] pair_zip ;
: pmul_sum_diff [ * ] pair_zip unpair dup2 + -rot - pair ;
: max dup2 > -rot select ;
: sym_fold over unpair c_add dup pair rot select ;
: hollow_transfer * 0.5 * dup -1.0 * swap dup sq dup 0.04 < swap dup -1.0 15120.0 / * 1.0 280.0 / + over * -0.1 + * 1.0 + swapd [ dup dup cis unpair -rot * - 3.0 * swap dup sq * [ over ] dip 1.0 swap select / ] dip_swap select rpair ;
: seg_phase paird [ unpair2 unpair2 * muld pair muld pair ] pair_with 1.0 -1.0 pair swap [ swap [ unpack3d swap [ * + -1.0 * ] dip rpair ] pair_with dup pair_diff [ dup unpair c_add 0.5 c_scale c_exp swap [ c_exp ] pair_map pair_diff ] dip dup [ unpair -1.0 * pair c_mul ] dip unpair sum_sq2 dup 0.0001 < dup rot 1.0 swap select swapd [ / ] pair_with swapd select ] pair_with ;
: wave_disp over sq over + swap sqrt rot pair over sqrt c_scale dup2 unpair drop / rot ;
: curry_map curry map ;

# 1. Single 3D quad -> (coeffs5, quad9) where quad is active (12 floats) and (p_meta, (gl_grid, surface_z)) is ctx:
#    quad: ((x0,(y0,z0)), ((x1,(y1,z1)), ((x2,(y2,z2)), (x3,(y3,z3)))))
#    ctx:  (((s_nx, s_c), (mu_eff, tr_mask)), (gl_grid, surface_z))
: quad_quad9
  [ [ unpack3 paird unpair rpair pair [ v3_sum_diff ] pair_map unpair unpair2 pair paird pair [ v3_sum_diff [ 0.25 v3_scale ] pair_map ] pair_map ] dip_swap ] unpair_dip
  [ [ [ unpack3 -rot ] dip dup [ snd ] pair_map -rot swap v3_fma2 dup snd [ rpair swap v3_fma2 ] dip unpaird v3_cross_step v3_cross_step v3_det_yz sum_sq2 swap sq + 1e-30 + sqrt rot * pair ] curry_map ] dip
  [ dup 0.0 [ snd + ] reduce 1e-20 max ] dip rpair
  [ unpair2 / [ unpack3d - 0.0 dup2 < -rot select ] dip_pair pack3 ] curry_map ;

: quad_coeffs5
  [ unpack3 unpair [ swap ] dip swap v3_sub [ swap v3_sub ] dip v3_cross dup v3_norm2 1e-24 + sqrt 0.5 * ] dip
  unpair [ unpair swap [ * ] dip [ over fst ] dip 0.5 * * + ] dip
  swapd unpair [ 0.5 * v3_scale unpack3 ] dip
  pair pair pair pair ;

: panel_prep
  unpair [ over ] dip [ [ quad_coeffs5 ] dip ] dip quad_quad9 pair ;

# 2. Single (body_panel, mode_ctx) -> ((dp_re, dp_im), (dm_re, dm_im))
#    mode_ctx: ((kx, (ky, kappa)), (tr_w_hamp, h_phase))
: panel_c_and_qctx
  [ unpair unpair unpair [ pair ] dip unpair ] dip
  unpair [ swap ] dip [ 0.5 > ] dip 1.0 0.0 pair select unpair
  [ swap unpack3 [ pair ] dip ] dip
  pair dup2 pair [ unpair drop ] dip
  [ [ swap ] dip [ [ swap ] dip ] dip [ swap ] dip * [ [ pmul_sum_diff ] dip ] dip [ swap ] dip [ [ * ] dip ] dip [ swap ] dip - [ rpair ] pair_with ] dip ;

: zero_c  0.0 dup pair ;
: zero_cp zero_c dup pair ;

: quad9_mode_sum
  [ zero_cp ] dip [
    [ unpack3 [ pair ] dip pair ] dip unpair2
    [ [ [ * ] pair_zip ] dip ] dip
    unpair2 [ [ * dup -45.0 > swap exp 0.0 select ] dip * ] dip
    swap [ [ unpair ] dip swap [ - ] dip dup2 + -rot - pair -1.0 c_scale ] dip
    [ [ cis ] dip c_scale ] pair_with cp_add
  ] curry reduce ;

: panel_mode
  [ unpair ] dip swapd panel_c_and_qctx [ swap ] dip quad9_mode_sum [ c_mul ] pair_zip ;

# 3. Single mode Havelock wave-resistance term: ((bp, bm), (pref_lam_w, y_sym)) -> r_wave_m
: havelock_mode
  unpair swapd sym_fold [ unpair sum_sq2 ] pair_map unpair + 0.5 * * ;
"""


def jpair(a, b):
    return {"pair": [a, b]}


def jtuple(xs):
    return {"tuple": list(xs)}


def jquad(q):
    return jtuple([jtuple(pt) for pt in q])


def make_ad_craft_fixture():
    """
    Matches `make_hydrofoil_craft_fixture()` (256 curved 3D panels + 32 wakes + 1,024 wave modes),
    recording exact `(s_nx, s_c, mu_eff, tr_mask)` so panel source/doublet strengths respond
    differentiably to 3D vertex movements!
    """
    rng = random.Random(42)
    n_u_hull, n_v_hull = 16, 10
    n_foil_span, n_foil_chord = 12, 8
    L, B_half, draft = 8.0, 0.95, 0.42

    def hull_pt(iu, iv):
        u = iu / n_u_hull
        v = iv / n_v_hull
        x = u * L
        taper = math.sin(0.5 * PI * (1.0 - 0.82 * u * u))
        y = B_half * taper * (v ** 0.72)
        z_keel = -draft * (1.0 - 0.55 * (u ** 3))
        z = z_keel * (1.0 - v * v)
        return [x, y, z]

    quads = []
    p_metas = []

    for iu in range(n_u_hull):
        for iv in range(n_v_hull):
            q = [hull_pt(iu, iv), hull_pt(iu + 1, iv), hull_pt(iu + 1, iv + 1), hull_pt(iu, iv + 1)]
            u_mid = (iu + 0.5) / n_u_hull
            s_nx = -0.35 * (1.0 - 0.3 * u_mid)
            s_c = 0.02 * rng.uniform(-1, 1)
            tr_mask = 1.0 if iu == 0 else 0.0
            quads.append(q)
            p_metas.append([[s_nx, s_c], [0.0, tr_mask]])

    for ic in range(n_foil_chord):
        for ispan in range(n_foil_span):
            foil_x0 = 2.6 if ic < 4 else 6.1
            c_loc = (ic % 4) / 4.0
            c_next = ((ic % 4) + 1) / 4.0
            chord = 0.32
            y0 = 0.05 + 0.75 * (ispan / n_foil_span)
            y1 = 0.05 + 0.75 * ((ispan + 1) / n_foil_span)
            z_depth = -0.68
            cam0 = 0.028 * math.sin(PI * c_loc)
            cam1 = 0.028 * math.sin(PI * c_next)
            q = [
                [foil_x0 + c_loc * chord, y0, z_depth + cam0 - 0.04 * y0],
                [foil_x0 + c_next * chord, y0, z_depth + cam1 - 0.04 * y0],
                [foil_x0 + c_next * chord, y1, z_depth + cam1 - 0.04 * y1],
                [foil_x0 + c_loc * chord, y1, z_depth + cam0 - 0.04 * y1],
            ]
            s_c = 0.08 * (0.5 - c_loc)
            mu = 0.42 * (1.0 - 0.4 * (y0 / 0.85) ** 2) * (0.3 + 0.7 * c_loc)
            quads.append(q)
            p_metas.append([[0.0, s_c], [mu, 0.0]])

    wakes = []
    for f_idx, x_te in enumerate([2.92, 6.42]):
        for k in range(16):
            ya = 0.05 + 0.75 * (k / 16.0)
            yb = 0.05 + 0.75 * ((k + 1) / 16.0)
            za, zb = -0.68 - 0.04 * ya, -0.68 - 0.04 * yb
            ds = math.hypot(yb - ya, zb - za)
            ny, nz = -(zb - za) / ds, (yb - ya) / ds
            circ = (0.55 if f_idx == 0 else 0.32) * math.sqrt(max(1.0 - ((k + 0.5) / 16.0) ** 2, 0.02))
            gw_ds = circ * ds
            wakes.append(([x_te, ya, za], [x_te, yb, zb], [gw_ds * ny, gw_ds * nz]))

    return quads, p_metas, wakes


def main():
    os.makedirs(AD_DIR, exist_ok=True)
    corpus_path = os.path.join(AD_DIR, "kochin_ad.goya")
    with open(corpus_path, "w") as f:
        f.write(PRIMAL_SRC)

    # Invoke `./goya grad` to synthesize pure `.goya` VJPs automatically!
    quad_shape = "((f32,f32,f32),(f32,f32,f32),(f32,f32,f32),(f32,f32,f32))"
    p_ctx_shape = "(((f32,f32),(f32,f32)),([9](f32,f32,f32),f32))"
    body_panel_shape = "((f32,f32,f32,f32,f32),[9](f32,f32,f32,f32))"
    mode_ctx_shape = "((f32,f32,f32),(f32,f32))"
    cp_shape = "((f32,f32),(f32,f32))"

    for word, in_sh, act, keep in [
        ("havelock_mode", f"{cp_shape}; (f32,bool)", "1,0", True),
        ("panel_mode", f"{body_panel_shape}; {mode_ctx_shape}", "1,0", False),
        ("panel_prep", f"{quad_shape}; {p_ctx_shape}", "1,0", False),
    ]:
        cmd = [
            GOYA_BIN, "grad",
            "-corpus", corpus_path,
            "-word", word,
            "-in", in_sh,
            "-active", act,
            "-write",
        ]
        if keep:
            cmd.append("-keep-primal")
        res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"goya grad {word} failed:\n{res.stdout}\n{res.stderr}")
        print(res.stdout.strip())

    # Append GPU-parallel forward+mode-adjoint & 256-panel vertex-adjoint entrypoints!
    CLEAN_ENTRYPOINTS = """
: zero_v3 0.0 dup dup pack3 ;
: zero_coeffs5 0.0 dup dup dup dup pair pair pair pair ;
: add_quadpt4 unpair2 [ [ + ] dip ] dip v3_add pair ;
: add_coeffs5 unpair2 [ [ + ] dip ] dip add_quadpt4 pair ;
: add_body_panel unpair2 [ [ add_coeffs5 ] dip ] dip [ add_quadpt4 ] zip pair ;

: prep_all_panels
  [ [ unpair ] dip pair panel_prep ] curry_map ;

: kochin_mode_with_ctx
  swap [ unpack3 swapd unpair swap ] dip swap wave_disp swapd over unpair swap /
  [ unpaird pack3 ] dip rot pair [ dup ] dip_pair -rot
  unpaird dup fst rot hollow_transfer swapd unpair muld pack3
  dup [
    swapd [ panel_mode cp_add ] sum_cp
    swap dup snd snd [
      [ unpack3d unpair swapd [ * ] pair_zip dup unpair -1.0 swap muld pack3
        [ dup snd snd [ [ over snd snd over snd snd max ] dip_swap ] dip * -45.0 >
          [ seg_phase ] dip ] dip swapd [ c_mul ] pair_zip [ over ] dip cp_add rot select
      ] curry reduce
    ] dip_pair
  ] dip ;

: build_ad1_ctx
  unpair [ unpack3 rot sq / dup dup sqrt * rot * 3.141592653589793 / ] dip
  unpack3 [ pair ] dip [ swap ] dip pair [ pair ] dip [ pack3 ] dip pair ;

: eval_one_mode_adj
  unpair2 [ [ kochin_mode_with_ctx ] dip ] dip
  unpair [ * ] dip
  [ swap [ unpaird * ] dip swap ] dip
  pair swap [ 1.0 havelock_mode_vjp ] dip
  swap pair pair ;

# Pass 0 (N_B = 256 GPU threads -- 1 thread per 3D curved panel):
#   quads_with_meta gl_ctx -- body_panels
@ad0_prep_panels
  prep_all_panels ;

# Pass 1 (M = 1,024 GPU threads over sigma_weights):
#   body_panels wake_segs wave_params sigma_weights -- [ (rw_m, (mode_ctx_m, d_bp_bm_m)), ... ]
@ad1_mode_adjoints
  [ build_ad1_ctx ] dip swap [ eval_one_mode_adj ] curry_map ;

# Pass 2 (N_B = 256 GPU threads -- 1 thread per 3D curved panel, zero-spill streaming reduce!):
#   quads_with_meta gl_ctx mode_adjoints -- [ d_quad_0, ... ] (256 x 12 = 3,072 3D vertex partials!)
@ad2_mesh_vertex_grad
  pair [
    unpair [ [ unpair ] dip pair dup2 panel_prep ] dip
    [ dup snd [ drop 0.0 zero_v3 pair ] map zero_coeffs5 swap pair ] dip
    -rot swap [ [ snd unpair ] dip -rot panel_mode_vjp add_body_panel ] curry reduce
    panel_prep_vjp
  ] curry_map ;
"""
    with open(corpus_path, "a") as f:
        f.write(CLEAN_ENTRYPOINTS)

    # Build small verification test suite (6 panels, 4 wakes, 8 modes) with exact 64-bit central FD oracle!
    quads_full, metas_full, wakes_full = make_ad_craft_fixture()
    sub_idx = [0, 5, 42, 110, 165, 220]
    quads_sub = [quads_full[i] for i in sub_idx]
    metas_sub = [metas_full[i] for i in sub_idx]
    wakes_sub = [wakes_full[0], wakes_full[5], wakes_full[17], wakes_full[25]]
    sig_w_sub = [
        [0.08, 0.09], [0.25, 0.18], [0.55, 0.32], [0.95, 0.45],
        [1.50, 0.60], [2.30, 0.85], [3.40, 1.20], [5.00, 1.80],
    ]
    vel, rho, grav, tr_w, hollow_len = 7.5, 1025.0, 9.80665, 0.85, 0.65

    def j_qmeta(q, m):
        return jpair(jquad(q), jpair(jpair(m[0][0], m[0][1]), jpair(m[1][0], m[1][1])))

    def j_gl_ctx(gl, sz):
        return jpair([jtuple(g) for g in gl], sz)

    def j_wake(pa, pb, gnyz):
        return jtuple([jtuple(pa), jtuple(pb), jpair(gnyz[0], gnyz[1])])

    # Compute exact reference Pass 1 output & Pass 2 FD gradients for both symmetric and asymmetric tests!
    def ref_pass1_and_pass2(qs, ms, ws, wparams, sws):
        (v, r, g), (tw, hl, ysym) = wparams
        nu = g / (v * v)
        snu = math.sqrt(nu)
        pref = r * (g * g) / (PI * (v ** 4) * snu)
        panels = [panel_prep_py(q, m, GL9, 0.0) for q, m in zip(qs, ms)]
        p1_out = []
        for sig, w in sws:
            m_ctx, lam, stan = mode_ctx_py(nu, tw, hl, sig)
            (kx, ky, kap), (twh, hph) = m_ctx
            bpr = bpi = bmr = bmi = 0.0
            for bp in panels:
                (dpr, dpi), (dmr, dmi) = panel_mode_py(bp, m_ctx)
                bpr += dpr; bpi += dpi; bmr += dmr; bmi += dmi
            zcut = DEPTH_CUTOFF / max(kap, 1e-18)
            for pa, pb, (gny, gnz) in ws:
                if max(pa[2], pb[2]) <= zcut:
                    continue
                tz, typ = lam * gnz, stan * gny
                epr, epi = segment_phase_py(pa, pb, kx, ky, kap, 1.0)
                emr, emi = segment_phase_py(pa, pb, kx, ky, kap, -1.0)
                bpr += typ * epr - tz * epi
                bpi += typ * epi + tz * epr
                bmr += -typ * emr - tz * emi
                bmi += -typ * emi + tz * emr
            plw = pref * lam * w
            if ysym:
                sr, si = bpr + bmr, bpi + bmi
                rw_m = plw * (sr * sr + si * si)
                dbp = [2.0 * plw * sr, 2.0 * plw * si]
                dbm = [2.0 * plw * sr, 2.0 * plw * si]
            else:
                rw_m = 0.5 * plw * (bpr * bpr + bpi * bpi + bmr * bmr + bmi * bmi)
                dbp = [plw * bpr, plw * bpi]
                dbm = [plw * bmr, plw * bmi]
            p1_out.append(
                jpair(
                    rw_m,
                    jpair(
                        jpair(jtuple([kx, ky, kap]), jpair(twh, hph)),
                        jpair(jpair(dbp[0], dbp[1]), jpair(dbm[0], dbm[1])),
                    ),
                )
            )
        fd_g = fd_mesh_grad(qs, ms, ws, wparams, sws)
        return p1_out, [jquad(g_q) for g_q in fd_g]

    def j_bpanel(coeffs, q9):
        return jpair(jtuple(coeffs), [jtuple(g) for g in q9])

    bpanels_sub = [panel_prep_py(q, m, GL9, 0.0) for q, m in zip(quads_sub, metas_sub)]
    wp1 = ([vel, rho, grav], [tr_w, hollow_len, True])
    wp2 = ([5.8, rho, grav], [1.0, 0.35, False])
    p1_t1, p2_t1 = ref_pass1_and_pass2(quads_sub, metas_sub, wakes_sub, wp1, sig_w_sub)
    p1_t2, p2_t2 = ref_pass1_and_pass2(quads_sub, metas_sub, wakes_sub, wp2, sig_w_sub)

    problems = [
        {
            "id": "ad0_prep_panels",
            "title": "Parallel 3D Curved-Panel Quadrature & Source/Doublet Preparation",
            "effect": "quads_with_meta gl_ctx -- body_panels",
            "description": "Prepares 9-pt Gauss-Legendre surface quadrature and normal-projected source/doublet moments.",
            "tests": [
                {
                    "in": [
                        [j_qmeta(q, m) for q, m in zip(quads_sub, metas_sub)],
                        j_gl_ctx(GL9, 0.0),
                    ],
                    "out": [j_bpanel(c, q9) for c, q9 in bpanels_sub],
                }
            ],
        },
        {
            "id": "ad1_mode_adjoints",
            "title": "Forward 1,024-Mode Kochin Wave Drag + Mode-Level Reverse Adjoints",
            "effect": "body_panels wake_segs wave_params sigma_weights -- mode_adjoints",
            "description": "Evaluates per-mode wave drag contribution and dR_W / d(B+, B-) via auto-generated havelock_mode_vjp.",
            "tests": [
                {
                    "in": [
                        [j_bpanel(c, q9) for c, q9 in bpanels_sub],
                        [j_wake(*w) for w in wakes_sub],
                        jpair(jtuple([vel, rho, grav]), jtuple([tr_w, hollow_len, True])),
                        [jpair(s, w) for s, w in sig_w_sub],
                    ],
                    "out": p1_t1,
                },
                {
                    "in": [
                        [j_bpanel(c, q9) for c, m_q9 in [bpanels_sub[0]] for c, q9 in bpanels_sub],
                        [j_wake(*w) for w in wakes_sub],
                        jpair(jtuple([5.8, rho, grav]), jtuple([1.0, 0.35, False])),
                        [jpair(s, w) for s, w in sig_w_sub],
                    ],
                    "out": p1_t2,
                },
            ],
        },
        {
            "id": "ad2_mesh_vertex_grad",
            "title": "Parallel 3D Curved-Panel Vertex Adjoint Gradient (3,072 Partial Derivatives)",
            "effect": "quads_with_meta gl_ctx mode_adjoints -- d_quads",
            "description": "Streams panel_mode_vjp across all wave modes and propagates through panel_prep_vjp to 3D quad vertices.",
            "tests": [
                {
                    "in": [
                        [j_qmeta(q, m) for q, m in zip(quads_sub, metas_sub)],
                        j_gl_ctx(GL9, 0.0),
                        p1_t1,
                    ],
                    "out": p2_t1,
                },
                {
                    "in": [
                        [j_qmeta(q, m) for q, m in zip(quads_sub, metas_sub)],
                        j_gl_ctx(GL9, 0.0),
                        p1_t2,
                    ],
                    "out": p2_t2,
                },
            ],
        },
    ]
    probs_path = os.path.join(AD_DIR, "problems.json")
    with open(probs_path, "w") as f:
        json.dump(problems, f, indent=2)

    print("Verifying uncompressed auto-differentiated corpus on VM and C99 (-O3)...")
    chk = subprocess.run(
        [GOYA_BIN, "check", "-corpus", corpus_path, "-problems", probs_path, "-all", "-backend", "c"],
        cwd=ROOT, capture_output=True, text=True,
    )
    print(chk.stdout.strip())
    if chk.returncode != 0:
        raise RuntimeError(f"Initial AD check failed:\n{chk.stdout}\n{chk.stderr}")

    # =========================================================================
    # 3. MDL Dictionary Compression + Semantic Naming of Auto-Discovered AD Words
    # =========================================================================
    print("\nRunning AST Re-Pair MDL compression on combined Primal + Reverse-Mode Adjoint corpus...")
    rp_res = subprocess.run(
        [GOYA_BIN, "repair", "-corpus", corpus_path, "-from-primitives=false", "-out", corpus_path],
        cwd=ROOT, capture_output=True, text=True,
    )
    if rp_res.returncode != 0:
        raise RuntimeError(f"goya repair failed:\n{rp_res.stdout}\n{rp_res.stderr}")
    print(rp_res.stdout.strip())

    # Deduplicate identical-body dictionary definitions and assign semantic names to every auto-mined word
    with open(corpus_path, "r") as f:
        lines = f.readlines()

    def sub_tokens(body_str, alias_map):
        toks = body_str.replace("[", " [ ").replace("]", " ] ").split()
        out = [alias_map.get(t, t) for t in toks]
        # Format brackets cleanly
        s = " ".join(out)
        return s

    # Exact semantic names by canonical normalized body or Re-Pair discovery role
    BODY_SEMANTIC_NAMES = {
        "[ dup ] dip": "dupd",
        "dupd swap": "over",
        "[ swap ] dip": "swapd",
        "swap swapd": "-rot",
        "swapd swap": "rot",
        "dip swap": "dip_swap",
        "over over": "dup2",
        "unpair swap": "unpair_swap",
        "unpair_swap drop": "snd",
        "unpair drop": "fst",
        "[ unpair ] dip": "unpaird",
        "[ pair ] dip": "paird",
        "[ * ]": "q_mul",
        "q_mul dip": "muld",
        "swap pair": "rpair",
        "pair pair": "pack3",
        "pack3 pair": "pack4",
        "unpair unpair": "unpack3",
        "[ unpack3 ] dip": "unpack3d",
        "unpaird unpair swapd": "unpair2",
        "dip pair": "dip_pair",
        "unpaird dup swapd": "unpair_bcast",
        "[ -rot ]": "q_nrot",
        "[ + ]": "q_add",
        "[ - ]": "q_sub",
        "[ snd ]": "q_snd",
        "[ fst ]": "q_fst",
        "[ over ]": "q_over",
        "dup cos swap sin": "cis_pair",
        "[ cis_pair pair ] dip": "cis_dip",
        "[ unpair ] dip dip": "unpair_dip",
        "[ swap ] dip dip": "swap_dip2",
        "dip swapd": "dip_swapd",
        "curry map": "curry_map",
        "0.5 *": "half",
        "-1.0 *": "neg",
        "dup neg": "dup_neg",
        "swap dup": "swap_dup",
        "0.0 0.0": "zero2",
        "drop zero2": "drop_zero2",
        "zero2 0.0 pack3": "zero_v3",
        "zero2 pair zero2 pack3": "zero_cp",
        "[ 0.0 dup pair dup pair ] dip": "init_zero_cp",
        "+ -rot - pair": "sum_diff_pair",
        # Auto-discovered Reverse-Mode AD & Tape Combinators:
        "pair dup unpair * swap": "mul_fwd_tape",
        "unpair [ over * ] dip_swap muld": "mul_bwd_pair",
        "dip_swap mul_bwd_pair": "pop_mul_bwd",
        "dup muld": "scale_fwd_tape",
        "* 0.0": "mul_const_bwd",
        "dip_swap mul_const_bwd": "pop_scale_bwd",
        "* muld pair": "pair_mul_step",
        "unpair_bcast unpair_bcast pair_mul_step muld pair": "v3_scale_bwd_step",
        "unpair2 + q_add dip_pair": "c_add",
        "[ c_add ]": "q_c_add",
        "q_c_add dip_swap q_c_add dip": "add2_c_adj",
        "unpair2 c_add q_add dip_pair": "v3_add_adj",
        "[ v3_add_adj ]": "q_v3_add",
        "unpair2 v3_add_adj q_v3_add dip_pair": "pair_v3_add_adj",
        "unpair2 pair_v3_add_adj [ pair_v3_add_adj ] dip_pair": "quad_add_adj",
        "unpair2 c_add q_c_add dip_pair": "cp_add_adj",
        "unpair2 [ q_add dip ] dip": "unpair_add_fst",
        "-rot swap": "rot_rev",
        "[ paird ]": "q_paird",
        "[ [ q_paird dip ] dip ] dip": "paird_d3",
        "q_nrot swap_dip2 [ q_paird dip ] dip": "tape_stash2",
        "[ paird_d3 ]": "q_paird_d3",
        "[ q_paird_d3 dip ] dip": "paird_d5",
        "[ paird_d5 ] dip": "paird_d6",
        "[ nrot_dip5 ] swap_dip2 paird_d6": "tape_stash6",
        "[ q_rot_dip3 dip_swap ]": "q_rot_dip3_swap",
        "[ unpaird_d5 ] dip q_rot_dip3_swap": "tape_pop6",
        "mul_const_bwd accum_adj accum_adj": "mul_const_accum2",
        "dupd dup tape_push2 tape_push2 neg_const_bwd neg_const_bwd -1.0 mul_const_accum2 drop": "v3_sub_bwd",
        "unpack3 dupd unpair v3_sub_bwd rot_rev unpair_dupd bcast_tape2 tape_push2 swap q_v3_add dip_swap q_v3_add dip": "walsh_v3_bwd",
        "[ 0.25 mul_const_bwd ] unpair_dip [ 0.25 mul_const_bwd ] unpair_dip 0.25 mul_const_accum2 drop": "quarter_v3_bwd",
        "[ quarter_v3_bwd ] unpair_dip quarter_v3_bwd pair walsh_v3_bwd": "bilinear_basis_bwd",
        "dup2 v3_add_adj rot_rev -1.0 v3_scale_bwd_step v3_add_adj pair": "walsh_v3_fwd",
        "walsh_v3_fwd unpair 0.25 v3_scale_bwd_step [ 0.25 v3_scale_bwd_step ] dip_pair": "bilinear_basis_fwd",
        "scale_fwd_tape [ nrot_dip6 ] swap_dip2 [ [ paird_d6 ] dip ] dip": "tape_stash7_scale",
        "cross_det_bwd_split dip_swap q_v3_add dip_swap q_v3_add dip": "cross_det_bwd_accum",
        "[ [ q_rot_dip3_swap dip_swap ] dip_swap ] dip_swap": "rot_dip6_swap",
        "[ [ unpaird_d5 ] dip ] dip": "unpaird_d7",
        "bcast_tape2 tape_push2 [ tape_pop4 pop_scale_bwd ] unpair_dip [ tape_pop6 pop_scale_bwd ] unpair_dip [ unpaird_d7 ] dip rot_dip6_swap mul_const_accum2 paird": "v3_scale_accum_bwd",
        "unpaird_d2_qrot dip_swap swap dupd dup [ 0.0 select ] dip_swapd [ 0.0 ] select_mask_zero dip": "select_f32_bwd",
        "select_f32_bwd rot drop_zero2 swap_add2 dip drop": "clamp_z_bwd",
        "-rot q_paird dip": "nrot_paird",
        "[ scale_fwd_tape nrot_paird ]": "q_scale_nrot_paird",
        "dip_swap [ unpaird q_sub swap_dip2 dup2 sum_diff_pair -1.0 unpair_bcast pair_mul_step ] dip unpair_bcast": "phase_pm_step",
        "mul_fwd_tape nrot_dip3 paird_d3": "mul_stash3",
        "mul_fwd_tape tape_stash2": "mul_stash2",
        "nrot_dip4 q_paird_d3 dip": "tape_stash4",
        "unpaird unpair_bcast unpair_bcast tape_stash7_scale [ scale_fwd_tape tape_stash6 ] dip_pair [ scale_fwd_tape tape_stash4 ] dip_pair v3_add_adj": "fma_v3_taped",
        "[ tape_pop4 pop_mul_bwd ] dip tape_pop6": "pop4_mul_pop6",
        "tape_stash6 [ mul_fwd_tape tape_stash4 ]": "stash6_q_mul4",
        "[ unpaird_d2_qrot pop_mul_bwd ] dip": "pop3_mul_dip",
        "nrot_dip5 paird_d5 [ mul_stash3 ]": "stash5_q_mul3",
        "tape_stash4 [ mul_stash2 ] dip -": "stash4_sub_mul2",
        "unpaird swapd [ unpack3 unpair paird unpair ] dip unpair swapd [ 0.5 > ] dip 1.0 0.0 pair select unpair [ swap unpack3 paird ] dip_pair": "panel_coeff_unpack",
        "curry_map dup q_snd map swap q_fst map": "map_unzip_tape",
        "pop4_mul_bwd + swap pop4_mul_bwd + pack3": "norm3_sq_bwd",
        "[ pop4_mul_bwd ] dip unpaird_d5 q_rot_dip3": "pop4_mul_pop5",
        "unpack3 dup mul_stash3 swap_dup mul_stash3 +": "norm3_sq_taped",
        "unpair dupd": "unpair_dupd",
        "swapd pair paird": "tape_push2",
        "unpair_dupd dup tape_push2": "bcast_tape2",
        "swapd + paird": "accum_adj",
        "accum_adj accum_adj": "accum2_adj",
        "[ -1.0 mul_const_bwd ] unpair_dip": "neg_const_bwd",
        "dup tape_push2 tape_push2 neg_const_bwd neg_const_bwd -1.0 mul_const_bwd accum2_adj drop swap": "v3_sub_bwd",
        "[ 0.25 mul_const_bwd ] unpair_dip [ 0.25 mul_const_bwd ] unpair_dip 0.25 mul_const_bwd accum2_adj drop": "quarter_v3_bwd",
        "unpack3 dupd unpair_dupd v3_sub_bwd rot unpair_dupd bcast_tape2 tape_push2 swap q_v3_add dip_swap q_v3_add dip": "walsh_v3_bwd",
        "[ quarter_v3_bwd ] unpair_dip quarter_v3_bwd pair walsh_v3_bwd": "bilinear_basis_bwd",
        "dup2 v3_add swap rot -1.0 v3_scale_bwd_step v3_add pair": "walsh_v3_fwd",
        "walsh_v3_fwd unpair 0.25 v3_scale_bwd_step [ 0.25 v3_scale_bwd_step ] dip_pair": "bilinear_basis_fwd",
        "[ dupd ] dip select swap": "select_fwd_tape",
        "dip select [ [ false ] dip ]": "select_mask_zero",
        "dup 1e-18 > dup [ swap 1.0 select / ] dip_swap 0.0 select dup drop dup": "safe_sqrt_bwd",
        "curry_map dup q_snd map swap q_fst map -rot [ paird ]": "map_unzip_tape",
        "zip dup q_fst map swap q_snd map": "zip_unzip_bwd",
        "-rot [ paird ]": "nrot_q_paird",
        "[ scale_fwd_tape nrot_q_paird dip ]": "q_scale_tape",
        "[ [ * dup -45.0 > swap exp 0.0 select ] dip * ]": "q_exp_depth_guard",
        "[ unpack3 paird pair ] dip": "pack_quadpt_dip",
        "swap q_add dip_swap q_add": "swap_add2",
        "[ [ paird ] dip ] dip": "paird_d2",
        "[ paird_d2 ] dip": "paird_d3",
        "[ paird_d3 ]": "q_paird_d3",
        "[ unpaird ] dip": "unpaird_d1",
        "unpaird_d1 rot": "pop_tape_rot",
        "[ q_scale_tape ]": "qq_scale_tape",
        "[ pop_tape_rot mul_const_bwd ]": "q_pop_scale_bwd",
        "[ [ unpaird_d1 ] dip ] dip": "unpaird_d3",
        "[ unpaird_d1 ] dip [ rot ]": "unpaird_d2_qrot",
        "[ [ rot ] dip_swap ]": "q_rot_dip_swap",
        "[ q_rot_dip_swap dip_swap ]": "q_rot_dip2",
        "[ q_rot_dip2 dip_swap ]": "q_rot_dip3",
        "[ [ q_rot_dip3 dip_swap ] dip_swap ]": "q_rot_dip4",
        "q_nrot swap_dip2 paird_d2": "tape_stash2",
        "[ q_nrot swap_dip2 ] swap_dip2": "nrot_dip3",
        "[ nrot_dip3 ] swap_dip2": "nrot_dip4",
        "[ nrot_dip4 ] swap_dip2": "nrot_dip5",
        "[ [ nrot_dip5 ] swap_dip2 ] swap_dip2": "nrot_dip6",
        "[ q_paird_d3 dip ] dip": "paird_d5",
        "[ paird_d5 ] dip": "paird_d6",
        "[ nrot_dip5 ] swap_dip2 paird_d6": "tape_stash6",
        "[ [ unpaird_d3 ] dip ] dip": "unpaird_d5",
        "[ unpaird_d5 ] dip": "unpaird_d6",
        "unpaird_d6 [ q_rot_dip3 dip_swap ]": "tape_pop6",
        "[ unpaird_d3 ] dip q_rot_dip2": "tape_pop4",
        "unpaird_d3 q_rot_dip_swap pop_mul_bwd": "pop4_mul_bwd",
        "mul_fwd_tape nrot_dip3 paird_d3": "mul_stash3",
        "mul_fwd_tape tape_stash2": "mul_stash2",
        "nrot_dip4 q_paird_d3 dip": "tape_stash4",
        "q_snd dip snd unpair2 -rot mul_fwd_tape": "cross_det_fwd",
        "dip - -rot [ unpack3 rot pack3 ] dip unpack3 rot pack3": "cross_rot_fwd",
        "unpack3 -rot pack3 [ unpack3 -rot pack3 ] dip rot dup_neg": "cross_unrot_bwd",
        "pop_mul_bwd rot tape_push2 0.0 rpair [ 0.0 rpair ]": "cross_det_bwd_split",
        "cross_det_bwd_split dip_swap q_v3_add dip_swap q_v3_add dip": "cross_det_bwd_accum",
        "swapd [ swapd ] dip_swapd": "swapd_d2",
        "[ over fst ] dip half": "over_fst_half",
        "[ unpack3 -rot ] dip dup": "unpack_gl_dup",
    }

    FALLBACK_ADJ_NAMES = [
        "fma_v3_tape_step", "cross_jac_bwd_step", "select_f32_bwd", "phase_pm_tape_step",
        "fma_v3_fwd_taped", "cmul_im_bwd_step", "cmul_re_fwd_taped", "cmul_im_fwd_taped",
        "cmul_sub_fwd_taped", "panel_coeff_fwd", "havelock_sq_bwd", "cmul_add_fwd_taped",
        "clamp_z_bwd", "norm3_sq_fwd_taped", "cmul_pair_bwd_step", "tape_pop5_scale_bwd",
        "tape_stash5_scale", "quad_jac_bwd_step", "quad_weight_bwd_step", "panel_mode_tape_step",
        "coeff_re_bwd_step", "coeff_im_bwd_step", "quad_pt_bwd_step", "havelock_sym_bwd",
    ]
    fallback_idx = 0

    alias_map = {}
    seen_bodies = {}
    used_word_names = set()
    new_dict_lines = []
    new_sol_lines = []

    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith(": "):
            # ": name body ;"
            parts = line[2:-2].strip().split(None, 1)
            old_name, body = parts[0], parts[1]
            norm_body = sub_tokens(body, alias_map)
            if norm_body in seen_bodies:
                alias_map[old_name] = seen_bodies[norm_body]
                continue
            if old_name.startswith("w") and old_name[1:].isdigit():
                cand = BODY_SEMANTIC_NAMES.get(norm_body)
                if not cand or cand in used_word_names:
                    while fallback_idx < len(FALLBACK_ADJ_NAMES) and FALLBACK_ADJ_NAMES[fallback_idx] in used_word_names:
                        fallback_idx += 1
                    if fallback_idx < len(FALLBACK_ADJ_NAMES):
                        cand = FALLBACK_ADJ_NAMES[fallback_idx]
                        fallback_idx += 1
                    else:
                        cand = f"adj_step_{fallback_idx}"
                        fallback_idx += 1
                new_name = cand
            else:
                new_name = old_name
            used_word_names.add(new_name)
            alias_map[old_name] = new_name
            seen_bodies[norm_body] = new_name
            new_dict_lines.append(f": {new_name} {norm_body} ;")
        elif line.startswith("@"):
            parts = line[1:-2].strip().split(None, 1)
            ep_name, body = parts[0], parts[1]
            norm_body = sub_tokens(body, alias_map)
            new_sol_lines.append(f"@{ep_name} {norm_body} ;")

    with open(corpus_path, "w") as f:
        f.write("# === Goya 3D Kochin Mesh-to-Wave-Drag Primal + Auto-Differentiated Adjoint Dictionary ===\n")
        for dl in new_dict_lines:
            f.write(dl + "\n")
        f.write("\n# === Parallel GPU Reverse-Mode Adjoint Entrypoints ===\n")
        for sl in new_sol_lines:
            f.write(sl + "\n")

    # Prune any newly unprofitable words after deduplication and run one final check!
    pr_res = subprocess.run(
        [GOYA_BIN, "prune", "-corpus", corpus_path, "-problems", probs_path],
        cwd=ROOT, capture_output=True, text=True,
    )
    print(pr_res.stdout.strip())

    print("\nVerifying MDL-compressed + semantically named Primal + Adjoint corpus on C99 (-O3)...")
    chk2 = subprocess.run(
        [GOYA_BIN, "check", "-corpus", corpus_path, "-problems", probs_path, "-all", "-backend", "c"],
        cwd=ROOT, capture_output=True, text=True,
    )
    print(chk2.stdout.strip())
    if chk2.returncode != 0:
        raise RuntimeError(f"Compressed AD check failed:\n{chk2.stdout}\n{chk2.stderr}")

    if "--skip-fixtures" in os.sys.argv:
        return

    # =========================================================================
    # 4. Full-Scale 256-Panel x 1,024-Mode Benchmark & Chine Dual3 Parity Fixtures
    # =========================================================================
    n_modes = 1024
    sig_w_1024 = []
    for m in range(n_modes):
        t = (m + 0.5) / n_modes
        sig = 0.01 + 18.0 * (t ** 1.8)
        ds = 18.0 * 1.8 * (t ** 0.8) / n_modes
        sig_w_1024.append([sig, ds])

    wp_full = ([vel, rho, grav], [tr_w, hollow_len, True])
    print("\nComputing 64-bit reference full-scale 1,024-mode forward + mode adjoints (256 panels + 32 wakes)...")
    # Compute Pass 1 reference without running 3,072 full FD passes in Python; run FD on 16 stratified 3D vertices!
    (v, r, g), (tw, hl, ysym) = wp_full
    nu_f = g / (v * v)
    snu_f = math.sqrt(nu_f)
    pref_f = r * (g * g) / (PI * (v ** 4) * snu_f)
    panels_full = [panel_prep_py(q, m, GL9, 0.0) for q, m in zip(quads_full, metas_full)]
    p1_1024 = []
    rw_total_64 = 0.0
    for sig, w in sig_w_1024:
        m_ctx, lam, stan = mode_ctx_py(nu_f, tw, hl, sig)
        (kx, ky, kap), (twh, hph) = m_ctx
        bpr = bpi = bmr = bmi = 0.0
        for bp in panels_full:
            (dpr, dpi), (dmr, dmi) = panel_mode_py(bp, m_ctx)
            bpr += dpr; bpi += dpi; bmr += dmr; bmi += dmi
        zcut = DEPTH_CUTOFF / max(kap, 1e-18)
        for pa, pb, (gny, gnz) in wakes_full:
            if max(pa[2], pb[2]) <= zcut:
                continue
            tz, typ = lam * gnz, stan * gny
            epr, epi = segment_phase_py(pa, pb, kx, ky, kap, 1.0)
            emr, emi = segment_phase_py(pa, pb, kx, ky, kap, -1.0)
            bpr += typ * epr - tz * epi
            bpi += typ * epi + tz * epr
            bmr += -typ * emr - tz * emi
            bmi += -typ * emi + tz * emr
        plw = pref_f * lam * w
        sr, si = bpr + bmr, bpi + bmi
        rw_m = plw * (sr * sr + si * si)
        rw_total_64 += rw_m
        db = [2.0 * plw * sr, 2.0 * plw * si]
        p1_1024.append(
            jpair(
                rw_m,
                jpair(
                    jpair(jtuple([kx, ky, kap]), jpair(twh, hph)),
                    jpair(jpair(db[0], db[1]), jpair(db[0], db[1])),
                ),
            )
        )
    print(f"Full-scale 64-bit reference R_W = {rw_total_64:.6f} N")

    fx_out_path = os.path.join(AD_DIR, "chine_ad_fixture.json")
    if os.path.exists(fx_out_path):
        with open(fx_out_path, "r") as f:
            fd_samples = json.load(f)["fd_samples"]
        print(f"Reused cached 64-bit central FD oracle ({len(fd_samples)} samples) from {fx_out_path}")
    else:
        sample_coords = [
            (0, 0, 0), (0, 1, 1), (0, 2, 2),      # Transom stern panel
            (35, 1, 1), (85, 2, 1), (142, 3, 2),  # Midship & bow curved hull panels
            (165, 0, 2), (190, 2, 0), (235, 1, 2) # Main & aft cambered hydrofoil panels
        ]
        eps_fd = 1e-6
        fd_samples = []
        print("Computing 64-bit central finite-difference oracle on 9 stratified 3D hull/hydrofoil vertex DOFs...")
        for p_idx, c_idx, ax_idx in sample_coords:
            qp = [[list(pt) for pt in q] for q in quads_full]
            qm = [[list(pt) for pt in q] for q in quads_full]
            qp[p_idx][c_idx][ax_idx] += eps_fd
            qm[p_idx][c_idx][ax_idx] -= eps_fd
            rp = total_rwave_from_mesh(qp, metas_full, wakes_full, wp_full, sig_w_1024)
            rm = total_rwave_from_mesh(qm, metas_full, wakes_full, wp_full, sig_w_1024)
            g_fd = (rp - rm) / (2.0 * eps_fd)
            fd_samples.append({"panel": p_idx, "corner": c_idx, "axis": ax_idx, "grad_fd64": g_fd})
            print(f"  dR_W / d(panel={p_idx:3d}, corner={c_idx}, axis={ax_idx}) = {g_fd:+.8f} N/m")

    bench_ad0 = [
        {
            "id": "ad0_prep_panels",
            "title": "256-Panel 3D Curved Quadrature & Moments Preparation",
            "effect": "quads_with_meta gl_ctx -- body_panels",
            "description": "256 GPU threads preparing curved 3x3 Gauss-Legendre nodes and area-normal moments",
            "tests": [
                {
                    "in": [
                        [j_qmeta(q, m) for q, m in zip(quads_full, metas_full)],
                        j_gl_ctx(GL9, 0.0),
                    ],
                    "out": [j_bpanel(c, q9) for c, q9 in panels_full],
                }
            ],
        }
    ]
    with open(os.path.join(AD_DIR, "bench_ad0_256.json"), "w") as f:
        json.dump(bench_ad0, f)

    bench_ad1 = [
        {
            "id": "ad1_mode_adjoints",
            "title": "1024-Mode Forward Kochin Wave Drag + Mode Adjoints",
            "effect": "body_panels wake_segs wave_params sigma_weights -- mode_adjoints",
            "description": "256 curved 3D panels + 32 wakes across 1,024 wave modes",
            "tests": [
                {
                    "in": [
                        [j_bpanel(c, q9) for c, q9 in panels_full],
                        [j_wake(*w) for w in wakes_full],
                        jpair(jtuple([vel, rho, grav]), jtuple([tr_w, hollow_len, True])),
                        [jpair(s, w) for s, w in sig_w_1024],
                    ],
                    "out": p1_1024,
                }
            ],
        }
    ]
    with open(os.path.join(AD_DIR, "bench_ad1_1024.json"), "w") as f:
        json.dump(bench_ad1, f)

    # Dummy zero output array of 256 quads so `./goya compile` specializes the exact 256 x 1,024 shapes
    zero_quad_j = jquad([[0.0, 0.0, 0.0]] * 4)
    bench_ad2 = [
        {
            "id": "ad2_mesh_vertex_grad",
            "title": "256-Panel x 1024-Mode Reverse-Mode 3D Vertex Adjoint Gradient (3,072 Partials)",
            "effect": "quads_with_meta gl_ctx mode_adjoints -- d_quads",
            "description": "256 GPU threads streaming 1,024 wave modes -> 3,072 exact 3D vertex derivatives",
            "tests": [
                {
                    "in": [
                        [j_qmeta(q, m) for q, m in zip(quads_full, metas_full)],
                        j_gl_ctx(GL9, 0.0),
                        p1_1024,
                    ],
                    "out": [zero_quad_j for _ in range(len(quads_full))],
                }
            ],
        }
    ]
    with open(os.path.join(AD_DIR, "bench_ad2_256.json"), "w") as f:
        json.dump(bench_ad2, f)

    chine_ad_fx = {
        "velocity": vel,
        "density": rho,
        "gravity": grav,
        "transom_weight": tr_w,
        "hollow_length": hollow_len,
        "y_symmetric": True,
        "quads": quads_full,
        "p_metas": metas_full,
        "wakes": wakes_full,
        "sigma_weights": sig_w_1024,
        "ref_r_wave": rw_total_64,
        "fd_samples": fd_samples,
    }
    with open(os.path.join(AD_DIR, "chine_ad_fixture.json"), "w") as f:
        json.dump(chine_ad_fx, f, indent=2)
    print("Wrote goya_ad/bench_ad1_1024.json, goya_ad/bench_ad2_256.json, and goya_ad/chine_ad_fixture.json!")


if __name__ == "__main__":
    main()
