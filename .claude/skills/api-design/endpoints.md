# Full Endpoint Reference

## Tools
```
GET /api/v1/tools
GET /api/v1/tools/{id}
```

## Billing
```
GET  /api/v1/billing/credits
POST /api/v1/billing/purchase
GET  /api/v1/billing/history
POST /api/v1/billing/stripe-webhook
```

## Settings
```
GET    /api/v1/settings/profile
PUT    /api/v1/settings/profile
POST   /api/v1/settings/api-keys
DELETE /api/v1/settings/api-keys/{id}
GET    /api/v1/settings/usage
```

## Health
```
GET /api/health
GET /api/health/detailed    → DB + Redis + Worker status
```
