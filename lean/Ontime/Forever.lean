import Ontime.Check

/-!
# The checker for programs that never end

Here every instruction in the list has to keep its promise, the goal too: after it, the next goal is
again at most `again` cycles away. So the list must be closed: nothing in it leads out of it.
-/
namespace Ontime

/-- How long it may take from the instruction `c` at `pc` to the next goal. -/
def allowed (goal : Nat → Nat → Bool) (again pc c w : Nat) : Nat := bif goal pc c then again else w

/-- From the instruction at `pc`, is the next goal really at most that far away? -/
def keeps (m : Memory) (slow : Nat → Nat) (goal : Nat → Nat → Bool) (again : Nat)
    (cert : List (Nat × Nat)) (pc w : Nat) : Bool :=
  match m.fetch pc with
  | none => false
  | some c =>
    supported c &&
      match ways pc c with
      | none => false
      | some l => l.all fun p =>
          match m.fetch p.2, claimed cert p.2 with
          | some c', some w' =>
            Nat.ble (cost c p.1 c' p.2 + late slow pc c + bif goal p.2 c' then 0 else w')
              (allowed goal again pc c w)
          | _, _ => false

/-- The whole check for `Forever`. -/
def checkForever (m : Memory) (slow : Nat → Nat) (goal : Nat → Nat → Bool) (entry limit : Nat)
    (cert : List (Nat × Nat)) : Bool :=
  (match m.fetch entry, claimed cert entry with
    | some c, some w =>
      Nat.ble (1 + (bif wide c && entry % 4 == 2 then 2 else 1) + divides c + w) limit
    | _, _ => false)
  && cert.all fun p => keeps m slow goal limit cert p.1 p.2 && Nat.ble p.2 limit

/-- And for `Whenever`. -/
def checkWhenever (m : Memory) (slow : Nat → Nat) (goal : Nat → Nat → Bool)
    (entry : Nat) (here : Nat → Bool) (again limit : Nat) (cert : List (Nat × Nat)) : Bool :=
  (match m.fetch entry, claimed cert entry with
    | some _, some _ => true
    | _, _ => false)
  && cert.all fun p => keeps m slow goal again cert p.1 p.2 &&
    (!here p.1 || match m.fetch p.1 with
      | some c => Nat.ble (allowed goal again p.1 c p.2) limit
      | none => false)

theorem keeps_supported {m : Memory} {slow : Nat → Nat} {goal : Nat → Nat → Bool} {again : Nat}
    {cert : List (Nat × Nat)} {pc w c : Nat} (h : keeps m slow goal again cert pc w = true)
    (hc : m.fetch pc = some c) : supported c = true := by
  simp only [keeps, hc, Bool.and_eq_true] at h
  exact h.1

theorem keeps_step {m : Memory} {slow : Nat → Nat} {goal : Nat → Nat → Bool} {again : Nat}
    {cert : List (Nat × Nat)} {pc w c : Nat} (h : keeps m slow goal again cert pc w = true)
    (hc : m.fetch pc = some c) :
    ∃ l, ways pc c = some l ∧ ∀ p, p ∈ l → ∃ c' w', m.fetch p.2 = some c' ∧
      claimed cert p.2 = some w' ∧
      cost c p.1 c' p.2 + late slow pc c + (bif goal p.2 c' then 0 else w')
        ≤ allowed goal again pc c w := by
  simp only [keeps, hc, Bool.and_eq_true] at h
  obtain ⟨_, hl⟩ := h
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

/-- Every instruction leads somewhere, and that takes at least a cycle. -/
theorem keeps_pos {m : Memory} {slow : Nat → Nat} {goal : Nat → Nat → Bool} {again : Nat}
    {cert : List (Nat × Nat)} {pc w c : Nat} (h : keeps m slow goal again cert pc w = true)
    (hc : m.fetch pc = some c) : 1 ≤ allowed goal again pc c w := by
  obtain ⟨l, hl, hnext⟩ := keeps_step h hc
  have hne : ∃ p, p ∈ l := by
    simp only [ways] at hl
    revert hl
    cases jumpsByRegister c <;> cases alwaysJumps c <;> cases mayJump c <;> simp <;>
      rintro rfl <;> simp
  obtain ⟨p, hp⟩ := hne
  obtain ⟨c', w', _, _, hle⟩ := hnext p hp
  have := cost_pos c p.1 c' p.2
  omega

section
variable {m : Memory} {slow : Nat → Nat} {goal : Nat → Nat → Bool} {again : Nat}
  {cert : List (Nat × Nat)} (hall : ∀ p, p ∈ cert → keeps m slow goal again cert p.1 p.2 = true)
  {r : Nat → Done} {n : Nat} (hr : Follows m r n)
  (hq : ∀ i, i < n → (r i).waited ≤ slow (r i).pc)

/-- What is known about the `i`-th instruction, however long the program has been running. -/
structure Known (m : Memory) (cert : List (Nat × Nat)) (r : Nat → Done) (i w : Nat) : Prop where
  claims  : claimed cert (r i).pc = some w
  there   : m.fetch (r i).pc = some (r i).code
  covered : Covered r i

include hall hr in
theorem known_next {i c w : Nat} (hi : i < n) (hs : Covered r i)
    (hc : m.fetch (r (i + 1)).pc = some c) (hw : claimed cert (r (i + 1)).pc = some w) :
    (r (i + 1)).code = c ∧ Known m cert r (i + 1) w := by
  have hcode := hr.code i hi hs c hc
  refine ⟨hcode, hw, by rw [hcode]; exact hc, ?_⟩
  intro j hji
  by_cases hj' : j < i
  · exact hs j hj'
  · have : j = i := by omega
    subst this
    rw [hcode]
    exact keeps_supported (hall _ (claimed_mem hw)) hc

include hall hr hq in
/-- One step: the next instruction is known, and comes within what is claimed. -/
theorem step {i w : Nat} (h0 : 0 < i) (hi : i < n) (h : Known m cert r i w) :
    ∃ w', Known m cert r (i + 1) w' ∧
      (r (i + 1)).finish + (bif goal (r (i + 1)).pc (r (i + 1)).code then 0 else w')
        ≤ (r i).finish + allowed goal again (r i).pc (r i).code w ∧
      1 + (bif goal (r (i + 1)).pc (r (i + 1)).code then 0 else w')
        ≤ allowed goal again (r i).pc (r i).code w := by
  obtain ⟨l, hl, hnext⟩ := keeps_step (hall _ (claimed_mem h.claims)) h.there
  obtain ⟨c', w', hc', hw', hle⟩ := hnext _ (hr.way i h0 hi h.covered l hl)
  obtain ⟨hcode, hk⟩ := known_next hall hr hi h.covered hc' hw'
  have hrule := hr.rule i hi hk.covered
  have hpos := cost_pos (r i).code (r i).jumped c' (r (i + 1)).pc
  have hwait : (r i).waited ≤ late slow (r i).pc (r i).code := by
    have h1 := hq i hi
    have h2 := hr.waits i hi h.covered
    unfold late
    cases ha : accesses (r i).code with
    | true => simpa using h1
    | false => simp [h2 ha]
  simp only at hle
  rw [hcode] at hrule ⊢
  exact ⟨w', hk, by omega, by omega⟩

include hall hr hq in
/-- From any instruction, the next goal is within what is claimed there. -/
theorem reaches : ∀ (d i w : Nat), 0 < i → Known m cert r i w →
    allowed goal again (r i).pc (r i).code w ≤ d →
    i + allowed goal again (r i).pc (r i).code w ≤ n →
    ∃ k, i < k ∧ k ≤ i + allowed goal again (r i).pc (r i).code w ∧
      goal (r k).pc (r k).code = true ∧
      (r k).finish ≤ (r i).finish + allowed goal again (r i).pc (r i).code w := by
  intro d
  induction d with
  | zero =>
    intro i w h0 h hd hn
    by_cases hi : i < n
    · obtain ⟨_, _, _, h2⟩ := step hall hr hq h0 hi h
      omega
    · have := keeps_pos (hall _ (claimed_mem h.claims)) h.there
      simp only at this
      omega
  | succ d ih =>
    intro i w h0 h hd hn
    by_cases hi : i < n
    · obtain ⟨w', hk, h1, h2⟩ := step hall hr hq h0 hi h
      cases hg : goal (r (i + 1)).pc (r (i + 1)).code with
      | true =>
        rw [hg] at h1 h2
        simp only [Bool.cond_true] at h1 h2
        exact ⟨i + 1, by omega, by omega, hg, by omega⟩
      | false =>
        have ha : allowed goal again (r (i + 1)).pc (r (i + 1)).code w' = w' := by simp [allowed, hg]
        rw [hg] at h1 h2
        simp only [Bool.cond_false] at h1 h2
        obtain ⟨k, k1, k2, k3, k4⟩ := ih (i + 1) w' (by omega) hk (by rw [ha]; omega) (by rw [ha]; omega)
        rw [ha] at k2 k4
        exact ⟨k, by omega, by omega, k3, by omega⟩
    ·
      have := keeps_pos (hall _ (claimed_mem h.claims)) h.there
      simp only at this
      omega

include hall hr in
theorem always_known (hentry : ∃ c w, m.fetch (r 1).pc = some c ∧ claimed cert (r 1).pc = some w) :
    ∀ i, 0 < i → i ≤ n → ∃ w, Known m cert r i w := by
  intro i
  induction i with
  | zero => intro h; omega
  | succ i ih =>
    intro _ hin
    by_cases h0 : i = 0
    · subst h0
      obtain ⟨c, w, hc, hw⟩ := hentry
      exact ⟨w, (known_next hall hr (by omega) (fun j hj => by omega) hc hw).2⟩
    · obtain ⟨w, h⟩ := ih (by omega) (by omega)
      obtain ⟨l, hl, hnext⟩ := keeps_step (hall _ (claimed_mem h.claims)) h.there
      obtain ⟨c', w', hc', hw', _⟩ := hnext _ (hr.way i (by omega) (by omega) h.covered l hl)
      exact ⟨w', (known_next hall hr (by omega) h.covered hc' hw').2⟩
end

/-- **The checker is right**: what it accepts keeps reaching the goal, forever. -/
theorem forever {m : Memory} {slow : Nat → Nat} {goal : Nat → Nat → Bool} {entry limit : Nat}
    (cert : List (Nat × Nat)) (h : checkForever m slow goal entry limit cert = true) :
    Forever m slow entry goal limit := by
  intro r n hr hq he i hn
  simp only [checkForever, Bool.and_eq_true, List.all_eq_true] at h
  obtain ⟨hstart, hboth⟩ := h
  have hall := fun p hp => (hboth p hp).1
  have hmost := fun p hp => Nat.le_of_ble_eq_true (hboth p hp).2
  cases hc : m.fetch entry with
  | none => simp [hc] at hstart
  | some c =>
    cases hw : claimed cert entry with
    | none => simp [hc, hw] at hstart
    | some w =>
      simp only [hc, hw] at hstart
      have hstart := Nat.le_of_ble_eq_true hstart
      by_cases h0 : i = 0
      · -- From the jump that led to `entry`.
        subst h0
        have hk : (r 1).code = c ∧ Known m cert r 1 w := known_next hall hr (i := 0) (by omega)
          (fun j hj => by omega) (by rw [he]; exact hc) (by rw [he]; exact hw)
        have hrule := hr.rule 0 (by omega) hk.2.covered
        have hwait := hr.waits 0 (by omega) (fun j hj => by omega) (accesses_of_jump hr.begins.2)
        simp only [Nat.zero_add] at hrule
        rw [hk.1, cost_after_jump hr.begins, he, hwait] at hrule
        cases hg : goal (r 1).pc (r 1).code with
        | true => exact ⟨1, by omega, by omega, hg, by omega⟩
        | false =>
          have ha : allowed goal limit (r 1).pc (r 1).code w = w := by
            simp [allowed, hg]
          obtain ⟨k, k1, k2, k3, k4⟩ := reaches hall hr hq w 1 w (by omega) hk.2
            (by rw [ha]; omega) (by rw [ha]; omega)
          rw [ha] at k2 k4
          exact ⟨k, by omega, by omega, k3, by omega⟩
      · obtain ⟨w', hk⟩ := always_known hall hr
          ⟨c, w, by rw [he]; exact hc, by rw [he]; exact hw⟩ i (by omega) (by omega)
        have hle : allowed goal limit (r i).pc (r i).code w' ≤ limit := by
          have := hmost _ (claimed_mem hk.claims)
          unfold allowed
          cases goal (r i).pc (r i).code <;> simp <;> omega
        obtain ⟨k, k1, k2, k3, k4⟩ := reaches hall hr hq _ i w' (by omega) hk (Nat.le_refl _) (by omega)
        exact ⟨k, k1, by omega, k3, by omega⟩

/-- The same from one place to another. -/
theorem whenever {m : Memory} {slow : Nat → Nat} {goal : Nat → Nat → Bool}
    {entry : Nat} {here : Nat → Bool} {limit : Nat} (again : Nat) (cert : List (Nat × Nat))
    (h : checkWhenever m slow goal entry here again limit cert = true) :
    Whenever m slow entry here goal limit := by
  intro r n hr hq he i h0 hhere hn
  simp only [checkWhenever, Bool.and_eq_true, List.all_eq_true] at h
  obtain ⟨hstart, hboth⟩ := h
  have hall := fun p hp => (hboth p hp).1
  have hentry : ∃ c w, m.fetch (r 1).pc = some c ∧ claimed cert (r 1).pc = some w := by
    rw [he]
    cases hc : m.fetch entry <;> cases hw : claimed cert entry <;> simp [hc, hw] at hstart ⊢
  obtain ⟨w, hk⟩ := always_known hall hr hentry i h0 (by omega)
  have hle : allowed goal again (r i).pc (r i).code w ≤ limit := by
    have h1 := (hboth _ (claimed_mem hk.claims)).2
    simp only [hhere, hk.there, Bool.not_true, Bool.false_or] at h1
    exact Nat.le_of_ble_eq_true h1
  obtain ⟨k, k1, k2, k3, k4⟩ := reaches hall hr hq _ i w h0 hk (Nat.le_refl _) (by omega)
  exact ⟨k, k1, by omega, k3, by omega⟩

/-- Any moment after the start falls between two instructions. -/
theorem last_before {r : Nat → Done} {n t : Nat} (h0 : (r 0).finish ≤ t) :
    ∃ i, i ≤ n ∧ (r i).finish ≤ t ∧ (i < n → t < (r (i + 1)).finish) := by
  induction n with
  | zero => exact ⟨0, by omega, h0, by omega⟩
  | succ n ih =>
    obtain ⟨i, h1, h2, h3⟩ := ih
    by_cases h : i = n
    · subst h
      by_cases h' : (r (i + 1)).finish ≤ t
      · exact ⟨i + 1, by omega, h', by omega⟩
      · exact ⟨i, by omega, h2, fun _ => by omega⟩
    · exact ⟨i, by omega, h2, fun _ => h3 (by omega)⟩

theorem finish_grows {m : Memory} {r : Nat → Done} {n : Nat} (hr : Follows m r n) :
    ∀ j i, i ≤ j → j ≤ n → (r i).finish + (j - i) ≤ (r j).finish := by
  intro j
  induction j with
  | zero => intro i h1 _; have : i = 0 := by omega
            subst this; omega
  | succ j ih =>
    intro i h1 h2
    by_cases h : i = j + 1
    · subst h; omega
    · have := ih i (by omega) (by omega)
      have := hr.later j (by omega)
      omega

/-- **It always reacts in time**, if it reads the sensor at least every `most` cycles, and the pin
follows each reading within `then_`. -/
theorem reacts {m : Memory} {slow : Nat → Nat} {entry : Nat} {sensor pin : Nat → Bool}
    {limit : Nat} (most then_ : Nat)
    (h1 : Forever m slow entry (fun pc _ => sensor pc) most)
    (h2 : Whenever m slow entry sensor (fun pc _ => pin pc) then_)
    (hl : most + then_ ≤ limit) :
    Reacts m slow entry sensor pin limit := by
  intro r n hr hq he t h0 hn
  obtain ⟨i, hi, hbefore, hafter⟩ := last_before (n := n) h0
  -- What is left of the run is long enough: every instruction takes a cycle, and `i` came before `t`.
  have hg := finish_grows hr i 0 (by omega) hi
  obtain ⟨j, j1, j2, j3, j4⟩ := h1 r n hr hq he i (by omega)
  obtain ⟨k, k1, k2, k3, k4⟩ := h2 r n hr hq he j (by omega) j3 (by omega)
  have hj := finish_grows hr j (i + 1) (by omega) (by omega)
  have := hafter (by omega)
  exact ⟨j, k, k1, by omega, by omega, j3, k3, by omega⟩

end Ontime
