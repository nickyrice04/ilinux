"""Count-only model of the 12-frame fixture. No files, media tools or live imports."""
import unittest


FRAME_BYTES = 1280 * 720 * 4
FRAME_COUNT = 12
SOURCE_FPS = 24
PROBE_BYTES = 5_000_000
ENCODER_HZ = 24_000
NUT_HZ = ENCODER_HZ * 2  # choose_timebase doubles 24 kHz once to reach 48 kHz
PTS = tuple(i * (NUT_HZ // SOURCE_FPS) for i in range(FRAME_COUNT))


def packets_probed(packet_bytes):
    """Byte-limited probe of equal-size packets, allowing the last to cross the limit."""
    return min(FRAME_COUNT, (PROBE_BYTES + packet_bytes - 1) // packet_bytes)


def cfr_batches(output_fps):
    """Integer PTS, one output tick of duration, no drops or final flush.

    Special case of video_sync_process. Each batch accounts for the gap to the
    current timestamp plus one frame. The loop only visits input timestamps.
    """
    next_pts = 0
    for pts in PTS:
        target, remainder = divmod(pts * output_fps, NUT_HZ)
        if remainder or target < next_pts:
            raise ValueError('model requires increasing, integral output timestamps')
        count = target - next_pts + 1
        next_pts += count
        yield count


class NutTiming(unittest.TestCase):
    def test_probe_observes_only_one_gap(self):
        self.assertEqual(FRAME_BYTES, 3_686_400)
        self.assertEqual(packets_probed(FRAME_BYTES) - 1, 1)
        self.assertEqual(PTS, tuple(range(0, 24_000, 2_000)))
        # Scaling the fixture down changes the estimator branch.
        self.assertEqual(packets_probed(640 * 360 * 4) - 1, 5)

    def test_clock_rate_fallback_crosses_capacity_before_eof(self):
        counts = list(cfr_batches(NUT_HZ))
        self.assertEqual(counts, [1] + [2_000] * 11)
        self.assertLess(max(counts), 3600 * 30 * 30)  # FFmpeg per-batch limit
        self.assertEqual(sum(counts) * FRAME_BYTES, 81_104_486_400)
        capacity = 61 * (1 << 30)
        self.assertLess(sum(counts[:9]) * FRAME_BYTES, capacity)
        self.assertGreater(sum(counts[:10]) * FRAME_BYTES, capacity)

    def test_known_cadence_and_passthrough_preserve_fixture_size(self):
        self.assertEqual(list(cfr_batches(SOURCE_FPS)), [1] * FRAME_COUNT)
        self.assertEqual(len(PTS) * FRAME_BYTES, 44_236_800)

    def test_extra_frame_is_visible_with_sentinel_cap(self):
        produced = sum(cfr_batches(NUT_HZ))
        self.assertEqual(min(produced, FRAME_COUNT), FRAME_COUNT)
        limited_bytes = min(produced, FRAME_COUNT + 1) * FRAME_BYTES
        self.assertEqual(limited_bytes, 47_923_200)
        self.assertGreater(limited_bytes, FRAME_COUNT * FRAME_BYTES)


if __name__ == '__main__':
    unittest.main()
