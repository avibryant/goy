package goy

import (
	"fmt"
	"sort"
	"strings"
)

// WordStat summarizes a defined word's lexeme economics across the corpus.
type WordStat struct {
	Name        string
	Body        string
	BodyLexemes int
	DefCost     int // BodyLexemes + 3
	Uses        int
	NetSaved    int // exact lexeme increase if inlined & removed (>0 means profitable, <=0 means unprofitable)
}

// CountAllSymRefs counts total occurrences of every symbol across all dict definitions and solutions.
func CountAllSymRefs(c *Corpus) map[string]int {
	counts := make(map[string]int)
	var walk func(ns []Node)
	walk = func(ns []Node) {
		for _, n := range ns {
			if n.IsQuot {
				walk(n.Items)
			} else if n.Atom == AtomSym {
				counts[n.Sym]++
			}
		}
	}
	for _, w := range c.Dict {
		walk(w.Body)
	}
	for _, s := range c.Solutions {
		walk(s.Body)
	}
	return counts
}

// InlineWord substitutes a defined word's body into every call site and removes its definition.
func InlineWord(c *Corpus, target string) (*Corpus, error) {
	var targetBody []Node
	found := false
	for _, w := range c.Dict {
		if w.Name == target {
			targetBody = w.Body
			found = true
			break
		}
	}
	if !found {
		return nil, fmt.Errorf("word %q not found in dictionary", target)
	}

	var inlineSeq func(ns []Node) []Node
	inlineSeq = func(ns []Node) []Node {
		out := make([]Node, 0, len(ns))
		for _, n := range ns {
			if n.IsQuot {
				out = append(out, Node{IsQuot: true, Items: inlineSeq(n.Items)})
			} else if n.Atom == AtomSym && n.Sym == target {
				out = append(out, CloneNodes(targetBody)...)
			} else {
				out = append(out, n)
			}
		}
		return out
	}

	next := &Corpus{
		Dict:      make([]WordDef, 0, len(c.Dict)-1),
		Solutions: make([]Solution, len(c.Solutions)),
	}
	for _, w := range c.Dict {
		if w.Name == target {
			continue
		}
		next.Dict = append(next.Dict, WordDef{
			Name: w.Name,
			Body: inlineSeq(w.Body),
		})
	}
	for i, s := range c.Solutions {
		next.Solutions[i] = Solution{
			ProblemID: s.ProblemID,
			Body:      inlineSeq(s.Body),
		}
	}
	return next, nil
}

// ExpandAllToPrimitives inlines all dictionary definitions, returning an equivalent primitive-only corpus.
func ExpandAllToPrimitives(c *Corpus) (*Corpus, error) {
	curr := c.Clone()
	if err := curr.ValidateAndSortDAG(); err != nil {
		return nil, err
	}
	// Inline from leaves upward (or top-down; either works for a DAG).
	for len(curr.Dict) > 0 {
		name := curr.Dict[0].Name
		var err error
		curr, err = InlineWord(curr, name)
		if err != nil {
			return nil, err
		}
	}
	return curr, nil
}

// ComputeWordStats returns exact per-word usage and net lexeme contribution.
func ComputeWordStats(c *Corpus) []WordStat {
	refs := CountAllSymRefs(c)
	baseTotal := c.TotalLexemes()
	stats := make([]WordStat, 0, len(c.Dict))
	for _, w := range c.Dict {
		inlined, err := InlineWord(c, w.Name)
		net := 0
		if err == nil {
			net = inlined.TotalLexemes() - baseTotal
		}
		k := SeqLexemes(w.Body)
		stats = append(stats, WordStat{
			Name:        w.Name,
			Body:        FormatSeq(w.Body),
			BodyLexemes: k,
			DefCost:     k + 3,
			Uses:        refs[w.Name],
			NetSaved:    net,
		})
	}
	return stats
}

