import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  mockAuthenticated,
  mockedClient,
  renderApp,
  resetMocks,
} from '../test/utils';

vi.mock('../lib/api/client', () => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}));

describe('App', () => {
  beforeEach(() => {
    resetMocks();
    mockAuthenticated();
  });

  it('renders the branded layout for a signed-in user', async () => {
    renderApp();

    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument();
    expect(screen.getByText('PathAble AI')).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'Main navigation' })).toBeInTheDocument();
    expect(screen.getByText('Test User')).toBeInTheDocument();
  });

  it('opens and closes the navigation drawer', async () => {
    const user = userEvent.setup();
    renderApp();
    await screen.findByRole('heading', { name: 'Dashboard' });

    const openButton = screen.getByRole('button', { name: 'Open navigation' });
    expect(openButton).toHaveAttribute('aria-expanded', 'false');

    await user.click(openButton);
    expect(openButton).toHaveAttribute('aria-expanded', 'true');

    await user.click(screen.getByRole('button', { name: 'Close navigation' }));
    expect(openButton).toHaveAttribute('aria-expanded', 'false');
  });

  it('logs out, clears the session and returns to the login page', async () => {
    const user = userEvent.setup();
    mockedClient().post.mockResolvedValue({ data: undefined });
    renderApp();
    await screen.findByRole('heading', { name: 'Dashboard' });

    await user.click(screen.getByRole('button', { name: 'Log out' }));

    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument();
    expect(mockedClient().post).toHaveBeenCalledWith('/api/v1/auth/logout');
  });
});
