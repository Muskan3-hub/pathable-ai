import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  axiosError,
  mockAuthenticated,
  mockGuest,
  mockedClient,
  renderApp,
  resetMocks,
  testUser,
} from '../../test/utils';
import type {
  ImageAnalysis,
  PaginatedReports,
  Report,
  ReportCategory,
} from './types';

vi.mock('../../lib/api/client', () => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}));

const categories: ReportCategory[] = [
  { id: 'cat-1', name: 'Potholes', description: null },
  { id: 'cat-2', name: 'Construction Barriers', description: null },
];

const report: Report = {
  id: 'rep-1',
  category: categories[0],
  description: 'Deep pothole at the crossing.',
  latitude: 52.370216,
  longitude: 4.895168,
  severity: 'high',
  verification_status: 'pending',
  is_active: true,
  reporter: { id: testUser.id, full_name: testUser.full_name },
  images: [
    {
      id: 'img-1',
      url: '/api/v1/reports/rep-1/images/img-1',
      uploaded_at: '2026-12-01T10:05:00Z',
      analysis: null,
    },
  ],
  created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-01T10:02:00Z',
  expires_at: '2026-12-15T10:00:00Z',
};

const busAnalysis: ImageAnalysis = {
  id: 'ana-1',
  model_name: 'yolo11n',
  model_version: '8.4.251',
  model_license: 'AGPL-3.0',
  model_source: 'https://github.com/ultralytics/assets/releases/tag/v8.3.0',
  weights_sha256: null,
  confidence_threshold: 0.35,
  image_width: 810,
  image_height: 1080,
  inference_ms: 120,
  detection_count: 1,
  detections: [
    {
      id: 'det-1',
      raw_label: 'bus',
      obstruction_class: 'vehicles_blocking_footpaths',
      obstruction_class_label: 'Vehicles Blocking Footpaths',
      confidence: 0.94,
      bbox: { x: 0.1, y: 0.2, width: 0.5, height: 0.4 },
    },
  ],
  created_at: '2026-12-01T10:06:00Z',
  updated_at: '2026-12-01T10:06:00Z',
};

function reportWithAnalysis(analysis: ImageAnalysis): Report {
  return {
    ...report,
    images: [{ ...report.images[0], analysis }],
  };
}

const emptyMine: PaginatedReports = {
  items: [],
  page: 1,
  page_size: 5,
  total: 0,
  pages: 0,
};

type GetConfig = { params?: Record<string, unknown> };

function setupGet(
  extra: (url: string, config?: GetConfig) => unknown | undefined,
) {
  mockAuthenticated();
  const client = mockedClient();
  const base = client.get.getMockImplementation() as
    | ((url: string, config?: GetConfig) => Promise<unknown>)
    | undefined;
  client.get.mockImplementation(async (url: string, config?: GetConfig) => {
    const result = extra(url, config);
    if (result !== undefined) {
      return result;
    }
    if (base) {
      return base(url, config);
    }
    throw new Error(`Unexpected GET ${url}`);
  });
}

function setupReportRoutes(current: Report = report) {
  setupGet((url) => {
    if (url === `/api/v1/reports/${current.id}`) {
      return { data: current };
    }
    if (url === '/api/v1/categories') {
      return { data: categories };
    }
    if (url === '/api/v1/reports/mine') {
      return { data: emptyMine };
    }
    return undefined;
  });
}

