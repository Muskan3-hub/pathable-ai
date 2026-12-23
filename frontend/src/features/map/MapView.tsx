import 'leaflet/dist/leaflet.css';
import type { Map as LeafletMap, Marker as LeafletMarker } from 'leaflet';
import { useEffect, useRef } from 'react';
import {
  Circle,
  MapContainer,
  Marker,
  TileLayer,
  useMap,
} from 'react-leaflet';
import {
  INDIA_BOUNDS,
  MAP_DEFAULT_CENTER,
  MAP_DEFAULT_ZOOM,
  MAP_MAX_ZOOM,
  MAP_MIN_ZOOM,
  MAP_TILE_ATTRIBUTION,
  MAP_TILE_MAX_ZOOM,
  MAP_TILE_URL,
} from './config';
import {
  selectedPointIcon,
  userLocationIcon,
} from './markers';
import { ObstructionMarker } from './ObstructionMarker';
import type { MapBounds, MapObstruction } from './types';

export type GeoPosition = {
  latitude: number;
  longitude: number;
  accuracy: number | null;
};

export type MapCommand =
  | { type: 'reset'; nonce: number }
  | { type: 'setView'; center: [number, number]; zoom: number; nonce: number }
  | {
      type: 'fitBounds';
      bounds: [[number, number], [number, number]];
      nonce: number;
    };

type MapViewProps = {
  reports: MapObstruction[];
  selectedPoint: { latitude: number; longitude: number } | null;
  userLocation: GeoPosition | null;
  activeReportId: string | null;
  command: MapCommand | null;
  onMapClick: (latitude: number, longitude: number) => void;
  onBoundsChange: (bounds: MapBounds) => void;
  onSelectReport: (reportId: string) => void;
  onCloseReport: (reportId: string) => void;
};

function clamp(value: number, low: number, high: number): number {
  return Math.max(low, Math.min(high, value));
}

function readBounds(map: LeafletMap): MapBounds {
  const bounds = map.getBounds();
  const minLat = clamp(bounds.getSouth(), -90, 90);
  const maxLat = clamp(bounds.getNorth(), -90, 90);
  let minLon = clamp(bounds.getWest(), -180, 180);
  let maxLon = clamp(bounds.getEast(), -180, 180);
  if (minLon >= maxLon) {
    minLon = -180;
    maxLon = 180;
  }
  if (minLat >= maxLat) {
    return { ...INDIA_BOUNDS };
  }
  return { min_lon: minLon, min_lat: minLat, max_lon: maxLon, max_lat: maxLat };
}

function normalizeClick(
  latitude: number,
  longitude: number,
): [number, number] {
  const lat = clamp(latitude, -90, 90);
  const lng = ((((longitude + 180) % 360) + 360) % 360) - 180;
  return [lat, lng];
}

function MapController({
  command,
  onBoundsChange,
  onMapClick,
}: {
  command: MapCommand | null;
  onBoundsChange: (bounds: MapBounds) => void;
  onMapClick: (latitude: number, longitude: number) => void;
}) {
  const map = useMap();
  const boundsCallback = useRef(onBoundsChange);
  boundsCallback.current = onBoundsChange;
  const clickCallback = useRef(onMapClick);
  clickCallback.current = onMapClick;

  useEffect(() => {
    const emit = () => {
      boundsCallback.current(readBounds(map));
    };
    emit();
    map.on('moveend', emit);
    return () => {
      map.off('moveend', emit);
    };
  }, [map]);

  useEffect(() => {
    const handleClick = (event: { latlng: { lat: number; lng: number } }) => {
      const [lat, lng] = normalizeClick(event.latlng.lat, event.latlng.lng);
      clickCallback.current(lat, lng);
    };
    map.on('click', handleClick);
    return () => {
      map.off('click', handleClick);
    };
  }, [map]);

  useEffect(() => {
    if (!command) {
      return;
    }
    if (command.type === 'reset') {
      map.setView(MAP_DEFAULT_CENTER, MAP_DEFAULT_ZOOM);
    } else if (command.type === 'setView') {
      map.flyTo(command.center, command.zoom);
    } else {
      map.flyToBounds(command.bounds, { padding: [24, 24], maxZoom: 15 });
    }
  }, [command, map]);

  return null;
}

export function MapView({
  reports,
  selectedPoint,
  userLocation,
  activeReportId,
  command,
  onMapClick,
  onBoundsChange,
  onSelectReport,
  onCloseReport,
}: MapViewProps) {
  return (
    <MapContainer
      center={MAP_DEFAULT_CENTER}
      zoom={MAP_DEFAULT_ZOOM}
      minZoom={MAP_MIN_ZOOM}
      maxZoom={MAP_MAX_ZOOM}
      scrollWheelZoom
      className="h-full w-full"
    >
      <TileLayer
        url={MAP_TILE_URL}
        attribution={MAP_TILE_ATTRIBUTION}
        maxZoom={MAP_TILE_MAX_ZOOM}
      />
      <MapController
        command={command}
        onBoundsChange={onBoundsChange}
        onMapClick={onMapClick}
      />

      {userLocation && (
        <>
          {userLocation.accuracy !== null && userLocation.accuracy > 0 && (
            <Circle
              center={[userLocation.latitude, userLocation.longitude]}
              radius={userLocation.accuracy}
              pathOptions={{
                color: '#0284c7',
                weight: 1,
                fillColor: '#0284c7',
                fillOpacity: 0.08,
              }}
            />
          )}
          <Marker
            position={[userLocation.latitude, userLocation.longitude]}
            icon={userLocationIcon()}
            interactive={false}
            keyboard={false}
          />
        </>
      )}

      {reports.map((report) => (
        <ObstructionMarker
          key={report.id}
          report={report}
          active={activeReportId === report.id}
          onSelect={onSelectReport}
          onClose={onCloseReport}
        />
      ))}

      {selectedPoint && (
        <Marker
          position={[selectedPoint.latitude, selectedPoint.longitude]}
          icon={selectedPointIcon()}
          draggable
          title="Selected report location"
          eventHandlers={{
            dragend: (event) => {
              const point = (event.target as LeafletMarker).getLatLng();
              const [lat, lng] = normalizeClick(point.lat, point.lng);
              onMapClick(lat, lng);
            },
          }}
        />
      )}
    </MapContainer>
  );
}
