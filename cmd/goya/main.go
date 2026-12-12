package main

import (
	"flag"
	"fmt"
	"math"
	"os"
	"strings"

	"goy/pkg/goy"
	"goy/pkg/goya"
)

func main() {
	goya.InitGoyaPrimitives()
	if len(os.Args) < 2 {
		printUsage()
		os.Exit(1)
	}
	cmd := os.Args[1]
	args := os.Args[2:]

	var err error
	switch cmd {
	case "primitives":
		cmdPrimitives()
	case "check":
		err = cmdCheck(args)
	case "stats":
		err = cmdStats(args)
	case "suggest":
		err = cmdSuggest(args)
	case "extract":
		err = cmdExtract(args)
	case "inline":
		err = cmdInline(args)
	case "prune":
		err = cmdPrune(args)
	case "repair":
		err = cmdRePair(args)
	case "expand":
		err = cmdExpand(args)
	case "compile":
		err = cmdCompile(args)
	case "pipeline":
		err = cmdPipeline(args)
	case "grad":
		err = cmdGrad(args)
	case "migrate-v2":
		err = cmdMigrateV2(args)
	default:
		fmt.Fprintf(os.Stderr, "unknown command %q\n", cmd)
		printUsage()
		os.Exit(1)
	}
	if err != nil {
		fmt.Fprintf(os.Stderr, "error: %v\n", err)
		os.Exit(1)
	}
}

func printUsage() {
	fmt.Println(`goya — Concatenative Unboxed-Tuple & Parallel-SOAC Compiler (C99 SIMD + Apple Metal MSL)

Commands:
  primitives   List base Goya primitives (including MDL v2 routing sigils ^ _ ~ \ , . ')
  check        Verify DAG, Metal compilability, and run tests (-backend vm|c, -strict-v2)
  stats        Exact v1 lexeme & MDL v2 static/dynamic ledger (-problems, -strict-v2)
  suggest      Mine contiguous spans & higher-order combinators (-v2, -strict-v2)
  extract      Deterministically extract a candidate (-id N or -span "...") under -name (-v2, -strict-v2)
  inline       Deterministically inline and remove a word (-strict-v2)
  prune        Inline and remove unprofitable words (NetSaved <= 0; -v2, -strict-v2)
  repair       Run mechanical greedy AST Re-Pair to fixed point (-v2, -strict-v2)
  expand       Inline all dictionary words down to base primitives
  migrate-v2   Deterministically rewrite a v1 corpus into strict MDL v2 sigils & sigil+digit plumbing names
  compile      Compile an entrypoint to C99 (-O3) and Apple Metal (.metal + GPU runner)
  pipeline     Compile a multi-stage PDE schedule (e.g. VOF + Mom + Poisson + Project) into C99 & Metal runners
  grad         Source-to-source concatenative reverse-mode AD (.goya -> .goya VJP / fwd+bwd)`)
}

func loadCorpusOpts(path string, strictV2 bool) (*goy.Corpus, error) {
	c, err := loadCorpus(path)
	if err != nil {
		return nil, err
	}
	if strictV2 {
		if err := c.ValidateStrictV2(); err != nil {
			return nil, err
		}
	}
	return c, nil
}

func saveCorpusOpts(path string, c *goy.Corpus, strictV2 bool) error {
	goya.InitGoyaPrimitives()
	if strictV2 {
		if err := c.ValidateStrictV2(); err != nil {
			return err
		}
	} else {
		if err := c.ValidateAndSortDAG(); err != nil {
			return err
		}
	}
	return os.WriteFile(path, []byte(goy.FormatCorpus(c)), 0644)
}

func loadCorpus(path string) (*goy.Corpus, error) {
	goya.InitGoyaPrimitives()
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	return goy.ParseCorpus(string(data))
}

func saveCorpus(path string, c *goy.Corpus) error {
	goya.InitGoyaPrimitives()
	if err := c.ValidateAndSortDAG(); err != nil {
		return err
	}
	return os.WriteFile(path, []byte(goy.FormatCorpus(c)), 0644)
}

func cmdPrimitives() {
	fmt.Printf("Goya Base Primitives (%d total):\n\n", len(goya.GoyaPrimitives))
	fmt.Printf("  %-8s %-7s %-28s %s\n", "WORD", "KIND", "STACK EFFECT", "DESCRIPTION")
	fmt.Printf("  %-8s %-7s %-28s %s\n", "----", "----", "------------", "-----------")
	for _, p := range goya.GoyaPrimitives {
		fmt.Printf("  %-8s %-7s %-28s %s\n", p.Name, p.Category, p.Effect, p.Desc)
	}
}

