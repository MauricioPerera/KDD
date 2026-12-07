import Lean.Data.Json

open Lean

namespace BoardClosure

structure Expected where
  approved_ref : String
  tested_commit : String
  policy_sha256 : String
  obligations : List (String × String)
  deriving FromJson

structure Pass where
  iteration : Nat
  executed : Nat
  case_ids_sha256 : String
  output_sha256 : String
  deriving FromJson

structure Check where
  contract : String
  obligation : String
  passes : List Pass
  deriving FromJson

structure Receipt where
  approved_ref : String
  tested_commit : String
  policy_sha256 : String
  parents : List String
  checks : List Check
  deriving FromJson

def Check.key (check : Check) : String × String :=
  (check.contract, check.obligation)

def isDigest (value : String) : Bool :=
  value.length == 64 && value.toList.all ("0123456789abcdef".contains ·)

def twoPasses (passes : List Pass) : Prop :=
  match passes with
  | [first, second] =>
    first.iteration = 1 ∧ second.iteration = 2 ∧
    0 < first.executed ∧ first.executed = second.executed ∧
    first.case_ids_sha256 = second.case_ids_sha256 ∧
    isDigest first.case_ids_sha256 = true ∧
    isDigest first.output_sha256 = true ∧ isDigest second.output_sha256 = true
  | _ => False

instance (passes : List Pass) : Decidable (twoPasses passes) := by
  unfold twoPasses
  split <;> infer_instance

def checkedReceipt (expected : Expected) (receipt : Receipt) : Prop :=
  receipt.approved_ref = expected.approved_ref ∧
  receipt.tested_commit = expected.tested_commit ∧
  receipt.policy_sha256 = expected.policy_sha256 ∧
  receipt.parents = [expected.tested_commit] ∧
  expected.obligations ≠ [] ∧ expected.obligations.Nodup ∧
  receipt.checks.length = expected.obligations.length ∧
  (∀ key ∈ expected.obligations, (receipt.checks.filter (·.key == key)).length = 1) ∧
  (∀ row ∈ receipt.checks, twoPasses row.passes)

instance (expected : Expected) (receipt : Receipt) :
    Decidable (checkedReceipt expected receipt) := by
  unfold checkedReceipt
  infer_instance

def ClosedUnderPolicy (expected : Expected) (receipt : Option Receipt) : Prop :=
  match receipt with
  | some actual => checkedReceipt expected actual
  | none => False

instance (expected : Expected) (receipt : Option Receipt) :
    Decidable (ClosedUnderPolicy expected receipt) := by
  cases receipt <;> unfold ClosedUnderPolicy <;> infer_instance

end BoardClosure
