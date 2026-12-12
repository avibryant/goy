package goy

import (
	"fmt"
	"sort"
	"strconv"
	"strings"
	"unicode"
)

// AtomKind classifies atomic AST nodes.
type AtomKind int

const (
	AtomSym AtomKind = iota
	AtomInt
	AtomFloat
	AtomBool
	AtomStr
)

// Node represents a single AST element in a sequence: either an atomic token (1 lexeme)
// or a bracketed quotation/list [ ... ] (2 + inner lexemes).
type Node struct {
	IsQuot bool
	Atom   AtomKind
	Sym    string
	Int    int64
	Float  float64
	Bool   bool
	Str    string
	Items  []Node
}

func SymNode(s string) Node     { return Node{Atom: AtomSym, Sym: s} }
func IntNode(n int64) Node      { return Node{Atom: AtomInt, Int: n} }
func FloatNode(f float64) Node  { return Node{Atom: AtomFloat, Float: f} }
func BoolNode(b bool) Node      { return Node{Atom: AtomBool, Bool: b} }
func StrNode(s string) Node     { return Node{Atom: AtomStr, Str: s} }
func QuotNode(ns []Node) Node {
	cp := make([]Node, len(ns))
	for i := range ns {
		cp[i] = ns[i].Clone()
	}
	return Node{IsQuot: true, Items: cp}
}

func (n Node) Clone() Node {
	if !n.IsQuot {
		return n
	}
	cp := make([]Node, len(n.Items))
	for i := range n.Items {
		cp[i] = n.Items[i].Clone()
	}
	return Node{IsQuot: true, Items: cp}
}

func CloneNodes(ns []Node) []Node {
	cp := make([]Node, len(ns))
	for i := range ns {
		cp[i] = ns[i].Clone()
	}
	return cp
}

// Lexemes returns the exact lexeme count of a single AST node.
// Every word, literal, '[', and ']' counts as 1 lexeme.
func (n Node) Lexemes() int {
	if !n.IsQuot {
		return 1
	}
	sum := 2 // '[' and ']'
	for _, item := range n.Items {
		sum += item.Lexemes()
	}
	return sum
}

// SeqLexemes returns the exact lexeme count of a sequence of AST nodes.
func SeqLexemes(ns []Node) int {
	sum := 0
	for _, n := range ns {
		sum += n.Lexemes()
	}
	return sum
}

// Key produces a canonical structural string representation of a Node for hashing/equality.
func (n Node) Key() string {
	var sb strings.Builder
	n.writeKey(&sb)
	return sb.String()
}

func (n Node) writeKey(sb *strings.Builder) {
	if !n.IsQuot {
		switch n.Atom {
		case AtomSym:
			sb.WriteString("S:")
			sb.WriteString(n.Sym)
		case AtomInt:
			sb.WriteString("I:")
			sb.WriteString(strconv.FormatInt(n.Int, 10))
		case AtomFloat:
			sb.WriteString("F:")
			sb.WriteString(strconv.FormatFloat(n.Float, 'g', -1, 64))
		case AtomBool:
			if n.Bool {
				sb.WriteString("B:1")
			} else {
				sb.WriteString("B:0")
			}
		case AtomStr:
			sb.WriteString("Q:")
			sb.WriteString(strconv.Quote(n.Str))
		}
		return
	}
	sb.WriteByte('[')
	for i, item := range n.Items {
		if i > 0 {
			sb.WriteByte(' ')
		}
		item.writeKey(sb)
	}
	sb.WriteByte(']')
}

// SeqKey produces a canonical structural key for a slice of nodes.
func SeqKey(ns []Node) string {
	var sb strings.Builder
	for i, n := range ns {
		if i > 0 {
			sb.WriteByte(' ')
		}
		n.writeKey(&sb)
	}
	return sb.String()
}

func NodesEqual(a, b []Node) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		if !NodeEqual(a[i], b[i]) {
			return false
		}
	}
	return true
}

