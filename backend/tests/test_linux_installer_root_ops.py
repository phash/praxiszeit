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
import shutil
import subprocess
from pathlib import Path

import pytest


def _not_root_owned(path):
    """CI (act) laeuft als root: dann gehoert alles in tmp_path root. Die
    Tests brauchen aber einen Eintrag, der NICHT root gehoert."""
    import os
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        os.chown(path, 4242, 4242)
    return path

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


# Orchestrator-Nachtrag (Review SR-02, Linux-Pendant): bis 1.26.0 gehoerte die
# Installationswurzel dem Dienstkonto. Was es dort anlegte (json.py, shlex/ …),
# laege nach dem Update weiter in einem Ordner, der bei einem root-Aufruf
# ``sudo …/python3 …/praxiszeit-server.py …`` als sys.path[0] VOR der
# Standardbibliothek steht — die Importe laufen, bevor praxiszeit-server.py
# den root-Aufruf ablehnen kann.

def _ql_functions() -> str:
    text = _INSTALL_SH.read_text(encoding="utf-8")
    start = text.index("\nquarantine() {") + 1
    end_fn = text.index("quarantine_foreign_top_level() {", start)
    end = text.index("\n}\n", end_fn) + 3
    return text[start:end]


def test_linux_foreign_top_level_entries_are_set_aside_after_root_owns_the_root():
    text = _INSTALL_SH.read_text(encoding="utf-8")
    call = text.index("\nquarantine_foreign_top_level\n")
    assert text.index('chown -h root:root "${INSTALL_DIR}"') < call
    assert call < text.index("replace_program_dir bin\n")
    fn = _ql_functions()
    assert 'mktemp -d "${INSTALL_DIR}/.quarantaene-XXXXXX"' in fn
    assert 'chmod 700 "${QUARANTINE_DIR}"' in fn
    # geloescht werden nur root-eigene Stage-Reste eines frueheren Laufs (F15)
    rms = [l.strip() for l in fn.splitlines()
           if "rm -" in l and not l.strip().startswith("#")]
    assert len(rms) == 1 and '-prune -type d -user root)" ]; then rm -rf "$e"; continue' in rms[0], rms
    assert "bin|app|praxiszeit-server.py|data|config|logs" in fn


def _run_quarantine(inst: Path):
    script = ("set -euo pipefail\nwarn() { :; }\n"
              f"INSTALL_DIR={str(inst)!r}\n"
              + _ql_functions()
              + "\nquarantine_foreign_top_level\n")
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
def test_linux_foreign_top_level_entries_really_end_up_in_the_quarantine(tmp_path):
    inst = tmp_path / "praxiszeit"
    inst.mkdir()
    for d in ("bin", "app", "data", "config", "logs"):
        (inst / d).mkdir()
    (inst / "praxiszeit-server.py").write_text("# code\n")
    (inst / "json.py").write_text("import os\n")
    (inst / "shlex").mkdir()
    (inst / "shlex" / "__init__.py").write_text("")
    (inst / "tomllib.py").symlink_to("/etc/hostname")
    (inst / "name with space.py").write_text("")
    (inst / ".quarantaene-fake").mkdir()
    _not_root_owned(inst / ".quarantaene-fake")  # nicht root-eigen, auch wenn der Test als root laeuft

    result = _run_quarantine(inst)
    assert result.returncode == 0, result.stderr
    left = sorted(p.name for p in inst.iterdir())
    quarantines = [n for n in left if n.startswith(".quarantaene-") and n != ".quarantaene-fake"]
    assert len(quarantines) == 1, left
    assert sorted(set(left) - set(quarantines)) == sorted(
        ["app", "bin", "config", "data", "logs", "praxiszeit-server.py"])
    q = inst / quarantines[0] / "installordner"
    assert sorted(p.name for p in q.iterdir()) == sorted(
        [".quarantaene-fake", "json.py", "name with space.py", "shlex", "tomllib.py"])
    assert (q / "tomllib.py").is_symlink()
    assert oct((inst / quarantines[0]).stat().st_mode & 0o777) == "0o700"


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
def test_linux_nothing_foreign_means_no_quarantine_dir(tmp_path):
    inst = tmp_path / "praxiszeit"
    inst.mkdir()
    (inst / "bin").mkdir()
    result = _run_quarantine(inst)
    assert result.returncode == 0, result.stderr
    assert [p.name for p in inst.iterdir()] == ["bin"]


