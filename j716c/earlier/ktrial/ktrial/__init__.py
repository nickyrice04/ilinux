"""ktrial: one-shot kernel staging, verification and recovery for the J716c (Aura b19/b20 boot chain).

Nothing in this package writes to the live system unless a caller constructs a live System and passes
every live gate (root, reviewed root-owned tool copy, plan hash confirmation). The default and all tests
operate on sandbox directories.
"""
VERSION = "1.0"
