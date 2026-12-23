import { DetectionOverlay } from './DetectionOverlay';
import { formatConfidence, formatDateTime } from './labels';
import type { ReportImage } from './types';

type ReportImageCardProps = {
  image: ReportImage;
  index: number;
  imageUrl: string;
  isOwner: boolean;
  analyzing: boolean;
  onAnalyze: (imageId: string) => void;
};

export function ReportImageCard({
  image,
  index,
  imageUrl,
  isOwner,
  analyzing,
  onAnalyze,
}: ReportImageCardProps) {
  const analysis = image.analysis;
  const alt = `Report image ${index + 1}`;

  return (
    <li className="overflow-hidden rounded-xl border border-slate-200 bg-slate-50/60">
      {analysis ? (
        <DetectionOverlay
          src={imageUrl}
          alt={alt}
          detections={analysis.detections}
          imageWidth={analysis.image_width}
          imageHeight={analysis.image_height}
        />
      ) : (
        <a
          href={imageUrl}
          target="_blank"
          rel="noreferrer"
          className="block focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
        >
          <img
            src={imageUrl}
            alt={alt}
            loading="lazy"
            className="h-40 w-full object-cover"
          />
        </a>
      )}

      <div className="space-y-2 p-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-800">Image {index + 1}</h3>
          {isOwner && (
            <button
              type="button"
              onClick={() => onAnalyze(image.id)}
              disabled={analyzing}
              className="rounded-lg border border-sky-600 bg-white px-2.5 py-1.5 text-xs font-semibold text-sky-700 transition-colors hover:bg-sky-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {analyzing
                ? 'Analyzing…'
                : analysis
                  ? 'Run AI analysis again'
                  : 'Run AI analysis'}
            </button>
          )}
        </div>

        {!analysis && (
          <p className="text-xs text-slate-500">No AI analysis yet.</p>
        )}

        {analysis && (
          <>
            {analysis.detections.length === 0 ? (
              <p className="text-xs text-slate-600">
                No target objects were detected in this image.
              </p>
            ) : (
              <ul
                aria-label={`AI detections for image ${index + 1}`}
                className="space-y-1.5"
              >
                {analysis.detections.map((detection) => (
                  <li
                    key={detection.id}
                    className="flex flex-wrap items-baseline justify-between gap-x-2 text-xs"
                  >
                    <span className="font-medium text-slate-800">
                      {detection.raw_label} · {detection.obstruction_class_label}
                    </span>
                    <span className="font-mono text-slate-600">
                      {formatConfidence(detection.confidence)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <p className="text-[11px] leading-relaxed text-slate-500">
              Model {analysis.model_name} {analysis.model_version} (
              {analysis.model_license}), threshold{' '}
              {formatConfidence(analysis.confidence_threshold)},{' '}
              {analysis.inference_ms} ms, {formatDateTime(analysis.created_at)}.
            </p>
          </>
        )}
      </div>
    </li>
  );
}
