"""Parse a Content-Type value and compare boundary readers."""

TCHARS = "!#$%&'*+-.^_`|~0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
BCHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz '()+_,-./:=?"


def _unclosed_quote(value):
    quoted = False
    slashes = 0
    for char in value:
        if char == '"' and slashes % 2 == 0:
            quoted = not quoted
        if char == "\\":
            slashes += 1
        else:
            slashes = 0
    return quoted


def _legal_boundary(value):
    return 1 <= len(value) <= 70 and all(c in BCHARS for c in value) and value[-1] != ' '


def strict_boundary(value):
    """Return (boundary, code), with exactly one populated."""
    if _unclosed_quote(value):
        return None, 'unterminated-quote'
    length = len(value)
    pos = 0

    def token(index):
        start = index
        while index < length and value[index] in TCHARS:
            index += 1
        return index if index > start else -1

    end = token(pos)
    if end < 0 or end >= length or value[end] != '/':
        return None, 'bad-boundary-char'
    subtype = token(end + 1)
    if subtype < 0:
        return None, 'bad-boundary-char'
    if value[:subtype].lower() != 'multipart/form-data':
        return None, 'not-form-data'
    pos = subtype
    boundaries = []
    count = 0
    failed = False
    while pos < length:
        while pos < length and value[pos] in ' \t':
            pos += 1
        if pos == length:
            failed = True
            break
        if value[pos] != ';':
            failed = True
            break
        pos += 1
        while pos < length and value[pos] in ' \t':
            pos += 1
        start = pos
        pos = token(pos)
        if pos < 0 or pos >= length or value[pos] != '=':
            failed = True
            break
        name = value[start:pos].lower()
        pos += 1
        result = ''
        if pos < length and value[pos] == '"':
            pos += 1
            while pos < length and value[pos] != '"':
                char = value[pos]
                if char == '\\':
                    pos += 1
                    if pos >= length or not 33 <= ord(value[pos]) <= 126:
                        failed = True
                        break
                    char = value[pos]
                elif char != '\t' and not 32 <= ord(char) <= 126:
                    failed = True
                    break
                result += char
                pos += 1
            if failed or pos >= length or len(result) > 200:
                failed = True
                break
            pos += 1
        else:
            start = pos
            while pos < length and value[pos] in TCHARS:
                pos += 1
            result = value[start:pos]
            # Preserve whitespace at the end of an unquoted boundary value.
            if name == 'boundary' and pos < length and value[pos] in ' \t':
                end = pos
                while end < length and value[end] in ' \t':
                    end += 1
                if end == length:
                    result += value[pos:end]
                    pos = end
        end = pos
        while end < length and value[end] in ' \t':
            end += 1
        if (pos < length and (end == length or value[end] != ';')) or count >= 8:
            failed = True
            break
        count += 1
        if name == 'boundary':
            boundaries.append(result)
    if failed:
        return None, 'duplicate-boundary-param' if len(boundaries) >= 2 else 'bad-boundary-char'
    if len(boundaries) >= 2:
        return None, 'duplicate-boundary-param'
    if not boundaries:
        return None, 'no-boundary'
    boundary = boundaries[0]
    if 'boundary=' in boundary.lower() and not _legal_boundary(boundary):
        return None, 'duplicate-boundary-param'
    if len(boundary) > 70:
        return None, 'boundary-too-long'
    if not boundary or any(char not in BCHARS for char in boundary):
        return None, 'bad-boundary-char'
    if boundary[-1] == ' ':
        return None, 'boundary-trailing-space'
    return boundary, None


def lenient_boundaries(value):
    hits = []
    lowered = value.lower()
    pos = 0
    while True:
        match = lowered.find('boundary=', pos)
        if match < 0:
            break
        pos = match + len('boundary=')
        start = pos + (pos < len(value) and value[pos] == '"')
        end = start
        while end < len(value) and value[end] not in '";,':
            end += 1
        hits.append(value[start:end])
    first = hits[0] if hits else ''
    last = hits[-1] if hits else ''
    after_empty = hits[1] if not first and len(hits) > 1 else first
    return first, last, after_empty
