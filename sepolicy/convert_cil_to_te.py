#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Convert the stock CIL to vendor.te

import argparse
import os
import sys


class CilError(Exception):
    pass


def parse_cil(text):
    """Return the top-level s-expressions as nested lists of atoms."""
    stack = []
    top = []
    i = 0
    n = len(text)
    line = 1
    while i < n:
        c = text[i]
        if c == '\n':
            line += 1
            i += 1
            continue
        if c == ';':
            j = text.find('\n', i)
            i = n if j < 0 else j
            continue
        if c == '(':
            expr = []
            if stack:
                stack[-1].append(expr)
            else:
                top.append(expr)
            stack.append(expr)
            i += 1
            continue
        if c == ')':
            if not stack:
                raise CilError('unbalanced ) at line %d' % line)
            stack.pop()
            i += 1
            continue
        if c.isspace():
            i += 1
            continue
        if c == '"':
            j = i + 1
            buf = []
            while j < n:
                if text[j] == '\\' and j + 1 < n:
                    buf.append(text[j:j + 2])
                    j += 2
                    continue
                if text[j] == '"':
                    break
                if text[j] == '\n':
                    raise CilError('newline in string at line %d' % line)
                buf.append(text[j])
                j += 1
            if j >= n or text[j] != '"':
                raise CilError('unterminated string at line %d' % line)
            if not stack:
                raise CilError('string outside expression at line %d' % line)
            stack[-1].append('"' + ''.join(buf) + '"')
            i = j + 1
            continue
        j = i
        while j < n and not text[j].isspace() and text[j] not in '();':
            j += 1
        if j == i:
            raise CilError('unexpected %r at line %d' % (c, line))
        if not stack:
            raise CilError('atom outside expression at line %d' % line)
        stack[-1].append(text[i:j])
        i = j
    if stack:
        raise CilError('unbalanced (')
    return top


def head(expr):
    return expr[0] if expr and isinstance(expr[0], str) else ''


def atoms(expr):
    return [x for x in expr[1:] if isinstance(x, str)]


def flatten_names(expr, out):
    for item in expr:
        if isinstance(item, str):
            if item in ('and', 'or', 'not', 'xor', 'range'):
                raise CilError('nested set operator %r' % item)
            out.append(item)
        elif isinstance(item, list):
            flatten_names(item, out)
        else:
            raise CilError('unexpected node %r' % (item,))


SUPPORTED = ('allow', 'auditallow', 'dontaudit', 'allowx', 'neverallow',
             'type', 'typealias', 'typealiasactual', 'typeattribute',
             'typeattributeset', 'roletype', 'typetransition', 'genfscon')


