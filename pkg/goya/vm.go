package goya

import (
	"fmt"
	"math"
	"strconv"
	"strings"

	"goy/pkg/goy"
)

// Kind represents unboxed value kinds in Goya (Goy Array / Metal model).
type Kind int

const (
	KindFloat Kind = iota // 32-bit float (Metal `float`)
	KindInt               // 32-bit int (Metal `int`)
	KindBool              // boolean (Metal `bool`)
	KindPair              // compile-time register tuple (Left, Right)
	KindArray             // dense homogeneous array [N]Elem
	KindQuot              // compile-time quotation (with optional curried prefix values)
)

// Shape describes the static unboxed layout of any data value (excluding KindQuot).
type Shape struct {
	Kind     Kind
	Left     *Shape // KindPair
	Right    *Shape // KindPair
	Elem     *Shape // KindArray
	ArrayLen int    // KindArray static/specialized length
}

func ScalarShape(k Kind) Shape { return Shape{Kind: k} }
func PairShape(a, b Shape) Shape {
	la, rb := a, b
	return Shape{Kind: KindPair, Left: &la, Right: &rb}
}
func ArrayShape(n int, elem Shape) Shape {
	el := elem
	return Shape{Kind: KindArray, ArrayLen: n, Elem: &el}
}

func (s Shape) Equal(o Shape) bool {
	if s.Kind != o.Kind {
		return false
	}
	switch s.Kind {
	case KindFloat, KindInt, KindBool:
		return true
	case KindPair:
		return s.Left.Equal(*o.Left) && s.Right.Equal(*o.Right)
	case KindArray:
		return s.ArrayLen == o.ArrayLen && s.Elem.Equal(*o.Elem)
	}
	return false
}

//EqualIgnoringLen checks structural shape equality allowing empty array literals if ever needed,
// though in Goya all non-empty arrays carry exact specialized lengths.
func (s Shape) String() string {
	switch s.Kind {
	case KindFloat:
		return "f32"
	case KindInt:
		return "i32"
	case KindBool:
		return "bool"
	case KindPair:
		return fmt.Sprintf("(%s, %s)", s.Left.String(), s.Right.String())
	case KindArray:
		return fmt.Sprintf("[%d]%s", s.ArrayLen, s.Elem.String())
	default:
		return "quot"
	}
}

// Value is a runtime value in the Goya reference VM.
type Value struct {
	Kind  Kind
	F32   float32
	I32   int32
	Bool  bool
	Left  *Value
	Right *Value
	Elems []Value
	Shape Shape
	// For KindQuot:
	Bound []Value // values captured via `curry` (pushed in order before executing Nodes)
	Nodes []goy.Node
}

func FloatVal(f float32) Value { return Value{Kind: KindFloat, F32: f, Shape: ScalarShape(KindFloat)} }
func IntVal(i int32) Value     { return Value{Kind: KindInt, I32: i, Shape: ScalarShape(KindInt)} }
func BoolVal(b bool) Value     { return Value{Kind: KindBool, Bool: b, Shape: ScalarShape(KindBool)} }

func PairVal(a, b Value) (Value, error) {
	if a.Kind == KindQuot || b.Kind == KindQuot {
		return Value{}, fmt.Errorf("pair: cannot pack quotation into data pair")
	}
	la, rb := a, b
	return Value{
		Kind:  KindPair,
		Left:  &la,
		Right: &rb,
		Shape: PairShape(a.Shape, b.Shape),
	}, nil
}

func ArrayVal(elems []Value) (Value, error) {
	if len(elems) == 0 {
		return Value{}, fmt.Errorf("empty arrays are disallowed in Goya (shapes must be concrete)")
	}
	sh := elems[0].Shape
	if elems[0].Kind == KindQuot {
		return Value{}, fmt.Errorf("arrays cannot contain quotations")
	}
	for i := 1; i < len(elems); i++ {
		if !elems[i].Shape.Equal(sh) {
			return Value{}, fmt.Errorf("heterogeneous array element at %d: expected %s, got %s",
				i, sh.String(), elems[i].Shape.String())
		}
	}
	cp := make([]Value, len(elems))
	copy(cp, elems)
	return Value{
		Kind:  KindArray,
		Elems: cp,
		Shape: ArrayShape(len(cp), sh),
	}, nil
}

