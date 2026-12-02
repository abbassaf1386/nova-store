# Security policy

Please report vulnerabilities privately (GitHub → *Security* → *Report a vulnerability*, or e-mail the maintainer) and do not open a public issue.
Include steps to reproduce and the affected version. You will get an answer within a few days.

Settings are secure by default (`DJANGO_DEBUG` off, HTTPS/HSTS behind a trusted proxy, throttled logins, CSRF everywhere,
validated image uploads, payment amounts never taken from the browser). See the *Production* section of the README.
Never commit a real `.env` file, database dumps or certificates.
