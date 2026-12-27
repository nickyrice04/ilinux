"""The release owner may add an exact supervised test receipt after independent review.

Each entry is (client, exact stack digest, exact receipt SHA256). No path,
environment variable, timing measurement or command-line option grants access.
The production clients never import this module.
"""

REVIEWED = ()
