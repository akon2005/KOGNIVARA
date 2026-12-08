import React, { Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'motion/react';
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  BarChart3,
  Bell,
  BookOpen,
  Bot,
  Building2,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  Clock,
  FileDiff,
  FileText,
  GitFork,
  LayoutDashboard,
  LogOut,
  Menu as MenuIcon,
  Monitor,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  Search,
  Settings,
  Sparkles,
  Sun,
  Upload,
  User as UserIcon,
  Users,
  Workflow,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import { useAuthStore, type ThemePreference } from '../stores/authStore';
import type { RoleName } from '../types/api';
import { Badge, BrandMark, IconButton, initials, useToast } from './ui';
import { EASE_OUT, PageTransition } from './motion';

interface NavItem {
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  roles?: RoleName[];
  hint: string;
}

const NAV_GROUPS: Array<{ name: string; items: NavItem[] }> = [
  {
    name: 'Workspace',
    items: [
      { to: '/', label: 'Home', icon: LayoutDashboard, hint: 'Workspace overview' },
      { to: '/assistant', label: 'Ask Knowledge', icon: Bot, hint: 'Query authorized documents' },
      { to: '/agents', label: 'AI Agent', icon: Sparkles, hint: 'Bounded tool-calling tasks & approvals' },
      { to: '/documents', label: 'Documents', icon: FileText, hint: 'Browse, upload, and govern files' },
      { to: '/knowledge-studio', label: 'Knowledge Studio', icon: BookOpen, hint: 'OKF v0.3 concepts, bundles & review' },
    ],
  },
  {
    name: 'Intelligence',
    items: [
      { to: '/knowledge-graph', label: 'Knowledge Graph', icon: GitFork, hint: 'Entity and provenance graph' },
      { to: '/knowledge-gaps', label: 'Knowledge Gaps', icon: AlertTriangle, hint: 'Unanswered and missing topics' },
      { to: '/compare', label: 'Compare Documents', icon: FileDiff, hint: 'Semantic and line-by-line diff' },
      { to: '/reports', label: 'Reports', icon: ClipboardCheck, hint: 'Evidence-backed PDF reports' },
      { to: '/analytics', label: 'Analytics', icon: BarChart3, hint: 'Coverage and evaluation metrics' },
      { to: '/rag-explorer', label: 'Pipeline Explorer', icon: Workflow, roles: ['super_admin', 'department_admin'], hint: 'Trace RAG retrieval stages' },
    ],
  },
  {
    name: 'Management',
    items: [
      { to: '/users', label: 'Users', icon: Users, roles: ['super_admin', 'department_admin'], hint: 'People and roles' },
      { to: '/departments', label: 'Departments', icon: Building2, roles: ['super_admin', 'department_admin'], hint: 'Department scopes' },
      { to: '/audit', label: 'Activity', icon: Activity, roles: ['super_admin'], hint: 'System audit trail' },
      { to: '/settings', label: 'Settings', icon: Settings, hint: 'Workspace and retrieval settings' },
    ],
  },
];

const ROUTE_LABELS: Record<string, string> = {
  '/': 'Home',
  '/assistant': 'Ask Knowledge',
  '/agents': 'AI Agent',
  '/documents': 'Documents',
  '/knowledge-studio': 'Knowledge Studio',
  '/knowledge-graph': 'Knowledge Graph',
  '/knowledge-gaps': 'Knowledge Gaps',
  '/compare': 'Compare Documents',
  '/reports': 'Reports',
  '/analytics': 'Analytics',
  '/rag-explorer': 'Pipeline Explorer',
  '/users': 'Users',
  '/departments': 'Departments',
  '/audit': 'Activity',
  '/settings': 'Settings',
  '/profile': 'Profile',
};

function Breadcrumbs({ pathname }: { pathname: string }) {
  const parts = pathname.split('/').filter(Boolean);
  const isDocumentDetail = parts[0] === 'documents' && parts.length > 1;
  const trail = isDocumentDetail
    ? [
        { label: 'Documents', to: '/documents' },
        { label: 'Document Detail', to: pathname },
      ]
    : [{ label: ROUTE_LABELS[pathname] || 'Workspace', to: pathname }];
  return (
    <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-xs">
      <span className="hidden shrink-0 text-[var(--ink-3)] sm:inline">KOGNIVARA</span>
      <ChevronRight className="hidden h-3 w-3 shrink-0 text-[var(--ink-3)] sm:inline" />
      {trail.map((item, index) => (
        <React.Fragment key={`${item.to}-${index}`}>
          {index > 0 && <ChevronRight className="h-3 w-3 shrink-0 text-[var(--ink-3)]" />}
          <NavLink
            to={item.to}
            className={
              index === trail.length - 1
                ? 'truncate font-medium text-[var(--ink)]'
                : 'truncate text-[var(--ink-3)] hover:text-[var(--ink)]'
            }
          >
            {item.label}
          </NavLink>
        </React.Fragment>
      ))}
    </nav>
  );
}

function CommandPalette({
  open,
  onClose,
  visibleNav,
}: {
  open: boolean;
  onClose: () => void;
  visibleNav: NavItem[];
}) {
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const { setTheme } = useAuthStore();
  const { showToast } = useToast();

  const { data: documents = [] } = useQuery({
    queryKey: ['command-documents', query],
    queryFn: () =>
      api.listDocuments({ search: query, department_id: useAuthStore.getState().activeDepartmentId }),
    enabled: open && query.trim().length > 1,
    staleTime: 5_000,
  });

  const commands = useMemo(() => {
    const navigation = visibleNav.map((item) => ({
      id: `nav-${item.to}`,
      label: item.label,
      hint: item.hint,
      group: 'Navigate',
      icon: item.icon,
      action: () => navigate(item.to),
    }));
    const quick = [
      {
        id: 'new-question',
        label: 'Ask a new question',
        hint: 'Open Ask Knowledge',
        group: 'Actions',
        icon: Plus,
        action: () => navigate('/assistant?new=1'),
      },
      {
        id: 'upload-documents',
        label: 'Upload document',
        hint: 'Add files to Documents',
        group: 'Actions',
        icon: Upload,
        action: () => navigate('/documents?upload=1'),
      },
      {
        id: 'theme-dark',
        label: 'Switch to Dark theme',
        hint: 'Neutral graphite appearance',
        group: 'Actions',
        icon: Moon,
        action: () => setTheme('dark'),
      },
      {
        id: 'theme-light',
        label: 'Switch to Light theme',
        hint: 'Warm neutral appearance',
        group: 'Actions',
        icon: Sun,
        action: () => setTheme('light'),
      },
      {
        id: 'profile',
        label: 'Profile & security',
        hint: 'Manage account and password',
        group: 'Actions',
        icon: UserIcon,
        action: () => navigate('/profile'),
      },
    ];
    const docs = documents.slice(0, 6).map((document) => ({
      id: `doc-${document.id}`,
      label: document.title,
      hint: `${document.department_name || 'Organization'} · v${document.current_version_number}`,
      group: 'Documents',
      icon: FileText,
      action: () => navigate(`/documents/${document.id}`),
    }));
    return [...navigation, ...quick, ...docs].filter((command) =>
      `${command.label} ${command.hint}`.toLowerCase().includes(query.trim().toLowerCase()),
    );
  }, [visibleNav, navigate, setTheme, documents, query]);

  useEffect(() => {
    if (!open) return;
    setQuery('');
    setActive(0);
    const timer = window.setTimeout(() => inputRef.current?.focus(), 30);
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener('keydown', onKey);
    };
  }, [open, onClose]);

  useEffect(() => setActive(0), [query]);

  const run = (index: number) => {
    const command = commands[index];
    if (!command) return;
    command.action();
    if (command.id.startsWith('theme-')) {
      showToast(command.label, 'info');
    }
    onClose();
  };

  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-[90] flex items-start justify-center px-4 pt-[10vh]">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.14 }}
            className="absolute inset-0 bg-[rgb(10_12_16/0.55)] backdrop-blur-[2px]"
            onClick={onClose}
            aria-hidden="true"
          />
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label="Command palette"
            initial={{ opacity: 0, scale: 0.98, y: -6 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.98, y: -4 }}
            transition={{ duration: 0.15, ease: EASE_OUT }}
            className="panel-elevated relative z-10 w-full max-w-[580px] overflow-hidden"
            onKeyDown={(event) => {
              if (event.key === 'ArrowDown') {
                event.preventDefault();
                setActive((current) => Math.min(current + 1, commands.length - 1));
              } else if (event.key === 'ArrowUp') {
                event.preventDefault();
                setActive((current) => Math.max(current - 1, 0));
              } else if (event.key === 'Enter') {
                event.preventDefault();
                run(active);
              }
            }}
          >
            <div className="flex items-center gap-2.5 border-b border-[var(--line)] px-4">
              <Search className="h-4 w-4 shrink-0 text-[var(--ink-3)]" />
              <input
                ref={inputRef}
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Go to page, search authorized documents, or run action…"
                aria-label="Search commands"
                className="h-11 flex-1 bg-transparent text-sm outline-none placeholder:text-[var(--ink-3)]"
              />
              <kbd className="rounded border border-[var(--line)] bg-[var(--surface-2)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--ink-3)]">
                ESC
              </kbd>
            </div>
            <div className="max-h-[min(400px,55vh)] overflow-y-auto p-1.5">
              {commands.length === 0 ? (
                <div className="px-3 py-8 text-center text-xs text-[var(--ink-3)]">
                  No matching pages, actions, or authorized documents.
                </div>
              ) : (
                commands.map((command, index) => {
                  const Icon = command.icon;
                  const previous = commands[index - 1]?.group;
                  return (
                    <React.Fragment key={command.id}>
                      {command.group !== previous && (
                        <div className="mono-label px-2.5 pb-1 pt-2">{command.group}</div>
                      )}
                      <button
                        type="button"
                        onMouseEnter={() => setActive(index)}
                        onClick={() => run(index)}
                        className={`flex w-full items-center gap-2.5 rounded-md px-2.5 py-1.5 text-left text-xs transition-colors ${
                          active === index
                            ? 'bg-[var(--surface-2)] text-[var(--ink)]'
                            : 'text-[var(--ink-2)]'
                        }`}
                      >
                        <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded border border-[var(--line)] bg-[var(--surface-1)] text-[var(--ink-2)]">
                          <Icon className="h-3.5 w-3.5" />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate font-medium">{command.label}</span>
                          <span className="block truncate text-[11px] text-[var(--ink-3)]">
                            {command.hint}
                          </span>
                        </span>
                        {active === index && (
                          <ArrowUpRight className="h-3.5 w-3.5 shrink-0 text-[var(--ink-3)]" />
                        )}
                      </button>
                    </React.Fragment>
                  );
                })
              )}
            </div>
            <div className="flex items-center justify-between border-t border-[var(--line)] bg-[var(--surface-2)]/50 px-4 py-2 text-[10px] text-[var(--ink-3)]">
              <span>Results respect your role and department permissions.</span>
              <span className="flex items-center gap-1">
                <kbd className="rounded border border-[var(--line)] bg-[var(--surface-1)] px-1">↑</kbd>
                <kbd className="rounded border border-[var(--line)] bg-[var(--surface-1)] px-1">↓</kbd>
                <span>navigate</span>
              </span>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

function NotificationsMenu() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

  const { data: overview } = useQuery({
    queryKey: ['notifications-overview'],
    queryFn: () => api.getAnalyticsOverview(),
    staleTime: 30_000,
  });

  const { data: gaps = [] } = useQuery({
    queryKey: ['notifications-gaps'],
    queryFn: () => api.listKnowledgeGaps({ status: 'open' }),
    staleTime: 30_000,
  });

  useEffect(() => {
    if (!open) return;
    const onClick = (event: MouseEvent) => {
      if (ref.current && !ref.current.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, [open]);

  const failedCount = Number(overview?.metrics?.failed_documents ?? 0);
  const pendingCount = Number(overview?.metrics?.pending_documents ?? 0);
  const totalSignals = gaps.length + (failedCount > 0 ? 1 : 0) + (pendingCount > 0 ? 1 : 0);

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label="Notifications"
        aria-haspopup="menu"
        aria-expanded={open}
        title="Notifications"
        className="relative flex h-8 w-8 items-center justify-center rounded-md border border-[var(--line)] bg-[var(--surface-1)] text-[var(--ink-2)] transition-colors hover:bg-[var(--surface-2)] hover:text-[var(--ink)]"
      >
        <Bell className="h-3.5 w-3.5" />
        {totalSignals > 0 && (
          <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-[var(--danger)] px-1 text-[9px] font-semibold text-white">
            {totalSignals}
          </span>
        )}
      </button>

      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: 4, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 3, scale: 0.98 }}
            transition={{ duration: 0.13, ease: EASE_OUT }}
            className="panel-elevated absolute right-0 top-10 z-30 w-80 p-1.5"
          >
            <div className="flex items-center justify-between border-b border-[var(--line)] px-2.5 py-2">
              <span className="text-xs font-semibold">Alerts & Status</span>
              <span className="mono-label">{totalSignals} open</span>
            </div>
            <div className="max-h-72 overflow-y-auto py-1 space-y-0.5">
              {failedCount > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    navigate('/documents');
                    setOpen(false);
                  }}
                  className="flex w-full items-start gap-2.5 rounded-md px-2.5 py-2 text-left text-xs hover:bg-[var(--surface-2)]"
                >
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--danger)]" />
                  <div>
                    <div className="font-medium text-[var(--ink)]">
                      {failedCount} document ingestion job(s) failed
                    </div>
                    <div className="text-[11px] text-[var(--ink-3)]">Inspect and reprocess in Documents</div>
                  </div>
                </button>
              )}
              {pendingCount > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    navigate('/documents');
                    setOpen(false);
                  }}
                  className="flex w-full items-start gap-2.5 rounded-md px-2.5 py-2 text-left text-xs hover:bg-[var(--surface-2)]"
                >
                  <Clock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--warning)]" />
                  <div>
                    <div className="font-medium text-[var(--ink)]">
                      {pendingCount} document(s) awaiting indexing
                    </div>
                    <div className="text-[11px] text-[var(--ink-3)]">Processing pipeline active</div>
                  </div>
                </button>
              )}
              {gaps.slice(0, 4).map((gap) => (
                <button
                  key={gap.id}
                  type="button"
                  onClick={() => {
                    navigate('/knowledge-gaps');
                    setOpen(false);
                  }}
                  className="flex w-full items-start gap-2.5 rounded-md px-2.5 py-2 text-left text-xs hover:bg-[var(--surface-2)]"
                >
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--warning)]" />
                  <div className="min-w-0">
                    <div className="truncate font-medium text-[var(--ink)]">{gap.title}</div>
                    <div className="text-[11px] text-[var(--ink-3)]">
                      {gap.query_count} unanswered quer{gap.query_count === 1 ? 'y' : 'ies'}
                    </div>
                  </div>
                </button>
              ))}
              {totalSignals === 0 && (
                <div className="px-3 py-6 text-center text-xs text-[var(--ink-3)]">
                  No active alerts. All pipelines are healthy.
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function ThemeControl() {
  const { theme, setTheme } = useAuthStore();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onClick = (event: MouseEvent) => {
      if (ref.current && !ref.current.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, [open]);

  const options: Array<{ value: ThemePreference; label: string; icon: React.ComponentType<{ className?: string }> }> = [
    { value: 'light', label: 'Light', icon: Sun },
    { value: 'dark', label: 'Dark', icon: Moon },
    { value: 'system', label: 'System', icon: Monitor },
  ];
  const current = options.find((option) => option.value === theme) || options[2];
  const CurrentIcon = current.icon;

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-label={`Theme: ${current.label}`}
        aria-haspopup="menu"
        aria-expanded={open}
        title={`Theme: ${current.label}`}
        className="flex h-8 items-center gap-1.5 rounded-md border border-[var(--line)] bg-[var(--surface-1)] px-2 text-[var(--ink-2)] transition-colors hover:bg-[var(--surface-2)] hover:text-[var(--ink)]"
      >
        <CurrentIcon className="h-3.5 w-3.5" />
        <ChevronDown className="h-3 w-3 opacity-60" />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: 4, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 3, scale: 0.98 }}
            transition={{ duration: 0.13, ease: EASE_OUT }}
            className="panel-elevated absolute right-0 top-10 z-30 w-40 p-1"
          >
            {options.map((option) => {
              const Icon = option.icon;
              return (
                <button
                  key={option.value}
                  type="button"
                  onClick={() => {
                    setTheme(option.value);
                    setOpen(false);
                  }}
                  className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-xs text-[var(--ink-2)] transition-colors hover:bg-[var(--surface-2)] hover:text-[var(--ink)]"
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span className="flex-1">{option.label}</span>
                  {theme === option.value && <Check className="h-3.5 w-3.5 text-[var(--accent-ink)]" />}
                </button>
              );
            })}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function UserMenu() {
  const { user, clearSession, refreshToken } = useAuthStore();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onClick = (event: MouseEvent) => {
      if (ref.current && !ref.current.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, [open]);

  const logout = async () => {
    try {
      await api.logout(refreshToken);
    } catch {
      // Clear local session even if token was already revoked.
    }
    clearSession();
    navigate('/login', { replace: true });
  };

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-label="Open account menu"
        aria-haspopup="menu"
        aria-expanded={open}
        className="flex h-8 items-center gap-2 rounded-md border border-[var(--line)] bg-[var(--surface-1)] px-1.5 pr-2 transition-colors hover:bg-[var(--surface-2)]"
      >
        <span className="flex h-5 w-5 items-center justify-center rounded bg-[var(--surface-2)] text-[10px] font-semibold text-[var(--ink)] border border-[var(--line)]">
          {initials(user?.full_name)}
        </span>
        <span className="hidden text-xs font-medium text-[var(--ink-2)] xl:block">
          {user?.full_name}
        </span>
        <ChevronDown className="hidden h-3 w-3 text-[var(--ink-3)] xl:block" />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: 4, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 3, scale: 0.98 }}
            transition={{ duration: 0.13, ease: EASE_OUT }}
            className="panel-elevated absolute right-0 top-10 z-30 w-64 p-1.5"
          >
            <div className="border-b border-[var(--line)] px-2.5 py-2.5">
              <div className="truncate text-xs font-semibold text-[var(--ink)]">{user?.full_name}</div>
              <div className="mt-0.5 truncate text-[11px] text-[var(--ink-3)]">{user?.email}</div>
              <div className="mt-2 flex flex-wrap gap-1">
                <Badge tone="accent">{user?.role_display_name}</Badge>
                <Badge>{user?.departments?.[0]?.department_code || 'ORG'}</Badge>
              </div>
            </div>
            <button
              type="button"
              onClick={() => {
                navigate('/profile');
                setOpen(false);
              }}
              className="mt-1 flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-xs text-[var(--ink-2)] hover:bg-[var(--surface-2)] hover:text-[var(--ink)]"
            >
              <UserIcon className="h-3.5 w-3.5" />
              Profile & security
            </button>
            <button
              type="button"
              onClick={() => {
                navigate('/settings');
                setOpen(false);
              }}
              className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-xs text-[var(--ink-2)] hover:bg-[var(--surface-2)] hover:text-[var(--ink)]"
            >
              <Settings className="h-3.5 w-3.5" />
              Settings
            </button>
            <div className="my-1 h-px bg-[var(--line)]" />
            <button
              type="button"
              onClick={logout}
              className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-xs text-[var(--danger)] hover:bg-[rgb(var(--danger-rgb)/0.08)]"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign out
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export const Layout: React.FC = () => {
  const { user, activeDepartmentId, setActiveDepartmentId } = useAuthStore();
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('kognivara-sidebar') === 'collapsed');
  const [hoveredNav, setHoveredNav] = useState<{ label: string; hint: string; top: number } | null>(null);
  const [paletteOpen, setPaletteOpen] = useState(false);

  const { data: departments = [] } = useQuery({
    queryKey: ['departments'],
    queryFn: api.listDepartments,
    enabled: Boolean(user),
  });

  useEffect(() => {
    localStorage.setItem('kognivara-sidebar', collapsed ? 'collapsed' : 'expanded');
  }, [collapsed]);

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  const openPalette = useCallback(() => setPaletteOpen(true), []);
  const closePalette = useCallback(() => setPaletteOpen(false), []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setPaletteOpen((value) => !value);
      }
      if (event.key === '/' && !['INPUT', 'TEXTAREA', 'SELECT'].includes((event.target as HTMLElement)?.tagName)) {
        event.preventDefault();
        setPaletteOpen(true);
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, []);

  const visibleNav = useMemo(
    () =>
      NAV_GROUPS.map((group) => ({
        ...group,
        items: group.items.filter((item) => !item.roles || (user && item.roles.includes(user.role))),
      })).filter((group) => group.items.length > 0),
    [user],
  );

  const isAssistant = location.pathname === '/assistant';

  const sidebar = (
    <div className="flex h-full min-h-0 flex-col bg-[var(--surface-1)]">
      <div
        className={`flex h-13 shrink-0 items-center border-b border-[var(--line)] ${
          collapsed ? 'justify-center px-2' : 'justify-between px-3.5'
        }`}
      >
        <NavLink to="/" className="flex min-w-0 items-center gap-2.5" aria-label="KOGNIVARA Home">
          <BrandMark size={26} className="shrink-0" />
          {!collapsed && (
            <div className="min-w-0">
              <div className="truncate text-[13px] font-semibold tracking-[0.06em] text-[var(--ink)]">
                KOGNIVARA
              </div>
              <div className="truncate text-[10.5px] text-[var(--ink-3)]">
                {user?.organization_name || 'Enterprise Knowledge'}
              </div>
            </div>
          )}
        </NavLink>
        <IconButton
          label="Close navigation"
          size="sm"
          onClick={() => setMobileOpen(false)}
          className="lg:hidden"
        >
          <X className="h-4 w-4" />
        </IconButton>
      </div>

      <nav className="min-h-0 flex-1 overflow-y-auto px-2.5 py-3 space-y-4" aria-label="Primary navigation">
        {visibleNav.map((group) => (
          <div key={group.name}>
            {!collapsed ? (
              <div className="mono-label px-2.5 pb-1.5">{group.name}</div>
            ) : (
              <div className="mx-auto my-2 h-px w-6 bg-[var(--line)]" />
            )}
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const Icon = item.icon;
                const isActive =
                  item.to === '/' ? location.pathname === '/' : location.pathname.startsWith(item.to);
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === '/'}
                    aria-label={item.label}
                    title={collapsed ? `${item.label} — ${item.hint}` : undefined}
                    onClick={() => {
                      setMobileOpen(false);
                      setHoveredNav(null);
                    }}
                    onMouseEnter={(event) => {
                      if (!collapsed) return;
                      const rect = event.currentTarget.getBoundingClientRect();
                      setHoveredNav({ label: item.label, hint: item.hint, top: rect.top + rect.height / 2 });
                    }}
                    onMouseLeave={() => setHoveredNav(null)}
                    className={`nav-item ${collapsed ? 'justify-center px-0' : ''}`}
                  >
                    {isActive && (
                      <span
                        className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r-full bg-[var(--accent)]"
                        aria-hidden="true"
                      />
                    )}
                    <Icon
                      className={`h-4 w-4 shrink-0 ${
                        isActive ? 'text-[var(--accent-ink)]' : 'text-[var(--ink-3)]'
                      }`}
                    />
                    {!collapsed && <span className="truncate">{item.label}</span>}
                  </NavLink>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="shrink-0 border-t border-[var(--line)] p-2.5 space-y-1">
        <button
          type="button"
          onClick={() => {
            setCollapsed((value) => !value);
            setHoveredNav(null);
          }}
          aria-label={collapsed ? 'Enlarge sidebar' : 'Collapse sidebar'}
          title={collapsed ? 'Enlarge sidebar to show labels' : 'Collapse sidebar'}
          className={`hidden lg:flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-xs font-medium text-[var(--ink-2)] transition-colors hover:bg-[var(--surface-2)] hover:text-[var(--ink)] ${
            collapsed ? 'justify-center' : ''
          }`}
        >
          {collapsed ? (
            <PanelLeftOpen className="h-4 w-4 shrink-0 text-[var(--accent-ink)]" />
          ) : (
            <PanelLeftClose className="h-4 w-4 shrink-0 text-[var(--ink-3)]" />
          )}
          {!collapsed && <span>Collapse sidebar</span>}
        </button>

        <button
          type="button"
          onClick={() => navigate('/profile')}
          className={`flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left transition-colors hover:bg-[var(--surface-2)] ${
            collapsed ? 'justify-center' : ''
          }`}
          title={collapsed ? `${user?.full_name || 'Profile'} (${user?.role_display_name})` : undefined}
        >
          <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded border border-[var(--line)] bg-[var(--surface-2)] text-[10px] font-semibold text-[var(--ink-2)]">
            {initials(user?.full_name)}
          </span>
          {!collapsed && (
            <span className="min-w-0 flex-1">
              <span className="block truncate text-xs font-medium text-[var(--ink)]">{user?.full_name}</span>
              <span className="block truncate text-[10.5px] text-[var(--ink-3)]">{user?.role_display_name}</span>
            </span>
          )}
        </button>
      </div>
    </div>
  );

  return (
    <div className="relative flex h-full min-h-0 w-full overflow-hidden bg-[var(--app-bg)]">
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>

      <AnimatePresence>
        {mobileOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-40 bg-[rgb(10_12_16/0.5)] lg:hidden"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
        )}
      </AnimatePresence>

      <aside
        className={`fixed inset-y-0 left-0 z-50 shrink-0 border-r border-[var(--line)] bg-[var(--surface-1)] transition-[width,transform] duration-150 lg:relative lg:translate-x-0 ${
          collapsed ? 'lg:w-[64px]' : 'lg:w-[244px]'
        } w-[256px] ${mobileOpen ? 'translate-x-0' : '-translate-x-full'}`}
      >
        {sidebar}

        {/* Edge enlarge/collapse toggle button visible directly on the sidebar divider */}
        <button
          type="button"
          onClick={() => {
            setCollapsed((value) => !value);
            setHoveredNav(null);
          }}
          aria-label={collapsed ? 'Enlarge sidebar' : 'Collapse sidebar'}
          title={collapsed ? 'Enlarge sidebar' : 'Collapse sidebar'}
          className="hidden lg:flex absolute -right-3 top-14 z-30 h-6 w-6 items-center justify-center rounded-full border border-[var(--line-strong)] bg-[var(--surface-1)] text-[var(--ink-2)] shadow-sm transition-colors hover:border-[var(--accent)] hover:text-[var(--ink)]"
        >
          {collapsed ? <ChevronRight className="h-3.5 w-3.5" /> : <ChevronLeft className="h-3.5 w-3.5" />}
        </button>

        {collapsed && hoveredNav && (
          <div
            role="tooltip"
            style={{ top: hoveredNav.top }}
            className="pointer-events-none fixed left-[72px] z-[60] hidden -translate-y-1/2 rounded-md border border-[var(--line)] bg-[var(--surface-3)] px-2.5 py-1.5 shadow-[var(--shadow-lift)] lg:block"
          >
            <div className="whitespace-nowrap text-xs font-medium text-[var(--ink)]">
              {hoveredNav.label}
            </div>
            <div className="whitespace-nowrap text-[10.5px] text-[var(--ink-3)]">
              {hoveredNav.hint}
            </div>
          </div>
        )}
      </aside>

      <div className="relative z-10 flex min-w-0 flex-1 flex-col">
        <header className="z-20 flex h-13 shrink-0 items-center justify-between gap-3 border-b border-[var(--line)] bg-[var(--surface-1)] px-3 sm:px-5">
          <div className="flex min-w-0 items-center gap-2">
            <IconButton label="Open navigation" onClick={() => setMobileOpen(true)} className="lg:hidden">
              <MenuIcon className="h-4 w-4" />
            </IconButton>
            <IconButton
              label={collapsed ? 'Enlarge sidebar' : 'Collapse sidebar'}
              onClick={() => {
                setCollapsed((value) => !value);
                setHoveredNav(null);
              }}
              className="hidden lg:inline-flex"
            >
              {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
            </IconButton>
            <div className="mx-0.5 hidden h-4 w-px bg-[var(--line)] lg:block" />
            <Breadcrumbs pathname={location.pathname} />
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={openPalette}
              aria-haspopup="dialog"
              aria-expanded={paletteOpen}
              className="hidden h-8 w-52 items-center gap-2 rounded-md border border-[var(--line)] bg-[var(--surface-2)]/70 px-2.5 text-left text-xs text-[var(--ink-3)] transition-colors hover:border-[var(--line-strong)] hover:text-[var(--ink-2)] md:flex xl:w-64"
            >
              <Search className="h-3.5 w-3.5 shrink-0" />
              <span className="flex-1 truncate">Search…</span>
              <kbd className="rounded border border-[var(--line)] bg-[var(--surface-1)] px-1.5 py-0.5 font-mono text-[10px]">
                Ctrl K
              </kbd>
            </button>
            <IconButton label="Open command palette" onClick={openPalette} className="md:hidden">
              <Search className="h-4 w-4" />
            </IconButton>

            <select
              aria-label="Department context filter"
              value={activeDepartmentId || ''}
              onChange={(event) => setActiveDepartmentId(event.target.value || null)}
              className="hidden h-8 max-w-[180px] rounded-md border border-[var(--line)] bg-[var(--surface-1)] px-2 text-xs text-[var(--ink-2)] outline-none hover:bg-[var(--surface-2)] sm:block"
            >
              <option value="">All departments</option>
              {departments.map((department) => (
                <option key={department.id} value={department.id}>
                  {department.code} · {department.name}
                </option>
              ))}
            </select>

            <NotificationsMenu />
            <ThemeControl />
            <UserMenu />
          </div>
        </header>

        <main
          id="main-content"
          tabIndex={-1}
          className={`min-h-0 flex-1 outline-none ${
            isAssistant
              ? 'overflow-hidden'
              : 'overflow-y-auto px-4 py-5 sm:px-6 lg:px-8'
          }`}
        >
          <div className={isAssistant ? 'h-full min-h-0' : 'mx-auto w-full max-w-[1440px]'}>
            <PageTransition key={location.pathname} className={isAssistant ? 'h-full' : undefined}>
              <Suspense
                fallback={
                  <div className="flex min-h-[50vh] items-center justify-center" role="status" aria-label="Loading">
                    <div className="h-5 w-5 animate-spin rounded-full border-2 border-[var(--line)] border-t-[var(--accent)]" />
                  </div>
                }
              >
                <Outlet />
              </Suspense>
            </PageTransition>
          </div>
        </main>
      </div>

      <CommandPalette
        open={paletteOpen}
        onClose={closePalette}
        visibleNav={visibleNav.flatMap((group) => group.items)}
      />
    </div>
  );
};
