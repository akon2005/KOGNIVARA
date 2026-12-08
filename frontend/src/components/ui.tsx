import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { createPortal } from 'react-dom';
import {
  AlertCircle,
  AlertTriangle,
  Check,
  CheckCircle2,
  ChevronDown,
  Info,
  LoaderCircle,
  X,
} from 'lucide-react';

export function cx(...values: Array<string | false | null | undefined>): string {
  return values.filter(Boolean).join(' ');
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—';
  return new Intl.NumberFormat('en-US').format(value);
}

export function formatBytes(bytes: number | null | undefined): string {
  if (!bytes) return '—';
  const units = ['B', 'KB', 'MB', 'GB'];
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / 1024 ** index).toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return '—';
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(new Date(value));
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—';
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(new Date(value));
}

export function relativeTime(value: string | null | undefined): string {
  if (!value) return '—';
  const delta = Date.now() - new Date(value).getTime();
  if (!Number.isFinite(delta)) return '—';
  const minutes = Math.round(delta / 60000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days}d ago`;
  return formatDate(value);
}

export function initials(name: string | null | undefined): string {
  if (!name) return 'KV';
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join('');
}

export function fileExtension(name: string | null | undefined): string {
  if (!name) return 'FILE';
  return name.split('.').pop()?.toUpperCase().slice(0, 4) || 'FILE';
}

export function BrandMark({
  size = 28,
  className,
}: {
  size?: number;
  className?: string;
  compact?: boolean;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      role="img"
      aria-label="KOGNIVARA mark"
    >
      <rect width="36" height="36" rx="8" fill="#13151A" />
      <rect x="0.75" y="0.75" width="34.5" height="34.5" rx="7.25" stroke="#272B35" strokeWidth="1.5" />
      <path
        d="M11 10.5v15M11 18l7.5-7.5M14.5 14.5L22.5 25.5"
        stroke="#F2F4F7"
        strokeWidth="2.1"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="24.5" cy="11.5" r="2.75" fill="var(--accent)" />
      <circle cx="24.5" cy="24.5" r="2.25" stroke="var(--accent-ink)" strokeWidth="1.75" />
    </svg>
  );
}

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'quiet' | 'danger';
  size?: 'sm' | 'md' | 'lg';
  loading?: boolean;
};

export function Button({
  variant = 'secondary',
  size = 'md',
  loading = false,
  className,
  children,
  disabled,
  ...props
}: ButtonProps) {
  return (
    <button
      {...props}
      disabled={disabled || loading}
      className={cx(
        'btn',
        variant === 'primary' && 'btn-primary',
        variant === 'quiet' && 'btn-quiet',
        variant === 'danger' && 'btn-danger',
        size === 'sm' && 'btn-sm',
        size === 'lg' && 'btn-lg',
        className,
      )}
    >
      {loading && <LoaderCircle className="h-3.5 w-3.5 spin" aria-hidden="true" />}
      {children}
    </button>
  );
}

export function IconButton({
  label,
  className,
  size = 'md',
  children,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { label: string; size?: 'sm' | 'md' }) {
  return (
    <button
      {...props}
      aria-label={label}
      title={label}
      className={cx('icon-btn', size === 'sm' && 'icon-btn-sm', className)}
    >
      {children}
    </button>
  );
}

export function Field({
  label,
  hint,
  error,
  required,
  children,
  className,
}: {
  label?: string;
  hint?: string;
  error?: string;
  required?: boolean;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <label className={cx('block min-w-0', className)}>
      {label && (
        <span className="field-label">
          {label}
          {required && <span className="ml-0.5 text-[var(--danger)]">*</span>}
        </span>
      )}
      {children}
      {error ? (
        <span className="mt-1 block text-[11px] text-[var(--danger)]">{error}</span>
      ) : hint ? (
        <span className="field-hint">{hint}</span>
      ) : null}
    </label>
  );
}

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => <input ref={ref} {...props} className={cx('field', className)} />,
);
Input.displayName = 'Input';

export const Select = React.forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(
  ({ className, children, ...props }, ref) => (
    <select ref={ref} {...props} className={cx('field appearance-none pr-8', className)}>
      {children}
    </select>
  ),
);
Select.displayName = 'Select';

export const Textarea = React.forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement>>(
  ({ className, ...props }, ref) => <textarea ref={ref} {...props} className={cx('field', className)} />,
);
Textarea.displayName = 'Textarea';

export function SearchInput({
  value,
  onChange,
  placeholder = 'Search…',
  className,
  ariaLabel = 'Search',
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  className?: string;
  ariaLabel?: string;
}) {
  return (
    <div className={cx('relative min-w-0', className)}>
      <svg
        className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--ink-3)]"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        aria-hidden="true"
      >
        <circle cx="11" cy="11" r="7" />
        <path d="m20 20-3.5-3.5" strokeLinecap="round" />
      </svg>
      <input
        aria-label={ariaLabel}
        className="field pl-8 pr-8"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        type="search"
      />
      {value && (
        <IconButton
          label="Clear search"
          size="sm"
          onClick={() => onChange('')}
          className="absolute right-1 top-1/2 -translate-y-1/2"
        >
          <X className="h-3 w-3" />
        </IconButton>
      )}
    </div>
  );
}

type BadgeTone = 'neutral' | 'accent' | 'intel' | 'success' | 'warning' | 'danger' | 'info';

export function Badge({
  tone = 'neutral',
  dot = false,
  className,
  children,
}: {
  tone?: BadgeTone;
  dot?: boolean;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <span
      className={cx(
        'badge',
        tone === 'accent' && 'badge-accent',
        tone === 'intel' && 'badge-intel',
        tone === 'success' && 'badge-success',
        tone === 'warning' && 'badge-warning',
        tone === 'danger' && 'badge-danger',
        tone === 'info' && 'badge-info',
        className,
      )}
    >
      {dot && <span className="badge-dot" aria-hidden="true" />}
      {children}
    </span>
  );
}

const STATUS_TONES: Record<string, BadgeTone> = {
  indexed: 'success',
  verified: 'success',
  sufficient: 'success',
  resolved: 'success',
  active: 'success',
  complete: 'success',
  ready: 'success',
  pending: 'warning',
  processing: 'info',
  partial: 'warning',
  acknowledged: 'warning',
  in_progress: 'warning',
  unverified: 'warning',
  open: 'warning',
  failed: 'danger',
  rejected: 'danger',
  insufficient: 'danger',
  conflicting: 'danger',
  restricted: 'danger',
  archived: 'neutral',
  dismissed: 'neutral',
  organization: 'intel',
  department: 'accent',
  high: 'danger',
  medium: 'warning',
  low: 'neutral',
};

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  return (
    <Badge tone={STATUS_TONES[status] || 'neutral'} dot>
      {label || status.replace(/_/g, ' ')}
    </Badge>
  );
}

export function Panel({
  title,
  subtitle,
  actions,
  children,
  className,
  bodyClassName,
  flat = false,
}: {
  title?: React.ReactNode;
  subtitle?: React.ReactNode;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  bodyClassName?: string;
  flat?: boolean;
}) {
  return (
    <section className={cx(flat ? 'panel-flat' : 'panel', 'min-w-0 overflow-hidden', className)}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--line)] px-4 py-3 sm:px-5">
          <div className="min-w-0">
            {title && <h2 className="text-[13.5px] font-semibold leading-tight tracking-[-0.01em] text-[var(--ink)]">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-[11.5px] leading-relaxed text-[var(--ink-3)]">{subtitle}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-1.5">{actions}</div>}
        </header>
      )}
      <div className={cx('min-w-0 p-4 sm:p-5', bodyClassName)}>{children}</div>
    </section>
  );
}

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
  children,
  className,
}: {
  eyebrow?: string;
  title: string;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  children?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cx('mb-5 flex flex-wrap items-end justify-between gap-4 border-b border-[var(--line)] pb-4', className)}>
      <div className="min-w-0 max-w-2xl">
        {eyebrow && <div className="mono-label mb-1">{eyebrow}</div>}
        <h1 className="text-[1.35rem] font-semibold leading-[1.2] tracking-[-0.025em] text-[var(--ink)] sm:text-[1.5rem]">
          {title}
        </h1>
        {description && <p className="mt-1.5 text-[13px] leading-relaxed text-[var(--ink-2)]">{description}</p>}
        {children}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Toggle({
  checked,
  onChange,
  disabled,
  label,
  description,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  disabled?: boolean;
  label: string;
  description?: string;
}) {
  return (
    <div className="flex items-center justify-between gap-4 rounded-[var(--radius-md)] border border-[var(--line)] bg-[var(--surface-2)]/60 px-3.5 py-2.5">
      <div className="min-w-0">
        <div className="text-xs font-medium text-[var(--ink)]">{label}</div>
        {description && <div className="mt-0.5 text-[11px] text-[var(--ink-3)]">{description}</div>}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={cx(
          'relative inline-flex h-5 w-9 shrink-0 items-center rounded-full border transition-colors',
          checked
            ? 'border-[var(--accent)] bg-[var(--accent)]'
            : 'border-[var(--line-strong)] bg-[var(--surface-1)]',
        )}
      >
        <span
          className={cx(
            'inline-block h-3.5 w-3.5 rounded-full bg-white shadow-sm transition-transform',
            checked ? 'translate-x-[17px]' : 'translate-x-[2px]',
          )}
        />
      </button>
    </div>
  );
}

export function LoadingState({ label = 'Loading intelligence…', rows = 4 }: { label?: string; rows?: number }) {
  return (
    <div className="space-y-3" role="status" aria-live="polite">
      <div className="flex items-center gap-2 text-xs text-[var(--ink-3)]">
        <LoaderCircle className="h-3.5 w-3.5 spin" />
        {label}
      </div>
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="panel p-4">
          <div className="skeleton mb-3 h-3 w-1/3" />
          <div className="skeleton mb-2 h-2.5 w-full" />
          <div className="skeleton h-2.5 w-2/3" />
        </div>
      ))}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx('skeleton', className)} aria-hidden="true" />;
}

export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
}: {
  icon?: React.ReactNode;
  title: string;
  description?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cx('flex min-h-[180px] flex-col items-center justify-center px-5 py-10 text-center', className)}>
      {icon && (
        <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-xl border border-[var(--line)] bg-[var(--surface-2)] text-[var(--ink-3)]">
          {icon}
        </div>
      )}
      <h3 className="text-sm font-semibold">{title}</h3>
      {description && <p className="mt-1 max-w-sm text-xs leading-relaxed text-[var(--ink-3)]">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorBanner({
  message,
  onRetry,
  className,
}: {
  message: string;
  onRetry?: () => void;
  className?: string;
}) {
  return (
    <div
      role="alert"
      className={cx(
        'flex items-start gap-2.5 rounded-lg border border-[rgb(var(--danger-rgb)/0.25)] bg-[rgb(var(--danger-rgb)/0.07)] px-3.5 py-2.5 text-xs text-[var(--danger)]',
        className,
      )}
    >
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
      <span className="flex-1 leading-relaxed">{message}</span>
      {onRetry && (
        <Button size="sm" variant="quiet" onClick={onRetry} className="text-[var(--danger)]">
          Retry
        </Button>
      )}
    </div>
  );
}

export function Notice({
  tone = 'info',
  children,
  className,
}: {
  tone?: 'info' | 'success' | 'warning' | 'danger';
  children: React.ReactNode;
  className?: string;
}) {
  const Icon = tone === 'success' ? CheckCircle2 : tone === 'warning' || tone === 'danger' ? AlertTriangle : Info;
  return (
    <div
      className={cx(
        'flex items-start gap-2.5 rounded-lg border px-3.5 py-2.5 text-xs leading-relaxed',
        tone === 'success' && 'border-[rgb(var(--success-rgb)/0.25)] bg-[rgb(var(--success-rgb)/0.07)] text-[var(--success)]',
        tone === 'warning' && 'border-[rgb(var(--warning-rgb)/0.25)] bg-[rgb(var(--warning-rgb)/0.07)] text-[var(--warning)]',
        tone === 'danger' && 'border-[rgb(var(--danger-rgb)/0.25)] bg-[rgb(var(--danger-rgb)/0.07)] text-[var(--danger)]',
        tone === 'info' && 'border-[var(--line)] bg-[var(--surface-2)] text-[var(--ink-2)]',
        className,
      )}
    >
      <Icon className="mt-0.5 h-3.5 w-3.5 shrink-0" />
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}

export interface Column<T> {
  key: string;
  header: React.ReactNode;
  render: (row: T) => React.ReactNode;
  className?: string;
  headerClassName?: string;
  hideBelow?: 'sm' | 'md' | 'lg';
}

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  onRowClick,
  empty,
  dense = false,
  className,
}: {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  onRowClick?: (row: T) => void;
  empty?: React.ReactNode;
  dense?: boolean;
  className?: string;
}) {
  if (!rows.length) {
    return <div className={className}>{empty || <EmptyState title="No records found" />}</div>;
  }
  return (
    <div className={cx('w-full overflow-x-auto', className)}>
      <table className="w-full min-w-[620px] border-collapse text-left text-xs">
        <thead>
          <tr className="border-b border-[var(--line)] bg-[var(--surface-2)]/60">
            {columns.map((column) => (
              <th
                key={column.key}
                scope="col"
                className={cx(
                  'whitespace-nowrap px-3 font-semibold uppercase tracking-[0.06em] text-[var(--ink-3)]',
                  dense ? 'py-2 text-[10px]' : 'py-2.5 text-[10px]',
                  column.hideBelow === 'sm' && 'hidden sm:table-cell',
                  column.hideBelow === 'md' && 'hidden md:table-cell',
                  column.hideBelow === 'lg' && 'hidden lg:table-cell',
                  column.headerClassName,
                )}
              >
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr
              key={rowKey(row)}
              onClick={onRowClick ? () => onRowClick(row) : undefined}
              className={cx(
                'border-b border-[var(--line)]/70 transition-colors last:border-0',
                onRowClick && 'cursor-pointer',
                'hover:bg-[var(--surface-2)]/70',
              )}
            >
              {columns.map((column) => (
                <td
                  key={column.key}
                  className={cx(
                    'px-3 align-middle text-[var(--ink-2)]',
                    dense ? 'py-2' : 'py-2.5',
                    column.hideBelow === 'sm' && 'hidden sm:table-cell',
                    column.hideBelow === 'md' && 'hidden md:table-cell',
                    column.hideBelow === 'lg' && 'hidden lg:table-cell',
                    column.className,
                  )}
                >
                  {column.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Tabs({
  tabs,
  value,
  onChange,
  className,
}: {
  tabs: Array<{ value: string; label: string; count?: number }>;
  value: string;
  onChange: (value: string) => void;
  className?: string;
}) {
  return (
    <div
      role="tablist"
      className={cx('inline-flex max-w-full items-center gap-0.5 overflow-x-auto rounded-lg border border-[var(--line)] bg-[var(--surface-2)] p-0.5', className)}
    >
      {tabs.map((tab) => (
        <button
          key={tab.value}
          type="button"
          role="tab"
          aria-selected={value === tab.value}
          onClick={() => onChange(tab.value)}
          className={cx(
            'flex shrink-0 items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors',
            value === tab.value
              ? 'bg-[var(--surface-1)] text-[var(--ink)] shadow-sm'
              : 'text-[var(--ink-3)] hover:text-[var(--ink-2)]',
          )}
        >
          {tab.label}
          {tab.count !== undefined && <span className="mono text-[10px] opacity-70">{tab.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Toolbar({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div className={cx('flex flex-wrap items-center gap-2 border-b border-[var(--line)] px-3 py-2.5 sm:px-4', className)}>
      {children}
    </div>
  );
}

export function Modal({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  width = 'max-w-md',
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  children?: React.ReactNode;
  footer?: React.ReactNode;
  width?: string;
}) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKeyDown);
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      document.body.style.overflow = previous;
    };
  }, [open, onClose]);

  if (!open) return null;
  return createPortal(
    <div className="fixed inset-0 z-[80] flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-[rgb(2_6_23/0.62)] backdrop-blur-[2px] fade-in" onClick={onClose} aria-hidden="true" />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={cx('panel-elevated relative z-10 w-full slide-up', width)}
      >
        <div className="flex items-start justify-between gap-4 border-b border-[var(--line)] px-5 py-4">
          <div>
            <h2 className="text-sm font-semibold">{title}</h2>
            {description && <p className="mt-1 text-xs leading-relaxed text-[var(--ink-3)]">{description}</p>}
          </div>
          <IconButton label="Close dialog" size="sm" onClick={onClose}>
            <X className="h-4 w-4" />
          </IconButton>
        </div>
        {children && <div className="px-5 py-4 text-xs leading-relaxed text-[var(--ink-2)]">{children}</div>}
        {footer && <div className="flex justify-end gap-2 border-t border-[var(--line)] px-5 py-3">{footer}</div>}
      </div>
    </div>,
    document.body,
  );
}

export function ConfirmDialog({
  open,
  onClose,
  onConfirm,
  title,
  description,
  confirmLabel = 'Confirm',
  destructive = false,
  loading = false,
}: {
  open: boolean;
  onClose: () => void;
  onConfirm: () => void;
  title: string;
  description: string;
  confirmLabel?: string;
  destructive?: boolean;
  loading?: boolean;
}) {
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      description={description}
      footer={
        <>
          <Button variant="quiet" onClick={onClose} disabled={loading}>
            Cancel
          </Button>
          <Button variant={destructive ? 'danger' : 'primary'} onClick={onConfirm} loading={loading}>
            {confirmLabel}
          </Button>
        </>
      }
    />
  );
}

export function Drawer({
  open,
  onClose,
  title,
  subtitle,
  children,
  width = 'max-w-xl',
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  width?: string;
}) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  if (!open) return null;
  return createPortal(
    <div className="fixed inset-0 z-[70] flex justify-end">
      <div className="absolute inset-0 bg-[rgb(2_6_23/0.5)] backdrop-blur-[1px] fade-in" onClick={onClose} aria-hidden="true" />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={cx('relative z-10 flex h-full w-full flex-col border-l border-[var(--line)] bg-[var(--surface-1)] shadow-2xl slide-up', width)}
      >
        <header className="flex items-start justify-between gap-4 border-b border-[var(--line)] px-5 py-4">
          <div className="min-w-0">
            <h2 className="truncate text-sm font-semibold">{title}</h2>
            {subtitle && <p className="mt-0.5 truncate text-xs text-[var(--ink-3)]">{subtitle}</p>}
          </div>
          <IconButton label="Close panel" size="sm" onClick={onClose}>
            <X className="h-4 w-4" />
          </IconButton>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto p-5">{children}</div>
      </aside>
    </div>,
    document.body,
  );
}

export function Collapsible({
  title,
  children,
  defaultOpen = false,
  badge,
  className,
}: {
  title: React.ReactNode;
  children: React.ReactNode;
  defaultOpen?: boolean;
  badge?: React.ReactNode;
  className?: string;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className={cx('overflow-hidden rounded-lg border border-[var(--line)] bg-[var(--surface-1)]', className)}>
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-3 px-3 py-2.5 text-left text-xs font-medium transition-colors hover:bg-[var(--surface-2)]"
      >
        <span className="flex min-w-0 items-center gap-2">{title}</span>
        <span className="flex shrink-0 items-center gap-2">
          {badge}
          <ChevronDown className={cx('h-3.5 w-3.5 text-[var(--ink-3)] transition-transform', open && 'rotate-180')} />
        </span>
      </button>
      {open && <div className="border-t border-[var(--line)] px-3 py-3 text-xs leading-relaxed text-[var(--ink-2)]">{children}</div>}
    </div>
  );
}

type ToastTone = 'success' | 'error' | 'info';
type Toast = { id: number; message: string; tone: ToastTone };
type ToastContextValue = { showToast: (message: string, tone?: ToastTone) => void };

const ToastContext = createContext<ToastContextValue>({ showToast: () => undefined });

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const counter = useRef(0);

  const showToast = useCallback((message: string, tone: ToastTone = 'success') => {
    const id = ++counter.current;
    setToasts((current) => [...current, { id, message, tone }]);
    window.setTimeout(() => setToasts((current) => current.filter((toast) => toast.id !== id)), 4200);
  }, []);

  const value = useMemo(() => ({ showToast }), [showToast]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      {createPortal(
        <div className="pointer-events-none fixed bottom-4 right-4 z-[100] flex w-[min(360px,calc(100vw-2rem))] flex-col gap-2">
          {toasts.map((toast) => (
            <div
              key={toast.id}
              role="status"
              className="panel-elevated pointer-events-auto flex items-start gap-2.5 px-3 py-2.5 text-xs shadow-lg fade-in"
            >
              {toast.tone === 'success' ? (
                <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--success)]" />
              ) : toast.tone === 'error' ? (
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--danger)]" />
              ) : (
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--info)]" />
              )}
              <span className="flex-1 leading-relaxed">{toast.message}</span>
              <IconButton
                label="Dismiss notification"
                size="sm"
                onClick={() => setToasts((current) => current.filter((item) => item.id !== toast.id))}
              >
                <X className="h-3 w-3" />
              </IconButton>
            </div>
          ))}
        </div>,
        document.body,
      )}
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}

function renderInline(text: string, keyPrefix: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|\*[^*]+\*)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let index = 0;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) nodes.push(text.slice(lastIndex, match.index));
    const token = match[0];
    const key = `${keyPrefix}-${index++}`;
    if (token.startsWith('**')) nodes.push(<strong key={key}>{token.slice(2, -2)}</strong>);
    else if (token.startsWith('`')) nodes.push(<code key={key}>{token.slice(1, -1)}</code>);
    else if (token.startsWith('[')) {
      const linkMatch = token.match(/\[([^\]]+)\]\(([^)]+)\)/);
      if (linkMatch) {
        nodes.push(
          <a key={key} href={/^https?:\/\//.test(linkMatch[2]) ? linkMatch[2] : '#'} target="_blank" rel="noreferrer">
            {linkMatch[1]}
          </a>,
        );
      } else nodes.push(token);
    } else nodes.push(<em key={key}>{token.slice(1, -1)}</em>);
    lastIndex = match.index + token.length;
  }
  if (lastIndex < text.length) nodes.push(text.slice(lastIndex));
  return nodes;
}

