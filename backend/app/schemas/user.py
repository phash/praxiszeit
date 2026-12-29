from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator
from typing import Any, List, Optional
from datetime import datetime, date
from decimal import Decimal
from uuid import UUID
from app.core import password_policy
from app.core.notices import KNOWN_NOTICE_KEYS, NOTICE_KEY_MAX_LENGTH
from app.core.email_rules import email_format_error, normalize_email
from app.models.user import UserRole
from app.schemas.validators import (
    PlausibleDate,
    WEEK_SUM_TOLERANCE, quantize_agreed_hours, quantize_one_decimal, strip_legacy_window_fields,
    validate_employment_order, validate_week_blocks,
)
from app.schemas.working_hours_change import DayBlocksIn
from app.schemas.vacation_supplement import StatutoryVacationWarning
from app.services import work_blocks_service


def _validate_password_complexity(password: str) -> str:
    """Passwortregel ohne Kontext (Länge, Zeichenklassen, Liste gängiger
    Passwörter) — Quelle ``app.core.password_policy`` (R1-E1-02). Kontextwörter
    (Name, Benutzername, Praxisname) prüfen ``UserCreate`` und die Router."""
    return password_policy.validate_password(password)


class DailySchedule(BaseModel):
    hours_monday: Optional[float] = Field(None, ge=0, le=24)
    hours_tuesday: Optional[float] = Field(None, ge=0, le=24)
    hours_wednesday: Optional[float] = Field(None, ge=0, le=24)
    hours_thursday: Optional[float] = Field(None, ge=0, le=24)
    hours_friday: Optional[float] = Field(None, ge=0, le=24)


class UserBase(BaseModel):
    username: str = Field(..., min_length=1, max_length=100)
    email: Optional[str] = None
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    weekly_hours: float = Field(..., ge=0, le=60)
    vacation_days: float = Field(..., ge=0, le=50)  # #408: Dezimal (z. B. 16,8 für 3-Tage-Teilzeit)
    work_days_per_week: int = Field(default=5, ge=1, le=7)
    track_hours: bool = True
    calendar_color: str = Field(default='#93C5FD', pattern=r'^#[0-9A-Fa-f]{6}$')
    use_daily_schedule: bool = False
    hours_monday: Optional[float] = Field(None, ge=0, le=24)
    hours_tuesday: Optional[float] = Field(None, ge=0, le=24)
    hours_wednesday: Optional[float] = Field(None, ge=0, le=24)
    hours_thursday: Optional[float] = Field(None, ge=0, le=24)
    hours_friday: Optional[float] = Field(None, ge=0, le=24)
    exempt_from_arbzg: bool = False  # §18 ArbZG: leitende Angestellte
    is_night_worker: bool = False  # §6 Abs. 2 ArbZG: Nachtarbeitnehmer (8h-Tageslimit)
    milog_working_time_account: bool = False  # #377 §2 Abs.2 MiLoG: Arbeitszeitkonto-Prüfungen
    agreed_monthly_hours: Optional[float] = Field(None, gt=0, le=400)  # #377 Baustein 2a: vereinbarte Monatszeit; None = aus weekly_hours
    use_fixed_monthly_target: bool = False  # #377 Baustein 2b: festes Monats-Soll = agreed_monthly_hours
    receives_company_closures: bool = True  # #189: nimmt an Betriebsferien teil (rollenunabhängig)
    first_work_day: Optional[date] = None  # Erster Arbeitstag
    last_work_day: Optional[date] = None   # Letzter Arbeitstag
    department: Optional[str] = Field(None, max_length=100)  # #162: Abteilung/Bereich
    child_sick_days_per_year: Optional[int] = Field(None, ge=0, le=70)  # #376 §45 SGB V; None = Tenant-Default

    # R5-B3-01: die Reihenfolge erster < letzter Arbeitstag prüft nur
    # ``UserCreate`` (bzw. ``UserUpdate``) — nie die Antwortschemas, sonst wirft
    # ein Bestand mit erster = letzter Arbeitstag beim Lesen 500 (``/auth/me``,
    # ``GET /admin/users/{id}``) und ist nicht mehr korrigierbar.

    @model_validator(mode='after')
    def check_fixed_monthly_target_requirements(self):
        # #377 Baustein 2b: festes Monats-Soll setzt vereinbarte Monatsarbeitszeit,
        # Stundenzählung UND das MiLoG-Arbeitszeitkonto voraus (koppelt an die
        # Task-9-Warnungen, die milog-gated sind).
        if self.use_fixed_monthly_target:
            if not self.agreed_monthly_hours or self.agreed_monthly_hours <= 0:
                raise ValueError("Fester Monats-Soll braucht eine vereinbarte Monatsarbeitszeit (> 0).")
            if not self.track_hours:
                raise ValueError("Fester Monats-Soll setzt Stundenzählung (track_hours) voraus.")
            if not self.milog_working_time_account:
                raise ValueError("Fester Monats-Soll setzt das MiLoG-Arbeitszeitkonto voraus.")
        return self