func NodeEqual(a, b Node) bool {
	if a.IsQuot != b.IsQuot {
		return false
	}
	if a.IsQuot {
		return NodesEqual(a.Items, b.Items)
	}
	if a.Atom != b.Atom {
		return false
	}
	switch a.Atom {
	case AtomSym:
		return a.Sym == b.Sym
	case AtomInt:
		return a.Int == b.Int
	case AtomFloat:
		return a.Float == b.Float
	case AtomBool:
		return a.Bool == b.Bool
	case AtomStr:
		return a.Str == b.Str
	}
	return false
}

// FormatNode prints a single AST node back to Goy source syntax.
func FormatNode(n Node) string {
	if !n.IsQuot {
		switch n.Atom {
		case AtomSym:
			return n.Sym
		case AtomInt:
			return strconv.FormatInt(n.Int, 10)
		case AtomFloat:
			s := strconv.FormatFloat(n.Float, 'g', -1, 64)
			if !strings.ContainsAny(s, ".eE") {
				s += ".0"
			}
			return s
		case AtomBool:
			if n.Bool {
				return "true"
			}
			return "false"
		case AtomStr:
			return strconv.Quote(n.Str)
		}
	}
	if len(n.Items) == 0 {
		return "[ ]"
	}
	return "[ " + FormatSeq(n.Items) + " ]"
}

func FormatSeq(ns []Node) string {
	parts := make([]string, len(ns))
	for i, n := range ns {
		parts[i] = FormatNode(n)
	}
	return strings.Join(parts, " ")
}

// WordDef is a dictionary entry `: Name Body... ;`.
// Its lexeme cost is 3 + SeqLexemes(Body) (counting ':', Name, ';').
type WordDef struct {
	Name string
	Body []Node
}

func (w WordDef) Lexemes() int {
	return 3 + SeqLexemes(w.Body)
}

func (w WordDef) Clone() WordDef {
	return WordDef{Name: w.Name, Body: CloneNodes(w.Body)}
}

// Solution is a problem solution `@ProblemID Body... ;`.
// Framing (`@ProblemID` and `;`) is harness metadata; only Body lexemes count toward program size.
type Solution struct {
	ProblemID string
	Body      []Node
}

func (s Solution) Lexemes() int {
	return SeqLexemes(s.Body)
}

func (s Solution) Clone() Solution {
	return Solution{ProblemID: s.ProblemID, Body: CloneNodes(s.Body)}
}

// Corpus holds the cumulative dictionary and all solved problem programs.
type Corpus struct {
	Dict      []WordDef
	Solutions []Solution
}

func (c *Corpus) Clone() *Corpus {
	out := &Corpus{
		Dict:      make([]WordDef, len(c.Dict)),
		Solutions: make([]Solution, len(c.Solutions)),
	}
	for i := range c.Dict {
		out.Dict[i] = c.Dict[i].Clone()
	}
	for i := range c.Solutions {
		out.Solutions[i] = c.Solutions[i].Clone()
	}
	return out
}

func (c *Corpus) DictLexemes() int {
	sum := 0
	for _, w := range c.Dict {
		sum += w.Lexemes()
	}
	return sum
}

func (c *Corpus) SolutionLexemes() int {
	sum := 0
	for _, s := range c.Solutions {
		sum += s.Lexemes()
	}
	return sum
}

func (c *Corpus) TotalLexemes() int {
	return c.DictLexemes() + c.SolutionLexemes()
}

func (c *Corpus) DictMap() map[string]WordDef {
	m := make(map[string]WordDef, len(c.Dict))
	for _, w := range c.Dict {
		m[w.Name] = w
	}
	return m
}

func (c *Corpus) SolutionMap() map[string]Solution {
	m := make(map[string]Solution, len(c.Solutions))
	for _, s := range c.Solutions {
		m[s.ProblemID] = s
	}
	return m
}

