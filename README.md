# multipart-form-check

A saved multipart form can carry two boundary parameters, or a boundary value that hides a second boundary, so two readers keep different parts.

[![Checks](https://github.com/bde-labs/multipart-form-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/multipart-form-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen) ![MIT](https://img.shields.io/badge/license-MIT-blue)

## Quickstart

```sh
uvx --from git+https://github.com/bde-labs/multipart-form-check multipart-form-check inspect samples/clean-two-parts.txt
pipx install git+https://github.com/bde-labs/multipart-form-check
python3 -B -m multipart_form_check inspect samples/clean-two-parts.txt
```

Usage is `multipart-form-check [--json] boundary|inspect FILE`. A clean sample exits 0; the duplicate-boundary sample exits 1:

```text
$ python3 -B -m multipart_form_check inspect samples/duplicate-boundary.txt
strict: reject
code: duplicate-boundary-param
lenient-first: safe
lenient-last: malicious
lenient-after-empty: safe
finding: error duplicate-boundary-param
finding: error reader-disagreement
finding: error empty-body
```

## What it checks

It compares a strict boundary with three lenient columns and shows the parts a strict reader keeps. The lenient rules model two public advisory texts; they are not a reading of another project's source.

```sh
python3 -B -m multipart_form_check boundary samples/duplicate-boundary.txt
```

```text
strict: reject
code: duplicate-boundary-param
lenient-first: safe
lenient-last: malicious
lenient-after-empty: safe
finding: error duplicate-boundary-param
finding: error reader-disagreement
```

`inspect` prints each part a strict reader keeps. The saved sample uses LF, so the last line is the line-ending warning.

```sh
python3 -B -m multipart_form_check inspect samples/clean-two-parts.txt
```

```text
strict: AaB03x
lenient-first: AaB03x
lenient-last: AaB03x
lenient-after-empty: AaB03x
reader: strict
preamble-length: 0
part: 1
name: "_charset_"
filename: -
filename-kept: -
content-type: text/plain
charset: -
body-length: 10
body-sha256: 549729eabb158cda11e6b97ae18215cb8493ddfc36bc4e2de5bb7d3ae9502af2
body: "iso-8859-1"
part: 2
name: "field1"
filename: -
filename-kept: -
content-type: text/plain
charset: iso-8859-1
body-length: 5
body-sha256: 2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824
body: "hello"
epilogue-length: 0
finding: warning bare-lf-line-ending
```

## Scope and non-goals

This is a report-only tool, not a firewall. It does not parse top-level `multipart/mixed` beyond rejecting it as `not-form-data`, nested `multipart/mixed`, `multipart/byteranges`, mail, or `application/x-www-form-urlencoded`. It does not handle encoded-words, quoted-printable decoding, codec lookup, file-content scanning, writing parts out, or network calls.

## Contributing

Issues, fixtures, and pull requests are welcome.

Report bugs or request checks at https://github.com/bde-labs/multipart-form-check/issues. Ask questions and share fixtures at https://github.com/bde-labs/multipart-form-check/discussions.
