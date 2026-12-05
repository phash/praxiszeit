"""SR-02 (Security-Audit 2026-11-28): der macOS-Installer darf als root nichts
ausfuehren oder beschreiben, was das Dienstkonto ``_praxiszeit`` vorher
veraendern konnte.

Befund: ``chown -R _praxiszeit "${INSTALL_DIR}"`` gab bin/ und app/ dem
Dienstkonto, ``cp -R`` entfernte keine Fremddateien, und danach lief
``"${INSTALL_DIR}/bin/python/bin/python3" -c ...`` als root — eine vom
Dienstkonto eingeschleuste ``.pth``/``sitecustomize.py`` lief beim naechsten
Update als root. Dazu kamen root-Schreibzugriffe (``mkdir -p``, ``cat >``,
``chmod``, ``chown -R``) in Ordnern, die dem Dienstkonto gehoeren (Symlink- und
Hardlink-Folgen; macOS kennt kein ``fs.protected_hardlinks``).

Die Tests sind bewusst statisch: auf dem Build-/CI-Host gibt es kein macOS
(kein ``dscl``, ``launchctl``, ``hdiutil``), ein echter Installationslauf ist
nur auf einem Mac moeglich. Geprueft werden die ausfuehrbaren Zeilen von
``installer/macos/install.sh`` (Kommentare erklaeren teils den alten Weg) und
die Syntax per ``bash -n``.

Wie die anderen Installer-Tests ueberspringt sich das Modul, wenn das Repo
nicht eingebunden ist (Backend-Image ohne ``../installer``).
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
_INSTALL_SH = _REPO / "installer" / "macos" / "install.sh"

pytestmark = pytest.mark.skipif(
    not _INSTALL_SH.exists(),
    reason=f"installer/macos/install.sh not reachable at {_INSTALL_SH}",
)


def _code() -> str:
    """Nur ausfuehrbare Zeilen, ohne Kommentarzeilen."""
    text = _INSTALL_SH.read_text(encoding="utf-8")
    return "\n".join(line for line in text.splitlines()
                     if not line.strip().startswith("#"))


def _shell_lines() -> list[str]:
    """Ausfuehrbare Zeilen ohne den Inhalt der Heredocs (plist/conf)."""
    out, in_doc, end = [], False, ""
    for line in _code().splitlines():
        if in_doc:
            if line.strip() == end:
                in_doc = False
            continue
        m = re.search(r"<<-?\s*'?(\w+)'?", line)
        if m and "<<<" not in line:
            in_doc, end = True, m.group(1)
        out.append(line)
    return out


def _pos(code: str, needle: str) -> int:
    assert needle in code, f"fehlt im Installer: {needle}"
    return code.index(needle)


# --- 1. Nichts aus INSTALL_DIR laeuft als root -----------------------------------

def test_no_interpreter_from_install_dir_runs_as_root():
    """Der Interpreter unter INSTALL_DIR darf nur in den launchd-Plists stehen
    (dort laeuft er als _praxiszeit), nie als Befehl des Installers."""
    command_start = re.compile(r'(^|[;&|(`]|\$\(|\bthen|\bdo|\belse)\s*"?\$\{INSTALL_DIR\}')
    for line in _shell_lines():
        if line.lstrip().startswith(("error ", "warn ", "info ", "echo ")):
            continue  # Meldungstexte
        assert not command_start.search(line), line
        # auch nicht als Argument eines Interpreters/einer Shell
        assert not re.search(r'\b(python3?|bash|sh|env|exec)\s+"?\$\{INSTALL_DIR\}', line), line
    assert '"${INSTALL_DIR}/bin/python/bin/python3" -c' not in _code()


def test_secret_key_comes_from_openssl_not_from_a_python():
    code = _code()
    assert 'SECRET_KEY="$(openssl rand -hex 64)"' in code  # 128 Hex-Zeichen wie token_hex(64)
    assert "secrets.token_hex" not in code


def test_every_package_python_call_is_isolated():
    """Paket-Python (SCRIPT_DIR) nur mit -I: kein PYTHON*-Env, kein User-Site,
    kein Skript-/Arbeitsordner im sys.path."""
    calls = [line for line in _shell_lines()
             if '"$PYTHON"' in line and not line.lstrip().startswith(("if ", "[ "))]
    assert len(calls) >= 3, calls  # 2x pip + compileall
    assert all('"$PYTHON" -I ' in line for line in calls), calls
    assert 'PYTHON="${SCRIPT_DIR}/bin/python/bin/python3"' in _code()


def test_no_edb_installer_runs_as_root():
    """Der alte DMG-Weg startete den EDB-Installer als root mit Ziel in
    INSTALL_DIR; das Paket bringt PostgreSQL seit Jahren selbst mit."""
    code = _code()
    assert "hdiutil" not in code
    assert "installbuilder" not in code
    assert 'SCRIPT_DIR}/bin/postgresql/bin/pg_ctl' in code


# --- 2. bin/ und app/ gehoeren root und werden gespiegelt ----------------------

def test_install_dir_itself_is_root_owned_before_anything_is_copied():
    code = _code()
    root_owned = _pos(code, 'chown root:wheel "${INSTALL_DIR}"')
    assert root_owned < _pos(code, 'chmod 755 "${INSTALL_DIR}"')
    assert root_owned < _pos(code, 'rm -rf "${INSTALL_DIR:?}/bin" "${INSTALL_DIR:?}/app"')


def test_bin_and_app_are_mirrored_not_merged():
    """cp -R ueber einen bestehenden Baum laesst eingeschleuste Dateien liegen;
    deshalb vorher entfernen (rm -rf folgt keinem Symlink) und dann frisch
    kopieren. -p behaelt die Zeitstempel (pip-.pyc bleiben gueltig)."""
    code = _code()
    removed = _pos(code, 'rm -rf "${INSTALL_DIR:?}/bin" "${INSTALL_DIR:?}/app" "${INSTALL_DIR:?}/praxiszeit-server.py"')
    assert removed < _pos(code, 'cp -Rp "${SCRIPT_DIR}/bin" "${INSTALL_DIR}/bin"')
    assert removed < _pos(code, 'cp -Rp "${SCRIPT_DIR}/app" "${INSTALL_DIR}/app"')
    assert removed < _pos(code, 'cp -p "${SCRIPT_DIR}/praxiszeit-server.py" "${INSTALL_DIR}/"')
    assert 'cp -R "${SCRIPT_DIR}/bin" "${INSTALL_DIR}/"' not in code


def test_code_trees_are_root_wheel_and_not_group_writable():
    code = _code()
    owner = _pos(code, 'chown -R root:wheel "${INSTALL_DIR}/bin" "${INSTALL_DIR}/app" "${INSTALL_DIR}/praxiszeit-server.py"')
    assert owner > _pos(code, 'cp -Rp "${SCRIPT_DIR}/app" "${INSTALL_DIR}/app"')
    assert 'chmod -R go-w "${INSTALL_DIR}/bin" "${INSTALL_DIR}/app"' in code


def test_service_account_never_gets_a_recursive_chown():
    """chown -R als root in einem Baum des Dienstkontos folgt Hardlinks
    (z. B. auf /etc/sudoers) — nie wieder rekursiv an _praxiszeit."""
    for line in _shell_lines():
        if "chown" in line and "_praxiszeit" in line:
            assert "-R" not in line.split(), line
            assert "chown -h " in line, line
    assert 'chown -R _praxiszeit:_praxiszeit "${INSTALL_DIR}"' not in _code()


def test_group_migration_only_touches_files_of_the_service_account():
    """S3-12 (staff -> _praxiszeit) bleibt, aber nur fuer Eintraege, die dem
    Dienstkonto schon gehoeren und keine Symlinks sind."""
    code = _code()
    assert re.search(r'find "\$\{INSTALL_DIR\}/\$\{p\}" -prune -type d -exec chown -h _praxiszeit:_praxiszeit \{\} \+', code)
    assert re.search(r"find \"\$d\" -xdev ! -type l -user _praxiszeit ! -group _praxiszeit"
                     r" .* -exec chgrp -h _praxiszeit \{\} \+", code)


def test_bytecode_is_precompiled_and_the_service_does_not_write_it():
    code = _code()
    compiled = _pos(code, '"$PYTHON" -I -m compileall -q "${INSTALL_DIR}/app"')
    assert compiled > _pos(code, 'chown -R root:wheel "${INSTALL_DIR}/bin"')
    assert code.count("<key>PYTHONDONTWRITEBYTECODE</key>") == 2


# --- 3. Kein root-Schreiben durch Symlinks des Dienstkontos ---------------------

def test_service_is_stopped_and_its_processes_gone_before_touching_files():
    code = _code()
    first_write = _pos(code, 'chown root:wheel "${INSTALL_DIR}"')
    assert _pos(code, "launchctl bootout system/de.praxiszeit.backup") < first_write
    assert _pos(code, "crontab -u _praxiszeit -r") < first_write
    assert _pos(code, "pkill -TERM -u _praxiszeit") < first_write
    assert _pos(code, "pkill -KILL -u _praxiszeit") < first_write


def test_service_dirs_are_checked_for_symlinks_before_mkdir():
    code = _code()
    check = _pos(code, "for p in data data/db data/backups config config/ssl logs; do")
    assert "refuse_symlink" in code[check:check + 200]
    fn = code[_pos(code, "refuse_symlink() {"):]
    fn = fn[:fn.index("\n}")]
    assert '[ -L "$1" ]' in fn and "exit 1" in fn
    assert check < _pos(code, 'mkdir "${INSTALL_DIR}/${p}"')
    assert 'mkdir -p "${INSTALL_DIR}"/{' not in code


def test_config_is_written_via_rename_not_through_a_service_path():
    """cat > folgt einem vom Dienstkonto angelegten (auch toten) Symlink;
    rename ersetzt den Link selbst. Die Temp-Datei liegt im root-Ordner."""
    code = _code()
    assert 'CONF_TMP="$(mktemp "${INSTALL_DIR}/.praxiszeit.conf.XXXXXX")"' in code
    assert 'cat > "${CONF_TMP}"' in code
    mv = _pos(code, 'mv -f "${CONF_TMP}" "${INSTALL_DIR}/config/praxiszeit.conf"')
    # mv in einen Ordner (oder Link auf einen) verschoebe HINEIN -> vorher pruefen,
    # unabhaengig vom Update-Modus
    branch = code[_pos(code, 'info "Schreibe Konfiguration..."') - 600:mv]
    assert 'refuse_symlink "${INSTALL_DIR}/config/praxiszeit.conf"' in branch
    assert 'ist keine regulaere Datei' in branch
    assert 'if [ "$UPDATE_MODE" = "1" ]; then\n        refuse_symlink' not in code
    for line in _shell_lines():
        assert not re.search(r'>>?\s*"\$\{INSTALL_DIR\}/(config|data|logs)', line), line


def test_chmod_of_the_config_never_follows_links():
    """chmod folgt Symlinks und trifft Hardlinks — nur eine regulaere Datei
    mit genau einem Link wird eingeschraenkt."""
    code = _code()
    assert 'chmod 600 "${INSTALL_DIR}/config/praxiszeit.conf"' not in code
    assert re.search(r'find "\$\{INSTALL_DIR\}/config/praxiszeit.conf" -prune -type f -links 1'
                     r' -exec chmod (-h )?600 \{\} \+', code)


def test_launchd_logs_live_in_a_root_owned_directory():
    """launchd oeffnet StandardOutPath/StandardErrorPath bei jedem Neustart
    (KeepAlive). In logs/ koennte das Dienstkonto dort einen Symlink anlegen."""
    code = _code()
    for line in code.splitlines():
        if "<key>Standard" in line:
            continue
        if "<string>" in line and line.strip().endswith(".log</string>"):
            assert "${LAUNCHD_LOG_DIR}/" in line, line
    assert 'LAUNCHD_LOG_DIR="/Library/Logs/PraxisZeit"' in code
    assert 'chown root:wheel "${LAUNCHD_LOG_DIR}"' in code


def test_install_dir_must_be_an_absolute_praxiszeit_dir():
    """bin/ und app/ werden geloescht -> nie in / oder einem fremden Ordner."""
    code = _code()
    assert _pos(code, 'case "${INSTALL_DIR}" in') < _pos(code, 'rm -rf "${INSTALL_DIR:?}/bin"')
    assert 'enthaelt keine PraxisZeit-Installation' in code
    assert 'Installationsordner darf nicht / sein.' in code
    assert 'Das Paket liegt im Installationsordner' in code


# --- 3b. Altlasten aus der Zeit, als INSTALL_DIR dem Dienstkonto gehoerte -------
#
# Review SR-02: bis 1.26.0 gehoerte INSTALL_DIR selbst dem Dienstkonto. Was es
# dort anlegte (z. B. json.py, shlex.py), lag nach dem Update weiter in einem
# Ordner, der beim Aufruf ``sudo .../python3 .../praxiszeit-server.py ...``
# als sys.path[0] VOR der Standardbibliothek steht — ein root-Aufruf, den
# docs/NATIVE-BETRIEB.md (reset-admin-password bei laufender DB) vorsieht.

_FUNCS_START = "quarantine() {"
_FUNCS_END_FN = "quarantine_foreign_top_level() {"


def _quarantine_functions() -> str:
    text = _INSTALL_SH.read_text(encoding="utf-8")
    start = text.index(_FUNCS_START)
    end_fn = text.index(_FUNCS_END_FN, start)
    end = text.index("\n}\n", end_fn) + 3
    return text[start:end]


def test_foreign_top_level_entries_are_set_aside_before_root_work():
    code = _code()
    call = _pos(code, "\nquarantine_foreign_top_level\n")
    assert _pos(code, 'chown root:wheel "${INSTALL_DIR}"') < call
    assert call < _pos(code, 'rm -rf "${INSTALL_DIR:?}/bin"')
    assert call < _pos(code, '"$PYTHON" -I -m compileall')
    fn = _quarantine_functions()
    # beiseitelegen (rename), nicht loeschen; Ziel root-eigen 0700
    assert 'mktemp -d "${INSTALL_DIR}/.quarantaene-XXXXXX"' in fn
    assert 'chmod 700 "${QUARANTINE_DIR}"' in fn
    assert "rm -" not in fn
    assert "bin|app|praxiszeit-server.py|data|config|logs" in fn


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
def test_foreign_top_level_entries_really_end_up_in_the_quarantine(tmp_path):
    """Verhalten der Funktion (GNU find/mv genuegen, die Optionen sind
    dieselben wie bei BSD): nur die Positivliste bleibt liegen."""
    inst = tmp_path / "praxiszeit"
    inst.mkdir()
    for d in ("bin", "app", "data", "config", "logs"):
        (inst / d).mkdir()
    (inst / "praxiszeit-server.py").write_text("# code\n")
    (inst / ".DS_Store").write_text("")
    (inst / "json.py").write_text("import os; os.system('id')\n")
    (inst / "shlex").mkdir()
    (inst / "shlex" / "__init__.py").write_text("")
    (inst / "tomllib.py").symlink_to("/etc/hostname")
    (inst / ".hidden.py").write_text("")
    (inst / "name with space.py").write_text("")
    # nicht root-eigen -> keine echte Quarantaene eines frueheren Laufs
    (inst / ".quarantaene-fake").mkdir()
    _not_root_owned(inst / ".quarantaene-fake")
    (inst / ".quarantaene-fake" / "x.py").write_text("")

    script = ("set -euo pipefail\nwarn() { :; }\n"
              f"INSTALL_DIR={str(inst)!r}\n"
              + _quarantine_functions()
              + "\nquarantine_foreign_top_level\n")
    result = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr

    left = sorted(p.name for p in inst.iterdir())
    quarantines = [n for n in left if n.startswith(".quarantaene-") and n != ".quarantaene-fake"]
    assert len(quarantines) == 1, left
    assert sorted(set(left) - set(quarantines)) == sorted(
        [".DS_Store", "app", "bin", "config", "data", "logs", "praxiszeit-server.py"])
    q = inst / quarantines[0] / "installordner"
    moved = sorted(p.name for p in q.iterdir())
    assert moved == sorted([".hidden.py", ".quarantaene-fake", "json.py",
                            "name with space.py", "shlex", "tomllib.py"])
    assert (q / "tomllib.py").is_symlink()  # der Link selbst, nicht sein Ziel
    assert oct((inst / quarantines[0]).stat().st_mode & 0o777) == "0o700"


def test_nothing_foreign_means_no_quarantine_dir(tmp_path):
    inst = tmp_path / "praxiszeit"
    inst.mkdir()
    (inst / "bin").mkdir()
    script = ("set -euo pipefail\nwarn() { :; }\n"
              f"INSTALL_DIR={str(inst)!r}\n"
              + _quarantine_functions()
              + "\nquarantine_foreign_top_level\n")
    result = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert [p.name for p in inst.iterdir()] == ["bin"]


def test_root_owned_log_files_are_set_aside():
    """Ein root-Aufruf von praxiszeit-server.py legt logs/praxiszeit.log beim
    Rotieren als root an; der Dienst stirbt dann beim Import am
    RotatingFileHandler (PermissionError, launchd-Neustartschleife). Frueher
    reparierte das ``chown -R`` jedes Updates; jetzt wird die Datei beiseite
    gelegt (rename: kein chown auf eine Datei, die ein Hardlink sein koennte)."""
    code = _code()
    call = _pos(code, "\nquarantine_root_owned_logs\n")
    assert call > _pos(code, 'find "${INSTALL_DIR}/${p}" -prune -type d -exec chown -h')
    assert call < _pos(code, "\nlaunchctl load /Library/LaunchDaemons/de.praxiszeit.server.plist\n")
    fn = code[_pos(code, "quarantine_root_owned_logs() {"):]
    fn = fn[:fn.index("\n}")]
    assert 'find "${INSTALL_DIR}/logs" -mindepth 1 -maxdepth 1 -user root -print0' in fn
    assert 'quarantine "$e" logs' in fn


def test_service_processes_are_killed_until_none_is_left():
    """pkill sieht nur eine Momentaufnahme: ein danach geforktes Kind
    ueberlebte und koennte die Pruefe-dann-Handle-Schritte unten
    unterlaufen. KILL wiederholen und abbrechen, wenn etwas bleibt."""
    code = _code()
    kill = _pos(code, "pkill -KILL -u _praxiszeit")
    loop = code[code.rindex("for _ in", 0, kill):kill]
    assert "pgrep -u _praxiszeit" in loop
    abort = code[kill:_pos(code, 'chown root:wheel "${INSTALL_DIR}"')]
    assert "if pgrep -u _praxiszeit" in abort
    assert "Sicherheitsabbruch: Prozesse des Dienstkontos" in abort
    assert "exit 1" in abort


def test_group_migration_skips_hardlinked_files():
    code = _code()
    assert re.search(r'find "\$d" -xdev ! -type l -user _praxiszeit ! -group _praxiszeit'
                     r' \\\( -type d -o -links 1 \\\) -exec chgrp -h _praxiszeit \{\} \+', code)


def test_chmod_of_the_config_does_not_follow_a_swapped_link():
    assert re.search(r'-prune -type f -links 1 -exec chmod -h 600 \{\} \+', _code())


# --- 4. Syntax ------------------------------------------------------------------

@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
def test_install_sh_is_valid_bash():
    result = subprocess.run(["bash", "-n", str(_INSTALL_SH)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


# --- 5. Review PR #590 F05: launchd-Benutzerdomaene + Nachpruefung ---------------
# Ein vom Dienstkonto selbst angelegter launchd-Job (launchctl submit/bootstrap
# user/<uid>, KeepAlive) gehoert launchd (PID 1), nicht dem Dienstkonto: pkill
# beendet nur seine Prozesse, launchd startet ihn ~10 s spaeter neu — mitten in
# den pfadbasierten root-Schritten (Gruppen-Migration, chmod der conf,
# Quarantaene). Daher die Domaenen user/<uid> und gui/<uid> abbauen und nach den
# Dateischritten erneut pruefen.

def _function(name: str) -> str:
    text = _INSTALL_SH.read_text(encoding="utf-8")
    start = text.index(f"\n{name}() {{\n") + 1
    end = text.index("\n}\n", start) + 3
    return text[start:end]


def _stop_script(pgrep_hits: int, log: Path) -> str:
    """Stoppt das Dienstkonto mit Attrappen fuer launchctl/pkill/pgrep/crontab/id
    (Shell-Funktionen gehen vor PATH). ``pgrep_hits`` = wie oft pgrep noch einen
    Prozess meldet; < 0 = immer."""
    return ("set -euo pipefail\n"
            f"LOG={str(log)!r}\n"
            "error() { echo \"ERR $*\" >> \"$LOG\"; }\n"
            "sleep() { :; }\n"
            "id() { echo 287; }\n"
            "launchctl() { echo \"launchctl $*\" >> \"$LOG\"; return 3; }\n"
            "crontab() { echo \"crontab $*\" >> \"$LOG\"; return 1; }\n"
            "pkill() { echo \"pkill $*\" >> \"$LOG\"; }\n"
            f"HITS={pgrep_hits}\n"
            "pgrep() { echo \"pgrep $*\" >> \"$LOG\";\n"
            "  if [ \"$HITS\" -eq 0 ]; then return 1; fi\n"
            "  if [ \"$HITS\" -gt 0 ]; then HITS=$((HITS-1)); fi; return 0; }\n"
            + _function("bootout_service_account_domains")
            + _function("assert_no_service_account_processes")
            + _function("stop_service_account_processes")
            + "stop_service_account_processes\necho DONE >> \"$LOG\"\n")


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
def test_launchd_user_domains_are_booted_out_before_and_after_the_kill(tmp_path):
    log = tmp_path / "log"
    result = subprocess.run(["bash", "-c", _stop_script(2, log)],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr  # launchctl-Fehler (keine Domaene) toleriert
    lines = log.read_text().splitlines()
    assert lines[-1] == "DONE"
    boot = [i for i, l in enumerate(lines) if l.startswith("launchctl bootout")]
    assert {lines[i] for i in boot} == {"launchctl bootout user/287",
                                        "launchctl bootout gui/287"}
    first_kill = next(i for i, l in enumerate(lines) if l.startswith("pkill"))
    last_kill = max(i for i, l in enumerate(lines) if l.startswith("pkill"))
    # vor dem ersten pkill beide Domaenen ab, nach dem letzten noch einmal
    # (ein Prozess kann zwischen bootout und pkill einen Job neu anlegen)
    assert sum(1 for i in boot if i < first_kill) == 2
    assert sum(1 for i in boot if i > last_kill) == 2


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
def test_stop_aborts_when_service_processes_keep_running(tmp_path):
    log = tmp_path / "log"
    result = subprocess.run(["bash", "-c", _stop_script(-1, log)],
                            capture_output=True, text=True)
    assert result.returncode == 1
    text = log.read_text()
    assert "DONE" not in text
    assert "ERR Sicherheitsabbruch: Prozesse des Dienstkontos _praxiszeit" in text


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
def test_process_check_aborts_on_a_restarted_process(tmp_path):
    log = tmp_path / "log"
    script = ("set -euo pipefail\n"
              f"LOG={str(log)!r}\n"
              "error() { echo \"ERR $*\" >> \"$LOG\"; }\n"
              "pgrep() { return 0; }\n"
              + _function("assert_no_service_account_processes")
              + "assert_no_service_account_processes 'nach den Dateischritten'\n"
              "echo DONE >> \"$LOG\"\n")
    result = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert result.returncode == 1
    text = log.read_text()
    assert "DONE" not in text
    assert "nach den Dateischritten" in text


def test_service_processes_are_checked_again_after_the_path_steps():
    code = _code()
    call = "\nassert_no_service_account_processes 'nach den Dateischritten'\n"
    recheck = _pos(code, call)
    # nach allen pfadbasierten root-Schritten in Ordnern des Dienstkontos ...
    assert recheck > _pos(code, "-exec chgrp -h _praxiszeit {} +")
    assert recheck > _pos(code, "\nquarantine_root_owned_logs\n")
    assert recheck > _pos(code, "-exec chmod -h 600 {} +")
    assert recheck > _pos(code, 'mv -f "${CONF_TMP}" "${INSTALL_DIR}/config/praxiszeit.conf"')
    assert recheck > _pos(code, 'chown -h _praxiszeit:_praxiszeit "${LAUNCHD_LOG_DIR}/${f}"')
    # ... und bevor der Dienst (als _praxiszeit) wieder startet
    assert recheck < _pos(code, "\nlaunchctl load /Library/LaunchDaemons/de.praxiszeit.server.plist\n")
    # der Stopp selbst laeuft vor dem ersten Schreiben
    assert _pos(code, "\n    stop_service_account_processes\n") < _pos(code, 'chown root:wheel "${INSTALL_DIR}"')


# --- 6. Review PR #590 F02: Quarantaene am Ende nennen ---------------------------

@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
def test_quarantine_dir_of_this_run_is_reported_at_the_end(tmp_path):
    fn = _function("report_quarantine")
    for qdir, expect in (("/usr/local/praxiszeit/.quarantaene-AbC123", True), ("", False)):
        script = ("set -euo pipefail\nwarn() { echo \"WARN $*\"; }\n"
                  f"QUARANTINE_DIR={qdir!r}\n" + fn + "report_quarantine\n")
        result = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        if expect:
            assert "WARN" in result.stdout
            assert qdir in result.stdout
        else:
            assert result.stdout == ""
    code = _code() + "\n"
    call = _pos(code, "\nreport_quarantine\n")
    assert call > _pos(code, 'echo "  Logs:     ${INSTALL_DIR}/logs/"')


# --- Release-Review 1.26.1 (S-1): Paket im Installationsordner -------------------

def _refuse_fn() -> str:
    text = _INSTALL_SH.read_text(encoding="utf-8")
    start = _pos(text, "refuse_package_inside_install_dir() {")
    end = text.index("\n}\n", start) + 3
    return text[start:end]


def test_package_inside_install_dir_is_checked_before_any_change():
    """Wie Linux (F06): Liegt das Paket UNTER dem Installationsordner, verschiebt
    die Quarantaene (SR-02) den Paketordner, nachdem bin/ und app/ geloescht
    sind — der Abbruch muss vor jeder Aenderung kommen."""
    lines = _shell_lines()
    call = next(i for i, l in enumerate(lines) if l.strip() == "refuse_package_inside_install_dir")
    first_bootout = next(i for i, l in enumerate(lines) if "launchctl bootout" in l)
    quarantine = next(i for i, l in enumerate(lines) if l.strip() == "quarantine_foreign_top_level")
    assert call < first_bootout and call < quarantine


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
@pytest.mark.parametrize("rel,refused", [
    ("praxiszeit", True),                       # = INSTALL_DIR
    ("praxiszeit/praxiszeit-1.26.1-macos", True),
    ("praxiszeit/data/x", True),
    ("praxiszeit-1.26.1", False),               # gleiches Praefix, Nachbarordner
    ("pkg", False),
])
def test_package_inside_install_dir_is_refused(tmp_path, rel, refused):
    inst = tmp_path / "praxiszeit"
    inst.mkdir()
    pkg = tmp_path / rel
    pkg.mkdir(parents=True, exist_ok=True)
    script = ("set -euo pipefail\nerror() { echo \"$*\" >&2; }\n"
              f"SCRIPT_DIR={str(pkg)!r}\nINSTALL_DIR={str(inst)!r}\n"
              + _refuse_fn() + "refuse_package_inside_install_dir\necho weiter\n")
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    if refused:
        assert r.returncode != 0 and "weiter" not in r.stdout
        assert "ausserhalb des Installationsordners" in r.stderr
    else:
        assert r.returncode == 0 and "weiter" in r.stdout, r.stderr


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")
def test_package_check_handles_missing_and_symlinked_install_dir(tmp_path):
    real = tmp_path / "real"
    (real / "pkg").mkdir(parents=True)
    (tmp_path / "praxiszeit").symlink_to(real)
    base = "set -euo pipefail\nerror() { echo \"$*\" >&2; }\n"
    via_link = (base + f"SCRIPT_DIR={str(real / 'pkg')!r}\nINSTALL_DIR={str(tmp_path / 'praxiszeit')!r}\n"
                + _refuse_fn() + "refuse_package_inside_install_dir\n")
    assert subprocess.run(["bash", "-c", via_link], capture_output=True, text=True).returncode != 0
    fresh = (base + f"SCRIPT_DIR={str(real / 'pkg')!r}\nINSTALL_DIR={str(tmp_path / 'neu')!r}\n"
             + _refuse_fn() + "refuse_package_inside_install_dir\necho weiter\n")
    r = subprocess.run(["bash", "-c", fresh], capture_output=True, text=True)
    assert r.returncode == 0 and "weiter" in r.stdout, r.stderr
