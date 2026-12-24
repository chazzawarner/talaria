"""Takes local paths out of a .blend. Blender leaves them even in memory it no longer uses.

    uv run --no-project --with zstandard python scrub.py FILE WORD...

Every run of text that holds one of the words is blanked in place, so that no offset moves.
"""

import re
import sys
from pathlib import Path

import zstandard

file, words = Path(sys.argv[1]), [w.encode() for w in sys.argv[2:]]
packed = zstandard.ZstdDecompressor().stream_reader(file.read_bytes(), read_across_frames=True)
data, text = packed.read(), rb"[\x20-\x7e]*"
for word in words:
    run = rb"(?<=\0)" + text + re.escape(word) + text
    data, n = re.subn(run, lambda m: b"\0" * len(m[0]), data)
    if word in data:
        sys.exit(f"{word!r} is still in {file}")
    print(f"{n} cleared")
file.write_bytes(zstandard.ZstdCompressor(level=12).compress(data))