// PruneUnprofitable iteratively inlines and deletes any word whose NetSaved <= threshold (0 for zero-gain/losses, -1 for strict losses only).
func PruneUnprofitable(c *Corpus, maxNetSavedToPrune int) (*Corpus, []string) {
	curr := c.Clone()
	var pruned []string
	for {
		stats := ComputeWordStats(curr)
		bestIdx := -1
		worstNet := maxNetSavedToPrune + 1
		for i, st := range stats {
			if st.NetSaved <= maxNetSavedToPrune && st.NetSaved < worstNet {
				worstNet = st.NetSaved
				bestIdx = i
			}
		}
		if bestIdx == -1 {
			break
		}
		target := stats[bestIdx].Name
		next, err := InlineWord(curr, target)
		if err != nil {
			break
		}
		curr = next
		pruned = append(pruned, target)
	}
	return curr, pruned
}

// Candidate represents a deterministic compression opportunity discovered by AST mining.
type Candidate struct {
	ID          int
	Kind        string   // "span", "hole1", "hole2"
	Pattern     string   // human-readable pattern matched at call sites
	DefBody     []Node   // proposed word definition body
	DefBodyStr  string   // formatted DefBody
	DefCost     int      // 3 + SeqLexemes(DefBody)
	Occurrences int      // exact number of non-overlapping replacements performed
	Sites       []string // up to a few example locations ("@p01", ":foo", etc.)
	BeforeTotal int
	AfterTotal  int
	NetSaved    int // BeforeTotal - AfterTotal
	// Internal fields for deterministic application:
	spanNodes []Node
	holeA     []Node
	holeB     []Node
	holeC     []Node
}

const MaxSpanNodes = 24

// ApplyCandidate applies a Candidate to Corpus under the given new word name.
func ApplyCandidate(c *Corpus, cand Candidate, newName string) (*Corpus, error) {
	if IsAmbiguousLeadingDot(newName) {
		digits := newName[1:]
		return nil, fmt.Errorf("ambiguous leading-dot token %q: write \"0.%s\" for float literal, or \"..\" / \"._%s\" for tuple plumbing", newName, digits, digits)
	}
	if IsPrimitive(newName) {
		return nil, fmt.Errorf("%q is a base primitive", newName)
	}
	for _, w := range c.Dict {
		if w.Name == newName {
			return nil, fmt.Errorf("word %q already exists in dictionary", newName)
		}
	}
	switch cand.Kind {
	case "span":
		out, occ, _ := applySpanTransform(c, newName, cand.spanNodes)
		if occ == 0 {
			return nil, fmt.Errorf("pattern did not match any sites")
		}
		if err := out.ValidateAndSortDAG(); err != nil {
			return nil, err
		}
		return out, nil
	case "hole1":
		out, occ, _ := applyHole1Transform(c, newName, cand.holeA, cand.holeB)
		if occ == 0 {
			return nil, fmt.Errorf("hole1 pattern did not match any sites")
		}
		if err := out.ValidateAndSortDAG(); err != nil {
			return nil, err
		}
		return out, nil
	case "hole2":
		out, occ, _ := applyHole2Transform(c, newName, cand.holeB, cand.holeC)
		if occ == 0 {
			return nil, fmt.Errorf("hole2 pattern did not match any sites")
		}
		if err := out.ValidateAndSortDAG(); err != nil {
			return nil, err
		}
		return out, nil
	default:
		return nil, fmt.Errorf("unknown candidate kind %q", cand.Kind)
	}
}

// ExtractExplicitSpan extracts an explicitly provided Goy token sequence as `: newName span... ;`
// across all non-overlapping occurrences in the corpus.
func ExtractExplicitSpan(c *Corpus, newName string, spanSrc string) (*Corpus, int, error) {
	spanNodes, err := ParseSeq(spanSrc)
	if err != nil {
		return nil, 0, fmt.Errorf("invalid span %q: %w", spanSrc, err)
	}
	if len(spanNodes) == 0 {
		return nil, 0, fmt.Errorf("span cannot be empty")
	}
	if IsAmbiguousLeadingDot(newName) {
		digits := newName[1:]
		return nil, 0, fmt.Errorf("ambiguous leading-dot token %q: write \"0.%s\" for float literal, or \"..\" / \"._%s\" for tuple plumbing", newName, digits, digits)
	}
	if IsPrimitive(newName) {
		return nil, 0, fmt.Errorf("%q is a base primitive", newName)
	}
	for _, w := range c.Dict {
		if w.Name == newName {
			return nil, 0, fmt.Errorf("word %q already exists", newName)
		}
	}
	out, occ, _ := applySpanTransform(c, newName, spanNodes)
	if err := out.ValidateAndSortDAG(); err != nil {
		return nil, 0, err
	}
	return out, occ, nil
}

