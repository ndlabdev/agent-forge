// What only the owner can supply for the Privacy Policy and the Terms
// (docs/LANDING_PLAN.md §11.6). Until every field is filled, both pages show
// a highlighted [placeholder] in its place and a "draft" notice, and they
// stay out of search results (nuxt.config routeRules: noindex).
// The drafts are a starting point, not legal advice — have a lawyer review
// them before taking payments.

export const LEGAL = {
  /** Legal name of the company, or the owner's full name. */
  entity: '',
  /** Postal address of the entity. */
  address: '',
  /** Country the entity is based in. */
  country: '',
  /** Whose courts and laws govern the Terms, e.g. "the laws of Vietnam". */
  governingLaw: '',
  /** Where people write about privacy, legal or billing questions. */
  email: '',
  /** The refund policy, as one or two sentences (e.g. "within 7 days of the first payment"). */
  refunds: '',
  /** The date both documents take effect, e.g. "November 1, 2026". */
  effectiveDate: ''
}

export type LegalField = keyof typeof LEGAL

export const LEGAL_PLACEHOLDERS: Record<LegalField, string> = {
  entity: 'legal name of the company or owner',
  address: 'postal address',
  country: 'country',
  governingLaw: 'governing law, e.g. the laws of Vietnam',
  email: 'contact email',
  refunds: 'refund policy',
  effectiveDate: 'effective date'
}

export const LEGAL_COMPLETE = Object.values(LEGAL).every(value => value.trim() !== '')
