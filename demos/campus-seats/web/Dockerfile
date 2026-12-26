FROM nginxinc/nginx-unprivileged:stable-alpine
COPY default.conf /etc/nginx/conf.d/default.conf
COPY index.html app.js style.css /usr/share/nginx/html/
USER 101
EXPOSE 8080
