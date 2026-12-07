import Closure
import Lean.Elab.Command
import Lean.Util.CollectAxioms

open Lean Elab Command BoardClosure

example (expected : Expected) (receipt : Option Receipt) :
    checkClose expected receipt = true ↔ ClosedUnderPolicy expected receipt :=
  checkClose_correct expected receipt

run_cmd do
  let axioms ← collectAxioms ``BoardClosure.checkClose_correct
  for dependency in axioms do
    unless dependency ∈ [``propext, ``Classical.choice, ``Quot.sound] do
      throwError "Unapproved axiom in closure proof: {dependency}"
