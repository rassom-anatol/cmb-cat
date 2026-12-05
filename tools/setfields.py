#!/usr/bin/env python3
"""Set symbol property fields on a placed KiCad symbol, scoped to one Reference.

Scoped deliberately: a naive search-and-replace across a .kicad_sch will hit
cached lib_symbols and other symbols that share pin numbers or values.
"""
import re

def balanced(t, s):
    d = 0
    for j, ch in enumerate(t[s:], s):
        if ch == '(': d += 1
        elif ch == ')':
            d -= 1
            if d == 0: return j + 1
    raise ValueError("unbalanced")

def sym_block(t, ref):
    """(start, end) of the single PLACED symbol carrying this Reference."""
    out = []
    for m in re.finditer(r'\(property "Reference" "%s"' % re.escape(ref), t):
        s = t.rfind('(symbol', 0, m.start()); e = balanced(t, s)
        if '(uuid' in t[s:e] and '(lib_id' in t[s:e]:
            out.append((s, e))
    if len(out) != 1:
        raise AssertionError(f"{ref}: matched {len(out)} placed symbols, expected 1")
    return out[0]

_TMPL = ('\t\t(property "{n}" "{v}"\n\t\t\t(at 0 0 0)\n\t\t\t(hide yes)\n'
         '\t\t\t(show_name no)\n\t\t\t(do_not_autoplace no)\n\t\t\t(effects\n'
         '\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n')

def set_field(blk, name, val):
    m = re.search(r'\(property "%s" "([^"]*)"' % re.escape(name), blk)
    if m:
        return blk[:m.start()] + f'(property "{name}" "{val}"' + blk[m.end():]
    k = blk.find('(property "Datasheet"')
    if k < 0: k = blk.find('(property "Footprint"')
    e = balanced(blk, k)
    return blk[:e] + '\n' + _TMPL.format(n=name, v=val).rstrip('\n') + blk[e:]

def apply(fname, ref, fields):
    t = open(fname).read()
    s, e = sym_block(t, ref)
    blk = t[s:e]
    for n, v in fields.items():
        blk = set_field(blk, n, v)
    open(fname, 'w').write(t[:s] + blk + t[e:])