func QuotVal(bound []Value, nodes []goy.Node) Value {
	bcp := make([]Value, len(bound))
	copy(bcp, bound)
	return Value{
		Kind:  KindQuot,
		Bound: bcp,
		Nodes: nodes,
	}
}

func (v Value) IsNumeric() bool {
	return v.Kind == KindFloat || v.Kind == KindInt
}

func (v Value) AsF32() float32 {
	if v.Kind == KindFloat {
		return v.F32
	}
	return float32(v.I32)
}

func (v Value) String() string {
	switch v.Kind {
	case KindFloat:
		s := strconv.FormatFloat(float64(v.F32), 'g', 7, 32)
		if !strings.ContainsAny(s, ".eE") && !math.IsNaN(float64(v.F32)) && !math.IsInf(float64(v.F32), 0) {
			s += ".0"
		}
		return s
	case KindInt:
		return strconv.FormatInt(int64(v.I32), 10)
	case KindBool:
		if v.Bool {
			return "true"
		}
		return "false"
	case KindPair:
		return fmt.Sprintf("(%s, %s)", v.Left.String(), v.Right.String())
	case KindArray:
		parts := make([]string, len(v.Elems))
		for i, e := range v.Elems {
			parts[i] = e.String()
		}
		return "@[ " + strings.Join(parts, " ") + " ]"
	case KindQuot:
		return "[ " + goy.FormatSeq(v.Nodes) + " ]"
	}
	return "?"
}

func ValuesApproxEqual(got, want Value, absTol, relTol float64) bool {
	if got.IsNumeric() && want.IsNumeric() {
		if got.Kind == KindInt && want.Kind == KindInt {
			return got.I32 == want.I32
		}
		gf := float64(got.AsF32())
		wf := float64(want.AsF32())
		if math.IsNaN(gf) || math.IsInf(gf, 0) {
			return false
		}
		return math.Abs(gf-wf) <= absTol+relTol*math.Abs(wf)
	}
	if got.Kind != want.Kind {
		return false
	}
	switch got.Kind {
	case KindBool:
		return got.Bool == want.Bool
	case KindPair:
		return ValuesApproxEqual(*got.Left, *want.Left, absTol, relTol) &&
			ValuesApproxEqual(*got.Right, *want.Right, absTol, relTol)
	case KindArray:
		if len(got.Elems) != len(want.Elems) {
			return false
		}
		for i := range got.Elems {
			if !ValuesApproxEqual(got.Elems[i], want.Elems[i], absTol, relTol) {
				return false
			}
		}
		return true
	}
	return false
}

