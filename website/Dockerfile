# Serves the documentation that `zensical build` wrote to site/.
FROM docker.io/nginxinc/nginx-unprivileged:1.31-alpine
LABEL org.opencontainers.image.source=https://github.com/cmnemoi/pytest-doubles
# The base image often lags behind Alpine's security fixes.
USER root
RUN apk upgrade --no-cache
USER 101
COPY website/nginx.conf /etc/nginx/conf.d/default.conf
COPY site /usr/share/nginx/html
