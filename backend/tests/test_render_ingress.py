import asyncio
import io
import os
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch
from pydantic import ValidationError
from app.core.config import Settings
from app import deployment
from app.main import create_app
from test_config_cors import request
from test_http_security import production_values

PLATFORM = dict(RENDER='true', RENDER_SERVICE_ID='srv-example123',
    RENDER_EXTERNAL_HOSTNAME='salonpulse-api.onrender.com',
    RENDER_EXTERNAL_URL='https://salonpulse-api.onrender.com')
def values():
    return {**production_values(), 'proxy_mode':'render_free',
        'expected_render_service_id':'srv-example123','render_public_ingress_only':True,
        'trusted_hosts':['salonpulse-api.onrender.com']}

class RenderIngressTests(unittest.TestCase):
    def test_requires_pinned_platform_and_public_topology(self):
        for missing in PLATFORM:
            with patch.dict(os.environ,{k:v for k,v in PLATFORM.items() if k!=missing},clear=True):
                with self.assertRaises(ValidationError):Settings(_env_file=None,**values())
        with patch.dict(os.environ,PLATFORM,clear=True):
            for invalid in ({'expected_render_service_id':'srv-other'},{'render_public_ingress_only':False},
                {'trusted_proxies':['127.0.0.1']},{'https_only':False},
                {'trusted_hosts':['other.onrender.com']},{'app_env':'development'}):
                with self.subTest(invalid=invalid),self.assertRaises(ValidationError):
                    Settings(_env_file=None,**{**values(),**invalid})

    def test_https_host_and_spoofed_forwarding(self):
        with patch.dict(os.environ,PLATFORM,clear=True):app=create_app(Settings(_env_file=None,**values()))
        response=asyncio.run(request(app,host=PLATFORM['RENDER_EXTERNAL_HOSTNAME'],
            extra_headers=[('x-forwarded-proto','http'),('x-forwarded-for','not-an-ip')]))
        self.assertEqual(response[0],200)
        self.assertIn('strict-transport-security',response[1])
        self.assertEqual(asyncio.run(request(app,host='attacker.example'))[0],400)

    def test_spoofed_ip_rotation_cannot_bypass_rate_limit(self):
        with patch.dict(os.environ,PLATFORM,clear=True):
            app=create_app(Settings(_env_file=None,**{**values(),'login_rate_limit':1}))
        first=asyncio.run(request(app,method='POST',path='/api/auth/login',body=b'{}',
            host=PLATFORM['RENDER_EXTERNAL_HOSTNAME'],client=('192.0.2.1',123)))
        self.assertEqual(first[0],422)
        second=asyncio.run(request(app,method='POST',path='/api/auth/login',body=b'{}',
            host=PLATFORM['RENDER_EXTERNAL_HOSTNAME'],client=('192.0.2.2',124),
            extra_headers=[('x-forwarded-for','198.51.100.1'),('x-forwarded-proto','https')]))
        self.assertEqual(second[0],429)
        self.assertIn('retry-after',second[1])

    def test_diagnostics_redact_inputs_and_exception_text(self):
        private='private-value-must-never-appear'
        with patch.dict(os.environ,{},clear=True):
            try:Settings(_env_file=None,debug=private)
            except ValidationError as error:self.assertTrue(deployment.safe_diagnostic(error).startswith('SETTINGS_INVALID:DEBUG; debug_source='))
        output=io.StringIO()
        with patch.object(deployment,'check_runtime',side_effect=RuntimeError(private)),redirect_stderr(output):
            self.assertEqual(deployment.main(['check-runtime']),78)
        self.assertNotIn(private,output.getvalue())

    def test_explicit_mode_still_requires_proxy_configuration(self):
        import app.core.config as module
        with patch.dict(os.environ,{},clear=True):config=Settings(_env_file=None,**production_values())
        with patch.object(module,'settings',config),self.assertRaisesRegex(deployment.DeploymentError,'PROXY_CONFIGURATION'):
            deployment.check_runtime()

    def test_platform_failure_code_is_specific_and_redacted(self):
        with patch.dict(os.environ, {**PLATFORM,'RENDER_SERVICE_ID':'srv-other'}, clear=True):
            try: Settings(_env_file=None,**values())
            except ValidationError as error:
                self.assertEqual(deployment.safe_diagnostic(error),
                    'SETTINGS_INVALID:EXPECTED_RENDER_SERVICE_ID_MISMATCH')
            else:self.fail('Wrong service identity was accepted')

    def test_database_target_failure_identifies_exact_check(self):
        from pydantic import SecretStr
        import secrets
        value=SecretStr('postgresql+psycopg://salonpulse_runtime:'+secrets.token_urlsafe(32)
            +'@ep-example.neon.tech/salonpulse_prod?sslmode=verify-full&sslrootcert=system')
        with self.assertRaisesRegex(deployment.DeploymentError,'DEPLOY_DATABASE_HOST_MISMATCH'):
            deployment.target_url(value,'ep-other.neon.tech','salonpulse_prod','salonpulse_runtime')
        with self.assertRaisesRegex(deployment.DeploymentError,'DATABASE_RUNTIME_OR_MIGRATION_ROLE_MISMATCH'):
            deployment.target_url(value,'ep-example.neon.tech','salonpulse_prod','salonpulse_migrator')