export function Markdown({ content, className }: { content: string; className?: string }) {
  const blocks: React.ReactNode[] = [];
  const lines = (content || '').replace(/\r\n/g, '\n').split('\n');
  let index = 0;

  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index++;
      continue;
    }
    if (line.startsWith('```')) {
      const language = line.slice(3).trim();
      const code: string[] = [];
      index++;
      while (index < lines.length && !lines[index].startsWith('```')) code.push(lines[index++]);
      index++;
      blocks.push(
        <pre key={blocks.length}>
          {language && <span className="mono-label mb-1 block">{language}</span>}
          <code>{code.join('\n')}</code>
        </pre>,
      );
      continue;
    }
    if (/^#{1,3}\s/.test(line)) {
      const level = line.match(/^#+/)![0].length;
      const text = line.replace(/^#+\s/, '');
      const Tag = (['h1', 'h2', 'h3'] as const)[level - 1];
      blocks.push(<Tag key={blocks.length}>{renderInline(text, `h-${blocks.length}`)}</Tag>);
      index++;
      continue;
    }
    if (/^\s*([-*]|\d+\.)\s/.test(line)) {
      const ordered = /^\s*\d+\./.test(line);
      const items: string[] = [];
      while (index < lines.length && /^\s*([-*]|\d+\.)\s/.test(lines[index])) {
        items.push(lines[index].replace(/^\s*([-*]|\d+\.)\s/, ''));
        index++;
      }
      const ListTag = ordered ? 'ol' : 'ul';
      blocks.push(
        <ListTag key={blocks.length}>
          {items.map((item, itemIndex) => (
            <li key={itemIndex}>{renderInline(item, `li-${blocks.length}-${itemIndex}`)}</li>
          ))}
        </ListTag>,
      );
      continue;
    }
    if (line.startsWith('>')) {
      const quote: string[] = [];
      while (index < lines.length && lines[index].startsWith('>')) quote.push(lines[index++].replace(/^>\s?/, ''));
      blocks.push(<blockquote key={blocks.length}>{renderInline(quote.join(' '), `q-${blocks.length}`)}</blockquote>);
      continue;
    }
    if (line.includes('|') && index + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[index + 1])) {
      const parseRow = (row: string) => row.split('|').map((cell) => cell.trim()).filter((cell, cellIndex, cells) => !(cellIndex === 0 && !cell) && !(cellIndex === cells.length - 1 && !cell));
      const headers = parseRow(line);
      index += 2;
      const body: string[][] = [];
      while (index < lines.length && lines[index].includes('|') && lines[index].trim()) body.push(parseRow(lines[index++]));
      blocks.push(
        <table key={blocks.length}>
          <thead>
            <tr>{headers.map((cell, cellIndex) => <th key={cellIndex}>{renderInline(cell, `th-${cellIndex}`)}</th>)}</tr>
          </thead>
          <tbody>
            {body.map((row, rowIndex) => (
              <tr key={rowIndex}>
                {row.map((cell, cellIndex) => <td key={cellIndex}>{renderInline(cell, `td-${rowIndex}-${cellIndex}`)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>,
      );
      continue;
    }
    const paragraph: string[] = [];
    while (
      index < lines.length &&
      lines[index].trim() &&
      !lines[index].startsWith('```') &&
      !/^#{1,3}\s/.test(lines[index]) &&
      !/^\s*([-*]|\d+\.)\s/.test(lines[index]) &&
      !lines[index].startsWith('>')
    ) {
      paragraph.push(lines[index++]);
    }
    blocks.push(<p key={blocks.length}>{renderInline(paragraph.join(' '), `p-${blocks.length}`)}</p>);
  }

  return <div className={cx('markdown', className)}>{blocks}</div>;
}
