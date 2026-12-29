import Ontime.Rule

/-!
# The checker, and the proof that it is right

It gets the program and, for each instruction, a number: the most cycles that can still pass
until the goal. Where these numbers come from does not matter. The checker only compares each
one with those of the instructions that can come next. `on_time` proves that this is enough.
-/
namespace Ontime

/-- The number that is claimed for an address. -/
def claimed : List (Nat × Nat) → Nat → Option Nat
  | [], _ => none
  | (a, w) :: rest, pc => bif Nat.beq a pc then some w else claimed rest pc

/-- For how long the bus may keep the instruction `c` at `pc` waiting. -/
def late (slow : Nat → Nat) (pc c : Nat) : Nat := bif accesses c then slow pc else 0

/-- From the instruction at `pc`, is the goal really at most `w` cycles away? -/
def fits (m : Memory) (slow : Nat → Nat) (goal : Nat → Nat → Bool) (cert : List (Nat × Nat))
    (pc w : Nat) : Bool :=
  match m.fetch pc with
  | none => false
  | some c =>
    supported c && (goal pc c || (Nat.ble 1 w &&
      match ways pc c with
      | none => false
      | some l => l.all fun p =>
          match m.fetch p.2, claimed cert p.2 with
          | some c', some w' => Nat.ble (cost c p.1 c' p.2 + late slow pc c + w') w
          | _, _ => false))

/-- The whole check. The first instruction comes after a jump. -/
def check (m : Memory) (slow : Nat → Nat) (goal : Nat → Nat → Bool) (entry limit : Nat)
    (cert : List (Nat × Nat)) : Bool :=
  (match m.fetch entry, claimed cert entry with
    | some c, some w =>
      Nat.ble (1 + (bif wide c && entry % 4 == 2 then 2 else 1) + divides c + w) limit
    | _, _ => false)
  && cert.all fun p => fits m slow goal cert p.1 p.2

theorem claimed_mem {cert : List (Nat × Nat)} {pc w : Nat} (h : claimed cert pc = some w) :
    (pc, w) ∈ cert := by
  induction cert with
  | nil => simp [claimed] at h
  | cons p rest ih =>
    obtain ⟨a, v⟩ := p
    simp only [claimed] at h
    cases hb : Nat.beq a pc with
    | true =>
      have := Nat.eq_of_beq_eq_true hb
      simp [hb] at h
      simp [this, h]
    | false =>
      simp [hb] at h
      exact List.mem_cons_of_mem _ (ih h)

/-- A jump does not load anything. -/
theorem loads_of_jump {c : Nat} (h : (alwaysJumps c || mayJump c) = true) : loads c = 0 := by
  simp only [alwaysJumps, mayJump, jumpsByRegister, Bool.or_eq_true, Bool.and_eq_true,
    beq_iff_eq] at h
  unfold loads
  split
  · have h3 : (c % 128 == 0x03) = false := by
      apply beq_false_of_ne
      rcases h with (((h | h) | h) | h) | (h | h) <;> omega
    simp [h3]
  · rcases h with (((h | h) | h) | h) | (h | h) <;> omega
  · rfl
  · rename_i h3 h0 h1
    replace h3 : ¬ c % 4 = 3 := h3
    replace h1 : ¬ c % 4 = 1 := h1
    have h2 : (field c 13 3 == 2) = false := by
      apply beq_false_of_ne
      rcases h with (((h | h) | h) | h) | (h | h) <;> omega
    simp [h2]

/-- And asks the bus for nothing. -/
theorem accesses_of_jump {c : Nat} (h : alwaysJumps c = true) : accesses c = false := by
  simp only [alwaysJumps, jumpsByRegister, Bool.or_eq_true, Bool.and_eq_true, beq_iff_eq] at h
  unfold accesses
  split
  · simp only [Bool.or_eq_false_iff, beq_eq_false_iff_ne]; omega
  · rcases h with (h | h) | h <;> omega
  · rfl
  · rename_i h3 h0 h1
    replace h3 : ¬ c % 4 = 3 := h3
    replace h1 : ¬ c % 4 = 1 := h1
    simp only [Bool.or_eq_false_iff, beq_eq_false_iff_ne]; omega