func applySpanTransform(c *Corpus, newName string, span []Node) (*Corpus, int, []string) {
	m := len(span)
	totalOcc := 0
	var sites []string
	seenSite := make(map[string]bool)

	recordSite := func(label string) {
		if !seenSite[label] && len(sites) < 6 {
			seenSite[label] = true
			sites = append(sites, label)
		}
	}

	var rewriteSeq func(seq []Node, label string) []Node
	rewriteSeq = func(seq []Node, label string) []Node {
		// Bottom-up: rewrite inside quotations first.
		step1 := make([]Node, len(seq))
		for i, n := range seq {
			if n.IsQuot {
				step1[i] = Node{IsQuot: true, Items: rewriteSeq(n.Items, label)}
			} else {
				step1[i] = n
			}
		}
		// Left-to-right non-overlapping replacement of `span`.
		out := make([]Node, 0, len(step1))
		i := 0
		for i < len(step1) {
			if i+m <= len(step1) && NodesEqual(step1[i:i+m], span) {
				out = append(out, SymNode(newName))
				totalOcc++
				recordSite(label)
				i += m
			} else {
				out = append(out, step1[i])
				i++
			}
		}
		return out
	}

	next := &Corpus{
		Dict:      make([]WordDef, 0, len(c.Dict)+1),
		Solutions: make([]Solution, len(c.Solutions)),
	}
	for _, w := range c.Dict {
		next.Dict = append(next.Dict, WordDef{
			Name: w.Name,
			Body: rewriteSeq(w.Body, ":"+w.Name),
		})
	}
	next.Dict = append(next.Dict, WordDef{
		Name: newName,
		Body: CloneNodes(span),
	})
	for idx, s := range c.Solutions {
		next.Solutions[idx] = Solution{
			ProblemID: s.ProblemID,
			Body:      rewriteSeq(s.Body, "@"+s.ProblemID),
		}
	}
	return next, totalOcc, sites
}

func applyHole1Transform(c *Corpus, newName string, A, B []Node) (*Corpus, int, []string) {
	return applyHole1TransformWithDip(c, newName, A, B, "dip")
}

func applyHole1TransformWithDip(c *Corpus, newName string, A, B []Node, dipSym string) (*Corpus, int, []string) {
	lenA := len(A)
	lenB := len(B)
	totalLen := lenA + 1 + lenB
	totalOcc := 0
	var sites []string
	seenSite := make(map[string]bool)

	recordSite := func(label string) {
		if !seenSite[label] && len(sites) < 6 {
			seenSite[label] = true
			sites = append(sites, label)
		}
	}

	var rewriteSeq func(seq []Node, label string) []Node
	rewriteSeq = func(seq []Node, label string) []Node {
		step1 := make([]Node, len(seq))
		for i, n := range seq {
			if n.IsQuot {
				step1[i] = Node{IsQuot: true, Items: rewriteSeq(n.Items, label)}
			} else {
				step1[i] = n
			}
		}
		out := make([]Node, 0, len(step1))
		i := 0
		for i < len(step1) {
			if i+totalLen <= len(step1) &&
				step1[i+lenA].IsQuot &&
				NodesEqual(step1[i:i+lenA], A) &&
				NodesEqual(step1[i+lenA+1:i+totalLen], B) {
				out = append(out, step1[i+lenA], SymNode(newName))
				totalOcc++
				recordSite(label)
				i += totalLen
			} else {
				out = append(out, step1[i])
				i++
			}
		}
		return out
	}

	defBody := make([]Node, 0, 2+lenB)
	defBody = append(defBody, QuotNode(A), SymNode(dipSym))
	defBody = append(defBody, CloneNodes(B)...)

	next := &Corpus{
		Dict:      make([]WordDef, 0, len(c.Dict)+1),
		Solutions: make([]Solution, len(c.Solutions)),
	}
	for _, w := range c.Dict {
		next.Dict = append(next.Dict, WordDef{
			Name: w.Name,
			Body: rewriteSeq(w.Body, ":"+w.Name),
		})
	}
	next.Dict = append(next.Dict, WordDef{
		Name: newName,
		Body: defBody,
	})
	for idx, s := range c.Solutions {
		next.Solutions[idx] = Solution{
			ProblemID: s.ProblemID,
			Body:      rewriteSeq(s.Body, "@"+s.ProblemID),
		}
	}
	return next, totalOcc, sites
}