func cmdCheck(args []string) error {
	fs := flag.NewFlagSet("check", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "hydrostatics.goya", "path to .goya corpus")
	probsPath := fs.String("problems", "problems.json", "path to problems .json")
	requireAll := fs.Bool("all", false, "require all problems solved")
	backend := fs.String("backend", "vm", "execution backend: vm (fast + Metal shape check) or c (clang -O3)")
	strictV2 := fs.Bool("strict-v2", false, "enforce strict MDL v2 sigil & pure-plumbing naming contract")
	if err := fs.Parse(args); err != nil {
		return err
	}
	c, err := loadCorpusOpts(*corpusPath, *strictV2)
	if err != nil {
		return err
	}
	probs, err := goya.LoadGoyaProblems(*probsPath)
	if err != nil {
		return err
	}
	results, verifyErr := goya.VerifyGoyaCorpus(c, probs, *requireAll, *backend)
	passed := 0
	for _, r := range results {
		if r.Error == "" {
			passed++
			fmt.Printf("  PASS  @%-24s %d/%d tests  (%d lexemes) [%s]\n", r.ProblemID, r.Passed, r.Total, r.Lexemes, *backend)
		} else {
			fmt.Printf("  FAIL  @%-24s %d/%d tests  -- %s\n", r.ProblemID, r.Passed, r.Total, r.Error)
		}
	}
	exp, _ := goy.ExpandAllToPrimitives(c)
	expLex := 0
	if exp != nil {
		expLex = exp.TotalLexemes()
	}
	led := c.ComputeV2Ledger(*strictV2)
	fmt.Printf("\nSummary: %d/%d passed | Dict: %d lexemes (%d words) | Entrypoints: %d lexemes | TOTAL: %d lexemes (expanded: %d) | MDL v2 L_static: %.2f (L_comp: %.2f + L_plumb: %.2f)\n",
		passed, len(results), c.DictLexemes(), len(c.Dict), c.SolutionLexemes(), c.TotalLexemes(), expLex,
		led.LStatic(), led.LCompute(), led.LPlumbing())
	return verifyErr
}

func cmdStats(args []string) error {
	fs := flag.NewFlagSet("stats", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "hydrostatics.goya", "path to .goya corpus")
	probsPath := fs.String("problems", "", "optional problems.json to compute hardware-aligned dynamic op cost W_dyn")
	strictV2 := fs.Bool("strict-v2", false, "enforce strict MDL v2 sigil & pure-plumbing naming contract")
	if err := fs.Parse(args); err != nil {
		return err
	}
	c, err := loadCorpusOpts(*corpusPath, *strictV2)
	if err != nil {
		return err
	}
	exp, err := goy.ExpandAllToPrimitives(c)
	if err != nil {
		return err
	}
	total := c.TotalLexemes()
	expTotal := exp.TotalLexemes()
	ratio := 1.0
	if expTotal > 0 {
		ratio = float64(total) / float64(expTotal)
	}
	fmt.Printf("=== Goya Lexeme Ledger ===\n")
	fmt.Printf("  Dictionary:          %4d lexemes  (%d words)\n", c.DictLexemes(), len(c.Dict))
	fmt.Printf("  Entrypoints:         %4d lexemes  (%d problems)\n", c.SolutionLexemes(), len(c.Solutions))
	fmt.Printf("  TOTAL CORPUS:        %4d lexemes\n", total)
	fmt.Printf("  Expanded Primitives: %4d lexemes  (%.1f%% of expanded, %+d net)\n",
		expTotal, ratio*100.0, total-expTotal)

	led := c.ComputeV2Ledger(*strictV2)
	expLed := exp.ComputeV2Ledger(*strictV2)
	fmt.Printf("\n=== Goya MDL v2 Ledger ===\n")
	fmt.Printf("  Dictionary V2:       %8.2f  (%d words: %d [plumb], %d [comp])\n",
		led.LDict(), len(c.Dict), led.PlumbWords, led.CompWords)
	fmt.Printf("  Entrypoints V2:      %8.2f  (%d problems, +1.00 framing each)\n",
		led.LEntry(), len(c.Solutions))
	fmt.Printf("  L_compute:           %8.2f  (%d units)\n", led.LCompute(), led.ComputeUnits)
	fmt.Printf("  L_plumbing:          %8.2f  (%d tokens * 0.05)\n", led.LPlumbing(), led.PlumbingUnits)
	fmt.Printf("  L_static:            %8.2f  (L_compute + L_plumbing, %d units; expanded: %.2f)\n",
		led.LStatic(), led.StaticUnits, expLed.LStatic())

	var dynRep *goya.CorpusDynamicReport
	if *probsPath != "" {
		probs, err := goya.LoadGoyaProblems(*probsPath)
		if err != nil {
			return err
		}
		dynRep, err = goya.ComputeDynamicCosts(c, probs)
		if err != nil {
			return err
		}
		fmt.Printf("\n=== Dynamic Op Cost (W_dyn, Hardware-Aligned) ===\n")
		for _, ed := range dynRep.Entries {
			fmt.Printf("  @%-23s W_dyn = %9.2f  (mean raw ops: %.1f / N_primary: %.1f across %d tests)\n",
				ed.ProblemID, ed.WDyn, ed.MeanRawOps, ed.MeanPrimaryN, ed.TestsEvaluated)
		}
		fmt.Printf("  W_dyn_total:         %8.2f\n", dynRep.WDynTotal)
		fmt.Printf("  Combined Score:      %8.2f  (L_static %.2f + W_dyn_total %.2f)\n",
			led.LStatic()+dynRep.WDynTotal, led.LStatic(), dynRep.WDynTotal)
	}

	wStats := goy.ComputeWordStatsV2(c, *strictV2)
	if len(wStats) > 0 {
		fmt.Printf("\n=== Dictionary Words ===\n")
		fmt.Printf("  %-18s %-7s %5s %5s %8s %7s %8s  %s\n",
			"WORD", "TAG", "USES", "V1_C", "V1_SAVE", "V2_COST", "V2_SAVE", "BODY")
		fmt.Printf("  %-18s %-7s %5s %5s %8s %7s %8s  %s\n",
			"----", "---", "----", "----", "-------", "-------", "-------", "----")
		for _, st := range wStats {
			flagStr := ""
			if st.NetSavedUnits <= 0 {
				flagStr = "  <-- V2_UNPROFITABLE"
			} else if st.V1NetSaved <= 0 {
				flagStr = "  <-- V1_UNPROFITABLE"
			}
			fmt.Printf("  %-18s %-7s %5d %5d %+8d %7.2f %+8.2f  %s%s\n",
				st.Name, st.Tag, st.Uses, st.V1DefCost, st.V1NetSaved, st.DefCost(), st.NetSaved(), st.Body, flagStr)
		}
	}
	expMap := exp.SolutionMap()
	if len(c.Solutions) > 0 {
		fmt.Printf("\n=== Entrypoints ===\n")
		for _, s := range c.Solutions {
			eStatic := goy.UnitsToScore(led.EntryUnitsByID[s.ProblemID])
			expStatic := goy.UnitsToScore(expLed.EntryUnitsByID[s.ProblemID])
			if dynRep != nil {
				if ed, ok := dynRep.ByProblem[s.ProblemID]; ok {
					fmt.Printf("  @%-23s %4d lex (exp %5d) | L_static=%6.2f (exp %7.2f) | W_dyn=%8.2f  %s\n",
						s.ProblemID, s.Lexemes(), expMap[s.ProblemID].Lexemes(), eStatic, expStatic, ed.WDyn, goy.FormatSeq(s.Body))
					continue
				}
			}
			fmt.Printf("  @%-23s %4d lex (exp %5d) | L_static=%6.2f (exp %7.2f)  %s\n",
				s.ProblemID, s.Lexemes(), expMap[s.ProblemID].Lexemes(), eStatic, expStatic, goy.FormatSeq(s.Body))
		}
	}
	return nil
}

