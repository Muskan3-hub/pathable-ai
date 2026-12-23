import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach } from 'vitest';

afterEach(() => {
  cleanup();
});

// jsdom does not implement object URLs, and the Vitest shim rejects jsdom
// Blobs. The preview tests only need a stable string URL.
let objectUrlCounter = 0;
URL.createObjectURL = () => `blob:test-${++objectUrlCounter}`;
URL.revokeObjectURL = () => undefined;
