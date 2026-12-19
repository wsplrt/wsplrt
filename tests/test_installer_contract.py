# -*- coding: utf-8 -*-
"""Static fail-closed contracts for the Windows installation transaction.

These checks do not execute PowerShell. Windows installer and rollback remain
separate live gates.
"""
import hashlib
import io
import json
import os
import re
import unittest


ROOT = os.path.join(os.path.dirname(__file__), '..')


class InstallerContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with io.open(os.path.join(ROOT, 'tools', 'Install-Wotgp.ps1'),
                     'r', encoding='utf-8') as handle:
            cls.source = handle.read()
        with io.open(os.path.join(ROOT, 'tools', 'Uninstall-Wotgp.ps1'),
                     'r', encoding='utf-8') as handle:
            cls.uninstall_source = handle.read()

    def test_version_xml_whitespace_is_trimmed_in_install_and_uninstall(self):
        assignment = '$gameVersion = ([string]$versionDocument.DocumentElement.version).Trim()'
        self.assertIn(assignment, self.source)
        self.assertIn(assignment, self.uninstall_source)
        version_check = r"if ($gameVersion -notmatch '^v\.1\.47\.'"
        self.assertLess(self.source.index(assignment),
                        self.source.index(version_check))

        normalized = ' v.1.47.0.0 #2337 '.strip()
        self.assertIsNotNone(re.match(r'^v\.1\.47\.', normalized))
        match = re.match(
            r'^v\.(\d+\.\d+\.\d+\.\d+)(?:\s|#|$)', normalized)
        self.assertIsNotNone(match)
        self.assertEqual('1.47.0.0', match.group(1))

    def test_identified_exe_hash_is_pinned_before_preflight(self):
        self.assertIn(
            'CEB41C011DFD3E67E3C47F63047DAD212357611AB27D57ACB6C346E1C435D0BD',
            self.source)
        assignment = '$exeHashBefore = Get-Sha256 $exePath'
        self.assertIn(assignment, self.source)
        self.assertIn(
            'if ($exeHashBefore -ne $identifiedExeSha256 -and -not $AllowUntestedVersion)',
            self.source)
        preflight = "& (Join-Path $PSScriptRoot 'Test-Native.ps1')"
        self.assertLess(self.source.index(assignment), self.source.index(preflight))

    def test_default_settings_hash_and_boolean_are_enforced(self):
        config_path = os.path.join(ROOT, 'config', 'settings.default.json')
        with open(config_path, 'rb') as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        with io.open(config_path, 'r', encoding='utf-8') as handle:
            config = json.load(handle)
        self.assertIs(config.get('enabled'), False)
        self.assertIn(digest, self.source)
        self.assertIn('$defaultSettingsHash = Get-Sha256 $defaultSettings',
                      self.source)
        self.assertIn('$defaultConfig.enabled -isnot [bool]', self.source)
        self.assertIn('boolean enabled=false', self.source)

    def test_exe_is_rechecked_before_backup_creation(self):
        marker = 'if ((Get-Sha256 $exePath) -ne $exeHashBefore) {'
        backup = 'New-Item -ItemType Directory -Path $script:BackupDirectory'
        self.assertIn('Game EXE changed during installer preflight', self.source)
        self.assertLess(self.source.index(marker), self.source.index(backup))

    def test_installed_files_are_rehashed_inside_transaction(self):
        start = self.source.index(
            'try {\n  foreach ($transaction in $script:Transactions) {')
        end = self.source.index('} catch {', start)
        markers = (
            '(Get-Sha256 $packageDestination) -ne $packageHash',
            '(Get-Sha256 $nativeDestination) -ne $manifestData.native_dll_sha256',
            '(Get-Sha256 $configDestination) -ne $defaultSettingsHash',
        )
        for marker in markers:
            position = self.source.index(marker, start)
            self.assertLess(position, end, marker)

    def test_manifest_identity_checks_are_independent_and_diagnostic(self):
        markers = (
            '$manifestData = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json',
            '$packageLeaf = Split-Path -Leaf $packagePath',
            '$schemaMismatch = $manifestData.schema -ne 2',
            "$idMismatch = $manifestData.id -ne 'wsplrt.wotgp'",
            '$packageMismatch = $manifestData.package -ne $packageLeaf',
            'if ($schemaMismatch) {',
            'if ($idMismatch) {',
            'if ($packageMismatch) {',
            'Manifest schema mismatch:',
            'Manifest id mismatch:',
            'Manifest package mismatch:',
        )
        for marker in markers:
            self.assertIn(marker, self.source)
        self.assertIsNone(re.search(
            r'(?i)\$manifest\s*=\s*Get-Content', self.source))
        self.assertIsNone(re.search(r'(?i)\$manifest\.', self.source))
        self.assertNotIn('$manifestData.schema -ne 2 -or $manifestData.id', self.source)


if __name__ == '__main__':
    unittest.main()
