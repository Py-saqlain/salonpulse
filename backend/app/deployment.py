"""Explicit deployment checks/migrations. Never invoked by application imports."""
import argparse
from pathlib import Path
import sys

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict, SettingsError
from sqlalchemy import create_engine, inspect, pool, text
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parents[1]
TABLES = {'businesses', 'users', 'customers', 'staff', 'services', 'appointments',
          'payments', 'payment_intents', 'audit_logs'}
APPEND_ONLY = {'payments', 'audit_logs'}


class DeploymentError(Exception):
    def __init__(self, code="DEPLOYMENT_POLICY"):
        self.code = code
        super().__init__(code)


def safe_diagnostic(error):
    """Only fixed codes and declared field names; never exception text/inputs."""
    if isinstance(error, DeploymentError):
        return error.code
    if isinstance(error, ValidationError):
        fields = {'SALONPULSE_DEBUG','app_name','app_env','debug','database_url','jwt_secret_key',
                  'cors_origins','trusted_hosts','trusted_proxies','proxy_mode',
                  'render_public_ingress_only','expected_render_service_id',
                  'https_only','docs_enabled','jwt_issuer','jwt_audience',
                  'access_token_expire_minutes','login_rate_limit','registration_rate_limit',
                  'migration_database_url','deploy_database_host','deploy_database_name'}
        names = sorted({str(e['loc'][0]).upper() for e in error.errors(
            include_input=False, include_context=False, include_url=False)
            if e['loc'] and e['loc'][0] in fields})
        if names:
            code = 'SETTINGS_INVALID:' + ','.join(names)
            if {'DEBUG', 'SALONPULSE_DEBUG'} & set(names):
                from app.core.config_diagnostics import debug_source_summary
                code += '; ' + debug_source_summary()
            return code
        render_codes = ('RENDER_MODE_REQUIRES_PRODUCTION_HTTPS',
                        'RENDER_MODE_REQUIRES_EMPTY_TRUSTED_PROXIES',
                        'RENDER_PUBLIC_INGRESS_ONLY_REQUIRED','RENDER_PLATFORM_REQUIRED',
                        'EXPECTED_RENDER_SERVICE_ID_MISMATCH','RENDER_HOST_IDENTITY_MISMATCH',
                        'RENDER_EXTERNAL_HOSTNAME_INVALID','RENDER_EXTERNAL_URL_INVALID_OR_MISMATCH')
        policies = {**{code:code for code in render_codes},
            'Production requires DEBUG=false and HTTPS_ONLY=true':'DEBUG_HTTPS_POLICY',
            'Production requires explicit HTTPS frontend CORS origins':'CORS_ORIGINS_POLICY',
            'Production requires explicit deployment TRUSTED_HOSTS':'TRUSTED_HOSTS_POLICY',
            'Production requires JWT_ISSUER and JWT_AUDIENCE':'JWT_ISSUER_AUDIENCE_POLICY',
            'Production access tokens must expire within 60 minutes':'TOKEN_EXPIRY_POLICY',
            'Production requires a strong independently generated JWT secret':'JWT_SECRET_KEY_POLICY',
            'Production requires PostgreSQL credentials and sslmode=verify-full':'DATABASE_URL_TLS_POLICY',
            'Render Free requires pinned platform identity, public-only ingress, HTTPS and no proxy trust':'RENDER_PLATFORM_INGRESS_POLICY',
        }
        messages = {e.get('msg','').removeprefix('Value error, ') for e in error.errors(
            include_input=False, include_context=False, include_url=False)}
        return 'SETTINGS_INVALID:' + ','.join(sorted({policies[m] for m in messages if m in policies}) or ['PRODUCTION_POLICY'])
    if isinstance(error, SettingsError):
        return 'SETTINGS_ENCODING:use JSON arrays for CORS_ORIGINS,TRUSTED_HOSTS,TRUSTED_PROXIES'
    code = getattr(getattr(error, 'orig', None), 'sqlstate', None)
    return {'28P01':'DATABASE_AUTHENTICATION', '3D000':'DATABASE_NOT_FOUND',
            '42501':'DATABASE_PERMISSIONS'}.get(code, 'DATABASE_OR_CONFIGURATION_ERROR')


