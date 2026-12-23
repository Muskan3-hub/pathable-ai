# Phase 9 - Real-Time Obstruction Intelligence & Notification System

## Overview
Phase 9 adds event-driven obstruction intelligence, route impact analysis, persistent
notifications, notification preferences, background processing, and a notification center.

## Event processing architecture
Report creation, update, and verification trigger `process_report_event`. The service:
- determines effective report status
- notifies the reporter for status transitions
- identifies affected saved routes
- creates route-impact notifications
- broadcasts high-severity reports to users with high-severity alerts enabled

Duplicate events are prevented with a unique `event_key`.

## Geographic impact analysis
PostGIS is used through `ST_DWithin` on geography casts. The service finds saved
routes whose origin or destination is within the report influence radius. A
geographic summary helper counts nearby reports by severity and verification status.

## Route impact logic
- Verified reports produce confirmed-impact notifications.
- Pending reports produce possible-impact notifications.
- Expired or rejected reports produce accessibility-changed notifications.
- Route notifications respect route-change preferences.

## Notification architecture
Tables:
- `notifications`: persistent notifications with read/unread state.
- `notification_preferences`: per-user alert settings and radius.

Endpoints:
- `GET /api/v1/notifications`
- `GET /api/v1/notifications/unread-count`
- `PATCH /api/v1/notifications/{notification_id}/read`
- `PATCH /api/v1/notifications/read-all`
- `DELETE /api/v1/notifications/{notification_id}`
- `GET /api/v1/notifications/preferences`
- `PATCH /api/v1/notifications/preferences`

## Background processing
The existing expiry loop acquires a PostgreSQL advisory lock before running. This
prevents duplicate jobs across API workers. The loop expires overdue reports and
creates expiry notifications.

## Frontend implementation
The app layout includes a notification bell with unread count, a dropdown list,
read/unread actions, deletion, related report/route links, and preferences.
Polling runs every 30 seconds while the tab is visible.

## Known limitations
- Polling is used; this is not push-based real-time delivery.
- User location is not stored, so nearby alerts use saved route locations.
- Geographic clustering helpers are available but not exposed as public APIs.