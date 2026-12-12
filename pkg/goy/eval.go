package goy

import (
	"fmt"
	"math"
	"strconv"
	"strings"
)

// ValKind distinguishes runtime values on the Goy stack.
type ValKind int

const (
	ValInt ValKind = iota
	ValFloat
	ValBool
	ValStr
	ValSym  // Quoted symbol inside a list/quotation
	ValList // Unified list and executable quotation
)

type Value struct {
	Kind  ValKind
	Int   int64
	Float float64
	Bool  bool
	Str   string // used for ValStr and ValSym
	List  []Value
}

func IntVal(n int64) Value     { return Value{Kind: ValInt, Int: n} }
func FloatVal(f float64) Value { return Value{Kind: ValFloat, Float: f} }
func BoolVal(b bool) Value     { return Value{Kind: ValBool, Bool: b} }
func StrVal(s string) Value    { return Value{Kind: ValStr, Str: s} }
func SymVal(s string) Value    { return Value{Kind: ValSym, Str: s} }
func ListVal(vs []Value) Value {
	cp := make([]Value, len(vs))
	copy(cp, vs)
	return Value{Kind: ValList, List: cp}
}

// NodeToValue converts an AST Node (e.g. inside a quotation literal) to its homoiconic runtime Value.
func NodeToValue(n Node) Value {
	if n.IsQuot {
		items := make([]Value, len(n.Items))
		for i, item := range n.Items {
			items[i] = NodeToValue(item)
		}
		return Value{Kind: ValList, List: items}
	}
	switch n.Atom {
	case AtomInt:
		return IntVal(n.Int)
	case AtomFloat:
		return FloatVal(n.Float)
	case AtomBool:
		return BoolVal(n.Bool)
	case AtomStr:
		return StrVal(n.Str)
	case AtomSym:
		return SymVal(n.Sym)
	}
	return IntVal(0)
}

func (v Value) IsNumeric() bool {
	return v.Kind == ValInt || v.Kind == ValFloat
}

func (v Value) AsFloat() float64 {
	if v.Kind == ValFloat {
		return v.Float
	}
	return float64(v.Int)
}

func ValuesEqual(a, b Value) bool {
	if a.IsNumeric() && b.IsNumeric() {
		if a.Kind == ValInt && b.Kind == ValInt {
			return a.Int == b.Int
		}
		return a.AsFloat() == b.AsFloat()
	}
	if a.Kind != b.Kind {
		return false
	}
	switch a.Kind {
	case ValBool:
		return a.Bool == b.Bool
	case ValStr, ValSym:
		return a.Str == b.Str
	case ValList:
		if len(a.List) != len(b.List) {
			return false
		}
		for i := range a.List {
			if !ValuesEqual(a.List[i], b.List[i]) {
				return false
			}
		}
		return true
	}
	return false
}

func ValuesApproxEqual(got, want Value, absTol, relTol float64) bool {
	if got.IsNumeric() && want.IsNumeric() {
		if got.Kind == ValInt && want.Kind == ValInt {
			return got.Int == want.Int
		}
		gf := got.AsFloat()
		wf := want.AsFloat()
		if math.IsNaN(gf) || math.IsInf(gf, 0) {
			return false
		}
		return math.Abs(gf-wf) <= absTol+relTol*math.Abs(wf)
	}
	if got.Kind != want.Kind {
		return false
	}
	if got.Kind == ValList {
		if len(got.List) != len(want.List) {
			return false
		}
		for i := range got.List {
			if !ValuesApproxEqual(got.List[i], want.List[i], absTol, relTol) {
				return false
			}
		}
		return true
	}
	return ValuesEqual(got, want)
}

func StackApproxEqual(got, want []Value, absTol, relTol float64) bool {
	if len(got) != len(want) {
		return false
	}
	for i := range got {
		if !ValuesApproxEqual(got[i], want[i], absTol, relTol) {
			return false
		}
	}
	return true
}

func StackEqual(a, b []Value) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		if !ValuesEqual(a[i], b[i]) {
			return false
		}
	}
	return true
}

func (v Value) String() string {
	switch v.Kind {
	case ValInt:
		return strconv.FormatInt(v.Int, 10)
	case ValFloat:
		s := strconv.FormatFloat(v.Float, 'g', -1, 64)
		if !strings.ContainsAny(s, ".eE") && !math.IsNaN(v.Float) && !math.IsInf(v.Float, 0) {
			s += ".0"
		}
		return s
	case ValBool:
		if v.Bool {
			return "true"
		}
		return "false"
	case ValStr:
		return strconv.Quote(v.Str)
	case ValSym:
		return v.Str
	case ValList:
		if len(v.List) == 0 {
			return "[ ]"
		}
		parts := make([]string, len(v.List))
		for i, item := range v.List {
			parts[i] = item.String()
		}
		return "[ " + strings.Join(parts, " ") + " ]"
	}
	return "?"
}

