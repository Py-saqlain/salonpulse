"""No database access: debug parsing, precedence and safe failure provenance."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from pydantic import ValidationError
from app.core.config import Settings
from app.core.config_diagnostics import debug_source_summary
from app.deployment import safe_diagnostic
from test_http_security import production_values


class DebugConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.process_environment = dict(os.environ)
        self.environment=patch.dict(os.environ,{},clear=True)
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def test_native_boolean_parser_accepts_false_and_rejects_malformed_values(self):
        for value in ('false','False','FALSE','0','off','no'):
            with self.subTest(value=value),patch.dict(os.environ,{'DEBUG':value}):
                self.assertFalse(Settings(_env_file=None).debug)
        for value in ('release',' false ','"false"','not-a-boolean'):
            with self.subTest(value=value),patch.dict(os.environ,{'DEBUG':value}):
                with self.assertRaises(ValidationError):Settings(_env_file=None)

    def test_inherited_debug_overrides_valid_dotenv_and_reproduces_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            file=Path(directory)/'sample.env';file.write_text('DEBUG=false\n')
            with patch.dict(os.environ,{'DEBUG':'release'}):
                with self.assertRaises(ValidationError):Settings(_env_file=file)
                summary=debug_source_summary(env_file=file)
                self.assertIn('debug_source=process:DEBUG',summary)
                self.assertIn('debug_parse=invalid',summary)
                self.assertNotIn('release',summary)

    def test_namespace_overrides_malformed_or_true_legacy_debug(self):
        for value in ('release','true'):
            with patch.dict(os.environ,{'DEBUG':value,'SALONPULSE_DEBUG':'false'}):
                self.assertFalse(Settings(_env_file=None).debug)
                self.assertIn('debug_source=process:SALONPULSE_DEBUG',debug_source_summary())

    def test_invalid_namespace_never_falls_back_to_false(self):
        with patch.dict(os.environ,{'DEBUG':'false','SALONPULSE_DEBUG':'invalid-private-marker'}):
            with self.assertRaises(ValidationError) as caught:Settings(_env_file=None)
            diagnostic=safe_diagnostic(caught.exception)
        self.assertIn('SETTINGS_INVALID:SALONPULSE_DEBUG',diagnostic)
        self.assertIn('debug_parse=invalid',diagnostic)
        self.assertNotIn('invalid-private-marker',diagnostic)

    def test_source_priority_is_init_environment_dotenv_default(self):
        with tempfile.TemporaryDirectory() as directory:
            file=Path(directory)/'sample.env';file.write_text('SALONPULSE_DEBUG=true\n')
            self.assertTrue(Settings(_env_file=file).debug)
            with patch.dict(os.environ,{'DEBUG':'false'}):
                self.assertFalse(Settings(_env_file=file).debug)
                self.assertTrue(Settings(_env_file=file,debug=True).debug)
            file.write_text('DEBUG=true\n')
            with patch.dict(os.environ,{'SALONPULSE_DEBUG':'false'}):
                config=Settings(_env_file=file)
                self.assertFalse(config.debug)
                self.assertFalse(Settings.model_validate(config.model_dump()).debug)
        self.assertFalse(Settings(_env_file=None).debug)

    def test_namespaced_true_remains_forbidden_in_production(self):
        data=production_values();data.pop('debug')
        with patch.dict(os.environ,{'DEBUG':'false','SALONPULSE_DEBUG':'true'}):
            with self.assertRaises(ValidationError) as caught:Settings(_env_file=None,**data)
            self.assertIn('DEBUG_HTTPS_POLICY',safe_diagnostic(caught.exception))
        with patch.dict(os.environ,{'DEBUG':'release','SALONPULSE_DEBUG':'false'}):
            self.assertFalse(Settings(_env_file=None,**data).debug)

    def test_linux_case_collision_is_reported_without_values(self):
        # A plain mapping reproduces Linux case-sensitive keys even on Windows.
        summary=debug_source_summary({'DEBUG':'false','debug':'private-marker'},env_file='nonexistent')
        self.assertIn('case_collision=true',summary)
        self.assertIn('debug_parse=invalid',summary)
        self.assertNotIn('private-marker',summary)

    def test_startup_fails_safely_before_any_database_access(self):
        env={**self.process_environment,'SALONPULSE_DEBUG':'private-invalid-marker','DEBUG':'false',
             'DATABASE_URL':'must-not-be-used','PYTHONDONTWRITEBYTECODE':'1'}
        result=subprocess.run([sys.executable,'-B','-m','app.deployment','check-runtime'],
            cwd=Path(__file__).resolve().parents[1],env=env,capture_output=True,timeout=20)
        output=(result.stdout+result.stderr).decode()
        self.assertEqual(result.returncode,78)
        self.assertIn('debug_source=process:SALONPULSE_DEBUG',output)
        self.assertNotIn('private-invalid-marker',output)
        self.assertNotIn('must-not-be-used',output)
        self.assertNotIn('Traceback',output)

    def test_diagnostics_cover_dotenv_default_and_literal_formatting(self):
        with tempfile.TemporaryDirectory() as directory:
            file=Path(directory)/'sample.env'
            self.assertIn('debug_source=default',debug_source_summary({},file))
            file.write_text('SALONPULSE_DEBUG=false\n')
            self.assertIn('debug_source=dotenv:SALONPULSE_DEBUG',debug_source_summary({},file))
            summary=debug_source_summary({'SALONPULSE_DEBUG':' false '},file)
            self.assertIn('surrounding_whitespace=true',summary)
            self.assertIn('debug_parse=invalid',summary)
            summary=debug_source_summary({'SALONPULSE_DEBUG':'"false"'},file)
            self.assertIn('leading_quote=true',summary)

    def test_alias_priority_survives_linux_case_sensitive_environment_keys(self):
        from pydantic_settings.sources import EnvSettingsSource
        # Patch only the raw source read so Windows cannot fold the keys first.
        def simulated_environment(source):
            return {'debug':'release','salonpulse_debug':'false'}
        with patch.object(EnvSettingsSource,'_load_env_vars',simulated_environment):
            self.assertFalse(Settings(_env_file=None).debug)

    def test_real_http_startup_with_namespaced_false_and_inherited_invalid_debug(self):
        import json
        import socket
        import time
        from urllib.error import URLError
        from urllib.request import Request, urlopen
        host='salonpulse-api.onrender.com'
        valid=production_values()
        # A deliberately nonexistent DB host ensures /health needs no DB access.
        env={**self.process_environment,'APP_ENV':'production','DEBUG':'release',
             'SALONPULSE_DEBUG':'false','HTTPS_ONLY':'true','DOCS_ENABLED':'false',
             'DATABASE_URL':valid['database_url'],'JWT_SECRET_KEY':valid['jwt_secret_key'],
             'JWT_ISSUER':'https://'+host,'JWT_AUDIENCE':'salonpulse-web',
             'CORS_ORIGINS':json.dumps(['https://'+host]),
             'TRUSTED_HOSTS':json.dumps(['stale.onrender.com']),
             'PROXY_MODE':'render_free','TRUSTED_PROXIES':'[]',
             'RENDER_PUBLIC_INGRESS_ONLY':'true','EXPECTED_RENDER_SERVICE_ID':'srv-test123',
             'RENDER':'true','RENDER_SERVICE_ID':'srv-test123','RENDER_EXTERNAL_HOSTNAME':host,
             'RENDER_EXTERNAL_URL':'https://'+host,'PYTHONDONTWRITEBYTECODE':'1'}
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        child=subprocess.Popen([sys.executable,'-B','-m','app.serve','--host','127.0.0.1',
             '--port',str(port)],cwd=Path(__file__).resolve().parents[1],env=env,
             stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(80):
                self.assertIsNone(child.poll(),'Namespaced debug HTTP server exited')
                try:
                    message=Request(f'http://127.0.0.1:{port}/health',headers={'Host':host})
                    with urlopen(message,timeout=1) as response:
                        self.assertEqual(response.status,200)
                        self.assertEqual(json.load(response),{'status':'ok'})
                        self.assertEqual(response.headers['Strict-Transport-Security'],'max-age=31536000')
                    break
                except URLError:time.sleep(.1)
            else:self.fail('Namespaced debug HTTP startup timed out')
        finally:
            child.terminate();child.wait(timeout=10)
