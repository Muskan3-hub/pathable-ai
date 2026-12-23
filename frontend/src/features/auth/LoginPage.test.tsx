import { screen, waitFor } from '@testing-library/react';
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

describe('LoginPage', () => {
  beforeEach(() => {
    resetMocks();
    mockGuest();
  });

  it('redirects a protected route to the login page when not authenticated', async () => {
    renderApp(['/']);

    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Dashboard' })).not.toBeInTheDocument();
  });

  it('shows validation errors for empty fields', async () => {
    const user = userEvent.setup();
    renderApp(['/login']);
    await screen.findByRole('heading', { name: 'Log in' });

    await user.click(screen.getByRole('button', { name: 'Log in' }));

    expect(await screen.findByText('Email is required.')).toBeInTheDocument();
    expect(screen.getByText('Password is required.')).toBeInTheDocument();
    expect(mockedClient().post).not.toHaveBeenCalled();
  });

  it('shows a validation error for a bad email address', async () => {
    const user = userEvent.setup();
    renderApp(['/login']);
    await screen.findByRole('heading', { name: 'Log in' });

    await user.type(screen.getByLabelText('Email'), 'not-an-email');
    await user.type(screen.getByLabelText('Password'), 'secret-password');
    await user.click(screen.getByRole('button', { name: 'Log in' }));

    expect(await screen.findByText('Enter a valid email address.')).toBeInTheDocument();
    expect(mockedClient().post).not.toHaveBeenCalled();
  });

  it('shows the server error for wrong credentials', async () => {
    const user = userEvent.setup();
    mockedClient().post.mockRejectedValue(
      axiosError(401, 'Invalid email or password.'),
    );
    renderApp(['/login']);
    await screen.findByRole('heading', { name: 'Log in' });

    await user.type(screen.getByLabelText('Email'), 'test@example.com');
    await user.type(screen.getByLabelText('Password'), 'wrong-password');
    await user.click(screen.getByRole('button', { name: 'Log in' }));

    expect(await screen.findByText('Invalid email or password.')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Log in' })).toBeInTheDocument();
  });

  it('shows a loading state while logging in', async () => {
    const user = userEvent.setup();
    mockedClient().post.mockImplementation(() => new Promise(() => {}));
    renderApp(['/login']);
    await screen.findByRole('heading', { name: 'Log in' });

    await user.type(screen.getByLabelText('Email'), 'test@example.com');
    await user.type(screen.getByLabelText('Password'), 'secret-password');
    await user.click(screen.getByRole('button', { name: 'Log in' }));

    const button = await screen.findByRole('button', { name: 'Logging in…' });
    expect(button).toBeDisabled();
  });

  it('logs in and opens the dashboard', async () => {
    const user = userEvent.setup();
    mockedClient().post.mockResolvedValue({ data: testUser });
    renderApp(['/login']);
    await screen.findByRole('heading', { name: 'Log in' });

    await user.type(screen.getByLabelText('Email'), 'test@example.com');
    await user.type(screen.getByLabelText('Password'), 'secret-password');
    await user.click(screen.getByRole('button', { name: 'Log in' }));

    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument();
    await waitFor(() => {
      expect(mockedClient().post).toHaveBeenCalledWith('/api/v1/auth/login', {
        email: 'test@example.com',
        password: 'secret-password',
      });
    });
  });
});