class Converter(object):

    PASSES = (
        ('typeattribute',),
        ('type',),
        ('typeattributeset',),
        ('allow', 'auditallow', 'dontaudit', 'neverallow', 'allowx',
         'typetransition', 'genfscon', 'roletype', 'typealias',
         'typealiasactual'),
    )

    def __init__(self, aosp_types, aosp_attrs, visible, suffix):
        self.aosp_types = set(aosp_types)
        self.aosp_attrs = set(aosp_attrs)
        self.platform_names = self.aosp_types | self.aosp_attrs
        self.visible = set(visible) if visible else set()
        self.filter_visibility = bool(visible)
        self.suffix = suffix
        self.aliases = {}
        self.declared = set()
        self.attributes = set()
        self.masks = {}
        self.mask_names = set()
        self.counts = {}
        self.skipped = {}
        self.unknown = set()
        self.visible_unversioned = set()

    def count(self, key):
        self.counts[key] = self.counts.get(key, 0) + 1

    def skip(self, key, name=None):
        self.skipped.setdefault(key, []).append(name)

    def expand(self, name):
        seen = set()
        while name in self.aliases and name not in seen:
            seen.add(name)
            name = self.aliases[name]
        return name

    def name(self, atom):
        if not isinstance(atom, str):
            raise CilError('expected a name, got %r' % (atom,))
        value = self.expand(atom)
        if value.startswith('"') and value.endswith('"'):
            return value
        if self.suffix and value.endswith(self.suffix):
            value = value[:-len(self.suffix)]
        return value

    def is_visible(self, name):
        if name in self.declared or name in self.attributes:
            return True
        if self.filter_visibility:
            return name in self.visible or name in self.visible_unversioned
        return True

    def collect(self, stmts):
        for e in stmts:
            kind = head(e)
            if kind == 'typealiasactual':
                a = atoms(e)
                if len(a) != 2:
                    raise CilError('typealiasactual needs 2 arguments: %r' % (e,))
                self.aliases[a[0]] = a[1]
        for e in stmts:
            kind = head(e)
            if kind == 'type':
                a = atoms(e)
                if len(a) != 1:
                    raise CilError('type needs 1 argument: %r' % (e,))
                self.declared.add(self.name(a[0]))
            elif kind == 'typeattribute':
                a = atoms(e)
                if len(a) != 1:
                    raise CilError('typeattribute needs 1 argument: %r' % (e,))
                self.attributes.add(self.name(a[0]))
            elif kind == 'typeattributeset':
                if (len(e) == 3 and isinstance(e[2], list) and e[2]
                        and isinstance(e[2][0], list) and e[2][0]
                        and e[2][0][0] in ('and', 'or', 'not', 'xor', 'all')):
                    self.mask_names.add(self.name(e[1]))
        for e in stmts:
            if head(e) == 'typeattributeset' and self.name(e[1]) in self.mask_names:
                self.masks[self.expand(e[1])] = self.render_set(e[2][0])

    def load_platform(self, stmts):
        """Load platform-side masks and visible names from a platform CIL."""
        for e in stmts:
            kind = head(e)
            if kind == 'type':
                a = atoms(e)
                if len(a) == 1:
                    self.visible.add(self.name(a[0]))
            elif kind == 'typeattribute':
                a = atoms(e)
                if len(a) == 1:
                    self.visible.add(self.name(a[0]))
            elif kind == 'typeattributeset':
                if (len(e) == 3 and isinstance(e[2], list) and e[2]
                        and isinstance(e[2][0], list) and e[2][0]
                        and e[2][0][0] in ('and', 'or', 'not', 'xor', 'all')):
                    key = self.expand(e[1])
                    if key not in self.masks:
                        self.masks[key] = self.render_set(e[2][0])
                    self.visible.add(self.name(e[1]))

    def render_set(self, expr):
        """Render a CIL typeattributeset expression as a .te set."""
        if isinstance(expr, str):
            return [self.name(expr)]
        if not isinstance(expr, list) or not expr:
            raise CilError('bad set expression %r' % (expr,))
        if len(expr) == 1 and isinstance(expr[0], list):
            return self.render_set(expr[0])
        op = expr[0]
        if op == 'and' or op == 'or':
            if op == 'or':
                raise CilError('set operator "or" has no .te form')
            terms = []
            for item in expr[1:]:
                terms.extend(self.render_set(item))
            return terms
        if op == 'not':
            if len(expr) != 2:
                raise CilError('not needs 1 argument: %r' % (expr,))
            names = []
            flatten_names(expr[1], names)
            return ['-' + self.name(x) for x in names]
        if op == 'all':
            return []
        names = []
        flatten_names(expr, names)
        return [self.name(x) for x in names]

    def rule_set(self, name):
        value = self.expand(name)
        if value not in self.masks:
            if value.startswith('base_typeattr'):
                raise CilError('unresolved mask %s; the platform policy that '
                               'defines it is missing' % value)
            return self.name(value)
        terms = self.masks[value]
        if not any(not t.startswith('-') for t in terms):
            raise CilError('set %s has no positive term; .te cannot express it'
                           % value)
        return '{ %s }' % ' '.join(terms)

    def fmt_names(self, names):
        return ' { %s }' % ' '.join(names) if names else ''

    def xperm_values(self, items):
        values = []
        for item in items:
            if isinstance(item, str):
                values.append(item)
            elif isinstance(item, list):
                if len(item) == 3 and item[0] == 'range':
                    values.append('%s-%s' % (item[1], item[2]))
                else:
                    values.extend(self.xperm_values(item))
            else:
                raise CilError('bad xperm %r' % (item,))
        out = []
        for v in values:
            if v not in out:
                out.append(v)
        return out

    def fmt_xperms(self, items):
        out = self.xperm_values(items)
        if not out:
            raise CilError('allowx without xperm values')
        return ' { %s }' % ' '.join(out)

    def perms(self, expr, kind):
        """Return (class, perms) or (class, xperm kind, class, xperms)."""
        if len(expr) != 4:
            raise CilError('%s needs source, target and one class list: %r'
                           % (kind, expr))
        body = expr[3]
        if not isinstance(body, list) or not body:
            raise CilError('%s has no class list: %r' % (kind, expr))
        if kind == 'allowx':
            if len(body) != 3 or not isinstance(body[2], list):
                raise CilError('allowx needs (op class (xperms)): %r' % (body,))
            return body[0], body[1], body[2]
        if len(body) != 2 or not isinstance(body[1], list):
            raise CilError('%s needs (class (perms)): %r' % (kind, body))
        names = []
        flatten_names(body[1], names)
        return body[0], names

    def emit(self, stmts, out, genfs_out, keep_neverallow):
        for e in stmts:
            kind = head(e)
            if kind not in SUPPORTED:
                raise CilError('unsupported CIL statement %r' % (kind or e,))
        for group in self.PASSES:
            for e in stmts:
                if head(e) in group:
                    self.emit_one(e, out, genfs_out, keep_neverallow)
        return out

    def emit_one(self, e, out, genfs_out, keep_neverallow):
        kind = head(e)
        if kind == 'type':
            name = self.name(atoms(e)[0])
            if name in self.aosp_types:
                self.count('type:already-in-AOSP')
                return
            out.append('type %s;' % name)
            self.count('type')
        elif kind == 'typeattribute':
            name = self.name(atoms(e)[0])
            if name in self.mask_names:
                self.count('attribute:mask-dropped')
                return
            if name in self.aosp_attrs or name in self.aosp_types:
                self.count('attribute:already-in-AOSP')
                return
            out.append('attribute %s;' % name)
            self.count('attribute')
        elif kind == 'typeattributeset':
            self.emit_typeattributeset(e, out)
        elif kind == 'roletype':
            self.count('roletype:dropped')
        elif kind in ('allow', 'auditallow', 'dontaudit', 'neverallow'):
            self.emit_access(e, kind, out, keep_neverallow)
        elif kind == 'allowx':
            self.emit_allowx(e, out)
        elif kind == 'typetransition':
            self.emit_typetransition(e, out)
        elif kind == 'genfscon':
            self.emit_genfscon(e, out, genfs_out)
        elif kind in ('typealias', 'typealiasactual'):
            self.count(kind + ':expanded')

    def emit_typeattributeset(self, e, out):
        if len(e) != 3 or not isinstance(e[2], list):
            raise CilError('typeattributeset needs an attribute and a set: %r'
                           % (e,))
        attr = self.name(e[1])
        body = e[2]
        if attr in self.mask_names:
            if not (body and isinstance(body[0], list) and body[0]
                    and body[0][0] in ('and', 'or', 'not', 'xor', 'all')):
                raise CilError('mask %s without a set expression: %r'
                               % (attr, e))
            self.masks[attr] = self.render_set(body[0])
            self.count('typeattributeset:mask')
            return
        names = []
        flatten_names(body, names)
        if not self.attribute_is_real(attr):
            self.count('typeattributeset:not-visible')
            return
        emitted = 0
        for raw in names:
            member = self.name(raw)
            if self.platform_has(member, attr):
                self.count('membership:already-in-platform')
                continue
            if not self.is_visible(member):
                self.skip('membership:not-visible', '%s %s' % (member, attr))
                continue
            out.append('typeattribute %s %s;' % (member, attr))
            emitted += 1
        self.count('typeattributeset')
        if not emitted:
            self.skip('membership:empty', attr)

    def attribute_is_real(self, attr):
        if attr in self.declared or attr in self.attributes:
            return True
        if self.filter_visibility:
            return attr in self.visible or attr in self.visible_unversioned
        return True

    def platform_has(self, member, attr):
        """Return True when the platform policy already holds the membership."""
        return member in self.aosp_types and attr in self.platform_names

    def emit_access(self, e, kind, out, keep_neverallow):
        cls, perms = self.perms(e, kind)
        if kind == 'neverallow' and not keep_neverallow:
            self.count('neverallow:dropped')
            return
        src = self.rule_set(e[1])
        tgt = self.rule_set(e[2])
        out.append('%s %s %s:%s%s;' % (kind, src, tgt, self.name(cls),
                                       self.fmt_names(perms)))
        self.count(kind)

    def emit_allowx(self, e, out):
        op, cls, xperms = self.perms(e, 'allowx')
        src = self.rule_set(e[1])
        tgt = self.rule_set(e[2])
        out.append('allowxperm %s %s:%s %s%s;' % (
            src, tgt, self.name(cls), self.name(op), self.fmt_xperms(xperms)))
        self.count('allowxperm')

    def emit_typetransition(self, e, out):
        if len(e) < 5 or len(e) > 6:
            raise CilError('typetransition needs 4 or 5 arguments: %r' % (e,))
        src = self.rule_set(e[1])
        tgt = self.rule_set(e[2])
        cls = self.name(e[3])
        if len(e) == 5:
            new, fname = e[4], None
        else:
            fname, new = e[4], e[5]
            if not (fname.startswith('"') and fname.endswith('"')):
                raise CilError('named typetransition without a string: %r' % (e,))
        new = self.rule_set(new)
        line = 'type_transition %s %s:%s %s' % (src, tgt, cls, new)
        if fname is not None:
            line += ' %s' % fname
        out.append(line + ';')
        self.count('type_transition')

    def emit_genfscon(self, e, out, genfs_out):
        if len(e) != 4:
            raise CilError('genfscon needs fs, path and a context: %r' % (e,))
        fstype = self.name(e[1])
        path = e[2]
        ctx = e[3]
        if not isinstance(ctx, list) or len(ctx) != 4:
            raise CilError('bad genfscon context %r' % (ctx,))
        user, role, typ, rng = ctx
        line = 'genfscon %s %s %s:%s:%s' % (
            fstype, path, user, role, self.name(typ))
        if isinstance(rng, list) and rng:
            low = self.level(rng[0])
            high = self.level(rng[-1])
            line += ':' + (low if low == high else '%s-%s' % (low, high))
        if genfs_out is None:
            out.append(line + ';')
        else:
            genfs_out.append(line)
        self.count('genfscon')

    def level(self, expr):
        if isinstance(expr, str):
            return expr
        if not isinstance(expr, list) or not expr:
            raise CilError('bad MLS level %r' % (expr,))
        sens = expr[0]
        cats = []
        for item in expr[1:]:
            names = []
            flatten_names(item, names)
            cats.extend(names)
        if not cats:
            return sens
        return '%s:%s' % (sens, ','.join(cats))