func v2MinUnitsFromFlag(minFlag float64) int {
	if minFlag <= 0 {
		return 1 // strictly profitable: BeforeUnits - AfterUnits > 0 (>= 0.05)
	}
	u := int(math.Round(minFlag * float64(goy.V2UnitScale)))
	if u < 1 {
		return 1
	}
	return u
}

func cmdSuggest(args []string) error {
	fs := flag.NewFlagSet("suggest", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "hydrostatics.goya", "path to .goya corpus")
	minSaved := fs.Float64("min", 0, "minimum NetSaved (lexemes in v1, L_static score in -v2)")
	limit := fs.Int("limit", 20, "max candidates")
	lookahead := fs.Bool("lookahead", true, "run Re-Pair lookahead")
	useV2 := fs.Bool("v2", false, "rank candidates using MDL v2 L_static units")
	strictV2 := fs.Bool("strict-v2", false, "enforce strict MDL v2 sigil & pure-plumbing naming contract")
	if err := fs.Parse(args); err != nil {
		return err
	}
	c, err := loadCorpusOpts(*corpusPath, *strictV2)
	if err != nil {
		return err
	}
	if *useV2 {
		led := c.ComputeV2Ledger(*strictV2)
		fmt.Printf("Current MDL v2 L_static: %.2f (L_compute: %.2f + L_plumbing: %.2f | %d lexemes)\n\n",
			led.LStatic(), led.LCompute(), led.LPlumbing(), c.TotalLexemes())
		for _, st := range goy.ComputeWordStatsV2(c, *strictV2) {
			if st.NetSavedUnits <= 0 {
				fmt.Printf("NOTE: %s %q has v2 NetSaved=%+.2f -- run `goya prune -v2`.\n", st.Tag, st.Name, st.NetSaved())
			}
		}
		minUnits := v2MinUnitsFromFlag(*minSaved)
		cands := goy.MineCandidatesV2(c, minUnits, *limit, *strictV2)
		if len(cands) == 0 {
			fmt.Printf("No single-step v2 candidates with NetSaved >= %.2f.\n", goy.UnitsToScore(minUnits))
		} else {
			fmt.Printf("  %-4s %-7s %-6s %-6s %5s %7s %8s  %-34s  %s\n",
				"ID", "TAG", "NAME", "KIND", "OCCS", "V2_COST", "V2_SAVE", "DEFINITION", "SITES")
			for _, cand := range cands {
				fmt.Printf("  #%-3d %-7s %-6s %-6s %5d %7.2f %+8.2f  %-34s  [%s]\n",
					cand.ID, cand.Tag, cand.SuggestedName, cand.Kind, cand.Occurrences,
					cand.DefCost(), cand.NetSaved(), cand.DefBodyStr, strings.Join(cand.Sites, ", "))
				if cand.Kind != "span" {
					fmt.Printf("       rewrite: %s\n", cand.Pattern)
				}
			}
		}
		if *lookahead {
			incRP, err1 := goy.GreedyRePairV2(c, false, *strictV2)
			primRP, err2 := goy.GreedyRePairV2(c, true, *strictV2)
			if err1 == nil && err2 == nil {
				incL := incRP.ComputeV2Ledger(*strictV2).LStatic()
				primL := primRP.ComputeV2Ledger(*strictV2).LStatic()
				fmt.Printf("\nIncremental Re-Pair v2 floor:     %.2f (%+.2f)\n", incL, incL-led.LStatic())
				fmt.Printf("From-Primitives Re-Pair v2 floor: %.2f (%+.2f)\n", primL, primL-led.LStatic())
			}
		}
		return nil
	}

	minV1 := int(math.Round(*minSaved))
	fmt.Printf("Current total: %d lexemes (Dict: %d, Entrypoints: %d)\n\n",
		c.TotalLexemes(), c.DictLexemes(), c.SolutionLexemes())
	for _, st := range goy.ComputeWordStats(c) {
		if st.NetSaved <= 0 {
			fmt.Printf("NOTE: %q has NetSaved=%+d -- run `goya prune`.\n", st.Name, st.NetSaved)
		}
	}
	cands := goy.MineCandidates(c, minV1, *limit)
	if len(cands) == 0 {
		fmt.Printf("No single-step candidates with NetSaved >= %d.\n", minV1)
	} else {
		fmt.Printf("  %-4s %-6s %5s %5s %8s  %-34s  %s\n", "ID", "KIND", "OCCS", "COST", "NET_SAVE", "DEFINITION", "SITES")
		for _, cand := range cands {
			fmt.Printf("  #%-3d %-6s %5d %5d %+8d  %-34s  [%s]\n",
				cand.ID, cand.Kind, cand.Occurrences, cand.DefCost, cand.NetSaved, cand.DefBodyStr, strings.Join(cand.Sites, ", "))
			if cand.Kind != "span" {
				fmt.Printf("       rewrite: %s\n", cand.Pattern)
			}
		}
	}
	if *lookahead {
		incRP, err1 := goy.GreedyRePair(c, false, "_inc_")
		primRP, err2 := goy.GreedyRePair(c, true, "_rp_")
		if err1 == nil && err2 == nil {
			fmt.Printf("\nIncremental Re-Pair floor:     %d lexemes (%+d)\n", incRP.TotalLexemes(), incRP.TotalLexemes()-c.TotalLexemes())
			fmt.Printf("From-Primitives Re-Pair floor: %d lexemes (%+d)\n", primRP.TotalLexemes(), primRP.TotalLexemes()-c.TotalLexemes())
		}
	}
	return nil
}

