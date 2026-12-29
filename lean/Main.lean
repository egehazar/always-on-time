import Ontime.Check
import Ontime.Forever
import Std.Data.HashMap

/-!
# The command line tool

It finds the slowest way through a finished program and writes it down as numbers for the proven
checker. Nothing here has to be trusted: if this file were wrong, the checker would refuse.
-/
open Ontime Std

def hex (n : Nat) : String := "0x" ++ String.ofList (Nat.toDigits 16 n)

/-- The program as 16-bit pieces. -/
def pieces (b : ByteArray) : Array Nat :=
  Array.ofFn (n := b.size / 2) fun i => (b.get! (2 * i)).toNat + 256 * (b.get! (2 * i + 1)).toNat

structure Found where
  /-- For each address: the most cycles until the goal. -/
  most : HashMap Nat Nat := {}
  /-- And the next step on that slowest way. -/
  next : HashMap Nat (Bool × Nat) := {}
  busy : HashMap Nat Unit := {}

abbrev Search := ExceptT String (StateM Found)

/-- The most cycles from the end of the instruction at `pc` until the goal. -/
partial def most (m : Memory) (slow : Nat → Nat) (goal : Nat → Nat → Bool) (pc : Nat) :
    Search Nat := do
  if let some w := (← get).most[pc]? then return w
  if (← get).busy.contains pc then
    throw s!"there is a loop through {hex pc}: how often it runs is not in the program's shape"
  let some c := m.fetch pc | throw s!"it leaves the known program, to {hex pc}"
  unless supported c do throw s!"the rule does not cover the instruction at {hex pc}: {hex c}"
  if goal pc c then
    modify fun s => { s with most := s.most.insert pc 0 }
    return 0
  modify fun s => { s with busy := s.busy.insert pc () }
  let some l := ways pc c | throw s!"it jumps to an address from a register, at {hex pc}"
  let mut best := 0
  let mut way := (false, 0)
  for (jumped, pc') in l do
    let w ← most m slow goal pc'
    let some c' := m.fetch pc' | throw s!"it leaves the known program, to {hex pc'}"
    let w := cost c jumped c' pc' + late slow pc c + w
    if w > best then
      best := w
      way := (jumped, pc')
  let (b, w) := (best, way)
  modify fun s => { s with
    most := s.most.insert pc b, next := s.next.insert pc w, busy := s.busy.erase pc }
  return b

def firstCost (c pc : Nat) : Nat := 1 + (bif wide c && pc % 4 == 2 then 2 else 1) + divides c

/-- The slowest way to the next goal, instruction by instruction: cycles so far, address,
instruction. -/
partial def slowest (m : Memory) (slow : Nat → Nat) (goal : Nat → Nat → Bool) (f : Found)
    (pc sofar : Nat) (first : Bool := true) : List (Nat × Nat × Nat) :=
  let c := (m.fetch pc).getD 0
  (sofar, pc, c) :: if !first && goal pc c then [] else match f.next[pc]? with
    | none => []
    | some (j, pc') =>
      slowest m slow goal f pc' (sofar + cost c j ((m.fetch pc').getD 0) pc' + late slow pc c) false

/-- For a program that never ends: the same from every instruction that it can get to, past each goal
and on to the next one. Gives the most cycles from one goal to the next, and that goal. -/
partial def round (m : Memory) (slow : Nat → Nat) (goal : Nat → Nat → Bool) (entry : Nat) :
    Search (Nat × Nat) := do
  let _ ← most m slow goal entry
  let rec go (past : HashMap Nat Unit) (best : Nat × Nat) : Search (Nat × Nat) := do
    let new := (← get).most.toList.filter fun (pc, _) =>
      goal pc ((m.fetch pc).getD 0) && !past.contains pc
    if new.isEmpty then return best
    let mut past := past
    let mut best := best
    for (pc, _) in new do
      past := past.insert pc ()
      let c := (m.fetch pc).getD 0
      let some l := ways pc c | throw s!"it jumps to an address from a register, at {hex pc}"
      for (jumped, pc') in l do
        let w ← most m slow goal pc'
        let some c' := m.fetch pc' | throw s!"it leaves the known program, to {hex pc'}"
        let w := cost c jumped c' pc' + late slow pc c + w
        if w > best.1 then
          best := (w, pc)
          modify fun s => { s with next := s.next.insert pc (jumped, pc') }
    go past best
  go {} (0, entry)

/-! ## Which loads and stores go to a device?

For this the tool follows the numbers that are the same every time the program gets to a place:
addresses that the program builds from constants. A load or store that it cannot place this way is
printed, so that somebody looks at it. -/

/-- What is known about the 32 registers, and which of them (bit by bit) may hold anything. -/
abbrev Known := Array (Option Nat)

def signed (n bits : Nat) : Nat := if n ≥ 2 ^ (bits - 1) then n + (2 ^ 32 - 2 ^ bits) else n
/-- Puts together single bits of an instruction: `[(from, to)]`. -/
def gather (c : Nat) (l : List (Nat × Nat)) : Nat :=
  l.foldl (fun a (i, j) => a + field c i 1 * 2 ^ j) 0

/-- What the instruction `c` at `pc` leaves in the registers, as far as it is known. -/
def leaves (pc c : Nat) (k : Known) : Known :=
  let get (r : Nat) : Option Nat := if r == 0 then some 0 else k[r]?.join
  let put (r : Nat) (v : Option Nat) : Known := if r == 0 then k else k.set! r (v.map (· % 2 ^ 32))
  let plus (v : Option Nat) (n : Nat) : Option Nat := v.map (· + n)
  if wide c then
    let rd := field c 7 5
    match field c 0 7 with
    | 0x37 => put rd (some (field c 12 20 * 2 ^ 12))                                      -- lui
    | 0x17 => put rd (some (pc + field c 12 20 * 2 ^ 12))                                 -- auipc
    | 0x13 => put rd (if field c 12 3 == 0 then plus (get (field c 15 5)) (signed (field c 20 12) 12) else none)
    | 0x23 | 0x63 => k                                                                   -- stores, branches
    | 0x6f | 0x67 => put rd (some (pc + 4))                                               -- jal, jalr
    | _ => put rd none
  else
    let rd := field c 7 5
    let imm := signed (gather c [(2, 0), (3, 1), (4, 2), (5, 3), (6, 4), (12, 5)]) 6
    match field c 0 2, field c 13 3 with
    | 1, 0 => put rd (plus (get rd) imm)                                                  -- c.addi
    | 1, 2 => put rd (some imm)                                                           -- c.li
    | 1, 3 =>
      if rd == 2 then put 2 (plus (get 2) (signed (gather c [(6, 4), (2, 5), (5, 6), (3, 7), (4, 8), (12, 9)]) 10))
      else put rd (some (imm * 2 ^ 12))                                                   -- c.lui
    | 1, 1 => put 1 (some (pc + 2))                                                       -- c.jal
    | 1, 4 => put (8 + field c 7 3) none
    | 1, _ => k
    | 0, 0 => put (8 + field c 2 3) (plus (get 2) (gather c [(6, 2), (5, 3), (11, 4), (12, 5), (7, 6), (8, 7), (9, 8), (10, 9)]))
    | 0, 2 => put (8 + field c 2 3) none
    | 0, 4 => if field c 10 3 < 2 then put (8 + field c 2 3) none else k
    | 0, _ => k
    | 2, 4 =>
      if field c 2 5 == 0 then (if field c 12 1 == 1 then put 1 (some (pc + 2)) else k)   -- c.jalr, c.jr
      else if field c 12 1 == 0 then put rd (get (field c 2 5)) else put rd none          -- c.mv, c.add
    | 2, 6 => k
    | _, _ => put rd none

/-- Where a load or store goes: whether it is a store, and the address, if it is known. -/
def goesTo (c : Nat) (k : Known) : Bool × Option Nat :=
  let at_ (r n : Nat) : Option Nat := (if r == 0 then some 0 else k[r]?.join).map fun v => (v + n) % 2 ^ 32
  if wide c then
    if field c 5 1 == 1 then (true, at_ (field c 15 5) (signed (field c 7 5 + field c 25 7 * 32) 12))
    else (false, at_ (field c 15 5) (signed (field c 20 12) 12))
  else if field c 0 2 == 2 then
    if field c 15 1 == 1 then (true, at_ 2 (gather c [(9, 2), (10, 3), (11, 4), (12, 5), (7, 6), (8, 7)]))
    else (false, at_ 2 (gather c [(4, 2), (5, 3), (6, 4), (12, 5), (2, 6), (3, 7)]))
  else if field c 13 3 == 4 then
    (field c 11 1 == 1, at_ (8 + field c 7 3)
      (if field c 10 1 == 1 then field c 5 1 * 2 else field c 6 1 + field c 5 1 * 2))
  else (field c 15 1 == 1, at_ (8 + field c 7 3) (gather c [(6, 2), (10, 3), (11, 4), (12, 5), (5, 6)]))

/-- Where the program can go from here; a jump by a register is followed if its number is known. -/
def follow (pc c : Nat) (k : Known) : List Nat :=
  match ways pc c with
  | some l => l.map (·.2)
  | none =>
    let (r, n) := if wide c then (field c 15 5, signed (field c 20 12) 12) else (field c 7 5, 0)
    match k[r]?.join with
    | some v => [(v + n) % 2 ^ 32 / 2 * 2]
    | none => []

/-- All loads and stores that the program can get to: address, whether it is a store, and where it
goes. -/
partial def allAccesses (m : Memory) (entry : Nat) : List (Nat × Bool × Option Nat) :=
  let start : Known := Array.replicate 32 none
  let rec go (todo : List Nat) (at_ : HashMap Nat Known) : HashMap Nat Known :=
    match todo with
    | [] => at_
    | pc :: todo =>
      match m.fetch pc, at_[pc]? with
      | some c, some k =>
        let after := leaves pc c k
        let (todo, at_) := (follow pc c k).foldl (fun (todo, at_) pc' =>
          match at_[pc']? with
          | none => (pc' :: todo, at_.insert pc' after)
          | some old =>
            let both := old.zipWith (fun a b => if a == b then a else none) after
            if both == old then (todo, at_) else (pc' :: todo, at_.insert pc' both)) (todo, at_)
        go todo at_
      | _, _ => go todo at_
  let at_ := go [entry] (HashMap.emptyWithCapacity.insert entry start)
  let l := at_.toList.filterMap fun (pc, k) =>
    (m.fetch pc).bind fun c => if accesses c then some (pc, goesTo c k) else none
  (l.toArray.qsort fun a b => a.1 < b.1).toList

def number (s : String) : IO Nat :=
  let v := if s.startsWith "0x" then
      (s.drop 2).toString.toList.foldl (fun a c => a.bind fun a =>
        if c.isDigit then some (16 * a + (c.toNat - 48))
        else if 'a' ≤ c && c ≤ 'f' then some (16 * a + (c.toNat - 87)) else none) (some 0)
    else s.toNat?
  match v with
  | some n => pure n
  | none => throw (IO.userError s!"not a number: {s}")

/-- Lines of numbers, eight in each. -/
def lines (l : List String) : String :=
  let rec go : Nat → List String → List String
    | 0, _ => []
    | _, [] => []
    | n + 1, l => ("  " ++ ", ".intercalate (l.take 8)) :: go n (l.drop 8)
  ",\n".intercalate (go l.length l)

/-- Which loads and stores may wait, and how long; the way it is written in a theorem. -/
def slowText (one : String → Nat → String → String) (l : List (Nat × Nat)) : String :=
  l.foldr (fun (a, n) rest => one (hex a) n rest) "0"

def slowLean : List (Nat × Nat) → String :=
  slowText fun a n rest => s!"(bif pc == {a} then {n} else {rest})"

def slowAntt : List (Nat × Nat) → String :=
  slowText fun a n rest => s!"(cond (eqb pc {a}) {n} {rest})"

def theoremFile (name : String) (base entry limit : Nat) (slow : List (Nat × Nat)) (goal : String)
    (image : Array Nat) (cert : List (Nat × Nat)) : String :=
  let slow := slowLean slow
  s!"import Ontime.Check\n\n/-! Written by the tool; checked by Lean. -/\nnamespace Ontime.{name}\n\n" ++
  s!"/-- The finished program, as the compiler left it, from address {hex base} on. -/\n" ++
  s!"def image : List Nat := [\n{lines (image.toList.map hex)}]\n\n" ++
  s!"/-- The most cycles from each instruction to the goal. -/\n" ++
  s!"def most : List (Nat × Nat) := [\n{lines (cert.map fun (a, w) => s!"({hex a}, {w})")}]\n\n" ++
  s!"/-- From the jump to {hex entry} to the goal: never more than {limit} cycles. -/\n" ++
  s!"theorem on_time : OnTime (Memory.of {hex base} image) (fun pc => {slow}) {hex entry} ({goal}) {limit} :=\n" ++
  s!"  Ontime.on_time most (by decide +kernel)\n\nend Ontime.{name}\n"

/-- The same for AnTT, the proof checker of Rattle. -/
def anttFile (base entry limit : Nat) (slow : List (Nat × Nat)) (goal : String) (image : Array Nat)
    (cert : List (Nat × Nat)) : String :=
  let slow := slowAntt slow
  s!"-- Written by the tool; checked by AnTT.\n" ++
  s!"from Prim.Native.Nat use ℕ\nfrom native.Bool use eqb\nuse ontime.Check\nfrom ontime.Check use running\n" ++
  s!"from ontime.Instr use is_return\nfrom ontime.Rule use OnTime, memory_of\n" ++
  s!"from std.List use List, [], ◌∷◌\nfrom std.Path use refl\n\n" ++
  s!"-- The finished program, as the compiler left it, from address {hex base} on.\n" ++
  s!"unfoldable pub image : List ℕ\nimage = [\n{lines (image.toList.map hex)} ]\n\n" ++
  s!"-- The most cycles from each instruction to the goal.\n" ++
  s!"most : List (ℕ × ℕ)\nmost = [\n{lines (cert.map fun (a, w) => s!"({hex a}, {w})")} ]\n\n" ++
  s!"-- From the jump to {hex entry} to the goal: never more than {limit} cycles.\n" ++
  s!"pub on_time : OnTime (memory_of {hex base} image) (λ pc. {slow}) {hex entry} ({goal}) {limit}\n" ++
  s!"unfolding running image most\n" ++
  s!"on_time = Check.on_time _ _ _ _ _ most refl\n"

/-- A test for some addresses, the way it is written in a theorem. -/
def oneOf (equal : String) (l : List Nat) : String := " || ".intercalate (l.map fun a => s!"{equal} {hex a}")

/-- The theorem that a program that never ends always reacts in time. -/
def reactFile (name : String) (base entry limit : Nat) (slow : List (Nat × Nat)) (sensor pin : List Nat)
    (image : Array Nat) (reads sets again : Nat) (toSensor toPin : List (Nat × Nat)) : String :=
  let slow := slowLean slow
  let program := s!"(Memory.of {hex base} image) slow {hex entry}"
  let list (l : List (Nat × Nat)) := lines (l.map fun (a, w) => s!"({hex a}, {w})")
  s!"import Ontime.Forever\n\n/-! Written by the tool; checked by Lean. -/\nnamespace Ontime.{name}\n\n" ++
  s!"/-- The finished program, as the compiler left it, from address {hex base} on. -/\n" ++
  s!"def image : List Nat := [\n{lines (image.toList.map hex)}]\n\n" ++
  s!"/-- The instructions that read the sensor, and those that set the pin. -/\n" ++
  s!"def sensor (pc : Nat) : Bool := {oneOf "pc ==" sensor}\n" ++
  s!"def pin (pc : Nat) : Bool := {oneOf "pc ==" pin}\n\n" ++
  s!"/-- The loads and stores that a device may keep waiting, and for how many cycles at most. -/\n" ++
  s!"def slow (pc : Nat) : Nat := {slow}\n\n" ++
  s!"/-- The most cycles from each instruction to the next reading of the sensor, -/\n" ++
  s!"def toSensor : List (Nat × Nat) := [\n{list toSensor}]\n\n" ++
  s!"/-- and to the next setting of the pin. -/\n" ++
  s!"def toPin : List (Nat × Nat) := [\n{list toPin}]\n\n" ++
  s!"/-- It reads the sensor at least every {reads} cycles, forever. -/\n" ++
  s!"theorem reads : Forever {program} (fun pc _ => sensor pc) {reads} :=\n" ++
  s!"  Ontime.forever toSensor (by decide +kernel)\n\n" ++
  s!"/-- After each reading, it sets the pin within {sets} cycles. -/\n" ++
  s!"theorem sets : Whenever {program} sensor (fun pc _ => pin pc) {sets} :=\n" ++
  s!"  Ontime.whenever {again} toPin (by decide +kernel)\n\n" ++
  s!"/-- So whatever happens at the sensor, the pin answers within {limit} cycles, always. -/\n" ++
  s!"theorem in_time : Reacts {program} sensor pin {limit} :=\n" ++
  s!"  Ontime.reacts {reads} {sets} reads sets (by decide)\n\nend Ontime.{name}\n"

/-- The same for AnTT. -/
def reactAntt (base entry limit : Nat) (slow : List (Nat × Nat)) (sensor pin : List Nat)
    (image : Array Nat) (reads sets again : Nat) (toSensor toPin : List (Nat × Nat)) : String :=
  let slow := slowAntt slow
  let program := s!"(memory_of {hex base} image) slow {hex entry}"
  let list (l : List (Nat × Nat)) := lines (l.map fun (a, w) => s!"({hex a}, {w})")
  s!"-- Written by the tool; checked by AnTT.\n" ++
  s!"from Prim.Native.Nat use ℕ\nfrom native.Bool use eqb\nfrom ontime.Check use running\n" ++
  s!"from ontime.Forever use forever, reacts, running_on, whenever\n" ++
  s!"from ontime.Rule use Forever, Reacts, Whenever, memory_of\n" ++
  s!"from std.Bool use Bool, cond, ◌||◌\nfrom std.List use List, [], ◌∷◌\nfrom std.Path use refl\n\n" ++
  s!"-- The finished program, as the compiler left it, from address {hex base} on.\n" ++
  s!"unfoldable pub image : List ℕ\nimage = [\n{lines (image.toList.map hex)} ]\n\n" ++
  s!"-- The instructions that read the sensor, and those that set the pin.\n" ++
  s!"unfoldable pub sensor : ℕ → Bool\nsensor pc = {oneOf "eqb pc" sensor}\n\n" ++
  s!"unfoldable pub pin : ℕ → Bool\npin pc = {oneOf "eqb pc" pin}\n\n" ++
  s!"-- The loads and stores that a device may keep waiting, and for how many cycles at most.\n" ++
  s!"unfoldable pub slow : ℕ → ℕ\nslow pc = {slow}\n\n" ++
  s!"-- The most cycles from each instruction to the next reading of the sensor,\n" ++
  s!"to_sensor : List (ℕ × ℕ)\nto_sensor = [\n{list toSensor} ]\n\n" ++
  s!"-- and to the next setting of the pin.\n" ++
  s!"to_pin : List (ℕ × ℕ)\nto_pin = [\n{list toPin} ]\n\n" ++
  s!"-- It reads the sensor at least every {reads} cycles, forever.\n" ++
  s!"pub reads : Forever {program} (λ pc c. sensor pc) {reads}\n" ++
  s!"unfolding running running_on image sensor slow to_sensor\n" ++
  s!"reads = forever _ _ _ _ _ to_sensor refl\n\n" ++
  s!"-- After each reading, it sets the pin within {sets} cycles.\n" ++
  s!"pub sets : Whenever {program} sensor (λ pc c. pin pc) {sets}\n" ++
  s!"unfolding running running_on image sensor pin slow to_pin\n" ++
  s!"sets = whenever _ _ _ _ _ _ {again} to_pin refl\n\n" ++
  s!"-- So whatever happens at the sensor, the pin answers within {limit} cycles, always.\n" ++
  s!"pub in_time : Reacts {program} sensor pin {limit}\n" ++
  s!"in_time = reacts _ _ _ _ _ {reads} {sets} _ reads sets omega\n"

/-- Everything that the rule needs from one instruction, in one number. -/
def packed (c : Nat) : UInt64 :=
  if supported c then
    (1 + loads c * 2 + needs1 c * 2 ^ 6 + needs2 c * 2 ^ 11 + divides c * 2 ^ 16
      + (alwaysJumps c).toNat * 2 ^ 21 + (mayJump c).toNat * 2 ^ 22
      + (mayJump c && backward c).toNat * 2 ^ 23
      + (if !jumpsByRegister c && (alwaysJumps c || mayJump c) then distance c else 0) * 2 ^ 24
      + (accesses c).toNat * 2 ^ 56 + (jumpsByRegister c).toNat * 2 ^ 57 + size c * 2 ^ 58).toUInt64
  else 0

/-- A fingerprint of `packed` for the instructions `4 * k + 3`, `from ≤ k < to`. -/
def fingerprint (lo hi : Nat) : UInt64 := Id.run do
  let mut h : UInt64 := 0
  for k in [lo:hi] do
    h := (h ^^^ packed (4 * k + 3)) * 0x9E3779B97F4A7C15
    h := h ^^^ (h >>> 29)
  return h

/-- Compares the rule with a run on the simulated chip. Each line of the file is one finished
instruction: cycle, address, code, predicted, jumped, cycles of waiting for the bus before it. -/
def compare (file : String) (slow : Nat → Nat) (listed : Bool) : IO UInt32 := do
  let mut before : Option (Nat × Nat × Bool × Nat) := none      -- cycle, code, jumped, address
  let mut on := false
  let mut n := 0
  let mut took := 0
  let mut allowed := 0
  let mut early := 0
  let mut waits := 0
  for l in (← IO.FS.lines file) do
    let w := (l.splitOn " ").filter (· != "")
    let [cyc, pc, code, _, jumped, waited] := w | throw (IO.userError s!"odd line: {l}")
    let waited ← number waited
    let cyc ← number cyc
    let pc ← number ("0x" ++ pc)
    let code ← number ("0x" ++ code)
    let code := bif wide code then code else code % 2 ^ 16
    let jumped := jumped == "1"
    if !supported code then
      on := false
    else if let some (cyc', code', jumped', pc') := before then
      if on then
        let c := cost code' jumped' code pc + waited
        n := n + 1; took := took + (cyc - cyc'); allowed := allowed + c; waits := waits + waited
        if cyc - cyc' > c then
          IO.println s!"THE RULE IS BROKEN in cycle {cyc}: {l}"; return 1
        if cyc - cyc' < c then early := early + 1
        if listed && waited > slow pc' then
          IO.println s!"A DEVICE WAS SLOWER THAN ALLOWED: {hex pc'} waited {waited} cycles, before {l}"; return 1
    if supported code && jumped && (alwaysJumps code || mayJump code) then on := true
    before := some (cyc, code, jumped, pc)
  IO.println s!"{n} instructions, {took} cycles; the rule allows {allowed}. {early} were earlier than allowed, none later. {waits} cycles of waiting for devices."
  return 0

def usage := "ontime prove <image.bin> <base> <entry> <limit> <ret | goal address> [<Name> <file to write>] [slow <address> <cycles>]...
ontime react <image.bin> <base> <entry> <limit> <sensor> <pin> [<Name> <file to write>] [devices <cycles> [<device> <cycles>]...]
                               (for a program that never ends; <sensor>: the address that it reads,
                               <pin>: the address that it writes to; and for how many cycles a device,
                               0x40000000 to 0x5fffffff, may keep a load or store waiting. A device,
                               that is the 32 kB from its address on, can have a number of its own)
ontime compare <trace> [slow <address> <cycles>]...
                               (the rule against a run on the simulated chip)
ontime table <part 0..63>      (compares with formal/cost.vh, see check/table.sh)"

/-- Takes the `slow` options out of the command line. -/
def slowOnes : List String → IO (List String × List (Nat × Nat))
  | "slow" :: a :: n :: rest => do
    let (l, s) ← slowOnes rest
    return (l, (← number a, ← number n) :: s)
  | x :: rest => do
    let (l, s) ← slowOnes rest
    return (x :: l, s)
  | [] => return ([], [])

/-- Takes `devices <cycles> [<device> <cycles>]...` off the end of the command line: for how many cycles
a load or store may have to wait, by its address. -/
def deviceOnes : List String → IO (List String × (Nat → Nat))
  | "devices" :: n :: own => do
    let n ← number n
    let rec pairs : List String → IO (List (Nat × Nat))
      | a :: n :: rest => do return (← number a, ← number n) :: (← pairs rest)
      | _ => return []
    let own ← pairs own
    return ([], fun a =>
      if a < 0x40000000 || 0x60000000 ≤ a then 0
      else match own.find? fun (d, _) => d ≤ a && a < d + 0x8000 with
        | some (_, n) => n
        | none => n)
  | x :: rest => do
    let (l, f) ← deviceOnes rest
    return (x :: l, f)
  | [] => return ([], fun _ => 0)

def main (args : List String) : IO UInt32 := do
  let (args, slowList) ← slowOnes args
  let slow : Nat → Nat := fun pc => (slowList.lookup pc).getD 0
  match args with
  | "table" :: part :: _ =>
    let p ← number part
    for i in [0:4] do
      let lo := (p * 4 + i) * 2 ^ 22
      IO.println s!"{p * 4 + i} {fingerprint lo (lo + 2 ^ 22)}"
    if p == 0 then
      for c in [0:2 ^ 16] do
        if c % 4 != 3 then IO.println s!"{c} {packed c}"
    return 0
  | "compare" :: file :: _ => compare file slow !slowList.isEmpty
  | "prove" :: file :: base :: entry :: limit :: goalText :: rest =>
    let image := pieces (← IO.FS.readBinFile file)
    let base ← number base
    let entry ← number entry
    let limit ← number limit
    let array : Memory := fun a =>
      if base ≤ a && a % 2 == 0 then image[(a - base) / 2]? else none
    let goalAt ← if goalText == "ret" then pure 0 else number goalText
    let goal : Nat → Nat → Bool :=
      if goalText == "ret" then fun _ c => isReturn c else fun pc _ => pc == goalAt
    let (r, f) := (most array slow goal entry).run.run {}
    match r with
    | .error e => IO.println s!"NO ANSWER: {e}"; return 2
    | .ok w =>
      let first := firstCost ((array.fetch entry).getD 0) entry
      let total := first + w
      let way := slowest array slow goal f entry first
      if total > limit then
        IO.println s!"REFUSED: it can take {total} cycles, the limit is {limit}. The slowest way:"
        for (t, pc, c) in way do IO.println s!"{t} {hex pc} {hex c}"
        return 1
      let cert := (f.most.toArray.qsort fun a b => a.1 < b.1).toList
      let m := Memory.of base image.toList
      unless check m slow goal entry limit cert do
        IO.println "the checker does not accept this; that is a fault in the search"; return 3
      IO.println s!"ACCEPTED: at most {total} cycles, the limit is {limit}. {cert.length} instructions; the slowest way has {way.length}."
      match rest with
      | [name, out] =>
        if out.endsWith ".antt" then
          let g := if goalText == "ret" then "λ pc c. is_return c" else s!"λ pc c. eqb pc {hex goalAt}"
          IO.FS.writeFile out (anttFile base entry limit slowList g image cert)
        else
          let g := if goalText == "ret" then "fun _ c => isReturn c" else s!"fun pc _ => pc == {hex goalAt}"
          IO.FS.writeFile out (theoremFile name base entry limit slowList g image cert)
      | _ => for (t, pc, c) in way do IO.println s!"{t} {hex pc} {hex c}"
      return 0
  | "react" :: file :: base :: entry :: limit :: sensor :: pin :: rest =>
    let image := pieces (← IO.FS.readBinFile file)
    let base ← number base
    let entry ← number entry
    let limit ← number limit
    let sensorAt ← number sensor
    let pinAt ← number pin
    let (rest, waits) ← deviceOnes rest
    let array : Memory := fun a =>
      if base ≤ a && a % 2 == 0 then image[(a - base) / 2]? else none
    let found := allAccesses array base
    let sensor := found.filterMap fun (pc, w, a) => if !w && a == some sensorAt then some pc else none
    let pin := found.filterMap fun (pc, w, a) => if w && a == some pinAt then some pc else none
    let slowList := found.filterMap fun (pc, _, a) =>
      let n := (a.map waits).getD 0
      if n != 0 then some (pc, n) else none
    let slow : Nat → Nat := fun pc => (slowList.lookup pc).getD 0
    IO.println s!"It reads the sensor at {", ".intercalate (sensor.map hex)}, and sets the pin at {", ".intercalate (pin.map hex)}."
    for (pc, w, a) in found do
      if a.isNone then
        IO.println s!"Not known, and taken to be in the chip's own memory: where the {if w then "store" else "load"} at {hex pc} goes."
    let atSensor : Nat → Nat → Bool := fun pc _ => sensor.contains pc
    let atPin : Nat → Nat → Bool := fun pc _ => pin.contains pc
    let (r1, f1) := (round array slow atSensor entry).run.run {}
    let (r2, f2) := (round array slow atPin entry).run.run {}
    match r1, r2 with
    | .error e, _ => IO.println s!"NO ANSWER on the way to the sensor: {e}"; return 2
    | _, .error e => IO.println s!"NO ANSWER on the way to the pin: {e}"; return 2
    | .ok (again1, from1), .ok (again2, _) =>
      let sorted (f : Found) := (f.most.toArray.qsort fun a b => a.1 < b.1).toList
      let toSensor := sorted f1
      let toPin := sorted f2
      let first := firstCost ((array.fetch entry).getD 0) entry
      let reads := toSensor.foldl (fun a p => max a p.2) (max again1 (first + (f1.most.getD entry 0)))
      let (sets, from2) := sensor.foldl (fun a pc => match f2.most[pc]? with
        | some w => if w > a.1 then (w, pc) else a
        | none => a) (0, 0)
      let total := reads + sets
      let tell (goal : Nat → Nat → Bool) (f : Found) (pc : Nat) : IO Unit := do
        for (t, pc, c) in slowest array slow goal f pc 0 do IO.println s!"{t} {hex pc} {hex c}"
      if total > limit then
        IO.println s!"REFUSED: it can take {total} cycles, the limit is {limit}: up to {reads} until it reads the sensor again, and then up to {sets} until it sets the pin."
      else
        let m := Memory.of base image.toList
        unless checkForever m slow atSensor entry reads toSensor
            && checkWhenever m slow atPin entry (fun pc => sensor.contains pc) again2 sets toPin do
          IO.println "the checker does not accept this; that is a fault in the search"; return 3
        IO.println s!"ACCEPTED: it reacts within {total} cycles, the limit is {limit}. It reads the sensor at least every {reads} cycles, and sets the pin at most {sets} cycles later. {toSensor.length} instructions."
      match rest with
      | [name, out] =>
        if total ≤ limit then
          let write := if out.endsWith ".antt" then reactAntt else reactFile name
          IO.FS.writeFile out (write base entry limit slowList sensor pin image reads sets again2 toSensor toPin)
      | _ =>
        IO.println "The slowest way from one reading to the next:"
        tell atSensor f1 from1
        IO.println "The slowest way from a reading to the pin:"
        tell atPin f2 from2
      return if total ≤ limit then 0 else 1
  | _ => IO.println usage; return 9