class MigrationSettings(BaseSettings):
    model_config = SettingsConfigDict(extra='ignore', hide_input_in_errors=True, env_file_encoding='utf-8')
    migration_database_url: SecretStr
    deploy_database_host: str = Field(min_length=1)
    deploy_database_name: str = 'salonpulse_prod'


def target_url(value, host, database, role):
    """Exact operator-selected Neon target; no development/local/pooler fallback."""
    if value is None:
        raise DeploymentError('DATABASE_URL_MISSING')
    url = make_url(value.get_secret_value())
    checks = {
        'DATABASE_DRIVER': url.drivername == 'postgresql+psycopg',
        'DEPLOY_DATABASE_HOST_MISMATCH': url.host == host and host.endswith('.neon.tech') and '-pooler' not in host,
        'DEPLOY_DATABASE_NAME_MISMATCH': url.database == database and database == 'salonpulse_prod',
        'DATABASE_RUNTIME_OR_MIGRATION_ROLE_MISMATCH': url.username == role,
        'DATABASE_PASSWORD_POLICY': len(url.password or '') >= 16 and len(set(url.password or '')) >= 8,
        'DATABASE_TLS_POLICY': url.query.get('sslmode') == 'verify-full' and bool(url.query.get('sslrootcert')),
        'DATABASE_OPTIONS_NOT_ALLOWED': 'options' not in url.query,
    }
    for code, valid in checks.items():
        if not valid:
            raise DeploymentError(code)
    return url


def migration_config(connection):
    config = Config(str(BACKEND / 'alembic.ini'))
    config.attributes.update(connection=connection, skip_logging_configuration=True)
    return config


def require_limited_role(connection, role):
    actual = connection.execute(text('''SELECT current_user, rolsuper, rolcreatedb,
        rolcreaterole, rolreplication, rolbypassrls, rolinherit FROM pg_roles
        WHERE rolname = current_user''')).one()
    if actual[0] != role or any(actual[1:]):
        raise DeploymentError('DATABASE_ROLE_FLAGS')
    if connection.scalar(text('''SELECT EXISTS (SELECT 1 FROM pg_auth_members
        WHERE member = (SELECT oid FROM pg_roles WHERE rolname = current_user))''')):
        raise DeploymentError('DATABASE_ROLE_MEMBERSHIP')


def runtime_policy(connection):
    require_limited_role(connection, 'salonpulse_runtime')
    for privilege in ('CREATE', 'TEMP'):
        if connection.scalar(text('SELECT has_database_privilege(current_user,current_database(),:p)'), {'p': privilege}):
            raise DeploymentError('DATABASE_GRANTS_OR_SCHEMA')
    if connection.scalar(text("SELECT has_schema_privilege(current_user,'public','CREATE')")):
        raise DeploymentError('DATABASE_GRANTS_OR_SCHEMA')
    for table in TABLES | {'alembic_version'}:
        owner = connection.scalar(text('''SELECT pg_get_userbyid(c.relowner) FROM pg_class c
            JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relname=:t'''), {'t': table})
        if owner != 'salonpulse_migrator':
            raise DeploymentError('DATABASE_GRANTS_OR_SCHEMA')
        allowed = {'SELECT'} if table == 'alembic_version' else {'SELECT', 'INSERT'} if table in APPEND_ONLY else {'SELECT', 'INSERT', 'UPDATE', 'DELETE'}
        for privilege in ('SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER'):
            granted = connection.scalar(text('SELECT has_table_privilege(current_user,:t,:p)'), {'t': 'public.' + table, 'p': privilege})
            if bool(granted) != (privilege in allowed):
                raise DeploymentError('DATABASE_GRANTS_OR_SCHEMA')


