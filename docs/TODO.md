# MySpott: To Do

- [x] Phase 0: SRS review and plan
- [x] Phase 1: Foundation
- [x] Phase 2: Database foundation
- [x] Phase 3: Authentication
- [x] Phase 4: Web UI foundation
- [x] Phase 5: Property core (table, rules, service, owner onboarding, owner pages)
- [ ] Phase 6: Images (upload, validation, quality checks, compression, thumbnails, storage)
- [ ] Phase 7: Facilities and house rules
- [ ] Phase 8: Discovery (list, filters, sorting, pagination, detail page, hide expired listings)
- [ ] Phase 9: Maps and location (pin picker, map view, "distance to a place you choose", nearby places)
- [ ] Phase 10: Contact reveal ("Get Contact Number" and "Contact on WhatsApp" with a pre-filled message)
- [ ] Phase 11: AI checks and moderation (quality, duplicates, risk flags, reports, admin)
- [ ] Phase 12: Hardening and web release (see list below)
- [ ] Phase 13: Android app (Expo)
- [ ] Phase 14: iOS app
- [ ] Phase 15: End-to-end testing and release

## Hooks already prepared for later phases
- `publish_problems()` in `listing_service.py`: Phase 6 adds "enough photos", Phase 9 adds "map pin"
- `properties.latitude` and `longitude` exist and are empty until the map pin is chosen
- `Property.bedroom_count` tells Phase 6 how many bedroom photos to ask for
- `listing_options.py` is the one place for choices and limits (adding a home type also needs a migration)

## Carried over to Phase 12 (hardening and deployment)
- Configure the hosting proxy so visitor addresses are read correctly (otherwise rate limits see one address)
- Move rate-limit counters to a shared store (Redis)
- Send emails in the background so the reset form answers equally fast for every address
- Choose and test a real email service over SMTP
- Pin exact versions of every package in requirements.txt
- Self-host the Inter font and add a content security policy
- Cache-busting for the stylesheet and script, security headers, backups, monitoring
- Automatic clean-up of long-expired listings

## Open decisions
- Phase 6: where photos are stored, how many photos are required and allowed, which categories
- Whether to store when an owner agreed to show their phone number (one extra column)
- Hosting provider; default map area for first-time visitors (Phase 9)