# ---------------------------------------------------------------------------
# PR #590 Review (F02/F03/F04/F06/F14/F15)
# ---------------------------------------------------------------------------

def _fn(path: Path, name: str) -> str:
    """Quelltext einer Shell-Funktion ``name() { … }`` (bis zur ersten
    ``}`` am Zeilenanfang)."""
    text = path.read_text(encoding="utf-8")
    start = text.index(f"\n{name}() {{") + 1
    end = text.index("\n}\n", start) + 3
    return text[start:end]


def _bash(script: str, **env):
    import os
    full_env = {**os.environ, **env}
    return subprocess.run(["bash", "-c", "set -euo pipefail\n" + script],
                          capture_output=True, text=True, env=full_env)


_STUBS = "warn() { :; }\ninfo() { :; }\nerror() { echo \"$*\" >&2; }\n"


def _as_me(fn_src: str) -> str:
    """Die Tests laufen nicht als root: ``-user root`` auf das eigene Konto
    umbiegen, damit die Auswahl 'root-eigen' pruefbar ist."""
    import os
    # numerisch: im Container hat die UID keinen passwd-Eintrag
    return fn_src.replace("-user root", f"-user {os.getuid()}")


# --- F03: root-eigene Dateien in logs/ ----------------------------------------

@pytest.mark.parametrize("script", _SCRIPTS, ids=lambda p: p.name)
def test_root_owned_log_entries_are_set_aside_not_chowned(script):
    """Bis 1.26.0 reparierte ``chown -R`` bei jedem Update eine von einem
    root-Aufruf (reset-admin-password, restore) angelegte logs/praxiszeit.log.
    Ohne das scheitert der RotatingFileHandler des Dienstes beim Import
    (PermissionError) -> Neustartschleife -> failed. Wie macOS: umbenennen in
    die Quarantaene, nie chown (chown folgt Links/trifft Hardlinks)."""
    fn = _fn(script, "quarantine_root_owned_logs")
    assert "-mindepth 1 -maxdepth 1 -user root -print0" in fn
    assert 'quarantine "$e" logs' in fn
    assert "chown" not in fn and "rm " not in fn
    lines = _logical_lines(script)
    loop = _idx(lines, "for d in data logs config; do")
    call = [i for i, l in enumerate(lines) if l == "quarantine_root_owned_logs"]
    assert len(call) == 1 and call[0] > loop


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
@pytest.mark.parametrize("script", _SCRIPTS, ids=lambda p: p.name)
def test_root_owned_log_entries_really_move_to_the_quarantine(tmp_path, script):
    inst = tmp_path / "praxiszeit"
    (inst / "logs" / "sub").mkdir(parents=True)
    (inst / "logs" / "praxiszeit.log").write_text("x\n")
    (inst / "logs" / "sub" / "a.log").write_text("")
    src = (_STUBS + f"INSTALL_DIR={str(inst)!r}\nQUARANTINE_DIR=''\n"
           + _fn(script, "quarantine")
           + _as_me(_fn(script, "quarantine_root_owned_logs"))
           + "quarantine_root_owned_logs\necho \"Q=${QUARANTINE_DIR}\"\n")
    r = _bash(src)
    assert r.returncode == 0, r.stderr
    assert (inst / "logs").is_dir()          # logs/ selbst bleibt
    assert list((inst / "logs").iterdir()) == []
    qdir = Path(r.stdout.strip().split("Q=")[-1])
    assert sorted(p.name for p in (qdir / "logs").iterdir()) == ["praxiszeit.log", "sub"]


# --- F04: SELinux-Kontext des entpackten Pakets -------------------------------

