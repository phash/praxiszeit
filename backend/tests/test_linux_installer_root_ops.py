"""SR-01 (Security-Audit 2026-11-28): der Linux-Installer laeuft als root und
arbeitet in Verzeichnissen, die dem Dienstkonto ``praxiszeit`` gehoeren.

Vorher:
* ``mkdir -p data/backups data/run`` + ``chown`` (ohne ``-h``) im PG-Major-
  Upgrade-Zweig folgten einem vom Dienstkonto gelegten Symlink — z. B.
  ``data/backups -> /etc`` machte ``/etc`` zum Eigentum von ``praxiszeit``.
* ``echo … > data/.pg-upgrade-restore``, die Passwortdatei in ``data/run``,
  ``chmod 600`` auf den Dump, das SSL-Zertifikat und die ``praxiszeit.conf``
  wurden als root durch moegliche Symlinks hindurch geschrieben.
* ``cp -r paket/bin/* /opt/praxiszeit/bin/`` schrieb als root in einen Baum des
  Dienstkontos (ein Symlink ``bin/python -> /usr`` lenkte den Kopiervorgang
  nach ``/usr``); am Ende machte ``chown -R praxiszeit /opt/praxiszeit`` auch
  ``bin/``, ``app/`` und das Wurzelverzeichnis wieder zum Eigentum des Dienstes.
* ``install-local.sh`` fuehrte bei einer Wiederholung ``venv/bin/pip`` — vom
  Dienstkonto veraenderbar — als root aus.

Jetzt: die Wurzel, ``bin/``, ``app/`` und ``praxiszeit-server.py`` gehoeren
root; ``bin``/``app`` werden aus dem Paket neu aufgebaut (nicht gemischt);
alles unterhalb von ``data``/``logs``/``config`` legt der Installer als
Dienstkonto an (``as_service``); vom Dienstkonto gelegte Symlinks an den
verwalteten Pfaden brechen die Installation mit Meldung ab.

Statische Pruefung der Skripte (wie test_native_security_hardening.py); den
echten Lauf mit gelegtem Symlink faehrt ``tools/linux-installer-test/run.sh``
in einem Wegwerf-Container.
"""
import re
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_INSTALL_SH = _REPO / "installer" / "linux" / "install.sh"
_INSTALL_LOCAL_SH = _REPO / "installer" / "linux" / "install-local.sh"

pytestmark = pytest.mark.skipif(
    not _INSTALL_SH.exists(),
    reason=f"installer/linux not reachable at {_INSTALL_SH}",
)

_SCRIPTS = [_INSTALL_SH, _INSTALL_LOCAL_SH]


def _logical_lines(path: Path) -> list[str]:
    """Ausfuehrbare Zeilen: ohne Kommentarzeilen und Heredoc-Inhalte
    (Unit-/Konfigurationstext), Fortsetzungszeilen zusammengefuegt."""
    out: list[str] = []
    heredoc_end = None
    pending = ""
    for raw in path.read_text(encoding="utf-8").splitlines():
        if heredoc_end is not None:
            if raw.strip() == heredoc_end:
                heredoc_end = None
            continue
        if raw.strip().startswith("#"):
            continue
        line = pending + raw.strip()
        if line.endswith("\\"):
            pending = line[:-1] + " "
            continue
        pending = ""
        m = re.search(r"<<-?\s*'?([A-Za-z_]+)'?", line)
        if m:
            heredoc_end = m.group(1)
        out.append(line)
    return out


def _idx(lines: list[str], needle: str) -> int:
    for i, line in enumerate(lines):
        if needle in line:
            return i
    raise AssertionError(f"nicht gefunden: {needle!r}")


