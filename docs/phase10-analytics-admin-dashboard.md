# Phase 10: Analytics, Admin Dashboard & System Monitoring

## Admin architecture
- Roles: `user`, `moderator`, `admin`.
- Moderators can read analytics and moderation data.
- Only admins can manage users, roles, and account status.
- All authorization is enforced in backend dependencies.

## Permissions
- `require_moderator`: moderator or admin.
- `require_admin`: admin only.
- Mutating admin endpoints require CSRF validation.

## Analytics modules
- Overview: users, reports, categories, severity, AI analyses, community, routes, notifications.
- Reports: daily counts and high-severity locations.
- Users: role counts and top reporters.
- AI: image and analysis counts, detections by class and raw label.
- Accessibility: report category counts and on-demand assessment note.
- Routing: success/failure counts, profile and optimization distributions.
- Community: verification and vote counts.

## API endpoints
- `GET /api/v1/admin/analytics/overview`
- `GET /api/v1/admin/analytics/reports`
- `GET /api/v1/admin/analytics/users`
- `GET /api/v1/admin/analytics/ai`
- `GET /api/v1/admin/analytics/accessibility`
- `GET /api/v1/admin/analytics/routing`
- `GET /api/v1/admin/analytics/community`
- `GET /api/v1/admin/users`
- `GET /api/v1/admin/users/{user_id}`
- `PATCH /api/v1/admin/users/{user_id}/role`
- `PATCH /api/v1/admin/users/{user_id}/status`

## Database changes
- Added `admin_audit_log` table and migration `de00056acac8`.
- No other schema changes.

## Security controls
- No default admin accounts or hardcoded credentials.
- Passwords, hashes, tokens, and secrets are not exposed.
- Role and status changes are audit logged.

## Known limitations
- Accessibility assessments are computed on demand and are not persisted.
- AI analytics distinguish generic COCO detections from trained obstruction detection.
- No push-based real-time updates.