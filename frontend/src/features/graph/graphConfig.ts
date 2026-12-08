export const ENTITY_META: Record<string, { color: string; shape: string; label: string }> = {
  Document: { color: '#3B6FD8', shape: 'round-rectangle', label: 'Document' },
  Department: { color: '#1F7A5C', shape: 'hexagon', label: 'Department' },
  Policy: { color: '#B87A1E', shape: 'diamond', label: 'Policy' },
  Process: { color: '#257C99', shape: 'round-tag', label: 'Process' },
  Regulation: { color: '#7D4E9D', shape: 'octagon', label: 'Regulation' },
  Organizational_Role: { color: '#5558B8', shape: 'ellipse', label: 'Role' },
  System: { color: '#596375', shape: 'rectangle', label: 'System' },
  Risk: { color: '#C24135', shape: 'triangle', label: 'Risk' },
};

const RELATION_LABELS: Record<string, string> = {
  BELONGS_TO: 'Belongs to',
  DEPENDS_ON: 'Depends on',
  SUPERSEDES: 'Replaces',
  REPLACES: 'Replaces',
  CONFLICTS_WITH: 'Conflicts with',
  PART_OF: 'Part of',
  REFERENCES: 'References',
  GOVERNS: 'Governs',
  OWNS: 'Owns',
  OWNS_DOCUMENT: 'Owns',
  REPORTS_TO: 'Reports to',
  RELATED_TO: 'Related to',
  IMPLEMENTS: 'Implements',
  APPLIES_TO: 'Applies to',
  REQUIRES: 'Requires',
  DEFINES: 'Defines',
  MANAGES: 'Manages',
  OVERSEES: 'Oversees',
  ENFORCES: 'Enforces',
  AMENDS: 'Amends',
  USES: 'Uses',
  PROVIDES: 'Provides',
  SUPPORTS: 'Supports',
  AUTHORIZES: 'Authorizes',
  APPROVES: 'Approves',
};

export function relationshipLabel(type: string): string {
  const known = RELATION_LABELS[type];
  if (known) return known;
  const words = type.replace(/_/g, ' ').toLowerCase();
  return words.charAt(0).toUpperCase() + words.slice(1);
}
