/-!
# What the timing rule needs to know about an instruction, from its bits alone

`formal/cost.vh` says the same in Verilog, and there it is part of what is proved about the
chip's circuit. `check/table.sh` compares the two for every instruction there is.
-/
namespace Ontime

/-- `n` bits of `c`, from bit `lo` upwards. -/
def field (c lo n : Nat) : Nat := c / 2 ^ lo % 2 ^ n

/-- Is it a 32-bit instruction? The others have 16 bits. -/
def wide (c : Nat) : Bool := c % 4 == 3

def size (c : Nat) : Nat := bif wide c then 4 else 2

/-- The instructions that the rule covers: RV32I, M, C, Zba, Zbb, Zbkb, Zbs, Zcb, and of this chip's
own `h3.bextm` and `h3.bextmi`. Not covered: CSR access, atomics, fences, `ecall`, `ebreak`, `mret`,
`wfi`, Zcmp and the chip's other extras. -/
def supported (c : Nat) : Bool :=
  let f3 := field c 13 3
  match c % 4 with
  | 3 =>
    let f3 := field c 12 3
    match c % 128 with
    | 0x37 | 0x17 | 0x6f | 0x13 => true                      -- lui auipc jal, addi and the like
    | 0x67 => f3 == 0                                        -- jalr
    | 0x63 => f3 != 2 && f3 != 3                             -- beq bne blt bge bltu bgeu
    | 0x03 => f3 != 3 && f3 != 6 && f3 != 7                  -- lb lh lw lbu lhu
    | 0x23 => f3 == 0 || f3 == 1 || f3 == 2                  -- sb sh sw
    | 0x33 => !(f3 == 2 && field c 7 5 == 0 && field c 15 5 == 0)
                              -- add and the like, mul, div; `slt x0,x0,_` puts this chip to sleep
    | 0x0b => f3 == 0 || f3 == 4                             -- h3.bextm h3.bextmi
    | _ => false
  | 0 =>
    match f3 with
    | 0 => field c 5 8 != 0                                  -- c.addi4spn
    | 2 | 6 => true                                          -- c.lw c.sw
    | 4 =>
      match field c 10 3 with
      | 0 | 1 | 2 => true                                    -- c.lbu, c.lhu c.lh, c.sb
      | 3 => field c 6 1 == 0                                -- c.sh
      | _ => false
    | _ => false
  | 1 =>
    match f3 with
    | 3 => field c 12 1 != 0 || field c 2 5 != 0             -- c.lui c.addi16sp
    | 4 =>
      match field c 10 3 with
      | 0 | 1 | 2 | 3 | 6 => true                            -- c.srli c.srai c.andi c.sub c.xor c.or c.and
      | 7 =>
        match field c 5 2 with
        | 2 => true                                          -- c.mul
        | 3 => field c 2 3 != 4 && field c 2 3 != 6 && field c 2 3 != 7
                                                             -- c.zext.b c.sext.b c.zext.h c.sext.h c.not
        | _ => false
      | _ => false
    | _ => true                                              -- c.addi c.jal c.li c.j c.beqz c.bnez
  | _ =>
    match f3 with
    | 0 => field c 12 1 == 0                                 -- c.slli
    | 2 => field c 7 5 != 0                                  -- c.lwsp
    | 4 => field c 7 5 != 0 || (field c 12 1 == 0 && field c 2 5 != 0)   -- c.jr c.mv c.jalr c.add
    | 6 => true                                              -- c.swsp
    | _ => false

/-- The register that a load fills; 0 for everything else. -/
def loads (c : Nat) : Nat :=
  match c % 4 with
  | 3 => bif c % 128 == 0x03 then field c 7 5 else 0
  | 0 => bif field c 13 3 == 2 || field c 11 5 == 16 then 8 + field c 2 3 else 0
  | 1 => 0
  | _ => bif field c 13 3 == 2 then field c 7 5 else 0

/-- Is it a load or a store? Only these ask the bus for something. -/
def accesses (c : Nat) : Bool :=
  match c % 4 with
  | 3 => c % 128 == 0x03 || c % 128 == 0x23
  | 0 => field c 13 3 != 0
  | 1 => false
  | _ => field c 13 3 == 2 || field c 13 3 == 6

