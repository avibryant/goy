#!/usr/bin/env python3
"""
Hero, Table of Contents, Plain-English Layman's Guide to Marine CFD (Section 1),
and Unified Speed & Physics-Quality Scorecard (Section 2) for `docs/cfd.html`.
"""

CFD_EXTRA_CSS = """
  .rung-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
    gap: 1.05rem;
    margin: 1.25rem 0 1.6rem;
  }
  .rung-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-top: 4px solid var(--accent);
    border-radius: 12px;
    padding: 1.15rem 1.25rem;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
  }
  .rung-card.r2 { border-top-color: #7c3aed; }
  .rung-card.r3 { border-top-color: #0d9488; }
  .rung-card.r4 { border-top-color: #d97706; }
  .rung-num {
    font-family: var(--font-mono);
    font-size: 0.74rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--ink-subtle);
  }
  .rung-card h4 {
    margin: 0.3rem 0 0.5rem;
    font-size: 1.04rem;
    color: var(--ink);
  }
  .rung-card p {
    font-size: 0.87rem;
    color: var(--ink-muted);
    margin: 0 0 0.65rem;
  }
  .rung-meta {
    font-family: var(--font-mono);
    font-size: 0.76rem;
    color: #0f172a;
    background: #f1f5f9;
    padding: 0.28rem 0.55rem;
    border-radius: 6px;
    display: inline-block;
  }
  .decoder-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 1.2rem;
    margin: 1.15rem 0 1.5rem;
  }
  @media (max-width: 900px) {
    .decoder-grid { grid-template-columns: 1fr; }
  }
  .decoder-box {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 13px;
    padding: 1.25rem 1.35rem;
  }
  .decoder-box h3 {
    margin: 0 0 0.65rem;
    font-size: 1.08rem;
  }
  .decoder-box ul {
    margin: 0;
    padding-left: 1.2rem;
    font-size: 0.89rem;
    color: #1e293b;
  }
  .decoder-box li {
    margin-bottom: 0.55rem;
  }
"""

