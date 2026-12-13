#!/usr/bin/env python3
"""
Generates `docs/index.html` — Part I of the Laminate documentation:
The Laminate Language, Symbolic Pull-Array Compiler, Reverse-Mode AD, and Agent W_dyn Pipeline.

Assumes zero CFD background so any systems, compiler, GPU, or AI/agent engineer can understand
the 35-primitive language and compiler pipeline end-to-end before exploring `docs/cfd.html`.
"""

SHARED_SITE_BANNER_CSS = """
  .site-bar {
    background: #050b16;
    border-bottom: 1px solid #1e293b;
    padding: 0.55rem 1.5rem;
    font-size: 0.84rem;
  }
  .site-bar .container {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.75rem;
  }
  .site-brand {
    font-family: var(--font-mono);
    font-weight: 700;
    color: #f8fafc;
    letter-spacing: 0.02em;
    display: inline-flex;
    align-items: center;
    gap: 0.5rem;
  }
  .site-brand span.tag {
    font-size: 0.72rem;
    font-weight: 600;
    color: #7dd3fc;
    background: rgba(56, 189, 248, 0.14);
    border: 1px solid rgba(56, 189, 248, 0.28);
    padding: 0.1rem 0.48rem;
    border-radius: 999px;
  }
  .site-switch {
    display: inline-flex;
    gap: 0.4rem;
    background: rgba(30, 41, 59, 0.75);
    padding: 0.24rem;
    border-radius: 999px;
    border: 1px solid rgba(148, 163, 184, 0.2);
  }
  .site-switch a {
    text-decoration: none;
    font-weight: 600;
    font-size: 0.8rem;
    padding: 0.3rem 0.85rem;
    border-radius: 999px;
    color: #cbd5e1;
    transition: background 0.15s ease, color 0.15s ease;
  }
  .site-switch a:hover {
    color: #ffffff;
  }
  .site-switch a.active {
    background: #0284c7;
    color: #ffffff;
    box-shadow: 0 1px 3px rgba(2, 132, 199, 0.4);
  }
  .doc-bridge {
    background: linear-gradient(145deg, #07101f 0%, #0c2340 60%, #0a3652 100%);
    color: #f8fafc;
    border-radius: 16px;
    padding: 1.8rem 2rem;
    border: 1px solid #1e3a5f;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 1.25rem;
    margin-top: 2rem;
  }
  .doc-bridge h3 {
    margin: 0 0 0.4rem;
    color: #f8fafc;
    font-size: 1.28rem;
  }
  .doc-bridge p {
    margin: 0;
    color: #cbd5e1;
    max-width: 680px;
    font-size: 0.95rem;
  }
  .cta-btn {
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    background: #10b981;
    color: #052e16;
    font-weight: 700;
    font-size: 0.9rem;
    text-decoration: none;
    padding: 0.72rem 1.25rem;
    border-radius: 10px;
    white-space: nowrap;
    box-shadow: 0 2px 8px rgba(16, 185, 129, 0.3);
  }
  .cta-btn:hover {
    background: #34d399;
  }
"""


def render_site_bar(active_page: str) -> str:
    lang_cls = ' class="active"' if active_page == "lang" else ""
    cfd_cls = ' class="active"' if active_page == "cfd" else ""
    return f"""<div class="site-bar">
  <div class="container">
    <div class="site-brand">Laminate <span class="tag">.lam &middot; C99 &amp; Apple Metal</span></div>
    <div class="site-switch" role="navigation" aria-label="Documentation sections">
      <a href="index.html"{lang_cls}>Part I: Language &amp; Compiler Pipeline</a>
      <a href="cfd.html"{cfd_cls}>Part II: 3D CFD &amp; Hydrodynamics Experiments</a>
    </div>
  </div>
</div>"""


CIS_AD_LAM_EX = r"""# 1. Author a 1-line primal word: angle theta -> unit phasor (cos(theta), sin(theta))
: cis  ^ cos ~ sin , ;

# 2. Run deterministic source-to-source reverse AD (`./lam grad -word cis -in "f32" -split`):
#    Notice how fan-out (`^`) dualizes to `+`, pair (`,`) dualizes to unpair (`.`),
#    and nonlinear `cos`/`sin` stash `(-sin(theta), cos(theta))` on an unboxed register tape!
: cis_fwd  ^ ^ cos ~ sin -1.0 * ~ [ ~ ] \ ~ ^ sin ~ cos ~ [ ~ ] \ [ [ , ] \ ] \ , ;
: cis_bwd  . [ [ . ] \ ] \ [ ~ ] \ ~ * ~ [ ~ ] \ ~ * + ;
: cis_vjp  [ ^ ^ cos ~ sin -1.0 * ~ [ ~ ] \ ~ ^ sin ~ cos ~ [ ~ ] \ [ [ , ] \ ] \ , ] \
           ~ _ . [ [ . ] \ ] \ [ ~ ] \ ~ * ~ [ ~ ] \ ~ * + ;

@grad_cis  cis_vjp ;"""

CIS_AD_METAL_EX = """// 3. Compile `@grad_cis` (`./lam compile -entry grad_cis`):
//    EVERY single routing sigil (`^ _ ~ \\ , .`) and register-tuple tape op vanishes at
//    compile time on the SymVal stack -> flat textbook chain-rule SSA scalar registers!
kernel void lam_kernel(
    device const float* in_buf [[buffer(0)]],
    device float* out_buf [[buffer(1)]],
    uint gid [[thread_position_in_grid]]
) {
    if (gid >= 1u) return;
    const float v_1 = cos(in_buf[0]);          // primal cos(theta) (dead-code eliminated by Metal)
    const float v_2 = sin(in_buf[0]);
    const float v_3 = (v_2 * -1.0f);           // tape_0 = -sin(theta)
    const float v_4 = sin(in_buf[0]);
    const float v_5 = cos(in_buf[0]);          // tape_1 = +cos(theta)
    const float v_6 = (in_buf[(1 + 1)] * v_5); // d_im * cos(theta)
    const float v_7 = (in_buf[1] * v_3);       // d_re * (-sin(theta))
    const float v_8 = (v_6 + v_7);             // d_theta = -sin(theta)*d_re + cos(theta)*d_im
    out_buf[0] = v_8;
}"""