func FormatStack(s []Value) string {
	if len(s) == 0 {
		return "(empty)"
	}
	parts := make([]string, len(s))
	for i, v := range s {
		parts[i] = v.String()
	}
	return strings.Join(parts, " ")
}

// PrimitiveInfo documents a base primitive for CLI inspection and validation.
type PrimitiveInfo struct {
	Name     string
	Category string
	Effect   string
	Desc     string
}

var BasePrimitives = []PrimitiveInfo{
	// Stack Routing Sigils (v2) & Legacy Aliases (v1)
	{"^", "route", "x -- x x", "Duplicate top item (v2 sigil)"},
	{"_", "route", "x --", "Discard top item (v2 sigil)"},
	{"~", "route", "x y -- y x", "Swap top two items (v2 sigil)"},
	{"\\", "route", "x [Q] -- ... x", "Pop [Q] and x, execute Q on underlying stack, push x back (v2 sigil)"},
	{"dup", "stack", "x -- x x", "Duplicate top item"},
	{"drop", "stack", "x --", "Discard top item"},
	{"swap", "stack", "x y -- y x", "Swap top two items"},
	{"dip", "stack", "x [Q] -- ... x", "Pop [Q] and x, execute Q on underlying stack, push x back"},

	// Arithmetic, Math & Comparison (11)
	{"+", "arith", "a b -- (a+b)", "Numeric addition (int+int -> int, else float)"},
	{"-", "arith", "a b -- (a-b)", "Numeric subtraction (int-int -> int, else float)"},
	{"*", "arith", "a b -- (a*b)", "Numeric multiplication (int*int -> int, else float)"},
	{"/", "arith", "a b -- (a/b)", "Division (Euclidean quotient if int/int, float division if either is float)"},
	{"%", "arith", "a b -- (a%b)", "Euclidean integer remainder (always 0 <= r < |b|)"},
	{"sin", "math", "x -- sin(x)", "Sine of angle x in radians (returns float)"},
	{"cos", "math", "x -- cos(x)", "Cosine of angle x in radians (returns float)"},
	{"sqrt", "math", "x -- sqrt(x)", "Square root of non-negative number x (returns float)"},
	{"=", "cmp", "a b -- bool", "Deep structural equality on any two values"},
	{"<", "cmp", "a b -- bool", "Numeric less-than (a < b)"},
	{">", "cmp", "a b -- bool", "Numeric greater-than (a > b)"},

	// Logic (3)
	{"not", "logic", "b -- !b", "Boolean negation"},
	{"and", "logic", "a b -- (a&&b)", "Boolean conjunction"},
	{"or", "logic", "a b -- (a||b)", "Boolean disjunction"},

	// Lists / Quotations (3)
	{"cons", "list", "x [xs] -- [x xs...]", "Prepend item x to list/quotation [xs]"},
	{"uncons", "list", "[x xs...] -- x [xs...]", "Split non-empty list into first item and rest list"},
	{"empty?", "list", "[xs] -- bool", "Consume list and return true iff it has 0 items"},

	// Control / Iteration Combinators (6)
	{"i", "comb", "[Q] -- ...", "Unquote and execute quotation [Q]"},
	{"branch", "comb", "bool [T] [F] -- ...", "If bool is true execute T, else execute F"},
	{"while", "comb", "[cond] [body] -- ...", "Execute cond; pop resulting bool; while true execute body and repeat"},
	{"map", "comb", "[xs] [Q] -- [ys]", "For each x in xs: push x, run Q, pop top item into output list"},
	{"filter", "comb", "[xs] [pred] -- [ys]", "For each x in xs: push x, run pred, pop bool; keep x iff true"},
	{"fold", "comb", "[xs] init [step] -- acc", "Push init; for each x in xs: push x and run step"},
}

var primitiveSet = func() map[string]bool {
	m := make(map[string]bool, len(BasePrimitives))
	for _, p := range BasePrimitives {
		m[p.Name] = true
	}
	return m
}()

// SetActivePrimitives configures the primitive set recognized by the parser, DAG validator, and compressor
// (allowing standalone binaries like `goya` to reuse the entire AST & MDL compression engine).
func SetActivePrimitives(prims []PrimitiveInfo) {
	BasePrimitives = prims
	m := make(map[string]bool, len(prims))
	for _, p := range prims {
		m[p.Name] = true
	}
	primitiveSet = m
}

