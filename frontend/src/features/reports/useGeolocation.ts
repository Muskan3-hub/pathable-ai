import { useCallback, useRef, useState } from 'react';

export type GeoStatus = 'idle' | 'locating' | 'success' | 'error';

export type GeolocationMessages = {
  denied: string;
  unavailable: string;
  timeout: string;
  unsupported: string;
  generic: string;
};

const DEFAULT_MESSAGES: GeolocationMessages = {
  denied: 'Location permission was denied. Enter the coordinates manually.',
  unavailable: 'Your location is not available now. Enter the coordinates manually.',
  timeout: 'The location request timed out. Try again or enter the coordinates manually.',
  unsupported: 'Location is not available in this browser. Enter the coordinates manually.',
  generic: 'Could not get your location. Enter the coordinates manually.',
};

export function useGeolocation(
  onLocation: (latitude: number, longitude: number, accuracy: number | null) => void,
  messages?: Partial<GeolocationMessages>,
) {
  const [status, setStatus] = useState<GeoStatus>('idle');
  const [error, setError] = useState<string | null>(null);
  const [accuracy, setAccuracy] = useState<number | null>(null);
  const callbackRef = useRef(onLocation);
  callbackRef.current = onLocation;
  const messagesRef = useRef(messages);
  messagesRef.current = messages;

  const locate = useCallback(() => {
    const text = { ...DEFAULT_MESSAGES, ...messagesRef.current };
    setError(null);
    setAccuracy(null);
    if (typeof navigator === 'undefined' || !navigator.geolocation) {
      setStatus('error');
      setError(text.unsupported);
      return;
    }
    setStatus('locating');
    navigator.geolocation.getCurrentPosition(
      (position) => {
        const { latitude, longitude, accuracy: readingAccuracy } = position.coords;
        setStatus('success');
        setAccuracy(readingAccuracy ?? null);
        callbackRef.current(latitude, longitude, readingAccuracy ?? null);
      },
      (geoError) => {
        setStatus('error');
        setError(
          geoError.code === 1
            ? text.denied
            : geoError.code === 2
              ? text.unavailable
              : geoError.code === 3
                ? text.timeout
                : text.generic,
        );
      },
      { enableHighAccuracy: true, timeout: 10_000, maximumAge: 60_000 },
    );
  }, []);

  return { status, error, accuracy, locate };
}