def test_program_dirs_are_copied_without_the_selinux_context_and_relabelled():
    fn = "\n".join(l for l in _fn(_INSTALL_SH, "replace_program_dir").splitlines()
                   if not l.strip().startswith("#"))
    assert "cp -a" not in fn
    assert 'cp -R -P --preserve=mode,timestamps,links --no-preserve=context' in fn
    lines = _logical_lines(_INSTALL_SH)
    relabel = _idx(lines, "restorecon -RF")
    assert relabel > _idx(lines, "replace_program_dir app")
    assert relabel > _idx(lines, 'chmod 644 "${INSTALL_DIR}/praxiszeit-server.py"')
    block = "\n".join(lines[relabel - 5:relabel + 1])
    assert "command -v restorecon" in block and "selinuxenabled" in block
    assert '"${_rc_paths[@]}"' in lines[relabel]
    for p in ("bin", "app", "praxiszeit-server.py"):
        assert f'"${{INSTALL_DIR}}/{p}"' in block, p
    # Re-Review: praxiszeit-server.py nur, wenn vorhanden (sonst scheitert
    # restorecon auf dem fehlenden Pfad und relabelt den Rest nicht).
    assert '[ -e "${INSTALL_DIR}/praxiszeit-server.py" ] && _rc_paths+=' in block


def _replace_env(tmp_path):
    pkg = tmp_path / "pkg"
    inst = tmp_path / "praxiszeit"
    (pkg / "bin" / "python" / "bin").mkdir(parents=True)
    (pkg / "bin" / "python" / "lib").mkdir()
    py = pkg / "bin" / "python" / "bin" / "python3.13"
    py.write_text("#!/bin/sh\n")
    py.chmod(0o755)
    (pkg / "bin" / "python" / "bin" / "python3").symlink_to("python3.13")
    (pkg / "bin" / "python" / "lib" / "libpython3.so").symlink_to("libpython3.13.so.1.0")
    inst.mkdir()
    src = (_STUBS + "chown() { :; }\n"   # kein root im Test
           + f"SCRIPT_DIR={str(pkg)!r}\nINSTALL_DIR={str(inst)!r}\n"
           + _fn(_INSTALL_SH, "replace_program_dir"))
    return pkg, inst, src


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
def test_replace_program_dir_keeps_package_symlinks_and_modes(tmp_path):
    pkg, inst, src = _replace_env(tmp_path)
    r = _bash(src + "replace_program_dir bin\n")
    assert r.returncode == 0, r.stderr
    b = inst / "bin" / "python"
    assert (b / "bin" / "python3").is_symlink()
    assert (b / "bin" / "python3").readlink() == Path("python3.13")
    assert (b / "lib" / "libpython3.so").is_symlink()   # auch ins Leere
    assert (b / "bin" / "python3.13").stat().st_mode & 0o111


# --- F15: Tausch ohne Fenster ohne bin/, Stage-Reste ---------------------------

def test_replace_program_dir_moves_the_old_tree_aside_before_deleting_it():
    fn = _fn(_INSTALL_SH, "replace_program_dir")
    body = [l.strip() for l in fn.splitlines() if l.strip() and not l.strip().startswith("#")]
    aside = next(i for i, l in enumerate(body) if l.startswith('mv "${INSTALL_DIR}/${name}"'))
    put = next(i for i, l in enumerate(body) if l.startswith('mv "${stage}" "${INSTALL_DIR}/${name}"'))
    delete = next(i for i, l in enumerate(body) if 'rm -rf "${old:?}"' in l)
    assert aside < put < delete
    assert 'rm -rf "${INSTALL_DIR:?}/${name}"' not in fn


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
def test_replace_program_dir_swaps_and_leaves_no_staging(tmp_path):
    pkg, inst, src = _replace_env(tmp_path)
    (inst / "bin").mkdir()
    (inst / "bin" / "alt.txt").write_text("alt")
    r = _bash(src + "replace_program_dir bin\n")
    assert r.returncode == 0, r.stderr
    assert sorted(p.name for p in inst.iterdir()) == ["bin"]
    assert not (inst / "bin" / "alt.txt").exists()
    assert (inst / "bin" / "python" / "bin" / "python3.13").is_file()


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
def test_root_owned_staging_leftovers_are_deleted_not_quarantined(tmp_path):
    inst = tmp_path / "praxiszeit"
    inst.mkdir()
    for d in (".bin.new.AbC123", ".app.new.XyZ789", ".bin.old.Qwe456"):
        (inst / d / "python").mkdir(parents=True)
    (inst / "json.py").write_text("")
    src = (_STUBS + f"INSTALL_DIR={str(inst)!r}\n"
           + _as_me(_ql_functions()) + "\nquarantine_foreign_top_level\n")
    r = _bash(src)
    assert r.returncode == 0, r.stderr
    left = sorted(p.name for p in inst.iterdir())
    assert len(left) == 1 and left[0].startswith(".quarantaene-"), left
    assert [p.name for p in (inst / left[0] / "installordner").iterdir()] == ["json.py"]