/-- After a jump, the cost does not depend on which jump it was. -/
theorem cost_after_jump {d : Done} (h : d.isJump) (b pc : Nat) :
    cost d.code d.jumped b pc = 1 + (bif wide b && pc % 4 == 2 then 2 else 1) + divides b := by
  have hk : (alwaysJumps d.code || mayJump d.code) = true := by simp [h.2]
  simp only [cost, loads_of_jump hk, h.2]
  simp

theorem cost_pos (a : Nat) (j : Bool) (b pc : Nat) : 1 ≤ cost a j b pc := by
  simp only [cost]; omega

/-- What `fits` gives when the goal is not reached yet. -/
theorem fits_step {m : Memory} {slow : Nat → Nat} {goal : Nat → Nat → Bool}
    {cert : List (Nat × Nat)} {pc w c : Nat} (h : fits m slow goal cert pc w = true)
    (hc : m.fetch pc = some c) (hg : goal pc c = false) :
    1 ≤ w ∧ ∃ l, ways pc c = some l ∧ ∀ p, p ∈ l → ∃ c' w', m.fetch p.2 = some c' ∧
      claimed cert p.2 = some w' ∧ cost c p.1 c' p.2 + late slow pc c + w' ≤ w := by
  simp only [fits, hc, hg, Bool.false_or, Bool.and_eq_true] at h
  obtain ⟨_, hw, hl⟩ := h
  refine ⟨Nat.le_of_ble_eq_true hw, ?_⟩
  cases hways : ways pc c with
  | none => simp [hways] at hl
  | some l =>
    simp only [hways, List.all_eq_true] at hl
    refine ⟨l, rfl, fun p hp => ?_⟩
    have := hl p hp
    cases hf : m.fetch p.2 with
    | none => simp [hf] at this
    | some c' =>
      cases hv : claimed cert p.2 with
      | none => simp [hf, hv] at this
      | some w' =>
        simp only [hf, hv] at this
        exact ⟨c', w', rfl, rfl, Nat.le_of_ble_eq_true this⟩

theorem fits_supported {m : Memory} {slow : Nat → Nat} {goal : Nat → Nat → Bool}
    {cert : List (Nat × Nat)} {pc w c : Nat} (h : fits m slow goal cert pc w = true)
    (hc : m.fetch pc = some c) :
    supported c = true := by
  simp only [fits, hc, Bool.and_eq_true] at h
  exact h.1