func IsPrimitive(name string) bool {
	return primitiveSet[name]
}

const (
	DefaultMaxSteps = 25_000_000
	DefaultMaxStack = 4096
	DefaultMaxDepth = 512
)

type VM struct {
	Stack    []Value
	Dict     map[string][]Value // pre-converted word bodies
	Steps    int
	MaxSteps int
	MaxStack int
	MaxDepth int
	depth    int
}

func NewVM(c *Corpus) *VM {
	dict := make(map[string][]Value)
	if c != nil {
		for _, w := range c.Dict {
			vals := make([]Value, len(w.Body))
			for i, n := range w.Body {
				vals[i] = NodeToValue(n)
			}
			dict[w.Name] = vals
		}
	}
	return &VM{
		Dict:     dict,
		MaxSteps: DefaultMaxSteps,
		MaxStack: DefaultMaxStack,
		MaxDepth: DefaultMaxDepth,
	}
}

func (vm *VM) push(v Value) error {
	if len(vm.Stack) >= vm.MaxStack {
		return fmt.Errorf("stack overflow (exceeded %d items)", vm.MaxStack)
	}
	vm.Stack = append(vm.Stack, v)
	return nil
}

func (vm *VM) pop(op string) (Value, error) {
	n := len(vm.Stack)
	if n == 0 {
		return Value{}, fmt.Errorf("%s: stack underflow", op)
	}
	v := vm.Stack[n-1]
	vm.Stack = vm.Stack[:n-1]
	return v, nil
}

func (vm *VM) popNum(op string) (Value, error) {
	v, err := vm.pop(op)
	if err != nil {
		return Value{}, err
	}
	if !v.IsNumeric() {
		return Value{}, fmt.Errorf("%s: expected number, got %s", op, v.String())
	}
	return v, nil
}

func (vm *VM) popBool(op string) (bool, error) {
	v, err := vm.pop(op)
	if err != nil {
		return false, err
	}
	if v.Kind != ValBool {
		return false, fmt.Errorf("%s: expected bool, got %s", op, v.String())
	}
	return v.Bool, nil
}

func (vm *VM) popList(op string) ([]Value, error) {
	v, err := vm.pop(op)
	if err != nil {
		return nil, err
	}
	if v.Kind != ValList {
		return nil, fmt.Errorf("%s: expected quotation/list, got %s", op, v.String())
	}
	return v.List, nil
}

// EvalNodes evaluates a sequence of AST nodes on the VM stack.
func (vm *VM) EvalNodes(ns []Node) error {
	vals := make([]Value, len(ns))
	for i, n := range ns {
		vals[i] = NodeToValue(n)
	}
	return vm.execSeq(vals)
}

func (vm *VM) execSeq(seq []Value) error {
	if vm.depth >= vm.MaxDepth {
		return fmt.Errorf("call/combinator depth exceeded %d", vm.MaxDepth)
	}
	vm.depth++
	defer func() { vm.depth-- }()

	for _, item := range seq {
		vm.Steps++
		if vm.Steps > vm.MaxSteps {
			return fmt.Errorf("execution step limit (%d) exceeded (possible infinite loop)", vm.MaxSteps)
		}
		if item.Kind != ValSym {
			if err := vm.push(item); err != nil {
				return err
			}
			continue
		}
		if err := vm.execWord(item.Str); err != nil {
			return err
		}
	}
	return nil
}

func euclideanDivMod(a, b int64) (q, r int64) {
	q = a / b
	r = a % b
	if r < 0 {
		if b > 0 {
			r += b
			q--
		} else {
			r -= b
			q++
		}
	}
	return q, r
}