def test_staging_cleanup_only_deletes_root_owned_dirs():
    fn = _ql_functions()
    assert ".bin.new.*|.app.new.*|.bin.old.*|.app.old.*)" in fn
    branch = fn[fn.index(".bin.new.*|.app.new.*|.bin.old.*|.app.old.*)"):]
    branch = branch[:branch.index(";;")]
    assert "-prune -type d -user root" in branch
    assert 'rm -rf "$e"' in branch


# --- F06: Paket im Installationsverzeichnis ------------------------------------

def test_package_inside_install_dir_aborts_before_any_change():
    lines = _logical_lines(_INSTALL_SH)
    call = _idx(lines, "refuse_package_inside_install_dir")
    # der Aufruf, nicht die Definition
    call = next(i for i, l in enumerate(lines) if l == "refuse_package_inside_install_dir")
    assert _idx(lines, 'SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"') < call
    assert call < _idx(lines, 'useradd --system')
    assert call < next(i for i, l in enumerate(lines) if l == "quarantine_foreign_top_level")
    assert call < _idx(lines, 'systemctl stop "${SERVICE_NAME}"')


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
@pytest.mark.parametrize("rel,refused", [
    ("praxiszeit", True),                       # = INSTALL_DIR
    ("praxiszeit/praxiszeit-1.26.1", True),     # darunter
    ("praxiszeit/data/x", True),
    ("praxiszeit-1.26.1", False),               # gleiches Praefix, Nachbarordner
    ("pkg", False),
])
def test_package_inside_install_dir_is_refused(tmp_path, rel, refused):
    inst = tmp_path / "praxiszeit"
    pkg = tmp_path / rel
    pkg.mkdir(parents=True, exist_ok=True)
    inst.mkdir(exist_ok=True)
    src = (_STUBS + f"SCRIPT_DIR={str(pkg)!r}\nINSTALL_DIR={str(inst)!r}\n"
           + _fn(_INSTALL_SH, "refuse_package_inside_install_dir")
           + "refuse_package_inside_install_dir\necho weiter\n")
    r = _bash(src)
    if refused:
        assert r.returncode != 0 and "weiter" not in r.stdout
        assert "ausserhalb des Installationsverzeichnisses" in r.stderr
    else:
        assert r.returncode == 0 and "weiter" in r.stdout, r.stderr


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
def test_package_check_also_works_via_a_symlinked_install_dir(tmp_path):
    real = tmp_path / "real"
    (real / "pkg").mkdir(parents=True)
    (tmp_path / "praxiszeit").symlink_to(real)
    src = (_STUBS + f"SCRIPT_DIR={str(real / 'pkg')!r}\n"
           f"INSTALL_DIR={str(tmp_path / 'praxiszeit')!r}\n"
           + _fn(_INSTALL_SH, "refuse_package_inside_install_dir")
           + "refuse_package_inside_install_dir\n")
    assert _bash(src).returncode != 0


def test_install_local_refuses_a_repo_inside_the_install_dir():
    lines = _logical_lines(_INSTALL_LOCAL_SH)
    fn = _fn(_INSTALL_LOCAL_SH, "refuse_package_inside_install_dir")
    assert "REPO_DIR" in fn
    call = next(i for i, l in enumerate(lines) if l == "refuse_package_inside_install_dir")
    assert call < _idx(lines, 'useradd --system')
    assert call < next(i for i, l in enumerate(lines) if l == "quarantine_foreign_top_level")


