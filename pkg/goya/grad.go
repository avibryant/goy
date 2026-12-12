package goya

import (
	"fmt"
	"strings"

	"goy/pkg/goy"
)

// =============================================================================
// 1. Higher-Order Quotation Defunctionalizer (`.goya` -> First-Order `.goya`)
// =============================================================================
//
// DefunctionalizeSeq eliminates stack-resident quotations (`curry`, `i`, `dip`,
// dictionary macro calls, and combinators like `pair_map`, `pair_with`, `pair_zip`,
// `sum_cp`) into a flat first-order `.goya` AST where quotations appear ONLY as the
// static block arguments to `map`, `zip`, `reduce`, and `branch`.
//
// Representation invariant:
//   - Every data item occupies 1 runtime stack slot.
//   - An uncurried quotation (`CurryDepth == 0`) occupies 0 runtime stack slots.
//   - A curried quotation (`CurryDepth >= 1`) stores its bound values packed as a
//     single right-nested tuple in 1 runtime stack slot at the quotation's stack position.

type dfItem struct {
	IsQuot       bool
	Shape        Shape // data shape (or packed payload shape when IsQuot && CurryDepth > 0)
	CurryDepth   int   // number of curried data values packed in runtime slot
	QuotBody     []goy.Node
}

func (it dfItem) hasSlot() bool {
	return !it.IsQuot || it.CurryDepth > 0
}

type dfState struct {
	dict  map[string][]goy.Node
	stack []dfItem
	out   []goy.Node
	depth int
}

func (s *dfState) push(it dfItem) { s.stack = append(s.stack, it) }
func (s *dfState) pop(op string) (dfItem, error) {
	if len(s.stack) == 0 {
		return dfItem{}, fmt.Errorf("defunc %s: stack underflow", op)
	}
	it := s.stack[len(s.stack)-1]
	s.stack = s.stack[:len(s.stack)-1]
	return it, nil
}

func (s *dfState) emit(ns ...goy.Node) {
	s.out = append(s.out, ns...)
}

func unpackCurryShapes(packed Shape, depth int) []Shape {
	if depth <= 0 {
		return nil
	}
	res := make([]Shape, 0, depth)
	cur := packed
	for i := 0; i < depth-1; i++ {
		res = append(res, *cur.Left)
		cur = *cur.Right
	}
	res = append(res, cur)
	return res
}

func unpackCurryNodes(depth int) []goy.Node {
	if depth <= 1 {
		return nil
	}
	ns := make([]goy.Node, depth-1)
	for i := range ns {
		ns[i] = goy.SymNode("unpair")
	}
	return ns
}

func rewriteNodesToV2Sigils(ns []goy.Node) []goy.Node {
	out := make([]goy.Node, len(ns))
	for i, n := range ns {
		if n.IsQuot {
			out[i] = goy.Node{IsQuot: true, Items: rewriteNodesToV2Sigils(n.Items)}
		} else if n.Atom == goy.AtomSym {
			if sig, ok := goy.LegacyToSigil(n.Sym); ok {
				out[i] = goy.SymNode(sig)
			} else {
				out[i] = n
			}
		} else {
			out[i] = n
		}
	}
	return out
}

// DefunctionalizeSeq lowers any Goya AST sequence (given input `inShapes`) into a first-order Goya AST.
func DefunctionalizeSeq(dict map[string][]goy.Node, seq []goy.Node, inShapes []Shape) ([]goy.Node, []Shape, error) {
	st := &dfState{dict: dict}
	for _, sh := range inShapes {
		st.push(dfItem{Shape: sh})
	}
	if err := st.evalSeq(seq); err != nil {
		return nil, nil, err
	}
	outShapes := make([]Shape, 0, len(st.stack))
	for _, it := range st.stack {
		if it.IsQuot {
			return nil, nil, fmt.Errorf("defunc: sequence cannot leave unapplied quotation on final stack")
		}
		outShapes = append(outShapes, it.Shape)
	}
	return rewriteNodesToV2Sigils(st.out), outShapes, nil
}

func (s *dfState) evalSubIsolated(initShapes []Shape, q dfItem) ([]goy.Node, []Shape, error) {
	sub := &dfState{dict: s.dict, depth: s.depth + 1}
	for _, sh := range initShapes {
		sub.push(dfItem{Shape: sh})
	}
	var prefix []goy.Node
	if q.CurryDepth > 0 {
		// Runtime isolated sub-stack receives packed payload on top; unpack it into individual bound values.
		prefix = unpackCurryNodes(q.CurryDepth)
		for _, bsh := range unpackCurryShapes(q.Shape, q.CurryDepth) {
			sub.push(dfItem{Shape: bsh})
		}
	}
	if err := sub.evalSeq(q.QuotBody); err != nil {
		return nil, nil, err
	}
	outShapes := make([]Shape, 0, len(sub.stack))
	for _, it := range sub.stack {
		if it.IsQuot {
			return nil, nil, fmt.Errorf("defunc: isolated block left quotation on stack")
		}
		outShapes = append(outShapes, it.Shape)
	}
	return append(prefix, sub.out...), outShapes, nil
}

func (s *dfState) evalSeq(nodes []goy.Node) error {
	if s.depth > 256 {
		return fmt.Errorf("defunc depth exceeded")
	}
	s.depth++
	defer func() { s.depth-- }()

	for _, n := range nodes {
		if n.IsQuot {
			s.push(dfItem{IsQuot: true, QuotBody: goy.CloneNodes(n.Items)})
			continue
		}
		switch n.Atom {
		case goy.AtomInt:
			s.emit(n)
			s.push(dfItem{Shape: ScalarShape(KindInt)})
		case goy.AtomFloat:
			s.emit(n)
			s.push(dfItem{Shape: ScalarShape(KindFloat)})
		case goy.AtomBool:
			s.emit(n)
			s.push(dfItem{Shape: ScalarShape(KindBool)})
		case goy.AtomSym:
			if err := s.evalWord(n.Sym); err != nil {
				return err
			}
		default:
			return fmt.Errorf("defunc: unsupported literal")
		}
	}
	return nil
}

