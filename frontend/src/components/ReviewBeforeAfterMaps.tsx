import { useEffect, useMemo } from "react";
import L from "leaflet";
import { GeoJSON, MapContainer, TileLayer, useMap } from "react-leaflet";
import type { GeoJsonObject } from "geojson";

const ESRI_WORLD_IMAGERY =
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";

const ESRI_ATTRIBUTION =
  "Tiles © Esri — Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community";

/** [west, south, east, north] in WGS84 */
export type ReviewBbox = [number, number, number, number];

export interface ReviewBeforeAfterMapsProps {
  logId: string;
  bbox: ReviewBbox | null;
  beforeGeometry: Record<string, unknown> | null;
  afterGeometry: Record<string, unknown> | null;
}

function FitBounds({ bounds }: { bounds: L.LatLngBoundsExpression }) {
  const map = useMap();
  useEffect(() => {
    const id = window.requestAnimationFrame(() => {
      map.invalidateSize();
      map.fitBounds(bounds, { padding: [12, 12], maxZoom: 20, animate: false });
    });
    return () => window.cancelAnimationFrame(id);
  }, [map, bounds]);
  return null;
}

function FootprintMap({
  mapKey,
  bounds,
  geometry,
  outline,
  fill,
}: {
  mapKey: string;
  bounds: L.LatLngBoundsExpression;
  geometry: Record<string, unknown> | null;
  outline: string;
  fill: string;
}) {
  return (
    <MapContainer
      key={mapKey}
      bounds={bounds}
      scrollWheelZoom={false}
      style={{ height: 280, width: "100%", zIndex: 0 }}
      zoomControl
    >
      <TileLayer attribution={ESRI_ATTRIBUTION} url={ESRI_WORLD_IMAGERY} maxZoom={19} />
      <FitBounds bounds={bounds} />
      {geometry ? (
        <GeoJSON
          data={geometry as GeoJsonObject}
          style={() => ({
            color: outline,
            weight: 2.5,
            fillColor: fill,
            fillOpacity: 0.32,
          })}
        />
      ) : null}
    </MapContainer>
  );
}

export function ReviewBeforeAfterMaps({ logId, bbox, beforeGeometry, afterGeometry }: ReviewBeforeAfterMapsProps) {
  const bounds = useMemo((): L.LatLngBoundsExpression | null => {
    if (!bbox || bbox.length !== 4) return null;
    const [west, south, east, north] = bbox;
    return [
      [south, west],
      [north, east],
    ];
  }, [bbox]);

  if (!bounds) {
    return (
      <p className="muted" style={{ marginTop: "0.75rem" }}>
        No footprint geometry is stored for this change, so a map preview cannot be built.
      </p>
    );
  }

  return (
    <div className="review-maps-section">
      <p className="detail-kv" style={{ margin: "0.15rem 0 0.5rem" }}>
        Footprints from the change record on the same satellite extent (Esri World Imagery).
      </p>
      <div className="review-maps-grid">
        <div>
          <div className="map-panel-title">
            Before · footprint
            {!beforeGeometry ? <span className="map-panel-hint"> — none (e.g. new construction)</span> : null}
          </div>
          <FootprintMap
            mapKey={`${logId}-before`}
            bounds={bounds}
            geometry={beforeGeometry}
            outline="#5eead4"
            fill="#14b8a6"
          />
        </div>
        <div>
          <div className="map-panel-title">
            After · footprint
            {!afterGeometry ? <span className="map-panel-hint"> — none (e.g. demolition)</span> : null}
          </div>
          <FootprintMap
            mapKey={`${logId}-after`}
            bounds={bounds}
            geometry={afterGeometry}
            outline="#fbbf24"
            fill="#f59e0b"
          />
        </div>
      </div>
    </div>
  );
}