func cmdExtract(args []string) error {
	fs := flag.NewFlagSet("extract", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "hydrostatics.goya", "path to .goya corpus")
	probsPath := fs.String("problems", "", "optional problems.json to verify")
	name := fs.String("name", "", "word name (optional in -v2 -id mode, where suggested name is used if omitted)")
	id := fs.Int("id", 0, "candidate ID")
	span := fs.String("span", "", "explicit span")
	minSaved := fs.Float64("min", 0, "minSaved matching suggest")
	limit := fs.Int("limit", 20, "limit matching suggest")
	useV2 := fs.Bool("v2", false, "extract candidate from MDL v2 suggest ranking")
	strictV2 := fs.Bool("strict-v2", false, "enforce strict MDL v2 sigil & pure-plumbing naming contract")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if (*id == 0) == (*span == "") {
		return fmt.Errorf("specify exactly one of -id or -span")
	}
	if *name == "" && !(*useV2 && *id != 0) {
		return fmt.Errorf("specify -name <word>")
	}
	c, err := loadCorpusOpts(*corpusPath, *strictV2)
	if err != nil {
		return err
	}
	before := c.TotalLexemes()
	beforeV2 := c.ComputeV2Ledger(*strictV2).LStatic()
	chosenName := *name

	var next *goy.Corpus
	if *useV2 {
		if *id != 0 {
			minUnits := v2MinUnitsFromFlag(*minSaved)
			cands := goy.MineCandidatesV2(c, minUnits, *limit, *strictV2)
			if *id < 1 || *id > len(cands) {
				return fmt.Errorf("id #%d out of range (1..%d)", *id, len(cands))
			}
			if chosenName == "" {
				chosenName = cands[*id-1].SuggestedName
			}
			next, err = goy.ApplyCandidateV2(c, cands[*id-1], chosenName, *strictV2)
		} else {
			next, _, err = goy.ExtractExplicitSpan(c, chosenName, *span)
		}
	} else {
		if *id != 0 {
			cands := goy.MineCandidates(c, int(math.Round(*minSaved)), *limit)
			if *id < 1 || *id > len(cands) {
				return fmt.Errorf("id #%d out of range", *id)
			}
			next, err = goy.ApplyCandidate(c, cands[*id-1], chosenName)
		} else {
			next, _, err = goy.ExtractExplicitSpan(c, chosenName, *span)
		}
	}
	if err != nil {
		return err
	}
	if *strictV2 {
		if err := next.ValidateStrictV2(); err != nil {
			return err
		}
	}
	if *probsPath != "" {
		probs, err := goya.LoadGoyaProblems(*probsPath)
		if err != nil {
			return err
		}
		if _, err := goya.VerifyGoyaCorpus(next, probs, false, "vm"); err != nil {
			return fmt.Errorf("verification failed (aborted): %w", err)
		}
	}
	if err := saveCorpusOpts(*corpusPath, next, *strictV2); err != nil {
		return err
	}
	if *useV2 {
		afterV2 := next.ComputeV2Ledger(*strictV2).LStatic()
		fmt.Printf("Extracted %q: L_static %.2f -> %.2f (%+.2f) | %d -> %d lexemes (%+d)\n",
			chosenName, beforeV2, afterV2, afterV2-beforeV2, before, next.TotalLexemes(), next.TotalLexemes()-before)
	} else {
		fmt.Printf("Extracted %q: %d -> %d lexemes (%+d)\n", chosenName, before, next.TotalLexemes(), next.TotalLexemes()-before)
	}
	return nil
}