# Unterhalb von data/logs/config (dem Dienstkonto beschreibbar) oder Variablen,
# die dorthin zeigen.
_SERVICE_PATH = re.compile(
    r'\$\{INSTALL_DIR\}/(data|logs|config)/'
    r'|\$\{(DUMP_FILE|PGPASS_FILE|RUN_DIR|OLD_PGDATA)\}'
)
_WRITE = re.compile(
    r'(^|[\s;(|&])(mkdir|mv|cp|rm|chmod|chown|ln|tee|touch|openssl\s+req)\s'
    r'|(?<![0-9&])>\s*["\'$/]'
)


def _is_message(line: str) -> bool:
    return re.match(r'(info|warn|error|echo)\s+"', line) is not None and ">" not in line.split('"')[-1]


@pytest.mark.parametrize("script", _SCRIPTS, ids=lambda p: p.name)
def test_root_writes_below_service_dirs_run_as_the_service_account(script):
    offenders = [
        line for line in _logical_lines(script)
        if _SERVICE_PATH.search(line) and _WRITE.search(line)
        and not _is_message(line) and "as_service" not in line
    ]
    assert offenders == [], offenders


@pytest.mark.parametrize("script", _SCRIPTS, ids=lambda p: p.name)
def test_chown_never_follows_symlinks(script):
    for line in _logical_lines(script):
        if re.search(r"(^|[\s;(])chown\s", line):
            assert re.search(r"chown\s+(-h|-R -P)\s", line), line


@pytest.mark.parametrize("script", _SCRIPTS, ids=lambda p: p.name)
def test_install_dir_is_not_handed_to_the_service_recursively(script):
    for line in _logical_lines(script):
        if re.search(r"chown\s.*-R", line):
            assert not re.search(r'"\$\{INSTALL_DIR\}"\s*$', line), line
            assert "SERVICE_USER" not in line and "praxiszeit:praxiszeit" not in line, line


@pytest.mark.parametrize("script", _SCRIPTS, ids=lambda p: p.name)
def test_service_account_helper_uses_runuser(script):
    text = script.read_text(encoding="utf-8")
    assert re.search(r"^as_service\(\) \{", text, re.M)
    assert "runuser -u" in text


@pytest.mark.parametrize("script", _SCRIPTS, ids=lambda p: p.name)
def test_foreign_symlinks_abort_with_a_message(script):
    text = script.read_text(encoding="utf-8")
    body = text[text.index("refuse_service_symlinks() {"):]
    body = body[:body.index("\n}\n")]
    assert "[ -L " in body
    assert "stat -c %u" in body       # nur Links von root sind erlaubt
    assert "exit 1" in body
    assert "chown -h root:root" in body  # Hinweis fuer selbst gelegte Links


def test_install_sh_secures_the_install_root_before_any_write():
    lines = _logical_lines(_INSTALL_SH)
    root = _idx(lines, 'chown -h root:root "${INSTALL_DIR}"')
    guard = _idx(lines, "refuse_service_symlinks \"${INSTALL_DIR}\"")
    check = _idx(lines, 'refuse_service_symlinks "${INSTALL_DIR}/data"')
    assert guard < root < check
    # vor dem Dienst-Stopp, dem Upgrade-Zweig und jedem Schreiben unterhalb
    assert check < _idx(lines, 'systemctl stop "${SERVICE_NAME}"')
    assert check < _idx(lines, 'OLD_PGDATA="${INSTALL_DIR}/data/db"')
    for i, line in enumerate(lines):
        if re.search(r'\$\{INSTALL_DIR\}/', line) and _WRITE.search(line) and not _is_message(line):
            assert i > root, line
    joined = "\n".join(lines[check:check + 1])
    for p in ("data", "logs", "config", "data/db", "data/backups", "data/run",
              "config/ssl", "config/praxiszeit.conf", "config/.db-credentials",
              "config/license.key", "data/.pg-upgrade-restore"):
        assert f'"${{INSTALL_DIR}}/{p}"' in joined, p


