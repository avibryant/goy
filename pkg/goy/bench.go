package goy

import (
	"encoding/json"
	"fmt"
	"os"
)

type TestCase struct {
	In  string `json:"in"`
	Out string `json:"out"`
}

type Problem struct {
	ID          string     `json:"id"`
	Title       string     `json:"title"`
	Effect      string     `json:"effect"`
	Description string     `json:"description"`
	Tests       []TestCase `json:"tests"`
}

type ProblemResult struct {
	ProblemID string
	Passed    int
	Total     int
	Lexemes   int
	Error     string
}

func LoadProblems(path string) ([]Problem, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var probs []Problem
	if err := json.Unmarshal(data, &probs); err != nil {
		return nil, err
	}
	return probs, nil
}

// VerifyCorpus runs test cases for solved problems in Corpus.
// If requireAll is true, missing solutions for any problem in `probs` also fail verification.
func VerifyCorpus(c *Corpus, probs []Problem, requireAll bool) ([]ProblemResult, error) {
	if err := c.ValidateAndSortDAG(); err != nil {
		return nil, err
	}
	probMap := make(map[string]Problem, len(probs))
	for _, p := range probs {
		probMap[p.ID] = p
	}
	solMap := c.SolutionMap()

	// Ensure no unknown @problem_id exists in corpus.
	for _, s := range c.Solutions {
		if _, ok := probMap[s.ProblemID]; !ok {
			return nil, fmt.Errorf("corpus contains solution for unknown problem @%s", s.ProblemID)
		}
	}

	var results []ProblemResult
	var firstErr error

	for _, p := range probs {
		sol, hasSol := solMap[p.ID]
		if !hasSol {
			if requireAll {
				msg := fmt.Sprintf("missing solution for @%s", p.ID)
				results = append(results, ProblemResult{
					ProblemID: p.ID,
					Passed:    0,
					Total:     len(p.Tests),
					Error:     msg,
				})
				if firstErr == nil {
					firstErr = fmt.Errorf("%s", msg)
				}
			}
			continue
		}

		res := ProblemResult{
			ProblemID: p.ID,
			Total:     len(p.Tests),
			Lexemes:   sol.Lexemes(),
		}

		for tIdx, tc := range p.Tests {
			inStack, err := EvalDataStack(tc.In)
			if err != nil {
				return nil, fmt.Errorf("@%s test #%d invalid input %q: %w", p.ID, tIdx+1, tc.In, err)
			}
			wantStack, err := EvalDataStack(tc.Out)
			if err != nil {
				return nil, fmt.Errorf("@%s test #%d invalid expected output %q: %w", p.ID, tIdx+1, tc.Out, err)
			}

			vm := NewVM(c)
			vm.Stack = append(vm.Stack, inStack...)
			if err := vm.EvalNodes(sol.Body); err != nil {
				res.Error = fmt.Sprintf("test #%d (in: %s): runtime error: %v", tIdx+1, tc.In, err)
				if firstErr == nil {
					firstErr = fmt.Errorf("@%s %s", p.ID, res.Error)
				}
				break
			}
			if !StackApproxEqual(vm.Stack, wantStack, 1e-5, 1e-5) {
				res.Error = fmt.Sprintf("test #%d (in: %s): expected [%s], got [%s]",
					tIdx+1, tc.In, FormatStack(wantStack), FormatStack(vm.Stack))
				if firstErr == nil {
					firstErr = fmt.Errorf("@%s %s", p.ID, res.Error)
				}
				break
			}
			res.Passed++
		}
		results = append(results, res)
	}

	return results, firstErr
}
