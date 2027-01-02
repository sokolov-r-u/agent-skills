import { ensure, object, text } from './plan.ts';

export type Mode = 'work' | 'report-only' | 'review' | 'advice';
export type Report = { evidence: string; outcome: string; tests?: string; checks?: string; required?: string[];
  question?: string; alternatives?: string[]; consequences?: string; recommendation?: string; consultationId?: string };

export const stringField = { type: 'string', pattern: '^(?=[\\s\\S]*\\S)[^\\u0000]+$' } as const;
const texts = (minItems: number) => ({ type: 'array', minItems, items: stringField } as const);
const recommendationFields = { evidence: stringField, alternatives: { ...texts(2), uniqueItems: true },
  recommendation: stringField, consequences: stringField } as const;
const variants = {
  ready: { evidence: stringField },
  satisfied: { evidence: stringField },
  blocked: { evidence: stringField },
  decision: { ...recommendationFields, question: stringField },
  dispute: { ...recommendationFields, question: stringField, consultationId: stringField },
  reviewed: { evidence: stringField, tests: stringField, checks: stringField, required: texts(0) },
  advised: { ...recommendationFields },
  clarify: { evidence: stringField, question: stringField },
  human_required: { ...recommendationFields, question: stringField },
  plan_change: { ...recommendationFields, question: stringField },
} as const;
const work = ['ready', 'satisfied', 'blocked', 'decision', 'dispute', 'plan_change'] as const;
const operations = { work, 'report-only': work, review: ['reviewed'], advice: ['advised', 'clarify', 'human_required', 'plan_change'], requestReview: ['ready', 'satisfied'] } as const;
export type Operation = keyof typeof operations;
export const bindingFields = { id: stringField, role: stringField, ticket: { anyOf: [{ type: 'integer', minimum: 1 }, { const: 'final' }] },
  mode: stringField, tree: stringField } as const;

export function resultSchema(operation: Operation) {
  return { anyOf: operations[operation].map(outcome => {
    const properties = { ...bindingFields, ...variants[outcome], outcome: { const: outcome } };
    return { type: 'object', properties, required: Object.keys(properties), additionalProperties: false };
  }) };
}

export function hasBinding(input: unknown): input is Record<string, unknown> {
  return object(input) && text(input.id) && text(input.role) && text(input.mode) && text(input.tree)
    && (input.ticket === 'final' || (typeof input.ticket === 'number' && Number.isSafeInteger(input.ticket) && input.ticket > 0));
}

// Reject malformed raw evidence before Pi's schema validator can coerce it.
export function prepareResult(operation: Operation, input: unknown): Record<string, unknown> {
  ensure(hasBinding(input) && parseReport(operation, input), 'Malformed structured result');
  return input;
}

export function parseReport(operation: Operation, input: Record<string, unknown>): Report | undefined {
  const outcome = operations[operation].find(key => key === input.outcome);
  if (!outcome) return undefined;
  if (Object.keys(input).some(key => key !== 'outcome' && !Object.hasOwn(bindingFields, key) && !Object.hasOwn(variants[outcome], key))) return undefined;
  const values: Record<string, unknown> = { outcome };
  for (const [field, rule] of Object.entries(variants[outcome])) {
    const value = input[field];
    if (rule.type === 'array') {
      if (!Array.isArray(value) || value.length < rule.minItems || !Array.from(value).every(text)
        || ('uniqueItems' in rule && new Set(value).size !== value.length)) return undefined;
      values[field] = [...value];
    } else {
      if (!text(value)) return undefined;
      values[field] = value;
    }
  }
  if ((operation === 'advice' || outcome === 'dispute' || outcome === 'plan_change') && typeof values.recommendation === 'string'
    && !(values.alternatives as string[]).includes(values.recommendation)) return undefined;
  return values as Report;
}
