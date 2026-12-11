import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useRef } from "react";
import type { Site } from "../types";

// Free cloudless Sentinel-2 mosaic for context. Recent, high-resolution scenes come from SkyFi.
const S2_TILES = "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2020_3857/default/g/{z}/{y}/{x}.jpg";
const S2_ATTRIBUTION =
  '<a href="https://s2maps.eu" target="_blank" rel="noreferrer">Sentinel-2 cloudless by EOX</a> (Contains modified Copernicus Sentinel data 2020)';

export function SiteMap({ site }: { site: Site }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!ref.current) return;
    const map = new maplibregl.Map({
      container: ref.current,
      center: [site.lon, site.lat],
      zoom: 13,
      maxZoom: 15,
      attributionControl: { compact: true },
      style: {
        version: 8,
        sources: {
          s2: { type: "raster", tiles: [S2_TILES], tileSize: 256, attribution: S2_ATTRIBUTION, maxzoom: 15 },
        },
        layers: [{ id: "s2", type: "raster", source: "s2" }],
      },
    });
    new maplibregl.Marker({ color: "#D8B25C" }).setLngLat([site.lon, site.lat]).addTo(map);
    return () => map.remove();
  }, [site.lat, site.lon]);

  return <div ref={ref} className="map" role="img" aria-label={`Satellite map of ${site.name}`} />;
}
