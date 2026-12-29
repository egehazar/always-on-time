#!/bin/sh
# build.sh: compiles the programs in build/source/ and here for the chip, to /b/functions/<name>.elf.
# build.sh <file.c> <program.elf>: only that file. Runs in the container ontime-chip.
set -e
P=/p/functions; S=/b/source; O=/b/functions; mkdir -p $O; cd $O
M="-march=rv32imac_zicsr_zifencei_zba_zbb_zbs_zbkb_zcb -mabi=ilp32"
CC="riscv64-unknown-elf-gcc $M -O2 -ffreestanding -nostdlib -nostartfiles -fno-builtin -fno-tree-loop-distribute-patterns -I$P/stub -T $P/link.ld -Wl,--no-warn-rwx-segments $P/start.S"
if [ -f $S/pico/float_single_hazard3.S ]; then      # adding, subtracting and multiplying floats, from Raspberry Pi's kit; all else comes from GCC's library
	riscv64-unknown-elf-gcc $M -c -x assembler-with-cpp -I$P/stub -I$S/pico $S/pico/float_single_hazard3.S -o float.o; float=$O/float.o; fi
if [ -n "$1" ]; then $CC -Wall "$1" $float -lgcc -o "$2"; exit; fi
awk '{ print $1 "  " $2 }' $P/sources.txt > sums; (cd $S && sha256sum -c --quiet $O/sums)
{ printf '#include "arm_math_types.h"\n#include "dsp/fast_math_functions.h"\n'; sed -n '/^const float32_t sinTable_f32/,/^};/p' $S/cmsis/Source/CommonTables/arm_common_tables.c; } > sin_table.c
CC="$CC -w"; ARM="-D__GNUC_PYTHON__ -I$S/cmsis/Include $S/cmsis/Source"
$CC $P/small.c -lgcc -o small.elf
$CC $P/state.c -lgcc -o state.elf
riscv64-unknown-elf-gcc $M -O2 -ffreestanding -nostdlib -nostartfiles -T $P/pico.ld -Wl,--no-warn-rwx-segments $P/fast.c -lgcc -o fast.elf
$CC $P/floats.c $float -lgcc -o floats.elf
$CC $P/motor.c sin_table.c $ARM/ControllerFunctions/arm_sin_cos_f32.c $float -lgcc -o motor.elf
$CC $P/filters.c $ARM/FilteringFunctions/arm_biquad_cascade_df1_f32.c $S/cmsis/Source/FilteringFunctions/arm_fir_f32.c $float -lgcc -o filters.elf
$CC -DCBC=0 -DCTR=0 -I$S/aes $S/aes/aes.c -lgcc -o aes.elf
$CC -I$S/lwip/include $S/lwip/core/inet_chksum.c -ffunction-sections -Wl,--gc-sections -Wl,--undefined=lwip_standard_chksum -lgcc -o lwip.elf
$CC -DLFS_NO_MALLOC -DLFS_NO_ASSERT -DLFS_NO_DEBUG -DLFS_NO_WARN -DLFS_NO_ERROR -I$S/littlefs $S/littlefs/lfs_util.c -lgcc -o littlefs.elf
for d in $S/tacle/*; do n=${d##*/}; ( $CC -I$d $d/*.c $float -lgcc -o tacle-$n.elf 2> tacle-$n.txt || echo "$n does not compile" ) &
	i=$((i + 1)); [ $((i % 6)) = 0 ] && wait; done; wait
for f in *.elf; do riscv64-unknown-elf-objdump -d $f > ${f%.elf}.dis; done