def _strip_username_input(v):
    """Kundenfall 2026-11-15 (Review zu Log-Audit 12): Namen mit Leerzeichen am
    Rand (eingefuegt/kopiert) gar nicht erst speichern — der Login trimmt die
    Eingabe. Nur in den Schreibschemas; Leseschemas zeigen den gespeicherten Wert."""
    return v.strip() if isinstance(v, str) else v


class UserCreate(UserBase):
    @model_validator(mode='after')
    def check_work_day_order(self):
        return validate_employment_order(self)  # #219: shared; R5-B3-01: nur Eingabe

    first_work_day: Optional[PlausibleDate] = None  # Audit 2026-12 (R1-E2-03)
    last_work_day: Optional[PlausibleDate] = None
    password: str = Field(..., min_length=10)
    role: UserRole = UserRole.EMPLOYEE
    # EXT-01: Passwort-Rueckfrage der HANDELNDEN Person — Pflicht nur beim
    # Anlegen mit ``role=admin`` (geprueft in ``create_user``). Nie serialisiert
    # (``exclude``), nie gespeichert; getrennt vom ``password`` des neuen Kontos.
    current_password: Optional[str] = Field(None, max_length=200, exclude=True, repr=False)
    # Spec 2026-10-08 (E28, 4.2): Startvertrag mit Arbeitszeit-Blöcken. STRENG
    # geprüft — nur in diesem Schreibschema, nie in den Leseschemas (E29).
    work_blocks: Optional[List[DayBlocksIn]] = None
    # Spec 11.4 (E26): gesetzt vom before-Validator, nie serialisiert.
    legacy_window_fields_sent: bool = Field(False, exclude=True)

    # Audit 2026-12 (R3-E2-03): dieselbe lockere Regel wie Verwaltung und
    # Profil (``app.core.email_rules``) — nur hier im Schreibschema, nie in
    # ``UserBase`` (Leseschemas tragen auch Bestandsadressen ohne Prüfung).
    @field_validator('email', mode='before')
    @classmethod
    def check_email(cls, v):
        v = normalize_email(v)
        if v is not None and (err := email_format_error(v)):
            raise ValueError(err)
        return v

    @model_validator(mode='before')
    @classmethod
    def reject_legacy_window_fields(cls, data):
        return strip_legacy_window_fields(data)

    @model_validator(mode='before')
    @classmethod
    def blocks_own_the_weekly_hours(cls, data):
        """Release-Review 1.26.1 (A2): mit ``work_blocks`` leitet
        ``derive_from_work_blocks`` die Wochenstunden ab und überschreibt sie.
        Die mitgeschickte Zahl (Formular: ``deriveTargets`` in Millionstel, bei
        genau 60:00 h mit krummen Tagen 60,000001) darf vorher nicht an der
        Feldgrenze ``le=60`` scheitern — die 60-h-Regel prüft
        ``validate_week_blocks`` an den Netto-Minuten."""
        if isinstance(data, dict) and data.get("work_blocks") is not None:
            data = {**data, "weekly_hours": 0}
        return data

    @field_validator("username", mode="before")
    @classmethod
    def _strip_username(cls, v):
        return _strip_username_input(v)

    @field_validator('vacation_days')
    @classmethod
    def round_vacation_days(cls, value):
        return quantize_one_decimal(value)  # F101: Numeric(4,1), wie PostgreSQL

    @field_validator('agreed_monthly_hours')
    @classmethod
    def round_agreed_monthly_hours(cls, value):
        return quantize_agreed_hours(value)  # F101: Numeric(5,1), danach > 0

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return _validate_password_complexity(v)

    @model_validator(mode='after')
    def check_password_context(self):
        """R1-E1-02: kein Passwort aus Benutzername, Namen oder E-Mail."""
        password_policy.validate_password(self.password, password_policy.context_for(
            self.username, self.first_name, self.last_name, self.email,
        ))
        return self

    # Reihenfolge zählt: Pydantic führt die ``after``-Validatoren einer Klasse in
    # Definitionsreihenfolge aus — ``derive_from_work_blocks`` muss das Soll
    # setzen, BEVOR ``check_daily_schedule_matches_weekly_hours`` den Tagesplan
    # prüft und ``weekly_hours`` summiert.
    @model_validator(mode='after')
    def derive_from_work_blocks(self):
        """Spec 4.2: ableiten und ÜBERSCHREIBEN statt 422 — ``UserBase.weekly_hours``
        ist Pflichtfeld, das Anlegeformular schickt es immer mit (Präzedenz
        „Fund E"). Bewusst anders als ``WorkingHoursChangeCreate.derive_from_blocks``,
        das ``weekly_hours``/``hours_*`` neben ``blocks`` mit 422 ablehnt.
        ``track_hours=False`` wird angenommen (11.2): die Zeile speichert Blöcke
        und abgeleitete ``hours_*``, ohne Stundenzählung wirken aber weder Soll
        noch Kappung (E35, E63)."""
        if self.work_blocks is None:
            return self
        week = validate_week_blocks(self.work_blocks)
        derived = work_blocks_service.derive_targets(week)
        self.work_blocks = [DayBlocksIn.model_validate(d) for d in week]
        self.use_daily_schedule = True
        for field in work_blocks_service.HOURS_FIELDS:
            setattr(self, field, float(derived[field]))
        self.weekly_hours = float(derived["weekly_hours"])
        self.work_days_per_week = derived["work_days_per_week"]
        return self

    @model_validator(mode='after')
    def check_daily_schedule_matches_weekly_hours(self):
        """Fund E (Abschluss-Review #431): Quervalidierung Tagesplan ↔
        ``weekly_hours`` — bisher nur bei den historisierten
        ``WorkingHoursChange``-Zeilen geprüft (``WorkingHoursChangeCreate.
        check_mode``, das Vorbild dieser Regel), nicht beim Anlegen selbst.

        Anders als im Dialog ist ``weekly_hours`` beim Anlegen ein eigenes,
        vom Admin direkt editierbares Pflichtfeld (das Formular koppelt es
        NICHT an die Tageswerte) — ``use_daily_schedule=True`` mit Tagen
        8/5/4 UND ``weekly_hours=40`` ließ sich also unwidersprochen anlegen.
        Genau dieser Wert ist der Rückfall, den ``get_schedule_for_date``
        nutzt, solange keine einzige Verlaufszeile existiert — er speist
        seitdem JEDE #415-Fläche (Kopfzeilen, Berichte, Dashboard) dauerhaft
        mit einem in sich widersprüchlichen Vertrag. Migration 067 reparierte
        nur bestehende Verlaufszeilen, nicht diesen Einstiegspunkt.

        ANGLEICHEN statt ablehnen (bewusst, wie beim Vorbild): der Admin hat
        seine Absicht bereits eindeutig über die Tageswerte ausgedrückt, ein
        hartes 422 mitten im Ausfüllen wäre nur ein Umweg zurück zur exakt
        selben Eingabe. Geprüft (Grep über Tests + `xls_import_service.py`,
        das nie User anlegt): kein Bestandsaufrufer sendet aktuell
        ``use_daily_schedule=True`` an diesen Endpoint — ein härteres Reject
        hätte ebenfalls keinen bestehenden Test gebrochen, Angleichen ist
        hier nur die freundlichere von zwei gleich sicheren Optionen.

        BEWUSST auf ``UserCreate``, NICHT auf ``UserBase``: ein
        ``mode='after'``-Validator auf ``UserBase`` liefe auch beim LESEN
        (``UserResponse.model_validate(user, from_attributes=True)``) und
        würde dort entweder eine BESTEHENDE (evtl. noch nicht migrierte oder
        vor diesem Fix angelegte) inkonsistente Zeile in einen HTTP 500
        verwandeln, oder ihren angezeigten Wert unbemerkt vom gespeicherten
        abweichen lassen — exakt die Falle, vor der der Docstring von
        ``WorkingHoursChangeCreate.check_mode`` bereits warnt.
        """
        if self.use_daily_schedule:
            days = [self.hours_monday, self.hours_tuesday, self.hours_wednesday,
                    self.hours_thursday, self.hours_friday]
            if not any(d for d in days if d):
                raise ValueError("Im Tagesplan-Modus muss mindestens ein Wochentag Stunden haben.")
            total = round(sum(d or 0 for d in days), 6)  # #592: Blocksoll trägt 6 Stellen
            if total > 60 + WEEK_SUM_TOLERANCE:  # #592: 6-stellige Tageswerte
                raise ValueError("Die Summe der Tagesstunden darf 60 nicht überschreiten.")
            self.weekly_hours = total
        return self


