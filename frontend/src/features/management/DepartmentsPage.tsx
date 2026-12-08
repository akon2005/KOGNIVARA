import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Building2, Pencil, Plus, Trash2 } from 'lucide-react';
import { api } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import type { Department } from '../../types/api';
import {
  Button,
  ConfirmDialog,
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
  useToast,
} from '../../components/ui';

export const DepartmentsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { user } = useAuthStore();
  const { showToast } = useToast();

  const [search, setSearch] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [name, setName] = useState('');
  const [code, setCode] = useState('');
  const [description, setDescription] = useState('');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [editingDept, setEditingDept] = useState<Department | null>(null);
  const [editName, setEditName] = useState('');
  const [editDesc, setEditDesc] = useState('');
  const [editError, setEditError] = useState<string | null>(null);

  const [confirmDept, setConfirmDept] = useState<Department | null>(null);

  const { data: departments = [], isLoading, error } = useQuery({
    queryKey: ['departments'],
    queryFn: api.listDepartments,
  });

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return departments;
    return departments.filter(
      (d) =>
        d.name.toLowerCase().includes(q) ||
        d.code.toLowerCase().includes(q) ||
        (d.description || '').toLowerCase().includes(q),
    );
  }, [departments, search]);

  const createMutation = useMutation({
    mutationFn: () =>
      api.createDepartment({
        name: name.trim(),
        code: code.trim().toUpperCase(),
        description: description.trim() || undefined,
      }),
    onSuccess: (created) => {
      setCreateOpen(false);
      setName('');
      setCode('');
      setDescription('');
      setErrorMsg(null);
      queryClient.invalidateQueries({ queryKey: ['departments'] });
      showToast(`Created department ${created.name}`, 'success');
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const updateMutation = useMutation({
    mutationFn: () => {
      if (!editingDept) throw new Error('No department selected');
      return api.updateDepartment(editingDept.id, {
        name: editName.trim(),
        description: editDesc.trim() || null,
      });
    },
    onSuccess: (updated) => {
      setEditingDept(null);
      setEditError(null);
      queryClient.invalidateQueries({ queryKey: ['departments'] });
      showToast(`Updated ${updated.name}`, 'success');
    },
    onError: (err: Error) => setEditError(err.message),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteDepartment(id),
    onSuccess: () => {
      setConfirmDept(null);
      queryClient.invalidateQueries({ queryKey: ['departments'] });
      showToast('Department deactivated', 'info');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const openEdit = (d: Department) => {
    setEditingDept(d);
    setEditName(d.name);
    setEditDesc(d.description || '');
    setEditError(null);
  };

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Management"
        title="Departments"
        description="Manage organizational knowledge boundaries, membership counts, and department metadata."
        actions={
          user?.role === 'super_admin' ? (
            <Button
              variant="primary"
              onClick={() => {
                setErrorMsg(null);
                setCreateOpen(true);
              }}
            >
              <Plus className="h-3.5 w-3.5" />
              New department
            </Button>
          ) : undefined
        }
      />

      <SearchInput
        value={search}
        onChange={setSearch}
        placeholder="Filter departments by name, code, or scope…"
        className="max-w-sm"
      />

      {error && <ErrorBanner message="Unable to load departments." />}

      {isLoading ? (
        <LoadingState label="Loading departments…" rows={3} />
      ) : filtered.length === 0 ? (
        <Panel>
          <EmptyState
            icon={<Building2 className="h-5 w-5" />}
            title="No matching departments"
            description="Adjust your search query or create a new department."
          />
        </Panel>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {filtered.map((d) => (
            <Panel key={d.id}>
              <div className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-[var(--line)] bg-[var(--surface-2)] text-[var(--ink-2)]">
                      <Building2 className="h-4 w-4" />
                    </div>
                    <h2 className="truncate text-sm font-semibold text-[var(--ink)]">{d.name}</h2>
                  </div>
                  <span className="tag mono shrink-0">{d.code}</span>
                </div>
                <p className="min-h-[34px] text-xs leading-relaxed text-[var(--ink-2)]">
                  {d.description || 'No description provided.'}
                </p>
                <div className="flex items-center justify-between border-t border-[var(--line)] pt-2.5 text-xs text-[var(--ink-3)]">
                  <span>
                    <strong className="mono text-[var(--ink)]">{d.member_count}</strong> members ·{' '}
                    <strong className="mono text-[var(--ink)]">{d.document_count}</strong> documents
                  </span>
                  {user?.role === 'super_admin' && (
                    <div className="flex items-center gap-0.5">
                      <IconButton label={`Edit ${d.name}`} size="sm" onClick={() => openEdit(d)}>
                        <Pencil className="h-3.5 w-3.5" />
                      </IconButton>
                      <IconButton
                        label={`Delete ${d.name}`}
                        size="sm"
                        onClick={() => setConfirmDept(d)}
                        className="hover:text-[var(--danger)]"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </IconButton>
                    </div>
                  )}
                </div>
              </div>
            </Panel>
          ))}
        </div>
      )}

      {/* Create Modal */}
      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Create department"
        description="Define a new department boundary and access scope."
        footer={
          <>
            <Button variant="quiet" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              disabled={!name.trim() || !code.trim()}
              loading={createMutation.isPending}
              onClick={() => createMutation.mutate()}
            >
              Create department
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          {errorMsg && <ErrorBanner message={errorMsg} />}
          <Field label="Department name" required>
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Legal & Compliance" />
          </Field>
          <Field label="Department code" required>
            <Input value={code} onChange={(e) => setCode(e.target.value)} placeholder="LEGAL" />
          </Field>
          <Field label="Description">
            <Input value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Scope & governance…" />
          </Field>
        </div>
      </Modal>

      {/* Edit Modal */}
      <Modal
        open={Boolean(editingDept)}
        onClose={() => setEditingDept(null)}
        title="Edit department"
        description={editingDept?.code}
        footer={
          <>
            <Button variant="quiet" onClick={() => setEditingDept(null)}>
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
          <Field label="Department name" required>
            <Input value={editName} onChange={(e) => setEditName(e.target.value)} />
          </Field>
          <Field label="Description">
            <Input value={editDesc} onChange={(e) => setEditDesc(e.target.value)} />
          </Field>
        </div>
      </Modal>

      <ConfirmDialog
        open={Boolean(confirmDept)}
        onClose={() => setConfirmDept(null)}
        onConfirm={() => confirmDept && deleteMutation.mutate(confirmDept.id)}
        title="Delete department?"
        description={`Deactivate department "${confirmDept?.name}" (${confirmDept?.code})?`}
        confirmLabel="Delete"
        destructive
        loading={deleteMutation.isPending}
      />
    </div>
  );
};
