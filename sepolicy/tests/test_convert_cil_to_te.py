#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Regression tests for the CIL to .te converter

import collections
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SEPOLICY = os.path.dirname(HERE)
sys.path.insert(0, SEPOLICY)

import convert_cil_to_te as cil

STOCK_CIL = os.environ.get('X663_STOCK_CIL', '')
PLATFORM_CIL = os.environ.get('X663_PLATFORM_CIL', '')


def convert(text, args=()):
    """Return the generated .te body for a CIL fragment."""
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 'in.cil')
        out = os.path.join(tmp, 'out.te')
        with open(src, 'w') as fh:
            fh.write(text)
        cmd = [sys.executable, os.path.join(SEPOLICY, 'convert_cil_to_te.py'),
               src, out] + list(args)
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise AssertionError(proc.stderr.strip() or proc.stdout.strip())
        with open(out) as fh:
            body = fh.read()
    return [line for line in body.splitlines()
            if line and not line.startswith('#')]


def one(text, args=()):
    lines = convert(text, args)
    if len(lines) != 1:
        raise AssertionError('expected one line, got %r' % (lines,))
    return lines[0]


MASK_AND = re.compile(
    r'^\(typeattributeset (\S+) \(\(and \(([^()]*)\) '
    r'\(\(not \(([^()]*)\)\)\)\)\)\)$')
MASK_NOT = re.compile(r'^\(typeattributeset (\S+) \(\(not \(([^()]*)\)\)\)\)$')


def mask_sets(text):
    """Return the mask definitions of a CIL as .te set strings."""
    masks = {}
    for raw in text.splitlines():
        match = MASK_AND.match(raw)
        if match:
            name, positive, negative = match.groups()
            terms = positive.split() + ['-' + n for n in negative.split()]
            masks[name] = '{ %s }' % ' '.join(terms)
            continue
        match = MASK_NOT.match(raw)
        if match:
            name, negative = match.groups()
            terms = ['-' + n for n in negative.split()]
            masks[name] = '{ %s }' % ' '.join(terms)
    return masks


def split_names(left):
    """Split the source and target of a rule, honouring set expressions."""
    if left.startswith('{'):
        end = left.index('}')
        return left[:end + 1], left[end + 1:].strip()
    if left.endswith('}'):
        start = left.rfind('{')
        return left[:start].strip(), left[start:].strip()
    parts = left.split()
    return parts[0], parts[1]


def split_rule(line):
    """Split a generated rule into source, target, class and permissions."""
    body = line.rstrip(';')
    keyword, rest = body.split(' ', 1)
    head, perms = rest.rsplit(' { ', 1)
    perms = perms[:-1]
    index = head.rfind(':')
    cls = head[index + 1:].split(' ')[0]
    src, tgt = split_names(head[:index].strip())
    return src, tgt, cls, perms


def split_xperm(line):
    """Split a generated allowxperm rule into its parts."""
    body = line.rstrip(';')
    keyword, rest = body.split(' ', 1)
    head, values = rest.rsplit(' { ', 1)
    values = values[:-1]
    index = head.rfind(':')
    cls = head[index + 1:].split(' ')[0]
    src, tgt = split_names(head[:index].strip())
    op = head[index + 1:].split(' ')[1]
    return src, tgt, cls, op, values


def platform_args():
    """Return the converter arguments for the stock policy."""
    args = ['--strip-version-suffix', '_31_0']
    if PLATFORM_CIL:
        args += ['--platform-cil', PLATFORM_CIL]
    return args