SIGIL_TRACE_LAM = r"""# Pure-plumbing plies ([plumb]) use ONLY sigils + digits (0 emitted SSA instructions):
: ~^   [ ^ ] \ ~ ;          # "over":  a b   -- a b a
: ._   . _ ;                # "fst":   (a,b) -- a
: .~_  . ~ _ ;              # "snd":   (a,b) -- b
: ..   . . ;                # unpack nested 3-tuple: (a,(b,c)) -- a b c
: ,,   , , ;                # pack 3-tuple:          a b c     -- (a,(b,c))
: ~1   [ . ] \ . [ ~ ] \ ;  # transpose pair-of-pairs: (a,b) (c,d) -- a c b d

# Compute plies ([comp]) contain >= 1 ASCII letter and perform real math or SOACs:
: sq      ^ * ;                         # x -- x*x
: fma     * + ;                         # a b c -- a + b*c
: lerp    [ ~^ - ] \ fma ;              # a b t -- a + (b - a)*t
: c_add   ~1 + [ + ] \ , ;              # (ar,ai) (br,bi) -- (ar+br, ai+bi)
: v3_dot  ~1 [ ~1 * ] \ [ * + ] \ + ;   # 3D dot product in 3 FMA/mul registers"""

QUICKSTART_CLI = """# Build and run the Go compiler, VM, reverse-mode AD, and cost-ledger test suite
$ go test ./...
$ go build -buildvcs=false -o lam ./cmd/lam

# 1. Inspect the 35 primitives (7 routing sigils + 28 compute/SOAC primitives)
$ ./lam primitives

# 2. Validate acyclic DAG, [plumb]/[comp] naming, GPU shapes, and multi-backend parity (-backend both, or -backend all with Metal GPU)
$ ./lam check -corpus lam_kochin/kochin.lam -problems lam_kochin/problems.json -all -backend both

# 3. Profile two-tier static cost (L_compute + L_plumbing) and dynamic hardware ops/item (W_dyn)
$ ./lam stats -corpus lam_kochin/kochin.lam -problems lam_kochin/problems.json

# 4. Synthesize reverse-mode adjoint (.lam -> .lam VJP) via stack duality
$ ./lam grad -corpus lam_kochin/kochin.lam -word hollow_transfer -in "f32; f32"

# 5. Compile a single kernel or a multi-stage PDE layup schedule to C99 (-O3) & Apple Metal (.metal)
$ ./lam compile -corpus lam_kochin/kochin.lam -problems lam_kochin/bench_k5_4096.json -entry k5_kelvin_wake -out /tmp/wake
$ ./lam pipeline -corpus lam_vof/vof3d.lam -problems lam_vof/problems.json \\
    -schedule "vof1_mules_limiters:1,vof2_mules_advance:1" -resize-arrays 2097152 -out /tmp/vof128"""


def build_language_page(
    base_css: str,
    svg_compiler_arch: str,
    svg_agent_workflow: str,
    worked_draft_lam: str,
    worked_draft_cli: str,
    worked_opt_lam: str,
    worked_opt_cli: str,
    worked_metal_w1: str,
    worked_metal_w3: str,
    hl_lam,
    hl_c_like,
    hl_cli,
    metal_kw: set,
    metal_fn: set,
) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Laminate — Point-Free Symbolic Array Language, Reverse-Mode AD &amp; GPU Compiler</title>
<style>
{base_css}
{SHARED_SITE_BANNER_CSS}
</style>
</head>
<body>

{render_site_bar("lang")}

