"""Trace a bounded fake export and prior index. No external processes, real players or device access."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import weakref

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import assemble
import compatibility

compatibility.HERE = HERE
if __name__ == '__main__':
    sys.addaudithook(compatibility.block_live)

from test_movie_read import f, folder, export, NEW as FIRST

PIN = assemble.review()
TEST = f.modules(assemble.sources()[1])
t, l, rt = (TEST[k] for k in ('timeline', 'ledger', 'runtime'))


class Timeline(unittest.TestCase):
    def test_view_is_lazy_and_repeatable(self):
        with folder() as base:
            data = f.batch(TEST, base, 3, wav=lambda i: i%2)
            create = t.make_clip
            with patch.object(t, 'make_clip', wraps=create) as build:
                streamed = t.timeline(data, 'edit', stream=True)
                build.assert_not_called()
                track, sound = (x['children'] for x in streamed['tracks']['children'])
                self.assertEqual(len(track), 3)
                it = iter(track)
                next(it)
                self.assertEqual(build.call_count, 1)
                self.assertEqual(list(track), list(track))
                self.assertEqual([x['OTIO_SCHEMA'] for x in sound], ['Clip.2','Gap.1','Clip.2'])
                self.assertEqual(b''.join(t.pieces(streamed)), b''.join(t.pieces(streamed)))

    def test_materialized_api_is_unchanged(self):
        with folder() as base:
            data = f.batch(TEST, base, 5, wav=lambda i: i in (1, 4), title='clips')
            for variant in data['variants']:
                classic = FIRST['timeline'].timeline(data, variant)
                actual = t.timeline(data, variant)
                self.assertEqual(json.dumps(classic,indent=2), json.dumps(actual,indent=2))
                t.validate(actual, data, variant, base)
                self.assertEqual(b''.join(t.pieces(t.timeline(data, variant, stream=True))),
                                 (json.dumps(classic,indent=2)+'\n').encode())

    def test_audio_only_silence_and_bad_alternate(self):
        with folder() as base:
            data = f.batch(TEST, base, 3, wav=lambda i: False)
            self.assertEqual(len(t.timeline(data, 'edit', stream=True)['tracks']['children']), 1)
            data['shots'][-1]['outputs']['proxy']['timecode'] = '00:00:01;01'
            with self.assertRaisesRegex(rt.Error, 'Incompatible'):
                t.write(data, base)

    def test_input_limit_also_applies_on_exact_match(self):
        with folder() as base:
            data = f.batch(TEST, base, 1)
            t.write(data, base)
            with rt.Source(base/'edit.otio') as src, patch.object(t, 'LIMIT', src.before[2]-1):
                with patch.object(t, 'pieces', side_effect=AssertionError), self.assertRaisesRegex(rt.Error, 'size'):
                    t.check_file(src, data, 'edit', base)

    def test_output_limit_prevents_writing_offending_piece(self):
        with folder() as base, patch.object(t,'LIMIT',12):
            data = f.batch(TEST, base, 1)
            with self.assertRaisesRegex(rt.Error, 'size'):
                t.write(data,base)
            self.assertLessEqual((base/'edit.otio').stat().st_size,12)
            self.assertFalse((base/'shots.json').exists())

    def test_truncated_receipt_even_if_valid_json_prefix(self):
        with folder() as base:
            data = f.batch(TEST,base,1)
            export(TEST,base,data)
            before = (base/'shots.json').read_bytes()
            self.assertEqual(json.loads(before[:-1]),data)
            with patch.object(os,'pread',return_value=before[:-1]), self.assertRaisesRegex(rt.Error, 'Truncated'):
                l.Reuse(base)

    def test_descriptor_check_survives_path_replacement(self):
        with folder() as base:
            data = f.batch(TEST,base,1)
            export(TEST,base,data)
            path = base/'edit.otio'
            with rt.Source(path) as src:
                duplicate = base/'different'
                duplicate.write_bytes(path.read_bytes())
                duplicate.replace(path)
                with self.assertRaises(rt.Error):
                    t.check_file(src, data, 'edit', base)
                    src.verify()

    def test_constant_live_clip_count(self):
        class Marker(dict):
            pass
        alive = {}
        maximum = 0
        build = t.make_clip
        def mark(*args):
            nonlocal maximum
            clip = Marker(build(*args))
            key = id(clip)
            alive[key] = weakref.ref(clip, lambda _: alive.pop(key, None))
            maximum = max(maximum,len(alive))
            return clip
        with folder() as base, patch.object(t,'make_clip',mark):
            data = f.batch(TEST,base,30)
            t.write(data,base)
        self.assertEqual(len(alive),0)
        self.assertIn(maximum, (1,2,3))


class Prior(unittest.TestCase):
    def test_exact_copy_request_and_no_retained_metadata(self):
        with folder() as base:
            data = f.batch(TEST,base,3)
            export(TEST,base,data)
            reuse = l.Reuse(base)
            row = data['shots'][0]
            self.assertIsNone(reuse(dict(fingerprint='e'*64),base))
            self.assertNotIn('processing', repr(reuse.index))
            self.assertNotIn('title', repr(reuse.index))
            copies = []
            def fake(source,dest,info):
                self.assertEqual(set(info), {'file','bytes','sha256'})
                copies.append((source,dest,info))
                return 'copy'
            with patch.object(l,'checked_copy',fake):
                result = reuse(row,base/'new')
                self.assertEqual(result,{'frames':8,'recovered':dict.fromkeys(data['variants'],'copy')})
                self.assertEqual(copies,[(base/info['file'],base/'new'/info['file'],
                    {k:info[k] for k in ('file','bytes','sha256')}) for info in row['outputs'].values()])
                with self.assertRaisesRegex(rt.Error, 'variants'):
                    reuse(dict(row,outputs={}),base)

    def test_bad_digest_detected_when_copying(self):
        with folder() as base:
            data = f.batch(TEST,base,1,variants=('edit',))
            export(TEST,base,data)
            row = data['shots'][0]
            (base/row['outputs']['edit']['file']).write_bytes(b'altered!!')
            target = base/'new'
            (target/'edit').mkdir(parents=True)
            with self.assertRaisesRegex(rt.Error, 'SHA-256'):
                l.Reuse(base)(row,target)

    def test_invalid_prior_entry_checked_even_on_miss(self):
        with folder() as base:
            data = f.batch(TEST,base,3)
            export(TEST,base,data)
            data['shots'][-1]['outputs']['review']['file']='../other'
            (base/'shots.json').write_text(json.dumps(data))
            with self.assertRaisesRegex(rt.Error, 'media path'):
                l.Reuse(base)

    def test_memory(self):
        print('Measurements for',PIN)
        for n in (12, 36, 72):
            with folder() as base:
                data = f.batch(TEST,base,n)
                export(TEST,base,data)
                def verify(mod):
                    with mod['runtime'].Source(base/'edit.otio') as src:
                        mod['timeline'].check_file(src,data,'edit',base)
                        src.verify()
                old = f.traced(lambda: FIRST['ledger'].Reuse(base))[2]
                now = f.traced(lambda: l.Reuse(base))[2]
                prior = f.traced(lambda: verify(FIRST))[1]
                current = f.traced(lambda: verify(TEST))[1]
                self.assertLess(now, old//3)
                if n >= 36:
                    self.assertLess(current,prior)
                print('shots',n,'old/new index bytes',old,now,'old/new timeline peak',prior,current)


if __name__ == '__main__':
    unittest.main()
