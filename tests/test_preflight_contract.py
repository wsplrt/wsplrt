# -*- coding: utf-8 -*-
"""Static cross-language checks for the standalone Windows preflight.

These do not execute PowerShell or load a DLL; the live preflight remains a
separate Windows gate. They prevent its duplicate C# structs drifting from the
public C ABI while editing the native header.
"""
import io
import os
import re
import unittest


ROOT = os.path.join(os.path.dirname(__file__), '..')


class PreflightContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with io.open(os.path.join(ROOT, 'tools', 'Test-Native.ps1'),
                     'r', encoding='utf-8') as handle:
            cls.source = handle.read()

    def fields(self, name):
        match = re.search(r'public struct ' + re.escape(name) +
                          r'\s*\{(.*?)\n    \}', self.source, re.DOTALL)
        self.assertIsNotNone(match, name)
        return re.findall(r'public\s+(int|uint|float)\s+(\w+);', match.group(1))

    def test_csharp_structs_match_public_c_abi(self):
        self.assertEqual([
            ('float', 'left_deadzone'), ('float', 'right_deadzone'),
            ('float', 'trigger_deadzone'), ('float', 'response_curve'),
            ('int', 'invert_left_y'), ('int', 'invert_right_y'),
        ], self.fields('Config'))
        self.assertEqual([
            ('int', 'connected'), ('uint', 'packet_number'), ('uint', 'buttons'),
            ('int', 'left_x'), ('int', 'left_y'),
            ('int', 'right_x'), ('int', 'right_y'),
            ('uint', 'left_trigger'), ('uint', 'right_trigger'),
            ('int', 'controller_index'),
        ], self.fields('RawState'))
        self.assertEqual([
            ('int', 'connected'), ('uint', 'packet_number'), ('uint', 'buttons'),
            ('uint', 'pressed_buttons'), ('uint', 'released_buttons'),
            ('float', 'left_x'), ('float', 'left_y'),
            ('float', 'right_x'), ('float', 'right_y'),
            ('float', 'left_trigger'), ('float', 'right_trigger'),
        ], self.fields('Frame'))

    def test_preflight_requires_every_public_export(self):
        for name in (
                'wotgp_abi_version', 'wotgp_default_config',
                'wotgp_processor_create', 'wotgp_processor_destroy',
                'wotgp_processor_reset', 'wotgp_processor_set_config',
                'wotgp_processor_process', 'wotgp_xinput_poll',
                'wotgp_xinput_library_name', 'wotgp_client_has_focus'):
            self.assertIn('"' + name + '"', self.source)

    def test_preflight_selects_type_and_validates_run_before_invoke(self):
        self.assertIn(
            'public static string[] Run(string path, uint expectedAbi)',
            self.source)
        self.assertIn('$nativeTypes = @(Add-Type', self.source)
        self.assertIn('$_.FullName -eq $typeName', self.source)
        self.assertIn('if ($null -eq $nativeType)', self.source)
        self.assertIn('if ($null -eq $run)', self.source)
        self.assertIn('[Type[]] @([string], [uint32])', self.source)
        self.assertIn('$arguments = [object[]] @($nativePath, [uint32]$ExpectedAbi)',
                      self.source)
        self.assertIn('$run.Invoke($null, $arguments)', self.source)
        self.assertNotIn("$nativeType.GetMethod('Run').Invoke", self.source)


class NativeBuildContractTests(unittest.TestCase):
    def test_msvc_links_user32_for_foreground_focus_apis(self):
        with io.open(os.path.join(ROOT, 'tools', 'Build-Native.ps1'),
                     'r', encoding='utf-8') as handle:
            build_source = handle.read()
        with io.open(os.path.join(ROOT, 'native', 'src', 'client_api.cpp'),
                     'r', encoding='utf-8') as handle:
            client_source = handle.read()

        self.assertIn('GetForegroundWindow', client_source)
        self.assertIn('GetWindowThreadProcessId', client_source)
        link = re.search(
            r'(?im)^cl\b[^\r\n]*/link\s+user32\.lib(?:\s|$)',
            build_source)
        self.assertIsNotNone(
            link, 'Build-Native.ps1 must explicitly link user32.lib')


if __name__ == '__main__':
    unittest.main()
