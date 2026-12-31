"""Provider selection, containment and migration. No setup scripts or DLLs run."""
import contextlib
import io
import json
import os
from unittest.mock import patch

import test_lifecycle as fixtures
import test_updates


def directory_link(target, link):
    if os.name == 'nt':
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


class Activation(fixtures.Fixture):
    def assert_active(self):
        data = self.ini.read_bytes()
        for line in (b'FGInput=nvngxfg', b'FGNvngxReplacement=Apex Neural Rendering', b'DisableHudless=false'):
            self.assertEqual(data.splitlines().count(line), 1)

    def test_unrelated_links_ignored_and_target_not_scanned(self):
        target = self.base / 'foreign'
        target.mkdir()
        (target / 'OptiScaler.ini').write_bytes(b'outside')
        for n in range(4):
            directory_link(target, self.game / f'ReShade-{n}')
        if os.name == 'posix':
            (self.game / 'ReShade.ini').symlink_to(target / 'OptiScaler.ini')
            (self.game / 'missing').symlink_to(target / 'missing')
        engine = self.synthetic_engine()
        engine.run('install', self.game)
        self.assert_active()
        engine.run('uninstall', self.game)
        self.assertEqual((target / 'OptiScaler.ini').read_bytes(), b'outside')
        self.assertEqual(self.ini.read_bytes(), self.original)

    def test_linked_anchors_and_destinations_rejected_pre_download(self):
        for i, relative in enumerate(('OptiScaler.ini', 'OptiScaler', 'custom',
                                      'custom/Apex Neural Rendering', 'custom/Apex Neural Rendering/dlssg')):
            with self.subTest(relative=relative):
                game = self.base / f'game-{i}'
                game.mkdir()
                link = game / relative
                link.parent.mkdir(parents=True, exist_ok=True)
                directory_link(self.game, link)
                (game / 'child').mkdir()
                (game / ('child/OptiScaler.ini' if i == 0 else 'OptiScaler.ini')).write_bytes(self.original)
                with self.assertRaises(fixtures.runtime().Refusal):
                    self.synthetic_engine().run('install', game)
        self.assertFalse(self.fetches)
        self.assertEqual(self.ini.read_bytes(), self.original)

    def test_auto_and_missing_repaired_without_rebaselining_or_overwriting_edits(self):
        engine = self.synthetic_engine()
        engine.run('install', self.game)
        self.ini.write_bytes(self.original.replace(b'X=1', b'X=2').replace(
            b'FGInput = auto', b'FGInput=AUTO\r\nDisableHudless=auto').replace(b'FGNvngxReplacement=auto\r\n', b''))
        engine.run('install', self.game)
        self.assert_active()
        self.ini.write_bytes(self.ini.read_bytes().replace(b'DisableHudless=false', b'DisableHudless=true'))
        with contextlib.redirect_stderr(io.StringIO()) as warnings:
            engine.run('install', self.game)
        self.assertIn('preserving edited DisableHudless', warnings.getvalue())
        engine.run('uninstall', self.game)
        restored = self.ini.read_bytes()
        self.assertIn(b'FGInput = auto', restored)
        self.assertIn(b'FGNvngxReplacement=auto', restored)
        self.assertIn(b'DisableHudless=true', restored)
        self.assertIn(b'X=2', restored)

    def test_preset_conflicts_are_actionable_and_off_is_always_available(self):
        engine = self.synthetic_engine()
        for field in (b'FGInput=dlssg', b'FGOutput=xefg'):
            data = self.original.replace(b'FGInput = auto', field)
            self.ini.write_bytes(data)
            with self.assertRaisesRegex(fixtures.runtime().Refusal, 'DLSSG.*XeFG'):
                engine.run('install', self.game)
            self.assertEqual(self.ini.read_bytes(), data)
        self.assertFalse(self.fetches)
        self.ini.write_bytes(self.original)
        engine.run('install', self.game)
        with patch.dict(os.environ, OptiScaler_FrameGen_FGInput='dlssg', OptiScaler_FrameGen_FGOutput='xefg'):
            with self.assertRaisesRegex(fixtures.runtime().Refusal, 'FGInput'):
                engine.run('install', self.game)
            engine.run('uninstall', self.game)
        self.assertEqual(self.ini.read_bytes(), self.original)

    def test_incompatible_core_requires_both_exact_archive_and_unchanged_proxy(self):
        mod = fixtures.runtime()
        engine = self.synthetic_engine()
        key = mod.digest(os.fsencode(self.game.resolve()))
        path = self.home / '.dlor/state/dlor-optiscaler' / key / 'state.json'
        path.parent.mkdir(parents=True)
        proxy = self.game / 'dxgi.dll'
        proxy.write_bytes(b'fixture')
        old = '6bb2e9cd6ac0204c76c974df1c202afb1fc7a765844a9ccf608103557aa595fe'
        path.write_text(json.dumps({'root': str(self.game.resolve()), 'proxy': 'dxgi',
                                    'components': [{'sha256': old, 'tag': 'nightly-20261025'}],
                                    'files': {'dxgi.dll': {'installed': mod.digest(b'fixture')}}}))
        with self.assertRaisesRegex(mod.Refusal, 'lacks custom DLSSG'):
            engine.run('install', self.game)
        self.assertFalse(self.fetches)
        proxy.write_bytes(b'different build')
        engine.run('install', self.game)
        self.assert_active()

    def test_b19_to_unified_preserves_edits_and_shared_sr_then_repairs_and_restores(self):
        self.original += b'[Upscalers]\nDx12Upscaler=ffx\n[FSR]\nFsrAgilitySDKUpgrade=true\n[DRS]\nDrsMinOverrideEnabled=false\n'
        self.ini.write_bytes(self.original)
        shared = self.game / 'custom/Apex Neural Rendering'
        sr = shared / 'dlss/anr_sr.ini'
        sr.parent.mkdir(parents=True)
        sr.write_bytes(b'user sr')
        test_updates.b19_engine(self).run('install', self.game)
        old = self.game / 'custom/Apex Neural Rendering FG/dlssg'
        (old / 'nr_fg.ini').write_bytes(b'user fg')
        engine = self.engine()
        engine.run('install', self.game)
        self.assert_active()
        self.assertFalse((old / 'nvngx_dlssg.dll').exists())
        self.assertEqual((shared / 'dlssg/nr_fg.ini').read_bytes(), b'user fg')
        self.assertEqual((old / 'nr_fg.ini').read_bytes(), b'user fg')
        addon = engine.manifest['downloads']['addon']
        self.assertEqual(addon['tag'], 'v0.2.1')
        self.assertEqual(len(addon['members']), 45)
        self.assertEqual({p.relative_to(shared).as_posix() for p in shared.rglob('*') if p.is_file()},
                         {'dlss/anr_sr.ini'} | {item['path'] for item in addon['members'].values()})
        dll = shared / 'dlssg/nvngx_dlssg.dll'
        dll.unlink()
        self.ini.write_bytes(self.original)
        engine.run('install', self.game)
        self.assert_active()
        self.assertTrue(dll.is_file())
        engine.run('uninstall', self.game)
        self.assertEqual(self.ini.read_bytes(), self.original)
        self.assertFalse(dll.exists())
        self.assertEqual((shared / 'dlssg/nr_fg.ini').read_bytes(), b'user fg')
        self.assertEqual(sr.read_bytes(), b'user sr')

    def test_b19_off_recovers_interrupted_migration_offline(self):
        test_updates.b19_engine(self).run('install', self.game)
        engine = self.engine()
        with patch.object(engine, 'applied', side_effect=RuntimeError('interruption')), self.assertRaisesRegex(RuntimeError, 'interruption'):
            engine.run('install', self.game)
        engine = self.engine()
        engine.payload = lambda: self.fail('unexpected download')
        engine.run('uninstall', self.game)
        self.assertFalse((self.game / 'custom').exists())
        self.assertEqual(self.ini.read_bytes(), self.original)

    def test_b19_upgrade_collision_preserves_both_providers(self):
        test_updates.b19_engine(self).run('install', self.game)
        original = self.ini.read_bytes()
        foreign = self.game / 'custom/Apex Neural Rendering/dlssg/nvngx_dlssg.dll'
        foreign.parent.mkdir(parents=True)
        foreign.write_bytes(b'foreign')
        engine = self.engine()
        engine.payload = lambda: self.fail('unexpected download')
        with self.assertRaisesRegex(fixtures.runtime().Refusal, 'foreign'):
            engine.run('install', self.game)
        self.assertEqual(self.ini.read_bytes(), original)
        self.assertTrue((self.game / 'custom/Apex Neural Rendering FG/dlssg/nvngx_dlssg.dll').exists())
        engine.run('uninstall', self.game)
        self.assertEqual(foreign.read_bytes(), b'foreign')
        self.assertEqual(self.ini.read_bytes(), self.original)

    def test_b19_off_without_migration_or_download(self):
        old = test_updates.b19_engine(self)
        old.run('install', self.game)
        self.ini.write_bytes(self.original)
        old.run('install', self.game)
        self.assertIn(b'FGNvngxReplacement=Apex Neural Rendering FG\r\n', self.ini.read_bytes())
        engine = self.engine()
        engine.payload = lambda: self.fail('unexpected download')
        engine.run('uninstall', self.game)
        self.assertEqual(self.ini.read_bytes(), self.original)
        self.assertFalse((self.game / 'custom').exists())
