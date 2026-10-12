/**
 * The guided tour: one walk through a declined Sample C case, section by section. Each step
 * names the case-page section it points at (an element id); steps whose section isn't on the
 * page are skipped, and the last step has no section.
 */

export const TOUR_CASE_KEY = 'crw:tour-case';

export const TOUR_STEPS = [
  { id: 'decision', title: 'The decision', text: 'This application was declined by the policy. The big number is the calibrated probability of default: the engine’s estimate of how likely this applicant is to struggle to repay.' },
  { id: 'policy', title: 'Where it sits against the policy', text: 'The policy approves below 10%, sends 10–20% to an underwriter, and declines above that. The marker shows where this case falls.' },
  { id: 'counteroffer', title: 'A counteroffer, not a flat no', text: 'Instead of stopping at a decline, the engine looks for smaller loans or other terms the policy would approve, and prices each one.' },
  { id: 'drivers', title: 'What moved the score', text: 'The inputs that pushed this applicant’s estimate up or down. They describe the model’s behaviour, not causes.' },
  { id: 'reasons', title: 'Reasons the applicant can be told', text: 'Only some factors may be stated as reasons for a decline. The ones deliberately left out, such as region or household, are listed with why.' },
  { id: 'scenario-lab', title: 'Try a what-if', text: 'Change the income, the loan amount or the payment and see how the estimate and the decision respond. Nothing here is saved.' },
  { id: 'letter', title: 'A letter to the applicant', text: 'A plain-language letter, written by AI around the recorded facts. The reasons and amounts always come from the case record.' },
  { id: null, title: 'That’s the tour', text: 'Ask the Project guide anything about how the engine works, or run an assessment of your own.' },
];

/** Steps for the sections the page is showing (`present`: element ids), plus the closing step. */
export function availableSteps(present) {
  return TOUR_STEPS.filter((step) => step.id === null || present.includes(step.id));
}
