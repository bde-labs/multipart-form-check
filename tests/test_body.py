import io
import json
import unittest
from pathlib import Path

from multipart_form_check.cli import main


class BodyTests(unittest.TestCase):
    def run_body(self, body, header='multipart/form-data; boundary=AaB03x', as_json=False):
        out, err = io.StringIO(), io.StringIO()
        data = ('Content-Type: ' + header + '\r\n\r\n').encode() + body
        args = ['tool'] + (['--json'] if as_json else []) + ['inspect', 'file']
        status = main(args, out, err, lambda path: data)
        self.assertEqual(err.getvalue(), '')
        return status, out.getvalue()

    def body(self, headers=b'Content-Disposition: form-data; name="a"', data=b'x', ending=b'\r\n'):
        return ending.join([b'--AaB03x', headers, b'', data, b'--AaB03x--', b''])

    def two_parts(self, ending):
        return ending.join([
            b'--AaB03x', b'Content-Disposition: form-data; name="_charset_"',
            b'', b'iso-8859-1', b'--AaB03x',
            b'Content-Disposition: form-data; name="field1"', b'', b'hello',
            b'--AaB03x--', b'',
        ])

    def two_parts_output(self):
        return ("strict: AaB03x\nlenient-first: AaB03x\n"
                "lenient-last: AaB03x\nlenient-after-empty: AaB03x\n"
                "reader: strict\npreamble-length: 0\npart: 1\n"
                'name: "_charset_"\nfilename: -\nfilename-kept: -\n'
                "content-type: text/plain\ncharset: -\nbody-length: 10\n"
                "body-sha256: 549729eabb158cda11e6b97ae18215cb8493ddfc36bc4e2de5bb7d3ae9502af2\n"
                'body: "iso-8859-1"\npart: 2\nname: "field1"\n'
                "filename: -\nfilename-kept: -\ncontent-type: text/plain\n"
                "charset: iso-8859-1\nbody-length: 5\n"
                "body-sha256: 2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824\n"
                'body: "hello"\nepilogue-length: 0\n')

    def test_crlf_two_parts_exit_0(self):
        self.assertEqual(self.run_body(self.two_parts(b'\r\n')),
                         (0, self.two_parts_output()))

    def test_lf_two_parts_warns_last(self):
        self.assertEqual(self.run_body(self.two_parts(b'\n')),
                         (0, self.two_parts_output() +
                          'finding: warning bare-lf-line-ending\n'))

    def test_bad_line_ending_stops(self):
        status, out = self.run_body(b'--AaB03x\r\nfoo\n')
        self.assertEqual(status, 1)
        self.assertIn('finding: error bare-lf-line-ending', out)
        self.assertNotIn('part: 1', out)

    def test_part_payload_keeps_bare_breaks(self):
        payload = b'hello\nworld\r!'
        status, out = self.run_body(self.body(data=payload))
        self.assertEqual(status, 0)
        self.assertIn('part: 1\n', out)
        self.assertIn('body-length: 13\n', out)
        self.assertIn('body-sha256: 341fe550a30e8f9082c93fadaa3fda649c7c67053c6d64a2d99bb12fe4b0f459\n', out)
        self.assertNotIn('\nbody: ', out)
        self.assertNotIn('bare-lf-line-ending', out)
        status, out = self.run_body(self.body() + b'note\n')
        self.assertEqual(status, 0)
        self.assertIn('body: "x"', out)
        self.assertIn('epilogue-length: 5', out)
        self.assertNotIn('bare-lf-line-ending', out)

    def test_section_46_epilogue_63(self):
        epilogue = b'content-disposition: form-data; name="field1"\r\n\r\ntext\r\nAaB03x--'
        body = self.body(b'Content-Disposition: form-data; name="_charset_"', b'iso-8859-1')
        self.assertEqual(len(epilogue), 63)
        self.assertEqual(self.run_body(body + epilogue), (0,
            'strict: AaB03x\nlenient-first: AaB03x\nlenient-last: AaB03x\n'
            'lenient-after-empty: AaB03x\nreader: strict\npreamble-length: 0\n'
            'part: 1\nname: "_charset_"\nfilename: -\nfilename-kept: -\n'
            'content-type: text/plain\ncharset: -\nbody-length: 10\n'
            'body-sha256: 549729eabb158cda11e6b97ae18215cb8493ddfc36bc4e2de5bb7d3ae9502af2\n'
            'body: "iso-8859-1"\nepilogue-length: 63\n'
            'finding: warning close-before-last-part\n'))

    def test_section_45_one_part_and_close_finding_order(self):
        body = b'--AaB03x\r\nContent-Disposition: form-data; name="field1"\r\nContent-Type: text/plain; charset=UTF-8\r\nContent-Transfer-Encoding: binary\r\n\r\nJoe owes 100.'
        self.assertEqual(self.run_body(body), (1,
            'strict: AaB03x\nlenient-first: AaB03x\nlenient-last: AaB03x\n'
            'lenient-after-empty: AaB03x\nreader: strict\npreamble-length: 0\n'
            'part: 1\nname: "field1"\nfilename: -\nfilename-kept: -\n'
            'content-type: text/plain\ncharset: UTF-8\nbody-length: 13\n'
            'body-sha256: 8583929b6b731a603a709f0d72decf261c966a63a15dbfc2d582d8bbdf1b7b54\n'
            'body: "Joe owes 100."\nepilogue-length: 0\n'
            'finding: warning content-transfer-encoding-sent part: 1\n'
            'finding: error missing-close-delimiter\n'))

    def test_empty_body_only(self):
        status, out = self.run_body(b'')
        self.assertEqual(status, 1)
        self.assertTrue(out.endswith('finding: error empty-body\n'))
        self.assertNotIn('reader:', out)

    def test_no_open_delimiter(self):
        self.assertIn('finding: error no-open-delimiter', self.run_body(b'abc\r\n')[1])

    def test_prefix_collision_once(self):
        out = self.run_body(self.body(data=b'--AaB03xX\r\n--AaB03xY'))[1]
        self.assertEqual(out.count('delimiter-prefix-collision'), 1)
        self.assertNotIn('delimiter-prefix-collision',
                         self.run_body(self.body() + b'--AaB03x-extra\r\n')[1])
        body = self.body(b'Content-Disposition: form-data', b'x').replace(
            b'--AaB03x--', b'--AaB03x\r\nContent-Disposition: form-data; name="b"\r\n\r\n--AaB03x-extra\r\n--AaB03x--')
        out = self.run_body(body)[1]
        self.assertLess(out.index('finding: error missing-name'),
                        out.index('finding: warning delimiter-prefix-collision'))
        part = b'--AaB03x\r\nContent-Disposition: form-data; name="a"\r\n\r\nx\r\n'
        out = self.run_body(part * 33 + b'--AaB03x-extra\r\n--AaB03x--\r\n')[1]
        self.assertNotIn('delimiter-prefix-collision', out)

    def test_transport_padding_clean(self):
        self.assertEqual(self.run_body(self.body().replace(b'--AaB03x\r\n', b'--AaB03x \t\r\n'))[0], 0)

    def test_part_fields_and_short_body(self):
        out = self.run_body(self.body())[1]
        self.assertIn('name: "a"\nfilename: -', out)
        self.assertIn('body: "x"', out)

    def test_long_body_omits_text(self):
        self.assertNotIn('\nbody: ', self.run_body(self.body(data=b'a' * 41))[1])

    def test_missing_name_bad_disposition_duplicate_header_bad_header(self):
        for header, code in [(b'Content-Disposition: form-data', 'missing-name'), (b'Content-Disposition: attachment', 'bad-disposition'), (b'Content-Disposition: form-data; name="a"\r\nContent-Disposition: ?', 'duplicate-header'), (b'Content-Disposition: form-data; name = "a"', 'bad-header')]:
            self.assertIn('finding: error ' + code, self.run_body(self.body(header))[1])
        out = self.run_body(self.body(b'Content-Disposition: form-data; name="\xff"'))[1]
        self.assertIn('finding: error bad-header part: 1', out)
        self.assertNotIn('missing-name', out)
        status, out = self.run_body(b'--AaB03x\r\n\r\n--AaB03x--\r\n')
        self.assertEqual(status, 1)
        self.assertIn('finding: error missing-name part: 1', out)
        self.assertIn('part: 1\n', out)
        self.assertIn('body-length: 0', out)

    def test_filename_star_and_path(self):
        out = self.run_body(self.body(b'Content-Disposition: form-data; name="a"; filename="x/y"; filename*=abc'))[1]
        self.assertIn('filename-kept: "y"', out)
        self.assertIn('filename-star-used', out)
        self.assertIn('filename-has-path', out)

    def test_charset_field_text_plain_only(self):
        body = self.body(b'Content-Disposition: form-data; name="_charset_"', b'utf-8').replace(b'--AaB03x--', b'--AaB03x\r\nContent-Disposition: form-data; name="a"\r\n\r\nx\r\n--AaB03x--')
        body = body.replace(b'--AaB03x--', b'--AaB03x\r\nContent-Disposition: form-data; name="html"\r\nContent-Type: text/html\r\n\r\nx\r\n--AaB03x--')
        parts = json.loads(self.run_body(body, as_json=True)[1])['readers'][0]['parts']
        self.assertEqual([part['charset'] for part in parts], [None, 'utf-8', None])

    def test_duplicate_name_info(self):
        body = self.body().replace(b'--AaB03x--', self.body().rstrip(b'\r\n'))
        self.assertIn('duplicate-name', self.run_body(body)[1])

    def test_too_many_parts_stops_at_33(self):
        part = b'--AaB03x\r\nContent-Disposition: form-data; name="a"\r\n\r\nx\r\n'
        status, out = self.run_body(part * 33 + b'--AaB03x--\r\n')
        self.assertEqual(status, 1)
        self.assertIn('too-many-parts', out)
        self.assertIn('epilogue-length: 0', out)
        self.assertNotIn('part: 33\n', out)

    def test_lenient_parts_reject(self):
        out = self.run_body(b'x', 'multipart/form-data; boundary="abc@"')[1]
        self.assertIn('parts: reject', out)

    def test_lenient_reader_finding_does_not_change_exit(self):
        body = b'--malicious\r\nContent-Disposition: form-data\r\n\r\nhi\r\n--malicious--\r\n'
        status, out = self.run_body(body, 'multipart/form-data; boundary=safe; boundary=malicious')
        self.assertEqual(status, 1)
        self.assertIn('reader-finding: error missing-name part: 1', out)
        self.assertNotIn('\nfinding: error missing-name', out)

    def test_empty_reader_block_omitted(self):
        status, out = self.run_body(b'--AaB03x\r\n--AaB03x--\r\n')
        self.assertEqual(status, 0)
        self.assertNotIn('reader:', out)
        self.assertNotIn('missing-name', out)
        self.assertNotIn('reader:', self.run_body(b'x', 'multipart/form-data; boundary=')[1])
        status, out = self.run_body(b'--AaB03x--\r\n')
        self.assertEqual(status, 1)
        self.assertIn('reader: strict', out)
        self.assertNotIn('reader: lenient-first', out)
        self.assertNotIn('reader: lenient-last', out)
        self.assertNotIn('reader: lenient-after-empty', out)

    def test_seventeenth_header_and_missing_blank_line(self):
        out = self.run_body(self.body(b'X: a\r\n' * 16 + b'X: b'))[1]
        self.assertIn('bad-header', out)
        self.assertIn('bad-header', self.run_body(b'--AaB03x\r\nX: a\r\n--AaB03x--\r\n')[1])

    def test_json_inspect_readers_shape(self):
        result = json.loads(self.run_body(self.body(), as_json=True)[1])
        self.assertEqual(result['readers'], [{
            'reader': 'strict', 'preamble_length': 0, 'epilogue_length': 0,
            'reader_findings': [], 'parts': [{
                'part': 1, 'name': 'a', 'filename': None, 'filename_kept': None,
                'content_type': 'text/plain', 'charset': None, 'body_length': 1,
                'body_sha256': '2d711642b726b04401627ca9fbac32f5c8530fb1903cc4db02258717921a4881',
                'body': 'x',
            }],
        }])
        result = json.loads(self.run_body(b'x', 'multipart/form-data; boundary="abc@"', True)[1])
        self.assertTrue(any(reader == {'reader': 'lenient-first', 'parts': None,
                                      'preamble_length': None, 'epilogue_length': None,
                                      'reader_findings': []} for reader in result['readers']))

    def test_inspect_not_form_data_no_split(self):
        self.assertNotIn('empty-body', self.run_body(b'', 'text/plain')[1])

    def test_inspect_header_finding_before_blocks(self):
        out = self.run_body(self.body().replace(b'AaB03x', b'boundary=abc'), 'multipart/form-data; boundary="boundary=abc"')[1]
        self.assertLess(out.index('finding: error reader-disagreement'), out.index('reader: strict'))
        self.assertIn('reader-finding: error no-open-delimiter', out)

    def test_inspect_duplicate_empty_body_no_block(self):
        out = self.run_body(b'', 'multipart/form-data; boundary=safe; boundary=malicious')[1]
        self.assertIn('empty-body', out)
        self.assertNotIn('reader:', out)

    def test_close_line_first_is_no_open_delimiter(self):
        status, out = self.run_body(b'--AaB03x--\r\n')
        self.assertEqual(status, 1)
        self.assertIn('preamble-length: 12', out)
        self.assertIn('no-open-delimiter', out)

    def test_empty_lenient_column_omitted(self):
        self.assertNotIn('reader:', self.run_body(b'x', 'multipart/form-data; boundary=')[1])

    def test_finding_keeps_zero_length_block(self):
        out = self.run_body(b'--AaB03x\r\n')[1]
        self.assertIn('reader: strict', out)
        self.assertIn('missing-close-delimiter', out)

    def test_ignored_header_not_bad_header(self):
        out = self.run_body(self.body(b'X-Test: a\r\nContent-Disposition: form-data; name="a"'))[1]
        self.assertIn('ignored-header', out)
        self.assertNotIn('bad-header', out)
        status, out = self.run_body(self.body(b'X-Test: \xc2\x85\r\nContent-Disposition: form-data; name="a"'))
        self.assertEqual(status, 1)
        self.assertIn('finding: error bad-header part: 1', out)
        self.assertNotIn('ignored-header', out)

    def test_duplicate_header_wins_over_bad_syntax(self):
        out = self.run_body(self.body(b'Content-Disposition: form-data; name="a"\r\nContent-Disposition: ???'))[1]
        self.assertIn('duplicate-header', out)
        self.assertNotIn('bad-header', out)

    def test_disposition_line_finding_order(self):
        out = self.run_body(self.body(b'Content-Disposition: form-data; filename="a/b"; filename*=x'))[1]
        self.assertLess(out.index('missing-name'), out.index('filename-star-used'))
        self.assertLess(out.index('filename-star-used'), out.index('filename-has-path'))

    def test_samples_are_lf_only(self):
        samples = Path(__file__).resolve().parent.parent / 'samples'
        self.assertEqual({p.name for p in samples.iterdir()}, {'clean-two-parts.txt', 'duplicate-boundary.txt'})
        for path in samples.iterdir():
            self.assertNotIn(b'\r', path.read_bytes())