class ParserTest(unittest.TestCase):

    def test_nested_expression(self):
        stmts = cil.parse_cil('(allow a b (c (d e)))')
        self.assertEqual(len(stmts), 1)
        self.assertEqual(cil.head(stmts[0]), 'allow')
        self.assertEqual(stmts[0][3], ['c', ['d', 'e']])

    def test_quoted_string(self):
        stmts = cil.parse_cil('(typetransition a b anon_inode "[userfaultfd]" c)')
        self.assertEqual(stmts[0][4], '"[userfaultfd]"')

    def test_quoted_string_with_spaces(self):
        stmts = cil.parse_cil('(typetransition a b dir "two words" c)')
        self.assertEqual(stmts[0][4], '"two words"')

    def test_comment_is_dropped(self):
        text = '; a comment\n(allow a b (c (d))) ; trailing\n'
        stmts = cil.parse_cil(text)
        self.assertEqual(len(stmts), 1)

    def test_comment_inside_string_is_kept(self):
        stmts = cil.parse_cil('(typetransition a b dir "a;b" c)')
        self.assertEqual(stmts[0][4], '"a;b"')

    def test_unbalanced_open(self):
        self.assertRaises(cil.CilError, cil.parse_cil, '(allow a b')

    def test_unbalanced_close(self):
        self.assertRaises(cil.CilError, cil.parse_cil, 'allow a b)')

    def test_unterminated_string(self):
        self.assertRaises(cil.CilError, cil.parse_cil, '(allow a b "x)')

    def test_atom_outside_expression(self):
        self.assertRaises(cil.CilError, cil.parse_cil, 'allow a b')


