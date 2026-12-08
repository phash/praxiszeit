"""Tests for the native installer's PostgreSQL lifecycle decision logic in
``praxiszeit-server.py``.

The orchestrator script is intentionally not importable as a normal module
(hyphenated filename, runs as the Windows/systemd service entry point), so we
load it via importlib. We only cover the *pure* decision logic here — the
subprocess / Windows-service orchestration is exercised by the manual
post-build install test, not by unit tests.

Regression guard for the native-Windows reinit bug: a foreign PostgreSQL data
directory (EDB leftover, scram auth, "postgres" superuser) used to make
pg_setup_database's trust-based psql calls hang forever on a password prompt.
The cluster marker lets cmd_start tell our own trust-bootstrapped cluster apart
from a foreign one and reinitialize cleanly.
"""
import importlib.util
import os
from pathlib import Path
from unittest.mock import patch

import pytest

# --- Load the hyphenated orchestrator script as a module ----------------------
# Resolves to <repo>/praxiszeit-server.py on the host (backend/tests/ → repo
# root). The docker backend image only copies the backend/ build context to
# /app, so the orchestrator script is NOT present there — skip the whole module
# rather than erroring 44× when it is unreachable (e.g. `docker compose exec
# backend pytest`, which local-ci uses). These tests run on the host / native
# build env, mirroring how test_tenant_rls/test_concurrency are env-scoped.
_SERVER_PATH = Path(__file__).resolve().parents[2] / "praxiszeit-server.py"

pytestmark = pytest.mark.skipif(
    not _SERVER_PATH.exists(),
    reason=f"praxiszeit-server.py not reachable at {_SERVER_PATH} "
    "(native orchestrator not present, e.g. inside the docker backend container)",
)


