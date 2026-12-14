import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

export function LocationPickMap({
  lat,
  lng,
  onPick,
}: {
  lat: string;
  lng: string;
  onPick: (lat: string, lng: string) => void;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markerRef = useRef<L.Marker | null>(null);
  const fromClickRef = useRef(false);
  const onPickRef = useRef(onPick);
  onPickRef.current = onPick;
  const initialCoords = useRef({ lat, lng });

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const la = parseFloat(initialCoords.current.lat);
    const lo = parseFloat(initialCoords.current.lng);
    const hasInitial = Number.isFinite(la) && Number.isFinite(lo);
    const map = L.map(containerRef.current).setView(hasInitial ? [la, lo] : [20.5, 78.5], hasInitial ? 11 : 5);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "© OpenStreetMap contributors",
    }).addTo(map);
    const icon = L.divIcon({
      className: "",
      html: '<div style="width:22px;height:22px;border-radius:9999px;background:#0284C7;border:3px solid #fff;box-shadow:0 2px 8px rgba(2,6,23,.45)"></div>',
      iconSize: [22, 22],
      iconAnchor: [11, 11],
    });
    const marker = L.marker(hasInitial ? [la, lo] : [20.5, 78.5], { icon }).addTo(map);
    map.on("click", (e: L.LeafletMouseEvent) => {
      fromClickRef.current = true;
      marker.setLatLng(e.latlng);
      onPickRef.current(e.latlng.lat.toFixed(5), e.latlng.lng.toFixed(5));
    });
    mapRef.current = map;
    markerRef.current = marker;
    return () => {
      map.remove();
      mapRef.current = null;
      markerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const la = parseFloat(lat);
    const lo = parseFloat(lng);
    if (!mapRef.current || !markerRef.current || !Number.isFinite(la) || !Number.isFinite(lo)) return;
    markerRef.current.setLatLng([la, lo]);
    if (!fromClickRef.current) {
      mapRef.current.setView([la, lo], Math.max(mapRef.current.getZoom(), 10));
    }
    fromClickRef.current = false;
  }, [lat, lng]);

  return (
    <div
      ref={containerRef}
      className="h-64 w-full rounded-xl overflow-hidden border border-slate-200 dark:border-white/[0.08] z-0"
      aria-label="Mini map — click to pick the sampling location"
    />
  );
}