class UserUpdate(BaseModel):
    username: Optional[str] = Field(None, min_length=1, max_length=100)

    @field_validator("username", mode="before")
    @classmethod
    def _strip_username(cls, v):
        return _strip_username_input(v)

    role: Optional[UserRole] = None
    # EXT-01: Passwort-Rueckfrage der handelnden Person — Pflicht nur bei einem
    # Rollenwechsel ZU ``admin`` (geprueft in ``update_user`` nach der Sperre).
    # ``exclude``: faellt aus ``model_dump`` und damit aus dem setattr-Schreiben.
    current_password: Optional[str] = Field(None, max_length=200, exclude=True, repr=False)
    email: Optional[str] = None
    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    weekly_hours: Optional[float] = Field(None, ge=0, le=60)
    # Teil A: die fünf Vertragsfelder (vacation_days, track_hours und die drei
    # Minijob-Felder) sind im PUT gesperrt (400 HISTORISED_FIELDS_PUT_DETAIL in
    # ``update_user``) — nur deklariert, damit die Sperre greift; locker typisiert
    # wie ``work_blocks``, sonst würde ein Feld-Constraint die 400 zur 422 machen.
    vacation_days: Optional[Any] = None
    work_days_per_week: Optional[int] = Field(None, ge=1, le=7)
    track_hours: Optional[Any] = None
    is_active: Optional[bool] = None
    is_hidden: Optional[bool] = None
    calendar_color: Optional[str] = Field(None, pattern=r'^#[0-9A-Fa-f]{6}$')
    vacation_carryover_deadline: Optional[PlausibleDate] = None  # Eigene Frist, None = Frist der Praxis (#627)
    use_daily_schedule: Optional[bool] = None
    hours_monday: Optional[float] = Field(None, ge=0, le=24)
    hours_tuesday: Optional[float] = Field(None, ge=0, le=24)
    hours_wednesday: Optional[float] = Field(None, ge=0, le=24)
    hours_thursday: Optional[float] = Field(None, ge=0, le=24)
    hours_friday: Optional[float] = Field(None, ge=0, le=24)
    exempt_from_arbzg: Optional[bool] = None  # §18 ArbZG
    is_night_worker: Optional[bool] = None  # §6 Abs. 2 ArbZG
    milog_working_time_account: Optional[Any] = None  # gesperrt, siehe vacation_days
    agreed_monthly_hours: Optional[Any] = None  # gesperrt, siehe vacation_days
    use_fixed_monthly_target: Optional[Any] = None  # gesperrt, siehe vacation_days
    receives_company_closures: Optional[bool] = None  # #189: Betriebsferien-Teilnahme
    first_work_day: Optional[PlausibleDate] = None   # Erster Arbeitstag
    last_work_day: Optional[PlausibleDate] = None    # Letzter Arbeitstag
    department: Optional[str] = Field(None, max_length=100)  # #162: Abteilung/Bereich
    child_sick_days_per_year: Optional[int] = Field(None, ge=0, le=70)  # #376
    # E27: nur deklariert, damit die Sperre in update_user greift (400) —
    # Blöcke haben genau EINEN Schreibweg, den Verlauf mit Wirkungsdatum.
    work_blocks: Optional[Any] = None
    # Spec 11.4 (E26): gesetzt vom before-Validator, nie serialisiert.
    legacy_window_fields_sent: bool = Field(False, exclude=True)

    @model_validator(mode='before')
    @classmethod
    def reject_legacy_window_fields(cls, data):
        return strip_legacy_window_fields(data)

    # Audit 2026-12 (R3-E2-02): Felder, die in ``users`` NOT NULL sind, dürfen
    # nicht explizit ``null`` sein — sonst schreibt ``update_user`` per setattr
    # NULL (IntegrityError → 500). Weglassen = beibehalten (Muster
    # ``TimeEntryUpdate.reject_explicit_null``). ``is_active`` verwirft der
    # Router, die historisierten Felder lehnt er mit 400 ab — beide nicht hier.
    @field_validator(
        'username', 'role', 'first_name', 'last_name', 'calendar_color',
        'is_hidden', 'exempt_from_arbzg', 'is_night_worker',
        'receives_company_closures',
    )
    @classmethod
    def reject_explicit_null(cls, v, info):
        if v is None:
            raise ValueError(
                f"{info.field_name} darf nicht leer sein – zum Beibehalten weglassen"
            )
        return v

    @model_validator(mode='after')
    def check_work_day_order(self):
        return validate_employment_order(self)  # #219: shared

    # Teil A: kein ``check_fixed_monthly_target_requirements`` mehr — die fünf
    # Vertragsfelder sind im PUT gesperrt (400 in ``update_user``); die Regel
    # prüft ``admin_users._contract_rule_error`` auf dem Snapshot der
    # Verlaufszeile. Ein Validator hier machte aus der Sperre eine 422.


