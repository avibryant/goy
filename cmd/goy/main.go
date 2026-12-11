package main

import (
	"flag"
	"fmt"
	"os"
	"strings"

	"goy/pkg/goy"
)

func main() {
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
	case "eval":
		err = cmdEval(args)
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
	case "help", "-h", "--help":
		printUsage()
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
	fmt.Println(`goy — Joy-style concatenative language & deterministic lexeme compressor

Commands:
  primitives   List the 27 base primitives and their stack effects
  eval         Evaluate an expression (optionally against a corpus dictionary)
  check        Validate DAG & run problem test cases against a corpus
  stats        Show exact lexeme ledger, per-word ROI, and primitive expansion ratio
  suggest      Mine contiguous spans & higher-order combinators + Re-Pair lookahead
  extract      Deterministically extract a candidate (-id N or -span "...") under -name
  inline       Deterministically inline and remove a word from the corpus
  prune        Inline and remove unprofitable words (NetSaved <= 0)
  repair       Run mechanical greedy AST Re-Pair to fixed point
  expand       Inline all dictionary words down to base primitives`)
}

func loadCorpusFile(path string) (*goy.Corpus, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	return goy.ParseCorpus(string(data))
}

func saveCorpusFile(path string, c *goy.Corpus) error {
	if err := c.ValidateAndSortDAG(); err != nil {
		return err
	}
	return os.WriteFile(path, []byte(goy.FormatCorpus(c)), 0644)
}

func cmdPrimitives() {
	fmt.Printf("Base Primitives (%d total):\n\n", len(goy.BasePrimitives))
	fmt.Printf("  %-8s %-7s %-24s %s\n", "WORD", "KIND", "STACK EFFECT", "DESCRIPTION")
	fmt.Printf("  %-8s %-7s %-24s %s\n", "----", "----", "------------", "-----------")
	for _, p := range goy.BasePrimitives {
		fmt.Printf("  %-8s %-7s %-24s %s\n", p.Name, p.Category, p.Effect, p.Desc)
	}
}

func cmdEval(args []string) error {
	fs := flag.NewFlagSet("eval", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "", "optional corpus file for defined words")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() == 0 {
		return fmt.Errorf("usage: goy eval [-corpus corpus.goy] \"<expr>\"")
	}
	expr := strings.Join(fs.Args(), " ")
	var c *goy.Corpus
	var err error
	if *corpusPath != "" {
		c, err = loadCorpusFile(*corpusPath)
		if err != nil {
			return err
		}
	}
	nodes, err := goy.ParseSeq(expr)
	if err != nil {
		return err
	}
	vm := goy.NewVM(c)
	if err := vm.EvalNodes(nodes); err != nil {
		return err
	}
	fmt.Printf("Stack:   %s\n", goy.FormatStack(vm.Stack))
	fmt.Printf("Lexemes: %d  (Steps: %d)\n", goy.SeqLexemes(nodes), vm.Steps)
	return nil
}

func cmdCheck(args []string) error {
	fs := flag.NewFlagSet("check", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "corpus.goy", "path to corpus .goy file")
	probsPath := fs.String("problems", "problems.json", "path to problems .json file")
	requireAll := fs.Bool("all", false, "require every problem in problems.json to have a solution")
	if err := fs.Parse(args); err != nil {
		return err
	}
	c, err := loadCorpusFile(*corpusPath)
	if err != nil {
		return err
	}
	probs, err := goy.LoadProblems(*probsPath)
	if err != nil {
		return err
	}
	results, verifyErr := goy.VerifyCorpus(c, probs, *requireAll)
	passedProbs := 0
	for _, r := range results {
		if r.Error == "" {
			passedProbs++
			fmt.Printf("  PASS  @%-20s %d/%d tests  (%d lexemes)\n", r.ProblemID, r.Passed, r.Total, r.Lexemes)
		} else {
			fmt.Printf("  FAIL  @%-20s %d/%d tests  -- %s\n", r.ProblemID, r.Passed, r.Total, r.Error)
		}
	}
	expanded, _ := goy.ExpandAllToPrimitives(c)
	expLex := 0
	if expanded != nil {
		expLex = expanded.TotalLexemes()
	}
	fmt.Printf("\nSummary: %d/%d problems passed | Dict: %d lexemes (%d words) | Solutions: %d lexemes | TOTAL: %d lexemes (expanded: %d)\n",
		passedProbs, len(results), c.DictLexemes(), len(c.Dict), c.SolutionLexemes(), c.TotalLexemes(), expLex)
	return verifyErr
}

