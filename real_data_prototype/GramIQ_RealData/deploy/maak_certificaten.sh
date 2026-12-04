#!/bin/sh
# Eigen CA + servercertificaat voor de MQTT-broker (TLS op poort 8883).
#   sh deploy/maak_certificaten.sh gramiq.winkel.lan [192.168.1.10]
# ca.crt gaat naar elke weegschaal (firmware) en naar de backend; ca.key bewaar je OFFLINE.
# Het certificaat is 2 jaar geldig: zet de vervaldatum in de onderhoudskalender (RACI).
set -eu
export MSYS_NO_PATHCONV=1   # Git Bash op Windows: "/CN=..." niet als pad omzetten
cd "$(dirname "$0")"
HOST=${1:?Gebruik: sh $0 <hostnaam> [ip]}
IP=${2:-}
mkdir -p certs && cd certs
SAN="DNS:mosquitto,DNS:localhost,DNS:$HOST"
[ -n "$IP" ] && SAN="$SAN,IP:$IP"
[ -f ca.key ] || openssl req -x509 -newkey rsa:3072 -nodes -days 3650 -subj "/CN=GramIQ winkel-CA" \
  -keyout ca.key -out ca.crt
openssl req -newkey rsa:2048 -nodes -subj "/CN=$HOST" -keyout broker.key -out broker.csr
printf "subjectAltName=%s\nextendedKeyUsage=serverAuth\n" "$SAN" > ext.cnf
openssl x509 -req -in broker.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 730 -extfile ext.cnf -out broker.crt
rm -f broker.csr ext.cnf
chmod 600 ca.key broker.key
chmod 644 broker.key   # Mosquitto draait als eigen gebruiker in de container en moet de sleutel kunnen lezen
echo "Certificaten in deploy/certs (geldig tot $(openssl x509 -enddate -noout -in broker.crt | cut -d= -f2))"