class ConversionTest(unittest.TestCase):

    def test_allow(self):
        line = one('(allow init_31_0 hal_can_socketcan (process (transition)))')
        self.assertEqual(line,
                         'allow init_31_0 hal_can_socketcan:process { transition };')

    def test_allow_with_version_suffix(self):
        line = one('(allow init_31_0 hal_can_socketcan (process (transition)))',
                   ('--strip-version-suffix', '_31_0'))
        self.assertEqual(line,
                         'allow init hal_can_socketcan:process { transition };')

    def test_allow_multiple_permissions(self):
        line = one('(allow init hal (process (siginh rlimitinh)))')
        self.assertEqual(line,
                         'allow init hal:process { siginh rlimitinh };')

    def test_dontaudit(self):
        line = one('(dontaudit init hal (process (noatsecure)))')
        self.assertEqual(line,
                         'dontaudit init hal:process { noatsecure };')

    def test_allowx_with_one_ioctl(self):
        line = one('(allowx hal_can_socketcan self (ioctl udp_socket (0x8933)))')
        self.assertEqual(line,
                         'allowxperm hal_can_socketcan self:udp_socket ioctl '
                         '{ 0x8933 };')

    def test_allowx_with_range(self):
        line = one('(allowx hal_can_socketcan self '
                   '(ioctl can_socket (((range 0x8913 0x8914)))))')
        self.assertEqual(line,
                         'allowxperm hal_can_socketcan self:can_socket ioctl '
                         '{ 0x8913-0x8914 };')

    def test_allowx_with_literals_and_ranges(self):
        line = one('(allowx hal_can_socketcan usb_serial_device_31_0 '
                   '(ioctl chr_file (0x5401 0x5403 ((range 0x541e 0x541f)) '
                   '0x5423)))')
        self.assertEqual(line,
                         'allowxperm hal_can_socketcan usb_serial_device_31_0:'
                         'chr_file ioctl { 0x5401 0x5403 0x541e-0x541f 0x5423 };')

    def test_allowx_with_several_ranges(self):
        line = one('(allowx appdomain proc_ged (ioctl file '
                   '(((range 0x6700 0x6710)) ((range 0x6764 0x676b)) 0x67c8)))')
        self.assertEqual(line,
                         'allowxperm appdomain proc_ged:file ioctl '
                         '{ 0x6700-0x6710 0x6764-0x676b 0x67c8 };')

    def test_genfscon(self):
        line = one('(genfscon debugfs /debussy/vad_mode_switch '
                   '(u object_r debugfs_vad_mode_switch_file ((s0) (s0))))')
        self.assertEqual(line,
                         'genfscon debugfs /debussy/vad_mode_switch '
                         'u:object_r:debugfs_vad_mode_switch_file:s0;')

    def test_genfscon_with_mls_range(self):
        line = one('(genfscon proc /sys/kernel (u object_r sysfs '
                   '((s0) (s1))))')
        self.assertEqual(line,
                         'genfscon proc /sys/kernel u:object_r:sysfs:s0-s1;')

    def test_genfscon_with_categories(self):
        line = one('(genfscon proc /sys/kernel (u object_r sysfs '
                   '((s0 (c0 c1)) (s0 (c0 c1)))))')
        self.assertEqual(line,
                         'genfscon proc /sys/kernel u:object_r:sysfs:s0:c0,c1;')

    def test_drop_removes_the_listed_statement(self):
        text = ('(typetransition hal_wifi_supplicant_default wifi_data_file '
                'dir "sockets" wpa_socket)')
        with tempfile.TemporaryDirectory() as tmp:
            drop = os.path.join(tmp, 'drops.txt')
            with open(drop, 'w') as fh:
                fh.write('type_transition hal_wifi_supplicant_default '
                         'wifi_data_file:dir wpa_socket "sockets";\n')
            lines = convert(text, ('--drop', drop))
        self.assertEqual(lines, [])

    def test_unmatched_drop_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            drop = os.path.join(tmp, 'drops.txt')
            with open(drop, 'w') as fh:
                fh.write('type_transition hal_wifi_supplicant_default '
                         'wifi_data_file:dir no_such_type "sockets";\n')
            with self.assertRaises(AssertionError):
                convert('(allow a b (file (read)))', ('--drop', drop))

    def test_named_typetransition(self):
        line = one('(typetransition sensorhub_app sensorhub_app anon_inode '
                   '"[userfaultfd]" sensorhub_app_userfaultfd)')
        self.assertEqual(line,
                         'type_transition sensorhub_app sensorhub_app:anon_inode '
                         'sensorhub_app_userfaultfd "[userfaultfd]";')

    def test_plain_typetransition(self):
        line = one('(typetransition init hal_can_socketcan_exec process '
                   'hal_can_socketcan)')
        self.assertEqual(line,
                         'type_transition init hal_can_socketcan_exec:process '
                         'hal_can_socketcan;')

    def test_mask_is_rendered_as_a_set(self):
        text = ('(typeattributeset base_typeattr_189_31_0 '
                '((and (appdomain) ((not (isolated_app_31_0))))))\n'
                '(allow base_typeattr_189_31_0 radio_data_file (file (read)))\n')
        lines = convert(text, platform_args())
        self.assertIn('allow { appdomain -isolated_app } '
                      'radio_data_file:file { read };', lines)

    def test_typealias_is_expanded(self):
        text = ('(typealias wpa)\n(typealiasactual wpa '
                'hal_wifi_supplicant_default)\n'
                '(allow wpa self (unix_stream_socket (connectto)))\n')
        lines = convert(text)
        self.assertIn('allow hal_wifi_supplicant_default self:unix_stream_socket '
                      '{ connectto };', lines)

    def test_unsupported_statement_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, 'in.cil')
            out = os.path.join(tmp, 'out.te')
            with open(src, 'w') as fh:
                fh.write('(booleanif (true) (true))\n')
            proc = subprocess.run(
                [sys.executable, os.path.join(SEPOLICY, 'convert_cil_to_te.py'),
                 src, out],
                capture_output=True, text=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('unsupported CIL statement', proc.stderr)

    def test_unsupported_set_operator_fails(self):
        text = ('(typeattributeset base_typeattr_1_31_0 '
                '((or (domain) (coredomain))))\n'
                '(allow base_typeattr_1_31_0 x:file (read))\n')
        proc = subprocess.run(
            [sys.executable, os.path.join(SEPOLICY, 'convert_cil_to_te.py'),
             '-', '-'],
            input=text, capture_output=True, text=True)
        self.assertNotEqual(proc.returncode, 0)

    def test_output_is_deterministic(self):
        text = ('(type a)\n(type b)\n(allow a b (c (d e)))\n'
                '(allowx a b (ioctl c (0x1)))\n')
        first = convert(text)
        second = convert(text)
        self.assertEqual(first, second)

    def test_genfs_goes_to_the_context_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, 'in.cil')
            out = os.path.join(tmp, 'out.te')
            ctx = os.path.join(tmp, 'genfs_contexts')
            with open(src, 'w') as fh:
                fh.write('(genfscon proc /x (u object_r t ((s0) (s0))))\n')
            proc = subprocess.run(
                [sys.executable, os.path.join(SEPOLICY, 'convert_cil_to_te.py'),
                 src, out, '--genfs-contexts', ctx],
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0)
            with open(out) as fh:
                self.assertNotIn('genfscon', fh.read())
            with open(ctx) as fh:
                self.assertEqual(fh.read().strip(),
                                 'genfscon proc /x u:object_r:t:s0')