# F006: Vertragsfelder, die die Leseschemas aus dem HEUTE gültigen Snapshot
# (``schedule_today``) statt aus dem Spiegel der User-Zeile nehmen.
TODAY_CONTRACT_FIELDS = (
    "vacation_days", "track_hours", "milog_working_time_account",
    "agreed_monthly_hours", "use_fixed_monthly_target",
)


def _contract_fields_from_today(model):
    """Kopiert die fünf Vertragsfelder aus ``schedule_today`` über die Werte der
    User-Zeile — die spiegelt eine zukunftsdatierte Verlaufszeile erst beim
    nächsten Schreiben (kein Scheduler). ``agreed_monthly_hours: None`` heißt
    „abgeleitet" und wird mit übernommen; ohne ``schedule_today`` bleibt alles."""
    st = model.schedule_today
    if st is None:
        return model
    for field in TODAY_CONTRACT_FIELDS:
        value = getattr(st, field)
        if value is not None or field == "agreed_monthly_hours":
            setattr(model, field, value)
    return model


class ScheduleTodayResponse(BaseModel):
    """Gesamtreview 1.20 (Fund 25): der heute gültige Vertragsstand für die
    Anzeige (``calculation_service.attach_work_blocks_today``) — die User-Zeile
    zieht eine zukunftsdatierte Änderung erst beim nächsten Schreibvorgang nach."""
    weekly_hours: float
    use_daily_schedule: bool
    hours_monday: Optional[float] = None
    hours_tuesday: Optional[float] = None
    hours_wednesday: Optional[float] = None
    hours_thursday: Optional[float] = None
    hours_friday: Optional[float] = None
    work_days_per_week: int
    vacation_days: Optional[float] = None
    track_hours: Optional[bool] = None
    milog_working_time_account: Optional[bool] = None
    agreed_monthly_hours: Optional[float] = None
    use_fixed_monthly_target: Optional[bool] = None
    # #613: ``calculation_service.rotation_display_json`` — dann sind ``hours_*``
    # die Zykluswoche des Tages und ``weekly_hours`` das Mittel über den Zyklus.
    rotation: Optional[Any] = None


