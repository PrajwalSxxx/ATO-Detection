# Deploying AI-ATO Sentinel

Use the production Compose file on a single Linux host with Docker Compose, persistent storage, a public DNS hostname pointing to the host, and inbound TCP ports 80 and 443. The default docker-compose.yml starts the development stack. Start production with a fresh database. Existing PostgreSQL installations need a reviewed schema migration and a backup before upgrading.

## Configure the host

Create a private, git-ignored .env.production beside the Compose file. Set DOMAIN to the hostname without a scheme. Generate separate random URL-safe values for SECRET_KEY and POSTGRES_PASSWORD (at least 32 bytes each). Set IP_INTELLIGENCE_API_KEY to a licensed IP-API Pro key. Select SMS_PROVIDER=twilio and configure TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and either TWILIO_FROM_NUMBER or TWILIO_MESSAGING_SERVICE_SID. Alternatively select SMS_PROVIDER=fast2sms and configure FAST2SMS_API_KEY. Limit read access to this file to the deployment operator. The edge subnet 172.29.83.0/24 must be available.

## Start and verify

From the repository root, run these commands on the deployment host.

```sh
docker compose --env-file .env.production -f compose.production.yml config --quiet
docker compose --env-file .env.production -f compose.production.yml up -d --build --wait
docker compose --env-file .env.production -f compose.production.yml ps
```

Visit the HTTPS hostname and register the intended administrator. Complete SMS verification and confirm the account UUID and phone number belong to the intended operator. Run the following once on the host, substituting that UUID, then sign in again.

```sh
docker compose --env-file .env.production -f compose.production.yml exec backend python bootstrap_admin.py ACCOUNT_UUID
```

Before admitting employee traffic, verify a genuine handset receives its OTP, the admin sees the correct employee and exit country, an account block revokes an open session, and a second login replaces an older session. Check that HTTPS renewals work and that the simulator is unavailable.

## Operating scope

This configuration uses one API process. The live event broadcaster and request limiter are process-local. Multiple replicas require shared event delivery and rate-limit storage. Monitor application health, SMS failures, disk usage and PostgreSQL availability. Back up the database and certificate volume and test restoration on an isolated host. Keep the previous application image and a verified pre-upgrade database backup for rollback. Define retention periods for phone numbers, IP addresses and authentication history before onboarding real employees.
