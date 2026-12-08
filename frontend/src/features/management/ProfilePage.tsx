import React, { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { ShieldCheck } from 'lucide-react';
import { api } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import {
  Badge,
  Button,
  ErrorBanner,
  Field,
  Input,
  PageHeader,
  Panel,
  useToast,
} from '../../components/ui';

export const ProfilePage: React.FC = () => {
  const { user, setUser } = useAuthStore();
  const { showToast } = useToast();

  const [fullName, setFullName] = useState(user?.full_name || '');
  const [jobTitle, setJobTitle] = useState(user?.job_title || '');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const updateMutation = useMutation({
    mutationFn: () =>
      api.updateMe({
        full_name: fullName.trim(),
        job_title: jobTitle.trim() || null,
        ...(newPassword ? { current_password: currentPassword, new_password: newPassword } : {}),
      }),
    onSuccess: (updated) => {
      setUser(updated);
      setCurrentPassword('');
      setNewPassword('');
      setErrorMsg(null);
      showToast('Profile saved', 'success');
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  return (
    <div className="max-w-3xl space-y-5">
      <PageHeader
        eyebrow="Account"
        title="Profile & Security"
        description="Manage your display identity, rotate your password, and verify assigned workspace permissions."
      />

      <Panel title="Identity & password" subtitle="Changes take effect immediately across your active session">
        <div className="space-y-4 text-xs">
          {errorMsg && <ErrorBanner message={errorMsg} />}

          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Full name">
              <Input value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </Field>
            <Field label="Job title">
              <Input value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} />
            </Field>
          </div>

          <div className="grid gap-3 border-t border-[var(--line)] pt-4 sm:grid-cols-2">
            <Field label="Current password (if changing)">
              <Input
                type="password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
              />
            </Field>
            <Field label="New password">
              <Input
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
              />
            </Field>
          </div>

          <div className="flex justify-end">
            <Button
              variant="primary"
              disabled={!fullName.trim()}
              loading={updateMutation.isPending}
              onClick={() => updateMutation.mutate()}
            >
              Save changes
            </Button>
          </div>
        </div>
      </Panel>

      <Panel title="Access summary" subtitle="Assigned role and department memberships">
        <div className="space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-[var(--ink-3)]">Organizational email</span>
            <span className="mono font-medium text-[var(--ink)]">{user?.email}</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-[var(--ink-3)]">Assigned role</span>
            <Badge tone="accent">
              <ShieldCheck className="h-3 w-3" /> {user?.role_display_name}
            </Badge>
          </div>
          <div className="flex items-center justify-between gap-4">
            <span className="text-[var(--ink-3)]">Department scopes</span>
            <div className="flex flex-wrap justify-end gap-1">
              {user?.departments.length ? (
                user.departments.map((d) => (
                  <span key={d.department_id} className="tag mono">
                    {d.department_name} ({d.department_code})
                  </span>
                ))
              ) : (
                <span className="text-[var(--ink-3)]">Organization-wide</span>
              )}
            </div>
          </div>
        </div>
      </Panel>
    </div>
  );
};
