import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { DetectionOverlay } from './DetectionOverlay';
import type { Detection } from './types';

const detections: Detection[] = [
  {
    id: 'det-1',
    raw_label: 'bus',
    obstruction_class: 'vehicles_blocking_footpaths',
    obstruction_class_label: 'Vehicles Blocking Footpaths',
    confidence: 0.94,
    bbox: { x: 0.1, y: 0.2, width: 0.5, height: 0.4 },
  },
  {
    id: 'det-2',
    raw_label: 'bench',
    obstruction_class: 'other_detectable_obstacles',
    obstruction_class_label: 'Other Detectable Obstacles',
    confidence: 0.567,
    bbox: { x: 0.6, y: 0.7, width: 0.3, height: 0.25 },
  },
];

describe('DetectionOverlay', () => {
  it('draws one box per detection at normalized positions', () => {
    render(
      <DetectionOverlay
        src="http://127.0.0.1:8000/api/v1/reports/rep-1/images/img-1"
        alt="Report image 1"
        detections={detections}
        imageWidth={810}
        imageHeight={1080}
      />,
    );

    const image = screen.getByAltText('Report image 1');
    expect(image).toHaveAttribute(
      'src',
      'http://127.0.0.1:8000/api/v1/reports/rep-1/images/img-1',
    );

    const boxes = screen.getAllByTestId('detection-box');
    expect(boxes).toHaveLength(2);
    expect(boxes[0]).toHaveStyle({
      left: '10%',
      top: '20%',
      width: '50%',
      height: '40%',
    });
    expect(boxes[1]).toHaveStyle({
      left: '60%',
      top: '70%',
      width: '30%',
      height: '25%',
    });
    expect(boxes[0]).toHaveAttribute(
      'data-obstruction-class',
      'vehicles_blocking_footpaths',
    );
    expect(boxes[0]).toHaveClass('border-amber-400');
    expect(boxes[1]).toHaveClass('border-sky-400');
    expect(screen.getByText('bus 94%')).toBeInTheDocument();
    expect(screen.getByText('bench 57%')).toBeInTheDocument();
  });

  it('shows only the image when there are no detections', () => {
    render(
      <DetectionOverlay
        src="http://127.0.0.1:8000/api/v1/reports/rep-1/images/img-1"
        alt="Report image 1"
        detections={[]}
        imageWidth={640}
        imageHeight={480}
      />,
    );

    expect(screen.getByAltText('Report image 1')).toBeInTheDocument();
    expect(screen.queryAllByTestId('detection-box')).toHaveLength(0);
  });
});
