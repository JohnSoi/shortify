# Каталог для TLS-сертификатов продакшен-прокси.
#
# Положите сюда `fullchain.pem` и `privkey.pem` (файлы игнорируются git).
# Для локальной проверки можно сгенерировать самоподписанный сертификат:
#
#   openssl req -x509 -nodes -newkey rsa:2048 -days 365 \
#     -keyout nginx/certs/privkey.pem \
#     -out nginx/certs/fullchain.pem \
#     -subj "/CN=localhost"