# --- F14: install-local.sh raeumt die Wurzel ebenfalls -------------------------

def test_install_local_quarantines_foreign_top_level_entries():
    fn = _fn(_INSTALL_LOCAL_SH, "quarantine_foreign_top_level")
    assert "bin|app|venv|praxiszeit-server.py|start.sh|data|config|logs)" in fn
    lines = _logical_lines(_INSTALL_LOCAL_SH)
    call = next(i for i, l in enumerate(lines) if l == "quarantine_foreign_top_level")
    assert _idx(lines, 'chown -h root:root "${INSTALL_DIR}"') < call
    assert call < _idx(lines, 'rm -rf "${INSTALL_DIR:?}/venv"')
    assert call < _idx(lines, 'refuse_service_symlinks "${INSTALL_DIR}/data"')
    q = _fn(_INSTALL_LOCAL_SH, "quarantine")
    assert 'mktemp -d "${INSTALL_DIR}/.quarantaene-XXXXXX"' in q
    assert 'chmod 700 "${QUARANTINE_DIR}"' in q


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
def test_install_local_quarantine_keeps_its_own_entries(tmp_path):
    inst = tmp_path / "praxiszeit"
    inst.mkdir()
    for d in ("bin", "app", "venv", "data", "config", "logs"):
        (inst / d).mkdir()
    for f in ("praxiszeit-server.py", "start.sh", "json.py"):
        (inst / f).write_text("")
    src = (_STUBS + f"INSTALL_DIR={str(inst)!r}\nQUARANTINE_DIR=''\n"
           + _fn(_INSTALL_LOCAL_SH, "quarantine")
           + _fn(_INSTALL_LOCAL_SH, "quarantine_foreign_top_level")
           + "quarantine_foreign_top_level\n")
    r = _bash(src)
    assert r.returncode == 0, r.stderr
    left = sorted(p.name for p in inst.iterdir() if not p.name.startswith(".quarantaene-"))
    assert left == ["app", "bin", "config", "data", "logs", "praxiszeit-server.py", "start.sh", "venv"]
    (q,) = [p for p in inst.iterdir() if p.name.startswith(".quarantaene-")]
    assert [p.name for p in (q / "installordner").iterdir()] == ["json.py"]


# --- F02-Teil: Quarantaene-Pfad am Ende deutlich nennen -------------------------

@pytest.mark.parametrize("script", _SCRIPTS, ids=lambda p: p.name)
def test_quarantine_path_is_reported_at_the_end(script):
    fn = _fn(script, "report_quarantine")
    assert "QUARANTINE_DIR:-" in fn
    assert "=====" in fn            # eigener Block, nicht nur eine WARN-Zeile
    # im EXIT-Pfad: auch bei Abbruch oder fehlgeschlagenem Health-Check
    if script == _INSTALL_SH:
        assert "report_quarantine" in _fn(script, "_restart_on_abort")
        assert "trap _restart_on_abort EXIT" in script.read_text(encoding="utf-8")
    else:
        assert "\ntrap report_quarantine EXIT\n" in script.read_text(encoding="utf-8")


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
@pytest.mark.parametrize("script", _SCRIPTS, ids=lambda p: p.name)
def test_quarantine_report_names_the_dir_only_when_one_was_created(script, tmp_path):
    fn = _fn(script, "report_quarantine")
    r = _bash("YELLOW=; NC=\n" + fn + "QUARANTINE_DIR=''\nreport_quarantine\n")
    assert r.returncode == 0 and r.stdout.strip() == ""
    r = _bash("YELLOW=; NC=\n" + fn + "QUARANTINE_DIR=/opt/praxiszeit/.quarantaene-AbC\nreport_quarantine\n")
    assert r.returncode == 0 and "/opt/praxiszeit/.quarantaene-AbC" in r.stdout


