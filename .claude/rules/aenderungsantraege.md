---
paths:
  - "backend/app/routers/**"
  - "backend/app/services/**"
  - "backend/app/models/**"
  - "backend/app/schemas/**"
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