CFD_HERO_AND_INTRO_HTML = """
<header class="hero">
  <div class="container">
    <div class="eyebrow">Part II &middot; 3D Naval Hydrodynamics &amp; Computational Fluid Dynamics on a Single Apple M1 Laptop</div>
    <h1>Simulating Boats, Underwater Wings &amp; Violently Breaking Waves in 36&ndash;89 Lines of Laminate</h1>
    <p class="lead">
      How far can a tiny 34-primitive array language go in real physical engineering? We stress-tested
      <strong>Laminate</strong> (<code style="color:#7dd3fc;">.lam</code>) across four progressively harder tiers of 3D marine fluid
      physics&mdash;from boat buoyancy and wave-cancelling hydrofoil optimization to million-cell turbulent air&ndash;water wave
      breaking&mdash;benchmarking both <strong>wall-clock speed</strong> and <strong>laboratory-verified physical accuracy</strong> on a
      single fanless 2020 Apple M1 laptop.
    </p>
    <div class="stat-grid">
      <div class="stat-card">
        <div class="val">1.80 ms</div>
        <div class="lbl">Full 3D Boat Wave &amp; Wake Solve</div>
        <div class="sub"><strong>8.4&times;&ndash;25.2&times; faster</strong> than Swift + Apple MLX GPU (769 SLOC &rarr; 51 SLOC); <strong>3.5&times;10<sup>&minus;7</sup></strong> wave-drag accuracy</div>
      </div>
      <div class="stat-card">
        <div class="val emerald">10.1 ms</div>
        <div class="lbl">All 3,072 3D Mesh Gradients</div>
        <div class="sub"><strong>763&times;&ndash;1,512&times; faster</strong> than 8-core CPU forward AD (15.3 s &rarr; 10.1 ms); cuts hull wave drag <strong>&minus;28.4%</strong></div>
      </div>
      <div class="stat-card">
        <div class="val amber">79%&ndash;84%</div>
        <div class="lbl">Of M1 Physical Memory Roofline</div>
        <div class="sub">Sustains <strong>54.1&ndash;57.4 GB/s</strong> out of 68.25 GB/s M1 hardware limit (up to <strong>1.03 billion</strong> 3D cell updates/s)</div>
      </div>
      <div class="stat-card">
        <div class="val emerald">0.64 Cells</div>
        <div class="lbl">Water&ndash;Air Surface Sharpness</div>
        <div class="sub"><strong>19.7&times; more accurate</strong> than upwind on 2.1M-cell 3D swirl; matches <strong>MARIN lab wave &amp; pressure gauges</strong></div>
      </div>
    </div>
  </div>
</header>

<nav class="toc">
  <div class="container">
    <a href="#layman-intro">1. Layman&rsquo;s Intro to CFD</a>
    <a href="#scorecard">2. Speed &amp; Quality Scorecard</a>
    <a href="#wake-viz">3. Live 3D Kelvin Wake</a>
    <a href="#benchmarks">4. Chine vs. Laminate Speed</a>
    <a href="#code-examples">5. Side-by-Side Code</a>
    <a href="#full-source">6. 51-Line kochin.lam</a>
    <a href="#adjoint-opt">7. Reverse-Mode Hull Opt</a>
    <a href="#urans-3d">8. 3D Turbulent URANS</a>
    <a href="#interfoam-3d">9. Two-Phase interFoam</a>
    <a href="#vof-highres">10. 2.1M-Cell VOF &amp; MARIN</a>
  </div>
</nav>

<main class="container">

  <!-- ===================================================================== -->
  <!-- SECTION 1: LAYMAN'S GUIDE TO MARINE FLUID SIMULATION                  -->
  <!-- ===================================================================== -->
  <section id="layman-intro">
    <h2>1. A Layman&rsquo;s Guide to Marine Fluid Simulation: Four Rungs of Difficulty</h2>
    <p>
      &ldquo;Computational Fluid Dynamics&rdquo; (CFD) sounds monolithic, as if simulating water around a boat were a single equation.
      In practice, naval architects climb a <strong>four-rung ladder of physical models</strong>. Each rung adds a major real-world
      phenomenon&mdash;waves, turbulence, or splashing air-and-water mixtures&mdash;and typically requires an entirely different class
      of numerical software (often tens of thousands of lines of Fortran or C++).
    </p>
    <p>
      Imagine a modern <strong>hydrofoil-assisted boat</strong> cruising at 15 knots (7.5 m/s): a slender hull skimming the surface,
      supported by an airplane-like underwater wing (<em>hydrofoil</em>) attached via a vertical strut slicing through the waterline.
      Here is what each of our six Laminate programs actually simulates, in plain English:
    </p>

    <div class="rung-grid">
      <div class="rung-card">
        <div class="rung-num">Rung 1 &middot; Geometry &amp; Archimedes</div>
        <h4>Floating &amp; Tipping Balance</h4>
        <p>
          Before the boat moves, how deep does it sink and how much does its bow tip up or down when wind heels it sideways?
          No fluid motion is needed yet&mdash;just exact 3D underwater volume and center-of-buoyancy integration coupled to a
          nested root-finder that balances weight and pitching torque at thousands of angles.
        </p>
        <span class="rung-meta">hydrostatics.lam &middot; 46 SLOC</span>
      </div>

      <div class="rung-card r2">
        <div class="rung-num">Rung 2 &middot; Gravity Waves &amp; Shape AD</div>
        <h4>Wave-Making Drag &amp; Cancellation</h4>
        <p>
          Even if water had <em>zero</em> friction, a moving hull loses energy because it continuously radiates a V-shaped pattern
          of surface waves (Lord Kelvin&rsquo;s famous <strong>19.47&deg; wake wedge</strong>). Placing an underwater wing beneath
          the hull lets its wave trough cancel the hull&rsquo;s wave crest&mdash;like <strong>noise-cancelling headphones for ocean waves</strong>.
          Running the solver in reverse (<code class="inline">./lam grad</code>) tells us how shifting all 3,072 3D mesh coordinates
          reduces wave drag.
        </p>
        <span class="rung-meta">kochin.lam (51 SLOC) + kochin_ad.lam</span>
      </div>

      <div class="rung-card r3">
        <div class="rung-num">Rung 3 &middot; 3D Viscous Turbulence</div>
        <h4>Underwater Eddies &amp; Wing Stall</h4>
        <p>
          Real water has friction. At high speed (Reynolds number <em>Re</em> = 1,000,000), smooth flow shatters into microscopic
          swirling eddies that cause a steeply pitched wing (14&deg;) to <strong>stall</strong> and shed twin tornado-like wingtip vortices.
          Resolving every microscopic eddy would need billions of cells, so aerospace/marine <strong>URANS</strong> tracks bulk 3D flow
          (via 19-direction <strong>Lattice&ndash;Boltzmann</strong> packets) plus an evolving turbulent &ldquo;eddy viscosity&rdquo; field
          (<strong>Spalart&ndash;Allmaras</strong>).
        </p>
        <span class="rung-meta">urans.lam &middot; 63 SLOC</span>
      </div>

      <div class="rung-card r4">
        <div class="rung-num">Rung 4 &middot; Breaking Air + Water</div>
        <h4>Violent Sloshing &amp; Air Ventilation</h4>
        <p>
          The hardest regime in marine CFD (modeled on OpenFOAM&rsquo;s industry-standard <strong><code class="inline">interFoam</code></strong>):
          simulating <strong>water and air together in one 3D tank</strong> when a wall of water collapses onto cargo (<em>dam break</em>),
          a shallow hydrofoil throws up a <strong>43&deg; breaking wave</strong>, or atmospheric air gets sucked down a yawed strut
          onto the wing (<em>ventilation</em>, suddenly dropping lift by 46%).
        </p>
        <span class="rung-meta">vof3d.lam (36 SLOC) + interfoam.lam (89 SLOC)</span>
      </div>
    </div>

    <div class="callout">
      <strong>Why Rung 4 (Two-Phase Air + Water) Breaks Ordinary Fluid Solvers:</strong>
      <ul>
        <li style="margin-bottom:0.35rem;"><strong>The 833-to-1 Weight Cliff:</strong> Water (1,000 kg/m&sup3;) is <strong>833 times heavier</strong> than air (1.2 kg/m&sup3;) across a paper-thin surface. Any slight mismatch between gravity and pressure creates fake hurricane-speed air currents at rest (solved here via balanced-force hydrostatic-shifted pressure <code class="inline">p_rgh</code>).</li>
        <li style="margin-bottom:0.35rem;"><strong>Water Cannot Be Squeezed (Global Pressure Coupling):</strong> Because water is incompressible, pushing water in one corner instantaneously pushes water everywhere else. Every single time step must run ~12&ndash;22 coupled 3D Pressure-Poisson sweeps across the entire tank so velocity stays divergence-free.</li>
        <li><strong>Keeping Water From Turning Into Fog (Volume-of-Fluid / VOF):</strong> Each 3D grid cell tracks its water fraction <code class="inline">&alpha; &isin; [0, 1]</code> (<code class="inline">1</code> = water, <code class="inline">0</code> = air). Basic fluid schemes smear that boundary over <strong>6 to 16 grid cells</strong> within seconds&mdash;turning a crisp splashing wave into blurry grey mist! Laminate&rsquo;s <strong>2-Pass Zalesak-MULES + 3D CICSAM</strong> scheme actively compresses the water surface back to <strong>0.64 of a single grid cell</strong> without losing or inventing a drop of water.</li>
      </ul>
    </div>
  </section>

  <!-- ===================================================================== -->
  <!-- SECTION 2: UNIFIED SPEED & QUALITY SCORECARD                          -->
  <!-- ===================================================================== -->
  <section id="scorecard">
    <h2>2. Speed &amp; Physics-Quality Scorecard: What the Numbers Actually Mean</h2>
    <p>
      Every benchmark below was executed on the <strong>exact same fanless 2020 Apple M1 laptop</strong> (8-core integrated GPU,
      68.25 GB/s unified memory bandwidth&mdash;not a datacenter A100/H100 or multi-GPU workstation). In scientific computing, speed
      means nothing if the physics is blurry or wrong, so we grade every solver on <strong>both</strong> plain wall-clock speed and
      independent physical accuracy:
    </p>

    <div class="decoder-grid">
      <div class="decoder-box">
        <h3>&#9889; How to Read the Speed Numbers</h3>
        <ul>
          <li><strong>Wall-Clock Time (Milliseconds &amp; Seconds):</strong> Evaluating a 3D boat&rsquo;s wave drag and 4,096-point wake takes <strong>1.80 ms</strong> (555 designs/sec). Differentiating wrt all 3,072 3D mesh coordinates takes <strong>10.1 ms</strong> (vs. 15.3 seconds on 8 CPU cores). A 480-step 3D dam-break tank finishes in <strong>0.81 seconds</strong>&mdash;faster than the real 0.72-second physical splash! Even a <strong>1.11-million-cell</strong> (11.1M floats) 3D breaking-wave &amp; ventilation simulation completes 9,120 GPU sweeps in <strong>~29 seconds</strong>.</li>
          <li><strong>Hardware Roofline Efficiency (79%&ndash;84%):</strong> 3D grid CFD is limited not by math ops, but by how fast bytes travel between RAM and GPU cores. The base M1&rsquo;s physical wire limit is <strong>68.25 GB/s</strong>; Laminate&rsquo;s generated shaders sustain <strong>54.1&ndash;57.4 GB/s (79.2%&ndash;84.1% of the silicon ceiling)</strong>.</li>
          <li><strong>MLUPS / MDUPS / GDUPS Decoded:</strong> 1 MLUPS or MDUPS = <em>1 million 3D grid-cell kernel updates per second</em>. At <strong>1.03 GDUPS</strong> (1,027 MDUPS), the M1 GPU updates over <strong>one billion 10-variable two-phase fluid cells per second</strong> (<strong>17&times;&ndash;35&times; faster</strong> than single-core <code class="inline">-O3</code> C99).</li>
        </ul>
      </div>

      <div class="decoder-box">
        <h3>&#127919; How We Know the Physics Quality Is Real</h3>
        <ul>
          <li><strong>Real Laboratory Wave-Tank Sensors:</strong> Two-phase dam-break runs are validated directly against published physical experiments&mdash;<strong>Martin &amp; Moyce (1952)</strong> surge-front tracking and <strong>MARIN / Kleefsman et al. (2005)</strong> wave-height gauges (<code class="inline">H4</code>, <code class="inline">H2</code>) plus a front-face slamming pressure sensor (<code class="inline">P1</code>: <strong>8.16 kPa</strong> simulated vs. <strong>8.4 kPa</strong> lab peak, within 3%).</li>
          <li><strong>Sub-Cell Interface Sharpness (0.64&ndash;0.66 Cells):</strong> On the 2.10M-cell (128&sup3;) 3D LeVeque swirling-sphere torture test&mdash;which stretches a sphere into a paper-thin 3D spiral sheet and reverses flow back&mdash;naive upwind blurs the surface across <strong>16.3 cells (85.0% shape error)</strong>, whereas Laminate&rsquo;s 3D CICSAM recovers the sphere at <strong>0.64-cell thickness (4.32% error, 19.7&times; more accurate)</strong>.</li>
          <li><strong>Strict Conservation &amp; Double-Precision Parity:</strong> Water volume is conserved to <strong>0.0002%&ndash;0.054%</strong> across up to 54,000 GPU dispatches (30.97B cell updates); 32-bit GPU wave drag matches 64-bit double precision to <strong>3.5&times;10<sup>&minus;7</sup></strong> (40.19266 N vs. 40.19265 N); and 3,072 AD gradients match 64-bit finite differences to <strong>2.6&times;10<sup>&minus;7</sup></strong>.</li>
        </ul>
      </div>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Experiment &amp; Physical Regime</th>
            <th class="num">Laminate Code</th>
            <th>Problem Scale</th>
            <th>Apple M1 Speed &amp; Efficiency</th>
            <th>Physics Quality &amp; Verification Proof</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>1. 2-DOF Boat Hydrostatics</strong><br><span style="font-size:0.78rem;color:var(--ink-subtle);">Archimedes sinkage + pitch balance</span></td>
            <td class="num"><strong>46 SLOC</strong><br><span style="font-size:0.75rem;color:var(--ink-subtle);">hydrostatics.lam</span></td>
            <td>4,096 heel/displacement states &times; nested Pegasus root-finder</td>
            <td><strong>1.25 ms</strong> batch (<strong>3.28M 2-DOF solves/s</strong> GPU; 65&times; 1-core C99)</td>
            <td><span class="badge badge-fast">1.15&times;10&#8315;&#8310; max err</span> vs. analytical wall-sided barge &amp; 64-bit polygon oracle</td>
          </tr>
          <tr>
            <td><strong>2. 3D Boat Wave Drag &amp; Kelvin Wake</strong><br><span style="font-size:0.78rem;color:var(--ink-subtle);">Curved panels + lifting foils (<a href="#wake-viz">Sec. 3&ndash;6</a>)</span></td>
            <td class="num"><strong>51 SLOC</strong><br><span style="font-size:0.75rem;color:var(--ink-subtle);">kochin.lam</span></td>
            <td>256 curved 3D panels (2,304 GL nodes) + 32 wakes &times; 1,024 modes &times; 4,096 wake pts</td>
            <td><strong>1.80 ms</strong> total GPU (<strong>8.4&times;&ndash;10.6&times;</strong> vs. Chine Swift+MLX; <strong>25.2&times;</strong> wake at 6.89B phasors/s)</td>
            <td><span class="badge badge-fast">3.49&times;10&#8315;&#8311; R_W err</span> (40.1927 N vs. f64); crisp 19.47&deg; Kelvin cusp &amp; transverse/diverging waves</td>
          </tr>
          <tr class="highlight-row">
            <td><strong>3. Reverse-Mode 3D Hull Optimization</strong><br><span style="font-size:0.78rem;color:var(--ink-subtle);">Exact mesh sensitivities (<a href="#adjoint-opt">Sec. 7</a>)</span></td>
            <td class="num"><strong>0 manual AD</strong><br><span style="font-size:0.75rem;color:var(--ink-subtle);">155 SLOC gen.</span></td>
            <td>All <strong>3,072</strong> 3D quad vertex partial derivatives &times; 1,024 wave modes</td>
            <td><strong>10.10 ms</strong> GPU (<strong>763&times;&ndash;1,512&times; faster</strong> than Chine&rsquo;s 7.7&ndash;15.3 s 8-core Swift <code class="inline">Dual3</code>)</td>
            <td><span class="badge badge-fast">2.55&times;10&#8315;&#8311; vs. f64 FD</span>; L-BFGS cuts wave drag <strong>&minus;28.35%</strong> at exact volume (&Delta;&nabla; = 6.7&times;10&#8315;&sup1;&#8310; m&sup3;)</td>
          </tr>
          <tr>
            <td><strong>4. 3D Turbulent Hydrofoil URANS</strong><br><span style="font-size:0.78rem;color:var(--ink-subtle);">D3Q19 LBM + Spalart&ndash;Allmaras (<a href="#urans-3d">Sec. 8</a>)</span></td>
            <td class="num"><strong>63 SLOC</strong><br><span style="font-size:0.75rem;color:var(--ink-subtle);">urans.lam</span></td>
            <td>221,184 3D cells (4.42M DOFs/step), &alpha;=14&deg; NACA-4415 foil + T-strut, <em>Re</em>=10&#8310;</td>
            <td><strong>0.69 ms/step</strong> (1,800 steps in <strong>1.24 s</strong> = <strong>321.7 MLUPS</strong>; <strong>79.2% M1 DRAM roofline</strong>)</td>
            <td><span class="badge badge-fast">4.17&times;10&#8315;&#8311; C99/GPU parity</span>; mass drift &lt; 0.03%; resolves suction stall &amp; twin wingtip vortices</td>
          </tr>
          <tr>
            <td><strong>5. 3D Sharp VOF Interface Benchmark</strong><br><span style="font-size:0.78rem;color:var(--ink-subtle);">2-Pass Zalesak-MULES + CICSAM (<a href="#vof-highres">Sec. 10A</a>)</span></td>
            <td class="num"><strong>36 SLOC</strong><br><span style="font-size:0.75rem;color:var(--ink-subtle);">vof3d.lam</span></td>
            <td>64&sup3; &rarr; 96&sup3; &rarr; <strong>128&sup3; = 2,097,152 cells</strong> (up to 8.05B cell updates/run)</td>
            <td><strong>235.1 MDUPS</strong> at 128&sup3; (<strong>34.6&times;</strong> 1-core C99; 0 bytes per-thread stack spill)</td>
            <td><span class="badge badge-fast">4.32% L1 shape err</span> (<strong>19.7&times; &lt; Upwind</strong>); <strong>0.64-cell</strong> thickness; &Delta;V/V&#8320; = &minus;1.9&times;10&#8315;&#8310;</td>
          </tr>
          <tr class="highlight-row">
            <td><strong>6. 3D Two-Phase 833:1 <code class="inline">interFoam</code></strong><br><span style="font-size:0.78rem;color:var(--ink-subtle);">Dam-break, MARIN &amp; ventilation (<a href="#interfoam-3d">Sec. 9&ndash;10B</a>)</span></td>
            <td class="num"><strong>89 SLOC</strong><br><span style="font-size:0.75rem;color:var(--ink-subtle);">interfoam.lam</span></td>
            <td>102k &rarr; 221k &rarr; <strong>573k MARIN</strong> (31.0B updates) &rarr; <strong>1.11M-cell</strong> foil breaking/ventilation</td>
            <td><strong>1.03 GDUPS</strong> dam-break (0.81 s, 30.7&times; CPU); <strong>84.1% M1 roofline</strong> towing; <strong>382&ndash;433 MDUPS</strong> at 0.57&ndash;1.11M cells</td>
            <td><span class="badge badge-fast">Matches Martin&ndash;Moyce &amp; MARIN H4/H2/P1</span> (8.16 vs. 8.4 kPa); <strong>0.66-cell</strong> 42.8&deg; breaking wave</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
"""
