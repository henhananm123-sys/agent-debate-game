#!/bin/sh
# Runs inside the nginx container before nginx starts, and decides where the certificate comes from.
set -eu
store=/var/lib/nginx-certificates      # a volume: certificates survive a new container
rm -f /etc/nginx/conf.d/acme.conf

if [ "$DOMAIN" = localhost ]; then
  if [ ! -s "$store/localhost.crt" ]; then
    echo "making a self-signed certificate for localhost"
    command -v openssl >/dev/null || apk add --no-cache --quiet openssl
    openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 3650 \
      -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
      -keyout "$store/localhost.key" -out "$store/localhost.crt" 2>/dev/null
  fi
  cat > /etc/nginx/certificate.conf <<CONF
ssl_certificate $store/localhost.crt;
ssl_certificate_key $store/localhost.key;
CONF
else
  mkdir -p "$store/acme"
  chown nginx "$store/acme"
  cat > /etc/nginx/conf.d/acme.conf <<CONF
resolver 127.0.0.11;
acme_issuer letsencrypt {
    uri ${ACME_SERVER:-https://acme-v02.api.letsencrypt.org/directory};
    ${ACME_CA:+ssl_trusted_certificate $ACME_CA;}
    state_path $store/acme;
    accept_terms_of_service;
}
CONF
  cat > /etc/nginx/certificate.conf <<'CONF'
acme_certificate letsencrypt;
ssl_certificate $acme_certificate;
ssl_certificate_key $acme_certificate_key;
ssl_certificate_cache max=2;
CONF
fi
