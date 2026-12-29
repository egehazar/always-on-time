import Ontime.Instr

/-!
# The timing rule of the chip, and what it means for a program to be on time

The rule itself is proved in `formal/`, from the circuit of the RP2350's RISC-V processor, for
every program and for all time. Here it is the last line of `Follows`: a condition on what the
chip does, not something this file proves.
-/
namespace Ontime

/-- The most cycles from the end of instruction `a` (which jumped, or did not) to the end of the
next one, `b`, which is at address `pc`; to these come the cycles that the bus keeps `a` waiting. -/
def cost (a : Nat) (jumped : Bool) (b pc : Nat) : Nat :=
  let waits := loads a != 0 && (loads a == needs1 b || loads a == needs2 b)
  let turned := alwaysJumps a || (mayJump a && (jumped || backward a))
  1 + (bif waits then 1 else 0)
    + (bif turned then (bif wide b && pc % 4 == 2 then 2 else 1) else 0)
    + divides b

/-- The program in memory: the 16 bits at an address, where they are known. -/
abbrev Memory := Nat → Option Nat

/-- A finished program: its 16-bit pieces, from address `base` upwards. -/
def Memory.of (base : Nat) (image : List Nat) : Memory := fun a =>
  bif Nat.ble base a && a % 2 == 0 then image[(a - base) / 2]? else none

/-- The instruction at an address. -/
def Memory.fetch (m : Memory) (pc : Nat) : Option Nat :=
  match m pc with
  | none => none
  | some low =>
    bif wide low then
      match m ((pc + 2) % 2 ^ 32) with
      | none => none
      | some high => some (low + high * 2 ^ 16)
    else some low

/-- Where the program can go after the instruction `c` at `pc`: whether it jumped, and the next
address. `none`: to wherever a register says. -/
def ways (pc c : Nat) : Option (List (Bool × Nat)) :=
  let on := (pc + size c) % 2 ^ 32
  let to := (pc + distance c) % 2 ^ 32
  bif jumpsByRegister c then none
  else bif alwaysJumps c then some [(true, to)]
  else bif mayJump c then some [(false, on), (true, to)]
  else some [(false, on)]

/-- One instruction that the chip has carried out. -/
structure Done where
  pc     : Nat
  code   : Nat
  /-- Whether it went to the place that it names, and not on to the next address. -/
  jumped : Bool
  /-- For how many cycles the bus kept it waiting. -/
  waited : Nat
  /-- The clock cycle in which it finished. -/
  finish : Nat

/-- `d` is a call, a return or another jump without a condition. -/
def Done.isJump (d : Done) : Prop := supported d.code = true ∧ alwaysJumps d.code = true

/-- The instructions `r 1, ..., r i` are among those that the rule covers. -/
def Covered (r : Nat → Done) (i : Nat) : Prop := ∀ j, j < i → supported (r (j + 1)).code = true

/-- `r 0, r 1, ..., r n` is what the chip carried out, one instruction after the other, without a
trap or an interrupt in between; and `r 0` is not the first one after a trap or a sleep. -/
structure Follows (m : Memory) (r : Nat → Done) (n : Nat) : Prop where
  /-- It begins with a jump. -/
  begins : (r 0).isJump
  /-- As long as it meets only instructions that the rule covers, it carries out what is in memory, -/
  code  : ∀ i, i < n → Covered r i → ∀ c, m.fetch (r (i + 1)).pc = some c → (r (i + 1)).code = c
  /-- goes where the instructions say, -/
  way   : ∀ i, 0 < i → i < n → Covered r i → ∀ l, ways (r i).pc (r i).code = some l →
            ((r i).jumped, (r (i + 1)).pc) ∈ l
  /-- waits for the bus only at a load or a store, -/
  waits : ∀ i, i < n → Covered r i → accesses (r i).code = false → (r i).waited = 0
  /-- keeps the timing rule, -/
  rule  : ∀ i, i < n → Covered r (i + 1) →
            (r (i + 1)).finish ≤ (r i).finish
              + cost (r i).code (r i).jumped (r (i + 1)).code (r (i + 1)).pc + (r i).waited
  /-- and always finishes one instruction at a time. -/
  later : ∀ i, i < n → (r i).finish < (r (i + 1)).finish

/-- **Always on time.** Whenever a call or a jump leads to `entry`, the chip carries out an
instruction for which `goal` holds (say, the return to the caller) at most `limit` cycles later:
whatever is in the registers and in the rest of memory, as long as no trap or interrupt comes
in between, and no load or store at an address `pc` waits for more than `slow pc` cycles. -/
def OnTime (m : Memory) (slow : Nat → Nat) (entry : Nat) (goal : Nat → Nat → Bool) (limit : Nat) :
    Prop :=
  ∀ (r : Nat → Done) (n : Nat), Follows m r n → (∀ i, i < n → (r i).waited ≤ slow (r i).pc) →
    (r 1).pc = entry → limit ≤ n →
    ∃ k, 0 < k ∧ k ≤ limit ∧ goal (r k).pc (r k).code = true ∧
      (r k).finish ≤ (r 0).finish + limit

/-- **Again and again.** Once a call or a jump has led to `entry`, then after every single instruction
that the chip carries out from there on, one for which `goal` holds follows at most `limit` cycles
later. A program that never ends keeps this up forever: `n` can be as large as one likes. -/
def Forever (m : Memory) (slow : Nat → Nat) (entry : Nat) (goal : Nat → Nat → Bool) (limit : Nat) :
    Prop :=
  ∀ (r : Nat → Done) (n : Nat), Follows m r n → (∀ i, i < n → (r i).waited ≤ slow (r i).pc) →
    (r 1).pc = entry → ∀ i, i + limit ≤ n →
    ∃ k, i < k ∧ k ≤ i + limit ∧ goal (r k).pc (r k).code = true ∧
      (r k).finish ≤ (r i).finish + limit

/-- **From here to there.** The same, but only for what comes after an instruction at an address for
which `here` holds (say, the one that reads the sensor), each time the program gets there. -/
def Whenever (m : Memory) (slow : Nat → Nat) (entry : Nat) (here : Nat → Bool)
    (goal : Nat → Nat → Bool) (limit : Nat) : Prop :=
  ∀ (r : Nat → Done) (n : Nat), Follows m r n → (∀ i, i < n → (r i).waited ≤ slow (r i).pc) →
    (r 1).pc = entry → ∀ i, 0 < i → here (r i).pc = true → i + limit ≤ n →
    ∃ k, i < k ∧ k ≤ i + limit ∧ goal (r k).pc (r k).code = true ∧
      (r k).finish ≤ (r i).finish + limit

/-- **It always reacts in time.** Pick any moment `t` after the start, say the one in which the motor
current becomes too high. Then the chip reads the sensor after that moment, and after that reading
it carries out the instruction that sets the pin, all of it at most `limit` cycles after `t`. -/
def Reacts (m : Memory) (slow : Nat → Nat) (entry : Nat) (sensor pin : Nat → Bool) (limit : Nat) :
    Prop :=
  ∀ (r : Nat → Done) (n : Nat), Follows m r n → (∀ i, i < n → (r i).waited ≤ slow (r i).pc) →
    (r 1).pc = entry → ∀ t, (r 0).finish ≤ t → t + limit ≤ (r 0).finish + n →
    ∃ j k, j < k ∧ k ≤ n ∧ t < (r j).finish ∧ sensor (r j).pc = true ∧ pin (r k).pc = true ∧
      (r k).finish ≤ t + limit

end Ontime