/-- The registers that must be ready when it starts; 0 if there is none. The data of a store is
not among them: it is needed one cycle later. -/
def needs1 (c : Nat) : Nat :=
  let f3 := field c 13 3
  match c % 4 with
  | 3 =>
    match c % 128 with
    | 0x17 | 0x37 | 0x6f => 0                                -- auipc lui jal
    | _ => field c 15 5
  | 0 => bif f3 == 0 then 2 else 8 + field c 7 3
  | 1 =>
    match f3 with
    | 0 => field c 7 5
    | 3 => bif field c 7 5 == 2 then 2 else 0
    | 4 | 6 | 7 => 8 + field c 7 3
    | _ => 0                                                 -- c.li c.j c.jal
  | _ =>
    match f3 with
    | 0 => field c 7 5
    | 4 => bif field c 12 1 == 0 && field c 2 5 != 0 then 0 else field c 7 5    -- c.mv; c.jr c.jalr c.add
    | _ => 2                                                 -- c.lwsp c.swsp

def needs2 (c : Nat) : Nat :=
  match c % 4 with
  | 3 => bif c % 128 == 0x63 || c % 128 == 0x33 || (c % 128 == 0x0b && field c 12 3 == 0) then field c 20 5 else 0
  | 0 => 0
  | 1 =>
    bif field c 10 6 == 0b100011 || (field c 10 6 == 0b100111 && field c 5 2 == 2)
    then 8 + field c 2 3 else 0
  | _ => bif field c 13 3 == 4 then field c 2 5 else 0

/-- The additional cycles of a division: 18 for `divu` and `remu`, 19 for `div` and `rem`. -/
def divides (c : Nat) : Nat :=
  bif c % 128 == 0x33 && field c 25 7 == 1 && field c 14 1 == 1
  then (bif field c 12 1 == 1 then 18 else 19) else 0

/-- Jumps to wherever a register says: `jalr c.jr c.jalr`. -/
def jumpsByRegister (c : Nat) : Bool :=
  c % 128 == 0x67 || (c % 4 == 2 && field c 13 3 == 4 && field c 2 5 == 0)

/-- Always jumps: those, and `jal c.j c.jal`. -/
def alwaysJumps (c : Nat) : Bool :=
  jumpsByRegister c || c % 128 == 0x6f || (c % 4 == 1 && (field c 13 3 == 1 || field c 13 3 == 5))

/-- Jumps on a condition: `beq` and the like, `c.beqz c.bnez`. -/
def mayJump (c : Nat) : Bool :=
  c % 128 == 0x63 || (c % 4 == 1 && field c 14 2 == 3)

/-- And if it does, it goes back. -/
def backward (c : Nat) : Bool := bif wide c then field c 31 1 == 1 else field c 12 1 == 1

/-- How far a jump goes, modulo 2^32; for those that do not ask a register. -/
def distance (c : Nat) : Nat :=
  bif c % 128 == 0x6f then                                   -- jal
    field c 21 10 * 2 + field c 20 1 * 2 ^ 11 + field c 12 8 * 2 ^ 12 + field c 31 1 * (2 ^ 32 - 2 ^ 20)
  else bif c % 128 == 0x63 then                              -- beq and the like
    field c 8 4 * 2 + field c 25 6 * 2 ^ 5 + field c 7 1 * 2 ^ 11 + field c 31 1 * (2 ^ 32 - 2 ^ 12)
  else bif field c 14 2 == 3 then                            -- c.beqz c.bnez
    field c 3 2 * 2 + field c 10 2 * 2 ^ 3 + field c 2 1 * 2 ^ 5 + field c 5 2 * 2 ^ 6
      + field c 12 1 * (2 ^ 32 - 2 ^ 8)
  else                                                       -- c.j c.jal
    field c 3 3 * 2 + field c 11 1 * 2 ^ 4 + field c 2 1 * 2 ^ 5 + field c 7 1 * 2 ^ 6
      + field c 6 1 * 2 ^ 7 + field c 9 2 * 2 ^ 8 + field c 8 1 * 2 ^ 10
      + field c 12 1 * (2 ^ 32 - 2 ^ 11)

/-- Goes back to the caller: `ret`, in its short or its long form. -/
def isReturn (c : Nat) : Bool := c == 0x8082 || c == 0x00008067

end Ontime
