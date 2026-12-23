import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  axiosError,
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

describe('RegisterPage', () => {
  beforeEach(() => {
    resetMocks();
    mockGuest();
  });

  it('shows validation errors for an empty form', async () => {
    const user = userEvent.setup();
    renderApp(['/register']);
    await screen.findByRole('heading', { name: 'Create account' });

    await user.click(screen.getByRole('button', { name: 'Create account' }));

    expect(
      await screen.findByText('Enter your full name (at least 2 characters).'),
    ).toBeInTheDocument();
    expect(screen.getByText('Email is required.')).toBeInTheDocument();
    expect(screen.getByText('Use at least 8 characters.')).toBeInTheDocument();
    expect(screen.getByText('Confirm your password.')).toBeInTheDocument();
    expect(mockedClient().post).not.toHaveBeenCalled();
  });

  it('validates the email format and matching passwords', async () => {
    const user = userEvent.setup();
    renderApp(['/register']);
    await screen.findByRole('heading', { name: 'Create account' });

    await user.type(screen.getByLabelText('Full name'), 'Jane Doe');
    await user.type(screen.getByLabelText('Email'), 'bad-email');
    await user.type(screen.getByLabelText('Password'), 'secret-password');
    await user.type(screen.getByLabelText('Confirm password'), 'other-password');
    await user.click(screen.getByRole('button', { name: 'Create account' }));

    expect(await screen.findByText('Enter a valid email address.')).toBeInTheDocument();
    expect(screen.getByText('Passwords do not match.')).toBeInTheDocument();
    expect(mockedClient().post).not.toHaveBeenCalled();
  });

  it('shows the duplicate email error from the server', async () => {
    const user = userEvent.setup();
    mockedClient().post.mockRejectedValue(
      axiosError(409, 'An account with this email already exists.'),
    );
    renderApp(['/register']);
    await screen.findByRole('heading', { name: 'Create account' });

    await user.type(screen.getByLabelText('Full name'), 'Jane Doe');
    await user.type(screen.getByLabelText('Email'), 'taken@example.com');
    await user.type(screen.getByLabelText('Password'), 'secret-password');
    await user.type(screen.getByLabelText('Confirm password'), 'secret-password');
    await user.click(screen.getByRole('button', { name: 'Create account' }));

    expect(
      await screen.findByText('An account with this email already exists.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Create account' })).toBeInTheDocument();
  });

  it('registers the user and opens the dashboard', async () => {
    const user = userEvent.setup();
    mockedClient().post.mockResolvedValue({ data: testUser });
    renderApp(['/register']);
    await screen.findByRole('heading', { name: 'Create account' });

    await user.type(screen.getByLabelText('Full name'), 'Test User');
    await user.type(screen.getByLabelText('Email'), 'test@example.com');
    await user.type(screen.getByLabelText('Password'), 'secret-password');
    await user.type(screen.getByLabelText('Confirm password'), 'secret-password');
    await user.click(screen.getByRole('button', { name: 'Create account' }));

    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument();
    expect(mockedClient().post).toHaveBeenCalledWith('/api/v1/auth/register', {
      full_name: 'Test User',
      email: 'test@example.com',
      password: 'secret-password',
    });
  });
});
