"""Release review refuses changed control flow until it has an exact independent review."""
import contextlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bindings as b
import review_release as r
from reviewed_mlx import BASELINE

NAME, SHA = BASELINE['name'], BASELINE['meta']


class Release(unittest.TestCase):
    def test_archive(self):
        pin, change, checksum = r.inspect(NAME, SHA)
        self.assertEqual(pin, BASELINE)
        self.assertEqual(change, '')
        self.assertEqual(len(checksum), 64)
        self.assertEqual(r.review(NAME, SHA), pin)
        self.assertRaises(b.Mismatch, r.review, NAME, SHA, '0'*64)
        self.assertRaises(b.Mismatch, r.release, NAME, '0'*64)
        self.assertRaises(b.Mismatch, r.release, '../'+NAME, SHA)

    def test_synthetic_control_flow(self):
        old = [('one', 'first()\n'), ('two', 'second()\n')]
        second = [('three', 'first()\nchanged()\n'), old[1]]
        new = {**BASELINE, 'name': 'q4-aaaaaaaa', 'meta': '1'*64}
        def mock(name, digest):
            if name == NAME:
                return BASELINE, old
            return {**new, 'meta': digest}, second
        with patch.object(r, 'release', mock):
            args = [new['name'], new['meta']]
            self.assertEqual(r.main(args+['--diff'])['exit'], 1)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                r.main(args+['--inspect'])
            self.assertIn('+changed()', out.getvalue())
            final = json.loads(out.getvalue().splitlines()[-1])
            self.assertTrue(final['changed'])
            self.assertFalse(final['authorized'])
            self.assertEqual(final['proposal'], new)
            extra = ['--reviewed', final['review_sha256']]
            self.assertEqual(r.main(args+extra)['observed'], new)
            self.assertEqual(r.main([args[0], '2'*64]+extra)['exit'], 1)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                r.main(args+extra+['--diff'])
            self.assertIn('+++ b/summit/bridge79/inference/reviewed_mlx.py', output.getvalue())
            self.assertIn(args[0], output.getvalue())
            second[1] = ('four', 'different()\n')
            self.assertEqual(r.main(args+extra)['exit'], 1)

    def test_irreducible_identity(self):
        folder = b.AI/'dist'/NAME
        entries = json.loads((folder/'release.json').read_bytes())['files']
        extras = {k:v for k,v in entries.items() if k not in (r.APP, r.CLI)}
        for key in (r.APP, r.CLI):
            code = (folder/key).read_bytes()
            def norm(body):
                return r.normalized(body, folder, extras, key == r.CLI)
            norm(code)
            for before, after in [(b'-IB', b'-B'), (b.BOOK.encode(), b'0'*64),
                                  (str(folder).encode(), b'/elsewhere')]:
                self.assertRaises(b.Mismatch, norm, code.replace(before, after))
            self.assertRaises(b.Mismatch, norm, code+b'\nEXTRA={}\n')
            self.assertRaises(b.Mismatch, r.normalized, code, folder, {}, key == r.CLI)

    def test_options(self):
        for args in [[], [NAME], [NAME, SHA, '--force'], [NAME, SHA, '--reviewed'],
                     [NAME, SHA, '--reviewed', 'any'], [NAME, SHA, '--inspect', '--diff']]:
            self.assertEqual(r.main(args)['exit'], 2)


if __name__ == '__main__':
    unittest.main()
