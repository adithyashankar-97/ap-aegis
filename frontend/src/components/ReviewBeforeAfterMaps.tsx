import { useEffect, useMemo } from "react";
import L from "leaflet";
import { GeoJSON, MapContainer, TileLayer, useMap } from "react-leaflet";
import type { GeoJsonObject } from "geojson";

import { humanizeSnake } from "../format";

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
  /** Change record context for operator-facing copy (not map mechanics). */
  changeType: string;
  changeDetectionStatus: string;
  confidenceScore: number | null;
  imageSource: string | null;
  modelVersion: string | null;
  detectionRunId: string | null;
}

/** Tight fit around one GeoJSON geometry (property-scale framing). */
function paddedBoundsFromGeoJson(
  geometry: Record<string, unknown> | null,
  padRatio: number,
): L.LatLngBounds | null {
  if (!geometry || typeof geometry !== "object") return null;
  try {
    const layer = L.geoJSON(geometry as unknown as GeoJsonObject);
    const b = layer.getBounds();
    if (!b.isValid()) return null;
    return b.pad(padRatio);
  } catch {
    return null;
  }
}

function hasGeometry(g: Record<string, unknown> | null): boolean {
  return Boolean(g && typeof g === "object" && Object.keys(g).length > 0);
}

function footprintChangeStory(changeType: string, beforeGeom: boolean, afterGeom: boolean): string {
  const t = changeType.toLowerCase();
  if (!beforeGeom && afterGeom) {
    return "A footprint appears only in the later snapshot — typical of new construction or first capture in the later period.";
  }
  if (beforeGeom && !afterGeom) {
    return "The earlier snapshot has a footprint, but none is stored for the later one — consistent with demolition or cleared geometry.";
  }
  if (!beforeGeom && !afterGeom) {
    return "Stored outlines are missing for this event; both panels still frame the change area from the record.";
  }
  if (t === "expansion") {
    return "The later outline covers more ground than the earlier one — the run classified this as an expansion between snapshots.";
  }
  if (t === "demolition") {
    return "The later outline is materially smaller than the earlier one — the run classified this as a reduction or removal.";
  }
  if (t === "new_construction") {
    return "New footprint geometry shows up in the later snapshot relative to the earlier baseline.";
  }
  if (t === "boundary_correction") {
    return "Footprints are similar in overall extent but edges differ — typical of boundary correction or cadastral tidy-up.";
  }
  return "The vector compare flagged a geometry difference between the two snapshots for this property.";
}

function FitBounds({ bounds }: { bounds: L.LatLngBoundsExpression }) {
  const map = useMap();
  useEffect(() => {
    const id = window.requestAnimationFrame(() => {
      map.invalidateSize();
      map.fitBounds(bounds, { padding: [14, 14], maxZoom: 20, animate: false });
    });
    return () => window.cancelAnimationFrame(id);
  }, [map, bounds]);
  return null;
}

function FootprintMap({
  mapKey,
  sharedBounds,
  geometry,
  outline,
  fill,
}: {
  mapKey: string;
  sharedBounds: L.LatLngBounds;
  geometry: Record<string, unknown> | null;
  outline: string;
  fill: string;
}) {
  const mapBounds = useMemo(() => {
    const fromGeom = paddedBoundsFromGeoJson(geometry, 0.22);
    if (fromGeom) return fromGeom;
    return sharedBounds;
  }, [geometry, sharedBounds]);

  return (
    <MapContainer
      key={mapKey}
      bounds={mapBounds}
      scrollWheelZoom={false}
      style={{ height: 280, width: "100%", zIndex: 0 }}
      zoomControl
    >
      <TileLayer attribution={ESRI_ATTRIBUTION} url={ESRI_WORLD_IMAGERY} maxZoom={19} />
      <FitBounds bounds={mapBounds} />
      {geometry ? (
        <GeoJSON
          data={geometry as unknown as GeoJsonObject}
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

export function ReviewBeforeAfterMaps({
  logId,
  bbox,
  beforeGeometry,
  afterGeometry,
  changeType,
  changeDetectionStatus,
  confidenceScore,
  imageSource,
  modelVersion,
  detectionRunId,
}: ReviewBeforeAfterMapsProps) {
  const sharedBounds = useMemo((): L.LatLngBounds | null => {
    if (!bbox || bbox.length !== 4) return null;
    const [west, south, east, north] = bbox;
    return L.latLngBounds(
      [south, west],
      [north, east],
    );
  }, [bbox]);

  const story = useMemo(
    () => footprintChangeStory(changeType, hasGeometry(beforeGeometry), hasGeometry(afterGeometry)),
    [changeType, beforeGeometry, afterGeometry],
  );

  const metaParts = useMemo(() => {
    const parts: string[] = [humanizeSnake(changeDetectionStatus)];
    if (confidenceScore != null && Number.isFinite(confidenceScore)) {
      parts.push(`${(confidenceScore * 100).toFixed(0)}% confidence`);
    }
    if (imageSource) parts.push(imageSource);
    if (modelVersion) parts.push(modelVersion);
    if (detectionRunId) parts.push(`run ${detectionRunId.slice(0, 8)}…`);
    return parts;
  }, [changeDetectionStatus, confidenceScore, imageSource, modelVersion, detectionRunId]);

  if (!sharedBounds) {
    return (
      <p className="muted" style={{ marginTop: "0.75rem" }}>
        No footprint geometry is stored for this change, so a map preview cannot be built.
      </p>
    );
  }

  return (
    <div className="review-maps-section">
      <p className="detail-kv" style={{ margin: "0.15rem 0 0.35rem" }}>
        {story}
      </p>
      <p className="muted" style={{ margin: "0 0 0.55rem", fontSize: "0.88rem" }}>
        {metaParts.join(" · ")}
      </p>
      <div className="review-maps-grid">
        <div>
          <div className="map-panel-title">
            Before · footprint
            {!beforeGeometry ? <span className="map-panel-hint"> — none (e.g. new construction)</span> : null}
          </div>
          <FootprintMap
            mapKey={`${logId}-before`}
            sharedBounds={sharedBounds}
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
            sharedBounds={sharedBounds}
            geometry={afterGeometry}
            outline="#fbbf24"
            fill="#f59e0b"
          />
        </div>
      </div>
    </div>
  );
}
