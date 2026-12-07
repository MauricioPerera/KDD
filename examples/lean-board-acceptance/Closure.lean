import Spec

namespace BoardClosure

def checkClose (expected : Expected) (receipt : Option Receipt) : Bool :=
  decide (ClosedUnderPolicy expected receipt)

theorem checkClose_correct (expected : Expected) (receipt : Option Receipt) :
    checkClose expected receipt = true ↔ ClosedUnderPolicy expected receipt :=
  decide_eq_true_iff

end BoardClosure