// GoyaPrimitives defines the base primitives of Goya (MDL v2 routing sigils + legacy v1 aliases + unboxed tuples + parallel SOACs).
var GoyaPrimitives = []goy.PrimitiveInfo{
	// MDL v2 Compile-Time SymVal Routing Sigils (7) — 0.05 plumbing weight, 0 SSA ops
	{"^", "route", "x -- x x", "Duplicate top item (v2 routing sigil, 0.05 weight)"},
	{"_", "route", "x --", "Discard top item (v2 routing sigil, 0.05 weight)"},
	{"~", "route", "x y -- y x", "Swap top two items (v2 routing sigil, 0.05 weight)"},
	{`\`, "route", "x [Q] -- ... x", "Pop [Q] and x, run Q on stack below, push x back (v2 routing sigil, 0.05 weight)"},
	{",", "route", "a b -- (a, b)", "Pack two data values into an unboxed compile-time pair (v2 routing sigil, 0.05 weight)"},
	{".", "route", "(a, b) -- a b", "Unpack a pair onto the stack (v2 routing sigil, 0.05 weight)"},
	{"'", "route", "x [Q] -- [x Q]", "Capture data value x onto the front of quotation [Q] (v2 routing sigil, 0.05 weight)"},

	// Legacy v1 Stack & Tuple Routing Aliases (rejected under -strict-v2)
	{"dup", "stack", "x -- x x", "Duplicate top item (v1 alias for ^)"},
	{"drop", "stack", "x --", "Discard top item (v1 alias for _)"},
	{"swap", "stack", "x y -- y x", "Swap top two items (v1 alias for ~)"},
	{"dip", "stack", "x [Q] -- ... x", "Pop [Q] and x, run Q on stack below, push x back (v1 alias for \\)"},
	{"pair", "tuple", "a b -- (a, b)", "Pack two data values into an unboxed compile-time pair (v1 alias for ,)"},
	{"unpair", "tuple", "(a, b) -- a b", "Unpack a pair onto the stack (v1 alias for .)"},

	// Quotations (i = 1.0 compute weight; curry = v1 alias for ')
	{"i", "comb", "[Q] -- ...", "Execute quotation [Q] (1.0 compute weight)"},
	{"curry", "comb", "x [Q] -- [x Q]", "Capture data value x onto the front of quotation [Q] (v1 alias for ')"},

	// Scalar Math, Comparison & Branchless Select (13)
	{"+", "arith", "a b -- (a+b)", "Addition (i32+i32 -> i32, else f32)"},
	{"-", "arith", "a b -- (a-b)", "Subtraction (i32-i32 -> i32, else f32)"},
	{"*", "arith", "a b -- (a*b)", "Multiplication (i32*i32 -> i32, else f32)"},
	{"/", "arith", "a b -- (a/b)", "Division (Euclidean i32/i32, float f32 division if either is f32)"},
	{"%", "arith", "a b -- (a%b)", "Euclidean integer remainder"},
	{"sin", "math", "x -- sin(x)", "Sine in radians (f32)"},
	{"cos", "math", "x -- cos(x)", "Cosine in radians (f32)"},
	{"exp", "math", "x -- exp(x)", "Natural exponential e^x (f32)"},
	{"sqrt", "math", "x -- sqrt(x)", "Square root (f32, clamps tiny [-1e-7, 0] to 0)"},
	{"=", "cmp", "a b -- bool", "Scalar equality"},
	{"<", "cmp", "a b -- bool", "Scalar less-than"},
	{">", "cmp", "a b -- bool", "Scalar greater-than"},
	{"select", "mux", "bool t f -- val", "Branchless MUX: returns t if true else f (scalars or matching pairs)"},

	// Logic (3)
	{"not", "logic", "b -- !b", "Boolean negation"},
	{"and", "logic", "a b -- bool", "Boolean AND"},
	{"or", "logic", "a b -- bool", "Boolean OR"},

	// Structured Control (2)
	{"branch", "ctrl", "bool [T] [F] -- ...", "Structured conditional (both arms must produce identical stack shapes)"},
	{"while", "ctrl", "state [cond] [body] -- state'", "Loop on isolated state: cond(state)->bool, body(state)->state' (same shape)"},

	// Parallel Second-Order Array Combinators & Views (8)
	{"map", "soac", "arr [Q] -- arr'", "Parallel map: runs isolated Q(elem)->elem' on each element"},
	{"zip", "soac", "arrA arrB [Q] -- arr'", "Parallel zip: runs isolated Q(a, b)->c on matching-length arrays"},
	{"reduce", "soac", "arr init [op] -- acc", "Reduction: folds isolated op(acc, elem)->acc (preserving acc shape)"},
	{"rotate", "view", "arr k -- arr'", "Zero-copy cyclic 1D shift: out[i] = arr[(i + k) mod N]"},
	{"shift3d", "view", "arr dims delta -- arr'", "Zero-copy cyclic 3D lattice shift: dims=(nx,(ny,nz)), delta=(dx,(dy,dz))"},
	{"slice", "view", "arr start drop_end -- arr'", "Zero-copy subview: arr[start : N - drop_end]"},
	{"at", "view", "arr idx -- elem", "O(1) indexed element read arr[idx]"},
	{"length", "view", "arr -- n", "Array length as i32"},
}

// InitGoyaPrimitives activates GoyaPrimitives in pkg/goy so ParseCorpus and MineCandidates use Goya's vocabulary.
func InitGoyaPrimitives() {
	goy.SetActivePrimitives(GoyaPrimitives)
}

type VM struct {
	Stack       []Value
	Dict        map[string][]goy.Node
	Steps       int
	OpHalfUnits int64 // exact dynamic weighted op accumulator in half-units (2 = 1.0, 3 = 1.5, 4 = 2.0, 8 = 4.0)
	MaxSteps    int
	depth       int
}

func (vm *VM) DynamicOpCost() float64 {
	return float64(vm.OpHalfUnits) * 0.5
}

func NewVM(c *goy.Corpus) *VM {
	dict := make(map[string][]goy.Node)
	if c != nil {
		for _, w := range c.Dict {
			dict[w.Name] = w.Body
		}
	}
	return &VM{
		Dict:     dict,
		MaxSteps: 25_000_000,
	}
}

func (vm *VM) subVM(initStack ...Value) *VM {
	s := make([]Value, len(initStack))
	copy(s, initStack)
	return &VM{
		Stack:       s,
		Dict:        vm.Dict,
		Steps:       vm.Steps,
		OpHalfUnits: vm.OpHalfUnits,
		MaxSteps:    vm.MaxSteps,
		depth:       vm.depth,
	}
}

func (vm *VM) push(v Value) error {
	if len(vm.Stack) >= 4096 {
		return fmt.Errorf("stack overflow")
	}
	vm.Stack = append(vm.Stack, v)
	return nil
}

func (vm *VM) pop(op string) (Value, error) {
	if len(vm.Stack) == 0 {
		return Value{}, fmt.Errorf("%s: stack underflow", op)
	}
	v := vm.Stack[len(vm.Stack)-1]
	vm.Stack = vm.Stack[:len(vm.Stack)-1]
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

func (vm *VM) popInt(op string) (int32, error) {
	v, err := vm.pop(op)
	if err != nil {
		return 0, err
	}
	if v.Kind != KindInt {
		return 0, fmt.Errorf("%s: expected i32, got %s", op, v.String())
	}
	return v.I32, nil
}

func (vm *VM) popBool(op string) (bool, error) {
	v, err := vm.pop(op)
	if err != nil {
		return false, err
	}
	if v.Kind != KindBool {
		return false, fmt.Errorf("%s: expected bool, got %s", op, v.String())
	}
	return v.Bool, nil
}

func (vm *VM) popQuot(op string) (Value, error) {
	v, err := vm.pop(op)
	if err != nil {
		return Value{}, err
	}
	if v.Kind != KindQuot {
		return Value{}, fmt.Errorf("%s: expected quotation, got %s", op, v.String())
	}
	return v, nil
}

func (vm *VM) popArray(op string) (Value, error) {
	v, err := vm.pop(op)
	if err != nil {
		return Value{}, err
	}
	if v.Kind != KindArray {
		return Value{}, fmt.Errorf("%s: expected array, got %s", op, v.String())
	}
	return v, nil
}

func (vm *VM) execQuot(q Value) error {
	for _, b := range q.Bound {
		if err := vm.push(b); err != nil {
			return err
		}
	}
	return vm.EvalNodes(q.Nodes)
}

func (vm *VM) EvalNodes(nodes []goy.Node) error {
	if vm.depth >= 512 {
		return fmt.Errorf("call depth exceeded")
	}
	vm.depth++
	defer func() { vm.depth-- }()

	for _, n := range nodes {
		vm.Steps++
		if vm.Steps > vm.MaxSteps {
			return fmt.Errorf("step limit (%d) exceeded", vm.MaxSteps)
		}
		if n.IsQuot {
			if err := vm.push(QuotVal(nil, n.Items)); err != nil {
				return err
			}
			continue
		}
		switch n.Atom {
		case goy.AtomInt:
			if err := vm.push(IntVal(int32(n.Int))); err != nil {
				return err
			}
		case goy.AtomFloat:
			if err := vm.push(FloatVal(float32(n.Float))); err != nil {
				return err
			}
		case goy.AtomBool:
			if err := vm.push(BoolVal(n.Bool)); err != nil {
				return err
			}
		case goy.AtomSym:
			if err := vm.execWord(n.Sym); err != nil {
				return err
			}
		default:
			return fmt.Errorf("unsupported literal in Goya")
		}
	}
	return nil
}

func euclidDivMod32(a, b int32) (int32, int32) {
	q := a / b
	r := a % b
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

func selectVal(cond bool, tVal, fVal Value) (Value, error) {
	if tVal.IsNumeric() && fVal.IsNumeric() {
		if tVal.Kind == KindInt && fVal.Kind == KindInt {
			if cond {
				return tVal, nil
			}
			return fVal, nil
		}
		if cond {
			return FloatVal(tVal.AsF32()), nil
		}
		return FloatVal(fVal.AsF32()), nil
	}
	if !tVal.Shape.Equal(fVal.Shape) || (tVal.Kind != KindBool && tVal.Kind != KindPair) {
		return Value{}, fmt.Errorf("select: mismatched or non-register shapes %s vs %s",
			tVal.Shape.String(), fVal.Shape.String())
	}
	if cond {
		return tVal, nil
	}
	return fVal, nil
}

func (vm *VM) execWord(name string) error {
	if body, ok := vm.Dict[name]; ok {
		return vm.EvalNodes(body)
	}
	switch name {
	case "dup", "^":
		v, err := vm.pop(name)
		if err != nil {
			return err
		}
		_ = vm.push(v)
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
		_ = vm.push(b)
		return vm.push(a)
	case "dip", `\`:
		q, err := vm.popQuot(name)
		if err != nil {
			return err
		}
		x, err := vm.pop(name)
		if err != nil {
			return err
		}
		if err := vm.execQuot(q); err != nil {
			return err
		}
		return vm.push(x)

	case "pair", ",":
		b, err := vm.pop(name)
		if err != nil {
			return err
		}
		a, err := vm.pop(name)
		if err != nil {
			return err
		}
		pv, err := PairVal(a, b)
		if err != nil {
			return err
		}
		return vm.push(pv)
	case "unpair", ".":
		p, err := vm.pop(name)
		if err != nil {
			return err
		}
		if p.Kind != KindPair {
			return fmt.Errorf("%s: expected pair, got %s", name, p.String())
		}
		_ = vm.push(*p.Left)
		return vm.push(*p.Right)

	case "i":
		q, err := vm.popQuot("i")
		if err != nil {
			return err
		}
		return vm.execQuot(q)
	case "curry", "'":
		q, err := vm.popQuot(name)
		if err != nil {
			return err
		}
		x, err := vm.pop(name)
		if err != nil {
			return err
		}
		if x.Kind == KindQuot {
			return fmt.Errorf("%s: expected data value to capture (use concatenation inside quotations for code)", name)
		}
		bound := make([]Value, 0, len(q.Bound)+1)
		bound = append(bound, x)
		bound = append(bound, q.Bound...)
		return vm.push(QuotVal(bound, q.Nodes))

	case "+":
		b, err := vm.popNum("+")
		if err != nil {
			return err
		}
		a, err := vm.popNum("+")
		if err != nil {
			return err
		}
		vm.OpHalfUnits += 2 // 1.0
		if a.Kind == KindInt && b.Kind == KindInt {
			return vm.push(IntVal(a.I32 + b.I32))
		}
		return vm.push(FloatVal(a.AsF32() + b.AsF32()))
	case "-":
		b, err := vm.popNum("-")
		if err != nil {
			return err
		}
		a, err := vm.popNum("-")
		if err != nil {
			return err
		}
		vm.OpHalfUnits += 2 // 1.0
		if a.Kind == KindInt && b.Kind == KindInt {
			return vm.push(IntVal(a.I32 - b.I32))
		}
		return vm.push(FloatVal(a.AsF32() - b.AsF32()))
	case "*":
		b, err := vm.popNum("*")
		if err != nil {
			return err
		}
		a, err := vm.popNum("*")
		if err != nil {
			return err
		}
		vm.OpHalfUnits += 2 // 1.0
		if a.Kind == KindInt && b.Kind == KindInt {
			return vm.push(IntVal(a.I32 * b.I32))
		}
		return vm.push(FloatVal(a.AsF32() * b.AsF32()))
	case "/":
		b, err := vm.popNum("/")
		if err != nil {
			return err
		}
		a, err := vm.popNum("/")
		if err != nil {
			return err
		}
		vm.OpHalfUnits += 8 // 4.0
		if a.Kind == KindInt && b.Kind == KindInt {
			if b.I32 == 0 {
				return fmt.Errorf("/: integer division by zero")
			}
			q, _ := euclidDivMod32(a.I32, b.I32)
			return vm.push(IntVal(q))
		}
		bf := b.AsF32()
		if bf == 0.0 {
			return fmt.Errorf("/: float division by zero")
		}
		return vm.push(FloatVal(a.AsF32() / bf))
	case "%":
		b, err := vm.popInt("%")
		if err != nil {
			return err
		}
		a, err := vm.popInt("%")
		if err != nil {
			return err
		}
		if b == 0 {
			return fmt.Errorf("%%: modulo by zero")
		}
		vm.OpHalfUnits += 8 // 4.0
		_, r := euclidDivMod32(a, b)
		return vm.push(IntVal(r))
	case "sin":
		x, err := vm.popNum("sin")
		if err != nil {
			return err
		}
		vm.OpHalfUnits += 8 // 4.0
		return vm.push(FloatVal(float32(math.Sin(float64(x.AsF32())))))
	case "cos":
		x, err := vm.popNum("cos")
		if err != nil {
			return err
		}
		vm.OpHalfUnits += 8 // 4.0
		return vm.push(FloatVal(float32(math.Cos(float64(x.AsF32())))))
	case "exp":
		x, err := vm.popNum("exp")
		if err != nil {
			return err
		}
		vm.OpHalfUnits += 8 // 4.0
		return vm.push(FloatVal(float32(math.Exp(float64(x.AsF32())))))
	case "sqrt":
		x, err := vm.popNum("sqrt")
		if err != nil {
			return err
		}
		xf := x.AsF32()
		if xf < 0 {
			if xf > -1e-6 {
				xf = 0
			} else {
				return fmt.Errorf("sqrt: negative argument %v", xf)
			}
		}
		vm.OpHalfUnits += 8 // 4.0
		return vm.push(FloatVal(float32(math.Sqrt(float64(xf)))))

	case "=":
		b, err := vm.pop("=")
		if err != nil {
			return err
		}
		a, err := vm.pop("=")
		if err != nil {
			return err
		}
		vm.OpHalfUnits += 2 // 1.0
		if a.IsNumeric() && b.IsNumeric() {
			if a.Kind == KindInt && b.Kind == KindInt {
				return vm.push(BoolVal(a.I32 == b.I32))
			}
			return vm.push(BoolVal(a.AsF32() == b.AsF32()))
		}
		if a.Kind == KindBool && b.Kind == KindBool {
			return vm.push(BoolVal(a.Bool == b.Bool))
		}
		return fmt.Errorf("=: only scalar numbers/bools supported on GPU (got %s and %s)", a.Shape.String(), b.Shape.String())
	case "<":
		b, err := vm.popNum("<")
		if err != nil {
			return err
		}
		a, err := vm.popNum("<")
		if err != nil {
			return err
		}
		vm.OpHalfUnits += 2 // 1.0
		if a.Kind == KindInt && b.Kind == KindInt {
			return vm.push(BoolVal(a.I32 < b.I32))
		}
		return vm.push(BoolVal(a.AsF32() < b.AsF32()))
	case ">":
		b, err := vm.popNum(">")
		if err != nil {
			return err
		}
		a, err := vm.popNum(">")
		if err != nil {
			return err
		}
		vm.OpHalfUnits += 2 // 1.0
		if a.Kind == KindInt && b.Kind == KindInt {
			return vm.push(BoolVal(a.I32 > b.I32))
		}
		return vm.push(BoolVal(a.AsF32() > b.AsF32()))
	case "select":
		fVal, err := vm.pop("select")
		if err != nil {
			return err
		}
		tVal, err := vm.pop("select")
		if err != nil {
			return err
		}
		cond, err := vm.popBool("select")
		if err != nil {
			return err
		}
		out, err := selectVal(cond, tVal, fVal)
		if err != nil {
			return err
		}
		vm.OpHalfUnits += 2 // 1.0
		return vm.push(out)

	case "not":
		b, err := vm.popBool("not")
		if err != nil {
			return err
		}
		vm.OpHalfUnits += 2 // 1.0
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
		vm.OpHalfUnits += 2 // 1.0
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
		vm.OpHalfUnits += 2 // 1.0
		return vm.push(BoolVal(a || b))

	case "branch":
		fQ, err := vm.popQuot("branch")
		if err != nil {
			return err
		}
		tQ, err := vm.popQuot("branch")
		if err != nil {
			return err
		}
		cond, err := vm.popBool("branch")
		if err != nil {
			return err
		}
		vm.OpHalfUnits += 2 // +1.0 structured branch overhead
		if cond {
			return vm.execQuot(tQ)
		}
		return vm.execQuot(fQ)

	case "while":
		bodyQ, err := vm.popQuot("while")
		if err != nil {
			return err
		}
		condQ, err := vm.popQuot("while")
		if err != nil {
			return err
		}
		state, err := vm.pop("while")
		if err != nil {
			return err
		}
		if state.Kind == KindQuot || state.Kind == KindArray {
			return fmt.Errorf("while: loop state must be register scalar or pair (got %s)", state.Shape.String())
		}
		initShape := state.Shape
		for {
			vm.Steps++
			if vm.Steps > vm.MaxSteps {
				return fmt.Errorf("step limit (%d) exceeded in while", vm.MaxSteps)
			}
			vm.OpHalfUnits += 4 // +2.0 dynamic loop-carry / branch overhead per condition check
			cvm := vm.subVM(state)
			if err := cvm.execQuot(condQ); err != nil {
				return err
			}
			vm.Steps = cvm.Steps
			vm.OpHalfUnits = cvm.OpHalfUnits
			if len(cvm.Stack) != 1 || cvm.Stack[0].Kind != KindBool {
				return fmt.Errorf("while: cond quotation must map (state -- bool), left %d items", len(cvm.Stack))
			}
			if !cvm.Stack[0].Bool {
				return vm.push(state)
			}
			bvm := vm.subVM(state)
			if err := bvm.execQuot(bodyQ); err != nil {
				return err
			}
			vm.Steps = bvm.Steps
			vm.OpHalfUnits = bvm.OpHalfUnits
			if len(bvm.Stack) != 1 || !bvm.Stack[0].Shape.Equal(initShape) {
				gotStr := "(wrong arity)"
				if len(bvm.Stack) == 1 {
					gotStr = bvm.Stack[0].Shape.String()
				}
				return fmt.Errorf("while: body must preserve state shape %s, got %s", initShape.String(), gotStr)
			}
			state = bvm.Stack[0]
		}

	case "map":
		q, err := vm.popQuot("map")
		if err != nil {
			return err
		}
		arr, err := vm.popArray("map")
		if err != nil {
			return err
		}
		out := make([]Value, len(arr.Elems))
		for i, el := range arr.Elems {
			sub := vm.subVM(el)
			if err := sub.execQuot(q); err != nil {
				return err
			}
			vm.Steps = sub.Steps
			vm.OpHalfUnits = sub.OpHalfUnits
			if len(sub.Stack) != 1 {
				return fmt.Errorf("map: quotation must map (elem -- elem'), left %d items", len(sub.Stack))
			}
			out[i] = sub.Stack[0]
		}
		av, err := ArrayVal(out)
		if err != nil {
			return err
		}
		return vm.push(av)

	case "zip":
		q, err := vm.popQuot("zip")
		if err != nil {
			return err
		}
		arrB, err := vm.popArray("zip")
		if err != nil {
			return err
		}
		arrA, err := vm.popArray("zip")
		if err != nil {
			return err
		}
		if len(arrA.Elems) != len(arrB.Elems) {
			return fmt.Errorf("zip: length mismatch %d vs %d", len(arrA.Elems), len(arrB.Elems))
		}
		out := make([]Value, len(arrA.Elems))
		for i := range arrA.Elems {
			sub := vm.subVM(arrA.Elems[i], arrB.Elems[i])
			if err := sub.execQuot(q); err != nil {
				return err
			}
			vm.Steps = sub.Steps
			vm.OpHalfUnits = sub.OpHalfUnits
			if len(sub.Stack) != 1 {
				return fmt.Errorf("zip: quotation must map (a b -- c), left %d items", len(sub.Stack))
			}
			out[i] = sub.Stack[0]
		}
		av, err := ArrayVal(out)
		if err != nil {
			return err
		}
		return vm.push(av)

	case "reduce":
		op, err := vm.popQuot("reduce")
		if err != nil {
			return err
		}
		acc, err := vm.pop("reduce")
		if err != nil {
			return err
		}
		if acc.Kind == KindQuot || acc.Kind == KindArray {
			return fmt.Errorf("reduce: accumulator must be scalar or pair (got %s)", acc.Shape.String())
		}
		arr, err := vm.popArray("reduce")
		if err != nil {
			return err
		}
		accShape := acc.Shape
		for _, el := range arr.Elems {
			sub := vm.subVM(acc, el)
			if err := sub.execQuot(op); err != nil {
				return err
			}
			vm.Steps = sub.Steps
			vm.OpHalfUnits = sub.OpHalfUnits
			if len(sub.Stack) != 1 || !sub.Stack[0].Shape.Equal(accShape) {
				return fmt.Errorf("reduce: step must preserve accumulator shape %s", accShape.String())
			}
			acc = sub.Stack[0]
		}
		return vm.push(acc)

	case "rotate":
		k, err := vm.popInt("rotate")
		if err != nil {
			return err
		}
		arr, err := vm.popArray("rotate")
		if err != nil {
			return err
		}
		n := len(arr.Elems)
		out := make([]Value, n)
		for i := 0; i < n; i++ {
			idx := (i + int(k)) % n
			if idx < 0 {
				idx += n
			}
			out[i] = arr.Elems[idx]
		}
		av, _ := ArrayVal(out)
		return vm.push(av)

	case "shift3d":
		dV, err := vm.pop("shift3d")
		if err != nil {
			return err
		}
		dimV, err := vm.pop("shift3d")
		if err != nil {
			return err
		}
		arr, err := vm.popArray("shift3d")
		if err != nil {
			return err
		}
		unpackI3 := func(v Value, label string) (int, int, int, error) {
			if v.Kind != KindPair || v.Left.Kind != KindInt || v.Right.Kind != KindPair ||
				v.Right.Left.Kind != KindInt || v.Right.Right.Kind != KindInt {
				return 0, 0, 0, fmt.Errorf("shift3d: %s must be (i32, (i32, i32)), got %s", label, v.Shape.String())
			}
			return int(v.Left.I32), int(v.Right.Left.I32), int(v.Right.Right.I32), nil
		}
		nx, ny, nz, err := unpackI3(dimV, "dims")
		if err != nil {
			return err
		}
		dx, dy, dz, err := unpackI3(dV, "delta")
		if err != nil {
			return err
		}
		n := len(arr.Elems)
		if nx <= 0 || ny <= 0 || nz <= 0 || nx*ny*nz != n {
			return fmt.Errorf("shift3d: dims (%d, %d, %d) product %d != array length %d", nx, ny, nz, nx*ny*nz, n)
		}
		emod := func(a, m int) int {
			r := a % m
			if r < 0 {
				r += m
			}
			return r
		}
		out := make([]Value, n)
		for ix := 0; ix < nx; ix++ {
			sx := emod(ix+dx, nx)
			for iy := 0; iy < ny; iy++ {
				sy := emod(iy+dy, ny)
				for iz := 0; iz < nz; iz++ {
					sz := emod(iz+dz, nz)
					out[(ix*ny+iy)*nz+iz] = arr.Elems[(sx*ny+sy)*nz+sz]
				}
			}
		}
		av, _ := ArrayVal(out)
		return vm.push(av)

	case "slice":
		dropEnd, err := vm.popInt("slice")
		if err != nil {
			return err
		}
		start, err := vm.popInt("slice")
		if err != nil {
			return err
		}
		arr, err := vm.popArray("slice")
		if err != nil {
			return err
		}
		n := int32(len(arr.Elems))
		if start < 0 || dropEnd < 0 || start+dropEnd >= n {
			return fmt.Errorf("slice: invalid bounds start=%d drop_end=%d for length %d", start, dropEnd, n)
		}
		av, err := ArrayVal(arr.Elems[start : n-dropEnd])
		if err != nil {
			return err
		}
		return vm.push(av)

	case "at":
		idx, err := vm.popInt("at")
		if err != nil {
			return err
		}
		arr, err := vm.popArray("at")
		if err != nil {
			return err
		}
		if idx < 0 || int(idx) >= len(arr.Elems) {
			return fmt.Errorf("at: index %d out of bounds [0, %d)", idx, len(arr.Elems))
		}
		vm.OpHalfUnits += 3 // 1.5
		return vm.push(arr.Elems[idx])

	case "length":
		arr, err := vm.popArray("length")
		if err != nil {
			return err
		}
		return vm.push(IntVal(int32(len(arr.Elems))))

	default:
		return fmt.Errorf("unknown word %q", name)
	}
}
