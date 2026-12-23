import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  axiosError,
  mockAuthenticated,
  mockedClient,
  renderApp,
  resetMocks,
  testUser,
} from '../../test/utils';
import type { PaginatedReports, Report, ReportCategory } from './types';

vi.mock('../../lib/api/client', () => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}));

const potholes: ReportCategory = {
  id: 'cat-1',
  name: 'Potholes',
  description: null,
};
const barriers: ReportCategory = {
  id: 'cat-2',
  name: 'Construction Barriers',
  description: null,
};

function makeReport(overrides: Partial<Report> = {}): Report {
  return {
    id: 'rep-1',
    category: potholes,
    description: 'Deep pothole at the crossing.',
    latitude: 52.370216,
    longitude: 4.895168,
    severity: 'high',
    verification_status: 'pending',
    is_active: true,
    reporter: { id: testUser.id, full_name: testUser.full_name },
    images: [],
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
    expires_at: '2026-12-15T10:00:00Z',
    ...overrides,
  };
}

function page(items: Report[], overrides: Partial<PaginatedReports> = {}): PaginatedReports {
  return {
    items,
    page: 1,
    page_size: 5,
    total: items.length,
    pages: items.length > 0 ? 1 : 0,
    ...overrides,
  };
}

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

describe('MyReportsPage', () => {
  beforeEach(() => {
    resetMocks();
  });

  it('lists the reports of the logged-in user with key details', async () => {
    const first = makeReport();
    const second = makeReport({
      id: 'rep-2',
      category: barriers,
      description: 'Scaffolding blocks the whole footpath.',
      severity: 'medium',
      verification_status: 'verified',
    });
    setupGet((url) => {
      if (url === '/api/v1/reports/mine') {
        return { data: page([first, second]) };
      }
      return undefined;
    });
    renderApp(['/reports/mine']);

    expect(await screen.findByRole('heading', { name: 'My reports' })).toBeInTheDocument();
    expect(await screen.findByText('Potholes')).toBeInTheDocument();
    expect(screen.getByText('Construction Barriers')).toBeInTheDocument();
    expect(screen.getByText('High severity')).toBeInTheDocument();
    expect(screen.getByText('Medium severity')).toBeInTheDocument();
    expect(screen.getByText('Pending', { selector: 'span' })).toBeInTheDocument();
    expect(screen.getByText('Verified', { selector: 'span' })).toBeInTheDocument();
    expect(screen.getAllByText(/Reported /)).toHaveLength(2);
    expect(screen.getByText('Page 1 of 1 · 2 reports')).toBeInTheDocument();

    const viewLinks = screen.getAllByRole('link', { name: 'View details' });
    expect(viewLinks[0]).toHaveAttribute('href', '/reports/rep-1');
    const editLinks = screen.getAllByRole('link', { name: 'Edit' });
    expect(editLinks[1]).toHaveAttribute('href', '/reports/rep-2?edit=1');
    expect(mockedClient().get).toHaveBeenCalledWith('/api/v1/reports/mine', {
      params: { page: 1, page_size: 5, status: undefined },
    });
  });

  it('paginates through pages of reports', async () => {
    const user = userEvent.setup();
    setupGet((url, config) => {
      if (url !== '/api/v1/reports/mine') {
        return undefined;
      }
      const currentPage = Number(config?.params?.page ?? 1);
      if (currentPage === 2) {
        return {
          data: page([makeReport({ id: 'rep-6', category: barriers })], {
            page: 2,
            total: 6,
            pages: 2,
          }),
        };
      }
      return {
        data: page([makeReport()], { page: 1, total: 6, pages: 2 }),
      };
    });
    renderApp(['/reports/mine']);

    expect(await screen.findByText('Potholes')).toBeInTheDocument();
    expect(screen.getByText('Page 1 of 2 · 6 reports')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Previous' })).toBeDisabled();

    await user.click(screen.getByRole('button', { name: 'Next' }));

    expect(await screen.findByText('Construction Barriers')).toBeInTheDocument();
    expect(screen.getByText('Page 2 of 2 · 6 reports')).toBeInTheDocument();
    expect(mockedClient().get).toHaveBeenCalledWith('/api/v1/reports/mine', {
      params: { page: 2, page_size: 5, status: undefined },
    });
    expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled();

    await user.click(screen.getByRole('button', { name: 'Previous' }));
    expect(await screen.findByText('Potholes')).toBeInTheDocument();
  });

  it('filters the reports by status', async () => {
    const user = userEvent.setup();
    setupGet((url, config) => {
      if (url !== '/api/v1/reports/mine') {
        return undefined;
      }
      if (config?.params?.status === 'expired') {
        return {
          data: page([
            makeReport({
              id: 'rep-9',
              verification_status: 'expired',
              is_active: false,
            }),
          ]),
        };
      }
      return { data: page([makeReport()]) };
    });
    renderApp(['/reports/mine']);
    await screen.findByText('Potholes');

    await user.selectOptions(screen.getByLabelText('Filter by status'), 'expired');

    expect(await screen.findByText('Expired', { selector: 'span' })).toBeInTheDocument();
    await waitFor(() => {
      expect(mockedClient().get).toHaveBeenCalledWith('/api/v1/reports/mine', {
        params: { page: 1, page_size: 5, status: 'expired' },
      });
    });
  });

  it('deletes a report only after confirmation', async () => {
    const user = userEvent.setup();
    let deleted = false;
    setupGet((url) => {
      if (url === '/api/v1/reports/mine') {
        return {
          data: deleted
            ? page([])
            : page([makeReport()]),
        };
      }
      return undefined;
    });
    mockedClient().delete.mockImplementation(async () => {
      deleted = true;
      return { data: undefined };
    });
    renderApp(['/reports/mine']);
    await screen.findByText('Potholes');

    await user.click(screen.getByRole('button', { name: 'Delete' }));
    expect(
      await screen.findByText('Delete this report? This action cannot be undone.'),
    ).toBeInTheDocument();
    expect(mockedClient().delete).not.toHaveBeenCalled();

    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(
      screen.queryByText('Delete this report? This action cannot be undone.'),
    ).not.toBeInTheDocument();
    expect(mockedClient().delete).not.toHaveBeenCalled();

    await user.click(screen.getByRole('button', { name: 'Delete' }));
    await user.click(screen.getByRole('button', { name: 'Confirm delete' }));

    await waitFor(() => {
      expect(mockedClient().delete).toHaveBeenCalledWith('/api/v1/reports/rep-1');
    });
    expect(await screen.findByText('You have not submitted any reports yet.')).toBeInTheDocument();
  });

  it('shows an error when deletion fails', async () => {
    const user = userEvent.setup();
    setupGet((url) => {
      if (url === '/api/v1/reports/mine') {
        return { data: page([makeReport()]) };
      }
      return undefined;
    });
    mockedClient().delete.mockRejectedValue(
      axiosError(403, 'You do not have permission to change this report.'),
    );
    renderApp(['/reports/mine']);
    await screen.findByText('Potholes');

    await user.click(screen.getByRole('button', { name: 'Delete' }));
    await user.click(screen.getByRole('button', { name: 'Confirm delete' }));

    expect(
      await screen.findByText('You do not have permission to change this report.'),
    ).toBeInTheDocument();
  });

  it('shows the empty state when there are no reports', async () => {
    setupGet((url) => {
      if (url === '/api/v1/reports/mine') {
        return { data: page([]) };
      }
      return undefined;
    });
    renderApp(['/reports/mine']);

    expect(
      await screen.findByText('You have not submitted any reports yet.'),
    ).toBeInTheDocument();
    expect(mockedClient().get).toHaveBeenCalledWith('/api/v1/reports/mine', {
      params: { page: 1, page_size: 5, status: undefined },
    });
  });

  it('shows an error when the reports cannot be loaded', async () => {
    setupGet((url) => {
      if (url === '/api/v1/reports/mine') {
        throw axiosError(500, 'Server error.');
      }
      return undefined;
    });
    renderApp(['/reports/mine']);

    expect(await screen.findByText('Server error.')).toBeInTheDocument();
  });
});
