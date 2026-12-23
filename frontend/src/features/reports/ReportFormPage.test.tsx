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
import type { Report, ReportCategory } from './types';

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

const createdReport: Report = {
  id: 'rep-1',
  category: categories[0],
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

async function openForm() {
  renderApp(['/reports/new']);
  await screen.findByRole('heading', { name: 'Report an obstruction' });
  await screen.findByRole('option', { name: 'Potholes' });
}

async function fillValidForm(user: ReturnType<typeof userEvent.setup>) {
  await user.selectOptions(screen.getByLabelText('Category'), 'cat-1');
  await user.type(
    screen.getByLabelText('Description'),
    'Deep pothole at the crossing.',
  );
  await user.click(screen.getByRole('radio', { name: 'High' }));
  await user.type(screen.getByLabelText('Latitude'), '52.370216');
  await user.type(screen.getByLabelText('Longitude'), '4.895168');
}

function setGeolocation(geolocation: unknown) {
  Object.defineProperty(navigator, 'geolocation', {
    value: geolocation,
    configurable: true,
  });
}

describe('ReportFormPage', () => {
  beforeEach(() => {
    resetMocks();
    setupGet((url) => {
      if (url === '/api/v1/categories') {
        return { data: categories };
      }
      if (url === `/api/v1/reports/${createdReport.id}`) {
        return { data: createdReport };
      }
      return undefined;
    });
  });

  it('shows validation errors for an empty form', async () => {
    const user = userEvent.setup();
    await openForm();

    await user.click(screen.getByRole('button', { name: 'Submit report' }));

    expect(await screen.findByText('Select a category.')).toBeInTheDocument();
    expect(
      screen.getByText('Describe the obstruction in at least 5 characters.'),
    ).toBeInTheDocument();
    expect(screen.getByText('Select a severity.')).toBeInTheDocument();
    expect(screen.getByText('Latitude is required.')).toBeInTheDocument();
    expect(screen.getByText('Longitude is required.')).toBeInTheDocument();
    expect(mockedClient().post).not.toHaveBeenCalled();
  });

  it('rejects coordinates outside the allowed range', async () => {
    const user = userEvent.setup();
    await openForm();
    await fillValidForm(user);
    await user.clear(screen.getByLabelText('Latitude'));
    await user.type(screen.getByLabelText('Latitude'), '91');
    await user.clear(screen.getByLabelText('Longitude'));
    await user.type(screen.getByLabelText('Longitude'), '-181');

    await user.click(screen.getByRole('button', { name: 'Submit report' }));

    expect(
      await screen.findByText('Latitude must be between -90 and 90.'),
    ).toBeInTheDocument();
    expect(
      screen.getByText('Longitude must be between -180 and 180.'),
    ).toBeInTheDocument();
    expect(mockedClient().post).not.toHaveBeenCalled();
  });

  it('submits a report with the selected category, severity and manual coordinates', async () => {
    const user = userEvent.setup();
    mockedClient().post.mockResolvedValue({ data: createdReport });
    await openForm();

    await fillValidForm(user);
    await user.click(screen.getByRole('button', { name: 'Submit report' }));

    expect(await screen.findByRole('heading', { name: 'Report details' })).toBeInTheDocument();
    expect(
      screen.getByText('Report submitted. Its status is pending verification.'),
    ).toBeInTheDocument();
    expect(mockedClient().post).toHaveBeenCalledWith('/api/v1/reports', {
      category_id: 'cat-1',
      description: 'Deep pothole at the crossing.',
      latitude: 52.370216,
      longitude: 4.895168,
      severity: 'high',
    });
  });

  it('fills the coordinates from the browser geolocation API', async () => {
    const user = userEvent.setup();
    const getCurrentPosition = vi.fn((success: PositionCallback) => {
      success({
        coords: { latitude: 52.37, longitude: 4.89, accuracy: 12 },
      } as GeolocationPosition);
    });
    setGeolocation({ getCurrentPosition });
    await openForm();

    await user.click(screen.getByRole('button', { name: 'Use my location' }));

    expect(await screen.findByText('Location captured (accuracy about 12 m).')).toBeInTheDocument();
    expect(screen.getByLabelText('Latitude')).toHaveValue('52.370000');
    expect(screen.getByLabelText('Longitude')).toHaveValue('4.890000');
    expect(getCurrentPosition).toHaveBeenCalled();
  });

  it('shows a clear error when location permission is denied and keeps coordinates empty', async () => {
    const user = userEvent.setup();
    const getCurrentPosition = vi.fn(
      (_success: PositionCallback, error?: PositionErrorCallback) => {
        error?.({ code: 1 } as GeolocationPositionError);
      },
    );
    setGeolocation({ getCurrentPosition });
    mockedClient().post.mockResolvedValue({ data: createdReport });
    await openForm();

    await user.selectOptions(screen.getByLabelText('Category'), 'cat-1');
    await user.type(
      screen.getByLabelText('Description'),
      'Deep pothole at the crossing.',
    );
    await user.click(screen.getByRole('radio', { name: 'High' }));
    await user.click(screen.getByRole('button', { name: 'Use my location' }));

    expect(
      await screen.findByText(
        'Location permission was denied. Enter the coordinates manually.',
      ),
    ).toBeInTheDocument();
    expect(screen.getByLabelText('Latitude')).toHaveValue('');
    expect(screen.getByLabelText('Longitude')).toHaveValue('');

    await user.click(screen.getByRole('button', { name: 'Submit report' }));
    expect(await screen.findByText('Latitude is required.')).toBeInTheDocument();
    expect(screen.getByText('Longitude is required.')).toBeInTheDocument();
    expect(mockedClient().post).not.toHaveBeenCalled();
  });

  it('explains when the browser has no geolocation support', async () => {
    const user = userEvent.setup();
    setGeolocation(undefined);
    await openForm();

    await user.click(screen.getByRole('button', { name: 'Use my location' }));

    expect(
      await screen.findByText(
        'Location is not available in this browser. Enter the coordinates manually.',
      ),
    ).toBeInTheDocument();
    expect(screen.getByLabelText('Latitude')).toHaveValue('');
  });

  it('validates image type and size and shows previews that can be removed', async () => {
    const user = userEvent.setup({ applyAccept: false });
    await openForm();
    const input = screen.getByLabelText('Photographs');

    const textFile = new File(['hello'], 'notes.txt', { type: 'text/plain' });
    await user.upload(input, textFile);
    expect(
      await screen.findByText('"notes.txt" is not a JPEG, PNG or WebP image.'),
    ).toBeInTheDocument();
    expect(screen.queryByAltText('Preview of notes.txt')).not.toBeInTheDocument();

    const tooBig = new File(
      [new Uint8Array(5 * 1024 * 1024 + 1)],
      'large.jpg',
      { type: 'image/jpeg' },
    );
    await user.upload(input, tooBig);
    expect(await screen.findByText('"large.jpg" is larger than 5 MB.')).toBeInTheDocument();

    const photo = new File(['image-bytes'], 'photo.png', { type: 'image/png' });
    await user.upload(input, photo);
    expect(await screen.findByAltText('Preview of photo.png')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Remove photo.png' }));
    expect(screen.queryByAltText('Preview of photo.png')).not.toBeInTheDocument();
  });

  it('submits the report and then uploads the selected images', async () => {
    const user = userEvent.setup({ applyAccept: false });
    const client = mockedClient();
    client.post.mockImplementation(async (url: string) => {
      if (url === '/api/v1/reports') {
        return { data: createdReport };
      }
      if (url === `/api/v1/reports/${createdReport.id}/images`) {
        return {
          data: [
            {
              id: 'img-1',
              url: `/api/v1/reports/${createdReport.id}/images/img-1`,
              uploaded_at: '2026-12-01T10:01:00Z',
            },
          ],
        };
      }
      throw new Error(`Unexpected POST ${url}`);
    });
    await openForm();
    await fillValidForm(user);

    const photo = new File(['image-bytes'], 'photo.png', { type: 'image/png' });
    await user.upload(screen.getByLabelText('Photographs'), photo);
    expect(await screen.findByAltText('Preview of photo.png')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Submit report' }));

    expect(await screen.findByRole('heading', { name: 'Report details' })).toBeInTheDocument();
    await waitFor(() => {
      expect(client.post).toHaveBeenCalledTimes(2);
    });
    expect(client.post.mock.calls[0][0]).toBe('/api/v1/reports');
    expect(client.post.mock.calls[1][0]).toBe(
      `/api/v1/reports/${createdReport.id}/images`,
    );
    const formData = client.post.mock.calls[1][1] as FormData;
    expect(formData.get('files')).toBeInstanceOf(File);
    expect(client.post.mock.calls[1][2]).toMatchObject({ timeout: 60_000 });
  });

  it('shows the server error when the report cannot be created', async () => {
    const user = userEvent.setup();
    mockedClient().post.mockRejectedValue(axiosError(422, 'Category not found.'));
    await openForm();
    await fillValidForm(user);

    await user.click(screen.getByRole('button', { name: 'Submit report' }));

    expect(await screen.findByText('Category not found.')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Report an obstruction' })).toBeInTheDocument();
  });

  it('prefills coordinates from map query parameters and keeps them editable', async () => {
    const user = userEvent.setup();
    renderApp(['/reports/new?lat=28.6139&lon=77.209']);
    await screen.findByRole('heading', { name: 'Report an obstruction' });
    await screen.findByRole('option', { name: 'Potholes' });

    expect(screen.getByLabelText('Latitude')).toHaveValue('28.613900');
    expect(screen.getByLabelText('Longitude')).toHaveValue('77.209000');
    expect(
      screen.getByText(
        'Coordinates were filled from the map. Check or adjust them before you submit.',
      ),
    ).toBeInTheDocument();

    await user.clear(screen.getByLabelText('Longitude'));
    await user.type(screen.getByLabelText('Longitude'), '77.3');
    await user.selectOptions(screen.getByLabelText('Category'), 'cat-1');
    await user.type(
      screen.getByLabelText('Description'),
      'Deep pothole at the crossing.',
    );
    await user.click(screen.getByRole('radio', { name: 'High' }));
    mockedClient().post.mockResolvedValue({ data: createdReport });
    await user.click(screen.getByRole('button', { name: 'Submit report' }));

    expect(await screen.findByRole('heading', { name: 'Report details' })).toBeInTheDocument();
    expect(mockedClient().post).toHaveBeenCalledWith('/api/v1/reports', {
      category_id: 'cat-1',
      description: 'Deep pothole at the crossing.',
      latitude: 28.6139,
      longitude: 77.3,
      severity: 'high',
    });
  });
});