class UserResponse(UserBase):
    # Release-Review 1.26.1 (M1): Leseschema ohne ``le=60`` — eine Blockwoche
    # mit genau 60:00 h speichert die Σ der 6-stelligen Tageswerte (60,000001);
    # die Eingabegrenze darf Login/Listen nie in einen HTTP 500 verwandeln (E29).
    weekly_hours: float = Field(..., ge=0)
    id: UUID
    role: UserRole
    is_active: bool
    is_hidden: bool = False
    exempt_from_arbzg: bool = False  # §18 ArbZG
    is_night_worker: bool = False  # §6 Abs. 2 ArbZG
    totp_enabled: bool = False  # F-019: 2FA status
    profile_picture: Optional[str] = None
    deactivated_at: Optional[datetime] = None  # Grace-Period-Start
    onboarding_completed_at: Optional[datetime] = None  # NULL = Onboarding noch nicht gesehen
    # Migration 082: zuletzt gesehener Verwaltungs-Hinweis (app.core.notices); nur /me
    # und Benutzerdetail der Verwaltung, nie in UserListResponse/Kollegen-Feeds.
    last_seen_notice: Optional[str] = None
    created_at: datetime
    suggested_vacation_days: int
    vacation_carryover_deadline: Optional[date] = None
    # Spec E29/11.5: Leseschema LOCKER (kein Validator) — Altwerte wie 07:37 oder
    # 23:59 dürfen Login und Listen nie in einen HTTP 500 verwandeln.
    work_blocks: Optional[Any] = None
    # Spec 11.1: datumsaufgelöst für heute (calculation_service.attach_work_blocks_today);
    # ohne Aufruf None.
    work_blocks_today: Optional[Any] = None
    # Fund 25: derselbe Snapshot für Wochenstunden/Modus/Tageswerte/Arbeitstage.
    schedule_today: Optional[ScheduleTodayResponse] = None

    @model_validator(mode='after')
    def contract_fields_from_today(self):
        return _contract_fields_from_today(self)  # F006

    @field_serializer('id')
    def serialize_uuid(self, value: UUID) -> str:
        return str(value)

    model_config = ConfigDict(from_attributes=True)


