# Data

Inputs small enough and free enough to redistribute are committed here, each with a line saying where it came from, its version or access date, and its checksum.

Inputs that are not committed are listed in [`inputs.tsv`](inputs.tsv) with their source, size and SHA-256, and fetched into `external/`, which git ignores. An analysis checks the checksum of what it reads and stops when it differs: a file that changed upstream is a different input.

A working file that supports an analysis is committed beside it, with the script that made it.