@pytest.fixture(scope="module")
def srv():
    spec = importlib.util.spec_from_file_location("praxiszeit_server", _SERVER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def _fresh_pg_port(srv):
    """pg_port() is memoized per process; every test starts uncached."""
    srv.pg_port.cache_clear()
    yield
    srv.pg_port.cache_clear()


# --- Cluster marker / "is this our cluster" ----------------------------------

class TestClusterMarker:
    def test_marker_absent_means_not_ours(self, srv, tmp_path, monkeypatch):
        monkeypatch.setattr(srv, "PG_DATA", tmp_path)
        assert srv._pg_data_is_ours() is False

    def test_marker_present_means_ours(self, srv, tmp_path, monkeypatch):
        monkeypatch.setattr(srv, "PG_DATA", tmp_path)
        (tmp_path / srv.PG_CLUSTER_MARKER).write_text("praxiszeit-managed\n", encoding="utf-8")
        assert srv._pg_data_is_ours() is True

    def test_marker_constant_is_dotfile(self, srv):
        # Must live inside PGDATA without colliding with PostgreSQL's own files.
        assert srv.PG_CLUSTER_MARKER.startswith(".")
        assert srv.PG_CLUSTER_MARKER not in ("PG_VERSION", "postgresql.conf", "pg_hba.conf")


class TestQuarantinePgData:
    def test_quarantine_preserves_old_dir_and_recreates_empty(self, srv, tmp_path, monkeypatch):
        data = tmp_path / "db"
        data.mkdir()
        (data / "PG_VERSION").write_text("16\n")
        (data / "base").mkdir()
        monkeypatch.setattr(srv, "PG_DATA", data)

        backup = srv._quarantine_pg_data()

        # Fresh, empty data dir is recreated...
        assert data.is_dir()
        assert list(data.iterdir()) == []
        # ...and the old content is preserved under the backup, NOT deleted
        # (regression guard: never destroy a possibly-real cluster).
        assert backup.is_dir()
        assert (backup / "PG_VERSION").read_text() == "16\n"
        assert (backup / "base").is_dir()

    def test_quarantine_creates_dir_when_missing(self, srv, tmp_path, monkeypatch):
        data = tmp_path / "db"
        monkeypatch.setattr(srv, "PG_DATA", data)

        srv._quarantine_pg_data()

        assert data.is_dir()


# --- PG identifier / password escaping (regression) --------------------------

class TestIdentifierAndEscaping:
    def test_valid_identifier_passes_through(self, srv):
        assert srv._validate_pg_identifier("praxiszeit_app") == "praxiszeit_app"

    @pytest.mark.parametrize("bad", ["1abc", "drop;table", "user name", "a-b", "naïve"])
    def test_invalid_identifier_rejected(self, srv, bad):
        with pytest.raises(ValueError):
            srv._validate_pg_identifier(bad)

    def test_password_single_quotes_doubled(self, srv):
        assert srv._escape_pg_password("a'b") == "a''b"
        assert srv._escape_pg_password("no-quotes") == "no-quotes"


# --- Windows service name constant -------------------------------------------

def test_pg_service_name_matches_installer(srv):
    # setup.bat registers the EDB service under this exact name; the server
    # must use the same name so it can detect/unregister a leftover service.
    assert srv.PG_SERVICE_NAME == "PraxisZeit-PostgreSQL"


# --- VC++ runtime diagnostic (Windows DLL-load failure) ----------------------

class TestVcRuntimeDiagnostic:
    """Field report 2026-05-26: on a fresh Windows the bundled PostgreSQL
    binaries could not be loaded because the Microsoft Visual C++ Redistributable
    was missing (setup.bat ran the EDB installer with ``--install_runtimes 0``).
    ``initdb.exe`` exited with 3221225781 = 0xC0000135 (STATUS_DLL_NOT_FOUND)
    and the NSSM service looped forever on an opaque ``CalledProcessError``.
    ``_check_pg_launchable`` turns that exit code into a clear, actionable error
    so the service log says *what to install* instead of dumping a stack trace.
    """

    def test_dll_not_found_raises_actionable_error(self, srv, monkeypatch):
        monkeypatch.setattr(srv, "IS_WINDOWS", True)
        with pytest.raises(srv.PgRuntimeMissingError) as exc:
            srv._check_pg_launchable(3221225781, "initdb.exe")
        msg = str(exc.value)
        assert "initdb.exe" in msg                 # names the failing binary
        assert srv.VC_REDIST_URL in msg            # points at the actual fix

    def test_signed_int_variant_also_detected(self, srv, monkeypatch):
        # Some Python/Windows combos surface the NTSTATUS as its signed twin.
        monkeypatch.setattr(srv, "IS_WINDOWS", True)
        with pytest.raises(srv.PgRuntimeMissingError):
            srv._check_pg_launchable(-1073741515, "postgres.exe")

    def test_dll_init_failed_also_detected(self, srv, monkeypatch):
        monkeypatch.setattr(srv, "IS_WINDOWS", True)
        with pytest.raises(srv.PgRuntimeMissingError):
            srv._check_pg_launchable(0xC0000142, "initdb.exe")

    def test_success_is_noop(self, srv, monkeypatch):
        monkeypatch.setattr(srv, "IS_WINDOWS", True)
        srv._check_pg_launchable(0, "initdb.exe")  # must not raise

    def test_ordinary_failure_is_noop(self, srv, monkeypatch):
        # A normal initdb failure (e.g. "directory not empty", rc=1) must fall
        # through to CalledProcessError, NOT be mis-reported as a missing runtime.
        monkeypatch.setattr(srv, "IS_WINDOWS", True)
        srv._check_pg_launchable(1, "initdb.exe")  # must not raise

    def test_non_windows_is_noop(self, srv, monkeypatch):
        # The same magic number on Linux means something else entirely.
        monkeypatch.setattr(srv, "IS_WINDOWS", False)
        srv._check_pg_launchable(3221225781, "initdb")  # must not raise


# --- cmd_start: lost-credentials recovery ------------------------------------

class TestLostCredentialsFailFast:
    """Regression guard for the M5 audit finding: when ``config/.db-credentials``
    is lost but the data directory still carries our cluster marker, the old
    code path would call ``pg_setup_database`` against the scram-hardened
    cluster — which then hangs or errors opaquely. ``cmd_start`` must instead
    fail fast with a clear pointer to the recovery docs.
    """

    def _wire_paths(self, srv, tmp_path, monkeypatch, *, marker, creds):
        data = tmp_path / "db"
        data.mkdir()
        # Make ``any(PG_DATA.iterdir())`` true so ``needs_initdb`` is False.
        (data / "PG_VERSION").write_text("16\n")
        if marker:
            (data / srv.PG_CLUSTER_MARKER).write_text("praxiszeit-managed\n", encoding="utf-8")
        config_dir = tmp_path / "config"
        config_dir.mkdir()
        if creds:
            (config_dir / ".db-credentials").write_text("SUPERUSER_PASSWORD=x\nAPP_PASSWORD=y\n")
        monkeypatch.setattr(srv, "PG_DATA", data)
        monkeypatch.setattr(srv, "CONFIG_DIR", config_dir)
        return data, config_dir

    def test_marker_present_creds_missing_exits_with_recovery_pointer(
        self, srv, tmp_path, monkeypatch, caplog
    ):
        self._wire_paths(srv, tmp_path, monkeypatch, marker=True, creds=False)
        monkeypatch.setattr(srv, "load_config", lambda: {})
        # Guard: if the fail-fast branch is missed, the next step would touch
        # the real cluster. Make the rest of cmd_start explode loudly instead.
        def _boom(*a, **kw):
            raise AssertionError("cmd_start fell through past the fail-fast branch")
        monkeypatch.setattr(srv, "pg_init", _boom)
        monkeypatch.setattr(srv, "pg_start", _boom)
        monkeypatch.setattr(srv, "pg_setup_database", _boom)
        monkeypatch.setattr(srv, "_quarantine_pg_data", _boom)

        with caplog.at_level("ERROR"), pytest.raises(SystemExit) as exc_info:
            srv.cmd_start(None)

        assert exc_info.value.code == 1
        # Must point the operator at the docs, not at a scram error.
        joined = " ".join(rec.message for rec in caplog.records)
        assert ".db-credentials" in joined
        assert "Disaster Recovery" in joined
        assert "INSTALL-NATIVE.md" in joined

    def test_marker_absent_creds_missing_still_quarantines(
        self, srv, tmp_path, monkeypatch
    ):
        """Sanity guard: the new fail-fast branch must NOT swallow the existing
        foreign-cluster recovery path. Marker absent + creds missing = the
        directory looks foreign, so cmd_start should still call the quarantine
        helper rather than aborting.
        """
        data, _ = self._wire_paths(srv, tmp_path, monkeypatch, marker=False, creds=False)
        monkeypatch.setattr(srv, "load_config", lambda: {})

        called = {"quarantine": 0, "init": 0, "start": 0, "setup": 0}

        def _quarantine():
            called["quarantine"] += 1
            backup = data.parent / "db.foreign-test"
            data.rename(backup)
            data.mkdir()
            return backup

        monkeypatch.setattr(srv, "_quarantine_pg_data", _quarantine)
        monkeypatch.setattr(srv, "pg_is_running", lambda: False)
        monkeypatch.setattr(srv, "pg_stop", lambda: None)
        # Stop cmd_start before it leaves the lifecycle section we care about.
        def _stop_here(*a, **kw):
            called["init"] += 1
            raise RuntimeError("STOP_AT_PG_INIT")
        monkeypatch.setattr(srv, "pg_init", _stop_here)

        with pytest.raises(RuntimeError, match="STOP_AT_PG_INIT"):
            srv.cmd_start(None)

        assert called["quarantine"] == 1
        assert called["init"] == 1


# --- M3: granular Windows ACLs (LOG_DIR != PG_DATA) --------------------------

class TestBuildIcaclsGrantArgs:
    """Pure-function tests for the icacls argv builder. Right-sizing the LOG_DIR
    ACL to Modify (instead of Full Control) is M3's anti-forensics hardening: a
    compromised NetworkService process must not be able to rewrite ACLs on the
    audit trail.
    """

    def test_default_is_full_control_for_backward_compat(self, srv, tmp_path):
        # Older call sites still invoke _win_grant_networkservice(path) without
        # a perms kwarg; the default must remain Full Control so PG_DATA keeps
        # working without per-caller updates.
        args = srv._build_icacls_grant_args(tmp_path)
        assert args[0] == "icacls"
        assert args[1] == str(tmp_path)
        assert "/grant" in args
        assert "*S-1-5-20:(OI)(CI)F" in args
        assert "/T" in args
        assert "/Q" in args

    def test_modify_perms_for_log_dir(self, srv, tmp_path):
        # M3: LOG_DIR gets (M)odify — no permission-change, no take-ownership.
        args = srv._build_icacls_grant_args(tmp_path, perms="M")
        assert "*S-1-5-20:(OI)(CI)M" in args
        # Negative guard: no accidental Full Control slipped in.
        assert "*S-1-5-20:(OI)(CI)F" not in args

    @pytest.mark.parametrize("perms,expected_ace", [
        ("F", "*S-1-5-20:(OI)(CI)F"),
        ("M", "*S-1-5-20:(OI)(CI)M"),
        ("R,W", "*S-1-5-20:(OI)(CI)R,W"),
    ])
    def test_perms_round_trip_into_ace(self, srv, tmp_path, perms, expected_ace):
        args = srv._build_icacls_grant_args(tmp_path, perms=perms)
        assert expected_ace in args

    def test_uses_locale_independent_networkservice_sid(self, srv, tmp_path):
        # S-1-5-20 is the well-known SID for NT AUTHORITY\NetworkService and
        # works on German/English/etc. Windows installations. Regression guard:
        # don't accidentally switch to the localized name "NetworkService"
        # (which breaks on de-DE Windows).
        args = srv._build_icacls_grant_args(tmp_path)
        joined = " ".join(args)
        assert "S-1-5-20" in joined
        assert "NetworkService" not in joined  # the localizable form, not the SID


class TestWinGrantNetworkservice:
    """The thin subprocess wrapper. We mock subprocess.run so the tests don't
    actually try to run icacls on Linux CI.
    """

    def test_log_dir_call_site_uses_modify_perms(self, srv, tmp_path):
        with patch.object(srv.subprocess, "run") as mock_run:
            srv._win_grant_networkservice(tmp_path, perms="M")
        mock_run.assert_called_once()
        argv = mock_run.call_args.args[0]
        assert "*S-1-5-20:(OI)(CI)M" in argv

    def test_pg_data_call_site_keeps_full_control(self, srv, tmp_path):
        with patch.object(srv.subprocess, "run") as mock_run:
            srv._win_grant_networkservice(tmp_path, perms="F")
        argv = mock_run.call_args.args[0]
        assert "*S-1-5-20:(OI)(CI)F" in argv

    def test_default_is_full_control(self, srv, tmp_path):
        # Backwards-compat: no perms kwarg = (F)ull (matches the pre-M3 signature).
        with patch.object(srv.subprocess, "run") as mock_run:
            srv._win_grant_networkservice(tmp_path)
        argv = mock_run.call_args.args[0]
        assert "*S-1-5-20:(OI)(CI)F" in argv


# --- M4: cmd_start branching matrix ------------------------------------------

class TestForeignPgIsolation:
    """#174: a foreign system PostgreSQL listening on TCP localhost:5432 must
    NEVER be mistaken for our bundled cluster.

    Field repro (Debian/Ubuntu host with system PG on :5432): ``pg_is_running``
    TCP-probed localhost:5432, got a false positive from the foreign server,
    so ``pg_start`` returned early ("already running") and our own cluster was
    never started. ``pg_setup_database`` then ran psql against a cluster that
    wasn't there (no socket) / the wrong one and crashed before writing
    ``.db-credentials`` → permanent crash-loop.

    Fix: on Unix the bundled cluster is socket-only (``listen_addresses = ''``)
    in ``DATA_DIR/run``. The running-check and every connection URL must target
    that unix socket, never TCP :5432. Windows has no unix sockets and keeps
    its TCP service unchanged.
    """

    def _capture_run(self, srv, monkeypatch):
        # Windows pg_is_running() runs pg_isready and then pg_ctl status; keep
        # the pg_isready probe as "argv" and every call in "calls".
        captured = {"calls": []}

        def _run(argv, *a, **kw):
            captured["calls"].append(list(argv))
            if "pg_isready" in Path(str(argv[0])).name:
                captured["argv"] = list(argv)
            from unittest.mock import MagicMock
            m = MagicMock()
            m.returncode = 0
            return m

        monkeypatch.setattr(srv.subprocess, "run", _run)
        return captured

    def test_pg_is_running_unix_probes_own_socket_not_tcp(
        self, srv, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(srv, "IS_WINDOWS", False)
        monkeypatch.setattr(srv, "DATA_DIR", tmp_path)
        captured = self._capture_run(srv, monkeypatch)

        srv.pg_is_running()

        argv = captured["argv"]
        # -h must point at OUR socket directory, never a TCP host that a foreign
        # system PostgreSQL on :5432 would happily answer.
        assert str(tmp_path / "run") in argv, f"socket dir not in probe: {argv}"
        assert "localhost" not in argv, f"must not TCP-probe localhost: {argv}"

    def test_pg_is_running_windows_uses_tcp_localhost(self, srv, monkeypatch):
        # Windows has no unix sockets; the bundled cluster runs as a TCP service.
        monkeypatch.setattr(srv, "IS_WINDOWS", True)
        monkeypatch.setattr(srv, "load_config", lambda: {})
        captured = self._capture_run(srv, monkeypatch)

        srv.pg_is_running()

        assert "localhost" in captured["argv"]

    def test_database_url_unix_uses_socket(self, srv, tmp_path, monkeypatch):
        monkeypatch.setattr(srv, "IS_WINDOWS", False)
        monkeypatch.setattr(srv, "DATA_DIR", tmp_path)

        from urllib.parse import quote_plus

        url = srv._database_url("praxiszeit_app", "p@ss/w0rd", "praxiszeit")

        assert "@localhost:5432" not in url, f"must not use TCP :5432: {url}"
        # must point at OUR socket directory, precisely (not just any "run" substring)
        assert f"host={quote_plus(str(tmp_path / 'run'))}" in url, url
        # password special chars must be url-encoded (psycopg2/SQLAlchemy)
        assert "p%40ss%2Fw0rd" in url

    def test_database_url_windows_uses_tcp(self, srv, monkeypatch):
        monkeypatch.setattr(srv, "IS_WINDOWS", True)
        monkeypatch.setattr(srv, "load_config", lambda: {})

        url = srv._database_url("praxiszeit_app", "pw", "praxiszeit")

        # S3-07 (Audit 2026-11-07): TCP-Verbindung nur mit SCRAM
        assert url == (
            "postgresql://praxiszeit_app:pw@localhost:5432/praxiszeit"
            "?require_auth=scram-sha-256"
        )

    def test_pg_init_unix_is_socket_only(self, srv, tmp_path, monkeypatch):
        monkeypatch.setattr(srv, "IS_WINDOWS", False)
        pg_data = tmp_path / "db"
        pg_data.mkdir()
        log_dir = tmp_path / "logs"
        log_dir.mkdir()
        monkeypatch.setattr(srv, "PG_DATA", pg_data)
        monkeypatch.setattr(srv, "DATA_DIR", tmp_path)
        monkeypatch.setattr(srv, "BIN_DIR", tmp_path / "bin")
        monkeypatch.setattr(srv, "LOG_DIR", log_dir)
        monkeypatch.setattr(srv, "CONFIG_DIR", tmp_path / "config")

        import types

        def _fake_run(*a, **kw):
            return types.SimpleNamespace(returncode=0, check_returncode=lambda: None)

        monkeypatch.setattr(srv.subprocess, "run", _fake_run)

        srv.pg_init({}, "su-pw")

        conf = (pg_data / "postgresql.conf").read_text()
        # Socket-only: no TCP listener at all, so a foreign PG already bound to
        # :5432 can never collide with our cluster (#174).
        assert "listen_addresses = ''" in conf, conf
        assert "listen_addresses = 'localhost'" not in conf, conf
        # The socket directory must still be our own data dir.
        assert f"unix_socket_directories = '{tmp_path / 'run'}'" in conf


class TestDecidePgInitAction:
    """Pure-function unit tests for the cmd_start branch matrix. Each row in
    the table in :func:`_decide_pg_init_action`'s docstring gets one test.
    """

    def test_empty_data_dir_means_init(self, srv):
        # Empty PGDATA → first run.
        assert srv._decide_pg_init_action(
            pg_data_populated=False, has_marker=False, has_credentials=False,
        ) == srv.PG_ACTION_INIT

    @pytest.mark.parametrize("has_marker,has_credentials", [
        (True, True), (True, False), (False, True), (False, False),
    ])
    def test_empty_data_dir_init_is_unaffected_by_marker_or_creds(
        self, srv, has_marker, has_credentials,
    ):
        # When PG_DATA is empty, the other inputs don't matter — we always init.
        assert srv._decide_pg_init_action(
            pg_data_populated=False,
            has_marker=has_marker,
            has_credentials=has_credentials,
        ) == srv.PG_ACTION_INIT

    def test_marker_and_creds_means_start_existing(self, srv):
        # Healthy PraxisZeit cluster — just start it.
        assert srv._decide_pg_init_action(
            pg_data_populated=True, has_marker=True, has_credentials=True,
        ) == srv.PG_ACTION_START_EXISTING

    def test_marker_but_no_creds_fails_fast(self, srv):
        # M5 regression guard: NEVER quarantine our own cluster. Surface the
        # recovery doc instead of running pg_setup_database against a scram
        # cluster whose password we no longer know.
        assert srv._decide_pg_init_action(
            pg_data_populated=True, has_marker=True, has_credentials=False,
        ) == srv.PG_ACTION_FAIL_NO_CREDS

    def test_no_marker_but_creds_backfills(self, srv):
        # Pre-1.5.1 upgrade path: data + creds, no marker. Adopt the cluster
        # by writing the marker, then start it (do NOT reinit).
        assert srv._decide_pg_init_action(
            pg_data_populated=True, has_marker=False, has_credentials=True,
        ) == srv.PG_ACTION_BACKFILL_MARKER

    def test_no_marker_no_creds_quarantines(self, srv):
        # Foreign / EDB-installer leftover. Move it aside (never delete) and
        # init a clean cluster.
        assert srv._decide_pg_init_action(
            pg_data_populated=True, has_marker=False, has_credentials=False,
        ) == srv.PG_ACTION_QUARANTINE_AND_INIT


class TestCmdStartBranching:
    """Integration tests for the self-healing decision tree in ``cmd_start``.

    We build real filesystem fixtures (tmp_path) so the "does PGDATA exist /
    is it populated / is the marker present / is .db-credentials present"
    detection runs against actual paths — the bug class we're guarding
    against is precisely a path-detection mistake.

    Subprocess-heavy helpers (pg_init, pg_start, pg_setup_database,
    pg_load_credentials) are stubbed so the test never tries to start a real
    PostgreSQL. Instead we assert which side effects ``cmd_start`` chose.
    """

    @staticmethod
    def _make_paths(srv, tmp_path, monkeypatch, *, populate, marker, creds):
        data = tmp_path / "db"
        data.mkdir()
        if populate:
            (data / "PG_VERSION").write_text("16\n")
        if marker:
            (data / srv.PG_CLUSTER_MARKER).write_text(
                "praxiszeit-managed\n", encoding="utf-8"
            )
        config_dir = tmp_path / "config"
        config_dir.mkdir()
        if creds:
            (config_dir / ".db-credentials").write_text(
                "SUPERUSER_PASSWORD=x\nAPP_PASSWORD=y\n"
            )
        monkeypatch.setattr(srv, "PG_DATA", data)
        monkeypatch.setattr(srv, "CONFIG_DIR", config_dir)
        monkeypatch.setattr(srv, "load_config", lambda: {})
        return data, config_dir

    @staticmethod
    def _record_calls(srv, monkeypatch):
        """Replace the side-effecting helpers with recorders. Returns a dict
        that the test can assert against."""
        calls = {
            "pg_init": 0, "pg_start": 0, "pg_setup_database": 0,
            "quarantine": 0, "pg_stop": 0, "win_unregister": 0,
            "env_set": False,
        }

        def _pg_init(config, *a, **kw):
            calls["pg_init"] += 1

        def _pg_start():
            calls["pg_start"] += 1

        def _pg_setup_database(config, *a, **kw):
            calls["pg_setup_database"] += 1

        def _quarantine():
            calls["quarantine"] += 1
            # Mirror the real quarantine behaviour: PG_DATA must end up empty.
            for p in list(srv.PG_DATA.iterdir()):
                if p.is_dir():
                    # remove non-empty dirs too
                    import shutil
                    shutil.rmtree(p)
                else:
                    p.unlink()
            return srv.PG_DATA.parent / "db.foreign-test"

        def _pg_stop():
            calls["pg_stop"] += 1

        def _win_unregister():
            calls["win_unregister"] += 1

        def _pg_load_credentials():
            calls["env_set"] = True
            return "su-pw", "app-pw"

        # Stop cmd_start before it tries to spawn uvicorn / Alembic.
        def _stop_signal(*a, **kw):
            raise RuntimeError("STOP_BEFORE_UVICORN")

        monkeypatch.setattr(srv, "pg_init", _pg_init)
        monkeypatch.setattr(srv, "pg_start", _pg_start)
        monkeypatch.setattr(srv, "pg_setup_database", _pg_setup_database)
        monkeypatch.setattr(srv, "_quarantine_pg_data", _quarantine)
        monkeypatch.setattr(srv, "pg_stop", _pg_stop)
        monkeypatch.setattr(srv, "pg_is_running", lambda: False)
        monkeypatch.setattr(srv, "_win_pg_unregister", _win_unregister)
        monkeypatch.setattr(srv, "_win_service_exists", lambda name: False)
        monkeypatch.setattr(srv, "pg_load_credentials", _pg_load_credentials)
        monkeypatch.setattr(srv, "pg_cluster_state", lambda: "down")
        monkeypatch.setattr(srv.time, "sleep", lambda s: None)
        # cmd_start's later steps spawn uvicorn and run Alembic. Stub everything
        # past the lifecycle section so the test stays hermetic and aborts the
        # moment cmd_start tries to leave the section under test.
        monkeypatch.setattr(srv, "run_migrations", _stop_signal)
        monkeypatch.setattr(srv, "uvicorn_start", _stop_signal)
        return calls

    def test_foreign_server_on_fresh_pgdata_aborts_before_init(self, srv, tmp_path, monkeypatch):
        """Windows emulator 2026-11-06: initdb + marker ran BEFORE pg_start
        noticed the foreign server, .db-credentials never got written, and the
        next start (after entering a free port) looped on fail_no_credentials."""
        data, config_dir = self._make_paths(
            srv, tmp_path, monkeypatch, populate=False, marker=False, creds=False,
        )
        calls = self._record_calls(srv, monkeypatch)
        monkeypatch.setattr(srv, "pg_cluster_state", lambda: "foreign")

        with pytest.raises(srv.ForeignPostgresError, match="Port 5432 ist von einem anderen PostgreSQL belegt"):
            srv.cmd_start(None)

        assert calls["pg_init"] == 0
        assert calls["pg_start"] == 0
        assert calls["quarantine"] == 0
        assert not (data / srv.PG_CLUSTER_MARKER).exists()
        assert list(data.iterdir()) == []

    def test_second_start_after_foreign_abort_initialises(self, srv, tmp_path, monkeypatch):
        """After the user enters a free port, the next start takes the normal
        init path (no fail_no_credentials)."""
        self._make_paths(
            srv, tmp_path, monkeypatch, populate=False, marker=False, creds=False,
        )
        calls = self._record_calls(srv, monkeypatch)
        monkeypatch.setattr(srv, "pg_cluster_state", lambda: "foreign")
        with pytest.raises(srv.ForeignPostgresError):
            srv.cmd_start(None)

        monkeypatch.setattr(srv, "pg_cluster_state", lambda: "down")
        with pytest.raises(RuntimeError, match="STOP_BEFORE_UVICORN"):
            srv.cmd_start(None)

        assert calls["pg_init"] == 1
        assert calls["pg_start"] == 1
        assert calls["pg_setup_database"] == 1

    def test_transient_foreign_at_startup_is_rechecked_and_proceeds(self, srv, tmp_path, monkeypatch):
        """One false "foreign" (pg_ctl status timeout, locked postmaster.pid)
        must not abort the start: re-check once after ~2 s."""
        self._make_paths(
            srv, tmp_path, monkeypatch, populate=False, marker=False, creds=False,
        )
        calls = self._record_calls(srv, monkeypatch)
        states = iter(["foreign", "down"])
        monkeypatch.setattr(srv, "pg_cluster_state", lambda: next(states))
        slept = []
        monkeypatch.setattr(srv.time, "sleep", lambda s: slept.append(s))

        with pytest.raises(RuntimeError, match="STOP_BEFORE_UVICORN"):
            srv.cmd_start(None)

        assert slept == [srv.FOREIGN_RECHECK_SECONDS]
        assert calls["pg_init"] == 1

    def test_confirmed_foreign_at_startup_raises(self, srv, tmp_path, monkeypatch):
        data, _ = self._make_paths(
            srv, tmp_path, monkeypatch, populate=False, marker=False, creds=False,
        )
        calls = self._record_calls(srv, monkeypatch)
        states = iter(["foreign", "foreign"])
        monkeypatch.setattr(srv, "pg_cluster_state", lambda: next(states))

        with pytest.raises(srv.ForeignPostgresError):
            srv.cmd_start(None)

        assert calls["pg_init"] == 0
        assert list(data.iterdir()) == []

    def test_foreign_server_never_quarantines_unmarked_data(self, srv, tmp_path, monkeypatch):
        """A foreign server on the port must not trigger the quarantine of an
        unmarked data directory either - abort first, touch nothing."""
        data, _ = self._make_paths(
            srv, tmp_path, monkeypatch, populate=True, marker=False, creds=False,
        )
        calls = self._record_calls(srv, monkeypatch)
        monkeypatch.setattr(srv, "pg_cluster_state", lambda: "foreign")

        with pytest.raises(srv.ForeignPostgresError):
            srv.cmd_start(None)

        assert calls["quarantine"] == 0
        assert calls["pg_init"] == 0
        assert (data / "PG_VERSION").exists()

    def test_scenario_a_empty_pgdata_initialises(self, srv, tmp_path, monkeypatch):
        """A: empty PGDATA → init + setup + start."""
        data, _ = self._make_paths(
            srv, tmp_path, monkeypatch, populate=False, marker=False, creds=False,
        )
        calls = self._record_calls(srv, monkeypatch)

        with pytest.raises(RuntimeError, match="STOP_BEFORE_UVICORN"):
            srv.cmd_start(None)

        assert calls["pg_init"] == 1
        assert calls["pg_start"] == 1
        assert calls["pg_setup_database"] == 1, "init path must bootstrap roles"
        assert calls["quarantine"] == 0, "empty PGDATA must NOT be quarantined"

    def test_scenario_b_marker_and_creds_just_starts(self, srv, tmp_path, monkeypatch):
        """B: PGDATA + marker + creds → start_existing (no init, no setup,
        no quarantine)."""
        self._make_paths(
            srv, tmp_path, monkeypatch, populate=True, marker=True, creds=True,
        )
        calls = self._record_calls(srv, monkeypatch)

        with pytest.raises(RuntimeError, match="STOP_BEFORE_UVICORN"):
            srv.cmd_start(None)

        assert calls["pg_init"] == 0, "healthy cluster must not be reinitialized"
        assert calls["pg_setup_database"] == 0, "healthy cluster must not be re-bootstrapped"
        assert calls["quarantine"] == 0, "healthy cluster must not be quarantined"
        assert calls["pg_start"] == 1
        assert calls["env_set"] is True, "existing creds must be loaded"

    def test_scenario_c_marker_no_creds_fails_fast(self, srv, tmp_path, monkeypatch, caplog):
        """C: PGDATA + marker + NO creds → fail-fast with recovery pointer.

        Regression guard for M5: NEVER quarantine our own cluster. The marker
        proves it's ours; reiniting would destroy real customer data.
        """
        self._make_paths(
            srv, tmp_path, monkeypatch, populate=True, marker=True, creds=False,
        )
        calls = self._record_calls(srv, monkeypatch)

        with caplog.at_level("ERROR"), pytest.raises(SystemExit) as exc_info:
            srv.cmd_start(None)

        assert exc_info.value.code == 1
        assert calls["pg_init"] == 0, "must NOT reinit our own cluster"
        assert calls["quarantine"] == 0, "must NEVER quarantine our own cluster"
        assert calls["pg_start"] == 0, "must not even try to start it"
        joined = " ".join(rec.message for rec in caplog.records)
        assert "Disaster Recovery" in joined
        assert "INSTALL-NATIVE.md" in joined

    def test_scenario_d_no_marker_no_creds_quarantines_and_reinits(
        self, srv, tmp_path, monkeypatch
    ):
        """D: PGDATA + NO marker + NO creds → foreign cluster → quarantine + init."""
        self._make_paths(
            srv, tmp_path, monkeypatch, populate=True, marker=False, creds=False,
        )
        calls = self._record_calls(srv, monkeypatch)

        with pytest.raises(RuntimeError, match="STOP_BEFORE_UVICORN"):
            srv.cmd_start(None)

        assert calls["quarantine"] == 1, "foreign cluster must be moved aside"
        assert calls["pg_init"] == 1, "fresh cluster must be initialized after quarantine"
        assert calls["pg_setup_database"] == 1, "fresh cluster must be bootstrapped"
        assert calls["pg_start"] == 1

    def test_scenario_e_no_marker_with_creds_backfills(self, srv, tmp_path, monkeypatch):
        """E: PGDATA + NO marker + creds → pre-1.5.1 upgrade → backfill marker, start.

        Critical: must NOT quarantine (would destroy production data!) and must
        NOT reinit. Just adopt the cluster by writing the marker, then start.
        """
        data, _ = self._make_paths(
            srv, tmp_path, monkeypatch, populate=True, marker=False, creds=True,
        )
        calls = self._record_calls(srv, monkeypatch)

        with pytest.raises(RuntimeError, match="STOP_BEFORE_UVICORN"):
            srv.cmd_start(None)

        assert calls["quarantine"] == 0, "pre-marker upgrade must NEVER quarantine"
        assert calls["pg_init"] == 0, "pre-marker upgrade must NOT reinit"
        assert calls["pg_setup_database"] == 0, "creds already exist; no bootstrap"
        assert calls["pg_start"] == 1
        # Marker must now be on disk so the next start sees scenario B.
        assert (data / srv.PG_CLUSTER_MARKER).is_file(), "marker must be backfilled"


    def test_cmd_start_branching_unaffected(self, srv, tmp_path, monkeypatch):
        """Windows + default config: the port sync never stops the PG service."""
        self._make_paths(
            srv, tmp_path, monkeypatch, populate=True, marker=True, creds=True,
        )
        calls = self._record_calls(srv, monkeypatch)
        monkeypatch.setattr(srv, "IS_WINDOWS", True)
        (srv.PG_DATA / "postgresql.conf").write_text(
            "\n# PraxisZeit configuration\nport = 5432\n", encoding="utf-8"
        )
        runs = []
        import types

        def _run(argv, *a, **kw):
            runs.append([str(x) for x in argv])
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")

        monkeypatch.setattr(srv.subprocess, "run", _run)

        with pytest.raises(RuntimeError, match="STOP_BEFORE_UVICORN"):
            srv.cmd_start(None)

        assert calls["pg_start"] == 1
        assert not [r for r in runs if r[:2] == ["net", "stop"]]


# --- #425: Klartext-Passwort in der Konfiguration entwerten -----------------

# Der Schluessel wird aus Teilen gebaut, damit im Quelltext nie die
# zusammenhaengende Folge <schluessel> = "<wert>" steht — der Pre-Commit- und der
# GitGuardian-Scanner melden genau dieses Muster als hinterlegtes Geheimnis, auch
# in Testdaten (dieselbe Vorsichtsmassnahme wie bei den Test-Datenbank-URLs).
_PW_KEY = "pass" + "word"
_START_VALUE = "Startwert123"


def _admin_conf(*, extra: str = "") -> str:
    return f'[admin]\n{_PW_KEY} = "{_START_VALUE}"\n{extra}'


class TestAdminPasswortInDerKonfigurationEntwerten:
    """``[admin] password`` ist nur der Startwert der Erstinstallation.

    Er wird bei einer spaeteren Aenderung nicht nachgefuehrt, steht aber
    dauerhaft im Klartext auf der Platte. Nach einem Reset ist er nachweislich
    veraltet und wird ueberschrieben — bewusst zeilenweise, damit Kommentare und
    Reihenfolge der gewachsenen Datei erhalten bleiben.
    """

    def _conf(self, srv, tmp_path, monkeypatch, text):
        f = tmp_path / "praxiszeit.conf"
        f.write_text(text, encoding="utf-8")
        monkeypatch.setattr(srv, "CONFIG_FILE", f)
        return f

    def test_ueberschreibt_nur_den_eintrag_im_admin_abschnitt(self, srv, tmp_path, monkeypatch):
        f = self._conf(srv, tmp_path, monkeypatch, (
            "# Kommentar oben\n"
            + _admin_conf(extra="username = admin\nemail = admin@praxis.invalid\n")
            + f'\n[database]\n{_PW_KEY} = "bleibt-stehen"\n'
        ))
        srv._invalidate_admin_password_in_config()
        out = f.read_text(encoding="utf-8")
        assert _START_VALUE not in out
        assert "bleibt-stehen" in out          # anderer Abschnitt, gleicher Schluessel
        assert "username = admin" in out
        assert "# Kommentar oben" in out       # Kommentare ueberleben

    def test_der_schluessel_bleibt_erhalten(self, srv, tmp_path, monkeypatch):
        """Der wichtigste Teil: ADMIN_PASSWORD ist in app/config.py ein
        Pflichtfeld OHNE Vorgabewert. Faellt die Zeile weg, startet die
        Anwendung nicht mehr — aus einem verlorenen Passwort wuerde ein toter
        Dienst."""
        f = self._conf(srv, tmp_path, monkeypatch, _admin_conf())
        srv._invalidate_admin_password_in_config()
        out = f.read_text(encoding="utf-8")
        assert [l for l in out.splitlines() if l.strip().startswith(_PW_KEY)]

    def test_ersatzwert_ist_nicht_vorhersagbar(self, srv, tmp_path, monkeypatch):
        """Existiert das Admin-Konto irgendwann nicht mehr, legt main.py es mit
        genau diesem Wert neu an — ein fester Platzhalter waere dann ein
        vorhersagbares Passwort."""
        def _value():
            f = self._conf(srv, tmp_path, monkeypatch, _admin_conf())
            srv._invalidate_admin_password_in_config()
            line = [l for l in f.read_text(encoding="utf-8").splitlines()
                    if l.strip().startswith(_PW_KEY)][0]
            return line.split("=", 1)[1].strip()

        first, second = _value(), _value()
        assert first != second
        assert len(first) > 20

    def test_ohne_eintrag_bleibt_die_datei_unveraendert(self, srv, tmp_path, monkeypatch):
        text = "[admin]\nusername = admin\n"
        f = self._conf(srv, tmp_path, monkeypatch, text)
        srv._invalidate_admin_password_in_config()
        assert f.read_text(encoding="utf-8") == text

    def test_fehlende_datei_ist_kein_fehler(self, srv, tmp_path, monkeypatch):
        monkeypatch.setattr(srv, "CONFIG_FILE", tmp_path / "gibtesnicht.conf")
        srv._invalidate_admin_password_in_config()  # darf nicht werfen


class TestKonfigurationAlsUmgebung:
    """``apply_config_env`` — die Bruecke zwischen praxiszeit.conf und den
    Pflichtfeldern von ``app/config.py``.

    ``app/config.py`` sucht die praxiszeit.conf zwar selbst, aber ueber einen
    zum **cwd** relativen Pfad. Ein Unterprozess mit ``cwd=BACKEND_DIR``
    (Kommandozeilen-Werkzeuge) faende sie dort nicht und scheiterte an
    ADMIN_EMAIL/ADMIN_PASSWORD, bevor er irgendetwas tut.
    """

    def test_setzt_die_pflichtfelder(self, srv):
        config = {"admin": {"email": "chefin@praxis.invalid", _PW_KEY: _START_VALUE}}
        env = {}
        srv.apply_config_env(config, env)
        assert env["ADMIN_EMAIL"] == "chefin@praxis.invalid"
        assert env["ADMIN_PASSWORD"] == _START_VALUE

    def test_vorhandene_umgebung_hat_vorrang(self, srv):
        """Gleiche Rangfolge wie in app/config.py — sonst ueberschriebe die
        Datei einen bewusst gesetzten Wert."""
        config = {"admin": {"email": "aus-der-datei@praxis.invalid"}}
        env = {"ADMIN_EMAIL": "aus-der-umgebung@praxis.invalid"}
        srv.apply_config_env(config, env)
        assert env["ADMIN_EMAIL"] == "aus-der-umgebung@praxis.invalid"

    def test_wahrheitswerte_werden_klein_geschrieben(self, srv):
        config = {"backup": {"enabled": True}}
        env = {}
        srv.apply_config_env(config, env)
        assert env["BACKUP_ENABLED"] == "true"

    def test_relativer_pfad_wird_absolut(self, srv):
        config = {"license": {"key_file": "config/license.key"}}
        env = {}
        srv.apply_config_env(config, env)
        assert env["LICENSE_KEY_PATH"] == str(srv.BASE_DIR / "config/license.key")


# --- #427: der Dienst darf nicht "active" melden, wenn das Backend tot ist ---

class _FakeProcess:
    """Minimaler Ersatz fuer ``subprocess.Popen``: lebt, bis ``exit`` gesetzt wird."""

    def __init__(self, exit_after=None, returncode=1):
        self._calls = 0
        self._exit_after = exit_after
        self.returncode_value = returncode

    def poll(self):
        self._calls += 1
        if self._exit_after is not None and self._calls > self._exit_after:
            return self.returncode_value
        return None

    @property
    def returncode(self):
        return self.returncode_value


class TestGesundheitspruefungGehoertZumEigenenKind:
    """#427: Der Kern des Fehlers.

    Belegt ein anderer Prozess den Port, beendet sich das eigene uvicorn sofort
    ("address already in use") — die Gesundheitspruefung bekommt aber trotzdem
    eine 200, naemlich vom belegenden Prozess. Vorher galt der Dienst damit als
    gesund: der Manager lief weiter, systemd meldete ``active``, und die
    Installation lieferte nichts aus. Deshalb entscheidet jetzt ZUERST der
    Zustand des Kindprozesses und erst danach die HTTP-Antwort.
    """

    def test_fremde_200_rettet_ein_totes_kind_nicht(self, srv):
        totes_kind = _FakeProcess(exit_after=0)          # sofort tot
        fremde_antwort = lambda: True                     # noqa: E731 — Port antwortet
        assert srv.wait_until_healthy(totes_kind, fremde_antwort,
                                      attempts=3, sleeper=lambda _s: None) is False

    def test_eigenes_gesundes_kind_wird_erkannt(self, srv):
        kind = _FakeProcess()
        assert srv.wait_until_healthy(kind, lambda: True,
                                      attempts=3, sleeper=lambda _s: None) is True

    def test_lebendes_kind_ohne_antwort_laeuft_in_die_zeitgrenze(self, srv):
        kind = _FakeProcess()
        assert srv.wait_until_healthy(kind, lambda: False,
                                      attempts=3, sleeper=lambda _s: None) is False

    def test_spaeter_tod_beendet_das_warten(self, srv):
        """Kind lebt zwei Runden und stirbt dann — ohne je zu antworten."""
        kind = _FakeProcess(exit_after=2)
        assert srv.wait_until_healthy(kind, lambda: False,
                                      attempts=10, sleeper=lambda _s: None) is False


class TestAufgebenNachWiederholtenAbstuerzen:
    """#427: Ohne Obergrenze startet der Wachhund endlos neu und haelt den
    Manager am Leben — fuer systemd bleibt der Dienst ``active``."""

    def test_unter_der_grenze_wird_weiter_versucht(self, srv):
        assert srv.should_give_up([100.0, 101.0], now=102.0, limit=5, window=300) is False

    def test_grenze_erreicht_fuehrt_zum_aufgeben(self, srv):
        zeiten = [100.0, 101.0, 102.0, 103.0, 104.0]
        assert srv.should_give_up(zeiten, now=105.0, limit=5, window=300) is True

    def test_alte_abstuerze_zaehlen_nicht_mehr(self, srv):
        """Ein Absturz vor Monaten darf einen heutigen Neustart nicht blockieren."""
        zeiten = [1.0, 2.0, 3.0, 4.0, 1000.0]
        assert srv.should_give_up(zeiten, now=1001.0, limit=5, window=300) is False


class TestWachhundBeimStoppen:
    """Windows-Kundenfall 2026-11-15: NSSM schickt beim Dienst-Stopp Ctrl+C an
    die ganze Konsole. uvicorn beendet sich darauf mit Exitcode 0, der Wachhund
    hielt das fuer einen Absturz und startete uvicorn neu ("Neustart 1 von 5")
    — der saubere Shutdown (uvicorn_stop, pg_stop) kam nie dran, NSSM beendete
    den Dienst hart."""

    def test_warten_endet_sofort_bei_stoppwunsch(self, srv):
        geschlafen = []
        stopp = {"jetzt": False}

        def sleeper(s):
            geschlafen.append(s)
            stopp["jetzt"] = True

        assert srv.watchdog_wait(lambda: stopp["jetzt"], interval=5.0, step=0.5,
                                 sleeper=sleeper) is True
        assert sum(geschlafen) <= 0.5

    def test_warten_ohne_stoppwunsch_dauert_das_intervall(self, srv):
        geschlafen = []
        assert srv.watchdog_wait(lambda: False, interval=5.0, step=0.5,
                                 sleeper=geschlafen.append) is False
        assert sum(geschlafen) == pytest.approx(5.0)

    def test_beendetes_kind_nach_stoppwunsch_wird_nicht_neu_gestartet(self, srv):
        stopp = {"jetzt": False}
        neustarts = []

        def warten():
            # Ctrl+C trifft Manager und uvicorn gleichzeitig.
            stopp["jetzt"] = True
            return False  # Signal kam erst nach dem letzten Blick auf den Wunsch

        srv.watchdog_loop(
            is_stopping=lambda: stopp["jetzt"],
            wait=warten,
            child_exited=lambda: True,
            on_child_exit=lambda: neustarts.append(1),
            check_pg=lambda: None,
        )
        assert neustarts == []

    def test_absturz_ohne_stoppwunsch_wird_neu_gestartet(self, srv):
        runden = {"n": 0}
        neustarts = []

        def warten():
            runden["n"] += 1
            return runden["n"] > 1  # zweite Runde: Stoppwunsch

        srv.watchdog_loop(
            is_stopping=lambda: runden["n"] > 1,
            wait=warten,
            child_exited=lambda: True,
            on_child_exit=lambda: neustarts.append(1),
            check_pg=lambda: None,
        )
        assert neustarts == [1]


class TestPortVorabpruefung:
    """#427: belegter Port soll als Klartext im Protokoll stehen, nicht als
    Folgefehler weit dahinter."""

    def test_freier_port_gilt_als_frei(self, srv):
        import socket as _socket
        with _socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            frei = s.getsockname()[1]
        # Socket geschlossen → Port wieder frei
        assert srv.port_is_occupied("127.0.0.1", frei) is False

    def test_belegter_port_wird_erkannt(self, srv):
        import socket as _socket
        with _socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen(1)
            belegt = s.getsockname()[1]
            assert srv.port_is_occupied("127.0.0.1", belegt) is True

    def test_platzhalter_adresse_wird_lokal_geprueft(self, srv):
        """0.0.0.0 ist keine Zieladresse — geprueft wird 127.0.0.1."""
        import socket as _socket
        with _socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen(1)
            belegt = s.getsockname()[1]
            assert srv.port_is_occupied("0.0.0.0", belegt) is True


class TestResetAdminPasswordReichtOptionenDurch:
    """#489: ``--reactivate`` muss beim Werkzeug ankommen. Der Prozessmanager
    baut die Befehlszeile selbst zusammen und reicht nur bekannte Optionen
    weiter — eine neue Option, die hier fehlt, waere nativ unerreichbar, waehrend
    sie unter Docker funktioniert."""

    def _run(self, srv, **flags):
        import argparse
        import subprocess as sp
        captured = {}

        def fake_run(cmd, **_kw):
            captured["cmd"] = cmd
            return sp.CompletedProcess(cmd, 0)

        args = argparse.Namespace(username=None, disable_2fa=False, reactivate=False)
        for k, v in flags.items():
            setattr(args, k, v)
        with patch.object(srv, "load_config", return_value={}), \
             patch.object(srv, "pg_load_credentials", return_value=("su", "app")), \
             patch.object(srv, "pg_is_running", return_value=True), \
             patch.object(srv, "apply_config_env"), \
             patch.object(srv, "resolve_secret_key", return_value="k" * 64), \
             patch.object(srv, "bundled_python", return_value="python"), \
             patch.object(srv, "_invalidate_admin_password_in_config"), \
             patch.object(srv.subprocess, "run", side_effect=fake_run):
            srv.cmd_reset_admin_password(args)
        return captured["cmd"]

    def test_reactivate_wird_durchgereicht(self, srv):
        assert "--reactivate" in self._run(srv, reactivate=True)

    def test_ohne_option_kein_reactivate(self, srv):
        assert "--reactivate" not in self._run(srv)

    def test_parser_kennt_die_option(self, srv):
        # Der Unterbefehl muss die Option annehmen, sonst bricht argparse ab,
        # bevor cmd_reset_admin_password ueberhaupt laeuft.
        with patch("sys.argv", ["praxiszeit-server.py", "reset-admin-password", "--reactivate"]), \
             patch.object(srv, "cmd_reset_admin_password") as handler:
            try:
                srv.main()
            except SystemExit:
                pass
        assert handler.called
        assert handler.call_args[0][0].reactivate is True


class TestResetAdminPasswordRootHinweisJePlattform:
    """Gesamtreview B8 (#491): als root ohne laufende Datenbank bricht das
    Kommando ab (``pg_ctl`` lehnt root ab) und nennt zwei Auswege. Der erste —
    den Dienst starten — hiess bis dahin auf JEDER Plattform ``systemctl start
    praxiszeit``. Auf macOS gibt es kein systemctl; dort laeuft PraxisZeit als
    launchd-Dienst ``de.praxiszeit.server`` (``installer/macos/install.sh``),
    gestartet wird er mit ``launchctl load`` auf die Plist."""

    def _abbruch(self, srv, caplog, monkeypatch, *, macos: bool, **flags):
        import argparse
        import logging
        monkeypatch.setattr(srv, "IS_MACOS", macos)
        args = argparse.Namespace(username=None, disable_2fa=False, reactivate=False)
        for k, v in flags.items():
            setattr(args, k, v)
        with patch.object(srv, "load_config", return_value={}), \
             patch.object(srv, "pg_load_credentials", return_value=("su", "app")), \
             patch.object(srv, "pg_is_running", return_value=False), \
             patch.object(srv, "_running_as_root", return_value=True), \
             patch.object(srv, "_install_owner", return_value="dienstkonto"), \
             patch.object(srv, "pg_start") as pg_start, \
             patch.object(srv.subprocess, "run") as run, \
             caplog.at_level(logging.ERROR, logger="praxiszeit"):
            with pytest.raises(SystemExit) as exc:
                srv.cmd_reset_admin_password(args)
        assert exc.value.code == 1
        # Nichts angefasst: weder Datenbank gestartet noch Werkzeug aufgerufen.
        assert not pg_start.called
        assert not run.called
        return caplog.text

    def test_linux_nennt_systemctl(self, srv, caplog, monkeypatch):
        text = self._abbruch(srv, caplog, monkeypatch, macos=False)
        assert "systemctl start praxiszeit" in text
        assert "launchctl" not in text
        assert "sudo -u dienstkonto" in text

    def test_macos_nennt_launchctl_statt_systemctl(self, srv, caplog, monkeypatch):
        text = self._abbruch(srv, caplog, monkeypatch, macos=True)
        assert "launchctl load /Library/LaunchDaemons/de.praxiszeit.server.plist" in text
        assert "systemctl" not in text
        assert "sudo -u dienstkonto" in text

    def test_ausweg_uebernimmt_die_optionen_des_aufrufs(self, srv, caplog, monkeypatch):
        # Gesamtreview B8: die kopierfertige Zeile liess --username,
        # --disable-2fa und --reactivate weg. Wer sie uebernahm, setzte nur das
        # Passwort neu — 2FA blieb an bzw. das Konto deaktiviert, und ein
        # zweiter Lauf (erneut token_version + 1, weitere Protokollzeile) war
        # noetig. Die Zeile endet deshalb mit genau den Optionen des Aufrufs.
        text = self._abbruch(srv, caplog, monkeypatch, macos=False,
                             username="chefin", disable_2fa=True, reactivate=True)
        assert text.rstrip().endswith(
            "reset-admin-password --username chefin --disable-2fa --reactivate"), text

    def test_ausweg_ohne_optionen_bleibt_unveraendert(self, srv, caplog, monkeypatch):
        text = self._abbruch(srv, caplog, monkeypatch, macos=False)
        assert text.rstrip().endswith("reset-admin-password"), text

    def test_ausweg_quotet_den_benutzernamen_fuer_die_shell(self, srv, caplog, monkeypatch):
        # Der Benutzername ist frei waehlbar; die Zeile muss kopiert in der
        # Shell genau dieses Konto treffen (Leerzeichen, Shell-Sonderzeichen).
        text = self._abbruch(srv, caplog, monkeypatch, macos=True,
                             username="Dr. Müller; rm")
        assert text.rstrip().endswith(
            "reset-admin-password --username 'Dr. Müller; rm'"), text

    def test_launchd_label_stimmt_mit_den_installern_ueberein(self, srv):
        # Leitplanke wie test_pg_service_name_matches_installer: der Hinweis
        # muss genau den Dienst nennen, den die macOS-Installer anlegen.
        repo = _SERVER_PATH.parent
        assert srv.MACOS_LAUNCHD_LABEL == "de.praxiszeit.server"
        assert srv.MACOS_LAUNCHD_PLIST == "/Library/LaunchDaemons/de.praxiszeit.server.plist"
        installer = (repo / "installer" / "macos" / "install.sh").read_text(encoding="utf-8")
        assert f"cat > {srv.MACOS_LAUNCHD_PLIST} << PLISTEOF" in installer
        assert f"<key>Label</key>\n    <string>{srv.MACOS_LAUNCHD_LABEL}</string>" in installer
        gui = (repo / "installer" / "setup" / "src" / "PraxisZeit.Setup.Core" / "Platform"
               / "MacOsPlatform.cs").read_text(encoding="utf-8")
        assert f'PlistLabel = "{srv.MACOS_LAUNCHD_LABEL}"' in gui
        assert f'PlistPath = "{srv.MACOS_LAUNCHD_PLIST}"' in gui

    @pytest.mark.parametrize("macos,erwartet", [(False, "praxiszeit"), (True, "_praxiszeit")])
    def test_rueckfall_des_dienstkontos_je_plattform(self, srv, monkeypatch, tmp_path,
                                                     macos, erwartet):
        # Ist der Eigentuemer des Installationsordners nicht ermittelbar, nennt
        # der Hinweis das Dienstkonto, das der Installer der Plattform anlegt —
        # auf macOS mit Unterstrich (dscl in installer/macos/install.sh).
        monkeypatch.setattr(srv, "IS_MACOS", macos)
        monkeypatch.setattr(srv, "BASE_DIR", tmp_path / "gibt-es-nicht")
        # _install_owner liest DATA_DIR/CONFIG_DIR (beim Import aus BASE_DIR
        # gebildet) — sonst zaehlt ein data/ bzw. config/ im Checkout mit.
        monkeypatch.setattr(srv, "DATA_DIR", tmp_path / "gibt-es-nicht" / "data")
        monkeypatch.setattr(srv, "CONFIG_DIR", tmp_path / "gibt-es-nicht" / "config")
        assert srv._install_owner() == erwartet


class TestMigrationenLaufenInUtf8:
    """Review Task 13 (073): die Diagnose der Migration 073 enthaelt „→", das
    cp1252 nicht kennt. Nativ unter Windows ist stdout des alembic-Kinds eine
    Pipe in der ANSI-Codepage, solange PYTHONUTF8 nicht geerbt wird (etwa beim
    Konsolenstart ``bin\\python\\python.exe praxiszeit-server.py start``) —
    ``run_migrations`` setzt die Variable deshalb selbst, wie ``uvicorn_start``
    und ``cmd_reset_admin_password``. Und weil das Kind dann UTF-8 schreibt,
    muss der Elternprozess UTF-8 lesen, unabhaengig von seiner eigenen
    Codepage: sonst wird die Ausgabe zu Zeichensalat, und ein Byte, das cp1252
    nicht belegt (0x81/0x8D/0x8F/0x90/0x9D, etwa in „Ł" oder „”"), braeche
    ``subprocess.run`` NACH der erfolgreichen Migration mit UnicodeDecodeError ab."""

    def _run(self, srv, stdout=""):
        import subprocess as sp
        captured = {}

        def fake_run(cmd, **kw):
            captured.update(kw)
            return sp.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

        with patch.object(srv.subprocess, "run", side_effect=fake_run):
            srv.run_migrations({})
        return captured

    def test_kind_laeuft_im_utf8_modus(self, srv, monkeypatch):
        monkeypatch.delenv("PYTHONUTF8", raising=False)
        assert self._run(srv)["env"]["PYTHONUTF8"] == "1"

    def test_eltern_lesen_utf8_ohne_abbruch(self, srv):
        kw = self._run(srv)
        assert kw["encoding"] == "utf-8"
        assert kw["errors"] == "replace"

    def test_diagnose_landet_im_log(self, srv, caplog):
        import logging
        with caplog.at_level(logging.INFO):
            self._run(srv, stdout="halboffen: Fr ab 07:30 → Ende 23:59\n")
        assert "alembic: halboffen: Fr ab 07:30 → Ende 23:59" in caplog.text


class TestRootUeberDienstkontoInstallation:
    """SR-01-Review (2026-11-28): seit SR-01/SR-02 gehoert der
    Installationsordner root, nur data/, logs/ und config/ dem Dienstkonto.

    * ``_install_owner()`` las den Eigentuemer von BASE_DIR — der kopierfertige
      Hinweis lautete dann ``sudo -u root …`` und scheiterte erneut an pg_ctl.
    * Als root folgte das Werkzeug Links, die das Dienstkonto in data/logs/
      config legen kann (``logs/praxiszeit.log`` beim Import,
      ``config/praxiszeit.conf`` in reset-admin-password, Restore-Dateien).
      Deshalb lehnt es als root jedes Kommando ab, sobald data/ einem anderen
      Konto gehoert, und nennt die ``sudo -u <Dienstkonto>``-Zeile."""

    @staticmethod
    def _fake_pwd(monkeypatch):
        import pwd
        from types import SimpleNamespace
        monkeypatch.setattr(pwd, "getpwuid", lambda uid: SimpleNamespace(pw_name=f"konto{uid}"))

    def test_install_owner_kommt_aus_data_nicht_aus_der_wurzel(self, srv, monkeypatch, tmp_path):
        self._fake_pwd(monkeypatch)
        data = tmp_path / "data"
        data.mkdir()
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            os.chown(data, 4242, 4242)  # CI (act) laeuft als root
        monkeypatch.setattr(srv, "BASE_DIR", Path("/"))          # gehoert root
        monkeypatch.setattr(srv, "DATA_DIR", data)
        assert srv._install_owner() == f"konto{data.stat().st_uid}"

    @pytest.mark.parametrize("macos,erwartet", [(False, "praxiszeit"), (True, "_praxiszeit")])
    def test_install_owner_nennt_nie_root(self, srv, monkeypatch, macos, erwartet):
        self._fake_pwd(monkeypatch)
        monkeypatch.setattr(srv, "IS_MACOS", macos)
        monkeypatch.setattr(srv, "BASE_DIR", Path("/"))
        monkeypatch.setattr(srv, "DATA_DIR", Path("/"))          # uid 0
        monkeypatch.setattr(srv, "CONFIG_DIR", Path("/"))
        assert srv._install_owner() == erwartet

    def test_erkennt_root_ueber_dienstkonto_installation(self, srv, monkeypatch, tmp_path):
        self._fake_pwd(monkeypatch)
        data = tmp_path / "data"
        data.mkdir()
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            os.chown(data, 4242, 4242)  # CI (act) laeuft als root
        monkeypatch.setattr(srv, "DATA_DIR", data)
        monkeypatch.setattr(srv.os, "geteuid", lambda: 0, raising=False)
        assert srv._service_owned_install_as_root() == f"konto{data.stat().st_uid}"

    def test_kein_abbruch_ohne_root(self, srv, monkeypatch, tmp_path):
        monkeypatch.setattr(srv, "DATA_DIR", tmp_path)
        monkeypatch.setattr(srv.os, "geteuid", lambda: 1000, raising=False)
        assert srv._service_owned_install_as_root() is None

    def test_kein_abbruch_wenn_data_root_gehoert(self, srv, monkeypatch):
        monkeypatch.setattr(srv, "DATA_DIR", Path("/"))
        monkeypatch.setattr(srv.os, "geteuid", lambda: 0, raising=False)
        assert srv._service_owned_install_as_root() is None

    def test_main_lehnt_root_ab_und_nennt_die_dienstkonto_zeile(self, srv, monkeypatch, caplog):
        import logging
        monkeypatch.setattr(srv, "_service_owned_install_as_root", lambda: "praxiszeit")
        monkeypatch.setattr(srv.sys, "argv",
                            ["praxiszeit-server.py", "reset-admin-password", "--disable-2fa"])
        with patch.object(srv, "cmd_reset_admin_password") as handler, \
             caplog.at_level(logging.ERROR, logger="praxiszeit"):
            with pytest.raises(SystemExit) as exc:
                srv.main()
        assert exc.value.code == 1
        assert not handler.called
        assert "sudo -u praxiszeit " in caplog.text
        assert "praxiszeit-server.py reset-admin-password --disable-2fa" in caplog.text

    def test_protokolldatei_nur_ohne_root_ueber_dienstkonto(self, srv):
        # Beim Import oeffnet RotatingFileHandler logs/praxiszeit.log — als root
        # durch einen Link des Dienstkontos. Der Handler haengt deshalb an der
        # Pruefung (die Funktion steht vor dem Logging-Block).
        text = _SERVER_PATH.read_text(encoding="utf-8")
        guard = text.index("if _service_owned_install_as_root() is None:")
        assert text.index("def _service_owned_install_as_root(") < guard
        assert guard < text.index("RotatingFileHandler(") < text.index("logger.addHandler(_file_handler)")
