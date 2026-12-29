#!/bin/sh
# find.sh <file.c or program.elf> '<function>' ...: how long can this function take at most, on the Pico 2's RISC-V processor?
#
#   sh find.sh functions/small.c 'crc16: buffer(a0, a1); a1 <= 200'
#
# Finds a limit, compares it with 100 calls on the simulated chip (CALLS=1000 for more, CALLS=0 for none), and has AnTT check
# the proof. After the colon stands what is given when the function is called; a0, a1, ... are its arguments, in order:
#   buffer(a0, 20)      a0 is the address of 20 bytes in the chip's memory for data
#   buffer(a0, a1, 4)   ... of a1 things with 4 bytes each
#   a1 <= 200           (also <, >=, >, ==)
#   head < 16           the same about a variable of the program
#   a0 == &motor        a0 is the address of this variable,
#   motor[2] <= 100     and this about the word number 2 (32 bits, counted from 0) in it
#   sp == 0x20081f00    where the stack is; without this, a function that needs one is proved for 0x20081ff0
# In a finished program, the function has to be in SRAM4 to 8 (0x20040000 to 0x20080fff; with Raspberry Pi's kit, mark it
# __scratch_x), the data in SRAM0 to 3 or 9, and it has to be compiled without Zcmp, so -march=...zcb and not ...zcb_zcmp.
[ $# -ge 2 ] || { sed -n '2,/^\[/p' "$0" | sed '$d; s/^# \{0,1\}//'; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd); D=$HERE/build/mine; umask 0; mkdir -p "$D/src"; rm -f "$D"/mine.* "$D"/src/*
case $1 in
	*.c) cat "$1" > "$D/mine.c" && sh "$HERE/run.sh" sh /p/functions/build.sh /b/mine/mine.c /b/mine/mine.elf || exit 1 ;;
	*) cat "$1" > "$D/mine.elf" || exit 1 ;;
esac
shift; cd "$HERE"
if [ "${CALLS:-100}" != 0 ] && [ ! -f build/chip ]; then echo "Only this once, the simulated chip is built first."
	sh run.sh sh -c 'sh /p/formal/prep.sh flat && sh /p/sim/build.sh' > /dev/null || { echo "the simulated chip could not be built"; exit 1; }; fi
sh run.sh python3 -u /p/find/find.py /b/mine/mine.elf /b/mine/src/Mine.antt --measure "${CALLS:-100}" "$@" > "$D/found.txt" 2>&1; r=$?
cat "$D/found.txt"; [ $r = 0 ] && grep -q "at most" "$D/found.txt" || exit 1
sed 's#"functions"#"mine"#; s#"\.\./antt"#"/p/antt"#' functions/antt-project.json > "$D/antt-project.json"; echo "pub mod Mine" > "$D/src/Lib.antt"
if DIR=build/mine sh antt.sh check src > "$D/antt.txt" 2>&1; then echo "AnTT accepts the proof: build/mine/src/Mine.antt"
else echo "AnTT does NOT accept the proof; see build/mine/antt.txt"; exit 1; fi
