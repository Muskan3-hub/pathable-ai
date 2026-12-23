import { detectionBoxClasses, formatConfidence } from './labels';
import type { Detection } from './types';

type DetectionOverlayProps = {
  src: string;
  alt: string;
  detections: Detection[];
  imageWidth: number;
  imageHeight: number;
};

export function DetectionOverlay({
  src,
  alt,
  detections,
  imageWidth,
  imageHeight,
}: DetectionOverlayProps) {
  return (
    <a
      href={src}
      target="_blank"
      rel="noreferrer"
      className="block bg-slate-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
    >
      <div
        className="relative w-full overflow-hidden"
        style={{ aspectRatio: `${imageWidth} / ${imageHeight}` }}
      >
        <img src={src} alt={alt} loading="lazy" className="block h-full w-full object-contain" />
        {detections.map((detection) => (
          <div
            key={detection.id}
            data-testid="detection-box"
            data-obstruction-class={detection.obstruction_class}
            aria-hidden="true"
            className={`pointer-events-none absolute border-2 ${detectionBoxClasses(detection.obstruction_class)}`}
            style={{
              left: `${detection.bbox.x * 100}%`,
              top: `${detection.bbox.y * 100}%`,
              width: `${detection.bbox.width * 100}%`,
              height: `${detection.bbox.height * 100}%`,
            }}
          >
            <span className="absolute left-0 top-0 max-w-full truncate rounded-br bg-slate-900/85 px-1 py-0.5 text-[10px] font-semibold leading-tight text-white">
              {detection.raw_label} {formatConfidence(detection.confidence)}
            </span>
          </div>
        ))}
      </div>
    </a>
  );
}