func (s *dfState) evalWord(name string) error {
	if body, ok := s.dict[name]; ok {
		return s.evalSeq(body)
	}
	switch name {
	case "dup", "^":
		v, err := s.pop(name)
		if err != nil {
			return err
		}
		if v.hasSlot() {
			s.emit(goy.SymNode("^"))
		}
		s.push(v)
		s.push(v)
		return nil

	case "drop", "_":
		v, err := s.pop(name)
		if err != nil {
			return err
		}
		if v.hasSlot() {
			s.emit(goy.SymNode("_"))
		}
		return nil

	case "swap", "~":
		b, err := s.pop(name)
		if err != nil {
			return err
		}
		a, err := s.pop(name)
		if err != nil {
			return err
		}
		if a.hasSlot() && b.hasSlot() {
			s.emit(goy.SymNode("~"))
		}
		s.push(b)
		s.push(a)
		return nil

	case "dip", `\`:
		q, err := s.pop(name)
		if err != nil {
			return err
		}
		if !q.IsQuot {
			return fmt.Errorf("defunc %s: expected quotation", name)
		}
		x, err := s.pop(name)
		if err != nil {
			return err
		}
		// If q has a runtime curried payload AND x has a runtime slot, runtime stack is [..., x, q_payload].
		// Swap them so q_payload sits below x before dipping!
		if q.hasSlot() && x.hasSlot() {
			s.emit(goy.SymNode("~"))
		}
		savedOut := s.out
		s.out = nil
		if err := s.execQuotInline(q); err != nil {
			return err
		}
		innerNodes := s.out
		s.out = savedOut
		if x.hasSlot() {
			if len(innerNodes) > 0 {
				s.emit(goy.QuotNode(innerNodes), goy.SymNode(`\`))
			}
		} else {
			s.emit(innerNodes...)
		}
		s.push(x)
		return nil

	case "i":
		q, err := s.pop("i")
		if err != nil {
			return err
		}
		if !q.IsQuot {
			return fmt.Errorf("defunc i: expected quotation")
		}
		return s.execQuotInline(q)

	case "curry", "'":
		q, err := s.pop(name)
		if err != nil {
			return err
		}
		if !q.IsQuot {
			return fmt.Errorf("defunc %s: expected quotation", name)
		}
		x, err := s.pop(name)
		if err != nil {
			return err
		}
		if x.IsQuot {
			return fmt.Errorf("defunc %s: cannot capture quotation", name)
		}
		if q.CurryDepth == 0 {
			// x is already sitting in 1 runtime slot at this stack position!
			s.push(dfItem{
				IsQuot:     true,
				Shape:      x.Shape,
				CurryDepth: 1,
				QuotBody:   q.QuotBody,
			})
			return nil
		}
		// Runtime stack has [..., x, q_payload]; pack into single runtime pair slot (x, q_payload).
		s.emit(goy.SymNode(","))
		s.push(dfItem{
			IsQuot:     true,
			Shape:      PairShape(x.Shape, q.Shape),
			CurryDepth: q.CurryDepth + 1,
			QuotBody:   q.QuotBody,
		})
		return nil

	case "pair", ",":
		b, err := s.pop(name)
		if err != nil {
			return err
		}
		a, err := s.pop(name)
		if err != nil {
			return err
		}
		if a.IsQuot || b.IsQuot {
			return fmt.Errorf("defunc %s: cannot pair quotation", name)
		}
		s.emit(goy.SymNode(","))
		s.push(dfItem{Shape: PairShape(a.Shape, b.Shape)})
		return nil

	case "unpair", ".":
		p, err := s.pop(name)
		if err != nil {
			return err
		}
		if p.IsQuot || p.Shape.Kind != KindPair {
			return fmt.Errorf("defunc %s: expected pair, got %s", name, p.Shape.String())
		}
		s.emit(goy.SymNode("."))
		s.push(dfItem{Shape: *p.Shape.Left})
		s.push(dfItem{Shape: *p.Shape.Right})
		return nil

	case "+", "-", "*":
		b, err := s.pop(name)
		if err != nil {
			return err
		}
		a, err := s.pop(name)
		if err != nil {
			return err
		}
		s.emit(goy.SymNode(name))
		outK := KindFloat
		if a.Shape.Kind == KindInt && b.Shape.Kind == KindInt {
			outK = KindInt
		}
		s.push(dfItem{Shape: ScalarShape(outK)})
		return nil

	case "/":
		b, err := s.pop("/")
		if err != nil {
			return err
		}
		a, err := s.pop("/")
		if err != nil {
			return err
		}
		s.emit(goy.SymNode("/"))
		outK := KindFloat
		if a.Shape.Kind == KindInt && b.Shape.Kind == KindInt {
			outK = KindInt
		}
		s.push(dfItem{Shape: ScalarShape(outK)})
		return nil

	case "%":
		_, err := s.pop("%")
		if err != nil {
			return err
		}
		_, err = s.pop("%")
		if err != nil {
			return err
		}
		s.emit(goy.SymNode("%"))
		s.push(dfItem{Shape: ScalarShape(KindInt)})
		return nil

	case "sin", "cos", "exp", "sqrt":
		_, err := s.pop(name)
		if err != nil {
			return err
		}
		s.emit(goy.SymNode(name))
		s.push(dfItem{Shape: ScalarShape(KindFloat)})
		return nil

	case "=", "<", ">", "and", "or":
		_, err := s.pop(name)
		if err != nil {
			return err
		}
		_, err = s.pop(name)
		if err != nil {
			return err
		}
		s.emit(goy.SymNode(name))
		s.push(dfItem{Shape: ScalarShape(KindBool)})
		return nil

	case "not":
		_, err := s.pop("not")
		if err != nil {
			return err
		}
		s.emit(goy.SymNode("not"))
		s.push(dfItem{Shape: ScalarShape(KindBool)})
		return nil

	case "select":
		fV, err := s.pop("select")
		if err != nil {
			return err
		}
		tV, err := s.pop("select")
		if err != nil {
			return err
		}
		_, err = s.pop("select")
		if err != nil {
			return err
		}
		s.emit(goy.SymNode("select"))
		outSh := tV.Shape
		if (tV.Shape.Kind == KindFloat || tV.Shape.Kind == KindInt) &&
			(fV.Shape.Kind == KindFloat || fV.Shape.Kind == KindInt) &&
			tV.Shape.Kind != fV.Shape.Kind {
			outSh = ScalarShape(KindFloat)
		}
		s.push(dfItem{Shape: outSh})
		return nil

	case "map":
		q, err := s.pop("map")
		if err != nil {
			return err
		}
		arr, err := s.pop("map")
		if err != nil {
			return err
		}
		if !q.IsQuot || arr.Shape.Kind != KindArray {
			return fmt.Errorf("defunc map: invalid arguments")
		}
		bodyNodes, outSh, err := s.evalSubIsolated([]Shape{*arr.Shape.Elem}, q)
		if err != nil {
			return err
		}
		if len(outSh) != 1 {
			return fmt.Errorf("defunc map: block must produce 1 item, got %d", len(outSh))
		}
		if q.hasSlot() {
			s.emit(goy.QuotNode(bodyNodes), goy.SymNode("curry"), goy.SymNode("map"))
		} else {
			s.emit(goy.QuotNode(bodyNodes), goy.SymNode("map"))
		}
		s.push(dfItem{Shape: ArrayShape(arr.Shape.ArrayLen, outSh[0])})
		return nil

	case "zip":
		q, err := s.pop("zip")
		if err != nil {
			return err
		}
		arrB, err := s.pop("zip")
		if err != nil {
			return err
		}
		arrA, err := s.pop("zip")
		if err != nil {
			return err
		}
		if !q.IsQuot || arrA.Shape.Kind != KindArray || arrB.Shape.Kind != KindArray {
			return fmt.Errorf("defunc zip: invalid arguments")
		}
		// Normalize curried or uncurried zip into `[ pair ] zip` followed by `map` so AD has a single canonical map!
		bodyNodes, outSh, err := s.evalSubIsolated([]Shape{*arrA.Shape.Elem, *arrB.Shape.Elem}, q)
		if err != nil {
			return err
		}
		if len(outSh) != 1 {
			return fmt.Errorf("defunc zip: block must produce 1 item")
		}
		pairZip := []goy.Node{goy.QuotNode([]goy.Node{goy.SymNode("pair")}), goy.SymNode("zip")}
		if q.hasSlot() {
			// Runtime stack is [..., arrA, arrB, q_payload]; dip `[ pair ] zip` underneath q_payload, then `[ [unpair] dip body ] curry map`!
			s.emit(goy.QuotNode(pairZip), goy.SymNode("dip"))
			unpPrefix := []goy.Node{goy.QuotNode([]goy.Node{goy.SymNode("unpair")}), goy.SymNode("dip")}
			s.emit(goy.QuotNode(append(unpPrefix, bodyNodes...)), goy.SymNode("curry"), goy.SymNode("map"))
		} else {
			s.emit(goy.QuotNode(bodyNodes), goy.SymNode("zip"))
		}
		s.push(dfItem{Shape: ArrayShape(arrA.Shape.ArrayLen, outSh[0])})
		return nil

	case "reduce":
		q, err := s.pop("reduce")
		if err != nil {
			return err
		}
		initV, err := s.pop("reduce")
		if err != nil {
			return err
		}
		arr, err := s.pop("reduce")
		if err != nil {
			return err
		}
		if !q.IsQuot || arr.Shape.Kind != KindArray {
			return fmt.Errorf("defunc reduce: invalid arguments")
		}
		bodyNodes, outSh, err := s.evalSubIsolated([]Shape{initV.Shape, *arr.Shape.Elem}, q)
		if err != nil {
			return err
		}
		if len(outSh) != 1 || !outSh[0].Equal(initV.Shape) {
			return fmt.Errorf("defunc reduce: step must preserve acc shape %s", initV.Shape.String())
		}
		if q.hasSlot() {
			s.emit(goy.QuotNode(bodyNodes), goy.SymNode("curry"), goy.SymNode("reduce"))
		} else {
			s.emit(goy.QuotNode(bodyNodes), goy.SymNode("reduce"))
		}
		s.push(dfItem{Shape: initV.Shape})
		return nil

	case "at":
		_, err := s.pop("at")
		if err != nil {
			return err
		}
		arr, err := s.pop("at")
		if err != nil {
			return err
		}
		s.emit(goy.SymNode("at"))
		s.push(dfItem{Shape: *arr.Shape.Elem})
		return nil

	case "length":
		_, err := s.pop("length")
		if err != nil {
			return err
		}
		s.emit(goy.SymNode("length"))
		s.push(dfItem{Shape: ScalarShape(KindInt)})
		return nil

	case "rotate":
		_, err := s.pop("rotate")
		if err != nil {
			return err
		}
		arr, err := s.pop("rotate")
		if err != nil {
			return err
		}
		s.emit(goy.SymNode("rotate"))
		s.push(arr)
		return nil

	case "shift3d":
		_, err := s.pop("shift3d")
		if err != nil {
			return err
		}
		_, err = s.pop("shift3d")
		if err != nil {
			return err
		}
		arr, err := s.pop("shift3d")
		if err != nil {
			return err
		}
		s.emit(goy.SymNode("shift3d"))
		s.push(arr)
		return nil

	case "slice":
		dropEnd, err := s.pop("slice")
		if err != nil {
			return err
		}
		startV, err := s.pop("slice")
		if err != nil {
			return err
		}
		arr, err := s.pop("slice")
		if err != nil {
			return err
		}
		_ = dropEnd
		_ = startV
		// Check trailing two emitted integer literals for slice bounds
		if len(s.out) < 2 || s.out[len(s.out)-1].Atom != goy.AtomInt || s.out[len(s.out)-2].Atom != goy.AtomInt {
			return fmt.Errorf("defunc slice: bounds must be integer literals")
		}
		stIdx := int(s.out[len(s.out)-2].Int)
		deIdx := int(s.out[len(s.out)-1].Int)
		s.emit(goy.SymNode("slice"))
		s.push(dfItem{Shape: ArrayShape(arr.Shape.ArrayLen-stIdx-deIdx, *arr.Shape.Elem)})
		return nil

	default:
		return fmt.Errorf("defunc: unsupported word %q", name)
	}
}

func (s *dfState) execQuotInline(q dfItem) error {
	if q.CurryDepth > 0 {
		// Top of runtime stack holds q's packed payload; unpack it onto s.stack!
		s.emit(unpackCurryNodes(q.CurryDepth)...)
		for _, bsh := range unpackCurryShapes(q.Shape, q.CurryDepth) {
			s.push(dfItem{Shape: bsh})
		}
	}
	return s.evalSeq(q.QuotBody)
}

// =============================================================================
// 2. Concatenative Source-to-Source Reverse-Mode Automatic Differentiation
// =============================================================================
//
// Exploits concatenative categorical duality:
//   (f g)† = g† f†
//   dup†   = +       |  +†      = dup
//   drop†  = zero    |  lit†    = drop
//   swap†  = swap    |  pair†   = unpair   |  unpair† = pair
//   ([Q] dip)† = [Q†] dip
//
// Only nonlinear operations with active differentiable operands (`*`, `/`, `sin`,
// `cos`, `exp`, `sqrt`, `select`, `map`, `zip`, `reduce`) record minimal primal
// values onto an unboxed nested-`pair` functional tape at the bottom of each scope.

type adVal struct {
	Shape    Shape
	Active   bool
	Left     *adVal
	Right    *adVal
	Elem     *adVal
	ConstLit *goy.Node // set if compile-time scalar literal
	AccTag   int       // used solely by checkIdentityAcc (1 = exact unit acc, -1 = invalid use)
}

func makeADVal(s Shape, active bool) adVal {
	switch s.Kind {
	case KindFloat:
		return adVal{Shape: s, Active: active}
	case KindInt, KindBool:
		return adVal{Shape: s, Active: false}
	case KindPair:
		l := makeADVal(*s.Left, active)
		r := makeADVal(*s.Right, active)
		return adVal{Shape: s, Active: l.AnyActive() || r.AnyActive(), Left: &l, Right: &r}
	case KindArray:
		el := makeADVal(*s.Elem, active)
		return adVal{Shape: s, Active: el.AnyActive(), Elem: &el}
	}
	return adVal{Shape: s}
}

func (v adVal) AnyActive() bool {
	switch v.Shape.Kind {
	case KindFloat:
		return v.Active
	case KindPair:
		return v.Left.AnyActive() || v.Right.AnyActive()
	case KindArray:
		return v.Elem.AnyActive()
	}
	return false
}

func pairADVal(a, b adVal) adVal {
	la, rb := a, b
	return adVal{
		Shape:  PairShape(a.Shape, b.Shape),
		Active: a.AnyActive() || b.AnyActive(),
		Left:   &la,
		Right:  &rb,
	}
}

func shapeHasArray(s Shape) bool {
	if s.Kind == KindArray {
		return true
	}
	if s.Kind == KindPair {
		return shapeHasArray(*s.Left) || shapeHasArray(*s.Right)
	}
	return false
}

// zeroFromTemplateNodes transforms an existing runtime value `[tmpl : s] -> [zero : s]` for arbitrary shapes (including nested arrays).
func zeroFromTemplateNodes(s Shape) []goy.Node {
	switch s.Kind {
	case KindFloat:
		return []goy.Node{goy.SymNode("drop"), goy.FloatNode(0.0)}
	case KindInt:
		return []goy.Node{goy.SymNode("drop"), goy.IntNode(0)}
	case KindBool:
		return []goy.Node{goy.SymNode("drop"), goy.BoolNode(false)}
	case KindPair:
		zL := zeroFromTemplateNodes(*s.Left)
		zR := zeroFromTemplateNodes(*s.Right)
		out := []goy.Node{goy.SymNode("unpair"), goy.QuotNode(zL), goy.SymNode("dip")}
		out = append(out, zR...)
		out = append(out, goy.SymNode("pair"))
		return out
	case KindArray:
		return []goy.Node{goy.QuotNode(zeroFromTemplateNodes(*s.Elem)), goy.SymNode("map")}
	}
	return nil
}

// ZeroShapeNodes emits `.goya` nodes constructing a zero cotangent of scalar/pair shape `s`.
func ZeroShapeNodes(s Shape) ([]goy.Node, error) {
	switch s.Kind {
	case KindFloat:
		return []goy.Node{goy.FloatNode(0.0)}, nil
	case KindInt:
		return []goy.Node{goy.IntNode(0)}, nil
	case KindBool:
		return []goy.Node{goy.BoolNode(false)}, nil
	case KindPair:
		ln, err := ZeroShapeNodes(*s.Left)
		if err != nil {
			return nil, err
		}
		rn, err := ZeroShapeNodes(*s.Right)
		if err != nil {
			return nil, err
		}
		out := append([]goy.Node{}, ln...)
		out = append(out, rn...)
		out = append(out, goy.SymNode("pair"))
		return out, nil
	default:
		return nil, fmt.Errorf("ZeroShapeNodes: array shape %s requires template array", s.String())
	}
}

// AddShapeNodes emits `.goya` nodes summing two cotangents `[da, db] -> [da + db]` of shape `s`.
func AddShapeNodes(s Shape) []goy.Node {
	switch s.Kind {
	case KindFloat:
		return []goy.Node{goy.SymNode("+")}
	case KindInt, KindBool:
		return []goy.Node{goy.SymNode("drop")}
	case KindPair:
		addL := AddShapeNodes(*s.Left)
		addR := AddShapeNodes(*s.Right)
		out := []goy.Node{
			goy.QuotNode([]goy.Node{goy.SymNode("unpair")}), goy.SymNode("dip"),
			goy.SymNode("unpair"),
			goy.QuotNode([]goy.Node{goy.SymNode("swap")}), goy.SymNode("dip"),
		}
		out = append(out, addR...)
		out = append(out, goy.QuotNode(addL), goy.SymNode("dip"), goy.SymNode("pair"))
		return out
	case KindArray:
		return []goy.Node{goy.QuotNode(AddShapeNodes(*s.Elem)), goy.SymNode("zip")}
	}
	return nil
}

func dipN(depth int, inner []goy.Node) []goy.Node {
	if len(inner) == 0 {
		return nil
	}
	cur := inner
	for i := 0; i < depth; i++ {
		cur = []goy.Node{goy.QuotNode(cur), goy.SymNode("dip")}
	}
	return cur
}

// bubbleDown moves top-of-stack item underneath `k` items: `[x_1 .. x_k top] -> [top x_1 .. x_k]`.
func bubbleDown(k int) []goy.Node {
	if k <= 0 {
		return nil
	}
	if k == 1 {
		return []goy.Node{goy.SymNode("swap")}
	}
	out := []goy.Node{goy.SymNode("swap")}
	out = append(out, goy.QuotNode(bubbleDown(k-1)), goy.SymNode("dip"))
	return out
}

// bubbleUp moves bottom item above `k` items: `[bot x_1 .. x_k] -> [x_1 .. x_k bot]`.
func bubbleUp(k int) []goy.Node {
	if k <= 0 {
		return nil
	}
	if k == 1 {
		return []goy.Node{goy.SymNode("swap")}
	}
	out := []goy.Node{goy.QuotNode(bubbleUp(k-1)), goy.SymNode("dip"), goy.SymNode("swap")}
	return out
}

type adTracer struct {
	stack      []adVal
	fwd        []goy.Node
	bwdSteps   [][]goy.Node // reversed at end
	tapeShapes []Shape
}

func (t *adTracer) push(v adVal) { t.stack = append(t.stack, v) }
func (t *adTracer) pop(op string) (adVal, error) {
	if len(t.stack) == 0 {
		return adVal{}, fmt.Errorf("grad %s: stack underflow", op)
	}
	v := t.stack[len(t.stack)-1]
	t.stack = t.stack[:len(t.stack)-1]
	return v, nil
}

func (t *adTracer) emitFwd(ns ...goy.Node) {
	t.fwd = append(t.fwd, ns...)
}

func (t *adTracer) addBwd(ns ...goy.Node) {
	if len(ns) > 0 {
		t.bwdSteps = append(t.bwdSteps, ns)
	}
}

// pushTapeFwd moves the top runtime item `saved` (of `savedShape`) into the scope's bottom tape slot.
// `dataDepth` is the number of primal data items currently on the stack BELOW `saved`.
func (t *adTracer) pushTapeFwd(dataDepth int, savedShape Shape) {
	t.emitFwd(bubbleDown(dataDepth)...)
	if len(t.tapeShapes) > 0 {
		t.emitFwd(dipN(dataDepth, []goy.Node{goy.SymNode("pair")})...)
	}
	t.tapeShapes = append(t.tapeShapes, savedShape)
}

// popTapeBwd returns backward nodes that pop the current op's saved item onto TOP of a `cotDepth`-item cotangent stack,
// given `tapeCountAfterPush` (`len(t.tapeShapes)` right after the corresponding `pushTapeFwd`).
func popTapeBwd(cotDepth int, tapeCountAfterPush int) []goy.Node {
	var out []goy.Node
	if tapeCountAfterPush > 1 {
		out = append(out, dipN(cotDepth, []goy.Node{goy.SymNode("unpair")})...)
	}
	out = append(out, bubbleUp(cotDepth)...)
	return out
}

func (t *adTracer) currentTapeShape() (Shape, bool) {
	if len(t.tapeShapes) == 0 {
		return Shape{}, false
	}
	cur := t.tapeShapes[0]
	for i := 1; i < len(t.tapeShapes); i++ {
		cur = PairShape(cur, t.tapeShapes[i])
	}
	return cur, true
}

func (t *adTracer) buildBwdSeq() []goy.Node {
	var out []goy.Node
	for i := len(t.bwdSteps) - 1; i >= 0; i-- {
		out = append(out, t.bwdSteps[i]...)
	}
	return out
}

// checkIdentityAdditiveReduce checks if a defunctionalized `reduce` step body `[acc, elem(, ctx)] -> [acc']`
// is strictly identity-additive in `acc` (`acc' = acc + delta(elem, ctx)` or `cond(elem, ctx) ? acc + delta : acc`).
func checkIdentityAdditiveReduce(accShape, elemShape Shape, ctxShape *Shape, body []goy.Node) bool {
	var makeAccTag func(s Shape, tag int) adVal
	makeAccTag = func(s Shape, tag int) adVal {
		if s.Kind == KindPair {
			l := makeAccTag(*s.Left, tag)
			r := makeAccTag(*s.Right, tag)
			return adVal{Shape: s, Left: &l, Right: &r, AccTag: tag}
		}
		return adVal{Shape: s, AccTag: tag}
	}
	var hasAnyAcc func(v adVal) bool
	hasAnyAcc = func(v adVal) bool {
		if v.AccTag != 0 {
			return true
		}
		if v.Shape.Kind == KindPair {
			return hasAnyAcc(*v.Left) || hasAnyAcc(*v.Right)
		}
		return false
	}
	var allUnitAcc func(v adVal) bool
	allUnitAcc = func(v adVal) bool {
		if v.Shape.Kind == KindPair {
			return allUnitAcc(*v.Left) && allUnitAcc(*v.Right)
		}
		if v.Shape.Kind == KindFloat {
			return v.AccTag == 1
		}
		return v.AccTag == 0 || v.AccTag == 1
	}

	stack := []adVal{makeAccTag(accShape, 1), makeADVal(elemShape, false)}
	if ctxShape != nil {
		stack = append(stack, makeADVal(*ctxShape, false))
	}

	var evalChk func(st *[]adVal, ns []goy.Node) bool
	pop := func(st *[]adVal) (adVal, bool) {
		if len(*st) == 0 {
			return adVal{}, false
		}
		v := (*st)[len(*st)-1]
		*st = (*st)[:len(*st)-1]
		return v, true
	}
	push := func(st *[]adVal, v adVal) { *st = append(*st, v) }

	evalChk = func(st *[]adVal, ns []goy.Node) bool {
		for i := 0; i < len(ns); i++ {
			n := ns[i]
			if n.IsQuot {
				// Look ahead for `dip`, `map`, `zip`, `reduce`, `curry`
				if i+1 >= len(ns) || ns[i+1].IsQuot || ns[i+1].Atom != goy.AtomSym {
					return false
				}
				op := ns[i+1].Sym
				if op == "dip" || op == `\` {
					x, ok := pop(st)
					if !ok {
						return false
					}
					if !evalChk(st, n.Items) {
						return false
					}
					push(st, x)
					i++
					continue
				}
				if op == "map" || op == "zip" || op == "reduce" {
					// Inner SOACs must NOT touch `acc`!
					if op == "map" {
						arr, ok := pop(st)
						if !ok || hasAnyAcc(arr) {
							return false
						}
						sub := []adVal{makeADVal(*arr.Shape.Elem, false)}
						if !evalChk(&sub, n.Items) || len(sub) != 1 {
							return false
						}
						push(st, makeADVal(ArrayShape(arr.Shape.ArrayLen, sub[0].Shape), false))
						i++
						continue
					}
					if op == "zip" {
						b, ok1 := pop(st)
						a, ok2 := pop(st)
						if !ok1 || !ok2 || hasAnyAcc(a) || hasAnyAcc(b) {
							return false
						}
						sub := []adVal{makeADVal(*a.Shape.Elem, false), makeADVal(*b.Shape.Elem, false)}
						if !evalChk(&sub, n.Items) || len(sub) != 1 {
							return false
						}
						push(st, makeADVal(ArrayShape(a.Shape.ArrayLen, sub[0].Shape), false))
						i++
						continue
					}
					if op == "reduce" {
						initV, ok1 := pop(st)
						arr, ok2 := pop(st)
						if !ok1 || !ok2 || hasAnyAcc(initV) || hasAnyAcc(arr) {
							return false
						}
						push(st, makeADVal(initV.Shape, false))
						i++
						continue
					}
				}
				if (op == "curry" || op == "'") && i+2 < len(ns) && ns[i+2].Atom == goy.AtomSym {
					soac := ns[i+2].Sym
					ctx, ok1 := pop(st)
					if !ok1 || hasAnyAcc(ctx) {
						return false
					}
					if soac == "map" {
						arr, ok2 := pop(st)
						if !ok2 || hasAnyAcc(arr) {
							return false
						}
						sub := []adVal{makeADVal(*arr.Shape.Elem, false), makeADVal(ctx.Shape, false)}
						if !evalChk(&sub, n.Items) || len(sub) != 1 {
							return false
						}
						push(st, makeADVal(ArrayShape(arr.Shape.ArrayLen, sub[0].Shape), false))
						i += 2
						continue
					}
					if soac == "reduce" {
						initV, ok2 := pop(st)
						arr, ok3 := pop(st)
						if !ok2 || !ok3 || hasAnyAcc(initV) || hasAnyAcc(arr) {
							return false
						}
						push(st, makeADVal(initV.Shape, false))
						i += 2
						continue
					}
				}
				return false
			}
			switch n.Atom {
			case goy.AtomInt:
				push(st, adVal{Shape: ScalarShape(KindInt)})
			case goy.AtomFloat:
				push(st, adVal{Shape: ScalarShape(KindFloat)})
			case goy.AtomBool:
				push(st, adVal{Shape: ScalarShape(KindBool)})
			case goy.AtomSym:
				switch n.Sym {
				case "dup", "^":
					v, ok := pop(st)
					if !ok {
						return false
					}
					push(st, v)
					push(st, v)
				case "drop", "_":
					_, ok := pop(st)
					if !ok {
						return false
					}
				case "swap", "~":
					b, ok1 := pop(st)
					a, ok2 := pop(st)
					if !ok1 || !ok2 {
						return false
					}
					push(st, b)
					push(st, a)
				case "pair", ",":
					b, ok1 := pop(st)
					a, ok2 := pop(st)
					if !ok1 || !ok2 {
						return false
					}
					la, rb := a, b
					push(st, adVal{Shape: PairShape(a.Shape, b.Shape), Left: &la, Right: &rb})
				case "unpair", ".":
					p, ok := pop(st)
					if !ok || p.Shape.Kind != KindPair {
						return false
					}
					push(st, *p.Left)
					push(st, *p.Right)
				case "+":
					b, ok1 := pop(st)
					a, ok2 := pop(st)
					if !ok1 || !ok2 {
						return false
					}
					// If one side is unit acc (1) and the other has 0 acc, result is unit acc (1)!
					// Adding acc + acc (2) is NOT unit acc!
					if a.AccTag == 1 && b.AccTag == 0 {
						push(st, adVal{Shape: ScalarShape(KindFloat), AccTag: 1})
					} else if a.AccTag == 0 && b.AccTag == 1 {
						push(st, adVal{Shape: ScalarShape(KindFloat), AccTag: 1})
					} else if a.AccTag == 0 && b.AccTag == 0 {
						outK := KindFloat
						if a.Shape.Kind == KindInt && b.Shape.Kind == KindInt {
							outK = KindInt
						}
						push(st, adVal{Shape: ScalarShape(outK), AccTag: 0})
					} else {
						return false
					}
				case "-":
					b, ok1 := pop(st)
					a, ok2 := pop(st)
					if !ok1 || !ok2 || hasAnyAcc(b) {
						return false
					}
					if a.AccTag == 1 {
						push(st, adVal{Shape: ScalarShape(KindFloat), AccTag: 1})
					} else if a.AccTag == 0 {
						outK := KindFloat
						if a.Shape.Kind == KindInt && b.Shape.Kind == KindInt {
							outK = KindInt
						}
						push(st, adVal{Shape: ScalarShape(outK)})
					} else {
						return false
					}
				case "*", "/", "%", "=", "<", ">", "and", "or":
					b, ok1 := pop(st)
					a, ok2 := pop(st)
					if !ok1 || !ok2 || hasAnyAcc(a) || hasAnyAcc(b) {
						return false
					}
					outK := KindFloat
					if n.Sym == "=" || n.Sym == "<" || n.Sym == ">" || n.Sym == "and" || n.Sym == "or" {
						outK = KindBool
					} else if n.Sym == "%" || (a.Shape.Kind == KindInt && b.Shape.Kind == KindInt) {
						outK = KindInt
					}
					push(st, adVal{Shape: ScalarShape(outK)})
				case "sin", "cos", "exp", "sqrt", "not":
					x, ok := pop(st)
					if !ok || hasAnyAcc(x) {
						return false
					}
					outK := KindFloat
					if n.Sym == "not" {
						outK = KindBool
					}
					push(st, adVal{Shape: ScalarShape(outK)})
				case "select":
					fV, ok1 := pop(st)
					tV, ok2 := pop(st)
					cV, ok3 := pop(st)
					if !ok1 || !ok2 || !ok3 || hasAnyAcc(cV) {
						return false
					}
					// Valid if BOTH arms have identical unit AccTag structure (e.g. `cond ? (acc + delta) : acc`),
					// OR neither arm touches `acc`!
					var mergeSelect func(tv, fv adVal) (adVal, bool)
					mergeSelect = func(tv, fv adVal) (adVal, bool) {
						if tv.Shape.Kind == KindPair && fv.Shape.Kind == KindPair {
							l, okL := mergeSelect(*tv.Left, *fv.Left)
							r, okR := mergeSelect(*tv.Right, *fv.Right)
							if !okL || !okR {
								return adVal{}, false
							}
							return adVal{Shape: tv.Shape, Left: &l, Right: &r}, true
						}
						if tv.AccTag != fv.AccTag {
							return adVal{}, false
						}
						return adVal{Shape: tv.Shape, AccTag: tv.AccTag}, true
					}
					mv, okM := mergeSelect(tV, fV)
					if !okM {
						return false
					}
					push(st, mv)
				default:
					return false
				}
			}
		}
		return true
	}

	if !evalChk(&stack, body) || len(stack) != 1 {
		return false
	}
	return allUnitAcc(stack[0])
}

func traceFirstOrderAD(seq []goy.Node, initStack []adVal) (*adTracer, error) {
	tr := &adTracer{
		stack: append([]adVal(nil), initStack...),
	}
	if err := tr.evalSeq(seq); err != nil {
		return nil, err
	}
	return tr, nil
}

func (t *adTracer) evalSeq(nodes []goy.Node) error {
	for i := 0; i < len(nodes); i++ {
		n := nodes[i]
		if n.IsQuot {
			if i+1 >= len(nodes) || nodes[i+1].IsQuot || nodes[i+1].Atom != goy.AtomSym {
				return fmt.Errorf("grad: unexpected standalone quotation")
			}
			op := nodes[i+1].Sym
			if op == "dip" || op == `\` {
				x, err := t.pop("dip")
				if err != nil {
					return err
				}
				// Run inner sequence on t.stack below x, sharing the exact same bottom-of-stack tape!
				savedFwd := t.fwd
				savedBwd := t.bwdSteps
				t.fwd = nil
				t.bwdSteps = nil
				if err := t.evalSeq(n.Items); err != nil {
					return err
				}
				innerFwd := t.fwd
				innerBwd := t.buildBwdSeq()
				t.fwd = savedFwd
				t.bwdSteps = savedBwd
				t.push(x)
				if len(innerFwd) > 0 {
					t.emitFwd(goy.QuotNode(innerFwd), goy.SymNode("dip"))
				}
				if len(innerBwd) > 0 {
					t.addBwd(goy.QuotNode(innerBwd), goy.SymNode("dip"))
				}
				i++
				continue
			}

			if op == "map" {
				if err := t.traceMap(n.Items, false); err != nil {
					return err
				}
				i++
				continue
			}
			if op == "zip" {
				// Convert uncurried `arrA arrB [Q] zip` into `arrA arrB [pair] zip [unpair Q] map`
				if err := t.traceZip(n.Items); err != nil {
					return err
				}
				i++
				continue
			}
			if op == "reduce" {
				if err := t.traceReduce(n.Items, false); err != nil {
					return err
				}
				i++
				continue
			}
			if (op == "curry" || op == "'") && i+2 < len(nodes) && nodes[i+2].Atom == goy.AtomSym {
				soac := nodes[i+2].Sym
				if soac == "map" {
					if err := t.traceMap(n.Items, true); err != nil {
						return err
					}
					i += 2
					continue
				}
				if soac == "reduce" {
					if err := t.traceReduce(n.Items, true); err != nil {
						return err
					}
					i += 2
					continue
				}
			}
			return fmt.Errorf("grad: unsupported quotation combinator %q", op)
		}

		switch n.Atom {
		case goy.AtomInt:
			lit := n.Clone()
			t.emitFwd(lit)
			t.push(adVal{Shape: ScalarShape(KindInt), ConstLit: &lit})
			t.addBwd(goy.SymNode("drop"))
		case goy.AtomFloat:
			lit := n.Clone()
			t.emitFwd(lit)
			t.push(adVal{Shape: ScalarShape(KindFloat), ConstLit: &lit})
			t.addBwd(goy.SymNode("drop"))
		case goy.AtomBool:
			lit := n.Clone()
			t.emitFwd(lit)
			t.push(adVal{Shape: ScalarShape(KindBool), ConstLit: &lit})
			t.addBwd(goy.SymNode("drop"))
		case goy.AtomSym:
			if err := t.tracePrim(n.Sym); err != nil {
				return err
			}
		default:
			return fmt.Errorf("grad: unsupported atom")
		}
	}
	return nil
}

func (t *adTracer) tracePrim(name string) error {
	switch name {
	case "dup", "^":
		v, err := t.pop(name)
		if err != nil {
			return err
		}
		v1 := v
		v2 := v
		v2.ConstLit = v.ConstLit
		t.emitFwd(goy.SymNode("^"))
		t.push(v1)
		t.push(v2)
		t.addBwd(AddShapeNodes(v.Shape)...)
		return nil

	case "drop", "_":
		v, err := t.pop(name)
		if err != nil {
			return err
		}
		if shapeHasArray(v.Shape) {
			// Save view pointer on tape (zero-cost in compiler) so backward can synthesize `zero(v.Shape)`!
			t.pushTapeFwd(len(t.stack), v.Shape)
			tc := len(t.tapeShapes)
			bwd := popTapeBwd(len(t.stack), tc)
			bwd = append(bwd, zeroFromTemplateNodes(v.Shape)...)
			t.addBwd(bwd...)
			return nil
		}
		t.emitFwd(goy.SymNode("_"))
		zn, err := ZeroShapeNodes(v.Shape)
		if err != nil {
			return err
		}
		t.addBwd(zn...)
		return nil

	case "swap", "~":
		b, err := t.pop(name)
		if err != nil {
			return err
		}
		a, err := t.pop(name)
		if err != nil {
			return err
		}
		t.emitFwd(goy.SymNode("~"))
		t.push(b)
		t.push(a)
		t.addBwd(goy.SymNode("~"))
		return nil

	case "pair", ",":
		b, err := t.pop(name)
		if err != nil {
			return err
		}
		a, err := t.pop(name)
		if err != nil {
			return err
		}
		t.emitFwd(goy.SymNode(","))
		t.push(pairADVal(a, b))
		t.addBwd(goy.SymNode("."))
		return nil

	case "unpair", ".":
		p, err := t.pop(name)
		if err != nil {
			return err
		}
		if p.Shape.Kind != KindPair {
			return fmt.Errorf("grad %s: expected pair", name)
		}
		t.emitFwd(goy.SymNode("."))
		t.push(*p.Left)
		t.push(*p.Right)
		t.addBwd(goy.SymNode(","))
		return nil

	case "+":
		b, err := t.pop("+")
		if err != nil {
			return err
		}
		a, err := t.pop("+")
		if err != nil {
			return err
		}
		t.emitFwd(goy.SymNode("+"))
		outK := KindFloat
		if a.Shape.Kind == KindInt && b.Shape.Kind == KindInt {
			outK = KindInt
		}
		t.push(adVal{Shape: ScalarShape(outK), Active: a.AnyActive() || b.AnyActive()})
		t.addBwd(goy.SymNode("dup"))
		return nil

	case "-":
		b, err := t.pop("-")
		if err != nil {
			return err
		}
		a, err := t.pop("-")
		if err != nil {
			return err
		}
		t.emitFwd(goy.SymNode("-"))
		outK := KindFloat
		if a.Shape.Kind == KindInt && b.Shape.Kind == KindInt {
			outK = KindInt
		}
		t.push(adVal{Shape: ScalarShape(outK), Active: a.AnyActive() || b.AnyActive()})
		if outK == KindInt {
			t.addBwd(goy.SymNode("drop"), goy.IntNode(0), goy.IntNode(0))
		} else {
			t.addBwd(goy.SymNode("dup"), goy.FloatNode(-1.0), goy.SymNode("*"))
		}
		return nil

	case "*":
		b, err := t.pop("*")
		if err != nil {
			return err
		}
		a, err := t.pop("*")
		if err != nil {
			return err
		}
		outK := KindFloat
		if a.Shape.Kind == KindInt && b.Shape.Kind == KindInt {
			outK = KindInt
		}
		aAct, bAct := a.AnyActive(), b.AnyActive()
		if !aAct && !bAct {
			t.emitFwd(goy.SymNode("*"))
			t.push(adVal{Shape: ScalarShape(outK), Active: false})
			zA, _ := ZeroShapeNodes(a.Shape)
			zB, _ := ZeroShapeNodes(b.Shape)
			bwd := append([]goy.Node{goy.SymNode("drop")}, zA...)
			bwd = append(bwd, zB...)
			t.addBwd(bwd...)
			return nil
		}
		if aAct && !bAct && b.ConstLit != nil {
			t.emitFwd(goy.SymNode("*"))
			t.push(adVal{Shape: ScalarShape(KindFloat), Active: true})
			zB, _ := ZeroShapeNodes(b.Shape)
			bwd := []goy.Node{b.ConstLit.Clone(), goy.SymNode("*")}
			bwd = append(bwd, zB...)
			t.addBwd(bwd...)
			return nil
		}
		if !aAct && bAct && a.ConstLit != nil {
			t.emitFwd(goy.SymNode("*"))
			t.push(adVal{Shape: ScalarShape(KindFloat), Active: true})
			zA, _ := ZeroShapeNodes(a.Shape)
			bwd := append([]goy.Node{}, zA...)
			bwd = append(bwd, goy.SymNode("swap"), a.ConstLit.Clone(), goy.SymNode("*"))
			t.addBwd(bwd...)
			return nil
		}
		if aAct && !bAct {
			// Stack has [..., a, b]: dup b, multiply a*b -> [..., a*b, b], push b to tape!
			t.emitFwd(goy.SymNode("dup"), goy.QuotNode([]goy.Node{goy.SymNode("*")}), goy.SymNode("dip"))
			t.push(adVal{Shape: ScalarShape(KindFloat), Active: true})
			t.pushTapeFwd(len(t.stack), b.Shape)
			tc := len(t.tapeShapes)
			zB, _ := ZeroShapeNodes(b.Shape)
			bwd := popTapeBwd(len(t.stack), tc)
			bwd = append(bwd, goy.SymNode("*"))
			bwd = append(bwd, zB...)
			t.addBwd(bwd...)
			return nil
		}
		if !aAct && bAct {
			// Stack has [..., a, b]: `[dup] dip * swap` -> [..., a*b, a], push a to tape!
			t.emitFwd(
				goy.QuotNode([]goy.Node{goy.SymNode("dup")}), goy.SymNode("dip"),
				goy.SymNode("*"), goy.SymNode("swap"),
			)
			t.push(adVal{Shape: ScalarShape(KindFloat), Active: true})
			t.pushTapeFwd(len(t.stack), a.Shape)
			tc := len(t.tapeShapes)
			zA, _ := ZeroShapeNodes(a.Shape)
			bwd := popTapeBwd(len(t.stack), tc)
			bwd = append(bwd, goy.SymNode("*"))
			bwd = append(bwd, zA...)
			bwd = append(bwd, goy.SymNode("swap"))
			t.addBwd(bwd...)
			return nil
		}
		// Both a and b active: `[a, b] -> pair dup unpair * swap -> [a*b, (a, b)]`, push (a, b) to tape!
		t.emitFwd(
			goy.SymNode("pair"), goy.SymNode("dup"),
			goy.SymNode("unpair"), goy.SymNode("*"), goy.SymNode("swap"),
		)
		t.push(adVal{Shape: ScalarShape(KindFloat), Active: true})
		savedSh := PairShape(a.Shape, b.Shape)
		t.pushTapeFwd(len(t.stack), savedSh)
		tc := len(t.tapeShapes)
		bwd := popTapeBwd(len(t.stack), tc)
		// Top of bwd stack is `[..., dc, (a, b)]` -> `[..., dc*b, a*dc]`
		bwd = append(bwd,
			goy.SymNode("unpair"),
			goy.QuotNode([]goy.Node{
				goy.QuotNode([]goy.Node{goy.SymNode("dup")}), goy.SymNode("dip"),
				goy.SymNode("swap"), goy.SymNode("*"),
			}), goy.SymNode("dip"),
			goy.SymNode("swap"),
			goy.QuotNode([]goy.Node{goy.SymNode("*")}), goy.SymNode("dip"),
		)
		t.addBwd(bwd...)
		return nil

	case "/":
		b, err := t.pop("/")
		if err != nil {
			return err
		}
		a, err := t.pop("/")
		if err != nil {
			return err
		}
		outK := KindFloat
		if a.Shape.Kind == KindInt && b.Shape.Kind == KindInt {
			outK = KindInt
		}
		aAct, bAct := a.AnyActive(), b.AnyActive()
		if !aAct && !bAct {
			t.emitFwd(goy.SymNode("/"))
			t.push(adVal{Shape: ScalarShape(outK), Active: false})
			zA, _ := ZeroShapeNodes(a.Shape)
			zB, _ := ZeroShapeNodes(b.Shape)
			bwd := append([]goy.Node{goy.SymNode("drop")}, zA...)
			bwd = append(bwd, zB...)
			t.addBwd(bwd...)
			return nil
		}
		if aAct && !bAct && b.ConstLit != nil {
			t.emitFwd(goy.SymNode("/"))
			t.push(adVal{Shape: ScalarShape(KindFloat), Active: true})
			zB, _ := ZeroShapeNodes(b.Shape)
			bwd := []goy.Node{b.ConstLit.Clone(), goy.SymNode("/")}
			bwd = append(bwd, zB...)
			t.addBwd(bwd...)
			return nil
		}
		if aAct && !bAct {
			// `[a, b] -> dup [ / ] dip -> [a/b, b]`, push b to tape!
			t.emitFwd(goy.SymNode("dup"), goy.QuotNode([]goy.Node{goy.SymNode("/")}), goy.SymNode("dip"))
			t.push(adVal{Shape: ScalarShape(KindFloat), Active: true})
			t.pushTapeFwd(len(t.stack), b.Shape)
			tc := len(t.tapeShapes)
			zB, _ := ZeroShapeNodes(b.Shape)
			bwd := popTapeBwd(len(t.stack), tc)
			bwd = append(bwd, goy.SymNode("/"))
			bwd = append(bwd, zB...)
			t.addBwd(bwd...)
			return nil
		}
		// `b` is active: `[a, b] -> dup [/] dip [dup] dip swap pair -> [c, (b, c)]`, push `(b, c)` to tape!
		t.emitFwd(
			goy.SymNode("dup"),
			goy.QuotNode([]goy.Node{goy.SymNode("/")}), goy.SymNode("dip"),
			goy.QuotNode([]goy.Node{goy.SymNode("dup")}), goy.SymNode("dip"),
			goy.SymNode("swap"), goy.SymNode("pair"),
		)
		t.push(adVal{Shape: ScalarShape(KindFloat), Active: true})
		savedSh := PairShape(b.Shape, ScalarShape(KindFloat))
		t.pushTapeFwd(len(t.stack), savedSh)
		tc := len(t.tapeShapes)
		bwd := popTapeBwd(len(t.stack), tc)
		// Top of bwd stack is `[..., dc, (b, c)]` -> `[..., dc/b, -(dc/b)*c]`
		bwd = append(bwd,
			goy.SymNode("unpair"),
			goy.QuotNode([]goy.Node{goy.SymNode("/"), goy.SymNode("dup")}), goy.SymNode("dip"),
			goy.SymNode("*"), goy.FloatNode(-1.0), goy.SymNode("*"),
		)
		t.addBwd(bwd...)
		return nil

	case "sin":
		x, err := t.pop("sin")
		if err != nil {
			return err
		}
		if !x.AnyActive() {
			t.emitFwd(goy.SymNode("sin"))
			t.push(adVal{Shape: ScalarShape(KindFloat), Active: false})
			zX, _ := ZeroShapeNodes(x.Shape)
			t.addBwd(append([]goy.Node{goy.SymNode("drop")}, zX...)...)
			return nil
		}
		// `[x] -> dup sin swap cos -> [sin(x), cos(x)]`, push `cos(x)` to tape!
		t.emitFwd(goy.SymNode("dup"), goy.SymNode("sin"), goy.SymNode("swap"), goy.SymNode("cos"))
		t.push(adVal{Shape: ScalarShape(KindFloat), Active: true})
		t.pushTapeFwd(len(t.stack), ScalarShape(KindFloat))
		tc := len(t.tapeShapes)
		bwd := popTapeBwd(len(t.stack), tc)
		bwd = append(bwd, goy.SymNode("*"))
		t.addBwd(bwd...)
		return nil

	case "cos":
		x, err := t.pop("cos")
		if err != nil {
			return err
		}
		if !x.AnyActive() {
			t.emitFwd(goy.SymNode("cos"))
			t.push(adVal{Shape: ScalarShape(KindFloat), Active: false})
			zX, _ := ZeroShapeNodes(x.Shape)
			t.addBwd(append([]goy.Node{goy.SymNode("drop")}, zX...)...)
			return nil
		}
		// `[x] -> dup cos swap sin -1.0 * -> [cos(x), -sin(x)]`, push `-sin(x)` to tape!
		t.emitFwd(
			goy.SymNode("dup"), goy.SymNode("cos"),
			goy.SymNode("swap"), goy.SymNode("sin"), goy.FloatNode(-1.0), goy.SymNode("*"),
		)
		t.push(adVal{Shape: ScalarShape(KindFloat), Active: true})
		t.pushTapeFwd(len(t.stack), ScalarShape(KindFloat))
		tc := len(t.tapeShapes)
		bwd := popTapeBwd(len(t.stack), tc)
		bwd = append(bwd, goy.SymNode("*"))
		t.addBwd(bwd...)
		return nil

	case "exp":
		x, err := t.pop("exp")
		if err != nil {
			return err
		}
		if !x.AnyActive() {
			t.emitFwd(goy.SymNode("exp"))
			t.push(adVal{Shape: ScalarShape(KindFloat), Active: false})
			zX, _ := ZeroShapeNodes(x.Shape)
			t.addBwd(append([]goy.Node{goy.SymNode("drop")}, zX...)...)
			return nil
		}
		t.emitFwd(goy.SymNode("exp"), goy.SymNode("dup"))
		t.push(adVal{Shape: ScalarShape(KindFloat), Active: true})
		t.pushTapeFwd(len(t.stack), ScalarShape(KindFloat))
		tc := len(t.tapeShapes)
		bwd := popTapeBwd(len(t.stack), tc)
		bwd = append(bwd, goy.SymNode("*"))
		t.addBwd(bwd...)
		return nil

	case "sqrt":
		x, err := t.pop("sqrt")
		if err != nil {
			return err
		}
		if !x.AnyActive() {
			t.emitFwd(goy.SymNode("sqrt"))
			t.push(adVal{Shape: ScalarShape(KindFloat), Active: false})
			zX, _ := ZeroShapeNodes(x.Shape)
			t.addBwd(append([]goy.Node{goy.SymNode("drop")}, zX...)...)
			return nil
		}
		// `[x] -> sqrt dup 2.0 * -> [y, 2*y]`, push `2*y` to tape!
		t.emitFwd(goy.SymNode("sqrt"), goy.SymNode("dup"), goy.FloatNode(2.0), goy.SymNode("*"))
		t.push(adVal{Shape: ScalarShape(KindFloat), Active: true})
		t.pushTapeFwd(len(t.stack), ScalarShape(KindFloat))
		tc := len(t.tapeShapes)
		bwd := popTapeBwd(len(t.stack), tc)
		// `[dy, two_y] -> (two_y > 1e-18) ? (dy / two_y) : 0.0`
		bwd = append(bwd,
			goy.SymNode("dup"), goy.FloatNode(1e-18), goy.SymNode(">"), goy.SymNode("dup"),
			goy.QuotNode([]goy.Node{goy.SymNode("swap"), goy.FloatNode(1.0), goy.SymNode("select"), goy.SymNode("/")}), goy.SymNode("dip"),
			goy.SymNode("swap"), goy.FloatNode(0.0), goy.SymNode("select"),
		)
		t.addBwd(bwd...)
		return nil

	case "=", "<", ">", "and", "or", "%":
		b, err := t.pop(name)
		if err != nil {
			return err
		}
		a, err := t.pop(name)
		if err != nil {
			return err
		}
		t.emitFwd(goy.SymNode(name))
		outK := KindBool
		if name == "%" {
			outK = KindInt
		}
		t.push(adVal{Shape: ScalarShape(outK), Active: false})
		zA, err1 := ZeroShapeNodes(a.Shape)
		zB, err2 := ZeroShapeNodes(b.Shape)
		if err1 != nil || err2 != nil {
			return fmt.Errorf("grad %s: unexpected array operand", name)
		}
		bwd := append([]goy.Node{goy.SymNode("drop")}, zA...)
		bwd = append(bwd, zB...)
		t.addBwd(bwd...)
		return nil

	case "not":
		x, err := t.pop("not")
		if err != nil {
			return err
		}
		t.emitFwd(goy.SymNode("not"))
		t.push(adVal{Shape: ScalarShape(KindBool), Active: false})
		zX, _ := ZeroShapeNodes(x.Shape)
		t.addBwd(append([]goy.Node{goy.SymNode("drop")}, zX...)...)
		return nil

	case "select":
		fV, err := t.pop("select")
		if err != nil {
			return err
		}
		tV, err := t.pop("select")
		if err != nil {
			return err
		}
		_, err = t.pop("select")
		if err != nil {
			return err
		}
		outSh := tV.Shape
		if (tV.Shape.Kind == KindFloat || tV.Shape.Kind == KindInt) &&
			(fV.Shape.Kind == KindFloat || fV.Shape.Kind == KindInt) &&
			tV.Shape.Kind != fV.Shape.Kind {
			outSh = ScalarShape(KindFloat)
		}
		if !tV.AnyActive() && !fV.AnyActive() {
			t.emitFwd(goy.SymNode("select"))
			t.push(makeADVal(outSh, false))
			zT, _ := ZeroShapeNodes(tV.Shape)
			zF, _ := ZeroShapeNodes(fV.Shape)
			bwd := append([]goy.Node{goy.SymNode("drop"), goy.BoolNode(false)}, zT...)
			bwd = append(bwd, zF...)
			t.addBwd(bwd...)
			return nil
		}
		// `[cond, t, f] -> [ [dup] dip ] dip select swap -> [val, cond]`, push `cond` to tape!
		t.emitFwd(
			goy.QuotNode([]goy.Node{goy.QuotNode([]goy.Node{goy.SymNode("dup")}), goy.SymNode("dip")}), goy.SymNode("dip"),
			goy.SymNode("select"), goy.SymNode("swap"),
		)
		t.push(makeADVal(outSh, true))
		t.pushTapeFwd(len(t.stack), ScalarShape(KindBool))
		tc := len(t.tapeShapes)
		zOut, err := ZeroShapeNodes(outSh)
		if err != nil {
			return err
		}
		bwd := popTapeBwd(len(t.stack), tc)
		// `[dval, cond] -> swap -> [cond, dval] -> [false, dt, df]`
		bwd = append(bwd,
			goy.SymNode("swap"),
			goy.QuotNode([]goy.Node{goy.SymNode("dup")}), goy.SymNode("dip"),
			goy.SymNode("dup"),
			goy.QuotNode(append(goy.CloneNodes(zOut), goy.SymNode("select"))), goy.SymNode("dip"),
			goy.QuotNode([]goy.Node{goy.SymNode("swap")}), goy.SymNode("dip"),
			goy.QuotNode(goy.CloneNodes(zOut)), goy.SymNode("dip"),
			goy.SymNode("select"),
			goy.QuotNode([]goy.Node{goy.QuotNode([]goy.Node{goy.BoolNode(false)}), goy.SymNode("dip")}), goy.SymNode("dip"),
		)
		t.addBwd(bwd...)
		return nil

	case "rotate":
		kV, err := t.pop("rotate")
		if err != nil {
			return err
		}
		arrV, err := t.pop("rotate")
		if err != nil {
			return err
		}
		_ = kV
		if !arrV.AnyActive() {
			t.emitFwd(goy.SymNode("rotate"))
			t.push(makeADVal(arrV.Shape, false))
			bwd := append(zeroFromTemplateNodes(arrV.Shape), goy.IntNode(0))
			t.addBwd(bwd...)
			return nil
		}
		// `[arr, k] -> dup [ rotate ] dip -> [arr', k]`, push `k` to tape; bwd runs `0 swap - rotate 0`!
		t.emitFwd(
			goy.SymNode("dup"),
			goy.QuotNode([]goy.Node{goy.SymNode("rotate")}), goy.SymNode("dip"),
		)
		t.push(arrV)
		t.pushTapeFwd(len(t.stack), ScalarShape(KindInt))
		tc := len(t.tapeShapes)
		bwd := popTapeBwd(len(t.stack), tc)
		bwd = append(bwd, goy.IntNode(0), goy.SymNode("swap"), goy.SymNode("-"), goy.SymNode("rotate"), goy.IntNode(0))
		t.addBwd(bwd...)
		return nil

	case "shift3d":
		dV, err := t.pop("shift3d")
		if err != nil {
			return err
		}
		dimV, err := t.pop("shift3d")
		if err != nil {
			return err
		}
		arrV, err := t.pop("shift3d")
		if err != nil {
			return err
		}
		zI3, _ := ZeroShapeNodes(dimV.Shape)
		if !arrV.AnyActive() {
			t.emitFwd(goy.SymNode("shift3d"))
			t.push(makeADVal(arrV.Shape, false))
			bwd := append(zeroFromTemplateNodes(arrV.Shape), zI3...)
			bwd = append(bwd, zI3...)
			t.addBwd(bwd...)
			return nil
		}
		// `[arr, dims, delta] -> pair dup [ unpair shift3d ] dip -> [arr', (dims, delta)]`
		// Adjoint: `(shift3d(dims, (dx,dy,dz)))† = shift3d(dims, (-dx,-dy,-dz))`!
		tapePairSh := PairShape(dimV.Shape, dV.Shape)
		t.emitFwd(
			goy.SymNode("pair"), goy.SymNode("dup"),
			goy.QuotNode([]goy.Node{goy.SymNode("unpair"), goy.SymNode("shift3d")}), goy.SymNode("dip"),
		)
		t.push(arrV)
		t.pushTapeFwd(len(t.stack), tapePairSh)
		tc := len(t.tapeShapes)
		bwd := popTapeBwd(len(t.stack), tc)
		negI3 := []goy.Node{
			goy.SymNode("unpair"),
			goy.QuotNode([]goy.Node{goy.IntNode(0), goy.SymNode("swap"), goy.SymNode("-")}), goy.SymNode("dip"),
			goy.SymNode("unpair"),
			goy.QuotNode([]goy.Node{goy.IntNode(0), goy.SymNode("swap"), goy.SymNode("-")}), goy.SymNode("dip"),
			goy.IntNode(0), goy.SymNode("swap"), goy.SymNode("-"),
			goy.SymNode("pair"), goy.SymNode("pair"),
		}
		bwd = append(bwd, goy.SymNode("unpair"))
		bwd = append(bwd, negI3...)
		bwd = append(bwd, goy.SymNode("shift3d"))
		bwd = append(bwd, zI3...)
		bwd = append(bwd, zI3...)
		t.addBwd(bwd...)
		return nil

	default:
		return fmt.Errorf("grad: unsupported primitive %q", name)
	}
}

func (t *adTracer) traceZip(body []goy.Node) error {
	arrB, err := t.pop("zip")
	if err != nil {
		return err
	}
	arrA, err := t.pop("zip")
	if err != nil {
		return err
	}
	// Lower `arrA arrB [Q] zip` to `arrA arrB [pair] zip [unpair Q] map` and unpack `[d_arrA, d_arrB]`!
	t.emitFwd(goy.QuotNode([]goy.Node{goy.SymNode("pair")}), goy.SymNode("zip"))
	pairElem := pairADVal(*arrA.Elem, *arrB.Elem)
	t.push(adVal{
		Shape:  ArrayShape(arrA.Shape.ArrayLen, pairElem.Shape),
		Active: pairElem.AnyActive(),
		Elem:   &pairElem,
	})
	t.addBwd(
		goy.SymNode("dup"),
		goy.QuotNode([]goy.Node{goy.SymNode("unpair"), goy.SymNode("drop")}), goy.SymNode("map"),
		goy.SymNode("swap"),
		goy.QuotNode([]goy.Node{goy.SymNode("unpair"), goy.SymNode("swap"), goy.SymNode("drop")}), goy.SymNode("map"),
	)
	return t.traceMap(append([]goy.Node{goy.SymNode("unpair")}, body...), false)
}

func (t *adTracer) traceMap(body []goy.Node, hasCtx bool) error {
	var ctx adVal
	var err error
	if hasCtx {
		ctx, err = t.pop("curry map ctx")
		if err != nil {
			return err
		}
	}
	arr, err := t.pop("map arr")
	if err != nil {
		return err
	}
	initSub := []adVal{*arr.Elem}
	if hasCtx {
		initSub = append(initSub, ctx)
	}
	subTr, err := traceFirstOrderAD(body, initSub)
	if err != nil {
		return err
	}
	if len(subTr.stack) != 1 {
		return fmt.Errorf("grad map: inner block left %d items", len(subTr.stack))
	}
	outElem := subTr.stack[0]
	outArrShape := ArrayShape(arr.Shape.ArrayLen, outElem.Shape)
	subBwd := subTr.buildBwdSeq()
	tapeQShape, hasSubTape := subTr.currentTapeShape()

	arrAct := arr.AnyActive()
	ctxAct := hasCtx && ctx.AnyActive()

	if !arrAct && !ctxAct {
		needCtxTmpl := hasCtx && shapeHasArray(ctx.Shape)
		if hasCtx {
			if needCtxTmpl {
				// `[arr, ctx] -> dup [ [body] curry map ] dip -> [out, ctx]`
				t.emitFwd(
					goy.SymNode("dup"),
					goy.QuotNode([]goy.Node{goy.QuotNode(body), goy.SymNode("curry"), goy.SymNode("map")}), goy.SymNode("dip"),
				)
			} else {
				t.emitFwd(goy.QuotNode(body), goy.SymNode("curry"), goy.SymNode("map"))
			}
		} else {
			t.emitFwd(goy.QuotNode(body), goy.SymNode("map"))
		}
		t.push(makeADVal(outArrShape, false))
		var bwd []goy.Node
		if needCtxTmpl {
			t.pushTapeFwd(len(t.stack), ctx.Shape)
			tc := len(t.tapeShapes)
			bwd = popTapeBwd(len(t.stack), tc) // `[d_out_arr, ctx]`
		}
		zElem, err := ZeroShapeNodes(*arr.Shape.Elem)
		if err != nil {
			return err
		}
		mapZeroArr := []goy.Node{goy.QuotNode(append([]goy.Node{goy.SymNode("drop")}, zElem...)), goy.SymNode("map")}
		if needCtxTmpl {
			bwd = append(bwd, goy.QuotNode(mapZeroArr), goy.SymNode("dip"))
			bwd = append(bwd, zeroFromTemplateNodes(ctx.Shape)...)
		} else {
			bwd = append(bwd, mapZeroArr...)
			if hasCtx {
				zCtx, err := ZeroShapeNodes(ctx.Shape)
				if err != nil {
					return err
				}
				bwd = append(bwd, zCtx...)
			}
		}
		t.addBwd(bwd...)
		return nil
	}

	if !hasSubTape {
		// Pure linear inner map: 0 tape array needed!
		needCtxTmpl := hasCtx && !ctxAct && shapeHasArray(ctx.Shape)
		if hasCtx {
			if needCtxTmpl {
				t.emitFwd(
					goy.SymNode("dup"),
					goy.QuotNode([]goy.Node{goy.QuotNode(subTr.fwd), goy.SymNode("curry"), goy.SymNode("map")}), goy.SymNode("dip"),
				)
			} else {
				t.emitFwd(goy.QuotNode(subTr.fwd), goy.SymNode("curry"), goy.SymNode("map"))
			}
		} else {
			t.emitFwd(goy.QuotNode(subTr.fwd), goy.SymNode("map"))
		}
		t.push(adVal{Shape: outArrShape, Active: outElem.AnyActive(), Elem: &outElem})

		if !hasCtx {
			t.addBwd(goy.QuotNode(subBwd), goy.SymNode("map"))
			return nil
		}
		if !ctxAct {
			if needCtxTmpl {
				t.pushTapeFwd(len(t.stack), ctx.Shape)
				tc := len(t.tapeShapes)
				bwd := popTapeBwd(len(t.stack), tc)
				bwd = append(bwd,
					goy.QuotNode([]goy.Node{goy.QuotNode(append(goy.CloneNodes(subBwd), goy.SymNode("drop"))), goy.SymNode("map")}), goy.SymNode("dip"),
				)
				bwd = append(bwd, zeroFromTemplateNodes(ctx.Shape)...)
				t.addBwd(bwd...)
				return nil
			}
			zCtx, err := ZeroShapeNodes(ctx.Shape)
			if err != nil {
				return err
			}
			bwd := []goy.Node{
				goy.QuotNode(append(goy.CloneNodes(subBwd), goy.SymNode("drop"))), goy.SymNode("map"),
			}
			bwd = append(bwd, zCtx...)
			t.addBwd(bwd...)
			return nil
		}
		zCtx, err := ZeroShapeNodes(ctx.Shape)
		if err != nil {
			return err
		}
		bwd := []goy.Node{
			goy.QuotNode(append(subBwd, goy.SymNode("pair"))), goy.SymNode("map"),
			goy.SymNode("dup"),
			goy.QuotNode([]goy.Node{goy.SymNode("unpair"), goy.SymNode("drop")}), goy.SymNode("map"),
			goy.SymNode("swap"),
			goy.QuotNode([]goy.Node{goy.SymNode("unpair"), goy.SymNode("swap"), goy.SymNode("drop")}), goy.SymNode("map"),
		}
		bwd = append(bwd, zCtx...)
		bwd = append(bwd, goy.QuotNode(AddShapeNodes(ctx.Shape)), goy.SymNode("reduce"))
		t.addBwd(bwd...)
		return nil
	}

	// Nonlinear inner map: `subTr.fwd` produces `[tape_i, out_i]`, pack with `pair`!
	needCtxTmpl := hasCtx && !ctxAct && shapeHasArray(ctx.Shape)
	packedFwd := append(goy.CloneNodes(subTr.fwd), goy.SymNode("pair"))
	extractOutAndTape := []goy.Node{
		goy.SymNode("dup"),
		goy.QuotNode([]goy.Node{goy.SymNode("unpair"), goy.SymNode("swap"), goy.SymNode("drop")}), goy.SymNode("map"),
		goy.SymNode("swap"),
		goy.QuotNode([]goy.Node{goy.SymNode("unpair"), goy.SymNode("drop")}), goy.SymNode("map"),
	}
	if hasCtx {
		if needCtxTmpl {
			// `[arr, ctx] -> dup [ [packedFwd] curry map extractOutAndTape ] dip -> [out_arr, tape_arr, ctx] -> pair -> [out_arr, (tape_arr, ctx)]`
			mapAndExtract := append([]goy.Node{goy.QuotNode(packedFwd), goy.SymNode("curry"), goy.SymNode("map")}, extractOutAndTape...)
			t.emitFwd(goy.SymNode("dup"), goy.QuotNode(mapAndExtract), goy.SymNode("dip"), goy.SymNode("pair"))
		} else {
			t.emitFwd(goy.QuotNode(packedFwd), goy.SymNode("curry"), goy.SymNode("map"))
			t.emitFwd(extractOutAndTape...)
		}
	} else {
		t.emitFwd(goy.QuotNode(packedFwd), goy.SymNode("map"))
		t.emitFwd(extractOutAndTape...)
	}
	t.push(adVal{Shape: outArrShape, Active: outElem.AnyActive(), Elem: &outElem})
	tapeArrShape := ArrayShape(arr.Shape.ArrayLen, tapeQShape)
	savedTapeSh := tapeArrShape
	if needCtxTmpl {
		savedTapeSh = PairShape(tapeArrShape, ctx.Shape)
	}
	t.pushTapeFwd(len(t.stack), savedTapeSh)
	tc := len(t.tapeShapes)

	bwd := popTapeBwd(len(t.stack), tc)
	if !hasCtx {
		bwd = append(bwd, goy.SymNode("swap"), goy.QuotNode(subBwd), goy.SymNode("zip"))
		t.addBwd(bwd...)
		return nil
	}
	if !ctxAct {
		if needCtxTmpl {
			// `[d_out_arr, (tape_arr, ctx)] -> unpair [ swap [subBwd drop] zip ] dip zeroFromTemplate(ctx)`!
			bwd = append(bwd,
				goy.SymNode("unpair"),
				goy.QuotNode([]goy.Node{
					goy.SymNode("swap"),
					goy.QuotNode(append(goy.CloneNodes(subBwd), goy.SymNode("drop"))), goy.SymNode("zip"),
				}), goy.SymNode("dip"),
			)
			bwd = append(bwd, zeroFromTemplateNodes(ctx.Shape)...)
			t.addBwd(bwd...)
			return nil
		}
		zCtx, err := ZeroShapeNodes(ctx.Shape)
		if err != nil {
			return err
		}
		bwd = append(bwd, goy.SymNode("swap"), goy.QuotNode(append(goy.CloneNodes(subBwd), goy.SymNode("drop"))), goy.SymNode("zip"))
		bwd = append(bwd, zCtx...)
		t.addBwd(bwd...)
		return nil
	}
	bwd = append(bwd, goy.SymNode("swap"))
	zCtx, err := ZeroShapeNodes(ctx.Shape)
	if err != nil {
		return err
	}
	bwd = append(bwd,
		goy.QuotNode(append(subBwd, goy.SymNode("pair"))), goy.SymNode("zip"),
		goy.SymNode("dup"),
		goy.QuotNode([]goy.Node{goy.SymNode("unpair"), goy.SymNode("drop")}), goy.SymNode("map"),
		goy.SymNode("swap"),
		goy.QuotNode([]goy.Node{goy.SymNode("unpair"), goy.SymNode("swap"), goy.SymNode("drop")}), goy.SymNode("map"),
	)
	bwd = append(bwd, zCtx...)
	bwd = append(bwd, goy.QuotNode(AddShapeNodes(ctx.Shape)), goy.SymNode("reduce"))
	t.addBwd(bwd...)
	return nil
}

func (t *adTracer) traceReduce(body []goy.Node, hasCtx bool) error {
	var ctx adVal
	var err error
	if hasCtx {
		ctx, err = t.pop("curry reduce ctx")
		if err != nil {
			return err
		}
	}
	initV, err := t.pop("reduce init")
	if err != nil {
		return err
	}
	arr, err := t.pop("reduce arr")
	if err != nil {
		return err
	}

	var ctxShapePtr *Shape
	if hasCtx {
		cs := ctx.Shape
		ctxShapePtr = &cs
	}

	if checkIdentityAdditiveReduce(initV.Shape, *arr.Shape.Elem, ctxShapePtr, body) {
		// Identity-additive reduction (`acc' = acc + delta(elem, ctx)`):
		// Forward runs the exact original streaming `reduce` with ZERO per-element tape allocation,
		// saving only `(arr, ctx)` (or `arr`) so backward recomputes `delta_vjp(elem_i, ctx, d_out)` in parallel!
		outAct := initV.AnyActive() || arr.AnyActive() || (hasCtx && ctx.AnyActive())
		if !arr.AnyActive() && !(hasCtx && ctx.AnyActive()) {
			needCtxTmpl := hasCtx && shapeHasArray(ctx.Shape)
			if hasCtx {
				if needCtxTmpl {
					t.emitFwd(
						goy.QuotNode([]goy.Node{goy.QuotNode([]goy.Node{goy.SymNode("dup")}), goy.SymNode("dip")}), goy.SymNode("dip"),
						goy.SymNode("dup"),
						goy.QuotNode([]goy.Node{goy.QuotNode(body), goy.SymNode("curry"), goy.SymNode("reduce")}), goy.SymNode("dip"),
						goy.QuotNode([]goy.Node{goy.SymNode("swap")}), goy.SymNode("dip"),
						goy.SymNode("pair"),
					)
				} else {
					t.emitFwd(
						goy.QuotNode([]goy.Node{goy.QuotNode([]goy.Node{goy.SymNode("dup")}), goy.SymNode("dip")}), goy.SymNode("dip"),
						goy.QuotNode(body), goy.SymNode("curry"), goy.SymNode("reduce"),
						goy.SymNode("swap"),
					)
				}
			} else {
				t.emitFwd(
					goy.QuotNode([]goy.Node{goy.SymNode("dup")}), goy.SymNode("dip"),
					goy.QuotNode(body), goy.SymNode("reduce"),
					goy.SymNode("swap"),
				)
			}
			t.push(makeADVal(initV.Shape, outAct))
			savedSh := arr.Shape
			if needCtxTmpl {
				savedSh = PairShape(arr.Shape, ctx.Shape)
			}
			t.pushTapeFwd(len(t.stack), savedSh)
			tc := len(t.tapeShapes)
			zElem, err := ZeroShapeNodes(*arr.Shape.Elem)
			if err != nil {
				return err
			}
			bwd := popTapeBwd(len(t.stack), tc)
			if needCtxTmpl {
				bwd = append(bwd,
					goy.SymNode("unpair"),
					goy.QuotNode([]goy.Node{
						goy.QuotNode(append([]goy.Node{goy.SymNode("drop")}, zElem...)), goy.SymNode("map"),
						goy.SymNode("swap"),
					}), goy.SymNode("dip"),
				)
				bwd = append(bwd, zeroFromTemplateNodes(ctx.Shape)...)
			} else {
				bwd = append(bwd,
					goy.QuotNode(append([]goy.Node{goy.SymNode("drop")}, zElem...)), goy.SymNode("map"),
					goy.SymNode("swap"),
				)
				if hasCtx {
					zCtx, err := ZeroShapeNodes(ctx.Shape)
					if err != nil {
						return err
					}
					bwd = append(bwd, zCtx...)
				}
			}
			t.addBwd(bwd...)
			return nil
		}

		// Differentiate single-element contribution `zero_acc elem (ctx) body` with respect to `(elem[, ctx])`!
		zAccNodes, err := ZeroShapeNodes(initV.Shape)
		if err != nil {
			return err
		}
		var elemBody []goy.Node
		var elemInit []adVal
		if hasCtx {
			// Inside `[ ... ] curry map` over `arr` with curried `(ctx, d_out)`:
			// We want to differentiate `elem ctx -> zero_acc elem ctx body`!
			elemBody = append(goy.CloneNodes(zAccNodes),
				goy.QuotNode([]goy.Node{goy.SymNode("swap")}), goy.SymNode("dip"),
			)
			// Wait: `[elem, ctx]` + `zAcc` -> `[elem, ctx, zAcc]`; move `zAcc` below `elem, ctx` via `bubbleDown(2)`!
			elemBody = append(goy.CloneNodes(zAccNodes), bubbleDown(2)...)
			elemBody = append(elemBody, body...)
			elemInit = []adVal{*arr.Elem, ctx}
		} else {
			// `[elem]` + `zAcc` -> `[elem, zAcc]`; `swap` -> `[zAcc, elem]`, then `body`!
			elemBody = append(goy.CloneNodes(zAccNodes), goy.SymNode("swap"))
			elemBody = append(elemBody, body...)
			elemInit = []adVal{*arr.Elem}
		}

		subTr, err := traceFirstOrderAD(elemBody, elemInit)
		if err != nil {
			return err
		}
		subBwd := subTr.buildBwdSeq()
		_, hasSubTape := subTr.currentTapeShape()

		// Build single-element VJP block `elemVJP`:
		// When mapped across `arr` with curried `d_out` (or `(ctx, d_out)`):
		//   - Without `hasCtx`: isolated sub-stack starts as `[elem, d_out]`.
		//     `[ subTr.fwd ] dip` -> `[ (tape_i,) delta_i, d_out ]`; `swap drop` -> `[ (tape_i,) d_out ]`; `subBwd` -> `[ d_elem ]`!
		//   - With `hasCtx`: isolated sub-stack starts as `[elem, (ctx, d_out)]`.
		//     `unpair [ subTr.fwd ] dip` -> `[ (tape_i,) delta_i, d_out ]`; `swap drop` -> `[ (tape_i,) d_out ]`; `subBwd` -> `[ d_elem, d_ctx ]`!
		var elemVJP []goy.Node
		if hasCtx {
			elemVJP = append(elemVJP, goy.SymNode("unpair"))
		}
		elemVJP = append(elemVJP, goy.QuotNode(subTr.fwd), goy.SymNode("dip"), goy.SymNode("swap"), goy.SymNode("drop"))
		elemVJP = append(elemVJP, subBwd...)
		_ = hasSubTape

		if !hasCtx {
			// Forward: `[arr, init] -> [dup] dip [body] reduce swap -> [out, arr]`, push `arr` to tape!
			t.emitFwd(
				goy.QuotNode([]goy.Node{goy.SymNode("dup")}), goy.SymNode("dip"),
				goy.QuotNode(body), goy.SymNode("reduce"),
				goy.SymNode("swap"),
			)
			t.push(makeADVal(initV.Shape, outAct))
			t.pushTapeFwd(len(t.stack), arr.Shape)
			tc := len(t.tapeShapes)

			// Backward: `[d_out, arr]` -> keep `d_init = d_out`, compute `d_arr = arr d_out [elemVJP] curry map` -> `[d_arr, d_init]`!
			bwd := popTapeBwd(len(t.stack), tc)
			bwd = append(bwd,
				goy.QuotNode([]goy.Node{goy.SymNode("dup")}), goy.SymNode("dip"),
				goy.SymNode("swap"),
				goy.QuotNode(elemVJP), goy.SymNode("curry"), goy.SymNode("map"),
				goy.SymNode("swap"),
			)
			t.addBwd(bwd...)
			return nil
		}

		// With `hasCtx`:
		// Forward: `[arr, init, ctx]` -> save `(arr, ctx)` on tape and run `[body] curry reduce`!
		// Trace on `[arr, init, ctx]`:
		//   `[ [dup] dip ] dip` -> `[arr, arr, init, ctx]`
		//   `dup [ [body] curry reduce ] dip` -> `[arr, out, ctx]`
		//   `[ swap ] dip pair` -> `[out, (arr, ctx)]`!
		t.emitFwd(
			goy.QuotNode([]goy.Node{goy.QuotNode([]goy.Node{goy.SymNode("dup")}), goy.SymNode("dip")}), goy.SymNode("dip"),
			goy.SymNode("dup"),
			goy.QuotNode([]goy.Node{goy.QuotNode(body), goy.SymNode("curry"), goy.SymNode("reduce")}), goy.SymNode("dip"),
			goy.QuotNode([]goy.Node{goy.SymNode("swap")}), goy.SymNode("dip"),
			goy.SymNode("pair"),
		)
		t.push(makeADVal(initV.Shape, outAct))
		savedSh := PairShape(arr.Shape, ctx.Shape)
		t.pushTapeFwd(len(t.stack), savedSh)
		tc := len(t.tapeShapes)

		bwd := popTapeBwd(len(t.stack), tc)
		// Top of bwd stack is `[d_out, (arr, ctx)]`!
		// Let's transform `[d_out, (arr, ctx)]`:
		//   `[ dup ] dip` -> `[d_out, d_out, (arr, ctx)]`
		//   `unpair` -> `[d_out, d_out, arr, ctx]`
		//   `[ swap ] dip swap pair` -> `[d_out, arr, (ctx, d_out)]`!
		bwd = append(bwd,
			goy.QuotNode([]goy.Node{goy.SymNode("dup")}), goy.SymNode("dip"),
			goy.SymNode("unpair"),
			goy.QuotNode([]goy.Node{goy.SymNode("swap")}), goy.SymNode("dip"),
			goy.SymNode("swap"), goy.SymNode("pair"),
		)
		if !ctx.AnyActive() {
			if shapeHasArray(ctx.Shape) {
				// Replace previous `[dup] dip unpair [swap] dip swap pair` with keeping `ctx` as template!
				bwd = popTapeBwd(len(t.stack), tc)
				// `[d_out, (arr, ctx)]` -> `unpair` -> `[d_out, arr, ctx]` -> `dup` `ctx`!
				// `[d_out, arr, ctx]` -> `[ [dup] dip swap ] dip` -> `[d_out, arr, d_out, ctx]` -> `dup` -> `[d_out, arr, d_out, ctx, ctx]`
				// `[ swap pair [elemVJP drop] curry map swap ] dip` -> `[d_arr, d_out, ctx]` -> `zeroFromTemplate(ctx)`!
				bwd = append(bwd,
					goy.SymNode("unpair"),
					goy.QuotNode([]goy.Node{
						goy.QuotNode([]goy.Node{goy.SymNode("dup")}), goy.SymNode("dip"),
						goy.SymNode("swap"),
					}), goy.SymNode("dip"),
					goy.SymNode("dup"),
					goy.QuotNode([]goy.Node{
						goy.SymNode("swap"), goy.SymNode("pair"),
						goy.QuotNode(append(elemVJP, goy.SymNode("drop"))), goy.SymNode("curry"), goy.SymNode("map"),
						goy.SymNode("swap"),
					}), goy.SymNode("dip"),
				)
				bwd = append(bwd, zeroFromTemplateNodes(ctx.Shape)...)
				t.addBwd(bwd...)
				return nil
			}
			zCtx, err := ZeroShapeNodes(ctx.Shape)
			if err != nil {
				return err
			}
			// `[d_out, arr, (ctx, d_out)]` -> `[elemVJP drop] curry map swap <zCtx>` -> `[d_arr, d_init, zero_ctx]`!
			bwd = append(bwd,
				goy.QuotNode(append(elemVJP, goy.SymNode("drop"))), goy.SymNode("curry"), goy.SymNode("map"),
				goy.SymNode("swap"),
			)
			bwd = append(bwd, zCtx...)
			t.addBwd(bwd...)
			return nil
		}
		zCtx, err := ZeroShapeNodes(ctx.Shape)
		if err != nil {
			return err
		}
		// `ctx` is active: `arr (ctx, d_out) [elemVJP pair] curry map` -> `[d_out, [(d_elem, d_ctx)]]`
		bwd = append(bwd,
			goy.QuotNode(append(elemVJP, goy.SymNode("pair"))), goy.SymNode("curry"), goy.SymNode("map"),
			goy.SymNode("dup"),
			goy.QuotNode([]goy.Node{goy.SymNode("unpair"), goy.SymNode("drop")}), goy.SymNode("map"),
			goy.SymNode("swap"),
			goy.QuotNode([]goy.Node{goy.SymNode("unpair"), goy.SymNode("swap"), goy.SymNode("drop")}), goy.SymNode("map"),
		)
		bwd = append(bwd, zCtx...)
		bwd = append(bwd,
			goy.QuotNode(AddShapeNodes(ctx.Shape)), goy.SymNode("reduce"),
			// Stack is `[d_out, d_arr, d_ctx]` -> `[swap] dip` -> `[d_arr, d_out, d_ctx]` = `[d_arr, d_init, d_ctx]`!
			goy.QuotNode([]goy.Node{goy.SymNode("swap")}), goy.SymNode("dip"),
		)
		t.addBwd(bwd...)
		return nil
	}

	// General non-additive `reduce` fallback: unroll static `arr.Shape.ArrayLen` `at` steps!
	var unrolled []goy.Node
	// Stack before unroll is `[arr, init(, ctx)]`.
	// Unroll `i = 0 .. N-1`: fetch `arr i at` and run `body`!
	if hasCtx {
		// Pack `(arr, ctx)` or step directly for small static lengths
		for idx := 0; idx < arr.Shape.ArrayLen; idx++ {
			// `[arr, acc, ctx]` -> `[ [dup idx at] dip swap ] dip` -> `[arr, acc, elem, ctx]`
			stepFetch := []goy.Node{
				goy.QuotNode([]goy.Node{
					goy.QuotNode([]goy.Node{goy.SymNode("dup"), goy.IntNode(int64(idx)), goy.SymNode("at")}), goy.SymNode("dip"),
					goy.SymNode("swap"),
				}), goy.SymNode("dip"),
			}
			// Duplicate `ctx` if not last iteration: `[dup] dip`? Keep `ctx`: `dup [ body ] dip` -> `[arr, acc', ctx]`!
			unrolled = append(unrolled, stepFetch...)
			unrolled = append(unrolled, goy.SymNode("dup"), goy.QuotNode(body), goy.SymNode("dip"))
		}
		unrolled = append(unrolled, goy.SymNode("drop"), goy.QuotNode([]goy.Node{goy.SymNode("drop")}), goy.SymNode("dip"))
		t.push(arr)
		t.push(initV)
		t.push(ctx)
		return t.evalSeq(unrolled)
	}
	for idx := 0; idx < arr.Shape.ArrayLen; idx++ {
		// `[arr, acc]` -> `[dup idx at] dip swap` -> `[arr, acc, elem]` -> `body` -> `[arr, acc']`
		unrolled = append(unrolled,
			goy.QuotNode([]goy.Node{goy.SymNode("dup"), goy.IntNode(int64(idx)), goy.SymNode("at")}), goy.SymNode("dip"),
			goy.SymNode("swap"),
		)
		unrolled = append(unrolled, body...)
	}
	unrolled = append(unrolled, goy.QuotNode([]goy.Node{goy.SymNode("drop")}), goy.SymNode("dip"))
	t.push(arr)
	t.push(initV)
	return t.evalSeq(unrolled)
}

// =============================================================================
// 3. Public API: DifferentiateWord -> Pure `.goya` VJP / Split Fwd+Bwd Words
// =============================================================================

type GradOptions struct {
	InShapes   []Shape
	ActiveMask []bool // nil defaults to all inputs with float leaves
	KeepPrimal bool   // if true, VJP leaves `out` below active gradients: `in... dout -- out din_act...`
}

type GradOutput struct {
	VJPBody   []goy.Node // `in_0 ... in_{k-1} d_out -- (out) d_in_act...`
	FwdBody   []goy.Node // `in_0 ... in_{k-1} -- (tape) out`
	BwdBody   []goy.Node // `(tape) d_out -- d_in_act...`
	HasTape   bool
	TapeShape Shape
	OutShape  Shape
}

// DifferentiateSeq differentiates any Goya AST sequence (using dictionary `corpus`) into pure `.goya` AST nodes.
func DifferentiateSeq(corpus *goy.Corpus, seq []goy.Node, opts GradOptions) (*GradOutput, error) {
	InitGoyaPrimitives()
	dict := make(map[string][]goy.Node)
	if corpus != nil {
		for _, w := range corpus.Dict {
			dict[w.Name] = w.Body
		}
	}
	foSeq, outShapes, err := DefunctionalizeSeq(dict, seq, opts.InShapes)
	if err != nil {
		return nil, err
	}
	if len(outShapes) != 1 {
		return nil, fmt.Errorf("grad: target sequence must produce 1 output value, produced %d", len(outShapes))
	}

	activeMask := opts.ActiveMask
	if len(activeMask) == 0 {
		activeMask = make([]bool, len(opts.InShapes))
		for i, sh := range opts.InShapes {
			activeMask[i] = makeADVal(sh, true).AnyActive()
		}
	}
	if len(activeMask) != len(opts.InShapes) {
		return nil, fmt.Errorf("grad: ActiveMask length %d != InShapes length %d", len(activeMask), len(opts.InShapes))
	}

	initStack := make([]adVal, len(opts.InShapes))
	for i, sh := range opts.InShapes {
		initStack[i] = makeADVal(sh, activeMask[i])
	}

	tr, err := traceFirstOrderAD(foSeq, initStack)
	if err != nil {
		return nil, err
	}
	tapeSh, hasTape := tr.currentTapeShape()
	rawBwd := tr.buildBwdSeq()

	// Filter rawBwd output `[din_0, ..., din_{k-1}]` down to only active inputs where `activeMask[i] == true`!
	var filterDrops []goy.Node
	activeRemaining := 0
	for _, act := range activeMask {
		if act {
			activeRemaining++
		}
	}
	// Walk from top (`k-1`) down to `0`, dropping inactive cotangents via `dipN`.
	keptAbove := 0
	for i := len(activeMask) - 1; i >= 0; i-- {
		if activeMask[i] {
			keptAbove++
		} else {
			filterDrops = append(filterDrops, dipN(keptAbove, []goy.Node{goy.SymNode("drop")})...)
		}
	}
	bwdFiltered := append(rawBwd, filterDrops...)

	// Assemble standalone VJP: `in_0 ... in_{k-1} d_out -- (out) d_in_act...`
	var vjp []goy.Node
	// `[ fwd ] dip` runs `fwd` on `in_0 ... in_{k-1}` below `d_out`, leaving `[(tape,) out, d_out]`.
	vjp = append(vjp, goy.QuotNode(goy.CloneNodes(tr.fwd)), goy.SymNode("dip"))
	if !opts.KeepPrimal {
		// Drop `out`: `[..., out, d_out] -> swap drop -> [..., d_out]`, then `bwdFiltered`!
		vjp = append(vjp, goy.SymNode("swap"), goy.SymNode("drop"))
		vjp = append(vjp, bwdFiltered...)
	} else {
		// Move `out` below `(tape,) d_out` so `bwdFiltered` runs above `out`, leaving `[out, d_in_act...]`!
		if hasTape {
			// `[tape, out, d_out] -> [swap] dip -> [out, tape, d_out]`, then `[ bwdFiltered ]`?
			// Wait: `dip` runs below top item; to run `bwdFiltered` above `out`, pack `(tape, d_out)`?
			// Even simpler: `[swap] dip` gives `[out, tape, d_out]`; pack `pair` -> `[out, (tape, d_out)]`,
			// no—`out` is at bottom, so `bwdFiltered` does NOT touch `out` at all!!
			// Remember every op in `bwdFiltered` only touches the top `(tape, d_out)` items!
			vjp = append(vjp, goy.QuotNode([]goy.Node{goy.SymNode("swap")}), goy.SymNode("dip"))
			vjp = append(vjp, bwdFiltered...)
		} else {
			// `[out, d_out]` -> `out` is already below `d_out`! `bwdFiltered` only touches `d_out`!
			vjp = append(vjp, bwdFiltered...)
		}
	}

	return &GradOutput{
		VJPBody:   rewriteNodesToV2Sigils(vjp),
		FwdBody:   rewriteNodesToV2Sigils(tr.fwd),
		BwdBody:   rewriteNodesToV2Sigils(bwdFiltered),
		HasTape:   hasTape,
		TapeShape: tapeSh,
		OutShape:  outShapes[0],
	}, nil
}

// ParseShapeSpec parses compact CLI shape descriptors such as `f32`, `i32`, `bool`, `(f32,f32)`, `[9](f32,(f32,f32))`.
func ParseShapeSpec(spec string) (Shape, error) {
	s := strings.TrimSpace(spec)
	switch s {
	case "f32", "float":
		return ScalarShape(KindFloat), nil
	case "i32", "int":
		return ScalarShape(KindInt), nil
	case "bool":
		return ScalarShape(KindBool), nil
	}
	if strings.HasPrefix(s, "[") {
		closeIdx := strings.IndexByte(s, ']')
		if closeIdx <= 1 {
			return Shape{}, fmt.Errorf("invalid array shape %q", s)
		}
		var n int
		if _, err := fmt.Sscanf(s[1:closeIdx], "%d", &n); err != nil || n <= 0 {
			return Shape{}, fmt.Errorf("invalid array length in %q", s)
		}
		el, err := ParseShapeSpec(s[closeIdx+1:])
		if err != nil {
			return Shape{}, err
		}
		return ArrayShape(n, el), nil
	}
	if strings.HasPrefix(s, "(") && strings.HasSuffix(s, ")") {
		inner := s[1 : len(s)-1]
		// Split on commas at depth 0; right-associate `(a, b, c)` into `(a, (b, c))`!
		var parts []string
		depth := 0
		start := 0
		for i := 0; i < len(inner); i++ {
			switch inner[i] {
			case '(', '[':
				depth++
			case ')', ']':
				depth--
			case ',':
				if depth == 0 {
					parts = append(parts, inner[start:i])
					start = i + 1
				}
			}
		}
		parts = append(parts, inner[start:])
		if len(parts) < 2 {
			return Shape{}, fmt.Errorf("tuple shape %q requires >= 2 fields", s)
		}
		cur, err := ParseShapeSpec(parts[len(parts)-1])
		if err != nil {
			return Shape{}, err
		}
		for i := len(parts) - 2; i >= 0; i-- {
			lhs, err := ParseShapeSpec(parts[i])
			if err != nil {
				return Shape{}, err
			}
			cur = PairShape(lhs, cur)
		}
		return cur, nil
	}
	return Shape{}, fmt.Errorf("unrecognized shape spec %q", s)
}
