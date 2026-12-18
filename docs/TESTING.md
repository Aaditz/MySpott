# MySpott: Testing

## How to run all automated tests
From the project folder, with the virtual environment active:

    python -m pytest

Tests run against the separate PostgreSQL database `myspott_test`. They erase and recreate its tables
for every test, so never point TEST_DATABASE_URL at a development or production database.
The app refuses to run tests if the database name does not end with `_test`.
The full run takes a little over two minutes, because the rate-limit tests make many real attempts.

If a run seems stuck: stop it (Ctrl + C), then close leftover connections to the test database:

    SELECT pg_terminate_backend(pid) FROM pg_stat_activity
    WHERE datname = 'myspott_test' AND pid <> pg_backend_pid();

## Results log
| Phase | Test | Result |
|-------|------|--------|
| 1 | Manual: home page and /api/v1/health | Passed |
| 2 | Automated: config, health, User model; migrations up, down, up | Passed |
| 3 | Automated: account service, pages, access control, admin tools, rate limits, account journey; manual walkthrough | Passed |
| 4 | Automated: design tokens, page frame, account pages, component kit, template rules; manual visual check | Passed |
| 5 | Automated: formatting, listing rules and validation, Property model and its database rules, listing service, phone numbers, owner service, account pages, owner pages, owner journey (368 tests in total) | Passed |
| 5 | Manual: owner walkthrough in the browser (become an owner, add a listing, kitchen questions, publish, pause, rent, remove) | Pending: change to "Passed" once done |

## What the automated tests cover (Phase 5)
- Listing options and the database rules agree with each other
- What owners type: rupee amounts, phone numbers, dates, floors, kitchen answers; missing details before publishing
- The `properties` table: wrong values refused, edge values accepted, drafts may be incomplete,
  non-drafts must be complete, kitchen rules, deleting an owner deletes their listings
- The listing service: every action, ownership, the 10-listing limit, phone and email requirements, expiry
- Owner onboarding and the phone number (password required, wrong passwords stopped)
- Owner pages: dashboard, form with errors linked to fields, buttons per status, confirmation dialogs,
  other owners' listings look like "not found", security tokens, labels, no inline styles
- One test walking through the whole owner journey

## Not covered yet
- Real email delivery over SMTP; behaviour behind a hosting proxy; a shared rate-limit store
- The look itself: checked by eye, using the style guide page