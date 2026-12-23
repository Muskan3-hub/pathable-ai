import { screen, waitFor, within } from '@testing-library/react';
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
import type {
  DuplicateReportItem,
  Report,
  ReportCategory,
  TrustSummary,
  VerificationHistoryItem,
} from './types';

vi.mock('../../lib/api/client', () => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}));

const categories: ReportCategory[] = [
  { id: 'cat-1', name: 'Potholes', description: null },
  { id: 'cat-2', name: 'Construction Barriers', description: null },
];

const reporter = { id: 'reporter-1', full_name: 'Reporter Person' };

function makeTrust(overrides: Partial<TrustSummary> = {}): TrustSummary {
  return {
    confirmation_count: 1,
    rejection_count: 0,
    removed_count: 0,
    incorrect_count: 0,
    active_verification_count: 1,
    distinct_verifiers: 1,
    upvote_count: 2,
    downvote_count: 1,
    credibility: {
      score: 67,
      band: 'medium',
      factors: [
        {
          key: 'base',
          label: 'Base score',
          impact: 50,
          detail: 'Every report starts at 50.',
        },
        {
          key: 'confirmations',
          label: 'Independent confirmations',
          impact: 6,
          detail: '1 distinct confirming user(s) × +6, capped at +30.',
        },
        {
          key: 'votes',
          label: 'Community votes',
          impact: 1,
          detail: '2 upvote(s) × +2 and 1 downvote(s) × −3, capped at ±15.',
        },
      ],
      disclaimer:
        'Credibility is a community signal, not proof that a report is correct. Always check the report, the location and the photo.',
    },
    status_explanation: {
      status: 'pending',
      headline: 'Pending community verification',
      reason:
        '1 independent confirmation(s) so far. It needs 1 more confirmation(s) and 1 more different verifier(s).',
    },
    viewer: {
      has_active_verification: false,
      verification_action: null,
      vote: null,
      is_reporter: false,
    },
    ...overrides,
  };
}

function makeReport(overrides: Partial<Report> = {}): Report {
  return {
    id: 'rep-1',
    category: categories[0],
    description: 'Deep pothole at the crossing.',
    latitude: 28.6139,
    longitude: 77.209,
    severity: 'high',
    verification_status: 'pending',
    is_active: true,
    reporter,
    images: [],
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:05:00Z',
    expires_at: '2026-12-15T10:00:00Z',
    trust: makeTrust(),
    ...overrides,
  };
}

const history: VerificationHistoryItem[] = [
  {
    id: 'ver-2',
    verifier: { id: 'verifier-2', full_name: 'Verifier Two' },
    action: 'confirmed',
    comment: 'Still there today.',
    latitude: 28.6138,
    longitude: 77.2091,
    active: true,
    created_at: '2026-12-02T10:00:00Z',
    superseded_at: null,
  },
  {
    id: 'ver-1',
    verifier: { id: 'verifier-1', full_name: 'Verifier One' },
    action: 'removed',
    comment: 'Path looked clear.',
    latitude: null,
    longitude: null,
    active: false,
    created_at: '2026-12-01T12:00:00Z',
    superseded_at: '2026-12-02T09:00:00Z',
  },
];

type GetConfig = { params?: Record<string, unknown> };

