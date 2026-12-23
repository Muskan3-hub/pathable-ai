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

vi.mock('../../lib/api/client', () => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}));

describe('ProfilePage', () => {
  beforeEach(() => {
    resetMocks();
  });

  it('redirects to login when the profile is opened without a session', async () => {
    mockGuest();
    renderApp(['/profile']);

    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument();
  });

  it('shows the profile details and saves a new full name', async () => {
    const user = userEvent.setup();
    mockAuthenticated();
    mockedClient().patch.mockResolvedValue({
      data: { ...testUser, full_name: 'Updated Name' },
    });
    renderApp(['/profile']);
    await screen.findByRole('heading', { name: 'Profile' });

    const nameInput = screen.getByLabelText('Full name');
    expect(nameInput).toHaveValue('Test User');
    expect(screen.getByLabelText('Email')).toHaveValue('test@example.com');

    await user.clear(nameInput);
    await user.type(nameInput, 'Updated Name');
    await user.click(screen.getByRole('button', { name: 'Save changes' }));

    expect(await screen.findByText('Profile updated.')).toBeInTheDocument();
    expect(mockedClient().patch).toHaveBeenCalledWith('/api/v1/users/me', {
      full_name: 'Updated Name',
    });
    expect(screen.getByText('Updated Name', { selector: 'p' })).toBeInTheDocument();
  });

  it('shows the server error when the update fails', async () => {
    const user = userEvent.setup();
    mockAuthenticated();
    mockedClient().patch.mockRejectedValue(
      axiosError(409, 'An account with this email already exists.'),
    );
    renderApp(['/profile']);
    await screen.findByRole('heading', { name: 'Profile' });

    const emailInput = screen.getByLabelText('Email');
    await user.clear(emailInput);
    await user.type(emailInput, 'taken@example.com');
    await user.click(screen.getByRole('button', { name: 'Save changes' }));

    expect(
      await screen.findByText('An account with this email already exists.'),
    ).toBeInTheDocument();
  });

  it('validates the profile form', async () => {
    const user = userEvent.setup();
    mockAuthenticated();
    renderApp(['/profile']);
    await screen.findByRole('heading', { name: 'Profile' });

    await user.clear(screen.getByLabelText('Full name'));
    await user.type(screen.getByLabelText('Full name'), 'A');
    await user.clear(screen.getByLabelText('Email'));
    await user.type(screen.getByLabelText('Email'), 'bad-email');
    await user.click(screen.getByRole('button', { name: 'Save changes' }));

    expect(
      await screen.findByText('Enter your full name (at least 2 characters).'),
    ).toBeInTheDocument();
    expect(screen.getByText('Enter a valid email address.')).toBeInTheDocument();
    expect(mockedClient().patch).not.toHaveBeenCalled();
  });

  it('requires the confirmation checkbox before deletion', async () => {
    const user = userEvent.setup();
    mockAuthenticated();
    renderApp(['/profile']);
    await screen.findByRole('heading', { name: 'Profile' });

    await user.type(screen.getByLabelText('Confirm your password'), 'secret-password');
    await user.click(screen.getByRole('button', { name: 'Delete account' }));

    expect(
      await screen.findByText('Confirm that you understand this action.'),
    ).toBeInTheDocument();
    expect(mockedClient().delete).not.toHaveBeenCalled();
  });

  it('shows the server error when the delete password is wrong', async () => {
    const user = userEvent.setup();
    mockAuthenticated();
    mockedClient().delete.mockRejectedValue(axiosError(400, 'Password is incorrect.'));
    renderApp(['/profile']);
    await screen.findByRole('heading', { name: 'Profile' });

    await user.type(screen.getByLabelText('Confirm your password'), 'wrong-password');
    await user.click(screen.getByRole('checkbox'));
    await user.click(screen.getByRole('button', { name: 'Delete account' }));

    expect(await screen.findByText('Password is incorrect.')).toBeInTheDocument();
  });

  it('deletes the account and returns to the login page', async () => {
    const user = userEvent.setup();
    mockAuthenticated();
    mockedClient().delete.mockResolvedValue({ data: undefined });
    renderApp(['/profile']);
    await screen.findByRole('heading', { name: 'Profile' });

    await user.type(screen.getByLabelText('Confirm your password'), 'secret-password');
    await user.click(screen.getByRole('checkbox'));
    await user.click(screen.getByRole('button', { name: 'Delete account' }));

    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument();
    expect(screen.getByText('Your account has been deleted.')).toBeInTheDocument();
    await waitFor(() => {
      expect(mockedClient().delete).toHaveBeenCalledWith('/api/v1/users/me', {
        data: { password: 'secret-password' },
      });
    });
  });
});