// Tokenize splits Goy source code into raw string tokens (stripping '#' line comments).
func Tokenize(src string) ([]string, error) {
	var tokens []string
	i := 0
	n := len(src)
	for i < n {
		ch := rune(src[i])
		if unicode.IsSpace(ch) {
			i++
			continue
		}
		if src[i] == '#' {
			for i < n && src[i] != '\n' {
				i++
			}
			continue
		}
		if src[i] == '[' || src[i] == ']' || src[i] == ':' || src[i] == ';' {
			tokens = append(tokens, src[i:i+1])
			i++
			continue
		}
		if src[i] == '"' {
			start := i
			i++
			for i < n && src[i] != '"' {
				if src[i] == '\\' {
					i++
					if i >= n {
						return nil, fmt.Errorf("unterminated string escape")
					}
				}
				i++
			}
			if i >= n {
				return nil, fmt.Errorf("unterminated string literal")
			}
			i++ // closing '"'
			tokens = append(tokens, src[start:i])
			continue
		}
		start := i
		for i < n {
			c := src[i]
			if unicode.IsSpace(rune(c)) || c == '#' || c == '[' || c == ']' || c == ':' || c == ';' || c == '"' {
				break
			}
			i++
		}
		tokens = append(tokens, src[start:i])
	}
	return tokens, nil
}

func parseAtom(tok string) (Node, error) {
	if strings.HasPrefix(tok, "\"") {
		unq, err := strconv.Unquote(tok)
		if err != nil {
			return Node{}, fmt.Errorf("invalid string literal %s: %w", tok, err)
		}
		return StrNode(unq), nil
	}
	if IsAmbiguousLeadingDot(tok) {
		digits := tok[1:]
		return Node{}, fmt.Errorf("ambiguous leading-dot token %q: write \"0.%s\" for float literal, or \"..\" / \"._%s\" for tuple plumbing", tok, digits, digits)
	}
	if tok == "true" {
		return BoolNode(true), nil
	}
	if tok == "false" {
		return BoolNode(false), nil
	}
	if v, err := strconv.ParseInt(tok, 10, 64); err == nil {
		return IntNode(v), nil
	}
	if isFloatLiteralToken(tok) {
		if f, err := strconv.ParseFloat(tok, 64); err == nil {
			return FloatNode(f), nil
		}
	}
	return SymNode(tok), nil
}

// IsAmbiguousLeadingDot matches `^\.[0-9]+$` (e.g. `.3`, `.25`), which is rejected to prevent
// confusion between leading-dot float literals (`0.3`) and tuple-unpair sigil words (`..`, `._3`).
func IsAmbiguousLeadingDot(tok string) bool {
	if len(tok) < 2 || tok[0] != '.' {
		return false
	}
	for i := 1; i < len(tok); i++ {
		if tok[i] < '0' || tok[i] > '9' {
			return false
		}
	}
	return true
}

func isFloatLiteralToken(tok string) bool {
	if len(tok) == 0 || strings.ContainsRune(tok, '_') {
		return false
	}
	lower := strings.ToLower(tok)
	if strings.Contains(lower, "nan") || strings.Contains(lower, "inf") || strings.Contains(lower, "0x") {
		return false
	}
	if !strings.ContainsAny(tok, ".eE") {
		return false
	}
	startsWithDigit := unicode.IsDigit(rune(tok[0])) ||
		(len(tok) > 1 && (tok[0] == '-' || tok[0] == '+') && unicode.IsDigit(rune(tok[1])))
	if !startsWithDigit {
		return false
	}
	_, err := strconv.ParseFloat(tok, 64)
	return err == nil
}

// ParseSeq parses a standalone sequence of Goy tokens (such as a single expression or test stack).
func ParseSeq(src string) ([]Node, error) {
	toks, err := Tokenize(src)
	if err != nil {
		return nil, err
	}
	nodes, next, err := parseItems(toks, 0, "")
	if err != nil {
		return nil, err
	}
	if next != len(toks) {
		return nil, fmt.Errorf("unexpected token %q", toks[next])
	}
	return nodes, nil
}

func parseItems(toks []string, pos int, stopTok string) ([]Node, int, error) {
	var out []Node
	for pos < len(toks) {
		tok := toks[pos]
		if stopTok != "" && tok == stopTok {
			return out, pos + 1, nil
		}
		if tok == "]" || tok == ";" || tok == ":" {
			return nil, pos, fmt.Errorf("unexpected token %q", tok)
		}
		if tok == "[" {
			inner, next, err := parseItems(toks, pos+1, "]")
			if err != nil {
				return nil, next, err
			}
			out = append(out, Node{IsQuot: true, Items: inner})
			pos = next
			continue
		}
		atom, err := parseAtom(tok)
		if err != nil {
			return nil, pos, err
		}
		out = append(out, atom)
		pos++
	}
	if stopTok != "" {
		return nil, pos, fmt.Errorf("expected closing %q before end of input", stopTok)
	}
	return out, pos, nil
}