class UserListResponse(BaseModel):
    """Lightweight user response for list endpoints – excludes profile_picture blob."""
    id: UUID
    role: UserRole
    username: str
    first_name: str
    last_name: str
    email: Optional[str] = None
    weekly_hours: float
    vacation_days: float  # #408: Dezimal
    work_days_per_week: int
    track_hours: bool
    is_active: bool
    is_hidden: bool = False
    calendar_color: str = '#93C5FD'
    use_daily_schedule: bool = False
    hours_monday: Optional[float] = None
    hours_tuesday: Optional[float] = None
    hours_wednesday: Optional[float] = None
    hours_thursday: Optional[float] = None
    hours_friday: Optional[float] = None
    exempt_from_arbzg: bool = False
    is_night_worker: bool = False
    milog_working_time_account: bool = False  # #377 §2 Abs.2 MiLoG
    agreed_monthly_hours: Optional[float] = None  # #377 Baustein 2a (wie #376: hier PFLICHT, sonst Edit-Reset)
    use_fixed_monthly_target: bool = False  # #377 Baustein 2b (wie #376/#377: hier PFLICHT, sonst Edit-Reset)
    receives_company_closures: bool = True  # #189: Betriebsferien-Teilnahme
    first_work_day: Optional[date] = None
    last_work_day: Optional[date] = None
    department: Optional[str] = None  # #162: Abteilung/Bereich
    child_sick_days_per_year: Optional[int] = None  # #376 (latenter Bug: fehlte hier → Edit-Reset)
    # Spec E29/11.5: locker, siehe UserResponse.
    work_blocks: Optional[Any] = None
    work_blocks_today: Optional[Any] = None
    schedule_today: Optional[ScheduleTodayResponse] = None  # Fund 25, siehe UserResponse
    totp_enabled: bool = False
    deactivated_at: Optional[datetime] = None
    created_at: datetime
    suggested_vacation_days: int
    vacation_carryover_deadline: Optional[date] = None

    @model_validator(mode='after')
    def contract_fields_from_today(self):
        return _contract_fields_from_today(self)  # F006

    @field_serializer('id')
    def serialize_uuid(self, value: UUID) -> str:
        return str(value)

    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    # Sicherheits-Review 2026-10: Obergrenze = Spaltenbreite users.username;
    # sonst landen beliebig lange Eingaben im Protokoll und im Sperr-Speicher.
    username: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=1)
    totp_code: Optional[str] = Field(None, pattern=r'^\d{6}$')  # F-019: optional TOTP code

    @field_validator("username", mode="before")
    @classmethod
    def _strip_username(cls, v):
        # Kundenfall 2026-11-15 (Log-Audit 12, NET-4): Fehlversuche mit einem
        # Leerzeichen am Ende des Namens (Autovervollstaendigung, Kopieren).
        # Nur die Eingabe wird getrimmt — gespeicherte Namen bleiben, wie sie sind.
        return v.strip() if isinstance(v, str) else v


