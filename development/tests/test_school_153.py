"""Constant forms and high-confidence warning evidence for formatter 1.5.3."""
import shutil
import subprocess
import unittest
import test_school_policy as fixtures
import test_school_format as cli_fixtures


@unittest.skipUnless(shutil.which('clang'), 'needs Clang')
class School153PolicyTest(unittest.TestCase):
    def setUp(self):
        self.case = fixtures.SchoolPolicyTest('runTest')
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)

    def test_integer_macros_are_warnings_and_not_magic_literals(self):
        for value in ('3', '(2 * 3)', '0xFFu', '((unsigned long)3)', '(3 << 1)'):
            code = '#define LIMIT ' + value + '\nint main(void) { return LIMIT != 0; }'
            findings = self.case.check(code)
            self.assertTrue(self.case.has_rule(findings, '5.2', 'warning'), value)
            self.assertFalse(self.case.has_rule(findings, '5.2', 'error'), findings)
            self.assertFalse(self.case.has_rule(findings, '5.1'), findings)

    def test_noninteger_macros_need_no_constant_review(self):
        for value in ('3.141592653589793238L', '.5L', '3e4', '0x1.fp3L', '(2 * 3.5)',
                      '((long double)3)', '"123"', "'3'"):
            # Character literals have integer type in C; their lexical form is
            # still a named character constant, not an enum recommendation.
            code = '#define VALUE ' + value + '\nint main(void) { return VALUE != 0; }'
            findings = self.case.check(code)
            self.assertFalse(self.case.has_rule(findings, '5.1'), findings)
            self.assertFalse(self.case.has_rule(findings, '5.2'), (value, findings))

    def test_unused_macros_use_literal_evidence_only(self):
        for value, warning in (('123', True), ('(3 * 4)', True), ('"123"', False),
                               ('3.5L', False), ('((long double)3)', False), ('UNKNOWN', False)):
            findings = self.case.check('#define VALUE ' + value + '\nint main(void) { return 0; }')
            self.assertEqual(self.case.has_rule(findings, '5.2', 'warning'), warning, value)

    def test_global_noninteger_const_is_not_integer_or_mutable_global(self):
        for declaration in ('const float PI_VALUE = 3.14f;', 'const double PI_VALUE = 3.14;',
                            'const long double PI_VALUE = 3.14L;',
                            'typedef long double Real; const Real PI_VALUE = 3.14L;',
                            'const char TEXT[] = "123";'):
            findings = self.case.check(declaration + '\nint main(void) { return 0; }')
            self.assertFalse(any(item.rule in ('5.1', '5.2', '5.14') for item in findings), findings)

    def test_global_integer_const_still_requires_enum(self):
        findings = self.case.check('const long LIMIT = 3; int main(void) { return LIMIT; }')
        self.assertTrue(self.case.has_rule(findings, '5.2', 'error'))

    def test_cpp_noninteger_cast_macros_remain_named_constants(self):
        for value in ('static_cast<double>(3)', 'double(3)', 'static_cast<long double>(3)'):
            findings = self.case.check('#define VALUE ' + value + '\n'
                                       'double calculate(void) { return VALUE; }', 'main.cpp')
            self.assertFalse(any(item.rule in ('5.1', '5.2') for item in findings), findings)

    def test_context_conversion_does_not_change_macro_type(self):
        findings = self.case.check('#define VALUE 3\ndouble calculate(void) { return VALUE; }')
        self.assertTrue(self.case.has_rule(findings, '5.2', 'warning'), findings)

    def test_expression_macros_do_not_hide_magic_literals_in_calls(self):
        code = ('int calculate(int count);\n#define ACTION calculate(37)\n'
                'int main(void) { return ACTION; }')
        findings = self.case.check(code)
        self.assertTrue(self.case.has_rule(findings, '5.1', 'error'), findings)
        self.assertFalse(self.case.has_rule(findings, '5.2'), findings)

    def test_float_aliases_and_continued_definitions(self):
        code = '#define PI_VALUE 3.14L\n#define ALIAS PI_VALUE\n#define LIMIT (3 + \\\n+4)\nlong double calculate(void) { return ALIAS + LIMIT; }'
        findings = self.case.check(code)
        warnings = [item for item in findings if item.rule == '5.2']
        self.assertEqual(len(warnings), 1, findings)
        self.assertEqual(warnings[0].line, 3)
        self.assertFalse(self.case.has_rule(findings, '5.1'), findings)

    def test_visual_name_warning_requires_a_whole_ambiguous_component(self):
        code = ('typedef long long ll; enum { SIN_DER_PERIOD = 4, MAX_IO_COUNT = 3 }; '
                'int main(void) { return 0; }')
        findings = self.case.check(code)
        warnings = [item for item in findings if item.rule == '3.7' and item.severity == 'warning']
        self.assertEqual(len(warnings), 1, findings)
        self.assertIn('ll', warnings[0].message)


@unittest.skipUnless(shutil.which('clang') and shutil.which('clang-format'), 'needs school tools')
class School153CliTest(unittest.TestCase):
    def setUp(self):
        self.case = cli_fixtures.SchoolFormatTest('runTest')
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)

    def test_integer_macro_warning_does_not_block_strict_compilation(self):
        source = self.case.source
        source.write_text('#define LIMIT 3\nint main(void) { return LIMIT > 0 ? 0 : 1; }\n')
        formatted = self.case.invoke('--school', source)
        self.assertEqual(formatted.returncode, 0, formatted.stderr)
        self.assertIn('5.2 warning', formatted.stderr)
        target = self.case.root / 'program.out'
        checked = subprocess.run([str(cli_fixtures.RELEASE / 'cp-run.zsh'), 'compile', str(source),
                                  '--strict-format=school', '-o', str(target)], cwd=self.case.root,
                                 env=self.case.env, text=True, capture_output=True, timeout=30)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertTrue(target.is_file())

    def test_noninteractive_syntax_failure_has_a_clear_compiler_block(self):
        self.case.source.write_text('int main(void) { return missing_identifier; }\n')
        result = self.case.invoke('--school', self.case.source)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('\nCOMPILER ERRORS\n', result.stderr)