func cmdInline(args []string) error {
	fs := flag.NewFlagSet("inline", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "hydrostatics.goya", "path to .goya corpus")
	probsPath := fs.String("problems", "", "optional problems.json")
	name := fs.String("name", "", "word name")
	strictV2 := fs.Bool("strict-v2", false, "enforce strict MDL v2 sigil & pure-plumbing naming contract")
	if err := fs.Parse(args); err != nil {
		return err
	}
	c, err := loadCorpusOpts(*corpusPath, *strictV2)
	if err != nil {
		return err
	}
	before := c.TotalLexemes()
	next, err := goy.InlineWord(c, *name)
	if err != nil {
		return err
	}
	if *probsPath != "" {
		probs, err := goya.LoadGoyaProblems(*probsPath)
		if err != nil {
			return err
		}
		if _, err := goya.VerifyGoyaCorpus(next, probs, false, "vm"); err != nil {
			return fmt.Errorf("verification failed: %w", err)
		}
	}
	if err := saveCorpusOpts(*corpusPath, next, *strictV2); err != nil {
		return err
	}
	fmt.Printf("Inlined %q: %d -> %d lexemes (%+d)\n", *name, before, next.TotalLexemes(), next.TotalLexemes()-before)
	return nil
}

func cmdPrune(args []string) error {
	fs := flag.NewFlagSet("prune", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "hydrostatics.goya", "path to .goya corpus")
	probsPath := fs.String("problems", "", "optional problems.json")
	useV2 := fs.Bool("v2", false, "prune words with MDL v2 NetSaved <= 0")
	strictV2 := fs.Bool("strict-v2", false, "enforce strict MDL v2 sigil & pure-plumbing naming contract")
	if err := fs.Parse(args); err != nil {
		return err
	}
	c, err := loadCorpusOpts(*corpusPath, *strictV2)
	if err != nil {
		return err
	}
	before := c.TotalLexemes()
	beforeV2 := c.ComputeV2Ledger(*strictV2).LStatic()
	var next *goy.Corpus
	var pruned []string
	if *useV2 {
		next, pruned = goy.PruneUnprofitableV2(c, 0, *strictV2)
	} else {
		next, pruned = goy.PruneUnprofitable(c, 0)
	}
	if len(pruned) == 0 {
		if *useV2 {
			fmt.Printf("No v2-unprofitable words (L_static: %.2f, %d lexemes).\n", beforeV2, before)
		} else {
			fmt.Printf("No unprofitable words (total: %d lexemes).\n", before)
		}
		return nil
	}
	if *probsPath != "" {
		probs, err := goya.LoadGoyaProblems(*probsPath)
		if err != nil {
			return err
		}
		if _, err := goya.VerifyGoyaCorpus(next, probs, false, "vm"); err != nil {
			return fmt.Errorf("verification failed: %w", err)
		}
	}
	if err := saveCorpusOpts(*corpusPath, next, *strictV2); err != nil {
		return err
	}
	if *useV2 {
		afterV2 := next.ComputeV2Ledger(*strictV2).LStatic()
		fmt.Printf("Pruned %d words (%s): L_static %.2f -> %.2f (%+.2f) | %d -> %d lexemes (%+d)\n",
			len(pruned), strings.Join(pruned, ", "), beforeV2, afterV2, afterV2-beforeV2,
			before, next.TotalLexemes(), next.TotalLexemes()-before)
	} else {
		fmt.Printf("Pruned %d words (%s): %d -> %d lexemes (%+d)\n",
			len(pruned), strings.Join(pruned, ", "), before, next.TotalLexemes(), next.TotalLexemes()-before)
	}
	return nil
}