func cmdStats(args []string) error {
	fs := flag.NewFlagSet("stats", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "corpus.goy", "path to corpus .goy file")
	if err := fs.Parse(args); err != nil {
		return err
	}
	c, err := loadCorpusFile(*corpusPath)
	if err != nil {
		return err
	}
	expanded, err := goy.ExpandAllToPrimitives(c)
	if err != nil {
		return err
	}
	total := c.TotalLexemes()
	expTotal := expanded.TotalLexemes()
	ratio := 1.0
	if expTotal > 0 {
		ratio = float64(total) / float64(expTotal)
	}

	fmt.Printf("=== Lexeme Ledger ===\n")
	fmt.Printf("  Dictionary:          %4d lexemes  (%d words)\n", c.DictLexemes(), len(c.Dict))
	fmt.Printf("  Solutions:           %4d lexemes  (%d problems)\n", c.SolutionLexemes(), len(c.Solutions))
	fmt.Printf("  TOTAL CORPUS:        %4d lexemes\n", total)
	fmt.Printf("  Expanded Primitives: %4d lexemes  (%.1f%% of expanded, %+d net vs expanded)\n",
		expTotal, ratio*100.0, total-expTotal)

	wStats := goy.ComputeWordStats(c)
	if len(wStats) > 0 {
		fmt.Printf("\n=== Dictionary Words (topological order) ===\n")
		fmt.Printf("  %-18s %5s %5s %8s  %s\n", "WORD", "COST", "USES", "NET_SAVE", "BODY")
		fmt.Printf("  %-18s %5s %5s %8s  %s\n", "----", "----", "----", "--------", "----")
		for _, st := range wStats {
			flagStr := ""
			if st.NetSaved <= 0 {
				flagStr = "  <-- UNPROFITABLE (prune/inline)"
			}
			fmt.Printf("  %-18s %5d %5d %+8d  %s%s\n",
				st.Name, st.DefCost, st.Uses, st.NetSaved, st.Body, flagStr)
		}
	}

	expMap := expanded.SolutionMap()
	if len(c.Solutions) > 0 {
		fmt.Printf("\n=== Problem Solutions ===\n")
		fmt.Printf("  %-22s %7s %8s  %s\n", "PROBLEM", "CURRENT", "EXPANDED", "BODY")
		fmt.Printf("  %-22s %7s %8s  %s\n", "-------", "-------", "--------", "----")
		for _, s := range c.Solutions {
			expS := expMap[s.ProblemID]
			fmt.Printf("  @%-21s %7d %8d  %s\n",
				s.ProblemID, s.Lexemes(), expS.Lexemes(), goy.FormatSeq(s.Body))
		}
	}
	return nil
}

func cmdSuggest(args []string) error {
	fs := flag.NewFlagSet("suggest", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "corpus.goy", "path to corpus .goy file")
	minSaved := fs.Int("min", 0, "minimum net lexemes saved to display")
	limit := fs.Int("limit", 20, "maximum candidates to list")
	lookahead := fs.Bool("lookahead", true, "run full incremental & primitive Re-Pair lookahead")
	if err := fs.Parse(args); err != nil {
		return err
	}
	c, err := loadCorpusFile(*corpusPath)
	if err != nil {
		return err
	}

	fmt.Printf("Current total: %d lexemes (Dict: %d, Solutions: %d)\n\n",
		c.TotalLexemes(), c.DictLexemes(), c.SolutionLexemes())

	// Check for existing unprofitable words first.
	for _, st := range goy.ComputeWordStats(c) {
		if st.NetSaved <= 0 {
			fmt.Printf("NOTE: existing word %q has NetSaved=%+d (cost %d, uses %d) -- run `goy prune` or `goy inline -name %s`.\n",
				st.Name, st.NetSaved, st.DefCost, st.Uses, st.Name)
		}
	}

	cands := goy.MineCandidates(c, *minSaved, *limit)
	if len(cands) == 0 {
		fmt.Printf("No single-step candidates found with NetSaved >= %d.\n", *minSaved)
	} else {
		fmt.Printf("Top Single-Step Compression Candidates (NetSaved >= %d):\n", *minSaved)
		fmt.Printf("  %-4s %-6s %5s %5s %8s  %-34s  %s\n",
			"ID", "KIND", "OCCS", "COST", "NET_SAVE", "DEFINITION (: <word> ... ;)", "SITES")
		fmt.Printf("  %-4s %-6s %5s %5s %8s  %-34s  %s\n",
			"--", "----", "----", "----", "--------", "---------------------------", "-----")
		for _, cand := range cands {
			siteStr := strings.Join(cand.Sites, ", ")
			fmt.Printf("  #%-3d %-6s %5d %5d %+8d  %-34s  [%s]\n",
				cand.ID, cand.Kind, cand.Occurrences, cand.DefCost, cand.NetSaved, cand.DefBodyStr, siteStr)
			if cand.Kind != "span" {
				fmt.Printf("       rewrite: %s\n", cand.Pattern)
			}
		}
	}

	if *lookahead {
		incRP, err1 := goy.GreedyRePair(c, false, "_inc_")
		primRP, err2 := goy.GreedyRePair(c, true, "_rp_")
		if err1 == nil && err2 == nil {
			fmt.Printf("\n=== Multi-Step Re-Pair Lookahead ===\n")
			fmt.Printf("  Incremental Re-Pair floor:      %d lexemes (%+d from current)\n",
				incRP.TotalLexemes(), incRP.TotalLexemes()-c.TotalLexemes())
			fmt.Printf("  From-Primitives Re-Pair floor:  %d lexemes (%+d from current)\n",
				primRP.TotalLexemes(), primRP.TotalLexemes()-c.TotalLexemes())
			if primRP.TotalLexemes() < incRP.TotalLexemes() {
				fmt.Printf("  (!) Re-factoring from primitives beats incremental by %d lexemes. Mechanical dictionary:\n",
					incRP.TotalLexemes()-primRP.TotalLexemes())
				for _, w := range primRP.Dict {
					fmt.Printf("      : %s %s ;\n", w.Name, goy.FormatSeq(w.Body))
				}
			}
		}
	}
	return nil
}

