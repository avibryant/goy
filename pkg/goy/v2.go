package goy

import (
	"fmt"
	"sort"
	"strings"
)

// V2UnitScale is the exact integer denominator for MDL v2 static costs:
// 20 units = 1.00, 1 unit = 0.05.
const V2UnitScale = 20

func UnitsToScore(units int) float64 {
	return float64(units) / float64(V2UnitScale)
}

var legacyToSigilMap = map[string]string{
	"dup":    "^",
	"drop":   "_",
	"swap":   "~",
	"dip":    `\`,
	"pair":   ",",
	"unpair": ".",
	"curry":  "'",
}

// IsRoutingSigil returns true iff sym is one of the 7 MDL v2 compile-time SymVal routing sigils.
func IsRoutingSigil(sym string) bool {
	switch sym {
	case "^", "_", "~", `\`, ",", ".", "'":
		return true
	}
	return false
}

// IsLegacyRoutingPrim returns true iff sym is one of the 7 v1 routing primitive names.
func IsLegacyRoutingPrim(sym string) bool {
	_, ok := legacyToSigilMap[sym]
	return ok
}

// LegacyToSigil maps a v1 routing primitive name ("dup".."curry") to its v2 ASCII sigil ("^".."'").
func LegacyToSigil(sym string) (string, bool) {
	s, ok := legacyToSigilMap[sym]
	return s, ok
}

// IsRoutingPrim returns true if sym is an allowed routing primitive under the given strictV2 mode.
func IsRoutingPrim(sym string, strictV2 bool) bool {
	if IsRoutingSigil(sym) {
		return true
	}
	return !strictV2 && IsLegacyRoutingPrim(sym)
}

// IsSigilChar returns true iff b is in the v2 sigil alphabet S = { '^', '_', '~', '\', ',', '.', '\'' }.
func IsSigilChar(b byte) bool {
	switch b {
	case '^', '_', '~', '\\', ',', '.', '\'':
		return true
	}
	return false
}

// IsSigilAndDigitOnly returns true iff name consists solely of characters in S U D
// with at least one character in S and 0 ASCII letters.
func IsSigilAndDigitOnly(name string) bool {
	if len(name) == 0 {
		return false
	}
	hasSigil := false
	for i := 0; i < len(name); i++ {
		b := name[i]
		if IsSigilChar(b) {
			hasSigil = true
		} else if b < '0' || b > '9' {
			return false
		}
	}
	return hasSigil
}

// IsValidPlumbingWordName returns true iff name is a legal user-defined pure-plumbing sigil+digit word name.
func IsValidPlumbingWordName(name string) bool {
	return IsSigilAndDigitOnly(name) && !IsAmbiguousLeadingDot(name) && !IsPrimitive(name)
}

// HasASCIILetter returns true iff name contains at least one ASCII letter ('a'-'z' or 'A'-'Z').
func HasASCIILetter(name string) bool {
	for i := 0; i < len(name); i++ {
		b := name[i]
		if (b >= 'a' && b <= 'z') || (b >= 'A' && b <= 'Z') {
			return true
		}
	}
	return false
}

// IsNodePurePlumbing checks whether a single AST node is pure-plumbing given plumbWords.
func IsNodePurePlumbing(n Node, plumbWords map[string]bool, strictV2 bool) bool {
	if n.IsQuot {
		return IsSeqPurePlumbing(n.Items, plumbWords, strictV2)
	}
	if n.Atom != AtomSym {
		return false
	}
	if isPlumb, isDict := plumbWords[n.Sym]; isDict {
		return isPlumb
	}
	return IsRoutingPrim(n.Sym, strictV2)
}

// IsSeqPurePlumbing checks whether every node in ns is strictly pure-plumbing.
func IsSeqPurePlumbing(ns []Node, plumbWords map[string]bool, strictV2 bool) bool {
	for _, n := range ns {
		if !IsNodePurePlumbing(n, plumbWords, strictV2) {
			return false
		}
	}
	return true
}

// ClassifyPlumbingWords inductively classifies every dictionary word in c as pure-plumbing (true)
// or compute-bearing (false) over the dictionary DAG.
func (c *Corpus) ClassifyPlumbingWords(strictV2 bool) map[string]bool {
	dictMap := make(map[string]WordDef, len(c.Dict))
	for _, w := range c.Dict {
		dictMap[w.Name] = w
	}
	state := make(map[string]int, len(c.Dict)) // 0=unvisited, 1=visiting, 2=done
	res := make(map[string]bool, len(c.Dict))

	var checkWord func(name string) bool
	var checkSeq func(ns []Node) bool
	checkSeq = func(ns []Node) bool {
		for _, n := range ns {
			if n.IsQuot {
				if !checkSeq(n.Items) {
					return false
				}
				continue
			}
			if n.Atom != AtomSym {
				return false
			}
			if _, isDef := dictMap[n.Sym]; isDef {
				if !checkWord(n.Sym) {
					return false
				}
				continue
			}
			if !IsRoutingPrim(n.Sym, strictV2) {
				return false
			}
		}
		return true
	}
	checkWord = func(name string) bool {
		if state[name] == 2 {
			return res[name]
		}
		if state[name] == 1 {
			return false
		}
		state[name] = 1
		ans := checkSeq(dictMap[name].Body)
		state[name] = 2
		res[name] = ans
		return ans
	}

	for _, w := range c.Dict {
		checkWord(w.Name)
	}
	return res
}

// ValidateStrictV2 enforces the full bidirectional MDL v2 sigil & naming contract:
//  1. Valid DAG & no compute inside sigil+digit word names.
//  2. Zero legacy v1 routing names (dup, drop, swap, dip, pair, unpair, curry) anywhere in the corpus.
//  3. Pure-plumbing dictionary words MUST have valid sigil+digit names (S U D, >=1 sigil, 0 letters, not ^\.[0-9]+$).
//  4. Compute-bearing dictionary words MUST contain at least one ASCII letter (a-z, A-Z).
func (c *Corpus) ValidateStrictV2() error {
	if err := c.ValidateAndSortDAG(); err != nil {
		return err
	}

	var checkNoLegacy func(ns []Node, where string) error
	checkNoLegacy = func(ns []Node, where string) error {
		for _, n := range ns {
			if n.IsQuot {
				if err := checkNoLegacy(n.Items, where); err != nil {
					return err
				}
				continue
			}
			if n.Atom == AtomSym {
				if sig, isLeg := LegacyToSigil(n.Sym); isLeg {
					return fmt.Errorf("strict-v2: legacy routing word %q in %s is disallowed (use sigil %q)", n.Sym, where, sig)
				}
			}
		}
		return nil
	}

	for _, w := range c.Dict {
		if sig, isLeg := LegacyToSigil(w.Name); isLeg {
			return fmt.Errorf("strict-v2: legacy routing word name %q is disallowed (use sigil %q)", w.Name, sig)
		}
		if err := checkNoLegacy(w.Body, fmt.Sprintf("word %q", w.Name)); err != nil {
			return err
		}
	}
	for _, s := range c.Solutions {
		if err := checkNoLegacy(s.Body, fmt.Sprintf("@%s", s.ProblemID)); err != nil {
			return err
		}
	}

	plumbMap := c.ClassifyPlumbingWords(true)
	for _, w := range c.Dict {
		if plumbMap[w.Name] {
			if !IsValidPlumbingWordName(w.Name) {
				return fmt.Errorf("strict-v2: pure-plumbing word %q must use a sigil+digit name (chars in {^ _ ~ \\ , . ' 0-9} with >=1 sigil and 0 letters)", w.Name)
			}
		} else {
			if !HasASCIILetter(w.Name) {
				return fmt.Errorf("strict-v2: compute word %q must contain at least one ASCII letter (a-z, A-Z)", w.Name)
			}
		}
	}
	return nil
}

// PrimV2CostUnits returns (computeUnits, plumbingUnits) for a base primitive token.
func PrimV2CostUnits(sym string, strictV2 bool) (int, int) {
	if IsRoutingPrim(sym, strictV2) {
		return 0, 1
	}
	switch sym {
	case "/", "%", "sqrt", "exp", "sin", "cos":
		return 60, 0
	case "while":
		return 80, 0
	case "map", "zip", "reduce", "branch", "filter", "fold":
		return 30, 0
	default:
		// Standard compute primitives (+ - * = < > not and or select rotate shift3d slice at length i, etc.)
		return 20, 0
	}
}

// NodeV2CostUnits returns (computeUnits, plumbingUnits) for a single AST node.
func NodeV2CostUnits(n Node, plumbWords map[string]bool, strictV2 bool) (int, int) {
	if n.IsQuot {
		cU, pU := SeqV2CostUnits(n.Items, plumbWords, strictV2)
		return cU, pU + 2 // '[' and ']' each cost 1 unit (0.05)
	}
	if n.Atom != AtomSym {
		// Numeric, bool, or string literal -> standard compute token (20 units = 1.00)
		return 20, 0
	}
	if isPlumb, isDict := plumbWords[n.Sym]; isDict {
		if isPlumb {
			return 0, 1
		}
		return 20, 0
	}
	return PrimV2CostUnits(n.Sym, strictV2)
}

// SeqV2CostUnits returns (computeUnits, plumbingUnits) for a slice of AST nodes.
func SeqV2CostUnits(ns []Node, plumbWords map[string]bool, strictV2 bool) (int, int) {
	cSum, pSum := 0, 0
	for _, n := range ns {
		cU, pU := NodeV2CostUnits(n, plumbWords, strictV2)
		cSum += cU
		pSum += pU
	}
	return cSum, pSum
}

// SeqV2TotalUnits returns total static units (computeUnits + plumbingUnits) for a slice of AST nodes.
func SeqV2TotalUnits(ns []Node, plumbWords map[string]bool, strictV2 bool) int {
	cU, pU := SeqV2CostUnits(ns, plumbWords, strictV2)
	return cU + pU
}

// CorpusV2Ledger holds the exact two-tier MDL v2 static cost breakdown in integer twentieth-units (20 units = 1.00).
type CorpusV2Ledger struct {
	DictCompUnits   int
	DictPlumbUnits  int
	EntryCompUnits  int
	EntryPlumbUnits int
	ComputeUnits    int
	PlumbingUnits   int // equals exact number of plumbing tokens (including ':' name ';' on [plumb] defs and '[' ']')
	StaticUnits     int
	PlumbWords      int
	CompWords       int
	EntryUnitsByID  map[string]int
}

func (l CorpusV2Ledger) DictUnits() int   { return l.DictCompUnits + l.DictPlumbUnits }
func (l CorpusV2Ledger) EntryUnits() int  { return l.EntryCompUnits + l.EntryPlumbUnits }
func (l CorpusV2Ledger) LDict() float64   { return UnitsToScore(l.DictUnits()) }
func (l CorpusV2Ledger) LEntry() float64  { return UnitsToScore(l.EntryUnits()) }
func (l CorpusV2Ledger) LCompute() float64  { return UnitsToScore(l.ComputeUnits) }
func (l CorpusV2Ledger) LPlumbing() float64 { return UnitsToScore(l.PlumbingUnits) }
func (l CorpusV2Ledger) LStatic() float64   { return UnitsToScore(l.StaticUnits) }

// ComputeV2Ledger computes the exact MDL v2 static cost ledger of c.
func (c *Corpus) ComputeV2Ledger(strictV2 bool) CorpusV2Ledger {
	plumbMap := c.ClassifyPlumbingWords(strictV2)
	led := CorpusV2Ledger{
		EntryUnitsByID: make(map[string]int, len(c.Solutions)),
	}
	for _, w := range c.Dict {
		cU, pU := SeqV2CostUnits(w.Body, plumbMap, strictV2)
		if plumbMap[w.Name] {
			led.PlumbWords++
			pU += 3 // +0.15 pure-plumbing word framing
		} else {
			led.CompWords++
			cU += 40 // +2.00 compute word framing
		}
		led.DictCompUnits += cU
		led.DictPlumbUnits += pU
	}
	for _, s := range c.Solutions {
		cU, pU := SeqV2CostUnits(s.Body, plumbMap, strictV2)
		cU += 20 // +1.00 entrypoint framing
		led.EntryCompUnits += cU
		led.EntryPlumbUnits += pU
		led.EntryUnitsByID[s.ProblemID] = cU + pU
	}
	led.ComputeUnits = led.DictCompUnits + led.EntryCompUnits
	led.PlumbingUnits = led.DictPlumbUnits + led.EntryPlumbUnits
	led.StaticUnits = led.ComputeUnits + led.PlumbingUnits
	return led
}

// TotalV2Units returns the exact total MDL v2 static units (20 units = 1.00) for c.
func (c *Corpus) TotalV2Units(strictV2 bool) int {
	return c.ComputeV2Ledger(strictV2).StaticUnits
}

// WordStatV2 summarizes a defined word's v1 and MDL v2 economics across the corpus.
type WordStatV2 struct {
	Name          string
	IsPlumbing    bool
	Tag           string // "[plumb]" or "[comp]"
	Body          string
	Uses          int
	V1DefCost     int
	V1NetSaved    int
	BodyUnits     int
	DefCostUnits  int
	NetSavedUnits int
}

func (w WordStatV2) DefCost() float64  { return UnitsToScore(w.DefCostUnits) }
func (w WordStatV2) NetSaved() float64 { return UnitsToScore(w.NetSavedUnits) }

// ComputeWordStatsV2 returns per-word usage, classification ([plumb] vs [comp]), and exact v1 & v2 NetSaved.
func ComputeWordStatsV2(c *Corpus, strictV2 bool) []WordStatV2 {
	refs := CountAllSymRefs(c)
	plumbMap := c.ClassifyPlumbingWords(strictV2)
	baseV1 := c.TotalLexemes()
	baseV2 := c.TotalV2Units(strictV2)
	stats := make([]WordStatV2, 0, len(c.Dict))

	for _, w := range c.Dict {
		isPlumb := plumbMap[w.Name]
		tag := "[comp]"
		frameU := 40
		if isPlumb {
			tag = "[plumb]"
			frameU = 3
		}
		bodyU := SeqV2TotalUnits(w.Body, plumbMap, strictV2)
		inlined, err := InlineWord(c, w.Name)
		netV1, netV2 := 0, 0
		if err == nil {
			netV1 = inlined.TotalLexemes() - baseV1
			netV2 = inlined.TotalV2Units(strictV2) - baseV2
		}
		k := SeqLexemes(w.Body)
		stats = append(stats, WordStatV2{
			Name:          w.Name,
			IsPlumbing:    isPlumb,
			Tag:           tag,
			Body:          FormatSeq(w.Body),
			Uses:          refs[w.Name],
			V1DefCost:     k + 3,
			V1NetSaved:    netV1,
			BodyUnits:     bodyU,
			DefCostUnits:  bodyU + frameU,
			NetSavedUnits: netV2,
		})
	}
	return stats
}

// PruneUnprofitableV2 iteratively inlines and deletes any word whose v2 NetSavedUnits <= maxNetUnitsToPrune (0 for <= 0.00).
func PruneUnprofitableV2(c *Corpus, maxNetUnitsToPrune int, strictV2 bool) (*Corpus, []string) {
	curr := c.Clone()
	var pruned []string
	for {
		stats := ComputeWordStatsV2(curr, strictV2)
		bestIdx := -1
		worstNet := maxNetUnitsToPrune + 1
		for i, st := range stats {
			if st.NetSavedUnits <= maxNetUnitsToPrune && st.NetSavedUnits < worstNet {
				worstNet = st.NetSavedUnits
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

// CandidateV2 represents a deterministic MDL v2 compression opportunity discovered by AST mining.
type CandidateV2 struct {
	ID            int
	Kind          string // "span", "hole1", "hole2"
	IsPlumbing    bool
	Tag           string // "[plumb]" or "[comp]"
	SuggestedName string // e.g. "~1" for [plumb] or "w1" for [comp]
	Pattern       string
	DefBody       []Node
	DefBodyStr    string
	DefCostUnits  int
	Occurrences   int
	Sites         []string
	BeforeUnits   int
	AfterUnits    int
	NetSavedUnits int

	spanNodes []Node
	holeA     []Node
	holeB     []Node
	holeC     []Node
}

func (c CandidateV2) DefCost() float64  { return UnitsToScore(c.DefCostUnits) }
func (c CandidateV2) NetSaved() float64 { return UnitsToScore(c.NetSavedUnits) }

// ApplyCandidateV2 applies a v2 candidate under newName and validates DAG (plus ValidateStrictV2 when strictV2 is set).
func ApplyCandidateV2(c *Corpus, cand CandidateV2, newName string, strictV2 bool) (*Corpus, error) {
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
	var out *Corpus
	var occ int
	switch cand.Kind {
	case "span":
		out, occ, _ = applySpanTransform(c, newName, cand.spanNodes)
	case "hole1":
		out, occ, _ = applyHole1TransformWithDip(c, newName, cand.holeA, cand.holeB, `\`)
	case "hole2":
		out, occ, _ = applyHole2TransformWithDip(c, newName, cand.holeB, cand.holeC, `\`)
	default:
		return nil, fmt.Errorf("unknown candidate kind %q", cand.Kind)
	}
	if occ == 0 {
		return nil, fmt.Errorf("%s pattern did not match any sites", cand.Kind)
	}
	if strictV2 {
		if err := out.ValidateStrictV2(); err != nil {
			return nil, err
		}
	} else {
		if err := out.ValidateAndSortDAG(); err != nil {
			return nil, err
		}
	}
	return out, nil
}

// MineCandidatesV2 mines contiguous spans and 1-hole / 2-hole higher-order combinators ranked by exact MDL v2 L_static savings.
func MineCandidatesV2(c *Corpus, minNetUnits int, limit int, strictV2 bool) []CandidateV2 {
	beforeUnits := c.TotalV2Units(strictV2)
	plumbMap := c.ClassifyPlumbingWords(strictV2)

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

	existingNames := make(map[string]bool, len(c.Dict))
	for _, w := range c.Dict {
		existingNames[w.Name] = true
	}
	tempPlumbName := "~999999"
	for n := 999999; existingNames[tempPlumbName]; n++ {
		tempPlumbName = fmt.Sprintf("~%d", n)
	}
	tempCompName := "__cand_v2_tmp__"
	for n := 1; existingNames[tempCompName]; n++ {
		tempCompName = fmt.Sprintf("__cand_v2_tmp_%d__", n)
	}

	var candidates []CandidateV2

	kthBestNet := func() int {
		if limit <= 0 || len(candidates) < limit {
			return minNetUnits
		}
		nets := make([]int, len(candidates))
		for i, cand := range candidates {
			nets[i] = cand.NetSavedUnits
		}
		sort.Sort(sort.Reverse(sort.IntSlice(nets)))
		return nets[limit-1] + 1
	}

	// 1. Contiguous spans
	type spanEntryV2 struct {
		nodes      []Node
		freq       int
		units      int
		isPlumb    bool
		maxPossU   int
		defCostU   int
	}
	spanMap := make(map[string]*spanEntryV2)
	for _, seq := range allSeqs {
		n := len(seq)
		for l := 0; l < n; l++ {
			maxR := l + MaxSpanNodes
			if maxR > n {
				maxR = n
			}
			for r := l + 1; r <= maxR; r++ {
				slice := seq[l:r]
				if SeqLexemes(slice) < 2 {
					continue
				}
				key := SeqKey(slice)
				if e, ok := spanMap[key]; ok {
					e.freq++
				} else {
					isP := IsSeqPurePlumbing(slice, plumbMap, strictV2)
					u := SeqV2TotalUnits(slice, plumbMap, strictV2)
					spanMap[key] = &spanEntryV2{
						nodes:   slice,
						freq:    1,
						units:   u,
						isPlumb: isP,
					}
				}
			}
		}
	}

	spanList := make([]*spanEntryV2, 0, len(spanMap))
	for _, e := range spanMap {
		if e.freq < 2 {
			continue
		}
		callU, frameU := 20, 40
		if e.isPlumb {
			callU, frameU = 1, 3
		}
		perSite := e.units - callU
		if perSite <= 0 {
			continue
		}
		e.defCostU = e.units + frameU
		e.maxPossU = e.freq*perSite - e.defCostU
		if e.maxPossU < minNetUnits {
			continue
		}
		spanList = append(spanList, e)
	}
	sort.Slice(spanList, func(i, j int) bool {
		if spanList[i].maxPossU != spanList[j].maxPossU {
			return spanList[i].maxPossU > spanList[j].maxPossU
		}
		return spanList[i].defCostU < spanList[j].defCostU
	})

	cutoff := minNetUnits
	for _, e := range spanList {
		if e.maxPossU < cutoff {
			break
		}
		tmpName := tempCompName
		tag := "[comp]"
		if e.isPlumb {
			tmpName = tempPlumbName
			tag = "[plumb]"
		}
		sim, occ, sites := applySpanTransform(c, tmpName, e.nodes)
		if occ < 2 {
			continue
		}
		afterUnits := sim.TotalV2Units(strictV2)
		net := beforeUnits - afterUnits
		if net < cutoff {
			continue
		}
		if err := sim.ValidateAndSortDAG(); err != nil {
			continue
		}
		bodyStr := FormatSeq(e.nodes)
		candidates = append(candidates, CandidateV2{
			Kind:          "span",
			IsPlumbing:    e.isPlumb,
			Tag:           tag,
			Pattern:       bodyStr,
			DefBody:       CloneNodes(e.nodes),
			DefBodyStr:    bodyStr,
			DefCostUnits:  e.defCostU,
			Occurrences:   occ,
			Sites:         sites,
			BeforeUnits:   beforeUnits,
			AfterUnits:    afterUnits,
			NetSavedUnits: net,
			spanNodes:     CloneNodes(e.nodes),
		})
		cutoff = kthBestNet()
	}

	// 2. 1-Quotation-Hole Combinators: A [Q] B -> [Q] comb (: comb [ A ] \ B ;)
	type hole1EntryV2 struct {
		A      []Node
		B      []Node
		freq   int
		qTypes map[string]bool
	}
	hole1Map := make(map[string]*hole1EntryV2)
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
						hole1Map[tKey] = &hole1EntryV2{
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
		isP := IsSeqPurePlumbing(e.A, plumbMap, strictV2) && IsSeqPurePlumbing(e.B, plumbMap, strictV2)
		abUnits := SeqV2TotalUnits(e.A, plumbMap, strictV2) + SeqV2TotalUnits(e.B, plumbMap, strictV2)
		callU, frameU := 20, 40
		tmpName, tag := tempCompName, "[comp]"
		if isP {
			callU, frameU = 1, 3
			tmpName, tag = tempPlumbName, "[plumb]"
		}
		// defBody is `[ A ] \ B`, which adds '[', ']', '\' = 3 plumbing units to abUnits
		defCostU := abUnits + 3 + frameU
		perSite := abUnits - callU
		if perSite <= 0 || e.freq*perSite-defCostU < cutoff {
			continue
		}
		sim, occ, sites := applyHole1TransformWithDip(c, tmpName, e.A, e.B, `\`)
		if occ < 2 {
			continue
		}
		afterUnits := sim.TotalV2Units(strictV2)
		net := beforeUnits - afterUnits
		if net < cutoff {
			continue
		}
		if err := sim.ValidateAndSortDAG(); err != nil {
			continue
		}
		defBody := make([]Node, 0, 2+len(e.B))
		defBody = append(defBody, QuotNode(e.A), SymNode(`\`))
		defBody = append(defBody, CloneNodes(e.B)...)
		defStr := FormatSeq(defBody)
		patStr := fmt.Sprintf("%s [Q] %s  ==>  [Q] <word>", FormatSeq(e.A), FormatSeq(e.B))
		candidates = append(candidates, CandidateV2{
			Kind:          "hole1",
			IsPlumbing:    isP,
			Tag:           tag,
			Pattern:       patStr,
			DefBody:       defBody,
			DefBodyStr:    defStr,
			DefCostUnits:  defCostU,
			Occurrences:   occ,
			Sites:         sites,
			BeforeUnits:   beforeUnits,
			AfterUnits:    afterUnits,
			NetSavedUnits: net,
			holeA:         CloneNodes(e.A),
			holeB:         CloneNodes(e.B),
		})
		cutoff = kthBestNet()
	}

	// 3. 2-Quotation-Hole Combinators: [Q1] B [Q2] C -> [Q1] [Q2] comb (: comb [ B ] \ C ;)
	type hole2EntryV2 struct {
		B      []Node
		C      []Node
		freq   int
		qPairs map[string]bool
	}
	hole2Map := make(map[string]*hole2EntryV2)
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
						hole2Map[tKey] = &hole2EntryV2{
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
		isP := IsSeqPurePlumbing(e.B, plumbMap, strictV2) && IsSeqPurePlumbing(e.C, plumbMap, strictV2)
		bcUnits := SeqV2TotalUnits(e.B, plumbMap, strictV2) + SeqV2TotalUnits(e.C, plumbMap, strictV2)
		callU, frameU := 20, 40
		tmpName, tag := tempCompName, "[comp]"
		if isP {
			callU, frameU = 1, 3
			tmpName, tag = tempPlumbName, "[plumb]"
		}
		defCostU := bcUnits + 3 + frameU
		perSite := bcUnits - callU
		if perSite <= 0 || e.freq*perSite-defCostU < cutoff {
			continue
		}
		sim, occ, sites := applyHole2TransformWithDip(c, tmpName, e.B, e.C, `\`)
		if occ < 2 {
			continue
		}
		afterUnits := sim.TotalV2Units(strictV2)
		net := beforeUnits - afterUnits
		if net < cutoff {
			continue
		}
		if err := sim.ValidateAndSortDAG(); err != nil {
			continue
		}
		defBody := make([]Node, 0, 2+len(e.C))
		defBody = append(defBody, QuotNode(e.B), SymNode(`\`))
		defBody = append(defBody, CloneNodes(e.C)...)
		defStr := FormatSeq(defBody)
		patStr := fmt.Sprintf("[Q1] %s [Q2] %s  ==>  [Q1] [Q2] <word>", FormatSeq(e.B), FormatSeq(e.C))
		candidates = append(candidates, CandidateV2{
			Kind:          "hole2",
			IsPlumbing:    isP,
			Tag:           tag,
			Pattern:       patStr,
			DefBody:       defBody,
			DefBodyStr:    defStr,
			DefCostUnits:  defCostU,
			Occurrences:   occ,
			Sites:         sites,
			BeforeUnits:   beforeUnits,
			AfterUnits:    afterUnits,
			NetSavedUnits: net,
			holeB:         CloneNodes(e.B),
			holeC:         CloneNodes(e.C),
		})
		cutoff = kthBestNet()
	}

	sort.Slice(candidates, func(i, j int) bool {
		if candidates[i].NetSavedUnits != candidates[j].NetSavedUnits {
			return candidates[i].NetSavedUnits > candidates[j].NetSavedUnits
		}
		if candidates[i].DefCostUnits != candidates[j].DefCostUnits {
			return candidates[i].DefCostUnits < candidates[j].DefCostUnits
		}
		if candidates[i].Kind != candidates[j].Kind {
			return candidates[i].Kind < candidates[j].Kind
		}
		return candidates[i].Pattern < candidates[j].Pattern
	})

	if limit > 0 && len(candidates) > limit {
		candidates = candidates[:limit]
	}

	nextPlumbID := 1
	nextCompID := 1
	usedSuggest := make(map[string]bool, len(existingNames)+len(candidates))
	for k := range existingNames {
		usedSuggest[k] = true
	}
	for i := range candidates {
		candidates[i].ID = i + 1
		if candidates[i].IsPlumbing {
			for {
				nm := fmt.Sprintf("~%d", nextPlumbID)
				nextPlumbID++
				if !usedSuggest[nm] && IsValidPlumbingWordName(nm) {
					usedSuggest[nm] = true
					candidates[i].SuggestedName = nm
					break
				}
			}
		} else {
			for {
				nm := fmt.Sprintf("w%d", nextCompID)
				nextCompID++
				if !usedSuggest[nm] && !IsPrimitive(nm) {
					usedSuggest[nm] = true
					candidates[i].SuggestedName = nm
					break
				}
			}
		}
	}
	return candidates
}

// GreedyRePairV2 runs iterative MDL v2 AST compression until no candidate strictly reduces L_static (NetSavedUnits >= 1).
func GreedyRePairV2(c *Corpus, fromPrimitives bool, strictV2 bool) (*Corpus, error) {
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
	nextPlumb := 1
	nextComp := 1
	freshName := func(isPlumb bool) string {
		if isPlumb {
			for {
				nm := fmt.Sprintf("~%d", nextPlumb)
				nextPlumb++
				if !usedNames[nm] && IsValidPlumbingWordName(nm) {
					usedNames[nm] = true
					return nm
				}
			}
		}
		for {
			nm := fmt.Sprintf("w%d", nextComp)
			nextComp++
			if !usedNames[nm] && !IsPrimitive(nm) {
				usedNames[nm] = true
				return nm
			}
		}
	}

	for step := 0; step < 256; step++ {
		cands := MineCandidatesV2(curr, 1, 1, strictV2)
		if len(cands) == 0 {
			break
		}
		nm := freshName(cands[0].IsPlumbing)
		curr, err = ApplyCandidateV2(curr, cands[0], nm, strictV2)
		if err != nil {
			return nil, err
		}
		if (step+1)%32 == 0 {
			curr, _ = PruneUnprofitableV2(curr, 0, strictV2)
		}
	}
	curr, _ = PruneUnprofitableV2(curr, 0, strictV2)
	return curr, nil
}

// canonicalPlumbingMnemonics maps common canonical v2 pure-plumbing bodies to concise sigil mnemonics.
var canonicalPlumbingMnemonics = map[string]string{
	`[ ^ ] \ ~`:          `~^`,   // over
	`~ _`:                `~_`,   // nip
	`^ [ ~ ] \`:          `^~`,   // tuck (form 1)
	`~ ~^`:               `^~`,   // tuck (form 2)
	`[ ~ ] \ ~`:          `\~~`,  // rot
	`~ [ ~ ] \`:          `~\~`,  // unrot / -rot
	`~^ ~^`:              `^2`,   // 2dup
	`. _`:                `._`,   // fst
	`. ~ _`:              `.~_`,  // snd
	`. ~_`:               `.~_`,  // snd (via nip)
	`, ,`:                `,,`,   // pack3 / pair2
	`. .`:                `..`,   // unpack3 / unpair2
	`, , ,`:              `,,,`,  // pack4
	`. . .`:              `...`,  // unpack4
	`[ ~ ] \`:            `\~`,   // swap_under / swd
	`\ ~`:                `~\`,   // dip_swap / ds
	`[ ^ ] \`:            `\^`,   // dup_under
	`[ , ] \`:            `\,`,   // pair_under / pd
	`[ . ] \`:            `\.`,   // unpair_under
	`[ _ ] \`:            `\_`,   // drop_under
	`~ ^`:                `~^1`,  // swap_dup
	`[ . ] \ . [ ~ ] \`:  `..~`,  // unpair2 / unpack2_head
	`[ . ] \ . \~`:       `..~`,  // unpair2 (via swd)
	`[ . ~ ] \ ,,`:       `.~,,`, // j4
	`.. [ , ] \`:         `..,`,  // unpack_geom / s21
	`.. \,`:              `..,`,  // s21 (via pd)
}

// MigrateCorpusV2 deterministically migrates any v1 or mixed Goya/Goy corpus into a strict MDL v2 corpus:
//  1. Rewrites dup -> ^, drop -> _, swap -> ~, dip -> \, pair -> ,, unpair -> ., curry -> ' across the AST.
//  2. Classifies all dictionary words in topological order.
//  3. Renames any pure-plumbing word whose name has letters (or invalid sigil form) to a deterministic
//     canonical sigil+digit mnemonic (or ~1, ~2, ... fallback avoiding collisions).
//  4. Renames any compute word lacking an ASCII letter to w1, w2, ... avoiding collisions.
//  5. Validates that ValidateStrictV2 passes cleanly.
func MigrateCorpusV2(c *Corpus) (*Corpus, map[string]string, error) {
	curr := c.Clone()
	if err := curr.ValidateAndSortDAG(); err != nil {
		return nil, nil, err
	}

	dictNames := make(map[string]bool, len(curr.Dict))
	for _, w := range curr.Dict {
		dictNames[w.Name] = true
	}

	// Step 1: Rewrite legacy routing primitives to v2 ASCII sigils across all bodies.
	var rewriteLegacySeq func(ns []Node) []Node
	rewriteLegacySeq = func(ns []Node) []Node {
		out := make([]Node, len(ns))
		for i, n := range ns {
			if n.IsQuot {
				out[i] = Node{IsQuot: true, Items: rewriteLegacySeq(n.Items)}
			} else if n.Atom == AtomSym && !dictNames[n.Sym] {
				if sig, ok := LegacyToSigil(n.Sym); ok && IsPrimitive(sig) {
					out[i] = SymNode(sig)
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
		curr.Dict[i].Body = rewriteLegacySeq(curr.Dict[i].Body)
	}
	for i := range curr.Solutions {
		curr.Solutions[i].Body = rewriteLegacySeq(curr.Solutions[i].Body)
	}

	// Step 2: Classify pure-plumbing words in topological order under strict-v2 sigil rules.
	plumbMap := curr.ClassifyPlumbingWords(true)

	// Reserve names of words that already satisfy strict-v2 naming without changes.
	reserved := make(map[string]bool, len(curr.Dict))
	for _, w := range curr.Dict {
		if plumbMap[w.Name] {
			if IsValidPlumbingWordName(w.Name) {
				reserved[w.Name] = true
			}
		} else {
			if HasASCIILetter(w.Name) && !IsLegacyRoutingPrim(w.Name) && !IsPrimitive(w.Name) {
				reserved[w.Name] = true
			}
		}
	}

	renameMap := make(map[string]string)
	var applyRenameSeq func(ns []Node) []Node
	applyRenameSeq = func(ns []Node) []Node {
		out := make([]Node, len(ns))
		for i, n := range ns {
			if n.IsQuot {
				out[i] = Node{IsQuot: true, Items: applyRenameSeq(n.Items)}
			} else if n.Atom == AtomSym {
				if rn, ok := renameMap[n.Sym]; ok {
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

	nextPlumbFallback := 1
	nextCompFallback := 1

	pickPlumbName := func(bodyStr string) string {
		if mnem, ok := canonicalPlumbingMnemonics[bodyStr]; ok {
			if !reserved[mnem] && IsValidPlumbingWordName(mnem) {
				return mnem
			}
			for k := 2; k < 100; k++ {
				cand := fmt.Sprintf("%s%d", mnem, k)
				if !reserved[cand] && IsValidPlumbingWordName(cand) {
					return cand
				}
			}
		}
		// Try compact sigil signature from body tokens (up to 4 chars) if valid and free.
		compact := deriveCompactSigilName(bodyStr)
		if compact != "" && !reserved[compact] && IsValidPlumbingWordName(compact) {
			return compact
		}
		for {
			cand := fmt.Sprintf("~%d", nextPlumbFallback)
			nextPlumbFallback++
			if !reserved[cand] && IsValidPlumbingWordName(cand) {
				return cand
			}
		}
	}

	pickCompName := func() string {
		for {
			cand := fmt.Sprintf("w%d", nextCompFallback)
			nextCompFallback++
			if !reserved[cand] && !IsPrimitive(cand) {
				return cand
			}
		}
	}

	// Step 3: Walk dictionary in topological order, updating dependencies first and assigning valid v2 names.
	for i := range curr.Dict {
		curr.Dict[i].Body = applyRenameSeq(curr.Dict[i].Body)
		oldName := curr.Dict[i].Name
		if plumbMap[oldName] {
			if !IsValidPlumbingWordName(oldName) {
				newName := pickPlumbName(FormatSeq(curr.Dict[i].Body))
				reserved[newName] = true
				renameMap[oldName] = newName
				curr.Dict[i].Name = newName
			}
		} else {
			if !HasASCIILetter(oldName) || IsLegacyRoutingPrim(oldName) || IsPrimitive(oldName) {
				newName := pickCompName()
				reserved[newName] = true
				renameMap[oldName] = newName
				curr.Dict[i].Name = newName
			}
		}
	}

	// Step 4: Update entrypoint bodies with renamed words.
	for i := range curr.Solutions {
		curr.Solutions[i].Body = applyRenameSeq(curr.Solutions[i].Body)
	}

	if err := curr.ValidateStrictV2(); err != nil {
		return nil, nil, fmt.Errorf("migrate-v2 post-check failed: %w", err)
	}
	return curr, renameMap, nil
}

func deriveCompactSigilName(bodyStr string) string {
	var sb strings.Builder
	for i := 0; i < len(bodyStr); i++ {
		b := bodyStr[i]
		if IsSigilChar(b) || (b >= '0' && b <= '9') {
			sb.WriteByte(b)
			if sb.Len() > 4 {
				return ""
			}
		}
	}
	s := sb.String()
	if len(s) < 2 || !IsValidPlumbingWordName(s) {
		return ""
	}
	return s
}