func applyHole2Transform(c *Corpus, newName string, B, C []Node) (*Corpus, int, []string) {
	return applyHole2TransformWithDip(c, newName, B, C, "dip")
}

func applyHole2TransformWithDip(c *Corpus, newName string, B, C []Node, dipSym string) (*Corpus, int, []string) {
	lenB := len(B)
	lenC := len(C)
	totalLen := 1 + lenB + 1 + lenC
	totalOcc := 0
	var sites []string
	seenSite := make(map[string]bool)

	recordSite := func(label string) {
		if !seenSite[label] && len(sites) < 6 {
			seenSite[label] = true
			sites = append(sites, label)
		}
	}

	var rewriteSeq func(seq []Node, label string) []Node
	rewriteSeq = func(seq []Node, label string) []Node {
		step1 := make([]Node, len(seq))
		for i, n := range seq {
			if n.IsQuot {
				step1[i] = Node{IsQuot: true, Items: rewriteSeq(n.Items, label)}
			} else {
				step1[i] = n
			}
		}
		out := make([]Node, 0, len(step1))
		i := 0
		for i < len(step1) {
			q2Pos := i + 1 + lenB
			if i+totalLen <= len(step1) &&
				step1[i].IsQuot &&
				step1[q2Pos].IsQuot &&
				NodesEqual(step1[i+1:q2Pos], B) &&
				NodesEqual(step1[q2Pos+1:i+totalLen], C) {
				out = append(out, step1[i], step1[q2Pos], SymNode(newName))
				totalOcc++
				recordSite(label)
				i += totalLen
			} else {
				out = append(out, step1[i])
				i++
			}
		}
		return out
	}

	defBody := make([]Node, 0, 2+lenC)
	defBody = append(defBody, QuotNode(B), SymNode(dipSym))
	defBody = append(defBody, CloneNodes(C)...)

	next := &Corpus{
		Dict:      make([]WordDef, 0, len(c.Dict)+1),
		Solutions: make([]Solution, len(c.Solutions)),
	}
	for _, w := range c.Dict {
		next.Dict = append(next.Dict, WordDef{
			Name: w.Name,
			Body: rewriteSeq(w.Body, ":"+w.Name),
		})
	}
	next.Dict = append(next.Dict, WordDef{
		Name: newName,
		Body: defBody,
	})
	for idx, s := range c.Solutions {
		next.Solutions[idx] = Solution{
			ProblemID: s.ProblemID,
			Body:      rewriteSeq(s.Body, "@"+s.ProblemID),
		}
	}
	return next, totalOcc, sites
}

