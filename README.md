# Always on time

How long can this function take, at most? Give this tool a C function, and it answers with a number of clock cycles on the Raspberry Pi Pico 2's RISC-V processor, and with a proof that the function never takes longer, whatever its input is.

    $ sh find.sh functions/small.c 'crc16: buffer(a0, a1); a1 <= 200'
    crc16          at most 9 + 78 * a1 cycles
                   100 simulated calls: the slowest took 14408 cycles, 15609 were allowed
    AnTT accepts the proof: build/mine/src/Mine.antt

(`a0` and `a1` are the function's arguments: where the bytes are, and how many.)

It works for programs that never stop, too. Here is a motor controller, proved to cut the power within 439 clock cycles. **[Try it in your browser](https://egehazar.github.io/always-on-time/)**: its machine code runs on that page, and you can jam the motor whenever you like.

<a href="https://egehazar.github.io/always-on-time/"><img src="page/preview.png" width="720" alt="A big red button, 'Jam it', above a timing diagram: the motor is jammed, the current goes above 9 A, and the motor is off long before the 439 cycles that are allowed."></a>

The proof goes all the way down to the chip. How long an instruction takes doesn't come from a table in a manual, it is proved from the processor's published circuit. The rest is about the finished machine code, byte by byte, and is checked by AnTT, the proof language of Anthropic's [Rattle](https://github.com/anthropics/rattle). The program that finds the limit and writes the proof doesn't have to be trusted: if it's wrong, AnTT refuses.

## What it has answered so far

48 functions, most of them other people's. [The whole table](functions/table.md); some of it:

| function | at most, in clock cycles | slowest simulated call |
|---|---|---|
| one step of a motor's current control, with floats (Arm's CMSIS-DSP) | 4,104 | 3,579 |
| AES-128, one block (tiny-AES-c) | 5,239 | 4,853 |
| SHA-1, one block (TACLeBench) | 2,752 | 2,604 |
| the checksum of a network packet, up to 1,500 bytes (lwIP) | 3,791 | 3,033 |
| the checksum of n bytes for a file system (littlefs) | 6 + 17 · n | 8,200 of 8,710 |
| a filter with 16 coefficients over 32 samples, with floats (CMSIS-DSP) | 56,503 | 48,668 |
| adding two floats (Raspberry Pi's kit; the processor has no instructions for that) | 54 | 48 |
| a state machine with four states | 22 | 21 |

At the chip's usual 150 MHz, 4,104 cycles are 27 millionths of a second.

The tool finds out by itself how often each loop goes round, and what is always true in it. Sixteen of the functions are whole programs from [TACLeBench](https://github.com/tacle/tacle-bench), a collection made for comparing tools like this one. Their authors wrote into the source how often each loop can go round, because many tools have to be told. This one doesn't read that, it only sees the machine code. The collection has 29 small programs; for the other 13 it answers NO ANSWER.

To see that AnTT really refuses, [`functions/check.sh`](functions/check.sh) also gives it 31 wrong proofs: limits that are one cycle too low, and a program in which one instruction takes longer. It refuses all of them.

## Ask it about your own function

    sh find.sh <file.c> '<function>: <what is given>' ...

What is given when the function is called stands after the colon:

| | |
|---|---|
| `buffer(a0, 20)` | the first argument is the address of 20 bytes in the chip's memory for data |
| `buffer(a0, a1, 4)` | ... of as many things as the second argument says, with 4 bytes each |
| `a1 <= 200` | (or `<`, `>=`, `>`, `==`) |
| `head < 16` | the same about a variable of the program |
| `a0 == &motor; motor[2] <= 100` | the first argument points to this variable, and the third word in it is at most 100 |

If the time depends on one of these, so does the limit: `10 + 5 * length`, for example. Finished programs (`.elf`) work as well; [`find.sh`](find.sh) says what they need.

## A motor controller that never stops

A time limit alone doesn't say that a program does the right thing. For one whole program that is proved too. [`programs/guard.c`](programs/guard.c) runs forever: in each round it reads the motor's current, decides whether the power has to be cut, switches the motor's pin, and sends one byte of its status message. (The decision follows the monitor in [Embedder's Rattle demo](https://github.com/embedder-dev/rattled), rewritten in C.) [The page](https://egehazar.github.io/always-on-time/) runs its machine code, as the compiler wrote it.

Proved, from its first instruction on, whatever is in the chip's registers and memory when it starts:

1. **Off in time.** Say that from some moment on, every sample of the current is too high, or that from then on the sensor reports an error whenever it's asked, until the motor is off. Then the program switches it off within 439 clock cycles, less than three millionths of a second. A limit of 438 is refused.
2. **It stays off.** Before it switches the motor on again, it has read a sample that is fine, the sensor reporting no error, and the reset button pressed, all of them after it switched the motor off.
3. **Every setting has its reason.** Whenever it sets the pin, it has read a new sample, after that the sensor's status, and the buttons. It writes "on" only if the current is fine, the sensor reports no error, and the motor was already on or the reset button is pressed.
4. **It touches nothing else.** It only ever writes to the chip's memory for data, the pins, the sensor's control register and the serial port. So it never changes its own code either.

All of this holds for every input, for as long as the program runs. And it isn't empty talk about runs that can't happen: whatever is in the registers and in memory at the start, and whatever the sensor and the buttons answer, such a run exists and never ends. That is proved too.

[`antt/src/Claim.antt`](antt/src/Claim.antt) says all five exactly, on one page, with no proofs in between.

Most of the 439 cycles are for waiting. The current sensor has a clock of its own, slower than the processor's, so each time the program asks it, the processor has to wait for the answer. The serial port takes a few cycles too. For how long is a number that you put in, for each device:

| a device makes it wait, each time | proved limit | slowest reaction seen in more than 5,000 simulated overcurrents |
|---|---|---|
| never | 103 cycles | 86 |
| up to 3 cycles, the sensor up to 26 | 239 | 141 |
| up to 8 cycles, the sensor up to 64 | **439** | 261 |

The chip's manual says that a device takes at least 3 or 4 cycles, and the sensor longer. The only upper limit it names is 65,535 cycles, when the chip gives up. How the chip gets from one clock to the other isn't published either. But its processor's designer has published such a crossing, and at these speeds that one takes 20 to 23 cycles ([`check/crossing/`](check/crossing)). So the second row is about what I expect from the real chip, and the third, which all the proofs use, leaves twice as much. Only a board can tell.

### Small mistakes that get caught

Five versions of the controller, each with one instruction changed (for `order`, two swapped, in both of the program's loops). All five keep the time limit, and that is proved for each. But none of them gets through.

| | the mistake |
|---|---|
| late | it trips one count later, at 1,502 instead of 1,501 |
| deaf | one of its two loops ignores the sensor's error |
| button | one of its two loops takes another button for the reset button |
| order | it reads the sensor's status before the sample, so an error can slip through in between |
| forgets | it notes "running" when it has switched off, so it would start again by itself |

## A change that tests don't catch

[`programs/monitor.c`](programs/monitor.c) calls only the deciding step, 20,000 times with random input. Say it may take at most 80 clock cycles.

| program | slowest call seen | answer |
|---|---|---|
| as it is | 64 cycles in 20,000 random calls | **accepted**: never more than 66 |
| with one harmless-looking change: refresh the threshold with every 256th report | 69 cycles in 5,000 random calls, so the test passes | **refused**: it can take 95, and here is how |

The refusal is right. In a run twelve times as long, the changed program took 93 cycles, 7 times in 60,000 calls.

Built for small size instead of speed, the limits are 75 (74 seen) and 102 (98 seen). Without any optimization: 207 (206 seen).

## Why believe it

1. **How long does each instruction take?** The designer of this processor has published its circuit ([Hazard3](https://github.com/Wren6991/Hazard3)), and the chip's manual names the exact version and settings. [`formal/`](formal) proves from that circuit, for every program and for all time, how many cycles can pass between one instruction and the next. It also proves that the processor carries out what is in memory, in the order that the program says.
2. **How long does a program take?** [`find/`](find) looks for what is always true at the head of each loop, how many rounds are left there, and how many cycles. It writes that into a file for AnTT, with a short proof for each statement about numbers. AnTT then goes along every way through the program's bytes once more, by definitions of its own, and accepts only if everything fits. That these definitions are right about every possible run of the chip is proved in [`antt/`](antt).
3. **What does each instruction compute?** That is taken from the RISC-V manual ([`antt/src/Meaning.antt`](antt/src/Meaning.antt)), and compared with the simulated circuit: [`check/meaning/`](check/meaning) runs those very definitions next to it and demands the same addresses, the same numbers and the same jumps, in almost 3 million instructions. The comparison itself is tested too, with 1,153 slightly wrong versions of the definitions: it notices 1,076, and the other 77 turn out to say the same of every instruction.
4. **Does the controller do the right thing?** The same way through all its paths, now with rules for what it may read and write, and when. Six short statements about numbers are left over, each with a proof.

The rule from step 1: from a jump on, every instruction finishes at most this many cycles after the one before it.

| cycles | when |
|---|---|
| 1 | always |
| + 1 | it uses the register that the instruction before it just loaded |
| + 1 | the instruction before it jumped, or is a branch that goes back |
| + 1 more | and it is itself a 32-bit instruction that starts in the middle of a word |
| + 18 or 19 | it is a division (`divu`, `remu`: 18; `div`, `rem`: 19) |
| + the waiting | the instruction before it is a load or a store, and a device keeps it waiting |

On 13 million instructions run on the simulated circuit, the rule was never too low. It was too high for fewer than 1 in 50, by about one cycle.

The manual's own table gives one cycle less for a division than the published circuit takes. Only a real board can say which is right.

AnTT has two checkers. Both accept all the theorems, and the second one reports that they rest on no axioms. The controller's time limit and those of the monitor are proved in Lean as well ([`lean/`](lean)). Besides the five changed controllers and the 31 wrong limits, six theorems that claim a little too much, or rest on wrong numbers, are refused.

## What it takes for granted

- The program runs from the chip's own memory (SRAM), with code and data in different banks: code in SRAM4 to 8, data in SRAM0 to 3 (the first 256 KB) and SRAM9. While it runs, neither the chip's second core nor DMA uses these banks, or it has priority there. Then memory answers in the next cycle, says the chip's manual.
- What was given about a function's arguments and variables is true when it is called, and the tables that the compiler put into memory for it are still there. A function that needs a stack is proved for one place of the stack: 0x20081ff0, or the one that you name.
- Each time it's asked, the current sensor keeps the processor waiting for at most 64 cycles, any other device for at most 8, and the pins never do. The manual doesn't promise that, so it has to be measured on a board.
- The program doesn't change its own code, and never jumps into the middle of one of its instructions. (Both are proved, for the controller and for the functions.)
- Nothing else writes to the controller's pin or to its memory, and the second core doesn't use the sensor or the serial port at the same time. That would make the waiting longer.
- The clocks, the sensor and the pins have been set up before the program starts. That isn't part of it.
- No interrupt comes in between, and the start isn't the very first instruction after an interrupt or a sleep. No debugger is attached, and memory protection doesn't object.
- The real chip was made from the published circuit.
- The circuit proof (Yosys and ABC) and the proofs in Lean and AnTT are different tools. What connects them is one page of text on each side: [`formal/rule.v`](formal/rule.v), [`lean/Ontime/Rule.lean`](lean/Ontime/Rule.lean) and [`antt/src/Rule.antt`](antt/src/Rule.antt). The part of it about instructions is compared for every instruction there is, between the circuit's side and Lean's; the rest has to be read.

## What it can't do yet

- Functions that call themselves, calls through a pointer, loops whose rounds it can't count (`while (i * i <= n)`), and large functions. It answers NO ANSWER, or that it takes too long.
- Limits that don't grow in proportion. Sorting `a1` numbers by insertion takes time that grows with the square of `a1`; it answers `6 + 576 * a1`, for up to 64 of them.
- For the 48 functions, it's proved how long they take, that they give back the registers that they have to, and which parts of memory they leave alone. Not that they compute the right thing: that takes rules written for each program. For the controller it was one page.
- Programs as Raspberry Pi's kit builds them normally. There most code runs from flash memory, where fetching an instruction can take far longer, and it uses `cm.push`, an instruction that the timing rule doesn't cover yet. A function works if it's marked `__scratch_x` and compiled without `_zcmp`.
- Interrupts, and special instructions such as atomic memory access, fences and control registers.
- It hasn't been run on a real board yet, only on the simulated circuit.

## Repeat it

You need Docker, four processors or more, 16 GB of memory and a shell (on Windows, Git Bash).

    sh docker/setup.sh
    sh check.sh

The first line gets the tools and the programs, once, and builds AnTT from Anthropic's source: about ten minutes on GitHub's computers, half an hour on my PC. After that you can use [`find.sh`](find.sh); its first run also builds the simulated chip, which takes a few minutes. The second line does everything once, from the published circuit to the finished theorems, in about a quarter of an hour.

GitHub does [both of them](https://github.com/egehazar/always-on-time/actions/workflows/check.yml) after every change to the code. All 48 limits and their proofs have to come out exactly as they are here.

The smaller tool in Lean answers whether a program keeps a limit that you name, and shows the slowest way through if it doesn't. It only works if the time doesn't depend on numbers, as in the controller, but it also takes programs that never end:

    sh lean.sh .lake/build/bin/ontime prove /b/monitor-O2.bin 0x20080000 0x2008000e 80 ret
    sh lean.sh .lake/build/bin/ontime react /b/guard-O2.bin 0x20080000 0x20080000 439 0x400a0004 0xd0000010 devices 8 0x400a0000 64

The first line asks about one call: the file, where it sits in memory, where to begin, the limit, and where it ends (`ret`: the return to the caller, or an address). The second asks about a program that never ends: the address of the sensor, the address of the pin, and how long a device may keep it waiting: 8 cycles, and 64 for the one at 0x400a0000.

| folder | what is in it |
|---|---|
| [`find/`](find) | the tool that finds the limits and writes the proofs |
| [`functions/`](functions) | the 48 functions, the proofs of their limits, and the table |
| [`antt/`](antt) | the definitions, the proof that they are right, and the theorems about the controller; begin with [`src/Claim.antt`](antt/src/Claim.antt), and with `ReturnsInTime` in [`src/Function.antt`](antt/src/Function.antt) |
| [`chip/`](chip) | the processor's circuit, unchanged, and the RP2350's settings |
| [`formal/`](formal) | the timing rule and its proof; [`rule.v`](formal/rule.v) explains both |
| [`lean/`](lean) | the rule as Lean sees it, the smaller tool, and its proof |
| [`programs/`](programs), [`sim/`](sim) | the controller, the monitor, and the simulated chip |
| [`page/`](page) | the controller in the browser, with random tries and the five mistakes |
| [`check/`](check) | comparisons between the parts, and the wrong versions that must be refused |
| [`docker/`](docker) | the tools, and how they are built |

## What others have done

- Researchers at [Saarland University](https://publikationen.sulb.uni-saarland.de/handle/20.500.11880/26458?locale=en) derived timing models from chips' hardware descriptions for AbsInt's tool aiT (papers from 2007 on). Such tools give limits for far larger programs than this one, without a proof that can be checked.
- [A tool from Rennes](https://drops.dagstuhl.de/entities/document/10.4230/OASIcs.WCET.2014.11) (2014) finds limits by itself too, inside the proved C compiler CompCert, and is itself proved right in Coq. It counts every instruction as 1; "a more realistic hardware model" is named as future work.
- For the operating system kernel [seL4](https://cgi.cse.unsw.edu.au/~cs9242/22/papers/Sewell_KH_17.pdf), the bounds of its loops were proved in the compiled program (about 9,000 lines of C). The time per instruction came from a model of the processor. The group in Sydney is [doing this again](https://www.trustworthy.systems/publications/papers/Sillitoe_BGH_26.pdf) for a 64-bit RISC-V processor, much larger than the one here, and plans to prove the instructions' times from its open circuit as well.
- [HolBA](https://arxiv.org/pdf/2304.08848) proves time limits for Arm Cortex-M0 programs. Its cycle counts were checked by measuring a board.
- [Picinæ](https://charlesaverill.github.io/publications/PTM_SRC.pdf) (University of Texas at Dallas) proves exact cycle counts for finished RISC-V programs in Rocq, with loops and calls: FreeRTOS's task switch, for example, and ChaCha20. What is true in each loop is written by hand there, and the cycles per instruction come from the processor's datasheet.
- [MINOTAuR](https://drops.dagstuhl.de/storage/01oasics/oasics-vol114-wcet2023/OASIcs.WCET.2023.2/OASIcs.WCET.2023.2.pdf) is a RISC-V core made to be predictable. Its authors call the handwritten timing model "the weak point of the chain" and test it against simulations, which "does not guarantee correctness".
- [MIT and others](https://doi.org/10.1145/3779031.3779088) prove limits for whole interactive RISC-V programs, counted in instructions and not in cycles.
- [LeaVe](https://arxiv.org/abs/2305.06979) proves from the circuits of open RISC-V cores that their timing doesn't leak secrets. That's a different question (not how long, but whether it depends on a secret), answered from the same kind of evidence.
- [Leo Strijbos](https://github.com/Leo-Strijbos/hazard3-formal) has proved that this same processor computes what the official RISC-V specification says, in other settings than the RP2350's and after five one-line corrections. How long that takes isn't part of it.
- [Constant time for compiled Rattle](https://github.com/jlov7/rattle-constant-time) proves in AnTT that eighteen cryptographic functions on Intel and AMD processors take the same steps, whatever the secret is. As it says itself, that isn't about time.
- [Proof chip](https://github.com/Vivek0712/proof-chip) joins Rattle and a circuit as well: programs from a small compiler written in Rattle, on a RISC-V processor of its own, on a real board. It proves what they compute, and says nothing about how long they take.

What I haven't found is a time limit for a program where the cycle counts themselves are proved from the circuit of a chip that you can buy. That doesn't mean there is none.

[Rattle](https://github.com/anthropics/rattle) lists this among its open questions: "We can prove termination but can't show liveness or security properties around timing or side channels." The theorems here are of that kind, in Rattle's proof language. The programs are C, compiled by GCC, not Rattle.

## Who made this

[Ege Hazar](https://www.egehazar.com), with AI agents (Claude) doing most of the hands-on work. That's one more reason for the proofs: you don't have to take anybody's word for it. If there is a function that it should be able to answer for, or something here that looks wrong, please open an issue.

Everything here is under the Apache License 2.0, except what comes from others; [`NOTICE`](NOTICE) and [`functions/LICENSES.md`](functions/LICENSES.md) say what that is.
