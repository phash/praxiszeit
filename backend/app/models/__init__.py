from app.models.tenant import Tenant, TenantInvoice
from app.models.user import User, UserRole
from app.models.time_entry import TimeEntry
from app.models.absence import (
    Absence,
    AbsenceType,
    AbsenceReason,
    AbsenceReasonBehavior,
    BEHAVIOR_TO_ABSENCE_TYPE,
    MASKED_ABSENCE_TYPES,
)
from app.models.public_holiday import PublicHoliday
from app.models.working_hours_change import WorkingHoursChange
from app.models.change_request import ChangeRequest, ChangeRequestType, ChangeRequestStatus
from app.models.time_entry_audit_log import TimeEntryAuditLog
from app.models.company_closure import CompanyClosure
from app.models.error_log import ErrorLog
from app.models.security_event import SecurityEvent
from app.models.reduced_day import ReducedDay
from app.models.vacation_request import VacationRequest, VacationRequestStatus
from app.models.system_setting import SystemSetting
from app.models.year_carryover import YearCarryover
from app.models.vacation_supplement import VacationSupplement
from app.models.overtime_payout import OvertimePayout
from app.models.signup_token import SignupToken, SignupAuditLog
from app.models.stripe_event import StripeEvent
from app.models.shift_planning import (
    Location,
    Workstation,
    ShiftPlan,
    ShiftSlot,
    ShiftAssignment,
    WorkstationQualification,
)
from app.models.impersonation_session import ImpersonationSession

__all__ = [
    "Tenant",
    "TenantInvoice",
    "User",
    "UserRole",
    "TimeEntry",
    "Absence",
    "AbsenceType",
    "AbsenceReason",
    "AbsenceReasonBehavior",
    "BEHAVIOR_TO_ABSENCE_TYPE",
    "MASKED_ABSENCE_TYPES",
    "PublicHoliday",
    "WorkingHoursChange",
    "ChangeRequest",
    "ChangeRequestType",
    "ChangeRequestStatus",
    "TimeEntryAuditLog",
    "CompanyClosure",
    "ErrorLog",
    "SecurityEvent",
    "ReducedDay",
    "VacationRequest",
    "VacationRequestStatus",
    "SystemSetting",
    "YearCarryover",
    "VacationSupplement",
    "OvertimePayout",
    "SignupToken",
    "SignupAuditLog",
    "StripeEvent",
    "Location",
    "Workstation",
    "ShiftPlan",
    "ShiftSlot",
    "ShiftAssignment",
    "WorkstationQualification",
    "ImpersonationSession",
]

# #537: Listener, die die Rohstempel in jede Protokollzeile eines Zeiteintrags
# schreiben (Import nur wegen der Registrierung).
from app.models import audit_stamps as _audit_stamps  # noqa: E402,F401