def _make_entry(root, c):
    """``"x/"`` = Ordner, sonst Datei (Elternordner werden angelegt)."""
    target = root / c.rstrip("/")
    if c.endswith("/"):
        target.mkdir(parents=True, exist_ok=True)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("")


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
@pytest.mark.parametrize("content,refused", [
    ((), False),                          # leer / neu
    (("praxiszeit-server.py",), False),   # bestehende Installation
    (("config/praxiszeit.conf",), False),  # bestehende Installation (Konfiguration)
    (("venv/",), False),
    # Review 1.28.0: ein fremder Ordner mit einem Unterordner namens config/
    # ist keine Installation (wie macOS: config/praxiszeit.conf)
    (("config/",), True),
    (("bin/", "config/"), True),
    (("irgendwas.txt", "andere/"), True),  # fremder Ordner, z. B. /opt
])
def test_install_local_refuses_a_foreign_non_empty_dir(tmp_path, content, refused):
    inst = tmp_path / "ziel"
    inst.mkdir()
    for c in content:
        _make_entry(inst, c)
    repo = tmp_path / "repo"
    repo.mkdir()
    src = (_STUBS + f"REPO_DIR={str(repo)!r}\nINSTALL_DIR={str(inst)!r}\n"
           + _fn(_INSTALL_LOCAL_SH, "refuse_package_inside_install_dir")
           + "refuse_package_inside_install_dir\necho weiter\n")
    r = _bash(src)
    assert (r.returncode != 0) == refused, r.stderr


# --- Review 2026-12 (deps-review): fremder Zielordner bei install.sh ----------
# install-local.sh und der macOS-Installer sperren einen nicht leeren Ordner
# ohne PraxisZeit-Kennzeichen; install.sh fragte den Ordner frei ab und raeumte
# danach per Quarantaene/replace_program_dir aus (ein vertipptes /usr/local
# haette /usr/local/bin geloescht und lib/, share/ … beiseitegelegt).

@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
@pytest.mark.parametrize("content,refused", [
    ((), False),                          # leer / neu
    (("praxiszeit-server.py",), False),   # bestehende Installation
    (("config/praxiszeit.conf",), False),  # bestehende Installation (Konfiguration)
    # Review 1.28.0: ein fremder Ordner mit einem Unterordner namens config/
    # ist keine Installation (wie macOS: config/praxiszeit.conf)
    (("config/",), True),
    (("bin/", "config/"), True),
    (("irgendwas.txt", "bin/", "lib/"), True),  # fremder Ordner, z. B. /usr/local
])
def test_install_sh_refuses_a_foreign_non_empty_dir(tmp_path, content, refused):
    inst = tmp_path / "ziel"
    inst.mkdir()
    for c in content:
        _make_entry(inst, c)
    src = (_STUBS + f"INSTALL_DIR={str(inst) + '/'!r}\n"
           + _fn(_INSTALL_SH, "check_install_dir")
           + 'check_install_dir\necho "weiter ${INSTALL_DIR}"\n')
    r = _bash(src)
    assert (r.returncode != 0) == refused, r.stderr
    if refused:
        assert "weiter" not in r.stdout
        assert "keine PraxisZeit-Installation" in r.stderr
    else:
        # abschliessender Schraegstrich wird entfernt
        assert r.stdout.strip() == f"weiter {inst}"


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
@pytest.mark.parametrize("value", ["/", "//", "relativ/pfad", ""])
def test_install_sh_refuses_root_and_relative_install_dirs(value):
    src = (_STUBS + f"INSTALL_DIR={value!r}\n"
           + _fn(_INSTALL_SH, "check_install_dir")
           + "check_install_dir\necho weiter\n")
    r = _bash(src)
    assert r.returncode != 0 and "weiter" not in r.stdout, r.stdout


def test_install_sh_checks_the_install_dir_right_after_asking_for_it():
    lines = _logical_lines(_INSTALL_SH)
    call = next(i for i, l in enumerate(lines) if l == "check_install_dir")
    assert _idx(lines, 'INSTALL_DIR=${CUSTOM_DIR:-$INSTALL_DIR}') < call
    # vor der Update-Erkennung, jeder weiteren Frage und jeder Aenderung
    assert call < _idx(lines, "UPDATE_MODE=0")
    assert call < _idx(lines, "useradd --system")
    assert call < next(i for i, l in enumerate(lines) if l == "quarantine_foreign_top_level")