class MembershipTest(unittest.TestCase):

    LISTS = (('--types', 'aosp_provided_types.txt'),
             ('--attrs', 'aosp_provided_attrs.txt'))

    def list_args(self, tmp):
        args = []
        for flag, name in self.LISTS:
            args += [flag, os.path.join(SEPOLICY, name)]
        return args

    def test_platform_membership_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, 'in.cil')
            out = os.path.join(tmp, 'out.te')
            with open(src, 'w') as fh:
                fh.write('(typeattributeset dev_type (device))\n')
            proc = subprocess.run(
                [sys.executable, os.path.join(SEPOLICY, 'convert_cil_to_te.py'),
                 src, out] + self.list_args(tmp),
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            with open(out) as fh:
                body = fh.read()
        self.assertNotIn('typeattribute device dev_type;', body)

    def test_vendor_membership_is_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, 'in.cil')
            out = os.path.join(tmp, 'out.te')
            with open(src, 'w') as fh:
                fh.write('(typeattributeset hal_mtk_vendor_client (platform_app))\n')
            proc = subprocess.run(
                [sys.executable, os.path.join(SEPOLICY, 'convert_cil_to_te.py'),
                 src, out] + self.list_args(tmp),
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            with open(out) as fh:
                body = fh.read()
        self.assertIn('typeattribute platform_app hal_mtk_vendor_client;', body)

    def test_vendor_member_membership_is_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, 'in.cil')
            out = os.path.join(tmp, 'out.te')
            with open(src, 'w') as fh:
                fh.write('(type vendor_device)\n'
                         '(typeattributeset dev_type (vendor_device))\n')
            proc = subprocess.run(
                [sys.executable, os.path.join(SEPOLICY, 'convert_cil_to_te.py'),
                 src, out] + self.list_args(tmp),
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            with open(out) as fh:
                body = fh.read()
        self.assertIn('typeattribute vendor_device dev_type;', body)

    def test_versioned_names_are_matched_after_stripping(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, 'in.cil')
            out = os.path.join(tmp, 'out.te')
            with open(src, 'w') as fh:
                fh.write('(typeattributeset dev_type (device_31_0))\n')
            proc = subprocess.run(
                [sys.executable, os.path.join(SEPOLICY, 'convert_cil_to_te.py'),
                 src, out, '--strip-version-suffix', '_31_0']
                + self.list_args(tmp),
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            with open(out) as fh:
                body = fh.read()
        self.assertNotIn('typeattribute device dev_type;', body)


class PolicyTest(unittest.TestCase):

    WIFI_TRANSITION = ('type_transition hal_wifi_supplicant_default '
                       'wifi_data_file:dir wpa_socket "sockets";')

    VIBRATOR_GENFS = ('genfscon sysfs /devices/virtual/timed_output/vibrator '
                      'u:object_r:sysfs_vibrator:s0')

    def test_converter_reproduces_the_committed_policy(self):
        if not STOCK_CIL or not PLATFORM_CIL:
            self.skipTest('X663_STOCK_CIL and X663_PLATFORM_CIL are needed')
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, 'vendor.te')
            ctx = os.path.join(tmp, 'genfs_contexts')
            cmd = [sys.executable, os.path.join(SEPOLICY, 'convert_cil_to_te.py'),
                   STOCK_CIL, out,
                   '--types', os.path.join(SEPOLICY, 'aosp_provided_types.txt'),
                   '--attrs', os.path.join(SEPOLICY, 'aosp_provided_attrs.txt'),
                   '--strip-version-suffix', '_31_0',
                   '--platform-cil', PLATFORM_CIL,
                   '--genfs-contexts', ctx]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            with open(out) as fh:
                generated = fh.read().splitlines()
            with open(ctx) as fh:
                generated_ctx = fh.read().splitlines()
        with open(os.path.join(SEPOLICY, 'vendor.te')) as fh:
            committed = fh.read().splitlines()
        with open(os.path.join(SEPOLICY, 'vendor', 'genfs_contexts')) as fh:
            committed_ctx = fh.read().splitlines()
        generated = [l for l in generated if l and not l.startswith('#')]
        committed = [l for l in committed if l and not l.startswith('#')]
        missing = collections.Counter(committed) - collections.Counter(generated)
        extra = collections.Counter(generated) - collections.Counter(committed)
        self.assertEqual(dict(missing), {})
        self.assertEqual(list(extra), [self.WIFI_TRANSITION])
        ctx_missing = (collections.Counter(committed_ctx)
                       - collections.Counter(generated_ctx))
        ctx_extra = (collections.Counter(generated_ctx)
                     - collections.Counter(committed_ctx))
        self.assertEqual(dict(ctx_missing), {})
        self.assertEqual(list(ctx_extra), [self.VIBRATOR_GENFS])

    def test_no_membership_is_dropped_silently(self):
        if not STOCK_CIL or not PLATFORM_CIL:
            self.skipTest('X663_STOCK_CIL and X663_PLATFORM_CIL are needed')
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, 'vendor.te')
            cmd = [sys.executable, os.path.join(SEPOLICY, 'convert_cil_to_te.py'),
                   STOCK_CIL, out,
                   '--types', os.path.join(SEPOLICY, 'aosp_provided_types.txt'),
                   '--attrs', os.path.join(SEPOLICY, 'aosp_provided_attrs.txt'),
                   '--strip-version-suffix', '_31_0',
                   '--platform-cil', PLATFORM_CIL]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn('membership:not-visible', proc.stdout)
        self.assertNotIn('unknown type', proc.stderr)


