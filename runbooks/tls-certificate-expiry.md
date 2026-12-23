# TLS certificate expiring or expired

Symptoms: browsers show `NET::ERR_CERT_DATE_INVALID`, API clients fail with
`certificate has expired`, or a monitor warns that a certificate expires soon.

## Check the certificate

`echo | openssl s_client -connect example.com:443 -servername example.com 2>/dev/null | openssl x509 -noout -dates -issuer`

## Renew

1. AWS Certificate Manager renews DNS-validated certificates on its own. If renewal
   failed, check that the validation CNAME record still exists in DNS.
2. For a certificate you upload yourself, request a new one, import it, then update
   the listener or CloudFront distribution to use it.
3. Check every place the certificate is used: load balancers, CDN, and any service
   that pins it.

## Prevent it

Alert 30 days and 7 days before expiry, and prefer certificates that renew automatically.
