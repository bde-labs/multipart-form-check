"""Parse part headers and report opaque part bodies."""

from __future__ import annotations

import hashlib
import re
from typing import TypedDict

from .header import TCHARS

CHARSET = re.compile(r'^[A-Za-z0-9_.:-]{1,40}$')


class Finding(TypedDict):
    severity: str
    code: str
    part: int | None


class Part(TypedDict):
    part: int
    name: str | None
    filename: str | None
    filename_kept: str | None
    content_type: str
    charset: str | None
    body_length: int
    body_sha256: str
    body: str | None


def finding(code: str, part: int | None, severity: str = 'error') -> Finding:
    return {'severity': severity, 'code': code, 'part': part}


def parameters(value: str) -> tuple[str, dict[str, str]] | None:
    """Parse a token and its semicolon parameters, or return None."""
    pos = 0
    while pos < len(value) and value[pos] in TCHARS + '/':
        pos += 1
    base = value[:pos]
    if not base:
        return None
    params = {}
    count = 0
    while pos < len(value):
        while pos < len(value) and value[pos] in ' \t':
            pos += 1
        if pos == len(value):
            break
        if value[pos] != ';':
            return None
        pos += 1
        while pos < len(value) and value[pos] in ' \t':
            pos += 1
        start = pos
        while pos < len(value) and value[pos] in TCHARS:
            pos += 1
        name = value[start:pos].lower()
        if not name or pos >= len(value) or value[pos] != '=':
            return None
        pos += 1
        result = ''
        if pos < len(value) and value[pos] == '"':
            pos += 1
            while pos < len(value) and value[pos] != '"':
                if value[pos] == '\\':
                    pos += 1
                    if pos == len(value):
                        return None
                result += value[pos]
                pos += 1
            if pos == len(value):
                return None
            pos += 1
            if len(result.encode('utf-8')) > 200:
                return None
        else:
            start = pos
            while pos < len(value) and value[pos] in TCHARS:
                pos += 1
            result = value[start:pos]
            if not result:
                return None
        count += 1
        if count > 8 or (name in ('name', 'filename') and len(result.encode('utf-8')) > 200):
            return None
        params.setdefault(name, result)
    return base, params


def parse(segment: bytes, ending: bytes, number: int, next_open: bool,
          default_charset: str | None, names: set[str]) -> tuple[Part, list[Finding], str | None]:
    lines = segment.split(ending)
    try:
        blank = lines.index(b'')
    except ValueError:
        blank = None
    issues = []
    headers = lines[:blank] if blank is not None else lines
    if segment == b'':
        headers = []
    body = ending.join(lines[blank + 1:]) if blank is not None else b''
    if blank is None and headers:
        issues.append(finding('bad-header', number))
    seen = set()
    disposition = None
    disposition_present = False
    content_type = 'text/plain'
    charset = None
    charset_bad = False
    ignored = False
    for index, raw in enumerate(headers):
        if index == 16:
            issues.append(finding('bad-header', number))
            break
        if raw.partition(b':')[0].lower() == b'content-disposition' and b':' in raw:
            disposition_present = True
        try:
            line = raw.decode('utf-8')
        except UnicodeDecodeError:
            issues.append(finding('bad-header', number))
            continue
        if (len(raw) > 512 or any(ord(c) < 32 and c != '\t' or 127 <= ord(c) <= 159 for c in line)
                or ':' not in line):
            issues.append(finding('bad-header', number))
            continue
        key, value = line.split(':', 1)
        if not key or any(c not in TCHARS for c in key):
            issues.append(finding('bad-header', number))
            continue
        key = key.lower()
        if key not in ('content-disposition', 'content-type', 'content-transfer-encoding'):
            if not ignored:
                issues.append(finding('ignored-header', number, 'warning'))
                ignored = True
            continue
        if key in seen:
            issues.append(finding('duplicate-header', number))
            continue
        seen.add(key)
        value = value.strip(' \t')
        if key == 'content-transfer-encoding':
            if not value or any(c not in TCHARS for c in value):
                issues.append(finding('bad-header', number))
            else:
                issues.append(finding('content-transfer-encoding-sent', number, 'warning'))
            continue
        parsed = parameters(value)
        if parsed is None:
            issues.append(finding('bad-header', number))
            if key == 'content-type':
                charset_bad = True
            continue
        base, params = parsed
        if key == 'content-disposition':
            disposition = (base, params)
            if base.lower() != 'form-data':
                issues.append(finding('bad-disposition', number))
            elif not params.get('name'):
                issues.append(finding('missing-name', number))
            if 'filename*' in params:
                issues.append(finding('filename-star-used', number, 'warning'))
            if '/' in params.get('filename', '') or '\\' in params.get('filename', ''):
                issues.append(finding('filename-has-path', number, 'warning'))
        else:
            pieces = base.split('/')
            if len(pieces) != 2 or not all(pieces):
                issues.append(finding('bad-header', number))
                charset_bad = True
                continue
            content_type = base.lower()
            if content_type == 'multipart/mixed':
                issues.append(finding('nested-multipart-mixed', number, 'warning'))
            if 'charset' in params:
                if CHARSET.fullmatch(params['charset']):
                    charset = params['charset']
                else:
                    issues.append(finding('bad-header', number))
                    charset_bad = True
    if disposition is None and not disposition_present:
        issues.append(finding('missing-name', number))
    params = disposition[1] if disposition else {}
    name = params.get('name')
    filename = params.get('filename')
    kept = re.split(r'[/\\]', filename)[-1] if filename is not None else None
    if name is not None:
        if name in names:
            issues.append(finding('duplicate-name', number, 'info'))
        names.add(name)
    if charset is None and not charset_bad and content_type == 'text/plain' and name != '_charset_':
        charset = default_charset
    if name == '_charset_':
        try:
            candidate = body.decode('ascii')
        except UnicodeDecodeError:
            candidate = ''
        if CHARSET.fullmatch(candidate):
            default_charset = candidate
        else:
            issues.append(finding('bad-charset-field', number))
    display = body.decode('ascii') if len(body) <= 40 and all(32 <= b <= 126 for b in body) else None
    part = {'part': number, 'name': name, 'filename': filename, 'filename_kept': kept,
            'content_type': content_type, 'charset': charset, 'body_length': len(body),
            'body_sha256': hashlib.sha256(body).hexdigest(), 'body': display}
    return part, issues, default_charset