// ParseCorpus parses a `.goy` corpus file containing `: word body... ;` definitions
// and `@problem_id body... ;` problem solutions.
func ParseCorpus(src string) (*Corpus, error) {
	toks, err := Tokenize(src)
	if err != nil {
		return nil, err
	}
	c := &Corpus{}
	seenWords := make(map[string]bool)
	seenProbs := make(map[string]bool)
	pos := 0
	for pos < len(toks) {
		tok := toks[pos]
		if tok == ":" {
			if pos+1 >= len(toks) {
				return nil, fmt.Errorf("expected word name after ':'")
			}
			name := toks[pos+1]
			if name == ":" || name == ";" || name == "[" || name == "]" || strings.HasPrefix(name, "@") || strings.HasPrefix(name, "\"") {
				return nil, fmt.Errorf("invalid word name %q", name)
			}
			if IsAmbiguousLeadingDot(name) {
				digits := name[1:]
				return nil, fmt.Errorf("ambiguous leading-dot token %q: write \"0.%s\" for float literal, or \"..\" / \"._%s\" for tuple plumbing", name, digits, digits)
			}
			if _, err := strconv.ParseInt(name, 10, 64); err == nil || isFloatLiteralToken(name) || name == "true" || name == "false" {
				return nil, fmt.Errorf("word name %q cannot be a literal", name)
			}
			if IsPrimitive(name) {
				return nil, fmt.Errorf("cannot redefine base primitive %q", name)
			}
			if seenWords[name] {
				return nil, fmt.Errorf("duplicate word definition %q", name)
			}
			body, next, err := parseItems(toks, pos+2, ";")
			if err != nil {
				return nil, fmt.Errorf("in definition %q: %w", name, err)
			}
			seenWords[name] = true
			c.Dict = append(c.Dict, WordDef{Name: name, Body: body})
			pos = next
			continue
		}
		if strings.HasPrefix(tok, "@") && len(tok) > 1 {
			probID := tok[1:]
			if seenProbs[probID] {
				return nil, fmt.Errorf("duplicate solution for @%s", probID)
			}
			body, next, err := parseItems(toks, pos+1, ";")
			if err != nil {
				return nil, fmt.Errorf("in solution @%s: %w", probID, err)
			}
			seenProbs[probID] = true
			c.Solutions = append(c.Solutions, Solution{ProblemID: probID, Body: body})
			pos = next
			continue
		}
		return nil, fmt.Errorf("unexpected top-level token %q (expected ': name ... ;' or '@problem_id ... ;')", tok)
	}
	if err := c.ValidateAndSortDAG(); err != nil {
		return nil, err
	}
	return c, nil
}

// CollectSyms gathers all symbol references recursively inside a node slice.
func CollectSyms(ns []Node, out map[string]bool) {
	for _, n := range ns {
		if n.IsQuot {
			CollectSyms(n.Items, out)
		} else if n.Atom == AtomSym {
			out[n.Sym] = true
		}
	}
}

