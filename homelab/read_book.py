import sys

from common import LIB, relative_file, require

p = relative_file(LIB / "books", sys.argv[1])
require(
    p.suffix.lower() in (".epub", ".pdf") and p.stat().st_size <= 50 * 1024**2,
    "Use manual Send to Kindle.",
)
sys.stdout.buffer.write(p.read_bytes())