// MineCandidates searches the corpus for contiguous spans and 1-hole / 2-hole higher-order combinators
// that strictly reduce total lexeme count (or >= minNetSaved).
func MineCandidates(c *Corpus, minNetSaved int, limit int) []Candidate {
	beforeTotal := c.TotalLexemes()

	// Collect all AST sequences in corpus.
	var allSeqs [][]Node
	var gather func(seq []Node)
	gather = func(seq []Node) {
		if len(seq) > 0 {
			allSeqs = append(allSeqs, seq)
		}
		for _, n := range seq {
			if n.IsQuot {
				gather(n.Items)
			}
		}
	}
	for _, w := range c.Dict {
		gather(w.Body)
	}
	for _, s := range c.Solutions {
		gather(s.Body)
	}

	const tempName = "__cand_tmp__"
	var candidates []Candidate

	// 1. Contiguous spans
	type spanEntry struct {
		nodes []Node
		freq  int
		lex   int
	}
	spanMap := make(map[string]*spanEntry)
	for _, seq := range allSeqs {
		n := len(seq)
		for l := 0; l < n; l++ {
			maxR := l + MaxSpanNodes
			if maxR > n {
				maxR = n
			}
			for r := l + 1; r <= maxR; r++ {
				slice := seq[l:r]
				lex := SeqLexemes(slice)
				if lex < 2 {
					continue
				}
				key := SeqKey(slice)
				if e, ok := spanMap[key]; ok {
					e.freq++
				} else {
					spanMap[key] = &spanEntry{
						nodes: slice,
						freq:  1,
						lex:   lex,
					}
				}
			}
		}
	}

	spanList := make([]*spanEntry, 0, len(spanMap))
	for _, e := range spanMap {
		if e.freq < 2 {
			continue
		}
		maxPossible := e.freq*(e.lex-1) - (e.lex + 3)
		if maxPossible < minNetSaved {
			continue
		}
		spanList = append(spanList, e)
	}
	sort.Slice(spanList, func(i, j int) bool {
		mi := spanList[i].freq*(spanList[i].lex-1) - (spanList[i].lex + 3)
		mj := spanList[j].freq*(spanList[j].lex-1) - (spanList[j].lex + 3)
		if mi != mj {
			return mi > mj
		}
		return spanList[i].lex < spanList[j].lex
	})

	kthBestNet := func() int {
		if limit <= 0 || len(candidates) < limit {
			return minNetSaved
		}
		// Find the `limit`-th largest NetSaved among current candidates
		nets := make([]int, len(candidates))
		for i, cand := range candidates {
			nets[i] = cand.NetSaved
		}
		sort.Sort(sort.Reverse(sort.IntSlice(nets)))
		return nets[limit-1] + 1
	}

	cutoff := minNetSaved
	for _, e := range spanList {
		maxPossible := e.freq*(e.lex-1) - (e.lex + 3)
		if maxPossible < cutoff {
			break
		}
		sim, occ, sites := applySpanTransform(c, tempName, e.nodes)
		if occ < 2 {
			continue
		}
		afterTotal := sim.TotalLexemes()
		net := beforeTotal - afterTotal
		if net < cutoff {
			continue
		}
		if err := sim.ValidateAndSortDAG(); err != nil {
			continue
		}
		bodyStr := FormatSeq(e.nodes)
		candidates = append(candidates, Candidate{
			Kind:        "span",
			Pattern:     bodyStr,
			DefBody:     CloneNodes(e.nodes),
			DefBodyStr:  bodyStr,
			DefCost:     e.lex + 3,
			Occurrences: occ,
			Sites:       sites,
			BeforeTotal: beforeTotal,
			AfterTotal:  afterTotal,
			NetSaved:    net,
			spanNodes:   CloneNodes(e.nodes),
		})
		cutoff = kthBestNet()
	}

	// 2. 1-Quotation-Hole Combinators: A [Q] B -> [Q] comb  (: comb [ A ] dip B ;)
	type hole1Entry struct {
		A      []Node
		B      []Node
		freq   int
		qTypes map[string]bool
	}
	hole1Map := make(map[string]*hole1Entry)
	for _, seq := range allSeqs {
		n := len(seq)
		for qIdx := 1; qIdx < n-1; qIdx++ {
			if !seq[qIdx].IsQuot {
				continue
			}
			qKey := seq[qIdx].Key()
			minL := qIdx - 4
			if minL < 0 {
				minL = 0
			}
			maxR := qIdx + 1 + 4
			if maxR > n {
				maxR = n
			}
			for l := minL; l < qIdx; l++ {
				A := seq[l:qIdx]
				keyA := SeqKey(A)
				for r := qIdx + 2; r <= maxR; r++ {
					B := seq[qIdx+1 : r]
					tKey := keyA + "||" + SeqKey(B)
					if e, ok := hole1Map[tKey]; ok {
						e.freq++
						e.qTypes[qKey] = true
					} else {
						hole1Map[tKey] = &hole1Entry{
							A:      A,
							B:      B,
							freq:   1,
							qTypes: map[string]bool{qKey: true},
						}
					}
				}
			}
		}
	}

	for _, e := range hole1Map {
		if e.freq < 2 || len(e.qTypes) < 2 {
			continue
		}
		abLex := SeqLexemes(e.A) + SeqLexemes(e.B)
		defCost := abLex + 6 // ':', name, '[', A..., ']', 'dip', B..., ';'
		perSite := abLex - 1
		if perSite <= 0 || e.freq*perSite-defCost < cutoff {
			continue
		}
		sim, occ, sites := applyHole1Transform(c, tempName, e.A, e.B)
		if occ < 2 {
			continue
		}
		afterTotal := sim.TotalLexemes()
		net := beforeTotal - afterTotal
		if net < cutoff {
			continue
		}
		if err := sim.ValidateAndSortDAG(); err != nil {
			continue
		}
		defBody := make([]Node, 0, 2+len(e.B))
		defBody = append(defBody, QuotNode(e.A), SymNode("dip"))
		defBody = append(defBody, CloneNodes(e.B)...)
		defStr := FormatSeq(defBody)
		patStr := fmt.Sprintf("%s [Q] %s  ==>  [Q] <word>", FormatSeq(e.A), FormatSeq(e.B))
		candidates = append(candidates, Candidate{
			Kind:        "hole1",
			Pattern:     patStr,
			DefBody:     defBody,
			DefBodyStr:  defStr,
			DefCost:     defCost,
			Occurrences: occ,
			Sites:       sites,
			BeforeTotal: beforeTotal,
			AfterTotal:  afterTotal,
			NetSaved:    net,
			holeA:       CloneNodes(e.A),
			holeB:       CloneNodes(e.B),
		})
		cutoff = kthBestNet()
	}

	// 3. 2-Quotation-Hole Combinators: [Q1] B [Q2] C -> [Q1] [Q2] comb (: comb [ B ] dip C ;)
	type hole2Entry struct {
		B      []Node
		C      []Node
		freq   int
		qPairs map[string]bool
	}
	hole2Map := make(map[string]*hole2Entry)
	for _, seq := range allSeqs {
		n := len(seq)
		for q1 := 0; q1 < n-3; q1++ {
			if !seq[q1].IsQuot {
				continue
			}
			maxQ2 := q1 + 4
			if maxQ2 >= n-1 {
				maxQ2 = n - 2
			}
			for q2 := q1 + 2; q2 <= maxQ2; q2++ {
				if !seq[q2].IsQuot {
					continue
				}
				B := seq[q1+1 : q2]
				keyB := SeqKey(B)
				pairKey := seq[q1].Key() + "##" + seq[q2].Key()
				maxR := q2 + 1 + 3
				if maxR > n {
					maxR = n
				}
				for r := q2 + 2; r <= maxR; r++ {
					C := seq[q2+1 : r]
					tKey := keyB + "||" + SeqKey(C)
					if e, ok := hole2Map[tKey]; ok {
						e.freq++
						e.qPairs[pairKey] = true
					} else {
						hole2Map[tKey] = &hole2Entry{
							B:      B,
							C:      C,
							freq:   1,
							qPairs: map[string]bool{pairKey: true},
						}
					}
				}
			}
		}
	}

	for _, e := range hole2Map {
		if e.freq < 2 || len(e.qPairs) < 2 {
			continue
		}
		bcLex := SeqLexemes(e.B) + SeqLexemes(e.C)
		defCost := bcLex + 6
		perSite := bcLex - 1
		if perSite <= 0 || e.freq*perSite-defCost < cutoff {
			continue
		}
		sim, occ, sites := applyHole2Transform(c, tempName, e.B, e.C)
		if occ < 2 {
			continue
		}
		afterTotal := sim.TotalLexemes()
		net := beforeTotal - afterTotal
		if net < cutoff {
			continue
		}
		if err := sim.ValidateAndSortDAG(); err != nil {
			continue
		}
		defBody := make([]Node, 0, 2+len(e.C))
		defBody = append(defBody, QuotNode(e.B), SymNode("dip"))
		defBody = append(defBody, CloneNodes(e.C)...)
		defStr := FormatSeq(defBody)
		patStr := fmt.Sprintf("[Q1] %s [Q2] %s  ==>  [Q1] [Q2] <word>", FormatSeq(e.B), FormatSeq(e.C))
		candidates = append(candidates, Candidate{
			Kind:        "hole2",
			Pattern:     patStr,
			DefBody:     defBody,
			DefBodyStr:  defStr,
			DefCost:     defCost,
			Occurrences: occ,
			Sites:       sites,
			BeforeTotal: beforeTotal,
			AfterTotal:  afterTotal,
			NetSaved:    net,
			holeB:       CloneNodes(e.B),
			holeC:       CloneNodes(e.C),
		})
		cutoff = kthBestNet()
	}

	sort.Slice(candidates, func(i, j int) bool {
		if candidates[i].NetSaved != candidates[j].NetSaved {
			return candidates[i].NetSaved > candidates[j].NetSaved
		}
		if candidates[i].DefCost != candidates[j].DefCost {
			return candidates[i].DefCost < candidates[j].DefCost
		}
		if candidates[i].Kind != candidates[j].Kind {
			return candidates[i].Kind < candidates[j].Kind
		}
		return candidates[i].Pattern < candidates[j].Pattern
	})

	if limit > 0 && len(candidates) > limit {
		candidates = candidates[:limit]
	}
	for i := range candidates {
		candidates[i].ID = i + 1
	}
	return candidates
}

