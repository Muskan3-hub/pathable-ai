import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { Alert } from '../../components/Alert';
import { FormField } from '../../components/FormField';
import {
  deleteAccountRequest,
  getApiErrorMessage,
  updateProfileRequest,
} from '../auth/api';
import { useAuth } from '../auth/AuthContext';

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function ProfilePage() {
  const { user, setUser, setNotice } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState(user?.full_name ?? '');
  const [email, setEmail] = useState(user?.email ?? '');
  const [profileErrors, setProfileErrors] = useState<{ fullName?: string; email?: string }>({});
  const [profileError, setProfileError] = useState<string | null>(null);
  const [profileSuccess, setProfileSuccess] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [deletePassword, setDeletePassword] = useState('');
  const [deleteConfirmed, setDeleteConfirmed] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  if (!user) {
    return null;
  }
  const currentUser = user;

  const memberSince = new Date(currentUser.created_at).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  });

  async function handleProfileSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setProfileError(null);
    setProfileSuccess(null);

    const errors: { fullName?: string; email?: string } = {};
    if (fullName.trim().length < 2) {
      errors.fullName = 'Enter your full name (at least 2 characters).';
    }
    if (!EMAIL_PATTERN.test(email.trim())) {
      errors.email = 'Enter a valid email address.';
    }
    setProfileErrors(errors);
    if (Object.keys(errors).length > 0) {
      return;
    }

    const payload: { full_name?: string; email?: string } = {};
    if (fullName.trim() !== currentUser.full_name) {
      payload.full_name = fullName.trim();
    }
    if (email.trim().toLowerCase() !== currentUser.email) {
      payload.email = email.trim();
    }
    if (Object.keys(payload).length === 0) {
      setProfileSuccess('Profile is already up to date.');
      return;
    }

    setSaving(true);
    try {
      const updated = await updateProfileRequest(payload);
      setUser(updated);
      setFullName(updated.full_name);
      setEmail(updated.email);
      setProfileSuccess('Profile updated.');
    } catch (error) {
      setProfileError(getApiErrorMessage(error, 'Could not update the profile. Try again.'));
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setDeleteError(null);
    if (!deleteConfirmed) {
      setDeleteError('Confirm that you understand this action.');
      return;
    }
    if (!deletePassword) {
      setDeleteError('Enter your password to delete the account.');
      return;
    }
    setDeleting(true);
    try {
      await deleteAccountRequest(deletePassword);
      setNotice('Your account has been deleted.');
      setUser(null);
      navigate('/login', { replace: true });
    } catch (error) {
      setDeleteError(getApiErrorMessage(error, 'Could not delete the account. Try again.'));
      setDeleting(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Profile</h1>
        <p className="mt-1 text-sm text-slate-600">
          Manage your account details and security.
        </p>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <h2 className="text-base font-semibold text-slate-900">Account details</h2>
        <p className="mt-0.5 text-xs text-slate-500">Member since {memberSince}</p>

        <form onSubmit={(event) => void handleProfileSubmit(event)} noValidate className="mt-5 space-y-4">
          {profileSuccess && <Alert tone="success">{profileSuccess}</Alert>}
          {profileError && <Alert>{profileError}</Alert>}

          <FormField
            label="Full name"
            type="text"
            name="full_name"
            autoComplete="name"
            value={fullName}
            onChange={(event) => setFullName(event.target.value)}
            error={profileErrors.fullName}
          />
          <FormField
            label="Email"
            type="email"
            name="email"
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            error={profileErrors.email}
          />

          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-sky-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-600 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {saving ? 'Saving…' : 'Save changes'}
          </button>
        </form>
      </section>

      <section className="rounded-xl border border-red-200 bg-white p-5 shadow-sm sm:p-6">
        <h2 className="text-base font-semibold text-red-700">Delete account</h2>
        <p className="mt-1 text-sm text-slate-600">
          Your profile is anonymized and deactivated. Your reports and key
          verifications stay so other people keep the map history. Your votes and
          personal details are removed. This action cannot be undone.
        </p>

        <form onSubmit={(event) => void handleDelete(event)} noValidate className="mt-5 space-y-4">
          {deleteError && <Alert>{deleteError}</Alert>}

          <FormField
            label="Confirm your password"
            type="password"
            name="delete_password"
            autoComplete="current-password"
            value={deletePassword}
            onChange={(event) => setDeletePassword(event.target.value)}
          />

          <label className="flex items-start gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={deleteConfirmed}
              onChange={(event) => setDeleteConfirmed(event.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-slate-300 text-red-600 focus:ring-red-500"
            />
            <span>I understand that my account will be deactivated permanently.</span>
          </label>

          <button
            type="submit"
            disabled={deleting}
            className="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-red-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-600 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {deleting ? 'Deleting…' : 'Delete account'}
          </button>
        </form>
      </section>
    </div>
  );
}
