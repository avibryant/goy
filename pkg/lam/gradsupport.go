package lam

// GradStatus classifies how `lam grad` (reverse-mode AD) treats a base primitive.
type GradStatus string

const (
	// GradYes: differentiated; cotangents flow through the primitive.
	GradYes GradStatus = "yes"
	// GradZero: accepted, but its result is integer- or bool-valued, so it carries no gradient.
	GradZero GradStatus = "zero"
	// GradPartial: accepted only in a restricted form (see the note).
	GradPartial GradStatus = "partial"
	// GradNo: rejected with an explicit diagnostic.
	GradNo GradStatus = "no"
)

// GradSupportInfo documents `lam grad` support for one base primitive.
type GradSupportInfo struct {
	Status GradStatus
	Note   string
}

// GradSupport is the single source of truth for which base primitives `lam grad` accepts.
// It drives `lam primitives`, `lam grad -h`, and the support tables in README.md and docs/index.html,
// and TestGradSupportTableMatchesBehavior checks every entry against DifferentiateSeq.
var GradSupport = map[string]GradSupportInfo{
	"^":       {GradYes, "cotangents of the two copies are summed"},
	"_":       {GradYes, "dropped value receives a zero cotangent"},
	"~":       {GradYes, "self-adjoint"},
	`\`:       {GradYes, "quotation is inlined, then differentiated"},
	",":       {GradYes, "adjoint is ."},
	".":       {GradYes, "adjoint is ,"},
	"'":       {GradYes, "captured value is differentiated like any other input"},
	"i":       {GradYes, "quotation is inlined, then differentiated"},
	"+":       {GradYes, ""},
	"-":       {GradYes, ""},
	"*":       {GradYes, ""},
	"/":       {GradYes, "f32 division; i32 / i32 carries no gradient"},
	"%":       {GradZero, "integer result"},
	"sin":     {GradYes, ""},
	"cos":     {GradYes, ""},
	"exp":     {GradYes, ""},
	"sqrt":    {GradYes, "gradient is defined as 0 where sqrt(x) is 0"},
	"=":       {GradZero, "bool result"},
	"<":       {GradZero, "bool result"},
	">":       {GradZero, "bool result"},
	"not":     {GradZero, "bool result"},
	"and":     {GradZero, "bool result"},
	"or":      {GradZero, "bool result"},
	"select":  {GradYes, "gradient flows to the chosen arm only; none to the condition"},
	"branch":  {GradNo, "use select"},
	"while":   {GradNo, "unroll a fixed number of steps, or use select"},
	"map":     {GradYes, ""},
	"zip":     {GradYes, ""},
	"reduce":  {GradPartial, "additive folds only: acc' = acc + f(elem), optionally guarded by a condition on elem"},
	"rotate":  {GradYes, "adjoint is rotate by -k"},
	"shift3d": {GradYes, "adjoint is shift3d by -delta"},
	"slice":   {GradNo, "use rotate or shift3d to bring the element into place"},
	"at":      {GradNo, "use rotate or shift3d to bring the element into place"},
	"length":  {GradZero, "integer result"},
}

// GradSupportSummary is the short text printed by `lam grad -h`.
const GradSupportSummary = `Differentiable subset (run 'lam primitives' for the per-primitive GRAD column):
  yes      ^ _ ~ \ , . ' i   + - * /   sin cos exp sqrt   select   map zip   rotate shift3d
  zero     % = < > not and or length   (accepted; integer/bool results carry no gradient)
  partial  reduce                      (additive folds only: acc' = acc + f(elem))
  no       branch while at slice       (rejected with a diagnostic)

Additive reduce examples:
  accepted   0.0 [ + ] reduce                       sum
  accepted   0.0 [ ^ * + ] reduce                   sum of squares
  accepted   0.0 [ ^ 0.0 > ~ 0.0 select + ] reduce  sum of positive elements
  rejected   1.0 [ * ] reduce                       product: acc is multiplied
  rejected   0.0 [ ~ 0.9 * + ] reduce               decayed sum: acc is scaled`
