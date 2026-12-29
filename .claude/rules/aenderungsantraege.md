---
paths:
  - "backend/app/routers/{absence_reasons,absences,admin,admin_carryovers,admin_change_requests,admin_helpers,admin_settings,admin_time_entries,admin_users,admin_vacation_start,admin_vacations,auth,change_requests,company_closures,dashboard,holidays,import_xls,journal,me,reduced_days,reports,superadmin,team_schedule,time_entries,vacation_requests}.py"
  - "backend/app/services/{absence_retarget_audit,admin_change_audit,arbzg_utils,audit_chain_service,break_validation_service,calculation_service,closure_split_service,credit_override_service,date_filters,entry_guard_service,export_service,holiday_gap_service,holiday_service,journal_service,lifecycle_service,milog_service,mixed_day_service,ods_export_service,overtime_payout_service,presence_service,reclamp_audit,rest_time_service,scheduler_service,settings_service,shift_planning_generator,special_days_service,timezone_service,wh_change_service,work_blocks_service,work_schedule_service,work_window_service,xls_import_service}.py"
  - "backend/app/models/{absence,audit_stamps,change_request,company_closure,overtime_payout,public_holiday,reduced_day,time_entry,time_entry_audit_log,user,vacation_request,vacation_supplement,working_hours_change,year_carryover}.py"
  - "backend/app/schemas/{absence,absence_reason,change_request,holiday,journal,overtime_payout,reduced_day,reports,team_schedule,time_entry,time_entry_audit_log,user,vacation_request,vacation_start,vacation_supplement,validators,work_schedule,working_hours_change,year_carryover}.py"
  - "backend/alembic/**"
  - "backend/tests/**"
  - "frontend/src/pages/**"
  - "frontend/src/components/**"
  - "frontend/src/hooks/**"
  - "frontend/src/utils/**"
  - "docs/{BERECHNUNGEN,GLOSSAR}.md"
---

# Änderungsanträge (CR) als paralleler Buchungspfad

- **`admin_change_requests.review_change_request` muss ALLE `create_absence`-Guards spiegeln:** Löschung kollidierender `TimeEntry` am Zieltag, Urlaubsbudget-Check (net-new-consumption), free-Sondertage, Beschäftigungsfenster, `half_day`-Tagessoll, #314-Resplit-Trigger. Zeiteintrags-Zweig prüft das Fenster bei der Genehmigung neu (`_assert_within_employment_window`, CREATE immer, UPDATE bei Datumswechsel wie #502; `test_gesamtreview_cr_employment_window.py`). **Beide Zweige (CREATE und UPDATE) teilen `_assert_absence_date_bookable(db, tenant_id, target_date)`** — der UPDATE-Zweig wird regelmäßig vergessen. Wochenenden bleiben dort bewusst offen; Guard nur bei gesetztem `cr.proposed_date`. Neue `create_absence`-Regel → auch hier. (→ docs/CLAUDE-HISTORIE.md#cr)
- **Sammelgenehmigung (`pages/admin/ChangeRequests.tsx::runBulkReview`):** mandantenweite Hinweise („Jahresabschluss … bereits erfolgt“) einmal ohne Namen, personenbezogene Warnungen je Antrag mit Namen. Test `ChangeRequests.test.tsx`.