// GreedyRePair runs mechanical iterative AST compression until no strictly lexeme-saving candidate remains.
func GreedyRePair(c *Corpus, fromPrimitives bool, prefix string) (*Corpus, error) {
	if prefix == "" {
		prefix = "w"
	}
	var curr *Corpus
	var err error
	if fromPrimitives {
		curr, err = ExpandAllToPrimitives(c)
		if err != nil {
			return nil, err
		}
	} else {
		curr = c.Clone()
	}

	usedNames := make(map[string]bool)
	for _, w := range curr.Dict {
		usedNames[w.Name] = true
	}
	nextID := 1
	freshName := func() string {
		for {
			name := fmt.Sprintf("%s%d", prefix, nextID)
			nextID++
			if !usedNames[name] && !IsPrimitive(name) {
				usedNames[name] = true
				return name
			}
		}
	}

	for step := 0; step < 256; step++ {
		cands := MineCandidates(curr, 1, 1)
		if len(cands) == 0 {
			break
		}
		name := freshName()
		curr, err = ApplyCandidate(curr, cands[0], name)
		if err != nil {
			return nil, err
		}
		if (step+1)%32 == 0 {
			curr, _ = PruneUnprofitable(curr, 0)
		}
	}
	curr, _ = PruneUnprofitable(curr, 0)
	// Cleanly renumber auto-generated words w1, w2, ... in topological order if fromPrimitives.
	if fromPrimitives {
		curr = renumberAutoWords(curr, prefix)
	}
	return curr, nil
}

