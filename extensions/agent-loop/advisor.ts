import { object, text } from './plan.ts';
import { bindingFields, stringField, type Report } from './report.ts';

export const categories = ['technical', 'scope', 'architecture', 'access', 'budget'] as const;
export type Category = typeof categories[number];
export type Ticket = number | 'final';
export type QuestionBatch = {
  category: Category; questions: string[]; evidence: string; alternatives: string[]; recommendation: string; consequences: string;
};
export type ConsultationRequest = QuestionBatch | { consultationId: string; clarification: string } | { consultationId: string; resume: true };
export type Choice = {
  consultationId?: string; choice: string; evidence: string; alternatives: string[]; consequences: string; outcome: string; affectedTickets: number[];
};
export type Resolution = Omit<Choice, 'consultationId'> & { rejected: string[]; by: 'worker' | 'developer'; tree: string };
export function resolutionAlternatives(choice: string, alternatives: string[], consultation?: Consultation) {
  const all = [...new Set([...alternatives, ...(consultation?.request.alternatives ?? []), ...(consultation?.advice?.alternatives ?? [])])];
  return { alternatives: all, rejected: all.filter(option => option !== choice) };
}

export type Consultation = {
  id: string; ticket: Ticket; tree: string; request: QuestionBatch;
  clarification?: { question: string; evidence: string; answer?: string };
  advice?: Report; escalation?: string; resolution?: Resolution;
};
export type AdviceReply =
  | { id: string; status: 'advised'; advice: Report }
  | { id: string; status: 'clarification'; question: string; evidence: string }
  | { id: string; status: 'human-required' };

const texts = (minItems: number) => ({ type: 'array', minItems, uniqueItems: true, items: stringField });
const batchFields = {
  category: { enum: categories }, questions: texts(1), evidence: stringField, alternatives: texts(2),
  recommendation: stringField, consequences: stringField,
};
const clarificationFields = { consultationId: stringField, clarification: stringField };
const resumeFields = { consultationId: stringField, resume: { const: true } };
const choiceFields = {
  choice: stringField, evidence: stringField, alternatives: texts(2), consequences: stringField, outcome: stringField,
  affectedTickets: { type: 'array', minItems: 1, uniqueItems: true, items: { type: 'integer', minimum: 1 } },
};
function schema(fields: Record<string, object>, optional: Record<string, object> = {}) {
  return { type: 'object', additionalProperties: false, properties: { ...bindingFields, ...fields, ...optional },
    required: [...Object.keys(bindingFields), ...Object.keys(fields)] };
}
export const askSchema = { anyOf: [schema(batchFields), schema(clarificationFields), schema(resumeFields)] };
export const choiceSchema = schema(choiceFields, { consultationId: stringField });

function fieldsOnly(input: Record<string, unknown>, fields: Record<string, unknown>, extra?: string) {
  return Object.keys(input).every(k => Object.hasOwn(bindingFields, k) || Object.hasOwn(fields, k) || k === extra);
}
const strings = (value: unknown, rule: ReturnType<typeof texts>): value is string[] => Array.isArray(value)
  && value.length >= rule.minItems && Array.from(value).every(text) && new Set(value).size === value.length;

export function parseAsk(input: unknown): ConsultationRequest | undefined {
  if (!object(input)) return undefined;
  if (text(input.consultationId)) {
    if (fieldsOnly(input, clarificationFields) && text(input.clarification)) {
      return { consultationId: input.consultationId, clarification: input.clarification };
    }
    if (fieldsOnly(input, resumeFields) && input.resume === true) return { consultationId: input.consultationId, resume: true };
    return undefined;
  }
  const category = categories.find(c => c === input.category);
  const { questions, alternatives, evidence, recommendation, consequences } = input;
  if (!category || !fieldsOnly(input, batchFields) || !strings(questions, batchFields.questions) || !strings(alternatives, batchFields.alternatives)
    || !text(evidence) || !text(recommendation) || !alternatives.includes(recommendation) || !text(consequences)) return undefined;
  return structuredClone({ category, questions, alternatives, evidence, recommendation, consequences });
}

export function parseChoice(input: unknown): Choice | undefined {
  if (!object(input) || !fieldsOnly(input, choiceFields, 'consultationId')) return undefined;
  const { consultationId, choice, evidence, alternatives, consequences, outcome, affectedTickets } = input;
  if ((consultationId !== undefined && !text(consultationId)) || !text(choice) || !text(evidence) || !strings(alternatives, choiceFields.alternatives)
    || !alternatives.includes(choice) || !text(consequences) || !text(outcome) || !Array.isArray(affectedTickets) || affectedTickets.length < choiceFields.affectedTickets.minItems
    || !Array.from(affectedTickets).every(n => Number.isSafeInteger(n) && n > 0) || new Set(affectedTickets).size !== affectedTickets.length) return undefined;
  return structuredClone({ consultationId, choice, evidence, alternatives, consequences, outcome, affectedTickets });
}
