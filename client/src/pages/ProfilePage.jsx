import React, { useState, useEffect } from 'react';
import { getUserProfile } from '../services/api';
import PageSkeleton from '../components/common/PageSkeleton';
import ErrorMessage from '../components/common/ErrorMessage';

export default function ProfilePage() {
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    const fetchUser = async () => {
      setLoading(true);
      try {
        const data = await getUserProfile();
        setProfile(data);
      } catch (err) {
        setError(err?.message || 'Unable to load your profile.');
      } finally {
        setLoading(false);
      }
    };
    fetchUser();
  }, []);

  const getInitials = (name) => {
    if (!name) return 'U';
    return name
      .split(/\s+/)
      .map((part) => part[0])
      .join('')
      .slice(0, 2)
      .toUpperCase();
  };

  const formatDate = (dateStr) => {
    if (!dateStr || dateStr === 'Not available') return null;
    try {
      return new Date(dateStr).toLocaleDateString('en-US', {
        year: 'numeric',
        month: 'long',
        day: 'numeric',
      });
    } catch {
      return null;
    }
  };

  if (loading) {
    return (
      <div className="profile-page-container">
        <div style={{ padding: '5rem 0', display: 'flex', justifyContent: 'center' }}>
          <PageSkeleton cards={1} rows={4} />
        </div>
      </div>
    );
  }

  const displayName = profile?.name || 'Account';
  const displayEmail = profile?.email || null;
  const displayRole = profile?.role || 'User';
  const memberSince = formatDate(profile?.memberSince);

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="border-b border-slate-800/80 pb-4">
        <h1 className="text-2xl font-bold text-white sm:text-3xl">My profile</h1>
        <p className="mt-1 text-sm text-slate-400">
          Your account details.
        </p>
      </div>

      {error && <ErrorMessage title="Profile unavailable" message={error} />}

      <section className="max-w-3xl rounded-xl border border-slate-800 bg-slate-900 p-5 sm:p-6">
        <div className="flex flex-wrap items-center gap-4 border-b border-slate-800 pb-5">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-slate-800 text-lg font-semibold text-slate-200">
            {getInitials(displayName)}
          </div>
          <div className="min-w-0">
            <h2 className="truncate text-lg font-semibold text-white">{displayName}</h2>
            <p className="mt-1 break-all text-sm text-slate-400">
              {displayEmail || 'No email address added'}
            </p>
          </div>
          <p className="ml-auto text-sm text-slate-400">
            Role: <span className="text-slate-200">{displayRole}</span>
          </p>
        </div>

        <div className="pt-5">
          <h3 className="mb-4 text-sm font-medium text-slate-300">Account details</h3>
          <dl className="divide-y divide-slate-800">
            <div className="grid gap-1 py-3 sm:grid-cols-3 sm:gap-4">
              <dt className="text-sm text-slate-400">Display name</dt>
              <dd className="break-words text-sm text-slate-100 sm:col-span-2">{displayName}</dd>
            </div>
            <div className="grid gap-1 py-3 sm:grid-cols-3 sm:gap-4">
              <dt className="text-sm text-slate-400">Email address</dt>
              <dd className="break-all text-sm text-slate-100 sm:col-span-2">
                {displayEmail || 'Not set'}
              </dd>
            </div>
            {memberSince && (
              <div className="grid gap-1 py-3 sm:grid-cols-3 sm:gap-4">
                <dt className="text-sm text-slate-400">Member since</dt>
                <dd className="text-sm text-slate-100 sm:col-span-2">{memberSince}</dd>
              </div>
            )}
          </dl>
        </div>
      </section>
    </div>
  );
}
