"""Command-line interface for saved multipart headers."""

import runpy
import json
import sys

from . import header

_USAGE = 'multipart-form-check: usage: [--json] boundary|inspect FILE\n'


def _open(path):
    with open(path, 'rb') as source:
        return source.read(65537)


def main(argv=None, stdout=None, stderr=None, opener=None):
    if argv is None:
        argv = sys.argv
    if stdout is None:
        stdout = sys.stdout
    if stderr is None:
        stderr = sys.stderr
    if opener is None:
        opener = _open
    json_output = len(argv) == 4 and argv[1] == '--json' and argv[2] in ('boundary', 'inspect')
    if not json_output and not (len(argv) == 3 and argv[1] in ('boundary', 'inspect')):
        stderr.write(_USAGE)
        return 2
    try:
        data = opener(argv[-1])
    except (OSError, RecursionError):
        stderr.write('multipart-form-check: unreadable\n')
        return 2
    if not isinstance(data, bytes):
        stderr.write('multipart-form-check: unreadable\n')
        return 2
    if not data and argv[-2] == 'inspect':
        stderr.write(_USAGE)
        return 2
    if len(data) > 65536:
        stderr.write('multipart-form-check: too-large\n')
        return 2
    first, separator, rest = data.partition(b'\n')
    if first.endswith(b'\r'):
        first = first[:-1]
    if (not separator or len(first) > 2048 or not first.lower().startswith(b'content-type:')
            or not (rest.startswith(b'\n') or rest.startswith(b'\r\n'))):
        stderr.write('multipart-form-check: bad-file\n')
        return 2
    try:
        line = first.decode('ascii')
    except UnicodeDecodeError:
        stderr.write('multipart-form-check: bad-file\n')
        return 2
    value = line[len('Content-Type:'):].lstrip(' \t')
    strict, code = header.strict_boundary(value)
    first_value, last_value, after_empty = header.lenient_boundaries(value)
    findings = []
    if code:
        findings.append({'severity': 'error', 'code': code, 'part': None})
    columns = (first_value, last_value, after_empty)
    if ((strict is not None and any(item != strict for item in columns)) or
            (code and code != 'not-form-data' and any(columns))):
        findings.append({'severity': 'error', 'code': 'reader-disagreement', 'part': None})
    inspect = argv[-2] == 'inspect'
    readers = []
    strict_findings = []
    if inspect and code != 'not-form-data':
        body = rest[2:] if rest.startswith(b'\r\n') else rest[1:]
        if not body:
            strict_findings.append({'severity': 'error', 'code': 'empty-body', 'part': None})
        else:
            for name, boundary in zip(('strict', 'lenient-first', 'lenient-last', 'lenient-after-empty'),
                                      (strict, *columns)):
                if not boundary or (name != 'strict' and boundary == strict):
                    continue
                if not header._legal_boundary(boundary):
                    readers.append({'reader': name, 'parts': None, 'preamble_length': None,
                                    'epilogue_length': None, 'reader_findings': []})
                    continue
                split = runpy.run_module(__package__ + '.framing')['split'](body, boundary)
                issues = split.pop('findings')
                if name == 'strict':
                    strict_findings.extend(issues)
                if issues or split['parts'] or split['preamble_length'] or split['epilogue_length']:
                    readers.append({'reader': name, **split,
                                    'reader_findings': issues if name != 'strict' else []})
    if json_output:
        result = {'strict': strict, 'code': code, 'lenient_first': first_value,
                  'lenient_last': last_value, 'lenient_after_empty': after_empty,
                  'findings': findings}
        result['findings'] += strict_findings
        if inspect:
            result['readers'] = readers
        stdout.write(json.dumps(result, ensure_ascii=True, separators=(',', ':')) + '\n')
    else:
        stdout.write('strict: ' + (strict if strict is not None else 'reject') + '\n')
        if code:
            stdout.write('code: ' + code + '\n')
        for label, item in zip(('lenient-first', 'lenient-last', 'lenient-after-empty'), columns):
            stdout.write(label + ': ' + (item if item else 'empty') + '\n')
        def print_finding(label, item):
            suffix = ' part: ' + str(item['part']) if item['part'] is not None else ''
            stdout.write(label + ': ' + item['severity'] + ' ' + item['code'] + suffix + '\n')
        for item in findings:
            print_finding('finding', item)
        for reader in readers:
            stdout.write('reader: ' + reader['reader'] + '\n')
            if reader['parts'] is None:
                stdout.write('parts: reject\n')
                continue
            stdout.write('preamble-length: ' + str(reader['preamble_length']) + '\n')
            for part in reader['parts']:
                for key, value in part.items():
                    if key == 'body' and value is None:
                        continue
                    if key in ('name', 'filename', 'filename_kept', 'body') and value is not None:
                        value = json.dumps(value, ensure_ascii=True)
                    elif value is None:
                        value = '-'
                    stdout.write(key.replace('_', '-') + ': ' + str(value) + '\n')
            stdout.write('epilogue-length: ' + str(reader['epilogue_length']) + '\n')
            for item in reader['reader_findings']:
                print_finding('reader-finding', item)
        for item in strict_findings:
            print_finding('finding', item)
    return 1 if any(item['severity'] == 'error' for item in findings + strict_findings) else 0
