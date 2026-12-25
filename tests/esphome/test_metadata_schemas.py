"""Validate actual external-component schemas with the pinned ESPHome install."""
import importlib
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'components'))
from esphome import config_validation as cv
from esphome.core import CORE


class MetadataSchemaTests(unittest.TestCase):
    def schema(self, platform):
        CORE.reset()
        return importlib.import_module('iq2020.' + platform).CONFIG_SCHEMA

    def config(self, platform, value):
        result = {'name': 'Test', 'datapoint': value}
        if platform == 'fan':
            result['speeds'] = 2
        if platform == 'text':
            result['mode'] = 'text'
        return result

    def test_communication_diagnostics(self):
        ages = ['controller_response_age', 'iq_response_age']
        counters = ['checksum_errors', 'controller_timeouts', 'iq_routine_polls', 'iq_recovery_attempts', 'iq_recoveries']
        config = self.schema('sensor')({key: {'name': key} for key in ages + counters})
        for key in ages:
            self.assertEqual(config[key]['unit_of_measurement'], 's')
            self.assertEqual(config[key]['device_class'], 'duration')
            self.assertEqual(config[key]['state_class'], 'measurement')
            self.assertEqual(config[key]['entity_category'], 'diagnostic')
        for key in counters:
            self.assertEqual(config[key]['state_class'], 'total_increasing')
            self.assertEqual(config[key]['entity_category'], 'diagnostic')
            self.assertEqual(config[key]['accuracy_decimals'], 0)
        health = ['controller_connected', 'iq_connected']
        config = self.schema('binary_sensor')({key: {'name': key} for key in health})
        for key in health:
            self.assertEqual(config[key]['device_class'], 'connectivity')
            self.assertEqual(config[key]['entity_category'], 'diagnostic')

    def test_iq_timing(self):
        CORE.reset()
        schema = importlib.import_module('iq2020').CONFIG_SCHEMA
        poll, stale = 'iq_poll_interval', 'iq_stale_timeout'
        self.assertNotIn(poll, schema({}))
        self.assertNotIn(stale, schema({}))
        config = schema({poll: '4min', stale: '5min'})
        self.assertEqual(config[poll].total_milliseconds, 240000)
        self.assertEqual(config[stale].total_milliseconds, 300000)
        schema({poll: '5s', stale: '10s'})
        schema({poll: '355s', 'polling_rate': 120})
        schema({stale: '24h'})
        for invalid in [{poll: '4999ms'}, {stale: '9s'}, {stale: '25h'},
                        {poll: '0s'}, {poll: '296s'}, {poll: '1min', stale: '64s'},
                        {poll: '5min', stale: '4min'}]:
            with self.subTest(invalid=invalid), self.assertRaises(cv.Invalid):
                schema(invalid)

    def test_iq_streak_and_time_source(self):
        key = 'iq_consecutive_failures'
        streak = self.schema('sensor')({key: {'name': 'Misses'}})[key]
        self.assertEqual(streak['state_class'], 'measurement')
        self.assertEqual(streak['entity_category'], 'diagnostic')
        schema = self.schema('text_sensor')
        config = {'iq_last_response': {'name': 'Last IQ reply'}}
        with self.assertRaisesRegex(cv.Invalid, 'requires component time'):
            schema(config)
        CORE.loaded_integrations.add('time')
        self.assertEqual(schema(config)['iq_last_response']['entity_category'], 'diagnostic')

    def test_diagnostic_update_interval(self):
        CORE.reset()
        schema = importlib.import_module('iq2020').CONFIG_SCHEMA
        field = 'diagnostic_update_interval'
        self.assertEqual(schema({})[field].total_milliseconds, 5000)
        for value, ms in [('1s', 1000), ('30s', 30000), ('1min', 60000), ('24h', 86400000)]:
            with self.subTest(value=value):
                self.assertEqual(schema({field: value})[field].total_milliseconds, ms)
        for invalid in ['0s', '999ms', '-1s', '25h', 'never']:
            with self.subTest(value=invalid):
                with self.assertRaises(cv.Invalid):
                    schema({field: invalid})

    def test_firmware_revision_is_independent_of_controller_version(self):
        config = self.schema('text_sensor')({'firmware_revision': {'name': 'Firmware revision'}})
        self.assertEqual(config['firmware_revision']['entity_category'], 'diagnostic')
        self.assertNotIn('versionstr', config)

    def test_revision_uses_component_checkout_and_handles_local_copies(self):
        revision = importlib.import_module('iq2020.text_sensor').component_revision
        with tempfile.TemporaryDirectory() as work:
            def git(*args):
                return subprocess.check_output(['git', *args], cwd=work, text=True).strip()

            component = Path(work) / 'components' / 'iq2020'
            component.mkdir(parents=True)
            source = component / 'iq2020.cpp'
            source.write_text('// original')
            self.assertEqual(revision(component), 'unknown')
            git('init', '--quiet')
            self.assertEqual(revision(component), 'unknown')
            git('add', 'components')
            git('-c', 'user.name=Test', '-c', 'user.email=test@example.org',
                '-c', 'commit.gpgsign=false', 'commit', '-qm', 'fixture')
            sha = git('rev-parse', 'HEAD')[:12]
            self.assertEqual(revision(component), sha)
            source.write_text('// modified')
            self.assertEqual(revision(component), sha + '-dirty')

    def test_duration_metadata_preserves_values(self):
        fields = {'iq_hoursleft': 'h', 'salt_cartridge_age_days': 'd', 'salt_days_since_manual_test': 'd', 'salt_generation_hours': 'h'}
        config = self.schema('sensor')({key: {'name': key} for key in fields})
        for key, unit in fields.items():
            self.assertEqual(config[key]['unit_of_measurement'], unit)
            self.assertEqual(config[key]['device_class'], 'duration')
            self.assertNotIn('filters', config[key])
        self.assertEqual(config['iq_hoursleft']['state_class'], 'measurement')
        self.assertEqual(config['salt_generation_hours']['state_class'], 'total_increasing')

if __name__ == '__main__':
    unittest.main()