def test_install_sh_replaces_program_dirs_as_root_instead_of_merging():
    lines = _logical_lines(_INSTALL_SH)
    text = "\n".join(lines)
    assert 'cp -r "${SCRIPT_DIR}/bin/"*' not in text
    assert 'cp -r "${SCRIPT_DIR}/app/"*' not in text
    assert 'mktemp -d "${INSTALL_DIR}/.${name}.new.XXXXXX"' in text
    assert 'chown -R -P root:root "${stage}"' in text
    assert 'rm -rf "${INSTALL_DIR:?}/${name}"' in text
    assert "replace_program_dir bin" in text and "replace_program_dir app" in text
    # der Orchestrator wird nicht durch eine vorhandene Datei hindurch kopiert
    rm = _idx(lines, 'rm -f "${INSTALL_DIR}/praxiszeit-server.py"')
    cp = _idx(lines, 'cp "${SCRIPT_DIR}/praxiszeit-server.py" "${INSTALL_DIR}/praxiszeit-server.py"')
    assert rm < cp
    assert 'chown -h root:root "${INSTALL_DIR}/praxiszeit-server.py"' in text
    # data/logs/config: nur die Verzeichnisse selbst, nicht rekursiv
    assert "for d in data logs config; do" in text
    assert '[ -L "${target}" ] && target=$(readlink -f "${target}")' in text
    assert 'chown -h "${SERVICE_USER}:${SERVICE_USER}" "${target}"' in text


def test_install_sh_runs_old_pg_binaries_only_as_service_account():
    for line in _logical_lines(_INSTALL_SH):
        if "${OLD_PGBIN}/" in line and not line.startswith("OLD_PGBIN="):
            assert line.startswith("if ! as_service ") or line.startswith("as_service "), line
        assert not re.search(r'(^|[\s;(])"\$\{INSTALL_DIR\}/bin/', line), line


def test_install_local_rebuilds_the_venv_as_root_before_running_pip():
    lines = _logical_lines(_INSTALL_LOCAL_SH)
    text = "\n".join(lines)
    rm = _idx(lines, 'rm -rf "${INSTALL_DIR:?}/venv"')
    venv = _idx(lines, 'python3 -m venv "${INSTALL_DIR}/venv"')
    pip = _idx(lines, '"${INSTALL_DIR}/venv/bin/pip"')
    root = _idx(lines, 'chown -h root:root "${INSTALL_DIR}"')
    assert root < rm < venv < pip
    assert 'rm -rf "${INSTALL_DIR:?}/app"' in text
    assert "chown -R -P root:root" in text


def test_pipefail_runs_in_bash_not_dash():
    """/bin/sh ist auf Debian/Ubuntu dash: `sh -c "set -o pipefail; …"` brach
    mit "Illegal option -o pipefail" ab — der PG-Major-Upgrade-Zweig scheiterte
    dort immer (gefunden im SR-01-Containerlauf)."""
    for line in _logical_lines(_INSTALL_SH):
        if "set -o pipefail" in line:
            assert 'bash -c "set -o pipefail' in line, line


@pytest.mark.parametrize("script", _SCRIPTS, ids=lambda p: p.name)
def test_service_account_child_runs_detached_from_roots_terminal(script):
    # SR-01-Review: im Update-Fall laufen vom Dienstkonto veraenderbare alte
    # PG-Binaries ueber as_service. Am Terminal von root koennten sie per
    # TIOCSTI Befehle in root's Shell tippen oder Eingaben mitlesen. Darum:
    # eigene Sitzung (setsid, kein steuerndes Terminal) und keine
    # Terminal-Deskriptoren (stdin /dev/null, stdout/stderr ueber eine Pipe).
    text = script.read_text(encoding="utf-8")
    body = text[text.index("as_service() {"):]
    body = body[:body.index("\n}\n")]
    runs = [l for l in body.splitlines() if re.search(r"\b(runuser|sudo)\s+-u\b", l)]
    assert runs, body
    for line in runs:
        assert "setsid --wait" in line, line
    assert "[ -t 0 ] && exec </dev/null" in body
    assert "[ -t 1 ] && exec > >(cat)" in body
    assert "[ -t 2 ] && exec 2> >(cat >&2)" in body
