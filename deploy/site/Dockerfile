# openvigil.dev — site/ intr-un nginx neprivilegiat (port 8080), in spatele Traefik-ului de
# pe masina publica (TLS acolo). Contextul de build e radacina depozitului:
#   docker compose -f deploy/site/docker-compose.yml up -d --build
FROM nginxinc/nginx-unprivileged:1.27-alpine
COPY deploy/site/nginx.conf /etc/nginx/conf.d/default.conf
COPY site/ /usr/share/nginx/html/
# imaginile se schimba rar, dar Cloudflare le tine 7 zile: adresa lor poarta o amprenta a
# continutului (/img/x.webp?v=abcd1234), deci o captura noua e vazuta imediat, fara purge;
# la fel fonturile, filmul si stilul
USER root
RUN cd /usr/share/nginx/html \
 && v=$(find img fonts style.css -type f | sort | xargs cat | md5sum | cut -c1-8) \
 && sed -i -E "s#(/(img|fonts)/[A-Za-z0-9/_-]+\.(webp|jpg|mp4|woff2)|/style\.css)#\1?v=$v#g" index.html ro/index.html style.css
USER nginx
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s CMD wget -qO- http://127.0.0.1:8080/healthz >/dev/null || exit 1