func cmdRePair(args []string) error {
	fs := flag.NewFlagSet("repair", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "hydrostatics.goya", "path to .goya corpus")
	outPath := fs.String("out", "", "output file")
	fromPrims := fs.Bool("from-primitives", true, "expand first")
	useV2 := fs.Bool("v2", false, "compress under MDL v2 L_static with ~N / wN auto-naming")
	strictV2 := fs.Bool("strict-v2", false, "enforce strict MDL v2 sigil & pure-plumbing naming contract")
	if err := fs.Parse(args); err != nil {
		return err
	}
	c, err := loadCorpusOpts(*corpusPath, *strictV2)
	if err != nil {
		return err
	}
	var rp *goy.Corpus
	if *useV2 || *strictV2 {
		rp, err = goy.GreedyRePairV2(c, *fromPrims, *strictV2)
	} else {
		rp, err = goy.GreedyRePair(c, *fromPrims, "w")
	}
	if err != nil {
		return err
	}
	if *outPath != "" {
		if err := saveCorpusOpts(*outPath, rp, *strictV2); err != nil {
			return err
		}
		fmt.Printf("Wrote Re-Pair to %s: %d -> %d lexemes | L_static %.2f -> %.2f (%d words)\n",
			*outPath, c.TotalLexemes(), rp.TotalLexemes(),
			c.ComputeV2Ledger(*strictV2).LStatic(), rp.ComputeV2Ledger(*strictV2).LStatic(), len(rp.Dict))
	} else {
		fmt.Print(goy.FormatCorpus(rp))
	}
	return nil
}

func cmdMigrateV2(args []string) error {
	fs := flag.NewFlagSet("migrate-v2", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "", "path to input .goya corpus")
	outPath := fs.String("out", "", "optional output .goya file (prints to stdout if omitted)")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *corpusPath == "" {
		return fmt.Errorf("usage: goya migrate-v2 -corpus <in.goya> [-out <out.goya>]")
	}
	c, err := loadCorpus(*corpusPath)
	if err != nil {
		return err
	}
	migrated, renameMap, err := goy.MigrateCorpusV2(c)
	if err != nil {
		return err
	}
	formatted := goy.FormatCorpus(migrated)
	// Verify round-trip parse + ValidateStrictV2 on formatted text!
	reparsed, err := goy.ParseCorpus(formatted)
	if err != nil {
		return fmt.Errorf("migrate-v2 round-trip parse failed: %w", err)
	}
	if err := reparsed.ValidateStrictV2(); err != nil {
		return fmt.Errorf("migrate-v2 round-trip strict-v2 check failed: %w", err)
	}
	if *outPath != "" {
		if err := os.WriteFile(*outPath, []byte(formatted), 0644); err != nil {
			return err
		}
		led := reparsed.ComputeV2Ledger(true)
		fmt.Printf("Migrated %s -> %s: %d words (%d [plumb], %d [comp]; %d renamed) | %d lexemes | MDL v2 L_static: %.2f (L_comp: %.2f + L_plumb: %.2f)\n",
			*corpusPath, *outPath, len(reparsed.Dict), led.PlumbWords, led.CompWords, len(renameMap),
			reparsed.TotalLexemes(), led.LStatic(), led.LCompute(), led.LPlumbing())
		return nil
	}
	fmt.Print(formatted)
	return nil
}

func cmdExpand(args []string) error {
	fs := flag.NewFlagSet("expand", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "hydrostatics.goya", "path to .goya corpus")
	outPath := fs.String("out", "", "output file")
	if err := fs.Parse(args); err != nil {
		return err
	}
	c, err := loadCorpus(*corpusPath)
	if err != nil {
		return err
	}
	exp, err := goy.ExpandAllToPrimitives(c)
	if err != nil {
		return err
	}
	if *outPath != "" {
		return saveCorpus(*outPath, exp)
	}
	fmt.Print(goy.FormatCorpus(exp))
	return nil
}

