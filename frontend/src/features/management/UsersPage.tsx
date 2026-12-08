import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Pencil, Plus, UserX } from 'lucide-react';
import { api } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import type { UserProfile } from '../../types/api';
import {
  Badge,
  Button,
  ConfirmDialog,
  DataTable,
  EmptyState,
  ErrorBanner,
  Field,
  IconButton,
  Input,
  LoadingState,
  Modal,
  PageHeader,
  Panel,
  SearchInput,
  Select,
  StatusBadge,
  Toolbar,
  useToast,
  type Column,
} from '../../components/ui';

export const UsersPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { user: currentUser } = useAuthStore();
  const { showToast } = useToast();

  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('');

  // Create modal state
  const [createOpen, setCreateOpen] = useState(false);
  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('Kognivara@2026');
  const [jobTitle, setJobTitle] = useState('');
  const [roleName, setRoleName] = useState('employee');
  const [departmentId, setDepartmentId] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  // Edit modal state
  const [editingUser, setEditingUser] = useState<UserProfile | null>(null);
  const [editName, setEditName] = useState('');
  const [editTitle, setEditTitle] = useState('');
  const [editRole, setEditRole] = useState('employee');
  const [editDeptId, setEditDeptId] = useState('');
  const [editActive, setEditActive] = useState(true);
  const [editError, setEditError] = useState<string | null>(null);

  const [confirmUser, setConfirmUser] = useState<UserProfile | null>(null);

  const { data: users = [], isLoading, error } = useQuery({
    queryKey: ['users'],
    queryFn: api.listUsers,
  });

  const { data: departments = [] } = useQuery({
    queryKey: ['departments'],
    queryFn: api.listDepartments,
  });

  const filteredUsers = useMemo(() => {
    const q = search.trim().toLowerCase();
    return users.filter((u) => {
      if (roleFilter && u.role !== roleFilter) return false;
      if (
        q &&
        !u.full_name.toLowerCase().includes(q) &&
        !u.email.toLowerCase().includes(q) &&
        !(u.job_title || '').toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [users, search, roleFilter]);

  const createMutation = useMutation({
    mutationFn: () =>
      api.createUser({
        email: email.trim(),
        full_name: fullName.trim(),
        password,
        job_title: jobTitle.trim() || undefined,
        role_name: roleName,
        department_ids: departmentId ? [departmentId] : [],
        admin_department_ids: roleName === 'department_admin' && departmentId ? [departmentId] : [],
      }),
    onSuccess: (created) => {
      setCreateOpen(false);
      setEmail('');
      setFullName('');
      setJobTitle('');
      setFormError(null);
      queryClient.invalidateQueries({ queryKey: ['users'] });
      showToast(`Created account for ${created.full_name}`, 'success');
    },
    onError: (err: Error) => setFormError(err.message),
  });

  const updateMutation = useMutation({
    mutationFn: () => {
      if (!editingUser) throw new Error('No user selected');
      return api.updateUser(editingUser.id, {
        full_name: editName.trim(),
        job_title: editTitle.trim() || null,
        role_name: editRole,
        is_active: editActive,
        department_ids: editDeptId ? [editDeptId] : [],
        admin_department_ids: editRole === 'department_admin' && editDeptId ? [editDeptId] : [],
      });
    },
    onSuccess: (updated) => {
      setEditingUser(null);
      setEditError(null);
      queryClient.invalidateQueries({ queryKey: ['users'] });
      showToast(`Updated ${updated.full_name}`, 'success');
    },
    onError: (err: Error) => setEditError(err.message),
  });

  const deactivateMutation = useMutation({
    mutationFn: (id: string) => api.deactivateUser(id),
    onSuccess: () => {
      setConfirmUser(null);
      queryClient.invalidateQueries({ queryKey: ['users'] });
      showToast('User deactivated', 'info');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const openEdit = (u: UserProfile) => {
    setEditingUser(u);
    setEditName(u.full_name);
    setEditTitle(u.job_title || '');
    setEditRole(u.role);
    setEditDeptId(u.departments[0]?.department_id || '');
    setEditActive(u.is_active);
    setEditError(null);
  };

  const columns: Column<UserProfile>[] = [
    {
      key: 'name',
      header: 'Member',
      render: (u) => (
        <div>
          <div className="font-medium text-[var(--ink)]">{u.full_name}</div>
          <div className="text-[11px] text-[var(--ink-3)]">{u.job_title || u.email}</div>
        </div>
      ),
    },
    {
      key: 'email',
      header: 'Email',
      hideBelow: 'sm',
      render: (u) => <span className="mono text-[11px]">{u.email}</span>,
    },
    {
      key: 'role',
      header: 'Role',
      render: (u) => <Badge tone={u.role === 'super_admin' ? 'intel' : 'neutral'}>{u.role_display_name}</Badge>,
    },
    {
      key: 'depts',
      header: 'Departments',
      hideBelow: 'md',
      render: (u) => (
        <div className="flex flex-wrap gap-1">
          {u.departments.length === 0 ? (
            <span className="text-[var(--ink-3)]">Organization-wide</span>
          ) : (
            u.departments.map((d) => (
              <span key={d.department_id} className="tag mono">
                {d.department_code}
              </span>
            ))
          )}
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (u) => (
        <StatusBadge
          status={u.is_active ? 'active' : 'archived'}
          label={u.is_active ? 'Active' : 'Inactive'}
        />
      ),
    },
    {
      key: 'actions',
      header: '',
      headerClassName: 'text-right',
      className: 'text-right',
      render: (u) => (
        <div className="inline-flex items-center gap-0.5">
          {currentUser?.role === 'super_admin' && (
            <IconButton label={`Edit ${u.full_name}`} size="sm" onClick={() => openEdit(u)}>
              <Pencil className="h-3.5 w-3.5" />
            </IconButton>
          )}
          {currentUser?.role === 'super_admin' && u.id !== currentUser.id && u.is_active && (
            <IconButton
              label={`Deactivate ${u.full_name}`}
              size="sm"
              onClick={() => setConfirmUser(u)}
              className="hover:text-[var(--danger)]"
            >
              <UserX className="h-3.5 w-3.5" />
            </IconButton>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Management"
        title="Users"
        description="Manage organizational accounts, assign roles, and configure department access scopes."
        actions={
          <Button
            variant="primary"
            onClick={() => {
              setFormError(null);
              setCreateOpen(true);
            }}
          >
            <Plus className="h-3.5 w-3.5" />
            Add user
          </Button>
        }
      />

      {error && <ErrorBanner message="Unable to load user directory." />}

      <Panel bodyClassName="p-0">
        <Toolbar>
          <SearchInput
            value={search}
            onChange={setSearch}
            placeholder="Filter by name, email, or job title…"
            className="min-w-[200px] flex-1 max-w-sm"
          />
          <Select
            aria-label="Filter by role"
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value)}
            className="w-44"
          >
            <option value="">All roles</option>
            <option value="super_admin">Super Admin</option>
            <option value="department_admin">Department Admin</option>
            <option value="employee">Employee</option>
          </Select>
        </Toolbar>

        {isLoading ? (
          <div className="p-5">
            <LoadingState label="Loading user directory…" rows={4} />
          </div>
        ) : (
          <DataTable
            columns={columns}
            rows={filteredUsers}
            rowKey={(u) => u.id}
            empty={
              <EmptyState
                title="No matching users"
                description="Try adjusting your search or role filter."
              />
            }
          />
        )}
      </Panel>

      {/* Create User Modal */}
      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Add organization user"
        description="Provision a new member with role and department scope."
        width="max-w-lg"
        footer={
          <>
            <Button variant="quiet" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              disabled={!email.trim() || !fullName.trim()}
              loading={createMutation.isPending}
              onClick={() => createMutation.mutate()}
            >
              Create account
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          {formError && <ErrorBanner message={formError} />}
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Full name" required>
              <Input value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Jane Doe" />
            </Field>
            <Field label="Email" required>
              <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="jane@kognivara.org" />
            </Field>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Job title">
              <Input value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} placeholder="Policy Analyst" />
            </Field>
            <Field label="Temporary password" required>
              <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
            </Field>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Role">
              <Select value={roleName} onChange={(e) => setRoleName(e.target.value)}>
                <option value="employee">Employee</option>
                <option value="department_admin">Department Admin</option>
                {currentUser?.role === 'super_admin' && <option value="super_admin">Super Admin</option>}
              </Select>
            </Field>
            <Field label="Department">
              <Select value={departmentId} onChange={(e) => setDepartmentId(e.target.value)}>
                <option value="">Select department…</option>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
        </div>
      </Modal>

      {/* Edit User Modal */}
      <Modal
        open={Boolean(editingUser)}
        onClose={() => setEditingUser(null)}
        title="Edit user"
        description={editingUser?.email}
        width="max-w-lg"
        footer={
          <>
            <Button variant="quiet" onClick={() => setEditingUser(null)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              disabled={!editName.trim()}
              loading={updateMutation.isPending}
              onClick={() => updateMutation.mutate()}
            >
              Save changes
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          {editError && <ErrorBanner message={editError} />}
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Full name" required>
              <Input value={editName} onChange={(e) => setEditName(e.target.value)} />
            </Field>
            <Field label="Job title">
              <Input value={editTitle} onChange={(e) => setEditTitle(e.target.value)} />
            </Field>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Role">
              <Select value={editRole} onChange={(e) => setEditRole(e.target.value)}>
                <option value="employee">Employee</option>
                <option value="department_admin">Department Admin</option>
                <option value="super_admin">Super Admin</option>
              </Select>
            </Field>
            <Field label="Department">
              <Select value={editDeptId} onChange={(e) => setEditDeptId(e.target.value)}>
                <option value="">None / Organization-wide</option>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          <Field label="Account status">
            <Select value={editActive ? 'active' : 'inactive'} onChange={(e) => setEditActive(e.target.value === 'active')}>
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </Select>
          </Field>
        </div>
      </Modal>

      <ConfirmDialog
        open={Boolean(confirmUser)}
        onClose={() => setConfirmUser(null)}
        onConfirm={() => confirmUser && deactivateMutation.mutate(confirmUser.id)}
        title="Deactivate user?"
        description={`Revoke active workspace access for ${confirmUser?.full_name} (${confirmUser?.email})?`}
        confirmLabel="Deactivate"
        destructive
        loading={deactivateMutation.isPending}
      />
    </div>
  );
};