class SemanticTest(unittest.TestCase):

    def test_access_rule_semantics(self):
        text = '(allow init hal (process (transition siginh)))\n'
        line = one(text)
        match = re.match(r'^allow (\S+) (\S+):(\S+) \{ (.*) \};$', line)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), 'init')
        self.assertEqual(match.group(2), 'hal')
        self.assertEqual(match.group(3), 'process')
        self.assertEqual(match.group(4).split(), ['transition', 'siginh'])

    def test_allowx_rule_semantics(self):
        text = ('(allowx appdomain proc_ged (ioctl file '
                '(((range 0x6700 0x6710)) 0x67c8)))\n')
        line = one(text)
        match = re.match(
            r'^allowxperm (\S+) (\S+):(\S+) (\S+) \{ (.*) \};$', line)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), 'appdomain')
        self.assertEqual(match.group(2), 'proc_ged')
        self.assertEqual(match.group(3), 'file')
        self.assertEqual(match.group(4), 'ioctl')
        self.assertEqual(match.group(5).split(), ['0x6700-0x6710', '0x67c8'])

    def test_every_stock_allowx_value_is_kept(self):
        if not STOCK_CIL or not PLATFORM_CIL:
            self.skipTest('X663_STOCK_CIL and X663_PLATFORM_CIL are needed')
        with open(STOCK_CIL, errors='replace') as fh:
            text = fh.read()
        expected = {}
        for raw in text.splitlines():
            match = re.match(r'^\(allowx (\S+) (\S+) \((\S+) (\S+) \((.*)\)\)\)$',
                             raw)
            if not match:
                continue
            src, tgt, op, cls, body = match.groups()
            values = []
            for item in re.findall(r'\(range ([0-9a-fx]+) ([0-9a-fx]+)\)|'
                                   r'([0-9a-fx]+)', body):
                if item[0]:
                    values.append('%s-%s' % (item[0], item[1]))
                elif item[2]:
                    values.append(item[2])
            key = (src.replace('_31_0', ''), tgt.replace('_31_0', ''), cls)
            expected.setdefault(key, set()).update(values)
        lines = convert(text, platform_args())
        got = {}
        for line in lines:
            if not line.startswith('allowxperm '):
                continue
            src, tgt, cls, op, values = split_xperm(line)
            got.setdefault((src, tgt, cls), set()).update(values.split())
        self.assertEqual(len(got), len(expected))
        for key, values in expected.items():
            self.assertIn(key, got)
            self.assertEqual(got[key], values, key)

    def test_every_stock_allow_rule_is_kept(self):
        if not STOCK_CIL or not PLATFORM_CIL:
            self.skipTest('X663_STOCK_CIL and X663_PLATFORM_CIL are needed')
        with open(STOCK_CIL, errors='replace') as fh:
            text = fh.read()
        masks = {}
        if PLATFORM_CIL:
            with open(PLATFORM_CIL, errors='replace') as fh:
                masks.update(mask_sets(fh.read()))
        masks.update(mask_sets(text))
        expected = set()
        for raw in text.splitlines():
            match = re.match(
                r'^\(allow (\S+) (\S+) \((\S+) \(([^()]*)\)\)\)$', raw)
            if not match:
                continue
            src, tgt, cls, perms = match.groups()
            src = masks.get(src, src).replace('_31_0', '')
            tgt = masks.get(tgt, tgt).replace('_31_0', '')
            expected.add((src, tgt, cls, frozenset(perms.split())))
        lines = convert(text, platform_args())
        got = set()
        for line in lines:
            if not line.startswith('allow '):
                continue
            src, tgt, cls, perms = split_rule(line)
            got.add((src, tgt, cls, frozenset(perms.split())))
        self.assertEqual(got, expected)

    def test_every_stock_genfscon_is_kept(self):
        if not STOCK_CIL or not PLATFORM_CIL:
            self.skipTest('X663_STOCK_CIL and X663_PLATFORM_CIL are needed')
        with open(STOCK_CIL, errors='replace') as fh:
            text = fh.read()
        expected = set()
        for raw in text.splitlines():
            match = re.match(
                r'^\(genfscon (\S+) (\S+) \(u object_r (\S+) '
                r'\(\(s0\) \(s0\)\)\)\)$', raw)
            if not match:
                continue
            expected.add((match.group(1), match.group(2),
                          match.group(3).replace('_31_0', '')))
        lines = convert(text, platform_args())
        got = set()
        for line in lines:
            match = re.match(
                r'^genfscon (\S+) (\S+) u:object_r:(\S+):s0;$', line)
            if not match:
                continue
            got.add((match.group(1), match.group(2), match.group(3)))
        self.assertEqual(got, expected)

    def test_every_stock_typetransition_is_kept(self):
        if not STOCK_CIL or not PLATFORM_CIL:
            self.skipTest('X663_STOCK_CIL and X663_PLATFORM_CIL are needed')
        with open(STOCK_CIL, errors='replace') as fh:
            text = fh.read()
        expected = set()
        for raw in text.splitlines():
            match = re.match(
                r'^\(typetransition (\S+) (\S+) (\S+) (.*)\)$', raw)
            if not match:
                continue
            src, tgt, cls, rest = match.groups()
            named = re.match(r'^"([^"]*)" (\S+)$', rest)
            if named:
                fname, new = named.group(1), named.group(2)
            else:
                fname, new = '', rest
            expected.add((src.replace('_31_0', ''), tgt.replace('_31_0', ''),
                          cls, new.replace('_31_0', ''), fname))
        lines = convert(text, platform_args())
        got = set()
        for line in lines:
            match = re.match(
                r'^type_transition (\S+) (\S+):(\S+) (\S+)(?: "([^"]*)")?;$',
                line)
            if not match:
                continue
            got.add((match.group(1), match.group(2), match.group(3),
                     match.group(4), match.group(5) or ''))
        self.assertEqual(got, expected)

    def test_stock_masks_resolve(self):
        if not STOCK_CIL or not PLATFORM_CIL:
            self.skipTest('X663_STOCK_CIL and X663_PLATFORM_CIL are needed')
        with open(STOCK_CIL, errors='replace') as fh:
            text = fh.read()
        lines = convert(text, ('--strip-version-suffix', '_31_0',
                               '--platform-cil', PLATFORM_CIL))
        self.assertEqual([line for line in lines if 'base_typeattr' in line], [])


if __name__ == '__main__':
    unittest.main()