function setupGet(
  extra: (url: string, config?: GetConfig) => unknown | undefined,
  authUser = testUser,
) {
  mockAuthenticated(authUser);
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

function setupReportDetail(
  report: Report = makeReport(),
  items: VerificationHistoryItem[] = history,
  authUser = testUser,
) {
  setupGet((url) => {
    if (url === `/api/v1/reports/${report.id}`) {
      return { data: report };
    }
    if (url === `/api/v1/reports/${report.id}/verifications`) {
      return { data: items };
    }
    return undefined;
  }, authUser);
}

function setGeolocation(geolocation: unknown) {
  Object.defineProperty(navigator, 'geolocation', {
    value: geolocation,
    configurable: true,
  });
}

describe('Community verification and trust UI', () => {
  beforeEach(() => {
    resetMocks();
    setGeolocation(undefined);
  });

  it('shows status, counts, report age, credibility explanation and history', async () => {
    const user = userEvent.setup();
    setupReportDetail();
    renderApp(['/reports/rep-1']);

    const panel = await screen.findByRole('region', {
      name: 'Community verification',
    });
    const inPanel = within(panel);
    expect(
      await inPanel.findByText('Pending community verification'),
    ).toBeInTheDocument();
    expect(
      inPanel.getByText(/1 independent confirmation\(s\) so far/),
    ).toBeInTheDocument();
    expect(inPanel.getByText('Confirmations').nextElementSibling).toHaveTextContent(
      '1',
    );
    expect(inPanel.getByText('Rejection reports').nextElementSibling).toHaveTextContent(
      '0',
    );
    expect(inPanel.getByText('Upvotes').nextElementSibling).toHaveTextContent('2');
    expect(inPanel.getByText('Downvotes').nextElementSibling).toHaveTextContent('1');
    expect(inPanel.getByText('Credibility score').nextElementSibling).toHaveTextContent(
      '67.0 / 100',
    );
    expect(
      inPanel.getByText('Report age').nextElementSibling?.textContent,
    ).toMatch(/days old|hours old|minutes old/);

    await user.click(inPanel.getByText('Why this score?'));
    expect(inPanel.getByText('Base score')).toBeInTheDocument();
    expect(inPanel.getByText('Independent confirmations')).toBeInTheDocument();
    expect(
      inPanel.getByText(/Credibility is a community signal, not proof/),
    ).toBeInTheDocument();

    expect(await inPanel.findByText('Verifier Two')).toBeInTheDocument();
    expect(inPanel.getByText(/Confirmed obstruction/)).toBeInTheDocument();
    expect(inPanel.getByText('“Still there today.”')).toBeInTheDocument();
    expect(inPanel.getByText('Active')).toBeInTheDocument();
    expect(inPanel.getByText('Verifier One')).toBeInTheDocument();
    expect(inPanel.getByText(/Reported removed/)).toBeInTheDocument();
    expect(inPanel.getByText('Superseded')).toBeInTheDocument();
    expect(
      inPanel.getByText(/location 28\.61380, 77\.20910/),
    ).toBeInTheDocument();
    expect(mockedClient().get).toHaveBeenCalledWith(
      '/api/v1/reports/rep-1/verifications',
    );
  });

  it('submits a confirmation with comment and attached location', async () => {
    const user = userEvent.setup();
    const getCurrentPosition = vi.fn((success: PositionCallback) => {
      success({
        coords: { latitude: 28.6139, longitude: 77.209, accuracy: 18 },
      } as GeolocationPosition);
    });
    setGeolocation({ getCurrentPosition });
    const updated = makeReport({
      verification_status: 'verified',
      trust: makeTrust({
        confirmation_count: 2,
        distinct_verifiers: 2,
        active_verification_count: 2,
        status_explanation: {
          status: 'verified',
          headline: 'Verified by the community',
          reason: '2 independent confirmation(s) from 2 different user(s).',
        },
        viewer: {
          has_active_verification: true,
          verification_action: 'confirmed',
          vote: null,
          is_reporter: false,
        },
      }),
    });
    setupReportDetail();
    mockedClient().post.mockResolvedValue({ data: updated });
    renderApp(['/reports/rep-1']);
    const panel = await screen.findByRole('region', {
      name: 'Community verification',
    });
    const inPanel = within(panel);

    await user.click(inPanel.getByRole('button', { name: 'Attach my location' }));
    expect(
      await inPanel.findByText(/Location attached: 28\.61390, 77\.20900/),
    ).toBeInTheDocument();
    await user.type(
      inPanel.getByLabelText('Verification comment (optional)'),
      '  Still blocked this morning. ',
    );
    await user.click(inPanel.getByRole('button', { name: 'Confirm obstruction' }));

    await waitFor(() => {
      expect(mockedClient().post).toHaveBeenCalledWith(
        '/api/v1/reports/rep-1/verifications',
        {
          action: 'confirmed',
          comment: 'Still blocked this morning.',
          latitude: 28.6139,
          longitude: 77.209,
        },
      );
    });
    expect(
      await inPanel.findByText('Verification saved. Current status: Verified.'),
    ).toBeInTheDocument();
    expect(inPanel.getByText('Verified by the community')).toBeInTheDocument();
    expect(inPanel.getByText('Confirmations').nextElementSibling).toHaveTextContent(
      '2',
    );
    expect(
      inPanel.getByRole('button', { name: 'Confirm obstruction' }),
    ).toBeDisabled();
    expect(
      inPanel.getByText(/You already verified this report/),
    ).toBeInTheDocument();
  });

  it('reports a removed obstruction and an incorrect report', async () => {
    const user = userEvent.setup();
    setupReportDetail();
    mockedClient().post.mockResolvedValue({ data: makeReport() });
    renderApp(['/reports/rep-1']);
    const panel = await screen.findByRole('region', {
      name: 'Community verification',
    });
    const inPanel = within(panel);

    await user.click(inPanel.getByRole('button', { name: 'Report removed' }));
    await waitFor(() => {
      expect(mockedClient().post).toHaveBeenCalledWith(
        '/api/v1/reports/rep-1/verifications',
        { action: 'removed' },
      );
    });
    expect(
      await inPanel.findByText('Verification saved. Current status: Pending.'),
    ).toBeInTheDocument();

    await user.click(inPanel.getByRole('button', { name: 'Report incorrect' }));
    await waitFor(() => {
      expect(mockedClient().post).toHaveBeenLastCalledWith(
        '/api/v1/reports/rep-1/verifications',
        { action: 'incorrect' },
      );
    });
  });

  it('changes a vote, shows updated counts and removes the vote', async () => {
    const user = userEvent.setup();
    let currentReport = makeReport({
      trust: makeTrust({
        viewer: {
          has_active_verification: false,
          verification_action: null,
          vote: 'upvote',
          is_reporter: false,
        },
      }),
    });
    setupGet((url) => {
      if (url === `/api/v1/reports/${currentReport.id}`) {
        return { data: currentReport };
      }
      if (url === `/api/v1/reports/${currentReport.id}/verifications`) {
        return { data: history };
      }
      return undefined;
    });
    mockedClient().put!.mockImplementation(async () => {
      currentReport = makeReport({
        trust: makeTrust({
          upvote_count: 1,
          downvote_count: 2,
          viewer: {
            has_active_verification: false,
            verification_action: null,
            vote: 'downvote',
            is_reporter: false,
          },
        }),
      });
      return {
        data: {
          report_id: 'rep-1',
          upvote_count: 1,
          downvote_count: 2,
          score: -1,
          viewer_vote: 'downvote',
        },
      };
    });
    mockedClient().delete.mockImplementation(async () => {
      currentReport = makeReport({
        trust: makeTrust({
          upvote_count: 1,
          downvote_count: 1,
          viewer: {
            has_active_verification: false,
            verification_action: null,
            vote: null,
            is_reporter: false,
          },
        }),
      });
      return {
        data: {
          report_id: 'rep-1',
          upvote_count: 1,
          downvote_count: 1,
          score: 0,
          viewer_vote: null,
        },
      };
    });
    renderApp(['/reports/rep-1']);
    const panel = await screen.findByRole('region', {
      name: 'Community verification',
    });
    const inPanel = within(panel);

    const upvote = inPanel.getByRole('button', { name: 'Upvote' });
    expect(upvote).toHaveAttribute('aria-pressed', 'true');
    const downvote = inPanel.getByRole('button', { name: 'Downvote' });
    await user.click(downvote);

    await waitFor(() => {
      expect(mockedClient().put).toHaveBeenCalledWith(
        '/api/v1/reports/rep-1/vote',
        { vote: 'downvote' },
      );
    });
    expect(
      await inPanel.findByRole('button', { name: 'Remove vote' }),
    ).toBeInTheDocument();
    expect(inPanel.getByText('Upvotes').nextElementSibling).toHaveTextContent('1');
    expect(inPanel.getByText('Downvotes').nextElementSibling).toHaveTextContent(
      '2',
    );
    expect(inPanel.getByRole('button', { name: 'Downvote' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );

    await user.click(inPanel.getByRole('button', { name: 'Remove vote' }));
    await waitFor(() => {
      expect(mockedClient().delete).toHaveBeenCalledWith(
        '/api/v1/reports/rep-1/vote',
      );
    });
    await waitFor(() => {
      expect(
        inPanel.queryByRole('button', { name: 'Remove vote' }),
      ).not.toBeInTheDocument();
    });
    expect(inPanel.getByText('Downvotes').nextElementSibling).toHaveTextContent(
      '1',
    );
  });

  it('shows verification, vote and history errors clearly', async () => {
    const user = userEvent.setup();
    setupGet((url) => {
      if (url === '/api/v1/reports/rep-1') {
        return { data: makeReport() };
      }
      if (url === '/api/v1/reports/rep-1/verifications') {
        throw axiosError(500, 'History failed.');
      }
      return undefined;
    });
    mockedClient().post.mockRejectedValue(
      axiosError(409, 'You already have an active verification for this report.'),
    );
    mockedClient().put!.mockRejectedValue(
      axiosError(429, 'Too many requests. Try again later.'),
    );
    renderApp(['/reports/rep-1']);
    const panel = await screen.findByRole('region', {
      name: 'Community verification',
    });
    const inPanel = within(panel);

    expect(
      await inPanel.findByText('Could not load verification history.'),
    ).toBeInTheDocument();
    await user.click(inPanel.getByRole('button', { name: 'Confirm obstruction' }));
    expect(
      await inPanel.findByText(
        'You already have an active verification for this report.',
      ),
    ).toBeInTheDocument();
    await user.click(inPanel.getByRole('button', { name: 'Upvote' }));
    expect(
      await inPanel.findByText('Too many requests. Try again later.'),
    ).toBeInTheDocument();
  });

  it('blocks self-verification and self-voting for the reporter', async () => {
    const ownReport = makeReport({
      reporter: { id: testUser.id, full_name: testUser.full_name },
      trust: makeTrust({
        viewer: {
          has_active_verification: false,
          verification_action: null,
          vote: null,
          is_reporter: true,
        },
      }),
    });
    setupReportDetail(ownReport, [], testUser);
    renderApp(['/reports/rep-1']);
    const panel = await screen.findByRole('region', {
      name: 'Community verification',
    });
    const inPanel = within(panel);

    expect(
      await inPanel.findByText(
        'You reported this obstruction. You cannot verify your own report. Another user must check it.',
      ),
    ).toBeInTheDocument();
    expect(
      inPanel.getByText(
        'You reported this obstruction. You cannot vote on your own report.',
      ),
    ).toBeInTheDocument();
    expect(
      inPanel.getByRole('button', { name: 'Confirm obstruction' }),
    ).toBeDisabled();
    expect(inPanel.getByRole('button', { name: 'Report removed' })).toBeDisabled();
    expect(inPanel.getByRole('button', { name: 'Upvote' })).toBeDisabled();
    expect(inPanel.getByRole('button', { name: 'Downvote' })).toBeDisabled();
  });

  it('requires explicit reactivation for an expired report', async () => {
    const user = userEvent.setup();
    const expired = makeReport({
      verification_status: 'expired',
      is_active: false,
      trust: makeTrust({
        status_explanation: {
          status: 'expired',
          headline: 'Expired until re-confirmed',
          reason:
            'This report passed its validity time. A new confirmation with reactivation is needed to make it active again.',
        },
      }),
    });
    const reactivated = makeReport({
      verification_status: 'pending',
      is_active: true,
      trust: makeTrust({
        viewer: {
          has_active_verification: true,
          verification_action: 'confirmed',
          vote: null,
          is_reporter: false,
        },
      }),
    });
    setupReportDetail(expired);
    mockedClient().post.mockResolvedValue({ data: reactivated });
    renderApp(['/reports/rep-1']);
    const panel = await screen.findByRole('region', {
      name: 'Community verification',
    });
    const inPanel = within(panel);

    expect(inPanel.getByText('Reactivation needed')).toBeInTheDocument();
    expect(
      inPanel.getByRole('button', { name: 'Report removed' }),
    ).toBeDisabled();
    expect(
      inPanel.getByRole('button', { name: 'Report incorrect' }),
    ).toBeDisabled();

    await user.click(inPanel.getByRole('button', { name: 'Confirm obstruction' }));
    expect(
      await inPanel.findByText(
        'Tick the reactivate box to confirm this report again.',
      ),
    ).toBeInTheDocument();
    expect(mockedClient().post).not.toHaveBeenCalled();

    await user.click(
      inPanel.getByLabelText('Reactivate this report with my confirmation'),
    );
    await user.click(inPanel.getByRole('button', { name: 'Confirm obstruction' }));
    await waitFor(() => {
      expect(mockedClient().post).toHaveBeenCalledWith(
        '/api/v1/reports/rep-1/verifications',
        { action: 'confirmed', reactivate: true },
      );
    });
    expect(
      await inPanel.findByText('Verification saved. Current status: Pending.'),
    ).toBeInTheDocument();
  });

  it('warns about possible duplicate reports and still allows submission', async () => {
    const user = userEvent.setup();
    const duplicate: DuplicateReportItem = {
      id: 'rep-near',
      category: categories[0],
      description: 'Another pothole report near the same crossing.',
      latitude: 28.6141,
      longitude: 77.2092,
      severity: 'high',
      verification_status: 'verified',
      created_at: '2026-12-21T10:00:00Z',
      expires_at: '2027-01-04T10:00:00Z',
      distance_m: 24.1,
      age_hours: 24,
    };
    const createdReport = makeReport({
      id: 'rep-new',
      reporter: { id: testUser.id, full_name: testUser.full_name },
    });
    setupGet((url, config) => {
      if (url === '/api/v1/categories') {
        return { data: categories };
      }
      if (url === '/api/v1/reports/duplicates') {
        return {
          data: {
            category_id: String(config?.params?.category_id ?? ''),
            latitude: Number(config?.params?.latitude ?? 0),
            longitude: Number(config?.params?.longitude ?? 0),
            radius_m: 50,
            time_window_hours: 72,
            items: [duplicate],
          },
        };
      }
      if (url === '/api/v1/reports/rep-new') {
        return { data: createdReport };
      }
      return undefined;
    });
    mockedClient().post.mockResolvedValue({ data: createdReport });
    renderApp(['/reports/new']);
    await screen.findByRole('heading', { name: 'Report an obstruction' });
    await screen.findByRole('option', { name: 'Potholes' });

    await user.selectOptions(screen.getByLabelText('Category'), 'cat-1');
    await user.type(
      screen.getByLabelText('Description'),
      'Deep pothole at the crossing again.',
    );
    await user.click(screen.getByRole('radio', { name: 'High' }));
    await user.type(screen.getByLabelText('Latitude'), '28.6139');
    await user.type(screen.getByLabelText('Longitude'), '77.209');

    const warning = await screen.findByRole('region', {
      name: 'Possible duplicate reports',
    });
    expect(
      within(warning).getByText(
        'Another pothole report near the same crossing.',
      ),
    ).toBeInTheDocument();
    expect(within(warning).getByText('Verified')).toBeInTheDocument();
    expect(within(warning).getByText(/24 m away/)).toBeInTheDocument();
    const inspect = within(warning).getByRole('link', {
      name: 'Inspect existing report',
    });
    expect(inspect).toHaveAttribute('href', '/reports/rep-near');
    expect(inspect).toHaveAttribute('target', '_blank');
    expect(mockedClient().get).toHaveBeenCalledWith(
      '/api/v1/reports/duplicates',
      {
        params: {
          category_id: 'cat-1',
          latitude: 28.6139,
          longitude: 77.209,
        },
      },
    );

    // The warning does not block submission.
    await user.click(screen.getByRole('button', { name: 'Submit report' }));
    await waitFor(() => {
      expect(mockedClient().post).toHaveBeenCalledWith('/api/v1/reports', {
        category_id: 'cat-1',
        description: 'Deep pothole at the crossing again.',
        latitude: 28.6139,
        longitude: 77.209,
        severity: 'high',
      });
    });
    expect(
      await screen.findByRole('heading', { name: 'Report details' }),
    ).toBeInTheDocument();
  });
});
