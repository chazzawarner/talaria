/- `check FILE`: reads a plan and says whether `Talaria.check` accepts it. -/
import Lean.Data.Json
import Talaria.Checker
open Lean Talaria

/-- The decimal in the file, exactly. -/
def number (j : Json) : Except String Rat := do
  let n ← j.getNum?
  return (n.mantissa : Rat) / (10 : Rat) ^ n.exponent

def field (j : Json) (name : String) : Except String Rat := do number (← j.getObjVal? name)

def vector (j : Json) : Except String V := do
  match (← j.getArr?).toList with
  | [x, y, z] => return ⟨← number x, ← number y, ← number z⟩
  | _ => throw "a vector must have three parts"

/-- A root to twelve places. Only offered as a bound: the checker squares it to see. -/
def root (q : Rat) : Rat := (Nat.sqrt (q * 10 ^ 30).floor.toNat : Rat) / 10 ^ 15

def leg (j : Json) : Except String Leg := do
  let u ← vector (← j.getObjVal? "u")
  let s := root u.sq
  return ⟨← field j "h", u, s, s + 1 / 10 ^ 15⟩

def plan (j : Json) : Except String Plan := do
  let slope ← match j.getObjVal? "slope" with
    | .ok .null => pure none
    | .ok t => pure (some (← number t))
    | .error e => throw e
  return {
    r := ← vector (← j.getObjVal? "r"), v := ← vector (← j.getObjVal? "v")
    g := ← vector (← j.getObjVal? "g"), mass := ← field j "mass", thirst := ← field j "thirst"
    tmin := ← field j "tmin", tmax := ← field j "tmax", dry := ← field j "dry", slope
    slack := ← field j "slack", give := ← field j "give"
    legs := ← (← (← j.getObjVal? "legs").getArr?).toList.mapM leg }

def main (args : List String) : IO UInt32 := do
  let [path] := args | IO.eprintln "usage: check FILE"; return 2
  match Json.parse (← IO.FS.readFile path) >>= plan with
  | .error e => IO.eprintln s!"unreadable: {e}"; return 2
  | .ok p =>
    if check p then IO.println "accepted"; return 0
    IO.println "refused"; return 1