/-- **The checker is right**: what it accepts is always on time. -/
theorem on_time {m : Memory} {slow : Nat → Nat} {goal : Nat → Nat → Bool} {entry limit : Nat}
    (cert : List (Nat × Nat)) (h : check m slow goal entry limit cert = true) :
    OnTime m slow entry goal limit := by
  intro r n hr hq he hn
  simp only [check, Bool.and_eq_true, List.all_eq_true] at h
  obtain ⟨hstart, hall⟩ := h
  -- An instruction waits no longer than it may, and only if it is a load or a store.
  have hwait : ∀ i, i < n → Covered r i → (r i).waited ≤ late slow (r i).pc (r i).code := by
    intro i hi hs
    have h1 := hq i hi
    have h2 := hr.waits i hi hs
    unfold late
    cases ha : accesses (r i).code with
    | true => simpa using h1
    | false => simp [h2 ha]
  -- Either the goal has been reached in time, or what is still allowed covers what is claimed.
  have key : ∀ i, 1 ≤ i → i ≤ n →
      (∃ k, 0 < k ∧ k ≤ i ∧ goal (r k).pc (r k).code = true ∧
        (r k).finish ≤ (r 0).finish + limit) ∨
      (∃ w, 1 ≤ w ∧ claimed cert (r i).pc = some w ∧ m.fetch (r i).pc = some (r i).code ∧
        goal (r i).pc (r i).code = false ∧ (r i).finish + w ≤ (r 0).finish + limit ∧
        Covered r i) := by
    intro i
    induction i with
    | zero => intro h1; omega
    | succ i ih =>
      intro _ hin
      -- In both cases: the next instruction is known, and within its claim.
      have next : ∀ c w, m.fetch (r (i + 1)).pc = some c → claimed cert (r (i + 1)).pc = some w →
          Covered r i →
          (r i).finish + cost (r i).code (r i).jumped c (r (i + 1)).pc + (r i).waited + w
            ≤ (r 0).finish + limit →
          (∃ k, 0 < k ∧ k ≤ i + 1 ∧ goal (r k).pc (r k).code = true ∧
            (r k).finish ≤ (r 0).finish + limit) ∨
          (∃ w, 1 ≤ w ∧ claimed cert (r (i + 1)).pc = some w ∧
            m.fetch (r (i + 1)).pc = some (r (i + 1)).code ∧
            goal (r (i + 1)).pc (r (i + 1)).code = false ∧
            (r (i + 1)).finish + w ≤ (r 0).finish + limit ∧
            Covered r (i + 1)) := by
        intro c w hc hw hs hb
        have hcode := hr.code i (by omega) hs c hc
        have hfit := hall _ (claimed_mem hw)
        have hsup : Covered r (i + 1) := by
          intro j hji
          by_cases hj' : j < i
          · exact hs j hj'
          · have : j = i := by omega
            subst this
            rw [hcode]
            exact fits_supported hfit hc
        have hrule := hr.rule i (by omega) hsup
        rw [hcode] at hrule
        cases hg : goal (r (i + 1)).pc (r (i + 1)).code with
        | true => exact Or.inl ⟨i + 1, by omega, by omega, hg, by omega⟩
        | false =>
          rw [hcode] at hg
          have hw1 := (fits_step hfit hc hg).1
          exact Or.inr ⟨w, hw1, hw, by rw [hcode]; exact hc, rfl, by omega, hsup⟩
      cases i with
      | zero =>
        -- the first instruction, after the jump
        rw [he] at next
        cases hc : m.fetch entry with
        | none => simp [hc] at hstart
        | some c =>
          cases hw : claimed cert entry with
          | none => simp [hc, hw] at hstart
          | some w =>
            simp only [hc, hw] at hstart
            have hb := Nat.le_of_ble_eq_true hstart
            have hw0 := hr.waits 0 (by omega) (by intro j hj'; omega) (accesses_of_jump hr.begins.2)
            have := next c w hc hw (by intro j hj'; omega) (by
              rw [cost_after_jump hr.begins, hw0]; omega)
            simpa [he] using this
      | succ i =>
        rcases ih (by omega) (by omega) with ⟨k, h0, h1, h2, h3⟩ | ⟨w, _, hw, hc, hg, hb, hs⟩
        · exact Or.inl ⟨k, h0, by omega, h2, h3⟩
        · have hfit := hall _ (claimed_mem hw)
          obtain ⟨_, l, hl, hp⟩ := fits_step hfit hc hg
          have hway := hr.way (i + 1) (by omega) (by omega) hs l hl
          obtain ⟨c', w', hc', hw', hle⟩ := hp _ hway
          have hlate := hwait (i + 1) (by omega) hs
          exact next c' w' hc' hw' hs (by simp only at hle; omega)
  -- Every instruction takes a cycle, so after `limit` of them nothing is left.
  have grows : ∀ i, i ≤ n → (r 0).finish + i ≤ (r i).finish := by
    intro i
    induction i with
    | zero => intro _; omega
    | succ i ih =>
      intro hi
      have := ih (by omega)
      have := hr.later i (by omega)
      omega
  have hpos : 1 ≤ limit := by
    cases hc : m.fetch entry with
    | none => simp [hc] at hstart
    | some c =>
      cases hw : claimed cert entry with
      | none => simp [hc, hw] at hstart
      | some w =>
        simp only [hc, hw] at hstart
        have := Nat.le_of_ble_eq_true hstart
        omega
  rcases key limit hpos hn with h | ⟨w, h1, _, _, _, hb, _⟩
  · exact h
  · have := grows limit hn
    omega

end Ontime