<header class="hero">
  <div class="container">
    <div class="eyebrow">Part I &middot; Language, Symbolic Pull-Array Compiler &amp; Agent Co-Design Pipeline</div>
    <h1>Laminate: A 35-Primitive Concatenative Array Language That Compiles to Zero-Overhead C99 &amp; Apple Metal</h1>
    <p class="lead">
      <strong>Laminate</strong> (<code style="color:#7dd3fc;">.lam</code>, CLI <code style="color:#7dd3fc;">./lam</code>) is an
      agent-native, point-free array language designed around a simple compiler guarantee: stack routing sigils
      (<code style="color:#7dd3fc;">^ _ ~ &#92; , . &apos;</code>), nested tuples, curried closures, and helper definitions
      (<em>plies</em>) execute <strong>100% at compile time on an abstract symbolic stack</strong>&mdash;curing compact point-free
      corpora (<code style="color:#7dd3fc;">876&ndash;2,501</code> tokens across <code style="color:#7dd3fc;">36&ndash;89</code> non-blank lines)
      into flat scalar SSA registers, source-to-source reverse-mode adjoints
      (<code style="color:#6ee7b7;">./lam grad</code>), and fused GPU compute pipelines.
    </p>
    <div class="stat-grid">
      <div class="stat-card">
        <div class="val">35 Primitives</div>
        <div class="lbl">7 Zero-SSA Sigils + 28 Compute/SOACs</div>
        <div class="sub">Complete vocabulary for geometry, linear/nonlinear solvers, stencils &amp; parallel reductions</div>
      </div>
      <div class="stat-card">
        <div class="val emerald">0 Heap / 0 Box</div>
        <div class="lbl">Compile-Time SymVal Stack (SROA)</div>
        <div class="sub">Arbitrarily deep tuples &amp; helper plies lower to flat scalar <code style="color:#a7f3d0;">float</code>/<code style="color:#a7f3d0;">int</code> registers</div>
      </div>
      <div class="stat-card">
        <div class="val">(f g)&dagger; = g&dagger; f&dagger;</div>
        <div class="lbl">Algebraic Reverse-Mode AD</div>
        <div class="sub"><code style="color:#7dd3fc;">./lam grad</code> transforms <code style="color:#7dd3fc;">.lam &rarr; .lam</code> VJPs via concatenative stack duality</div>
      </div>
      <div class="stat-card">
        <div class="val amber">W<sub>dyn</sub> Ledger</div>
        <div class="lbl">Millisecond Algorithmic Feedback</div>
        <div class="sub">Deterministic VM op-costing guides LLM agents to hoist &amp; fuse GPU kernels without hardware timers</div>
      </div>
    </div>
  </div>
</header>

<nav class="toc">
  <div class="container">
    <a href="#why-laminate">1. Why Laminate?</a>
    <a href="#primitives-sigils">2. Sigils &amp; 35 Primitives</a>
    <a href="#compiler-pipeline">3. Symbolic Compiler &amp; Layup Fusion</a>
    <a href="#reverse-ad">4. Reverse-Mode AD (lam grad)</a>
    <a href="#agent-wdyn">5. Agent Co-Design &amp; W<sub>dyn</sub></a>
    <a href="#worked-example">6. Worked Example (&rarr; Metal)</a>
    <a href="#quickstart">7. CLI &amp; CFD Stress-Tests &rarr;</a>
  </div>
</nav>

<main class="container">

  <!-- ===================================================================== -->
  <!-- SECTION 1: WHY LAMINATE?                                              -->
  <!-- ===================================================================== -->
  <section id="why-laminate">
    <h2>1. The GPU Abstraction Gap &mdash; and Why Laminate Uses a Symbolic Stack</h2>
    <p>
      Writing fast numerical and scientific code on modern CPUs and GPUs usually forces an uncomfortable choice between two worlds:
    </p>
    <ul>
      <li><strong>High-level tensor DSLs (Python / NumPy / JAX / MLX):</strong> Concise when a problem is a chain of standard matrix multiplies,
        but irregular geometric loops, multi-field structs, and custom 3D stencils either allocate intermediate device buffers
        (burning memory bandwidth) or fall back to embedded C++/MSL strings.</li>
      <li><strong>Low-level GPU kernels (CUDA / Metal C++ / OpenCL):</strong> Maximum hardware control, but every solver balloons into
        hundreds or thousands of lines of thread-index arithmetic, flattened buffer offsets, host/device marshaling, and hand-derived adjoint kernels&mdash;fragile
        for humans and notoriously error-prone for LLM coding agents.</li>
    </ul>
    <p>
      <strong>Laminate</strong> closes this gap by combining <strong>point-free concatenative composition</strong> (inspired by Joy and Forth,
      with zero named local variables or pointer aliasing) with <strong>Second-Order Array Combinators (SOACs)</strong>
      (<code class="inline">map</code>, <code class="inline">zip</code>, <code class="inline">reduce</code>, <code class="inline">shift3d</code>).
      Like laying up composite plies into a monolithic hull laminate, each defined helper word (<code class="inline">: name body... ;</code>) is a
      reusable <em>ply</em> with <strong>zero runtime call or struct-boxing overhead</strong>, and multi-stage time-stepping loops
      (<code class="inline">./lam pipeline -schedule ...</code>) are <em>layup schedules</em> cured directly into standalone C99 and Apple Metal binaries.
    </p>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 2: THE 35 PRIMITIVES & TWO-TIER ROUTING SIGILS                -->
  <!-- ===================================================================== -->
  <section id="primitives-sigils">
    <h2>2. The 35 Primitives &amp; Two-Tier Sigil Naming Contract</h2>
    <p>
      A Laminate corpus (<code class="inline">.lam</code>) consists of an acyclic dictionary of helper plies
      (<code class="inline">: name body... ;</code>) followed by one or more compiled entrypoints
      (<code class="inline">@entrypoint_name body... ;</code>). Values flow left-to-right on an implicit data stack, while
      bracketed quotations (<code class="inline">[ ... ]</code>) represent first-class blocks passed to array and control combinators.
    </p>

    <h3>A. The 7 Compile-Time Routing Sigils (<code class="inline">0</code> Emitted SSA Instructions)</h3>
    <p>
      In naive stack languages, stack shuffling (<code class="inline">dup</code>, <code class="inline">swap</code>) and tuple packing
      clutter both visual reading and runtime execution. Laminate assigns all seven pure data-routing operations to single-character
      ASCII sigils that manipulate compiler references at compile time and emit <strong>zero runtime instructions</strong>:
    </p>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Sigil</th>
            <th>Stack Effect</th>
            <th>Operation</th>
            <th>Compile-Time <code class="inline">SymVal</code> Behavior</th>
            <th class="num">Emitted SSA Ops</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><code class="inline">^</code></td>
            <td><code class="inline">a -- a a</code></td>
            <td><strong>Duplicate</strong> top item</td>
            <td>Copies symbolic SSA register handle (materializes lazy arrays once)</td>
            <td class="num"><span class="badge badge-fast">0 ops</span></td>
          </tr>
          <tr>
            <td><code class="inline">_</code></td>
            <td><code class="inline">a --</code></td>
            <td><strong>Drop</strong> top item</td>
            <td>Pops symbolic handle (unused upstream pure expressions dead-code eliminate)</td>
            <td class="num"><span class="badge badge-fast">0 ops</span></td>
          </tr>
          <tr>
            <td><code class="inline">~</code></td>
            <td><code class="inline">a b -- b a</code></td>
            <td><strong>Swap</strong> top two items</td>
            <td>Swaps top two <code class="inline">SymVal</code> pointers on compiler stack</td>
            <td class="num"><span class="badge badge-fast">0 ops</span></td>
          </tr>
          <tr>
            <td><code class="inline">&#92;</code></td>
            <td><code class="inline">a [Q] -- (Q) a</code></td>
            <td><strong>Dip</strong> quotation below top</td>
            <td>Temporarily shelters <code class="inline">a</code>, evaluates <code class="inline">Q</code> on stack beneath, restores <code class="inline">a</code></td>
            <td class="num"><span class="badge badge-fast">0 ops</span></td>
          </tr>
          <tr>
            <td><code class="inline">,</code></td>
            <td><code class="inline">a b -- (a, b)</code></td>
            <td><strong>Pair</strong> two data values</td>
            <td>Forms unboxed compile-time <code class="inline">SymPair(a, b)</code> (nestable to arbitrary trees/structs)</td>
            <td class="num"><span class="badge badge-fast">0 ops</span></td>
          </tr>
          <tr>
            <td><code class="inline">.</code></td>
            <td><code class="inline">(a, b) -- a b</code></td>
            <td><strong>Unpair</strong> tuple onto stack</td>
            <td>Pushes left &amp; right <code class="inline">SymVal</code> children back onto compiler stack</td>
            <td class="num"><span class="badge badge-fast">0 ops</span></td>
          </tr>
          <tr>
            <td><code class="inline">&apos;</code></td>
            <td><code class="inline">a [Q] -- [a Q]</code></td>
            <td><strong>Curry</strong> value into quotation</td>
            <td>Captures <code class="inline">a</code> onto front of <code class="inline">Q</code>&rsquo;s compile-time bound environment</td>
            <td class="num"><span class="badge badge-fast">0 ops</span></td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="callout">
      <strong>Compiler-Enforced Bidirectional Naming (<code class="inline">[plumb]</code> vs. <code class="inline">[comp]</code>):</strong>
      To keep code honest at a glance, Laminate&rsquo;s parser inductively classifies every dictionary word over the DAG.
      Words built <em>exclusively</em> from routing sigils (<code class="inline">[plumb]</code>) <strong>must</strong> be named using
      only sigils and digits (e.g. <code class="inline">~^</code>, <code class="inline">._</code>, <code class="inline">..</code>,
      <code class="inline">~1</code>; leading-dot digit tokens like <code class="inline">.3</code> are rejected so float literals write
      <code class="inline">0.3</code> unambiguously). Words containing any arithmetic, literal, or SOAC (<code class="inline">[comp]</code>)
      <strong>must</strong> contain at least one ASCII letter (e.g. <code class="inline">lerp</code>, <code class="inline">c_mul</code>).
      When reading any <code class="inline">.lam</code> file, alphanumeric tokens are <em>guaranteed</em> to be where hardware work happens.
      Numbered <code class="inline">[plumb]</code> helpers (such as <code class="inline">~1</code> or <code class="inline">~2</code>) are corpus-local
      wiring plies rather than global standard-library names, so syntactic token count (<code class="inline">./lam stats</code> / <code class="inline">wc -w</code>)
      is a more faithful size measure than line count.
    </div>

    <div class="code-pane" style="margin: 1rem 0 1.6rem;">
      <div class="code-head">
        <span class="lang-tag">Two-Tier Dictionary Plies in Practice ([plumb] Sigil Wiring vs. [comp] Domain Math)</span>
        <span class="meta-tag emerald">Enforced at parse time by ./lam check</span>
      </div>
      <pre class="code-body">{hl_lam(SIGIL_TRACE_LAM)}</pre>
    </div>

    <h3>B. The 28 Compute, Control &amp; Parallel Array Primitives</h3>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Category</th>
            <th>Primitives</th>
            <th>Semantics &amp; Lowering</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>Scalar Arithmetic (5)</strong></td>
            <td><code class="inline">+  -  *  /  %</code></td>
            <td><code class="inline">i32 &times; i32 &rarr; i32</code> (Euclidean <code class="inline">/</code> and <code class="inline">%</code> for cyclic grid indices); promotes to <code class="inline">f32</code> if either operand is float. Constant-folds integer index expressions at compile time.</td>
          </tr>
          <tr>
            <td><strong>Transcendentals / SFU (4)</strong></td>
            <td><code class="inline">sin  cos  exp  sqrt</code></td>
            <td>32-bit float intrinsics (<code class="inline">sinf</code>/<code class="inline">sin</code>; <code class="inline">sqrt</code> clamps tiny negative round-off in <code class="inline">[-1e-6, 0]</code> to <code class="inline">0</code> and traps below <code class="inline">-1e-6</code> on VM &amp; C99); weighted at <code class="inline">4.0</code> dynamic hardware ops in <code class="inline">W<sub>dyn</sub></code> to reflect GPU Special Function Unit throughput.</td>
          </tr>
          <tr>
            <td><strong>Comparison, Logic &amp; MUX (7)</strong></td>
            <td><code class="inline">=  &lt;  &gt;  not  and  or  select</code></td>
            <td><code class="inline">bool t f select</code> is a branchless hardware MUX over scalars or arbitrary nested register tuples (emitting elementwise ternary selects with zero warp divergence).</td>
          </tr>
          <tr>
            <td><strong>Structured Control (3)</strong></td>
            <td><code class="inline">i  branch  while</code></td>
            <td><code class="inline">i</code> unquotes <code class="inline">[Q]</code>; <code class="inline">bool [T] [F] branch</code> merges matching stack shapes via SSA <code class="inline">phi</code> scalars; <code class="inline">state [cond] [body] while</code> runs register-resident scalar/tuple loops with parallel state assignment and a <code class="inline">25,000,000</code>-iteration budget matching the VM.</td>
          </tr>
          <tr>
            <td><strong>Parallel Array SOACs (3)</strong></td>
            <td><code class="inline">map  zip  reduce</code></td>
            <td>Top-level <code class="inline">map</code>/<code class="inline">zip</code> becomes the parallel Apple Metal thread grid (<code class="inline">gid</code>) or vectorized C99 loop; <code class="inline">arr init [op] reduce</code> folds an arbitrarily nested scalar/tuple accumulator in registers.</td>
          </tr>
          <tr>
            <td><strong>Zero-Copy Array Views (6)</strong></td>
            <td><code class="inline">rotate  shift3d  slice  at  length  iota</code></td>
            <td><code class="inline">rotate</code> (1D cyclic), <code class="inline">shift3d</code> (3D <code class="inline">(nx,ny,nz)</code> cyclic stencil view), and <code class="inline">slice</code> allocate <strong>0 bytes</strong>&mdash;they simply compose index rewrites on lazy pull-arrays! <code class="inline">iota</code> (<code class="inline">arr -- [0 1 .. N-1]</code>) yields each element&rsquo;s own index, also at zero cost.</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 3: COMPILER ARCHITECTURE                                      -->
  <!-- ===================================================================== -->
  <section id="compiler-pipeline">
    <h2>3. Symbolic Compiler Architecture: <code class="inline">SymVal</code> SROA, Pull-Arrays &amp; Layup Schedules</h2>
    <p>
      Because Laminate forbids named recursion (loops use <code class="inline">map</code>, <code class="inline">zip</code>,
      <code class="inline">reduce</code>, or <code class="inline">while</code>), the dictionary is a strict directed acyclic graph (DAG).
      Instead of compiling helper words as runtime function calls or heap-boxing tuples and closures, <code class="inline">pkg/lam/compile.go</code>
      evaluates the entire program symbolically:
    </p>

    <div class="diagram-card">
      <div class="viz-title" style="margin-bottom:0.45rem;">Laminate Compilation &amp; Auto-Differentiation Pipeline (<code class="inline">.lam</code> &rarr; <code class="inline">SymVal</code> SROA &rarr; Vectorized C99 &amp; Apple Metal)</div>
      {svg_compiler_arch}
      <div class="diagram-caption">
        <strong>Single Source, Dual Targets:</strong> The exact same <code class="inline">.lam</code> specification lowers to
        single-core vectorized C99 (<code class="inline">clang -O3</code>, used for dual-backend <code class="inline">./lam check -backend both</code> IEEE parity verification and CPU baselines)
        and standalone Apple Metal compute shaders (<code class="inline">.metal</code> + Objective-C Metal runners).
      </div>
    </div>

    <div class="phase-grid">
      <div class="phase-card">
        <div class="step-tag">Mechanism 1 &middot; SymVal SROA Unboxing</div>
        <h4>10- or 20-Field Tuples &rarr; Flat Scalar Registers</h4>
        <p>
          A nested tuple like <code class="inline">(alpha, ((u, v, w), (p, nu_t)))</code> exists only as a tree of
          <code class="inline">SymVal</code> nodes in the Go compiler. Reading from an immutable input buffer creates lazy
          indexing expressions, so pulling 1 field from a 20-float neighbor cell via <code class="inline">shift3d</code> emits
          a <strong>single 4-byte memory load</strong>&mdash;never loading the other 19 unused fields!
        </p>
      </div>

      <div class="phase-card">
        <div class="step-tag">Mechanism 2 &middot; Target-Aware Pull-Arrays</div>
        <h4>CPU L1 Hoisting vs. GPU Zero-Spill Streaming</h4>
        <p>
          Every <code class="inline">map</code>/<code class="inline">zip</code> produces a lazy pull-array closure
          <code class="inline">ElemAt(idxExpr)</code>. When a computed array is curried into an outer parallel loop,
          <code class="inline">TargetC</code> materializes it once in CPU L1 cache, whereas <code class="inline">TargetMetal</code>
          keeps arrays <code class="inline">&gt; 64</code> floats lazy so GPU threads stream values in registers with
          <strong>0 bytes of per-thread stack/DRAM spill</strong>.
        </p>
      </div>

      <div class="phase-card">
        <div class="step-tag">Mechanism 3 &middot; ./lam pipeline Layups</div>
        <h4>Device-Resident Multi-Stage Time-Stepping</h4>
        <p>
          Iterative solvers often chain multiple grid passes per time step (e.g. predictor &rarr; 20 Poisson sweeps &rarr; projector).
          <code class="inline">./lam pipeline -schedule "s1:1,s2:20,s3:1"</code> compiles each stage into a shared
          <code class="inline">MTLLibrary</code> and dispatches batched command buffers ping-ponging two device-resident
          <code class="inline">MTLBuffer</code>s with <strong>zero CPU round-trips</strong>.
        </p>
      </div>
    </div>

    <div class="callout">
      <strong><code class="inline">float32</code> Kernel Buffer ABI &amp; Non-Trapping Apple Metal Semantics:</strong>
      <ul style="margin:0.45rem 0 0; padding-left:1.2rem;">
        <li style="margin-bottom:0.35rem;"><strong><code class="inline">float32</code> Buffer Marshaling (<code class="inline">&plusmn;2<sup>24</sup></code> Integer Boundary Precision):</strong> Compiled C99 and Apple Metal entrypoints marshal all flattened input and output buffers (<code class="inline">in_buf</code>, <code class="inline">out_buf</code>) as IEEE-754 <code class="inline">float32</code>. Inside a kernel, <code class="inline">i32</code> arithmetic and loop/stencil index expressions execute in full 32-bit signed integers, but integers crossing kernel buffer boundaries are exact up to <strong><code class="inline">&plusmn;2<sup>24</sup></code> (<code class="inline">&plusmn;16,777,216</code>)</strong>.</li>
        <li><strong>VM/C99 Traps vs. GPU-Safe Metal Clamping:</strong> Because GPU compute shaders cannot abort mid-dispatch, <code class="inline">TargetMetal</code> uses total/clamped fallbacks where the VM and <code class="inline">TargetC</code> trap: integer <code class="inline">/</code> or <code class="inline">%</code> by zero returns <code class="inline">0</code>; float <code class="inline">/ 0.0</code> yields IEEE <code class="inline">&plusmn;Inf</code>/<code class="inline">NaN</code>; <code class="inline">sqrt(x)</code> clamps all <code class="inline">x &lt; 0</code> to <code class="inline">0</code> (whereas VM/C99 clamp only <code class="inline">[-1e-6, 0]</code> and trap below <code class="inline">-1e-6</code>); out-of-bounds <code class="inline">at</code> clamps indices to <code class="inline">[0, len - 1]</code>; and <code class="inline">while</code> stops silently after <code class="inline">25,000,000</code> iterations.</li>
      </ul>
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 4: ALGEBRAIC SOURCE-TO-SOURCE REVERSE-MODE AD                 -->
  <!-- ===================================================================== -->
  <section id="reverse-ad">
    <h2>4. Algebraic Source-to-Source Reverse-Mode AD (<code class="inline">./lam grad</code>)</h2>
    <p>
      In imperative languages (C++, Swift, Python, Fortran), reverse-mode automatic differentiation requires building a dynamic
      execution tape or complex SSA-graph mutation pass to track variable aliasing and control flow. Across Laminate&rsquo;s
      <strong>differentiable subset</strong>, every program is an explicit sequence of point-free morphisms
      <code class="inline">f g h</code>, so reverse-mode differentiation acts as a word-by-word algebraic involution:
    </p>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Primal Expression</th>
            <th>Reverse-Mode Adjoint (<code class="inline">&dagger;</code>)</th>
            <th>Intuition</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><code class="inline">f g</code> (composition)</td>
            <td><code class="inline">g&dagger; f&dagger;</code></td>
            <td>Chain rule reverses execution order</td>
          </tr>
          <tr>
            <td><code class="inline">^</code> (duplicate: <code class="inline">x -- x x</code>)</td>
            <td><code class="inline">+</code> (<code class="inline">dx1 dx2 -- dx1+dx2</code>)</td>
            <td>Fanning a value out to two uses sums its incoming gradients</td>
          </tr>
          <tr>
            <td><code class="inline">+</code> (add: <code class="inline">a b -- a+b</code>)</td>
            <td><code class="inline">^</code> (<code class="inline">dz -- dz dz</code>)</td>
            <td>Gradient of a sum fans out equally to both inputs</td>
          </tr>
          <tr>
            <td><code class="inline">_</code> (drop) / literal <code class="inline">c</code></td>
            <td>push <code class="inline">0.0</code> / <code class="inline">_</code> (drop cotangent)</td>
            <td>Unused inputs get zero gradient; constants absorb cotangents</td>
          </tr>
          <tr>
            <td><code class="inline">~</code> (swap) &middot; <code class="inline">,</code> (pair) &middot; <code class="inline">.</code> (unpair)</td>
            <td><code class="inline">~</code> &middot; <code class="inline">.</code> &middot; <code class="inline">,</code></td>
            <td>Swap is self-dual; tuple packing and unpacking are exact duals</td>
          </tr>
          <tr>
            <td><code class="inline">[Q] &#92;</code> (dip) &middot; <code class="inline">shift3d(d)</code></td>
            <td><code class="inline">[Q&dagger;] &#92;</code> &middot; <code class="inline">shift3d(&minus;d)</code></td>
            <td>Dipping differentiates underneath; 3D stencil shift reverses direction!</td>
          </tr>
          <tr>
            <td>Nonlinear ops (<code class="inline">* / sin cos exp sqrt select</code>)</td>
            <td>Stash minimal primal onto unboxed <code class="inline">,</code> tape &rarr; pop in <code class="inline">bwd</code></td>
            <td>Register-resident tuple tape&mdash;zero heap allocation, zero global atomics</td>
          </tr>
        </tbody>
      </table>
    </div>

    <p>
      Because <code class="inline">./lam grad</code> (<code class="inline">pkg/lam/grad.go</code>) emits <strong>pure
      <code class="inline">.lam</code> code</strong>, the generated VJP feeds straight back into the <code class="inline">SymVal</code>
      SROA compiler&mdash;eliminating every single tape-packing and routing sigil at compile time:
    </p>

    <div class="code-compare">
      <div class="code-pane">
        <div class="code-head">
          <span class="lang-tag">1. Primal .lam &rarr; Auto-Synthesized VJP (./lam grad -word cis)</span>
          <span class="meta-tag emerald">0 hand-written derivative lines &middot; Pure .lam output</span>
        </div>
        <pre class="code-body">{hl_lam(CIS_AD_LAM_EX)}</pre>
      </div>
      <div class="code-pane">
        <div class="code-head">
          <span class="lang-tag">2. Compiled Apple Metal Kernel (./lam compile -entry grad_cis)</span>
          <span class="meta-tag emerald">All tape &amp; routing sigils vanish &rarr; flat SSA chain rule</span>
        </div>
        <pre class="code-body">{hl_c_like(CIS_AD_METAL_EX, metal_kw, metal_fn)}</pre>
      </div>
    </div>

    <h3 id="grad-support">Which primitives <code class="inline">./lam grad</code> supports</h3>
    <p>
      The same information is printed by <code class="inline">./lam primitives</code> (the <code class="inline">GRAD</code> column)
      and <code class="inline">./lam grad -h</code>, and a unit test checks this table against the implementation.
    </p>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Status</th>
            <th>Primitives</th>
            <th>What happens</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>Differentiated</strong></td>
            <td><code class="inline">^</code> <code class="inline">_</code> <code class="inline">~</code> <code class="inline">&#92;</code> <code class="inline">,</code> <code class="inline">.</code> <code class="inline">&apos;</code> <code class="inline">i</code> &middot; <code class="inline">+</code> <code class="inline">-</code> <code class="inline">*</code> <code class="inline">/</code> &middot; <code class="inline">sin</code> <code class="inline">cos</code> <code class="inline">exp</code> <code class="inline">sqrt</code> &middot; <code class="inline">select</code> <code class="inline">map</code> <code class="inline">zip</code> <code class="inline">rotate</code> <code class="inline">shift3d</code> <code class="inline">slice</code> <code class="inline">at</code></td>
            <td>Cotangents flow through. <code class="inline">select</code> sends the gradient to the chosen arm only. <code class="inline">sqrt</code> uses gradient 0 where the square root is 0.
                The adjoint of <code class="inline">slice</code> is zero-padding and the adjoint of <code class="inline">at</code> is a one-hot array (both built with <code class="inline">iota</code>).</td>
          </tr>
          <tr>
            <td><strong>Accepted, zero gradient</strong></td>
            <td><code class="inline">%</code> <code class="inline">=</code> <code class="inline">&lt;</code> <code class="inline">&gt;</code> <code class="inline">not</code> <code class="inline">and</code> <code class="inline">or</code> <code class="inline">length</code> <code class="inline">iota</code> (and integer <code class="inline">/</code>)</td>
            <td>The result is an integer or a bool, so it carries no gradient. Use these freely for masks, indices and conditions.</td>
          </tr>
          <tr>
            <td><strong>Restricted</strong></td>
            <td><code class="inline">reduce</code></td>
            <td>Two kinds of fold. <em>Additive</em>: each step is <em>acc&prime; = acc + f(elem)</em>, optionally guarded by a condition on the element.
                <em>Selection</em> (max, min, argmax, last match): each step either keeps the accumulator or replaces it with a value computed from the element;
                the gradient goes to the one element that was selected, and on a tie to whichever element the fold itself picked.
                The accumulator may be a scalar or a tuple, and <em>f</em> may use a curried context value.</td>
          </tr>
          <tr>
            <td><strong>Restricted</strong></td>
            <td><code class="inline">branch</code></td>
            <td>The taken arm is differentiated and the condition is saved for the backward pass. Arms may differentiate scalars and tuples only:
                an arm that contains <code class="inline">map</code>, <code class="inline">zip</code>, <code class="inline">reduce</code>, <code class="inline">at</code> or <code class="inline">slice</code> on a differentiated value is rejected,
                as is an arm that captures a value with <code class="inline">&apos;</code>. A <code class="inline">branch</code> inside a <code class="inline">map</code> body is fine.</td>
          </tr>
          <tr>
            <td><strong>Rejected</strong> (explicit error)</td>
            <td><code class="inline">while</code></td>
            <td>Unroll a fixed number of steps, or use <code class="inline">select</code>.</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p>
      Limits of the array views: <code class="inline">slice</code> bounds must be integer literals; neither
      <code class="inline">slice</code> nor <code class="inline">at</code> is differentiated on an array of arrays; and because
      there is no scatter, an <code class="inline">at</code> inside a <code class="inline">map</code> (a gather) costs work
      proportional to the array length for every lookup in the backward pass.
    </p>
    <p>Examples of <code class="inline">reduce</code> folds:</p>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Fold</th>
            <th><code class="inline">./lam grad</code></th>
            <th>Why</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><code class="inline">0.0 [ + ] reduce</code></td>
            <td><strong>Accepted</strong></td>
            <td>Sum</td>
          </tr>
          <tr>
            <td><code class="inline">0.0 [ ^ * + ] reduce</code></td>
            <td><strong>Accepted</strong></td>
            <td>Sum of squares: <em>acc + elem&middot;elem</em></td>
          </tr>
          <tr>
            <td><code class="inline">0.0 [ ^ 0.0 &gt; ~ 0.0 select + ] reduce</code></td>
            <td><strong>Accepted</strong></td>
            <td>Sum of positive elements: the added term depends only on the element</td>
          </tr>
          <tr>
            <td><code class="inline">0.0 ~ [ * + ] &apos; reduce</code></td>
            <td><strong>Accepted</strong></td>
            <td>Scaled sum with a curried factor <em>k</em>: <em>acc + elem&middot;k</em></td>
          </tr>
          <tr>
            <td><code class="inline">-1e30 [ , ^ . &gt; ~ . select ] reduce</code></td>
            <td><strong>Accepted</strong></td>
            <td>Maximum (selection): each step keeps <em>acc</em> or takes <em>elem</em></td>
          </tr>
          <tr>
            <td><code class="inline">1.0 [ * ] reduce</code></td>
            <td><strong>Rejected</strong></td>
            <td>Product: the accumulator is multiplied</td>
          </tr>
          <tr>
            <td><code class="inline">0.0 [ ~ 0.9 * + ] reduce</code></td>
            <td><strong>Rejected</strong></td>
            <td>Decayed sum: the accumulator is scaled each step</td>
          </tr>
          <tr>
            <td><code class="inline">-1e30 [ [ 0.9 * ] &#92; , ^ . &gt; ~ . select ] reduce</code></td>
            <td><strong>Rejected</strong></td>
            <td>Decayed maximum: the kept accumulator is scaled</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="callout">
      Passing <code class="inline">-write</code> appends synthesized words to the end of the corpus file
      without reformatting existing definitions or comments.
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 5: AGENT CO-DESIGN & HARDWARE-ALIGNED W_DYN                   -->
  <!-- ===================================================================== -->
  <section id="agent-wdyn">
    <h2>5. Agent-Native Co-Design &amp; the Two-Tier <code class="inline">L<sub>static</sub> + W<sub>dyn</sub></code> Cost Ledger</h2>
    <p>
      Why build a language specifically for human + LLM agent co-design? When an agent writes raw CUDA or Metal C++, feedback is
      slow and brittle: compile errors are noisy, off-by-one pointer bugs fail silently, and measuring performance requires spinning
      up full-scale GPU benchmarks (which encourages overfitting to host-machine cache quirks). Laminate replaces guesswork with a
      <strong>millisecond deterministic verification and cost-accounting loop</strong>:
    </p>

    <div class="diagram-card">
      <div class="viz-title" style="margin-bottom:0.45rem;">Agent + Deterministic <code class="inline">./lam</code> Co-Design Loop</div>
      {svg_agent_workflow}
      <div class="diagram-caption">
        <strong>Two-Tier Cost Accounting (<code class="inline">./lam stats -problems</code>):</strong>
        Static cost <code class="inline">L<sub>static</sub> = L<sub>compute</sub> + L<sub>plumbing</sub></code> prices routing sigils
        at <code class="inline">0.05</code> (near-free, since they emit 0 SSA ops) while rewarding clean helper plies. Dynamic cost
        <code class="inline">W<sub>dyn</sub></code> counts exact VM-executed hardware operations per primary element
        (<code class="inline">ALU = 1.0</code>, <code class="inline">at = 1.5</code>,
        <code class="inline">SFU [/ % sqrt exp sin cos] = 4.0</code>, <code class="inline">while = +2.0/trip</code>)&mdash;instantly
        rewarding loop-invariant hoisting, polynomial basis changes, and division-free algebraic laws.
      </div>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Pipeline Stage</th>
            <th>Command</th>
            <th>Guarantee &amp; Speed</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>1. Multi-Backend DAG, Shape &amp; Parity Gate</strong></td>
            <td><code class="inline">./lam check -all -backend both|all</code></td>
            <td>Verifies acyclic dictionary DAG, enforces <code class="inline">[plumb]</code>/<code class="inline">[comp]</code> naming, type-checks static C99 &amp; Metal GPU tensor shapes, runs VM + compiled <code class="inline">clang -O3</code> C99 (<code class="inline">both</code>), and with <code class="inline">-backend all</code> executes live Apple Metal shaders (<code class="inline">fastMathEnabled = NO</code>) and cross-checks all three backends.</td>
          </tr>
          <tr class="highlight-row">
            <td><strong>2. Static + Dynamic Op Profile</strong></td>
            <td><code class="inline">./lam stats -problems</code></td>
            <td>Reports per-word <code class="inline">[plumb]</code>/<code class="inline">[comp]</code> usage and exact per-entrypoint <code class="inline">W<sub>dyn</sub></code> (weighted ALU + SFU ops per output element) on tiny unit-test inputs&mdash;zero GPU timer noise.</td>
          </tr>
          <tr>
            <td><strong>3. Source-to-Source Reverse AD</strong></td>
            <td><code class="inline">./lam grad -word ... [-write]</code></td>
            <td>Defunctionalizes higher-order quotations on the differentiable subset and non-destructively appends reverse-mode <code class="inline">_vjp</code> (or <code class="inline">_fwd</code>/<code class="inline">_bwd</code>) words to the <code class="inline">.lam</code> corpus.</td>
          </tr>
          <tr>
            <td><strong>4. Native C99 &amp; Metal Emission</strong></td>
            <td><code class="inline">./lam compile</code> / <code class="inline">pipeline</code></td>
            <td>Specializes array dimensions (<code class="inline">-resize-arrays N</code>) and emits zero-allocation C99 (<code class="inline">bench_c</code>, <code class="inline">pipe_c</code>) and Apple Metal (<code class="inline">kernel.metal</code>, <code class="inline">bench_metal</code>, <code class="inline">pipe_metal</code>) executables.</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 6: WORKED EXAMPLE                                             -->
  <!-- ===================================================================== -->
  <section id="worked-example">
    <h2>6. Worked Example: From Naive Draft to Hoisted 9-Register Metal Kernel</h2>
    <p>
      To see the entire language and <code class="inline">W<sub>dyn</sub></code> pipeline in miniature (no CFD background required),
      consider three 2D geometric/phasor kernels:
      <strong><code class="inline">@w1_heel_pts</code></strong> rotates a batch of 2D points <code class="inline">(y, z)</code> by
      angle <code class="inline">&phi;</code>;
      <strong><code class="inline">@w2_wave_energy</code></strong> rotates complex pairs <code class="inline">(re, im)</code> by
      per-element angles <code class="inline">&theta;<sub>m</sub></code> and computes squared vector sum
      <code class="inline">(&Sigma; re&prime;)&sup2; + (&Sigma; im&prime;)&sup2;</code>; and
      <strong><code class="inline">@w3_wake_field</code></strong> evaluates a 2D cosine/sine wave superposition at every point
      <code class="inline">(x, y)</code>.
    </p>

    <div class="tab-bar" data-tab-group="worked">
      <button class="tab-btn active" onclick="switchTab('worked', 's1', this)">1. Naive Draft &amp; W_dyn Diagnosis</button>
      <button class="tab-btn" onclick="switchTab('worked', 's2', this)">2. Hoisted &amp; Factored Plies (1.8&times; Faster)</button>
      <button class="tab-btn" onclick="switchTab('worked', 's3', this)">3. Emitted Apple Metal Shaders (0 Tuple Ops)</button>
    </div>

    <div class="tab-panel active" data-tab-panel="worked:s1">
      <div class="code-compare">
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">draft.lam (Three Kernels Written Independently)</span>
            <span class="meta-tag amber">Recomputes cos/sin per point &amp; traverses array twice</span>
          </div>
          <pre class="code-body">{hl_lam(worked_draft_lam)}</pre>
        </div>
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Deterministic CLI &middot; ./lam check &amp; ./lam stats -problems</span>
            <span class="meta-tag amber">W_dyn immediately exposes 8.0 wasted SFU ops/vertex</span>
          </div>
          <pre class="code-body">{hl_cli(worked_draft_cli)}</pre>
        </div>
      </div>
    </div>

    <div class="tab-panel" data-tab-panel="worked:s2">
      <div class="code-compare">
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">corpus.lam (Shared Complex Phasor Plies + Hoisted cis)</span>
            <span class="meta-tag emerald">4 reusable plies &middot; -22.5% L_static &middot; -42.9% @w1 W_dyn</span>
          </div>
          <pre class="code-body">{hl_lam(worked_opt_lam)}</pre>
        </div>
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Deterministic CLI &middot; Lower W_dyn &rarr; 1.87&times; C99 / 1.77&times; Metal</span>
            <span class="meta-tag emerald">0 intermediate buffers &middot; 2.46 ms Metal GPU</span>
          </div>
          <pre class="code-body">{hl_cli(worked_opt_cli)}</pre>
        </div>
      </div>
    </div>

    <div class="tab-panel" data-tab-panel="worked:s3">
      <div class="code-compare">
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Compiled Metal &middot; @w1_heel_pts (`cis [ c_mul ] &apos; map`)</span>
            <span class="meta-tag emerald">9 flat SSA registers &middot; Hoisted cos/sin &middot; 0 tuple ops</span>
          </div>
          <pre class="code-body">{hl_c_like(worked_metal_w1, metal_kw, metal_fn)}</pre>
        </div>
        <div class="code-pane">
          <div class="code-head">
            <span class="lang-tag">Compiled Metal &middot; @w3_wake_field (Fused Pull-Array Reduce)</span>
            <span class="meta-tag emerald">Single scalar acc_2 register &middot; Unused Im(c_mul) eliminated</span>
          </div>
          <pre class="code-body">{hl_c_like(worked_metal_w3, metal_kw, metal_fn)}</pre>
        </div>
      </div>
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 7: QUICKSTART & BRIDGE TO PART II (3D CFD SHOWCASE)           -->
  <!-- ===================================================================== -->
  <section id="quickstart">
    <h2>7. CLI Quickstart &amp; Real-World 3D Physics Stress-Tests</h2>
    <div class="code-pane" style="margin-bottom: 1.5rem;">
      <div class="code-head">
        <span class="lang-tag">Building &amp; Running the ./lam Compiler Toolchain Locally</span>
        <span class="meta-tag">Go 1.23+ &middot; clang (C99) &middot; macOS Metal</span>
      </div>
      <pre class="code-body">{hl_cli(QUICKSTART_CLI)}</pre>
    </div>

    <div class="doc-bridge">
      <div>
        <div class="eyebrow" style="margin-bottom:0.55rem;">Continue to Part II &middot; Real 3D GPU Physics &amp; Benchmarks</div>
        <h3>How Far Do Compact Point-Free Laminate Corpora Scale on 3D Physics?</h3>
        <p>
          In <strong>Part II</strong>, we push this 35-primitive compiler across six 3D physics corpora
          (<code style="color:#7dd3fc;">876&ndash;2,501</code> tokens / <code style="color:#7dd3fc;">36&ndash;89</code> non-blank lines for primal solvers)&mdash;starting
          with a <strong>plain-English layman&rsquo;s guide to CFD</strong> and a transparent scorecard of <strong>wall-clock speed</strong>
          (<code style="color:#6ee7b7;">8.4&times;&ndash;25.2&times;</code> faster than external <code style="color:#7dd3fc;">Chine</code> Swift+MLX,
          <code style="color:#6ee7b7;">10.1 ms</code> single-pass GPU reverse AD vs. <code style="color:#7dd3fc;">1,024</code>-pass CPU forward AD, and
          <code style="color:#fcd34d;">45%&ndash;84%</code> of M1 DRAM bandwidth across <code style="color:#fcd34d;">0.22M&ndash;1.11M</code>-cell grids)
          and <strong>physical accuracy &amp; trade-offs</strong> (<code style="color:#6ee7b7;">0.64</code>-cell VOF interfaces, Martin &amp; Moyce surge
          kinematics, and MARIN <code style="color:#7dd3fc;">H2</code>/<code style="color:#7dd3fc;">H4</code>/<code style="color:#7dd3fc;">P1</code> sensor comparisons).
        </p>
      </div>
      <a class="cta-btn" href="cfd.html">Explore Part II: 3D CFD Experiments &rarr;</a>
    </div>
  </section>

</main>

<footer>
  <div class="container">
    <strong>Laminate</strong> (<code class="inline">.lam</code>) &mdash; Part I: Language, Symbolic Pull-Array Compiler &amp; Reverse-Mode AD &middot;
    <a href="cfd.html" style="color:var(--accent); font-weight:600; text-decoration:none;">Read Part II: 3D CFD &amp; Hydrodynamics Experiments &rarr;</a>
  </div>
</footer>

<script>
function switchTab(group, name, btn) {{
  document.querySelectorAll('[data-tab-group="' + group + '"] .tab-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.querySelectorAll('[data-tab-panel^="' + group + ':"]').forEach(p => {{
    p.classList.toggle('active', p.getAttribute('data-tab-panel') === group + ':' + name);
  }});
}}
</script>
</body>
</html>
"""
