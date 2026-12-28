# Security Policy

## Supported versions

Only the latest state of the `master` branch and the latest release receive security fixes.

## Reporting a vulnerability

Please do not open a public issue, pull request or discussion for a security problem.

Report it privately on GitHub: open the **Security** tab of this repository and choose **Report a vulnerability**.

Include, as far as you can:

- the affected endpoint, file or feature, and the commit or version you tested
- the steps or a minimal proof of concept that reproduces the problem
- what an attacker could achieve with it
- the relevant settings, with secrets and personal data removed

The report stays private while a fix is being prepared. Please give us a reasonable amount of time to release it before you publish details. If you would like to be credited, say so in the report.

## Testing rules

Test only on an installation you run yourself. Do not test on servers operated by others, and do not access, change or delete other people's data.

## Notes for operators

- Set your own value for every secret in `.env`, and never commit that file.
- Put the server behind a reverse proxy with HTTPS, and list only the proxies themselves in `TRUSTED_PROXIES`. Behind Cloudflare, add its [IP ranges](https://www.cloudflare.com/ips/) too; otherwise users who arrive through the same Cloudflare address share one rate limit.
- Keep PostgreSQL, Redis, MinIO's console, Loki and Grafana off the public internet.