class LoginResponse(BaseModel):
    """F-010: refresh_token removed – delivered as HttpOnly cookie instead.
    profile_picture is excluded here (up to ~690 KB); fetch it lazily via GET /api/auth/me."""
    access_token: str
    token_type: str = "bearer"
    user: UserListResponse


class RefreshResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class PasswordConfirmation(BaseModel):
    """Audit 2026-11-07 (S1-02/S1-09): Passwort-Rueckfrage der handelnden
    Person (Sicherungs-Download, 2FA einer anderen Person zuruecksetzen)."""
    password: str = Field(..., min_length=1, max_length=200)


class AdminStepUp(BaseModel):
    """EXT-01 (Review-Nachzug): optionale Passwort-Rueckfrage der HANDELNDEN
    Verwaltung fuer Wege, die nur in einem Fall einen Verwaltungszugang
    verschaffen (Reaktivieren eines Admin-Kontos). Ob sie noetig ist,
    entscheidet der Endpunkt; das Feld landet nie in Antwort oder Protokoll."""
    current_password: Optional[str] = Field(None, max_length=200, repr=False)


class AdminSetPassword(BaseModel):
    password: str = Field(..., min_length=10)
    # EXT-01: Passwort-Rueckfrage der HANDELNDEN Verwaltung (S1-06), getrennt
    # vom neuen Passwort des Ziels (``password``).
    current_password: str = Field(..., min_length=1, max_length=200, repr=False)

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return _validate_password_complexity(v)


class UserCreateResponse(BaseModel):
    user: UserResponse
    # R2-D-01: Mindesturlaub unterschritten (laufendes/nächstes Jahr) — nur Verwaltung.
    vacation_minimum_warnings: List[StatutoryVacationWarning] = []
    # R5-B2-02: vergangene Betriebsferien offener Jahre nachgebucht / abgeschlossene Jahre.
    warning: Optional[str] = None


class AdminUserUpdateResponse(UserResponse):
    """``PUT /api/admin/users/{id}``: ``UserResponse`` + Mindesturlaub-Warnung (R2-D-01).
    Eigenes Schema, damit ``/me`` und andere Leseflächen das Feld nie tragen."""
    vacation_minimum_warnings: List[StatutoryVacationWarning] = []
    # R3-B2-01: Betriebsferien nach verschobenem Ein-/Austritt neu aufgeteilt.
    warning: Optional[str] = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=10)

    @field_validator("new_password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return _validate_password_complexity(v)


class UpdateCalendarColorRequest(BaseModel):
    calendar_color: str = Field(..., pattern=r'^#[0-9A-Fa-f]{6}$')


class NoticeSeenRequest(BaseModel):
    """Migration 082: einmaligen Hinweis als gesehen markieren (nur Positivliste)."""
    key: str = Field(..., min_length=1, max_length=NOTICE_KEY_MAX_LENGTH)

    @field_validator('key')
    @classmethod
    def known_key(cls, v: str) -> str:
        if v not in KNOWN_NOTICE_KEYS:
            raise ValueError('Unbekannter Hinweis.')
        return v


# F-019: TOTP 2FA schemas

class TotpSetupRequest(BaseModel):
    """Security-Audit 2026-07-25 (F1): das Setup verlangt das aktuelle Passwort.

    Symmetrisch zu ``TotpDisableRequest`` — wer 2FA aktivieren/neu einrichten
    kann, aendert den zweiten Faktor genauso folgenreich wie beim Abschalten.
    Ohne diesen Nachweis konnte jeder mit einem gueltigen Access-Token das
    Secret ueberschreiben und den Kontoinhaber aussperren.
    """
    password: str = Field(..., min_length=1)


class TotpSetupResponse(BaseModel):
    otpauth_uri: str
    secret: str


class TotpVerifyRequest(BaseModel):
    code: str = Field(..., pattern=r'^\d{6}$')


class TotpDisableRequest(BaseModel):
    """Sicherheits-Review 2026-10: Abschalten verlangt Passwort UND einen
    gueltigen Code — ein offenes Profil plus das (ggf. mitgelesene) Passwort
    reicht nicht mehr, um den zweiten Faktor zu entfernen."""
    password: str = Field(..., min_length=1)
    code: str = Field(..., pattern=r'^\d{6}$')