def apply_drops(out, genfs_out, drops, conv):
    def keep(lines):
        kept = []
        for line in lines:
            norm = ' '.join(line.split())
            if norm in drops:
                drops.discard(norm)
                conv.count('drop')
                continue
            kept.append(line)
        return kept

    out = keep(out)
    if genfs_out is not None:
        genfs_out = keep(genfs_out)
    return out, genfs_out


def read_list(path, suffix=None):
    if not path:
        return []
    if not os.path.exists(path):
        raise SystemExit('missing input file: %s' % path)
    values = []
    with open(path) as fh:
        for line in fh:
            line = line.split('#', 1)[0].strip()
            if not line:
                continue
            if suffix and line.endswith(suffix):
                values.append(line[:-len(suffix)])
                continue
            values.append(line)
    return values


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cil')
    ap.add_argument('out')
    ap.add_argument('--types', default=None,
                    help='AOSP-provided type names, one per line')
    ap.add_argument('--attrs', default=None,
                    help='AOSP-provided attribute names, one per line')
    ap.add_argument('--visible', default=None,
                    help='names visible to the vendor policy build')
    ap.add_argument('--platform-cil', default=None,
                    help='platform CIL with the mask and name definitions')
    ap.add_argument('--strip-version-suffix', default=None,
                    help='suffix to strip from identifiers, e.g. _31_0')
    ap.add_argument('--genfs-contexts', default=None,
                    help='write genfscon lines to this context file')
    ap.add_argument('--drop', default=None,
                    help='statements to leave out, one per line')
    ap.add_argument('--keep-neverallow', action='store_true')
    args = ap.parse_args()

    aosp_types = read_list(args.types, args.strip_version_suffix)
    aosp_attrs = read_list(args.attrs, args.strip_version_suffix)
    visible = read_list(args.visible, args.strip_version_suffix)
    conv = Converter(aosp_types, aosp_attrs, visible,
                     args.strip_version_suffix)

    with open(args.cil, errors='replace') as fh:
        stmts = parse_cil(fh.read())

    conv.collect(stmts)
    if args.platform_cil:
        with open(args.platform_cil, errors='replace') as fh:
            platform = parse_cil(fh.read())
        conv.load_platform(platform)
        conv.filter_visibility = True
    if conv.suffix:
        conv.visible_unversioned = {
            v[:-len(conv.suffix)]
            for v in conv.visible if v.endswith(conv.suffix)}
    out = []
    genfs_out = [] if args.genfs_contexts else None
    try:
        conv.emit(stmts, out, genfs_out, args.keep_neverallow)
    except CilError as exc:
        raise SystemExit('%s: %s' % (args.cil, exc))

    drops = {' '.join(line.split()) for line in read_list(args.drop)}
    if drops:
        out, genfs_out = apply_drops(out, genfs_out, drops, conv)
        if drops:
            raise SystemExit('drop entries matched nothing: %s'
                             % ', '.join(sorted(drops)[:5]))

    header = ['# SPDX-License-Identifier: Apache-2.0',
              '# Vendor SELinux policy', '']
    with open(args.out, 'w') as fh:
        fh.write('\n'.join(header))
        fh.write('\n'.join(out))
        fh.write('\n')
    if args.genfs_contexts:
        with open(args.genfs_contexts, 'w') as fh:
            fh.write('\n'.join(genfs_out))
            fh.write('\n')

    print('wrote %s: %d lines' % (args.out, len(out)))
    if args.genfs_contexts:
        print('wrote %s: %d lines' % (args.genfs_contexts, len(genfs_out)))
    for k in sorted(conv.counts):
        print('  %-38s %d' % (k, conv.counts[k]))
    for k in sorted(conv.skipped):
        values = conv.skipped[k]
        print('  %-38s %d' % (k, len(values)))
        for value in values[:5]:
            print('    %s' % value)
    return 0


if __name__ == '__main__':
    sys.exit(main())
