| function | what it does | proved limit, in cycles | the slowest simulated call |
|---|---|---|---|
| [`current_step`](src/MotorControl.antt) | one step of a motor's current control, made of functions from Arm's CMSIS-DSP: from two measured currents and the rotor's angle to three voltages, with floats | 4,104 | 3,579 |
| [`AES_ECB_encrypt`](src/Aes.antt) | AES-128: encrypts one block of 16 bytes (tiny-AES-c) | 5,239 | 4,853 |
| [`sha_transform`](src/Sha1.antt) | SHA-1: works through one block of 64 bytes (from TACLeBench) | 2,752 | 2,604 |
| [`sha_byte_reverse`](src/Sha1.antt) | turns round the bytes in each word, a1 bytes in all (from TACLeBench) | 5 + 11 * (a1 / 4) | 167 of 181 |
| [`lwip_standard_chksum`](src/Checksum.antt) | the checksum of a network packet of up to 1,500 bytes (lwIP) | 3,791 | 3,033 |
| [`lfs_crc`](src/Crc32.antt) | the checksum of a2 bytes, as the file system littlefs computes it | 6 + 17 * a2 | 8,200 of 8,710 |
| [`biquad_block`](src/Filters.antt) | two filter sections (biquads) over 32 samples, with floats (CMSIS-DSP) | 30,388 | 27,002 |
| [`fir_block`](src/Filters.antt) | a filter with 16 coefficients (FIR) over 32 samples, with floats (CMSIS-DSP) | 56,503 | 48,668 |
| [`__addsf3`](src/Floats.antt) | adds two floats (Raspberry Pi's kit; this processor has no instructions for floats) | 54 | 48 |
| [`__subsf3`](src/Floats.antt) | subtracts two floats (Raspberry Pi's kit) | 55 | 49 |
| [`__mulsf3`](src/Floats.antt) | multiplies two floats (Raspberry Pi's kit) | 41 | 36 |
| [`__divsf3`](src/Floats.antt) | divides two floats (GCC's library) | 258 | 232 |
| [`__ltsf2`](src/Floats.antt) | compares two floats (GCC's library) | 37 | 35 |
| [`__eqsf2`](src/Floats.antt) | are two floats equal? (GCC's library) | 30 | 24 |
| [`__fixsfsi`](src/Floats.antt) | float to whole number (GCC's library) | 24 | 24 |
| [`__fixunssfsi`](src/Floats.antt) | float to whole number without a sign (GCC's library) | 24 | 24 |
| [`__floatsisf`](src/Floats.antt) | whole number to float (GCC's library) | 81 | 75 |
| [`__floatunsisf`](src/Floats.antt) | whole number without a sign to float (GCC's library) | 72 | 69 |
| [`xor_sum`](src/Small.antt) | the exclusive or of a1 bytes | 6 + 5 * a1 | 2,056 of 2,566 |
| [`sum_words`](src/Small.antt) | the sum of a1 words | 7 + 6 * a1 | 649 of 775 |
| [`crc16`](src/Small.antt) | Modbus's checksum of a1 bytes, bit by bit | 9 + 78 * a1 | 14,408 of 15,609 |
| [`copy`](src/Small.antt) | copies a2 bytes | 4 + 6 * a2 | 1,286 of 1,540 |
| [`largest`](src/Small.antt) | the largest of a1 words | 6 + 5 * a1 | 520 of 646 |
| [`sort`](src/Small.antt) | sorts a1 numbers of 16 bits, by insertion | 6 + 576 * a1 | 10,490 of 35,142 |
| [`find_byte`](src/Small.antt) | looks for a byte among a1 bytes | 8 + 7 * a1 | 3,081 of 3,592 |
| [`pid_step`](src/Small.antt) | one step of a controller, with whole numbers | 49 | 49 |
| [`average`](src/State.antt) | the average of the last 16 samples, which it keeps in a ring | 19 | 19 |
| [`put`](src/State.antt) | puts a byte into a queue | 11 | 11 |
| [`step`](src/State.antt) | one step of a machine with four states | 22 | 21 |
| [`line_check`](src/State.antt) | the checksum of the line that has come in, as long as it is | 10 + 5 * length | 524 of 650 |
| [`insert`](src/State.antt) | a new value in front, the others one place further | 13 + 6 * history[0] | 167 of 199 |
| [`weighted`](src/Fast.antt) | the weighted mean of the last 16 samples; a function in fast memory, in a program in flash as Raspberry Pi's kit builds it | 194 | 168 |
| [`binarysearch_main`](src/TacleBinarysearch.antt) | looks up a key among 15 | 60 | 59 |
| [`bsort_main`](src/TacleBsort.antt) | sorts 100 numbers by swapping neighbours | 109,320 | 49,626 |
| [`complex_updates_main`](src/TacleComplexUpdates.antt) | multiplies and adds 16 pairs of complex floats | 6,896 | 6,098 |
| [`countnegative_main`](src/TacleCountnegative.antt) | counts and adds up the negative numbers among 400 | 3,741 | 3,292 |
| [`deg2rad_main`](src/TacleDeg2rad.antt) | 361 angles, degrees to radians | 154,180 | 117,696 |
| [`fac_main`](src/TacleFac.antt) | the factorials of 0 to 5, added up | 155 | 117 |
| [`filterbank_main`](src/TacleFilterbank.antt) | eight filters with 32 coefficients over 256 samples, twice | 30,336,620 | – |
| [`fir2dim_main`](src/TacleFir2dim.antt) | a filter of 3 by 3 over an image of 4 by 4, with floats | 16,851 | 11,700 |
| [`iir_main`](src/TacleIir.antt) | four filter sections over one sample, with floats | 1,903 | 1,682 |
| [`isqrt_main`](src/TacleIsqrt.antt) | 1,000 square roots, with whole numbers | 442,461 | 408,433 |
| [`jfdctint_main`](src/TacleJfdctint.antt) | the cosine transform of JPEG, for one block of 8 by 8 | 1,369 | 1,357 |
| [`lms_main`](src/TacleLms.antt) | a filter with 21 coefficients that adapts itself, 201 steps, with floats | 1,059,687 | 420,386 |
| [`ludcmp_main`](src/TacleLudcmp.antt) | solves five equations with five unknowns, with doubles | 135,754 | 31,221 |
| [`matrix1_main`](src/TacleMatrix1.antt) | multiplies two matrices of 10 by 10 | 8,880 | 8,059 |
| [`rad2deg_main`](src/TacleRad2deg.antt) | 360 angles, radians to degrees | 153,753 | 118,912 |
| [`st_main`](src/TacleSt.antt) | mean, variance and correlation of two rows of 1,000 floats | 944,562 | 341,493 |