func (vm *VM) execWord(name string) error {
	if body, ok := vm.Dict[name]; ok {
		return vm.execSeq(body)
	}
	switch name {
	case "dup", "^":
		v, err := vm.pop(name)
		if err != nil {
			return err
		}
		if err := vm.push(v); err != nil {
			return err
		}
		return vm.push(v)
	case "drop", "_":
		_, err := vm.pop(name)
		return err
	case "swap", "~":
		b, err := vm.pop(name)
		if err != nil {
			return err
		}
		a, err := vm.pop(name)
		if err != nil {
			return err
		}
		if err := vm.push(b); err != nil {
			return err
		}
		return vm.push(a)
	case "dip", "\\":
		q, err := vm.popList(name)
		if err != nil {
			return err
		}
		saved, err := vm.pop(name)
		if err != nil {
			return err
		}
		if err := vm.execSeq(q); err != nil {
			return err
		}
		return vm.push(saved)

	case "+":
		b, err := vm.popNum("+")
		if err != nil {
			return err
		}
		a, err := vm.popNum("+")
		if err != nil {
			return err
		}
		if a.Kind == ValInt && b.Kind == ValInt {
			return vm.push(IntVal(a.Int + b.Int))
		}
		return vm.push(FloatVal(a.AsFloat() + b.AsFloat()))
	case "-":
		b, err := vm.popNum("-")
		if err != nil {
			return err
		}
		a, err := vm.popNum("-")
		if err != nil {
			return err
		}
		if a.Kind == ValInt && b.Kind == ValInt {
			return vm.push(IntVal(a.Int - b.Int))
		}
		return vm.push(FloatVal(a.AsFloat() - b.AsFloat()))
	case "*":
		b, err := vm.popNum("*")
		if err != nil {
			return err
		}
		a, err := vm.popNum("*")
		if err != nil {
			return err
		}
		if a.Kind == ValInt && b.Kind == ValInt {
			return vm.push(IntVal(a.Int * b.Int))
		}
		return vm.push(FloatVal(a.AsFloat() * b.AsFloat()))
	case "/":
		b, err := vm.popNum("/")
		if err != nil {
			return err
		}
		a, err := vm.popNum("/")
		if err != nil {
			return err
		}
		if a.Kind == ValInt && b.Kind == ValInt {
			if b.Int == 0 {
				return fmt.Errorf("/: division by zero")
			}
			q, _ := euclideanDivMod(a.Int, b.Int)
			return vm.push(IntVal(q))
		}
		bf := b.AsFloat()
		if bf == 0.0 {
			return fmt.Errorf("/: float division by zero")
		}
		return vm.push(FloatVal(a.AsFloat() / bf))
	case "%":
		b, err := vm.pop("%")
		if err != nil {
			return err
		}
		a, err := vm.pop("%")
		if err != nil {
			return err
		}
		if a.Kind != ValInt || b.Kind != ValInt {
			return fmt.Errorf("%%: expected integers, got %s and %s", a.String(), b.String())
		}
		if b.Int == 0 {
			return fmt.Errorf("%%: modulo by zero")
		}
		_, r := euclideanDivMod(a.Int, b.Int)
		return vm.push(IntVal(r))

	case "sin":
		x, err := vm.popNum("sin")
		if err != nil {
			return err
		}
		return vm.push(FloatVal(math.Sin(x.AsFloat())))
	case "cos":
		x, err := vm.popNum("cos")
		if err != nil {
			return err
		}
		return vm.push(FloatVal(math.Cos(x.AsFloat())))
	case "sqrt":
		x, err := vm.popNum("sqrt")
		if err != nil {
			return err
		}
		xf := x.AsFloat()
		if xf < 0 {
			if xf > -1e-12 {
				xf = 0
			} else {
				return fmt.Errorf("sqrt: negative argument %v", xf)
			}
		}
		return vm.push(FloatVal(math.Sqrt(xf)))

	case "=":
		b, err := vm.pop("=")
		if err != nil {
			return err
		}
		a, err := vm.pop("=")
		if err != nil {
			return err
		}
		return vm.push(BoolVal(ValuesEqual(a, b)))
	case "<":
		b, err := vm.popNum("<")
		if err != nil {
			return err
		}
		a, err := vm.popNum("<")
		if err != nil {
			return err
		}
		if a.Kind == ValInt && b.Kind == ValInt {
			return vm.push(BoolVal(a.Int < b.Int))
		}
		return vm.push(BoolVal(a.AsFloat() < b.AsFloat()))
	case ">":
		b, err := vm.popNum(">")
		if err != nil {
			return err
		}
		a, err := vm.popNum(">")
		if err != nil {
			return err
		}
		if a.Kind == ValInt && b.Kind == ValInt {
			return vm.push(BoolVal(a.Int > b.Int))
		}
		return vm.push(BoolVal(a.AsFloat() > b.AsFloat()))

	case "not":
		b, err := vm.popBool("not")
		if err != nil {
			return err
		}
		return vm.push(BoolVal(!b))
	case "and":
		b, err := vm.popBool("and")
		if err != nil {
			return err
		}
		a, err := vm.popBool("and")
		if err != nil {
			return err
		}
		return vm.push(BoolVal(a && b))
	case "or":
		b, err := vm.popBool("or")
		if err != nil {
			return err
		}
		a, err := vm.popBool("or")
		if err != nil {
			return err
		}
		return vm.push(BoolVal(a || b))

	case "cons":
		xs, err := vm.popList("cons")
		if err != nil {
			return err
		}
		x, err := vm.pop("cons")
		if err != nil {
			return err
		}
		out := make([]Value, len(xs)+1)
		out[0] = x
		copy(out[1:], xs)
		return vm.push(Value{Kind: ValList, List: out})
	case "uncons":
		xs, err := vm.popList("uncons")
		if err != nil {
			return err
		}
		if len(xs) == 0 {
			return fmt.Errorf("uncons: empty list")
		}
		rest := make([]Value, len(xs)-1)
		copy(rest, xs[1:])
		if err := vm.push(xs[0]); err != nil {
			return err
		}
		return vm.push(Value{Kind: ValList, List: rest})
	case "empty?":
		xs, err := vm.popList("empty?")
		if err != nil {
			return err
		}
		return vm.push(BoolVal(len(xs) == 0))

	case "i":
		q, err := vm.popList("i")
		if err != nil {
			return err
		}
		return vm.execSeq(q)
	case "branch":
		fQ, err := vm.popList("branch")
		if err != nil {
			return err
		}
		tQ, err := vm.popList("branch")
		if err != nil {
			return err
		}
		cond, err := vm.popBool("branch")
		if err != nil {
			return err
		}
		if cond {
			return vm.execSeq(tQ)
		}
		return vm.execSeq(fQ)
	case "while":
		bodyQ, err := vm.popList("while")
		if err != nil {
			return err
		}
		condQ, err := vm.popList("while")
		if err != nil {
			return err
		}
		for {
			vm.Steps++
			if vm.Steps > vm.MaxSteps {
				return fmt.Errorf("execution step limit (%d) exceeded in while", vm.MaxSteps)
			}
			if err := vm.execSeq(condQ); err != nil {
				return err
			}
			keepGoing, err := vm.popBool("while condition")
			if err != nil {
				return err
			}
			if !keepGoing {
				return nil
			}
			if err := vm.execSeq(bodyQ); err != nil {
				return err
			}
		}
	case "map":
		q, err := vm.popList("map")
		if err != nil {
			return err
		}
		xs, err := vm.popList("map")
		if err != nil {
			return err
		}
		out := make([]Value, 0, len(xs))
		for _, x := range xs {
			if err := vm.push(x); err != nil {
				return err
			}
			if err := vm.execSeq(q); err != nil {
				return err
			}
			y, err := vm.pop("map result")
			if err != nil {
				return err
			}
			out = append(out, y)
		}
		return vm.push(Value{Kind: ValList, List: out})
	case "filter":
		pred, err := vm.popList("filter")
		if err != nil {
			return err
		}
		xs, err := vm.popList("filter")
		if err != nil {
			return err
		}
		out := make([]Value, 0, len(xs))
		for _, x := range xs {
			if err := vm.push(x); err != nil {
				return err
			}
			if err := vm.execSeq(pred); err != nil {
				return err
			}
			keep, err := vm.popBool("filter predicate")
			if err != nil {
				return err
			}
			if keep {
				out = append(out, x)
			}
		}
		return vm.push(Value{Kind: ValList, List: out})
	case "fold":
		step, err := vm.popList("fold")
		if err != nil {
			return err
		}
		initVal, err := vm.pop("fold")
		if err != nil {
			return err
		}
		xs, err := vm.popList("fold")
		if err != nil {
			return err
		}
		if err := vm.push(initVal); err != nil {
			return err
		}
		for _, x := range xs {
			if err := vm.push(x); err != nil {
				return err
			}
			if err := vm.execSeq(step); err != nil {
				return err
			}
			if len(vm.Stack) == 0 {
				return fmt.Errorf("fold step left empty stack (expected accumulator)")
			}
		}
		return nil
	default:
		return fmt.Errorf("unknown word %q", name)
	}
}

// EvalDataStack evaluates a literal data stack expression (like "3 4" or "[ 1 2 ] true")
// with an empty dictionary to construct initial/expected test stacks.
func EvalDataStack(src string) ([]Value, error) {
	nodes, err := ParseSeq(src)
	if err != nil {
		return nil, err
	}
	vm := NewVM(nil)
	for _, n := range nodes {
		if !n.IsQuot && n.Atom == AtomSym {
			return nil, fmt.Errorf("test data stack cannot execute word %q (must be literals/lists)", n.Sym)
		}
		if err := vm.push(NodeToValue(n)); err != nil {
			return nil, err
		}
	}
	return vm.Stack, nil
}
