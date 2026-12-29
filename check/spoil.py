"""spoil.py <guard.bin> <out folder>: five versions of the controller, each with one small mistake in its
machine code. They keep the time limit; but they must not get through the proof."""
import sys
BASE = 0x20080000
MISTAKES = {
    "late": [(0x200801d6, "5dd00613", "5de00613")],       # trips at 1502 counts away from zero, not at 1501
    "deaf": [(0x200800ec, "400c7c13", "000c7c13")],       # in one of its two loops, ignores the sensor's error
    "button": [(0x200800f0, "4826d693", "4816d693")],     # there, takes another button for the reset button
    "order": [(0x2008007a, "000ea783", "00082c03"),       # reads the sensor's status before the sample,
              (0x2008007e, "00082c03", "000ea783"),       # so that an error can slip through in between;
              (0x200800e0, "000ea783", "00082c03"),       # in both of its loops, or else it would be
              (0x200800e4, "00082c03", "000ea783")],      # too slow as well
    "forgets": [(0x20080106, "4889", "4885")],            # notes "running" when it has switched off
}
right = open(sys.argv[1], "rb").read()
for name, changes in MISTAKES.items():
    b = bytearray(right)
    for at, old, new in changes:
        old, new = (int(h, 16).to_bytes(len(h) // 2, "little") for h in (old, new))
        assert b[at - BASE:at - BASE + len(old)] == old, (name, hex(at))
        b[at - BASE:at - BASE + len(new)] = new
    open("%s/%s.bin" % (sys.argv[2], name), "wb").write(b)