func cmdCompile(args []string) error {
	fs := flag.NewFlagSet("compile", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "hydrostatics.goya", "path to .goya corpus")
	probsPath := fs.String("problems", "problems.json", "problems.json providing input tensor shape sample")
	entry := fs.String("entry", "", "entrypoint ID (without @)")
	testIdx := fs.Int("test", 1, "1-based test index to specialize shapes and dump input.bin from")
	resizeN := fs.Int("resize-arrays", 0, "optional new primary grid length N (scales [N0]... -> [N]... without large JSON)")
	outDir := fs.String("out", "/tmp/goya_build", "output directory for kernel.c, kernel.metal, bench_c, bench_metal")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *entry == "" {
		return fmt.Errorf("-entry <milestone_id> is required")
	}
	c, err := loadCorpus(*corpusPath)
	if err != nil {
		return err
	}
	sol, ok := c.SolutionMap()[*entry]
	if !ok {
		return fmt.Errorf("entrypoint @%s not found in %s", *entry, *corpusPath)
	}
	probs, err := goya.LoadGoyaProblems(*probsPath)
	if err != nil {
		return err
	}
	var prob *goya.GoyaProblem
	for i := range probs {
		if probs[i].ID == *entry {
			prob = &probs[i]
			break
		}
	}
	if prob == nil || *testIdx < 1 || *testIdx > len(prob.Tests) {
		return fmt.Errorf("problem @%s or test #%d not found", *entry, *testIdx)
	}
	tc := prob.Tests[*testIdx-1]
	inVals := make([]goya.Value, len(tc.In))
	for i, raw := range tc.In {
		inVals[i], err = goya.ParseJSONValue(raw)
		if err != nil {
			return err
		}
	}
	var ck, mk *goya.CompiledKernel
	if *resizeN > 0 && len(inVals) > 0 && inVals[0].Kind == goya.KindArray {
		oldN := inVals[0].Shape.ArrayLen
		inShapes := make([]goya.Shape, len(inVals))
		for i, v := range inVals {
			inShapes[i] = goya.ResizeArrayShapes(v.Shape, oldN, *resizeN)
		}
		ck, mk, err = goya.BuildBenchmarkBinariesFromShapes(c, sol.Body, inShapes, *outDir)
	} else {
		ck, mk, err = goya.BuildBenchmarkBinaries(c, sol.Body, inVals, *outDir)
	}
	if err != nil {
		return err
	}
	fmt.Printf("Compiled @%s into %s:\n", *entry, *outDir)
	fmt.Printf("  Grid Threads: %d  |  InFloats: %d  |  OutFloats: %d  |  OutShape: %s\n",
		mk.GridThreads, mk.InFloats, mk.OutFloats, mk.OutShape.String())
	fmt.Printf("  C99 source:   %s/kernel.c (%d lines) -> %s/bench_c\n",
		*outDir, strings.Count(ck.Source, "\n"), *outDir)
	fmt.Printf("  Metal source: %s/kernel.metal (%d lines) -> %s/bench_metal\n",
		*outDir, strings.Count(mk.Source, "\n"), *outDir)
	if len(mk.InShapes) >= 1 && mk.OutShape.Equal(mk.InShapes[0]) {
		fmt.Printf("  Ping-pong:    %s/sim_c & %s/sim_metal (GPU-resident multi-step MLUPS runner)\n", *outDir, *outDir)
	}
	return nil
}

func cmdGrad(args []string) error {
	fs := flag.NewFlagSet("grad", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "kochin.goya", "path to .goya corpus")
	target := fs.String("word", "", "dictionary word name or @entrypoint to differentiate")
	inSpec := fs.String("in", "", "semicolon-separated input shapes, e.g. \"(f32,f32); f32\"")
	activeSpec := fs.String("active", "", "optional comma-separated 1/0 activity mask matching -in")
	outName := fs.String("name", "", "generated VJP word name (defaults to <word>_vjp)")
	split := fs.Bool("split", false, "also emit <name>_fwd and <name>_bwd dictionary words")
	keepPrimal := fs.Bool("keep-primal", false, "leave primal output below active gradients in VJP")
	writeInPlace := fs.Bool("write", false, "append generated word(s) back into -corpus")
	strictV2 := fs.Bool("strict-v2", false, "enforce strict MDL v2 sigil & pure-plumbing naming contract")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *target == "" || *inSpec == "" {
		return fmt.Errorf("usage: goya grad -corpus <file.goya> -word <word|@entry> -in \"shape1; shape2\"")
	}
	c, err := loadCorpusOpts(*corpusPath, *strictV2)
	if err != nil {
		return err
	}
	var seq []goy.Node
	baseName := *target
	if strings.HasPrefix(*target, "@") {
		baseName = (*target)[1:]
		sol, ok := c.SolutionMap()[baseName]
		if !ok {
			return fmt.Errorf("entrypoint %s not found", *target)
		}
		seq = sol.Body
	} else {
		w, ok := c.DictMap()[*target]
		if !ok {
			return fmt.Errorf("word %q not found", *target)
		}
		seq = w.Body
	}

	rawParts := strings.Split(*inSpec, ";")
	var inShapes []goya.Shape
	for _, p := range rawParts {
		if strings.TrimSpace(p) == "" {
			continue
		}
		sh, err := goya.ParseShapeSpec(p)
		if err != nil {
			return err
		}
		inShapes = append(inShapes, sh)
	}
	var actMask []bool
	if *activeSpec != "" {
		ap := strings.Split(*activeSpec, ",")
		if len(ap) != len(inShapes) {
			return fmt.Errorf("-active count %d != -in count %d", len(ap), len(inShapes))
		}
		for _, tok := range ap {
			actMask = append(actMask, strings.TrimSpace(tok) == "1" || strings.TrimSpace(tok) == "true")
		}
	}

	res, err := goya.DifferentiateSeq(c, seq, goya.GradOptions{
		InShapes:   inShapes,
		ActiveMask: actMask,
		KeepPrimal: *keepPrimal,
	})
	if err != nil {
		return err
	}
	vjpName := *outName
	if vjpName == "" {
		vjpName = baseName + "_vjp"
	}

	if *writeInPlace {
		dm := c.DictMap()
		upsert := func(nm string, body []goy.Node) {
			if _, exists := dm[nm]; exists {
				for i := range c.Dict {
					if c.Dict[i].Name == nm {
						c.Dict[i].Body = body
					}
				}
			} else {
				c.Dict = append(c.Dict, goy.WordDef{Name: nm, Body: body})
			}
		}
		if *split {
			upsert(baseName+"_fwd", res.FwdBody)
			upsert(baseName+"_bwd", res.BwdBody)
		}
		upsert(vjpName, res.VJPBody)
		if err := saveCorpusOpts(*corpusPath, c, *strictV2); err != nil {
			return err
		}
		fmt.Printf("Wrote : %s (%d lexemes, hasTape=%v) into %s\n",
			vjpName, len(res.VJPBody)+3, res.HasTape, *corpusPath)
		return nil
	}

	if *split {
		fmt.Printf(": %s_fwd %s ;\n", baseName, goy.FormatSeq(res.FwdBody))
		fmt.Printf(": %s_bwd %s ;\n", baseName, goy.FormatSeq(res.BwdBody))
	}
	fmt.Printf(": %s %s ;\n", vjpName, goy.FormatSeq(res.VJPBody))
	return nil
}