def revision(connection):
    tables = set(inspect(connection).get_table_names(schema='public'))
    if 'alembic_version' not in tables:
        if tables:
            raise DeploymentError('DATABASE_GRANTS_OR_SCHEMA')
        return 'empty'
    if tables != TABLES | {'alembic_version'}:
        raise DeploymentError('DATABASE_GRANTS_OR_SCHEMA')
    rows = connection.scalars(text('SELECT version_num FROM public.alembic_version')).all()
    if len(rows) != 1:
        raise DeploymentError('DATABASE_GRANTS_OR_SCHEMA')
    return rows[0]


def migrate(config, expected):
    url = target_url(config.migration_database_url, config.deploy_database_host,
                     config.deploy_database_name, 'salonpulse_migrator')
    engine = create_engine(url, poolclass=pool.NullPool, echo=False, hide_parameters=True,
                           connect_args={'connect_timeout': 10})
    try:
        with engine.begin() as connection:
            require_limited_role(connection, 'salonpulse_migrator')
            connection.exec_driver_sql('SET LOCAL search_path=public')
            connection.exec_driver_sql("SET LOCAL lock_timeout='5s'")
            connection.exec_driver_sql("SET LOCAL statement_timeout='60s'")
            if not connection.scalar(text('SELECT pg_try_advisory_xact_lock(739115042)')):
                raise DeploymentError()
            if revision(connection) != expected:
                raise DeploymentError()
            command.upgrade(migration_config(connection), 'head')
            connection.exec_driver_sql((BACKEND / 'scripts/neon-runtime-grants.sql').read_text(encoding='utf-8'))
        with engine.begin() as connection:
            check = migration_config(connection)
            check.attributes['read_only'] = True
            command.check(check)
        print('Migration and runtime grants completed; schema comparison passed.')
    finally:
        engine.dispose()


def check_runtime():
    from app.core.config import settings
    import os
    if not settings.production:
        raise DeploymentError('APP_ENV_MUST_BE_PRODUCTION')
    if settings.proxy_mode == 'explicit' and not settings.trusted_proxies:
        raise DeploymentError('PROXY_CONFIGURATION:configure verified peers or pinned Render Free mode')
    from app.core.config_diagnostics import debug_source_summary
    print('Runtime settings and transport policy verified; ' + debug_source_summary(), flush=True)
    if settings.proxy_mode == 'render_free':
        print('Render public origin verified: https://' + settings.trusted_hosts[0], flush=True)
    url = target_url(settings.database_url, os.environ.get('DEPLOY_DATABASE_HOST', ''),
                     os.environ.get('DEPLOY_DATABASE_NAME', ''), 'salonpulse_runtime')
    ca = url.query['sslrootcert']
    if ca != 'system' and not Path(ca).is_file():
        raise DeploymentError('DATABASE_CA_FILE_UNAVAILABLE')
    engine = create_engine(url, poolclass=pool.NullPool, echo=False, hide_parameters=True,
                           connect_args={'connect_timeout': 10, 'options': '-c statement_timeout=5000'})
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql('SET TRANSACTION READ ONLY')
            runtime_policy(connection)
            scripts = ScriptDirectory.from_config(Config(str(BACKEND / 'alembic.ini')))
            if revision(connection) != scripts.get_current_head():
                raise DeploymentError('DATABASE_MIGRATION_HEAD')
        print('Runtime configuration, role permissions and migration head verified.')
    finally:
        engine.dispose()


def main(argv=None):
    parser = argparse.ArgumentParser(description='Guarded Neon release checks; no credentials on the command line.')
    parser.add_argument('operation', choices=['check-runtime', 'migrate'])
    parser.add_argument('--env-file', type=Path, help='Private migration settings file, never the development .env')
    parser.add_argument('--expected-revision', help='Reviewed current revision, or empty for the first release')
    args = parser.parse_args(argv)
    try:
        if args.operation == 'migrate':
            if not args.expected_revision or (args.env_file and args.env_file.resolve() == BACKEND / '.env'):
                raise DeploymentError()
            migrate(MigrationSettings(_env_file=args.env_file), args.expected_revision)
        else:
            check_runtime()
        return 0
    except Exception as error:
        print('Deployment verification failed [' + safe_diagnostic(error) + ']. No private values logged.', file=sys.stderr)
        return 78


if __name__ == '__main__':
    raise SystemExit(main())
