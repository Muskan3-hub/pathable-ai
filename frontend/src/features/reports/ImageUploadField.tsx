import { useEffect, useId, useRef, useState, type ChangeEvent } from 'react';
import { ALLOWED_IMAGE_TYPES, MAX_IMAGE_BYTES, MAX_IMAGES } from './labels';

type ImageUploadFieldProps = {
  files: File[];
  onChange: (files: File[]) => void;
  disabled?: boolean;
};

export function validateImageFiles(
  existing: File[],
  incoming: File[],
): { accepted: File[]; error: string | null } {
  const accepted: File[] = [];
  let error: string | null = null;
  for (const file of incoming) {
    if (!ALLOWED_IMAGE_TYPES.includes(file.type)) {
      error = `"${file.name}" is not a JPEG, PNG or WebP image.`;
      continue;
    }
    if (file.size > MAX_IMAGE_BYTES) {
      error = `"${file.name}" is larger than 5 MB.`;
      continue;
    }
    if (existing.length + accepted.length >= MAX_IMAGES) {
      error = `You can add up to ${MAX_IMAGES} images.`;
      continue;
    }
    accepted.push(file);
  }
  return { accepted, error };
}

export function ImageUploadField({ files, onChange, disabled }: ImageUploadFieldProps) {
  const inputId = useId();
  const hintId = `${inputId}-hint`;
  const [error, setError] = useState<string | null>(null);
  const previewsRef = useRef(new Map<File, string>());

  useEffect(() => {
    const previews = previewsRef.current;
    return () => {
      for (const url of previews.values()) {
        URL.revokeObjectURL(url);
      }
      previews.clear();
    };
  }, []);

  function previewFor(file: File): string {
    const existing = previewsRef.current.get(file);
    if (existing) {
      return existing;
    }
    const url = URL.createObjectURL(file);
    previewsRef.current.set(file, url);
    return url;
  }

  function handleSelect(event: ChangeEvent<HTMLInputElement>) {
    const incoming = Array.from(event.target.files ?? []);
    const { accepted, error: validationError } = validateImageFiles(files, incoming);
    setError(validationError);
    if (accepted.length > 0) {
      onChange([...files, ...accepted]);
    }
    // Clear the picker so the same file can be selected again after removal.
    event.target.value = '';
  }

  function removeFile(file: File) {
    const url = previewsRef.current.get(file);
    if (url) {
      URL.revokeObjectURL(url);
      previewsRef.current.delete(file);
    }
    setError(null);
    onChange(files.filter((item) => item !== file));
  }

  return (
    <fieldset>
      <legend className="block text-sm font-medium text-slate-700">Photographs</legend>
      <p id={hintId} className="mt-1 text-xs text-slate-500">
        JPEG, PNG or WebP. Up to {MAX_IMAGES} images, 5 MB each.
      </p>
      <input
        id={inputId}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        multiple
        aria-label="Photographs"
        disabled={disabled}
        onChange={handleSelect}
        aria-describedby={hintId}
        className="mt-2 block w-full cursor-pointer rounded-lg border border-slate-300 bg-white text-sm text-slate-700 file:mr-3 file:border-0 file:border-r file:border-slate-200 file:bg-slate-50 file:px-3 file:py-2 file:text-sm file:font-medium file:text-slate-700 hover:file:bg-slate-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 disabled:cursor-not-allowed disabled:opacity-60"
      />
      {error && (
        <p role="alert" className="mt-2 text-xs font-medium text-red-600">
          {error}
        </p>
      )}
      {files.length > 0 && (
        <ul className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3">
          {files.map((file) => (
            <li
              key={`${file.name}-${file.size}-${file.lastModified}`}
              className="relative overflow-hidden rounded-lg border border-slate-200 bg-slate-50"
            >
              <img
                src={previewFor(file)}
                alt={`Preview of ${file.name}`}
                className="h-28 w-full object-cover"
              />
              <button
                type="button"
                onClick={() => removeFile(file)}
                disabled={disabled}
                aria-label={`Remove ${file.name}`}
                className="absolute right-1.5 top-1.5 rounded-full bg-slate-900/75 p-1 text-white transition-colors hover:bg-slate-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-400 disabled:cursor-not-allowed disabled:opacity-60"
              >
                <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true">
                  <path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" />
                </svg>
              </button>
            </li>
          ))}
        </ul>
      )}
    </fieldset>
  );
}
