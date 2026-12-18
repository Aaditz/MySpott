# MySpott: Project Status

**Last updated:** end of Phase 5 (see `git log` for the date)

## Current phase
Phase 6: Images (not started)

## Completed
- Phase 0: SRS review, architecture and roadmap agreed
- Phase 1: Foundation (Flask app factory, configuration, health endpoint, tests, docs, Git/GitHub)
- Phase 2: Database foundation (local PostgreSQL, SQLAlchemy, Flask-Migrate, User model, migrations)
- Phase 3: Authentication (sign up, log in/out, email confirmation, password reset, roles, access checks,
  admin tools, rate limiting)
- Phase 4: Web UI foundation (design system, page frame, account pages, component kit, template rule tests)
- Phase 5: Listings (the property core)
  - `properties` table with 21 database rules; a published listing must be complete, and the database enforces it
  - Four home types (1RK, 1BHK, 2BHK, 3BHK); the 1RK kitchen questions; bills, floors, area, maintenance
  - Rupee amounts with Indian digit grouping, many spellings accepted when typing
  - Listing service: draft, edit, publish, pause, resume, mark rented, renew, remove
  - 60-day expiry with one-click renew; at most 10 published listings per owner (settings)
  - Owner onboarding: "List a home", phone number (+91 default), My account, password to change the number
  - Owner pages: My listings dashboard, listing form, status buttons, confirmation dialogs
  - Owners must confirm their email before publishing; other owners' listings look like "not found"
  - 368 automated tests passing

## Next
- Phase 6: photos (storage, upload checks, quality checks, compression, categories per room)

## Known limits (tracked in TODO.md)
- Published listings are visible only to their owner until search arrives (Phase 8)
- Expired listings are not hidden automatically yet (Phase 8 search and Phase 12 cleanup)
- The agreement tick box for showing the phone number is checked but not stored
- No photos, facilities, house rules or map pin yet (Phases 6, 7, 9)
- The Inter font loads from Google Fonts; rate-limit counters live in memory (Phase 12)