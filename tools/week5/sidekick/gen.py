"""Generate the fixed, exact square lookup used in the bounded lab profile."""
from pathlib import Path
Path(__file__).with_name("squares.p4").write_bytes(
    "".join(f"            16w{i}: put_square(32w{i*i});\n" for i in range(1,257)).encode("ascii"))
