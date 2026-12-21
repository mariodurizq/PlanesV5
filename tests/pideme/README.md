# Batería de Pídeme

`300.txt` son las peticiones con las que se afinó el buscador; `80.txt`, otras distintas para comprobar que no se ajustó solo a las primeras; `500.txt`, otras 500 nuevas (21 dic 2026).
Formato: `pregunta || clave=valor; …` (w = tipos, pl = zona, m = L lista / P plan / E eventos, must = lo que deben decir los sitios).

    python3 -m http.server 8099 --bind 127.0.0.1 &
    node tests/pideme/run.js salida.json '' tests/pideme/300.txt
    python3 tests/pideme/check.py salida.json -v

`run.js` usa Playwright y Chrome; ajusta sus rutas a tu equipo. Los fallos que quedan son sobre todo sitios que no están en los datos del mapa.