// ValidateAndSortDAG verifies that:
// 1. Every referenced symbol (at top-level or inside quotations) is either a base primitive or a defined word.
//    (Wait: symbols inside quotations could theoretically be data symbols if quoted, so we only enforce that
//     defined-word dependencies form a strict DAG, and check unknown symbols!)
// 2. Dictionary definitions have no direct or mutual recursion cycles, sorting c.Dict in topological order.
func (c *Corpus) ValidateAndSortDAG() error {
	dictMap := make(map[string]WordDef, len(c.Dict))
	origOrder := make(map[string]int, len(c.Dict))
	for i, w := range c.Dict {
		if IsPrimitive(w.Name) {
			return fmt.Errorf("cannot redefine primitive %q", w.Name)
		}
		if _, dup := dictMap[w.Name]; dup {
			return fmt.Errorf("duplicate definition %q", w.Name)
		}
		dictMap[w.Name] = w
		origOrder[w.Name] = i
	}

	// Verify all symbols in dict and solutions exist (either primitive or in dictMap).
	for _, w := range c.Dict {
		syms := make(map[string]bool)
		CollectSyms(w.Body, syms)
		for sym := range syms {
			if !IsPrimitive(sym) {
				if _, ok := dictMap[sym]; !ok {
					return fmt.Errorf("word %q references unknown word %q", w.Name, sym)
				}
			}
		}
	}
	for _, s := range c.Solutions {
		syms := make(map[string]bool)
		CollectSyms(s.Body, syms)
		for sym := range syms {
			if !IsPrimitive(sym) {
				if _, ok := dictMap[sym]; !ok {
					return fmt.Errorf("solution @%s references unknown word %q", s.ProblemID, sym)
				}
			}
		}
	}

	// Topological sort via DFS with cycle detection (preserving relative original order where unconstrained).
	const (
		unvisited = 0
		visiting  = 1
		visited   = 2
	)
	state := make(map[string]int, len(c.Dict))
	var sorted []WordDef

	names := make([]string, len(c.Dict))
	for i, w := range c.Dict {
		names[i] = w.Name
	}
	sort.Slice(names, func(i, j int) bool {
		return origOrder[names[i]] < origOrder[names[j]]
	})

	var visit func(name string) error
	visit = func(name string) error {
		switch state[name] {
		case visiting:
			return fmt.Errorf("cyclic word definition involving %q (named recursion is disallowed; use combinators like while/fold/map/filter)", name)
		case visited:
			return nil
		}
		state[name] = visiting
		w := dictMap[name]
		syms := make(map[string]bool)
		CollectSyms(w.Body, syms)
		depNames := make([]string, 0, len(syms))
		for sym := range syms {
			if _, isDef := dictMap[sym]; isDef {
				depNames = append(depNames, sym)
			}
		}
		sort.Slice(depNames, func(i, j int) bool {
			return origOrder[depNames[i]] < origOrder[depNames[j]]
		})
		for _, dep := range depNames {
			if err := visit(dep); err != nil {
				return err
			}
		}
		state[name] = visited
		sorted = append(sorted, w)
		return nil
	}

	for _, name := range names {
		if err := visit(name); err != nil {
			return err
		}
	}
	c.Dict = sorted

	// Always enforce MDL v2 sigil naming direction 1: any dictionary word whose name consists
	// solely of sigils (^ _ ~ \ , . ') and digits (with >=1 sigil, 0 letters) MUST be pure-plumbing.
	plumbMap := c.ClassifyPlumbingWords(false)
	for _, w := range c.Dict {
		if IsAmbiguousLeadingDot(w.Name) {
			digits := w.Name[1:]
			return fmt.Errorf("ambiguous leading-dot token %q: write \"0.%s\" for float literal, or \"..\" / \"._%s\" for tuple plumbing", w.Name, digits, digits)
		}
		if IsSigilAndDigitOnly(w.Name) && !plumbMap[w.Name] {
			return fmt.Errorf("pure-plumbing sigil word %q cannot contain compute operations", w.Name)
		}
	}
	return nil
}

// FormatCorpus formats a Corpus back into canonical `.goy` text.
func FormatCorpus(c *Corpus) string {
	var sb strings.Builder
	sb.WriteString("# === Dictionary ===\n")
	if len(c.Dict) == 0 {
		sb.WriteString("# (empty)\n")
	}
	for _, w := range c.Dict {
		if len(w.Body) == 0 {
			fmt.Fprintf(&sb, ": %s ;\n", w.Name)
		} else {
			fmt.Fprintf(&sb, ": %s %s ;\n", w.Name, FormatSeq(w.Body))
		}
	}
	sb.WriteString("\n# === Solutions ===\n")
	for _, s := range c.Solutions {
		if len(s.Body) == 0 {
			fmt.Fprintf(&sb, "@%s ;\n", s.ProblemID)
		} else {
			fmt.Fprintf(&sb, "@%s %s ;\n", s.ProblemID, FormatSeq(s.Body))
		}
	}
	return sb.String()
}
