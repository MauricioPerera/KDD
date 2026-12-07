import Closure

open Lean BoardClosure

structure Observation where
  name : String
  receipt : Option Receipt
  deriving FromJson

structure Trace where
  expected : Expected
  observations : List Observation
  deriving FromJson

def main (arguments : List String) : IO Unit := do
  let [path] := arguments | throw (IO.userError "Expected an observation JSON file")
  let input ← IO.FS.readFile path
  let .ok trace := (Json.parse input >>= fromJson? : Except String Trace)
    | throw (IO.userError "Invalid observation JSON")
  let verdicts := trace.observations.map fun observation =>
    (observation.name, checkClose trace.expected observation.receipt)
  IO.println (toJson verdicts).compress
