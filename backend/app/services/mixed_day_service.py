"""Misch-Tag (Abwesenheit + Zeiteintrag am selben Tag): die F1-Klemmung nach
JEDER Änderung der Arbeits-Seite neu anwenden (Audit 2026-12, R1-B2-E2).

Die Gutschrift einer Abwesenheit an einem Tag mit geschlossenen Zeiteinträgen
ist der nicht gearbeitete Rest des Tagessolls (BERECHNUNGEN „Misch-Tage",
``calculation_service.f1_clamp_hours``). Bis 1.28.2 klemmten nur das Buchen der
Abwesenheit, die Arbeitszeit-Änderung und das Anerkennen neu. Wurde der Eintrag
danach gekürzt (vergessenes Ausstempeln korrigiert), blieb die kleine Gutschrift
stehen: Tagessoll 8 h, Eintrag 08–14 Uhr, Krank mit Gutschrift 2 h, Ende auf
09:00 korrigiert → Tagessaldo −5 h. Umgekehrt zählte ein später angelegter
Eintrag neben der vollen Gutschrift doppelt.

EINE Stelle für alle Zeiteintrags-Schreibwege (Anlegen, Bearbeiten, Löschen,
Ausstempeln, automatisches Schließen, Änderungsantrag, XLS-Import). Gerechnet
wird über ``calculation_service.reapply_f1_for_day`` — keine eigene Fassung der
Regel, ``raw_hours`` bleibt stehen. Je angepasster Abwesenheit eine
Protokollzeile (``absence_retarget_audit``), unter der Quelle des Schreibwegs.

Die Ankersperre der Person hält der Aufrufer (P5); hier wird nur gelesen und
``Absence.hours`` geschrieben. Aus einer Vorschau nur aufrufen, wenn der ganze
Lauf zurückgerollt wird (``change_request_preview_service``, #628) — hier
entstehen Protokollzeilen.
"""
from datetime import date
from typing import Iterable, List, Optional

from sqlalchemy.orm import Session

from app.models import Absence, AbsenceType, User
from app.services import absence_retarget_audit, calculation_service

MIXED_DAY_EDIT_TRIGGER = "an die geänderte Arbeitszeit des Tages angeglichen"


def reclamp_days(
    db: Session,
    owner: User,
    days: Iterable[date],
    *,
    changed_by,
    source: str,
    change_request_id=None,
) -> List:
    """F1 an jedem Tag in ``days`` neu anwenden, an dem eine Abwesenheit (ohne
    Überstundenausgleich) steht. Flusht vorher (die Session läuft mit
    ``autoflush=False``, die Klemmung liest die Einträge per SQL). Rückgabe: die
    angepassten ``AbsenceRetarget``-Zeilen."""
    if owner is None:
        return []
    days = sorted({d for d in days if d is not None})
    if not days:
        return []
    db.flush()
    with_absence = {
        row[0] for row in db.query(Absence.date).filter(
            Absence.user_id == owner.id,
            Absence.tenant_id == owner.tenant_id,  # F-026
            Absence.date.in_(days),
            Absence.type != AbsenceType.OVERTIME,
        ).all()
    }
    adjusted: List = []
    for d in days:
        if d not in with_absence:
            continue
        rows = calculation_service.reapply_f1_for_day(db, owner, d)
        if not rows:
            continue
        absence_retarget_audit.add_absence_retarget_rows(
            db, rows,
            user_id=owner.id,
            changed_by=changed_by,
            tenant_id=owner.tenant_id,
            source=source,
            trigger=MIXED_DAY_EDIT_TRIGGER,
            change_request_id=change_request_id,
        )
        adjusted.extend(rows)
    if adjusted:
        db.flush()
    return adjusted


def closed_year_warning(db: Session, tenant_id, days: Iterable[date], *,
                        for_employee: bool = False) -> Optional[str]:
    """R2-F-04: ein Zeiteintrags-Schreibweg an einem Tag eines abgeschlossenen
    Jahres ändert Ist (und über ``reclamp_days`` die Gutschrift einer
    Abwesenheit am Misch-Tag) — der eingefrorene Übertrag ist dann veraltet.
    Ebenso die Genehmigung eines Abwesenheits-Änderungsantrags.
    Nur melden, nie neu rechnen (Fix #5); ``None`` ohne abgeschlossenes Jahr.
    ``for_employee``: Satz für die antragstellende Person (Vorschau, #628) — neu
    abschließen kann nur die Verwaltung."""
    years = {d.year for d in days if d is not None}
    if not years:
        return None
    if for_employee:
        closed = calculation_service.closed_years_in_range(db, tenant_id, sorted(years))
        return " ".join(
            f"{year} ist bereits abgeschlossen. Nach der Genehmigung muss die Verwaltung "
            "den Jahresabschluss erneut ausführen." for year in closed
        ) or None
    return calculation_service.stale_year_closing_warning(db, tenant_id, years)
