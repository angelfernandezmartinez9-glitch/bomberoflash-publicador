"""Lee las estadísticas de todos los reels de @bombero_flash (solo lectura).

Para cada reel: visualizaciones, alcance, me gusta, comentarios, guardados,
compartidos, interacciones totales y tiempo medio visto. Escribe un JSON.
No publica ni cambia nada en Instagram ni en cola.json.
"""
import json
import os
import sys
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "publicador"))
import publicar  # noqa: E402

METRICAS = ["views", "reach", "likes", "comments", "saved", "shares",
            "total_interactions", "ig_reels_avg_watch_time", "ig_reels_video_view_total_time"]


def main(salida):
    usuario = os.environ["IG_USER_ID"].strip()
    medios, ruta, params = [], f"{usuario}/media", {
        "fields": "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count",
        "limit": 50}
    while len(medios) < 400:
        r = publicar.llamar("GET", ruta, **params)
        medios += r.get("data", [])
        despues = r.get("paging", {}).get("cursors", {}).get("after")
        if not despues or not r.get("paging", {}).get("next"):
            break
        params["after"] = despues
    filas = []
    for m in medios:
        fila = {k: m.get(k) for k in ("id", "permalink", "timestamp", "media_type", "media_product_type",
                                      "like_count", "comments_count")}
        fila["caption"] = (m.get("caption") or "")[:200]
        metricas = METRICAS if m.get("media_product_type") == "REELS" else \
            ["views", "reach", "likes", "comments", "saved", "shares", "total_interactions"]
        for intento in (metricas, [x for x in metricas if not x.startswith("ig_reels")]):
            try:
                r = publicar.llamar("GET", f"{m['id']}/insights", metric=",".join(intento))
                for d in r.get("data", []):
                    v = d.get("values") or [{}]
                    fila[d["name"]] = v[0].get("value", d.get("total_value", {}).get("value"))
                break
            except Exception as e:  # noqa: BLE001
                fila["error"] = str(e)[:200]
        filas.append(fila)
    with open(salida, "w", encoding="utf-8") as f:
        json.dump(filas, f, ensure_ascii=False, indent=1)
    print(f"{len(filas)} publicaciones leídas")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "estadisticas.json")
