"""Split a saved body at complete delimiter lines."""

from __future__ import annotations

from typing import TypedDict

from .parts import Finding, Part, finding, parse


class Split(TypedDict):
    parts: list[Part]
    preamble_length: int
    epilogue_length: int
    findings: list[Finding]


def _framing_line_has_bare_break(body: bytes, boundary: str) -> bool:
    """Return whether a preamble, delimiter, or header line has a bare CR or LF.

    Part payloads and the epilogue keep those bytes. A CRLF body is split on
    CRLF, so a bare break is a CR or LF left inside one of those lines.
    """
    prefix = b'--' + boundary.encode('ascii')
    phase = 'preamble'
    opened = False
    for content in body.split(b'\r\n'):
        bare = b'\r' in content or b'\n' in content
        suffix = content[len(prefix):] if content.startswith(prefix) else None
        is_open = suffix is not None and suffix.strip(b' \t') == b''
        is_close = (suffix is not None and suffix.startswith(b'--') and
                    suffix[2:].strip(b' \t') == b'')
        if phase == 'epilogue':
            continue
        if phase == 'body':
            if not (is_open or is_close):
                continue
            if bare:
                return True
            phase = 'epilogue' if is_close else 'headers'
            opened = True
            continue
        if bare:
            return True
        if is_open:
            opened = True
            phase = 'headers'
        elif is_close and opened:
            phase = 'epilogue'
        elif phase == 'headers' and content == b'':
            phase = 'body'
    return False


def split(body: bytes, boundary: str) -> Split:
    findings = []
    result = {'parts': [], 'preamble_length': 0, 'epilogue_length': 0, 'findings': findings}
    if not body:
        findings.append(finding('empty-body', None))
        return result
    if b'\r' in body:
        if _framing_line_has_bare_break(body, boundary):
            findings.append(finding('bare-lf-line-ending', None))
            return result
        ending = b'\r\n'
        warn_lf = False
    else:
        ending = b'\n'
        warn_lf = True
    prefix = b'--' + boundary.encode('ascii')
    markers = []
    offset = 0
    collisions = []
    found_open = False
    opening_count = 0
    lines = body.split(ending)
    for index, content in enumerate(lines):
        line_length = len(content) + (len(ending) if index < len(lines) - 1 else 0)
        if content.startswith(prefix):
            suffix = content[len(prefix):]
            if suffix.strip(b' \t') == b'':
                markers.append((offset, offset + line_length, False))
                found_open = True
                opening_count += 1
                if opening_count == 33 and offset + line_length < len(body):
                    following = lines[index + 1]
                    close_suffix = following[len(prefix):] if following.startswith(prefix) else b''
                    if not (close_suffix.startswith(b'--') and
                            close_suffix[2:].strip(b' \t') == b''):
                        break
            elif suffix.startswith(b'--') and suffix[2:].strip(b' \t') == b'':
                markers.append((offset, offset + line_length, True))
                if found_open:
                    break
            else:
                collisions.append(offset)
        offset += line_length
    collision_reported = False

    def report_collision(before: int) -> None:
        nonlocal collision_reported
        if not collision_reported and collisions and collisions[0] < before:
            findings.append(finding('delimiter-prefix-collision', None, 'warning'))
            collision_reported = True
    opening = next((i for i, marker in enumerate(markers) if not marker[2]), None)
    if opening is None:
        result['preamble_length'] = len(body)
        report_collision(len(body) + 1)
        findings.append(finding('no-open-delimiter', None))
    else:
        result['preamble_length'] = markers[opening][0]
        report_collision(markers[opening][0])
        default_charset = None
        names = set()
        closed = False
        for i in range(opening, len(markers)):
            start, after, is_close = markers[i]
            if is_close:
                closed = True
                epilogue = body[after:]
                result['epilogue_length'] = len(epilogue)
                if b'content-disposition:' in epilogue.lower():
                    findings.append(finding('close-before-last-part', None, 'warning'))
                break
            if after >= len(body):
                continue
            next_marker = markers[i + 1] if i + 1 < len(markers) else None
            end = next_marker[0] if next_marker else len(body)
            segment = body[after:end]
            # An opening line that sits on the close line is not a part.
            # A blank header section before that close line is an empty part.
            if segment == b'' and next_marker and next_marker[2]:
                continue
            if next_marker and segment.endswith(ending):
                segment = segment[:-len(ending)]
            if len(result['parts']) == 32:
                findings.append(finding('too-many-parts', None))
                closed = True
                break
            part, issues, default_charset = parse(segment, ending, len(result['parts']) + 1,
                                                   bool(next_marker and not next_marker[2]),
                                                   default_charset, names)
            result['parts'].append(part)
            findings.extend(issues)
            report_collision(end)
        if not closed:
            findings.append(finding('missing-close-delimiter', None))
    if warn_lf:
        findings.append(finding('bare-lf-line-ending', None, 'warning'))
    return result