describe('ReportDetailsPage', () => {
  beforeEach(() => {
    resetMocks();
  });

  it('shows the full report details, coordinates, timestamps and images', async () => {
    setupReportRoutes();
    renderApp(['/reports/rep-1']);

    expect(await screen.findByRole('heading', { name: 'Report details' })).toBeInTheDocument();
    expect(screen.getByText('Deep pothole at the crossing.')).toBeInTheDocument();
    expect(screen.getByText('Potholes')).toBeInTheDocument();
    expect(screen.getByText('52.370216')).toBeInTheDocument();
    expect(screen.getByText('4.895168')).toBeInTheDocument();
    expect(screen.getByText('High severity')).toBeInTheDocument();
    expect(screen.getByText('Pending', { selector: 'span' })).toBeInTheDocument();
    expect(screen.getByText('Test User', { selector: 'dd' })).toBeInTheDocument();
    expect(screen.getByText('Reported at')).toBeInTheDocument();
    expect(screen.getByText('Last updated')).toBeInTheDocument();
    expect(screen.getByText('Expires')).toBeInTheDocument();

    const image = screen.getByAltText('Report image 1');
    expect(image).toHaveAttribute(
      'src',
      'http://127.0.0.1:8000/api/v1/reports/rep-1/images/img-1',
    );
  });

  it('shows edit and delete controls to the report owner', async () => {
    setupReportRoutes();
    renderApp(['/reports/rep-1']);
    await screen.findByRole('heading', { name: 'Report details' });

    expect(screen.getByRole('button', { name: 'Edit report' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Delete report' })).toBeInTheDocument();
  });

  it('hides edit and delete controls from another user', async () => {
    setupReportRoutes({
      ...report,
      reporter: { id: '00000000-0000-0000-0000-000000000099', full_name: 'Someone Else' },
    });
    renderApp(['/reports/rep-1']);
    await screen.findByRole('heading', { name: 'Report details' });

    expect(screen.getByText('Someone Else')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Edit report' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Delete report' })).not.toBeInTheDocument();
  });

  it('opens the edit form when the edit link is used', async () => {
    setupReportRoutes();
    renderApp(['/reports/rep-1?edit=1']);

    expect(await screen.findByRole('heading', { name: 'Edit report' })).toBeInTheDocument();
  });

  it('allows the owner to edit permitted fields', async () => {
    const user = userEvent.setup();
    const updated: Report = {
      ...report,
      description: 'Wider pothole after the rain.',
      severity: 'critical',
    };
    let current = report;
    setupGet((url) => {
      if (url === `/api/v1/reports/${report.id}`) {
        return { data: current };
      }
      if (url === '/api/v1/categories') {
        return { data: categories };
      }
      return undefined;
    });
    mockedClient().patch.mockImplementation(async () => {
      current = updated;
      return { data: updated };
    });
    renderApp(['/reports/rep-1']);
    await screen.findByRole('heading', { name: 'Report details' });

    await user.click(screen.getByRole('button', { name: 'Edit report' }));
    const description = screen.getByLabelText('Description');
    await user.clear(description);
    await user.type(description, 'Wider pothole after the rain.');
    await user.selectOptions(screen.getByLabelText('Severity'), 'critical');
    await user.click(screen.getByRole('button', { name: 'Save changes' }));

    await waitFor(() => {
      expect(mockedClient().patch).toHaveBeenCalledWith('/api/v1/reports/rep-1', {
        description: 'Wider pothole after the rain.',
        severity: 'critical',
      });
    });
    expect(await screen.findByText('Wider pothole after the rain.')).toBeInTheDocument();
    expect(screen.getByText('Critical severity')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Edit report' })).not.toBeInTheDocument();
  });

  it('validates the edit form before saving', async () => {
    const user = userEvent.setup();
    setupReportRoutes();
    renderApp(['/reports/rep-1?edit=1']);
    await screen.findByRole('heading', { name: 'Edit report' });

    await user.clear(screen.getByLabelText('Description'));
    await user.type(screen.getByLabelText('Description'), 'abc');
    await user.clear(screen.getByLabelText('Latitude'));
    await user.type(screen.getByLabelText('Latitude'), '120');
    await user.click(screen.getByRole('button', { name: 'Save changes' }));

    expect(
      await screen.findByText('Describe the obstruction in at least 5 characters.'),
    ).toBeInTheDocument();
    expect(screen.getByText('Latitude must be between -90 and 90.')).toBeInTheDocument();
    expect(mockedClient().patch).not.toHaveBeenCalled();
  });

  it('deletes the report after confirmation and returns to My reports', async () => {
    const user = userEvent.setup();
    setupReportRoutes();
    mockedClient().delete.mockResolvedValue({ data: undefined });
    renderApp(['/reports/rep-1']);
    await screen.findByRole('heading', { name: 'Report details' });

    await user.click(screen.getByRole('button', { name: 'Delete report' }));
    expect(
      await screen.findByText(
        'Delete this report? Its images, votes and verifications will be removed. This action cannot be undone.',
      ),
    ).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(mockedClient().delete).not.toHaveBeenCalled();

    await user.click(screen.getByRole('button', { name: 'Delete report' }));
    await user.click(screen.getByRole('button', { name: 'Confirm delete' }));

    await waitFor(() => {
      expect(mockedClient().delete).toHaveBeenCalledWith('/api/v1/reports/rep-1');
    });
    expect(await screen.findByRole('heading', { name: 'My reports' })).toBeInTheDocument();
    expect(screen.getByText('Report deleted.')).toBeInTheDocument();
  });

  it('redirects a guest to the login page', async () => {
    mockGuest();
    renderApp(['/reports/rep-1']);

    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument();
  });

  it('shows stored AI detections with overlay boxes for the report owner', async () => {
    setupReportRoutes(reportWithAnalysis(busAnalysis));
    renderApp(['/reports/rep-1']);
    await screen.findByRole('heading', { name: 'Report details' });

    expect(screen.getByText('bus · Vehicles Blocking Footpaths')).toBeInTheDocument();
    expect(screen.getByText('94%')).toBeInTheDocument();
    const boxes = screen.getAllByTestId('detection-box');
    expect(boxes).toHaveLength(1);
    expect(boxes[0]).toHaveStyle({ left: '10%', top: '20%', width: '50%', height: '40%' });
    expect(screen.getByText(/Model yolo11n 8\.4\.251/)).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Run AI analysis again' }),
    ).toBeInTheDocument();
  });

  it('hides the analysis button from other users but still shows results', async () => {
    const otherReport: Report = {
      ...reportWithAnalysis(busAnalysis),
      reporter: {
        id: '00000000-0000-0000-0000-000000000099',
        full_name: 'Someone Else',
      },
    };
    setupReportRoutes(otherReport);
    renderApp(['/reports/rep-1']);
    await screen.findByRole('heading', { name: 'Report details' });

    expect(screen.getByText('bus · Vehicles Blocking Footpaths')).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Run AI analysis again' }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Run AI analysis' }),
    ).not.toBeInTheDocument();
  });

  it('shows the no-objects message when the model found nothing', async () => {
    setupReportRoutes(
      reportWithAnalysis({
        ...busAnalysis,
        detection_count: 0,
        detections: [],
      }),
    );
    renderApp(['/reports/rep-1']);
    await screen.findByRole('heading', { name: 'Report details' });

    expect(
      screen.getByText('No target objects were detected in this image.'),
    ).toBeInTheDocument();
    expect(screen.queryByTestId('detection-box')).not.toBeInTheDocument();
  });

  it('lets the owner run AI analysis and shows the new result', async () => {
    const user = userEvent.setup();
    let current = report;
    setupGet((url) => {
      if (url === '/api/v1/reports/rep-1') {
        return { data: current };
      }
      return undefined;
    });
    mockedClient().post.mockImplementation(async (url: string) => {
      if (url === '/api/v1/reports/rep-1/images/img-1/analyze') {
        current = reportWithAnalysis(busAnalysis);
        return { data: busAnalysis };
      }
      throw new Error(`Unexpected POST ${url}`);
    });
    renderApp(['/reports/rep-1']);
    await screen.findByRole('heading', { name: 'Report details' });

    expect(screen.getByText('No AI analysis yet.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Run AI analysis' }));

    await waitFor(() => {
      expect(mockedClient().post).toHaveBeenCalledWith(
        '/api/v1/reports/rep-1/images/img-1/analyze',
        undefined,
        { timeout: 120_000 },
      );
    });
    expect(
      await screen.findByText('bus · Vehicles Blocking Footpaths'),
    ).toBeInTheDocument();
    expect(screen.getAllByTestId('detection-box')).toHaveLength(1);
  });

  it('shows an error when AI analysis is not available', async () => {
    const user = userEvent.setup();
    setupReportRoutes();
    mockedClient().post.mockRejectedValue(
      axiosError(503, 'AI detection is not available.'),
    );
    renderApp(['/reports/rep-1']);
    await screen.findByRole('heading', { name: 'Report details' });

    await user.click(screen.getByRole('button', { name: 'Run AI analysis' }));
    expect(
      await screen.findByText('AI detection is not available.'),
    ).toBeInTheDocument();
    expect(screen.getByText('No AI analysis yet.')).toBeInTheDocument();
  });

  it('shows what the AI model can and cannot detect', async () => {
    const user = userEvent.setup();
    setupReportRoutes();
    renderApp(['/reports/rep-1']);
    await screen.findByRole('heading', { name: 'Report details' });

    expect(screen.getByText('No AI analysis yet.')).toBeInTheDocument();
    expect(mockedClient().get).not.toHaveBeenCalledWith('/api/v1/ai/capabilities');

    await user.click(screen.getByText('What can the AI model detect?'));

    expect(
      await screen.findByText('COCO weights do not detect potholes.'),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Needs a trained model \(no predictions are made\)/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Model yolo11n \(8\.4\.251\), license AGPL-3\.0/),
    ).toBeInTheDocument();
    expect(mockedClient().get).toHaveBeenCalledWith('/api/v1/ai/capabilities');
  });
});
