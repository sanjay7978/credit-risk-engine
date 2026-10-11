/**
 * Which applicant letter a case calls for (mirrors backend/ai.py letter_facts): a
 * counteroffer letter once an offer is issued, a decline letter when the final decision is
 * REJECT, otherwise none. Cases without stated principal reasons get no letter.
 */
export function letterKind({ decision, review, counteroffer, principal }) {
  if (!principal?.reasons?.length) return null;
  if (counteroffer) return 'counteroffer';
  const final = review ? review.final_decision : decision;
  return final === 'REJECT' ? 'decline' : null;
}
