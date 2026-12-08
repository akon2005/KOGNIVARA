import React, { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, Check, Lock, Mail, Moon, ShieldCheck, Sun } from 'lucide-react';
import { api, ApiError } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import { BrandMark } from '../../components/ui';

const loginSchema = z.object({
  email: z.string().email('Enter a valid organizational email'),
  password: z.string().min(6, 'Password must be at least 6 characters'),
});

type LoginFormValues = z.infer<typeof loginSchema>;

const DEMO_ACCOUNTS = [
  { label: 'Super Admin', email: 'admin@kognivara.org', scope: 'Full org' },
  { label: 'IT Dept Admin', email: 'it.admin@kognivara.org', scope: 'IT scope' },
  { label: 'IT Employee', email: 'employee.it@kognivara.org', scope: 'IT read' },
  { label: 'Finance Employee', email: 'employee.fin@kognivara.org', scope: 'FIN scope' },
];

const PRINCIPLES = [
  'Permission-enforced retrieval respects department and document ACLs',
  'Every claim links directly to verified source passages and page numbers',
  'Abstains transparently when indexed documents lack sufficient evidence',
];

export const LoginPage: React.FC = () => {
  const navigate = useNavigate();
  const { setSession, theme, toggleTheme } = useAuthStore();
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  });

  const onSubmit = async (values: LoginFormValues) => {
    setServerError(null);
    try {
      const res = await api.login(values.email, values.password);
      setSession(res.access_token, res.refresh_token, res.user);
      navigate('/', { replace: true });
    } catch (err) {
      setServerError(err instanceof ApiError ? err.message : 'Unable to sign in');
    }
  };

  const fillDemo = (email: string) => {
    setValue('email', email, { shouldValidate: true });
    setValue('password', 'Kognivara@2026', { shouldValidate: true });
  };

  return (
    <div className="relative flex min-h-screen items-center justify-center bg-[var(--app-bg)] px-4 py-10">
      <button
        type="button"
        onClick={toggleTheme}
        aria-label="Toggle theme"
        className="fixed right-4 top-4 z-20 flex h-8 w-8 items-center justify-center rounded-md border border-[var(--line)] bg-[var(--surface-1)] text-[var(--ink-2)] transition-colors hover:bg-[var(--surface-2)] hover:text-[var(--ink)]"
      >
        {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
      </button>

      <div className="w-full max-w-[840px] panel overflow-hidden rounded-[var(--radius-xl)] shadow-[var(--shadow-lift)] fade-in">
        <div className="grid md:grid-cols-12">
          {/* Organizational Context Column */}
          <div className="flex flex-col justify-between gap-8 border-b border-[var(--line)] bg-[var(--surface-2)]/70 p-7 md:col-span-5 md:border-b-0 md:border-r md:p-9">
            <div>
              <div className="mb-8 flex items-center gap-2.5">
                <BrandMark size={30} />
                <div>
                  <div className="text-[13px] font-semibold tracking-[0.08em] text-[var(--ink)]">
                    KOGNIVARA
                  </div>
                  <div className="text-[11px] text-[var(--ink-3)]">
                    Knowledge Intelligence
                  </div>
                </div>
              </div>

              <h1 className="text-[1.35rem] font-semibold leading-[1.28] tracking-[-0.02em] text-[var(--ink)]">
                Verified answers across your organization&apos;s knowledge.
              </h1>
              <p className="mt-2.5 text-[12.5px] leading-relaxed text-[var(--ink-2)]">
                Search policies, procedures, and internal documentation with strict access governance and source provenance.
              </p>
            </div>

            <ul className="space-y-2.5 border-t border-[var(--line)] pt-5">
              {PRINCIPLES.map((item) => (
                <li key={item} className="flex items-start gap-2 text-[11.5px] leading-relaxed text-[var(--ink-2)]">
                  <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--accent-ink)]" aria-hidden="true" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>

          {/* Credentials Column */}
          <div className="flex flex-col justify-center bg-[var(--surface-1)] p-7 md:col-span-7 md:p-9">
            <div className="mb-6">
              <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink)]">
                Sign in to workspace
              </h2>
              <p className="mt-1 text-xs text-[var(--ink-3)]">
                Enter your organizational credentials to continue
              </p>
            </div>

            {serverError && (
              <div
                role="alert"
                className="mb-4 rounded-md border border-[rgb(var(--danger-rgb)/0.3)] bg-[rgb(var(--danger-rgb)/0.08)] px-3 py-2 text-xs text-[var(--danger)]"
              >
                {serverError}
              </div>
            )}

            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
              <div>
                <label htmlFor="login-email" className="field-label">
                  Work email
                </label>
                <div className="relative">
                  <Mail
                    className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--ink-3)]"
                    aria-hidden="true"
                  />
                  <input
                    id="login-email"
                    type="email"
                    autoComplete="username"
                    placeholder="name@kognivara.org"
                    aria-invalid={Boolean(errors.email)}
                    {...register('email')}
                    className="field pl-8.5"
                  />
                </div>
                {errors.email && <p className="field-hint text-[var(--danger)]">{errors.email.message}</p>}
              </div>

              <div>
                <label htmlFor="login-password" className="field-label">
                  Password
                </label>
                <div className="relative">
                  <Lock
                    className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--ink-3)]"
                    aria-hidden="true"
                  />
                  <input
                    id="login-password"
                    type="password"
                    autoComplete="current-password"
                    placeholder="••••••••"
                    aria-invalid={Boolean(errors.password)}
                    {...register('password')}
                    className="field pl-8.5"
                  />
                </div>
                {errors.password && (
                  <p className="field-hint text-[var(--danger)]">{errors.password.message}</p>
                )}
              </div>

              <button type="submit" disabled={isSubmitting} className="btn btn-primary btn-lg w-full">
                {isSubmitting ? (
                  <>
                    <span
                      className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"
                      aria-hidden="true"
                    />
                    Signing in…
                  </>
                ) : (
                  <>
                    Sign in
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </>
                )}
              </button>
            </form>

            <div className="mt-6 border-t border-[var(--line)] pt-5">
              <div className="mono-label mb-2">Sample demo workspaces</div>
              <div className="grid grid-cols-2 gap-2">
                {DEMO_ACCOUNTS.map((acc) => (
                  <button
                    key={acc.email}
                    type="button"
                    onClick={() => fillDemo(acc.email)}
                    className="rounded-md border border-[var(--line)] bg-[var(--surface-2)]/40 px-2.5 py-2 text-left transition-colors hover:border-[var(--line-strong)] hover:bg-[var(--surface-2)]"
                  >
                    <div className="truncate text-[11.5px] font-medium text-[var(--ink)]">{acc.label}</div>
                    <div className="truncate text-[10.5px] text-[var(--ink-3)]">{acc.scope}</div>
                  </button>
                ))}
              </div>
              <p className="mt-3 flex items-center gap-1.5 text-[10.5px] text-[var(--ink-3)]">
                <ShieldCheck className="h-3 w-3 shrink-0 text-[var(--ink-3)]" aria-hidden="true" />
                Seeded demo accounts use synthetic sample documents for evaluation.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
