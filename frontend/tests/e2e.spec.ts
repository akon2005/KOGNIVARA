import { expect, test } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const SHOT_DIR =
  process.env.KOGNIVARA_SHOT_DIR ||
  path.resolve('test-results/screenshots');

test.beforeAll(() => {
  fs.mkdirSync(SHOT_DIR, { recursive: true });
});

test('E2E: Full enterprise UI, Light/Dark themes, Assistant SSE, Cytoscape graph, Upload, Compare, Settings & RBAC', async ({
  page,
}) => {
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text());
  });
  page.on('pageerror', (err) => pageErrors.push(err.message));

  // 1. Login Page
  await page.goto('/login');
  await expect(page.getByText('Sign in to workspace')).toBeVisible();
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(SHOT_DIR, '01-login-light.png'), fullPage: false });

  // Fill Super Admin demo credentials & sign in
  await page.getByRole('button', { name: /Super Admin/i }).click();
  await page.getByRole('button', { name: /Sign in/i }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole('heading', { name: /Welcome back/i })).toBeVisible({ timeout: 10_000 });
  await page.waitForTimeout(700);

  // 2. Capture Light & Dark Home Dashboard
  await page.getByRole('button', { name: /Theme:/i }).click();
  await page.getByRole('button', { name: 'Light', exact: true }).click();
  await page.waitForTimeout(250);
  await expect(page.locator('html')).not.toHaveClass(/dark/);
  await page.screenshot({ path: path.join(SHOT_DIR, '02-dashboard-light.png'), fullPage: false });

  await page.getByRole('button', { name: /Theme:/i }).click();
  await page.getByRole('button', { name: 'Dark', exact: true }).click();
  await page.waitForTimeout(250);
  await expect(page.locator('html')).toHaveClass(/dark/);
  await page.screenshot({ path: path.join(SHOT_DIR, '03-dashboard-dark.png'), fullPage: false });

  // Collapse sidebar, verify Enlarge button & hover tooltip, then enlarge back
  await page.getByRole('button', { name: 'Collapse sidebar' }).first().click();
  await page.waitForTimeout(250);
  await page.getByRole('navigation', { name: 'Primary navigation' }).getByRole('link', { name: 'Documents', exact: true }).hover();
  await page.waitForTimeout(150);
  await page.screenshot({ path: path.join(SHOT_DIR, '03b-sidebar-collapsed-enlarge.png'), fullPage: false });
  await page.getByRole('button', { name: 'Enlarge sidebar' }).first().click();
  await page.waitForTimeout(200);

  // Switch back to Light for remaining inspections + mix Dark where helpful
  await page.getByRole('button', { name: /Theme:/i }).click();
  await page.getByRole('button', { name: 'Light', exact: true }).click();
  await page.waitForTimeout(200);

  // 3. Notifications & Ctrl+K Command Palette
  await page.getByRole('button', { name: 'Notifications' }).click();
  await expect(page.getByText('Alerts & Status')).toBeVisible();
  await page.keyboard.press('Escape');
  await page.locator('body').click({ position: { x: 10, y: 10 } });

  await page.keyboard.press('Control+k');
  await expect(page.getByRole('dialog', { name: 'Command palette' })).toBeVisible();
  await page.waitForTimeout(220);
  await page.screenshot({ path: path.join(SHOT_DIR, '04-command-palette.png'), fullPage: false });
  await page.keyboard.press('Escape');

  const nav = page.getByRole('navigation', { name: 'Primary navigation' });

  // 4. Ask Knowledge: Welcome + Live Streaming + Inspect Source Drawer + Feedback
  await nav.getByRole('link', { name: 'Ask Knowledge' }).click();
  await expect(page.getByText(/Ask a question across your documents/i)).toBeVisible({ timeout: 10_000 });
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(SHOT_DIR, '05-assistant-welcome.png'), fullPage: false });

  const composer = page.getByPlaceholder(/Ask a question across your documents/i);
  await composer.fill('How many days of paid annual leave do employees accrue?');
  await page.getByRole('button', { name: 'Ask', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Inspect', exact: true }).first()).toBeVisible({ timeout: 45_000 });
  await page.waitForTimeout(350);
  await page.screenshot({ path: path.join(SHOT_DIR, '06-assistant-answer.png'), fullPage: false });

  // Open Inspect drawer from first citation
  await page.getByRole('button', { name: 'Inspect', exact: true }).first().click();
  await expect(page.getByRole('dialog')).toBeVisible({ timeout: 10_000 });
  await expect(page.getByText('Cited passage')).toBeVisible();
  await page.keyboard.press('Escape');

  // 5. Knowledge Graph (Cytoscape)
  await nav.getByRole('link', { name: 'Knowledge Graph' }).click();
  await expect(page.getByRole('heading', { name: 'Knowledge Graph' })).toBeVisible({ timeout: 10_000 });
  await page.waitForTimeout(900);
  // Click first table row in Extracted connections to highlight in graph & populate Provenance inspector
  const firstConnRow = page.locator('table tbody tr').first();
  if (await firstConnRow.isVisible()) {
    await firstConnRow.click();
    await page.waitForTimeout(250);
  }
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(250);
  await page.screenshot({ path: path.join(SHOT_DIR, '07-knowledge-graph-light.png'), fullPage: false });

  // Also capture Knowledge Graph in Dark theme
  await page.getByRole('button', { name: /Theme:/i }).click();
  await page.getByRole('button', { name: 'Dark', exact: true }).click();
  await page.waitForTimeout(450);
  await page.screenshot({ path: path.join(SHOT_DIR, '07b-knowledge-graph-dark.png'), fullPage: false });
  await page.getByRole('button', { name: /Theme:/i }).click();
  await page.getByRole('button', { name: 'Light', exact: true }).click();
  await page.waitForTimeout(300);

  // 6. Documents, Upload, Detail & Compare
  await nav.getByRole('link', { name: 'Documents', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Documents' })).toBeVisible({ timeout: 10_000 });
  await expect(page.getByText('Employee Leave Policy')).toBeVisible();
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(SHOT_DIR, '08-documents.png'), fullPage: false });

  // Real Upload + Delete Flow
  await page.getByRole('button', { name: 'Upload document' }).click();
  await page.locator('input[type="file"]').setInputFiles({
    name: 'e2e-verification-note.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('KOGNIVARA E2E Verification Policy: All quarterly reviews must cite primary evidence.'),
  });
  await page.getByRole('button', { name: 'Start ingestion' }).click();
  await expect(page.getByText('e2e-verification-note')).toBeVisible({ timeout: 20_000 });
  const uploadedRow = page.locator('table tbody tr', { hasText: 'e2e-verification-note' }).first();
  await uploadedRow.getByRole('button', { name: 'Delete document' }).click();
  await page.getByRole('dialog', { name: 'Delete document?' }).getByRole('button', { name: 'Delete' }).click();
  await expect(page.getByRole('link', { name: 'e2e-verification-note' })).toBeHidden({ timeout: 10_000 });

  await page.getByRole('link', { name: 'Employee Leave Policy' }).click();
  await expect(page.getByText('Ingestion telemetry')).toBeVisible({ timeout: 10_000 });
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(SHOT_DIR, '08b-document-detail.png'), fullPage: false });

  // Click Compare button -> populates source doc & lets user pick target
  await page.getByRole('link', { name: 'Compare', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Compare Documents', exact: true })).toBeVisible({ timeout: 10_000 });
  const targetSelect = page.getByRole('combobox', { name: 'Updated / target document' });
  await targetSelect.locator('option').nth(1).waitFor({ state: 'attached', timeout: 10_000 });
  await targetSelect.selectOption({ index: 1 });
  const compareBtn = page.getByRole('button', { name: 'Compare documents' });
  await expect(compareBtn).toBeEnabled({ timeout: 5_000 });
  await compareBtn.click();
  await expect(page.getByText('Detected changes')).toBeVisible({ timeout: 15_000 });
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(SHOT_DIR, '09-compare.png'), fullPage: false });

  // 7. Knowledge Gaps, Reports, Analytics, Users, Departments, Activity, Settings
  await nav.getByRole('link', { name: 'Knowledge Gaps' }).click();
  await expect(page.getByRole('heading', { name: 'Knowledge Gaps' })).toBeVisible({ timeout: 10_000 });
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(SHOT_DIR, '10-knowledge-gaps.png'), fullPage: false });

  await nav.getByRole('link', { name: 'Reports' }).click();
  await expect(page.getByRole('heading', { name: 'Reports', exact: true })).toBeVisible({ timeout: 10_000 });
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(SHOT_DIR, '11-reports.png'), fullPage: false });

  await nav.getByRole('link', { name: 'Analytics' }).click();
  await expect(page.getByRole('heading', { name: 'Analytics', exact: true })).toBeVisible({ timeout: 10_000 });
  await expect(page.getByText('OKF v0.3 Knowledge Integrity')).toBeVisible({ timeout: 10_000 });
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(SHOT_DIR, '12-analytics.png'), fullPage: false });

  // 7b. Knowledge Studio (OKF v0.3)
  await nav.getByRole('link', { name: 'Knowledge Studio' }).click();
  await expect(page.getByRole('heading', { name: 'Knowledge Studio', exact: true })).toBeVisible({ timeout: 10_000 });
  await expect(page.getByText('Employee Leave Entitlement Standard').first()).toBeVisible({ timeout: 10_000 });
  await page.waitForTimeout(350);
  await page.screenshot({ path: path.join(SHOT_DIR, '12b-knowledge-studio-light.png'), fullPage: false });

  // 7c. AI Agent Workspace + Bounded Run + Approval Gate
  await nav.getByRole('link', { name: 'AI Agent' }).click();
  await expect(page.getByRole('heading', { name: 'AI Agent Workspace', exact: true })).toBeVisible({ timeout: 10_000 });
  const taskBox = page.getByPlaceholder(/Describe an organizational research/i);
  await taskBox.fill('Propose OKF concept summarizing IT incident escalation procedures for human review.');
  await page.getByRole('button', { name: 'Run Bounded Agent' }).click();
  await expect(page.getByText('awaiting approval').first()).toBeVisible({ timeout: 25_000 });
  await page.waitForTimeout(350);
  await page.screenshot({ path: path.join(SHOT_DIR, '12c-agent-workspace-light.png'), fullPage: false });
  // Approve pending proposal
  await page.getByRole('button', { name: 'Approve & Execute' }).first().click();
  await expect(page.getByText(/completed/i).first()).toBeVisible({ timeout: 15_000 });

  // 7d. RAG Pipeline Explorer (Dark theme snapshot too)
  await nav.getByRole('link', { name: 'Pipeline Explorer' }).click();
  await expect(page.getByRole('heading', { name: 'RAG Pipeline Explorer', exact: true })).toBeVisible({ timeout: 10_000 });
  await page.getByRole('button', { name: 'Trace Query' }).click();
  await expect(page.getByText(/Strategy:\s*hybrid_graph/i)).toBeVisible({ timeout: 25_000 });
  await page.waitForTimeout(300);
  await page.getByRole('button', { name: /Theme:/i }).click();
  await page.getByRole('button', { name: 'Dark', exact: true }).click();
  await page.waitForTimeout(350);
  await page.screenshot({ path: path.join(SHOT_DIR, '12d-rag-explorer-dark.png'), fullPage: false });
  await page.getByRole('button', { name: /Theme:/i }).click();
  await page.getByRole('button', { name: 'Light', exact: true }).click();
  await page.waitForTimeout(250);

  await nav.getByRole('link', { name: 'Users' }).click();
  await expect(page.getByRole('heading', { name: 'Users', exact: true })).toBeVisible({ timeout: 10_000 });
  await page.waitForTimeout(250);
  await page.screenshot({ path: path.join(SHOT_DIR, '13-users.png'), fullPage: false });

  await nav.getByRole('link', { name: 'Settings' }).click();
  await expect(page.getByRole('heading', { name: 'Settings', exact: true })).toBeVisible({ timeout: 10_000 });
  await page.waitForTimeout(250);
  await page.screenshot({ path: path.join(SHOT_DIR, '14-settings.png'), fullPage: false });

  // 8. Responsive Overflow Checks (1366x768 laptop + 390x844 mobile)
  await page.setViewportSize({ width: 1366, height: 768 });
  await page.goto('/');
  await page.waitForTimeout(400);
  const overflowLaptop = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(overflowLaptop).toBe(false);

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await page.waitForTimeout(600);
  await page.screenshot({ path: path.join(SHOT_DIR, '15-mobile-dashboard.png'), fullPage: false });
  const overflowMobile = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(overflowMobile).toBe(false);

  // 9. RBAC Guard Check for Non-Admin Employee
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.getByRole('button', { name: 'Open account menu' }).click();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page).toHaveURL(/\/login/);
  await page.getByRole('button', { name: /Finance Employee/i }).click();
  await page.getByRole('button', { name: /Sign in/i }).click();
  await expect(page).toHaveURL(/\/$/);
  await page.goto('/users');
  await expect(page.getByText('Access Denied')).toBeVisible({ timeout: 8_000 });

  expect(pageErrors, `Page errors: ${pageErrors.join('\n')}`).toEqual([]);
  expect(consoleErrors, `Console errors: ${consoleErrors.join('\n')}`).toEqual([]);
});