func cmdExtract(args []string) error {
	fs := flag.NewFlagSet("extract", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "corpus.goy", "path to corpus .goy file")
	probsPath := fs.String("problems", "", "optional problems.json to verify tests before saving")
	name := fs.String("name", "", "thoughtful name for the newly extracted word")
	id := fs.Int("id", 0, "candidate ID from `goy suggest`")
	span := fs.String("span", "", "explicit contiguous Goy token span to extract")
	minSaved := fs.Int("min", 0, "minSaved matching `goy suggest` when using -id")
	limit := fs.Int("limit", 20, "limit matching `goy suggest` when using -id")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *name == "" {
		return fmt.Errorf("-name <word> is required")
	}
	if (*id == 0 && *span == "") || (*id != 0 && *span != "") {
		return fmt.Errorf("specify exactly one of -id <N> or -span \"<tokens>\"")
	}

	c, err := loadCorpusFile(*corpusPath)
	if err != nil {
		return err
	}
	before := c.TotalLexemes()

	var next *goy.Corpus
	var desc string
	if *id != 0 {
		cands := goy.MineCandidates(c, *minSaved, *limit)
		if *id < 1 || *id > len(cands) {
			return fmt.Errorf("candidate #%d out of range (1..%d)", *id, len(cands))
		}
		cand := cands[*id-1]
		next, err = goy.ApplyCandidate(c, cand, *name)
		if err != nil {
			return err
		}
		desc = fmt.Sprintf(": %s %s ; (%s, %d sites)", *name, cand.DefBodyStr, cand.Kind, cand.Occurrences)
	} else {
		var occ int
		next, occ, err = goy.ExtractExplicitSpan(c, *name, *span)
		if err != nil {
			return err
		}
		desc = fmt.Sprintf(": %s %s ; (span, %d sites)", *name, *span, occ)
	}

	if *probsPath != "" {
		probs, err := goy.LoadProblems(*probsPath)
		if err != nil {
			return err
		}
		if _, err := goy.VerifyCorpus(next, probs, false); err != nil {
			return fmt.Errorf("verification failed after extraction (aborted): %w", err)
		}
	}

	if err := saveCorpusFile(*corpusPath, next); err != nil {
		return err
	}
	after := next.TotalLexemes()
	fmt.Printf("Extracted %s\nLexemes: %d -> %d (%+d)\n", desc, before, after, after-before)
	return nil
}

func cmdInline(args []string) error {
	fs := flag.NewFlagSet("inline", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "corpus.goy", "path to corpus .goy file")
	probsPath := fs.String("problems", "", "optional problems.json to verify tests before saving")
	name := fs.String("name", "", "word name to inline and remove")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *name == "" {
		return fmt.Errorf("-name <word> is required")
	}
	c, err := loadCorpusFile(*corpusPath)
	if err != nil {
		return err
	}
	before := c.TotalLexemes()
	next, err := goy.InlineWord(c, *name)
	if err != nil {
		return err
	}
	if *probsPath != "" {
		probs, err := goy.LoadProblems(*probsPath)
		if err != nil {
			return err
		}
		if _, err := goy.VerifyCorpus(next, probs, false); err != nil {
			return fmt.Errorf("verification failed after inlining (aborted): %w", err)
		}
	}
	if err := saveCorpusFile(*corpusPath, next); err != nil {
		return err
	}
	after := next.TotalLexemes()
	fmt.Printf("Inlined and removed %q\nLexemes: %d -> %d (%+d)\n", *name, before, after, after-before)
	return nil
}

