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
    def test_unreadable_descendant_warns_but_root_and_other_io_errors_remain_fatal(self):
        mod = fixtures.runtime()
        engine = self.synthetic_engine()
        engine.run('install', self.game)
        private = self.game / 'unrelated'
        private.mkdir()
        scandir = os.scandir

        def guarded(path):
            if path == blocked:
                raise error
            return scandir(path)

        with patch.object(os, 'scandir', guarded):
            for blocked, error in ((self.game, PermissionError), (private, OSError)):
                with self.assertRaises(error):
                    engine.run('uninstall', self.game)
                self.assert_active()
            blocked, error = private, PermissionError
            second = self.game / 'other'
            second.mkdir()
            duplicate = second / 'OptiScaler.ini'
            duplicate.write_bytes(self.original)
            with self.assertRaisesRegex(mod.Refusal, 'exactly one'):
                engine.run('uninstall', self.game)
            duplicate.unlink()
            with contextlib.redirect_stdout(io.StringIO()) as output:
                engine.run('uninstall', self.game)
            self.assertIn('skipping unreadable directory', output.getvalue())
        self.assertEqual(self.ini.read_bytes(), self.original)

    def test_missing_output_repair_retains_rollback_including_legacy_pending_plan(self):
        mod = fixtures.runtime()
        original = self.original.replace(b'[Other]', b'FGOutput = XeFG\r\n[Other]')
        engine = self.synthetic_engine()
        for legacy in (False, True):
            with self.subTest(legacy=legacy):
                self.ini.write_bytes(original)
                engine.run('install', self.game)
                self.ini.write_bytes(self.ini.read_bytes().replace(b'FGOutput=auto\r\n', b''))
                if legacy:
                    with patch.object(engine, 'replay', side_effect=RuntimeError), self.assertRaises(RuntimeError):
                        engine.run('install', self.game)
                    pending = next(engine.cache.glob('*.pending.json'))
                    plan = json.loads(pending.read_bytes())
                    plan['state']['activation'] = plan['context']['activation'] = mod.encoded(self.original)
                    pending.write_text(json.dumps(plan))
                engine.run('install', self.game)
                self.assert_active()
                engine.run('uninstall', self.game)
                self.assertEqual(self.ini.read_bytes(), original)

    def log_residue(self):
        log = self.game / 'OptiScaler/custom/Apex Neural Rendering/dlssg/nr_fg-20261231-175030.log'
        log.parent.mkdir(parents=True)
        log.write_bytes(b'preserve this provider log')
        return log

    def test_log_only_provider_with_stale_input_repeat_and_off(self):
        log = self.log_residue()
        original = (b'[FrameGen]\nEnabled=true\nFGInput=dlssg\nFGOutput=auto\n'
                    b'FGNvngxReplacement=auto\nDisableHudless=auto\n[User]\nKeep=1\n')
        self.ini.write_bytes(original)
        engine = self.synthetic_engine()
        with patch.dict(os.environ, OptiScaler_FrameGen_Enabled='true', clear=True):
            for _ in range(2):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    engine.run('install', self.game)
                    engine.run('install', self.game)
                self.assertIn('FGInput=nvngxfg', output.getvalue())
                self.assertIn('FGOutput=auto', output.getvalue())
                self.assert_active()
                self.assertIn(b'Enabled=true', self.ini.read_bytes())
                engine.run('uninstall', self.game)
                self.assertEqual(self.ini.read_bytes(), original)
                self.assertEqual(list(log.parent.iterdir()), [log])
                self.assertEqual(log.read_bytes(), b'preserve this provider log')

    def test_log_residue_interruption_recovery_preserves_logs(self):
        log = self.log_residue()
        engine = self.synthetic_engine()
        with patch.object(engine, 'applied', side_effect=RuntimeError('interrupt')), self.assertRaises(RuntimeError):
            engine.run('install', self.game)
        engine.run('uninstall', self.game)
        self.assertEqual(self.ini.read_bytes(), self.original)
        self.assertEqual(list(log.parent.iterdir()), [log])
        self.assertEqual(log.read_bytes(), b'preserve this provider log')

    def test_runtime_residue_after_off_survives_reinstall_and_off_unowned(self):
        engine = self.synthetic_engine()
        directory = self.game / 'OptiScaler/custom/Apex Neural Rendering/dlssg'
        sr = directory.parent / 'dlss/user.ini'
        sr.parent.mkdir(parents=True)
        sr.write_bytes(b'preserve SR')
        engine.run('install', self.game)
        log = directory / 'nr_fg-20261231-175030.log'
        log.write_bytes(b'log')
        bridge = directory / 'bridge'
        bridge.mkdir()
        reference = self.home / 'vulkan-1.dll'
        reference.write_bytes(b'system fixture')
        loader = directory / 'anr-vkloader.dll'
        loader.write_bytes(reference.read_bytes())
        engine.run('uninstall', self.game)
        with patch.object(fixtures.runtime(), 'system_vulkan_loader', return_value=reference):
            for _ in range(2):
                engine.run('install', self.game)
                self.assert_active()
                state = json.loads(next(engine.cache.glob('*.json')).read_bytes())
                self.assertEqual(set(state['files']), {'dlssg/fixture.ini'})
                self.assertEqual(state['directories'], [])
            engine.run('uninstall', self.game)
        self.assertEqual(self.ini.read_bytes(), self.original)
        self.assertEqual(set(directory.iterdir()), {loader, bridge, log})
        self.assertEqual(loader.read_bytes(), reference.read_bytes())
        self.assertFalse(any(bridge.iterdir()))
        self.assertEqual(log.read_bytes(), b'log')
        self.assertEqual(sr.read_bytes(), b'preserve SR')

    def test_empty_bridge_is_portable_but_nonempty_or_linked_bridge_is_refused(self):
        engine = self.synthetic_engine()
        bridge = self.game / 'custom/Apex Neural Rendering/dlssg/bridge'
        bridge.mkdir(parents=True)
        engine.run('install', self.game)
        engine.run('uninstall', self.game)
        foreign = bridge / 'user.dll'
        foreign.write_bytes(b'foreign')
        with self.assertRaisesRegex(fixtures.runtime().Refusal, 'bridge'):
            engine.run('install', self.game)
        self.assertEqual(foreign.read_bytes(), b'foreign')
        foreign.unlink()
        bridge.rmdir()
        target = self.base / 'empty'
        target.mkdir()
        directory_link(target, bridge)
        with self.assertRaises(fixtures.runtime().Refusal):
            engine.run('install', self.game)
        self.assertEqual(self.ini.read_bytes(), self.original)
        self.assertFalse(any(target.iterdir()))

    def test_loader_name_never_authorizes_unknown_bytes_or_links(self):
        engine = self.synthetic_engine()
        loader = self.log_residue().parent / 'anr-vkloader.dll'
        reference = self.home / 'vulkan-1.dll'
        reference.write_bytes(b'original')
        loader.write_bytes(b'impostor')
        mod = fixtures.runtime()
        for system in (reference, None, self.home / 'missing'):
            with self.subTest(system=system), patch.object(mod, 'system_vulkan_loader', return_value=system):
                with self.assertRaisesRegex(mod.Refusal, 'cannot verify'):
                    engine.run('install', self.game)
                self.assertEqual(loader.read_bytes(), b'impostor')
        loader.unlink()
        with patch.object(mod, 'system_vulkan_loader', return_value=reference):
            os.link(reference, loader)
            with self.assertRaises(mod.Refusal):
                engine.run('install', self.game)
            loader.unlink()
            if os.name == 'nt':
                directory_link(self.home, loader)
            else:
                loader.symlink_to(reference)
            with self.assertRaises(mod.Refusal):
                engine.run('install', self.game)
        self.assertEqual(reference.read_bytes(), b'original')
        self.assertFalse(self.fetches)
        self.assertEqual(self.ini.read_bytes(), self.original)

    def test_loader_rechecked_after_acquisition_and_on_replay(self):
        mod = fixtures.runtime()
        loader = self.log_residue().parent / 'anr-vkloader.dll'
        reference = self.home / 'vulkan-1.dll'
        reference.write_bytes(b'original')
        engine = self.synthetic_engine()
        payload = engine.payload

        def race():
            loader.write_bytes(b'impostor')
            return payload()

        with patch.object(mod, 'system_vulkan_loader', return_value=reference):
            loader.write_bytes(reference.read_bytes())
            with patch.object(engine, 'payload', race), self.assertRaisesRegex(mod.Refusal, 'cannot verify'):
                engine.run('install', self.game)
            self.assertFalse(list(engine.cache.glob('*.pending.json')))
            loader.write_bytes(reference.read_bytes())
            with patch.object(engine, 'replay', side_effect=RuntimeError('interrupt')), self.assertRaises(RuntimeError):
                engine.run('install', self.game)
            loader.write_bytes(b'impostor')
            with self.assertRaisesRegex(mod.Refusal, 'cannot verify'):
                engine.run('install', self.game)
            self.assertFalse((loader.parent / 'fixture.ini').exists())
            self.assertEqual(self.ini.read_bytes(), self.original)
            loader.write_bytes(reference.read_bytes())
            engine.run('install', self.game)
            loader.write_bytes(b'impostor')
            self.ini.write_bytes(self.original)
            engine.run('install', self.game)
            self.assert_active()
            engine.run('uninstall', self.game)
            with self.assertRaisesRegex(mod.Refusal, 'cannot verify'):
                engine.run('install', self.game)
        self.assertEqual(self.ini.read_bytes(), self.original)
        self.assertEqual(loader.read_bytes(), b'impostor')

    def test_owned_repair_and_replay_leave_unowned_runtime_files_alone(self):
        engine = self.synthetic_engine()
        engine.run('install', self.game)
        directory = self.game / 'custom/Apex Neural Rendering/dlssg'
        extras = [directory / 'anr-vkloader.dll', directory / 'nr_fg.ini.bak']
        for extra in extras:
            extra.write_bytes(b'unowned')
        owned = directory / 'fixture.ini'
        owned.unlink()
        self.ini.write_bytes(self.original)
        with patch.object(engine, 'applied', side_effect=RuntimeError('interrupt')), self.assertRaises(RuntimeError):
            engine.run('install', self.game)
        self.assertEqual(owned.read_bytes(), b'fixture\r\n')
        owned.rename(directory / 'FIXTURE.INI')
        engine.run('install', self.game)
        self.assert_active()
        engine.run('uninstall', self.game)
        self.assertEqual(self.ini.read_bytes(), self.original)
        self.assertEqual(set(directory.iterdir()), set(extras))
        for extra in extras:
            self.assertEqual(extra.read_bytes(), b'unowned')

    def test_interrupted_first_install_recognizes_case_renamed_payload_on_off(self):
        engine = self.synthetic_engine()
        with patch.object(engine, 'applied', side_effect=RuntimeError('interrupt')), self.assertRaises(RuntimeError):
            engine.run('install', self.game)
        owned = self.game / 'custom/Apex Neural Rendering/dlssg/fixture.ini'
        renamed = owned.with_name('FIXTURE.INI')
        owned.rename(renamed)
        if os.name != 'nt':
            owned.write_bytes(b'collision')
            with self.assertRaisesRegex(fixtures.runtime().Refusal, 'case collision'):
                engine.run('uninstall', self.game)
            owned.unlink()
        engine.run('uninstall', self.game)
        self.assertFalse(renamed.exists())
        self.assertEqual(self.ini.read_bytes(), self.original)

    def test_owned_repair_refuses_hardlinked_payload(self):
        engine = self.synthetic_engine()
        engine.run('install', self.game)
        owned = self.game / 'custom/Apex Neural Rendering/dlssg/fixture.ini'
        os.link(owned, self.base / 'second')
        self.ini.write_bytes(self.original)
        with self.assertRaises(fixtures.runtime().Refusal):
            engine.run('install', self.game)
        self.assertEqual(self.ini.read_bytes(), self.original)

    def test_log_exception_rejects_foreign_files_and_links(self):
        log = self.log_residue()
        engine = self.synthetic_engine()
        for name in ('nr_fg.log', 'nr_fg-20261231-175030.log.exe', 'nr_fg-20261231-17503.log',
                     'nr_fg.ini', 'nvngx_dlssg.dll', 'fixture.ini'):
            with self.subTest(name=name):
                foreign = log.parent / name
                foreign.write_bytes(b'foreign')
                with self.assertRaisesRegex(fixtures.runtime().Refusal, 'foreign'):
                    engine.run('install', self.game)
                self.assertEqual(foreign.read_bytes(), b'foreign')
                foreign.unlink()
        linked = log.parent / 'nr_fg-20261231-175031.log'
        os.link(log, linked)
        with self.assertRaises(fixtures.runtime().Refusal):
            engine.run('install', self.game)
        linked.unlink()
        directory_link(self.home, linked)
        with self.assertRaises(fixtures.runtime().Refusal):
            engine.run('install', self.game)
        self.assertFalse(self.fetches)
        self.assertEqual(self.ini.read_bytes(), self.original)
        self.assertEqual(log.read_bytes(), b'preserve this provider log')

    def test_log_exception_rechecked_after_acquisition(self):
        log = self.log_residue()
        engine = self.synthetic_engine()
        foreign = log.parent / 'other.dll'
        payload = engine.payload

        def race():
            foreign.write_bytes(b'foreign')
            return payload()

        with patch.object(engine, 'payload', race), self.assertRaisesRegex(fixtures.runtime().Refusal, 'foreign'):
            engine.run('install', self.game)
        self.assertEqual(foreign.read_bytes(), b'foreign')
        self.assertEqual(self.ini.read_bytes(), self.original)

    def assert_active(self):
        data = self.ini.read_bytes()
        for line in (b'FGInput=nvngxfg', b'FGNvngxReplacement=Apex Neural Rendering', b'DisableHudless=false', b'FGOutput=auto'):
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

    def test_auto_and_missing_repaired_and_displaced_edits_restored(self):
        engine = self.synthetic_engine()
        engine.run('install', self.game)
        self.ini.write_bytes(self.original.replace(b'X=1', b'X=2').replace(
            b'FGInput = auto', b'FGInput=AUTO\r\nDisableHudless=auto').replace(b'FGNvngxReplacement=auto\r\n', b''))
        engine.run('install', self.game)
        self.assert_active()
        self.ini.write_bytes(self.ini.read_bytes().replace(b'DisableHudless=false', b'DisableHudless=true'))
        engine.run('install', self.game)
        self.assert_active()
        engine.run('uninstall', self.game)
        restored = self.ini.read_bytes()
        self.assertIn(b'FGInput = auto', restored)
        self.assertIn(b'FGNvngxReplacement=auto', restored)
        self.assertIn(b'DisableHudless=true', restored)
        self.assertIn(b'X=2', restored)

    def test_saved_menu_values_yield_to_anr_but_return_on_off(self):
        engine = self.synthetic_engine()
        original = self.original.replace(b'FGInput = auto', b'FGInput = DLSSG\r\nFGOutput = XeFG')
        self.ini.write_bytes(original)
        engine.run('install', self.game)
        self.assert_active()
        saved = self.ini.read_bytes().replace(b'FGOutput=auto', b'FGOutput = FSRFG').replace(
            b'FGInput=nvngxfg', b'FGInput = NvngxFG').replace(
            b'FGNvngxReplacement=Apex Neural Rendering', b'FGNvngxReplacement = Nukems').replace(b'X=1', b'X=2')
        self.ini.write_bytes(saved)
        for _ in range(2):
            engine.run('install', self.game)
            self.assert_active()
        self.ini.write_bytes(self.ini.read_bytes().replace(b'FGInput=nvngxfg', b'FGInput = NvngxFG')
                             .replace(b'FGOutput=auto', b'FGOutput = auto'))
        engine.run('uninstall', self.game)
        self.assertEqual(self.ini.read_bytes(), original.replace(b'XeFG', b'FSRFG').replace(
            b'FGNvngxReplacement=auto', b'FGNvngxReplacement = Nukems').replace(b'X=1', b'X=2'))

    def test_install_wins_over_all_framegen_aliases_without_changing_enabled(self):
        engine = self.synthetic_engine()
        saved = (b'[FrameGen]\nEnabled=false\nFGInput = DLSSG\nFGOutput = XeFG\n'
                 b'FGNvngxReplacement = Nukems\nDisableHudless = true\n[Other]\nX=2\n')
        for prefix in ('OptiScaler_FrameGen_', 'FrameGen_', ''):
            choices = {prefix + 'FGInput': 'dlssg', prefix + 'FGOutput': 'xefg',
                       prefix + 'FGNvngxReplacement': 'Nukems', prefix + 'DisableHudless': 'true'}
            with self.subTest(prefix=prefix), patch.dict(os.environ, choices, clear=True):
                self.ini.write_bytes(self.original)
                engine.run('install', self.game)
                self.assert_active()
                self.assertNotIn(b'Enabled=', self.ini.read_bytes())
                self.ini.write_bytes(saved)
                for _ in range(2):
                    engine.run('install', self.game)
                    self.assert_active()
                    self.assertIn(b'Enabled=false', self.ini.read_bytes())
                    self.assertIn(b'X=2', self.ini.read_bytes())
                engine.run('uninstall', self.game)
                self.assertEqual(self.ini.read_bytes(), saved)

    def test_explicit_nofg_yields_to_anr_but_later_menu_edit_survives_off(self):
        engine = self.synthetic_engine()
        with patch.dict(os.environ, OptiScaler_FrameGen_FGOutput='nofg', FrameGen_FGOutput='xefg',
                        FGInput='auto'):
            engine.run('install', self.game)
            self.assert_active()
        self.ini.write_bytes(self.ini.read_bytes().replace(b'FGOutput=auto', b'FGOutput = XeFG'))
        engine.run('uninstall', self.game)
        self.assertEqual(self.ini.read_bytes(), self.original.replace(b'[Other]', b'FGOutput = XeFG\r\n[Other]'))

    def test_existing_nofg_plan_replays_before_new_install_and_off(self):
        mod = fixtures.runtime()
        engine = self.synthetic_engine()
        original = self.original.replace(b'[Other]', b'FGOutput=XeFG\r\n[Other]')
        self.ini.write_bytes(original)
        with patch.object(engine, 'replay', side_effect=RuntimeError('interrupt')), self.assertRaises(RuntimeError):
            engine.run('install', self.game)
        pending = next(engine.cache.glob('*.pending.json'))
        plan = json.loads(pending.read_bytes())
        # Older installs could commit nofg instead of auto. The replay must
        # finish exactly those writes before the next request can take over.
        plan['context']['output'] = plan['state']['output'] = 'nofg'
        op = next(item for item in plan['operations'] if item['path'] == 'OptiScaler.ini')
        op['after'] = mod.encoded(mod.decoded(op['after']).replace(b'FGOutput=auto', b'FGOutput=nofg'))
        pending.write_text(json.dumps(plan))
        with patch.dict(os.environ, OptiScaler_FrameGen_FGOutput='xefg'):
            engine.replay(self.game.resolve(), pending.with_name(pending.name.replace('.pending', '')), pending, plan)
            self.assertIn(b'FGOutput=nofg', self.ini.read_bytes())
            engine.run('install', self.game)
            self.assert_active()
            engine.run('uninstall', self.game)
        self.assertEqual(self.ini.read_bytes(), original)

    def test_existing_three_key_install_can_upgrade_or_uninstall_after_save(self):
        for upgrade in (False, True):
            with self.subTest(upgrade=upgrade):
                old = self.synthetic_engine()
                old.manifest['activation_policy'] = 'anr-fg-three-keys-v1'
                self.ini.write_bytes(self.original)
                old.run('install', self.game)
                self.ini.write_bytes(self.ini.read_bytes().replace(
                    b'FGInput=nvngxfg', b'FGInput = NvngxFG\r\nFGOutput = XeFG').replace(
                    b'FGNvngxReplacement=', b'FGNvngxReplacement = '))
                engine = self.synthetic_engine()
                if upgrade:
                    engine.run('install', self.game)
                    self.assert_active()
                engine.run('uninstall', self.game)
                self.assertEqual(self.ini.read_bytes(), self.original.replace(
                    b'FGInput = auto', b'FGInput = auto\r\nFGOutput = XeFG'))

    def test_interrupted_output_reset_is_replayed_without_live_environment(self):
        engine = self.synthetic_engine()
        original = self.original.replace(b'[Other]', b'FGOutput=XeFG\r\n[Other]')
        self.ini.write_bytes(original)
        with patch.object(engine, 'replay', side_effect=RuntimeError('interrupt')), self.assertRaises(RuntimeError):
            engine.run('install', self.game)
        pending = next(engine.cache.glob('*.pending.json'))
        plan = json.loads(pending.read_bytes())
        self.assertEqual(plan['policy'], 'anr-fg-four-keys-v1')
        plan['context']['activation'] = plan['state']['activation'] = fixtures.runtime().encoded(self.original)
        saved = pending.read_bytes()
        pending.write_text(json.dumps(plan))
        with self.assertRaisesRegex(fixtures.runtime().Refusal, 'baseline'):
            engine.run('uninstall', self.game)
        self.assertEqual(self.ini.read_bytes(), original)
        pending.write_bytes(saved)
        with patch.dict(os.environ, OptiScaler_FrameGen_FGOutput='xefg'):
            engine.run('uninstall', self.game)
        self.assertEqual(self.ini.read_bytes(), original)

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

    def test_b19_mixed_case_migration_replays_snapshot_after_another_source_edit(self):
        test_updates.b19_engine(self).run('install', self.game)
        custom = self.game / 'custom'
        old = custom / 'Apex Neural Rendering FG/dlssg/nr_fg.ini'
        old.write_bytes(b'preferences at migration')
        new = custom / 'Apex Neural Rendering/DLSSG/nr_fg.ini'
        new.parent.mkdir(parents=True)
        log = new.parent / 'nr_fg-20261231-175030.log'
        log.write_bytes(b'keep')
        engine = self.engine()

        def interrupt_after_switch(index):
            if b'FGNvngxReplacement=Apex Neural Rendering\r\n' in self.ini.read_bytes():
                raise RuntimeError('interrupted')

        with patch.object(engine, 'applied', interrupt_after_switch), self.assertRaises(RuntimeError):
            engine.run('install', self.game)
        self.assertEqual(new.read_bytes(), old.read_bytes())
        old.write_bytes(b'later edit')
        pending = next(engine.cache.glob('*.pending.json'))
        plan = json.loads(pending.read_bytes())
        op = next(item for item in plan['operations'] if item['path'] == str(new.relative_to(self.game)))
        self.assertEqual(op['preference_sha256'], fixtures.runtime().digest(new.read_bytes()))
        snapshot = op['after']
        op['after'] = fixtures.runtime().encoded(b'wrong snapshot')
        pending.write_text(json.dumps(plan))
        with self.assertRaisesRegex(fixtures.runtime().Refusal, 'snapshot checksum'):
            engine.run('uninstall', self.game)
        op['after'] = snapshot
        pending.write_text(json.dumps(plan))
        new.write_bytes(b'later destination edit')
        with self.assertRaisesRegex(fixtures.runtime().Refusal, 'foreign edit'):
            engine.run('uninstall', self.game)
        new.write_bytes(b'preferences at migration')
        engine.run('uninstall', self.game)
        self.assertEqual(old.read_bytes(), b'later edit')
        self.assertEqual(new.read_bytes(), b'preferences at migration')
        self.assertEqual(log.read_bytes(), b'keep')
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
