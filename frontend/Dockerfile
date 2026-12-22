# The frontend: nginx with the web page. It sends every /api/ call on to the backend.
# Pinned by version AND digest, like the backend image (see ../Dockerfile).
FROM nginx:1.31.11-alpine@sha256:25a0ee122bb000ec1286aa01f6dd34c8e01fb1a2c730e723398c513093cdc2c8
RUN apk add --no-cache openssl      # certificate.sh needs it for localhost
COPY index.html /usr/share/nginx/html/
COPY static /usr/share/nginx/html/static
COPY nginx/routes.conf /etc/nginx/routes.conf
COPY nginx/site.conf.template /etc/nginx/templates/default.conf.template
COPY --chmod=755 nginx/certificate.sh /docker-entrypoint.d/30-certificate.sh
# FILTER: fill in only the variable DOMAIN in the template, nginx has variables of its own
ENV DOMAIN=localhost NGINX_ENVSUBST_FILTER=^DOMAIN$
EXPOSE 8000 80 443
HEALTHCHECK --interval=10s --timeout=4s --start-period=10s --retries=3 \
  CMD ["curl", "-fsS", "-o", "/dev/null", "http://127.0.0.1:8000/"]
# the module gets and renews certificates by itself (ACME)
CMD ["nginx", "-g", "load_module modules/ngx_http_acme_module.so; daemon off;"]