func cmdPrune(args []string) error {
	fs := flag.NewFlagSet("prune", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "corpus.goy", "path to corpus .goy file")
	probsPath := fs.String("problems", "", "optional problems.json to verify tests before saving")
	lossesOnly := fs.Bool("losses-only", false, "only prune words with NetSaved < 0 (keep break-even NetSaved == 0)")
	if err := fs.Parse(args); err != nil {
		return err
	}
	c, err := loadCorpusFile(*corpusPath)
	if err != nil {
		return err
	}
	before := c.TotalLexemes()
	thresh := 0
	if *lossesOnly {
		thresh = -1
	}
	next, pruned := goy.PruneUnprofitable(c, thresh)
	if len(pruned) == 0 {
		fmt.Printf("No unprofitable words to prune (total: %d lexemes).\n", before)
		return nil
	}
	if *probsPath != "" {
		probs, err := goy.LoadProblems(*probsPath)
		if err != nil {
			return err
		}
		if _, err := goy.VerifyCorpus(next, probs, false); err != nil {
			return fmt.Errorf("verification failed after pruning (aborted): %w", err)
		}
	}
	if err := saveCorpusFile(*corpusPath, next); err != nil {
		return err
	}
	after := next.TotalLexemes()
	fmt.Printf("Pruned %d words: %s\nLexemes: %d -> %d (%+d)\n",
		len(pruned), strings.Join(pruned, ", "), before, after, after-before)
	return nil
}

func cmdRePair(args []string) error {
	fs := flag.NewFlagSet("repair", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "corpus.goy", "input corpus .goy file")
	outPath := fs.String("out", "", "output .goy file (prints to stdout if empty)")
	fromPrims := fs.Bool("from-primitives", true, "inline all existing words first before running Re-Pair")
	probsPath := fs.String("problems", "", "optional problems.json to verify tests")
	prefix := fs.String("prefix", "w", "auto-generated word prefix")
	if err := fs.Parse(args); err != nil {
		return err
	}
	c, err := loadCorpusFile(*corpusPath)
	if err != nil {
		return err
	}
	before := c.TotalLexemes()
	rp, err := goy.GreedyRePair(c, *fromPrims, *prefix)
	if err != nil {
		return err
	}
	if *probsPath != "" {
		probs, err := goy.LoadProblems(*probsPath)
		if err != nil {
			return err
		}
		if _, err := goy.VerifyCorpus(rp, probs, false); err != nil {
			return fmt.Errorf("verification failed after Re-Pair: %w", err)
		}
	}
	if *outPath != "" {
		if err := saveCorpusFile(*outPath, rp); err != nil {
			return err
		}
		fmt.Printf("Wrote Re-Pair corpus to %s: %d -> %d lexemes (%+d), %d words\n",
			*outPath, before, rp.TotalLexemes(), rp.TotalLexemes()-before, len(rp.Dict))
	} else {
		fmt.Print(goy.FormatCorpus(rp))
		fmt.Printf("\n# Total: %d -> %d lexemes (%+d), %d words\n",
			before, rp.TotalLexemes(), rp.TotalLexemes()-before, len(rp.Dict))
	}
	return nil
}

func cmdExpand(args []string) error {
	fs := flag.NewFlagSet("expand", flag.ContinueOnError)
	corpusPath := fs.String("corpus", "corpus.goy", "input corpus .goy file")
	outPath := fs.String("out", "", "optional output .goy file")
	if err := fs.Parse(args); err != nil {
		return err
	}
	c, err := loadCorpusFile(*corpusPath)
	if err != nil {
		return err
	}
	exp, err := goy.ExpandAllToPrimitives(c)
	if err != nil {
		return err
	}
	if *outPath != "" {
		if err := saveCorpusFile(*outPath, exp); err != nil {
			return err
		}
		fmt.Printf("Expanded to primitives in %s (%d lexemes)\n", *outPath, exp.TotalLexemes())
	} else {
		fmt.Print(goy.FormatCorpus(exp))
		fmt.Printf("\n# Expanded total: %d lexemes\n", exp.TotalLexemes())
	}
	return nil
}
