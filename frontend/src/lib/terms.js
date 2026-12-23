/** Plain-English meanings of the technical terms, shown where a page first uses them. */
export const TERMS = {
  PD: ['PD (probability of default)', 'the model’s estimate, from 0% to 100%, of how likely an applicant is to have trouble repaying.'],
  SHAP: ['SHAP', 'a method that shows how much each input pushed the model’s score up or down for this one applicant.'],
  PSI: ['PSI (population stability index)', 'how far recent applicants have shifted from the ones the model was built on. 0 means no shift; higher means more.'],
  AUC: ['AUC (also ROC-AUC)', 'how well a model ranks risk: the chance that it scores someone who had trouble repaying as riskier than someone who did not. 0.5 is guessing and 1.0 is perfect.'],
};
