import io
import unittest

from multipart_form_check import cli


class HeaderTests(unittest.TestCase):
    def run_header(self, value, args=None, body=b''):
        data = b'Content-Type: ' + value.encode('ascii') + b'\r\n\r\n' + body
        return self.run_cli(args or ['tool', 'boundary', 'file'], lambda path: data)

    def run_cli(self, args, opener):
        out, err = io.StringIO(), io.StringIO()
        status = cli.main(args, out, err, opener)
        return status, out.getvalue(), err.getvalue()

    def expect(self, value, strict, code, columns, disagreement=False):
        status, out, err = self.run_header(value)
        lines = ['strict: ' + (strict if strict is not None else 'reject')]
        if code:
            lines.append('code: ' + code)
        for label, column in zip(('lenient-first', 'lenient-last', 'lenient-after-empty'), columns):
            lines.append(label + ': ' + (column or 'empty'))
        if code:
            lines.append('finding: error ' + code)
        if disagreement:
            lines.append('finding: error reader-disagreement')
        self.assertEqual((status, out, err), (int(bool(code or disagreement)), '\n'.join(lines) + '\n', ''))

    def test_quoted_colon_accepted(self):
        value = 'gc0pJq0M:08jU534c0p'
        self.expect('multipart/form-data; boundary="' + value + '"', value, None, (value,) * 3)

    def test_bare_colon_is_bad_boundary_char_and_disagrees(self):
        value = 'gc0pJq0M:08jU534c0p'
        self.expect('multipart/form-data; boundary=' + value, None, 'bad-boundary-char', (value,) * 3, True)

    def test_duplicate_two_params(self):
        self.expect('multipart/form-data; boundary=safe; boundary=malicious', None, 'duplicate-boundary-param', ('safe', 'malicious', 'safe'), True)
        for second, last in (('b:bad', 'b:bad'), ('"b":bad', 'b')):
            self.expect('multipart/form-data; boundary=a; boundary=' + second, None, 'bad-boundary-char', ('a', last, 'a'), True)
        self.expect('multipart/form-data; boundary=a; boundary=b; x=bad:char', None, 'duplicate-boundary-param', ('a', 'b', 'a'), True)

    def test_empty_then_second_is_duplicate(self):
        self.expect('multipart/form-data; boundary=; boundary=AaB03x', None, 'duplicate-boundary-param', ('', 'AaB03x', 'AaB03x'), True)

    def test_quoted_illegal_hidden_boundary(self):
        self.expect('multipart/form-data; boundary=";boundary=AaB03x"', None, 'duplicate-boundary-param', ('', 'AaB03x', 'AaB03x'), True)

    def test_quoted_pair_unescaped_hidden_boundary(self):
        self.expect('multipart/form-data; boundary=";boundary\\=AaB03x"', None, 'duplicate-boundary-param', ('', '', ''))

    def test_quoted_legal_boundary_equals_disagrees(self):
        self.expect('multipart/form-data; boundary="boundary=abc"', 'boundary=abc', None, ('boundary=abc', 'abc', 'boundary=abc'), True)

    def test_missing_boundary(self):
        self.expect('multipart/form-data; charset=utf-8', None, 'no-boundary', ('', '', ''))

    def test_empty_boundary_is_bad_boundary_char_only(self):
        self.expect('multipart/form-data; boundary=', None, 'bad-boundary-char', ('', '', ''))

    def test_boundary_too_long_wins_over_bad_char(self):
        value = 'a' * 70 + ':'
        self.expect('multipart/form-data; boundary="' + value + '"', None, 'boundary-too-long', (value,) * 3, True)

    def test_bad_boundary_char(self):
        self.expect('multipart/form-data; boundary="abc@"', None, 'bad-boundary-char', ('abc@',) * 3, True)

    def test_trailing_space(self):
        self.expect('multipart/form-data; boundary=abc ', None, 'boundary-trailing-space', ('abc ',) * 3, True)

    def test_trailing_htab_is_bad_boundary_char(self):
        self.expect('multipart/form-data; boundary=\t', None, 'bad-boundary-char', ('\t',) * 3, True)

    def test_not_form_data_code_and_no_disagreement(self):
        self.expect('text/plain; boundary=abc', None, 'not-form-data', ('abc',) * 3)

    def test_not_form_data_wins_over_later_duplicate(self):
        self.expect('multipart/mixed; boundary=a; boundary=b; bad:param', None, 'not-form-data', ('a', 'b', 'a'))

    def test_unterminated_quote_wins(self):
        self.expect('text/plain; boundary="abc', None, 'unterminated-quote', ('abc',) * 3, True)

    def test_unclosed_quote_wins_over_length_and_earlier_bad_byte(self):
        value = 'a' * 201
        self.expect('multipart/form-data; bad:param; boundary="' + value, None, 'unterminated-quote', (value,) * 3, True)

    def test_nine_params_are_bad_boundary_char(self):
        self.expect('multipart/form-data' + '; x=a' * 9, None, 'bad-boundary-char', ('', '', ''))

    def test_quoted_201_is_bad_boundary_char(self):
        value = 'a' * 201
        self.expect('multipart/form-data; boundary="' + value + '"', None, 'bad-boundary-char', (value,) * 3, True)

    def test_space_around_equals_is_bad_boundary_char(self):
        self.expect('multipart/form-data; boundary =abc', None, 'bad-boundary-char', ('', '', ''))

    def test_json_boundary_exact(self):
        status, out, err = self.run_header('multipart/form-data; boundary=safe; boundary=malicious', ['tool', '--json', 'boundary', 'file'])
        self.assertEqual((status, out, err), (1, '{"strict":null,"code":"duplicate-boundary-param","lenient_first":"safe","lenient_last":"malicious","lenient_after_empty":"safe","findings":[{"severity":"error","code":"duplicate-boundary-param","part":null},{"severity":"error","code":"reader-disagreement","part":null}]}\n', ''))

    def test_json_flag_after_command_is_usage(self):
        for args in (['tool', 'boundary', '--json', 'file'], ['tool', 'inspect', 'file'], ['tool', '--json', 'inspect', 'file'], ['tool', '-h'], ['tool', 'boundary'], ['tool', 'boundary', 'file', 'extra']):
            self.assertEqual(self.run_cli(args, lambda path: b''), (2, '', 'multipart-form-check: usage: [--json] boundary|inspect FILE\n'))

    def test_exit_bad_file(self):
        for data in (b'', b'Content-Type: a\nbody', b'Other: x\n\n', b'Content-Type: \xff\n\n', b'Content-Type: ' + b'a' * 2048 + b'\n\n'):
            self.assertEqual(self.run_cli(['tool', 'boundary', 'file'], lambda path: data), (2, '', 'multipart-form-check: bad-file\n'))

    def test_exit_unreadable_oserror(self):
        def fail(path):
            raise OSError()
        for opener in (fail, lambda path: 'not bytes'):
            self.assertEqual(self.run_cli(['tool', 'boundary', 'file'], opener), (2, '', 'multipart-form-check: unreadable\n'))

    def test_exit_unreadable_recursion(self):
        def fail(path):
            raise RecursionError()
        self.assertEqual(self.run_cli(['tool', 'boundary', 'file'], fail), (2, '', 'multipart-form-check: unreadable\n'))

    def test_exit_too_large(self):
        self.assertEqual(self.run_cli(['tool', 'boundary', 'file'], lambda path: b'x' * 65537), (2, '', 'multipart-form-check: too-large\n'))

    def test_boundary_ignores_body(self):
        status, out, err = self.run_header('multipart/form-data; boundary=abc', body=b'invalid framing')
        self.assertEqual((status, out, err), (0, 'strict: abc\nlenient-first: abc\nlenient-last: abc\nlenient-after-empty: abc\n', ''))
