import React from 'react';
import { Link } from 'react-router-dom';
import { FileQuestion, ShieldAlert } from 'lucide-react';
import { Panel } from '../../components/ui';

export const AccessDeniedPage: React.FC = () => (
  <div className="flex min-h-[60vh] items-center justify-center">
    <Panel className="max-w-md p-8 text-center">
      <div className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-lg bg-[rgb(var(--danger-rgb)/0.1)] text-[var(--danger)]">
        <ShieldAlert className="h-5 w-5" />
      </div>
      <h1 className="text-base font-semibold text-[var(--ink)]">Access Denied</h1>
      <p className="mt-1.5 text-xs leading-relaxed text-[var(--ink-2)]">
        Your role does not have server-side authorization to access this administrative module.
      </p>
      <Link to="/" className="btn btn-primary mt-5">
        Return to Home
      </Link>
    </Panel>
  </div>
);

export const NotFoundPage: React.FC = () => (
  <div className="flex min-h-[60vh] items-center justify-center">
    <Panel className="max-w-md p-8 text-center">
      <div className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-lg bg-[var(--surface-2)] text-[var(--ink-3)]">
        <FileQuestion className="h-5 w-5" />
      </div>
      <h1 className="text-base font-semibold text-[var(--ink)]">Page Not Found</h1>
      <p className="mt-1.5 text-xs leading-relaxed text-[var(--ink-2)]">
        The requested route does not exist in KOGNIVARA.
      </p>
      <Link to="/" className="btn btn-primary mt-5">
        Return to Home
      </Link>
    </Panel>
  </div>
);