func cmdPipeline(args []string) error {
	fs := flag.NewFlagSet("pipeline", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "interfoam.goya", "path to .goya corpus")
	probsPath := fs.String("problems", "problems.json", "problems.json providing input tensor shape sample")
	schedSpec := fs.String("schedule", "", "comma-separated stage:repeats list, e.g. \"if1_vof:2,if2_mom:1,if3_poisson:12,if4_corr:1\"")
	sampleEntry := fs.String("sample-entry", "", "optional entrypoint ID to read input shapes from (defaults to first stage)")
	testIdx := fs.Int("test", 1, "1-based test index to specialize shapes from")
	resizeN := fs.Int("resize-arrays", 0, "optional new primary grid length N (scales [N0]... -> [N]...)")
	outDir := fs.String("out", "/tmp/goya_pipeline", "output directory for pipeline.c, pipeline.metal, pipe_c, pipe_metal")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *schedSpec == "" {
		return fmt.Errorf("-schedule <stage1:rep1,stage2:rep2,...> is required")
	}
	stages, err := goya.ParsePipelineSchedule(*schedSpec)
	if err != nil {
		return err
	}
	c, err := loadCorpus(*corpusPath)
	if err != nil {
		return err
	}
	probs, err := goya.LoadGoyaProblems(*probsPath)
	if err != nil {
		return err
	}
	targetID := *sampleEntry
	if targetID == "" {
		targetID = stages[0].EntryID
	}
	var prob *goya.GoyaProblem
	for i := range probs {
		if probs[i].ID == targetID {
			prob = &probs[i]
			break
		}
	}
	if prob == nil || *testIdx < 1 || *testIdx > len(prob.Tests) {
		return fmt.Errorf("problem @%s or test #%d not found in %s", targetID, *testIdx, *probsPath)
	}
	tc := prob.Tests[*testIdx-1]
	inShapes := make([]goya.Shape, len(tc.In))
	for i, raw := range tc.In {
		iv, err := goya.ParseJSONValue(raw)
		if err != nil {
			return err
		}
		inShapes[i] = iv.Shape
	}
	if *resizeN > 0 && len(inShapes) > 0 && inShapes[0].Kind == goya.KindArray {
		oldN := inShapes[0].ArrayLen
		for i := range inShapes {
			inShapes[i] = goya.ResizeArrayShapes(inShapes[i], oldN, *resizeN)
		}
	}
	cp, err := goya.BuildPipelineBinariesFromShapes(c, stages, inShapes, *outDir)
	if err != nil {
		return err
	}
	fmt.Printf("Compiled %d-stage (%d dispatches/step) pipeline into %s:\n",
		cp.UniqueKernels, cp.DispatchesPerStep, *outDir)
	fmt.Printf("  Grid Threads: %d  |  StateFloats: %d  |  InFloats: %d\n",
		cp.GridThreads, cp.StateFloats, cp.InFloats)
	fmt.Printf("  C99 pipeline:   %s/pipeline.c (%d lines) -> %s/pipe_c\n",
		*outDir, strings.Count(cp.CSource, "\n"), *outDir)
	fmt.Printf("  Metal pipeline: %s/pipeline.metal (%d lines) -> %s/pipe_metal\n",
		*outDir, strings.Count(cp.MetalSource, "\n"), *outDir)
	return nil
}