func renumberAutoWords(c *Corpus, prefix string) *Corpus {
	curr := c.Clone()
	_ = curr.ValidateAndSortDAG()
	rename := make(map[string]string, len(curr.Dict))
	for i, w := range curr.Dict {
		if strings.HasPrefix(w.Name, prefix) {
			rename[w.Name] = fmt.Sprintf("%s%d", prefix, i+1)
		}
	}
	var mapSeq func(ns []Node) []Node
	mapSeq = func(ns []Node) []Node {
		out := make([]Node, len(ns))
		for i, n := range ns {
			if n.IsQuot {
				out[i] = Node{IsQuot: true, Items: mapSeq(n.Items)}
			} else if n.Atom == AtomSym {
				if rn, ok := rename[n.Sym]; ok {
					out[i] = SymNode(rn)
				} else {
					out[i] = n
				}
			} else {
				out[i] = n
			}
		}
		return out
	}
	for i := range curr.Dict {
		if rn, ok := rename[curr.Dict[i].Name]; ok {
			curr.Dict[i].Name = rn
		}
		curr.Dict[i].Body = mapSeq(curr.Dict[i].Body)
	}
	for i := range curr.Solutions {
		curr.Solutions[i].Body = mapSeq(curr.Solutions[i].Body)
	}
	return curr
}
