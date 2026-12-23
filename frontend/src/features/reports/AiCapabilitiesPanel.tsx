import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Alert } from '../../components/Alert';
import { fetchAiCapabilities } from './api';
import { formatConfidence } from './labels';
import type { AiClassInfo } from './types';

function CapabilityGroup({
  title,
  items,
}: {
  title: string;
  items: AiClassInfo[];
}) {
  if (items.length === 0) {
    return null;
  }
  return (
    <div>
      <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
        {title}
      </h3>
      <ul className="mt-1.5 space-y-1.5">
        {items.map((item) => (
          <li key={item.key}>
            <span className="font-medium text-slate-800">{item.label}</span>
            {item.model_labels.length > 0 && (
              <span className="text-slate-500">
                {' '}
                (model labels: {item.model_labels.join(', ')})
              </span>
            )}
            <span className="block text-slate-500">{item.note}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function AiCapabilitiesPanel() {
  const [expanded, setExpanded] = useState(false);
  const query = useQuery({
    queryKey: ['ai', 'capabilities'],
    queryFn: fetchAiCapabilities,
    staleTime: 5 * 60_000,
    enabled: expanded,
  });

  return (
    <details
      className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3"
      onToggle={(event) => {
        if (event.currentTarget.open) {
          setExpanded(true);
        }
      }}
    >
      <summary
        onClick={() => setExpanded(true)}
        className="cursor-pointer text-sm font-medium text-slate-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
      >
        What can the AI model detect?
      </summary>
      <div className="mt-3 space-y-3 text-xs leading-relaxed text-slate-600">
        {query.isPending && (
          <p role="status">Loading AI capabilities…</p>
        )}
        {query.isError && <p>Could not load AI capabilities.</p>}
        {query.data && (
          <>
            <p>
              Model {query.data.model.name} ({query.data.model.version}), license{' '}
              {query.data.model.license}, confidence threshold{' '}
              {formatConfidence(query.data.model.confidence_threshold)}.
            </p>
            {!query.data.available && (
              <Alert>
                AI detection is not available:{' '}
                {query.data.unavailable_reason ?? 'the model is not ready.'}
              </Alert>
            )}
            <CapabilityGroup
              title="Supported with the current model"
              items={query.data.classes.filter((item) => item.status === 'supported')}
            />
            <CapabilityGroup
              title="Needs a trained model (no predictions are made)"
              items={query.data.classes.filter(
                (item) => item.status === 'requires_training',
              )}
            />
            <CapabilityGroup
              title="Not supported"
              items={query.data.classes.filter(
                (item) => item.status === 'not_supported',
              )}
            />
          </>
        )}
      </div>
    </details>
  );
}
