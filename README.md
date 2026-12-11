# Sju på bordet

Ett fristående, svenskt kortspel för 3–18 spelare för mobilen, inspirerat av
Flip 7. Egen formgivning och egna kort. Ingen officiell koppling till The Op.
Spelmekaniken jämförs med [regelbladet](https://cdn.svc.asmodee.net/production-asmodeeca/uploads/2025/12/FLIP_7-RULES.pdf)
och [utgivarens förtydliganden](https://theop.games/pages/flip-7-faqs).

## Kör lokalt

```sh
ROOM_PIN=lokal ROOM_ORIGIN=http://127.0.0.1:8788 python3 server.py
python3 -m unittest -v
```

Öppna http://127.0.0.1:8788/ i minst tre separata webbläsarprofiler eller på tre
enheter när servern nås via en TLS-proxy. Vid nätavbrott synkar sidan om från
servern. Ladda om i samma webbläsare för att behålla din plats.

`ROOM_PIN` lagras endast på servern. `ROOM_STATE` pekar på en skrivbar
tillståndsfil; `PORT` väljer loopbackport. TLS-proxyn ska begränsa
anropsfrekvens och anslutningar. `ROOM_ORIGIN` anger tillåtna webbursprung
separerade med blanksteg. Webbfilerna i `web/` kan även publiceras statiskt;
appen hämtar då alltid samma spelbord från synkservern.
