# SPDX-License-Identifier: MIT
"""Exercise the upstream readback check with actual build bytes and mock RAM."""
from pathlib import Path
import re
from types import SimpleNamespace

import pytest
from proxyclient.aura import cdc_reconnect


@pytest.mark.parametrize('variant', ('stage1', 'graphics-stage2'))
def test_candidate_digest_across_carrier_change(variant):
    artifact = Path('/mnt/aura-build') / variant
    image = (artifact / 'aura.bin').read_bytes()
    tag, = re.findall(r'^#define BUILD_TAG "([ -~]+)"$', (artifact / 'build_tag.h').read_text(),
                      flags=re.MULTILINE)
    marker = b'##aura_ver##' + tag.encode('ascii')
    offset = image.index(marker)
    size = len(marker)
    first = SimpleNamespace(base=0, get_adt=lambda: b'synthetic-device-tree',
                            iface=SimpleNamespace(readmem=lambda addr, count: image[addr:addr + count]))
    second = SimpleNamespace(
        base=4096, get_adt=first.get_adt,
        iface=SimpleNamespace(readmem=lambda addr, count: image[addr - 4096:addr - 4096 + count]))
    identity = cdc_reconnect.capture_identity(first, tag, [(offset, size)], artifact)
    cdc_reconnect.verify_identity(second, identity)

    # A different region must refuse even when the mock tree still matches.
    second.iface.readmem = lambda addr, count: marker[:-1] + bytes([marker[-1] ^ 1])
    with pytest.raises(cdc_reconnect.CdcIdentityMismatch, match='region hash changed'):
        cdc_reconnect.verify_identity(second, identity)
