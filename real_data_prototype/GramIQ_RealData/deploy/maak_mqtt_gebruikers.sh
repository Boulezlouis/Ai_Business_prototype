#!/bin/sh
# Maakt de MQTT-gebruikers voor Mosquitto: "backend" + één login per weegschaal.
#   sh deploy/maak_mqtt_gebruikers.sh 01 02 03 04
# Schrijft deploy/mosquitto/wachtwoorden (gehasht) en deploy/mosquitto/acl, en toont de
# wachtwoorden EENMALIG: zet ze in de firmware van elke weegschaal en in deploy/.env
# (MQTT_WACHTWOORD_BACKEND). Elke weegschaal mag enkel op haar eigen topic schrijven.
set -eu
cd "$(dirname "$0")"
[ $# -gt 0 ] || { echo "Gebruik: sh $0 01 02 03 04   (de nummers van de weegschalen)"; exit 1; }
IMG=eclipse-mosquitto:2.0.20
ww() { python3 -c "import secrets; print(secrets.token_urlsafe(18))"; }
: > mosquitto/wachtwoorden
{
  echo "# Gegenereerd door maak_mqtt_gebruikers.sh op $(date +%F). Niet met de hand wijzigen."
  echo "user backend"
  echo "topic read gramiq/weegschaal/+"
} > mosquitto/acl
B=$(ww)
docker run --rm -v "$PWD/mosquitto:/m" $IMG mosquitto_passwd -b /m/wachtwoorden backend "$B"
echo "backend           $B   -> MQTT_WACHTWOORD_BACKEND in deploy/.env"
for nr in "$@"; do
  case "$nr" in *[!0-9]*|"") echo "Ongeldig nummer: $nr"; exit 1;; esac
  W=$(ww)
  docker run --rm -v "$PWD/mosquitto:/m" $IMG mosquitto_passwd -b /m/wachtwoorden "weegschaal-$nr" "$W"
  printf '\nuser weegschaal-%s\ntopic write gramiq/weegschaal/%s\n' "$nr" "$nr" >> mosquitto/acl
  echo "weegschaal-$nr     $W   -> firmware van weegschaal $nr"
done
chmod 600 mosquitto/wachtwoorden
echo "Klaar. Bewaar de wachtwoorden in de wachtwoordkluis van de winkel; ze worden nergens anders bewaard."
